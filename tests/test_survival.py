"""Hunger, food and what they do to health (ds/world/survival.py). No game, no port.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_survival.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import survival as S, vitals as V  # noqa: E402

CHARRED, JERKY, STEW, HARVEST, BEANS = ("cooked_food_charred_meat", "cooked_food_jerky", "cooked_meal_stew",
                                        "cooked_meal_regen_when_low_health", "beans")


class Health:
    """Stands in for health.PlayerHealth."""

    def __init__(self, current=100.0, maximum=100.0):
        self.current, self.maximum = float(current), float(maximum)
        self.down = self.dead = False

    @property
    def wounded(self):
        return self.current < self.maximum * 0.5


class World:
    """Stands in for sim.Simulation: heal and apply_damage as it has them."""

    def __init__(self, current=100.0):
        self.health = Health(current)
        self.healed = self.damaged = 0.0

    def heal(self, amount):
        before = self.health.current
        self.health.current = min(self.health.maximum, before + amount)
        self.healed += self.health.current - before
        return self.health.current

    def apply_damage(self, amount):
        before = self.health.current
        self.health.current = max(0.0, before - amount)
        self.damaged += before - self.health.current
        return self.health.current


class Chat:
    def __init__(self):
        self.lines = []


def game(health=100.0, hunger=None, **more):
    w, c = World(health), Chat()
    s = S.Survival(w, c, **more)
    if hunger is not None:
        s.load({"hunger": hunger})
    return s, w, c


def near(a, b, by=0.01):
    return abs(a - b) <= by


def test_the_switch():
    os.environ.pop("ALTA_SURVIVAL", None)
    assert S.from_env() is None
    os.environ["ALTA_SURVIVAL"] = "1"
    try:
        s = S.from_env(World(), Chat())
        assert s is not None and not s.hud and s.hud_values(V.HUNGER_NETID, V.HUNGER_SIM_MEMBERS, V.SYNC_SIMULATED) == {}
    finally:
        os.environ.pop("ALTA_SURVIVAL", None)


def test_starts_at_thirty_and_falls_one_a_minute():
    s, w, _ = game()
    assert s.hunger.current == V.HUNGER_STARTING == 30.0 and s.hunger.state == 1
    for _ in range(600):
        s.step(1.0)
    assert near(s.hunger.current, 20.0, 0.05), s.hunger.current       # vitals.Hunger rounds each step to 4 places
    was = s.hunger.current
    s.step(0.0), s.step(-5.0)
    assert s.hunger.current == was


def test_nothing_falls_while_away_down_or_dead():
    s, w, _ = game()
    s.on_leave()
    s.step(600.0)
    assert s.hunger.current == 30.0
    s.on_join()
    w.health.down = True
    s.step(600.0)
    assert s.hunger.current == 30.0
    w.health.down = False
    s.step(60.0)
    assert near(s.hunger.current, 29.0)


def test_eating_restores_the_games_numbers():
    s, w, c = game(hunger=5.0)
    assert s.on_eaten(CHARRED, 1) == 20.0 and s.hunger.current == 25.0          # HungerRestored 20
    assert s.on_eaten(BEANS, 1) == 3.0 and s.hunger.current == 28.0
    assert s.on_eaten(JERKY, 1) == 17.0 and s.hunger.current == V.HUNGER_MAX     # capped at 45
    assert s.on_eaten(JERKY, 1) == 0.0 and s.hunger.current == 45.0
    assert not s.meal and s.hunger.state == 1 and s.eaten == 4                   # plain food makes no meal buff
    assert "Charred Meat" in c.lines[0]


def test_eating_heals_by_heal_amount():
    s, w, _ = game(health=40.0, hunger=5.0)
    s.on_eaten(CHARRED, 1)
    assert w.health.current == 70.0                                              # HealAmount 30
    s.on_eaten(BEANS, 1)
    assert w.health.current == 75.0


def test_cooked_against_raw():
    """Raw meat is not food in the game: it gives nothing; the campfire's Charred Meat gives 20."""
    assert S.food("tough_meat") is None and S.food("meat_venison") is None
    ok, why = S.can_eat("tough_meat")
    assert not ok and "cook" in why
    assert S.can_eat(CHARRED) == (True, "") and not S.can_eat("stone")[0]
    s, w, c = game(health=50.0, hunger=5.0)
    assert s.on_eaten("tough_meat", 1) == 0.0 and s.hunger.current == 5.0 and w.health.current == 50.0 and s.eaten == 0
    assert "raw" in c.lines[-1]
    made = S.cooked_from("tough_meat")
    assert made[0]["item"] == CHARRED and made[0]["seconds"] == 10.0, made       # the game's fish recipe takes any meat too
    assert S.food(CHARRED).hunger == V.food_value(CHARRED) == 20.0               # the cooked thing has the game's value
    assert s.on_eaten(CHARRED, 1) == 20.0


