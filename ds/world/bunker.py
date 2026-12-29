"""The Doomsday Bunker, the game's one mission, as rules (ALTA_BUNKER=1). Off without it: nothing here runs, nothing is sent.

  ALTA_BUNKER=1         on. Needs ALTA_OUTPOSTS, ALTA_TOWNSFOLK, ALTA_TOWN_CHESTS (the strongholds), ALTA_LOOT and ALTA_REWARDS
  ALTA_BUNKER_HOLD=120  seconds a charge has to be held (for a short test run)
  ALTA_BUNKER_MEN=4     5: the Sangre Elite themselves, pistol and carbine (the two with a number in the game's dictionary). NEVER SENT,
                        so off. Their scripts are those of the men of danger 4, only the recipe is another (tests/test_bunker.py). READ of
                        their recipes: 90 % less damage taken (combat.LESS, ALTA_TIERS) and 60 % more dealt (bandits.ELITE): a revolver
                        128, a repeater 160 near by. They LOOK like men of danger 4: parts of their own clothes have no number
  ALTA_BUNKER_BLAST=0   1: the bang of dynamite at the end. This use NEVER SENT, so off

"reader" = emulator_out/swarm4/game-side/reader/out. READ there: DR_MIssion_Dungeon, DR_Dungeons_Intel, DR_Dungeons_POI,
DR_Dungeons_Objective_Dynamite, DR_Dungeons_Plunger, DCR_Vignette_Event_InvasionDungeon.

THE MISSION (READ)
  0 Gather Intel                 3 pieces, 5 seconds each, at strongholds whose guards are dead; a stronghold gives one, once
  1 Go to the Doomsday Bunker    at least 250 m from the player, danger 1 to 4; there within 100 m of it; from here on 48 hours
  2 Plant explosives inside      5 seconds a charge, then it is held for 2 minutes. After 5 s come 3 or 4 men, again every 35 to 40 s.
                                 More men than players within 10 m of it take it in 10 s; more players win it back at half the speed.
                                 A War Chest opens when its charge has held. Who starts may fall 4 times and not go out
  3 Trigger the detonator        outside
  4 the reward                   500 gold coins and a recipe by post; the place goes 60 s after the player left; then all begins anew
There is no key, no level asked for and no boss: the files have none.

WHERE THE INSIDE IS (READ): in the same world, dug below the entrance by the game itself from a seed; one rides down with a lift. No
other map and no travel. This server has never sent a mine's ground and knows no floor or wall under the earth, so THE FIGHT IS AT THE
ENTRANCE, in the open. That is OURS.
Also OURS: three charges (the game counts those in the rooms it made); one at a time; the intel of danger 4 (the game: invaded strongholds,
danger 5, which are not here); at most MOST_MEN at once (the game: 9 or 10; a message has no room); that one man takes a
charge as fast as three (the game's curve: ALTA_GAME_NUMBERS=bunker_taking); the War Chest comes when the charge has held instead of standing there locked; the seconds one may be
away (the game wakes the fallen inside); the 48 hours run only while somebody plays; no place found is tried again (the game: failed).
What stands there are things the game was sent before: supply and ammo boxes, the Stronghold Chest's look, men of danger 4."""
from __future__ import annotations

import logging
import math
import os
import random
from dataclasses import replace

from . import events, loot as loot_
from .. import switches

log = logging.getLogger("ds.bunker")

