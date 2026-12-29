"""Every animal that can be skinned has a button when it is dead (ds/world/prompts.py): the small ones and the birds had none.
  python tests/test_prompts_carcass.py"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.world import prompts, sim, spawns  # noqa: E402

CREATURES = json.loads((Path(__file__).parents[1] / "data" / "harvest.json").read_text(encoding="utf-8"))["creatures"]


def test_each_one_has_a_button_and_a_name_the_game_knows():
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    names, none = {x for x in sim.ADIC_RECORDS if isinstance(x, str)}, []
    for key, recipe in spawns.RECIPES.items():
        if recipe.kind != "animal" or not (CREATURES.get(key) or {}).get("table"):
            continue
        found = prompts.kind_of(SimpleNamespace(recipe=key), recipe)
        if found is None:
            none.append(key)
        elif found[0] == "carcass" and found[1] is not None:
            assert found[1][1] in names, (key, found)
    assert not none, none


if __name__ == "__main__":
    test_each_one_has_a_button_and_a_name_the_game_knows()
    print("ok test_each_one_has_a_button_and_a_name_the_game_knows")
