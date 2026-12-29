"""What a lost outpost looks like while nobody trades there (25 December 2026). NOT SEEN in the game: tested offline only.

  ALTA_OUTPOST_RUIN=debris        (1 means this) broken crates and wood lie between the houses of an outpost that was lost in an outpost
                                  defence, until it is back. Single meshes with numbers of the game's own (script 36): the form SEEN
  ALTA_OUTPOST_RUIN=debris,smoke,fire     NEW FORMS, never sent: smoke over two of its houses, two fires (still_looks.py)
Needs ALTA_OUTPOST_DEFENCE=1 and what that needs. With ALTA_FLAGS its flag is taken down too.

READ, reader/out/DR_Outpost_Destroyed.txt (script 3455): while an outpost is lost the game loads a second set of houses, the ruined ones (a prefab),
tells everything there that can look destroyed to do so, and hides the flags. NOT BUILT: that set of houses. No prefab was ever sent, the variable
that names it (Prefab) is not sent to a client at all in Remote form, and the script finds its place through GetOwningPOI, a thing we do not
have. The whole houses stay as they are, for the game draws them itself; this lies between them.
OURS: what lies there, how much, where (by dice of the outpost's own, so the same every time), smoke and fires at all.
Numbers: entities 14652 to 14655; announced 32612 to 32613."""
from __future__ import annotations

import logging
import math
import random

from . import still_looks, still_piece
from .. import switches

log = logging.getLogger("ds.events.ruin")

SWITCH, WORDS = "ALTA_OUTPOST_RUIN", ("debris", "smoke", "fire")
NUMBERS, FIRST = range(14652, 14656), 32612
_PROPS = "/Game/Alta/Environments/Props/"
MESHES = (_PROPS + "Debris/Meshes/SM_DebrisPile_NoSkirt_Wood_F", _PROPS + "Generic/SM_Generic_CrateSmall_Broken_A",
          _PROPS + "Generic/SM_Generic_CrateSmall_Broken_A1", _PROPS + "Generic/SM_Generic_CrateSmall_Broken_A2")
SMOKE, FIRE = "/Game/Alta/VFX/Particles/Smoke/NS_SmokeStack_Industrial_Large", "/Game/Alta/VFX/Particles/Fire/NS_Fire_Torch"
PIECES, ROUND = 9, (350.0, 1_700.0)                      # OURS: how many lie there, how far from the middle
APART, HOUSE_HIGH, FLAME_HIGH = 220.0, 350.0, 15.0       # OURS
SEEN, GONE, LOOK = 9_000.0, 11_000.0, 1.0                # OURS


def words() -> frozenset:
    said = {w.strip() for w in switches.text(SWITCH).lower().replace("+", ",").split(",")}
    return frozenset(({"debris"} if any(switches.is_on(w) for w in said) else set()) | said & set(WORDS))


def spots(place, middle, ground) -> dict:
    """{"debris": [(x, y, z, turn)], "smoke": [...], "fire": [...]} of one outpost, the same at every call."""
    dice, out = random.Random(f"{place.key} ruin"), {word: [] for word in WORDS}
    for _ in range(600):
        if len(out["debris"]) >= PIECES and len(out["smoke"]) >= 2 and len(out["fire"]) >= 2:
            break
        a, r = dice.uniform(0.0, math.tau), dice.uniform(*ROUND)
        x, y, turn = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a), round(dice.uniform(0.0, 360.0), 1)
        if ground.house(x, y):
            if len(out["smoke"]) < 2 and all(math.dist((x, y), s[:2]) > 600.0 for s in out["smoke"]):
                out["smoke"].append((x, y, ground(x, y) + HOUSE_HIGH, turn))
        elif ground.usable(x, y) and all(math.dist((x, y), s[:2]) > APART for word in ("debris", "fire") for s in out[word]):
            if len(out["fire"]) < 2 and len(out["debris"]) >= 2 * (len(out["fire"]) + 1):
                out["fire"].append((x, y, ground(x, y) + FLAME_HIGH, turn))
            elif len(out["debris"]) < PIECES:
                out["debris"].append((x, y, ground(x, y), turn))
    return out


