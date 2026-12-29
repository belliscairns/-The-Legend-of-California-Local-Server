"""Upgrades of the stations a player put up: tanning rack, furnaces, kiln, stamp mill, saws (ALTA_UPGRADES=1, off without it).

READ in the game's files (emulator_out/swarm4/game-side/reader/out):
  * DR_Component_Upgradeable: a station has a list `Upgrades` and buys them one after the other; the server takes the cost
    out of what the player has, counts UpgradesPurchased up (saved with the station) and triggers CRD_Upgrade with the station
    as the item, once for each upgrade.
  * all_DCR.txt: the lists themselves, 50 upgrades of 8 stations -> data/station_upgrades.json (emulator_out/swarm6/events/
    extract_upgrades.py). "speed" adds to 1 (DR_Component_CraftingManager state 12), "lanes" adds crafting slots, which work
    side by side (state 13).
OURS:
  * the game buys them in a sub-panel of the station's own window. This server never opened a station's window, so here it is
    a chat command: /upgrade tells the next one of the station near you, /upgrade buy buys it. Nothing new goes to the game;
  * the materials come out of the backpack only (the game also takes them out of boxes);
  * what acts: speed and lanes. NOT: less fuel, more yield, more special wood; the player is told so before paying. A recipe
    an upgrade teaches was open here before it (learning.py keeps what no item teaches open), and is told so too;
  * a station that is taken down keeps its level for the next one of its kind that is put up (the game keeps it in the item);
  * with ALTA_STATIONS the fuel's speed and the upgrades' add up, as in the game: 1 + 4 + 0.2 for oak and +20 %.
Saved with the world (progress_save.world_register, part "upgrades"), by "key@x,y" as stations.py does.

Tells "upgrade" (item, level, place) for challenges.py."""
from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

from . import events
from .trade import Refused, missing, name_of
from .. import switches

log = logging.getLogger("ds.upgrades")

SWITCH = "ALTA_UPGRADES"
DATA = Path(__file__).resolve().parents[2] / "data" / "station_upgrades.json"
SAME_TIME = 0.05                                         # OURS: seconds between pieces that are ready together
IDLE = {"ModFuelConsumption": "less fuel", "Crafting_NamedWoodChanceMult": "more special wood",
        "Crafting_AddProcessingYieldScalar": "more yield"}       # READ stats that nothing here acts on
_data: dict | None = None


def enabled() -> bool:
    return switches.on(SWITCH, other=True)


def data() -> dict:
    """{station: [{"title", "stats", "recipes", "costs"}]}"""
    global _data
    if _data is None:
        _data = {k: row["upgrades"] for k, row in json.loads(DATA.read_text(encoding="utf-8"))["stations"].items()}
    return _data


