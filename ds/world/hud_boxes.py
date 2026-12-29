"""The taken job and the running mission as boxes on the HUD (25 December 2026). NEVER SEEN in a game.

  ALTA_HUD_BOXES=job       a box "Current Job" with the job's title and its count
  ALTA_HUD_BOXES=mission   a box for the Doomsday Bunker (intel, charges, the hold, the time used) and for the outpost defence (the warning, the hold,
                           how far it is taken). A STAND-IN for the game's mission timer and dungeon HUD, whose scripts nobody has sent
  ALTA_HUD_BOXES=mission,left   the mission's boxes with the time LEFT, counted down. Asked for by name only, and nothing without "mission"
  ALTA_HUD_BOXES=1         job and mission
Off without it: every byte is as before. It needs the HUD script 279 on the body, as ALTA_TIP_WIDGET does.

THE FORM is tip_widget.py's pinned box at its step `rows`: the same copies of 1325 and 3208 as the tutorial's own box (SEEN). What is new: more
  than one box at a time, and texts of our own in it (discovery.PlainText, a form SEEN in the discovery banner). Each box goes under the number
  of a challenge's asset that is not pinned: the box shows the record that comes with it, never that challenge (READ, as for ALTA_HUD_TRACK=pin).
A box whose rows are others gets another key, and with it new instance numbers (tip_widget.py). The counts go in steps of 10 seconds: each step sends
  the body's scripts again. Nothing is saved here: the job and the missions are saved by their own files.
OURS: every word; that the time is counted up (a row that is full gets the tick, so "left" would begin ticked).
While the game's own plaque of the same event stands (world_plaque.py, within 120 m) the box, or its countdown, goes: never two clocks.
With `left` a time row begins one step below its full number (290 of 300), so that it never gets the tick. INFERRED: that a count may go down."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.hud_boxes")

SWITCH, WORDS, NAMED = "ALTA_HUD_BOXES", ("job", "mission"), ("left",)
STEP, MOST = 10, 2                                       # seconds; boxes of this file at a time
KEEPS = 5.0                                              # seconds a text stays announced after its last use
BUNKER, INTEL, CHARGES, HOLD, TRIGGER, USED, DEFENCE, WARNING, TAKEN = range(23991, 24000)
TEXTS = {BUNKER: "Doomsday Bunker", INTEL: "Gather intel", CHARGES: "Blast charges held", HOLD: "Hold it (seconds)",
         TRIGGER: "Trigger the detonator", USED: "Time used (hours)", DEFENCE: "Outpost Defence", WARNING: "They come after (seconds)",
         TAKEN: "Taken by bandits (percent)"}
LEFT = {HOLD: (32617, "Seconds left to hold"), WARNING: (32618, "Seconds until they come"), USED: (32619, "Hours left")}

_now: "Boxes | None" = None


def words() -> frozenset:
    text = switches.text(SWITCH).strip().lower()
    if text in ("1", "on", "yes", "true"):
        return frozenset(WORDS)
    asked = frozenset(w.strip() for w in text.split(","))
    return asked & frozenset(WORDS + NAMED) if asked & frozenset(WORDS) else frozenset()


def level() -> str:
    """HOOK: tip_widget.pin_level, when hud_track.py has no pinned boxes of its own."""
    return "rows" if words() else ""


def _steps(seconds: float) -> int:
    return int(max(0.0, seconds)) // STEP * STEP


class Boxes:
    """One for each join."""

    def __init__(self, server) -> None:
        self.server, self.world, self.on = server, server.world, words()
        self._game = getattr(self.world, "things", None)
        self.used: dict[int, tuple] = {}                 # number -> (its text, when it was last wanted): what this file announced

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def _text(self, number: int, text: str):
        from . import producer
        from .discovery import PlainText
        if producer.ANNOUNCED.setdefault(number, text) != text:
            raise ValueError(f"number {number} is taken by another text")
        self.used[number] = text, self.world.clock
        return PlainText(number)

    def _job(self) -> dict | None:
        job = getattr(getattr(self.server, "jobs", None), "current", None)
        if job is None:
            return None
        from .waymarks import Waymarks
        head, line = Waymarks._title("job"), Waymarks._title("job", job.title)      # its numbers: one text, one number for the whole run
        return self._box(f"job:{job.id}", head, [(line, job.done, job.count)])

    def _mission(self) -> dict | None:
        defence = next((e for e in getattr(getattr(self.world, "world_events", None), "events", ()) if getattr(e, "word", "") == "defence"), None)
        if defence is not None and defence.phase in ("soon", "on"):
            if self._plaque().startswith("outpost:"):
                return None
            from . import outpost_defence
            if defence.phase == "soon":
                rows = [(WARNING, _steps(outpost_defence.WARNING - defence.left), outpost_defence.WARNING)]
            else:
                rows = [(HOLD, _steps(outpost_defence.HOLD - defence.left), outpost_defence.HOLD), (TAKEN, int(defence.taken * 10) * 10, 100)]
            return self._own(f"defence:{defence.phase}", DEFENCE, rows)
        from . import bunker
        one = bunker._now
        if one is None or one.world is not self.world or one.stage >= 4 or not (one.stage or one.credits):
            return None
        if one.stage == 0:
            return self._own("bunker:intel", BUNKER, [(INTEL, one.credits, bunker.INTEL)])
        used = USED, int(one.elapsed // 3600), int(bunker.LIMIT // 3600)
        if one.stage == 3:
            return self._own("bunker:trigger", BUNKER, [(TRIGGER, 0, 1), used])
        held, burning = (CHARGES, sum(c.held for c in one.charges), bunker.CHARGES), one.burning()
        if burning is None:
            return self._own("bunker:charges", BUNKER, [held, used])
        if self._plaque().startswith("bunker:"):
            return self._own("bunker:charges", BUNKER, [held, used])
        return self._own("bunker:hold", BUNKER, [held, (HOLD, _steps(burning.since), one.hold()), used])

    def _plaque(self) -> str:
        """What the game's own plaque (ALTA_WORLD_PLAQUE) shows now: it has the same countdown, and one of the two is enough. "" for none."""
        plaques = getattr(self.world, "plaques", None)
        shown = getattr(plaques, "shown", None)
        return shown.want.key if shown is not None and "bare" not in plaques.words else ""

    def _own(self, key: str, title: int, rows: list) -> dict:
        if "left" in self.on:
            return self._box(key, (title, TEXTS[title]), [self._left(*row) for row in rows])
        return self._box(key, (title, TEXTS[title]), [((n, TEXTS[n]), have, total) for n, have, total in rows])

    @staticmethod
    def _left(text: int, have: float, total: float) -> tuple:
        if text not in LEFT:
            return (text, TEXTS[text]), have, total
        return LEFT[text], max(0, min(total - have, total - (1 if text == USED else STEP))), total

    def _box(self, key: str, title: tuple, rows: list) -> dict:
        counts = [min(int(have), int(total)) for _, have, total in rows]
        return {"key": key, "own_name": self._text(*title), "objectives": [{"own_text": self._text(*text), "count": int(total)} for text, _, total in rows],
                "counts": counts, "done": False}

    def boxes(self, busy: set) -> list:
        """`busy`: the asset numbers of the other boxes."""
        out = []
        for word, make in (("job", self._job), ("mission", self._mission)):
            one = make() if word in self.on else None
            number = _free_asset(busy) if one is not None else None
            if number is not None:
                busy = busy | {number}
                out.append(dict(one, netid=number))
        return out

    def step(self, clock: float, x: float, y: float) -> None:
        """A text nobody wants any more is taken out of the messages. The game keeps what a number means."""
        from . import producer
        for number, (text, last) in list(self.used.items()):
            if not self.here() or clock - last > KEEPS:
                del self.used[number]
                if producer.ANNOUNCED.get(number) == text:
                    del producer.ANNOUNCED[number]


def _free_asset(busy: set) -> int | None:
    """The asset of a challenge that is in no box now, from the end of the list."""
    from . import hud_track
    pinned = set(hud_track.pinned())
    for key, row in reversed(list(hud_track._table().items())):
        number = hud_track._netid(row) if key not in pinned else None
        if number is not None and number not in busy:
            return number
    return None


def with_boxes(pins: list, most: int) -> list:
    """The pinned challenges and the boxes of this file, `most` at a time. HOOK: tip_widget.pinned. The same list without the switch."""
    if _now is None or not _now.here():
        return pins
    try:
        own = _now.boxes({int(p["netid"]) for p in pins})
    except Exception as ex:  # noqa: BLE001 - the tutorial's box must not go with them
        log.warning("[BOXES] left out: %s: %s", type(ex).__name__, ex)
        return pins
    return pins[:most - len(own)] + own if own else pins


def joined(server) -> "Boxes | None":
    """HOOK: ds/server.py _join_windows."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None:
        before.step(0.0, 0.0, 0.0)                       # it is not here any more: its texts go
        if life is not None and before in life.managers:
            life.managers.remove(before)
    if not words() or life is None:
        return None
    _now = Boxes(server)
    life.managers.append(_now)
    return _now
