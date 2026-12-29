"""ds/world/scroll_icons.py (ALTA_SCROLL_ICONS, ALTA_SCROLL_NAMES, ALTA_SIGN_ICON): scrolls and the sign have a picture; and every item
the server can put in a backpack has one."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import clothing_look, item_catalog, producer, scroll_icons as S          # noqa: E402
from ds.world.inventory import ITEMS, Bag       # noqa: E402
from tests.support import env, run              # noqa: E402

DIR = "/Game/Alta/Items" + S.FOLDER
SIGN = "sign_wall_blank_01"
GAME = Path(__file__).resolve().parents[2] / "emulator_out/swarm4/game-side/reader/out"
ON = dict(ALTA_SCROLL_ICONS="1", ALTA_SIGN_ICON="1", ALTA_CLOTHING_ICONS="1", ALTA_CLOTHING_PICTURES="1")
# The recipe names no picture and none is made up: things to build others on, a test, and what gets no item of its own.
NO_PICTURE = {"apparel_base", "gun_base", "horse_equipment_saddle_base", "timber_abstract", "weapon_mod_base", "rename_test", "backpack_small"}


def _bits(key: str, script: int) -> int:
    return next(i["state"]["branch_value"] for i in Bag(())._instances(key) if i["script"] == script)


def test_the_picture_follows_what_is_made():
    assert S.picture(DIR + "Cooking/X.X") == S.DISH and S.picture(DIR + "Buildings/X.X") == S.BUILDING
    for folder in ("Ammo", "CarpenterBenchRecipes", "Placeable"):                 # furniture and stations are no Building
        assert S.picture(DIR + folder + "/X.X") == S.REST, folder
    assert S.picture(ITEMS["crafting_recipe_food_preserves"]["asset"]) == S.REST
    assert S.picture("/Game/Alta/Items/Stone.Stone") is None


def test_only_with_the_switch_and_in_simulated_form():
    from ds.world.clothing_icons import OVERRIDE_ICON
    scroll = DIR + "Ammo/X.X"
    with env(ALTA_SCROLL_ICONS="0"):
        assert S.values(scroll, 2) == {}
    with env(ALTA_SCROLL_ICONS="1"):
        assert S.values(scroll, 0) == {} and S.values("/Game/Alta/Items/Stone.Stone", 2) == {}
        told = S.values(scroll, 2)
        assert list(told) == [OVERRIDE_ICON] and told[OVERRIDE_ICON] == type(told[OVERRIDE_ICON])(2765), told


def test_every_scroll_of_the_game_has_one():
    with env(ALTA_SCROLL_ICONS="1"):
        scrolls = [row["asset"] for row in ITEMS.values() if S.FOLDER in row["asset"]]
        assert len(scrolls) == 171 and all(S.values(a, 2) for a in scrolls), len(scrolls)
        kinds = [S.picture(a) for a in scrolls]
        assert (kinds.count(S.BUILDING), kinds.count(S.DISH), kinds.count(S.REST)) == (6, 12, 153)


def test_the_pictures_are_the_games_own_rule():
    """FN_GetCraftingRecipeItemDisplayInfo worked out from the game's own texts, for each scroll."""
    if not (GAME / "all_DCR.txt").is_file():
        return
    def parts(name):
        return {t.split()[0]: t for t in (GAME / name).read_text(encoding="utf-8").split("\n#### ") if t.split()}
    dcr, stui = parts("all_DCR.txt"), parts("all_STUI.txt")

    def category(name):
        for _ in range(9):
            text = dcr.get(name, "")
            item = re.search(r"\n    ITF_IItem\n((?:      .*\n)*)", text)
            if item and (found := re.search(r"^      Category: (\S+)", item[1], re.M)):
                return found[1]
            base = re.search(r"BaseRecipe: based on .*?(DCR_\w+)", text)
            if not base:
                return None
            name = base[1]

    want = {"STUI_EItemCategory_Building": S.BUILDING, "STUI_EItemCategory_Food": S.DISH}
    for key, row in ITEMS.items():
        if S.FOLDER in row["asset"]:
            recipe = re.search(r"\n      Recipe: (\S+)", dcr[row["asset"].rsplit(".", 1)[1]])[1]
            made = category(re.search(r"ResultItem: (\S+)", stui[recipe])[1])
            assert made, key
            assert S.picture(row["asset"]) == want.get(made, S.REST), (key, made)


