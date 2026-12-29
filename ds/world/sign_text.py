"""The words of a blank sign stand on its board (ALTA_SIGN_TEXT, off without it). Needs ALTA_HOME=signs. FORM: NEVER SENT.

  ALTA_SIGN_TEXT=1       a sign with words gets the game's own script for it, 2869 (DR_Component_SignText), beside its mesh, on the game's own
                         blank board. More words, with commas: a to h: one of eight other boards (SM_Generic_Sign_Blank_A to _H). The sign's
                         painted picture SMC_Sign_Wall_Blank was not read: SM_Gameplay_Sign_Wall_Blank_A is INFERRED by its name. plain: the board alone, no script.
                         root: the scene is not named, 36 gives it out itself (its bit 21)
  ALTA_SIGN_TEXT_BITS=8  for a hidden run: the branch bits of 2869 in hex

READ DR_Component_SignText: 24 branch bits, 11 variables as Remote (data/script_state.json has both, type 32). State 3 (bit 3) is "there is a text
and a scene", state 4 below it draws the Text Decal at the mesh's socket. States 0 to 2 pass the words on to other scripts (bits 0 to 2). They
are not switched on: script 155 closed the game with its bits of that kind on and draws without them (SEEN, waymarks.py). INFERRED that it is
the same here. If the board stays blank the next to try is 9, then b.
READ DCR_Sign_Wall_Blank_01: socket "Sign", 84 wide, 30 high, grey 191, AlfaSlabOne-Regular_DistanceField, 26 letters, in capitals.
The form of each variable: texts as announced numbers and the colour are SEEN elsewhere; an optional handle (OptionalSceneParent, 16 bytes) is
put together from the two forms that are read (inventory.Optional_, producer.NodeHandle): INFERRED.
OURS: words that are longer than 26 are cut on the board and told whole; new words are a new thing in the old one's place (script variables of a
thing that stands are not sent again). A text number keeps its meaning while the game runs, so there are TEXTS different texts at most; after that
a sign is read as without this file."""
from __future__ import annotations

import logging
import zlib
from dataclasses import replace

from .. import switches
from . import spawns

log = logging.getLogger("ds.sign_text")

SWITCH, BITS_SWITCH = "ALTA_SIGN_TEXT", "ALTA_SIGN_TEXT_BITS"
SCRIPT, BITS = 2869, 1 << 3
SCENE, SOCKET, TEXT, FONT, HIGH, WIDE, LETTERS, COLOR, CAPITALS = 2, 3, 4, 5, 6, 7, 8, 9, 10          # READ: the Remote numbers
MOST_LETTERS = 26                                        # READ
SOCKET_WORD, FONT_NUMBER, BOARD = 32301, 32302, 32303    # announced; the boards a to h are 32304 to 32311
FIRST, TEXTS = 32320, 30                                 # announced: the words
FONT_PATH = "/Game/Alta/UI/Fonts/AlfaSlabOne/AlfaSlabOne-Regular_DistanceField.AlfaSlabOne-Regular_DistanceField"
BOARD_PATH = "/Game/Alta/Gameplay/WorldObjects/Signs/SM_Gameplay_Sign_Wall_Blank_A.SM_Gameplay_Sign_Wall_Blank_A"
OTHER_PATH = "/Game/Alta/Environments/Props/Generic/SM_Generic_Sign_Blank_{0}.SM_Generic_Sign_Blank_{0}"
GIVES_ROOT = 1 << 21                                     # READ DR_Component_Placeable state 11
LOOK, DROPS = 0.5, 10.0
_numbers: dict[str, int] = {}                            # text -> its number, as long as this server runs
_now: "Boards | None" = None


def on() -> bool:
    return switches.on(SWITCH, other=True)


def words() -> set:
    return {w.strip() for w in switches.text(SWITCH).lower().split(",")}


def bits() -> int:
    try:
        return int(switches.text(BITS_SWITCH).strip() or f"{BITS:x}", 16) & (1 << 24) - 1
    except ValueError:
        return BITS


