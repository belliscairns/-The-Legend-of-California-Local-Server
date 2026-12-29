"""The map's player-start candidates: where the real server may put a new player.

How the real game does it (READ in the exe, see project-status/03-player/PLAYER_SPAWN.md): the map's world-settings
object holds a data table of player-start candidates (asset DT_PlayerSpawn; each row is a location and a
rotation). When the server builds the world, FAltaLevelInstanceServerTransientJob::CreatePlayerStarts
shuffles the rows with the world's random stream, keeps the ones that are in the starter zone and far
enough from points of interest and from each other, and makes a player-start entity at each.

This server cannot repeat the zone filter (the zones are generated on the server), so it picks straight
from the candidates. The rows are game data, so they are not in Git:
`emulator_out/ghidra/overnight/spawn_tables2.py` reads them (read-only) from a running client that is in
the world, and `tools/export_player_starts.py` writes `alta-local-server/data/player_starts.json`.
ALTA_PLAYER_STARTS overrides the path.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

from .. import switches

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "player_starts.json"
# The body is put this far above the candidate's own height; the client's movement step then drops it onto
# the ground (SEEN: a body sent 500 above the ground settled on it).
DEFAULT_LIFT = 300.0
# The spot the earlier fixed location used; "start" picks the candidate nearest to it.
DEFAULT_NEAR = (-273642.0, -93569.0)
_cache: dict[str, list[tuple[float, float, float, float]]] = {}


def load(path: str | os.PathLike | None = None) -> list[tuple[float, float, float, float]]:
    """[(x, y, z, yaw)]; empty when the file is absent."""
    p = Path(path or switches.text("ALTA_PLAYER_STARTS") or DEFAULT_PATH)
    key = str(p)
    if key not in _cache:
        try:
            rows = json.loads(p.read_text(encoding="utf-8")).get("player_starts") or []
        except FileNotFoundError:
            rows = []
        _cache[key] = [tuple(float(v) for v in r[:4]) for r in rows]
    return _cache[key]


def nearest(x: float, y: float, path=None) -> tuple[float, float, float, float] | None:
    rows = load(path)
    return min(rows, key=lambda r: math.hypot(r[0] - x, r[1] - y)) if rows else None


def pick(spec: str, path=None, lift: float = DEFAULT_LIFT) -> tuple[tuple[float, float, float], float] | None:
    """A body location and yaw for a spec: "start" (nearest to the old fixed spot), "start:N" (row N of the
    table) or "start@x,y" (nearest to x,y). None when the spec is not one of these or no table is recorded."""
    spec = spec.strip().lower()
    if not spec.startswith("start"):
        return None
    rows = load(path)
    if not rows:
        return None
    rest = spec[5:]
    if rest.startswith(":"):
        row = rows[int(rest[1:]) % len(rows)]
    elif rest.startswith("@"):
        x, y = (float(v) for v in rest[1:].split(",")[:2])
        row = nearest(x, y, path)
    elif rest == "":
        row = nearest(*DEFAULT_NEAR, path)
    else:
        return None
    return (row[0], row[1], row[2] + lift), row[3]