SWITCH, PART, NAME = "ALTA_BUNKER", "bunker", "Doomsday Bunker"
INTEL, CHARGES, FALLS = 3, 3, 4                          # READ, OURS, READ
SETS, HOLDS, WAKE = 5.0, 120.0, 5.0                      # READ: seconds to take intel or set a charge, to hold it, until the first men
WAVE, AGAIN = (3, 4), (35.0, 40.0)                       # READ
COMES_FROM = 3_000.0                                     # READ
NEAR, LOW, HIGH = 1_000.0, -100.0, 800.0                 # READ: who counts at a charge
TAKEN, WON_BACK = 10.0, 5.0                              # READ: seconds
FOUND = 10_000.0                                         # READ
LIMIT = 172_800.0                                        # READ
AWAY = 25_000.0                                          # READ
CLEANS = 60.0                                            # READ
TRIES = 100                                              # READ
FARTHEST = 100_000.0                                     # OURS
MOST_MEN = 6                                             # OURS
INTEL_TIER = 4                                           # OURS
RING, OUTSIDE, LEVEL = 700.0, 2_500.0, 400.0             # OURS: the charges round the middle, the detonator, uneven by so much
SHOW, HIDE = 10_000.0, 13_000.0                          # OURS: the bunker's things
INTEL_SHOW, INTEL_HIDE = 5_000.0, 6_500.0                # OURS, as the settlements' chests
OUT, MAY_BE_OUT, AFTER_FALL = 6_000.0, 60.0, 150.0       # OURS: so far is out, for so long, and after waking up somewhere else
STAYS = 350.0                                            # OURS: who sets a charge does not go farther
SPARE = 4_000                                            # OURS: bits kept free of animals while it stands (as outpost_defence.py)
CLEAR = 150.0                                            # a box is solid: none comes where the player stands
RETRY = 5.0
LOOK_CHARGE, LOOK_INTEL, LOOK_PLUNGER, LOOK_CHEST = "chest_ammo_crate", "chest_supply_box", "chest_supply_box", "poi_main_chest"      # SEEN
WAR_CHEST, REWARD = "LootTable_LootContainer_InvasionDungeon_MainChest", "MissionReward_InvasionDungeon"      # READ
STAY = "Stay close to it until it is done"               # the one banner: out there no page and no prompt can say it
_now: "Bunker | None" = None


def enabled() -> bool:
    return switches.on(SWITCH, other=True)


def _number(name: str, usual: float) -> float:
    try:
        value = switches.number(name, usual)
    except ValueError:
        return usual
    return value if math.isfinite(value) and value > 0 else usual


def men() -> tuple:
    if _number("ALTA_BUNKER_MEN", 4) == 5:               # the two whose recipes the game has a number for
        return "bandit_pistol_t5", "bandit_carbine_t5"
    from .encounters import MEN
    return MEN[4]


def reward(rng: random.Random) -> dict:
    """The game's own table, in the form of rewards.py."""
    out: dict = {"money": {}, "items": []}
    for key, count in loot_.roll(REWARD, rng, 5, {}).items():
        if key == "coins_gold":
            out["money"]["coins"] = float(count)
        else:
            out["items"].append([key, float(count)])
    return out


class Charge:
    def __init__(self, at: tuple) -> None:
        self.at = tuple(at)
        self.number: int | None = None
        self.since = None                                # seconds it is held; None: not set
        self.taken = 0.0                                 # 0 to 1
        self.trend = 0.0, 0                              # for world_plaque.py: how fast it is taken, a second; how many stand there
        self.held = False
        self.chest: int | None = None
        self.box = None                                  # its War Chest, kept from the first opening on
        self.empty = False


