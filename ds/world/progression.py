"""The reason to play, put together: every part that counts what the player does and what follows from it.

One call from ds/server.py when the world is ready (`progression.from_env(server)`) starts whatever is switched on, in
the order the parts need, and hangs each on the server under the name the chat commands look for:

    server.tiers       ALTA_PROGRESSION   tiers.py       the company's tier, climbed by finished challenges
    server.mail        ALTA_MAIL          mail.py        letters with money and things, /mail
    server.rewards     ALTA_REWARDS       rewards.py     pays a finished challenge or job, by hand or by letter
    server.challenges  ALTA_CHALLENGES    challenges.py  counts the game's 55 company and 170 personal challenges
    server.jobs        ALTA_JOBS          jobs.py        job boards: /jobs, /job
    server.gather      ALTA_GATHER        gathering.py   wood, stone, plants, skinning
    server.tutorial    ALTA_TUTORIAL      tutorial.py    the game's eleven tips, in the chat
    world.outposts     ALTA_OUTPOSTS      outposts.py    where the outposts are, and finding them

They talk to each other only through events.py. With no switch set this returns None, listens to nothing and changes no
byte. A part that fails to start is logged and left out: the player comes first.

What was counted stays over leaving and coming in again within one run of the server (kept here), and over a restart
when ALTA_SAVE is on. A challenge, job, tier, letter, tip or discovery requests a save on the next world step.
The character keeper also snapshots these parts on its regular timer, on logout and at shutdown.
Nothing here is sent to the game."""
from __future__ import annotations

import logging
import time

from . import events
from .. import switches

log = logging.getLogger("ds.progression")

AT_ONCE = frozenset({"challenge", "job", "tier", "reward", "mail", "tutorial", "discover", "learn"})   # worth writing down at once
SELDOM = 30.0                                            # seconds between two writings for everything else (OURS)

_last: "Progression | None" = None                       # the join before this one, in this run of the server
_kept: dict = {}                                         # name -> what that part had counted when the join before ended


class Progression:
    def __init__(self, server) -> None:
        self.server, self.parts, self.keeper, self.written = server, {}, None, 0.0   # parts: name -> (dump, load)

    def add(self, name: str, dump, load) -> None:
        self.parts[name] = (dump, load)

    def dump(self) -> dict:
        out = {}
        for name, (dump, _load) in self.parts.items():
            try:
                out[name] = dump()
            except Exception as ex:  # noqa: BLE001 - one part must not lose the others
                log.warning("[PROGRESS] %s could not be noted: %s: %s", name, type(ex).__name__, ex)
        return out

    def save(self) -> None:
        self.written = time.monotonic()
        _kept.update(self.dump())
        if self.keeper is not None:
            try:
                self.keeper.save()
            except Exception as ex:  # noqa: BLE001
                log.warning("[PROGRESS] not written: %s: %s", type(ex).__name__, ex)

    def heard(self, what: str, facts: dict) -> None:
        if what in AT_ONCE or time.monotonic() - self.written >= SELDOM:
            self.save()

    def feed_input(self, buttons, yaw: float, in_window: bool) -> None:
        """The keys of one input of the game, for the parts that look at F and the like (gathering, job boards).

        ONE PRESS OF F IS USED BY ONE PART (28 December 2026). MEASURED in the owner's play of that day (events.txt): at 16:09:25.510
        the loot searched a body and at .517 the gathering answered the same press with its red line; at 16:19:36.754 the gathering
        and at .765 the job window answered one press. The loot, the shore and the shops have had the key before this is called
        (ds/server.py), so who took it is asked here: the shore and the loot say it themselves (`took`), for a box that was opened
        is busy and loot.nearest() leaves it out; the jobs come before the gathering and say it too. What follows a press that
        another part used does not get it."""
        s = self.server
        gather, jobs = getattr(s, "gather", None), getattr(s, "jobs", None)
        chest, trade = getattr(s, "loot", None), getattr(s, "trade", None)
        used = bool(getattr(chest, "took", False) or getattr(getattr(s, "beach", None), "took", False))     # this press did something real
        if jobs is not None:
            try:                                         # a window that this press opened (a shop's, a station's) keeps the key too
                jobs.feed_input(buttons, yaw, in_window or used or bool(getattr(getattr(s, "panels", None), "open", None)))
                used = used or bool(getattr(jobs, "took", False))
            except Exception as ex:  # noqa: BLE001
                log.warning("[JOBS] a key could not be reckoned: %s: %s", type(ex).__name__, ex)
        if gather is not None:
            taken = False
            try:                                         # F belongs to a chest, a shopkeeper or a campfire first
                taken = (chest is not None and chest.nearest(yaw) is not None) or (
                    trade is not None and (trade.shops.near() is not None or trade.placing.near() is not None))
            except Exception:  # noqa: BLE001
                pass
            gather.feed_input(buttons, yaw, in_window, taken or used)