def test_every_food_of_vitals_is_here_with_the_same_value():
    for key, value in V.FOOD_HUNGER.items():
        f = S.food(key)
        assert f is not None and (f.meal or f.hunger == value), key


def test_a_meal_fills_and_holds_then_ends_full():
    s, w, _ = game(hunger=3.0, meal_seconds=120.0)
    s.on_eaten(STEW, 1)
    assert s.hunger.current == 45.0 and s.hunger.state == 0 and s.meal == STEW and s.meal_left == 120.0
    s.step(100.0)
    assert s.hunger.current == 45.0 and near(s.meal_left, 20.0)                  # no hunger falls during a meal
    s.on_eaten(STEW, 1)                                                          # a second one replaces: no stacking
    assert s.meal_left == 120.0
    s.step(121.0)
    assert s.meal == "" and s.hunger.state == 1 and s.hunger.current == 45.0
    s.step(60.0)
    assert near(s.hunger.current, 44.0)
    assert near(S.Survival(meal_seconds=5).regen_multi(), 1.0)


def test_regeneration_conditions():
    s, w, _ = game(health=80.0)
    assert s.health_rate() == V.HEALTH_REGEN_PER_SECOND == 15.0
    s.step(1.0)
    assert near(w.health.current, 95.0)
    s.step(1.0), s.step(1.0)
    assert w.health.current == 100.0 and s.health_rate() == 0.0                  # full: nothing
    hungry, w2, _ = game(health=80.0, hunger=10.0)
    hungry.step(5.0)
    assert hungry.hunger.state == 2 and w2.health.current == 80.0                # hungry: no regeneration
    low, w3, _ = game(health=30.0)
    low.step(2.0)
    assert w3.health.current == 30.0                                             # wounded: none without the bonus
    low.on_eaten(HARVEST, 1)                                                     # heals 20, allows it when wounded
    assert w3.health.current == 50.0 and low.meal == HARVEST and low.meal_left == 3600.0
    w3.health.current = 30.0
    low._seen_health = 30.0
    low.step(1.0)
    assert near(w3.health.current, 45.0)
    stew, w4, _ = game(health=60.0)
    stew.on_eaten(STEW, 1)                                                       # heals 50: full
    w4.health.current = 60.0
    stew._seen_health = 60.0
    assert near(stew.regen_multi(), 1.333333, 1e-5) and near(stew.health_rate(), 20.0, 1e-3)


def test_no_regeneration_for_five_seconds_after_a_hurt():
    s, w, _ = game(health=100.0)
    s.step(1.0)
    w.health.current = 70.0                                                      # somebody else took 30
    s.step(1.0)
    assert w.health.current == 70.0 and s.health_rate() == 0.0
    s.step(3.5)
    assert w.health.current == 70.0
    s.step(1.0)
    assert w.health.current > 70.0


def test_starvation():
    s, w, c = game(health=100.0, hunger=15.2)
    assert s.hunger.state == 1 and not c.lines
    s.step(20.0)
    assert s.hunger.state == 2 and "hungry" in c.lines[-1] and len(c.lines) == 1
    s.step(20.0)
    assert len(c.lines) == 1 and w.health.current == 100.0                      # hungry: told once, no loss yet
    s.hunger.current = 0.01
    s.step(1.0)
    assert s.hunger.current == 0.0 and s.hunger.state == 3 and "starving" in c.lines[-1] and len(c.lines) == 2
    before = w.health.current
    s.step(10.0)
    assert near(before - w.health.current, 10.0) and len(c.lines) == 2           # 1 a second, told once
    s.step(500.0)
    assert w.health.current == 0.0                                               # no floor: it kills
    kept, w2, _ = game(health=20.0, hunger=0.0, starve_floor=1.0)
    kept.step(500.0)
    assert w2.health.current == 1.0
    kept.on_eaten(CHARRED, 1)
    assert kept.hunger.state == 1 and w2.health.current == 31.0