def test_the_scroll_of_note_10_says_its_name():
    key = "crafting_recipe_ammo_arrows_tier2"
    with env(ALTA_SCROLL_NAMES="0"):
        assert _bits(key, S.SCROLL_ROOT) == 0
    with env(ALTA_SCROLL_NAMES="1"):
        assert _bits(key, S.SCROLL_ROOT) == 4 and _bits("stone", 402) == 0
        producer.try_out([Bag(())._entity(8013, key, 1)])                            # it can be written


# --- note 78 of 28 December 2026: a bought scroll had no name. The words `item` and `info` of ALTA_SCROLL_NAMES ---
HAT, MOD = "crafting_recipe_hat_t2", "crafting_recipe_weapon_mod_sa_pistol_long_barrel"      # the hat scroll is the one of the note


def _clean():
    for number in [n for n in producer.ANNOUNCED if S.TEXT_FIRST <= n <= S.TEXT_LAST]:
        del producer.ANNOUNCED[number]
    S.reset()


def _parts(name):
    return {t.split()[0]: t for t in (GAME / name).read_text(encoding="utf-8").split("\n#### ") if t.split()}


def test_78_the_value_1_is_the_form_it_was():
    _clean()
    for value, bits in (("0", 0), ("", 0), ("1", 4), ("on", 4)):
        with env(ALTA_SCROLL_NAMES=value):
            root, item = Bag(())._instances(HAT)
            assert root["state"]["branch_value"] == bits and root["state"]["var_values"] is None, value
            assert "own_interfaces" not in root and "own_interfaces" not in item, value
    assert not [n for n in producer.ANNOUNCED if S.TEXT_FIRST <= n <= S.TEXT_LAST], "and nothing is announced"


def test_78_the_words_are_the_games_own_rule():
    """FN_GetCraftingRecipeItemDisplayInfo worked out again from the game's own files, for every scroll the server has a recipe row for."""
    import csv
    table = GAME.parents[2] / "downed/hud/Content.utf8.csv"
    if not (GAME / "all_DCR.txt").is_file() or not table.is_file():
        return
    dcr, stui = _parts("all_DCR.txt"), _parts("all_STUI.txt")
    with open(table, encoding="utf-8", newline="") as f:
        texts = {row[0]: row[1].replace("\\'", "'") for row in csv.reader(f) if len(row) >= 2}     # the table writes an apostrophe as \'

    def own(name, pattern):
        for _ in range(9):                               # the recipe itself, else the one it is built on
            text = dcr.get(name, "")
            if found := re.search(pattern, text, re.M):
                return found[1]
            base = re.search(r"BaseRecipe: based on .*?(DCR_\w+)", text)
            if not base:
                return None
            name = base[1]

    assert texts["Item_CraftingRecipe.UseText"] == S.USE_TEXT and texts["Item_CraftingRecipe.CraftedAt"] == S.CRAFTED_AT
    assert texts["Item_CraftingRecipe.AttachesTo"] == S.ATTACHES_TO
    assert all(texts[f"EquipType_ItemMod_{kind}.Name"] == name for kind, name in S.MOD_WEAPONS.items())
    known = [key for key in S.scrolls() if S.told(key)]
    assert len(S.scrolls()) == 171 and len(known) == 148, (len(S.scrolls()), len(known))
    for key in known:
        say = S.told(key)
        recipe = stui[re.search(r"\n      Recipe: (\S+)", dcr[ITEMS[key]["asset"].rsplit(".", 1)[1]])[1]]
        made = re.search(r"ResultItem: (\S+)", recipe)[1]
        name = texts[own(made, r'^      Name: \{FileId="Content", StringKey="([^"]+)"\}')]
        mod = "ITF_IItemMod" in re.search(r"\ntakes: (.*)", dcr[made])[1].split(", ")
        if mod:
            weapon = texts[re.search(r'StringKey="([^"]+)"', stui[own(made, r"^      ValidEquipTypes: \[(\w+)")])[1]]
            where = S.ATTACHES_TO.format(weapon)
        else:
            kinds = re.search(r"CraftingTypes: \[([^\]]*)\]", recipe)[1].split(", ")
            source = next((m[1] for m in (re.search(r'SourceName="([^"]*)"', stui[kind]) for kind in kinds) if m), None)
            where = S.CRAFTED_AT.format(source) if source else ""
        assert say["name"] == (f"{weapon}: {name}" if mod else name), (key, say["name"], name)
        assert say["text"] == S.USE_TEXT.format(name, where).strip(), (key, say["text"], where)
        tier = own(made, r"^      InTier: STUI_ETier_(\d)")
        assert say["tier"] == (int(tier) if tier else None), (key, say["tier"], tier)
        category = own(made, r"^      Category: (\S+)")
        want = {"STUI_EItemCategory_Building": "Building", "STUI_EItemCategory_Food": "Food", "STUI_EItemCategory_Clothing": "Clothing"}
        assert say["kind"] == want.get(category, "Item"), (key, say["kind"], category)
    for kind in ("Building", "Clothing", "Food", "Item"):                # the four types of scroll, and what each names
        assert f"Category=STUI_EItemCategory_CraftingRecipe_{kind}" in stui[f"STUI_CraftingRecipeItem_Type_{kind}"]
    assert S.told("crafting_recipe_stables") is None and S.told("stone") is None


