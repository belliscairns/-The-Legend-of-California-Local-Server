"""Show or confirm the characters in the game's saved join database.

The menu offers "Enter World" for a server only when that server's saved character is marked confirmed
(see ds/join_db.py for how the game normally sets it). The local server now does this itself after each
join; this tool is for doing it by hand. Close the game first: it rewrites the file when it joins.

    python tools/confirm_character.py            show the saved characters (changes nothing)
    python tools/confirm_character.py --confirm  confirm the character of the last server joined
    python tools/confirm_character.py --confirm --all   confirm every saved character

Names and server ids are not printed: each record is shown by a short label.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ds import join_db  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--confirm", action="store_true", help="mark the character confirmed (default: only show)")
    ap.add_argument("--all", action="store_true", help="with --confirm: every saved character")
    ap.add_argument("--file", type=Path, default=join_db.SAVE_FILE, help="the save file (default: the game's)")
    args = ap.parse_args(argv)

    try:
        if args.confirm:
            changed = join_db.confirm(args.file, every=args.all)
            print(f"Confirmed {len(changed)} character(s)" + (": " + ", ".join(r.label for r in changed)
                                                             if changed else " (nothing needed changing)"))
        records = join_db.read(args.file)
    except (OSError, ValueError) as ex:
        print(f"Could not use the save file: {ex}")
        return 1
    if not records:
        print("No saved characters yet. Join a server once through Character Create first.")
    for r in records:
        print(f"  record {r.label}: name {len(r.name)} characters, "
              f"{'confirmed' if r.confirmed else 'NOT confirmed'}{', last server joined' if r.last_joined else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
