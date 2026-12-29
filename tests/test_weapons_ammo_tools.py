"""The holes of 23 December 2026 in weapons, ammunition and tools (holes-weapons-ammo-tools.md): the rows that were missing,
every tier of axe and pickaxe, kinds of ammunition (ALTA_AMMO), wear by blows and the bow's pull (ALTA_BOW_PULL).
Standalone: `python tests/test_weapons_ammo_tools.py`."""
import json
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import combat, durability, events, item_catalog, weapons  # noqa: E402
from ds.world.body_anim import FIRE  # noqa: E402
from ds.world.weapons import AIM, RELOAD  # noqa: E402
from tests import test_combat as TC  # noqa: E402
from tests.test_weapons import MORE, _armed, _press, _Settings, _wait  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
OWN_MESH = {"recurve_bow", "powder_pistol", "powder_rifle", "pistol_great_bison_unique", "axe_t2", "axe_t4", "pickaxe_t2",
            "pickaxe_t3", "pickaxe_t4"}
STAND_IN = {"spear_white_stag_unique", "axe_t3", "axe_legendary_one_shot", "pickaxe_legendary_thrown"}


def _bag(*stacks):
    """A backpack as the weapons see it: slot -> (item number, key, count)."""
    return SimpleNamespace(slots={n: (61 + n, key, float(count)) for n, (key, count) in enumerate(stacks)},
                           locked=set(), live={}, in_hands=tuple)


def _gun(key, *stacks, **env):
    """(clock, animation, backpack) with this gun in the hand and ALTA_AMMO on."""
    with _Settings(**{"ALTA_AMMO": "1", **env}):
        c, a = _armed({weapons.WEAPONS[key].slots[0]: key}, items=True)
    bag = _bag(*stacks)
    weapons.wire(a, bag, a.__dict__.setdefault("said", []).append)
    return c, a, bag


def _stack(a, entity=43, key="pistol_single_action"):
    """(the item the gun's loaded stack names, how many rounds it says)"""
    from ds.world.inventory import _STACK
    values = a.item_instances(entity, key, 3)[0]["state"]["var_values"][0].value.values
    return values[_STACK.index("Entity")].entity_id, values[_STACK.index("Count")]


def _count(bag, key):
    return sum(count for _e, k, count in bag.slots.values() if k == key)


# --- (1) the five rows, by the game's numbers -------------------------------------------------------------------------
def test_the_new_rows_have_the_games_numbers():
    rows = item_catalog.rows()                                  # made from the game's recipes (data/item_catalog.json)
    for key, kinds in weapons.FITS.items():
        row, w, shot = rows[key], weapons.WEAPONS[key], combat.SHOTS[key]
        factor, pellets = combat.MULTI[key]
        assert tuple(row["ammo"]) == kinds, key
        assert (w.rounds, factor) == (row["magazine"], row["damage_multi"]), key
        assert "shots_per_second" not in row or w.rate == row["shots_per_second"], key
        assert abs(shot.damage - weapons.AMMO[kinds[0]] * factor / pellets) < 1e-9, key
        assert pellets == (sum(n for n, _ in shot.rings) or 1), key
    assert all(weapons.AMMO[k] == rows[k]["damage"] for k in weapons.AMMO)
    assert set(weapons.FITS) == set(combat.SHOTS) == set(combat.MULTI) == {k for k, w in weapons.WEAPONS.items() if w.rounds}
    # The table of the audit (items-weapons-ammo-mods.md): damage, shots a second, rounds, range in metres.
    for key, damage, rate, rounds, metres in (("recurve_bow", 44.0, 2.0, 1, 75), ("powder_pistol", 110.0, None, 1, 25),
                                               ("powder_rifle", 137.5, None, 1, 45),
                                               ("pistol_great_bison_unique", 87.5, 1.0, 6, 25)):
        w, shot = weapons.WEAPONS[key], combat.SHOTS[key]
        assert (round(shot.damage, 6), w.rounds, shot.near / 100) == (damage, rounds, metres), key
        assert rate is None or w.rate == rate, key
    assert combat.BLOWS["spear_white_stag_unique"].damage == 250.0
    spear, hart = combat.BLOWS["spear"], combat.BLOWS["spear_white_stag_unique"]
    assert (hart.reach, hart.half, hart.opens, hart.lasts) == (spear.reach, spear.half, spear.opens, spear.lasts)
    for key in weapons.NEW:                                     # each is the item with the recipe's own Guid
        assert weapons.weapon_of(weapons.item_of(key)) == key, key
        assert weapons.WEAPONS[key].asset.rsplit("/", 1)[1].lower().replace("_", "") in (
            rows[key]["asset"].lower().replace("_", "")), key


