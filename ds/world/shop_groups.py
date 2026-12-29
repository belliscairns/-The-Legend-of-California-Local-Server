"""The shelf of a shop under its own headings: "Limited Time Only!", "Food", "Wares" (26 December 2026; the owner: "limited time only
items", with a picture of the game's shop). NOTHING HERE WAS IN A GAME.

  ALTA_SHOP_GROUPS=1   needs ALTA_SHOP_WINDOW=buy or sell and ALTA_WINDOW_PAGES. Off: all goods under one heading, every byte as before.

READ (reader/out/DR_Lib_Vendor.txt): the vendor procedure (3800) makes one part RootScript_Proxy1 (2560) for each group; its heading is
List.Title, its place List.DisplayIndex, and the gold frame is List.isLimitedTimeOnly, members 0, 8 and 6 of STU_VendorList_GroupResult
(743). A click in a row sets SelectedGroupIdx and SelectedRowIdx, both from 0. Which goods lie in which group: shops.groups.
INFERRED: the group that is called "Limited Time Only!" is the one with isLimitedTimeOnly.
NEW FORMS: several groups in the list (shop_sale.py's "Buy back" is the same, never seen either), a Bool and a Number in the record.
ALL THE GOODS (27 December 2026; the owner: "buy menu in stores like wood store isnt listing all items they are hidden behind like a more
option"). READ (the same file, states 3 and 4 of 2560): every row of every list is in the window, which scrolls; there is no page to turn.
MEASURED, run 20261226-232043: "the messages have room for 2 rows only", for a shelf of 9, because a row was reckoned at 2,064 bits and
the frame at 4,800, and never more than 14 rows. Now the shelf is reckoned as it is (`need`, MEASURED) and is as long as it is. With too little
room it goes without the pictures, and only when even that is too much the row "More >" comes (OURS); more room while it is open: more rows.
NOT THERE: the column STOCK. It counts List.InstantiatedItemStacks, a list of lists of records that this server cannot write yet; how
many are left stands in the name, as before.
OURS: at most GROUPS groups at once (no shop has more than 7); what comes after them stands in the last one.
Numbers: script instances 21820 to 21979 on the body, entered for this file in project-status/05-entity-sync/ANNOUNCING_NUMBERS.md
(28 December 2026). 21820 to 21899 were part of the row of swarm 13, round 2 (21700 to 21899); FOUND by a search of ds/: of that row
only 21740 to 21745 are used as instances (aim_zoom.py, crosshair.py, tool_wheel.py), so nothing clashes, and the row now ends at 21819.
headshot.py's 21800 to 21899 and animal_voice.py's 21700 to 21799 are ANNOUNCED numbers, another kind of number: no clash either."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.shop_window")

SWITCH = "ALTA_SHOP_GROUPS"
LIMITED = "Limited Time Only!"
IS_LIMITED_TIME, DISPLAY_INDEX = 6, 8                    # members of record 743
GROUPS = 8
PARTS_FIRST, EACH = 21820, 20                            # instances on the body: a group and its rows, for the second group on
MORE_FIRST = PARTS_FIRST + (GROUPS - 1) * EACH           # and EACH rows of the first group, after those that shop_window.py has for it
NUMBERS = range(PARTS_FIRST, MORE_FIRST + EACH)          # 21820 to 21979: this file's row in ANNOUNCING_NUMBERS.md (the test looks)
# Bits of a message, MEASURED over seven shops with the switches of 26 December (one row 1,276 and with no picture 960; one heading 1,106
# and 960; the frame 229), with some air; a name or a heading also has its text, a picture without a number of its own that number.
FRAME_BITS, ROW_BITS, BARE_BITS, HEAD_BITS, TEXT_BITS, PICTURE_BITS = 1500, 1330, 1000, 1160, 48, 90


class Group:
    def __init__(self, title: str, first: int) -> None:
        self.title, self.first, self.count, self.number = title, first, 0, None        # its first row in window.rows, how many

    limited = property(lambda self: self.title == LIMITED)


def on() -> bool:
    return switches.on(SWITCH)


def need(window, part: list, groups: list, bare: bool) -> int:
    """What the open window takes of a message with these rows under these headings; `bare`: without their pictures."""
    from . import shop_window as w
    names = sum(TEXT_BITS + 8 * len(window._name(row)) for _, row in part)
    heads = sum(TEXT_BITS + 8 * len(group.title) for group in groups) + max(1, len(groups)) * (BARE_BITS if bare else HEAD_BITS)
    texts = 3 * TEXT_BITS + 8 * (w.NAME_LETTERS + 2 * w.NOTE_LETTERS)            # the title, the hint, what a click could not do
    return FRAME_BITS + texts + names + heads + len(part) * (BARE_BITS if bare else ROW_BITS + PICTURE_BITS)


def _groups(part: list, names: list, slots: int) -> list:
    """The headings of these rows. `slots`: how many rows of the first group shop_window.py has."""
    groups: list[Group] = []
    for at, (place, _) in enumerate(part):
        title = names[place] if 0 <= place < len(names) else None                  # None: a row that turns the page
        full = groups and groups[-1].count >= (slots + EACH if len(groups) == 1 else EACH - 1)     # then the heading stands there twice
        if not groups or (len(groups) < GROUPS and (full or (title is not None and title != groups[-1].title))):
            groups.append(Group(title or (groups[-1].title if groups else ""), at))
        groups[-1].count += 1
    return groups


def cut(window, shelf: list, most: int, _room: int) -> tuple:
    """HOOK shop_window.Window.fill, around its _cut. -> (the rows that are shown now, the groups they stand in; none: one heading).
    Under headings the whole shelf, whatever `most` says, when the messages have room for it."""
    if not on() or window.page is not None or not shelf:
        return window._cut(shelf, most), []
    from . import shop_window as w
    names = [group["title"] for group in window.trade.shops.groups(window.keeper) for _ in group["rows"]]
    free, slots, first = window.free(), len(w._parts.get("rows") or ()), window.first
    looks = (False, True) if w.pictures() else (True,)

    def fits(part: list, groups: list, bare: bool) -> bool:
        held = [slots + EACH] + [EACH - 1] * GROUPS if groups else [slots]
        return all(group.count <= n for group, n in zip(groups or [Group("", 0)], held)) and (bool(groups) or len(part) <= slots) \
            and need(window, part, groups, bare) <= free
    window.first = 0
    part = window._cut(shelf, len(shelf) + EACH)         # with the rows that are no goods, without ALTA_SHOP_CLEAN
    groups = _groups(part, names, slots)
    for bare in looks:
        if fits(part, groups, bare):
            window.bare, window.short = bare and len(looks) > 1, bare and len(looks) > 1
            return part, groups
    window.first, window.bare, window.short = first, len(looks) > 1, True
    for many in range(len(part) - 1, 0, -1):
        part = window._cut(shelf, many)
        for groups in (_groups(part, names, slots), []):
            if fits(part, groups, True):
                return part, groups
    return [], []


def _numbers(at: int) -> tuple:
    """The instances of the group at this place (from 1): its own and those of its rows."""
    first = PARTS_FIRST + (at - 1) * EACH
    return first, [first + 1 + k for k in range(EACH - 1)]


def _first_rows() -> list:
    """The instances of the rows of the first group."""
    from . import shop_window as w
    return [*(w._parts.get("rows") or ()), *range(MORE_FIRST, MORE_FIRST + EACH)]


def row_at(window, instance: int) -> int | None:
    """Which of window.rows the row with this instance is; None: not a row of these groups."""
    for at, group in enumerate(getattr(window, "groups", ())):
        if instance in (rows := _numbers(at)[1] if at else _first_rows()):
            return group.first + rows.index(instance)
    return None


def _record(group: Group, at: int, rows: list):
    from . import shop_window as w
    record = w.group_record(group.number, rows)
    record.values[DISPLAY_INDEX] = float(at)
    if group.limited:
        record.values[IS_LIMITED_TIME] = True
    return record


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the shelf in its groups; the same list while there is nothing to divide.
    HOOK: ds/server.py, wire_instances. All of it or nothing. Never raises."""
    from . import shop_window as w
    window, parts = w._now, w._parts
    groups = getattr(window, "groups", None)
    if not groups or not on() or w.IFACE not in parts or not parts.get("rows"):
        return instances
    try:
        if not window.open or not window.here() or window.page is not None or any(group.number is None for group in groups):
            return instances
        from .inventory import ListOf
        from .mail_window import index_copies
        note = window.note_number if window.note else None                      # its hint would stand in the first heading's place
        now, taken = w.level(), {row[0] for row in instances}
        out, records, copies = list(instances), [], []
        for at, group in enumerate(groups):
            rows = window.rows[group.first:group.first + group.count]
            number, lines = _numbers(at) if at else (parts[w.GROUP], _first_rows())
            own = {**parts, w.GROUP: number, "rows": lines[:len(rows)]}
            view = (True, group.number, rows, -1.0)
            record = _record(group, at, rows)
            if at == 0 and note is not None:
                record.values[w.GR_TITLE] = w.group_record(note).values[w.GR_TITLE]          # what a click could not do
            records.append(record)
            copies.append((number, at))
            state = w.state_of(w.GROUP, dict(w._shape(w.GROUP), parent=parts[w.IFACE]), entity, {}, view, now, own)
            state["var_values"].update({w.G_LIST: record, **({w.G_IDX: float(at)} if at else {})})
            new = [(number, w.GROUP, state)]
            for k in range(len(rows)):
                shape = dict(w._shape(w.ROW), parent=number, shop_row=k)
                new.append((lines[k], w.ROW, w.state_of(w.ROW, shape, entity, {}, view, now, own)))
            if at == 0 and not {row[0] for row in new} & taken - {number, *parts["rows"]}:
                out = [row for row in out if row[0] not in parts["rows"] and row[0] != number] + new      # the other rows stand elsewhere now
            elif {row[0] for row in new} & taken:
                log.error("[SHOP WINDOW] the numbers of the groups are taken: one heading for all")
                return instances
            else:
                out += new
        n, lists = next(n for n, row in enumerate(out) if row[0] == parts[w.IFACE]), ListOf(*records)
        values = {**out[n][2]["var_values"], w.I_LISTS: lists, w.I_FILTERED: lists}
        chosen = next(((at, window.selected - group.first) for at, group in enumerate(groups)
                       if group.first <= window.selected < group.first + group.count), None)
        if chosen is not None:
            values[w.I_GROUP], values[w.I_ROW] = float(chosen[0]), float(chosen[1])
        out[n] = (*out[n][:2], dict(out[n][2], var_values=values, custom_data={w.I_EACH_GROUP: index_copies(copies)}))
        return sorted(out, key=lambda row: row[0])
    except Exception as ex:  # noqa: BLE001
        log.error("[SHOP WINDOW] the groups could not be written: %s: %s", type(ex).__name__, ex)
        return instances
