"""ds/world/mod_tiles.py (ALTA_MOD_TILES): a weapon mod carries the script its tile's background hangs on, in the window of a box too.
Offline: that the game draws the background is not tested. Standalone: `python tests/test_mod_tiles.py [part of a name]`."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import kit, loot_panel, mod_tiles as T, producer, weapon_mods as M         # noqa: E402
from ds.world.inventory import Bag                                                       # noqa: E402
from tests.support import env, run, start_file                                                       # noqa: E402
from tests.test_lost_gear import go_to, tap                                              # noqa: E402

NO_NUMBER = ("Grip", "String", "Limbs")                  # kinds of part the game's dictionary has no number for: 6 mods go out without
GUN_AND_STONE = ("stone", "rifle_lever_action", "backpack_small", "weapon_mod_bench")


def _said(entity, frame=10_000):
    """{script: its row} of what a thing tells the game."""
    entity.ds_lost(True)                                 # lost alone: a carried thing's update belongs to the body's else
    return {row["script"]: row for row in entity.ds_data(frame).told[2]}


def test_every_mod_and_nothing_else():
    assert len(M.mods()) == 48
    for on in ("0", "1"):
        with env(ALTA_MOD_TILES=on):
            for key in M.mods():
                entity = Bag(())._entity(8014, key, 1)
                said = _said(entity)
                assert (M.MOD in said) == (on == "1"), key
                producer.try_out([Bag(())._entity(8014, key, 1)])
                if on == "1":
                    row = said[M.MOD]
                    assert row["interfaces"] == said[15]["interfaces"] > 0, "the recipe's values: the background is one of them"
                    tags = row["state"]["var_values"].get(M.MOD_TAGS)
                    known = [tag for tag in M.mods()[key]["tags"] if tag not in NO_NUMBER]
                    assert row["state"]["branch_value"] == M.MOD_BITS and len(tags.items if tags else ()) == len(known), key
                    assert [r["id"] for r in said.values()] == [1, 2, 3], key
            for key in GUN_AND_STONE:
                assert M.MOD not in _said(Bag(())._entity(8014, key, 1)), key


def test_the_very_list_when_there_is_nothing_to_add():
    rows = [{"id": 1, "script": 160}, {"id": 2, "script": 15, "interfaces": 7}]
    with env(ALTA_MOD_TILES="0"):
        assert T.with_script("weapon_mod_rifle_scope", 2, rows) is rows
    with env(ALTA_MOD_TILES="1"):
        assert T.with_script("stone", 2, rows) is rows and T.with_script("weapon_mod_rifle_scope", 1, rows) is rows
        once = T.with_script("weapon_mod_rifle_scope", 2, rows)
        assert len(once) == 3 and T.with_script("weapon_mod_rifle_scope", 2, once) is once, "weapon_mods.with_scripts gave it already: not twice"


def _box(on):
    """The owner's box "Kit: riflemods", opened with the start file as it is. -> (tiles, {key: scripts}, the scripts of a mod carried)."""
    from tests.test_waymarks import clean, on as started
    from tests.test_move_player import up
    from tests.test_rejoin import view_call
    with started(**start_file(ALTA_MOD_TILES=on)) as g:
        s = g.server
        g.game.call(*view_call(*up(s.world.player.position)))
        g.play(seconds=3.0)
        g.say("/clearinventory", 1.0)
        assert g.say("/give weapon_mod_rifle_scope", 2.0)
        x, y, z = s.world.player.position
        holds = {key: 1 for key in M.mods() if key.startswith(("weapon_mod_rifle", "weapon_mod_repeater", "weapon_mod_recurve"))}
        assert len(holds) == 24 and all(key in kit.KINDS["riflemods"][1] for key in holds)
        number = s.loot.drop(holds, (x + 900, y, z))
        g.play(seconds=0.5)
        go_to(g, number)
        tap(g)
        g.play(seconds=1.5)
        panel = loot_panel._now
        assert panel.open, g.faults.lines[-5:]
        prod = s.world.producer
        tiles = {stack.key: _said(prod.entities[stack.entity]) for stack in panel.stacks().values() if stack.entity is not None}
        carried = next(row[0] for row in s.world.bag.slots.values() if row[1] == "weapon_mod_rifle_scope")
        mine = _said(prod.entities[carried])
        clean(g)
        return tiles, mine


def test_the_mods_in_an_opened_box():
    before, mine_before = _box("0")
    assert before and not [key for key, said in before.items() if M.MOD in said], "what the owner's run sent"
    after, mine = _box("1")
    print(f"   tiles of 24 mods: {len(before)} without, {len(after)} with it")
    assert after and all(M.MOD in said for said in after.values())
    # the backpack had it before (ALTA_WEAPON_MODS_SHOW=tooltip): the same script under the same number, so nothing changes there
    form = lambda said: [(row["id"], script, row["state"]["branch_value"]) for script, row in said.items()]
    assert M.MOD in mine_before and form(mine) == form(mine_before)
    assert form(after["weapon_mod_rifle_scope"]) == form(mine), "a mod in the box and one in the backpack say the same"


if __name__ == "__main__":
    run(globals())
