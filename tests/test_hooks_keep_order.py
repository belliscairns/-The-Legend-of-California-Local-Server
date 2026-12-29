"""What the joined parts do to a shot, a hit, a swing and a right click, and in which order: written down from the server
as it was BEFORE the hook lists (swarm 11, 24 December 2026), and the same after them.

Every test starts a whole server with the switches on (tests/test_trade_play.py Started), does one thing and compares what
happened, step by step, with the list below it. The lists were MEASURED with the functions still replaced by hand
(gameplay.py, equipment.py, survival.py, gathering.py, stations.py, throwing.py, fishing.py as they stood in
emulator_out/swarm11/base). Nothing here looks at HOW the parts are joined, only at what they do: so the same file runs on
both. To run it on another copy of the server: HOOKS_TREE=<folder with ds and tests> python tests/test_hooks_keep_order.py

Standalone: `python tests/test_hooks_keep_order.py [test_name ...]`."""
import contextlib
import os
import sys

sys.path.insert(0, os.environ.get("HOOKS_TREE") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat as C, equipment as E, events, gameplay, gathering, item_moves, progression  # noqa: E402
from ds.world import sound, stations, survival, throwing, weapons  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

ALL = {"ALTA_SURVIVAL": "1", "ALTA_EQUIPMENT": "1", "ALTA_DURABILITY": "1", "ALTA_HORSES": "1", "ALTA_MOUNTS": "1",
       "ALTA_COMBAT": "1", "ALTA_COMBAT_ANIMALS": "1", "ALTA_TRADE": "1", "ALTA_BLOWS": "1", "ALTA_GATHER": "1",
       "ALTA_THROW": "1", "ALTA_STATIONS": "1", "ALTA_DIG": "1"}
RIFLE, WOLF, BANDIT = "rifle_lever_action", "wolf_tier1", "pistol_tier2"


def fresh():
    progression._last, progression._kept = None, {}
    gameplay._last, gameplay._kept = None, {}
    events.forget()


@contextlib.contextmanager
def watched(seen: list):
    """Every step a joined part takes is written into `seen`, by the functions UNDER the wrappers (they are asked by name
    each time, so it does not matter how the wrappers were hung up)."""
    old = (gameplay.Gameplay._wear, C.Combat._fire, survival.Survival.damage_multi, E.damage_dealt, sound.struck, sound.swing,
           gathering.Gathering.blow, stations.Digging.blow, throwing.Throwing.throw_held, E.Equipment.handles, weapons.weapon_of)

    def wear(self, key, kind, amount=1.0):
        seen.append(("wear", key, kind, getattr(self.survival, "_attack", None)))
        return old[0](self, key, kind, amount)

    def fire(self, key, aiming, in_air):
        seen.append(("the shot", key, aiming, in_air))
        return old[1](self, key, aiming, in_air)

    def multi(self, animal=False, head=False):
        seen.append(("meal", animal, head))
        return old[2](self, animal, head)

    def dealt(damage, kind="", unaware=False):
        seen.append(("worn", round(damage, 3), kind))
        return old[3](damage, kind, unaware)

    def struck(world, thing, weapon, part, dead):
        seen.append(("the hit", thing.key, round(part * 1000)))
        return old[4](world, thing, weapon, part, dead)

    def swing(world, how):
        seen.append(("the blow", how))
        return old[5](world, how)

    def gather_blow(self, how):
        seen.append(("gathering", how))
        return old[6](self, how)

    def dig_blow(self, how):
        seen.append(("digging", how))
        return old[7](self, how)

    def throw_held(self, how):
        seen.append(("thrown?", how))
        return True                                      # it is thrown: the swing ends here

    def handles(self, key):
        seen.append(("to wear?", key))
        return old[9](self, key)

    def weapon_of(item):
        seen.append(("a weapon?", item))
        return old[10](item)

    gameplay.Gameplay._wear, C.Combat._fire, survival.Survival.damage_multi, E.damage_dealt = wear, fire, multi, dealt
    sound.struck, sound.swing, gathering.Gathering.blow, stations.Digging.blow = struck, swing, gather_blow, dig_blow
    throwing.Throwing.throw_held, E.Equipment.handles, weapons.weapon_of = throw_held, handles, weapon_of
    try:
        yield seen
    finally:
        (gameplay.Gameplay._wear, C.Combat._fire, survival.Survival.damage_multi, E.damage_dealt, sound.struck, sound.swing,
         gathering.Gathering.blow, stations.Digging.blow, throwing.Throwing.throw_held, E.Equipment.handles,
         weapons.weapon_of) = old


def number_of(s, key):
    return next(n for n, t in s.world.things.items() if t.key == key)


def same(got, wanted, what):
    assert got == wanted, f"{what}:\n  now    {got}\n  before {wanted}"


def test_a_shot_meal_first_then_the_wear_then_the_shot():
    fresh()
    with Started(**ALL) as g, watched([]) as seen:
        s = g.server
        assert s.body_anim.on_shot is not None and not g.faults.lines, g.faults.lines
        s.body_anim.on_shot(RIFLE, True, False)          # what weapons.py calls at a shot
        same(seen, [("wear", RIFLE, "shot", ("shot", True)), ("the shot", RIFLE, True, False)], "a shot from the weapon")
        del seen[:]
        assert s.combat.fire(RIFLE) is None              # by its name: the same way, and not aimed
        same(seen, [("wear", RIFLE, "shot", ("shot", False)), ("the shot", RIFLE, False, False)], "combat.fire by its name")
        del seen[:]
        s.combat.fire(RIFLE, aiming=True, in_air=True)
        same(seen, [("wear", RIFLE, "shot", ("shot", True)), ("the shot", RIFLE, True, True)], "combat.fire with names")
        del seen[:]
        s.gameplay._wear = lambda key, kind, amount=1.0: seen.append(("broken", key)) or False
        assert s.body_anim.on_shot(RIFLE, False, False) is None
        same(seen, [("broken", RIFLE)], "a broken gun does not fire")
        assert s.survival._attack == ("shot", False), "the meal heard of the shot before the wear stopped it"
        assert not g.faults.lines, g.faults.lines
    print("a shot: the meal notes it, then the gun wears (a broken one stops here), then the shot: OK")


def test_a_hit_meal_then_worn_stats_then_the_own_animal_then_the_hit():
    fresh()
    with Started(**ALL) as g, watched([]) as seen:
        s = g.server
        wolf, man = number_of(s, WOLF), number_of(s, BANDIT)
        full = s.combat.full_health(s.world.things[wolf])
        assert s.combat.strike(wolf, 10.0) is True
        same(seen, [("worn", 10.0, "animal"), ("the hit", WOLF, round(10.0 / full * 1000))], "no meal: the worn stats, the hit")
        assert s.world.things[wolf].health == full - 10.0
        del seen[:]
        s.survival.on_eaten("cooked_meal_pemmican", 1)   # +15 % to animals
        assert s.combat.strike(wolf, 10.0) is True
        same(seen, [("meal", True, False), ("worn", 11.5, "animal"), ("the hit", WOLF, round(11.5 / full * 1000))],
             "with a meal: the meal first, the worn stats get what it made of it")
        del seen[:]
        assert s.combat.strike(man, 10.0, True) is True and s.combat.strike(man, 10.0, head=True) is True
        whole = s.combat.full_health(s.world.things[man])
        same(seen, [("meal", False, True), ("worn", 10.0, "humanoid"), ("the hit", BANDIT, round(10.0 / whole * 1000)),
                    ("meal", False, True), ("worn", 10.0, "humanoid"), ("the hit", BANDIT, round(10.0 / whole * 1000))],
             "a hit in the head, said by place and by name")
        del seen[:]
        # The order shows at the edge: 90,000 is under the 100,000 of the chat's /kill, the meal makes 103,500 of it, and
        # the worn stats, which come AFTER the meal, leave it alone.
        s.world.things[wolf].health = None
        assert s.combat.strike(wolf, 90_000.0) is True
        same(seen, [("meal", True, False), ("the hit", WOLF, round(103_500.0 / full * 1000))], "90,000 with a meal")
        del seen[:]
        assert s.combat.strike(wolf, 5.0) is False and s.combat.strike(man, 0.0) is False and s.combat.strike(999_999, 5.0) is False
        same(seen, [("meal", True, False), ("worn", 5.75, "animal"), ("meal", False, False), ("meal", False, False)],
             "a dead one, no damage, nobody: False, and who was asked on the way")
        del seen[:]
        # the own animal: the meal counts, the worn stats do not, and it is hurt in horses.py, never struck
        s.stable.near_keeper = None
        g.say("/money =100")
        assert "bought" in g.say("/horse buy mule").lower()
        mule, hurt = s.stable.number, []
        s.stable.hurt = hurt.append
        del seen[:]
        assert s.combat.strike(mule, 30.0) is True and s.combat.strike(mule, 0.0) is False
        same((seen, hurt), ([("meal", True, False), ("meal", True, False)], [34.5]), "a hit on the own animal")
        assert not g.faults.lines, g.faults.lines
    print("a hit: the meal, then the worn damage stats, then the own animal is taken out, then the hit itself: OK")


def test_a_swing_the_throw_first_then_the_blow_the_gathering_and_the_digging():
    fresh()
    with Started(**ALL) as g, watched([]) as seen:
        s = g.server
        anim = s.body_anim
        assert anim.on_blow is not None and s.gather is not None and s.throwing is not None
        assert stations.of(s.trade).dig is not None
        before = s.survival._attack
        anim.on_blow("axe")                              # what weapons.py calls when a swing begins
        same(seen, [("the blow", "axe"), ("gathering", "axe"), ("digging", "axe")], "a swing with the axe")
        del seen[:]
        anim.on_blow("fists")
        same(seen, [("the blow", "fists"), ("gathering", "fists"), ("digging", "fists")], "a swing with the fists")
        # FOUND while writing this down, and kept as it is: the swing that the weapons begin never passes the meal's
        # "it was a blow" (survival.py meal_blow hangs on combat.blow, and the animation was given the blow before that).
        same(s.survival._attack, before, "the meal does not hear of a swing the weapons begin (a fault of before, kept)")
        del seen[:]
        s.combat.blow("axe")                             # by its name it does
        same((seen, s.survival._attack), ([("the blow", "axe")], ("blow", False)), "combat.blow by its name")
        del seen[:]
        s.throwing._held = frozenset({throwing.AIM})     # the aim button is held: the spear is thrown, not stabbed with
        anim.on_blow("spear")
        same(seen, [("thrown?", "spear"), ("digging", "spear")],
             "a thrown spear: no blow, no gathering; the digging still hears of the swing")
        del seen[:]
        anim.on_blow("axe")                              # the aim held, but an axe is not thrown this way
        same(seen, [("the blow", "axe"), ("gathering", "axe"), ("digging", "axe")], "the axe with the aim held")
        assert not g.faults.lines, g.faults.lines
    print("a swing: a held spear is thrown and ends it; else the blow, then the gathering; the digging always, last: OK")


def _right_clicks(s, seen):
    """A right click on four kinds of things, by ItemMoves.on_equip: (what it gave or said, who was asked)."""
    out = {}
    bag = s.world.bag
    for key in ("tomahawk_t1", "hat_t2", "rifle_repeater", "stone"):
        at = next((n for n, row in bag.slots.items() if row[1] == key), None)
        assert at is not None, (key, {n: r[1] for n, r in bag.slots.items()})
        del seen[:]
        try:
            said = s.item_moves.on_equip(key, bag.slots[at][0], at)
        except item_moves.Refused as ex:
            said = "refused: " + str(ex)
        out[key] = (said, list(seen))
    return out


RIGHT_CLICKS = {
    "tomahawk_t1": (False, []),                                                        # thrown things first: nobody else is asked
    "hat_t2": (True, [("to wear?", "hat_t2")]),                                        # then what is worn
    "rifle_repeater": (True, [("to wear?", "rifle_repeater"), ("a weapon?", "rifle_repeater")]),      # then the weapons
    "stone": ("refused: stone cannot be put on or taken in the hand yet", [("to wear?", "stone"), ("a weapon?", "stone")]),
}


def test_a_right_click_thrown_things_then_clothing_then_weapons():
    fresh()
    with Started(**ALL) as g, watched([]) as seen:
        s = g.server
        g.say("/give tomahawk_t1 2", 1.0)
        got = _right_clicks(s, seen)
        same(got, RIGHT_CLICKS, "a right click, without the fishing")
        assert s.throwing.aux == "tomahawk_t1" and s.equipment.wearing("hat") and "rifle_repeater" in s.body_anim.slots.values()
        assert not g.faults.lines, g.faults.lines
    fresh()
    with Started(**ALL, ALTA_FISHING="1") as g, watched([]) as seen:      # fishing.py makes the weapons' part anew (the poles)
        s = g.server
        assert s.fishing is not None
        g.say("/give tomahawk_t1 2", 1.0)
        got = _right_clicks(s, seen)
        same(got, RIGHT_CLICKS, "a right click, with the fishing")
        assert s.throwing.aux == "tomahawk_t1" and s.equipment.wearing("hat") and "rifle_repeater" in s.body_anim.slots.values()
        assert not g.faults.lines, g.faults.lines
    fresh()
    with Started(ALTA_TRADE="1") as g, watched([]) as seen:               # nothing joined: the weapons alone
        s = g.server
        del seen[:]
        at = next(n for n, row in s.world.bag.slots.items() if row[1] == "hat_t2")
        try:
            said = s.item_moves.on_equip("hat_t2", s.world.bag.slots[at][0], at)
        except item_moves.Refused as ex:
            said = "refused: " + str(ex)
        same((said, seen), ("refused: hat_t2 cannot be put on or taken in the hand yet", [("a weapon?", "hat_t2")]),
             "a hat with no clothing on the server")
    print("a right click: what is thrown, then what is worn, then the weapons; with the fishing's new weapons part too: OK")


def test_a_right_click_on_bait_is_the_fishings():
    fresh()
    with Started(**ALL, ALTA_FISHING="1") as g:
        s = g.server
        from ds.world import fishing
        bait = sorted(fishing.data()["bait"])[0]
        g.say(f"/give {bait} 3", 1.0)
        bag = s.world.bag
        at = next(n for n, row in bag.slots.items() if row[1] == bait)
        hat = next(n for n, row in bag.slots.items() if row[1] == "hat_t2")
        assert s.item_moves.use(bag, at) is None and s.fishing.bait == bait, (s.fishing.bait, bait)
        assert s.item_moves.use(bag, hat) == "equipped" and s.equipment.wearing("hat")
        assert not g.faults.lines, g.faults.lines
    print("a right click on bait baits the hook, anything else is used as before: OK")


def test_a_second_join_on_the_same_fight_wraps_nothing_twice():
    fresh()
    with Started(**ALL) as g, watched([]) as seen:
        s = g.server
        first = s.gameplay
        again = s.gameplay = gameplay.from_env(s)        # as tests/test_gameplay.py: the player left and came in again
        g.play(seconds=1.0)
        assert again is not first
        wolf = number_of(s, WOLF)
        full = s.combat.full_health(s.world.things[wolf])
        del seen[:]
        s.body_anim.on_shot(RIFLE, True, False)
        # One wear, one shot. The wear is asked of the Gameplay that hung itself on this Combat first (its own Survival
        # heard of no shot: ("", False)); the meal that hears is the newest (combat._meal_owner). Without a kept world the
        # server makes a new Combat at every join, so two Gameplays on one Combat are met in tests only.
        same(seen, [("wear", RIFLE, "shot", ("", False)), ("the shot", RIFLE, True, False)], "a shot after a second join")
        assert s.survival is again.survival and s.survival._attack == ("shot", True)
        del seen[:]
        s.survival.on_eaten("cooked_meal_pemmican", 1)
        assert s.combat.strike(wolf, 10.0) is True
        same(seen, [("meal", True, False), ("worn", 11.5, "animal"), ("the hit", WOLF, round(11.5 / full * 1000))],
             "a hit after a second join")
        assert not g.faults.lines, g.faults.lines
    print("a second join of the gameplay on the same fight: every part once, in the same order: OK")


def test_in_a_kept_world_the_second_game_meets_the_same_order():
    """ALTA_WORLD_START=1: the Combat lives through the joins with what was hung on it; the weapons, the gathering, the
    throwing and the gameplay are this join's. The same steps for the first game and for the one after it."""
    from tests.test_rejoin import Clock
    from tests.test_world_start import One
    fresh()
    kept = dict(os.environ)
    try:
        with Clock() as clock, watched([]) as seen:
            v = One("hooks", clock, **{k: w for k, w in ALL.items() if k != "ALTA_HORSES" and k != "ALTA_MOUNTS"},
                    ALTA_WORLD_START="1", ALTA_SPAWNS="vendor_outpost+@650,450,0|wolf_tier1+@1900,-1500,0")
            v.join()
            s = v.s
            fight = s.combat
            for turn in (1, 2):
                assert s.combat is fight and s.keep_world and s.gameplay is not None and s.throwing is not None
                wolf = number_of(s, WOLF)
                s.world.things[wolf].health = None
                full = fight.full_health(s.world.things[wolf])
                del seen[:]
                s.body_anim.on_shot(RIFLE, True, False)
                same(seen, [("wear", RIFLE, "shot", ("shot", True)), ("the shot", RIFLE, True, False)], f"join {turn}: a shot")
                del seen[:]
                assert fight.strike(wolf, 10.0) is True
                same(seen, [("worn", 10.0, "animal"), ("the hit", WOLF, round(10.0 / full * 1000))], f"join {turn}: a hit")
                del seen[:]
                s.body_anim.on_blow("axe")
                same(seen, [("the blow", "axe"), ("gathering", "axe"), ("digging", "axe")], f"join {turn}: a swing")
                same(s.survival._attack, ("shot", True), f"join {turn}: the meal does not hear of the swing (as before)")
                del seen[:]
                s.throwing._held = frozenset({throwing.AIM})
                s.body_anim.on_blow("spear")
                same(seen, [("thrown?", "spear"), ("digging", "spear")], f"join {turn}: a thrown spear")
                at = next(n for n, row in s.world.bag.slots.items() if row[1] == "hat_t2")
                del seen[:]
                assert s.item_moves.on_equip("hat_t2", s.world.bag.slots[at][0], at) is True
                same(seen, [("to wear?", "hat_t2")], f"join {turn}: a right click on a hat")
                assert s.world_errors == 0 and not s.errors, (turn, s.world_errors, s.errors)
                if turn == 1:
                    s._command("/unequip hat")
                    v.play(None, 1.0)
                    v.leave()
                    v.join()
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)
    print("a kept world: the first game and the second meet every part once, in the same order: OK")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    only = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not only or name in only):
            test()
    fresh()
