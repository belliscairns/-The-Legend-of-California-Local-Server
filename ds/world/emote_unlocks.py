"""Gestures have to be earned (swarm 13, round 2, worker 5). OWNER'S CHOICE: without it every gesture is free.

  ALTA_EMOTE_UNLOCKS=1    a gesture that a challenge of this server gives is locked until it was given. Needs ALTA_EMOTES, ALTA_CHALLENGES,
                          ALTA_PERSONAL_REWARDS and ALTA_MAIL. Rules only. Off: as before

READ (data/challenges.json): 17 gestures are rewards of personal challenges, 3 more of the Harvest Fest; the other eight are the wheel's first ones.
OURS: what no challenge of this server can give is free (the Harvest Fest's three without ALTA_HARVEST_FEST, all of them without
ALTA_PERSONAL_REWARDS): nothing may be locked for ever. What was unlocked is in personal_rewards.py's own save."""
from __future__ import annotations

from .. import switches

SWITCH, HEAD = "ALTA_EMOTE_UNLOCKS", "STUI_Unlock_Emote_"


def locked(server) -> dict:
    """{gesture: what gives it} of what the player has not earned yet; {} without the switch."""
    personal = getattr(server, "personal", None)
    if not switches.on(SWITCH) or personal is None:
        return {}
    from . import harvest_fest
    tracker, out = personal.server.challenges, {}
    rows = [(c.title, (tracker.reward_of(c) or {}).get("unlocks") or ()) for c in tracker.challenges.values() if c.group == "personal"]
    rows += [(harvest_fest.NAME, names) for _, names, _ in (harvest_fest._steps(tracker) if harvest_fest.rows(tracker) else ())]
    for title, names in rows:
        for name in names:
            if name.startswith(HEAD) and not personal.has(name):
                out[name[len(HEAD):]] = title
    return out


def refuse(server, key: str) -> str:
    """HOOK emotes.Emotes.play: why this gesture cannot be made yet, "" when it can."""
    title = locked(server).get(key)
    if title is None:
        return ""
    from . import red_message
    from .emotes import table
    said = f"{table()[key]['name']} is locked: {title} unlocks it"
    red_message.say(said)
    return said + "."


def note(server) -> str:
    """HOOK emotes.command, the list."""
    from .emotes import table
    names = sorted(table()[key]["slash"].lower() for key in locked(server) if key in table())
    return f" Locked until a challenge gives them: {', '.join(names)}." if names else ""
