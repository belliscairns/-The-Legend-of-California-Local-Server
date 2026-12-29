"""The pictures of the things whose recipe names none: recipe scrolls and the wall sign (26 December 2026, the owner's note 10:
"item picked up has no icon").

  ALTA_SCROLL_ICONS=1      a scroll has its picture
  ALTA_SCROLL_NAMES=1      the game works out a scroll's name, tier and "use to learn" text itself. NEVER SENT before. Also some of these
                           words with commas (1 is the first form alone, as it was): `item` the name, the text and the kind go to the scroll's
                           item script as every other item has them; `info` they go to the scroll's own script with more of its bits.
                           NEVER SENT, each needs a hidden game of its own (see THE NAME, AGAIN below)
  ALTA_SIGN_ICON=1         the sign to write on (sign_wall_blank_01) has its picture

WHAT NOTE 10 WAS, MEASURED in run 20261226-035308: crafting_recipe_ammo_arrows_tier2, out of a Small Chest at 04:04:56 (entity 8013, slot 7).
From 04:05:11 to 04:05:13 the only drags are that thing: slot 7 to 13 to 14 to 7. The note is 13 s later; the switch was not there yet.

READ: a scroll has no Icon in its recipe. DR_CraftingRecipeItem (794) works one out (FN_GetCraftingRecipeItemDisplayInfo): the category of the
thing that is made is looked for in the four STUI_CraftingRecipeItem_Type_*: Building the blue print, Food the dish, everything else (furniture,
stations and boxes too) the schematic. MEASURED over all_DCR and all_STUI: of the 171 scrolls 6 are Building (the folder Buildings), 12 Food (the
folder Cooking but for Preserves, which are an ingredient), 153 the rest. tests/test_scroll_icons.py works that out again.
The first version of this file took the folder alone: 28 scrolls (furniture, stations, boxes, Preserves) had the wrong one of the three.
KNOWN FORM: member 9 of the item's script 15, OverrideIconIn, as clothing_icons.py sends it; all three pictures have a number of their own.

The name. READ: the same function gives name, description, tier and category, in state 2 of script 794, under its condition 1 "what is made has a
name" (bit 2). This server sent 0 for the bits, so that part never ran. ALTA_SCROLL_NAMES sends that one bit for a scroll.
INFERRED: that the game then works it out in Simulated form (as bit 5 of script 15 opens name and picture there, SEEN).

THE NAME, AGAIN (28 December 2026, the owner's note 78: a bought scroll had no name in the backpack with ALTA_SCROLL_NAMES=1). MEASURED: that
form was on (run respond-20261228-154851) and the tile had no name. Why, READ:
  * In Simulated form a variable is the value it is sent, the game works none out (emotes.py, SEEN). DisplayInfo is variable 0 of 794 in that
    form, and it was sent nothing: empty. So the bit alone gives no name.
  * Where a tile's name comes from: DR_Component_Item (15) gives out no Name; whoever asks reads the "in" value IItem.Name of the item (its
    part ClientOnly: "Name: OverrideNameActive ? OverrideName : Self().IItem.Name"). For every other item that value stands in its recipe, and
    the instance is sent "as the recipe has it" (spawns.write_interfaces). A scroll's recipe has NO IItem values: the game's 794 hands them to
    the item component when it makes it (state [4], Create Component DR_Component_Item: ITF_IItem In.Data MaxStackCount 1, Name, Description,
    InIcon and Category out of DisplayInfo, the paper's two sounds; ITF_ITier InTier). So they are part of what instance 15 was made with.
  * The words (FN_GetCraftingRecipeItemDisplayInfo and the game's text table Content.csv): Name = the made thing's name, for a weapon mod
    "<weapon>: <mod>"; Description = "Teaches you the recipe for {0}. {1}" with {1} = "Attaches to a <weapon>." for a mod, else "Crafted at a
    <SourceName>." of the recipe's first crafting type that has a SourceName, else nothing; Tier = the made thing's; Icon and Category those
    of the STUI_CraftingRecipeItem_Type_* (Building, Clothing, Food, Item).
`item`  instance 15's creation data names ITF_IItem (43) by its number with these values, in place of "as the recipe has it". The form is
        job_window.py's for ITF_ITask (sent in the run above with the Jobs board, the game stayed open; that its values arrive: NOT SEEN). The
        members are counted as the game asks for them: only those some script reads on the player's side. MEASURED over the 3,121 compiled
        parts (InterfaceRefMap_ClientRead): of ITF_IItem's 18 all but member 0, Abstract; READ: no script or function text of the game reads
        IItem.Abstract. A wrong count would put a text where a number is expected, and that closes the game: hence its own word.
        Not sent: the tier (ITF_ITier is not in a scroll's recipe list; the tile keeps the colour it has now).
`info`  script 794 is sent DisplayInfo as record 489 (STU_ItemDisplayInfo: Name, Description, Icon, Category, Tier) and, next to bit 2, the
        bits of its states [0] (0 ICraftingRecipeItem, 1 IUsable) and [4] (5 IItem, 7 its link Registered, 8 ITier, 9 IQuality, 10 IItem_Client,
        12 IItem_Bespoke and not 11 IItem_Fungible). READ: how many bits each interface of a Create Component State
        has (Out.NumBranchBits: one, and one more for each "out" link). INFERRED: what a set bit does in the game. This is what the real
        server certainly has for 794; whether the tile reads any of it is not known. The word "Learn" on the tile is ITF_IUsable.UseVerb of
        DR_Component_CraftingRecipeItem, an instance this server does not send: not done here.
NOT STACKED, with either word. READ: 794 makes its item component with MaxStackCount 1 and names no ForceFungible, and script 15's condition 14 is
"MaxStackCount > 1 || ForceFungible": so a scroll is IItem_Bespoke, and bit 9 of its script 15 is not set. The server puts one in a slot as well.
The forms before (nothing, and the value 1) do send that bit, because a scroll's recipe row names no MaxStackCount: they stay as they were.
The texts are our own words by announced numbers (35100 to 35441: two for each of the 171 scrolls, fixed by its place in their sorted list, so a
number never means two things), as a text inside a record: FileId empty, StringKey the words (the form of the red line's record 681, SEEN).
OURS: plain words in place of the game's table keys; kept announced for the server's run (about 750 bits a scroll in a message); a scroll whose
texts find no room in the messages keeps the form it had. 23 scrolls (furniture and buildings) teach a recipe this server has no row for in data/trade.json: no name for them.

The sign. READ: DCR_Sign_Wall_Blank_01 names no icon; the game takes it from its look SMC_Sign_Wall_Blank (DR_Component_Customizable, 93, state 24),
which this server does not send. INFERRED: that look's picture is ICO_Gereric_Blank_Sign, the only picture of a sign in the folder of those looks (what
the look itself names was not read). It has no number, so one is announced (22036), as for the garments: that form is SEEN, run 065917."""
from __future__ import annotations

