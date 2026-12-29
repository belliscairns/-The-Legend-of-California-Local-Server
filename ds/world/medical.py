"""Medical supplies: what the game's bandage, poultice, salve and tonic do besides what healing.py does already
(worker 15 of swarm 12, 24 and 25 December 2026).

healing.py has the use itself: Q or a right click, the use time, the healing over time, that one is used up, the keys
that break a bandage off, the salve and the tonic against an injury. quick_slots.py has the slot of Q. This file adds
what the game's scripts do around that and the server did not, each part by its own word, all off by default:

  ALTA_MEDICAL=sounds,regen,hold,carry,bleed,slow,arms     each part by itself (off by default), the safest first:
      sounds   the salve and the tonic are heard: the salve begins with the bandage's sound, both end with the swallow
               (READ all_DCR 36415 and 36452: ConsumeSound, ConsumeFinishSound). The tonic's own ConsumeSound never ends
               by itself, so sound.py leaves it out. Sent as every other sound is (sound.py, SEEN).
      regen    a meal that makes health come back faster shortens a bandage's healing: Duration / (1 + HealthRegenRateMulti)
               (READ DR_Component_Health part Proxy5 [1], and [21] for the stat). Nothing new is sent.
      hold     the weapon in the hand is put away while a bandage or poultice is used and comes back after (READ DR_Bandage
               [15]: OverrideActiveWeaponSlotDesired, DesiredSlot -1). So a TAP that breaks the bandage off shoots nobody.
               A button HELD longer than the weapon's draw time (the shortest is 0.25 s) fires one shot when the weapon is
               up again (MEASURED: 0.14 s and 0.3 s fire nothing, 0.6 s fires one; what the game does then is UNKNOWN).
               Who leaves in the middle of a bandage comes back with the weapon in its slot, not in the hand; nothing is
               lost (MEASURED). Sent as putting a weapon away always is (SEEN).
      carry    beginning a bandage drops the log that is carried (READ DR_Bandage [25]: ICarrier.DropCarriables).
      bleed    bleeding is there: so much health a second for 5 s, once a second (READ all_DCR 3094:
               DCR_Debuff_BleedDoT_Base), and a finished bandage or poultice ends it (READ DR_Bandage [31], [35] to [40]:
               every buff of the type Bleed is removed). The health goes through world.hurt, kind "bleeding"; the sign on
               the HUD is buffs.py's "bleed" (SEEN, run 024741). Nothing makes a player bleed, as in the game: it has
               four recipes for a coyote's bleeding bite and gives them to no animal. /medical bleed 10 does it for a test.
      slow     the walk is 0.35 of itself while a bandage or poultice is used (READ DR_Bandage [17]: ScaleMovementSpeed
               0.35): script 12 member 21, MovementScalarFinal, as downed.py sends 0.25 for crawling (SEEN). A SENT value
               that was never sent as 0.35: a step of its own.
      arms     the arms bandage: HandState of script 9 says "Bandage" for the use time (READ DR_Bandage [20], DR_PlayerAnimation
               [24][25]). The word has no number in the game's dictionary (MEASURED), so it is announced by 22200 for the
               use time, as fishing.py announces "Casting" (never seen in the game either). It is announced when the use
               begins, before the next message's room is worked out, never while a message is being built. A step of its own.

NOT built, and why (the note 15-medical.md has it in full):
  - the game's own part of the bandage on the body (DR_Bandage RootScript_EquipmentSlotOwner, with the cloth in the
    left hand and the progress it counts). READ: the script's text gives that part no number ("NetId none"; the index
    has 4987 for DR_Bandage and Proxy0 = 1773). It hangs on a procedure part (1773) whose linking was never seen;
  - the progress bar over the use (DRL_UserInterface:ProgressBar, 3842): no recorded shape. The HUD line of
    quick_slots.py ("Bandaging...") stands in;
  - Esc breaking a salve or a tonic off: IA_Cancel has no key of its own, the game's part routes Escape to it.

Being hit and walking do NOT break a bandage off in the game (READ: only fire, aim, sprint, cancel: [10] to [14]), and so
it is here. The wiki's "wounded below 50 %: cannot heal" is not in DR_Bandage, whose one check is full health ([24]).

Inner order: settings only through ds/switches.py; health is lost only through world.hurt; the three hooks on a Healing
are hook lists (hooks.py) with their numbers said where they are added. Nothing here raises into the server."""
from __future__ import annotations

