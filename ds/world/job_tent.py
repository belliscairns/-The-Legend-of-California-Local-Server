"""No tent, no job (swarm 13, round 2, worker 5). OWNER'S CHOICE: it makes the start harder.

  ALTA_JOBS_NEED_TENT=1   a job is only given to a player whose tent (or ranch) stands. Needs ALTA_JOBS and ALTA_TRADE. Rules only. Off: as before

READ (DR_Component_JobGiver, actions 5, 7, 10): the board refuses a player whose job manager is not enabled, with the text NeedTent.
INFERRED: that a standing tent is what enables it. OURS: the sentence; a ranch counts too, for whoever has one has come further than the tent.
The job one has goes on when the tent is taken down."""
from __future__ import annotations

from .. import switches

SWITCH = "ALTA_JOBS_NEED_TENT"
WORDS = "Put up a tent first: jobs are for those who have one"
_server = None


def refuse(jobs) -> None:
    """HOOK jobs.Jobs.take, before anything changes."""
    if not switches.on(SWITCH) or _server is None or _server.world is not jobs.world:
        return
    building = getattr(getattr(getattr(_server, "trade", None), "placing", None), "building", None)
    if building is None or any(claim.kind in ("tent", "ranch") for claim in building.claims()):
        return                                           # nothing can be built in this server: then nobody can be asked for a tent
    from . import red_message
    from .jobs import Refused
    red_message.say(WORDS)
    raise Refused(WORDS[0].lower() + WORDS[1:])


def joined(server) -> None:
    global _server
    _server = server