import functools
import logging

from .. import switches

log = logging.getLogger("ds.scroll_icons")

SWITCH, NAMES, SIGN = "ALTA_SCROLL_ICONS", "ALTA_SCROLL_NAMES", "ALTA_SIGN_ICON"
FOLDER = "/CraftingRecipeItems/"
_UI = "/Game/Alta/UI/Icons/"
REST = _UI + "Schematic_blueprint.Schematic_blueprint"                       # clothing has the same one
BUILDING, DISH = _UI + "Ranch/Blueprint_icon.Blueprint_icon", _UI + "Food/CookingRecipe_icon.CookingRecipe_icon"
PICTURES = {"Cooking": DISH, "Buildings": BUILDING}
NO_DISH = "DCR_Item_CraftingRecipe_Food_Preserves"       # it makes an ingredient (category Cooking), not Food
SCROLL_ROOT, HAS_NAME = 794, 1 << 2                      # DR_CraftingRecipeItem; its condition 1
# --- THE NAME, AGAIN: the words `item` and `info` of ALTA_SCROLL_NAMES ---
NAME_WORDS = ("item", "info")
STATE_0, STATE_4 = 1 << 0 | 1 << 1, 1 << 5 | 1 << 7 | 1 << 8 | 1 << 9 | 1 << 10          # see `info` at the top
BESPOKE, ITEM_STACKS = 1 << 12, 1 << 9                   # of 794 (bit 11 is IItem_Fungible, not a scroll's); and script 15's own condition 14
INFO_RECORD, INFO_MEMBERS = 489, 5                       # STU_ItemDisplayInfo: Name, Description, Icon, Category, Tier (READ: global_types.json)
IITEM, IITEM_RECORD = 43, 6513                           # ITF_IItem and the record of its "in" values (18 members)
IITEM_READ = tuple(range(1, 18))                         # the members the game asks for, in its order: all but 0, Abstract (see `item`)
I_STACK, I_NAME, I_TEXT, I_ICON, I_CATEGORY, I_PICKUP, I_DROP = 2, 5, 6, 7, 8, 16, 17    # members of that record
TEXT_FIRST, TEXT_LAST = 35100, 35499                     # announced numbers: 35100 + 2 * the scroll's place, then its description
ROOM_KEPT = 2_000                                        # bits of a message that stay free (OURS, as clothing_look.ROOM_KEPT)
MOD_TYPE = "STUI_EquipType_ItemMod_"                     # what a weapon mod is put on (READ: ITF_IEquipable.ValidEquipTypes of the mod)
# READ, the game's text table: "EquipType_ItemMod_<this>.Name"
MOD_WEAPONS = {"DAPistol": "Wellington Double Action", "RecurveBow": "Recurve Bow", "RepeaterCarbine": "Wellington Carbine",
               "Rifle": "Harrison Repeater", "RifleBolt": "Dutfield Bolt Action", "SAPistol": "Taylor and Shaw Revolver",
               "Shotgun": "Dutfield 12 Gauge", "ShotgunPump": "Jenkins Pump Shotgun"}