def test_the_flintlock_reloads_in_four_stages_as_one():
    with _Settings(**MORE):
        c, a = _armed({3: "powder_pistol"})
        _press(a, FIRE)
        assert a.rounds[3] == 0 and a.shots == 1
        _wait(c, a, 1.2)
        _press(a, RELOAD)
        _wait(c, a, 0.7 + 8.0)                                   # the intro and nearly all four stages
        assert a.rounds[3] == 0 and a.reload == "ReloadLoop"
        _wait(c, a, 0.2)
        assert a.rounds[3] == 1 and a.reload == "ReloadOutro"
        _wait(c, a, 0.5)
        assert not a.reload


# --- (2) tools ----------------------------------------------------------------------------------------------------------
def test_new_rows_are_off_until_switched_on():
    assert weapons.NEW == OWN_MESH | STAND_IN
    for key in weapons.NEW:
        assert "ALTA_WEAPON_MORE" in weapons.why_not(key), key
    with _Settings(ALTA_WEAPON_MORE="1"):
        assert {k for k in weapons.NEW if not weapons.why_not(k)} == OWN_MESH
        for key in STAND_IN:
            assert "no number" in weapons.why_not(key) and "ALTA_WEAPON_STAND_IN" in weapons.why_not(key), key
            assert weapons.shown_mesh(weapons.WEAPONS[key]) is None
    with _Settings(**MORE):
        for key in STAND_IN:
            w = weapons.WEAPONS[key]
            assert weapons.shown_mesh(w) == w.stand_in and weapons.asset_number(w.stand_in), key
            _c, a = _armed({w.slots[0]: key})
            state = a.with_hand([(5, 976, {})], 3)[-1][2]
            assert state["var_values"][9].netid == weapons.asset_number(w.stand_in), key
        for key in OWN_MESH:
            w = weapons.WEAPONS[key]
            _c, a = _armed({w.slots[0]: key})
            assert a.with_hand([(5, 976, {})], 3)[-1][2]["var_values"][9].netid == weapons.asset_number(w.mesh), key


def test_a_better_axe_from_the_backpack():
    from ds.world.item_moves import Refused
    c, a = _armed({}, items=True)
    bag = _bag(("axe_t2", 1), ("pickaxe_t4", 1), ("axe_t1", 1))
    take = weapons.equipper(a, bag, 3)
    try:
        take("axe_t2", 61, 0)
        raise AssertionError("it is switched off")
    except Refused as ex:
        assert "ALTA_WEAPON_MORE" in str(ex)
    assert bag.slots[0] == (61, "axe_t2", 1.0) and a.slots == {}
    with _Settings(**MORE):
        assert take("axe_t2", 61, 0) and take("pickaxe_t4", 62, 1)
        _wait(c, a, 2.0)
        assert a.slots == {4: "axe_t2", 5: "pickaxe_t4"} and a.held.word == "Pickaxe" and bag.slots == {2: (63, "axe_t1", 1.0)}
        heard = []
        a.on_blow = heard.append
        _press(a, FIRE)
        assert heard == ["pickaxe_t4"] and a._hand_state()[1] == "AttackWindup"
        assert take("axe_t1", 63, 2) and a.slots[4] == "axe" and bag.slots == {2: (61, "axe_t2", 1.0)}, "the two change places"


