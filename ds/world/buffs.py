"""The signs of buffs and ailments on the HUD, with their time, and the food ring's look during a meal. Switch: ALTA_BUFFS=1
(all of them) or words: food, fire, hunger, injury, awake, bleed. Off: nothing is sent, the bytes are the same as before.

How the game does it (READ, emulator_out/swarm4/game-side/reader/out/):
  DR_Buff.txt         every buff is a thing of its own in the world. Its recipe (DCR_Buff_...) brings picture and name, its
                      script 1097 says whose it is, which one of its kind, and TimeRemaining, a number that counts by itself.
  DR_BuffManager.txt  script 61 on the player's body has the list Buffs. The HUD (279, state 61) calls its procedure ShowBuffUI:
                      part 1522, which makes one copy of part 1849 for each different buff; that one draws the widget WBP_Buff.
  DR_Hunger.txt       the meal's buff is BuffFromMeal. With it HungerState is 0 and the food ring shows the meal's time.
THE CAUSE that nothing was shown: script 61 and its parts were never sent and no buff was ever a thing.
As everywhere on the body the server says the outcome of conditions, the copies and the variables; the game draws.

Which signs, and what gives them here:
  food    "Hearty Food", 30 min (READ DCR_Buff_GoodFood): bone broth, jerky, cooked fish, cooked vegetables, hearty stock. The
          same sign stands for a cooked meal (OURS: the real meal buff is made inside the food's own recipe, without a picture).
  fire    "Cozy Fire" within 4 m of a burning campfire (READ DR_Campfire state 29, RadiusOfEffect 400). No time.
          Sitting at a fire, which would bank time, is not in this server.
  hunger  "Hungry" below 15, "Starving" at 0. The two recipes are in the game and in the wiki; the script of this build has
          both as constants and no longer hands them out (READ DR_Hunger), so showing them is OURS.
  injury  "Injury", 5 min after a fall (READ DCR_Buff_MinorInjury): from health.injury (ds/world/death.py), when it is there.
  awake   "Recently Resurrected", 10 s after getting up (READ DCR_Buff_RecentlyResurrected).
  bleed   "Bleeding", 5 s (READ DCR_Debuff_BleedDoT_Base): nothing in this server makes anybody bleed yet; only buffs.give().
Another module gives a sign with buffs.give("bleed", 5) and takes it away with buffs.take("bleed"). Chat: /buff.

No warmth or cold: none was found for a player in the scripts that were read. The upright fire bar of older videos was "wellbeing"
(READ DR_Player_Wellbeing.txt state 3): it looks for a child StatusBarWellbeing, which neither WBP_Stats nor WBP_StatusBars has.
Comfort has a script (DR_Player_Comfort, 1102) and a bar of its own, WBP_Stats_Comfort, for the build menu only (READ, its
Proxy3 states 0 to 2). NOT TRIED here: comfort() only adds up the numbers for /buff.
SEEN in hidden runs: Injury, Hungry, Bleeding, Hearty Food (024741), Starving (025915), a sign that runs out while the others
stay and Recently Resurrected (031550), Cozy Fire, and all of it after a second join (032323).
Entities 9400 to 9439. A buff is named on the body only when the game has been sent it; its thing stays for the next time (at most seven of them)."""
from __future__ import annotations

import logging
import math
import os

from .party_frame import copies, differs, shape_of
from .. import switches

log = logging.getLogger("ds.buffs")