import logging
import re

from .. import switches

log = logging.getLogger("ds.medical")

SWITCH = "ALTA_MEDICAL"
KNOWN = ("sounds", "regen", "hold", "carry", "bleed", "slow", "arms")

# READ all_DCR 36415 (salve) and 36452 (tonic). The tonic's ConsumeSound AAE_Consumable_Drink is endless (sound.ENDLESS).
START_SOUND = {"salve": "AAE_Consumable_Bandage_Use"}
END_SOUND = {"salve": "AAE_Consumable_Drink_End", "tonic": "AAE_Consumable_Drink_End"}

SLOW = 0.35                                              # READ DR_Bandage [17]: ScaleMovementSpeed, Value 0.35
MOVER, MOVER_MEMBERS, SPEED_SCALE = 12, 38, 21           # DR_CharacterMover, Simulated: member 21 MovementScalarFinal (start 1)
ANIMATION, ANIMATION_MEMBERS, HAND_STATE = 9, 67, 9      # DR_PlayerAnimation, Simulated: member 9 HandState
ARMS_WORD, ARMS_NUMBER = "Bandage", 22200                # announced: ours are 22200 to 22299 (ANNOUNCING_NUMBERS.md)

# READ all_DCR: DCR_Debuff_BleedDoT_Base (3094): DamagePerSecond 10, Duration 5, TickRate 1; its strongest kind takes 50 (5710).
BLEED_RATE = 10.0
BLEED_SECONDS, BLEED_TICK = 5.0, 1.0
BLEED_KIND = "bleeding"                                  # hurt_door.KINDS: the owner's order, clothing never lowers it
BLEED_MOST = 50.0                                        # /medical bleed: not more a second than the game's strongest

_now: "Medical | None" = None


def chosen(text: str | None = None) -> frozenset:
    """The words of the switch that this file knows; none while it is off."""
    words = switches.text(SWITCH) if text is None else text
    return frozenset(w for w in re.split(r"[,\s]+", (words or "").strip().lower()) if w in KNOWN)


def unknown(text: str | None = None) -> list:
    words = switches.text(SWITCH) if text is None else text
    return sorted({w for w in re.split(r"[,\s]+", (words or "").strip().lower())
                   if w and w not in KNOWN and not switches.is_on(w) and w not in switches.OFF_WORDS})


