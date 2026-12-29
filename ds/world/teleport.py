"""/teleport: to any place of the map by its name or its kind, and /teleport list, which names them (26 December 2026, the owner's wish).
OURS, for tests: the game has nothing like it. Nothing new is sent, it is the move of /tp.

    /teleport list              the words there are, and how many places each stands for
    /teleport list towns [2]    the towns, the nearest first, PAGE at a time; every line has a number
    /teleport 3                 to number 3 of the list that was shown last
    /teleport towns             to the nearest one; said again, to the nearest he was not brought to yet
    /teleport blackwell         to a place by its name, or by a part of it
    /teleport danger 4 [mines]  to the nearest one in land of that danger; also behind list
    /teleport waypoint | ranch | camp | job | start | back

THE PLACES are those of outposts.py: 38 outposts and 378 others, read from a running game for the world number 622. They need ALTA_OUTPOSTS.

WHERE HE LANDS. The game shapes the land anew inside a settlement and an outpost, and not every one of these shapes is known. So he is put
just outside of that square (HALF: as large as the game's pictures of the kinds of that size), where the height map is right, west of the
place if that is good ground, for a move turns the view to the east (SEEN run 073650). The spot is dry, not steep, has room round it, and is
away from the enemies that are there already. Guards of the place that come later are not known. Trees are only known near the start."""
from __future__ import annotations

import difflib
import math
import re
import unicodedata

METRE = 100.0
PAGE = 12
HALF = {"micro": 3_000.0, "small": 4_000.0, "medium": 8_500.0, "large": 13_000.0}         # MEASURED: data/settlement_ground.json, "cells"
OUTPOST_HALF = 3_000.0                                   # MEASURED: data/outpost_ground.json, at most 60 cells of 1 m
BESIDE, STEP, RINGS = 300.0, 400.0, 25                   # OURS: so far outside the square; how the search goes on outwards
SIDES = (180, 165, 195, 150, 210, 135, 225, 90, 270, 45, 315, 0)     # where he stands, seen from the place: west first
AT = 3_000.0                                             # OURS: so near to where one lands he is there already

# word -> (what it is, the beginnings of the game's names of the kinds). OURS: which kinds go together. A kind may be in several.
GROUPS = {
    "towns": ("towns and villages", ("WesternTown", "Boomtown", "GhostTown", "HillTown", "PortTown", "SpanishVillage", "FishingVillage")),
    "shops": ("outposts with a shop; the stagecoach stops at all but the fishing store", ("Outpost_",)),
    "strongholds": ("the large and middle-sized places, with the most guards and chests", ()),       # by the size: _in
    "forts": ("forts, the prison, batteries, watchtowers", ("MilitaryFort", "MilitaryTower", "PrimitiveFort", "Presidio", "Prison", "CoastalBattery", "LookoutTower")),
    "mines": ("mines and quarries", ("AbandonedMine", "MiningComplex", "PrimitiveMiningCamp", "Quarry", "MonumentWorks")),
    "caves": ("caves", ("CaveA", "PrimitiveCaveCamp")),
    "outlanders": ("camps and huts of the Outlanders", ("Primitive",)),
    "ladders": ("ruined general stores, which have a ladder", ("GeneralStore",)),
    "farms": ("farms, barns, mills, vineyards, stables", ("Barn", "Farmhouse", "Vineyard", "PoultryHouse", "FlouringMill", "GrainElevator", "Stable")),
    "saloons": ("saloons, cantinas, hotels", ("Saloon", "SpanishCantina", "Hotel", "Resort")),
    "churches": ("missions, chapels, graveyards", ("Mission", "Asistencia", "SpanishChapel", "WesternChapel", "Graveyard")),
    "lighthouses": ("lighthouses", ("Lighthouse", "LightStation")),
    "wrecks": ("shipwrecks", ("Shipwreck",)),
    "fishing": ("fishing docks, huts and shops", ("Fishing", "PrimitiveFishing", "PrimitiveDock", "PrimitiveLanding", "Outpost_Fishing")),
    "railway": ("stations, offices, the rail yard", ("RailYard", "RailwayOffice", "TrainStation")),
    "works": ("oil, lumber, machines, moonshine, building sites", ("OilW", "LumberYard", "MachineShop", "Distillery", "MoonshineShack", "Shipyard",
                                                                      "Stockpile", "ConstructionHouse")),
    "houses": ("everything else: houses, manors, jails, post offices, hospitals", ()),               # what is in no other group
}
MINE = ("waypoint", "ranch", "camp", "job")


def plain(text: str) -> str:
    """Small letters and digits only, without accents: "Legión Sangre" -> "legionsangre"."""
    return "".join(c for c in unicodedata.normalize("NFKD", text).lower() if c.isascii() and c.isalnum())