SWITCH = "ALTA_BUFFS"
ENTITIES = range(9400, 9440)
HUD, HUD_MAIN = 279, 33                                  # the script, and its state that makes the whole HUD
MANAGER, SHOW, ONE, BUFF, HUNGER = 61, 1522, 1849, 1097, 625
SHOW_NODES, SHOW_EACH = 2, 1
ON_BODY, SHOW_AT, ONES = 1920, 1921, 1922                # instance numbers (party_frame.py has 1910 and 1911)
BUFFS = 0                                                # of 61
WIDGET = 0                                               # of 1522
SIGN, EFFECTS, WHICH, COUNT = 2, 3, 5, 6                 # of 1849: its widget, the line in its tooltip, the buff, how many
CALLED, LINKED, RUNS = 1 << 0, 1 << 0, 1 << 1            # the procedure; a copy; its condition "the buff is active"
LEFT, CATEGORY, WHOSE = 3, 4, 5                          # of 1097 as Remote
TELLS = 1 << 9                                           # "Implement Out IBuff"
HUNGER_FED, MEAL_BUFF, HUNGER_STATE = 1 << 1, 9, 18      # of 625
STRUCT, ENTITY_LIST, NUMBER = "14d394fa0", "14d3f93d0", "14d447968"
SHAPES = {MANAGER: (2, 3, {BUFFS: (16, ENTITY_LIST)}), SHOW: (1, 2, {WIDGET: (12, STRUCT)}),
          ONE: (7, 6, {SIGN: (12, STRUCT), EFFECTS: (12, STRUCT), WHICH: (4, STRUCT), COUNT: (4, NUMBER)})}
SHAPES_BUFF = {BUFF: (7, 18, {LEFT: (16, STRUCT), CATEGORY: (8, STRUCT), WHOSE: (4, STRUCT)})}
SHAPES_HUNGER = {HUNGER: (24, 56, {MEAL_BUFF: (4, STRUCT), HUNGER_STATE: (4, NUMBER)})}

ROOT = "/Game/Alta/Gameplay/Systems/Buffs/DR_Buff.DR_Buff"
FOLDER = "/Game/Alta/Gameplay/"
# sign -> (the word that switches it on, recipe, its Guid, how long by itself in seconds (0: until taken), what it is called)
SIGNS = {
    "food": ("food", "WorldObjects/Items/Food/DCR_Buff_GoodFood", "d4012656f7ed894b81f47f1af0853a63", 1800.0, "Hearty Food"),
    "fire": ("fire", "Systems/Comfort/SpecialComfortSources/DCR_Buff_CozyFire", "97eefa5bec6c0249a57d28295f024b68", 0.0, "Cozy Fire"),
    "awake": ("awake", "Systems/Injuries/DCR_Buff_RecentlyResurrected", "df63a6c61b5c9c4ca0486ad756dbeeb5", 10.0, "Recently Resurrected"),
    "injury": ("injury", "Systems/Injuries/DCR_Buff_MinorInjury", "ccdba68dfd6c1d47b614ee508a595bc9", 300.0, "Injury"),
    "hungry": ("hunger", "Systems/Hunger/DCR_Buff_Hungry", "742ab1d5be1c8f419058e4247ac6788d", 0.0, "Hungry"),
    "starving": ("hunger", "Systems/Hunger/DCR_Buff_Starving", "fc4bf6412bf1714698cf728a2b265210", 0.0, "Starving"),
    "bleed": ("bleed", "AI/Common/CombatEffects/DCR_Debuff_BleedDoT_Base", "8ad6fbea4826524f8332d5b07b5eca61", 5.0, "Bleeding"),
}
ORDER = tuple(SIGNS)                                     # each has its own copy number on the body
OWN, MORE_ONES = len(ORDER), 21150                       # those of this file; the copies of the signs others add (one_of)
WORDS = frozenset(row[0] for row in SIGNS.values())
FOOD_CATEGORY = 5330                                     # STUI_BuffExclusiveCategory_FoodBuff
# READ all_DCR.txt: BuffOnConsumption is DCR_Buff_GoodFood
HEARTY = frozenset(("cooked_food_bone_broth", "cooked_food_cooked_fish", "cooked_food_cooked_vegetable", "cooked_food_jerky",
                    "cooked_food_hearty_broth"))
FIRE_NEAR = 400.0                                        # READ all_DCR.txt line 39562
COMFORT = {"fire": 20.0, "food": 10.0}                   # READ StatsIn of the two
INJURY_COMFORT = -0.2                                    # READ DCR_Buff_MinorInjury, of all comfort
LOOK, GAP = 0.5, 0.4                                     # OURS, seconds: how often it looks; between a thing and its name
OFF_BY = 2.0                                             # OURS: the time is told again when it is so many seconds other than told
EMPTY_ROOM, COPY_ROOM = 577, 850                        # bits in a telling of the body: with no sign, and for each (MEASURED)
RECORD_ROOM = 260                                        # bits a buff takes in a message without script data (MEASURED 253)
_now: "Buffs | None" = None
_fit: dict = {}


