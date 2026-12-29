"""The "Summary" button of the game's own Challenges window (L) and Company Progress window (J), and the window's choice kept as the game keeps it.

  ALTA_CHALLENGE_SUMMARY=follow  the window's record has its part Summary, and the server's record IS what the window told last: group, tab,
                                 Summary and its page, the chosen row of each tab, the tracked challenges, the search text
  ALTA_CHALLENGE_SUMMARY=page    only the part Summary, and the record never changes. DO NOT USE IT ALONE: the window restarts all the time
  ALTA_CHALLENGE_SUMMARY=keep    (without follow) the tab that was looked at last is shown again when the window opens again or the
                                 other group is clicked. Without it the first tab (Exploration) comes back. Kept for the join, not saved
  ALTA_CHALLENGE_SUMMARY=1       all; `follow` then does the work of the other two
Off: every byte is as before. It needs ALTA_CHALLENGE_LIST=chosen or follow, and ALTA_COMPANY_WINDOW=1 for J.

WHY THE BUTTON DID NOTHING (owner, run 135852). READ DR_Component_ChallengeManager.txt, part Proxy5 action [44]: a click writes
  State.PerGroup[SelectedGroup].Summary.IsSelected = true. SEEN: every record the game sent back in that run has Summary = none, and client1.log says
  "Could not write to part of variable that does not exist" at each click on it. The server made the groups' records and left Summary out.
WHY THE WINDOW RESTARTED (hidden run 181617, `page` and `keep`): the server never put the window's own choice into its record.
  READ DR_Player_ChallengesPanel.txt, ClientOnlyInterface action [5], "Exit to Server": Variable -> InterfaceState. In the real game the window tells its
    whole State at each change and the server's variable BECOMES it. READ Proxy5 state [1]: State = InState (that variable), each time it is said to have changed.
  Ours answered with the record it had made at the start. READ ds/server.py update_frame, project-status/03-player/CLIENT_INPUT_TX.md: the game runs its
    scripts again from the newest frame the server confirmed.
  MEASURED client1.log: with Summary in the record the line "PredictingClientOnly OnDependencyChanged Node 3/18/6" (this very part) comes about three times for
    each message of the server while a window is open, 270 times and more; in run 135852, without Summary, it came 4 times, once for each record really sent anew.
  MEASURED events.txt: the server sent the record once for each opening. 43 restarts in 5.3 s, each 6 to 10 frames after the telling before
    it (a telling of our first record exactly, with no row chosen, then one with the row): the time in which the server's messages reach the frame of that telling.
  So: State = our old record, the game chooses the first row anew (action [59]), tells it, and at the next confirmation all over again.
  FOUND with it, in our code: challenge_list.live_state put the record of L in only when there was none, so a changed one never went out.
  INFERRED: that the game takes a record with a record in it for changed at every message (its comparison was not read), and that this
    is harmless in the real game because there both sides say the same.
THE ANSWER: `follow` keeps what the window told and sends that. A record that did not change is not sent again.
  Until the answer is there the window may still fall back once and tell an older choice again. That is no click: a telling that says exactly what was
  replaced less than REPEAT frames ago is not taken. OURS: the number. So a click back within a third of a second may have to be made again.
THE FORMS. SEEN (run 181617): the record Summary (185) in a group's record (183), IsSelected false. NEVER SENT: IsSelected true, SubpageIndex and
  SelectedChallengeCriteria in it; the map PerSet (records 184) inside a group's record; a tracked list; a search text.
  Each is written as the same kind of member elsewhere: a true/false, a number, an asset, a map of boxed records, a list of assets, an announced text.
The search text is a new text, so it is announced (34600 to 34999, a number for each text of a server's run; only the newest is said).
A text that is not plain letters, or no number left: it is left out, and the search box may empty itself."""
from __future__ import annotations

import logging
from typing import NamedTuple

from .. import switches

log = logging.getLogger("ds.challenge_summary")

SWITCH, WORDS = "ALTA_CHALLENGE_SUMMARY", ("page", "keep", "follow")
PERSONAL = "challenges_personal"                         # the window's name in windows.py
PER_SET_TYPE = (184, 1)                                  # READ global_types.json: SelectedChallengeCriteria
I_TRACKED, I_SEARCH, G_GRID, G_PER_SET, SUM_ROW, SUM_PAGE = 2, 3, 0, 2, 1, 2          # READ global_types.json 182, 183, 185
REPEAT = 20                                              # OURS: frames (1/3 s); MEASURED: a restart comes 6 to 10 frames after a telling
TEXTS = range(34600, 35000)
LETTERS, TRACKED_MOST, PAGE_MOST = 60, 30, 1000          # OURS: what is taken from the game at most
_texts: dict = {}                                        # search text -> its number, for the run of the server


