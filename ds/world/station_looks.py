"""Fire, smoke, light and noise of a station that works (25 December 2026). NOT SEEN in the game: tested offline only.

  ALTA_STATION_SOUND=1      a stove hisses when it begins, a log knocks when it goes into a saw. One-time sounds, the form SEEN for
                            all of sound.py (needs ALTA_SOUNDS=1). Nothing new for the game
  ALTA_STATION_LOOKS=       NEW FORMS, never sent: one word at a time in a hidden run (1 = all)
      loop    the endless noise: fire, stove, mill, stamps, saw (script 132 [14], as ALTA_PLACED_SOUNDS)
      light   the glow of a furnace, a kiln (132 + 113, as ALTA_FIRE_LIGHT)
      fire    flames in it (2530 [5], as ALTA_FIRE_LIGHT=flame)
      smoke   smoke above it while it works; a thin one while something ready lies in it
Both need ALTA_STATION_WORK with "queue" (station_work.py knows which one works). The campfire is fires.py's.

READ, emulator_out/swarm4/game-side/reader/out: DR_ProcessingStation_*_Effects.txt; which station has which: all_DCR.txt (the kiln has the
primitive furnace's). Working = VisualState_Working, a thin smoke = VisualState_IdleWithOutput. The numbers in KINDS: lights of 10000,
2500 K, radius 800 (blast, industrial) and 1000 (primitive), the blast furnace's fires 70 units to each side, 20 high.
DR_Component_AutoCrafter.txt [47]: Obj_Log_Inserted once for the logs that go in. DR_ProcessingStation_Stove_Effects [4]: Play_Obj_Stove_Cooking_Start.
OURS: a helper beside the station and not its own script, whose question (is IAutoCrafter working?) would need script 446 on it too.
  The game's smoke and furnace fire are effects of the old kind (Cascade: P_Smoke, P_Fire_ProcessingStation). Script 2530 is known to have
  shown the new kind (Niagara) only, so the nearest of those stand for them: NS_SmokeStack_*, NS_Smoke_Chimeny_Small, NS_Fire_Torch.
  How high smoke and fire are: the game hangs them on named points of the mesh (VFX_Smoke, VFX_Fire) whose places are UNKNOWN here.
  One of the blast furnace's four fires is shown, at its middle. NOT BUILT: moving stamps, the blade, wood chips (P_Impact_Wood_Large_Looping).
Numbers: entities 14640 to 14651; announced 32600 to 32611."""
from __future__ import annotations

import logging
import math

from . import still_looks, still_piece
from .. import switches

log = logging.getLogger("ds.station_looks")

SOUND, LOOKS = "ALTA_STATION_SOUND", "ALTA_STATION_LOOKS"
WORDS = ("loop", "light", "fire", "smoke")
NUMBERS, FIRST = range(14640, 14652), 32600
SEEN, GONE, LOOK = 6000.0, 7000.0, 0.5                   # OURS, as fires.py
_VFX, _OBJ = "/Game/Alta/VFX/Particles/", "/Game/Alta/Audio/Object/"
BURNS, THIN = _OBJ + "Fire/AAE_Obj_Fire_Burning_Lp", _VFX + "Smoke/NS_Smoke_Chimeny_Small"
BRICK, BIG = _VFX + "Smoke/NS_SmokeStack_Brick_Chimney", _VFX + "Smoke/NS_SmokeStack_Industrial_Large"
TORCH, HEARTH = _VFX + "Fire/NS_Fire_Torch", _VFX + "Fire/NS_Fireplace_Idle"
STAMPS, GRINDS = _OBJ + "StampMill/AAE_Obj_StampMill_Processing_Lp", _OBJ + "KitchenMill/AAE_Obj_KitchenMill_Processing_Lp"
COOKS, SAWS = _OBJ + "Stove/AAE_Obj_Stove_Cooking_Lp", _OBJ + "Saw/AAE_Saw_Processing_Lp"
PATHS = (BURNS, THIN, BRICK, BIG, HEARTH, STAMPS, GRINDS, COOKS, SAWS)      # TORCH has a number of the game's own
PRIMITIVE = dict(loop=BURNS, fire=(TORCH, (0.0, 0.0, 40.0)), light=(1000.0, 20.0, 10.0), smoke=(THIN, 130.0), rest=True)
# word or key of a station -> its noise, (flame, where), (radius, source size, above the flame), (smoke, how high), thin smoke at rest
KINDS = {
    "processing_station_industrial_furnace": dict(loop=BURNS, fire=(TORCH, (0.0, 40.0, 40.0)), light=(800.0, 0.0, 12.0), smoke=(BIG, 300.0), rest=True),
    "furnace": PRIMITIVE, "kiln": dict(PRIMITIVE, smoke=(BRICK, 220.0)),
    "blast_furnace": dict(loop=BURNS, fire=(HEARTH, (0.0, 0.0, 20.0)), light=(800.0, 6.0, 25.0), smoke=(BIG, 400.0), rest=False),
    "stove": dict(loop=COOKS, smoke=(THIN, 200.0), rest=True),
    "stamp_mill": dict(loop=STAMPS), "kitchen_mill": dict(loop=GRINDS), "sawmill": dict(loop=SAWS), "pedal_saw": dict(loop=SAWS),
}
ONCE = {"stove": "Play_Obj_Stove_Cooking_Start", "sawmill": "Play_Obj_Log_Inserted_3P", "pedal_saw": "Play_Obj_Log_Inserted_3P"}


