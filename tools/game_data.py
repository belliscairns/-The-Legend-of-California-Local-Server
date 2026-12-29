"""Which data file of the server is made by which tool. data/ is game data; since 27 December 2026 it is in Git, in the private repository.

    python tools/game_data.py            what is there, what is missing, and what makes it
    python tools/game_data.py --page     writes the same table, without what is here or not, to project-status/02-run-and-tools/GAME_DATA_FILES.md

It reads no file's contents, makes nothing and copies nothing. The makers lie in tools/ (in Git) or in emulator_out/ (of one PC, not in Git)."""
from __future__ import annotations

import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[1]
ROOT = SERVER.parent
PAGE = ROOT / "project-status" / "02-run-and-tools" / "GAME_DATA_FILES.md"

FILES, GAME, SERVER_SELF, HAND = "game's files", "running game", "the server", "no tool kept"
E = "emulator_out/"
# file (in data/, or its whole path) -> (made from, the tool or tools that write it, what else has to be said)
TABLE = {
    "water_map.bin": (FILES, ["tools/make_water.py"], "Where lakes, rivers and the sea stand, and how high. No part of the server reads it yet"),
    "lake_levels.json": (FILES, ["tools/make_water.py"], "The height of each lake. No part of the server reads it yet"),
    **{f"plants_{n:02d}.bin": (FILES, ["tools/make_plants.py"], "Every baked tree, rock and plant. No part of the server reads it yet") for n in range(16)},
    "plants_known.json": (GAME, ["tools/make_plants.py"], "Which of those a stored reading of the game knows"),
    "Alta.adic": (FILES, [E + "recovered/tools/extract_adic.py"], "First of all: nearly every other tool and the server ask it"),
    "script_state.json": (GAME, [E + "ghidra/overnight/script_peek.py"], "Which of the peek's runs were put together is not written down. First of all, too"),
    "animal_falls.json": (FILES, [E + "swarm5/animals/make_falls.py"], ""),
    "animal_moves.json": (FILES, [E + "swarm4/four-steps/make_moves.py"], "After creatures.json and people.json"),
    "animal_strikes.json": (FILES, [E + "swarm4/four-steps/make_strikes.py"], ""),
    "area_map.bin": (FILES, [E + "swarm4/zones/make_areas.py"], ""),
    "areas.json": (FILES, [E + "swarm4/zones/make_areas.py"], ""),
    "bandit_moves.json": (FILES, [E + "swarm5/bandits/make_bandit_moves.py"], ""),
    "bandits.json": (FILES, [E + "swarm2/npcs/tools/make_shooting.py"], ""),
    "bird_moves.json": (FILES, [E + "swarm6/smallgame/make_bird_moves.py"], ""),
    "build_meshes.json": (FILES, [E + "swarm9/worker2/make_build_meshes.py"], "After building.json"),
    "building.json": (FILES, [E + "swarm4/on-screen/items/make_building.py"], ""),
    "camp_chests.json": (FILES, [E + "swarm10/w4/tools/make_camp_chests.py"], ""),
    "challenges.json": (FILES, [E + "swarm4/progression/extract_challenges.py"], ""),
    "clothing_icons.json": (HAND, [], "Read out of the garments' mesh objects on 24 December"),
    "clothing_look.json": (FILES, ["tools/make_clothing_look.py"], "After equipment.json. Its numbers stay for good: copy it rather than make it anew"),
    "company_tiers.json": (FILES, [E + "swarm4/progression-b/3/make_progression_data.py"], ""),
    "creatures.json": (FILES, [E + "swarm2/animals/tools/make_creatures.py"], ""),
    "decode_names.json": (FILES, [E + "swarm2/decode-log/tools/make_names.py"], "After script_state.json"),
    "emotes.json": (HAND, [], "From the game's 28 files STUI_Emote_*"),
    "equipment.json": (FILES, [E + "swarm4/gameplay-c/10/extract_equipment.py"], ""),
    "fishing.json": (FILES, [E + "swarm4/on-screen/items/make_fishing.py"], ""),
    "foliage_places.json": (GAME, [E + "swarm4/on-screen/real-trees/foliage_peek.py", "tools/read_land.py"], "Grows with where one was: read_land.py adds to it while one plays"),
    "food.json": (FILES, [E + "swarm4/gameplay-c/8/make_food.py"], "After item_catalog.json and trade.json"),
    "gathering.json": (FILES, ["ds/world/gathering.py"], "python -m ds.world.gathering --make"),
    **{f"ground_1m_{row:02d}.bin": (FILES, ["tools/make_ground.py"], f"The ground, one height for every metre: row {row} of the map's 16 rows of tiles. The tool makes all 16 at once")
       for row in range(16)},
    "habitat_map.bin": (FILES, [E + "swarm4/zones/make_areas.py"], "The tool copies it from swarm4/living-world-design/08"),
    "harvest.json": (FILES, [E + "swarm4/gameplay-c/9/make_harvest.py"], ""),
    "horse_looks.json": (FILES, [E + "swarm5/mule/make_looks.py"], ""),
    "horses.json": (HAND, [], "Partly copied from the game's scripts, partly our own numbers"),
    "item_catalog.json": (FILES, [E + "swarm2/item-list/make_item_catalog.py"], "After recipe_guids.json and recipe_interfaces.json"),
    "jobs.json": (HAND, [], "From the reader's print and six curve files, 23 December"),
    "letters.json": (FILES, ["tools/make_letters.py"], "After challenges.json; wants the game's text table as a .csv"),
    "look_type.json": (GAME, [E + "ghidra/overnight/look_type_record.py"], ""),
    "loot_tables.json": (FILES, [E + "swarm2/loot/tools/make_loot_data.py"], ""),
    "map_regions.bin": (GAME, [E + "swarm5/map/make_regions.py"], "After zone_peek.py beside it, which reads the running game"),
    "other_player.json": (FILES, [E + "swarm9/worker15/seen/make_other_player.py"], ""),
    "outpost_ground.json": (FILES, [E + "swarm9/worker6/make_outpost_ground.py"], ""),
    "outposts.json": (FILES, [E + "swarm4/progression/make_outposts.py"], "After poi_places.json"),
    "pelt_bonuses.json": (HAND, [], "From the reader's all_DCR.txt, by a script that was not kept"),
    "people.json": (FILES, [E + "swarm2/npcs/tools/make_people.py"], ""),
    "people_walk.json": (FILES, [E + "swarm4/four-steps/make_moves.py"], ""),
    "place_ground.json": (FILES, [E + "swarm16/make_place_ground.py"], "The walls of all kinds of settlement. After settlement_ground.json, with the same lhcd.pickle and fit.json. May be missing"),
    "place_names.json": (FILES, [E + "swarm5/discover/names.py"], ""),
    "plant_grids.json": (GAME, [E + "swarm12/seedling_hide/read_grids.py", "tools/read_land.py"], "Grows with where one was: read_land.py adds to it while one plays"),
    "player_starts.json": (GAME, ["tools/export_player_starts.py"], "From tables.json of emulator_out/ghidra/overnight/spawn_tables2.py"),
    "poi_placements.json": (HAND, [], "Lies in emulator_out/swarm2/npcs/data; the server looks there too. Copy it into data/ on a PC without that folder"),
    "poi_places.json": (GAME, [E + "swarm2/npcs/tools/poi_peek.py"], "For one world number (622)"),
    "progression_rewards.json": (FILES, [E + "swarm4/progression-b/3/make_progression_data.py"], ""),
    "prompt_names.json": (FILES, [E + "swarm5/prompts/names.py"], ""),
    "prompt_sockets.json": (FILES, [E + "swarm5/prompts/sockets.py"], ""),
    "recipe_guids.json": (GAME, [], "Its tool, guid_table_peek.py, is named in ds/world/spawns.py but was not found on 25 December: copy the file"),
    "recipe_interfaces.json": (GAME, [E + "ghidra/overnight/recipe_interfaces_peek.py"], ""),
    "salvage.json": (FILES, [E + "swarm9/worker14/make_salvage.py"], ""),
    "script_values.json": (FILES, [E + "swarm2/start-values/make_script_values.py"], "After script_state.json"),
    "settlement_chests.json": (FILES, [E + "swarm6/chests/tools/make_chests.py"], ""),
    "settlement_doors.json": (FILES, [E + "swarm12/w16/make_doors.py"], ""),
    "settlement_walls.bin": (FILES, ["tools/make_settlement_walls.py"], "The real walls of all kinds of settlement (ds/world/true_walls.py). May be missing: then they are guessed"),
    "settlement_ground.json": (FILES, [E + "swarm5/bandits/make_settlement_ground.py"], "After settlements.json"),
    "settlements.json": (HAND, [], "From emulator_out/swarm2/npcs/data/poi_placements.json"),
    "solid.json": (FILES, [E + "swarm4/solid/make_solid.py"], ""),
    "sounds.json": (FILES, ["tools/make_sounds.py"], "From the reader's all_DCR.txt and two lists"),
    "station_upgrades.json": (FILES, [E + "swarm6/events/extract_upgrades.py"], ""),
    "terrain_heights.json": (SERVER_SELF, ["ds/world/body_report.py"], "Written while one walks. May be missing at first"),
    "terrain_map.bin": (FILES, [E + "recovered/tools/extract_heights.py"], "After player_starts.json"),
    "trade.json": (FILES, [E + "swarm4/trade/make_trade.py"], ""),
    "tutorial.json": (HAND, [], "Taken out on 23 December; the part \"server\" is our own reading"),
    "weather.json": (FILES, [E + "swarm9/worker9/make_weather.py"], ""),
    "ds/world/window_actions.json": (FILES, [E + "swarm2/moving-items/tools/make_window_actions.py"], "Not in data/, but not in Git either"),
}

