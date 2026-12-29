"""The party frame at the top left of the screen: a small diamond, the player's name and a health line. Switch:
ALTA_PARTY_FRAME=1 (off: nothing is sent, the bytes are the same as before).

The game's own frame, fed for the player alone. READ emulator_out/swarm4/game-side/reader/out/DR_PartyMember.txt:
  script 1366 (DR_PartyMember, on the player's body): its state 4 finds the place "PartyPanel" in the HUD and keeps it in
      ContainerHandle; its state 3 makes one copy of part 4050 for each member of the party. THE CAUSE that the frame was
      missing: neither script was ever sent.
  part 4050 (RootScript_Proxy0): its state 0 is the widget WBP_Teammate_HUD in that place: PlayerName, the health of
      CurrentPartyMember (his ITF_IHealth, script 34, which the body has already), the colour of the diamond.
OURS: in the game the list is "the members except yourself", so somebody alone sees no frame in this build. The body runs in
Simulated mode, where the server says which copies there are: it names one, for the player.
The layouts are the recorded ones (data/script_state.json) and are checked before anything is sent.

SEEN in five hidden runs (024741 to 032323): name, blue diamond, and the line at 40% after /damage 60 (025915).

Costs MEASURED (tests/test_party_frame.py): in each telling of the body, not in every message; nothing when the menus have
announced the name already, else 40 bits and 8 for each letter in every message.
The name is the player's own (it comes with the join): it is never written in a log. ALTA_PARTY_FRAME_NAME=Test Rider shows
that one instead, for a test run whose pictures are kept."""
from __future__ import annotations

import logging
import os

from .. import switches

log = logging.getLogger("ds.party_frame")

SWITCH = "ALTA_PARTY_FRAME"
NAME_NUMBERS = range(13600, 13610)                       # announced texts; only when the menus do not announce the name
HUD = 279
PARTY, PARTY_NODES = 1366, 66                            # 25 states and 41 actions
ROOM = 1177                                              # bits in a telling of the body (MEASURED)
MEMBERS, CONTAINER, COLORS, LEADER = 0, 5, 6, 10
EACH, PANEL = 3, 4                                       # its states: a copy for each member, the place in the HUD
MEMBER = 4050
NAME, COLOR, WHO = 1, 3, 4
LINKED, HAS_NAME, ONLINE = 1 << 0, 1 << 9, 1 << 10
COLOR_SET = 1281                                         # STUI_PartyColors_Default
FIRST_COLOR = (31, 161, 255)                             # its first colour, red green blue (READ all_STUI.txt): the party's first member
FIRST = 1910                                             # instance numbers on the body: above the hands (1902), below the tips (2000)
TEXT, ENTITIES, STRUCT = "14d447aa8", "14d3f93d0", "14d394fa0"
SHAPES = {PARTY: (18, 41, {MEMBERS: (16, ENTITIES), CONTAINER: (16, STRUCT), COLORS: (8, STRUCT), LEADER: (4, STRUCT)}),
          MEMBER: (8, 17, {NAME: (16, TEXT), COLOR: (4, STRUCT), WHO: (4, STRUCT)})}
_now: "Frame | None" = None
_fit: list = []


def on() -> bool:
    return switches.on(SWITCH, other=True)


def shape_of(netid: int, mode: int = 2) -> dict | None:
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    if not 0 <= netid < len(sim.ADIC_RECORDS) or not isinstance(sim.ADIC_RECORDS[netid], int):
        return None
    return script_state.state_for(sim.ADIC_RECORDS[netid], mode)