def one_of(sign: str) -> int:
    """The instance number of this sign's copy on the body. The seven of this file have 1922 to 1928; signs that others add (rest.py) have
    21150 on: 1929 to 1933 ran into learn_window.py (1930 to 1932), and two scripts with one number are one too many."""
    at = ORDER.index(sign)
    return ONES + at if at < OWN else MORE_ONES + at - OWN


def chosen(text: str | None = None) -> frozenset:
    words = {w.strip().lower() for w in (switches.text(SWITCH) if text is None else text).split(",") if w.strip()}
    if words & {"1", "on", "yes", "true"}:
        return WORDS
    return frozenset(words & WORDS)


def fits() -> str:
    if "why" not in _fit:
        _fit["why"] = differs(SHAPES) or differs(SHAPES_BUFF, 0)
        _fit["hunger"] = differs(SHAPES_HUNGER)
    return _fit["why"]


def recipe_of(sign: str):
    from . import spawns
    _word, path, guid, _seconds, _name = SIGNS[sign]
    return spawns.Recipe("sign_" + sign, "prop", f"{FOLDER}{path}.{path.rsplit('/', 1)[-1]}", ROOT, guid)


class Sign:
    """One buff that is a thing in the world."""

    def __init__(self, name: str, number: int, until: float | None, appear: int) -> None:
        self.name, self.number, self.until, self.appear = name, number, until, appear
        self.version, self.at, self.named, self.gone = 0, None, False, False