MAY_MISS = ("terrain_heights.json", "poi_placements.json")       # the server does without them, or looks elsewhere too
SAVES = ("saved_game", "progression")                    # the player's own saves lie in the same folder: not game data


def path_of(name: str) -> Path:
    return SERVER / name if "/" in name else SERVER / "data" / name


def tool_there(tool: str) -> bool:
    return ((ROOT if tool.startswith(E) else SERVER) / tool).is_file()


def unlisted() -> list:
    """Files in data/ of which this table knows nothing."""
    folder = SERVER / "data"
    return sorted(p.name for p in folder.iterdir() if p.is_file() and p.name not in TABLE and not p.name.startswith(SAVES)) if folder.is_dir() else []


def table() -> list:
    return [f"| `{name}` | {source} | {', '.join(f'`{t}`' for t in tools) or '-'} | {more or '-'} |" for name, (source, tools, more) in TABLE.items()]


def page() -> str:
    count = {kind: sum(1 for row in TABLE.values() if row[0] == kind) for kind in (FILES, GAME, HAND, SERVER_SELF)}
    return "\n".join([
        "# The game data files, for another PC", "",
        "Written by `python tools/game_data.py --page` (in `alta-local-server`). This page names files and tools only, never what is in them.", "",
        "`alta-local-server/data/` and `ds/world/window_actions.json` are the game's data. Since 27 December 2026 they are in Git, on the",
        "owner's word and with the repository private: a download has them ([SECOND_PC_SETUP_PLAN.md](SECOND_PC_SETUP_PLAN.md)).",
        "`python tools/game_data.py` says what is missing.", "",
        "**To make them anew**, for another version of the game: the tools below. Most of them lie in `emulator_out/`, and they",
        "want what earlier tools wrote there (above all the reader's print, `emulator_out/swarm4/game-side/reader/out`). None of this was tried",
        "on a second PC. Begin with `Alta.adic` and `script_state.json`; \"After\" names what a file needs before it.", "",
        f"- **{FILES}** ({count[FILES]}): made offline from the installed game.",
        f"- **{GAME}** ({count[GAME]}): read by hand from a game that runs, read only. The server itself never does that.",
        f"- **{HAND}** ({count[HAND]}): there is no tool to run again. Copy the file.",
        f"- **{SERVER_SELF}** ({count[SERVER_SELF]}): comes by itself.", "",
        "| File | Made from | Tool | To know |", "|---|---|---|---|", *table(), ""])


def main(argv: list) -> int:
    if "--page" in argv:
        PAGE.write_text(page(), encoding="utf-8", newline="\n")
        print(f"written: {PAGE.relative_to(ROOT)}")
        return 0
    missing = [name for name in TABLE if not path_of(name).is_file()]
    print(f"{len(TABLE) - len(missing)} of {len(TABLE)} game data files are here.")
    for name in missing:
        source, tools, more = TABLE[name]
        print(f"  {'not here, may be' if name in MAY_MISS else 'MISSING'} {name}: from {source}; " + ("; ".join(f"{t}{'' if tool_there(t) else ' (that tool is not here either)'}" for t in tools)
                                                         or "no tool, copy it") + (f". {more}" if more else ""))
    for name in unlisted():
        print(f"  not in the table: {name}")
    return 1 if set(missing) - set(MAY_MISS) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