def _start(name: str, make):
    try:
        return make()
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[PROGRESS] %s is left out: %s: %s", name, type(ex).__name__, ex)
        return None


def _one_tier(server) -> None:
    """tiers.py may climb while it is loaded (tiers.load). It tells so, but what the challenges and the jobs saved is loaded
    after it and put the old tier back: for good, for nobody climbs that step a second time. Never lower."""
    for part in (server.challenges, server.jobs):
        if server.tiers is not None and part is not None and part.tier < server.tiers.tier:
            part.tier = server.tiers.tier


def _sites_to_the_world(server) -> None:
    """Used-up trees and rocks are the WORLD's, what was gathered is the character's (world start split, 23 December 2026).
    The character's part "gathering" stays whole, so a file from before reads as it always did; the world's part
    "gathering_sites" is loaded after it and wins. Seconds left, never a time of the clock (gathering.Site.plain).
    Without a saved game (no Keeper) nothing here runs."""
    world_parts = getattr(getattr(server, "keeper", None), "world_parts", None)
    g = getattr(server, "gather", None)
    if world_parts is None or g is None:
        return

    def back(saved) -> None:
        if not isinstance(saved, dict) or not isinstance(saved.get("sites"), list):
            raise ValueError("no list of sites")
        g.restore({**g.state(), "sites": saved["sites"]})

    try:
        world_parts.add("gathering_sites", lambda: {"sites": g.state()["sites"]}, back)
        world_parts.load_part("gathering_sites")
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[PROGRESS] the used-up trees and rocks are not the world's in this join: %s: %s", type(ex).__name__, ex)