def test_the_whole_server_with_the_new_rows():
    """Through the real messages: each new thing is taken from the backpack into the hand, swung or shot, and written."""
    from tests.test_clicks import play
    from tests.test_weapons import _run
    things = ("recurve_bow", "powder_pistol", "pickaxe_t3", "axe_legendary_one_shot", "pistol_great_bison_unique",
              "pickaxe_legendary_thrown", "spear_white_stag_unique", "powder_rifle", "axe_t4")

    def act(server, game, clock):
        bag, moves, anim = server.world.bag, server.item_moves, server.body_anim
        play(server, game, clock, seconds=0.3)
        for key in things:
            at = next(n for n, row in bag.slots.items() if row[1] == key)
            number = bag.slots[at][0]
            assert moves._try("PrimaryAction", lambda at=at: moves.use(bag, at)), key
            play(server, game, clock, seconds=1.5)
            assert anim.held is weapons.WEAPONS[key] and anim.ready, key
            shots = anim.shots
            play(server, game, clock, [FIRE])
            play(server, game, clock, seconds=0.5)
            assert anim.shots == shots + 1, key
            root = bag.live[number]()[0]
            assert root["script"] == weapons.asset_script(weapons.WEAPONS[key].recipe), key
    _server, sent = _run({"ALTA_BAG": ",".join(f"{k}*1" for k in things), **MORE}, act)
    assert sent[-1][-1][1] == 450, "the last of them is in the hand"


def test_what_each_tool_can_do():
    strength = weapons.tool_strength
    assert [strength(f"axe_t{t}").strength for t in (1, 2, 3, 4)] == [30.0, 50.0, 75.0, 100.0]
    assert [strength(f"pickaxe_t{t}").strength for t in (1, 2, 3, 4)] == [1.0, 3.0, 9.0, 27.0]
    assert [strength(f"pickaxe_t{t}").shown for t in (1, 2, 3, 4)] == [5.0, 15.0, 45.0, 135.0]
    assert [strength(f"pickaxe_t{t}").damage for t in (1, 2, 3, 4)] == [1.0, 1.5, 3.0, 4.0]
    fell, berg = strength("axe_legendary_one_shot"), strength("pickaxe_legendary_thrown")
    assert (fell.strength, fell.tier, fell.stats["Lumberjacking_LogYield"], fell.stats["Lumberjacking_OneShot"]) == (120.0, 4, 0.25, 0.25)
    assert (berg.strength, berg.shown, berg.damage, berg.durability, berg.stats["MiningSize"]) == (30.0, 150.0, 3.0, 800.0, 1.2)
    assert strength("axe") is strength("axe_t1") and strength("pickaxe") is strength("pickaxe_t1") and strength(" Axe_T3 ").tier == 3
    assert strength("stone") is None and strength("") is None and strength(None) is None
    knife, butcher = strength("skinning_knife_t4"), strength("skinning_knife_butcher_unique")
    assert knife.kind == "knife" and knife.stats["Skinning_IncreasedSpecialtyMeat"] == 4.0 and strength("skinning_knife_t1").stats == {}
    assert "Skinning_IncreasedSpecialtyMeat" not in butcher.stats and butcher.stats["Skinning_AlwaysDropsSpecialtyMeat"] == 1.0
    # Against the server's other copies of the game's numbers.
    with open(os.path.join(DATA, "gathering.json"), encoding="utf-8") as f:
        made = json.load(f)["tools"]
    for key in ("axe", "axe_t2", "axe_t3", "axe_t4", "pickaxe", "pickaxe_t2", "pickaxe_t3", "pickaxe_t4"):
        row = weapons.tool_row(key)
        assert (row["tier"], row["damage"], row["stats"], row["dcr"]) == (
            made[key]["tier"], made[key]["damage"], made[key]["stats"], made[key]["dcr"]), key
    assert weapons.tool_row("axe_legendary_one_shot")["damage"] == 120.0 and weapons.tool_row("spear") is None
    worn = durability.load_data()
    for key, tool in weapons.TOOLS.items():
        assert tool.durability == worn[key]["max"], key
        if tool.kind != "knife":
            how = next(k for k in weapons.WEAPONS if weapons.item_of(k) == key)
            assert combat.BLOWS[how].damage == tool.melee, key
            assert (combat.BLOWS[how].reach, combat.BLOWS[how].half) == (150.0, 30.0), key


# --- (3) ammunition -----------------------------------------------------------------------------------------------------
def test_without_the_switch_a_reload_costs_nothing():
    c, a = _armed(items=True)
    bag = _bag(("ammo_pistol_tier3", 4))
    weapons.wire(a, bag)
    for _ in range(3):
        _press(a, FIRE)
        _wait(c, a, 1.0)
    _press(a, RELOAD)
    _wait(c, a, 6.0)
    assert a.rounds[3] == 6 and bag.slots == {0: (61, "ammo_pistol_tier3", 4.0)} and a.fired_ammo == "" and a.loaded == {}
    assert _stack(a) == (0, 6.0)