def test_78_the_numbers_of_the_records_are_the_games():
    """What the two forms count on, read again in the game's own texts."""
    if not (GAME / "all_ITF.txt").is_file():
        return
    item = _parts("all_ITF.txt")["ITF_IItem"]
    members = dict((name, int(n)) for n, name in re.findall(r"^  in value (\d+): (\w+):", item, re.M))
    assert len(members) == 18 and "NetId %d" % S.IITEM in item.splitlines()[0]
    assert [members[n] for n in ("MaxStackCount", "Name", "Description", "InIcon", "Category", "PickupSound", "DropSound")] == [
        S.I_STACK, S.I_NAME, S.I_TEXT, S.I_ICON, S.I_CATEGORY, S.I_PICKUP, S.I_DROP]
    assert S.IITEM_READ == tuple(sorted(set(members.values()) - {members["Abstract"]}))
    used = [line for name in os.listdir(GAME) if name.endswith(".txt")
            for line in (GAME / name).read_text(encoding="utf-8", errors="replace").splitlines() if "IItem.Abstract" in line]
    assert all("/*" in line and line.index("/*") < line.index("IItem.Abstract") for line in used), used   # nobody reads it: one line, commented out
    info = _parts("all_STU.txt")["STU_ItemDisplayInfo"]
    assert re.findall(r"^  (\d): (\w+):", info, re.M) == [("0", "Name"), ("1", "Description"), ("2", "Icon"), ("3", "Category"), ("4", "Tier")]
    root = (GAME / "DR_CraftingRecipeItem.txt").read_text(encoding="utf-8")
    for state in ("[0] Create Component State  {bits 0-1}", "if Self().DCR().ICraftingRecipeItem.Recipe.ResultItem.IItem.Name  {bit 2}",
                  "[4] Create Component State  {bits 5-12}", "Name: displayInfo.Name", "PickupSound: " + S.PAPER_SOUNDS[0]):
        assert state in root, state
    from ds.world import script_state, sim
    shape = script_state.state_for(sim.ADIC_RECORDS[S.SCROLL_ROOT], 2)
    assert shape["branch_bits"] == 13 and shape["var_members"] == 1 and script_state.variable_names(sim.ADIC_RECORDS[S.SCROLL_ROOT], 2) == ["DisplayInfo"]
    assert shape["var_kinds"] == [(8 + 104, script_state.STRUCT_KIND)], "a declared record of 104 bytes behind its type"


