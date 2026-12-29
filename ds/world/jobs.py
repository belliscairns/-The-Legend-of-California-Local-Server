"""Job boards: work for pay at a shopkeeper or a job board. The server's own version, told through the chat box.

  ALTA_JOBS=1            on. Off without it: nothing here runs and nothing the server sends changes.
  ALTA_JOBS_SEED=7       the same jobs in every run          ALTA_JOBS_TIER=1     the company's tier until tiers.py tells another ("tier")
  ALTA_JOBS_MINUTES=60   a job day; 60 is the game's own     ALTA_JOBS_COOLDOWN=0 a new job at once after one is done (ours)
  ALTA_JOBS_TARGETS=0    the server puts no bandits or animals where a job is (it does without this)
  ALTA_JOBS_NIGHT=1      a night job counts only at night (off without it; the night is seen with ALTA_DAYNIGHT)
  ALTA_JOBS_BOARD=1      layer B, never seen in a game: the game's own job board stands 5 m in front of the start ("600,-200": forward,right)
  ALTA_JOB_BOARDS=1      one at every outpost, where the game's data has it (job_board.py), and F there opens the list as a window

In the chat:  /jobs           the list of the shopkeeper or board you stand at (F at a board does the same)
              /job            your job and how far it is        /job 2          reads job 2 of the list
              /job take 2     takes it; with a job running: /job take 2 yes     /job abandon    gives it up
              /job reset      the game's own debug commands Jobs.ResetCooldown and Jobs.Reroll in one

READ in the game's scripts and recipes (data/jobs.json says where each number is from; the note is
project-status/swarm-findings/progression-2026-12-23/jobs-and-mail.md):
  * six kinds of job, all "eliminate N of a kind in a place": bandits of an area, bandits of one camp (from tier 2), animals,
    animals at night, predators (from tier 2), wolves at night (from tier 2). Who the bandits are goes by the tier: Outlanders,
    Los Desperados, Syndicate, Legion Sangre;
  * a board offers 3 jobs for each tier from 1 to the company's; a company has one job at a time; taking another one gives the
    old one up; after a finished job there is no new one until the next sunrise; at sunrise all lists are thrown away;
  * the pay is rolled when the job is made, from two tables: one for the company (gold coins and one more thing) and one for
    each player (cash, sometimes ammunition), more for a higher tier and for more kills; it comes by mail.
OURS: which area a job is in (the game takes any area of that tier, here one of the three nearest), a small camp standing in for the
game's points of interest (the server has none), the men and animals the server puts there, every sentence in the chat.

This module COUNTS and TELLS. It does not pay, send mail, save or change a tier: it tells events.py
    events.tell("job", name=<title>, state="taken" | "done" | "abandoned", reward={item: how many}, ...)
and whoever pays listens there. It listens to "kill" (who, kind, place, number) and "tier" (tier)."""
from __future__ import annotations

import json
import logging
import math
import os
import random
import re
import textwrap
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from . import events, prompts
from .. import switches

log = logging.getLogger("ds.jobs")

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "jobs.json"
OFF = ("", "0", "off", "no", "false")
USE = frozenset((25, 47))                                # button bits of IA_Interact (F) and IA_PickUp, as loot.py and trade.py
REACH = 350.0                                            # units to the shopkeeper or board, as shops.py
NEAR_AREAS = 3                                           # ours: a job is in one of so many nearest areas of its tier
AROUND = 30_000.0                                        # ours: without the map of areas a job is within 300 m of its giver
CAMP_SIZE = "Small"                                      # ours: the server's camps have 1 to 5 men; READ are the numbers of each size
LOOK = 5.0                                               # seconds between two looks whether the targets are there
SIDES_TRIED = 24                                         # ours: how often another side of the player is tried for good ground
GROUP, AWAY, APART = 3, (6_000.0, 9_000.0), 600.0        # ours: so many at a time, so far from the player, so far from each other
LEFT = 19_500.0                                          # as encounters.py: nobody so near any more, they go
NEAR_CHECK = 0.5                                         # seconds between two looks who stands near the player
WAYS = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")     # yaw 0, 45, ... as commands.py
BOARD_AT = (500.0, 150.0)                                # ours: forward, right of the start
BOARD_UP = 120.0                                         # its middle over the ground: READ, at the outposts it is 0.9 to 1.3 m above the shopkeeper's feet
BOARD_MESH_PARAMS, BOARD_MESH_MEMBERS = 672, 16          # STU_StaticMeshParams, member 0 is the mesh: READ and SEEN drawn in loot.py
_data: dict | None = None
_live: "Jobs | None" = None                              # the one that listens: a new join takes its place


class Refused(ValueError):
    """The sentence the player reads (commands.py answers a ValueError with "Not done: ...")."""


def wanted() -> bool:
    return switches.on("ALTA_JOBS", other=True)


def data() -> dict:
    global _data
    if _data is None:
        _data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return _data


# --- the pay ---------------------------------------------------------------------------
def curve_at(rows: list, x: float) -> float:
    """The value of one of the game's curves ([x, value, how it goes on]) at x; flat before the first and after the last row."""
    if not rows:
        return 1.0
    if x <= rows[0][0]:
        return rows[0][1]
    for (x0, v0, how), (x1, v1, _) in zip(rows, rows[1:]):
        if x < x1:
            return v0 if how == "step" else v0 + (v1 - v0) * (x - x0) / (x1 - x0)
    return rows[-1][1]


