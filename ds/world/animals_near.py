"""Animals where the player is, as often as the game makes them (26 December 2026). NOT SEEN in the game: tested offline only. No new form.

  ALTA_ANIMALS_NEAR=1     off without it. Needs ALTA_ANIMAL_LANDS=1 (which animal lives where) and for the small ones ALTA_SMALL_GAME=1

The owner, bugs 6 and 20 of 26 December: "havent seen a single animals i think they should be way more common needs to really look it up".
CAUSE: 4 groups of large prey and 6 of small game lived in a circle of 500 m, born at 185 m or more. The game shows one within 150 m, so on
the average a third of a deer was there to be seen: 3 in the 16 minutes of that session, none of them near.

READ (DR_CritterSpawnInstigator_New, DCR_SpawnChannel_Regular and _Small; project-status/swarm-findings/living-world-design-2026-12-22/
ORIGINAL-RULES.md): around each player, for ever,
             looks every   from the player   when they travel (3 m/s for 6 s)   then nothing for      the same kind    within
  large      10 s          45 to 85 m        ahead, 45 to 127.5 m, 30 degrees   30 s                 65 s             120 m of the birth
  small       5 s          20 to 80 m        -                                  15 s                 65 s             120 m
  and one that nobody was near to (150 m) for 25 s is taken away. The rest after a birth counts for
  all channels, as there. Among large ones prey counts 2 and hunters 1, more by night (animal_lands.py).
OURS: * the original hides a new one for 2 s; here nobody may see it come. A LARGE one is born where a hill hides it, else no nearer than
        CLEAR. A SMALL one is born in the game's own ring, 20 to 80 m, where the player does not look or where a hill hides it (see below)
      * at most so many groups near the player at once (MOST), for the room in the messages: the original only knows the load of its server
      * a hunter is born no nearer than HUNTER, and only every HUNTER_REST seconds
The groups that live farther off (animal_lands.py, small_game.py) are there as before.

  ALTA_ANIMALS_FULL=1     off without it, needs the one above. The owner, 26 December: "it should be a bit more common maybe". MEASURED offline,
                          births of large ones (hunters too) in ten minutes, the mean of 12 places, the original's rules worked out for free land:
                                          stays    2 m/s    5 m/s    10 m/s
                            original      16-24    15-20    19-27    27-36      (few or many places to be born at)
                            without it      5       27       20       26
                            with it         8       33       27       44
                          READ, and so with it: large prey and hunters are ONE channel, prey 2 to hunters 1, by night 1.75 or 2 to 2, 30 s after each
                          (ours kept everything away for 90 s after hunters); the 65 s round a birth hold for its whole channel, not for a kind
                          (the tags are Generic and SmallPrey); "PopulationLimit" stands in the recipes and is never used.
                          OURS: FULL groups at once in a channel, for the room in the messages (so fewer than there for one who stays); hunters no
                          nearer than HUNTER and PACKS groups of them; small ones do not keep large ones away for 15 s as they do there

28 December 2026, the owner's note 72: "small game seems to spawn close but out of range for bow". MEASURED in that session's log: 22 lines
"[NEAR] 1 x rabbit_base", every one 81 to 119 m from him. CAUSE, READ here: a small one, too, was born no nearer than CLEAR (90 m) unless a
hill hid it, and its ring was stretched to CLEAR * 1.35 "for open land"; so in open land every one came at 90 to 121 m, past the reach
of a bow. READ again in the game (DCR_SpawnChannel_Small: InnerRadius 2000, OuterRadius 8000; DR_CritterSpawnInstigator_New: the small
channel never looks ahead, and no place within 2000 of a living player; DR_Component_SingleCritterSpawnChannel: its "occlusion cast" is
a ray straight down on the place, against being born inside a rock, and not a look from the player; ITF_IAIInitialHide and DR_AIAgent:
a new one is not drawn for up to 2 s): the game bears it ANYWHERE in the ring of 20 to 80 m, in plain sight too.
So now, for the small channel: the place is drawn in the game's ring and nowhere else (READ). OURS, kept from before: nobody is seen to
come. A place counts as seen when it lies in his picture, within SIDE degrees of where he looks, and no hill stands between; behind him and
beside him a small one is born at 20 to 80 m as there. Where nobody knows where he looks (a server without fights; a game whose first
input has not come), a small one is born as before this day. Large ones and hunters are as before.
29 December: he who runs straight on leaves behind him all that is born beside and behind him. MEASURED offline, ten minutes straight on at 6 m/s,
the look ahead: hardly ever a small ground animal within 60 m in his picture; by the game's rule (in plain sight too) one in two such walks. So
while he travels, a place of the game's ring in plain sight that lies on his way (WEDGE degrees to each side, as for large ones) is not given
up but moved out, the same way from him, to where large ones may be seen to come too (CLEAR to CLEAR * 1.35): he walks up to it. OURS.
Who stands or strolls has none of these: they would be the animals out of reach of note 72 again. MEASURED offline, small ground animals within
60 m in his picture, a mean of 12 or 16 runs (emulator_out/swarm18/animals/small_ones_met.py): his own way of 28 December (32 minutes) 7.9 with the old rule, 12.5 now, 12.3 by the game's;
ten minutes straight on at 6 m/s 1.9, 2.4 and 0.6, at 3 m/s 1.1, 1.2 and 1.3."""
from __future__ import annotations