class Buffs:
    def __init__(self, server=None, world=None, body: int = 3, changed=None) -> None:
        self.server = server
        self.world = world if world is not None else server.world
        self.body, self.changed = body, changed or (lambda: None)
        self.words = chosen()
        self._game = getattr(self.world, "things", None)         # sim.new_game makes a new one: then this join is over
        self.given: dict[str, float | None] = {}                 # sign -> the clock at which it ends, None: until taken
        self.signs: dict[str, Sign] = {}
        self._lay = False                                        # the player lay at 0 health at the last look
        self.slots: list = []                                    # signs that had a copy on the body once, see parts()
        self._warned: set = set()

    # -- what the player has --
    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def give(self, name: str, seconds: float | None = None) -> bool:
        """The sign `name` for so many seconds (None: as long as the game's own recipe says; 0: until take())."""
        if name not in SIGNS or SIGNS[name][0] not in self.words:
            return False
        seconds = SIGNS[name][3] if seconds is None else float(seconds)
        self.given[name] = self.world.clock + seconds if seconds > 0 else None
        return True

    def take(self, name: str) -> bool:
        return self.given.pop(name, self) is not self

    def _survival(self):
        return getattr(getattr(self.server, "gameplay", None), "survival", None) or getattr(self.server, "survival", None)

    def by_fire(self) -> bool:
        """READ DR_Campfire states 28 to 30: a campfire that stands and burns, and the player within 4 metres."""
        player = getattr(self.world, "player", None)
        if player is None:
            return False
        from . import stations as fuel
        stations = getattr(getattr(self.server, "trade", None), "stations", None) if fuel.wanted() else None  # else none needs fuel
        up = getattr(getattr(getattr(self.server, "trade", None), "placing", None), "up", None) or {}    # what the player put up
        for number, thing in list(self.world.things.items()):
            if "campfire" in up.get(number, thing.key) and math.dist(thing.place, player.position) <= FIRE_NEAR:
                if callable(getattr(stations, "speed", None)) and not stations.speed(number):
                    continue                                     # it is out
                return True
        return False

    def wanted(self) -> dict:
        """{sign: the clock at which it ends, or None} of all the player has now."""
        clock = self.world.clock
        for name in [n for n, until in self.given.items() if until is not None and until <= clock]:
            del self.given[name]
        out = {}
        survival = self._survival()
        if survival is not None and survival.meal and survival.meal_left > 0:
            out["food"] = clock + survival.meal_left
        state = getattr(getattr(survival, "hunger", None), "state", 0)
        if state in (2, 3):
            out["hungry" if state == 2 else "starving"] = None
        left = getattr(getattr(getattr(self.server, "health", None), "injury", None), "left", None)
        if callable(left) and left() > 0:
            out["injury"] = clock + left()
        if "fire" in self.words and self.by_fire():
            out["fire"] = None
        out = {n: u for n, u in out.items() if SIGNS[n][0] in self.words}
        return {**self.given, **out}

    def heard(self, what: str, facts: dict) -> None:
        if what != "eat":
            return
        if facts.get("item") in HEARTY:
            self.give("food")
            return
        from . import survival
        eaten = survival.food(facts.get("item") or "")
        if eaten is not None and eaten.meal:
            self.take("food")                            # one food buff at a time, the new one replaces (READ DR_MealBuff [0])

    def comfort(self, names=None) -> float:
        """The comfort of what is on the player now: the buffs' own numbers and the meal's, READ. Clothes and furniture are not in it."""
        from . import rest
        if rest.now() is not None:                       # ALTA_REST: with the home, the bed, the horse and the limits
            return rest.now().comfort()
        names = self.wanted() if names is None else names
        survival = self._survival()
        meal = bool(survival is not None and survival.meal)
        total = sum(COMFORT.get(n, 0.0) for n in names if not (n == "food" and meal))
        total += float(getattr(survival, "meal_comfort", 0.0) or 0.0) if meal else 0.0
        return total * (1.0 + INJURY_COMFORT) if "injury" in names else total

    def status(self) -> str:
        have, clock = self.wanted(), self.world.clock
        said = [SIGNS[n][4] + ("" if u is None else f" {max(0, u - clock) / 60:.0f} min" if u - clock >= 90 else f" {max(0, u - clock):.0f} s")
                for n, u in have.items()]
        return f"{', '.join(said) or 'No buffs and no ailments'}. Comfort {self.comfort(have):+.0f}."

    # -- the things --
    def _delivered(self, sign: Sign) -> bool:
        prod = self.world.producer
        e = prod.entities.get(sign.number)
        return e is not None and not e.leaving and sign.number in prod._shown and sign.number in prod._data_frame

    def look(self) -> None:
        """Twice a second: brings the things in the world and the names on the body to what the player has."""
        if not self.here():
            return
        try:
            self._look()
        except Exception as ex:  # noqa: BLE001 - said once: the player comes first
            if str(ex) not in self._warned:
                self._warned.add(str(ex))
                log.warning("[BUFFS] a look failed: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)

    def _look(self) -> None:
        clock, moved = self.world.clock, False
        lies = getattr(getattr(self.server, "health", None), "current", 1.0) <= 0
        if self._lay and not lies:
            self.give("awake")
        self._lay = lies
        want = self.wanted()
        for name, until in want.items():
            sign = self.signs.get(name)
            if sign is None:
                try:
                    self._add(name, until)
                except Exception as ex:  # noqa: BLE001 - one sign that cannot be made does not take the others with it
                    if name not in self._warned:
                        self._warned.add(name)
                        log.warning("[BUFFS] %s is left out: %s: %s", name, type(ex).__name__, ex)
                continue
            if (until is None) != (sign.until is None) or (until is not None and abs(until - sign.until) > OFF_BY):
                sign.until, sign.version = until, sign.version + 1       # its script data goes again, with the new time
            if sign.gone:                                # its thing is still there: it is only named again
                sign.gone, sign.at = False, None
        for name, sign in list(self.signs.items()):
            if name not in want and not sign.gone:
                sign.gone, sign.at = True, clock + GAP
                moved |= sign.named
                sign.named = False                       # the body names it no more
            elif sign.gone and sign.at is not None and clock >= sign.at:
                sign.at, moved = None, True              # see parts(): the others come back with one more telling
            elif not sign.gone and not sign.named and self._delivered(sign):
                if sign.at is None:
                    sign.at = clock + GAP
                elif clock >= sign.at:
                    sign.named = moved = True
                    if name not in self.slots:
                        self.slots.append(name)
                    log.info("[BUFFS] on: %s", SIGNS[name][4])
        if moved:
            self.changed()

    def _room(self, bits: int) -> None:
        if getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits -= bits

    def _add(self, name: str, until: float | None) -> None:
        from . import producer
        prod = self.world.producer
        number = next((n for n in ENTITIES if n not in prod.entities), None)
        if number is None:
            raise ValueError("no number is free for one more buff")
        sign = Sign(name, number, until, max(1, prod.frame_index + 1))
        producer.try_out([self.entity(sign)])            # a fault shows here, not in a message
        prod.add_entity(self.entity(sign))
        self._room(RECORD_ROOM + COPY_ROOM)
        self.signs[name] = sign

    def entity(self, sign: Sign):
        """The buff as a thing: its recipe by Guid (that brings picture, name and colour) and script 1097 as Remote."""
        from . import producer, spawns
        from .chaser import Chaser
        from .inventory import AssetRef, EntityRef
        recipe = recipe_of(sign.name)
        row = spawns.guid_row(recipe)
        interfaces = spawns.interface_count(recipe.guid_bytes)
        if row is None or not interfaces:
            raise ValueError(f"the recipe of {sign.name} is not in the game's saved tables")
        e = producer.Entity(entity_id=sign.number, archetype="DR_Buff", sync_mode=producer.DS_SYNC_REMOTE, appear_frame=sign.appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            recipe.recipe_asset, frame_offset=max(0, frame - sign.appear), guid=recipe.guid_bytes)
        sent, told = producer.SentOnce(), [sign.version]

        def ds_data(frame):
            if not sent.due(frame) and told[0] == sign.version:
                return None
            sent.note(frame)
            told[0] = sign.version
            values = {WHOSE: EntityRef(self.body)}
            if sign.until is not None:
                values[LEFT] = Chaser.towards(max(1, frame), max(0.0, round(sign.until - self.world.clock, 2)), 1.0, 0.0)
            if sign.name == "food":
                values[CATEGORY] = AssetRef(FOOD_CATEGORY)
            return spawns.encode_ds_data([{"id": 1, "script": BUFF, "entry": 0, "interfaces": interfaces,
                                           "state": dict(shape_of(BUFF, 0), branch_value=TELLS, var_values=values)}],
                                         producer.DS_SYNC_REMOTE, 0, *row)

        def lost(alone=False):
            sent.first = sent.last = None                # each telling is the whole of it
        e.ds_data, e.ds_lost = ds_data, lost
        return e

    # -- the body --
    def named(self) -> list:
        """The signs the body may name now, in the order of ORDER."""
        entities = self.world.producer.entities
        return [s for n in ORDER for s in [self.signs.get(n)]
                if s is not None and s.named and s.number in entities and not entities[s.number].leaving]

    def parts(self, instances: list, entity: int) -> list:
        """A sign that is over keeps its copy, with its condition "the buff is active" off, and its thing stays in the world for
        the next time. SEEN, runs 025915 and 030821, picture b: when Hungry ran out and its thing left the world, the other
        signs went from the screen too, until the body's scripts were told again. So nothing leaves, and _look tells the body
        once more a moment after a sign is over."""
        from .inventory import EntityRef, ListOf
        from .producer import NodeHandle
        have = {row[1]: row[0] for row in instances}
        if HUD not in have or MANAGER in have:
            return instances
        shown = self.named()
        slots = [n for n in ORDER if n in self.slots]
        refs = [EntityRef(s.number) for s in shown]
        out = list(instances)
        meal = next((s for s in shown if s.name == "food"), None)
        survival = self._survival()
        if meal is not None and HUNGER in have and not _fit.get("hunger") and survival is not None and survival.meal:
            for k, (i, net, state) in enumerate(out):
                if net == HUNGER and (state.get("var_values") or {}).get(HUNGER_STATE):      # the food ring is on (hud_status.py)
                    values = {**state["var_values"], MEAL_BUFF: EntityRef(meal.number)}
                    values.pop(HUNGER_STATE)             # 0, the start value: a meal
                    out[k] = (i, net, dict(state, branch_value=state.get("branch_value", 0) | HUNGER_FED, var_values=values))
        out.append((ON_BODY, MANAGER, dict(shape_of(MANAGER), branch_value=0, var_values={BUFFS: ListOf(*refs)} if refs else {})))
        out.append((SHOW_AT, SHOW, dict(
            shape_of(SHOW), link=(entity, (entity, have[HUD]), (entity, ON_BODY)), branch_value=CALLED,
            var_values={WIDGET: NodeHandle(entity, have[HUD], HUD_MAIN)}, nodes=SHOW_NODES,
            custom_data={SHOW_EACH: copies([(one_of(n), recipe_of(n).dcr_asset) for n in slots])})))
        number = {s.name: s.number for s in shown}
        for name in slots:
            own, values = one_of(name), {}
            if name in number:
                values = {SIGN: NodeHandle(entity, own, 4), EFFECTS: NodeHandle(entity, own, 5), WHICH: EntityRef(number[name]), COUNT: 1.0}
            out.append((own, ONE, dict(shape_of(ONE), parent=SHOW_AT, var_values=values,
                                       branch_value=LINKED | (RUNS if values else 0))))
        return sorted(out, key=lambda row: row[0])


# ---- the hooks ---------------------------------------------------------------------------------------------------
def joined(server=None, world=None, body: int | None = None, changed=None) -> "Buffs | None":
    """Once for each join. HOOK: ds/server.py, _join_windows. Never raises."""
    global _now
    from . import events
    if _now is not None:
        events.forget(_now.heard)
    _now = None
    if not chosen():
        return None
    try:
        why = fits()
        if why:
            log.warning("[BUFFS] %s is left out: %s", SWITCH, why)
            return None
        body = body or getattr(server, "body_entity_id", None) or 3
        _now = Buffs(server, world, body, changed or getattr(getattr(server, "panels", None), "_changed", None))
        prod = getattr(_now.world, "producer", None)
        for number in [n for n in ENTITIES if prod is not None and n in prod.entities]:
            prod.remove_entity(number)                   # of the join before, in a world that is kept
        events.listen(_now.heard, "eat")
        _now._room(EMPTY_ROOM)
        _now.world.at(_now.world.clock + LOOK, _now.look)
        log.info("[BUFFS] on: %s", ", ".join(sorted(_now.words)))
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[BUFFS] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def give(name: str, seconds: float | None = None) -> bool:
    """For other modules: show this sign. False when the switch is off. Never raises."""
    return _now is not None and _now.give(name, seconds)


def take(name: str) -> bool:
    return _now is not None and _now.take(name)


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the manager and the signs among them. The same list without the switch.
    HOOK: ds/server.py, wire_instances. Never raises."""
    if _now is None or not _now.here():
        return instances
    try:
        return _now.parts(instances, entity)
    except Exception as ex:  # noqa: BLE001
        log.error("[BUFFS] the signs could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def command(rest: str) -> str:
    """/buff: what is on; /buff bleed 5: shows that sign; /buff off: takes the given ones away."""
    if _now is None:
        return f"The signs of buffs are off ({SWITCH}=1)."
    words = rest.lower().split()
    if not words:
        return _now.status()
    if words[0] == "off":
        _now.given.clear()
        return "The signs you gave are gone."
    if words[0] not in SIGNS:
        return "There are: " + ", ".join(SIGNS) + "."
    try:
        seconds = float(words[1]) if len(words) > 1 else None
    except ValueError:
        return "Say how many seconds, like /buff bleed 5."
    if seconds is not None and not 0 <= seconds <= 86400:
        return "From 0 (until /buff off) to 86400 seconds."
    return f"{SIGNS[words[0]][4]} is on." if _now.give(words[0], seconds) else f"{words[0]} is not switched on ({SWITCH})."
