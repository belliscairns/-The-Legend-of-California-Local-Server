"""Healing things and horse food, used from the backpack: bandage, poultice, salve, tonic, horse food (23 December 2026).

Nothing new is sent to the game. What the player sees are things the game already takes from this server: the health
bar going up (health.py, SEEN), the stack in the backpack going down by one (item_moves.py, SEEN for food) and chat
lines (SEEN). The game's own progress bar ("Bandaging"), the bandage in the left hand and the slow walk are NOT shown:
they belong to parts of DR_Bandage that have no number in the game's dictionary (RootScript_EquipmentSlotOwner).

Switch: ALTA_HEAL_ITEMS=0 switches all of it off (a right click on these things is then refused as before). On by
default: it only answers a click the player makes.

How it is reached: item_moves.ItemMoves.use (a right click) and ItemMoves.feed_input (the heal key Q, IA_HealItem,
button 16: that one needs a hook in server.py). In the real game a bandage is first put into the heal slot and then
used with Q; this server has no heal slot, so both the right click and Q use it straight from the backpack (OURS).

READ (emulator_out/swarm4/game-side/reader/out/, script and state number; all_DCR.txt with its line):
  DR_Bandage, part EquipmentSlotOwner
    [0][24]   IA_HealItem pressed: only when health is below full, else the message AlreadyFullHealth ([28])
    [29]      the use takes Duration seconds: DurationProgress = Chaser(0, 1 / Duration, 1)
    [10..14]  fire, aim, sprint or cancel pressed meanwhile ends it ([42] to [45]); nothing is used up
    [33]      then IHealth.AddModifyOverTime(Amount, Seconds(Duration)): Amount health spread over Duration seconds
    [34]      and one leaves the stack
    [31][36]  and every buff of the type Bleed is taken away (this server gives no such buff: nothing to do)
  all_DCR 38894  DCR_Tool_Bandage_T2: ITF_IBandage Amount 60, Duration 3, "Bandaging"
  all_DCR 38863  DCR_Heal_PrimitivePoultice: Amount 40, Duration 3, "Applying Poultice"
                 (the game's tooltip texts say 50 and 24; the recipes' numbers are what the script uses)
  DR_Consumable_HealingSalve  CanConsume: an injury is needed ([2][3]), not with a major one ([4][5]), not while its
                 cooldown buff is on ([6][7]); OnConsumed takes away one minor injury (the longest).
                 all_DCR 36442: UseTime 4. all_DCR 36413: DCR_Buff_HealingSalveCooldown lasts 3600 s.
  DR_Consumable_HealingTonic  CanConsume: an injury is needed; takes away the minor and the major ones.
                 all_DCR 36474: UseTime 1.5.
  DR_Consumable_HorseFood     CanConsume: the own horse within 100 units ([2]), not fed today ([5][6]);
                 OnConsumed: IHorse.Feed(BondGain). all_DCR 39353, 39358: BondGain 100, UseTime 1.5.

OURS: the step of the healing over time (TICK; the game adds it in chunks of 2 health); the words of the chat lines
(the game's are string keys); that the heal key takes the first bandage or poultice of the backpack.
INFERRED: that nothing can be used while down (the game's hands do nothing then).
The server has no injuries (DCR_Buff_MinorInjury, DCR_Buff_MajorInjury are never given), so the salve and the tonic
always answer as the game does to somebody unhurt: "you are not injured", and nothing is used up. `minor` and `major`
are counted here so that the day injuries are built only has to set them."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.healing")

TICK = 0.25                              # OURS: seconds between two pieces of a healing over time
HEAL_KEY = 16                            # READ ds/world/input_actions.json: IA_HealItem (Q)
STOP_KEYS = (0, 1, 18, 45)               # READ DR_Bandage [10] to [14]: IA_PrimaryFire, IA_SecondaryFire, IA_Sprint, IA_Cancel
SALVE_COOLDOWN = 3600.0                  # READ all_DCR 36413: DCR_Buff_HealingSalveCooldown InDurationSeconds
# "line": where the thing's recipe begins in all_DCR.txt (tests/test_healing.py reads the numbers there again)
ITEMS = {
    "bandage_t2": {"kind": "bandage", "name": "Bandage", "amount": 60.0, "seconds": 3.0, "over": 3.0,
                   "doing": "Bandaging", "line": 38894},
    "heal_primitive_poultice": {"kind": "bandage", "name": "Primitive Poultice", "amount": 40.0, "seconds": 3.0,
                                "over": 3.0, "doing": "Applying Poultice", "line": 38863},
    "consumable_healing_salve": {"kind": "salve", "name": "Healing Salve", "seconds": 4.0, "doing": "Applying the salve",
                                 "line": 36415},
    "consumable_healing_tonic": {"kind": "tonic", "name": "Healing Tonic", "seconds": 1.5, "doing": "Drinking the tonic",
                                 "line": 36452},
    "horse_food_basic": {"kind": "horse_food", "name": "Basic Horse Food", "seconds": 1.5, "bond": 100.0,
                         "doing": "Feeding your horse", "line": 39326},
}


class No(ValueError):
    """It cannot be used now; the text is what the player reads. Nothing was changed."""


def enabled() -> bool:
    return switches.on("ALTA_HEAL_ITEMS", True, other=True)


def kind(key: str) -> str | None:
    """"bandage", "salve", "tonic" or "horse_food" for a thing this module uses; None for anything else, and for
    everything while the switch is off."""
    row = ITEMS.get(key) if enabled() else None
    return row["kind"] if row else None


class Healing:
    """One for each join. `world`: sim.Simulation (clock, at, heal, health, bag). `changed()`: the backpack goes to the
    game again. `say(line)`: a chat line. `stable()`: the horses.Stable or None. `busy_elsewhere()`: the player eats."""

    def __init__(self, world, changed=None, say=None, stable=None, busy_elsewhere=None) -> None:
        self.world, self.changed, self._say = world, changed or (lambda: None), say
        self._stable, self._elsewhere = stable or (lambda: None), busy_elsewhere or (lambda: False)
        self.busy: str = ""              # the key of what is being used right now
        self._turn = 0                   # goes up with every use and every stop: an old plan knows it is not meant
        self._held: frozenset = frozenset()
        self._minor = self.major = 0     # injuries; the one of falling down is counted by death.Injury (ALTA_INJURY)
        self.salve_ready = 0.0           # the world's clock from which a salve may be used again
        self.used: dict = {}             # key -> how many were used up
        self.healed = 0.0                # health given by bandages
        self.given = 0                   # bandages and poultices whose healing began
        from . import medical            # ALTA_MEDICAL: sounds, the weapon put away, the slow walk; nothing while it is off
        medical.attach(self)

    # -- helpers --
    def say(self, line: str) -> None:
        if self._say is not None and line:
            try:
                self._say(line)
            except Exception as ex:  # noqa: BLE001 - a line that cannot be said stops nothing
                log.warning("[HEAL] a line was not said: %s: %s", type(ex).__name__, ex)

    def _health(self):
        return getattr(self.world, "health", None)

    @property
    def minor(self) -> int:
        injury = getattr(self._health(), "injury", None)
        return max(self._minor, 1 if injury is not None and injury.left() > 0 else 0)

    @minor.setter
    def minor(self, count: int) -> None:
        self._minor = count
        if count <= 0 and getattr(self._health(), "injury", None) is not None:
            self._health().injury.heal()

    def _lies(self) -> bool:
        h = self._health()
        return h is not None and (h.current <= 0 or getattr(h, "down", False) or getattr(h, "dead", False))

    def _horse_ready(self):
        """The stable when the own animal can be fed now; raises No with the game's reason."""
        from . import horses
        stable = self._stable()
        animal = getattr(stable, "animal", None)
        if stable is None or animal is None or not stable._in_reach(horses.FEED_REACH):
            raise No("Your horse is not nearby.")                        # READ: HorseNotNearby ([7][8])
        if animal.fed_day == stable._day():
            raise No(f"{animal.name} was already fed today.")            # READ: AlreadyFedToday ([6])
        return stable

    def check(self, key: str) -> dict:
        """The row of `key` when it can be used now; raises No with what the player reads."""
        row = ITEMS.get(key) if enabled() else None
        if row is None:
            raise No(f"{key} is nothing to heal with")
        if self._lies():
            raise No("You cannot do that while you are down.")           # INFERRED
        if self.busy or self._elsewhere():
            raise No("You are still busy.")
        h = self._health()
        if row["kind"] == "bandage":
            if h is not None and h.current >= h.maximum - 1e-6:
                raise No("You are already at full health.")              # READ: DR_Bandage [24][28]
        elif row["kind"] in ("salve", "tonic"):
            if self.minor + self.major <= 0:
                raise No("You are not injured.")                         # READ: NotInjuredError
            if row["kind"] == "salve" and self.major > 0:
                raise No("You are too badly injured for a salve.")       # READ: TooInjuredError
            if row["kind"] == "salve" and self.world.clock < self.salve_ready:
                raise No("You used a salve too recently.")               # READ: TooRecentError
        else:
            self._horse_ready()
        return row

    # -- using --
    def use(self, bag, slot: int, entity: int, key: str) -> str:
        """Begins the use time. -> what is going on, for the log. Raises No (the player was told already)."""
        from . import quick_slots                        # ALTA_QUICK_SLOTS: `bag` can be the slot of Q; signs on the screen
        try:
            if bag is not getattr(self.world, "bag", None) and not hasattr(bag, "take_quick"):  # OURS: only the backpack's stack can be used up (_take_one)
                raise No("Take it into your backpack first.")
            row = self.check(key)
        except No as ex:
            self.say(str(ex))
            quick_slots.refuse(str(ex))
            raise
        self._turn += 1
        turn, self.busy = self._turn, key
        if row["kind"] == "bandage":
            from . import sound                          # ALTA_SOUNDS
            sound.play(self.world, "AAE_Consumable_Bandage_Use")
        self.world.at(self.world.clock + row["seconds"], lambda: self._done(turn, bag, slot, entity, key))
        self.say(f"{row['doing']}... {row['seconds']:g} s")
        log.info("[HEAL] %s from slot %d: %g s", key, slot, row["seconds"])
        from . import use_bar                            # ALTA_USE_BAR
        use_bar.begin(self.changed, self.world, "bandage" if row["kind"] == "bandage" else "heal", row["doing"], row["seconds"])
        return f"using {key}"

    def stop(self, why: str = "") -> bool:
        """Breaks off what is being used; nothing is used up (READ DR_Bandage [42] to [45])."""
        if not self.busy:
            return False
        row = ITEMS[self.busy]
        log.info("[HEAL] %s broken off%s", self.busy, f": {why}" if why else "")
        self._turn += 1
        self.busy = ""
        from . import use_bar
        use_bar.end()
        self.say(f"{row['doing']} was broken off.")
        from . import quick_slots
        quick_slots.sign(f"{row['doing']} was broken off")
        return True

    def _take_one(self, bag, slot: int, entity: int, key: str) -> bool:
        """One out of the stack that was clicked, wherever it was moved meanwhile. False: it is gone."""
        if hasattr(bag, "take_quick"):                   # the slot of Q (quick_slots.py)
            if not bag.take_quick(entity, key):
                return False
            self.used[key] = self.used.get(key, 0) + 1
            return True
        here = [n for n, stack in sorted(bag.slots.items()) if stack[:2] == (entity, key)]
        if bag is not self.world.bag or not here:
            return False
        at = slot if slot in here else here[0]
        left = bag.slots[at][2] - 1
        if left > 0:
            bag.slots[at] = (entity, key, left)
        else:
            bag.slots.pop(at)
            bag.locked.discard(at)
        self.used[key] = self.used.get(key, 0) + 1
        return True

    def _done(self, turn: int, bag, slot: int, entity: int, key: str) -> None:
        if turn != self._turn or self.busy != key:       # broken off, or another use began
            return
        self.busy = ""
        row = ITEMS[key]
        if self._lies():                                 # went down while using it: nothing is used up
            return
        if row["kind"] == "horse_food":
            self._feed(bag, slot, entity, key)
            return
        if row["kind"] in ("salve", "tonic") and self.minor + self.major <= 0:
            return
        if not self._take_one(bag, slot, entity, key):
            return
        if row["kind"] == "bandage":                     # READ [33]: Amount over Duration seconds
            from . import medical                        # ALTA_MEDICAL=regen: a meal can shorten it; row["over"] while off
            over = medical.heal_seconds(self.world, row["over"])
            steps = max(1, round(over / TICK))
            self.owed, self._owed_to = self.owed_now() + row["amount"], self.world.bag
            hits = getattr(self._health(), "hits", 0)
            for n in range(1, steps + 1):
                self.world.at(self.world.clock + over * n / steps,
                              lambda part=row["amount"] / steps, to=self.world.bag: self._add(part, to, hits))
            self.given += 1
            from . import quick_slots
            quick_slots.sign("Bandaged")
            self.say(f"{row['name']}: +{row['amount']:g} health over {over:g} s.")
        elif row["kind"] == "salve":                     # READ: RemoveBuffs(MinorInjury, RemoveOneOnly)
            self.minor = max(0, self.minor - 1)
            self.salve_ready = self.world.clock + SALVE_COOLDOWN
            self.say("The salve takes away a minor injury.")
        else:                                            # READ: RemoveBuffs(MinorInjury), RemoveBuffs(MajorInjury)
            self.minor = self.major = 0
            self.say("The tonic takes away your injuries.")
        log.info("[HEAL] one %s is used up", key)
        try:
            from . import events
            events.tell("heal", item=key, count=1, amount=row.get("amount", 0.0))
        except Exception:  # noqa: BLE001
            log.exception("[HEAL] the event was not told")
        self.changed()

    owed, _owed_to = 0.0, None                           # health of a bandage that is used up and still to come, and whose it is

    def owed_now(self) -> float:
        """The saving (persistence.py) counts it as health the player has: the bandage is gone already, and who leaves in
        these seconds would lose both (SEEN run 071741)."""
        return max(0.0, self.owed) if self.owed > 1e-6 and self._owed_to is self.world.bag else 0.0

    def _add(self, part: float, to=None, hits: int | None = None) -> None:
        if to is not None and to is not self.world.bag:  # planned for a player who left: their file has it already
            return
        self.owed -= part
        h = self._health()
        if self._lies() or h is None:                    # down meanwhile: the rest is lost
            self.owed = 0.0
            return
        if hits is not None and getattr(h, "hits", 0) != hits:       # hurt since the healing began
            from . import game_numbers
            if game_numbers.on("heal_broken"):           # READ DR_Component_Health [16][30][31]: then the rest is lost too
                return
        before = h.current
        self.world.heal(part)
        self.healed += h.current - before

    def _feed(self, bag, slot: int, entity: int, key: str) -> None:
        """horses.Stable.feed does it (its own checks again, the bond, the day); it takes the clicked piece."""
        try:
            stable = self._horse_ready()
        except No as ex:
            self.say(str(ex))
            return
        took = []
        old = stable.take_item
        stable.take_item = lambda item, count: took.append(self._take_one(bag, slot, entity, key)) or took[-1]
        try:
            said = stable.feed(key)
        finally:
            stable.take_item = old
        self.say(said)
        if took and took[-1]:
            log.info("[HEAL] one %s is fed to the horse", key)
            self.changed()

    # -- the keys --
    def feed_input(self, buttons) -> None:
        """The held buttons of one input command (not while a window is open). Q uses the first bandage or poultice
        of the backpack; fire, aim, sprint or cancel break a bandage off."""
        held = frozenset(buttons or ())
        pressed, self._held = held - self._held, held
        if not pressed or not enabled():
            return
        if self.busy:
            if ITEMS[self.busy]["kind"] == "bandage" and pressed & set(STOP_KEYS):
                self.stop("a key")
            return
        if HEAL_KEY not in pressed:
            return
        from . import quick_slots
        if (quick := quick_slots.now()) is not None:     # ALTA_QUICK_SLOTS: Q uses what is in its slot
            quick.heal(self)
            return
        bag = getattr(self.world, "bag", None)
        for slot, (entity, key, _count) in sorted(bag.slots.items()) if bag is not None else ():
            if kind(key) == "bandage":
                try:
                    self.use(bag, slot, entity, key)
                except No:
                    pass
                return
        self.say("You have no bandage.")

    def status(self) -> str:
        used = ", ".join(f"{n} {ITEMS[k]['name']}" for k, n in sorted(self.used.items())) or "nothing"
        return f"Healing: used {used}; {self.healed:g} health from bandages; injuries {self.minor} minor, {self.major} major."
