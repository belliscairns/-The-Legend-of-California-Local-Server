"""Every item, equipment slot and placeable thing of the game by a short name, from data/item_catalog.json.

inventory.ITEMS and spawns.RECIPES hold a few entries written by hand; this module adds the rest, so that
ALTA_BAG="rifle_lever_action*1,ammo_rifle_tier2*50" and ALTA_SPAWNS="furniture_bed_wood_frame+@500,0" work without one.
The entries written by hand stay as they are and win. The file is game data (never in Git), made by
emulator_out/swarm2/item-list/make_item_catalog.py; without it the server knows only the entries written by hand.
ALTA_ITEM_CATALOG is another file, or 0 for none.

That a name is known does not mean the game can be given the thing: that needs the layout of its root script
(data/script_state.json). What has none is left out with a warning, as before; ready() tells beforehand."""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
from pathlib import Path

from .producer import ds_asset_id
from .. import switches

log = logging.getLogger("ds.item_catalog")

CATALOG_FILE = Path(__file__).resolve().parents[2] / "data" / "item_catalog.json"
# The five kinds of spawns.Recipe; every other kind of the file that is not an item is a prop there.
WORLD_KINDS = {"building": "building", "building part": "building", "animal": "animal", "npc": "npc"}
PROP_ROOT = "/Game/Alta/Gameplay/Items/Props/DR_Prop.DR_Prop"
ALIKE, SURE, CLEARLY = 0.7, 0.85, 0.08                   # OURS: spelled so alike is offered, taken, and so much better than the next one
CARRIED = {"animal", "bag", "clothing", "ammo", "fish", "food", "fuel", "glider", "healing", "horse gear", "light", "material", "money",
           "ore", "log", "plant", "tool", "weapon", "weapon mod"}     # OURS: kinds a word can mean when a recipe has it too (meant)
PROP_HAS_MESH, PROP_COLLIDES = 1 << 3, 1 << 5            # branch bits of script 1078, the ones the barrel stands with
_rows: dict | None = None
_names: dict = {}


def rows() -> dict:
    """{key: what the file says about it}; empty when there is no file."""
    global _rows
    if _rows is None:
        where = switches.text("ALTA_ITEM_CATALOG").strip()
        _rows = {}
        if where.lower() in ("0", "off", "no", "false"):
            return _rows
        try:
            _rows = json.loads(Path(where or CATALOG_FILE).read_text(encoding="utf-8"))["rows"]
        except (OSError, ValueError, KeyError) as ex:
            log.warning("no list of all items (%s): only the few items written by hand are known. Make it with "
                        "emulator_out/swarm2/item-list/make_item_catalog.py", type(ex).__name__)
    return _rows


def add_items(items: dict) -> None:
    """The items and equipment slots that are not yet in inventory.ITEMS, in the same form. A camp building is no item
    here: it stands in the world (add_recipes)."""
    have = {i["guid_bytes"] for i in items.values()}
    for key, r in rows().items():
        guid = bytes.fromhex(r["guid"])
        if not r.get("item") or r["kind"] == "building" or key in items or guid in have:
            continue
        a, b, c, d = (int.from_bytes(guid[n:n + 4], "little") for n in (0, 4, 8, 12))
        more = {"max_stack": r.get("stack"), "slot_count": r.get("bag_slots"), "equip_type": (r.get("equip") or [None])[0]}
        items[key] = dict(asset=r["asset"], asset_id=int(r["id"], 16), guid=(a, b, c, d), guid_bytes=guid,
                          base_recipe=r["base"], base_recipe_id=ds_asset_id(r["base"]),
                          root_script=r["base"] + ":RootScript_Compiled", **{k: v for k, v in more.items() if v is not None})


def add_recipes(recipes: dict, make) -> None:
    """Everything that can stand in the world and is not yet in spawns.RECIPES; `make` is spawns.Recipe."""
    have = {r.guid for r in recipes.values()}
    for key, r in rows().items():
        if r["kind"] == "slot" or key in recipes or r["guid"] in have:
            continue
        kind = WORLD_KINDS.get(r["kind"], "item" if r.get("item") else "prop")
        branch, needs = 0, "" if r.get("script") is not None else "its root script has no number: it cannot be sent"
        if r["base"] == PROP_ROOT:
            # The same script as the barrel's, so the same two conditions (INFERRED for the other props).
            if r.get("mesh"):
                branch = PROP_HAS_MESH | (PROP_COLLIDES if r.get("collides") else 0)
            elif r.get("prefab"):
                # READ in DR_Prop: condition 18 "IsPlaced && PrefabManifest" is bit 29, condition 21 "Collides" bit 31; bit 30
                # is BecomePrefab's own. Never tried in a game, so nothing of it is sent.
                needs = "its picture is a prefab: branch bits 29 to 31 of the prop script, never tried"
            else:
                needs = "its recipe names no mesh and no prefab: there is nothing to see"
        recipes[key] = make(key, kind, r["asset"], r["base"], r["guid"],
                            tuple(rows()[p]["asset"] if p in rows() else p for p in r.get("parents", ())), needs, branch)