class Upgrades:
    def __init__(self, trade) -> None:
        self.trade, self.world, self.placing = trade, trade.world, trade.placing
        self.levels: dict[int, int] = {}                 # the thing in the world -> upgrades bought
        self.kept: dict[str, int] = {}                   # "key@x,y" -> the same, out of the save, until it is asked for
        self.spare: dict[str, list] = {}                 # station -> levels of those that were taken down
        self._use, self._take, self._put_up = self.placing.use, self.placing.take, self.placing.put_up
        self.placing.use, self.placing.take, self.placing.put_up = self.use, self.take, self.put_up

    # -- the level of a station --
    def _where(self, number: int) -> str:
        x, y = self.world.things[number].place[:2]
        return f"{self.placing.up[number]}@{round(x)},{round(y)}"

    def level(self, number: int) -> int:
        key = self.placing.up.get(number)
        if key not in data() or number not in self.world.things:
            return 0
        if number not in self.levels:
            self.levels[number] = min(self.kept.pop(self._where(number), 0), len(data()[key]))
        return self.levels[number]

    def bought(self, number: int) -> list:
        return data().get(self.placing.up.get(number), [])[:self.level(number)]

    def total(self, number: int | None, stat: str) -> float:
        return sum(u["stats"].get(stat, 0.0) for u in self.bought(number)) if number is not None else 0.0

    # -- the hooks of placing.py --
    def put_up(self, key: str, *args, **kw) -> str:
        before = set(self.placing.up)
        said = self._put_up(key, *args, **kw)
        for number in [n for n, k in self.placing.up.items() if n not in before and k == key and k in data()]:
            left = self.spare.get(key) or [0]
            self.levels[number] = left.pop(left.index(max(left)))
            if not self.spare.get(key):
                self.spare.pop(key, None)
            if self.levels[number]:
                said += f" It still has its {self.levels[number]} upgrade{'s' if self.levels[number] > 1 else ''}."
        return said

    def take(self, number: int) -> str:
        key, level = self.placing.up.get(number), self.level(number)
        said = self._take(number)                        # raises Refused: then nothing changed
        self.levels.pop(number, None)
        if level:
            self.spare.setdefault(key, []).append(level)
        return said

    def use(self, number: int) -> str:
        said = self._use(number)
        rows = data().get(self.placing.up.get(number))
        if not rows:
            return said
        level = self.level(number)
        return said + (f"\nUpgrades: {level} of {len(rows)}." + (" /upgrade tells what the next one takes." if level < len(rows) else ""))

    # -- what the crafting asks --
    def station_for(self, job) -> int | None:
        """The station this job began at; it stays that one when the player walks off."""
        number = getattr(job, "station", None)
        if number is None:
            from .crafting import recipes
            by, here = recipes()[job.recipe]["by"], self.trade.crafting.stations()
            if "hand" not in by:
                number = next((here[word] for word in by if word in here), None)
            job.station = number if number is not None else 0
        return number if number in self.placing.up and number in self.world.things else None

    def piece(self, job) -> float:
        """Seconds until the next piece of the job is ready. As many as there are lanes are ready together."""
        together = getattr(job, "together", 0)
        if together > 0:
            job.together = together - 1
            return SAME_TIME
        number = self.station_for(job)
        job.together = min(1 + int(self.total(number, "lanes")), max(1, int(job.left))) - 1
        return job.seconds / (1.0 + self.total(number, "speed"))

    def left(self, job) -> float:
        number = self.station_for(job)
        return math.ceil(job.left / (1 + int(self.total(number, "lanes")))) * job.seconds / (1.0 + self.total(number, "speed"))

    # -- the player --
    def here(self) -> int:
        """The station in front of the player, else the nearest one in reach that can be upgraded."""
        from .crafting import REACH
        number = self.placing.near()
        if self.placing.up.get(number) in data():
            return number
        at = self.world.player.position[:2]
        near = [(math.dist(at, self.world.things[n].place[:2]), n) for n, key in self.placing.up.items()
                if key in data() and n in self.world.things]
        far, number = min(near, default=(math.inf, 0))
        if far > REACH:
            raise Refused("no station that can be upgraded is near you; these can: " + ", ".join(sorted({name_of(k) for k in data()})))
        return number

    @staticmethod
    def note(row: dict) -> str:
        """What the player should know before paying: what of it does nothing on this server."""
        from . import station_work                       # ALTA_STATION_WORK: there these act
        idle = [IDLE.get(s, s) for s in row["stats"] if s not in ("speed", "lanes") and not station_work.acts(s)]
        if idle:
            return f" On this server it does not give {', '.join(idle)} yet; it counts for the challenges."
        return " On this server the recipe is open without it; it counts for the challenges." if row["recipes"] and not station_work.teaches() else ""

    def text(self, number: int) -> str:
        key, level = self.placing.up[number], self.level(number)
        rows = data()[key]
        if level >= len(rows):
            return f"{name_of(key)}: all {len(rows)} upgrades are bought."
        row = rows[level]
        from . import materials                          # ALTA_STATION_WORK=boxes; the backpack alone without it
        lack = materials.plan(self.trade, row["costs"])[1]
        return (f"{name_of(key)}, upgrade {level + 1} of {len(rows)}: {row['title']}. It takes "
                f"{missing([([k], n) for k, n in row['costs']])}." + self.note(row)
                + (f" You lack {missing(lack)}." if lack else " /upgrade buy buys it."))

    def buy(self, number: int) -> str:
        """The next upgrade of this station, paid out of the backpack. Raises Refused; then nothing was taken."""
        key, level = self.placing.up[number], self.level(number)
        from . import materials
        rows = data()[key]
        if level >= len(rows):
            raise Refused(f"all {len(rows)} upgrades of {name_of(key)} are bought")
        row = rows[level]
        self.trade.awake()
        take, lack = materials.plan(self.trade, row["costs"])
        if lack:
            raise Refused(f"for {row['title']} you still need {missing(lack)}")
        materials.take_out(self.trade, take)
        self.levels[number] = level + 1
        self.trade.changed()
        log.info("[UPGRADE] %s (entity %d) has %d of %d: %s", key, number, level + 1, len(rows), row["title"])
        events.tell("upgrade", item=key, level=level + 1, place=tuple(self.world.things[number].place))
        return f"{name_of(key)} is upgraded: {row['title']}, {level + 1} of {len(rows)}."

    def command(self, rest: str) -> str:
        word = rest.strip().lower()
        if word not in ("", "buy"):
            raise Refused("/upgrade tells the next upgrade of the station near you, /upgrade buy buys it")
        number = self.here()
        return self.buy(number) if word else self.text(number)

    # -- saving --
    def dump(self) -> dict:
        levels = dict(self.kept)                         # a station that could not be put back yet keeps its level
        for number in self.placing.up:
            if self.level(number):
                levels[self._where(number)] = self.level(number)
        return {"levels": levels, "spare": {k: list(v) for k, v in self.spare.items() if v}}

    def load(self, saved) -> None:
        if not isinstance(saved, dict) or not isinstance(saved.get("levels") or {}, dict) or not isinstance(saved.get("spare") or {}, dict):
            raise ValueError("no upgrades")
        kept = {str(k): max(0, int(v)) for k, v in (saved.get("levels") or {}).items()}
        spare = {str(k): [max(0, int(n)) for n in v] for k, v in (saved.get("spare") or {}).items()}
        self.kept, self.spare = kept, spare
        self.levels.clear()