import logging
import math
import random

from .. import switches

log = logging.getLogger("ds.near")

SWITCH = "ALTA_ANIMALS_NEAR"
LARGE = {"every": 10.0, "near": 4_500.0, "far": 8_500.0, "rest": 30.0}         # READ
SMALL = {"every": 5.0, "near": 2_000.0, "far": 8_000.0, "rest": 15.0}          # READ
AHEAD, WEDGE = 12_750.0, 30.0                # READ: when they travel, to there and so many degrees to each side
SAME, ROUND = 65.0, 12_000.0                 # READ: seconds until the same kind is born again; units round a birth
SPEED, FOR = 300.0, 6.0                      # READ: what counts as travelling
GONE, AFTER = 15_000.0, 25.0                 # READ: nobody within so many units for so many seconds
CLEAR = 9_000.0                              # OURS: in plain sight nobody large appears nearer than that
SIDE = 60.0                                  # OURS: so many degrees to each side of his look count as his picture. The picture itself is 90
                                             # wide (MEASURED, combat.py: run 173137), so 45 to a side; the rest is for a head that turns
MOST = {"large": 4, "small": 4, "hunters": 1}                                  # OURS: groups near the player at once
HUNTER, HUNTER_REST = 10_000.0, 90.0         # OURS
FULL_SWITCH = "ALTA_ANIMALS_FULL"
FULL, PACKS = 7, 2                           # OURS: groups at once in a channel; how many of them hunters
GROVE_REST = 0.5                             # READ DR_Component_WorldEvent_SpecialTrees: GlobalCooldownScalar on a night of ancient trees
TRIES, FULL_TRIES = 12, 60                   # OURS: places looked at in one look; the original has a list of all that are free
EYE = 160.0


def on() -> bool:
    return switches.on(SWITCH)


def full() -> bool:
    return on() and switches.on(FULL_SWITCH)


def look_of(world) -> float | None:
    """Which way the player looks, in degrees, as their last input said (combat.py is told every one). None: nobody here knows it, or
    no input of this game has come yet."""
    fight = getattr(getattr(getattr(world, "_gameplay", None), "server", None), "combat", None)
    return float(fight.yaw) if getattr(fight, "looked", False) else None


class Travel:
    """Where the player goes, from their places."""

    def __init__(self) -> None:
        self.track: list = []

    def note(self, clock: float, x: float, y: float) -> None:
        if self.track and (clock < self.track[-1][0] or math.dist(self.track[-1][1:], (x, y)) > 5_000.0):
            self.track.clear()                           # another game, or a jump across the map
        if not self.track or clock - self.track[-1][0] >= 1.0:
            self.track.append((clock, x, y))
            while clock - self.track[0][0] > FOR + 1.0:
                self.track.pop(0)

    def way(self) -> float | None:
        """Degrees; None: they stay about where they are."""
        if len(self.track) < 2:
            return None
        (t0, x0, y0), (t1, x1, y1) = self.track[0], self.track[-1]
        if t1 - t0 < FOR or math.dist((x0, y0), (x1, y1)) < SPEED * (t1 - t0):
            return None
        return math.degrees(math.atan2(y1 - y0, x1 - x0))