class Medical:
    """One for each join (or for a world without a server, in a test). `server`: ds.server.DSProtocol or None."""

    def __init__(self, server=None, world=None) -> None:
        self.server, self.world = server, world if world is not None else getattr(server, "world", None)
        self.using = ""                  # the key of what is being used, as its beginning was heard
        self.put_away = 0                # the weapon slot that `hold` put away, to bring back
        self._slowed = False             # the walk was told to be slow, and not yet told to be itself again
        self._bleed_turn = 0             # goes up with every new bleeding and every end of one
        self.bleeding = 0.0              # health a second that is being lost now (0: not bleeding)
        self.bleed_until = 0.0
        self.bled = 0.0                  # health lost to bleeding, all in all
        self.bleeds = self.stopped = 0   # bleedings begun, and ended by a bandage
        self.dropped = self.sounds = 0

    # -- helpers --
    def _anim(self):
        return getattr(self.server, "body_anim", None)

    def _again(self) -> None:
        """The body's script data has to go out again (as saddle.Saddle._again)."""
        anim = self._anim()
        if anim is not None and hasattr(anim, "version"):
            anim.version += 1

    def _lies(self) -> bool:
        h = getattr(self.world, "health", None)
        return h is not None and (h.current <= 0 or getattr(h, "down", False) or getattr(h, "dead", False))

    def _bandaging(self) -> bool:
        """A bandage or a poultice is in use now, and the player is up."""
        from . import healing
        row = healing.ITEMS.get(self.using)
        return bool(row) and row["kind"] == "bandage" and not self._lies()

    # -- the use: begun, and over (hooks on healing.Healing, see attach) --
    def began(self, key: str) -> None:
        from . import healing
        row, words = healing.ITEMS.get(key), chosen()
        if row is None or not words:
            return
        self.using = key
        if "sounds" in words and START_SOUND.get(row["kind"]):
            from . import sound                          # ALTA_SOUNDS
            self.sounds += bool(sound.play(self.world, START_SOUND[row["kind"]]))
        if row["kind"] != "bandage":
            return
        timber = getattr(self.server, "timber", None)
        if "carry" in words and getattr(timber, "hand", None) is not None:
            if "hold" in words and getattr(timber, "slot", None):
                self.put_away, timber.slot = timber.slot, None           # the weapon that carrying put away: back after the bandage
            timber.put(None)                             # in front of the feet; without `hold` the weapon comes back at once
            self.dropped += 1
        anim = self._anim()
        if "hold" in words and anim is not None and getattr(anim, "wanted", 0):
            self.put_away = anim.wanted
            anim.select(0)
            log.info("[MEDICAL] the weapon of slot %d is put away for the %s", self.put_away, row["name"])
        if "arms" in words:
            self._announce(True)                         # here, not in body_state: before the next message's room is worked out
        if words & {"slow", "arms"}:
            self._again()

    def ended(self, key: str, used: bool) -> None:
        """The use time is over (`used`: one was used up) or it was broken off."""
        from . import healing
        row, words, was = healing.ITEMS.get(key), chosen(), self.using
        self.using = ""
        self._announce(False)
        anim, slot = self._anim(), self.put_away
        self.put_away = 0
        if slot and anim is not None and not self._lies() and not getattr(anim, "wanted", 0):
            anim.select(slot)                            # select() itself leaves out a slot that is empty meanwhile
        if was or self._slowed:
            self._again()
        if row is None or not used:
            return
        if "sounds" in words and END_SOUND.get(row["kind"]):
            from . import sound
            self.sounds += bool(sound.play(self.world, END_SOUND[row["kind"]]))
        if row["kind"] == "bandage" and self.bleeding:   # READ [31]: also with the word off again: what bleeds is ended
            self.stop_bleeding("a " + row["name"].lower())
            self.stopped += 1

    # -- bleeding (OURS: who bleeds; READ: how much, how long, what ends it) --
    def bleed(self, per_second: float, why: str) -> bool:
        """Begins a bleeding of 5 s. A second one while it bleeds: the stronger of the two, and the 5 s begin again
        (OURS; the game would hold two buffs). -> False when it did not begin."""
        world = self.world
        if world is None or per_second <= 0 or self._lies() or "bleed" not in chosen():
            return False
        self._bleed_turn += 1
        turn, self.bleeding = self._bleed_turn, max(per_second, self.bleeding)
        self.bleed_until = world.clock + BLEED_SECONDS
        self.bleeds += 1
        for n in range(1, round(BLEED_SECONDS / BLEED_TICK) + 1):
            world.at(world.clock + n * BLEED_TICK, lambda n=n: self._drip(turn, why, n * BLEED_TICK >= BLEED_SECONDS))
        from . import buffs, red_message                 # ALTA_BUFFS: the game's own sign; the line because the chat is off
        buffs.give("bleed", BLEED_SECONDS)
        red_message.say("You are bleeding. A bandage stops it.")
        log.info("[MEDICAL] bleeding: %g health a second for %g s (%s)", self.bleeding, BLEED_SECONDS, why)
        return True

    def _drip(self, turn: int, why: str, last: bool) -> None:
        if turn != self._bleed_turn or not self.bleeding:
            return
        if self._lies():                                 # down meanwhile: bleeding out is downed.py's
            return self.stop_bleeding("down")
        h = getattr(self.world, "health", None)
        before = h.current if h is not None else 0.0
        left = self.world.hurt(self.bleeding * BLEED_TICK, f"bleeding ({why})", "bleeding")     # BLEED_KIND, said as a word for tests/test_hurt_door.py
        self.bled += max(0.0, before - left) if h is not None else self.bleeding * BLEED_TICK
        if last:
            self.stop_bleeding("it stopped by itself")

    def stop_bleeding(self, why: str = "") -> bool:
        if not self.bleeding:
            return False
        self._bleed_turn += 1
        self.bleeding = 0.0
        from . import buffs
        buffs.take("bleed")
        log.info("[MEDICAL] the bleeding is over%s", f": {why}" if why else "")
        return True

    # -- what the game is told of the body --
    def body_state(self, net: int, state: dict) -> dict:
        """HOOK ds/server.py state_now, after downed.live_state (which sets the walk to 1 again while one is up)."""
        if net == MOVER and state.get("var_members") == MOVER_MEMBERS:
            values = state.get("var_values") or {}
            if "slow" in chosen() and self._bandaging():
                self._slowed = True
                return dict(state, var_values={**values, SPEED_SCALE: SLOW})
            if self._slowed:
                self._slowed = False
                if values.get(SPEED_SCALE) == SLOW:      # nobody set it back meanwhile: READ, the script starts at 1
                    return dict(state, var_values={**values, SPEED_SCALE: 1.0})
            return state
        if net == ANIMATION and state.get("var_members") == ANIMATION_MEMBERS:
            anim = self._anim()
            if "arms" in chosen() and self._bandaging():
                # The word is shown only where began() announced it. Announcing it here would make this very message
                # up to 94 bits longer than the room that was worked out for it before (producer.py: room, then _fit).
                if anim is not None and getattr(anim, "hands_free", False) and self._announced():
                    from .producer import Text
                    return dict(state, var_values={**(state.get("var_values") or {}), HAND_STATE: Text(ARMS_NUMBER)})
                return state                             # the hands are full: body_anim.live_state wrote the weapon's word
            self._announce(False)                        # over: a message that gets shorter than its room is no harm
        return state

    @staticmethod
    def _announced() -> bool:
        from . import producer
        return producer.ANNOUNCED.get(ARMS_NUMBER) == ARMS_WORD

    @staticmethod
    def _announce(yes: bool) -> bool:
        """An announced text is in every message: only while it is in use (as fishing.py does it)."""
        from . import producer
        if not yes:
            if producer.ANNOUNCED.get(ARMS_NUMBER) == ARMS_WORD:
                producer.ANNOUNCED.pop(ARMS_NUMBER, None)
            return False
        return producer.ANNOUNCED.setdefault(ARMS_NUMBER, ARMS_WORD) == ARMS_WORD

    def status(self) -> str:
        words = ", ".join(w for w in KNOWN if w in chosen()) or "nothing"
        bleed = (f"bleeding {self.bleeding:g} a second for {max(0.0, self.bleed_until - self.world.clock):.0f} s more"
                 if self.bleeding and self.world is not None else "not bleeding")
        return (f"Medical ({SWITCH}): {words} switched on; {bleed}; {self.bled:g} health bled, "
                f"{self.stopped} of {self.bleeds} bleedings ended by a bandage.")