class Ruins:
    def __init__(self, server, defence) -> None:
        self.world, self.defence, self.shows = server.world, defence, words()
        self.pieces, self.numbers = still_piece.Pieces(self.world, NUMBERS), still_looks.Numbers(FIRST, (SMOKE,))
        self.key, self.lie, self.left = None, [], []     # the outpost shown; what lies there; what has still to come
        self.warned: set = set()

    def here(self) -> bool:
        return _now is self and self.pieces.here()

    def near(self):
        """The nearest lost outpost, or None."""
        me, outposts = self.world.player.position, self.defence._outposts()
        rows = [(math.dist(p.at[:2], me[:2]), p.key, p) for p in outposts.outposts() if p.key in self.defence.lost]
        far, _, place = min(rows, default=(math.inf, "", None), key=lambda row: row[:2])
        return place if far <= (GONE if place is not None and place.key == self.key else SEEN) else None

    def clear(self) -> None:
        for number in self.lie:
            if number in self.world.things:
                self.world.remove_thing(number)
        for name in list(self.pieces.up):
            self.pieces.take(name)
            self.numbers.give_back(name)
        self.key, self.lie, self.left = None, [], []

    def show(self) -> None:
        from . import outpost_defence
        place = self.near()
        if self.key is not None and (place is None or place.key != self.key):
            self.clear()
        if place is None:
            return
        if self.key is None:
            ground = outpost_defence.Ground(self.defence.bandits.land, place)
            found = spots(place, self.defence.middle_of(place) or place.at, ground)
            self.key = place.key
            self.left = [(word, n, spot) for word in WORDS if word in self.shows for n, spot in enumerate(found[word])]
            log.info("[DEFENCE] %s lies in ruins: %d pieces", place.name, len(self.left))
        for _ in range(3):                               # a few at each look: every one takes room in a message
            if not self.left:
                return
            if not self._put(*self.left[0]):
                return                                   # no room now: at the next look
            self.left.pop(0)

    def _put(self, word: str, n: int, spot: tuple) -> bool:
        from . import loot, weapons
        if word == "debris":
            mesh = weapons.asset_number(MESHES[n % len(MESHES)])
            if mesh is None:
                return True
            try:
                self.lie.append(self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), spot[:3], spot[3])).number)
            except ValueError:                           # no room
                return False
            return True
        name, path = (word, n), SMOKE if word == "smoke" else FIRE
        got = self.numbers.take(name, path)
        if got is None:
            return True
        light = still_looks.lamp((0.0, 0.0, 40.0), radius=1000.0, source=20.0) if word == "fire" else None
        if self.pieces.put(name, still_looks.parts(got[path], light), spot[:3]):
            return True
        self.numbers.give_back(name)
        return False

    def look(self) -> None:
        if not self.here():
            return
        try:
            self.show()
        except Exception as ex:  # noqa: BLE001 - said once: the outpost is shut all the same
            self.left = []
            if str(ex) not in self.warned:
                self.warned.add(str(ex))
                log.warning("[DEFENCE] a lost outpost is not shown in ruins: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)


_now: Ruins | None = None


def hides_flag(key: str) -> bool:
    """HOOK flags.Flags.show. READ: DR_Outpost_Destroyed [5]."""
    return _now is not None and key in _now.defence.lost


def joined(server) -> Ruins | None:
    """HOOK ds/server.py _join_windows, by name, after "world_events"."""
    global _now
    if _now is not None:
        if _now.world is server.world:                   # a kept world still has what lay there in the join before
            if not _now.pieces.here():
                _now.pieces.up.clear()                   # these went with the connection
            _now.clear()
        _now.numbers.clear()
    _now = None
    if not words():
        return None
    from . import outpost_defence, world_events
    events = world_events.of(server.world)
    defence = next((e for e in getattr(events, "events", ()) if isinstance(e, outpost_defence.OutpostDefence)), None)
    if defence is None or defence.missing():
        log.warning("[DEFENCE] %s needs ALTA_OUTPOST_DEFENCE=1 and what that needs", SWITCH)
        return None
    me = _now = Ruins(server, defence)
    me.world.at(me.world.clock + LOOK, me.look)
    return me