class Near:
    """A manager of life.Life: one channel of the game. `born(x, y, clock)` gives the residents of a birth, or none."""

    def __init__(self, grid, word: str, row: dict, born, leaves, ground, travel: Travel, births: list, rng: random.Random) -> None:
        self.grid, self.word, self.row, self.born, self.leaves, self.ground = grid, word, row, born, leaves, ground
        self.travel, self.births, self.rng = travel, births, rng               # births: (clock, x, y, kind, rest) of ALL channels
        self.members: dict = {}                                                # resident -> when the player was last near it
        self._next, self._at = 0.0, None
        self.tries = TRIES
        self.most, self.by_channel = MOST[word], False   # True: "the same kind" is every one of this channel, as in the original
        self.looks = None                                # the small channel: a function that says which way the player looks (look_of)
        self._look = None                                # what it said at this look; None: not asked, or not known

    def rest(self, x: float, y: float) -> float:
        return self.row["rest"]

    def held_by(self, kind: str) -> bool:
        """Does a birth of this kind keep this channel's away while it rests?"""
        return True

    def step(self, clock: float, x: float, y: float) -> None:
        self.travel.note(clock, x, y)
        if clock < self._next <= clock + self.row["every"]:
            return
        self._next = clock + self.row["every"]
        self._forget(clock, x, y)
        if len({getattr(r.mover, "herd", r) for r in self.members}) >= self.most:
            return
        self.births[:] = [b for b in self.births if 0.0 <= clock - b[0] < SAME]
        way = self.travel.way() if self.word != "small" else None
        self._look = self.looks() if self.looks is not None else None
        going = self.travel.way() if self._look is not None else None
        for _ in range(self.tries):
            px, py = self._place(x, y, way)
            if going is not None and self._beside(going, (x, y), (px, py)) <= WEDGE and self._comes_in_sight((x, y), (px, py)):
                px, py = self._farther((x, y), (px, py))
            if any(clock - t < rest and self.held_by(k) and math.dist((px, py), (bx, by)) < ROUND for t, bx, by, k, rest in self.births):
                continue
            if self.by_channel and any(k == self.word and math.dist((px, py), (bx, by)) < ROUND for _, bx, by, k, _ in self.births):
                continue
            far = math.dist((px, py), (x, y))
            if self._comes_in_sight((x, y), (px, py)) and (self._look is None or far < CLEAR):
                continue
            born = self.born(px, py, clock)
            if not born:
                continue
            kind = self.word if self.by_channel else born[0].spawn.recipe.split("_")[0]
            if not self.by_channel and any(kind == k and math.dist((px, py), (bx, by)) < ROUND for _, bx, by, k, _ in self.births):
                continue                                 # the same kind was born here a moment ago: another one
            for resident in born:
                self.members[resident] = clock
                self.grid.put(resident, *resident.where(clock)[0][:2])
            self.births.append((clock, px, py, kind, self.rest(x, y)))
            log.info("[NEAR] %d x %s, %.0f m from you%s", len(born), born[0].spawn.recipe, far / 100,
                     ", ahead" if way is not None else "" if self._look is None else ", far ahead of you" if far >= CLEAR else
                     ", behind a hill" if self._beside(self._look, (x, y), (px, py)) < SIDE else ", where you do not look")
            return

    def _forget(self, clock: float, x: float, y: float) -> None:
        living = {resident for _, resident in self.grid.near(x, y, 60_000.0)}
        for one in list(self.members):
            if one not in living:                        # killed and taken away, or far behind
                self.grid.remove(one)
                del self.members[one]
                continue
            if math.dist(one.where(clock)[0][:2], (x, y)) <= GONE:
                self.members[one] = clock
            elif clock - self.members[one] >= AFTER or self.leaves(one, clock):
                self.grid.remove(one)
                del self.members[one]

    def _place(self, x: float, y: float, way: float | None) -> tuple:
        near, far = self.row["near"], self.row["far"]
        if way is None:
            # READ: evenly over the ring. OURS: stretched past CLEAR, for open land; not for a small one whose player's look is known,
            # that one is born in the game's own ring (note 72)
            r = math.sqrt(self.rng.uniform(near ** 2, (far if self._look is not None else max(far, CLEAR * 1.35)) ** 2))
            a = self.rng.uniform(0.0, math.tau)
        else:
            r, a = self.rng.uniform(near, max(AHEAD, near * 1.275)), math.radians(way + self.rng.uniform(-WEDGE, WEDGE))
        return x + r * math.cos(a), y + r * math.sin(a)

    def _farther(self, here, there) -> tuple:
        """The same way from the player, but so far off that one may be seen to come (evenly over that ring). OURS."""
        by = math.sqrt(self.rng.uniform(CLEAR ** 2, (CLEAR * 1.35) ** 2)) / math.dist(here, there)
        return here[0] + (there[0] - here[0]) * by, here[1] + (there[1] - here[1]) * by

    @staticmethod
    def _beside(way: float, here, there) -> float:
        """So many degrees beside this way from the player lies that place (0 to 180)."""
        return abs((math.degrees(math.atan2(there[1] - here[1], there[0] - here[0])) - way + 180.0) % 360.0 - 180.0)

    def _comes_in_sight(self, here, there) -> bool:
        """Would the player see somebody come there? OURS, see the head of this file."""
        if self._look is None:                           # large ones, hunters; small ones when nobody knows where the player looks
            return math.dist(there, here) < CLEAR and self._seen(here, there)
        return self._beside(self._look, here, there) < SIDE and self._seen(here, there)

    def _seen(self, here, there) -> bool:
        """No hill between the player's eyes and somebody a metre high there."""
        a, b = self.ground.at(*here), self.ground.at(*there)
        if a is None or b is None:
            return True
        a, b, n = a + EYE, b + 100.0, max(2, int(math.dist(here, there) / 400.0))
        for k in range(1, n):
            s = k / n
            low = self.ground.at(here[0] + (there[0] - here[0]) * s, here[1] + (there[1] - here[1]) * s)
            if low is not None and low > a + (b - a) * s + 50.0:
                return False
        return True