def words() -> frozenset:
    if switches.on(SWITCH):
        return frozenset(WORDS)
    return frozenset(w.strip() for w in switches.text(SWITCH).lower().split(",")) & frozenset(WORDS)


def follows() -> bool:
    return "follow" in words()


def part(selected: bool = False, row: int = 0, page: float = 0.0):
    """The record Summary: shown or not, its chosen row and its page (0 = all)."""
    from .challenge_list import SUM_SELECTED, SUMMARY_TYPE
    from .inventory import AssetRef, StructOf
    return StructOf(*SUMMARY_TYPE, {SUM_SELECTED: bool(selected), **({SUM_ROW: AssetRef(row)} if row else {}), **({SUM_PAGE: float(page)} if page else {})})


# --- follow: the record is what the window told ----------------------------------------------------------------------
class Group(NamedTuple):
    """One group's part of the choice; assets by their NetId, 0 = none."""
    chosen: int
    grid: bool = False
    rows: tuple = ()                                     # ((set, its chosen challenge), ...) by set
    summary: bool = False
    summary_row: int = 0
    page: float = 0.0


class Told(NamedTuple):
    """The whole choice. Two that say the same are equal."""
    group: int
    groups: tuple                                        # ((group, Group), ...) by group
    tracked: tuple = ()
    search: str = ""
    by_set: bool = True


_rows: dict = {}                                         # 64-bit number of a challenge -> its NetId


def _challenges() -> dict:
    from . import challenge_list as L
    if not _rows:
        _rows.update({L._asset64(row["netid"]): row["netid"] for row in L.table().rows.values()})
    return _rows


def _inner(entry) -> dict:
    inner = entry.get("Value") if isinstance(entry, dict) else None
    return inner if isinstance(inner, dict) else {}


def read(value: dict, sets: dict) -> Told | None:
    """The game's record, as input_decode reads it. `sets`: {group: [its sets]}, the only ones that are taken; what is not
    known is left out. None: it does not say which group and tab are shown."""
    from . import challenge_list as L
    per, known, out = value.get("PerGroup"), _challenges(), []
    if not isinstance(per, dict):
        return None
    for group, own in sorted(sets.items()):
        inner, tabs = _inner(per.get(L._asset64(group))), {L._asset64(n): n for n in own}
        chosen = tabs.get(inner.get("SelectedSet"))
        if chosen is None:
            continue
        chosen_rows = inner.get("PerSet") if isinstance(inner.get("PerSet"), dict) else {}
        rows = {tabs[n]: known.get(_inner(one).get("SelectedChallengeCriteria"), 0) for n, one in chosen_rows.items() if n in tabs}
        page = _inner(inner.get("Summary"))
        number = page.get("SubpageIndex")
        number = float(number) if isinstance(number, (int, float)) and 0 <= number <= PAGE_MOST else 0.0
        out.append((group, Group(chosen, bool(inner.get("ShowGrid")), tuple(sorted((n, row) for n, row in rows.items() if row)),
                                 bool(page.get("IsSelected")), known.get(page.get("SelectedChallengeCriteria"), 0), number)))
    shown = next((g for g, _ in out if L._asset64(g) == value.get("SelectedGroup")), None)
    if shown is None:
        return None
    tracked, search = value.get("TrackedChallengeCriteria"), value.get("SearchString")
    tracked = tuple(known[n] for n in tracked if n in known)[:TRACKED_MOST] if isinstance(tracked, list) else ()
    return Told(shown, tuple(out), tracked, search[:LETTERS] if isinstance(search, str) else "", bool(value.get("GroupByChallengeSet", 1)))


def _search(text: str):
    """The search text as a value, announced from the next message on; None: there is none, or it cannot be said."""
    from . import producer
    for old, number in _texts.items():                   # an older one need not go out with every message any more
        if old != text and producer.ANNOUNCED.get(number) == old:
            del producer.ANNOUNCED[number]
    if not text or not all(" " <= c <= "~" for c in text):
        return None
    if text not in _texts:
        free = next((n for n in TEXTS if n not in _texts.values() and n not in producer.ANNOUNCED), None)
        if free is None:
            log.warning("[CHALLENGE LIST] no number is left for one more search text: the search box may empty itself")
            return None
        _texts[text] = free
    number = _texts[text]
    return producer.Text(number) if producer.ANNOUNCED.setdefault(number, text) == text else None


