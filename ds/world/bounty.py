"""Bandit jobs lead to bandits that are really there (24 December 2026).

  ALTA_CAMP_BOUNTY=1     on (needs ALTA_JOBS=1). Off without it: a camp job is an area, and three men are put 60 to 90 m from the player

The camp job ("Wanted: Desperados ... Enemy encampment scouted: {PoiName}"), from tier 2 on:
  READ (DR_JobBoard_Eliminate_Poi, DR_Component_Task_Poi): it names one of the game's places of bandits, of the job's danger, that no other
  job on the board names; only kills of its people count; 12 to 18 or 22, times 0.11 to 0.16 for a hideout, a quarter for a small stronghold.
  Here: one of the four nearest (OURS) of the 387 places of world 622, by its name. Who falls outside but belongs there counts as well (OURS).
  Never more than live there; and when too few are left, because they were killed before, new ones come once the player is
  45 m away (hideouts.waits): a job can always be done.
The bandit job of an area: with ALTA_ZONES the camps between the settlements come there, 110 to 150 m ahead, one after the other and without
the quiet between two of them (encounters.Camps.asked), in place of three men out of nowhere.
Without the real places (another world's number, ALTA_TOWNSFOLK off) everything is as without the switch."""
from __future__ import annotations

import logging
import math
import os

from .. import switches

log = logging.getLogger("ds.jobs")

NEAREST = 4                                  # OURS
OUTSIDE = 2_000.0                            # OURS: so far beyond a place's edge one is still "there"


def wanted() -> bool:
    return switches.on("ALTA_CAMP_BOUNTY")


def _folk(world):
    folk = getattr(world, "townsfolk", None)
    return folk if folk is not None and folk in getattr(getattr(world, "life", None), "managers", ()) else None


def men(place, row: dict) -> int:
    """How many can be killed there, without making them."""
    from . import hideouts, outlanders, townsfolk        # ALTA_OUTLANDER_PLACES: the danger a place is manned by; else place.tier
    size = row.get("size", "micro")
    if hideouts.wanted():
        return hideouts.many(place, size)
    posts = sum(len(row.get(word, ())) for word in ("posts", "nodes", "patrol"))
    return min(posts, (townsfolk.VISITORS if outlanders.tier(place) == 1 else townsfolk.LIVE)[size])


def choose(jobs, tier: int, at: tuple, have: list) -> tuple | None:
    """(place, its size as the job's data call it, how many men it has) for a new job; None: there is none."""
    folk = _folk(jobs.world)
    if not wanted() or folk is None:
        return None
    from . import outlanders, townsfolk                  # ALTA_OUTLANDER_PLACES: a job's faction is who stands there; else place.tier
    taken, rows = {job.poi for job in have} | ({jobs.current.poi} if jobs.current else set()), townsfolk.layouts()
    can = [(math.dist(p.at[:2], at), p.key, p) for p in folk.outposts.places if p.what != "outpost" and p.source == "read"
           and outlanders.tier(p) == tier and p.key not in taken and p.kind in rows and men(p, rows[p.kind]) >= 2]
    if not can:
        return None
    place = jobs.rng.choice(sorted(can, key=lambda one: one[:2])[:NEAREST])[2]
    there = folk.posts.get(place.key) or townsfolk.posts_of(place, folk.ground)          # exactly: not every place has room for all
    return place, rows[place.kind].get("size", "micro").capitalize(), sum(post.what == "guard" for post in there)


def reach(size: str) -> float:
    from . import settled
    return settled.RADIUS[size.lower()] + OUTSIDE


def lives_there(jobs, job, number) -> bool:
    folk = _folk(jobs.world)
    return folk is not None and number is not None and any(post.number == number for post in folk.posts.get(job.poi, ()))


def look_after(jobs, job) -> bool:
    """Every few seconds while a job runs. True: its bandits are taken care of, nobody has to be put there."""
    if not wanted() or job.target not in ("Outlander", "Desperado", "Syndicate", "LegionSangre"):
        return False
    folk = _folk(jobs.world)
    if job.poi:
        if folk is None:
            return False
        clock = getattr(jobs.world, "life_clock", jobs.world.clock)
        guards = [post for post in folk.posts.get(job.poi, ()) if post.what == "guard"]
        dead = sorted((post for post in guards if post.number is None and post.not_before > clock and post.gone), key=lambda post: post.not_before)
        missing = job.count - job.done - (len(guards) - len(dead))
        for post in dead[:max(0, missing)]:
            post.not_before = clock
        if guards and missing > 0 and dead:
            log.info("[JOBS] %d new bandit(s) come to %s for the job", min(missing, len(dead)), job.place)
        return True
    from . import encounters
    camps = next((one for one in getattr(getattr(jobs.world, "life", None), "managers", ()) if isinstance(one, encounters.Camps)), None)
    if camps is None:
        return False
    camps.asked = lambda x, y: jobs.current is job and not jobs.closed and jobs._inside(job, x, y)
    return True