def test_a_reload_takes_rounds_out_of_the_backpack():
    c, a, bag = _gun("pistol_single_action", ("stone", 3), ("ammo_pistol_tier2", 2), ("ammo_pistol_tier3", 2))
    assert a.rounds[3] == 6 and a.loaded == {3: "ammo_pistol_tier2"}, "named at the start: loaded with the cheapest kind"
    told = []
    hear = lambda what, facts: told.append(facts)               # noqa: E731
    events.listen(hear, "reload")
    for _ in range(6):
        _press(a, FIRE)
        _wait(c, a, 1.0)
        assert a.fired_ammo == "ammo_pistol_tier2"
    assert a.rounds[3] == 0 and a.loaded == {}
    _press(a, RELOAD)
    _wait(c, a, 8.0)
    # empty, so the best kind that is there goes in: two copper bullets, and no bullets of another kind on top of them
    assert a.rounds[3] == 2 and a.loaded == {3: "ammo_pistol_tier3"} and not a.reload
    assert _count(bag, "ammo_pistol_tier3") == 0 and _count(bag, "ammo_pistol_tier2") == 2 and _count(bag, "stone") == 3
    assert told == [{"weapon": "pistol_single_action", "ammo": "ammo_pistol_tier3", "rounds": n} for n in (1, 2)], told
    events.forget(hear)
    _press(a, RELOAD)
    assert not a.reload and "still holds 2" in a.said[-1], a.said
    for _ in range(2):
        _press(a, FIRE)
        _wait(c, a, 1.0)
        assert a.fired_ammo == "ammo_pistol_tier3"
    _press(a, RELOAD)
    _wait(c, a, 8.0)
    assert a.rounds[3] == 2 and a.loaded == {3: "ammo_pistol_tier2"} and bag.slots == {0: (61, "stone", 3.0)}
    for _ in range(2):
        _press(a, FIRE)
        _wait(c, a, 1.0)
    shots = a.shots
    _press(a, RELOAD)
    assert not a.reload and "No ammunition" in a.said[-1] and "Bullets" in a.said[-1], a.said
    _press(a, FIRE)
    assert a.shots == shots and a.rounds[3] == 0, "an empty gun does not shoot"


def test_rounds_of_the_wrong_kind_do_not_fit():
    c, a, bag = _gun("rifle_lever_action", ("ammo_pistol_tier4", 50), ("arrows_tier1", 50), ("ammo_shotgun_tier2", 9))
    a.rounds[1], a.loaded = 0, {}
    _press(a, RELOAD)
    assert not a.reload and "Rounds" in a.said[-1] and _count(bag, "ammo_pistol_tier4") == 50
    bag.slots[5] = (70, "ammo_rifle_tier4", 3.0)
    assert a.ammo_for(1) == ("ammo_rifle_tier4", "")
    try:
        a.choose_ammo("arrows_tier1")
        raise AssertionError("arrows in a rifle")
    except ValueError as ex:
        assert "ammo_rifle_tier2" in str(ex)
    bag.slots[6] = (71, "ammo_rifle_tier2", 40.0)
    assert a.ammo_for(1)[0] == "ammo_rifle_tier4", "the best that is there"
    assert "Rounds" in a.choose_ammo("ammo_rifle_tier2") and a.ammo_for(1)[0] == "ammo_rifle_tier2", "unless the player says"
    _press(a, RELOAD)
    _wait(c, a, 1.0 + 15 * 1.0 + 2.0)
    assert a.rounds[1] == 15 and bag.slots[6] == (71, "ammo_rifle_tier2", 25.0) and bag.slots[5][2] == 3.0
    assert "15 of 15 Rounds" in a.ammo_report() and "25 Rounds" in a.ammo_report() and "3 Steel Rounds" in a.ammo_report()


def test_the_ammunition_runs_out_in_the_middle_of_a_reload():
    c, a, bag = _gun("rifle_lever_action", ("ammo_rifle_tier2", 3))
    a.rounds[1], a.loaded = 0, {}
    _press(a, RELOAD)
    _wait(c, a, 2.2)                                             # the intro and the first round
    assert a.rounds[1] == 1 and a.reload == "ReloadLoop"
    bag.slots.clear()                                            # sold, dropped, given away
    _wait(c, a, 4.0)
    assert a.rounds[1] == 1 and not a.reload and "No more Rounds" in a.said[-1]