def _size(place) -> str:
    from . import townsfolk
    return (townsfolk.layouts().get(place.kind) or {}).get("size") or "micro"


def _in(place, word: str) -> bool:
    if word == "strongholds":
        return place.what == "poi" and _size(place) in ("medium", "large")
    if word == "houses":
        return not any(place.kind.startswith(row[1]) for row in GROUPS.values() if row[1])
    return place.kind.startswith(GROUPS[word][1])


def group(word: str) -> str | None:
    """The group a word means: also "town", "Towns"."""
    word = plain(word)
    return next((name for name in GROUPS if word and word in (name, name.removesuffix("s"), name.removesuffix("es"))), None)


def find(places, text: str, danger: int | None = None) -> list:
    """The places a text means: a group, else those of that very name, else those with it in the name, the kind or the shop."""
    rows = [p for p in places if danger is None or p.tier == danger]
    name, word = group(text), plain(text)
    if name is not None:
        return [p for p in rows if _in(p, name)]
    if not word:
        return rows if danger is not None else []
    return [p for p in rows if plain(p.name) == word] or [p for p in rows if any(word in plain(t) for t in (p.name, p.kind, p.shop))]


def _read(rest: str) -> tuple[str, int | None]:
    """(the text without it, the danger that was asked for)."""
    m = re.search(r"\b(?:danger|tier)\s*(\d+)\b", rest, re.I)
    if m is None:
        return rest.strip(), None
    if not 1 <= int(m[1]) <= 4:
        raise ValueError("the danger goes from 1 to 4")
    return " ".join((rest[:m.start()] + rest[m.end():]).split()), int(m[1])


def _nothing(places, text: str) -> ValueError:
    names = {plain(n): n for n in (*(p.name for p in places), *GROUPS)}
    near = [names[n] for n in difflib.get_close_matches(plain(text), names, 3, 0.7)]
    return ValueError(f"there is no place called {text!r}. " + (f"Do you mean {' or '.join(near)}?" if near else "/teleport list has the words"))


# --- where he lands ------------------------------------------------------------------------------------------------------
def _good(ground, x: float, y: float, enemies) -> bool:
    from . import more_commands, respawn
    return more_commands._roomy(ground, x, y) and more_commands._free(x, y) and bool(respawn.clear_of([(x, y)], enemies))


def spot(world, at, yaw: float = 0.0, half: float = 0.0) -> tuple | None:
    """(x, y, height) on good ground outside the square of `half` round `at`, the nearest ring first; None: there is none."""
    from . import respawn, settlement_ground, terrain
    from .commands import OVER_THE_MAP
    if terrain.land() is None:
        raise ValueError("the ground heights are missing (data/terrain_map.bin)")
    ground, enemies = settlement_ground.ground(), respawn.dangers(world)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    for lowest in (0.0, terrain.LOWEST_GROUND):          # above the sea; else the shore, at most knee-deep
        for ring in range(RINGS):
            for side in SIDES:
                dx, dy = math.cos(math.radians(side)), math.sin(math.radians(side))
                edge = half / max(abs(dx * c + dy * s), abs(dy * c - dx * s))    # the square is turned with the place
                far = edge + (BESIDE if half else 0.0) + ring * STEP
                x, y = at[0] + far * dx, at[1] + far * dy
                if _good(ground, x, y, enemies) and ground(x, y) >= lowest:
                    return x, y, ground(x, y) + OVER_THE_MAP
                if not far:
                    break                                # all sides of nothing are the same spot
    return None


def _half(place) -> float:
    return OUTPOST_HALF if place.what == "outpost" else HALF[_size(place)]


def _own(commands, word: str) -> tuple:
    """(what it is, its place, its turn, half its size) of what is the player's own."""
    from . import waymarks
    ds = commands.ds
    if word == "waypoint":
        at = getattr(waymarks._now, "waypoint", None)
        if at is None:
            raise ValueError("you have no waypoint: click on the map (M) first")
        return "your waypoint", at, 0.0, 0.0
    if word == "job":
        job = getattr(getattr(ds, "jobs", None), "current", None)
        if job is None:
            raise ValueError("you have no job")
        return f"your job, {job.title}", tuple(job.middle), 0.0, HALF["micro"]
    building = getattr(getattr(getattr(ds, "trade", None), "placing", None), "building", None)
    kind = "tent" if word == "camp" else word
    claim = next((c for c in building.claims() if c.kind == kind), None) if building is not None else None
    if claim is None:
        raise ValueError(f"you have no {word}")
    return f"your {word}", claim.place, claim.yaw, claim.half


