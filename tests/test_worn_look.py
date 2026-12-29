"""Worn clothing on the body (ds/world/worn_look.py): what would be sent, and that nothing is without the switch.
No game, no port. Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_worn_look.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import equipment as E, inventory, sim, worn_look as W  # noqa: E402
from tests.support import FakeBag, run  # noqa: E402

BODY = [(0, 976, {"branch_bits": 4, "branch_value": 1}), (5, 450, {"branch_bits": 1, "branch_value": 1})]


def switch(value):
    os.environ.pop("ALTA_WORN_LOOK", None) if value is None else os.environ.__setitem__("ALTA_WORN_LOOK", value)
    os.environ.pop("ALTA_WORN_LOOK_BRANCH", None)
    W.reset()


def dressed(*keys):
    items = E.load_data()
    worn = E.Equipment(FakeBag(keys), items)
    for n in range(len(keys)):
        worn.equip(n)
    return worn


def ready() -> bool:
    """The game's dictionary and the recorded layouts are there (they are data files of this repository)."""
    try:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
        return bool(E.load_data()) and W._shape() is not None
    except Exception:
        return False


def test_off_it_is_the_same_list():
    switch(None)
    worn = dressed("hat_t2") if E.load_data() else None
    assert W.mode() == "" and W.with_worn(BODY, 3, worn) is BODY and W.without_worn(BODY) is BODY
    switch("0")
    assert W.with_worn(BODY, 3, worn) is BODY


def test_on_without_equipment_it_is_unchanged():
    switch("1")
    try:
        E.from_env(None)
        assert W.with_worn(BODY, 3) == BODY
    finally:
        switch(None)


def test_one_copy_of_458_for_each_piece():
    if not ready():
        return
    switch("1")
    try:
        worn = dressed("hat_raccoon_hat", "shirt_t1", "pants_t1")
        out = W.with_worn(BODY, 3, worn)
        assert out[:2] == BODY and len(out) == 5
        added = out[2:]
        assert [row[1] for row in added] == [458] * 3
        numbers = [row[0] for row in added]
        assert numbers == sorted(numbers) and min(numbers) >= W.FIRST_INSTANCE > max(row[0] for row in BODY)
        for _n, _script, state in added:
            assert state["var_type"] == 18 and state["var_members"] == 4 and state["branch_bits"] == 2
            assert state["branch_value"] == 3 and "parent" not in state
            assert isinstance(state["var_values"][W.MMO_3P], inventory.AssetRef) and W.ITEM not in state["var_values"]
        by_item = {row["item"]: row for row in W.plan(worn)}
        hat = next(s for n, _k, s in added if n == W._numbers["hat"][2])
        assert hat["var_values"][W.MMO_3P].netid == by_item["hat_raccoon_hat"]["mesh_3p"] == 3207    # MEASURED, report 09
        assert W.MMO_1P not in hat["var_values"]                              # READ: a hat has no first-person mesh
        shirt = next(s for n, _k, s in added if n == W._numbers["shirt"][2])
        assert isinstance(shirt["var_values"][W.MMO_1P], inventory.AssetRef)
        assert W.with_worn(out, 3, worn) == out                               # again: the same copies, not twice
        assert W.without_worn(out) == BODY
        other = BODY + [(77, W.APPLIER, {})]                                  # a 458 that is not ours is left alone
        assert W.without_worn(other) is other
    finally:
        switch(None)


def test_taking_off_ends_the_copy_and_putting_on_makes_a_new_one():
    if not ready():
        return
    switch("1")
    try:
        worn = dressed("hat_t2", "shirt_t1")
        first = W.with_worn(BODY, 3, worn)
        hat_copy = W._numbers["hat"][2]
        worn.unequip("hat")
        second = W.with_worn(first, 3, worn)
        assert len(second) == 3 and hat_copy not in [row[0] for row in second]
        worn.equip(next(n for n, row in worn.bag.slots.items() if row[1] == "hat_t2"))
        third = W.with_worn(second, 3, worn)
        assert len(third) == 4 and W._numbers["hat"][2] > hat_copy            # a new copy, a new number
        assert [row[0] for row in third[2:]] == sorted(row[0] for row in third[2:])
    finally:
        switch(None)


def test_a_piece_without_a_mesh_number_is_left_out_and_named():
    if not ready():
        return
    switch("1")
    try:
        worn = dressed("hat_mining_hat_01", "pants_t1") if "hat_mining_hat_01" in E.load_data() else None
        if worn is None:
            return
        out = W.with_worn(BODY, 3, worn)
        assert len(out) == 3
        row = next(r for r in W.plan(worn) if r["slot"] == "hat")
        assert row["mesh_3p"] is None and row["why_not"]
        assert "hat_mining_hat_01" in W.answer(worn).split("not drawn:")[1]
    finally:
        switch(None)


def test_tags_only_with_the_word():
    if not ready():
        return
    items = E.load_data()
    key = next((k for k, row in items.items() if row.get("mesh_tag_numbers") and row.get("mesh_3p_number")
                and len(row["mesh_tag_numbers"]) == len(row.get("mesh_tags") or ())), None)
    if key is None:
        return
    try:
        switch("1")
        worn = dressed(key)
        assert W.TAGS not in W.with_worn(BODY, 3, worn)[-1][2]["var_values"]
        switch("tags")
        tags = W.with_worn(BODY, 3, worn)[-1][2]["var_values"][W.TAGS]
        assert isinstance(tags, inventory.ListOf) and len(tags.items) == len(items[key]["mesh_tag_numbers"])
    finally:
        switch(None)


def test_the_game_message_can_be_written_with_it():
    """The copies go through the same writer as every other script of the body, with the recorded kinds of 458."""
    if not ready():
        return
    from ds.world import producer, script_state
    switch("tags")
    try:
        items = E.load_data()
        keys = [k for k in ("hat_raccoon_hat", "shirt_t1", "pants_t1", "boots_t1", "gloves_t3", "coat_t1") if k in items]
        worn = dressed(*keys)
        added = W.with_worn([], 3, worn)
        assert len(added) == len([r for r in W.plan(worn) if r["mesh_3p"] is not None]) >= 5
        for _n, script, state in added:
            assert script_state.fitting_values(state, script) == state["var_values"]      # every value fits its member
        writer = producer.encode_ds_payload(added, 2)
        plain = producer.encode_ds_payload([(n, s, dict(state, var_values={})) for n, s, state in added], 2)
        assert writer.num_bits > plain.num_bits > 0
    finally:
        switch(None)


if __name__ == "__main__":
    run(globals(), end="all passed")
