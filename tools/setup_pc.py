"""Sets this server up on a PC that has the game: .venv, the packages, the generated protocol files, the game's folder and its two
plain-text settings. Start it with "setup.bat", or:

    python tools/setup_pc.py                      asks for the game's folder, offering the one it finds (Enter takes it)
    python tools/setup_pc.py --game "D:\\...\\The Legend of California Playtest"

It changes no exe: the changed client exe is handed over apart from this folder (project-status/02-run-and-tools/SECOND_PC_SETUP_PLAN.md).
It can be run again at any time."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(SERVER / "tools"))

from ds import game_dir                                          # noqa: E402 - only the standard library behind it

# sha256, first 16: the client with the Local row and the server list changes, of 29 December 2026 and of 26 December (the server answers both)
CHANGED = ("e77fbd36fba2ce88", "995df4316dcb004f")
UNTOUCHED = "94763c991fdd9186"            # the same file as the game came (0.1.25612)


def run(*command, what: str) -> None:
    print(f"- {what}")
    done = subprocess.run([str(c) for c in command], cwd=SERVER, capture_output=True, text=True, errors="replace")
    if done.returncode:
        print((done.stdout + done.stderr)[-3000:])
        raise SystemExit(f"Stopped: {what} did not work.")


def python_here() -> Path:
    python = SERVER / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        run(sys.executable, "-m", "venv", SERVER / ".venv", what="making the Python environment .venv")
    run(python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements.txt", what="installing the packages")
    run(python, "scripts/build_protos.py", what="building the protocol files")
    return python


def has_exe(folder: Path) -> bool:
    return (folder / game_dir.EXE).is_file()


def ask(question: str) -> str:
    try:
        return input(question).strip().strip('"')
    except EOFError:
        return ""


def find_game(said: str) -> Path:
    """The game folder with the client exe in it. Unless --game names it, it is always asked for, the one found being offered,
    and it is always written to settings\\game_dir.json."""
    said = said.strip().strip('"')
    if not said:
        near = game_dir.SERVER_ROOT.parent               # beside the server's folder, or in a folder beside it
        places = [near, *sorted(d for d in near.iterdir() if d.is_dir())]
        found = next((f for f in (game_dir.game_dir(), *(game_dir.inner(d / game_dir.NAME) for d in places)) if has_exe(f)), None)
        print(f"\nWhere is the game? Its folder is the one named {game_dir.NAME}.")
        if found:
            print(f"Found: {found}")
            said = ask("Press Enter to use it, or type another folder: ") or str(found)
        else:
            said = ask("Type or drag in its folder, or press Enter to stop: ")
    while True:
        if not said:
            raise SystemExit("Stopped: without the game's folder. Run this again with --game.")
        folder = game_dir.inner(Path(said))
        if has_exe(folder):
            break
        print(f"The game was not found at {folder}")
        said = ask("Type or drag in its folder, or press Enter to stop: ")
    folder = folder.resolve()
    game_dir.REMEMBERED.parent.mkdir(exist_ok=True)
    game_dir.REMEMBERED.write_text(json.dumps({"game_dir": str(folder)}, indent=2) + "\n", encoding="utf-8")
    other = os.environ.get("ALTA_GAME_DIR", "").strip().strip('"')
    if other and game_dir.inner(Path(other)).resolve() != folder:
        print(f"- note: ALTA_GAME_DIR is set to {other}, and the server takes that over game_dir.json")
    os.environ["ALTA_GAME_DIR"] = str(folder)
    print(f"- the game: {folder}")
    return folder


def check_exe(folder: Path) -> None:
    digest = hashlib.sha256((folder / game_dir.EXE).read_bytes()).hexdigest()[:16]
    if digest in CHANGED:
        print("- the client exe is the changed one")
        return
    if digest == UNTOUCHED:
        raise SystemExit(f"Stopped: {folder / game_dir.EXE} is the game's own, unchanged exe.\n"
                         "Keep a copy of it, put the changed exe you were given in its place, and run this again.")
    raise SystemExit(f"Stopped: {folder / game_dir.EXE} is neither the changed exe nor the known untouched one (sha256 {digest}...).\n"
                     "The server is made for one version of the game.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--game", default="", help="the game's folder")
    args = ap.parse_args(argv)
    if sys.version_info < (3, 12):
        print(f"Python 3.12 or newer is needed, this is {sys.version.split()[0]}.")
        return 1
    python = python_here()
    data = subprocess.run([str(python), "tools/game_data.py"], cwd=SERVER, capture_output=True, text=True, errors="replace")
    print("- the game data in data/: " + ("all there" if not data.returncode else "SOMETHING IS MISSING\n" + data.stdout))
    check_exe(find_game(args.game))
    import local_row_patch                                       # after find_game: it takes the folder when it is read in
    local_row_patch.add_plain_config()
    print("\nReady. Start run_server.bat, then the game, and choose Play, Community, Local.")
    return 1 if data.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
