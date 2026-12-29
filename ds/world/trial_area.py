"""The test area: a street of stands with one kind of thing at each, on a save of its own (25 December 2026, asked for by the owner).
The chat command /area (more_commands.py); run_test_area.bat starts the server for it.

    /area             looks for open, flat ground, puts the player there and lays the street out in front of him
    /area list        the stands and how far each is
    /area go chests   to that stand
    /area fight on    bandits begin a fight by themselves again (off: they only shoot back, as at the start)
    /area off         takes it away
    /area look chests turns him to that stand; hidden test runs only (ALTA_TEST_VIEW, view_test.py), for their pictures

OWN SAVE. It works only while the server saves nothing, or saves into a folder named "test-area" (ALTA_SAVE, run_test_area.bat): in the
owner's own game it says no and does nothing. What stands here is never written into the save (local_world.py asks kept_out()).

ROOM. A message to the game holds about 25 things with their scripts (MEASURED: 837 bits each of 25,429, all start files on), and
there are more here. So a stand is empty until the player comes near: the nearest ones are filled first, one he has left is emptied
when he is LEAVES away, sooner when a nearer one needs its room. That also makes it new: a looted chest or a dead bandit is back when he
returns. The street is so spaced that what he stands in front of always has room.

LABELS. The game's own banner tells the stand's name when he comes to it (hud_status.hint, SEEN), and what is there has the name the game
gives it (prompts.py).
  ALTA_TEST_AREA_SIGNS=1  a wooden board with the name at each stand, made by sign_text.py. That form was NEVER SENT: off.

Everything else goes the way of /test and /spawn: no new form is sent. All numbers here are OURS."""
from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import NamedTuple

from .. import switches

log = logging.getLogger("ds.area")

FOLDER = "test-area"                                     # the save's folder, run_test_area.bat
SIGNS = "ALTA_TEST_AREA_SIGNS"
COMES, LEAVES = 4_000.0, 4_800.0                         # a stand is filled so near, and emptied so far away (the bandits' place is 54 m from the chests)
AT_IT, AT_WILD = 900.0, 3_800.0                          # so near its label shows; of those beyond the street
STEP = 0.5                                               # seconds between two looks
SEARCH, RINGS, WAYS = 2_500.0, 24, 12                    # the ground is looked for in rings so wide, so many of them
LEVEL = 600.0                                            # a stand may be so much higher or lower than the beginning of the street
STAY = 1_500.0                                           # a better place that is nearer than this is not worth moving him
APART = 250.0                                            # between two things
TURNS = (0.0, 30.0, -30.0, 60.0, -60.0, 90.0, -90.0, 120.0, -120.0, 150.0, -150.0, 180.0)      # round the beginning of the street
CLEAR = 4_500.0                                          # from what is beyond the street to every other stand
SIGN_UP = 120.0                                          # the board's middle over the ground


class Stand(NamedTuple):
    word: str                                            # /area go <word>
    label: str                                           # at most 60 letters (hud_status.LETTERS)
    ahead: float                                         # along the street
    right: float                                         # beside it
    things: tuple                                        # (how it is made, its key), side by side


