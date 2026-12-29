"""Quick test of ds/world/pelt_bonuses.py with the real data file. Run from alta-local-server:
PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 .venv/Scripts/python.exe tests/test_pelt_bonuses.py"""
import os

from ds.world import pelt_bonuses
from ds.world.pelt_bonuses import PeltBonuses

passed = 0


def check(what, got, want):
    global passed
    assert got == want, f"{what}: got {got!r}, want {want!r}"
    passed += 1


def near(what, got, want):
    global passed
    assert abs(got - want) < 1e-9, f"{what}: got {got!r}, want {want!r}"
    passed += 1


# the switch
os.environ.pop("ALTA_PELT_BONUSES", None)
check("off without the switch", pelt_bonuses.from_env(), None)
os.environ["ALTA_PELT_BONUSES"] = "1"
p = pelt_bonuses.from_env()
check("on with the switch", isinstance(p, PeltBonuses), True)

# the data: the numbers READ in the game's recipes
check("36 materials", len(p.table), 36)
check("bear pelt is for a coat", p.bonus("bear_pelt", "Coat")["buffs"][0]["amount"], 30.0)
check("bear pelt gives a hat nothing", p.bonus("bear_pelt", "Hat"), None)
check("elk pelt has a hat entry too", p.bonus("elk_pelt", "Hat")["wearer_stats"], {"Weapon_ReloadSpeedMulti": 0.2})
check("coat options, plain first", p.options("Coat")[:3], ["bear_pelt", "boar_pelt", "dire_wolf_pelt"])
check("no material for a shirt", p.options("Shirt"), [])

# noting a crafted piece
check("a wolf pelt in a hat is refused", p.note(11, "wolf_pelt", "Hat"), False)
check("nothing kept after a refusal", p.made, {})
check("a bear pelt coat", p.note(21, "bear_pelt", "Coat"), True)
COAT = [(21, "coat", True)]

# full health: 30 % less, and only then
near("full health", p.reduction(COAT, 1.0, False), 30.0)
near("not at 99 %", p.reduction(COAT, 0.99, False), 0.0)
near("a hit of 100 at full health", p.damage_after(100.0, COAT, 1.0, False), 70.0)
near("a broken coat gives nothing", p.reduction([(21, "coat", False)], 1.0, False), 0.0)
near("joined with the night reduction in one sum", p.damage_after(100.0, COAT, 1.0, False, other_reduction=5.0), 65.0)
near("the sum stops at 100", p.damage_after(100.0, COAT, 1.0, False, other_reduction=90.0), 0.0)

# wounded
p.note(22, "jaguar_pelt_hq", "Coat")
near("wounded, high quality", p.reduction([(22, "coat", True)], 0.4, True), 30.0)
near("not while healthy", p.reduction([(22, "coat", True)], 0.8, False), 0.0)

# melee only
p.note(23, "wolf_pelt", "Coat")
near("melee", p.reduction([(23, "coat", True)], 0.7, False, melee=True), 15.0)
near("a bullet", p.reduction([(23, "coat", True)], 0.7, False, melee=False), 0.0)

# stats for the wearer
p.note(31, "rabbit_pelt_hq", "Boots")
p.note(32, "cougar_pelt", "Hat")
worn = COAT + [(31, "boots", True), (32, "hat", True)]
check("wearer stats", p.wearer_stats(worn), {"SprintSpeed": 0.15, "CanSprintWhileInjured": 1.0, "Weapon_ReloadSpeedMulti": 0.2})
check("a piece without material", p.wearer_stats([(99, "hat", True)]), {})

# the next melee hit
p.note(33, "coyote_pelt", "Hat")
HAT = [(33, "hat", True)]
near("first blow doubles", p.next_hit(HAT, now=100.0), 2.0)
near("then 10 s without it", p.next_hit(HAT, now=105.0), 1.0)
near("back after the cooldown", p.next_hit(HAT, now=110.0), 2.0)
p.ready_at = 0.0
near("a miss keeps it", p.next_hit(HAT, now=200.0, took_health=False), 2.0)
near("so the next blow still has it", p.next_hit(HAT, now=201.0), 2.0)
p.note(34, "antelope_pelt_hq", "Hat")
p.ready_at = 0.0
near("high quality: four times", p.next_hit([(34, "hat", True)], now=300.0), 4.0)
near("no hat, no boost", p.next_hit(COAT, now=400.0), 1.0)

# carrying
p.note(35, "fox_pelt", "Boots")
check("fox boots let you sprint while carrying", p.carry_sprint([(35, "boots", True)]), -50.0)
check("other boots do not", p.carry_sprint([(31, "boots", True)]), None)

# a special timber in a tool
p.note(41, "timber_special_hemlock", "Tool_Axe")
check("item stats", p.item_stats(41), {"Weapon_MeleeSwingSpeedMulti": 0.2})

# the line for the player
check("says", p.says(21), "bear pelt: 30% less damage at full health")
check("says nothing for a plain piece", p.says(99), "")

# save and load
saved = p.dump()
q = PeltBonuses()
q.load(saved)
check("the same after loading", q.made, p.made)
q.load({"made": {"5": ["wolf_pelt", "Hat"], "x": ["bear_pelt", "Coat"], "6": ["bear_pelt", "Coat"]}})
check("rows that cannot be true are left out", q.made, {6: ("bear_pelt", "Coat")})
q.forget(6)
check("forgotten", q.made, {})

print(f"{passed} checks passed")
