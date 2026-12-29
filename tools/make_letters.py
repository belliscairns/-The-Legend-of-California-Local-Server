"""Writes data/letters.json: the texts of the game's letters that data/challenges.json does not have (ds/world/post.py reads it).

    python tools/make_letters.py <Content.utf8.csv, the game's text table, as emulator_out/swarm4/downed/hud has it>

The file holds the game's own prose, so it lies in data/ (never in Git), as the other game data."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

LETTERS = ("CabinGreeting",)
FILE = Path(__file__).resolve().parents[1] / "data" / "letters.json"


def read(path) -> dict:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = {row[0]: row[1].replace("\\r", " ").replace("\\n", " ").replace("\\'", "'").replace('\\"', '"')
                for row in csv.reader(f) if len(row) >= 2}
    out = {}
    for name in LETTERS:
        key = f"STUI_MailCreationInfo_{name}."
        out[name] = {part: " ".join(rows[key + field].split()) for part, field in (("subject", "Subject"), ("body", "Body"), ("sender", "SenderName"))}
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    FILE.write_text(json.dumps(read(sys.argv[1]), indent=1, ensure_ascii=True) + "\n", encoding="ascii")
    print("written:", FILE)
