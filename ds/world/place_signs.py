"""The name of an outpost painted on a board at its shop (25 December 2026). NEW FORM: never sent to the game.

  ALTA_PLACE_SIGNS=1      needs ALTA_OUTPOSTS=1 and places that were READ from a running game (as ALTA_FLAGS). Off: nothing is sent

READ, reader/out/DR_PoiNameSign.txt (script 5447): the game paints the name of the place that OWNS the sign onto the wall behind it: a text decal
[3] with Text = MyPOI.IPoi.DisplayName, 12 deep, so it needs a surface that near. 6 variables as Remote: Font, FitHeight, FitWidth, MyPOI, TextColor,
UpperCase; bits 0 (it takes its settings) and 1 (it has a place). all_DCR.txt, DCR_PoiNameSign_Default: font AlfaSlabOne-Regular_DistanceField, colour
red 200, green 211, blue 202, capitals. DR_Poi.txt (681, Remote: 8 variables, 17 bits): takes its settings (bit 0) and hands out IPoi (bit 7)
with DisplayName [2] and Radius [5].
MEASURED (data/script_state.json): members, bits and kinds of both.
BUILT: one thing (still_piece.py) that carries both scripts: it is the place and its sign at once, and MyPOI names itself. Behind it a blank board of
the game's own (SM_Gameplay_Sign_Wall_Blank_A, script 36, the form SEEN), 84 wide and 30 high (READ, that board's own FitWidth and FitHeight).
UNKNOWN: where the game hangs these signs: the lists of the settlements on this disk do not name them (tools/read_places.py looks for them). The
"sign" of data/outposts.json is ANOTHER one, the CLOSED sign that hangs there at night. OURS: the board hangs above that spot.
INFERRED, a run has to show it: that a decal shines along the thing's own x, so that it falls on the board; that a place may own itself; that the
place-finder of the body (script 713) does nothing with a place that is no stronghold.
Numbers: entities 14657 to 14661; announced 32616 (the font, only if the game had no number for it: it has 4183), 32620 to 32699 (names)."""
from __future__ import annotations

import logging
import math

from . import still_looks, still_piece
from .. import switches

log = logging.getLogger("ds.outposts")

SWITCH = "ALTA_PLACE_SIGNS"
NUMBERS, FONT_NUMBER, NAMES = range(14657, 14662), 32616, range(32620, 32700)
FONT = "/Game/Alta/UI/Fonts/AlfaSlabOne/AlfaSlabOne-Regular_DistanceField"
BOARD = "/Game/Alta/Gameplay/WorldObjects/Signs/SM_Gameplay_Sign_Wall_Blank_A"
SIGN, POI = 5447, 681
S_FONT, S_HIGH, S_WIDE, S_PLACE, S_COLOUR, S_CAPITALS = range(6)
P_NAME, P_RADIUS = 2, 5
SIGN_ON, POI_ON = 1 << 0 | 1 << 1, 1 << 0 | 1 << 7
WIDE, HIGH, COLOUR = 84.0, 30.0, (200, 211, 202)         # READ
OVER, BEFORE, RADIUS = 60.0, 5.0, 2_000.0                # OURS: above the CLOSED sign; so far before the board (the paint is 12 deep)
SEEN, GONE, LOOK = 6_000.0, 7_000.0, 1.0                 # OURS

_names: dict = {}                                        # name -> its number, for as long as the server runs


def on() -> bool:
    return switches.on(SWITCH)


def scripts(number: int, name: int, font: int) -> list:
    """What the thing `number` carries: a place called `name`, and a sign that belongs to it."""
    from .inventory import AssetRef, EntityRef
    from .party_frame import Color
    from .producer import Text
    return [still_piece.quiet_root(),
            (2, POI, dict(still_piece.shape(POI, 17, 8), branch_value=POI_ON, var_values={P_NAME: Text(name), P_RADIUS: RADIUS})),
            (3, SIGN, dict(still_piece.shape(SIGN, 2, 6), branch_value=SIGN_ON, var_values={
                S_FONT: AssetRef(font), S_HIGH: HIGH, S_WIDE: WIDE, S_PLACE: EntityRef(number), S_COLOUR: Color(*COLOUR), S_CAPITALS: True}))]