def board() -> tuple[int, str]:
    """(announced number, path) of the board that was chosen."""
    letter = next((w for w in sorted(words()) if len(w) == 1 and w in "abcdefgh"), None)
    return (BOARD + 1 + "abcdefgh".index(letter), OTHER_PATH.format(letter.upper())) if letter else (BOARD, BOARD_PATH)


def number_of(text: str) -> int | None:
    """The announced number of these words; None: all are used. The first try hangs on the words, so that a restarted server says to a game
    that still runs mostly what it said before."""
    if text not in _numbers:
        used, start = set(_numbers.values()), zlib.crc32(text.encode()) % TEXTS
        free = next((n for k in range(TEXTS) if (n := FIRST + (start + k) % TEXTS) not in used), None)
        if free is None:
            return None
        _numbers[text] = free
    return _numbers[text]


class _Link:
    """A producer.NodeHandle inside another value: its Data, then the three numbers (as producer.write_variable_scope writes one)."""

    def __init__(self, handle) -> None:
        self.handle = handle

    def write_delta(self, p) -> int:
        from . import producer
        from .inventory import TAG_PRIM, Asker
        q = Asker(p)
        q.yes()
        for k, number in enumerate((self.handle.entity, self.handle.instance, self.handle.node)):
            if not number:
                q.no()
                continue
            q.yes(TAG_PRIM)
            (producer._write_int16_delta if k == 2 else producer._write_int_delta)(p, number)
        return q.noes


def _scene(handle):
    from .inventory import Optional_
    return Optional_(_Link(handle))


def component(text_number: int, placed_id: int = 2) -> tuple:
    """(2869, branch bits, {variable: value}); `placed_id`: the instance of script 36, whose state 52 draws the board."""
    from . import loot, producer
    from .inventory import AssetRef
    from .party_frame import Color
    values = {SOCKET: producer.Text(SOCKET_WORD), TEXT: producer.Text(text_number), FONT: AssetRef(FONT_NUMBER), HIGH: 30.0, WIDE: 84.0,
              LETTERS: float(MOST_LETTERS), COLOR: Color(191, 191, 191), CAPITALS: True}
    if "root" not in words():
        values[SCENE] = spawns.OwnState(loot.PLACED_DRAWS.node, instance=placed_id, wrap=_scene)
    return SCRIPT, bits(), values


def spawn_of(old, text: str):
    """The spawn of a sign with these words, "" for a blank one, and what has to be announced for it: (spawn, {number: value})."""
    from . import build_solid, loot, producer
    mesh, path = board()
    said = {mesh: producer.ds_asset_id(path)}
    part = build_solid.picture(loot.placed(mesh), {"mesh": mesh})
    parts = [part]
    shown = text[:MOST_LETTERS].rstrip()
    number = number_of(shown) if shown and "plain" not in words() else None
    if number is not None:
        if "root" in words():
            parts[0] = (part[0], part[1] | GIVES_ROOT, part[2])
        parts.append(component(number))
        said.update({SOCKET_WORD: "Sign", FONT_NUMBER: producer.ds_asset_id(FONT_PATH), number: shown})
    ds = spawns.script_data(spawns.RECIPES[loot.BAG_CARRIER], tuple(parts))
    if ds is None:
        raise ValueError("no recorded layout for a sign")
    prompt = (old.ds or {}).get("prompt")
    return replace(old, ds=dict(ds, sign_text=text, sign_says=said, **({"prompt": prompt} if prompt else {})), entity_id=None), said