class Large(Near):
    """ALTA_ANIMALS_FULL: large prey and hunters by the game's shares in one channel. What it is to be is chosen once in a look, not at each
    try: else the hunters, who may not come so near, would be fewer than their share."""

    def __init__(self, lands, *args) -> None:
        super().__init__(lands.life.grid, "large", LARGE, None, *args)
        self.lands, self.most, self.hunting, self.grove = lands, FULL, False, False
        self.packs: set = set()                          # the herds of hunters among the members
        self.born, self.by_channel, self.tries = self._some, True, FULL_TRIES

    def step(self, clock: float, x: float, y: float) -> None:
        if not clock < self._next <= clock + self.row["every"]:
            self._choose(x, y)
        super().step(clock, x, y)

    def _choose(self, x: float, y: float) -> None:
        from . import predators
        lands, facts = self.lands, self.lands.land.facts(x, y)
        self.packs &= {r.mover.herd for r in self.members}
        self.grove = lands.in_grove(x, y)
        self.hunting = (predators.enabled() and not lands.is_new() and len(self.packs) < PACKS
                        and (self.grove or self.rng.random() < lands.hunters_share(facts)))

    def held_by(self, kind: str) -> bool:
        return kind != "small"

    def rest(self, x: float, y: float) -> float:
        return self.row["rest"] * (GROVE_REST if self.grove else 1.0)

    def _place(self, x: float, y: float, way: float | None) -> tuple:
        if not self.hunting:
            return super()._place(x, y, way)
        a = self.rng.uniform(0.0, math.tau) if way is None else math.radians(way + self.rng.uniform(-WEDGE, WEDGE))
        r = self.rng.uniform(HUNTER, HUNTER * 1.275)
        return x + r * math.cos(a), y + r * math.sin(a)

    def _some(self, x: float, y: float, clock: float) -> list:
        if not self.hunting:
            return self.lands.some_prey(x, y, clock, near=True)
        born = self.lands.some_hunters(x, y, clock, near=True)
        self.packs |= {r.mover.herd for r in born}       # one that is refused after all goes with the next look
        return born


def settle(life, lands, game=None, seed: int = 0) -> list[str]:
    """Called by wildlife.settle when the lands (and the small game) are there -> what the log says."""
    if not on() or lands is None:
        return []
    from . import predators
    travel, births = Travel(), []

    def add(word, row, born, leaves):
        life.managers.append(Near(life.grid, word, row, born, leaves, lands.ground, travel, births, random.Random(f"{seed} near {word}")))
    if game is not None:                                 # READ: priority 5, before the others
        add("small", SMALL, game.on_the_ground, game.leaves)
        life.managers[-1].looks = lambda: look_of(life.world)
    if full():
        if game is not None:
            small = life.managers[-1]
            small.most, small.by_channel, small.tries = FULL, True, FULL_TRIES
        life.managers.append(Large(lands, lands.leaves, lands.ground, travel, births, random.Random(f"{seed} near large")))
        return ["animals near you as often as the game makes them, prey and hunters by its shares"]
    add("large", LARGE, lambda x, y, clock: lands.some_prey(x, y, clock, near=True), lands.leaves)
    if predators.enabled():
        add("hunters", {**LARGE, "near": HUNTER, "far": HUNTER * 1.275, "rest": HUNTER_REST},
            lambda x, y, clock: lands.some_hunters(x, y, clock, near=True), lands.leaves)
    return ["animals near you as often as the game makes them"]
