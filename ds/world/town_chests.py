"""The chests of the settlements: they are in the game while the player is near, and only then (24 December 2026).

  ALTA_TOWN_CHESTS=1      on (needs ALTA_OUTPOSTS=1, which knows where the settlements are, and ALTA_LOOT). Off without it

READ in the game's files (emulator_out/swarm6/chests/NOTES.md says where):
  - every place where a chest may stand, by kind (data/settlement_chests.json, from the lists of what stands in each settlement);
  - how many are filled (COUNTS: the loot channels of DCR_POI_*_Bandit, and of *_Visitor where the danger is 1), how far apart
    (APART: twice the channel's radius), and that a chest that was emptied comes back after 900 seconds;
  - what stands there: a generic place throws the dice of its own table by the tier of the area (small, ammo, medium, supply box); the
    other places have the one box they were made for. A hideout ("micro") has one Hideout Stash, a stronghold one Stronghold Chest;
  - these two can be looted ONCE by a player, for ever (DR_CombatPoi saves LootedBy), and count once for a settlement;
  - the Stronghold Chest opens after so many of the place's people were killed (UNLOCK, by danger and size).
What is OURS: a hideout's other boxes come back after 900 seconds too (the game fills a place anew when everybody has left for a minute
or two; not taken over: one could loot for ever by walking out and in); where fewer guards stand than UNLOCK asks for, all of them
are enough; the kills are never forgotten; an emptied stash or Stronghold Chest goes away instead of standing open; how many are in
the game at once and from how far. The Camp Supplies lie at the small camps in the wild (camp_chests.py), as in the game.

What was opened, what is left in it, and the kills are the world's (saved as its part "town_chests"): a chest that was partly emptied
is the same one when the player comes back. Which places are filled follows from the world's number and is the same in every run."""
from __future__ import annotations

import json
import logging
import math
import os
import random
from pathlib import Path

from . import events, loot as loot_, spawns
from .. import switches

log = logging.getLogger("ds.town_chests")

FILE = Path(__file__).resolve().parents[2] / "data" / "settlement_chests.json"
PART = "town_chests"
# READ: LootChannelSpawnCounts "MaxUp" of DCR_POIM_Bandit, DCR_POI_SML/MED/LRG_Bandit and of the _Visitor ones: (generic, the other boxes)
COUNTS = {"micro": ((1, 2), (1, 2)), "small": ((8, 8), (4, 4)), "medium": ((30, 30), (15, 15)), "large": ((60, 60), (30, 30))}
VISITORS = {"micro": ((1, 2), (1, 1)), "small": ((5, 5), (3, 3)), "medium": ((20, 20), (8, 8)), "large": COUNTS["large"]}
APART = {"generic": 500.0, "other": 600.0}               # READ: DR_Component_LootContainerSpawner, 2 * ExclusionRadius
AGAIN = 900.0                                            # READ: RespawnRate, seconds
UNLOCK = {1: {"small": 3, "medium": 15}, 2: {"small": 5, "medium": 15, "large": 25}, 3: {"small": 5, "medium": 20, "large": 30},
          4: {"small": 5, "medium": 20, "large": 30}}    # READ: STUI_CombatPOIWorldSettings_Default, ChestUnlockRequirements
RADIUS = {"micro": 2_000.0, "small": 4_000.0, "medium": 8_000.0, "large": 12_000.0}                     # READ: ITF_IPoi InRadius
PICKER = "DataPicker_Container_GenericChest"             # READ: the generic point's own table
STASH, MAIN = "chest_hideout_stash", "poi_main_chest"
MOST = 8                                                 # OURS: in the game at once, 730 bits of every message each
SHOW, HIDE = 5_000.0, 6_500.0                            # OURS: units
NEARER = 500.0                                           # OURS: so much nearer one has to be to take another one's place
CLEAR = 150.0                                            # OURS: a chest is solid: none comes while the player stands so near its place
AT_ONCE = 2                                              # OURS: that come in one look (four looks a second)
RETRY = 5.0                                              # seconds until it is tried again when there was no room
_data: dict | None = None


def enabled() -> bool:
    return switches.on("ALTA_TOWN_CHESTS")