def _go(commands, name: str, at, yaw: float, half: float) -> str:
    from . import outposts
    there = spot(commands.world, at, yaw, half)
    if there is None:
        raise ValueError(f"there is no good ground beside {name}")
    commands.cmd_tp("{:.0f} {:.0f} {:.0f}".format(*there))        # says no by itself: down, crouching, the last move not over
    far = math.dist(there[:2], at[:2])
    where = f"It is {far / METRE:.0f} m to the {outposts.way(there, at)}; you look east. " if far > METRE else ""
    return f"You are at {name}. {where}The ground can take some seconds. /teleport back returns you."


# --- the words -----------------------------------------------------------------------------------------------------------
def _line(place, here) -> str:
    from . import outposts
    what = place.shop or "".join(" " + c.lower() if c.isupper() else c for c in place.kind).strip()
    return f"{place.name} ({what}{f', danger {place.tier}' if place.tier else ''}), {outposts.far(here, place.at)} {outposts.way(here, place.at)}"


def listing(commands, places, rest: str) -> str:
    text, danger = _read(rest)
    here = commands.world.player.position
    if not text and danger is None:
        words = ", ".join(f"{name} {sum(_in(p, name) for p in places)}" for name in GROUPS)
        return "\n".join((f"{len(places)} places. /teleport and one of these words goes to the nearest: {words}.",
                          "/teleport list towns names them, /teleport list danger 1 those in easy land. A name does too: /teleport blackwell.",
                          "Your own: /teleport " + ", ".join(MINE) + ", start, back."))
    page, m = 1, re.fullmatch(r"(.*?)\s*\b(\d+)", text)
    if m is not None:
        text, page = m[1], int(m[2])
    rows = sorted(find(places, text, danger), key=lambda p: math.dist(p.at[:2], here[:2]))
    if not rows:
        raise _nothing(places, text) if danger is None else ValueError(f"there is nothing like that in land of danger {danger}")
    pages = -(-len(rows) // PAGE)
    if not 1 <= page <= pages:
        raise ValueError(f"that list has {pages} page{'' if pages == 1 else 's'}")
    commands.places_told = rows
    first = (page - 1) * PAGE
    lines = [f"{n}: {_line(p, here)}" for n, p in enumerate(rows[first:first + PAGE], first + 1)]
    more = f" More: /teleport list {' '.join(w for w in (text, f'danger {danger}' if danger else '') if w)} {page + 1}." if page < pages else ""
    return "\n".join((*lines, f"{len(rows)} in all, the nearest first. /teleport {first + 1} goes to number {first + 1}.{more}"))


def answer(commands, rest: str) -> str:
    """/teleport. ValueError: the sentence for the player."""
    from . import outposts
    words = rest.lower().split()
    if words in (["back"], ["start"]) or (len(words) in (2, 3) and all(re.fullmatch(r"-?\d+(\.\d+)?", w) for w in words)):
        return commands.cmd_tp(rest)
    if len(words) == 1 and words[0] in MINE:
        return _go(commands, *_own(commands, words[0]))
    known = outposts.of(commands.world)
    if known is None or not known.places:
        raise ValueError(outposts.OFF if known is None else "no places are known: data/outposts.json is missing or empty")
    if not words or words[0] == "list":
        return listing(commands, known.places, rest.strip()[4:])
    if len(words) == 1 and words[0].isdigit():
        told = getattr(commands, "places_told", None)
        if not told:
            raise ValueError("the numbers are those of a list: /teleport list towns first")
        if not 1 <= int(words[0]) <= len(told):
            raise ValueError(f"the last list goes from 1 to {len(told)}")
        place, others = told[int(words[0]) - 1], 0
    else:
        text, danger = _read(rest)
        rows, here = find(known.places, text, danger), commands.world.player.position
        if not rows:
            raise _nothing(known.places, text) if danger is None else ValueError(f"there is nothing like that in land of danger {danger}")
        asked, been = getattr(commands, "teleported", None) or ("", set())
        ask = f"{plain(text)} {danger}"
        been = been if asked == ask else set()
        new = [p for p in rows if p.key not in been]
        if not new:                                      # he was at all of them: from the start again
            been, new = set(), rows
        away = [p for p in new if math.dist(p.at[:2], here[:2]) > _half(p) * 1.42 + BESIDE + AT]
        place, others = min(away or new, key=lambda p: math.dist(p.at[:2], here[:2])), len(rows) - 1
    said = _go(commands, place.name + (f" (danger {place.tier})" if place.tier else ""), place.at, place.yaw, _half(place))
    if others:
        commands.teleported = ask, been | {place.key}
        said += f" There are {others} more like it: say it again for the next, or /teleport list {rest.strip()}."
    return said