def test_one_item_once_only():
    s, w, _ = game(health=10.0, hunger=1.0)
    assert s.on_eaten(BEANS, 1) == 3.0 and s.eaten == 1
    for bad in (0, -1, None, "2", True, float("nan")):
        assert s.on_eaten(BEANS, bad) == 0.0
    assert s.hunger.current == 4.0 and s.eaten == 1 and w.health.current == 15.0
    assert s.on_eaten(BEANS, 2) == 6.0 and s.eaten == 3 and w.health.current == 25.0
    again = []
    real = s._eat_one
    s._eat_one = lambda f: (again.append(s.on_eaten(BEANS, 1)), real(f))[1]      # eating from inside eating
    assert s.on_eaten(BEANS, 1) == 3.0 and again == [0.0] and s.eaten == 4 and s.hunger.current == 13.0


def test_interrupted_eating_gives_and_takes_nothing():
    """With item_moves: the hook is called only when the 1.5 s ran out with the thing still in the backpack."""
    from ds.world import item_moves as M

    class Bag:
        def __init__(self):
            self.slots = {0: (7, CHARRED, 2)}

    class ItemWorld:
        def __init__(self):
            self.bag, self.clock, self.plans = Bag(), 0.0, []

        def at(self, when, do):
            self.plans.append((when, do))

    s, w, _ = game(hunger=5.0)
    assert M.EAT_TIME == 1.5
    moves = M.ItemMoves.__new__(M.ItemMoves)
    moves.world, moves._eating, moves.on_eaten = ItemWorld(), True, s.on_eaten
    moves.changed = lambda: None
    old_bag = moves.world.bag
    moves.world.bag = Bag()                                                      # another game while eating
    moves._eaten(old_bag, 0, 7, CHARRED)
    assert s.eaten == 0 and s.hunger.current == 5.0 and old_bag.slots[0][2] == 2 and not moves._eating
    moves._eating = True
    here = moves.world.bag
    here.slots = {}                                                              # dropped while eating
    moves._eaten(here, 0, 7, CHARRED)
    assert s.eaten == 0 and s.hunger.current == 5.0
    moves._ate(CHARRED)                                                          # the single entry, once
    assert s.eaten == 1 and s.hunger.current == 25.0


def test_respawn_hunger():
    s, w, _ = game(hunger=0.0)
    assert s.hunger.state == 3
    s.on_player_died()
    s.on_player_died()                                                           # told twice: paid once
    assert s.hunger.current == V.HUNGER_ON_RESURRECT_IF_STARVING == 10.0
    s.on_respawn()
    assert s.hunger.current == 10.0 and s.hunger.state == 2
    fed, _, _ = game(hunger=22.0)
    fed.on_player_died(), fed.on_respawn()
    assert fed.hunger.current == 22.0                                            # dying is no free meal
    late, _, _ = game(hunger=0.0)
    late.on_respawn()                                                            # the death was never reported
    assert late.hunger.current == 10.0
    late.on_respawn()
    assert late.hunger.current == 10.0


def test_leaving_and_reconnecting_resets_nothing():
    s, w, _ = game(hunger=4.0)
    s.on_leave(), s.on_join()
    assert s.hunger.current == 4.0
    s.on_leave()
    s.step(10000.0)
    s.on_join()
    assert s.hunger.current == 4.0 and w.health.current == 100.0


def test_dump_and_load():
    s, _, _ = game(hunger=12.5, meal_seconds=300.0)
    s.on_eaten(BEANS, 1)
    s.on_eaten(STEW, 1)
    s.step(100.0)
    saved = s.dump()
    assert saved == {"hunger": 45.0, "meal": STEW, "meal_left": 200.0, "eaten": 2, "paid_death": False}
    t, _, _ = game()
    t.load(saved)
    assert t.dump() == saved and t.hunger.state == 0
    t.load(t.dump())                                                             # loading twice adds nothing
    assert t.dump() == saved
    u, _, _ = game()
    u.load({"hunger": 9999, "meal": "tough_meat", "meal_left": 50, "eaten": -3})
    assert u.hunger.current == 45.0 and u.meal == "" and u.eaten == 0
    u.load({"hunger": "much"}), u.load(None), u.load({"hunger": float("nan")})
    assert u.hunger.current == 45.0
    u.load({"hunger": -5})
    assert u.hunger.current == 0.0 and u.hunger.state == 3