def layouts() -> dict:
    global _data
    if _data is None:
        try:
            _data = json.loads(FILE.read_text(encoding="utf-8"))["places"]
        except (OSError, ValueError, KeyError) as ex:
            log.warning("[CHESTS] no %s (%s): no chests in the settlements", FILE.name, type(ex).__name__)
            _data = {}
    return _data


class Spot:
    """One place that is filled, and what has become of its chest. `n` counts its chests: 0 is the first."""

    def __init__(self, key: str, sort: str, fixed: str | None, at: tuple, yaw: float, once: bool = False) -> None:
        self.key, self.sort, self.fixed, self.at, self.yaw, self.once = key, sort, fixed, at, yaw, once
        self.n, self.again, self.gone = 0, 0.0, False
        self.box = None                                  # loot.Box, kept from the first opening on
        self.number: int | None = None                   # while the game has it

    def opened(self) -> bool:
        return self.box is not None and self.box.holds is not None

    def emptied(self, clock: float) -> None:
        self.box, self.number = None, None
        self.n, self.gone, self.again = self.n + 1, self.once, clock + AGAIN


def _spaced(rows: list, most: int, apart: float, rng: random.Random) -> list:
    """`most` of [(key, fixed, at, yaw)], none nearer to another than `apart`."""
    rows, out = list(rows), []
    rng.shuffle(rows)
    for row in rows:
        if len(out) >= most:
            break
        if all(math.dist(row[2], one[2]) >= apart for one in out):
            out.append(row)
    return out


def spots_of(place, size: str, seed: str) -> list[Spot]:
    """The filled places of one settlement of the real world (heights as the game's own list has them: the game built there)."""
    from .townsfolk import _turned
    lists = layouts().get(place.kind) or {}
    rng = random.Random(f"{seed} chests {place.key}")
    rows = {word: [(f"{word}:{n}", None if word == "generic" else word, *_turned(place, *spot)) for n, spot in enumerate(spots)]
            for word, spots in sorted(lists.items())}
    generic, main, _fires = (rows.pop(word, []) for word in ("generic", "main", "fires"))      # no chest stands at a camp fire
    from . import outlanders                             # ALTA_OUTLANDER_PLACES: their own places are of danger 1; else place.tier
    many = (VISITORS if (outlanders.tier(place) or 1) == 1 else COUNTS)[size]
    out = []
    if size == "micro" and generic:                      # READ: the stash's channel comes first and takes one of the generic places
        stash = generic.pop(rng.randrange(len(generic)))
        out.append(Spot("stash", "stash", STASH, stash[2], stash[3], once=True))
    if main:
        one = rng.choice(main)
        out.append(Spot("main", "main", MAIN, one[2], one[3], once=True))
    for sort, some, (low, high) in (("generic", generic, many[0]), ("other", [r for l in rows.values() for r in l], many[1])):
        out += [Spot(key, sort, fixed, at, yaw) for key, fixed, at, yaw in _spaced(some, rng.randint(low, high), APART[sort], rng)]
    return out


def _generic(rng: random.Random, tier: int, stats: dict | None = None) -> str | None:
    """The kind of chest the game's own table gives for a generic place."""
    by_key = {row.get("key"): kind for kind, row in loot_.boxes().items()}
    return next((by_key[key] for key in loot_.roll(PICKER, rng, tier, stats) if key in by_key), None)