def test_a_gun_from_the_backpack_comes_empty_and_keeps_what_it_had():
    with _Settings(ALTA_AMMO="1"):
        c, a = _armed({}, items=True)
    bag = _bag(("rifle_lever_action", 1), ("rifle_bolt_action", 1), ("rifle_repeater", 1), ("ammo_rifle_tier3", 20))
    take = weapons.equipper(a, bag, 3)
    assert a.bag is bag and take("rifle_lever_action", 61, 0)
    _wait(c, a, 1.5)
    assert a.rounds[1] == 0 and a.loaded == {}, "the game makes a gun with nothing in it"
    _press(a, RELOAD)
    _wait(c, a, 5.2)
    assert a.rounds[1] == 4 and a.loaded == {1: "ammo_rifle_tier3"}
    _press(a, FIRE)                                              # ends the reload
    _wait(c, a, 3.0)
    assert take("rifle_bolt_action", 62, 1)
    _wait(c, a, 1.5)
    a.select(1)
    _wait(c, a, 1.5)
    assert take("rifle_repeater", 63, 2)                         # the third takes the place of the one in the hand
    _wait(c, a, 1.5)
    assert 61 in a.put_away and a._kind_away == {61: "ammo_rifle_tier3"}
    left = a.put_away[61]
    at = next(n for n, row in bag.slots.items() if row[0] == 61)
    assert take("rifle_lever_action", 61, at)
    assert left and a.rounds[a.wanted] == left and a.loaded[a.wanted] == "ammo_rifle_tier3"


def test_the_damage_is_the_rounds_times_the_guns_factor():
    with_ = combat.shot_with
    assert with_("pistol_single_action") is combat.SHOTS["pistol_single_action"] and with_("cannon") is None
    assert with_("pistol_single_action", "ammo_pistol_tier2").damage == 50.0
    assert [with_("pistol_great_bison_unique", k).damage for k in weapons.FITS["pistol_great_bison_unique"]] == [87.5, 113.75, 159.25]
    assert [round(with_("rifle_bolt_action", k).damage, 6) for k in weapons.FITS["rifle_bolt_action"]] == [120.0, 152.0, 212.8]
    assert [round(with_("shotgun_pump", k).damage * 9, 6) for k in weapons.FITS["shotgun_pump"]] == [180.0, 240.0, 336.0]
    assert [round(with_("recurve_bow", k).damage, 6) for k in weapons.FITS["recurve_bow"]] == [44.0, 72.6, 110.0, 154.0]
    assert {with_("powder_rifle", k).damage for k in weapons.FITS["powder_rifle"]} == {137.5}
    assert with_("rifle_lever_action", "arrows_tier4").speed == combat.SHOTS["rifle_lever_action"].speed
    with TC.at_ease(ALTA_AMMO="1"):
        world, fight, anim, now = TC.game("bandit_pistol_t2+@1700,0,0,180", weapon="pistol_double_action")
        man = TC.only(world)
        full = fight.full_health(man)
        weapons.wire(anim, _bag(("ammo_pistol_tier4", 6)))
        assert anim.ammo and fight.shot_of("pistol_double_action") is combat.SHOTS["pistol_double_action"]
        TC.look_at(fight, man, 100)
        now[0] += 5.0
        _press(anim, FIRE)                                       # the cheapest kind is in it at the start: 50 x 1.2
        TC.step(world, 0.5)
        assert round(full - man.health, 6) == 60.0, man.health
        anim.rounds[3], anim.loaded = 0, {}
        _press(anim, RELOAD)
        for _ in range(800):
            now[0] += 0.01
            anim.tick()
        assert anim.rounds[3] == 6 and anim.loaded == {3: "ammo_pistol_tier4"}
        man.health = 500.0
        _press(anim, FIRE)                                       # steel bullets: 91 x 1.2
        TC.step(world, 0.5)
        assert round(500.0 - man.health, 6) == 109.2, man.health
        assert round(fight.shot_of("pistol_double_action").damage, 6) == 109.2
    with TC.at_ease():                                           # the switch off: the row of SHOTS, whatever lies in the backpack
        world, fight, anim, now = TC.game("bandit_pistol_t2+@1700,0,0,180", weapon="pistol_double_action")
        weapons.wire(anim, _bag(("ammo_pistol_tier4", 6)))
        now[0] += 5.0
        _press(anim, FIRE)
        assert anim.fired_ammo == "" and fight.shot_of("pistol_double_action") is combat.SHOTS["pistol_double_action"]