def differs(shapes: dict, mode: int = 2) -> str:
    """"" when the recorded layouts are those in `shapes` {script: (members, bits, {member: kind})}; else what is not.
    A value of another kind than the game expects crashes it."""
    for netid, (members, bits, kinds) in shapes.items():
        shape = shape_of(netid, mode)
        if shape is None:
            return f"the layout of script {netid} is not recorded"
        if (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
            return f"script {netid} has another layout"
        have = shape.get("var_kinds") or []
        if any(tuple(have[m]) != kind for m, kind in kinds.items()):
            return f"a variable of script {netid} is of another kind"
    return ""


def fits() -> str:
    if not _fit:
        _fit.append(differs(SHAPES))
    return _fit[0]


def announce(name) -> int | None:
    """The number the game is told this name by, from the next message on; None: there is no name, or no number."""
    from . import menus, producer
    text = menus.plain_name(name)
    if not text:
        return None
    if "character" in menus.chosen():
        number = menus.name_number(name)
        if number is not None and producer.ANNOUNCED.get(number) == text:
            return number
    number = next((n for n in NAME_NUMBERS if producer.ANNOUNCED.get(n) == text), None)
    if number is None:
        number = next((n for n in NAME_NUMBERS if n not in producer.ANNOUNCED), None)
        if number is None:
            return None
        producer.ANNOUNCED[number] = text
    return number


def copies(rows: list):
    """What a "for each" state is told about its copies: [(instance number, value)], the value an inventory.EntityRef or the
    64-bit id of an asset. The form of the money lines (purse.copies_list, SEEN) and of entities (READ 1472c8480,
    mail_window.entity_copies), with instance numbers above 255 (READ 146f1e930, tip_widget.asset_copies)."""
    from .inventory import TAG_DSAS, Asker, _write_count_delta
    from .producer import BitWriter
    w, before = BitWriter(), 0
    for number, value in rows:
        w.write_bit(1)                                   # one more
        _write_count_delta(w, number - before)
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        if isinstance(value, int):
            q.yes(TAG_DSAS)
            w.write_bits(value & 0xFFFFFFFF, 32)         # in this list alone an asset is its 8 raw bytes
            w.write_bits(value >> 32, 32)
        else:
            q.noes = value.write_delta(w)
        q.yes()                                          # the end
    w.write_bit(0)
    return w


class Color:
    """A colour variable (FColor, READ types_live.txt 6cde07e5: four bytes, in Unreal's order blue, green, red, how solid).
    A byte goes as a difference against 0 (READ hudbars/149e8e9d0.c): `11` = 0, `0` sign and 4 bits, `10` sign and 8 bits.
    A colour that is not sent is nothing at all, so the diamond would not be seen."""

    def __init__(self, red: int, green: int, blue: int, solid: int = 255) -> None:
        self.bytes = (blue, green, red, solid)
        if not all(isinstance(b, int) and 0 <= b < 256 for b in self.bytes):
            raise ValueError("a colour is made of numbers from 0 to 255")

    def write_delta(self, p) -> int:
        from .inventory import TAG_PRIM, Asker
        q = Asker(p)
        for b in self.bytes:
            if not b:
                q.no()
                continue
            q.yes(TAG_PRIM)
            for bit in ((0, 0) if b < 16 else (1, 0, 0)):
                p.write_bit(bit)
            p.write_bits(b, 4 if b < 16 else 8)
        return q.noes


class Frame:
    def __init__(self, number: int) -> None:
        self.number = number

    def parts(self, entity: int) -> list:
        """[(instance number, script, state)]: the party script and its one copy."""
        from . import producer
        from .inventory import AssetRef, EntityRef, ListOf
        me = EntityRef(entity)
        party = dict(shape_of(PARTY), branch_value=0, nodes=PARTY_NODES, custom_data={EACH: copies([(FIRST + 1, me)])},
                     var_values={MEMBERS: ListOf(me), CONTAINER: producer.NodeHandle(entity, FIRST, PANEL),
                                 COLORS: AssetRef(COLOR_SET), LEADER: me})
        copy = dict(shape_of(MEMBER), parent=FIRST, branch_value=LINKED | HAS_NAME | ONLINE,
                    var_values={NAME: producer.Text(self.number), COLOR: Color(*FIRST_COLOR), WHO: me})
        return [(FIRST, PARTY, party), (FIRST + 1, MEMBER, copy)]


def joined(server) -> "Frame | None":
    """Once for each join. HOOK: ds/server.py, _join_windows. Never raises."""
    global _now
    _now = None
    if not on():
        return None
    try:
        why = fits()
        if why:
            log.warning("[PARTY] %s is left out: %s", SWITCH, why)
            return None
        number = announce(switches.text(SWITCH + "_NAME") or getattr(getattr(server, "begun_play", None), "character_name", ""))
        if number is None:
            log.warning("[PARTY] no frame: the join brought no name that can be shown")
            return None
        _now = Frame(number)
        world = getattr(server, "world", None)
        if getattr(world, "room_bits", None) is not None:
            world.room_bits -= ROOM                      # the body was measured without the frame
        changed = getattr(getattr(server, "panels", None), "_changed", None)
        if callable(changed):
            changed()                                    # the body's scripts were made before this: they go again
        log.info("[PARTY] the frame with the player's own name and health is on")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[PARTY] %s is left out: %s: %s", SWITCH, type(ex).__name__, ex)
        _now = None
    return _now


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the frame's two among them. The same list without the switch or before `joined`.
    HOOK: ds/server.py, wire_instances. Never raises."""
    if _now is None or not on():
        return instances
    try:
        from . import producer
        if _now.number not in producer.ANNOUNCED:
            return instances                             # a number the game was never told crashes it
        have = {row[1] for row in instances}
        if HUD not in have or PARTY in have:
            return instances
        return sorted([*instances, *_now.parts(entity)], key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[PARTY] the frame could not be written: %s: %s", type(ex).__name__, ex)
        return instances