# --- finding a thing by what the player calls it -----------------------------------
def _simple(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _all_names() -> dict:
    """{simplified name: key}: the keys, the asset names, and the names shown in the game that only one thing has."""
    if not _names and rows():
        shown: dict = {}
        for key, r in rows().items():
            name = _simple(r.get("name", ""))
            if name and not {"base", "test", "debug", "unused"} & set(r.get("flags", ())):
                shown.setdefault(name, []).append(key)
        _names.update({name: keys[0] for name, keys in shown.items() if len(keys) == 1})
        for key, r in rows().items():
            asset = r["asset"].rsplit(".", 1)[-1]
            _names.update({_simple(asset): key, _simple(re.sub(r"^DCR_", "", asset)): key})
        _names.update({_simple(key): key for key in rows()})
    return _names


def find(text: str, table: dict) -> str | None:
    """The key in `table` (inventory.ITEMS or spawns.RECIPES) of "wooden_bow", "Short Bow", "DCR_Weapon_WoodenBow"."""
    text = text.strip()
    if text in table:
        return text
    key = _all_names().get(_simple(text))
    if key is None or key in table:
        return key
    guid = rows()[key]["guid"]                           # an entry written by hand may have it under another name
    return next((k for k, v in table.items() if (v["guid_bytes"].hex() if isinstance(v, dict) else v.guid) == guid), None)


def guess(text: str, table: dict) -> str | None:
    """The best thing for a word that is no name by itself: "shotgun" is a shotgun and not its ammunition. Every word has to be
    in the key or in the name shown in the game; weapons and tools come first, then the shortest key."""
    words = [w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 2]
    hits = []
    named = [key for key in table if words and _simple(rows().get(key, {}).get("name", "")) == _simple(text)
             and not {"test", "debug", "unused"} & set(rows()[key].get("flags", ()))]
    if len(named) == 1 and ready(named[0], table):       # "Wood" is timber_base, a thing marked "base", and not a spear
        return named[0]
    for key in table if words else ():
        r = rows().get(key, {})
        said = set(re.split(r"[^a-z0-9]+", f"{key} {r.get('name', '')}".lower()))
        if set(words) <= said and not {"base", "test", "debug", "unused", "slot"} & (said | set(r.get("flags", ()))):
            hits.append((r.get("kind") not in ("weapon", "tool"), len(key), key))
    return next((key for *_, key in sorted(hits) if ready(key, table)), None)


def _one_of(text: str) -> list[str]:
    """The same words with the last one, then every one, as one of its kind ("feathers", "leather straps"), and as many ("arrow")."""
    def one(word: str) -> list[str]:
        for end, instead in (("ies", ("y",)), ("ves", ("fe", "f")), ("oes", ("o",)), ("es", ("", "e")), ("s", ("",))):
            if len(word) > len(end) + 1 and word.endswith(end) and not word.endswith("ss"):
                return [word[:-len(end)] + more for more in instead]
        return [word]
    words = [w for w in re.split(r"[^a-z0-9]+", text.lower()) if w]
    if not words:
        return []
    ways = [" ".join([*words[:-1], last]) for last in one(words[-1])] + [" ".join(one(w)[0] for w in words), " ".join(words) + "s"]
    return [way for way in dict.fromkeys(ways) if way != " ".join(words)]


def _giveable(key: str, table: dict) -> bool:
    """A thing a player can mean: no slot, nothing the makers marked, and the game can be sent it."""
    r = rows().get(key, {})
    return not key.startswith("slot_") and not {"base", "test", "debug", "unused", "slot"} & {*key.split("_"), *r.get("flags", ())} \
        and ready(key, table)


def _for_slot(slot: str, table: dict) -> str | None:
    """"Fishing Rod", "Saddle" and "Pants" are only the names of places on the body. READ: every thing says which places it goes into. OURS: of
    those the plainest, the lowest of a line "_t1", "_t2" before the ones with a name of their own."""
    def plain(key: str) -> tuple:
        r = rows()[key]
        return re.search(r"_t(ier)?\d$", key) is None, int(r.get("tier") or 9), r.get("price") or 0, len(key), key
    return min((k for k in table if slot in rows().get(k, {}).get("slots", ()) and _giveable(k, table)), key=plain, default=None)


def _written_apart(text: str, table: dict) -> str | None:
    """"pick axe", "leveraction": the same words of a name, written together or apart. Whole words: "rocks" is no Rockfish."""
    want, hits = _simple(text), []
    for key in table if len(want) > 3 else ():
        r = rows().get(key, {})
        for said in (key, r.get("name", "")):
            words = [w for w in re.split(r"[^a-z0-9]+", said.lower().replace("'", "")) if w]
            if any("".join(words[n:m]) == want for n in range(len(words)) for m in range(n + 1, len(words) + 1)):
                hits.append((r.get("kind") not in ("weapon", "tool"), len(key), key))
                break
    return next((key for *_, key in sorted(hits) if _giveable(key, table)), None)


def _alike(text: str, table: dict) -> list[tuple[float, str]]:
    """[(how alike, key)] of the things whose key or shown name is spelled nearly so, the best first."""
    want, best = _simple(text), {}
    for key in table if len(want) > 3 else ():
        for said in {_simple(key), _simple(rows().get(key, {}).get("name", ""))} - {""}:
            pair = difflib.SequenceMatcher(None, said, want)
            if pair.real_quick_ratio() >= ALIKE and pair.quick_ratio() >= ALIKE and (n := pair.ratio()) >= max(ALIKE, best.get(key, 0.0)):
                best[key] = n
    return sorted(((n, key) for key, n in best.items() if _giveable(key, table)), key=lambda row: (-row[0], len(row[1]), row[1]))


def meant(text: str, table: dict) -> str | None:
    """The thing a player means who types a name by hand (/give). First what find() and guess() know; then one instead of many and many
    instead of one; then words written together or apart; last a slip of the keys, when only one thing is spelled so. SEEN in the
    owner's run 232043 (his note 51): seven letters that were nearly "feather" gave nothing, and "feathers" would not have either."""
    key = find(text, table)
    if key is not None and not (key.startswith("slot_") and _simple(text) != _simple(key)):
        return key                                       # "pants" is no slot of the body, "slot_pants" is
    things = {k: v for k, v in table.items() if not k.startswith("slot_")}
    ways, recipe = [text, *_one_of(text)], re.search("recipe|scroll", text, re.I) is not None
    for way in ways:
        found = find(way, table)
        if found is not None and found.startswith("slot_"):
            found = _for_slot(found, table)
        found = found or guess(way, things)
        if not recipe and rows().get(found, {}).get("kind") == "recipe scroll":      # "bag" and "stables" are no recipe for one: what a player
            things = {k: v for k, v in things.items() if rows().get(k, {}).get("kind") in CARRIED}    # carries by that name, or nothing
            found = guess(way, things)
        if found is not None:
            return found
        if way is text and any(_simple(r.get("name", "")) == _simple(text) != "" for r in rows().values()):
            return key                                   # a "Horseshoe Rack" is a thing of the world that nobody can carry, and no horseshoe
    if not recipe:
        things = {k: v for k, v in things.items() if rows().get(k, {}).get("kind") != "recipe scroll"}
    found = next((k for way in ways if (k := _written_apart(way, things))), None)
    if found is not None:
        return found
    # A slip in a short word makes another word ("beam", "bean"), and with an "s" put to it it looks more alike than it is.
    near = max((_alike(way, things) for way in ways if len(_simple(way)) <= len(_simple(text))), key=lambda rows_: rows_[0][0] if rows_ else 0.0,
               default=[]) if len(_simple(text)) > 4 else []
    names = {_simple(rows().get(k, {}).get("name", "") or k) for n, k in near if n > near[0][0] - CLEARLY}
    return near[0][1] if near and near[0][0] >= SURE and len(names) == 1 else key


def no_such(text: str, table: dict) -> str:
    """"no such thing", with the names nearest to it: the whole list would be thousands."""
    if len(table) <= 40:
        return f"no such name; known: {', '.join(sorted(table))}"
    words = {w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) > 2}
    one = {w for w in re.split(r"[^a-z0-9]+", " ".join(_one_of(text)[:1])) if len(w) > 3} - words    # "rocks": what begins with "rock" too
    hits = []
    for key in table:                                    # the names that have most of the words, the shortest first
        said = f"{key} {rows().get(key, {}).get('name', '')}".lower()
        if n := sum(w in said for w in words) or sum(re.search(rf"(?<![a-z0-9]){w}", said) is not None for w in one):
            hits.append((-n, len(key), key))
    near = [key for *_, key in sorted(hits)[:6]]
    near = [k for k in difflib.get_close_matches(text.lower(), table, 2, 0.75) if k not in near] + near
    near += [k for _, k in _alike(text, table)[:4] if k not in near] if len(near) < 6 else []
    return (f"no such name; near it: {', '.join(near)}" if near else "no such name") + (
        f" ({len(table)} names are in data/item_catalog.json)")


def ready(key: str, table: dict, mode: int = 2) -> bool:
    """The layout of the thing's root script is recorded in this sync mode (2: how the backpack sends its items)."""
    from . import script_state, sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    entry = table[key]
    netid = sim.name_to_netid(entry["root_script"] if isinstance(entry, dict) else entry.root_script)
    return netid is not None and script_state.state_for(sim.ADIC_RECORDS[netid], mode) is not None
