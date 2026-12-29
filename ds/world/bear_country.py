"""The bear of the area's own danger (ALTA_BEAR_TIERS=1, off without it).

READ 25 December 2026, the game's own table of where bears are born (emulator_out/swarm4/game-side/reader/out/all_STUI.txt,
STUI_CritterSpawnTable_Predators_Bear): no bear where the danger is below 2; DCR_AIAgent_Bear_Tier2 where it is exactly 2,
_Tier3 where it is 3, _Tier4 where it is 4, _Tier5 where it is 5, one at a time (MinCount and MaxCount 1). By day only
(STUI_CritterSpawnTable_AllPredators, in habitat.KINDS). A white bear (DCR_AIAgent_Bear_Albino_RareSpawn) with "PercentChance
0.6" from danger 3 on. Nobody who is new has a bear near him (ExcludeStatValues: STUI_AltaStat_IsNewbie).

BEFORE: wildlife.py put one bear_tier2 (900 health, 54 a strike) wherever the danger is 2 or more, in the most dangerous land
too. With this each area has the bear of its own danger: bear_tier3 (1350, 72) and bear_tier4 (2025, 133). Dead, each gives
the game's LootTable_Skinning_Bear by its own tier (gathering.py), so a stronger bear gives more.

OURS or not made: one bear of each danger may live near the player, so on a border between two dangers there can be two;
the server's map of areas has dangers 1 to 4, so bear_tier5 is never born; the white bear is not born (what "0.6" is of,
of every birth or of a hundred, is not read); "new" players are not told apart.
Nothing is sent that was not sent before: bear_tier3 and bear_tier4 are in spawns.RECIPES like bear_tier2, with the same
script and members (animals.scripts). READ in logs/respond-20261222-215032/events.txt: bear_tier3 and bear_tier4 were put
before the game in that run ("with script data") with every other kind that can come by itself, and the game stayed open
(TO_TEST_IN_GAME.md). That they are born by themselves in their own areas is tested offline only."""
from __future__ import annotations

import re

from .. import switches

TIERS = (2, 3, 4)                    # READ: the table's rows for dangers the server's area map has
FIRST = "bear_tier2"                 # the one wildlife.HUNTERS names


def enabled() -> bool:
    return switches.on("ALTA_BEAR_TIERS")


def tier_of(name: str) -> int | None:
    found = re.fullmatch(r"bear_tier(\d)", name.strip())
    return int(found[1]) if found else None


def hunters(text: str) -> str:
    """wildlife.HUNTERS, with a bear of every danger in the place of the one bear. The same text without the switch."""
    if not enabled():
        return text
    out = []
    for item in text.split(";"):
        name, _, count = item.partition("*")
        out += [f"bear_tier{t}*{count.strip() or 1}" for t in TIERS] if name.strip() == FIRST else [item]
    return ";".join(out)


def at_home(name: str, home, start):
    """`home(x, y)` of wildlife.home_of for this kind; for a bear only where the area's danger is its own.
    The same `home` without the switch, for every other kind, and when there is no map of the areas."""
    tier = tier_of(name)
    if not enabled() or home is None or tier is None:
        return home
    from . import zones
    areas = zones.Zones.load(start)
    if areas is None:
        return home
    return lambda x, y: home(x, y) and areas.facts(x, y).get("tier") == tier