# READ, all_STUI.txt: STU_TCraftingType.SourceName, by the stations of the recipe's row in data/trade.json. Workbench_Standard "Workbench";
# Workbench_Any has the SourceName "Workbench_Any", the game's own word. By hand, a stove: no SourceName, so nothing is said.
SOURCES = {("workbench",): "Workbench", ("makeshift_workbench", "workbench"): "Workbench_Any"}
USE_TEXT, CRAFTED_AT, ATTACHES_TO = "Teaches you the recipe for {0}. {1}", "Crafted at a {0}.", "Attaches to a {0}."      # READ: Content.csv
_ENUMS = "/Game/Alta/Gameplay/Core/"
CATEGORY = _ENUMS + "Items/TagsAndEnums/STUI_EItemCategory_CraftingRecipe_{0}.STUI_EItemCategory_CraftingRecipe_{0}"
TIER = _ENUMS + "Components/Tier/STUI_ETier_{0}.STUI_ETier_{0}"
# The made thing's category is Clothing: what the item list calls clothing, and one thing more (READ all_DCR.txt: DCR_BackpackUpgrade_T3 has
# Category STUI_EItemCategory_Clothing). MEASURED over the 148 scrolls with a recipe row: no other differs (tests/test_scroll_icons.py).
CLOTHING_TOO = ("backpack_upgrade_t3",)
PAPER_SOUNDS = ("AAE_UI_Pickup_Paper_Small", "AAE_UI_Drop_Paper_Small")      # READ: 794 state [4], ITF_IItem In.Data[16] and [17]
SIGN_ASSET = "DCR_Sign_Wall_Blank_01"
SIGN_ROW = {"number": 22036, "path": _UI + "Generated/StaticMeshCustomized/IconAssets/ICO_Gereric_Blank_Sign.ICO_Gereric_Blank_Sign"}


def picture(asset: str) -> str | None:
    """The picture of the scroll with this recipe path; None: it is no scroll."""
    folder = asset.partition(FOLDER)[2].partition("/")[0]
    if not folder:
        return None
    return REST if asset.endswith("." + NO_DISH) else PICTURES.get(folder, REST)


def values(asset: str, mode: int) -> dict:
    """What script 15 of this item is told more; {} when it is off, no such thing, or not in Simulated form. HOOK: inventory._instances."""
    if mode != 2:
        return {}
    if asset.endswith("." + SIGN_ASSET):
        from . import clothing_look                      # it announces the number, when the messages have room for it
        return clothing_look.announced_picture(SIGN_ROW, SIGN_ASSET) if switches.on(SIGN) else {}
    if not switches.on(SWITCH) or (path := picture(asset)) is None:
        return {}
    from .clothing_icons import OVERRIDE_ICON
    from .inventory import AssetRef
    from .mail_window import dictionary_number
    number = dictionary_number(path)
    return {} if number is None else {OVERRIDE_ICON: AssetRef(number)}


def names() -> frozenset:
    """The forms of ALTA_SCROLL_NAMES that are on: "bit" (the value 1, as it was), "item", "info". `info` has the bit with it: the record
    stands under that condition."""
    said = {word.strip().lower() for word in switches.text(NAMES).replace("+", ",").split(",") if word.strip()}
    on = set(said & set(NAME_WORDS))
    if said & set(switches.ON_WORDS) or "info" in on:
        on.add("bit")
    return frozenset(on)


