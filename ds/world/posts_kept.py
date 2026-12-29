"""Who stands where in the settlements, worked out beforehand and kept in a file (29 December 2026). ALTA_POSTS_KEPT, on by itself; 0 = as before.

townsfolk.posts_of looks for a free spot for every man of a place the first time the player comes near. MEASURED: 180 to 580 ms for a large one,
in the middle of play, in the one thread that also sends the world: everything stood still for that long. The answer is the same every time
(MEASURED: all 416 places of world 622, worked out in three different orders by three processes, are equal to the last digit). So a program
of its own beside the server works all of them out, some 20 s at low priority, and leaves them in data/kept_posts. The server reads that file when
it is there, and works a place out itself as before when it is not there yet or does not fit.

What a file belongs to: every ALTA_ setting but the save's, every file of data/ that is not written in play, and the server's own code. One
that changes makes another file name. A place is taken from it only if it is the same in every respect (`_same`), its danger of this moment
included (invasion.py raises it). Nothing of this goes to the game.

Only ds/play.py calls begin(): in a test nothing is kept unless it asks for it."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.posts_kept")

ROOT = Path(__file__).resolve().parents[2]
DATA, FOLDER = ROOT / "data", ROOT / "data" / "kept_posts"
FILES = 6                                                # OURS: so many answers stay, the newest (other switches in a test run)
WRITTEN_IN_PLAY = ("terrain_heights", "saved_game", "progression")
_file: Path | None = None                                # what belongs to this run; None: nothing is kept
_settings: tuple = ()
_rows: dict | None = None


def _said() -> tuple:
    return tuple(sorted((k, v) for k, v in os.environ.items() if k.startswith("ALTA_") and k != "ALTA_SAVE"))


def name() -> str:
    """The file's name: 16 letters that change with anything the answer may depend on."""
    seen = hashlib.sha256(repr(_said()).encode())
    data = [f for f in DATA.iterdir() if f.is_file() and not f.name.startswith(WRITTEN_IN_PLAY) and ".private" not in f.name
            and ".reading" not in f.name]
    for f in sorted((*data, *(ROOT / "ds").rglob("*.py"))):
        stat = f.stat()
        seen.update(f"{f.relative_to(ROOT)} {stat.st_size} {stat.st_mtime_ns}".encode())
    return seen.hexdigest()[:16] + ".json"


def begin() -> str:
    """At the start of the server. -> a sentence for the log."""
    global _file, _settings, _rows
    from . import outposts, townsfolk
    _file, _rows = None, None
    if not switches.on("ALTA_POSTS_KEPT", True, empty=True) or not outposts.wanted() or not townsfolk.wanted():
        return "who stands where is worked out in play"
    _settings, _file = _said(), FOLDER / name()
    if _load():
        return f"who stands where is known beforehand for {len(_rows)} places"
    subprocess.Popen([sys.executable, "-m", "ds.world.posts_kept", str(_file)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                     | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    return "who stands where is being worked out beside the server, about 20 s"


def _load() -> bool:
    global _rows
    if _rows is None and _file is not None and _file.exists():
        try:
            _rows = json.loads(_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as ex:
            log.warning("[TOWN] %s cannot be read (%s): worked out in play", _file.name, type(ex).__name__)
            _rows = {}
    return bool(_rows)


def _same(place) -> list:
    from . import outlanders
    return [place.what, place.kind, *place.at, place.yaw, place.source, outlanders.tier(place)]


def of(place) -> list | None:
    """HOOK townsfolk.posts_of: [(what, key, at, yaw)] of a place, or None: work it out."""
    if _file is None or place.source != "read" or not _load():
        return None
    row = _rows.get(place.key)
    if row is None or row[0] != _same(place) or _said() != _settings:      # /try may have changed a setting since
        return None
    return [(what, key, tuple(at), yaw) for what, key, at, yaw in row[1]]


def write(file: Path) -> int:
    """Work all places out and write them. -> how many. What the program beside the server does."""
    from . import outposts, townsfolk
    known = outposts.make((0.0, 0.0, 0.0))
    rows = {p.key: [_same(p), [(q.what, q.key, q.at, q.yaw) for q in townsfolk.posts_of(p)]]
            for p in (known.places if known else ()) if p.source == "read"}
    file.parent.mkdir(parents=True, exist_ok=True)
    half = file.with_suffix(f".{os.getpid()}.tmp")
    half.write_text(json.dumps(rows), encoding="utf-8")
    half.replace(file)                                   # never a half one
    for old in sorted(file.parent.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)[FILES:]:
        old.unlink(missing_ok=True)
    return len(rows)


if __name__ == "__main__":
    write(Path(sys.argv[1]))
