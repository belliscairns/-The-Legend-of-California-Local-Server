"""Turn the table dump made by emulator_out/ghidra/overnight/spawn_tables2.py into the small file the server
reads: alta-local-server/data/player_starts.json (game data, git-ignored).

Usage (from alta-local-server):
  .venv\\Scripts\\python.exe tools\\export_player_starts.py ..\\emulator_out\\ghidra\\out\\step6\\playerstart\\tables.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    src = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(__file__).resolve().parents[1] / "data" / "player_starts.json"
    # Row layout (SEEN in CreatePlayerStarts, 146420e90): location = floats 0..2, rotation = floats 3..5
    # (pitch, yaw, roll). Outpost rows add a type and a radius; only the position is kept here.
    starts = [[r["floats"][0], r["floats"][1], r["floats"][2], r["floats"][4]] for r in src["player_starts"]]
    outposts = [[r["floats"][0], r["floats"][1], r["floats"][2], r["floats"][4]] for r in src.get("outposts") or []]
    out.write_text(json.dumps({"comment": "x, y, z, yaw per row, Unreal units (centimetres, degrees)",
                               "player_starts": starts, "outposts": outposts}), encoding="utf-8")
    print(f"wrote {out}: {len(starts)} player starts, {len(outposts)} outposts")


if __name__ == "__main__":
    main()
