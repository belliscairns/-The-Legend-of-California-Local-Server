"""Hideouts, the small places of bandits (24 December 2026). Every one of them is a fixed place of world 622: 300 were read from the running
game, which draws their houses, towers and wrecks itself; townsfolk.py puts the men there and town_chests.py the stash and the chests.

  ALTA_HIDEOUTS=1          on (needs ALTA_TOWNSFOLK=1 and ALTA_OUTPOSTS=1). Off without it: as before, and not a byte is different
  ALTA_HIDEOUT_AGAIN=1800  seconds until somebody new stands where one was killed

Why: 34 of the 300 had one man only and 125 had two, because the game's lists name so few posts there. With the switch:
  how many     place_men.py (READ): 2 to 5 in most, 2 to 3 in the Primitive ones and the 11 Hybrid kinds at danger 1; and the strongholds get
               their 6 to 55 as well, also where the game's lists name fewer spots than men. The same number in every run (from the world's
               number)
  where        the game's own spots first. OURS: the others of a hideout stand outside, 5 to 14 m from the middle, where the server knows the
               ground (settlement_ground.py); those of a stronghold round its nodes, one after the other, 3 to 15 m away, else up to 30 (READ:
               within 30 m, 2 m apart). Else at one of the game's own places for a chest that has no chest in this world: that is floor, at a height the
               game names
  who          as in every place of bandits: by the danger of the area (encounters.MEN, READ)
  coming back  after 1800 s (READ 1750 to 1850), for hideouts and strongholds alike never while the player is within 45 m of the spot
               (READ: a place is filled again when nobody is within its radius + 25 m)
  saved        who is dead and for how long still: part "guards" of the world. The stash stays looted for ever (town_chests.py, READ)
Not made: the ambushes that come in 4 of 100 visits (READ, STUI_DataPicker_POIM_Events), and a leader: the game's hideouts have none."""
from __future__ import annotations

import logging
import math
import os
import random

from .. import switches

log = logging.getLogger("ds.hideouts")

MEN, MEN_EASY = (2, 5), (2, 3)               # READ; which a place has: place_men.py (2 to 3: Primitive ones, the 11 Hybrid kinds at danger 1)
AGAIN = 1800.0                               # READ 1750 to 1850
NOT_BEFORE_HIM = 4_500.0                     # READ: InRadius 2000 and 25 m
RING = (500.0, 1_400.0)                      # OURS
ROUND_A_NODE = (300.0, 1_500.0), (300.0, 3_000.0)      # OURS: these first; READ: up to 3000
APART, FROM_A_CHEST = 250.0, 150.0           # OURS
TOLD = ("micro", "small")                    # OURS: the sizes of places that say when all are dead
PART = "guards"


def wanted() -> bool:
    return switches.on("ALTA_HIDEOUTS")


def seconds(normal: float) -> float:
    """How long a killed guard stays away; `normal` without the switch."""
    if not wanted():
        return normal
    try:
        return max(10.0, switches.number("ALTA_HIDEOUT_AGAIN", AGAIN))
    except ValueError:
        return AGAIN


def many(place, size: str = "micro") -> int:
    """All the men of a place, its snipers among them."""
    from . import place_men
    return place_men.many(place, size)