class Bunker:
    """A manager of life.Life."""

    def __init__(self, world, loot, rng: random.Random | None = None) -> None:
        self.world, self.loot, self.rng = world, loot, rng or random.Random()
        self.server = None
        self.ready = False                               # what was saved is read once
        self.used: list[str] = []                        # strongholds that gave their intel
        self.intel: dict[str, int] = {}                  # stronghold -> the number of its box
        self.owed: dict | None = None                    # a reward that could not be written yet
        self.last = None                                 # life_clock of the last look
        self.not_before, self.spare, self.full = 0.0, False, 0.0
        self._clear()

    def _clear(self) -> None:
        self.stage, self.credits = 0, 0
        self.middle: tuple | None = None
        self.outside: tuple | None = None
        self.charges: list[Charge] = []
        self.elapsed, self.falls, self.result = 0.0, 0, ""
        self.started = False                             # the first charge was set: nobody goes out any more
        self.out, self.may_be_out, self.gone = 0.0, MAY_BE_OUT, 0.0
        self.men: list[int] = []
        self.wave_in = 0.0
        self.plunger: int | None = None
        self.work: list | None = None                    # [what, its place, seconds left, what to do then]
        self.down = False

    # -- small things --
    def _me(self) -> tuple:
        return self.world.player.position

    def _is_down(self) -> bool:
        health = self.world.health
        return health.current <= 0 or bool(getattr(health, "down", False))

    def _say(self, text: str, banner: str | None = None) -> None:
        log.info("[BUNKER] %s", text)
        lines = getattr(getattr(getattr(self.server, "panels", None), "chat", None), "lines", None)
        if lines is not None:
            lines.append(text)
        if banner:
            from . import hud_status
            hud_status.hint(banner)

    def _tell(self, state: str) -> None:
        events.tell("mission", name=NAME, state=state, stage=self.stage)
        from . import progress_save
        register = progress_save.world_register(self.server)
        if register is not None:
            register.save()                              # at the end of this step, with the backpack and the letters

    def _box(self, kind: str, name: str, place: tuple, press, yaw: float = 0.0) -> int | None:
        """A box that is a button: `press()` does it and gives the sentence. None: there is no room now."""
        try:
            number = self.loot.add_box(kind, place, yaw)
        except Exception as ex:  # noqa: BLE001 - no room in the message: tried again
            self.not_before = self._clock() + RETRY
            self.full = self.not_before + 1.0
            log.info("[BUNKER] %s cannot be there yet: %s: %s", name, type(ex).__name__, ex)
            return None
        box = self.loot.boxes[number]
        box.name, box.locked, box.of_camp = name, press, True      # of_camp: local_world.py does not save it
        return number

    def _clock(self) -> float:
        return getattr(self.world, "life_clock", self.world.clock)

    def _away(self, number: int | None) -> None:
        if number is not None:
            self.loot.boxes.pop(number, None)
            self.world.remove_thing(number)

    def _free(self, place: tuple) -> bool:
        me = self._me()
        return self._clock() >= self.not_before and not (math.dist(place[:2], me[:2]) < CLEAR and abs(place[2] - me[2]) < 200.0)

    def _stands(self, number: int | None) -> bool:
        return number is not None and number in self.world.things

    # -- every look --
    def step(self, clock: float, x: float, y: float) -> None:
        dt = 0.0 if self.last is None else min(1.0, max(0.0, clock - self.last))
        self.last = clock
        if self.owed is not None:
            self._pay()
        down = self._is_down()
        fell, self.down = down and not self.down, down
        self._working(dt, down)
        self._intel()
        if self.stage == 0:
            if self.credits >= INTEL and clock >= self.not_before:
                self._find(x, y)
            return
        if self.stage < 4:
            self.elapsed += dt
            if self.elapsed >= LIMIT:
                return self._fail("the time ran out")
        far = math.dist((x, y), self.middle[:2])
        if self.stage == 1 and far <= FOUND:
            self.stage = 2
            self._tell("found")
            self._say(f"{NAME}: plant {CHARGES} blast charges and hold each of them.")
        if self.stage >= 2:
            if far > HIDE:
                self._hide()
            elif far <= SHOW:
                self._show()
        if self.stage == 2:
            self._fight(dt, far, fell, down)
        elif self.stage == 4:
            self.gone = self.gone + dt if far > FOUND else 0.0
            if self.gone >= CLEANS:
                self._hide()
                self._clear()
                self._tell("reset")
                log.info("[BUNKER] the place is gone, intel can be gathered again")

    def _working(self, dt: float, down: bool) -> None:
        if self.work is None:
            return
        what, place, left, then = self.work
        if down or math.dist(place[:2], self._me()[:2]) > STAYS:
            self.work = None
            self._say(f"{what}: you went away too soon.")
        elif left - dt > 0:
            self.work[2] = left - dt
        else:
            self.work = None
            then()

    def _begin(self, what: str, place: tuple, then) -> str:
        if self.work is None:
            self.work = [what, tuple(place), SETS, then]
            from . import hud_status
            hud_status.hint(STAY)
        return f"stay here for {math.ceil(self.work[2])} seconds"

    # -- 0: the intel --
    def strongholds(self) -> list:
        """The places of the game's danger with intel left, nearest first."""
        chests = getattr(self.world, "town_chests", None)
        if chests is None:
            return []
        from . import outlanders, town_chests            # ALTA_OUTLANDER_PLACES: their own places are of danger 1; else place.tier
        lists, me = town_chests.layouts(), self._me()
        rows = [p for p in chests.places if (outlanders.tier(p) or 1) >= INTEL_TIER and len((lists.get(p.kind) or {}).get("main") or ()) > 1]
        left = [p for p in rows if p.key not in self.used]
        if len(left) < INTEL - self.credits:             # OURS: when all were used they begin anew, but none twice in one mission
            self.used = self.used[-self.credits:] if self.credits else []
            left = [p for p in rows if p.key not in self.used]
        return sorted(left, key=lambda p: math.dist(p.at[:2], me[:2]))

    def _intel_place(self, place) -> tuple | None:
        """(at, yaw): one of the other places of the stronghold's main chest (READ: the intel lies at such a one)."""
        from . import town_chests
        from .townsfolk import _turned
        chests = self.world.town_chests
        main = next((s for s in chests.spots.get(place.key, ()) if s.sort == "main"), None)
        if main is None:
            return None                                  # nobody came near yet
        rows = [_turned(place, *spot) for spot in town_chests.layouts()[place.kind]["main"]]
        rows = [row for row in rows if math.dist(row[0], main.at) > 100.0]
        return random.Random(f"{chests.seed} intel {place.key}").choice(rows) if rows else None

    def _intel(self) -> None:
        near = self.strongholds()[:2] if self.stage == 0 and self.credits < INTEL else []
        keys = {p.key for p in near}
        for key, number in list(self.intel.items()):
            if key not in keys or not self._stands(number) or math.dist(self.world.things[number].place, self._me()) > INTEL_HIDE:
                self._away(number)
                del self.intel[key]
        for place in near:
            spot = self._intel_place(place) if place.key not in self.intel else None
            if spot is not None and math.dist(spot[0], self._me()) <= INTEL_SHOW and self._free(spot[0]):
                number = self._box(LOOK_INTEL, "Intel", spot[0], lambda place=place, at=spot[0]: self._take_intel(place, at), spot[1])
                if number is not None:
                    self.intel[place.key] = number

    def _take_intel(self, place, at: tuple) -> str:
        why = self.world.town_chests._locked(place)      # READ: the same guards as for the Stronghold Chest
        return why or self._begin("Intel", at, lambda: self.add_intel(place.key))

    def add_intel(self, key: str | None = None) -> None:
        if self.stage or self.credits >= INTEL or key in self.used:
            return
        if key is not None:
            self.used.append(key)
        self.credits += 1
        self._tell("intel")
        self._say(f"{NAME}: intel {self.credits} of {INTEL}.")

    # -- 1: where it is --
    def _find(self, x: float, y: float, nearest: float = AWAY, farthest: float = FARTHEST) -> bool:
        from . import foliage, settled, terrain
        ground, areas = settled.wilds(terrain.land()), getattr(getattr(self.world, "outposts", None), "areas", None)
        homes, trees = getattr(ground, "settled", None), foliage.load()

        def good(px: float, py: float) -> bool:
            return bool(ground.usable(px, py)) and not (trees is not None and any(
                t.kind != "pick" and math.dist((t.x, t.y), (px, py)) < t.radius + 90.0 for t in trees.around(px, py, 700.0)))
        for _ in range(TRIES if ground is not None else 0):
            turn, far = self.rng.uniform(0.0, math.tau), self.rng.uniform(nearest, farthest)
            mx, my = x + far * math.cos(turn), y + far * math.sin(turn)
            if not good(mx, my) or (areas is not None and not areas.tiers.get(areas.at(mx, my))) or (homes is not None and homes.no_camp(mx, my)):
                continue
            z, first = ground(mx, my), self.rng.uniform(0.0, math.tau)
            spots = [(mx + RING * math.cos(a), my + RING * math.sin(a)) for a in (first + math.tau * n / CHARGES for n in range(CHARGES))]
            back = [(mx + OUTSIDE * math.cos(a), my + OUTSIDE * math.sin(a)) for a in (first + math.tau * n / 8 for n in range(8))]
            back = [one for one in back if good(*one)]
            if not back or not all(good(*one) and abs(ground(*one) - z) <= LEVEL for one in spots):
                continue
            at = [(round(a, 1), round(b, 1), round(ground(a, b), 1)) for a, b in ((mx, my), back[0], *spots)]
            self._clear()
            self.stage, self.credits = 1, INTEL
            self.middle, self.outside, self.charges = at[0], at[1], [Charge(one) for one in at[2:]]
            self._tell("begun")
            self._say(f"The {NAME} is found: {self.way(self.middle)}.")
            return True
        self.not_before = self._clock() + RETRY
        log.info("[BUNKER] no place for the bunker in %d tries%s", TRIES, "" if ground is not None else ": the ground is not known")
        return False

    # -- 2: the charges --
    def _room(self, wanted: bool) -> None:
        """Animals make way while the bunker stands: its own things come first."""
        life = getattr(self.world, "life", None)
        if life is not None and wanted != self.spare:
            life.interest.spare_bits += SPARE if wanted else -SPARE
            self.spare = wanted

    def _show(self) -> None:
        self._room(True)
        for n, charge in enumerate(self.charges):
            if charge.held:                              # its place in the message is for the War Chest
                self._away(charge.number)
                charge.number = None
            elif self.stage < 4 and not self._stands(charge.number):
                self.loot.boxes.pop(charge.number, None)
                charge.number = self._box(LOOK_CHARGE, f"Blast charge {n + 1}", charge.at, lambda charge=charge: self._set(charge)) \
                    if self._free(charge.at) else None
            self._war_chest(n, charge)
        if self.stage < 4 and not self._stands(self.plunger):
            self.loot.boxes.pop(self.plunger, None)
            self.plunger = self._box(LOOK_PLUNGER, "Detonator", self.outside, self._trigger) if self._free(self.outside) else None

    def _war_chest(self, n: int, charge: Charge) -> None:
        if charge.chest is not None and not self._stands(charge.chest):
            self.loot.boxes.pop(charge.chest, None)      # emptied (loot.py took it away), or /despawn: that comes again
            charge.chest, charge.empty = None, charge.box is not None and charge.box.holds is not None and not charge.box.holds
        if not charge.held or charge.empty or charge.chest is not None:
            return
        (x, y, z), (mx, my, _) = charge.at, self.middle
        size = math.dist((x, y), (mx, my)) or 1.0        # 2 m towards the middle
        place = x + (mx - x) * 200.0 / size, y + (my - y) * 200.0 / size, self.loot.ground(x + (mx - x) * 200.0 / size, y + (my - y) * 200.0 / size)
        if not self._free(place):
            return
        number = self._box(LOOK_CHEST, "War Chest", place, None, math.degrees(math.atan2(my - y, mx - x)))
        if number is None:
            return
        box = self.loot.boxes[number]
        row = loot_.data()["containers"].get("DCR_LootContainer_InvasionDungeon_MainChest") or {}
        box.table, box.tables, box.tier, box.stats = WAR_CHEST, (WAR_CHEST,), 5, {"POI_InvasionDungeon": 1.0}      # READ
        box.thing, box.ident = row.get("path") or box.thing, f"bunker {mx:.0f},{my:.0f}/{n}"
        if charge.box is not None:                       # opened before: what was left in it
            box.holds, box.extras = charge.box.holds, charge.box.extras
        charge.chest, charge.box = number, box

    def _hide(self) -> None:
        self._room(False)
        for charge in self.charges:
            self._away(charge.number)
            self._away(charge.chest)
            if charge.box is not None:
                charge.box.busy = False
                charge.empty = charge.empty or (charge.box.holds is not None and not charge.box.holds)
            charge.number = charge.chest = None
        self._away(self.plunger)
        self.plunger = None
        self._men_away()

    def _men_away(self) -> None:
        for number in self.men:
            self.world.remove_thing(number)
        self.men = []

    def burning(self) -> Charge | None:
        return next((c for c in self.charges if c.since is not None), None)

    def _set(self, charge: Charge) -> str:
        if self.stage != 2:
            return "it is ready, trigger the detonator"
        if charge.held:
            return "it is ready"
        if charge.since is not None:
            return f"hold it for {math.ceil(self.hold() - charge.since)} seconds more"
        if self.burning() is not None:
            return "hold the other charge first"
        return self._begin("Blast charge", charge.at, lambda: self._planted(charge))

    def _planted(self, charge: Charge) -> None:
        if self.stage != 2 or charge.held or self.burning() is not None:
            return
        charge.since, charge.taken, self.started, self.wave_in = 0.0, 0.0, True, WAKE
        self._tell("charge")
        self._say(f"Blast charge set: hold it for {self.hold():.0f} seconds.", STAY)

    @staticmethod
    def hold() -> float:
        return _number("ALTA_BUNKER_HOLD", HOLDS)

    def alive(self) -> list:
        things = [self.world.things.get(number) for number in self.men]
        return [t for t in things if t is not None and (t.health is None or t.health > 0)]

    def _fight(self, dt: float, far: float, fell: bool, down: bool) -> None:
        self.men = [n for n in self.men if n in self.world.things]
        if not self.started:
            return
        if fell:
            self.falls += 1
            if self.falls > FALLS:
                return self._fail(f"you fell {self.falls} times")
            self.out, self.may_be_out = 0.0, AFTER_FALL
            self._say(f"You fell: {FALLS - self.falls} times more and it is lost.")
        if far <= OUT and not down:
            self.out, self.may_be_out = 0.0, MAY_BE_OUT
        elif not down:
            self.out += dt
            if self.out >= self.may_be_out:
                return self._fail("you left the place")
        charge = self.burning()
        if charge is None:
            return
        charge.since += dt
        self.wave_in -= dt
        if charge.since >= self.hold():
            charge.since, charge.held = None, True
            left = sum(not c.held for c in self.charges)
            if not left:
                self.stage = 3
            self._tell("held")
            return self._say("The blast charge held." + (f" {left} to go." if left else " Trigger the detonator."))
        if self.wave_in <= 0:
            self.wave_in = self.rng.uniform(*AGAIN)
            self._wave(charge)

        def at_it(place) -> bool:
            return math.dist(place[:2], charge.at[:2]) <= NEAR and LOW <= place[2] - charge.at[2] <= HIGH
        theirs, ours = sum(at_it(t.place) for t in self.alive()), int(not down and at_it(self._me()))
        charge.trend = 1 / TAKEN if theirs > ours else -1 / WON_BACK if ours > theirs else 0.0, theirs
        if theirs > ours:
            from . import game_numbers, outpost_defence  # the same curve of the game
            charge.taken += dt / TAKEN * (outpost_defence.TAKES[min(theirs, 3)] if game_numbers.on("bunker_taking") else 1.0)
        elif ours > theirs:
            charge.taken = max(0.0, charge.taken - dt / WON_BACK)
        if charge.taken >= 1.0:
            charge.since, charge.taken = None, 0.0
            self._tell("lost charge")
            self._say("They took the blast charge apart. Set it again.")

    def _wave(self, charge: Charge) -> None:
        from . import people, settled, spawns, terrain
        ground = settled.wilds(terrain.land())
        count = min(self.rng.randint(*WAVE), MOST_MEN - len(self.alive()))
        if count <= 0 or ground is None or not {"live", "pose"} <= people.words():
            return
        way, came = self.rng.uniform(0.0, math.tau), 0
        for turn in range(12):                           # together from one side, where the ground is good
            if came >= count:
                break
            a = way + 0.12 * (turn // 2 + 1) * (1 if turn % 2 else -1) if turn < 8 else self.rng.uniform(0.0, math.tau)
            x, y = charge.at[0] + COMES_FROM * math.cos(a), charge.at[1] + COMES_FROM * math.sin(a)
            if not ground.usable(x, y) or math.dist((x, y), self._me()[:2]) < NEAR:
                continue
            try:
                spawn, = spawns.parse_spawns(people.find(self.rng.choice(men()), spawns.RECIPES) + "+")
                thing = self.world.add_thing(replace(spawn, location=(x, y, ground(x, y)), yaw=(math.degrees(a) + 360.0) % 360.0 - 180.0))
            except Exception as ex:  # noqa: BLE001 - no room: fewer come
                log.info("[BUNKER] fewer men come: %s: %s", type(ex).__name__, ex)
                break
            self.men.append(thing.number)
            self._send(thing.number, charge)
            came += 1
        log.info("[BUNKER] %d men come for the charge, %d are there", came, len(self.alive()))

    def _send(self, number: int, charge: Charge) -> None:
        """He runs to the charge: that is where he belongs now (bandit_fight.py: who is on his way home still sees the player)."""
        fights = getattr(getattr(self.server, "combat", None), "bandits", None)
        if not hasattr(fights, "_on_home"):
            return                                       # without ALTA_BANDITS_FIGHT he stands and shoots
        try:
            fights._count()
            mind = fights.minds.get(number)
            if mind is not None:
                fights.rouse(mind, "comes for the charge")
                mind.home, mind.there, mind.phase, mind.goal_since = charge.at[:2], charge.at, "home", None
        except Exception as ex:  # noqa: BLE001 - then he waits where he came
            log.warning("[BUNKER] a man does not know the way: %s: %s", type(ex).__name__, ex)

    # -- 3 and 4 --
    def _trigger(self) -> str:
        if self.stage != 3:
            left = sum(not c.held for c in self.charges)
            return f"{left} blast charges have to hold first" if self.stage == 2 else "it is over"
        self.stage, self.result, self.gone = 4, "done", 0.0
        self.owed = reward(self.rng)
        self._over()
        if _number("ALTA_BUNKER_BLAST", 0.5) == 1:
            from . import sound, throwing
            sound.play(self.world, throwing.BANG.rsplit("/", 1)[1], self.middle)      # by its name: the path is no sound to it
        self._pay()
        self._tell("done")
        self._say(f"The {NAME} is destroyed. Your reward comes by post.")
        return "it goes off"

    def _over(self) -> None:
        """The buttons and the men go, in the next step: this may be the press of one of them."""
        self.work = None

        def go() -> None:
            for charge in self.charges:
                self._away(charge.number)
                charge.number = None
            self._away(self.plunger)
            self.plunger = None
            self._men_away()
        self.world.at(self.world.clock, go)

    def _pay(self) -> None:
        """Once: what is owed is forgotten in the same step in which the letter is written, and both are saved together."""
        rewards = getattr(self.server, "rewards", None)
        if rewards is None:
            return
        owed, self.owed = self.owed, None
        try:
            rewards.grant(owed, NAME, by_mail=True)
        except Exception as ex:  # noqa: BLE001
            log.error("[BUNKER] the reward was not handed over whole: %s: %s", type(ex).__name__, ex)

    def _fail(self, why: str) -> None:
        for charge in self.charges:
            charge.since = None
        self.stage, self.result, self.gone = 4, f"lost: {why}", 0.0
        self._over()
        mail = getattr(self.server, "mail", None)
        if mail is not None:
            mail.send("The Doomsday Bunker", "Mission failed", {}, f"The bunker still stands: {why}. New intel leads to another one.")
        self._tell("failed")
        self._say(f"{NAME}: the mission failed, {why}.")

    # -- for the player --
    def way(self, to: tuple) -> str:
        from .jobs import WAYS
        x, y, _ = self._me()
        far = math.dist((x, y), to[:2])
        way = WAYS[round(math.degrees(math.atan2(to[1] - y, to[0] - x)) / 45.0) % 8]
        return f"{far / 100_000:.1f} km {way}" if far >= 100_000 else f"{far / 100:.0f} m {way}"

    def status(self) -> list[tuple[str, str]]:
        """[(a line, the same without its numbers)]"""
        if self.stage == 0:
            out = [(f"Gather intel: {self.credits} of {INTEL}", "Gather intel")]
            near = self.strongholds()[:1]
            if self.credits < INTEL:
                out += [(p.name[:44], p.name[:44]) for p in near] + [(f"The nearest: {self.way(p.at)}", "The nearest stronghold") for p in near]
                out.append(("Kill its guards, use the supply box, wait",) * 2 if near else ("No stronghold is known here",) * 2)
            return out
        if self._clock() < self.full:
            return [("Too much stands here, not all could come",) * 2, ("Go some way off, then come back",) * 2]
        if self.stage == 4:
            return [("The bunker is destroyed" if self.result == "done" else "The mission failed",) * 2, ("Go away and gather new intel",) * 2]
        hours = (LIMIT - self.elapsed) / 3600.0
        time_left = f"Time left: {hours:.0f} hours" if hours >= 2 else f"Time left: {hours * 60:.0f} minutes", "Time left"
        if self.stage == 1:
            return [("Go to the Doomsday Bunker",) * 2, (f"It is {self.way(self.middle)}", "It is far away"), time_left]
        if self.stage == 3:
            return [("Trigger the detonator, a supply box",) * 2, (f"It is {self.way(self.outside)}", "It is near"), time_left]
        held, charge = sum(c.held for c in self.charges), self.burning()
        out = [(f"Blast charges that held: {held} of {CHARGES}", "Blast charges")]
        if charge is not None:
            out.append((f"Hold it {math.ceil(self.hold() - charge.since)} seconds more", "Hold the charge"))
        else:
            nearest = min((c for c in self.charges if not c.held), key=lambda c: math.dist(c.at, self._me()))
            out += [("Use an ammo box, wait 5 seconds, hold it",) * 2, (f"The next is {self.way(nearest.at)}", "The next is near")]
        return out + [(f"Falls left: {FALLS - self.falls}", "Falls left"), time_left]

    def command(self, rest: str) -> str:
        word = rest.strip().lower()
        if word == "intel":
            if self.stage or self.credits >= INTEL:
                raise ValueError("the intel is complete")
            self.add_intel()
        elif word == "here":
            self._hide()
            if not self._find(*self._me()[:2], 2_000.0, 6_000.0):
                raise ValueError("there is no even ground near you")
        elif word == "stop":
            self._hide()
            self._clear()
            self._tell("reset")
        elif word:
            raise ValueError("write /bunker, /bunker intel, /bunker here or /bunker stop")
        return f"{NAME}. " + ". ".join(line for line, _ in self.status()) + "."

    # -- saving --
    def dump(self) -> dict:
        rows = []
        for c in self.charges:
            row: dict = {"at": list(c.at), "held": c.held, "empty": c.empty}
            if c.box is not None and c.box.holds is not None:
                row["empty"] = c.empty or not c.box.holds
                if not row["empty"]:
                    row["holds"], row["extras"] = dict(c.box.holds), {k: dict(v) for k, v in c.box.extras.items()}
            rows.append(row)
        return {"stage": self.stage, "credits": self.credits, "used": list(self.used), "middle": self.middle and list(self.middle),
                "outside": self.outside and list(self.outside), "charges": rows, "elapsed": round(self.elapsed, 1), "falls": self.falls,
                "started": self.started, "result": self.result, "owed": self.owed}

    def load(self, saved) -> None:
        """A charge that was being held is set again: its men are gone too."""
        if self.ready or not isinstance(saved, dict):
            return                                       # a kept world: what is here is newer
        stage, middle, outside = int(saved["stage"]), saved["middle"], saved["outside"]
        charges = []
        for row in saved["charges"]:
            c = Charge([float(v) for v in row["at"]])
            c.held, c.empty = bool(row["held"]), bool(row["empty"])
            if row.get("holds"):
                c.box = loot_.Box("War Chest", WAR_CHEST, holds=dict(row["holds"]))
                c.box.extras = dict(row.get("extras") or {})
            charges.append(c)
        if not 0 <= stage <= 4 or (stage and not (middle and outside and charges)):
            raise ValueError("no mission")
        self._clear()
        self.stage, self.credits, self.used = stage, int(saved["credits"]), [str(k) for k in saved["used"]]
        self.middle, self.outside = middle and tuple(map(float, middle)), outside and tuple(map(float, outside))
        self.charges, self.elapsed, self.falls = charges, float(saved["elapsed"]), int(saved["falls"])
        self.started, self.result, self.owed = bool(saved["started"]), str(saved["result"]), saved["owed"]
        self.may_be_out = AFTER_FALL                     # the player may come in somewhere else


def rows(window) -> list:
    """What a shopkeeper says (shop_pages.KEEPERS)."""
    if _now is None:
        return []
    from . import shop_pages

    class Told(shop_pages.Page):
        def title(self) -> str:
            return NAME

        def lines(self) -> list:
            return [shop_pages.Line(line, short=short) for line, short in _now.status()] if _now is not None else []
    return [shop_pages.Line(f"{NAME} >", go=lambda: window.turn(Told(window, window.keeper)))]


def command(rest: str) -> str:
    if _now is None:
        raise ValueError("the Doomsday Bunker is off (ALTA_BUNKER=1)")
    return _now.command(rest)


def inside(x: float, y: float) -> bool:
    """For lawless.py: this is the bunker, from the moment it was reached until it is gone. OURS: as far as the fight reaches."""
    part = _now
    return part is not None and part.stage >= 2 and part.middle is not None and math.dist((x, y), part.middle[:2]) <= OUT


def joined(server) -> Bunker | None:
    """HOOK: ds/server.py, _join_windows, at every join. A kept world keeps its mission."""
    global _now
    _now = None
    if not enabled():
        return None
    from . import progress_save, shop_pages
    world, loot = server.world, getattr(server, "loot", None)
    life = getattr(world, "life", None)
    lacks = [name for name, part in (("ALTA_LOOT", loot), ("ALTA_OUTPOSTS", life), ("ALTA_REWARDS", getattr(server, "rewards", None)),
                                     ("ALTA_TOWN_CHESTS", getattr(world, "town_chests", None))) if part is None]
    if lacks:
        log.warning("[BUNKER] off, it needs %s", ", ".join(lacks))
        return None
    before = getattr(world, "bunker", None)
    if before is not None and before in life.managers and before.loot is loot:
        made = before
        made.work, made.down, made.may_be_out, made.out = None, False, AFTER_FALL, 0.0
    else:
        if before is not None and before in life.managers:
            before._hide()
            life.managers.remove(before)
        made = world.bunker = Bunker(world, loot)
        life.managers.append(made)
    made.server = server
    progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
    made.ready = True
    _now = made
    shop_pages.also(keeper=rows)
    log.info("[BUNKER] on: stage %d, intel %d of %d", made.stage, made.credits, INTEL)
    return made