class Signs:
    def __init__(self, world, outposts) -> None:
        self.world, self.outposts = world, outposts
        self.pieces, self.numbers = still_piece.Pieces(world, NUMBERS), still_looks.Numbers(FONT_NUMBER, (FONT,))
        self.boards: dict = {}                           # place -> the number of its board
        self.said: dict = {}                             # place -> the number of its name
        self.warned: set = set()

    def spots(self) -> dict:
        """{place key: (place, (x, y, z), yaw)} of every outpost that has the spot."""
        from .townsfolk import _turned
        out = {}
        for place in self.outposts.places:
            sign = ((self.outposts.kinds.get(place.kind) or {}).get("stands") or {}).get("sign")
            if isinstance(sign, dict) and sign.get("at"):
                (x, y, z), yaw = _turned(place, *sign["at"])
                out[place.key] = place, (x, y, z + OVER), yaw
        return out

    def _name(self, name: str) -> int | None:
        from . import producer
        from .hud_status import plain
        text = plain(name)
        if text and text not in _names and len(_names) < len(NAMES):
            _names[text] = NAMES[len(_names)]
        number = _names.get(text)
        if number is None:
            return None
        return number if producer.ANNOUNCED.setdefault(number, text) == text else None

    def drop(self, key: str) -> None:
        from . import producer
        self.pieces.take(key)
        self.numbers.give_back(key)
        board, name = self.boards.pop(key, None), self.said.pop(key, None)
        if board in self.world.things:
            self.world.remove_thing(board)
        if name is not None and name not in self.said.values():
            producer.ANNOUNCED.pop(name, None)

    def put(self, key: str, place, at: tuple, yaw: float) -> bool:
        """The board, then its paint. False: no room now."""
        from . import loot, weapons
        number = next((n for n in NUMBERS if n not in self.world.producer.entities), None)
        mesh, name = weapons.asset_number(BOARD), self._name(place.name)
        got = self.numbers.take(key, FONT) if number is not None and mesh is not None and name is not None else None
        if got is None:
            return number is not None                    # it will never work for this one
        self.said[key] = name
        try:
            self.boards[key] = self.world.add_thing(loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), at, yaw)).number
        except ValueError:                               # no room
            self.drop(key)
            return False
        turn = math.radians(yaw)
        before = at[0] + BEFORE * math.cos(turn), at[1] + BEFORE * math.sin(turn), at[2]
        if not self.pieces.put(key, scripts(number, name, got[FONT]), before, yaw):
            self.drop(key)
            return False
        log.info("[OUTPOST] a board says %s", place.name)
        return True

    def clear(self) -> None:
        for key in list(self.boards):
            self.drop(key)

    def show(self) -> None:
        me, near = self.world.player.position, {}
        for key, (place, at, yaw) in self.spots().items():
            if math.dist(at, me) <= (GONE if key in self.boards else SEEN):
                near[key] = math.dist(at, me), place, at, yaw
        for key in [k for k in self.boards if k not in near]:
            self.drop(key)
        for key, (_, place, at, yaw) in sorted(near.items(), key=lambda row: row[1][0]):
            if key not in self.boards and not self.put(key, place, at, yaw):
                break

    def look(self) -> None:
        if _now is not self or not self.pieces.here():
            return
        try:
            self.show()
        except Exception as ex:  # noqa: BLE001 - said once: an outpost without its name is still one
            if str(ex) not in self.warned:
                self.warned.add(str(ex))
                log.warning("[OUTPOST] no name on a board: %s: %s", type(ex).__name__, ex)
        self.world.at(self.world.clock + LOOK, self.look)


_now: Signs | None = None


def joined(server) -> Signs | None:
    """HOOK ds/server.py _join_windows, by name. None without the switch, or where no outpost was read from a running game."""
    global _now
    if _now is not None and _now.world is server.world:
        if not _now.pieces.here():
            _now.pieces.up.clear()                       # these went with the connection
        _now.clear()                                     # a kept world still has its boards
    _now = None
    outposts = getattr(server.world, "outposts", None)
    if not on() or outposts is None:
        return None
    if outposts.source != "read":
        log.info("[OUTPOST] no names on boards: the places are the server's own, no buildings stand there")
        return None
    _now = Signs(server.world, outposts)
    _now.world.at(_now.world.clock + LOOK, _now.look)
    return _now