def words() -> frozenset:
    said = switches.text(LOOKS).strip().lower()
    if switches.is_on(said):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in said.replace("+", ",").split(",")) & frozenset(WORDS)


def kind_of(key: str, word: str) -> dict | None:
    return KINDS.get(key.removesuffix("_lootable")) or KINDS.get(word)


def helpers(kind: dict, state: str, shows: frozenset) -> list[tuple]:
    """[(name, flame or smoke or None, light, noise, where from the station's foot)] of one station. `state`: "work" or "rest"."""
    out = []
    if state == "work":
        flame, at = kind.get("fire") or (None, (0.0, 0.0, 50.0))
        flame = flame if "fire" in shows else None
        glow = kind.get("light") if "light" in shows else None
        loop = kind.get("loop") if "loop" in shows else None
        if flame or glow or loop:
            out.append(("work", flame, glow, loop, at))
    smoke = kind.get("smoke")
    if "smoke" in shows and smoke and (state == "work" or kind.get("rest")):
        out.append(("smoke", smoke[0] if state == "work" else THIN, None, None, (0.0, 0.0, smoke[1])))
    return out


class Looks:
    def __init__(self, work) -> None:
        self.work, self.world, self.shows = work, work.world, words()
        self.pieces = still_piece.Pieces(self.world, NUMBERS)
        self.numbers = still_looks.Numbers(FIRST, PATHS)
        self.up: dict = {}                               # station -> (its state, its place, the names of its helpers)
        self.was: dict = {}                              # station -> its state at the last look
        self.warned: set = set()

    def here(self) -> bool:
        return _now is self and self.pieces.here()

    def states(self) -> dict:
        """{station: "work" or "rest"}, the ones that are near and have something to show or tell."""
        work, me, out = self.work, self.world.player.position, {}
        for number in work.numbers():
            if work.word(number) == "campfire" or math.dist(self.world.things[number].place, me) > (GONE if number in self.up else SEEN):
                continue
            machine = work.machines.get(work._where(number))
            if machine is None or machine.empty():
                continue
            state = work.state(machine, number)
            if state == "work" and machine.lanes:
                out[number] = "work"
            elif machine.out.slots:
                out[number] = "rest"
        return out

    def drop(self, number: int) -> None:
        for name in self.up.pop(number, (None, None, ()))[2]:
            self.pieces.take(name)
            self.numbers.give_back(name)

    def put(self, number: int, state: str) -> bool:
        """False: something found no room; it is tried again at the next look."""
        thing, names, whole = self.world.things[number], [], True
        kind = kind_of(self.work.key_of(number), self.work.word(number))
        for part, effect, glow, loop, at in helpers(kind, state, self.shows) if kind else ():
            name = number, part
            got = self.numbers.take(name, *(p for p in (effect, loop) if p))
            if got is None:
                continue                                 # its number means something else: it stays without
            light = still_looks.lamp((0.0, 0.0, glow[2]), radius=glow[0], source=glow[1]) if glow else None
            scripts = still_looks.parts(got.get(effect), light, got.get(loop))
            spot = still_looks.turned(thing.place, still_looks.yaw_of(thing), *at)
            try:
                stood = self.pieces.put(name, scripts, spot)
            except Exception:
                self.numbers.give_back(name)
                raise
            if stood:
                names.append(name)
            else:
                self.numbers.give_back(name)
                whole = False
        self.up[number] = state, thing.place, tuple(names)
        return whole

    def show(self) -> None:
        now, me = self.states(), self.world.player.position
        if self.shows:
            for number in [n for n, (state, place, _) in self.up.items() if now.get(n) != state or self.world.things[n].place != place]:
                self.drop(number)
            for number in sorted((n for n in now if n not in self.up), key=lambda n: math.dist(self.world.things[n].place, me)):
                if not self.put(number, now[number]):
                    self.drop(number)
                    break
        if switches.on(SOUND):
            from . import sound
            for number, state in now.items():
                if state == "work" and self.was.get(number) != "work" and (once := ONCE.get(self.work.word(number))):
                    sound.play(self.world, once, place=self.world.things[number].place)
        self.was = now

    def look(self) -> None:
        if not self.here():
            return
        try:
            self.show()
        except Exception as ex:  # noqa: BLE001 - said once: the stations work on without it
            if str(ex) not in self.warned:
                self.warned.add(str(ex))
                log.warning("[WORK] a station is not shown working: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)


_now: Looks | None = None


def joined(server) -> Looks | None:
    """HOOK ds/server.py _join_windows, by name, after "station_work"."""
    global _now
    if _now is not None:
        _now.numbers.clear()                             # the numbers of the join before
    _now = None
    if not (words() or switches.on(SOUND)):
        return None
    from . import station_work
    work = station_work.of(getattr(server, "trade", None))
    if work is None or not station_work.has("queue"):
        log.info("[WORK] %s and %s need ALTA_STATION_WORK with the word queue", SOUND, LOOKS)
        return None
    me = _now = Looks(work)
    me.was = dict.fromkeys(me.states(), "work")          # what works at the join began before it
    me.world.at(me.world.clock + LOOK, me.look)
    return me
