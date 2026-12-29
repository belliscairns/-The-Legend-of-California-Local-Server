"""Where the game is (27 December 2026, for another PC: project-status/02-run-and-tools/SECOND_PC_SETUP_PLAN.md).

ALTA_GAME_DIR: where the game is, when it is not beside the server's folder.

The game folder is the one with "Alta" and "Engine" in it. It is taken from the setting above; else from
settings\\game_dir.json in the server's folder (tools/setup_pc.py writes it; never in Git); else beside the server's folder, as on the first PC. The setting
and the file may also name the folder around it, named NAME.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import switches

NAME = "The Legend of California Playtest"
SERVER_ROOT = Path(__file__).resolve().parent.parent
REMEMBERED = SERVER_ROOT / "settings" / "game_dir.json"    # {"game_dir": "D:\\...\\The Legend of California Playtest"}
EXE = Path("Alta") / "Binaries" / "Win64" / "AltaClient-Win64-Test.exe"


def inner(path: Path) -> Path:
    """The game folder itself, also when the folder around it was named."""
    return path / NAME if (path / NAME / "Alta").is_dir() else path


def remembered() -> str:
    """The folder game_dir.json names, "" without the file or when it cannot be read."""
    if not REMEMBERED.is_file():
        return ""
    try:
        return str(json.loads(REMEMBERED.read_text(encoding="utf-8-sig"))["game_dir"]).strip()
    except (OSError, ValueError, KeyError, TypeError):
        print(f"{REMEMBERED.name} could not be read, so it is passed over. Run setup.bat again.", file=sys.stderr)
        return ""


def game_dir() -> Path:
    said = switches.text("ALTA_GAME_DIR", "").strip().strip('"')
    said = said or remembered()
    return inner(Path(said)) if said else SERVER_ROOT.parent / NAME / NAME