# --- who stands there besides ---------------------------------------------------------
def more(place, row: dict, there: list) -> list[tuple]:
    """[(place, yaw)] for the men that are missing. `there`: the places of those who stand there already."""
    size = row.get("size", "micro")
    if not wanted() or place.source != "read":
        return []
    missing = many(place, size) - len(there)
    if missing <= 0:
        return []
    from . import place_ground, settlement_ground, town_chests
    from .townsfolk import _turned
    seed = switches.text("ALTA_WORLD_SEED") or "622"
    rng = random.Random(f"{seed} more men {place.key}")
    chests = [spot.at for spot in town_chests.spots_of(place, size, seed)]
    ground, out, shut = settlement_ground.ground(), [], []

    def free(at) -> bool:
        return (all(math.dist(at[:2], one[:2]) >= APART for one in (*there, *(o[0] for o in out)))
                and all(math.dist(at[:2], one[:2]) >= FROM_A_CHEST for one in chests))
    nodes = [_turned(place, *spot)[0] for spot in (row.get("nodes") or row.get("posts") or ())] if size != "micro" else []
    if hasattr(ground, "way_out") and settlement_ground.kind(place.kind) is not None:
        tries = max(300, 20 * missing)
        for n in range(tries):
            if len(out) == missing:
                break
            a, r = rng.uniform(0.0, math.tau), rng.uniform(*(ROUND_A_NODE[2 * n // tries] if nodes else RING))
            middle = nodes[(len(out) + n // 20) % len(nodes)] if nodes else place.at        # a node with no ground round it is not asked for ever
            x, y = middle[0] + r * math.cos(a), middle[1] + r * math.sin(a)
            if free((x, y)) and all(ground.usable(x + dx, y + dy) for dx, dy in ((0, 0), (90, 0), (-90, 0), (0, 90), (0, -90))):
                spot = (x, y, ground(x, y)), (math.degrees(a) + rng.uniform(-40.0, 40.0) + 180.0) % 360.0 - 180.0
                (shut if place_ground.shut_in(ground, x, y) else out).append(spot)       # ALTA_PLACE_GROUND=out: a corner without a way out
    from . import place_walls                            # ALTA_PLACE_WALLS: on the open land round it, not in its walls. [] without it
    out += place_walls.outside(place, missing - len(out), seed, free)
    for spot in shut:                                    # better there than inside a wall
        if len(out) < missing and free(spot[0]):
            out.append(spot)
    if len(out) < missing:
        rows = [_turned(place, *spot) for spot in (town_chests.layouts().get(place.kind) or {}).get("generic", ())]
        rng.shuffle(rows)
        for at, yaw in rows:
            if len(out) < missing and free(at):
                out.append((at, yaw))
    return out


# --- coming back ----------------------------------------------------------------------
def waits(post, x: float, y: float) -> bool:
    """The next one does not appear before the player's eyes, where he has just killed the one before."""
    from . import bounty
    return post.what == "guard" and post.gone > 0 and (wanted() or bounty.wanted()) and math.dist(post.at[:2], (x, y)) < NOT_BEFORE_HIM


def note(folk, key: str, clock: float) -> None:
    """townsfolk.py has made the posts of this place: who was dead when the server was stopped still is."""
    for n, (left, gone) in (getattr(folk, "dead_before", None) or {}).pop(key, {}).items():
        posts = folk.posts[key]
        if n < len(posts) and posts[n].what == "guard":
            posts[n].not_before, posts[n].gone = clock + left, gone


def killed(folk, post, clock: float) -> None:
    """One of them is dead: was he the last? Told once, when all are. Of hideouts and small strongholds; of the larger ones it never was."""
    from .townsfolk import layouts
    if post.what != "guard" or not wanted():
        return
    for key, posts in folk.posts.items():
        if post not in posts:
            continue
        guards = [one for one in posts if one.what == "guard"]
        if any(one.number is not None or one.gone == 0 or one.not_before <= clock for one in guards):
            return
        place = next((p for p in folk.outposts.places if p.key == key), None)
        # OURS. By the size and not by the number of men (it was 6 at most): a small stronghold has 6 to 16 of them (place_men.py).
        if (layouts().get(getattr(place, "kind", None)) or {}).get("size", "micro") not in TOLD:
            return
        log.info("[HIDEOUT] %s is cleared: %d men", getattr(place, "name", key), len(guards))
        say = getattr(folk, "say", None)
        if say is not None:
            say(f"The bandits here are dead: {getattr(place, 'name', 'this place')}.")
        return


def dump(folk) -> dict:
    clock = getattr(folk.world, "life_clock", folk.world.clock)
    out = {key: {str(n): list(row) for n, row in rows.items()} for key, rows in (getattr(folk, "dead_before", None) or {}).items()}
    for key, posts in folk.posts.items():
        rows = {str(n): [round(post.not_before - clock, 1), post.gone] for n, post in enumerate(posts)
                if post.what == "guard" and post.gone and post.number is None and post.not_before > clock}
        if rows:
            out[key] = rows
    return {"seed": switches.text("ALTA_WORLD_SEED") or "622", "dead": out}


def load(folk, saved) -> None:
    if folk.posts or getattr(folk, "dead_before", None) or not isinstance(saved, dict):
        return                                           # a kept world: what lives here is newer than what was written down
    if str(saved.get("seed")) == (switches.text("ALTA_WORLD_SEED") or "622"):
        folk.dead_before = {str(key): {int(n): (float(left), int(gone)) for n, (left, gone) in rows.items()}
                            for key, rows in (saved.get("dead") or {}).items()}


def join(server) -> None:
    """Called by progression.from_env at every join, after the outposts. Never raises."""
    try:
        folk = getattr(server.world, "townsfolk", None)
        if folk is None or not wanted():
            return
        lines = getattr(getattr(getattr(server, "panels", None), "chat", None), "lines", None)
        folk.say = lines.append if lines is not None else None
        from . import progress_save
        progress_save.keep(progress_save.world_register(server), PART, lambda: dump(folk), lambda saved: load(folk, saved))
        log.info("[HIDEOUT] hideouts have %d to %d men; a dead one comes back after %.0f s", *MEN, seconds(AGAIN))
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[HIDEOUT] hideouts stay as they were: %s: %s", type(ex).__name__, ex)