# --- the hooks on a Healing ------------------------------------------------------------------------------------------------
def _of(healer) -> "Medical":
    """The Medical of this healer's world: the join's, or one of its own where no server joined (a test of healing.py)."""
    global _now
    if _now is not None and _now.world is healer.world:
        return _now
    own = getattr(healer, "_medical", None)
    if own is None:
        own = healer._medical = Medical(None, healer.world)
    return own


def _safely(what: str, do, *args) -> None:
    try:
        do(*args)
    except Exception as ex:  # noqa: BLE001 - healing comes first
        log.error("[MEDICAL] %s failed: %s: %s", what, type(ex).__name__, ex)


def attach(healer) -> None:
    """HOOK healing.Healing.__init__: three hook lists on this healer. With the switch off each of them only passes the
    call on. Never raises."""
    try:
        from . import hooks

        def use(go, bag, slot, entity, key):
            said = go(bag, slot, entity, key)            # raises healing.No: then nothing began
            if chosen():
                _safely("the beginning", _of(healer).began, key)
            return said

        def stop(go, why=""):
            key = healer.busy
            out = go(why)
            if out and key:
                _safely("the breaking off", _of(healer).ended, key, False)
            return out

        def done(go, turn, bag, slot, entity, key):
            mine = turn == healer._turn and healer.busy == key
            before = healer.used.get(key, 0)
            out = go(turn, bag, slot, entity, key)
            if mine:
                _safely("the end", _of(healer).ended, key, healer.used.get(key, 0) > before)
            return out

        # 10 on each: the only hook there is on a Healing. Around: `began` must come after the checks of use() passed,
        # `ended` after the stack went down and the healing was planned.
        hooks.on(healer, "use").add(use, order=10, name="medical", kind="around", replace=True)
        hooks.on(healer, "stop").add(stop, order=10, name="medical", kind="around", replace=True)
        hooks.on(healer, "_done").add(done, order=10, name="medical", kind="around", replace=True)
    except Exception as ex:  # noqa: BLE001
        log.error("[MEDICAL] not joined to the healing: %s: %s", type(ex).__name__, ex)