def test_78_item_the_name_is_what_the_item_component_was_made_with():
    from ds.world.inventory import AssetRef
    from ds.world.mail_window import dictionary_number
    _clean()
    try:
        with env(ALTA_SCROLL_NAMES="item"):
            root, item = Bag(())._instances(HAT)
            first = S.TEXT_FIRST + 2 * S.scrolls().index(HAT)
            assert producer.ANNOUNCED[first] == "Wrangler's Hat"
            assert producer.ANNOUNCED[first + 1] == "Teaches you the recipe for Wrangler's Hat. Crafted at a Workbench."
            assert root["state"]["branch_value"] == 0 and root["state"]["var_values"] is None and "own_interfaces" not in root
            (place, interface, record, values), = item["own_interfaces"]
            assert (place, interface, record) == (2, 43, (6513, 17)), "ITF_IItem is the third of a scroll's recipe list; 17 members are asked for"
            assert values == {1: 1.0, 4: S.Words(first), 5: S.Words(first + 1), 6: AssetRef(dictionary_number(S.REST)),
                              7: AssetRef(dictionary_number(S.CATEGORY.format("Clothing"))), 15: AssetRef(3231), 16: AssetRef(3475)}, values
            assert item["interfaces"] == 3
            before = dict(producer.ANNOUNCED)
            producer.try_out([Bag(())._entity(8053, HAT, 1), Bag(())._entity(8054, MOD, 1)])       # they can be written
            assert producer.ANNOUNCED[S.TEXT_FIRST + 2 * S.scrolls().index(MOD)] == "Taylor and Shaw Revolver: Long Barrel"
            assert len(producer.ANNOUNCED) == len(before) + 2
            assert "own_interfaces" not in Bag(())._instances("stone")[1] and "own_interfaces" not in Bag(())._instances("crafting_recipe_stables")[1]
            assert S.item_interfaces(HAT, 1, ITEMS[HAT]["guid_bytes"]) == (), "Simulated form only"
        with env(ALTA_SCROLL_NAMES="1,item"):
            assert _bits(HAT, S.SCROLL_ROOT) == 4 and Bag(())._instances(HAT)[1]["own_interfaces"]
    finally:
        _clean()


def test_78_info_the_record_and_the_bits_of_794():
    from ds.world.inventory import AssetRef, StructOf
    from ds.world.mail_window import dictionary_number
    _clean()
    try:
        with env(ALTA_SCROLL_NAMES="info"):
            root, item = Bag(())._instances(HAT)
            first = S.TEXT_FIRST + 2 * S.scrolls().index(HAT)
            bits = root["state"]["branch_value"]
            assert [n for n in range(13) if bits >> n & 1] == [0, 1, 2, 5, 7, 8, 9, 10, 12] and bits < 1 << 13, bin(bits)
            record, = root["state"]["var_values"].values()
            assert list(root["state"]["var_values"]) == [0] and type(record) is StructOf and (record.type_id, record.members, record.store) == (489, 5, 1)
            assert record.values == {0: S.Words(first), 1: S.Words(first + 1), 2: AssetRef(dictionary_number(S.REST)),
                                     3: AssetRef(dictionary_number(S.CATEGORY.format("Clothing"))), 4: AssetRef(107)}, record.values
            assert dictionary_number(S.TIER.format(2)) == 107 and "own_interfaces" not in item
            from ds.world import script_state
            assert script_state.fitting_values(root["state"], S.SCROLL_ROOT) == root["state"]["var_values"], "the record fits the variable"
            producer.try_out([Bag(())._entity(8053, HAT, 1), Bag(())._entity(8054, "crafting_recipe_food_stew", 1)])
            stew = Bag(())._instances("crafting_recipe_food_stew")[0]["state"]["var_values"][0]
            assert sorted(stew.values) == [0, 1, 2, 3], "Stew has no tier: that member stays empty"
            nameless = Bag(())._instances("crafting_recipe_stables")[0]["state"]
            assert nameless["branch_value"] == 4 and nameless["var_values"] is None, "no recipe row here: the first form"
            assert _bits("stone", 402) == 0 and Bag(())._instances("stone")[0]["state"]["var_values"] is None
        with env(ALTA_SCROLL_NAMES="info,item"):
            root, item = Bag(())._instances(MOD)
            assert root["state"]["var_values"] and item["own_interfaces"]
            producer.try_out([Bag(())._entity(8054, MOD, 1)])
    finally:
        _clean()