def test_loaded_with():
    c, a, bag = _gun("pistol_single_action", ("stone", 3), ("ammo_pistol_tier2", 12))
    assert _stack(a) == (0, 6.0), "without ALTA_AMMO_SHOWN the stack names nothing, as before"
    with _Settings(ALTA_AMMO_SHOWN="1"):
        assert _stack(a) == (62, 6.0), "the bullets in the backpack, and how many are in the gun"
        from ds.world import script_state
        state = a.item_instances(43, "pistol_single_action", 3)[0]["state"]
        assert script_state.fitting_values(state, 69) == state["var_values"]
        del bag.slots[1]                                         # the last spare bullet is gone: nothing to name
        assert _stack(a) == (0, 6.0)
    c2, plain = _armed(items=True)
    weapons.wire(plain, _bag(("ammo_pistol_tier2", 12)))
    with _Settings(ALTA_AMMO_SHOWN="1"):
        assert _stack(plain) == (0, 6.0), "ALTA_AMMO is off"


def test_the_whole_server_reloads_out_of_the_backpack():
    """Through the real messages: a pistol from the backpack is empty, R fills it from the bullets there, the backpack's
    ledger and the gun's loaded stack go out again, and nothing of it fails on the way to the wire."""
    from tests.test_clicks import play
    from tests.test_weapons import _run
    seen = {}

    def act(server, game, clock):
        bag, moves, anim = server.world.bag, server.item_moves, server.body_anim
        assert anim.ammo and anim.bag is bag
        pistol, bullets = bag.slots[1][0], bag.slots[2][0]
        play(server, game, clock, seconds=0.3)
        assert moves._try("PrimaryAction", lambda: moves.use(bag, 1))
        play(server, game, clock, seconds=1.0)
        assert anim.slots == {3: "pistol_single_action"} and anim.rounds[3] == 0
        play(server, game, clock, [FIRE])                        # empty: no shot
        play(server, game, clock)
        assert anim.shots == 0
        play(server, game, clock, [RELOAD])
        play(server, game, clock, seconds=6.0)
        assert anim.rounds[3] == 4 and anim.loaded == {3: "ammo_pistol_tier3"} and not anim.reload
        assert 2 not in bag.slots and bag.slots[0][1] == "stone", "all four bullets left the backpack, nothing else did"
        play(server, game, clock, seconds=3.0)
        there = {n for n, e in server.world.producer.entities.items() if not e.leaving}
        assert bullets not in there and pistol in there, "the used-up stack leaves the game, the gun stays"
        play(server, game, clock, [FIRE])
        play(server, game, clock, seconds=1.0)
        assert anim.shots == 1 and anim.rounds[3] == 3 and anim.fired_ammo == "ammo_pistol_tier3"
        seen["stack"] = _stack(anim, pistol)
    _run({"ALTA_BAG": "stone*3,pistol_single_action*1,ammo_pistol_tier3*4", "ALTA_AMMO": "1", "ALTA_AMMO_SHOWN": "1"}, act)
    assert seen["stack"] == (0, 3.0), "no spare bullet is left to name"