class Choice:
    """One window's choice in one join: what the server's record says."""

    def __init__(self, first: Told) -> None:
        self.now, self.before = first, []                # before: [(what was replaced, the frame of it)]

    def told(self, new: Told | None, frame: int) -> bool:
        """The window told its choice. -> True: the record says something else now and has to go out."""
        if new is None or new == self.now:
            return False
        self.before = [(old, at) for old, at in self.before if frame - at <= REPEAT]
        if any(old == new for old, _ in self.before):
            return False                                 # the window fell back before the answer was there: no click
        self.before.append((self.now, frame))
        self.now = new
        return True

    def of(self, group: int) -> Group | None:
        return dict(self.now.groups).get(group)

    def record(self):
        """The record InterfaceState."""
        from . import challenge_list as L
        from .inventory import AnyValue, AssetRef, ListOf, StructOf
        now, boxes = self.now, {}
        for group, one in now.groups:
            inner = {L.G_SET: AssetRef(one.chosen), L.G_SUMMARY: part(one.summary, one.summary_row, one.page)}
            if one.grid:
                inner[G_GRID] = True
            if one.rows:
                inner[G_PER_SET] = L.AssetMap({n: AnyValue(StructOf(*PER_SET_TYPE, {0: AssetRef(row)})) for n, row in one.rows})
            boxes[group] = AnyValue(StructOf(*L.PER_GROUP_TYPE, inner))
        values, search = {L.I_GROUP: AssetRef(now.group), L.I_PER_GROUP: L.AssetMap(boxes)}, _search(now.search)
        if now.by_set:
            values[L.I_BY_SET] = True
        if now.tracked:
            values[I_TRACKED] = ListOf(*(AssetRef(n) for n in now.tracked))
        if search is not None:
            values[I_SEARCH] = search
        return StructOf(*L.STATE_TYPE, values)


def frame_of(shot: dict) -> int:
    frame = shot.get("Frame")
    frame = frame.get("Value") if isinstance(frame, dict) else None
    return frame if isinstance(frame, int) else 0


def personal(group: str, per: dict, summary: bool = False) -> Choice:
    """HOOK: challenge_list.interface_state and feed: the choice of L in this join, made at first as {group: its first set}."""
    from . import challenge_list as L
    choice = getattr(L._now, "choice", None)
    if choice is None:
        choice = Choice(Told(L.GROUP[group], tuple(sorted((L.GROUP[g], Group(L.SETS[name], summary=summary and g == group)) for g, name in per.items()))))
        if L._now is not None:
            L._now.choice = choice
    return choice


def forget() -> None:
    """HOOK: challenge_list.restore: the group of the save is shown first."""
    from . import challenge_list as L
    if L._now is not None:
        L._now.choice = None


def looked_at(entry) -> tuple:
    """(64-bit number of the set, is Summary shown) out of one group's record as input_decode reads it."""
    inner = entry.get("Value") if isinstance(entry, dict) else None
    inner = inner if isinstance(inner, dict) else {}
    number, page = inner.get("SelectedSet"), inner.get("Summary")
    page = page.get("Value") if isinstance(page, dict) else None
    return (number if isinstance(number, int) and not isinstance(number, bool) else 0), bool(isinstance(page, dict) and page.get("IsSelected"))


# --- L: what is noted lies on challenge_list._now, the lists of this join ------------------------------------------------
def heard(value: dict) -> None:
    """HOOK: challenge_list.feed: the game told its record. Noted for each group; nothing is sent for it."""
    from . import challenge_list as L
    per = value.get("PerGroup")
    if L._now is None or "keep" not in words() or not isinstance(per, dict):
        return
    noted = L._now.__dict__.setdefault("looked_at", {})
    for group in L.groups():
        entry = per.get(L._asset64(L.GROUP[group]))
        number, summary = looked_at(entry)
        name = next((s for s in L.table().sets_of([group]) if number and L._asset64(L.SETS[s]) == number), None)
        if name is not None:
            noted[group] = name, summary


def adopt(window: str | None = PERSONAL) -> None:
    """HOOK: challenge_list.feed at a change of the group, challenge_window.opened: from now on the record says what was noted."""
    from . import challenge_list as L
    if window == PERSONAL and L._now is not None and "keep" in words():
        L._now.adopted = dict(L._now.__dict__.get("looked_at") or {})


def chosen(group: str, name: str) -> tuple:
    """HOOK: challenge_list.interface_state. (the group's set, its Summary record or None); `name` is the set without this file."""
    from . import challenge_list as L
    on = words()
    kept = (getattr(L._now, "adopted", None) or {}).get(group) if "keep" in on else None
    name, summary = kept or (name, False)
    return name, part(summary) if "page" in on else None