STANDS = (
    Stand("shops", "Shops: general store and wandering trader", 1_000, 700, (("thing", "vendor_outpost"), ("thing", "vendor_wandering"))),
    Stand("stables", "Stables: keeper, horse and mule", 1_000, -700, (("thing", "vendor_stable"), ("thing", "horse"), ("thing", "mule"))),
    Stand("chests", "Chests and crates", 2_600, 700, (("box", "chest_small"), ("box", "chest_medium"), ("box", "chest_supply_box"),
                                                      ("box", "chest_ammo_crate"), ("box", "chest_food_crate"))),
    Stand("treasure", "Big treasure and a dropped sack", 2_600, -700, (("box", "chest_hideout_stash"), ("box", "poi_main_chest"), ("sack", "sack"))),
    Stand("benches", "Workbench, weapon bench and carpenter's bench", 4_200, 700,
          (("bench", "workbench"), ("bench", "weapon_mod_bench"), ("bench", "carpenter_bench"))),
    Stand("fires", "Campfire, stove, furnace and tanning rack", 4_200, -700,
          (("bench", "processing_station_campfire"), ("bench", "processing_station_stove"), ("bench", "processing_station_primitive_furnace"),
           ("bench", "processing_station_tanning_rack_primitive"))),
    Stand("targets", "Things to shoot at: dummies and a barrel", 5_500, 700, (("thing", "target_dummy"), ("thing", "barrel"), ("thing", "target_dummy"))),
    Stand("animals", "Peaceful animals: rabbit, doe and stag", 5_500, -700,
          (("thing", "rabbit_base"), ("thing", "doe"), ("thing", "deer_stag_tier3"))),
    # Beyond the street, so far that nobody there notices him before he goes to them (predators.py: a wolf sees 40 m, a bear warns at 50 m).
    Stand("bandits", "Bandits: they only shoot back", 10_500, 0,
          (("thing", "bandit_pistol_t2"), ("thing", "bandit_shotgunner_t2"), ("thing", "bandit_carbine_t3"), ("thing", "bandit_bow"))),
    Stand("wolf", "Wolf: attacks when you come near", -6_500, 0, (("thing", "wolf_tier1"),)),
    Stand("bear", "Bear: warns when you come near, then attacks", 2_600, -8_500, (("thing", "bear_tier2"),)),
)
STREET = tuple(s for s in STANDS if abs(s.right) < 2_000 and 0 < s.ahead < 8_000)
WILD = {"bandits": 2_500.0, "wolf": 3_000.0, "bear": 3_500.0}       # /area go puts him so far before these; the others: IN_FRONT
IN_FRONT, EDGE = 450.0, 140.0                            # the others: at least so far, and far enough to see the whole row (SEEN 001729: five
#                                                          chests in a row, the outer two were beside the picture)
BETWEEN = APART + 30.0                                   # from one thing of a row to the next
FLAT = 20.0                                              # flat ground rises less over 2 m (SEEN 001729: 66 under the stove, a leg in the air)


def own_save(server) -> bool:
    """Nothing is saved, or it is the test area's own save."""
    keeper = getattr(server, "keeper", None)
    return keeper is None or Path(keeper.path).parent.name.lower() == FOLDER


def kept_out(world) -> set:
    """HOOK, local_world.LocalWorld.snapshot: the numbers that are not written into the save."""
    from . import lineup                                 # /test chests and /test stations
    area = getattr(world, "test_area", None)
    return lineup.numbers(world) | (area.numbers() if area is not None else set())


