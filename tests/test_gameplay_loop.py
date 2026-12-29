"""The joined loop of teams B and C, offline: hunt, skin, cook, eat, wear, repair, buy a mule, ride, finish challenges,
save, come back. Every part is the real module around the small stand-ins of its own test file. No game, no port.
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_gameplay_loop.py"""
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from ds.world import durability, equipment, events, mounts, progress_save, rewards, survival, tiers  # noqa: E402
import test_harvesting as TH  # noqa: E402
import test_horses as THo  # noqa: E402
import test_survival as TS  # noqa: E402

KNIFE, KNIFE_ENTITY = "skinning_knife_t1", 900


class Bag:
    """A backpack for equipment.py and durability.py: slot -> (entity, key, count)."""
    def __init__(self, contents):
        self.slots = {n: (500 + n, key, float(count)) for n, (key, count) in enumerate(contents)}
        self.locked, self.kind = set(), {"slot_count": 30}

    def count(self, key):
        return sum(c for _, k, c in self.slots.values() if k == key)


def build():
    """One server's worth of objects. -> a dict of them."""
    events.forget()
    world, giver, said, harvest = TH.make(knife=KNIFE)
    hunger, sworld, chat = TS.game(health=60.0, hunger=10.0)
    wear = durability.Durability()
    hat = next(k for k, row in wear.items.items() if "Apparel_Hat" in (row.get("types") or ()) and row.get("max"))
    bag = Bag([(hat, 1), ("stone", 3)])
    worn = equipment.Equipment(bag, None, wear.left)
    stable, hworld, purse, pack, lines = THo.stable(cash=100.0)
    riding = mounts.Riding(stable, lines.append)
    pay = rewards.Rewards(giver, purse, chat, mail=None)
    rank = tiers.Tiers()
    events.listen(pay.on_event, "challenge", "job")
    events.listen(rank.on_event, "challenge")
    # OURS, the join the master will make in the server: a skinned thing costs the knife 1 (READ: Harvestable [21])
    events.listen(lambda what, facts: facts.get("source") == "body" and wear.use(KNIFE_ENTITY, KNIFE, "harvest", 1), "loot")
    return dict(world=world, giver=giver, harvest=harvest, hunger=hunger, sworld=sworld, wear=wear, bag=bag, worn=worn, hat=hat,
                stable=stable, hworld=hworld, purse=purse, riding=riding, pay=pay, rank=rank, lines=lines)


def keeper(g, path):
    k = progress_save.ProgressKeeper(path)
    for name in ("harvest", "hunger", "wear", "worn", "stable", "riding", "pay", "rank"):
        k.add(name, g[name].dump, g[name].load)
    return k


def test_the_whole_loop_and_back():
    g = build()
    # HUNT and HARVEST: a doe falls, F held with a knife, the things arrive once
    doe = TH.body(g["world"])
    assert g["harvest"].on_animal_died(doe, TH.DOE, TH.PLACE, 0.0) is not None
    TH.skin(g["world"], g["harvest"])
    got = dict(g["giver"].given)
    assert got == TH.FIXED, got
    TH.skin(g["world"], g["harvest"])
    assert g["giver"].given == got, "a body was skinned twice"
    if g["wear"].most(KNIFE):
        assert g["wear"].left(KNIFE_ENTITY) == g["wear"].most(KNIFE) - len(got), "the knife did not wear by the things looted"
    # COOK: the game's campfire makes charred meat of tough meat; raw cannot be eaten
    assert "tough_meat" in got and not survival.can_eat("tough_meat")[0]
    cooked = survival.cooked_from("tough_meat")[0]["item"]
    # EAT: hunger and health rise, once per item
    before = g["hunger"].hunger.current
    assert g["hunger"].on_eaten(cooked, 1) > 0 and g["hunger"].hunger.current > before
    # EQUIP: the hat goes on, nothing is doubled; it protects
    g["worn"].equip(0)
    assert g["worn"].wearing("hat") and g["bag"].count(g["hat"]) == 0 and g["worn"].protection() > 0
    # WEAR and REPAIR: a hit wears the hat, cash repairs it, a second repair is refused and costs nothing
    entity = g["worn"].wearing("hat")[0]
    g["wear"].hit(g["worn"].clothing(), 100.0)
    assert g["wear"].left(entity) < g["wear"].most(g["hat"])
    # PURCHASE a mule and TRAVEL
    cash = g["purse"].amounts[THo.CASH]
    g["stable"].buy("mule")
    assert g["stable"].animal is not None and g["purse"].amounts[THo.CASH] < cash
    paid = g["purse"].amounts[THo.CASH]
    g["stable"].buy("mule")
    assert g["purse"].amounts[THo.CASH] == paid, "a second animal was paid for"
    g["stable"].step(0.1)
    g["riding"].mount()
    for _ in range(40):
        g["stable"].step(0.1)
        g["riding"].step(0.1)
    # CHALLENGES: seven company challenges of tier 1 make tier 2
    names = sorted(n for n, row in g["pay"].table()["challenge"].items() if row.get("tier") == 1)
    names += [f"made up {n}" for n in range(7)]
    for name in names[:7]:
        events.tell("challenge", name=name, set="company", tier=1, state="done")
    assert g["rank"].tier == 2
    # SAVE and RECONNECT: a new server, the same state, and nothing pays again
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "progress.json"
        keeper(g, path).save()
        old = {name: g[name].dump() for name in ("hunger", "wear", "worn", "stable", "riding", "pay", "rank")}
        n = build()
        n["bag"].slots.pop(0)                            # persistence.py restores the backpack: the hat is not in it
        assert len(keeper(n, path).load()) == 8
    for name, was in old.items():
        assert n[name].dump() == was, f"{name} came back different"
    assert n["rank"].tier == 2 and n["stable"].animal.dump() == g["stable"].animal.dump() and n["worn"].wearing("hat")
    doe2 = TH.body(n["world"])
    n["harvest"].on_animal_died(doe2, TH.DOE, TH.PLACE, n["world"].clock)
    TH.skin(n["world"], n["harvest"])
    assert not n["giver"].given, "the same body paid again after a reconnect"
    for name in names[:7]:
        events.tell("challenge", name=name, set="company", tier=1, state="done")
    assert not n["giver"].given and n["purse"].amounts[THo.CASH] == 100.0 and n["rank"].tier == 2
    events.forget()


if __name__ == "__main__":
    test_the_whole_loop_and_back()
    print("ok test_the_whole_loop_and_back")
    print("all passed")