def heal_seconds(world, seconds: float) -> float:
    """HOOK healing.Healing._done: over how long a bandage's health comes. READ DR_Component_Health Proxy5 [1]:
    ModifiedDuration = Duration / HealthRegenStatMulti for an amount above 0; [21]: that is 1 + the stat
    HealthRegenRateMulti, which a meal gives (survival.regen_multi). The same number while the word is off."""
    if "regen" not in chosen():
        return seconds
    try:
        survival = getattr(getattr(world, "_gameplay", None), "survival", None)
        multi = float(survival.regen_multi()) if survival is not None else 1.0
        return seconds / multi if multi > 0 else seconds
    except Exception as ex:  # noqa: BLE001
        log.error("[MEDICAL] the meal was not reckoned: %s: %s", type(ex).__name__, ex)
        return seconds


# --- the server's side -----------------------------------------------------------------------------------------------------
def joined(server) -> "Medical | None":
    """HOOK ds/server.py _join_progress: one for this join. Never raises."""
    global _now
    try:
        Medical._announce(False)
        _now = Medical(server)
        wrong = unknown()
        if wrong:
            log.warning("[MEDICAL] %s does not know: %s (it knows %s)", SWITCH, ", ".join(wrong), ", ".join(KNOWN))
        if chosen():
            log.info("[MEDICAL] switched on: %s", ", ".join(w for w in KNOWN if w in chosen()))
        moves = getattr(server, "item_moves", None)
        healer = getattr(moves, "healing", None)
        if healer is not None:                           # a healer kept from before this join
            attach(healer)
        return _now
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.error("[MEDICAL] off: %s: %s", type(ex).__name__, ex)
        _now = None
        return None


def now() -> "Medical | None":
    return _now


def slowed(server) -> float:
    """How many times its pace this server's game was told to walk: SLOW, or 1.0. run_anim.true_pace asks."""
    return SLOW if _now is not None and _now.server is server and _now._slowed else 1.0


def body_state(net: int, state: dict) -> dict:
    """HOOK ds/server.py state_now, last of all. The same state while `slow` and `arms` are off. Never raises.
    Not named live_state: that is the name of a hook of panels.py, and this file is no window (window_registry.py)."""
    if _now is None or net not in (MOVER, ANIMATION):
        return state
    try:
        return _now.body_state(net, state)
    except Exception as ex:  # noqa: BLE001
        log.error("[MEDICAL] the body's state was left as it was: %s: %s", type(ex).__name__, ex)
        return state


def command(server, rest: str) -> str:
    """/medical: what is on and how it stands; /medical bleed 10: bleed 10 a second for 5 s; /medical stop: it ends."""
    m = _now
    if m is None or (server is not None and m.server is not server):
        return f"The medical parts are not there for this game ({SWITCH})."
    words = rest.lower().split()
    if not words:
        moves = getattr(server, "item_moves", None)
        healer = getattr(moves, "healing", None)
        return m.status() + (" " + healer.status() if healer is not None else "")
    if words[0] == "stop":
        return "The bleeding is over." if m.stop_bleeding("the command") else "You are not bleeding."
    if words[0] != "bleed":
        return "Write /medical, /medical bleed 10 or /medical stop."
    if "bleed" not in chosen():
        return f"Bleeding is switched off ({SWITCH}=bleed)."
    try:
        rate = float(words[1]) if len(words) > 1 else BLEED_RATE
    except ValueError:
        return "Say how much health a second, like /medical bleed 10."
    if not 0 < rate <= BLEED_MOST:
        return f"From above 0 to {BLEED_MOST:g} health a second."
    return (f"You bleed {rate:g} health a second for {BLEED_SECONDS:g} seconds. A bandage ends it."
            if m.bleed(rate, "the command /medical") else "You cannot bleed now.")