class Boards:
    def __init__(self, server) -> None:
        self.server, self.world, self.b = server, server.world, server.trade.placing.building
        self._game, self.unused = self.world.things, {}  # announced number -> since when nobody needs it
        self.told_full = False

    def here(self) -> bool:
        return self.world.things is self._game and _now is self

    def step(self) -> None:
        from . import build_far, home_more
        home = home_more.now()
        if home is None or not on():
            return
        asleep = getattr(build_far._now, "asleep", {})
        for n, key in list(self.b.placing.up.items()):
            thing = self.world.things.get(n)
            if key != home_more.BLANK or thing is None or n in asleep:
                continue
            if (thing.spawn.ds or {}).get("sign_text") != home.words(n):
                try:
                    self.write(n, home.words(n))
                except Exception as ex:  # noqa: BLE001 - the old board stays, it is tried again; no room now, mostly
                    log.info("[SIGN] not on the board yet: %s: %s", type(ex).__name__, ex)
        self.tidy()

    def write(self, number: int, text: str) -> int:
        """-> the sign's new number. ValueError: no room; then the old one stands as before."""
        from . import build_far, producer, prompts
        old = self.world.things[number]
        spawn, said = spawn_of(old.spawn, text)
        if any(producer.ANNOUNCED.get(k, v) != v for k, v in said.items()):
            raise ValueError("an announced number has another meaning")
        fresh = {k: v for k, v in said.items() if k not in producer.ANNOUNCED}
        producer.ANNOUNCED.update(said)                  # before what names them: the same message is early enough
        try:
            new = self.world.add_thing(replace(spawn, location=tuple(old.place)))
        except Exception:
            for k in fresh:                              # nothing with it was sent
                producer.ANNOUNCED.pop(k, None)
            raise
        new.entity.rotation = old.entity.rotation
        button = prompts.shown(self.world, number)
        self.world.remove_thing(number)
        n = build_far.Far.renumber(self.b, number, new)
        if button is not None and prompts.shown(self.world, n) is None:
            prompts.show(self.world, n, button.kind, button.name)
        shown = text[:MOST_LETTERS].rstrip()
        if shown and "plain" not in words() and shown not in _numbers and not self.told_full:
            self.told_full = True
            log.warning("[SIGN] %d different texts were on signs: no more until the game is started anew", TEXTS)
        return n

    def tidy(self) -> None:
        """What no sign needs any more is not announced for ever: it is in every message."""
        from . import producer
        mine, used = _said(self.world)
        for n in mine - used:
            if self.world.clock - self.unused.setdefault(n, self.world.clock) >= DROPS:
                producer.ANNOUNCED.pop(n, None)
                del self.unused[n]
        for n in used & set(self.unused):
            del self.unused[n]

    def loop(self) -> None:
        if self.here():
            try:
                self.step()
            except Exception as ex:  # noqa: BLE001 - the words are still told
                log.warning("[SIGN] left out: %s: %s", type(ex).__name__, ex)
            self.world.at(self.world.clock + LOOK, self.loop)


def _said(world) -> tuple[set, set]:
    """(this file's numbers that are announced now, those a thing in the world needs)"""
    from . import producer
    used = set()
    for thing in world.things.values():
        used |= set((getattr(getattr(thing, "spawn", None), "ds", None) or {}).get("sign_says", ()))
    return {SOCKET_WORD, FONT_NUMBER, *range(BOARD, BOARD + 9), *range(FIRST, FIRST + TEXTS)} & set(producer.ANNOUNCED), used


def fits() -> str:
    """"" or why the script cannot be sent: its recorded layout has to be the one this file writes."""
    from . import script_state, sim
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    shape = script_state.state_for(sim.ADIC_RECORDS[SCRIPT], 0) or {}
    if (shape.get("branch_bits"), shape.get("var_type"), shape.get("var_members")) != (24, 32, 11):
        return "script 2869 has another layout than this file knows"
    return ""


def joined(server) -> None:
    """Called by build_tools.joined, after home_more."""
    global _now
    _now = None
    from . import home_more, producer
    if getattr(server, "world", None) is not None:
        mine, used = _said(server.world)
        for n in mine - used:                            # of the join before
            producer.ANNOUNCED.pop(n, None)
    if not on():
        return
    if home_more.now() is None or not home_more.on("signs"):
        log.warning("[SIGN] %s needs ALTA_HOME=signs", SWITCH)
        return
    if why := fits():
        log.warning("[SIGN] left out: %s", why)
        return
    _now = Boards(server)
    _now.loop()
