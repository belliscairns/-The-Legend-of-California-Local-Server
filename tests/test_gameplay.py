"""Team C's parts started together on a whole server (ds/world/gameplay.py): hunger and eating, clothing and wear, the own
mule and riding, a carcass at an animal's death, and nothing lost or doubled after leaving and coming in again."""
from __future__ import annotations

from ds.world import events, gameplay, progression
from ds.world.purse import CURRENCY
from tests.test_trade_play import Started

CASH = CURRENCY["cash"]
ALL = {"ALTA_SURVIVAL": "1", "ALTA_HARVESTING": "1", "ALTA_EQUIPMENT": "1", "ALTA_DURABILITY": "1", "ALTA_HORSES": "1",
       "ALTA_MOUNTS": "1", "ALTA_COMBAT": "1", "ALTA_COMBAT_ANIMALS": "1", "ALTA_TRADE": "1"}


def fresh():
    progression._last, progression._kept = None, {}
    gameplay._last, gameplay._kept = None, {}
    events.forget()


def test_off_is_nothing():
    fresh()
    with Started() as g:
        s = g.server
        assert s.gameplay is None and getattr(s.world, "harvest", None) is None
        for line in ("/hunger", "/horse", "/horse mount", "/unequip", "/repair"):
            assert "off" in g.say(line), g.say(line)
        assert not g.faults.lines, g.faults.lines
    print("no switch: nothing starts, the commands say so: OK")


def test_the_parts_together_and_a_second_join():
    fresh()
    with Started(**ALL) as g:
        s = g.server
        p = s.gameplay
        assert p is not None and set(p.parts()) == {"survival", "harvest", "durability", "equipment", "horses", "mounts"}, p.parts()
        # hunger: starts at 30, falls with time, a cooked thing restores it once
        assert g.say("/hunger").startswith("Hunger 30 of 45"), g.say("/hunger")
        s.survival.load({"hunger": 10.0})
        g.say("/give cooked_food_charred_meat 2")
        g.play(seconds=1.0)                              # a given thing is in the backpack a moment later
        assert "in use" in g.say("/use cooked_food_charred_meat")
        g.play(seconds=2.5)
        assert 29.0 < s.survival.hunger.current <= 30.0, s.survival.hunger.current
        assert sum(row[2] for row in s.world.bag.slots.values() if row[1] == "cooked_food_charred_meat") == 1
        # clothing: a right click wears it, it leaves the backpack, /unequip brings it back
        for slot in [n for n, row in s.world.bag.slots.items() if row[1] == "hat_t2"]:
            del s.world.bag.slots[slot]                  # the test backpack begins with one
        g.say("/give hat_t2")
        g.play(seconds=1.0)
        assert "hat_t2" in g.say("/use hat_t2")
        assert s.equipment.wearing("hat") and not [1 for row in s.world.bag.slots.values() if row[1] == "hat_t2"]
        assert s.equipment.protection() > 0 and "hat" in g.say("/unequip")
        before = s.health.current
        s.world.apply_damage(20.0)                       # the hat takes its share and wears
        assert before - s.health.current < 20.0 and s.durability.left(s.equipment.wearing("hat")[0]) < s.durability.most("hat_t2")
        assert "hat_t2" in g.say("/repair")
        g.say("/unequip hat")
        assert not s.equipment.wearing("hat") and [1 for row in s.world.bag.slots.values() if row[1] == "hat_t2"]
        # the own mule: paid once, stands in the world, is ridden, stays
        s.stable.near_keeper = None                      # no stable keeper stands in this small world
        g.say("/money =100")
        assert "bought" in g.say("/horse buy mule").lower(), g.say("/horse")
        paid = s.panels.purse.amounts[CASH]
        assert paid < 100 and "already" in g.say("/horse buy mule") and s.panels.purse.amounts[CASH] == paid
        assert s.stable.number in s.world.things
        mule, kills = s.stable.number, s.combat.kills    # a bullet hurts the own animal in horses.py: no kill, no carcass
        assert s.combat.strike(mule, 30.0) and s.stable.animal.health == 70.0 and s.combat.kills == kills
        assert mule not in s.combat.dead and not s.harvest.carcasses
        s.body_anim.on_shot("rifle_repeater", False, False)          # a shot wears the gun
        assert "rifle_repeater 124/125" in g.say("/repair"), g.say("/repair")
        said = g.say("/horse mount")
        g.play(seconds=3.0)
        assert s.riding.mounted, said
        g.say("/horse dismount")
        g.play(seconds=3.0)
        assert not s.riding.mounted
        animal = s.stable.animal.dump()
        hunger = s.survival.hunger.current
        assert not g.faults.lines, g.faults.lines

        things = len(s.world.things)
        again = s.gameplay = gameplay.from_env(s)        # the player left and came in again, the same run of the server
        g.play(seconds=1.0)
        assert again is not p and s.stable.animal.dump()["id"] == animal["id"] and s.panels.purse.amounts[CASH] == paid
        assert abs(s.survival.hunger.current - hunger) < 0.1
        assert s.stable.number in s.world.things and len(s.world.things) == things, "the mule is there once, not twice"
        assert "already" in g.say("/horse buy mule")
        assert not g.faults.lines, g.faults.lines
    print("hunger, eating, a hat, wear, a mule, riding; after a second join all is as it was: OK")


def main():
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    fresh()


if __name__ == "__main__":
    main()