# --- (4) wear by blows --------------------------------------------------------------------------------------------------
def test_blows_wear_the_weapon():
    with TC.at_ease(ALTA_BLOWS="1"):
        world, fight, anim, now = TC.game("bandit_pistol+@150,0,0,180")
        man = TC.only(world)
        full = man.health = 5000.0                               # a man who stands all of this
        TC.look_at(fight, man, 120)
        fight.blow("axe")                                        # no keeper: nothing is counted, as before
        TC.step(world, 0.8)
        assert man.health == full - 50.0
        keeper = fight.keeper = durability.Durability()
        most = keeper.most("axe_t1")
        assert most == 150.0
        fight.blow("axe")
        TC.step(world, 0.8)
        row, = keeper.state.values()
        assert man.health == full - 100.0 and (row["key"], row["now"]) == ("axe_t1", most - 1.0), row
        fight.blow("fists")
        TC.step(world, 0.8)
        assert len(keeper.state) == 1 and row["now"] == most - 1.0, "fists wear nothing"
        TC.look_at(fight, man, 120, right=150)                   # past him: a blow that hits nobody costs nothing
        fight.blow("axe")
        TC.step(world, 0.8)
        assert row["now"] == most - 1.0
        TC.look_at(fight, man, 120)
        row["now"] = 1.0
        health = man.health
        fight.blow("axe")
        TC.step(world, 0.8)
        assert row["now"] == 0.0 and man.health == health - 50.0, "the last blow still lands"
        fight.blow("axe")
        TC.step(world, 0.8)
        assert man.health == health - 50.0, "a broken axe hits nobody"
        fight.blow("pickaxe_t3")                                 # another thing, with its own condition
        TC.step(world, 0.8)
        assert man.health == health - 150.0 and {r["key"]: r["now"] for r in keeper.state.values()}["pickaxe_t3"] == 499.0
    with TC.at_ease(ALTA_BLOWS="1"):                             # gameplay.py's keeper, found through the world
        world, fight, anim, now = TC.game("bandit_pistol+@150,0,0,180")
        said, keeper = [], durability.Durability()
        world._gameplay = SimpleNamespace(durability=keeper, entity_of=lambda key: -7, say=said.append)
        TC.only(world).health = 5000.0
        TC.look_at(fight, TC.only(world), 120)
        fight.blow("spear")
        TC.step(world, 0.8)
        assert keeper.left(-7) == keeper.most("spear") - 1.0
        keeper.state[-7]["now"] = 0.0
        fight.blow("spear")
        assert said == ["Your spear is broken. /repair spear"]


# --- (5) the bow's pull -------------------------------------------------------------------------------------------------
def test_the_bow_shoots_as_hard_as_it_is_drawn():
    c, a = _armed({1: "wooden_bow"})                            # the switch off: a click shoots, fully drawn
    _press(a, FIRE)
    assert a.shots == 1 and a.pull == 1.0 and a.charge == 0.0
    with _Settings(ALTA_BOW_PULL="1"):
        c, a = _armed({1: "wooden_bow"})
    _wait(c, a, 1.0)
    _press(a, FIRE)
    assert a.shots == 0 and a.rounds[1] == 1, "not drawn: no arrow leaves"
    a.feed_input([AIM], 0, 0)
    _wait(c, a, 0.1)
    a.feed_input([AIM, FIRE], 0, 0)
    assert a.shots == 0, "under a fifth it does not shoot either"
    a.feed_input([AIM], 0, 0)
    _wait(c, a, 0.4)
    a.feed_input([AIM, FIRE], 0, 0)
    assert a.shots == 1 and 0.45 < a.pull < 0.56 and a.charge == 0.0, a.pull
    a.feed_input([AIM], 0, 0)
    _wait(c, a, 0.4)
    assert a.charge == 0.0, "not while the next arrow is taken"
    _wait(c, a, 3.0)
    assert a.charge == 1.0 and a.rounds[1] == 1
    a.feed_input([], 0, 0)                                       # the aim button let go: it goes back twice as fast
    _wait(c, a, 0.25)
    assert 0.45 < a.charge < 0.55, a.charge
    a.feed_input([AIM], 0, 0)
    _wait(c, a, 2.0)
    a.feed_input([AIM, FIRE], 0, 0)
    assert a.shots == 2 and a.pull == 1.0
    with _Settings(ALTA_BOW_PULL="1"):                           # a gun is not drawn
        c, a = _armed()
    _press(a, FIRE)
    assert a.shots == 1 and a.pull == 1.0
    whole = combat.SHOTS["wooden_bow"]
    half = combat.shot_with("wooden_bow", "", 0.5)
    assert (half.damage, half.speed, half.near) == (whole.damage / 2, whole.speed / 2, whole.near)
    assert combat.shot_with("wooden_bow", "", 1.0) is whole and combat.shot_with("wooden_bow", "", 0.0) is whole
    assert round(combat.shot_with("recurve_bow", "arrows_tier4", 0.5).damage, 6) == 77.0
    with TC.at_ease():
        world, fight, anim, now = TC.game("bandit_pistol_t2+@1700,0,0,180", weapon="wooden_bow")
        anim.pull = 0.5
        assert fight.shot_of("wooden_bow").speed == 3000.0


