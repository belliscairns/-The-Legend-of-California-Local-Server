"""/bug and /note (ds/world/bug_notes.py): the player's words and what the server knows at that moment, in a file.
python tests/test_bug_notes.py [part of a name]"""
import logging
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.support import run  # noqa: E402
from tests.test_commands import at_work, game  # noqa: E402

from ds.world import bug_notes as B  # noqa: E402


def fresh():
    B.FOLDER = Path(tempfile.mkdtemp(prefix="bugs-")) / "logs" / "bugs"
    B.NOTE_FOLDER = B.FOLDER.parent / "notes"
    return B.FOLDER


def notes(folder):
    return sorted(folder.glob("2*.txt"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))


def test_a_note_has_all_of_it():
    with at_work():
        folder, run_dir = fresh(), Path(tempfile.mkdtemp(prefix="respond-"))
        (run_dir / "events.txt").write_text("".join(
            f"10:00:00.{n:03d} RX #{n} from=x bytes=5\n10:00:00.{n:03d} ds.sim: line {n}\n" for n in range(500)), encoding="utf-8")
        ds, commands = game(private_dir=run_dir)
        commands.answer("/spawn deer")
        said = commands.answer("/bug the Bow looks wrong, 2 arrows ")
        assert said == "Noted as bug 1. Play on.", said
        (file,) = notes(folder)
        text = file.read_text(encoding="utf-8")
        assert text.startswith("Bug 1: the Bow looks wrong, 2 arrows\n") and f"Run: {run_dir.name}\n" in text
        for part in ("Time: 20", "Where: x -282038", "In hand: ", "Looks at: doe", "Near: ", "Server: world", "health 100 of 100"):
            assert part in text, part
        assert "line 499" in text and "line 300\n" in text and "line 299\n" not in text and "RX #" not in text
        assert "not known" not in text, text[:900]


def test_the_list_and_the_numbers():
    with at_work():
        folder = fresh()
        _, commands = game()
        assert commands.answer("/bug").startswith("No bugs are noted yet")
        for n in range(1, 6):
            assert commands.answer(f"/bug thing {n}") == f"Noted as bug {n}. Play on."
        assert commands.answer("/bug") == "5 noted. The last: 3: thing 3; 4: thing 4; 5: thing 5"
        assert len(notes(folder)) == 5 and "keeps no log" in notes(folder)[0].read_text(encoding="utf-8")
        assert len((folder / B.LIST).read_text(encoding="utf-8").splitlines()) == 5


def test_a_fault_costs_neither_the_note_nor_the_game():
    with at_work():
        folder = fresh()
        ds, commands = game(private_dir=folder / "not there")
        commands.cmd_nearby = lambda rest: 1 / 0
        assert commands.answer("/bug x").startswith("Noted")
        text = notes(folder)[0].read_text(encoding="utf-8")
        assert "Near: not known" in text and "could not be read" in text
        B.FOLDER = folder / B.LIST / "x"                 # a file is in the way
        assert commands.answer("/bug y").startswith("Not done: the note could not be written")


def test_a_note_is_no_bug():
    with at_work():
        bugs, run_dir = fresh(), Path(tempfile.mkdtemp(prefix="respond-"))
        (run_dir / "events.txt").write_text("10:00:00.000 ds.sim: a line\n", encoding="utf-8")
        _, commands = game(private_dir=run_dir)
        assert commands.answer("/note").startswith("No notes yet")
        commands.answer("/bug one"), commands.answer("/bug two"), commands.answer("/spawn deer")
        assert commands.answer("/note  a Fence   here, 2 m ") == "Noted as note 1."
        (file,) = notes(B.NOTE_FOLDER)
        text = file.read_text(encoding="utf-8")
        assert text.startswith("Note 1: a Fence here, 2 m\n") and f"Run: {run_dir.name}\n" in text and "not known" not in text, text
        for part in ("Time: 20", "Where: x -282038", "In hand: ", "Looks at: doe"):
            assert part in text, part
        assert "a line" not in text and "Near: " not in text and "Server: " not in text
        assert commands.answer("/note second") == "Noted as note 2." and commands.answer("/bug three") == "Noted as bug 3. Play on."
        assert commands.answer("/note") == "2 noted. The last: 1: a Fence here, 2 m; 2: second"
        assert len(notes(bugs)) == 3 and len(notes(B.NOTE_FOLDER)) == 2
        B.NOTE_FOLDER = B.NOTE_FOLDER / B.NOTE_LIST / "x"  # a file is in the way
        assert commands.answer("/note y").startswith("Not done: the note could not be written")


def test_the_words_are_not_in_the_log():
    lines, handler = [], logging.Handler()
    handler.emit = lambda record: lines.append(record.getMessage())
    logger = logging.getLogger("ds")
    before = logger.level
    logger.addHandler(handler), logger.setLevel(logging.INFO)
    try:
        with at_work():
            fresh()
            commands = game()[1]
            commands.answer("/bug secretword"), commands.answer("/note secretword")
    finally:
        logger.removeHandler(handler), logger.setLevel(before)
    assert any("[BUG] number 1" in line for line in lines) and any("[NOTE] number 1" in line for line in lines) and not any("secretword" in line for line in lines), lines


def test_the_folder_is_never_in_git():
    root = Path(__file__).resolve().parents[2]
    assert "alta-local-server/logs/" in (root / ".gitignore").read_text(encoding="utf-8").splitlines()


if __name__ == "__main__":
    run(globals(), end="all passed")
