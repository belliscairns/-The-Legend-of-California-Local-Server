"""/bug and /note: what the player says is wrong, or only wants to keep, noted while he plays (25 and 29 December 2026, asked for by the owner).
Nothing is sent to the game.

    /bug bow looks wrong    writes logs/bugs/<date-time>-<number>.txt and adds one line to logs/bugs/BUGS.txt
    /bug                    how many there are, and the last few
    /note a fence here      the same for a thought: an idea, a wish, a place to come back to. Its own list and numbers, logs/notes/NOTES.txt
    /note                   how many there are, and the last few

In a /note: his words, the time, the run, where he is, what is in his hands and what he looks at. No log: nothing is wrong.
In a /bug: his words, the time, where he is and which way he looks, what is in his hands, what he looks at, what is near, how he and the
server are doing, the run's folder, and the last lines of this run's log without the lines of the single packets.
The folder logs/ is never in Git, and it must stay so: the words and the log are the player's own. The words themselves are not
written to the server's log (what is typed never is, chat.py)."""
from __future__ import annotations

import datetime as _dt
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("ds.bugs")

FOLDER = Path(__file__).resolve().parents[2] / "logs" / "bugs"
LIST = "BUGS.txt"
NOTE_FOLDER, NOTE_LIST = FOLDER.parent / "notes", "NOTES.txt"
NOTE_FACTS = ("Where", "In hand", "Looks at")
LINES, TAIL = 200, 2_000_000                             # OURS: so many lines of the log, looked for in so many bytes at its end
SHOWN = 3
PACKET = re.compile(r"^\S+ (?:RX|TX) #\d+ ")              # ds/play.py: a line for every packet
LINE = re.compile(r"^(\d+)  (\S+ \S+)  (.*)$")


def _rows(folder: Path, file: str = LIST) -> list[tuple]:
    """(number, time, words) of every note there is, the oldest first."""
    try:
        text = (folder / file).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return []
    return [(int(m[1]), m[2], m[3]) for m in map(LINE.match, text.splitlines()) if m]


def last_lines(file, many: int = LINES) -> list[str]:
    """The end of a log that is still written, without the lines of the single packets."""
    with open(file, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(max(0, size - TAIL))
        lines = f.read().decode("utf-8", errors="replace").splitlines()
    if size > TAIL:
        del lines[:1]                                    # it begins in the middle of a line
    return [line[:400] for line in lines if not PACKET.match(line)][-many:]


def _facts(commands, only=None) -> list[tuple[str, str]]:
    """What the server knows about this moment. Each by itself: one that cannot be said must not cost the note."""
    ds = commands.ds

    def hands() -> str:
        anim = commands.anim
        held = getattr(anim, "held", None)
        if held is None:
            return "nothing"
        return f"{anim.slots[anim.slot]}" + (f", {anim.rounds[anim.slot]} of {held.rounds} rounds" if held.rounds else "")

    def looks_at() -> str:
        from . import people
        number = commands._target()
        thing = commands.world.things[number]
        return f"{people.name_of(thing.key)} (number {number}), {commands._way(thing.place)}"

    def riding() -> str:
        ride = getattr(ds, "riding", None)
        return "on a horse" if ride is not None and ride.mounted else "on foot"

    def windows() -> str:
        return ", ".join(getattr(commands.panels, "shown", ())) or "none"

    out = []
    for name, ask in (("Where", lambda: commands.cmd_coords("")), ("In hand", hands), ("Looks at", looks_at), ("Moves", riding),
                      ("Windows open", windows), ("Near", lambda: commands.cmd_nearby("12")), ("Server", lambda: commands.cmd_debug(""))):
        if only is not None and name not in only:
            continue
        try:
            said = ask()
        except Exception as ex:  # noqa: BLE001
            said = f"not known ({ex.args[0] if ex.args else type(ex).__name__})"
        out.append((name, " | ".join(said.splitlines())))
    return out


def write(commands, words: str, folder: Path | None = None) -> int:
    """One note. -> its number."""
    folder = folder or FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    words = " ".join(words.split())
    now, number = _dt.datetime.now(), max((row[0] for row in _rows(folder)), default=0) + 1
    run = getattr(commands.ds, "private_dir", None)      # ds/play.py; None: a server without a folder of its own
    try:
        tail = last_lines(Path(run) / "events.txt") if run else ["(this server keeps no log)"]
    except OSError as ex:
        tail = [f"(the log could not be read: {type(ex).__name__})"]
    text = [f"Bug {number}: {words}", "", f"Time: {now:%Y-%m-%d %H:%M:%S}", f"Run: {Path(run).name if run else 'none'}",
            *(f"{name}: {said}" for name, said in _facts(commands)), "", f"The last {len(tail)} lines of the log, without the packets:", *tail]
    with open(folder / f"{now:%Y%m%d-%H%M%S}-{number}.txt", "x", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    with open(folder / LIST, "a", encoding="utf-8") as f:
        f.write(f"{number}  {now:%Y-%m-%d %H:%M:%S}  {words}\n")
    log.info("[BUG] number %d is noted (%d letters)", number, len(words))
    return number


def write_note(commands, words: str, folder: Path | None = None) -> int:
    """One /note. -> its number."""
    folder = folder or NOTE_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    words = " ".join(words.split())
    now, number = _dt.datetime.now(), max((row[0] for row in _rows(folder, NOTE_LIST)), default=0) + 1
    run = getattr(commands.ds, "private_dir", None)
    text = [f"Note {number}: {words}", "", f"Time: {now:%Y-%m-%d %H:%M:%S}", f"Run: {Path(run).name if run else 'none'}",
            *(f"{name}: {said}" for name, said in _facts(commands, NOTE_FACTS))]
    with open(folder / f"{now:%Y%m%d-%H%M%S}-{number}.txt", "x", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    with open(folder / NOTE_LIST, "a", encoding="utf-8") as f:
        f.write(f"{number}  {now:%Y-%m-%d %H:%M:%S}  {words}\n")
    log.info("[NOTE] number %d is noted (%d letters)", number, len(words))
    return number


def answer_note(commands, words: str) -> str:
    """What /note says."""
    from .commands import Refused
    if words:
        try:
            return f"Noted as note {write_note(commands, words)}."
        except OSError as ex:
            raise Refused(f"the note could not be written ({type(ex).__name__})") from None
    rows = _rows(NOTE_FOLDER, NOTE_LIST)
    if not rows:
        return "No notes yet. Write it behind the word, like /note a fence would look good here"
    return f"{len(rows)} noted. The last: " + "; ".join(f"{n}: {said[:60]}" for n, _, said in rows[-SHOWN:])


def answer(commands, words: str) -> str:
    """What /bug says."""
    from .commands import Refused
    if words:
        try:
            return f"Noted as bug {write(commands, words)}. Play on."
        except OSError as ex:
            raise Refused(f"the note could not be written ({type(ex).__name__})") from None
    rows = _rows(FOLDER)
    if not rows:
        return "No bugs are noted yet. Write what is wrong behind it, like /bug bow looks wrong"
    return f"{len(rows)} noted. The last: " + "; ".join(f"{n}: {said[:60]}" for n, _, said in rows[-SHOWN:])