def _times(mods, tier: int, stats: dict) -> float:
    """INFERRED: each modifier of an entry multiplies (curve at the tier, or at the largest of its stats, times its scalar)."""
    out = 1.0
    for m in mods or ():
        values = [stats.get(name, 0) for name in m.get("stats", ())] or [0]
        x = tier if m.get("use_tier") else max(values) if m.get("how") == "Largest" else sum(values)
        out *= curve_at(data()["curves"].get(m.get("curve") or "", []), x) * m.get("scalar", 1.0)
    return out


def pay(table: str, rng: random.Random, tier: int, stats: dict, _deep: int = 0) -> dict[str, int]:
    """{item: how many} out of one of the game's tables, as loot.roll, and with what loot.roll leaves out: the curves that
    make a count or a chance larger (the job tables are the ones that have them)."""
    from . import loot
    node, out = loot.data()["tables"].get(table), {}
    if node is None:
        raise KeyError(f"no loot table {table!r}")
    if _deep > loot.DEEPEST:
        raise ValueError(f"the loot table {table!r} names itself")
    if not loot.allowed(node, tier, stats):
        return out
    chance = lambda e: e["chance"] * _times(e.get("chance_mods"), tier, stats)
    picked = [e for e in node.get("all", ()) if loot.allowed(e, tier, stats) and rng.random() * 100 < chance(e)]
    choice = [e for e in node.get("one", ()) if loot.allowed(e, tier, stats) and chance(e) > 0]
    if choice:
        picked += rng.choices(choice, [chance(e) for e in choice])
    for e in picked:
        low, high = sorted((round(e["min"]), round(e["max"])))
        count = round(rng.randint(low, high) * _times(e.get("count_mods"), tier, stats))
        if "item" in e:
            got = [{e["item"]: count}]
        elif "table" in e:
            times, each = (1, count) if e.get("scales") else (count, 1)
            got = [{k: n * each for k, n in pay(e["table"], rng, tier, stats, _deep + 1).items()} for _ in range(times)]
        else:
            got = []
        for part in got:
            for key, n in part.items():
                if n > 0:
                    out[key] = out.get(key, 0) + n
    return out


def shown(items: dict) -> str:
    """"42 gold coins, $20": what a job pays, for the chat."""
    try:
        from .trade import name_of
    except Exception:  # noqa: BLE001 - a list without the names of the shop is still a list
        name_of = lambda key: key.replace("_", " ")
    parts = []
    for key, n in items.items():
        try:
            name = name_of(key)
        except Exception:  # noqa: BLE001
            name = key.replace("_", " ")
        parts.append(f"${n:g}" if key == "currency_cash_dollars" else f"{n:g} {name}")
    return ", ".join(parts) or "nothing"


# --- who counts as what --------------------------------------------------------------------
def kinds_of(who: str) -> frozenset:
    """The game's kinds ("Outlander", "Critter", "Predator", "Wolf" ...) of a thing of the spawn table, by its recipe and the
    recipes that one is built on; empty for what the table does not know."""
    from . import people, spawns
    table = data()["who_is_what"]
    try:
        recipe = spawns.RECIPES.get(who) or spawns.RECIPES.get(people.find(who, spawns.RECIPES))
    except Exception:  # noqa: BLE001 - a name nobody knows
        recipe = None
    if recipe is None:
        return frozenset()
    for path in (recipe.dcr, *recipe.parents):
        name = path.rsplit(".", 1)[-1]
        if name in table:
            return frozenset(table[name])
    return frozenset()


def name_of_kind(kind: str, count: int = 2) -> str:
    names = data()["target_names"].get(kind) or {}
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", kind)   # "Legion Sangre": the one kind whose name the data does not give
    return names.get("one" if count == 1 else "other") or spaced


def written(text: str, words: dict, count: int) -> str:
    """One of the game's job texts with its blanks filled, as FN_ITask_FormatWildcards does."""
    text = re.sub(r"\{KillCount\}\|plural\(one=(.*?), other=(.*?)\)", lambda m: m[1] if count == 1 else m[2], text)
    for word, value in words.items():
        text = text.replace("{" + word + "}", str(value))
    return re.sub(r"\s{2,}", " ", text).strip()


# --- one job -------------------------------------------------------------------------------
@dataclass
class Job:
    id: int
    kind: str                                            # a key of data()["kinds"]
    tier: int
    title: str
    text: str
    target: str                                          # the game's kind: "Outlander", "Critter" ...
    count: int
    place: str                                           # "Trinidad, Klamath"
    middle: tuple                                        # x, y
    area: int | None = None                              # the number of the area (zones.py); None: `radius` round the middle
    radius: float = AROUND
    night: bool = False
    party: dict = field(default_factory=dict)            # what the company gets
    personal: dict = field(default_factory=dict)         # what each player gets
    giver: str = ""                                      # the board it hung on, and the sender of the mail
    text_no: int = -1                                    # which of the kind's texts it has
    poi: str = ""                                        # ALTA_CAMP_BOUNTY: the key of the place of bandits (bounty.py), `radius` round it
    done: int = 0

    @property
    def reward(self) -> dict:
        out = dict(self.party)
        for key, n in self.personal.items():
            out[key] = out.get(key, 0) + n
        return out

    def goal(self) -> str:
        return f"{self.done}/{self.count} {name_of_kind(self.target, self.count)} eliminated"

    def pays(self) -> str:
        return shown(self.party) + (f"; you: {shown(self.personal)}" if self.personal else "")