def item_bits(key: str, bits: int) -> int:
    """The branch bits of this item's script 15: a scroll that is sent with `item` or `info` is not stacked (see NOT STACKED), everything else
    as it came. HOOK: inventory._instances, Simulated form only."""
    if not names() & set(NAME_WORDS) or key not in scrolls() or texts(key) is None:
        return bits
    return bits & ~ITEM_STACKS


def root_bits(asset: str, key: str | None = None) -> dict:
    """{794: its branch bits} for a scroll with ALTA_SCROLL_NAMES; {} else. HOOK: inventory._instances, Simulated form only.
    `key`: for the word `info`, when the scroll's texts are announced."""
    on = names()
    if "bit" not in on or not picture(asset):
        return {}
    if "info" not in on or key is None or texts(key) is None:
        return {SCROLL_ROOT: HAS_NAME}
    return {SCROLL_ROOT: HAS_NAME | STATE_0 | STATE_4 | BESPOKE}


class Words:
    """Words of our own as a text inside a record (Alta::FDSText, member by member): FileId stays empty, StringKey is the text by its
    announced number, IsFormattedString is not set. The form of red_message._TextValue (SEEN: the red line's record 681)."""

    def __init__(self, number: int) -> None:
        self.number = number

    def __eq__(self, other) -> bool:
        return type(other) is Words and other.number == self.number

    def write_delta(self, p) -> int:
        from .inventory import Asker
        from .producer import Text
        q = Asker(p)
        q.no()                                           # FileId
        q.value(Text(self.number))                       # StringKey
        q.no()                                           # IsFormattedString
        return q.noes


@functools.lru_cache(maxsize=1)
def scrolls() -> tuple:
    """The keys of the game's scrolls, sorted: a scroll's place here gives its two announced numbers."""
    from .inventory import ITEMS
    return tuple(sorted(key for key, row in ITEMS.items() if FOLDER in row["asset"]))


@functools.lru_cache(maxsize=None)
def told(key: str) -> dict | None:
    """What the game works out for this scroll (see THE NAME, AGAIN), from the server's own lists: {"name", "text", "kind" (Building,
    Clothing, Food or Item), "tier" (1 to 5 or None)}. None: no scroll, or it teaches a recipe this server has no row for."""
    from . import item_catalog, learning
    from .inventory import ITEMS
    from .trade import data
    if key not in scrolls():
        return None
    taught = learning.teacher(key)
    row = data()["recipes"].get(taught[0][0]) if taught else None
    made = item_catalog.rows().get(row.get("item"), {}) if row else {}
    name = " ".join("".join(c for c in str(made.get("name") or "") if " " <= c <= "~").split())
    if not name:
        return None
    weapon = next((MOD_WEAPONS.get(kind[len(MOD_TYPE):]) for kind in made.get("equip") or () if kind.startswith(MOD_TYPE)), None)
    source = SOURCES.get(tuple(row.get("by") or ()))
    where = ATTACHES_TO.format(weapon) if weapon else CRAFTED_AT.format(source) if source else ""
    way = picture(ITEMS[key]["asset"])
    kind = "Building" if way == BUILDING else "Food" if way == DISH else "Clothing" if made.get("kind") == "clothing" or row.get("item") in CLOTHING_TOO else "Item"
    tier = str(made.get("tier") or "")
    return {"name": f"{weapon}: {name}" if weapon else name, "text": USE_TEXT.format(name, where).strip(), "kind": kind,
            "tier": int(tier) if tier.isdigit() and 1 <= int(tier) <= 5 else None}


_texts: dict = {}                                        # scroll -> (number of its name, of its description); None: no room at its first asking
_asked = [None]                                          # the world those answers are for


def _room(more: dict) -> bool:
    """Is there room for these announced texts in a message, beside those of this file that are announced already? As clothing_look._room:
    the world's room does not count announced numbers, so every asking does. MEASURED: the two texts of a scroll take 754 bits on
    average (349 to 1,565), so there is room for some fifty different scrolls in one run."""
    try:
        from . import clothing_look, producer
        from ..unreal.bitio import BitWriter
        world = clothing_look._world()
        if world is None or world.room_bits is None:
            return True
        mine = {n: t for n, t in producer.ANNOUNCED.items() if TEXT_FIRST <= n <= TEXT_LAST}
        w = BitWriter()
        producer.write_announced(w, {**mine, **more})
        return world.room_bits - world.used_bits(wild=False) - w.num_bits >= ROOM_KEPT
    except Exception:  # noqa: BLE001 - no world to ask
        return True


