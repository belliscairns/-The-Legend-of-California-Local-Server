"""The game's job board at every outpost, and what F does there (25 December 2026). NOT SEEN IN A GAME YET.

  ALTA_JOB_BOARDS=1   a board stands at each outpost, F at it opens the list of its jobs: choose one, read it, take it, give it up.
                      Needs ALTA_JOBS and ALTA_OUTPOSTS; for the list ALTA_WINDOW_PAGES (else the list is a text in the chat).
Off: nothing is made and every byte is as before. On: one thing is new for the game, the board itself, when one comes within 120 m of it.

WHERE THEY STAND. READ, data/outposts.json "kinds": the game's own list of what belongs to an outpost has DCR_WorldJobGiver, with place
and direction, for seven of the eight kinds; the Fishing outpost has none. The 38 outposts of world 622 are the real ones.
THE FORM. jobs.board_spawn: recipe DCR_WorldJobGiver by its Guid, its script DR_WorldJobGiver (2771) with no branch bit, member 0 the mesh
SM_Gameplay_JobBoard_A in a StaticMeshParams (672) and member 1 the handle of state 3, which draws it. MEASURED: number, layout (2 members,
4 bits, kinds) and Guid are the game's; the record is the one the dropped sack is drawn with (loot.placed, SEEN). The two other bits (its
JobGiver script, its WorldObject) and the light above it (state 8, "a job is there and you have none") are not sent.

WHAT F OPENS. With ALTA_JOB_WINDOW=window, card or accept (job_window.py) the game's own window JOBS, and never another one (27 December
2026; the owner: "wrong menu completely"). Without it the page: the jobs as rows of the shop's window. A job taken, done or given up is told on the HUD (hud_status.hint, a banner that was SEEN), because the chat may be off.
TURNING IN: READ DR_JobManager action 37 to 41, there is nothing to hand in. The last kill ends the job, the pay comes by mail.

NOT DONE: the rule "no job without a tent". It is the game's: READ DR_Component_JobGiver actions 5 to 10, who has no JobManager running yet
is refused with DR_Component_JobGiver.NeedTent."""
from __future__ import annotations

import logging
import math

from . import events, shop_pages
from .. import switches

log = logging.getLogger("ds.job_board")

SWITCH = "ALTA_JOB_BOARDS"
SHOW, HIDE, RETRY = 12_000.0, 15_000.0, 5.0              # units and seconds, as stagecoach.py and townsfolk.py


def wanted() -> bool:
    return switches.on(SWITCH)


class BoardPage(shop_pages.JobList):
    """The jobs of a board. As at a shopkeeper, but there is no shop to go back to."""

    def fixed(self) -> list:
        return []


class Board:
    def __init__(self, place, at: tuple, yaw: float) -> None:
        self.place, self.at, self.yaw = place, at, yaw
        self.number: int | None = None
        self.not_before = 0.0