# --- what the other modules call -----------------------------------------------------------------------------------------
def of(trade) -> Upgrades | None:
    return getattr(trade, "upgrades", None)


def piece(trade, job) -> float:
    """crafting.Crafting._next and stations.Stations.piece: the seconds of the next piece. Never raises."""
    made = of(trade)
    from . import build_more                             # ALTA_BUILD_MORE=workshop; the same seconds without it
    if made is None:
        return build_more.speed(trade, job, job.seconds)
    try:
        return build_more.speed(trade, job, made.piece(job))
    except Exception:  # noqa: BLE001 - a fault in the upgrades must not stop the crafting
        log.exception("[UPGRADE] the speed could not be reckoned")
        return job.seconds


def left(trade, job) -> float:
    """How long the whole job takes, for what the player reads."""
    from . import build_more
    made = of(trade)
    try:
        return build_more.speed(trade, job, job.left * job.seconds if made is None else round(made.left(job), 1))
    except Exception:  # noqa: BLE001
        log.exception("[UPGRADE] the time could not be reckoned")
        return job.left * job.seconds


def attach(trade) -> Upgrades | None:
    """None, and nothing touched, without the switch. Asked twice (a kept world): the same one."""
    if trade is None or not enabled():
        return None
    if of(trade) is None:
        data()                                           # a file that cannot be read stops it here, before anything is hooked
        trade.upgrades = Upgrades(trade)
    return of(trade)


def joined(server) -> Upgrades | None:
    """For ds/server.py, by name, after "stations"."""
    made = attach(getattr(server, "trade", None))
    if made is None:
        return None
    from . import progress_save
    world = progress_save.world_register(server)
    if world is not None:
        progress_save.keep(world, "upgrades", made.dump, made.load)
    log.info("[UPGRADE] %d stations can be upgraded%s", len(data()), "" if world is not None else "; not saved (no saved game)")
    return made