def texts(key: str) -> tuple | None:
    """(the announced number of the scroll's name, of its description), announced from now on. None: nothing is known to say (told), or the
    messages had no room when it was first asked in this game: then the scroll keeps the form it had. Never raises."""
    try:
        from . import clothing_look, producer
        world = clothing_look._world()
        if world is not _asked[0]:                       # another game: what found no room is asked again
            _asked[0] = world
            for k in [k for k, v in _texts.items() if v is None]:
                del _texts[k]
        if key in _texts:
            return _texts[key]
        say = told(key)
        if say is None:
            return None
        first = TEXT_FIRST + 2 * scrolls().index(key)
        want = {first: say["name"], first + 1: say["text"]}
        if first + 1 > TEXT_LAST or any(producer.ANNOUNCED.get(n, text) != text for n, text in want.items()):
            log.error("[SCROLL] the announced numbers %d and %d are taken by something else: %s keeps no name", first, first + 1, key)
            _texts[key] = None
        elif all(n in producer.ANNOUNCED for n in want) or _room(want):
            producer.ANNOUNCED.update(want)
            _texts[key] = (first, first + 1)
        else:
            log.warning("[SCROLL] no room in the messages for the name of %s: it has none in this game", key)
            _texts[key] = None
        return _texts[key]
    except Exception as ex:  # noqa: BLE001 - the thing comes first, its name stays empty
        log.error("[SCROLL] no name for %s: %s: %s", key, type(ex).__name__, ex)
        return None


def reset() -> None:
    """Forgets which scrolls found no room (tests: a new run of the server)."""
    _texts.clear()
    _asked[0] = None


def _assets(key: str) -> dict:
    """{"icon", "kind", "tier", "pickup", "drop"}: the dictionary numbers of what the scroll's record names; a thing without one is left out."""
    from . import sound
    from .inventory import ITEMS
    from .mail_window import dictionary_number
    say = told(key)
    paths = {"icon": picture(ITEMS[key]["asset"]), "kind": CATEGORY.format(say["kind"]), "tier": TIER.format(say["tier"]) if say["tier"] else None}
    out = {what: dictionary_number(path) for what, path in paths.items() if path}
    for what, name in zip(("pickup", "drop"), PAPER_SOUNDS):
        found = sound.number_of(name)
        if found is not None and found[1] is None:       # in the dictionary: nothing more to announce
            out[what] = found[0]
    return {what: number for what, number in out.items() if number is not None}


def root_values(key: str, mode: int) -> dict | None:
    """`info`: {0: DisplayInfo} for script 794 of this scroll; None when it is off, no scroll with texts, or not in Simulated form.
    HOOK: inventory._instances."""
    if mode != 2 or "info" not in names() or (numbers := texts(key)) is None:
        return None
    from .inventory import AssetRef, StructOf
    have = _assets(key)
    record = {0: Words(numbers[0]), 1: Words(numbers[1]),
              **{member: AssetRef(have[what]) for member, what in ((2, "icon"), (3, "kind"), (4, "tier")) if what in have}}
    return {0: StructOf(INFO_RECORD, INFO_MEMBERS, record)}


def item_interfaces(key: str, mode: int, guid: bytes) -> tuple:
    """`item`: what instance 15 of this scroll was made with, for spawns.write_interfaces: ((ITF_IItem's place in the recipe's list, 43,
    (its record, how many members the game asks for), {their number in that order: value}),). () when it is off, no scroll with texts, not
    in Simulated form, or the recipe's list has no ITF_IItem. HOOK: inventory._instances."""
    if mode != 2 or "item" not in names() or key not in scrolls():
        return ()
    from . import sim, spawns
    spawns.interface_count(guid)                         # reads data/recipe_interfaces.json
    listed = [int(one, 16) for one in spawns._interfaces.get(guid.hex(), ())]
    if sim.ADIC_RECORDS[IITEM] not in listed or (numbers := texts(key)) is None:
        return ()
    from .inventory import AssetRef
    have = _assets(key)
    own = {I_STACK: 1.0, I_NAME: Words(numbers[0]), I_TEXT: Words(numbers[1]),
           **{member: AssetRef(have[what]) for member, what in ((I_ICON, "icon"), (I_CATEGORY, "kind"), (I_PICKUP, "pickup"), (I_DROP, "drop"))
              if what in have}}
    return ((listed.index(sim.ADIC_RECORDS[IITEM]), IITEM, (IITEM_RECORD, len(IITEM_READ)),
             {IITEM_READ.index(member): value for member, value in own.items()}),)