class Boards:
    """A manager of life.Life: the boards near the player stand in the world."""

    def __init__(self, server, ground=None) -> None:
        self.server, self.world, self.ground = server, server.world, ground
        self.boards: dict[str, Board] = {}               # outpost key -> its board
        self.said = False
        self.listener = self.heard
        self.use(server)

    def use(self, server) -> None:
        """This join: its outposts, its jobs and its windows. A kept world keeps the boards that stand."""
        self.server, self.jobs, outposts = server, server.jobs, self.world.outposts
        old, self.boards = self.boards, {}
        for place in outposts.outposts():
            row = ((outposts.kinds.get(place.kind) or {}).get("stands") or {}).get("job_board")
            if not row:
                continue
            new, before = Board(place, *self._spot(place, *row["at"])), old.pop(place.key, None)
            if before is not None and before.at == new.at:
                new.number, new.not_before = before.number, before.not_before
            elif before is not None:
                self._hide(before)
            self.boards[place.key] = new
        for board in old.values():
            self._hide(board)
        for board in self.boards.values():
            if board.number in self.world.things:
                self.jobs.boards.add(board.number)
        events.forget(self.listener)
        events.listen(self.listener, "job")

    def _spot(self, place, x: float, y: float, z: float, yaw: float) -> tuple:
        from .jobs import BOARD_UP
        from .townsfolk import _turned
        at, turn = _turned(place, x, y, z, yaw)
        if place.source != "read":                       # no outpost of the game's stands there: over the bare ground
            low = self.ground(at[0], at[1]) if self.ground is not None else None
            at = (at[0], at[1], (place.at[2] if low is None else low) + BOARD_UP)
        return at, turn

    def step(self, clock: float, x: float, y: float) -> None:
        from . import world_events
        for b in self.boards.values():
            if b.number is not None and b.number not in self.world.things:
                b.number = None
            far = math.dist(b.at[:2], (x, y))
            if world_events.shut(self.world, b.place.key) or far > HIDE:         # attacked or lost: as the shopkeepers
                self._hide(b)
            elif b.number is None and far <= SHOW and clock >= b.not_before:
                self._show(b, clock)

    def _show(self, b: Board, clock: float) -> None:
        from . import prompts
        try:
            b.number = self.jobs.add_board(b.at, b.yaw)
        except Exception as ex:  # noqa: BLE001 - no room in the message, a missing table: it is tried again
            b.not_before = clock + RETRY
            if not self.said:
                self.said = True
                log.warning("[BOARD] no job board at %s: %s: %s", b.place.name, type(ex).__name__, ex)
            return
        prompts.show(self.world, b.number, "board")
        log.info("[BOARD] the job board (entity %d) stands at %s", b.number, b.place.name)

    def _hide(self, b: Board) -> None:
        number, b.number = b.number, None
        if number is not None:
            self.jobs.boards.discard(number)
            if number in self.world.things:
                self.world.remove_thing(number)

    # -- what the player is told --
    def heard(self, what: str, facts: dict) -> None:
        """events.py "job": it is taken, done or given up."""
        if getattr(self.server, "world", None) is not self.world:
            return
        from . import hud_status
        words = {"taken": "New job accepted!", "done": "Job done", "abandoned": "Job given up"}.get(str(facts.get("state")))
        if words:
            hud_status.hint(f"{words}{'' if words.endswith('!') else ':'} {facts.get('name') or ''}".strip())


# --- the page ------------------------------------------------------------------------------------------------------
def page(server, number: int) -> bool:
    """Opens the page of the giver's jobs, when the game's own window is not switched on. -> it is open."""
    trade = getattr(server, "trade", None)
    if trade is None or not shop_pages.enabled() or number not in server.world.things:
        return False
    from . import shop_window
    try:
        window = shop_window.current(trade)
        if window is None or window._room() < 1:         # a list without a row says less than the text in the chat
            return False
        jobs = BoardPage(window, number) if number in server.jobs.boards else shop_pages.JobList(window, number)
        return window.show_page(jobs)
    except Exception as ex:  # noqa: BLE001 - the chat still has the list
        log.warning("[BOARD] the page does not open: %s: %s", type(ex).__name__, ex)
        return False


def press(jobs, number: int) -> bool:
    """HOOK jobs.Jobs.feed_input: F at a board. -> a window answers it, the list need not be said."""
    made = getattr(jobs.world, "job_boards", None)
    if not wanted() or made is None or made.jobs is not jobs:
        return False
    if getattr(getattr(made.server, "panels", None), "open", None):
        return True                                      # another window took this key
    made.server.trade.awake()                            # ValueError: down or dead
    from . import job_window
    if job_window.in_charge(jobs.world):                 # bug 42: never the page, whatever that window does now; a fault there: the chat
        return job_window.coming()
    return page(made.server, number)


# --- the joins -----------------------------------------------------------------------------------------------------
def join(server) -> Boards | None:
    """HOOK progression.from_env, after the jobs and the outposts."""
    world = server.world
    if not wanted():
        return None
    if getattr(world, "outposts", None) is None or getattr(server, "jobs", None) is None or getattr(world, "life", None) is None:
        log.warning("[BOARD] no job boards: they need ALTA_JOBS=1 and ALTA_OUTPOSTS=1")
        return None
    made = getattr(world, "job_boards", None)
    if made is not None and made in world.life.managers:
        made.use(server)
        return made
    from .terrain import land
    ground = land()
    made = world.job_boards = Boards(server, ground.at if ground is not None else None)
    world.life.managers.append(made)
    log.info("[BOARD] %d outposts have a job board", len(made.boards))
    return made


def joined(server) -> None:
    """HOOK ds/server.py, _join_windows, after job_window.joined: the game's own question (ask_window.py) needs the server."""
    from . import job_window
    tracker = job_window._now
    if wanted() and tracker is not None and getattr(server, "jobs", None) is not None:
        tracker.server = server