class TownChests:
    """A manager of life.Life."""

    def __init__(self, world, loot, outposts, seed: str = "622") -> None:
        self.world, self.loot, self.outposts, self.seed = world, loot, outposts, seed
        self.server = None
        self.spots: dict[str, list[Spot]] = {}           # place key -> its spots, made when the player first comes near
        self.kills: dict[str, int] = {}                  # place key -> its people that were killed
        self.saved: dict[str, dict] = {}                 # place key -> {spot key: row} of places nobody came near in this run
        self.unused: dict[str, dict] = {}                # the same, of spots that this run does not have: a switch is off
        self.not_before, self.said = 0.0, False
        from .townsfolk import layouts as sizes
        self.size = {kind: row.get("size", "micro") for kind, row in sizes().items()}
        self.places: list = []
        self.use(outposts)

    def use(self, outposts) -> None:
        self.outposts = outposts
        self.places = [p for p in outposts.places if p.source == "read" and p.what != "outpost" and p.kind in layouts() and p.kind in self.size]

    def clock(self) -> float:
        return getattr(self.world, "life_clock", self.world.clock)

    def most(self) -> int:
        """ALTA_CHESTS_SHOWN: how many are in the game at once; MOST without it."""
        word = switches.text("ALTA_CHESTS_SHOWN").strip()
        return min(max(int(word), 1), 30) if word.isdigit() else MOST

    # -- coming and going --
    def step(self, clock: float, x: float, y: float) -> None:
        from . import treasure                           # ALTA_TREASURE_FIRST: a stash and a Stronghold Chest; 0.0 without it
        me, near = self.world.player.position, []
        for place in self.places:
            if math.dist(place.at[:2], (x, y)) > HIDE + 1.5 * RADIUS[self.size[place.kind]] + 3_000.0:
                for spot in self.spots.get(place.key, ()):
                    if spot.number is not None:
                        self._look_after(spot, clock)
                        self._hide(spot)
                continue
            if place.key not in self.spots:
                self._make(place, clock)
            for spot in self.spots[place.key]:
                self._look_after(spot, clock)
                far, more = math.dist(spot.at, me), treasure.reach(spot)
                if spot.number is not None and far > HIDE + more:
                    self._hide(spot)
                if spot.number is not None or (far <= SHOW + more and not spot.gone and clock >= spot.again and not self._stands_on(spot, me)):
                    near.append((far - treasure.lead(spot), spot.key, spot, place))
        near.sort(key=lambda row: row[:2])
        shown = [row for row in near if row[2].number is not None]
        come = 0
        for row in near:
            far, _, spot, place = row
            if come >= spawns.in_one_look(AT_ONCE) or clock < self.not_before:
                break
            if spot.number is not None:
                continue
            if len(shown) >= self.most():                       # the farthest one makes room, when this one is clearly nearer
                last = next((r for r in reversed(shown) if not (r[2].box is not None and r[2].box.busy)), None)
                if last is None or last[0] < far + NEARER:
                    break
                self._hide(last[2])
                shown.remove(last)
            if not self._show(spot, place, clock):
                break
            come += 1
            shown.append(row)
            shown.sort(key=lambda r: r[:2])

    @staticmethod
    def _stands_on(spot: Spot, me: tuple) -> bool:
        return math.dist(spot.at[:2], me[:2]) < CLEAR and abs(spot.at[2] - me[2]) < 200.0

    def _look_after(self, spot: Spot, clock: float) -> None:
        """loot.py takes an emptied chest away itself; here it is written down."""
        if spot.number is None or spot.number in self.world.things:
            return
        if spot.opened() and not spot.box.holds:
            log.info("[CHESTS] %s is emptied%s", spot.box.name, " for ever" if spot.once else f", the next one comes in {AGAIN:.0f} s")
            spot.emptied(clock)
        else:                                            # somebody else took it away (/despawn): it comes back as it was
            self._hide(spot)
            spot.again = max(spot.again, clock + RETRY)

    def _show(self, spot: Spot, place, clock: float) -> bool:
        from . import lawless                            # ALTA_LAWLESS: a Contraband Cache is among the dice there; {} without it
        from . import outlanders                         # ALTA_OUTLANDER_PLACES: their own places are of danger 1; else place.tier
        tier = outlanders.tier(place) or 1
        kind = spot.fixed or _generic(random.Random(f"{self.seed} {place.key} {spot.key} {spot.n}"), tier, lawless.stats(spot.at))
        if spot.box is not None:
            kind = spot.box.kind
        if kind is None:
            spot.gone = True
            return True
        try:
            number = self.loot.add_box(kind, spot.at, spot.yaw)
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing layout: it is tried again
            self.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.info("[CHESTS] not every chest of %s can be there: %s: %s", place.name, type(ex).__name__, ex)
            return False
        box = self.loot.boxes[number]
        if spot.box is not None:                         # opened before: the same box, with what was left in it
            box.holds, box.extras = spot.box.holds, spot.box.extras
        box.tier = tier
        size = self.size[place.kind]
        box.stats = {"POI_Enemy_Visitor" if box.tier == 1 else "POI_Enemy_Bandit": 1.0, f"POI_Is{size.capitalize()}": 1.0}     # READ: DR_CombatPoi
        box.of_town = True                               # local_world.py: it is saved here, not as a chest of the world
        # READ: a stash and a stronghold's chest count once for a settlement, any other chest by itself, also a new one on the same place
        box.ident = f"{place.key}/{spot.key}" + ("" if spot.once else f"#{spot.n}")
        if spot.sort == "main":
            box.locked = lambda: self._locked(place)
        spot.box, spot.number = box, number
        from . import treasure                           # ALTA_TREASURE_QUIET, ALTA_TREASURE_COUNT: nothing without them
        treasure.shown(self, spot, place)
        from . import more_chests
        more_chests.shown(self, spot)
        return True

    def _hide(self, spot: Spot) -> None:
        number, spot.number = spot.number, None
        self.loot.boxes.pop(number, None)                # what is on its way to the backpack stops there; the rest stays in the box
        if spot.box is not None:
            spot.box.busy = False
            if spot.box.holds is None:
                spot.box = None
            elif not spot.box.holds:                     # the last thing was taken a moment ago, loot.py had not removed it yet
                spot.emptied(self.clock())
        self.world.remove_thing(number)

    # -- the Stronghold Chest --
    def needs(self, place) -> int:
        """How many of its people have to be killed: the game's number, or all who stand there when they are fewer."""
        folk = getattr(self.world, "townsfolk", None)
        if folk is None or getattr(self.server, "combat", None) is None:
            return 0                                     # nobody to kill
        from . import townsfolk
        posts = folk.posts.get(place.key)
        guards = sum(post.what == "guard" for post in (townsfolk.posts_of(place, folk.ground) if posts is None else posts))
        from . import outlanders                         # ALTA_OUTLANDER_PLACES: as many as a place of danger 1 asks for
        return min(UNLOCK.get(min(max(outlanders.tier(place) or 1, 1), 4), {}).get(self.size[place.kind], 0), guards)

    def _locked(self, place) -> str:
        left = self.needs(place) - self.kills.get(place.key, 0)
        return f"defeat {left} more of its guards first" if left > 0 else ""     # the game: "Defeat {0} more {1}"

    def on_event(self, what: str, facts: dict) -> None:
        if what != "kill" or facts.get("kind") != "person" or not facts.get("place"):
            return
        key = self._home_of(facts.get("number"))
        if key is None:                                  # nobody of the townsfolk: whoever dies inside a settlement counts for it
            far, key = min(((far, place.key) for place in self.places
                            if (far := math.dist(place.at[:2], facts["place"][:2])) <= RADIUS[self.size[place.kind]]), default=(0.0, None))
        if key is not None:
            self.kills[key] = self.kills.get(key, 0) + 1

    def _home_of(self, number) -> str | None:
        """Where the guard with this number belongs: he runs up to 75 m after the player, out of a small settlement (radius 40 m)."""
        folk = getattr(self.world, "townsfolk", None)
        if folk is None or number is None:
            return None
        return next((key for key, posts in folk.posts.items() for post in posts if post.number == number), None)

    def filled(self, place) -> list[Spot]:               # lawless_events.py has places of its own
        from . import more_chests                        # ALTA_MORE_CHESTS: a Ship's Treasure, caches in lawless strongholds
        return more_chests.with_more(self, place, spots_of(place, self.size[place.kind], self.seed))

    # -- saving --
    def _make(self, place, clock: float) -> None:
        spots = self.spots[place.key] = self.filled(place)
        rows = self.saved.pop(place.key, None) or {}
        if rest := {key: row for key, row in rows.items() if all(key != spot.key for spot in spots)}:
            self.unused[place.key] = rest                # its switch is off (ALTA_MORE_CHESTS): what became of it stays in the save
        for spot in spots:
            row = rows.get(spot.key)
            if row is None:
                continue
            spot.n, spot.gone, spot.again = row["n"], row["gone"] and spot.once, row["again"]
            kind = row.get("kind")
            if row.get("holds") and kind in loot_.boxes():
                spot.box = loot_.Box(loot_.boxes()[kind].get("name") or kind, loot_.boxes()[kind]["table"], holds=dict(row["holds"]))
                spot.box.kind, spot.box.extras = kind, dict(row.get("extras") or {})
        log.info("[CHESTS] %s (%s, tier %d): %d chests", place.name, self.size[place.kind], place.tier or 1, len(spots))

    def dump(self) -> dict:
        """Only what is not as at the beginning. Times are seconds left."""
        clock, out = self.clock(), {}
        for key, rows in (*self.saved.items(), *self.unused.items()):
            out[key] = {spot: {**row, "again": round(max(0.0, row["again"] - clock), 1)} for spot, row in rows.items()}
        for key, spots in self.spots.items():
            rows = {}
            for spot in spots:
                row = {"n": spot.n, "gone": spot.gone, "again": round(max(0.0, spot.again - clock), 1)}
                if spot.opened() and spot.box.holds:
                    row.update(kind=spot.box.kind, holds=dict(spot.box.holds), extras={k: dict(v) for k, v in spot.box.extras.items()})
                elif spot.opened():                      # empty, and in this moment still there
                    row.update(n=spot.n + 1, gone=spot.once, again=AGAIN)
                if row != {"n": 0, "gone": False, "again": 0.0}:
                    rows[spot.key] = row
            if rows:
                out[key] = {**out.get(key, {}), **rows}
        return {"seed": self.seed, "kills": dict(self.kills), "places": out}

    def load(self, saved) -> None:
        if self.spots or self.saved or self.kills or not isinstance(saved, dict) or saved.get("seed") != self.seed:
            return                                       # a kept world: what lives here is newer than what was written down
        clock = self.clock()
        kills, places = saved.get("kills"), saved.get("places")
        self.saved = {key: good for key, rows in (places.items() if isinstance(places, dict) else ()) if (good := _rows_of(rows, clock))}
        self.kills = {key: n for key, n in (kills.items() if isinstance(kills, dict) else ()) if type(n) is int and n > 0}


