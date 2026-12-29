"""What the server does not understand is written down: once in each game, without end neither in the log nor in the file."""
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds import unknown


class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.said = []

    def emit(self, record):
        self.said.append(record.getMessage())


def run():
    lines = Lines()
    unknown.log.addHandler(lines)
    unknown.log.propagate = False
    fail = ZeroDivisionError("x")
    with tempfile.TemporaryDirectory() as folder:
        notes = unknown.UnknownLog(folder)
        rows = lambda: [json.loads(x)["kind"] for x in (Path(folder) / unknown.FILE_NAME).read_text("utf-8").splitlines()]
        for _ in range(40):
            notes.note("a", "first text", b"abc")
        assert lines.said == ["[UNKNOWN] first text"] and rows().count("a") == unknown.KEEP
        for n in range(unknown.MOST_KINDS + 50):
            notes.note(f"kind {n}", "many")
        lines.said.clear()
        assert notes.error("a packet", fail) and lines.said, "an error is told however many kinds there were"
        lines.said.clear()
        notes.error("a packet", fail)
        assert lines.said == []                              # once in a game
        notes.new_game()
        for _ in range(40):
            notes.error("a packet", fail)
            notes.note("a", "first text", b"abc")
        assert len(lines.said) == 2, "told again in the next game"
        assert rows().count("a") == unknown.KEEP and sum(k.startswith("error") for k in rows()) == 5, "the file does not grow"


if __name__ == "__main__":
    run()
    print("unknown log: ok")