def from_env(server) -> Progression | None:
    """Starts the parts that are switched on. Called once per join; the join before is noted and its listeners go."""
    global _last
    events.forget_join_before()                          # nothing of the join before may count a second time
    if _last is not None:
        try:                                             # FOUND 24 Dec: a save that raised left the old listeners, so everything counted twice
            _last.save()
        except Exception:  # noqa: BLE001 - the join comes first
            log.exception("[PROGRESS] the join before could not be saved")
    _last = None
    from . import challenge_window, challenges, gathering, jobs, mail, outposts, progress_save, rewards, tiers, tutorial
    world, panels = server.world, getattr(server, "panels", None)
    chat, giver = getattr(panels, "chat", None), getattr(server, "giver", None)
    purse = getattr(panels, "purse", None)
    p = Progression(server)

    server.tiers = _start("tiers", tiers.from_env)
    server.mail = _start("mail", lambda: mail.from_env(giver, purse, chat))
    server.rewards = _start("rewards", lambda: rewards.from_env(giver, purse, chat, mail=server.mail))
    from . import personal_rewards, post                 # ALTA_POST: letters take their time; ALTA_PERSONAL_REWARDS
    server.post = _start("post", lambda: post.join(server))
    if server.post is not None:
        p.add("post", server.post.dump, server.post.load)
    for name in ("tiers", "mail", "rewards"):
        part = getattr(server, name)
        if part is not None:
            p.add(name, part.dump, part.load)
    from . import learning                               # ALTA_LEARN: recipes are learned from schematics; None without it
    server.learning = _start("learning", lambda: learning.from_env(getattr(server, "trade", None), chat, server.tiers))
    if server.learning is not None:
        p.add(learning.PART, server.learning.dump, server.learning.load)

    if server.mail is not None and server.learning is not None:
        server.mail.teach = server.learning.learn_recipes    # a recipe in a letter is learned, not lost
    server.challenges = _start("challenges", lambda: challenges.from_env(world, chat))
    server.personal = _start("personal rewards", lambda: personal_rewards.join(server))
    if server.personal is not None:
        p.add("personal_rewards", server.personal.dump, server.personal.load)
    challenge_window.use(server.challenges)              # ALTA_CHALLENGE_WINDOW=chat reads its listing; None is fine
    server.jobs = _start("jobs", lambda: jobs.from_env(world, chat))
    from . import shop_pages
    shop_pages.use_jobs(server.jobs)                     # ALTA_WINDOW_PAGES: "Jobs here" in a shopkeeper's window
    server.gather = _start("gathering", lambda: gathering.from_env(
        world, giver, chat, getattr(server, "combat", None), getattr(server, "body_anim", None)))
    from . import seedlings                              # ALTA_SEEDLING...: the seedling harvest; None without gathering
    server.seedlings = _start("seedlings", lambda: seedlings.join(server))
    for name, at in (("challenges", "challenges"), ("jobs", "jobs"), ("gathering", "gather")):
        part = getattr(server, at)
        if part is not None:
            p.add(name, part.state, part.restore)
    import os
    server.timber = None
    if switches.on("ALTA_TIMBER") and server.gather and getattr(server, "trade", None):
        from . import timber
        server.timber = _start("timber", lambda: timber.Timber(server))
        if server.timber is not None:
            p.add("timber", server.timber.dump, server.timber.restore)
    if _start("outposts", lambda: outposts.from_env(world, chat)) is not None:
        p.add("outposts", lambda: outposts.state(world), lambda kept: outposts.restore(world, kept))
    from . import town_chests                            # ALTA_TOWN_CHESTS: chests in the settlements; None without it
    _start("town chests", lambda: town_chests.join(server))
    from . import lawless                                # ALTA_LAWLESS: lawless land, its caches, the black market; None without it
    _start("lawless land", lambda: lawless.join(server))
    from . import hideouts                               # ALTA_HIDEOUTS: who is dead in the hideouts and strongholds is the world's
    _start("hideouts", lambda: hideouts.join(server))
    from . import bandit_camps                           # ALTA_BANDIT_CAMPS: the quiet time after a death
    _start("bandit camps", lambda: bandit_camps.join(server, p))
    from . import stagecoach                             # ALTA_STAGECOACH: the coach drivers at the outposts; None without it
    coaches = _start("stagecoach", lambda: stagecoach.join(server))
    if coaches is not None:
        p.add("stagecoach", coaches.dump, coaches.load)
    from . import job_board                              # ALTA_JOB_BOARDS: a job board at each outpost; None without it
    _start("job boards", lambda: job_board.join(server))

    from . import wanderers                              # ALTA_WANDERERS: Salvador Rojas and the prospector come to an outpost
    server.wanderers = _start("wanderers", lambda: wanderers.join(server))
    from . import trading                                # ALTA_SHOP_RULES: tier 1 goods, several at once, the bin's morning
    server.trading = _start("trading", lambda: trading.join(server))

    if not p.parts and not tutorial.wanted():
        server.tutorial = None
        return None
    p.keeper = _start("saving", lambda: progress_save.from_env(server))
    if getattr(p.keeper, "owner", None) is not None:
        _kept.clear()  # The combined save already includes the last join, even before the disk write completes.
    if p.keeper is not None:
        for name, (dump, load) in p.parts.items():
            p.keeper.add(name, dump, load)
        back = p.keeper.load()
    else:
        back = []
    for name, (_dump, load) in p.parts.items():          # within one run what was kept here is the newest
        if name in _kept:
            try:
                load(_kept[name])
                back.append(name)
            except Exception as ex:  # noqa: BLE001
                log.warning("[PROGRESS] %s is not back: %s: %s", name, type(ex).__name__, ex)
    _one_tier(server)
    learning.old_save(server.learning, p.keeper, _kept)  # ALTA_LEARN: a character from before keeps what he could make
    if server.mail is not None:
        server.mail.settle()                             # recipes that waited in a letter, now that the saved book is open
    _sites_to_the_world(server)
    # the tutorial last: its last tip asks how many challenges are done, and it keeps its own state over a join
    server.tutorial = _start("tutorial", lambda: tutorial.from_env(world, panels))
    if server.tutorial is not None:
        server.tutorial.beach = getattr(server, "beach", None)       # the way to the nearest debris
        p.add("tutorial", server.tutorial.state, server.tutorial.restore)
        if p.keeper is not None:
            p.keeper.add("tutorial", server.tutorial.state, server.tutorial.restore)
            stored = getattr(p.keeper, "_stored", {})
            if "tutorial" in stored and "tutorial" not in _kept:
                _start("tutorial's save", lambda: server.tutorial.restore(stored["tutorial"]))
    from . import journal                                # ALTA_JOURNAL: what the personal journals ask and no event says
    server.journal = journal.join(server)
    if server.personal is not None:
        server.personal.catch_up()                       # what was done before the switch was on is paid now, once
    p.listener = p.heard                                 # one and the same object, as events.forget wants it
    events.listen(p.listener)                            # after all the others: it writes down what they counted
    _last = p
    log.info("[PROGRESS] on: %s%s", ", ".join(p.parts), f"; back from before: {', '.join(sorted(set(back)))}" if back else "")
    return p
