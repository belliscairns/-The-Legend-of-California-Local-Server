"""ds/world/item_pictures.py (ALTA_ITEM_PICTURES): the things whose own picture is a stand-in of the developers show a fitting one."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import clothing_look, item_catalog, item_pictures as P, producer, scroll_icons          # noqa: E402
from ds.world.clothing_icons import OVERRIDE_ICON                                       # noqa: E402
from ds.world.inventory import ITEMS, Bag                                               # noqa: E402
from tests.support import env, run, start_file                                                      # noqa: E402

# READ in the game's files (27 December 2026): the pictures of recipes that show Test_Icon_* ("TEST") or Temp_Icon_* ("NEEDS ICON").
STAND_INS = {"ICO_TEST_Item01", "ICO_TEST_Placeable01", "ICO_EA_ItemSingle", "ICO_EA_ItemStacking", "ICO_Consumable_Bivouac",
             "ICO_Weapon_ClimbingHook", "ICO_WeaponMod_Test1", "ICO_InventoryExpansion_HuntingBag_Base", "ICO_Tool_FishingPole_Base",
             "ICO_Item_TEST_FancyFeast", "ICO_FishingBait_Base", "ICO_Tool_Axe_T999_DiamondDebug", "ICO_Item_Rare_VenomGland",
             "Temp_Icon_000", "Temp_Icon_001", "Temp_Icon_002", "Temp_Icon_003"}
LEFT = {"rare_venom_gland", "test_fancy_feast", "decoration_base_floor", "decoration_base_surface", "decoration_base_wall"}


class Kept:
    """The announced numbers as they were, afterwards."""
    def __enter__(self):
        self.before = dict(producer.ANNOUNCED)
        producer.ANNOUNCED.clear()
        clothing_look.reset()

    def __exit__(self, *_):
        producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.before)
        clothing_look.reset()


def _told(key):
    return next(i for i in Bag(())._instances(key) if i["script"] == 15)["state"]["var_values"].get(OVERRIDE_ICON)


def test_off_nothing_is_told():
    with Kept(), env(ALTA_ITEM_PICTURES="0"):
        assert not [key for key in P.PICTURES if _told(key) is not None] and not producer.ANNOUNCED


def test_the_six_are_told_a_picture():
    with Kept(), env(ALTA_ITEM_PICTURES="1"):
        for key, (_own, path, number) in P.PICTURES.items():
            told = _told(key)
            assert told is not None, key
            if number is None:
                assert told.netid < 13000, key           # one of the dictionary: nothing is announced for it
            else:
                assert told.netid == number and producer.ANNOUNCED[number] == producer.ds_asset_id(path), key
            assert P.values(key, 1) == {}, "only in the Simulated form"
            producer.try_out([Bag(())._entity(8014, key, 1)])                           # it can be written
        assert len(P.PICTURES) == 6 and set(producer.ANNOUNCED) == {22037, 22038, 22039}
        assert _told("map_fragment").netid == 2765 and _told("weapon_mod_rifle_scope") is None and _told("stone") is None


def test_the_numbers_are_nobody_elses():
    mine = [number for _o, _p, number in P.PICTURES.values() if number is not None]
    used = {row.get("number") for row in clothing_look._data()["pictures"].values()} | {scroll_icons.SIGN_ROW["number"]}
    assert len(set(mine)) == len(mine) and not set(mine) & used
    assert all(clothing_look.PICTURE_FIRST <= n <= clothing_look.PICTURE_LAST for n in mine)


def test_every_stand_in_is_known():
    """All items of the game: one with a stand-in of the developers has a picture here, or is named as left."""
    rows = item_catalog.rows()
    found = {key for key in ITEMS if rows[key].get("icon") in STAND_INS and not {"base", "test", "debug", "unused"} & set(rows[key].get("flags", ()))}
    assert found == (set(P.PICTURES) - {"weapon_mod_da_pistol_dual_wield"}) | LEFT, found ^ (set(P.PICTURES) | LEFT)


def test_nothing_for_the_backpack_is_without_a_picture():
    """All items of the game: a picture of its own recipe, or one the server tells (clothing, scrolls, the sign, the six here)."""
    rows, bare, told = item_catalog.rows(), set(), {}
    with Kept(), env(ALTA_ITEM_PICTURES="1", ALTA_CLOTHING_ICONS="1", ALTA_CLOTHING_PICTURES="1", ALTA_SCROLL_ICONS="1", ALTA_SIGN_ICON="1"):
        for key in ITEMS:
            try:
                got = _told(key)
            except producer.BucketPayloadUnknown:        # this server can not make it: nobody ever has one
                continue
            if got is not None:
                told[rows[key]["kind"]] = told.get(rows[key]["kind"], 0) + 1
            elif not rows[key].get("icon") and not {"base", "test", "unused"} & set(rows[key].get("flags", ())):
                bare.add(key)
    # slots are no things; the backpack is the bag itself; a legacy collectible is no item (READ: it takes ILegacyCollectible, no IItem): F unlocks it
    left = {key for key in bare if rows[key]["kind"] not in ("slot", "backpack", "collectible")}
    print(f"   told a picture: {told}")
    assert not left, left


def test_with_the_owners_switches():
    """In the whole server, with the start file as it is: the six come into the backpack and the messages take them."""
    from tests.test_waymarks import on
    with Kept(), on(**start_file(ALTA_ITEM_PICTURES="1")) as g:
        g.play(seconds=2.0)
        for key in P.PICTURES:
            assert g.say(f"/give {key}", 0.5), key
        g.play(seconds=2.0)
        prod, shown = g.server.world.producer, []
        for entity in list(prod.entities.values()):
            if entity.sync_mode == producer.DS_SYNC_SIMULATED and callable(entity.ds_data):
                entity.ds_lost()
                data = entity.ds_data(prod.frame_index + 2)
                rows = [(row["script"], row["state"]) if isinstance(row, dict) else row[1:3] for row in data.told[2]] if data else ()
                shown += [state["var_values"][OVERRIDE_ICON].netid for script, state in rows
                          if script == 15 and OVERRIDE_ICON in (state.get("var_values") or {})]
        assert shown.count(5631) >= 2 and {2765, 5631, 22037, 22038, 22039} <= set(shown), shown
        assert not g.server.world_errors and not g.server.world.producer.failures


if __name__ == "__main__":
    run(globals())