def test_78_a_named_scroll_is_not_stacked():
    """The game's own rule: 794 makes the item component with MaxStackCount 1 and no ForceFungible, so script 15's condition 14 (bit 9) is false
    and the scroll is IItem_Bespoke (bit 12 of 794), not IItem_Fungible (bit 11). What was sent before the two words stays as it was."""
    from ds.world import item_moves
    if (GAME / "DR_CraftingRecipeItem.txt").is_file():
        made = (GAME / "DR_CraftingRecipeItem.txt").read_text(encoding="utf-8").partition("[4] Create Component State  {bits 5-12}")[2]
        assert re.search(r"MaxStackCount: 1\n", made) and "ForceFungible" not in made
        assert made.index("ITF_IItem_Client") < made.index("ITF_IItem_Fungible") < made.index("ITF_IItem_Bespoke"), "the last two bits, 11 and 12"
        item = (GAME / "DR_Component_Item.txt").read_text(encoding="utf-8")
        assert re.search(r"\[14\] Condition State    \{bit 9\}.*\n\s+if MaxStackCount > 1\n\s+\|\| ForceFungible\n"
                         r".*WhileTrue\n\s+Interface: ITF_IItem_Fungible\n.*WhileFalse\n\s+Interface: ITF_IItem_Bespoke", item)
    assert {item_moves.most(key) for key in S.scrolls()} == {1}, "and the server puts one in a slot"
    _clean()
    try:
        for value, stacks in (("", True), ("1", True), ("item", False), ("info", False), ("1,item,info", False)):
            with env(ALTA_SCROLL_NAMES=value):
                for key in (HAT, MOD, "crafting_recipe_food_stew"):
                    assert _bits(key, 15) == (1 << 5 | (1 << 9 if stacks else 0)), (value, key, bin(_bits(key, 15)))
                    assert not _bits(key, S.SCROLL_ROOT) >> 11 & 1, (value, key)
                    assert _bits(key, S.SCROLL_ROOT) >> 12 & 1 == ("info" in value), (value, key)
                assert _bits("crafting_recipe_stables", 15) == 1 << 5 | 1 << 9, "no texts for it: the form it had"
                assert _bits("stone", 15) == 1 << 5 | 1 << 9 and _bits("backpack_small", 15) == 1 << 5 | 1 << 9, "nothing else changes"
    finally:
        _clean()


def test_78_the_numbers_are_fixed_and_no_room_is_no_name():
    _clean()
    try:
        assert S.TEXT_FIRST + 2 * len(S.scrolls()) - 1 <= S.TEXT_LAST
        from ds.world import clothing_look
        world = type("W", (), {"room_bits": 2500, "used_bits": lambda self, wild=True: 0})()
        real, clothing_look._world = clothing_look._world, lambda: world
        try:
            with env(ALTA_SCROLL_NAMES="1,item,info"):
                root, item = Bag(())._instances(HAT)                     # 2,000 bits stay free: 500 are not enough for two texts
                assert S.texts(HAT) is None and root["state"]["branch_value"] == 4 and root["state"]["var_values"] is None
                assert "own_interfaces" not in item and not [n for n in producer.ANNOUNCED if S.TEXT_FIRST <= n <= S.TEXT_LAST]
                world.room_bits = 500_000
                assert S.texts(HAT) is None, "decided at its first asking in this game"
                world = type(world)()
                world.room_bits = 500_000
                assert S.texts(HAT) == (S.TEXT_FIRST + 2 * S.scrolls().index(HAT),) * 1 + (S.TEXT_FIRST + 2 * S.scrolls().index(HAT) + 1,)
                producer.ANNOUNCED[S.TEXT_FIRST + 2 * S.scrolls().index(MOD)] = "something else"
                assert S.texts(MOD) is None, "a number never means two things"
        finally:
            clothing_look._world = real
    finally:
        _clean()