def test_status_and_command():
    s, _, _ = game(hunger=10.0)
    assert s.command("/hunger") == s.status() and "hungry" in s.status() and "10 of 45" in s.status()
    assert s.command("/food") and s.command("/give beans") is None and s.command("") is None
    s.on_eaten(STEW, 1)
    assert "Stew" in s.status() and "well fed" in s.status()


def test_food_bar_values_only_behind_the_second_switch():
    from ds.world.chaser import Chaser
    s, _, _ = game(hunger=20.0)
    assert s.hud_values(V.HUNGER_NETID, V.HUNGER_SIM_MEMBERS, V.SYNC_SIMULATED, 50) == {}
    s.hud = True
    full = s.hud_values(V.HUNGER_NETID, V.HUNGER_SIM_MEMBERS, V.SYNC_SIMULATED, 50)
    place, state = V.sim_member(V.HUNGER_VARS, "HungerCurrent"), V.sim_member(V.HUNGER_VARS, "HungerState")
    assert full[state] == 1.0 and full[place] == Chaser.towards(50, 20.0, V.HUNGER_RATE, 0.0)
    assert near(full[place].value(50 + int(60 / 0.016)), 19.0, 0.01)             # the game counts a minute: 1 less
    masked = s.hud_values(V.HUNGER_NETID, bin(V.HUNGER_SIM_MASK).count("1"), V.SYNC_SIMULATED, 50)
    assert set(masked) == {V.sim_wire_member(V.HUNGER_VARS, "HungerCurrent"), V.sim_wire_member(V.HUNGER_VARS, "HungerState")}
    viewed = s.hud_values(V.HUNGER_NETID, V.HUNGER_VIEWED_MEMBERS, V.SYNC_VIEWED, 50)
    assert list(viewed) == [1] and isinstance(viewed[1], Chaser)
    assert s.hud_values(V.COMFORT_NETID, 9, V.SYNC_SIMULATED, 50) == {} and s.hud_values(V.HUNGER_NETID, 7, V.SYNC_SIMULATED) == {}
    assert s.hud_branch_value() == 0b101
    s.load({"hunger": 5.0})
    assert s.hud_branch_value() == 0b1001 and s.hud_state_number() == 2
    s.load({"hunger": 0.0})
    assert s.hud_branch_value() == 0b100001 and s.hud_chaser(9) == Chaser.still(9, 0.0)
    s.on_eaten(STEW, 1)
    assert s.hud_state_number() == 1 and s.hud_chaser(0) == Chaser.still(1, 45.0)   # a meal: still, shown as fed


# --- 23 December 2026: every meal's own buff, by the game's curves ----------------------------------------------
ALL_DCR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "emulator_out",
                       "swarm4", "game-side", "reader", "out", "all_DCR.txt")


def test_the_curves_are_the_games():
    assert S.curve(S.MEAL_MINUTES_CURVE, 0) == 20 and S.curve(S.MEAL_MINUTES_CURVE, 30) == 110
    assert near(S.curve(S.MEAL_MINUTES_CURVE, 8), 44.0) and S.curve(S.MEAL_MINUTES_CURVE, 99) == 110
    assert near(S.curve(S.MEAL_INTENSITY_CURVE, 7), 0.7) and S.curve(S.MEAL_INTENSITY_CURVE, -1) == 0
    assert near(S.curve(S.MEAL_COMFORT_CURVE, 8), 32.0)
    assert S.MEAL_SECONDS == 1200.0


def test_a_meal_nobody_cooked_has_its_written_stats_for_twenty_minutes():
    s, w, _ = game(hunger=3.0)
    s.on_eaten(STEW, 1)
    assert s.meal_left == 1200.0 and s.meal_mult == 1.0 and s.meal_comfort == 10.0
    assert s.meal_stats == {"HealthRegenRateMulti": 0.333333, "HealthRegenDelayAfterHurtMulti": -0.12}
    assert near(s.hurt_delay(), 4.4) and s.stat("SprintSpeed") == 0.0
    s.on_eaten("cooked_meal_roast", 1)                                           # replaces: one food buff
    assert s.meal_stats == {"SprintSpeed": 0.2, "ClimbingSpeed": 0.2} and s.regen_multi() == 1.0
    assert "not felt here" in s.status() and "Roast" in s.status()
    s.step(1201.0)
    assert not s.meal and s.meal_stats == {} and s.stat("SprintSpeed") == 0.0