def _rows_of(rows, clock: float) -> dict:
    """What a save says of the chests of one place. A row that cannot be read is left out alone: with an error here every chest of
    the world would be full again, in this run and in all that follow."""
    out = {}
    for key, row in rows.items() if isinstance(rows, dict) else ():
        try:
            again = float(row["again"])
            if not 0.0 <= again < math.inf:
                raise ValueError("no time")
            out[key] = good = {"n": int(row["n"]), "gone": bool(row["gone"]), "again": clock + again if again else 0.0}
        except (KeyError, OverflowError, TypeError, ValueError) as ex:
            log.warning("[CHESTS] the save's row of %s is left out: %s: %s", key, type(ex).__name__, ex)
            continue
        holds, extras = row.get("holds"), row.get("extras")
        if isinstance(holds, dict) and holds and all(type(n) in (int, float) and 0 < n < math.inf for n in holds.values()):
            good.update(kind=row.get("kind"), holds=holds,
                        extras={k: v for k, v in extras.items() if isinstance(v, dict)} if isinstance(extras, dict) else {})
    return out


def join(server) -> TownChests | None:
    """Called by progression.from_env at every join, after the outposts. A kept world keeps its chests. Never raises."""
    try:
        return _join(server)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[CHESTS] no chests in the settlements: %s: %s", type(ex).__name__, ex)
        return None


def _join(server) -> TownChests | None:
    from . import progress_save
    world = server.world
    loot, outposts, life = getattr(server, "loot", None), getattr(world, "outposts", None), getattr(world, "life", None)
    if not enabled() or loot is None or outposts is None or life is None or not loot_.boxes():
        return None
    before = getattr(world, "town_chests", None)
    if before is not None and before in life.managers and before.loot is loot and before.seed == str(outposts.seed):
        made = before
        made.use(outposts)
    else:
        if before is not None and before in life.managers:
            life.managers.remove(before)
        made = world.town_chests = TownChests(world, loot, outposts, str(outposts.seed))
        life.managers.append(made)
    made.server = server
    made.listener = made.on_event                        # events.forget looks for this very object
    events.listen(made.listener, "kill")                 # progression.from_env has just made everybody forget
    progress_save.keep(progress_save.world_register(server), PART, made.dump, made.load)
    from . import treasure                               # ALTA_TREASURE_...: after the listener above, so that a kill is counted first
    treasure.join(server, made)
    log.info("[CHESTS] chests come to %d settlements when the player is near%s", len(made.places),
             "" if made.places else " (their places are not known in this world)")
    return made