# --- the reviewer's additions ---------------------------------------------------------------------------------------------
def test_the_gun_goes_out_again_when_the_named_stack_leaves():
    """ALTA_AMMO_SHOWN: the loaded stack names a stack of the backpack, so the animation's key (which makes the server
    send the body and the weapons again) changes when that stack goes. Without the switch the key is what it was."""
    c, a, bag = _gun("pistol_single_action", ("ammo_pistol_tier2", 12))
    plain = a._key()
    with _Settings(ALTA_AMMO_SHOWN="1"):
        named = a._key()
        assert named[:len(plain)] == plain and named[-1] == 61
        del bag.slots[0]                                          # sold, dropped: not through a reload
        assert a._key() != named and a._key()[-1] == 0
    assert a._key() == plain, "off: not one part more in the key"
    _c, off = _armed(items=True)
    weapons.wire(off, _bag(("ammo_pistol_tier2", 12)))
    with _Settings(ALTA_AMMO_SHOWN="1"):
        assert len(off._key()) == len(plain), "ALTA_AMMO is off"


def test_an_empty_bow_says_why_it_stays_empty():
    c, a, bag = _gun("wooden_bow")                              # named at the start: one arrow on it, none spare
    _press(a, FIRE)
    assert a.shots == 1 and a.rounds[1] == 0 and not a.said
    _wait(c, a, 2.0)                                            # it would take the next arrow by itself: there is none
    assert a.rounds[1] == 0 and not a.reload and not a.said, "the bow's own try says nothing, tick after tick"
    _press(a, FIRE)
    assert a.shots == 1 and len(a.said) == 1 and "No ammunition" in a.said[0]
    bag.slots[0] = (70, "arrows_tier2", 2.0)
    _wait(c, a, 2.0)
    assert a.rounds[1] == 1 and a.loaded[1] == "arrows_tier2" and _count(bag, "arrows_tier2") == 1
    _c, plain = _armed({3: "pistol_single_action"})             # without ALTA_AMMO an empty gun says nothing, as before
    plain.say = plain.__dict__.setdefault("said", []).append
    for _ in range(7):
        _press(plain, FIRE)
        _wait(_c, plain, 1.0)
    assert plain.rounds[3] == 0 and not plain.said


def test_the_spare_rounds_under_the_loaded_ones():
    """ALTA_AMMO_HELD: the gun's script says how many rounds the next reload can take, and goes out again when that changes."""
    c, a, bag = _gun("pistol_single_action", ("ammo_pistol_tier2", 12), ("ammo_pistol_tier3", 5))
    said = lambda: a.item_instances(43, "pistol_single_action", 3)[0]["state"]  # noqa: E731
    before, plain = said(), a._key()
    assert a.AMMO_HELD not in before["var_values"] and not before["branch_value"] >> a.HELD_BITS & 7
    with _Settings(ALTA_AMMO_HELD="1"):
        now, key = said(), a._key()
        assert now["var_values"][a.AMMO_HELD] == 12.0 and now["branch_value"] == before["branch_value"] | 7 << 55
        at = next(n for n, row in bag.slots.items() if row[1] == "ammo_pistol_tier2")
        bag.slots[at] = (*bag.slots[at][:2], 7.0)                 # bought, sold or dropped: not through a reload
        assert said()["var_values"][a.AMMO_HELD] == 7.0 and a._key() != key
        del bag.slots[at]
        assert a.rounds[3] and said()["var_values"][a.AMMO_HELD] == 0.0, "the other kind goes in only when the gun is empty"
        a.rounds[3] = 0
        assert said()["var_values"][a.AMMO_HELD] == 5.0
    assert len(a._key()) == len(plain) and a.AMMO_HELD not in said()["var_values"]
    _c, off = _armed(items=True)
    weapons.wire(off, _bag(("ammo_pistol_tier2", 12)))
    with _Settings(ALTA_AMMO_HELD="1"):
        assert off.AMMO_HELD not in off.item_instances(43, "pistol_single_action", 3)[0]["state"]["var_values"], "ALTA_AMMO is off"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