def test_every_meal_has_its_own_buff():
    meals = [k for k, row in S.foods()["foods"].items() if row.get("meal") and not row.get("abstract")]
    assert len(meals) == 25, len(meals)
    for key in meals:
        f = S.food(key)
        assert f.stats or f.bonus, key
        assert all(not name.startswith("Meal_") for name in f.stats), key
    assert S.food("potato").stats == {} and S.food("cooked_meal_chili").stats == {"Weapon_ReloadSpeedMulti": 0.1}
    assert S.food("cooked_meal_pie_for_looting").stats == S.food("cooked_meal_pie").stats


def test_ingredients_make_the_meal_longer_and_stronger():
    stew = S.food(STEW)
    buff = S.meal_buff(stew, ["meat_bear", "mushroom", "potato", "potato", "stone"])
    assert buff.points == (8, 7, 8) and buff.used == ("meat_bear", "mushroom", "potato")
    assert near(buff.seconds, 44 * 60) and near(buff.mult, 1.7) and near(buff.comfort, 42.0)
    assert near(buff.stats["HealthRegenRateMulti"], 0.333333 * 1.7, 1e-5)
    assert near(S.meal_buff(stew, ["meat_bear", "timber_special_joshua"]).seconds, 44 * 60 * 1.5)
    s, w, _ = game(hunger=3.0)
    s.heard("craft", {"item": STEW, "count": 1, "used": {"meat_bear": 1.0, "potato": 2.0, "mushroom": 1.0}})
    s.heard("craft", {"item": STEW, "count": 1}), s.heard("craft", {"item": "stone", "used": {}}), s.heard("kill", {})
    assert s.cooked == {STEW: ["meat_bear", "mushroom", "potato"]}
    s.on_eaten(STEW, 1)
    assert near(s.meal_left, 44 * 60) and near(s.regen_multi(), 1 + 0.333333 * 1.7, 1e-5)
    saved = s.dump()
    assert saved["meal_used"] == ["meat_bear", "mushroom", "potato"] and saved["cooked"] == {STEW: ["meat_bear", "mushroom", "potato"]}
    t, _, _ = game()
    t.load(saved)
    assert t.dump() == saved and near(t.meal_mult, 1.7) and t.meal_stats == s.meal_stats
    fixed, _, _ = game(meal_seconds=90.0)                                         # the old switch still fixes the length
    fixed.heard("craft", {"item": STEW, "used": {"meat_bear": 1}})
    fixed.on_eaten(STEW, 1)
    assert fixed.meal_left == 90.0


def test_a_looted_meal_rolls_its_ingredients():
    import random
    s, _, _ = game(rng=random.Random(4))
    s.on_eaten("cooked_meal_stew_for_looting", 1)
    assert s.meal_used and all(k in S.INGREDIENTS for k in s.meal_used), s.meal_used
    assert s.meal_left >= 1200.0 and s.meal_mult >= 1.0 and "HealthRegenRateMulti" in s.meal_stats
    again, _, _ = game(rng=random.Random(4))
    again.on_eaten("cooked_meal_stew_for_looting", 1)
    assert again.meal_used == s.meal_used and again.meal_left == s.meal_left


def test_the_ingredient_numbers_are_the_printed_ones():
    if not os.path.exists(ALL_DCR):
        return
    lines = open(ALL_DCR, encoding="utf-8", errors="replace").read().splitlines()
    import re
    for key, (comfort, intensity, duration, line) in S.INGREDIENTS.items():
        assert lines[line - 1].startswith("#### DCR_"), (key, line)
        block = []
        for text in lines[line:]:
            if text.startswith("#### "):
                break
            block.append(text)
        got = dict(re.findall(r"Stat=STUI_AltaStat_Meal_(\w+), Value=([-\d.]+)", "\n".join(block)))
        assert (float(got.get("Comfort", 0)), float(got.get("Intensity", 0)), float(got.get("Duration", 0))) == (
            comfort, intensity, duration), (key, got)


def test_a_starved_player_who_gets_up_has_ten():
    """Without ALTA_PLAYER_DEATH nobody reports the death: survival sees the body lie and stand up itself."""
    s, w, c = game(health=3.0, hunger=0.0)
    s.step(1.0), s.step(1.0), s.step(1.0), s.step(1.0)
    assert w.health.current == 0.0 and s.hunger.current == 10.0 and s.hunger.state == 2      # paid at the fall, once
    s.step(5.0)
    assert s.hunger.current == 10.0, "nothing moves while lying"
    w.health.current = 100.0                                                     # health.py's refill
    s.step(60.0)
    assert near(s.hunger.current, 9.0) and not s.paid_death and w.health.current == 100.0
    fed, w2, _ = game(health=0.0, hunger=20.0)
    fed.step(1.0)
    w2.health.current = 100.0
    fed.step(1.0)
    assert near(fed.hunger.current, 20.0 - 1 / 60, 0.001)                        # dying is no free meal


