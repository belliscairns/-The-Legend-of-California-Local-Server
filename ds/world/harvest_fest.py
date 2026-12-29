"""The ten challenges of the Harvest Fest and their three gestures (swarm 13, round 2, worker 5).

  ALTA_HARVEST_FEST=1     needs ALTA_CHALLENGES; the gestures need ALTA_PERSONAL_REWARDS. Off: the set has no group and nothing counts it, as before
  "/challenges harvest" lists them, "/challenges" has a line about them. RULES ONLY: the window on L is not told of the set.

READ (data/challenges.json: STUI_ChallengeSet_PlayerChallenges_Events_Alpha5, "Harvest Fest"; DR_GlobalEventManager): the set is live in this build in
every new world; ten challenges with one objective each; the gestures Blow Kiss at 3, Brandish at 6 and Funny 01 at all of them.
OURS: "Kill a Bat" cannot be done while no bat is born here, so "all" is every one that can be done: the nine others. It counts when a bat is killed
all the same. "Get a 30m Kill" needs ALTA_JOURNAL (how far a kill was), the mule ALTA_HORSES, the fish ALTA_FISHING; those say so in the listing.
What was done is in the challenges' own save, and stays there while the switch is off; the gestures are in personal_rewards.py's: each is paid once, at the latest at the next join."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.harvest_fest")

SWITCH, GROUP = "ALTA_HARVEST_FEST", "events"
SET, NAME = "STUI_ChallengeSet_PlayerChallenges_Events_Alpha5", "Harvest Fest"
OURS = "CRI_Event_Alpha5_"                              # all ten of them begin so
BAT = "CRI_Event_Alpha5_Bat_1"


def enabled() -> bool:
    return switches.on(SWITCH)


def grouped(data: dict) -> dict:
    """HOOK challenges.Challenges: the table with a group for the set. The very same table without the switch."""
    row = (data.get("sets") or {}).get(SET)
    if not enabled() or not row:
        return data
    own = {key: {**data["challenges"][key], "group": GROUP} for key in row.get("challenges") or () if key in data.get("challenges", {})}
    return {**data, "challenges": {**data["challenges"], **own}, "sets": {**data["sets"], SET: {**row, "group": GROUP}},
            "groups": {**data.get("groups", {}), GROUP: {"asset": None, "name": {"text": NAME}, "sets": [SET], "trackers": []}}}


def rows(tracker) -> list:
    return sorted((c for c in tracker.challenges.values() if c.group == GROUP), key=lambda c: c.index)


def _steps(tracker) -> list:
    """[(so many have to be done, the unlocks)], and whether each is reached: [(needed, names, True)]."""
    mine = rows(tracker)
    done = {c.key for c in mine if c.key in tracker.done}
    out = []
    for step in tracker.sets.get(SET, {}).get("rewards") or ():
        names = list((step.get("reward") or {}).get("unlocks") or ())
        need = step.get("threshold")
        reached = len(done) >= need if need else bool(mine) and {c.key for c in mine} - done <= {BAT}
        out.append((need, names, reached))
    return out


def pay(personal) -> None:
    """HOOK personal_rewards: a challenge of the set was done, or the save was read. Gives what is reached and was not given."""
    tracker = personal.server.challenges
    if not rows(tracker):
        return
    for need, names, reached in _steps(tracker):
        if reached and not all(personal.has(name) for name in names):
            personal._unlock(NAME, names)
            log.info("[FEST] %s of them are done: %s", need or "all", ", ".join(names))


def keep(tracker, saved: dict) -> None:
    """HOOK Challenges.restore: what the save says of the fest, when this server does not have it: it goes back into the next save."""
    ours = lambda name: str(name).startswith(OURS)  # noqa: E731
    tracker.kept_fest = {} if rows(tracker) else {
        part: {k: v for k, v in there.items() if ours(k)} if isinstance(there, dict) else [k for k in there if ours(k)]
        for part, there in saved.items() if isinstance(there, (dict, list))}


def with_kept(tracker, state: dict) -> dict:
    """HOOK Challenges.state: the same when nothing was kept."""
    for part, there in (getattr(tracker, "kept_fest", None) or {}).items():
        if there and part in state:
            state[part] = {**state[part], **there} if isinstance(there, dict) else sorted({*state[part], *there})
    return state


def line(tracker) -> list:
    """HOOK Challenges.listing: one line under the company's list; [] without the switch."""
    mine = rows(tracker)
    return [f"{NAME}: {sum(c.key in tracker.done for c in mine)} of {len(mine)} done. /challenges harvest lists them."] if mine else []


def asked(tracker, word: str) -> str:
    """HOOK Challenges.listing: "/challenges harvest"; "" when it is another word, or without the switch."""
    mine = rows(tracker) if word.startswith(("harvest", "event", "fest")) else []
    if not mine:
        return ""
    from .personal_rewards import words
    lines = [f"{NAME}: {sum(c.key in tracker.done for c in mine)} of {len(mine)} done"]
    lines += [tracker._row(i + 1, c) + (" (no bats live here: not needed)" if c.key == BAT and c.key not in tracker.done else "")
              for i, c in enumerate(mine)]
    lines += [f"The gesture {', '.join(words(n) for n in names)} at {need or 'all'}{': yours' if reached else ''}" for need, names, reached in _steps(tracker)]
    return "\n".join(lines)
