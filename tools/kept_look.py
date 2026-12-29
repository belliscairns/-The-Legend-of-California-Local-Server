"""The character's look that the server keeps (ds/world/kept_look.py): what it has, and bringing one back from an older saved game.

    python tools/kept_look.py                  what is kept, and where the next join would take the look from (changes nothing)
    python tools/kept_look.py --from FILE      the look in that saved game (a copy in data\\save-backups) goes into the look file
    --save FILE     the saved game it is for (default: data\\saved_game.json)
    --game FILE     the game's own list of characters (default: the game's)

The look file is kept_look.<name of the saved game> beside the saved game. Only the names of the parts and yes or no are
printed, never what a part is. The saved games and the game's list are only read; --from writes the look file and nothing
else, and a look file that was there stays as <its name>.before. Stop the server first: it reads the look file at a join
and writes it then.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds import join_db  # noqa: E402
from ds.world import kept_look, persistence  # noqa: E402

WORDS = {"file": "the look file", "save": "the saved game", "game": "the game's own record of the character",
         "": "nowhere: the default head"}


def _parts(look: dict) -> str:
    return f"{len(look)} parts ({', '.join(sorted(look))})" if look.get("Head") else "no look"


def _saved(path) -> dict | None:
    """The data of a saved game, None when it cannot be read (said)."""
    try:
        return persistence.read(path)[1]
    except FileNotFoundError:
        print(f"  there is no {path}")
    except Exception as ex:  # noqa: BLE001 - damaged, newer, in use: said, and nothing is done with it
        print(f"  {path} cannot be read ({type(ex).__name__}: {ex})")
    return None


def _look_in(data) -> dict:
    parts = ((data or {}).get("progression") or {}).get("parts") or {}
    return kept_look._good(parts.get(kept_look.PART)) if isinstance(parts, dict) else {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="source", type=Path, metavar="FILE", help="a saved game whose look goes into the look file")
    ap.add_argument("--save", type=Path, default=persistence.FILE, help="the saved game the look file is for")
    ap.add_argument("--game", type=Path, default=join_db.SAVE_FILE, help="the game's own list of characters")
    args = ap.parse_args(argv)
    file = kept_look.beside(args.save)

    if args.source is not None:
        data = _saved(args.source)
        look = _look_in(data)
        if not look.get("Head"):
            print(f"Nothing was changed: {args.source} has no look in it." if data is not None else "Nothing was changed.")
            return 1
        if kept_look.read(file) == look:
            print(f"Nothing to do: {file} holds that look already.")
            return 0
        if file.exists():
            os.replace(file, file.with_name(file.name + ".before"))
            print(f"The look file that was there is {file.name}.before now.")
        if not kept_look.write(file, look):
            print(f"The look could not be written to {file}.")
            return 1
        print(f"Written: {file}, {_parts(look)}. The next join that brings no look gets this one.")

    data = _saved(args.save) if Path(args.save).exists() else None
    server = SimpleNamespace(keeper=SimpleNamespace(path=str(args.save), data=data or {}), join_db_file=args.game, begun_play=None)
    print(f"The look file {file}: {_parts(kept_look.read(file))}")
    print(f"The saved game {args.save}: {_parts(_look_in(data)) if data is not None else 'there is none (a new one begins at the next start)'}")
    print(f"The game's own record of the character for the server it joined last: {_parts(kept_look._good(join_db.look(args.game)))}")
    print(f"A join that brings no look (Enter World) takes it from: {WORDS[kept_look.kept(server)[1]]}  (with ALTA_KEEP_LOOK=1)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