def test_meal_stats_reach_the_fight_and_the_wear():
    class Thing:
        def __init__(self, animal):
            self.animal = animal

    class Fight:
        def __init__(self):
            self.world = type("W", (), {"things": {1: Thing(True), 2: Thing(False)}})()
            self.hits, self.shots, self.anim = [], [], type("A", (), {})()
            self.anim.on_shot = self.fire

        def _is_creature(self, thing):
            return thing.animal

        def fire(self, key, aiming=False, in_air=False):
            self.shots.append((key, aiming))

        def blow(self, how):
            self.shots.append((how, None))

        def strike(self, number, damage, head=False, direction=(1.0, 0.0, 0.0), pellets=1, jerks=True):
            self.hits.append((number, round(damage, 4), head))
            return True

    class Wear:
        def __init__(self):
            self.uses = 0

        def use(self, entity, key, kind, amount=1.0):
            self.uses += 1
            return 1.0

    import random
    s, _, _ = game(rng=random.Random(1))
    fight, wear = Fight(), Wear()
    assert s.join(fight, wear) == ["combat", "durability"] and s.join(fight, wear) == []
    fight.anim.on_shot("rifle", True)
    fight.strike(1, 50.0), fight.strike(2, 50.0, True)
    assert fight.hits == [(1, 50.0, False), (2, 50.0, True)] and fight.shots == [("rifle", True)], "no meal: as before"
    s.on_eaten("cooked_meal_pemmican", 1)
    fight.strike(1, 50.0), fight.strike(2, 50.0)
    assert fight.hits[-2:] == [(1, 57.5, False), (2, 50.0, False)]              # animals +15 %
    s.on_eaten("cooked_meal_pie", 1)
    fight.blow("axe")
    fight.strike(2, 20.0)
    assert fight.hits[-1] == (2, 24.8, False)                                    # melee +24 %
    s.on_eaten("cooked_meal_pozole", 1)
    fight.fire("rifle", aiming=True)
    fight.strike(2, 100.0, True), fight.strike(2, 100.0, head=True), fight.strike(2, 100.0)
    assert [h[1] for h in fight.hits[-3:]] == [115.0, 115.0, 100.0]              # head +15 %
    s.on_eaten("cooked_meal_scramble", 1)
    fight.strike(2, 100.0)
    fight.fire("rifle")
    fight.strike(2, 100.0)
    assert [h[1] for h in fight.hits[-2:]] == [100.0, 125.0]                     # from the hip +25 %
    for _ in range(200):
        wear.use(1, "axe", "axe")
    assert wear.uses == 200
    s.on_eaten("cooked_meal_biscuits", 1)
    for _ in range(1000):
        wear.use(1, "axe", "axe")
    assert 1200 - 170 < wear.uses < 1200 - 80, wear.uses                         # about 12 % cost nothing
    s.on_eaten("cooked_meal_empanadas", 1)                                       # wounded begins at 35 %, not 50 %
    low, w, _ = game(health=40.0)
    assert low.health_rate() == 0.0
    low.on_eaten("cooked_meal_empanadas", 1)
    w.health.current = 40.0
    assert low.health_rate() == 15.0
    w.health.current = 34.0
    assert low.health_rate() == 0.0


def test_a_lucky_use_still_finds_a_broken_thing_broken():
    """The Biscuits chance spares the wear; it must not let a broken thing be used (the real durability.py)."""
    import random
    from ds.world import durability as D
    wear = D.Durability()
    key = next(k for k in wear.items if wear.most(k) > 0)
    kind = next(iter(D.COSTS))
    s, _, _ = game(rng=random.Random(2))
    assert "durability" in s.join(None, wear)
    before = wear.use(7, key, kind)
    s.on_eaten("cooked_meal_biscuits", 1)
    s.meal_stats["ChanceToNotLoseDurability"] = 1.0                              # every use is the lucky one
    assert wear.use(7, key, kind) == before == wear.left(7), "spared: what is left comes back, unchanged"
    wear.state[7]["now"] = 0.0
    try:
        wear.use(7, key, kind)
    except D.Broken:
        return
    raise AssertionError("a broken thing was used")


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
    print("all passed")