class Area:
    """The street in one world. `commands` is asked for anew each time: there is one for each join."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.yaw = 0.0
        self.start = (0.0, 0.0)
        self.places: dict[str, tuple] = {}               # word -> ((x, y) of the stand, [(x, y) of each thing or None])
        self.up: dict[str, list] = {}                    # word -> the numbers of what stands there now
        self.told: str | None = None                     # the stand he is at
        self.fight, self.off = False, False
        self.failed: set = set()                         # (word, key) that could not be made: said once in the log

    commands = property(lambda self: self.server.commands)

    def numbers(self) -> set:
        return {n for made in self.up.values() for n in made}

    # -- the ground --
    def _point(self, start, yaw: float, ahead: float, right: float) -> tuple[float, float]:
        from .spawns import in_front
        return in_front((*start, 0.0), ahead, right, 0.0, yaw)[:2]

    def find(self) -> tuple | None:
        """(start, yaw) of the best street near him: the first where every stand is good and flat, else the one with the most. None: no map."""
        from . import foliage, settled, terrain
        land = terrain.land()
        if land is None:
            return None
        ground, known = settled.wilds(land), foliage.load()
        here, best = tuple(self.world.player.position[:2]), None

        def free(x: float, y: float) -> bool:
            return known is None or not any(t.kind != "pick" for t in known.around(x, y, 300.0))

        def flat(x: float, y: float) -> bool:
            heights = [land.at(x + dx, y + dy) for dx, dy in ((100, 0), (71, 71), (0, 100), (-71, 71), (-100, 0), (-71, -71), (0, -100), (71, -71))]
            return max(heights) - min(heights) <= FLAT

        def good(start, yaw: float) -> tuple[int, int]:
            """(how many stands have good ground, how many of these are flat at every thing)"""
            level, many, even = land.at(*start), 0, 0
            for s in STREET:
                x, y = self._point(start, yaw, s.ahead, s.right)
                if ground.usable(x, y) and abs(land.at(x, y) - level) <= LEVEL and free(x, y):
                    many += 1
                    even += all(flat(*self._point(start, yaw, s.ahead + (n - (len(s.things) - 1) / 2) * BETWEEN, s.right)) for n in range(len(s.things)))
            return many, even
        looks = self.commands.yaw
        for ring in range(RINGS):
            for n in range(WAYS if ring else 1):
                a = math.tau * n / WAYS
                start = here[0] + ring * SEARCH * math.cos(a), here[1] + ring * SEARCH * math.sin(a)
                if not ground.usable(*start):
                    continue
                for turn in range(0, 360, 45):
                    many = good(start, looks + turn)
                    if best is None or many > best[0]:
                        best = many, start, (looks + turn + 180.0) % 360.0 - 180.0
                    if many == (len(STREET), len(STREET)):
                        return best[1:]
        return best[1:] if best is not None and best[0][0] >= len(STREET) // 2 else None

    def _settle(self, x: float, y: float, taken: list) -> tuple | None:
        """That spot, or the nearest good one within 10 m that is not on another thing."""
        for ring in range(11):
            for n in range(max(1, 6 * ring)):
                a = math.tau * n / max(1, 6 * ring)
                p = x + 100.0 * ring * math.cos(a), y + 100.0 * ring * math.sin(a)
                if all(math.dist(p, t) >= APART - 1 for t in taken) and self.commands._good_ground(*p):
                    taken.append(p)
                    return p
        return None

    def lay_out(self, start, yaw: float) -> list[str]:
        """Works out where everything goes. -> the labels of the stands that have no place at all."""
        self.start, self.yaw, self.places, taken, without = tuple(start), yaw, {}, [], []
        for s in STANDS:
            for turn in (0.0,) if s in STREET else TURNS:            # beyond the street: the first way that has good ground
                x, y = self._point(start, yaw + turn, s.ahead, s.right)
                if s not in STREET and any(math.dist((x, y), at) < CLEAR for at, _ in self.places.values()):
                    continue
                spots, mine = [], list(taken)
                across = [(n - (len(s.things) - 1) / 2) * BETWEEN for n in range(len(s.things))]
                for aside in across:                 # in a row along the street; beyond it across his way
                    at = (s.ahead + aside, s.right) if s in STREET else (s.ahead, s.right + aside * 1.5)
                    spots.append(self._settle(*self._point(start, yaw + turn, *at), mine))
                good = [p for p in spots if p]
                if good:
                    taken = mine
                    self.places[s.word] = (tuple(sum(c) / len(good) for c in zip(*good)), spots)
                    break
            else:
                without.append(s.label)
        return without

    def before(self, s: Stand) -> tuple[float, float]:
        """Where /area go puts him: on the street's side of it, or the nearest way round where the ground is good."""
        at, facing, far = self.places[s.word][0], self._facing(s), WILD.get(s.word) or max(IN_FRONT, (len(s.things) - 1) / 2 * BETWEEN + EDGE)
        spots = [self._point(at, facing + turn, -far, 0.0) for turn in TURNS]
        return next((p for p in spots if self.commands._good_ground(*p)), spots[0])

    # -- filling and emptying --
    def _facing(self, s: Stand) -> float:
        """The way from the street to the stand: what is put there looks back at who comes."""
        if s in STREET:
            return self.yaw + (90.0 if s.right > 0 else -90.0)
        (x, y), _ = self.places[s.word]
        return math.degrees(math.atan2(y - self.start[1], x - self.start[0]))

    def _make(self, how: str, key: str, x: float, y: float, facing: float, calm: bool = False) -> int:
        """One thing at a place of the world, by the hands of the chat commands, which count from the player and his look."""
        c, looks = self.commands, self.commands.yaw
        px, py = self.world.player.position[:2]
        a = math.radians(facing)
        ahead = (x - px) * math.cos(a) + (y - py) * math.sin(a)
        right = (y - py) * math.cos(a) - (x - px) * math.sin(a)
        c.yaw = facing
        try:
            if how == "thing":
                made = c._thing(key, ahead, right)
                if (mover := getattr(self.world.things[made].entity, "animal", None)) is not None and calm:
                    mover.calm = True                    # prey.py: it stays until it is hit (SEEN 001729: all three had run off)
                return made
            if how == "box":
                made = c._box(key, ahead, right)
            elif how == "sack":
                boxes = c._part("loot", "a sack needs ALTA_LOOT")
                made = c._note(boxes.drop({"potato": 3, "stone": 5}, c._spot(ahead, right)))
            else:
                return self._bench(key, c._spot(ahead, right), round(facing + 180.0, 1))
        finally:
            c.yaw = looks
        self.server.loot.boxes[made].of_camp = True
        return made

    def _bench(self, key: str, place: tuple, yaw: float) -> int:
        """As local_world.py puts a saved one back: nothing is paid and no challenge counts it."""
        from . import loot, placing
        p = self.commands._trade().placing
        self.commands._make_room(self.world.THING_BITS)
        made = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, placing.picture(p.row(key)), place, yaw)).number
        p.up[made] = key
        return made

    def _sign(self, s: Stand) -> int | None:
        """ALTA_TEST_AREA_SIGNS: the board, between the stand and the street."""
        from . import loot, producer, sign_text
        if why := sign_text.fits():
            raise ValueError(why)
        (x, y), _ = self.places[s.word]
        facing = self._facing(s)
        x, y = self._point((x, y), facing, -200.0, 0.0)
        c, z = self.commands, None
        px, py = self.world.player.position[:2]
        looks, c.yaw = c.yaw, 0.0
        try:
            z = c._spot(x - px, y - py)[2]
        finally:
            c.yaw = looks
        blank = loot._spawn(loot.BAG_CARRIER, loot.placed(sign_text.board()[0]), (x, y, z + SIGN_UP), round(facing + 180.0, 1))
        spawn, said = sign_text.spawn_of(blank, s.word)
        if any(producer.ANNOUNCED.get(k, v) != v for k, v in said.items()):
            raise ValueError("an announced number has another meaning")
        c._make_room(self.world.THING_BITS)
        fresh = [k for k in said if k not in producer.ANNOUNCED]
        producer.ANNOUNCED.update(said)
        try:
            return self.world.add_thing(spawn).number
        except Exception:
            for k in fresh:
                producer.ANNOUNCED.pop(k, None)
            raise

    def fill(self, s: Stand) -> bool:
        """Everything of a stand, or nothing of it when there is no room now (then False)."""
        made, spots = [], self.places[s.word][1]
        jobs = [(key, lambda how=how, key=key, p=p: self._make(how, key, *p, self._facing(s), s.word == "animals"))
                for (how, key), p in zip(s.things, spots) if p is not None]
        if switches.on(SIGNS):
            jobs.append(("sign", lambda: self._sign(s)))
        self.up[s.word] = made                           # at once: a save in between must not take them
        for key, do in jobs:
            try:
                made.append(do())
            except Exception as ex:  # noqa: BLE001 - one that cannot be made must not keep the others away
                if "no room" in str(ex):
                    self.empty(s.word)
                    return False
                if (s.word, key) not in self.failed:
                    self.failed.add((s.word, key))
                    log.warning("[AREA] %s has no %s: %s: %s", s.word, key, type(ex).__name__, ex)
        log.info("[AREA] %s is filled: %d things", s.word, len(made))
        return True

    def empty(self, word: str) -> None:
        gone = self.up.pop(word, ())
        placing = getattr(getattr(self.server, "trade", None), "placing", None)
        for n in gone:
            if placing is not None:
                placing.up.pop(n, None)
            self.commands._remove(n)
        log.info("[AREA] %s is emptied", word)
        self.commands.placed = [n for n in self.commands.placed if n not in gone]

    def _busy(self, word: str, here: tuple) -> bool:
        """Something of this stand is beside him, wherever its stand is: a wolf that hunts him."""
        return any(math.dist(t.place[:2], here) < COMES / 2 for n in self.up.get(word, ()) if (t := self.world.things.get(n)))

    def look(self) -> None:
        """What a step does."""
        here = tuple(self.world.player.position[:2])
        men = getattr(getattr(self.server, "combat", None), "bandits", None)
        if men is not None:
            men.see = self.fight
        far = {word: math.dist(here, at) for word, (at, _) in self.places.items()}
        for word in [w for w in self.up if far[w] > LEAVES and not self._busy(w, here)]:
            self.empty(word)
        for s in sorted((s for s in STANDS if far.get(s.word, math.inf) <= COMES and s.word not in self.up), key=lambda s: far[s.word]):
            if self.fill(s):
                continue
            farther = [w for w in self.up if far[w] > far[s.word] + 500.0 and not self._busy(w, here)]
            if not farther:
                break
            self.empty(max(farther, key=far.get))        # its room goes to the nearer one, at the next look
            break
        reach = {word: way / (AT_WILD if word in WILD else AT_IT) for word, way in far.items()}
        at = min(reach, key=reach.get, default=None)
        at = at if at is not None and reach[at] <= 1.0 else None
        if at is not None and at != self.told:
            from . import hud_status
            hud_status.hint(self._stand(at).label)
        self.told = at

    @staticmethod
    def _stand(word: str) -> Stand:
        return next(s for s in STANDS if s.word == word)

    def loop(self) -> None:
        if self.off or getattr(self.world, "test_area", None) is not self:
            return
        try:
            if self.world.player is not None and self.world.health.current > 0 and self.server.commands is not None:
                self.look()
        except Exception as ex:  # noqa: BLE001 - the world goes on
            if repr(ex) not in self.failed:
                self.failed.add(repr(ex))
                log.warning("[AREA] left out: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + STEP, self.loop)

    def end(self) -> None:
        self.off = True
        for word in list(self.up):
            self.empty(word)
        men = getattr(getattr(self.server, "combat", None), "bandits", None)
        if men is not None:
            from . import bandits
            men.see = bandits.word() == "see"
        if getattr(self.world, "test_area", None) is self:
            self.world.test_area = None


# --- the command --------------------------------------------------------------------------------------------------------
def _gear(commands) -> str:
    """The test gear, for one who has no weapon at all."""
    from . import weapons
    anim = commands.anim
    if any(weapons.weapon_of(k) for _, k, _ in commands.world.bag.slots.values()) or any(getattr(anim, "slots", {}).values()):
        return ""
    return " " + commands.cmd_testkit("") + "."


def _named(word: str) -> Stand:
    from .commands import Refused
    found = [s for s in STANDS if s.word.startswith(word)] or [s for s in STANDS if word in s.label.lower()]
    if not word or not found:
        raise Refused("say which: " + ", ".join(s.word for s in STANDS))
    return found[0]


def answer(commands, rest: str) -> str:
    """What /area says."""
    from .commands import Refused
    server, world = commands.ds, commands.world
    if not own_save(server):
        raise Refused("this is your own saved game, and the test area is not for it. Stop the server and start run_test_area.bat in test tools")
    word, _, more = rest.lower().strip().partition(" ")
    area = getattr(world, "test_area", None)
    if word == "":
        fresh = Area(server)
        if world.player is None or world.health.current <= 0:
            raise Refused("you are down, get up first")
        found = fresh.find()
        if found is None:
            raise Refused("there is no open, flat ground near. Walk on a little and try again")
        start, yaw = found
        moved = math.dist(start, world.player.position[:2])
        if moved > STAY:
            commands.cmd_tp(f"{start[0]:.0f} {start[1]:.0f}")            # raises Refused with the reason
        else:
            start = tuple(world.player.position[:2])
        if area is not None:
            area.end()
        without = fresh.lay_out(start, yaw)
        world.test_area = fresh
        gear = _gear(commands)
        fresh.loop()
        return (f"The test area is laid out: look {_compass(yaw)}. {len(fresh.places)} stands; /area list names them, /area go chests brings "
                "you to one." + (f" You were moved {moved / 100:.0f} m to flat ground." if moved > STAY else "") + gear
                + (f" No place for: {'; '.join(without)}." if without else ""))
    if area is None:
        raise Refused("there is no test area yet: write only /area")
    if word == "off" and not more:
        area.end()
        return "The test area is gone."
    if word == "list" and not more:
        return "\n".join(f"{s.word}: {s.label}, {commands._way(area.places[s.word][0])}" for s in STANDS if s.word in area.places)
    from . import view_test
    if word == "look" and view_test.on():                # after a move the game looks to the east, whatever way he looked before
        s = _named(more)
        (x, y), (px, py) = area.places[s.word][0], world.player.position[:2]
        return view_test.turn(server, -8.0, round(math.degrees(math.atan2(y - py, x - px)), 1))
    if word == "fight" and more in ("on", "off"):
        area.fight = more == "on"
        area.look()
        return "The bandits now begin by themselves when they see you." if area.fight else "The bandits only shoot back now."
    if word == "go":
        s = _named(more.strip())
        if s.word not in area.places:
            raise Refused("that stand found no place here")
        x, y = area.before(s)
        commands.cmd_tp(f"{x:.0f} {y:.0f}")              # raises Refused with the reason
        (to_x, to_y), _ = area.places[s.word]
        return f"{s.label}. Look {_compass(math.degrees(math.atan2(to_y - y, to_x - x)))}."
    raise Refused("write /area, /area list, /area go and a stand, /area fight on or off, or /area off")


def _compass(yaw: float) -> str:
    from .commands import WAYS as NAMES
    return NAMES[round(yaw / 45.0) % 8]