def _job(row: dict) -> Job:
    row = {k: v for k, v in row.items() if k in Job.__dataclass_fields__}
    return Job(**{**row, "middle": tuple(row["middle"])})


# --- the boards ----------------------------------------------------------------------------
class Jobs:
    """One for each join. `say(text)` shows a line in the chat."""

    def __init__(self, world, say=None, rng: random.Random | None = None, tier: int = 1) -> None:
        self.world, self._out, self.rng = world, say or (lambda text: None), rng or random.Random()
        self.tier = min(4, max(1, tier))                 # the company's
        self.day_seconds = switches.number("ALTA_JOBS_MINUTES", 0) * 60.0 or float(data()["rules"]["day_seconds"])
        self.day = self._today()
        self.offers: dict[str, list[Job]] = {}           # giver -> today's list
        self.current: Job | None = None
        self.rest_until = -1                             # the day from which a new job can be taken; -1: now
        self.finished = 0
        self.boards: set[int] = set()                    # the things of the world that are job boards
        self.mine: set[int] = set()                      # the men and animals this module put there
        self.yaw, self.took = 0.0, False
        self._next_id, self._zones, self._held = 1, None, USE
        self._told: set = set()
        self.listener = self.heard                       # one and the same for events.listen and events.forget
        self._near_at, self._make_at, self._sorry, self.closed = -math.inf, 0.0, False, False
        self._plan_sunrise()

    # -- what it needs of the world --
    def say(self, text: str) -> None:
        log.info("[JOBS] %s", text.replace("\n", " | "))
        try:
            from .chat import LONGEST
        except Exception:  # noqa: BLE001
            LONGEST = 300
        for line in text.split("\n"):
            for piece in textwrap.wrap(line, LONGEST) or [""]:
                self._out(piece)

    def _plan(self, when: float, do) -> None:
        at = getattr(self.world, "at", None)
        if at is not None:
            at(when, do)

    def zones(self):
        if self._zones is None:
            from . import zones
            start = getattr(self.world, "start", None) or (self.world.player.position if self.world.player else (0.0, 0.0))
            self._zones = zones.Zones.load(start) or ()
        return self._zones or None

    def _here(self) -> tuple:
        if self.world.player is None:
            raise Refused("nobody is in the world yet")
        return tuple(self.world.player.position)

    # -- the day --
    def _first(self) -> float:
        """The world's clock runs from ten minutes after sunrise, as habitat.sky has it, when the day is the game's own."""
        from . import habitat
        return habitat.FIRST if self.day_seconds == habitat.DAY_SECONDS + habitat.NIGHT_SECONDS else 0.0

    def _today(self) -> int:
        from . import habitat
        return int((habitat.now(self.world) + self._first()) // self.day_seconds)

    def _next_sunrise(self) -> float:
        """On the world's clock, for its plans."""
        shift = getattr(self.world, "day_shift", 0.0)
        return (self._today() + 1) * self.day_seconds - self._first() - shift

    def is_night(self) -> bool:
        from . import habitat
        return habitat.sky(habitat.now(self.world)).night

    def _new_day(self) -> bool:
        """READ: at sunrise every list is thrown away; the job that was taken stays."""
        today = self._today()
        if today == self.day:
            return False
        self.day, had = today, bool(self.offers)
        self.offers = {}
        return had

    _suns = 0

    def _plan_sunrise(self) -> None:
        self._suns = turn = self._suns + 1
        self._plan(self._next_sunrise(), lambda: self._sunrise() if turn == self._suns else None)

    def day_moved(self) -> None:
        """/time: the sunrise that was planned is another one now, and a day may have begun."""
        self._sunrise()

    def _sunrise(self) -> None:
        if self.closed:
            return
        rested = 0 <= self.rest_until <= self._today()
        if self._new_day() or rested:
            self.say("Sunrise: the job boards have new jobs." + (" You can take one again." if rested else ""))
        if rested:
            self.rest_until = -1
        self._plan_sunrise()

    def resting(self) -> bool:
        self._new_day()
        if not switches.on("ALTA_JOBS_COOLDOWN", True, other=True, empty=True):
            return False
        return self.rest_until > self.day

    def _wait(self) -> str:
        return f"{max(1, round((self._next_sunrise() - self.world.clock) / 60))} min"

    # -- who gives jobs --
    def _is_giver(self, number: int) -> bool:
        from . import lawless, people, spawns, stagecoach, wanderers
        thing = self.world.things.get(number)
        if thing is None or stagecoach.is_driver(self.world, number) or lawless.is_market(number) or wanderers.is_one(self.world, number):
            return False
        return number in self.boards or (thing.key in spawns.RECIPES and people.kind_of(thing.key) == "vendor")

    def near(self, faced: bool = False) -> int | None:
        """The nearest shopkeeper or job board within reach of the player, or None. `faced`: only one that a press of F is for
        (_faced); the chat's /job asks without it, as before."""
        x, y, z = self._here()
        best = None
        for number, thing in self.world.things.items():
            far = math.dist((x, y), thing.place[:2])
            if far <= REACH and (best is None or far < best[0]) and self._is_giver(number) and not prompts.skips(self.world, number) \
                    and (not faced or self._faced(number, thing.place, far, (x, y, z))):
                best = (far, number)
        return best and best[1]

    def _faced(self, number: int, place, far: float, here) -> bool:
        """F is for this giver, a shopkeeper or a board: he stands in front, as the shop asks it of its keeper (trade.in_front, the
        same numbers), and with the buttons on the player does not look at another thing that has a button (prompts.meant).
        MEASURED 28 December 2026 (events.txt 16:19:36.751 to .765): F with the back to the stable keeper, 1.2 m behind, looking at
        the big sled: the shop did not answer, the job window did, for every giver within 3.5 m counted wherever he stood."""
        from .trade import IN_VIEW, TOO_HIGH
        if getattr(self.world, "aimed", None) == number:
            return True                                  # ALTA_PROMPTS: its button is shown, so F is for it
        if prompts.meant(self.world) not in (None, number):
            return False                                 # he looks at something else, from too far for its button: F was for that
        off = (math.degrees(math.atan2(place[1] - here[1], place[0] - here[0])) - self.yaw + 180.0) % 360.0 - 180.0
        return abs(place[2] - here[2]) <= TOO_HIGH and (far <= 60 or abs(off) <= IN_VIEW)

    def _giver(self) -> tuple[str, tuple]:
        number = self.near()
        if number is None:
            raise Refused("there is no shopkeeper and no job board next to you" + (
                "; /job tells about the job you have" if self.current else ""))
        place = self.world.things[number].place
        return f"{round(place[0] / 100)},{round(place[1] / 100)}", (place[0], place[1])

    def add_board(self, place, yaw: float = 0.0) -> int:
        """Layer B: the game's own job board as a thing in the world. Raises when it cannot be made."""
        number = self.world.add_thing(board_spawn(place, yaw)).number
        self.boards.add(number)
        log.info("[JOBS] a job board is entity %d at %.0f,%.0f,%.0f", number, *place)
        return number

    # -- making a list --
    def _areas(self, tier: int, at: tuple, taken: set) -> list:
        """[(number, name, region, middle)] of the areas a job of this tier may be in, the nearest first."""
        zones = self.zones()
        if zones is None:
            return []
        rows = [(n, a) for n, a in zones.areas.items() if zones.tiers.get(n) == tier and n not in taken]
        rows.sort(key=lambda row: math.dist(row[1]["middle"], at))
        out = []
        for n, area in rows[:NEAR_AREAS]:
            middle = tuple(area["middle"])
            names = sorted(area.get("names") or (), key=lambda name: math.dist(name[1:3], middle))
            out.append((n, names[0][0] if names else f"area {n}", area["region"].replace("_", " ").title(), middle))
        return out

    def _make(self, key: str, tier: int, giver: str, at: tuple, have: list[Job]) -> Job | None:
        """One job of this kind and tier, or None when it cannot be (READ: the board then tries another kind)."""
        kind = data()["kinds"][key]
        targets = [t["type"] for t in kind["targets"] if t.get("tier") in (None, tier)]
        counts = next((c for c in kind["counts"] if c.get("tier") == tier), None) or next(
            (c for c in kind["counts"] if "tier" not in c), None)
        if not targets or counts is None:
            return None
        from . import bounty
        den = bounty.choose(self, tier, at, have) if kind["where"] == "poi" else None      # ALTA_CAMP_BOUNTY: a place that is there
        if den is not None:
            middle, zones = den[0].at[:2], self.zones()
            area = (zones.at(*middle) or None) if zones else None
            name, _, region = (zones.name(*middle) if area else "these parts, California").partition(", ")
        elif self.zones() is None:
            area, name, region, middle = None, "these parts", "California", at
        else:
            free = self._areas(tier, at, {j.area for j in have})
            if not free:
                return None
            area, name, region, middle = self.rng.choice(free)
        target = self.rng.choice(targets)
        low, high = (1.0, 1.0) if kind["where"] != "poi" else kind["count_times_by_size"][CAMP_SIZE]
        low, high = sorted((int(counts["min"] * low), int(counts["max"] * high)))
        count = max(1, self.rng.randint(low, high))
        if den is not None:                              # READ: by the size of the place; OURS: never more than live there
            low, high = kind["count_times_by_size"].get(den[1], (1.0, 1.0))
            low, high = sorted((round(counts["min"] * low), round(counts["max"] * high)))
            count = max(1, min(self.rng.randint(low, high), den[2]))
        used = {j.text_no for j in have if j.kind == key}                 # READ: a text nobody has yet, if there is one
        text_no = self.rng.choice([n for n in range(len(kind["texts"])) if n not in used] or range(len(kind["texts"])))
        raw = kind["texts"][text_no]
        words = {"ZoneName": region, "SubzoneName": name, "PoiName": f"camp near {name}", "KillCount": count,
                 "AgentType_one": name_of_kind(target, 1), "AgentType_other": name_of_kind(target, 2)}
        if den is not None:
            words["PoiName"] = den[0].name
        from . import lawless                            # ALTA_LAWLESS: a job in lawless land also pays contraband; {} without it
        stats = {"JobNumKills": count, "PvP_Active": 0, **lawless.stats(middle)}
        try:
            party, personal = pay(kind["party"], self.rng, tier, stats), pay(kind["personal"], self.rng, tier, stats)
        except (KeyError, ValueError) as ex:
            log.warning("[JOBS] the pay of %s could not be rolled: %s", key, ex)
            party, personal = {}, {}
        job = Job(self._next_id, key, tier, written(raw["title"], words, count), written(raw["text"], words, count), target, count,
                  f"{name}, {region}", tuple(middle), area, AROUND, kind["night"], party, personal, giver, text_no)
        if den is not None:
            job.poi, job.place, job.radius = den[0].key, f"{den[0].name}, {name}", bounty.reach(den[1])
        self._next_id += 1
        return job

    def _list_for(self, giver: str, at: tuple, tiers) -> list[Job]:
        """READ DR_JobManager, procedure GenerateNewJobListForGiver: for each tier three jobs; the kind is drawn, the camp kind
        weighing as much as all the others together; a kind that gives no job is left out for that tier."""
        rules, kinds, jobs = data()["rules"], data()["kinds"], []
        for tier in tiers:
            bad: set = set()
            while sum(j.tier == tier for j in jobs) < rules["jobs_per_tier"]:
                can = [k for k, v in kinds.items() if v["least_tier"] <= tier and k not in bad]
                if not can:
                    break
                camp = next((k for k in can if kinds[k]["where"] == "poi"), None)
                weights = [1.0 if k == camp or len(can) == 1 else 1.0 / (len(can) - 1) if camp else 1.0 for k in can]
                key = self.rng.choices(can, weights)[0]
                job = self._make(key, tier, giver, at, jobs)
                if job is None:
                    bad.add(key)
                else:
                    jobs.append(job)
        return jobs

    def offered(self, giver: str, at: tuple) -> list[Job]:
        """Today's list of this giver; made when somebody first asks (READ), and longer when the company's tier has risen."""
        self._new_day()
        have = self.offers.get(giver)
        if have is None:
            have = self.offers[giver] = self._list_for(giver, at, range(data()["rules"]["first_tier"], self.tier + 1))
            log.info("[JOBS] the board at %s has %d job(s) for tier 1 to %d", giver, len(have), self.tier)
        elif have and max(j.tier for j in have) < self.tier:
            have += self._list_for(giver, at, [self.tier])
        return have

    # -- the chat --
    def _way(self, to: tuple) -> str:
        x, y, _ = self._here()
        far = math.dist((x, y), to[:2])
        way = WAYS[round(math.degrees(math.atan2(to[1] - y, to[0] - x)) / 45.0) % 8]
        return f"{far / 100_000:.1f} km {way}" if far >= 100_000 else f"{far / 100:.0f} m {way}"

    def _row(self, job: Job) -> str:
        night = ", at night" if job.night else ""
        return (f"[tier {job.tier}] {job.title}: {job.count} {name_of_kind(job.target, job.count)} in {job.place}{night} "
                f"({self._way(job.middle)}). Pays {job.pays()}.")

    def listing(self, rest: str = "") -> str:
        giver, at = self._giver()
        jobs = self.offered(giver, at)
        if not jobs:
            return "The board is empty today."
        lines = [f"Job board: {len(jobs)} job(s), new ones at sunrise in {self._wait()}."]
        lines += [f"{n}. {self._row(job)}" + (" << yours" if self.current and job.id == self.current.id else "")
                  for n, job in enumerate(jobs, 1)]
        lines.append(f"You finished a job today: the next one after sunrise, in {self._wait()}." if self.resting() else
                     "/job take 1 takes one, /job 1 reads it." + (" You have a job: /job" if self.current else ""))
        return "\n".join(lines)

    def _pick(self, text: str) -> Job:
        giver, at = self._giver()
        jobs = self.offered(giver, at)
        if not text.isdigit() or not 1 <= int(text) <= len(jobs):
            raise Refused(f"say which job, 1 to {len(jobs)}" if jobs else "the board is empty today")
        return jobs[int(text) - 1]

    def status(self) -> str:
        job = self.current
        if job is None:
            return ("You have no job" + (f" and finished one today: the next after sunrise, in {self._wait()}." if self.resting()
                                         else ". Shopkeepers and job boards have some: /job list"))
        inside = " You are there." if self._inside(job, *self._here()[:2]) else f" It is {self._way(job.middle)}."
        return f"Your job: {job.title}. {job.text}\n{job.goal()} in {job.place}.{inside} Pays {job.pays()}. /job abandon gives it up."

    def command(self, rest: str = "") -> str:
        """What "/job ..." answers."""
        word, _, more = rest.strip().lower().partition(" ")
        if word == "":
            return self.status()
        if word == "list":
            return self.listing()
        if word.isdigit():
            job = self._pick(word)
            return f"{job.title} (tier {job.tier}). {job.text}\n{job.count} {name_of_kind(job.target, job.count)} in {job.place}, " \
                   f"{self._way(job.middle)}. Pays {job.pays()}. /job take {word}"
        if word in ("take", "accept"):
            which, _, sure = more.strip().partition(" ")
            return self.take(self._pick(which), sure.strip() in ("yes", "y", "sure"))
        if word in ("abandon", "drop", "cancel"):
            return self.abandon()
        if word == "reset":
            self.rest_until, self.offers = -1, {}
            return "Done: a job can be taken again, and every board writes a new list."
        raise Refused("it is /job, /job 2, /job take 2, /job abandon or /job reset; /job list is the list")

    def take(self, job: Job, sure: bool = False) -> str:
        from . import job_tent                           # ALTA_JOBS_NEED_TENT: refuses who has no tent
        job_tent.refuse(self)
        if self.resting():
            raise Refused(f"you finished a job today; the next one after sunrise, in {self._wait()}")
        if self.current is not None:
            if job.id == self.current.id:
                raise Refused("that is the job you have")
            if not sure:                                 # READ: the game asks before it gives the old one up
                raise Refused(f"you have a job ({self.current.title}); \"/job take <number> yes\" gives it up for this one")
            self._end("abandoned")
        self.current, job.done = job, 0
        self._make_at, self._sorry = self.world.clock, False
        self._tell("taken")
        self._plan(self.world.clock + LOOK, self._look)
        return f"Job taken: {job.title}. Eliminate {job.count} {name_of_kind(job.target, job.count)} in {job.place}" \
               f"{' at night' if job.night else ''}, {self._way(job.middle)}. Pays {job.pays()}."

    def abandon(self) -> str:
        if self.current is None:
            raise Refused("you have no job")
        title = self.current.title
        self._end("abandoned")
        return f"Job given up: {title}."

    def _tell(self, state: str) -> None:
        job = self.current
        events.tell("job", name=job.title, state=state, reward=job.reward, party=dict(job.party), personal=dict(job.personal),
                    tier=job.tier, kind=job.kind, id=job.id, target=job.target, count=job.count, done=job.done, place=job.place,
                    giver=job.giver, mail=dict(data()["mail"]["ours"], body=job.title,
                                               seconds=data()["rules"]["reward_mail_seconds"]))

    def _end(self, state: str) -> None:
        job = self.current
        self._tell(state)
        self.current = None
        if state == "done":                              # READ DR_JobManager action 37: a finished job is destroyed, so it
            for jobs in self.offers.values():            # hangs on no board any more and cannot be taken and paid again
                jobs[:] = [j for j in jobs if j.id != job.id]

    # -- counting --
    def _inside(self, job: Job, x: float, y: float) -> bool:
        zones = self.zones()
        if job.area is not None and zones is not None and not job.poi:
            return zones.at(x, y) == job.area
        return math.dist((x, y), job.middle) <= job.radius

    def heard(self, what: str, facts: dict) -> None:
        """events.py: a kill, or the company's new tier."""
        if what == "tier":
            try:
                self.tier = min(4, max(1, int(facts.get("tier") or self.tier)))
            except (TypeError, ValueError):              # a tier that is no number: the old one stays
                pass
            return
        job = self.current
        if what != "kill" or job is None:
            return
        number, place = facts.get("number"), facts.get("place")
        try:                                             # a place that is none ("", one number, text) is no place
            place = None if place is None else (float(place[0]), float(place[1]))
        except (TypeError, ValueError, IndexError, KeyError):
            place = None
        if not isinstance(number, int):
            number = None
        ours = number in self.mine
        self.mine.discard(number)
        if job.target not in kinds_of(str(facts.get("who") or "")):
            return
        if place is None and self.world.player is not None:
            place = self.world.player.position
        if not ours and place is not None and not self._inside(job, place[0], place[1]):
            from . import bounty
            if not (job.poi and bounty.lives_there(self, job, number)):
                return
        if job.night and switches.on("ALTA_JOBS_NIGHT", other=True) and not self.is_night():
            return
        job.done += 1
        if job.done < job.count:
            self.say(f"Job: {job.goal()}.")
            return
        self.finished += 1
        self.rest_until = self._today() + 1              # READ: no new job until the next sunrise
        self.say(f"Job done: {job.title}. {job.goal()}. It pays {job.pays()}.")
        self._end("done")

    # -- the targets --
    def _alive(self) -> list[int]:
        things = self.world.things
        self.mine = {n for n in self.mine if n in things and (things[n].health is None or things[n].health > 0)}
        return sorted(self.mine)

    def _look(self) -> None:
        """Every few seconds while a job runs: are there enough of its targets where the player is?"""
        job = self.current
        if job is None or self.closed:
            return
        self._plan(self.world.clock + LOOK, self._look)
        if not switches.on("ALTA_JOBS_TARGETS", True, other=True, empty=True) or self.world.player is None:
            return
        try:
            self._keep_up(job)
        except Exception as ex:  # noqa: BLE001 - no room, a missing file: the job stays, and the next look tries again
            log.warning("[JOBS] no targets were made: %s: %s", type(ex).__name__, ex)

    def _keep_up(self, job: Job) -> None:
        from . import bounty
        if bounty.look_after(self, job):                 # ALTA_CAMP_BOUNTY: they live there, or come as a camp
            return
        x, y, _ = self.world.player.position
        alive = self._alive()
        for number in alive:
            if math.dist(self.world.things[number].place[:2], (x, y)) > LEFT:
                self.world.remove_thing(number)
                self.mine.discard(number)
        if alive or not self._inside(job, x, y) or self.world.clock < self._make_at:
            return
        keys = self._keys_for(job)
        if not keys:
            return
        self._make_at = self.world.clock + 4 * LOOK
        made = self._put(keys, min(GROUP, job.count - job.done), (x, y))
        if made:
            log.info("[JOBS] %d %s put in %s for the job, entities %s", len(made), job.target, job.place, made)
            self.mine.update(made)

    def _keys_for(self, job: Job) -> tuple:
        """The spawn keys of what this job hunts; () when the world brings them by itself or the server cannot show them."""
        from . import animals, encounters, people
        if job.target in ("Outlander", "Desperado", "Syndicate", "LegionSangre"):
            if not {"live", "pose"} <= people.words():
                if not self._sorry:
                    self._sorry = True
                    self.say("The server shows no bandits (ALTA_PEOPLE=live,pose is off): /spawn bandit_bow puts one there.")
                return ()
            return encounters.MEN[job.tier]              # READ there: who stands in a camp of this tier
        if animals.way() == "off":
            return ()
        if job.target == "Critter":                      # with ALTA_ZONES the land is full of animals by itself
            life = getattr(self.world, "life", None)
            wild = any(isinstance(m, encounters.Wildlife) for m in getattr(life, "managers", ()))
            return () if wild else ("doe", "rabbit_base")
        return ("wolf_tier1",) if job.target == "Wolf" else ("coyote_tier1", "wolf_tier1")

    def _spots(self, count: int, at: tuple) -> list[tuple]:
        """(x, y, height) for each of them, together on one side of the player: dry, not steep, not in a house. Other sides are tried until
        all have room; else as many as had room on the best side, and nobody where there is no good ground (the next look tries again).
        SEEN in run 135852: two rabbits and a doe stood 4 to 6 m under the sea, for the height map goes on there (terrain.usable)."""
        from . import settlement_ground
        land, best = settlement_ground.ground(), []
        for _ in range(SIDES_TRIED):
            turn, far, spots = self.rng.uniform(0.0, math.tau), self.rng.uniform(*AWAY), []
            mx, my = at[0] + far * math.cos(turn), at[1] + far * math.sin(turn)
            for n in range(count):
                a = math.tau * n / max(1, count) + self.rng.uniform(-0.3, 0.3)
                px, py = mx + APART * math.cos(a), my + APART * math.sin(a)
                if land is None:                         # no height map: what is known of walked ground
                    spots.append((px, py, self.world.approximate_ground_height(px, py)))
                elif land.usable(px, py) and land(px, py) > 0.0:
                    spots.append((px, py, land(px, py)))
            if len(spots) > len(best):
                best = spots
            if len(best) == count:
                break
        return best

    def _put(self, keys: tuple, count: int, at: tuple) -> list[int]:
        from . import people, spawns
        made = []
        for px, py, z in self._spots(count, at):
            key = people.find(self.rng.choice(keys), spawns.RECIPES)
            spawn, = spawns.parse_spawns(key + "+")      # "+": with its scripts, as commands.py and encounters.py make them
            yaw = (math.degrees(math.atan2(at[1] - py, at[0] - px)) + 180.0) % 360.0 - 180.0
            made.append(self.world.add_thing(replace(spawn, location=(px, py, z), yaw=round(yaw, 1))).number)
        return made

    # -- the F key --
    def feed_input(self, buttons, yaw: float = 0.0, in_window: bool = False) -> None:
        """Every input command of the game, as trade.feed_input gets it: F at a job board shows its list."""
        held = frozenset(buttons) & USE
        pressed, self._held = held - self._held, held
        self.yaw = yaw
        self.took = False                                # this input was a press that was answered here (progression.py asks)
        clock = self.world.clock
        if in_window or self.world.player is None or (not pressed and clock - self._near_at < NEAR_CHECK):
            return
        self._near_at = clock
        try:
            number = self.near()
            if number is None:
                return
            if number not in self._told:
                self._told.add(number)
                self.say("Job board: press F, or /job list" if number in self.boards else "The shopkeeper has work for you: /job list")
            board = self.near(True) if pressed else None     # the one F is for, not whichever giver is nearest
            if board in self.boards:
                self.took = True
                from . import job_board                  # ALTA_JOB_BOARDS: the list as a window in place of the chat's
                if not job_board.press(self, board):
                    self.say(self.listing())
        except ValueError as ex:                         # Refused, here or by trade.py: "you are down"
            self.say(str(ex)[:1].upper() + str(ex)[1:])
            from . import red_message                    # ALTA_RED_MESSAGES
            red_message.refused(ex)
        except Exception:  # noqa: BLE001 - a fault here must not stop the player's keys
            log.exception("[JOBS] a key could not be answered")

    # -- saving --
    def state(self) -> dict:
        """Everything that is counted here, as a plain dict for the save file (persistence.py, team B's progress_save.py)."""
        row = lambda job: {**asdict(job), "middle": list(job.middle)}
        return {"version": 1, "tier": self.tier, "finished": self.finished, "resting": self.resting(), "next_id": self._next_id,
                "current": row(self.current) if self.current else None,
                "offers": {giver: [row(job) for job in jobs] for giver, jobs in self.offers.items()}}

    def restore(self, saved: dict | None) -> None:
        """Takes what state() gave. The world's clock begins anew with every start, so the day does too: the lists and the
        job stay, and a rest lasts until the next sunrise. What it cannot read it leaves out."""
        if not isinstance(saved, dict):
            return
        try:
            self.tier = min(4, max(1, int(saved.get("tier") or self.tier)))
            self.finished = int(saved.get("finished") or 0)
            self.day = self._today()
            self.rest_until = self.day + 1 if saved.get("resting") else -1
            self.offers = {str(g): [_job(r) for r in rows] for g, rows in (saved.get("offers") or {}).items()}
            self.current = _job(saved["current"]) if saved.get("current") else None
            ids = [j.id for jobs in self.offers.values() for j in jobs] + ([self.current.id] if self.current else [])
            self._next_id = max([int(saved.get("next_id") or 1), *(i + 1 for i in ids)])
        except (AttributeError, KeyError, TypeError, ValueError) as ex:
            log.warning("[JOBS] the saved jobs could not be read (%s: %s): the boards begin anew", type(ex).__name__, ex)
            self.offers, self.current, self.rest_until = {}, None, -1
            return
        if self.current is not None:
            for jobs in self.offers.values():            # the same job, not a copy of it, hangs on its board
                jobs[:] = [self.current if j.id == self.current.id else j for j in jobs]
            self._plan(self.world.clock + LOOK, self._look)

    def close(self) -> None:
        global _live
        self.closed = True
        events.forget(self.listener)
        if _live is self:
            _live = None


# --- layer B: the game's own board as a thing ----------------------------------------------
def board_spawn(place, yaw: float = 0.0):
    """The recipe DCR_WorldJobGiver with its root script DR_WorldJobGiver showing its mesh; every number READ (data/jobs.json
    "board"). The form is the barrel's (a recipe by its Guid, its root script, no branch bit set) with the mesh given the way
    loot.py gives a chest's. NEVER SEEN in a game: only behind ALTA_JOBS_BOARD."""
    from . import spawns
    from .inventory import AssetRef, StructOf
    b = data()["board"]
    key = next((k for k, r in spawns.RECIPES.items() if r.guid == b["guid"]), None)
    if key is None:
        key, path = "job_board", "/Game/Alta/Gameplay/Systems/Jobs/"
        spawns.RECIPES[key] = spawns.Recipe(key, "prop", f"{path}{b['recipe']}.{b['recipe']}", f"{path}{b['script']}.{b['script']}", b["guid"])
    recipe = spawns.RECIPES[key]
    if spawns.root_script_netid(recipe) != b["script_number"]:
        raise ValueError(f"the root script of {b['recipe']} is not number {b['script_number']} in this game's dictionary")
    ds = spawns.script_data(recipe)
    if ds is None or "guid_index" not in ds:
        raise ValueError(f"no recorded layout or no Guid row for {b['recipe']}")
    ds["instances"][0]["state"]["var_values"] = {
        b["mesh_member"]: StructOf(BOARD_MESH_PARAMS, BOARD_MESH_MEMBERS, {0: AssetRef(b["mesh_number"])}),
        b["scene_member"]: spawns.OwnState(b["draws_state"])}
    return spawns.Spawn(key, tuple(place), yaw=yaw, ds=ds)


def _board_from_env(jobs: Jobs) -> None:
    text = switches.text("ALTA_JOBS_BOARD").strip().lower()
    if text in OFF:
        return
    try:
        from . import spawns
        ahead, right = BOARD_AT if text in ("1", "on", "yes", "true") else (float(v) for v in text.split(","))
        origin = jobs.world.start or (jobs.world.player.position if jobs.world.player else spawns.COAST_SPAWN)
        x, y, z = spawns.in_front(origin, ahead, right, 0.0, 0.0)
        jobs.add_board((x, y, jobs.world.approximate_ground_height(x, y) + BOARD_UP), 180.0)
    except Exception as ex:  # noqa: BLE001 - a board that cannot be made must not keep the player out
        log.warning("[JOBS] there is no job board in the world: %s: %s", type(ex).__name__, ex)


def from_env(world, chat=None) -> Jobs | None:
    """The jobs of this join, or None without ALTA_JOBS. Whatever is wrong with it must not keep the player out."""
    global _live
    if not wanted():
        return None
    try:
        seed = switches.text("ALTA_JOBS_SEED").strip()
        lines = getattr(chat, "lines", None)
        if _live is not None:
            _live.close()
        jobs = Jobs(world, lines.append if lines is not None else None, random.Random(seed or None),
                    switches.number("ALTA_JOBS_TIER", 1, int))
        _live = jobs
        events.listen(jobs.listener, "kill", "tier")
        _board_from_env(jobs)
        log.info("[JOBS] on: %d kinds of job, tier %d, a day of %.0f min%s", len(data()["kinds"]), jobs.tier, jobs.day_seconds / 60,
                 f", seed {seed}" if seed else "")
        return jobs
    except Exception as ex:  # noqa: BLE001 - a missing data file, a number that is none
        log.warning("[JOBS] there are no jobs: %s: %s", type(ex).__name__, ex)
        return None