def test_78_with_the_owners_switches_the_scroll_goes_out_whole():
    """The whole server with what run_server.bat sets and all three forms: the scroll of the note in the backpack, the messages are built,
    the texts are announced, nothing is left out or refused. Offline: what the game shows was not seen."""
    from tests.test_new_start_file import FILES, LEAVE_OUT, sets
    from tests.test_trade_play import Started
    owner = {}
    for name in FILES:
        owner.update(sets(name))
    for name in LEAVE_OUT:
        owner.pop(name, None)
    assert owner.get("ALTA_SCROLL_NAMES") == "1", "what the owner played with on 28 December"
    _clean()
    try:
        for value in ("1,item", "info", "1,item,info"):
            _clean()
            with Started(**{**owner, "ALTA_SAVE": "0", "ALTA_START_KIT": "test", "ALTA_SCROLL_NAMES": value}) as g:
                g.play(seconds=3.0)
                g.say("/clearinventory")
                assert g.say("/give " + HAT + " 1", 1.0).startswith("Given"), value
                sent = len(g.server.transport.sent)
                g.play(seconds=3.0)
                first = S.TEXT_FIRST + 2 * S.scrolls().index(HAT)
                assert producer.ANNOUNCED.get(first) == "Wrangler's Hat" and len(g.server.transport.sent) > sent, value
                assert HAT in g.bag() and not [line for line in g.faults.lines if "SCROLL" in line or "794" in line or "NOT sent" in line
                                               or "could not" in line], (value, g.faults.lines)
    finally:
        _clean()


def test_the_sign():
    from ds.world.clothing_icons import OVERRIDE_ICON
    number, asset = S.SIGN_ROW["number"], producer.ds_asset_id(S.SIGN_ROW["path"])
    used = {row.get("number") for row in clothing_look._data()["pictures"].values()}
    assert number not in used and clothing_look.PICTURE_FIRST <= number <= clothing_look.PICTURE_LAST
    producer.ANNOUNCED.pop(number, None)
    try:
        with env(ALTA_SIGN_ICON="0"):
            assert S.values(ITEMS[SIGN]["asset"], 2) == {} and number not in producer.ANNOUNCED
        with env(ALTA_SIGN_ICON="1"):
            assert S.values(ITEMS[SIGN]["asset"], 0) == {} and number not in producer.ANNOUNCED
            told = S.values(ITEMS[SIGN]["asset"], 2)
            assert told[OVERRIDE_ICON] == type(told[OVERRIDE_ICON])(number) and producer.ANNOUNCED[number] == asset
            producer.try_out([Bag(())._entity(8014, SIGN, 1)])
    finally:
        producer.ANNOUNCED.pop(number, None)
        clothing_look.reset()


def test_every_item_that_can_be_given_has_a_picture():
    """The recipe's own, or one that script 15 is told (member 9). A new item without one is found here."""
    from ds.world.clothing_icons import OVERRIDE_ICON
    before = dict(producer.ANNOUNCED)
    try:
        with env(**ON):
            bag, black, counted = Bag(()), set(), 0
            for key in ITEMS:
                row = item_catalog.rows()[key]
                if row["kind"] == "slot" or key.startswith("legacy_collectible_") or not item_catalog.ready(key, ITEMS):
                    continue                             # no thing for a backpack, or it cannot be sent at all
                counted += 1
                told = next(i for i in bag._instances(key) if i["script"] == 15)["state"]["var_values"]
                if not row.get("icon") and OVERRIDE_ICON not in told:
                    black.add(key)
            assert black == NO_PICTURE, black ^ NO_PICTURE
            assert counted > 900, counted
            print("   items looked at:", counted)
    finally:
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(before)
        clothing_look.reset()


def test_the_recipes_pictures_are_in_the_games_files():
    names = Path(__file__).resolve().parents[2] / "emulator_out/swarm4/game-side/05/names.txt"
    if not names.is_file():
        return
    files = {line.rsplit("/", 1)[-1].strip() for line in names.read_text(encoding="utf-8", errors="replace").splitlines()}
    wanted = {row["icon"] for key, row in item_catalog.rows().items() if key in ITEMS and row.get("icon")}
    wanted |= {p.rsplit(".", 1)[1] for p in (S.REST, S.BUILDING, S.DISH, S.SIGN_ROW["path"])}
    assert not [n for n in wanted if n + ".uasset" not in files]


def test_a_collectible_is_not_given():
    from ds.world.give import Giver
    giver = Giver.__new__(Giver)
    giver.world, giver.panels = type("W", (), {"bag": Bag(())})(), type("P", (), {})()
    try:
        giver.give("legacy_collectible_sextant", 1)
    except ValueError as ex:
        assert "not a thing to put in a backpack" in str(ex), ex
    else:
        raise AssertionError("it was given")


if __name__ == "__main__":
    run(globals())
