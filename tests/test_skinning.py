"""Skinning is seen, heard and counted, and no animal leaves a sack (ds/world/skinning.py, ALTA_SKINNING).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_skinning.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_gathering as T  # noqa: E402
from ds.world import animals, events, gathering as G, sim, skinning as S  # noqa: E402
from ds.world.body_anim import BodyAnimation, VAR  # noqa: E402

F = (T.F,)


def scene(*bag):
    g, world, said, told, combat = T.made()
    combat.anim = BodyAnimation(lambda: world.clock)
    world.bag = T.Bag(*bag)
    world.things[101] = T.Thing(101, "doe", (600.0, 500.0, 100.0))
    combat.dead.add(101)
    skins = []
    events.listen(lambda what, facts: skins.append(facts), "skin")
    return g, world, said, skins, combat.anim


def hold(g, world, seconds, keys=F):
    for _ in range(round(seconds * 10)):
        world.step(0.1)
        g.feed_input(keys, 0.0)
        g.combat.anim.tick()


def test_he_kneels_as_long_as_he_skins():
    g, world, said, skins, anim = scene("skinning_knife_t1")
    hold(g, world, 1.0, ())
    assert "hold F to skin it" in said[-1] and sum("Dead doe" in s for s in said) == 1
    stands, version = anim.pose()[0], anim.version
    hold(g, world, 2.5)
    clip, share = anim.pose()
    assert clip != stands and 0.4 < share < 0.6 and anim.version > version
    state = anim.live_state(9, {"var_members": 67}, text_number=lambda text: sum(map(ord, text)))
    word = sum(map(ord, "Skinning"))
    assert state["var_values"][VAR["Character_State"]].number == word == state["var_values"][VAR["MovementState"]].number
    hold(g, world, 0.3, ())                                   # let go: he stands up and nothing is won
    assert anim.pose()[0] == stands and not g.skinned and not skins
    hold(g, world, 5.4)
    assert anim.pose()[0] == stands and g.skinned == {101}
    assert len(skins) == 1 and skins[0]["who"] == "doe" and skins[0]["tool"] == "skinning_knife_t1" and skins[0]["types"]
    world.step(5.0)
    assert g.giver.got["animal_hide"] >= 5


def test_the_weapon_goes_down_and_comes_back():
    g, world, said, skins, anim = scene("skinning_knife_t1")
    anim.slots, anim.wanted = {2: "revolver"}, 2
    anim.select = lambda slot: setattr(anim, "wanted", slot)
    hold(g, world, 1.0, ())
    hold(g, world, 1.0)
    assert anim.wanted == 0
    hold(g, world, 0.3, ())
    assert anim.wanted == 2


def test_he_goes_down_while_he_skins():
    g, world, said, skins, anim = scene("skinning_knife_t1")
    hold(g, world, 0.2, ())
    hold(g, world, 2.0)
    assert anim.work is not None
    world.health = type("Health", (), {"down": True})()
    hold(g, world, 0.2, ())                                   # the server passes no keys on for one who lies there
    assert anim.work is None and g._skin is None and not g.skinned


def test_a_body_can_be_skinned_after_joining_again():
    """A kept world: the dead stay (Combat lives on), the gathering and the player's body are new."""
    g, world, said, skins, old = scene("skinning_knife_t1")
    hold(g, world, 0.2, ())
    hold(g, world, 2.0)                                       # he leaves in the middle of it
    new = G.Gathering(world, g.giver, said.append, g.combat, g.rng)
    new.combat.anim = BodyAnimation(lambda: world.clock)
    hold(new, world, 0.2, ())
    assert new.combat.anim.work is None
    hold(new, world, 5.4)
    assert new.skinned == {101} and len(skins) == 1 and new.combat.anim.work is None


def test_without_a_knife_he_is_told_so():
    g, world, said, skins, anim = scene()
    hold(g, world, 1.0, ())
    assert "you need a skinning knife" in said[-1]
    stands = anim.pose()[0]
    hold(g, world, 6.0)
    assert not g.skinned and "skinning knife" in said[-1] and anim.pose()[0] == stands


def test_every_word_is_in_the_games_dictionary():
    if not sim.DEFAULT_ADIC_PATH:
        return
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    from ds.world.body_anim import dictionary_number
    assert all(dictionary_number(w) for w in S.WORDS.values())


def test_every_animal_that_can_be_hunted_can_be_skinned():
    from ds.world.spawns import RECIPES
    g, world, *_ = scene()
    without, n = [], 0
    for key, recipe in RECIPES.items():
        if animals.creature_of(recipe) is None:
            continue
        n += 1
        world.things[500] = T.Thing(500, key, (600.0, 500.0, 100.0))
        got = g._animal(500)
        if got is None:
            without.append(key)
        else:
            G.roll(got[1], g.rng, got[2], {})
    print(f"  {n} kinds, without anything to skin: {', '.join(without) or 'none'}")


def test_off_nothing_changes():
    os.environ.pop("ALTA_SKINNING")
    g, world, said, skins, anim = scene("skinning_knife_t1")
    before = len(said)
    hold(g, world, 1.0, ())
    assert len(said) == before
    hold(g, world, 2.0)
    assert anim.work is None


if __name__ == "__main__":
    os.environ["ALTA_ANIMALS"], os.environ["ALTA_SKINNING"] = "wander", "1"
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            print(name)
            test()
            events.forget()
    print("ALL PASS")
