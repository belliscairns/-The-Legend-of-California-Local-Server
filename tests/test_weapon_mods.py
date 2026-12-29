"""Weapon mods (ds/world/weapon_mods.py), with stand-ins for the server; the last three tests in the whole server with a stand-in
game. No game, no port. Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_weapon_mods.py [part of a name]"""
import dataclasses
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for name in ("ALTA_WEAPON_MODS", "ALTA_WEAPON_MODS_SHOW", "ALTA_WEAPON_MODS_QUALITY"):
    os.environ.pop(name, None)

from ds.world import combat, inventory, weapon_mods as M, weapons  # noqa: E402
from ds.world.weapon_mods import Refused  # noqa: E402

W, S = weapons.WEAPONS, combat.SHOTS
P = "weapon_mod_"


def near(a, b, eps=1e-6):
    return abs(a - b) <= eps * max(1.0, abs(a), abs(b))


class FakeWorld:
    def __init__(self, bag):
        self.bag, self.clock, self.things, self.calls = bag, 0.0, {}, []
        self.room_bits, self.producer = None, None

    def at(self, when, do):
        self.calls.append((when, do))

    def run(self, until):
        while self.calls and min(c[0] for c in self.calls) <= until:
            when, do = min(self.calls, key=lambda c: c[0])
            self.calls.remove((when, do))
            self.clock = when
            do()
        self.clock = until


class FakeBag:
    def __init__(self, contents, first=61):
        self.slots = {n: (first + n, key, float(count)) for n, (key, count) in enumerate(contents)}
        self.locked, self.live, self.in_hands, self.mode = set(), {}, tuple, 2


class FakeGiver:
    def __init__(self, bag, room=30):
        self.bag, self.room, self.body_id, self.waiting = bag, room, 3, []
        self._numbers = iter(range(8000, 9000))

    def give(self, name, count):
        if len(self.bag.slots) >= self.room:
            raise ValueError(f"the backpack has no room for {count:g} {name}")
        slot = next(n for n in range(self.room + 1) if n not in self.bag.slots)
        self.bag.slots[slot] = (next(self._numbers), name, float(count))
        return f"Given: {count:g} {name}"


class FakeKeeper:
    def __init__(self, stored=None):
        self.parts, self._stored, self.saves = {}, dict(stored or {}), 0

    def add(self, name, dump, load):
        self.parts[name] = (dump, load)

    def save(self):
        self.saves += 1
        self._stored = json.loads(json.dumps({name: dump() for name, (dump, _) in self.parts.items()}))


class Holder:
    def __init__(self, **named):
        self.__dict__.update(named)


class FakeStations:
    def __init__(self, here):
        self.here = here

    def stations(self):
        return dict(self.here)


def server(slots, contents, keeper=None, stations=None):
    anim = weapons.WeaponAnimation(dict(slots), clock=lambda: 0.0, items=True)
    bag = FakeBag(contents)
    world = FakeWorld(bag)
    anim.clock = lambda: world.clock
    changed = []
    s = Holder(body_anim=anim, world=world, giver=FakeGiver(bag), panels=Holder(_changed=lambda: changed.append(1)),
               progression=Holder(keeper=keeper) if keeper is not None else None, gameplay=None,
               trade=Holder(crafting=FakeStations(stations)) if stations is not None else None, changed=changed)
    return s


def on(**env):
    for name in ("ALTA_WEAPON_MODS", "ALTA_WEAPON_MODS_SHOW", "ALTA_WEAPON_MODS_QUALITY"):
        os.environ.pop(name, None)
    os.environ.update({"ALTA_WEAPON_MODS": "1", **env})


def refused(do, word):
    try:
        do()
    except Refused as ex:
        assert word.lower() in str(ex).lower(), (word, str(ex))
        return str(ex)
    raise AssertionError(f"not refused: {word}")


def test_tables():
    table = M.mods()
    assert len(table) == 48 and len(M.TAGS) == 48, len(table)
    for key, row in table.items():
        assert key in inventory.ITEMS, key
        assert row["fits"] in {kind for kind, _ in M.FITS.values()}, key
        assert row["tags"], key
    for kind in {k for k, _ in M.FITS.values()}:
        assert sum(1 for r in table.values() if r["fits"] == kind) in (5, 6, 7), kind
    for weapon, (_kind, slot_key) in M.FITS.items():
        assert weapon in inventory.ITEMS and slot_key in inventory.ITEMS, weapon
    assert set(M.FITS) - set(W) <= {"recurve_bow"}              # weapons.py got the recurve bow on 23 December
    assert table[P + "shotgun_db_sawed_off"]["tags"] == ("Barrel", "Stock")
    for short in M.SCRIPTS:
        assert short in M.TAGS, short
    for key in table:
        assert M.effect_text(key)
    # every stat of every mod is either counted or named as not counted
    counted = {M.RATE, M.AMMO, M.DAMAGE, M.RELOAD, M.SPREAD, M.SPEED, M.RANGE, M.DRAW, M.LOSS, M.FIXED_SPREAD,
               M.EXTRA_SHOTS, M.TO_PRIMARY, M.TO_SECONDARY, M.CHARGE}
    for key, row in table.items():
        for stat in row["stats"]:
            assert stat in counted or stat in M.NOT_COUNTED, (key, stat)


def test_tags_against_the_game_text():
    """The tags, against the printed recipes, when that file is on this machine."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "emulator_out", "swarm4", "game-side", "reader", "out", "all_DCR.txt")
    if not os.path.exists(path):
        print("  (all_DCR.txt is not here: tags not compared)")
        return
    found, name = {}, None
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("#### "):
            name = line.split()[1] if line.split()[1].startswith("DCR_WeaponMod_") else None
        elif name and "ModTags:" in line:
            found[name.lower().replace("_", "")] = tuple(
                t.strip().replace("STUI_ModTag_", "") for t in line.split("[", 1)[1].split("]")[0].split(","))
    assert len(found) >= 48, len(found)
    for short, tags in M.TAGS.items():
        want = "dcrweaponmod" + short.replace("_", "").replace("shotgundb", "shotgundb")
        assert found.get(want) == tags, (short, found.get(want), tags)


def test_slots_by_quality():
    os.environ.pop("ALTA_WEAPON_MODS_QUALITY", None)
    assert [M.slots_of("pistol_single_action", q) for q in range(5)] == [1, 2, 3, 3, 3]
    assert M.slots_of("rifle_breech_loader", 4) == 0 and M.slots_of("wooden_bow", 4) == 0 and M.slots_of("axe") == 0
    assert M.slots_of("pistol_single_action") == 1                      # nothing set: common
    os.environ["ALTA_WEAPON_MODS_QUALITY"] = "rare"
    assert M.slots_of("pistol_single_action") == 3
    os.environ.pop("ALTA_WEAPON_MODS_QUALITY")


def test_rules():
    key = "shotgun_double_barrel"
    assert M.why_not(key, [], P + "shotgun_db_choke", 2) == ""
    assert "Mod Type Already Used (Barrel)" in M.why_not(key, [P + "shotgun_db_choke"], P + "shotgun_db_sawed_off", 2)
    assert "Stock" in M.why_not(key, [P + "shotgun_db_sawed_off"], P + "shotgun_db_light_stock", 2)
    assert "Barrel" in M.why_not(key, [P + "shotgun_db_sawed_off"], P + "shotgun_db_choke", 2)
    assert M.why_not(key, [P + "shotgun_db_sawed_off"], P + "shotgun_db_linked_hammers", 2) == ""
    assert "taken" in M.why_not(key, [P + "shotgun_db_choke"], P + "shotgun_db_linked_hammers", 0)
    assert "made for" in M.why_not(key, [], P + "shotgun_pump_choke", 2)
    assert "takes no mods" in M.why_not("rifle_breech_loader", [], P + "rifle_scope", 2)
    assert "no weapon mod" in M.why_not(key, [], "stone", 2)


def test_weapon_numbers():
    da = W["pistol_double_action"]
    a = M.changed_weapon(da, [P + "da_pistol_counterweight"])
    assert near(a.rate, da.rate * 1.2) and a.rounds == da.rounds and a.reload == da.reload
    b = M.changed_weapon(da, [P + "da_pistol_large_caliber"])
    assert b.rounds == da.rounds - 2 and near(b.rate, da.rate)
    c = M.changed_weapon(da, [P + "da_pistol_large_cylinder"])
    assert c.rounds == da.rounds + 2
    assert M.changed_weapon(da, [P + "da_pistol_dual_wield"]).slots == (1, 2)
    assert M.changed_weapon(da, [P + "da_pistol_light_stock"]) is da            # nothing the server models
    assert M.changed_weapon(da, []) is da
    assert M.changed_weapon(W["axe"], [P + "da_pistol_counterweight"]) is W["axe"]
    sa = W["pistol_single_action"]
    p = M.changed_weapon(sa, [P + "sa_pistol_polished_cylinder"])
    assert all(near(x, y / 1.3) for x, y in zip(p.reload, sa.reload))
    q = M.changed_weapon(sa, [P + "sa_pistol_quick_hammer"], aiming=False)
    assert near(q.rate, sa.rate * 3.0)
    assert M.changed_weapon(sa, [P + "sa_pistol_quick_hammer"], aiming=True) is sa
    lever = W["rifle_lever_action"]
    assert near(M.changed_weapon(lever, [P + "rifle_spring_lever"]).rate, lever.rate * 1.5)
    assert near(M.changed_weapon(lever, [P + "rifle_spring_lever", P + "rifle_ammo_increase"]).rounds, lever.rounds + 5)
    both = M.changed_weapon(lever, [P + "rifle_fast_receiver", P + "rifle_reload_speed"])
    assert near(both.rate, lever.rate * 1.25) and near(both.reload[1], lever.reload[1] / 1.3)
    db = W["shotgun_double_barrel"]
    e = M.changed_weapon(db, [P + "shotgun_db_shell_ejector"])
    assert near(e.reload[0], 0.6) and e.reload[1:] == db.reload[1:]
    saw = M.changed_weapon(db, [P + "shotgun_db_sawed_off"])
    assert saw.slots == (3,) and near(saw.draw, db.draw * 0.5) and near(saw.stow, db.stow * 0.5)
    carbine = W["rifle_repeater"]
    sl = M.changed_weapon(carbine, [P + "repeater_carbine_speed_loader"])
    assert near(sl.reload[1], 1.6) and sl.rounds == carbine.rounds
    assert M.changed_weapon(carbine, [P + "repeater_carbine_ammo_increase"]).rounds == carbine.rounds + 3
    bolt = W["rifle_bolt_action"]
    assert near(M.changed_weapon(bolt, [P + "rifle_bolt_greased_bolt"]).rate, bolt.rate * 1.25)
    bow = W.get("recurve_bow")
    if bow is not None and getattr(bow, "charge", 0.0):
        heavy = M.changed_weapon(bow, [P + "recurve_bow_heavy_limbs"])
        assert near(heavy.charge, bow.charge / 0.7) and near(heavy.min_charge, bow.min_charge / 0.7)
        assert near(M.changed_weapon(bow, [P + "recurve_bow_speed_string"]).charge, bow.charge / 1.3)
        grip = [P + "recurve_bow_custom_grip"]
        assert M.changed_weapon(bow, grip) is bow and near(M.changed_weapon(bow, grip, True).reload[1], bow.reload[1] / 1.6)
        arrow = S["recurve_bow"]
        limbs = M.changed_shot(arrow, [P + "recurve_bow_heavy_limbs"])[0]
        assert near(limbs.damage, arrow.damage * 1.2) and near(limbs.speed, arrow.speed * 1.2)
    assert M.changed_weapon(W["shotgun_pump"], [P + "shotgun_pump_large_ammo_tube"]).rounds == W["shotgun_pump"].rounds + 2


def test_shot_numbers():
    sa = S["pistol_single_action"]
    long, n = M.changed_shot(sa, [P + "sa_pistol_long_barrel"])
    assert n == 1 and near(long.speed, sa.speed * 1.5) and near(long.near, sa.near * 1.5) and near(long.far, sa.far * 1.5)
    assert near(long.damage, sa.damage) and near(long.spread, sa.spread)
    assert near(M.changed_shot(sa, [P + "sa_pistol_custom_grip"])[0].spread, sa.spread * 0.5)
    da = S["pistol_double_action"]
    assert near(M.changed_shot(da, [P + "da_pistol_large_caliber"])[0].damage, da.damage * 1.5)
    carbine = S["rifle_repeater"]
    assert near(M.changed_shot(carbine, [P + "repeater_carbine_overpressure_rounds"])[0].damage, carbine.damage * 1.15)
    assert near(M.changed_shot(S["rifle_lever_action"], [P + "rifle_spring_lever"])[0].spread, 10.0 * 0.7)
    assert M.changed_shot(sa, [])[0] is sa and M.changed_shot(sa, [P + "sa_pistol_large_cylinder"])[0] is sa
    bolt = S["rifle_bolt_action"]
    stock = [P + "rifle_bolt_power_stock"]
    assert M.changed_shot(bolt, stock, aiming=True)[0] is bolt
    assert near(M.changed_shot(bolt, stock, aiming=True, steady=True)[0].damage, bolt.damage * 2.0)
    assert M.changed_shot(bolt, stock, aiming=False, steady=True)[0] is bolt
    pump = S["shotgun_pump"]
    slug, n = M.changed_shot(pump, [P + "shotgun_pump_slugs"])
    assert n == 1 and slug.rings == ((1, 0.0),) and near(slug.damage, pump.damage * 9)
    choke, _ = M.changed_shot(pump, [P + "shotgun_pump_choke"])
    assert choke.rings[0] == (1, 0.0) and near(choke.rings[1][1], 1.7 * 0.65) and near(choke.damage, pump.damage)
    db = S["shotgun_double_barrel"]
    linked, n = M.changed_shot(db, [P + "shotgun_db_linked_hammers"])
    assert n == 2 and linked.rings == db.rings * 2 and near(linked.damage, db.damage)
    saw, _ = M.changed_shot(db, [P + "shotgun_db_sawed_off"])
    assert near(saw.rings[1][1], db.rings[1][1] * 1.5)
    grip = [P + "shotgun_db_custom_grip"]
    # the server widens by 1 from the hip, 0.5 aiming, 2 in the air; the game's fixed spread is 0.5 always
    for aiming, in_air, server_wide in ((False, False, 1.0), (True, False, 0.5), (False, True, 2.0), (True, True, 2.0)):
        fixed, _ = M.changed_shot(db, grip, aiming, in_air)
        assert near(fixed.rings[2][1] * server_wide, db.rings[2][1] * 0.5), (aiming, in_air)
    assert near(M.factor({M.RATE: -5.0}, M.RATE), 0.1) and near(M.factor({}, M.RATE), 1.0)


def test_off_is_nothing():
    for name in ("ALTA_WEAPON_MODS", "ALTA_WEAPON_MODS_SHOW"):
        os.environ.pop(name, None)
    s = server({3: "pistol_single_action"}, [(P + "sa_pistol_long_barrel", 1)])
    assert M.joined(s) is None and M._active is None
    base, shot = W["pistol_single_action"], S["pistol_single_action"]
    assert M.weapon(s.body_anim, 3, base) is base and M.shot(None, "pistol_single_action", shot, True, False) is shot
    assert M.per_loop(s.body_anim, 3, base) == 1 and M.automatic(s.body_anim) is False
    assert M.head() == 1.0 and M.wear("pistol_single_action") == 1.0
    assert M.slots_for(s.body_anim, 43, "pistol_single_action", (3,)) == (3,)
    inst = [{"id": 1, "script": 69}]
    assert M.with_scripts(s.body_anim, 43, inst) is inst
    refused(lambda: M.answer(s, "list"), "ALTA_WEAPON_MODS=1")
    assert not s.world.calls and s.world.bag.live == {} and s.world.bag.in_hands is tuple


def test_chat_and_hooks():
    on()
    keeper = FakeKeeper()
    s = server({3: "pistol_single_action"}, [(P + "sa_pistol_long_barrel", 1), (P + "sa_pistol_large_cylinder", 1),
                                             (P + "rifle_scope", 1), ("stone", 3)], keeper)
    part = M.joined(s)
    assert part is not None and M._active is part and "weapon_mods" in keeper.parts
    anim, bag = s.body_anim, s.world.bag
    gun = anim.entity[3]
    text = M.answer(s, "")
    assert "0 of 1 mod slot" in text and "long barrel" in text and "large cylinder" in text and "scope" not in text
    refused(lambda: M.answer(s, "add rifle scope"), "made for")
    refused(lambda: M.answer(s, "add choke"), "no such mod")
    refused(lambda: M.answer(s, "bogus"), "/mod [list")
    said = M.answer(s, "add long barrel")
    assert "long barrel [Barrel]" in said and "range +50%" in said
    assert part.on == {gun: [P + "sa_pistol_long_barrel"]} and s.changed and keeper.saves == 1
    assert not any(row[1] == P + "sa_pistol_long_barrel" for row in bag.slots.values())
    refused(lambda: M.answer(s, "add large cylinder"), "all 1 mod slot")
    base, shot = W["pistol_single_action"], S["pistol_single_action"]
    assert M.weapon(anim, 3, base) is base                              # a long barrel changes nothing of the Weapon
    assert anim.held is base                                            # (weapons.py is not hooked in this test)
    new = M.shot(None, "pistol_single_action", shot, False, False)
    assert near(new.far, shot.far * 1.5) and near(new.speed, shot.speed * 1.5) and M.head() == 1.0
    assert M.shot(None, "rifle_lever_action", S["rifle_lever_action"], False, False) is S["rifle_lever_action"]
    assert "1: sa pistol long barrel" in M.answer(s, "list")
    refused(lambda: M.answer(s, "remove 2"), "say which")
    assert "Taken out" in M.answer(s, "remove 1") and part.on == {}
    assert any(row[1] == P + "sa_pistol_long_barrel" for row in bag.slots.values())
    assert M.shot(None, "pistol_single_action", shot, False, False) is shot
    refused(lambda: M.answer(s, "remove 1"), "no mod")
    # a magazine that grows and shrinks; the rounds in the gun never exceed it
    M.answer(s, "add large cylinder")
    assert M.weapon(anim, 3, base).rounds == 8 and anim.rounds[3] == 6
    anim.rounds[3] = 8
    M.answer(s, "remove large cylinder")
    assert anim.rounds[3] == 6
    # no room in the backpack: the mod stays in the gun
    M.answer(s, "add large cylinder")
    s.giver.room = len(bag.slots)
    refused(lambda: M.answer(s, "remove 1"), "no room")
    assert part.on[gun] == [P + "sa_pistol_large_cylinder"]
    # no gun in the hand
    anim.wanted = anim.slot = 0
    refused(lambda: M.answer(s, "add long barrel"), "in your hand")
    assert "No gun" in M.answer(s, "list") and "large cylinder" in M.answer(s, "list")


def test_three_slots_tags_and_scripts():
    on(ALTA_WEAPON_MODS_QUALITY="rare")
    s = server({1: "shotgun_double_barrel", 3: "pistol_single_action"},
               [(P + "shotgun_db_choke", 1), (P + "shotgun_db_sawed_off", 1), (P + "shotgun_db_linked_hammers", 1),
                (P + "shotgun_db_custom_grip", 1), (P + "shotgun_db_shell_ejector", 1),
                (P + "sa_pistol_quick_hammer", 1), (P + "shotgun_db_light_stock", 1)])
    part = M.joined(s)
    anim = s.body_anim
    anim.wanted = anim.slot = 1
    M.answer(s, "add choke")
    refused(lambda: M.answer(s, "add sawed off"), "Mod Type Already Used (Barrel)")
    M.answer(s, "add linked hammers")
    M.answer(s, "add custom grip")
    refused(lambda: M.answer(s, "add shell ejector"), "all 3 mod slot")
    db, shot = W["shotgun_double_barrel"], S["shotgun_double_barrel"]
    anim.rounds[1] = 2
    new = M.shot(None, "shotgun_double_barrel", shot, False, False)
    assert len(new.rings) == 6 and anim.rounds[1] == 1                  # the second volley took a round as well
    assert near(new.rings[1][1], shot.rings[1][1] * 0.65 * 0.5)         # choke, and the grip's fixed 0.5 from the hip
    assert M.wear("shotgun_double_barrel") == 2.0
    anim.rounds[1] = 0
    M.shot(None, "shotgun_double_barrel", shot, False, False)
    assert anim.rounds[1] == 0
    # the quick hammer: from the hip three times as fast and the trigger need not be let go
    anim.wanted = anim.slot = 3
    M.answer(s, "add quick hammer")
    sa = W["pistol_single_action"]
    anim.aiming = False
    assert near(M.weapon(anim, 3, sa).rate, sa.rate * 3) and M.automatic(anim) is True
    anim.aiming = True
    assert M.weapon(anim, 3, sa) is sa and M.automatic(anim) is False
    anim.aiming, anim.rounds[3] = False, 0
    assert M.automatic(anim) is False
    anim.rounds[3], anim.reload = 3, "ReloadLoop"
    assert M.automatic(anim) is False
    anim.reload = ""
    assert M.per_loop(anim, 3, sa) == 1 and M.wear("pistol_single_action") == 1.0
    assert part.slots_for(anim, anim.entity[1], "shotgun_double_barrel", (1, 2)) == (1, 2)


def test_scope_power_stock_loader_wear():
    on(ALTA_WEAPON_MODS_QUALITY="legendary")
    s = server({1: "rifle_lever_action", 2: "rifle_bolt_action"},
               [(P + "rifle_scope", 1), (P + "rifle_bolt_power_stock", 1), (P + "repeater_carbine_speed_loader", 1),
                (P + "repeater_carbine_overpressure_rounds", 1), (P + "da_pistol_speed_loader", 1),
                (P + "shotgun_db_sawed_off", 1)])
    part = M.joined(s)
    anim, world = s.body_anim, s.world
    anim.wanted = anim.slot = 1
    M.answer(s, "add scope")
    lever = S["rifle_lever_action"]
    scoped = M.shot(None, "rifle_lever_action", lever, True, False)
    assert scoped == lever and scoped is not lever and near(M.head(None, scoped), 1.3)
    # combat.trace is asked by bandits, thrown things and the tracer too: their shots get nothing of the player's scope
    assert M.head(None, lever) == 1.0 and M.head() == 1.0 and M.head(None, dataclasses.replace(lever)) == 1.0
    hip = M.shot(None, "rifle_lever_action", lever, False, False)
    assert M.head(None, hip) == 1.0 and M.head(None, scoped) == 1.0
    anim.wanted = anim.slot = 2
    M.answer(s, "add power stock")
    bolt = S["rifle_bolt_action"]
    assert len(world.calls) == 1                                        # the look at the aiming goes on by itself
    anim.aiming = True
    world.run(1.0)
    assert M.shot(None, "rifle_bolt_action", bolt, True, False) is bolt         # 1 s is not enough
    world.run(3.5)
    assert near(M.shot(None, "rifle_bolt_action", bolt, True, False).damage, bolt.damage * 2)
    assert M.shot(None, "rifle_bolt_action", bolt, True, False) is bolt         # used up by the shot
    world.run(4.0)
    anim.aiming = False
    world.run(4.5)
    anim.aiming = True
    world.run(6.0)
    assert M.shot(None, "rifle_bolt_action", bolt, True, False) is bolt         # letting go started it anew
    # carbine: speed loader and overpressure rounds
    anim.slots[1], anim.rounds[1] = "rifle_repeater", 0
    part.on.pop(anim.entity[1], None)
    anim.wanted = anim.slot = 1
    M.answer(s, "add repeater carbine speed loader")
    refused(lambda: M.answer(s, "add overpressure"), "Mod Type Already Used (Ammo)")
    carbine = M.weapon(anim, 1, W["rifle_repeater"])
    assert M.per_loop(anim, 1, carbine) == 7 and near(carbine.reload[1], 1.6) and M.wear("rifle_repeater") == 1.0
    M.answer(s, "remove 1")
    M.answer(s, "add overpressure")
    assert M.per_loop(anim, 1, W["rifle_repeater"]) == 1
    assert near(M.wear("rifle_repeater"), 1.5) and M.wear("rifle_bolt_action") == 1.0
    # sawed-off goes to the pistol slot at the next equip
    anim.slots[2] = "shotgun_double_barrel"
    part.on.pop(anim.entity[2], None)
    anim.wanted = anim.slot = 2
    M.answer(s, "add sawed off")
    assert M.slots_for(anim, anim.entity[2], "shotgun_double_barrel", (1, 2)) == (3,)
    assert M.slots_for(anim, 999, "shotgun_double_barrel", (1, 2)) == (1, 2)


def test_bow_grip_counts_while_the_next_arrow_is_taken():
    """READ all_DCR.txt: the bows reload with AllowReloadWhileADS=true, and the grip's script adds reload speed while
    isADS. weapons.py's `aiming` is off during a reload, so the aim button is asked."""
    if "recurve_bow" not in weapons.WEAPONS:
        return
    on(ALTA_WEAPON_MODS_QUALITY="rare")
    s = server({1: "recurve_bow"}, [(P + "recurve_bow_custom_grip", 1), (P + "da_pistol_speed_loader", 2)])
    M.joined(s)
    anim, base = s.body_anim, weapons.WEAPONS["recurve_bow"]
    anim.wanted = anim.slot = 1
    M.answer(s, "add custom grip")
    assert M.weapon(anim, 1, base) is base                          # not aiming: nothing
    anim.reload, anim._buttons = "ReloadLoop", frozenset({weapons.AIM})
    assert near(M.weapon(anim, 1, base).reload[1], base.reload[1] / 1.6)
    anim._buttons = frozenset()
    assert M.weapon(anim, 1, base) is base
    anim.reload, anim.aiming = "", True
    assert near(M.weapon(anim, 1, base).reload[1], base.reload[1] / 1.6)
    # a stack of two (not the game's case, MaxStackCount 1): one goes in, one stays
    s2 = server({3: "pistol_double_action"}, [(P + "da_pistol_speed_loader", 2)])
    M.joined(s2)
    s2.body_anim.wanted = s2.body_anim.slot = 3
    M.answer(s2, "add speed loader")
    assert [row[1:] for row in s2.world.bag.slots.values()] == [(P + "da_pistol_speed_loader", 1)]


def test_bench_rule():
    on()
    s = server({3: "pistol_single_action"}, [(P + "sa_pistol_long_barrel", 1)], stations={})
    M.joined(s)
    refused(lambda: M.answer(s, "add long barrel"), "Weapon Modification Table")
    assert any(row[1] == P + "sa_pistol_long_barrel" for row in s.world.bag.slots.values())
    s.trade.crafting.here = {"weapon_mod_bench": 500}
    assert "long barrel" in M.answer(s, "add long barrel")


def test_saved_by_place():
    on(ALTA_WEAPON_MODS_QUALITY="uncommon")
    keeper = FakeKeeper()
    s = server({3: "pistol_single_action"}, [("pistol_double_action", 1), (P + "sa_pistol_long_barrel", 1),
                                             (P + "sa_pistol_large_cylinder", 1)], keeper)
    part = M.joined(s)
    M.answer(s, "add long barrel")
    M.answer(s, "add large cylinder")
    part.on[s.world.bag.slots[0][0]] = [P + "da_pistol_counterweight"]  # a modded gun that lies in the backpack
    keeper.save()
    stored = keeper._stored["weapon_mods"]
    assert stored == {"version": 1, "at": [
        ["hand", 3, "pistol_single_action", [P + "sa_pistol_long_barrel", P + "sa_pistol_large_cylinder"]],
        ["bag", 0, "pistol_double_action", [P + "da_pistol_counterweight"]]]}, stored
    # a new join: other entity numbers, the same places
    again = FakeKeeper(keeper._stored)
    s2 = server({3: "pistol_single_action"}, [("pistol_double_action", 1)], again)
    s2.world.bag.slots = {0: (777, "pistol_double_action", 1.0)}
    part2 = M.joined(s2)
    assert part2.on == {s2.body_anim.entity[3]: [P + "sa_pistol_long_barrel", P + "sa_pistol_large_cylinder"],
                        777: [P + "da_pistol_counterweight"]}
    assert part2.dump() == stored
    # another gun in that place: the row waits, and is not lost at the next save
    s3 = server({3: "pistol_double_action"}, [], FakeKeeper(keeper._stored))
    part3 = M.joined(s3)
    assert part3.on == {} and part3.dump() == stored
    # rubbish in the file harms nothing
    part3.load({"at": [["hand", 3, "pistol_double_action", ["stone", P + "rifle_scope", P + "da_pistol_counterweight",
                                                           P + "da_pistol_long_barrel"]], "x", None]})
    assert part3.on == {s3.body_anim.entity[3]: [P + "da_pistol_counterweight"]}
    part3.load(None)


def test_shown_scripts_can_be_written():
    """ALTA_WEAPON_MODS_SHOW: everything it would send can be put into bits. That the game takes it is NOT tested."""
    from ds.world import producer, spawns
    why = M.show_fits()
    assert why == "", why
    on(ALTA_WEAPON_MODS_SHOW="1", ALTA_WEAPON_MODS_QUALITY="uncommon")
    bag = inventory.Bag([("pistol_single_action", 1), (P + "sa_pistol_long_barrel", 1), ("stone", 3),
                         (P + "recurve_bow_custom_grip", 1)])
    world = FakeWorld(bag)
    added = {}
    world.producer = Holder(frame_index=5, entities=added, RECORD_BITS_MOST=(730, 300),
                            add_entity=lambda e: added.__setitem__(e.entity_id, e))
    world.room_bits, world.THING_BITS, world.used_bits = 100000, 730, lambda wild=True: 0
    gun, mod = bag.slots[0][0], bag.slots[1][0]
    anim = weapons.WeaponAnimation({}, clock=lambda: 0.0, items=True)
    bag.in_hands = lambda: [anim.entity[n] for n in anim.slots]
    s = Holder(body_anim=anim, world=world, giver=FakeGiver(bag), panels=Holder(_changed=lambda: None), progression=None,
               gameplay=None, trade=None, body_entity_id=3)
    plain = {e: len(bag._instances(k)) for e, k, _ in bag.slots.values()}
    plain_bits = bag._entity(gun, "pistol_single_action", 1).ds_data(1).num_bits
    part = M.joined(s)
    assert part.showing and isinstance(bag.live, M._Live)
    # a gun that takes mods has two scripts more from its first message on, a mod one, a stone none
    got = {e: bag.live.get(e, lambda k=k: bag._instances(k))() for e, k, _ in bag.slots.values()}
    assert [i["script"] for i in got[gun]][-2:] == [M.MANAGER, M.OWNER] and len(got[gun]) == plain[gun] + 2
    assert got[mod][-1]["script"] == M.MOD and len(got[mod]) == plain[mod] + 1
    tags = got[mod][-1]["state"]["var_values"][M.MOD_TAGS]
    assert len(tags.items) == 1                                         # Barrel has a number in the game's dictionary
    grip = got[bag.slots[3][0]][-1]
    assert grip["script"] == M.MOD and grip["state"]["var_values"] == {}        # Grip has none: the tag is left out
    assert len(got[bag.slots[2][0]]) == plain[bag.slots[2][0]]
    assert bag._entity(gun, "pistol_single_action", 1).ds_data(1).num_bits > plain_bits
    for e, k, _ in bag.slots.values():
        producer.try_out([bag._entity(e, k, 1)])
    # the gun goes into the hand, the mod into the gun
    anim.equip("pistol_single_action", gun)
    bag.slots.pop(0)
    room = world.room_bits
    assert "long barrel" in M.answer(s, "add long barrel")
    slots = part.slot_entity[gun]
    assert len(slots) == 2 and set(slots) == set(added) and world.room_bits < room
    assert set(bag.in_hands()) == {gun, mod, *slots}                    # the mod's own thing stays in the game
    filled, empty = part.slot_instances(gun, 0), part.slot_instances(gun, 1)
    assert [i["script"] for i in filled] == [M.SLOT, M.CONTAINER]
    assert filled[0]["state"]["branch_value"] == M.SLOT_ALWAYS | M.SLOT_FILLED
    assert empty[0]["state"]["branch_value"] == M.SLOT_ALWAYS | M.SLOT_EMPTY
    assert M.S_STACK in filled[0]["state"]["var_values"] and M.S_STACK not in empty[0]["state"]["var_values"]
    for inst in (filled, empty):
        assert spawns.encode_ds_data(inst, 2).num_bits > 0
    shown = M.with_scripts(anim, gun, anim.item_instances(gun, "pistol_single_action", 3))
    assert [i["script"] for i in shown][-2:] == [M.MANAGER, M.OWNER]
    assert len(shown[-1]["state"]["var_values"][M.O_SLOTS].items) == 2
    assert shown[-2]["state"]["branch_value"] == M.MANAGER_BITS | M.MANAGER_WITH_SLOTS
    assert M.with_scripts(anim, gun, shown) is shown                    # not twice
    assert spawns.encode_ds_data(shown, 2).num_bits > 0
    for e in added.values():
        assert e.ds_leader == 3
    # the mod comes out: its slot is empty again, its thing may leave
    M.answer(s, "remove 1")
    assert part.slot_instances(gun, 0)[0]["state"]["branch_value"] == M.SLOT_ALWAYS | M.SLOT_EMPTY
    assert mod not in bag.in_hands() and set(slots) <= set(bag.in_hands())
    # no room in the messages: the mod works, nothing is shown, nothing is left behind
    world.room_bits = 0
    part.slot_entity.clear()
    count = len(added)
    M.answer(s, "add long barrel")
    assert part.on[gun] == [P + "sa_pistol_long_barrel"] and part.slot_entity.get(gun) == [] and len(added) == count
    # switched off again: the wrapped backpack hands out the plain scripts
    M._active = None
    grip_entity = bag.slots[3][0]
    assert len(bag.live.get(grip_entity, lambda: bag._instances(P + "recurve_bow_custom_grip"))()) == plain[grip_entity]



def test_the_tooltip_in_the_form_of_the_paper_doll():
    """ALTA_WEAPON_MODS_SHOW=tooltip: script for script the form of paper_doll.py (SEEN); mods of a saved game are shown too."""
    from ds.world import paper_doll, producer
    on(ALTA_WEAPON_MODS_SHOW="tooltip", ALTA_WEAPON_MODS_QUALITY="common")
    bag = inventory.Bag([("pistol_single_action", 1), (P + "sa_pistol_long_barrel", 1), ("stone", 3)])
    world, added = FakeWorld(bag), {}
    world.producer = Holder(frame_index=5, entities=added, RECORD_BITS_MOST=(730, 300),
                            add_entity=lambda e: added.__setitem__(e.entity_id, e))
    world.room_bits, world.THING_BITS, world.used_bits = 100000, 730, lambda wild=True: 0
    gun, mod = bag.slots[0][0], bag.slots[1][0]
    anim = weapons.WeaponAnimation({}, clock=lambda: 0.0, items=True)
    bag.in_hands = lambda: [anim.entity[n] for n in anim.slots]
    told = []
    giver = FakeGiver(bag)
    giver._numbers = iter([gun, mod, 8500, 8501, 8502, 8503])          # a rejoin counts from the beginning again (give.py)
    s = Holder(body_anim=anim, world=world, giver=giver, panels=Holder(_changed=lambda: told.append(world.clock)), progression=None,
               gameplay=None, trade=None, body_entity_id=3)
    part = M.joined(s)
    assert part.showing and part.mode == "tooltip"
    anim.equip("pistol_single_action", gun)
    bag.slots.pop(0)
    owner = lambda: anim.item_instances(gun, "pistol_single_action", 3)
    made = owner()
    assert [i["script"] for i in made if i["script"] in (M.OWNER, M.MANAGER)] == [M.OWNER] and not made[-1]["state"]["var_values"]
    M.answer(s, "add long barrel")
    slot, = part.slot_entity[gun]
    assert slot == 8500, "not the number of a thing that is carried"
    assert not owner()[-1]["state"]["var_values"], "it is named a moment later"
    world.run(0.7)
    assert 0.6 in told and [e.entity_id for e in owner()[-1]["state"]["var_values"][0].items] == [slot]
    # the same scripts, bits and members as a place of the character window with something in it
    doll = paper_doll.PaperDoll.__new__(paper_doll.PaperDoll)
    doll.world, doll.giver, doll._ready, doll._type_of = world, giver, {mod}, {"slot_primary1": inventory.AssetRef(1)}
    added[mod] = Holder(entity_id=mod)
    doll.item_in = lambda place: mod
    for ours, seen in zip(part.slot_instances(gun, 0), doll.instances("slot_primary1"), strict=True):
        assert (ours["script"], ours["id"], ours["state"]["branch_value"]) == (seen["script"], seen["id"], seen["state"]["branch_value"])
        assert set(ours["state"]["var_values"]) <= set(seen["state"]["var_values"]), ours["script"]
    assert owner()[-1]["state"]["branch_value"] == paper_doll.OWNER_BITS
    # the next join: the saved mod has no thing in the new game; it gets one, then a slot, then the gun names it
    saved = part.dump()
    world.calls.clear()
    added.clear()
    s.giver = FakeGiver(bag)
    again = M.WeaponMods(s)
    M._active = again
    again.load(saved)
    again.arm_show()
    assert again.on[gun] == [P + "sa_pistol_long_barrel"] and not added
    world.run(world.clock + 1.1)
    (thing, key), = [(n, again.key_of(n)) for n in added]
    assert key == P + "sa_pistol_long_barrel" and again.mod_entity == {(gun, 0): thing}
    world.run(world.clock + 0.7)
    slot, = again.slot_entity[gun]
    assert set(added) == {thing, slot} and {thing, slot} <= set(bag.in_hands())
    world.run(world.clock + 0.7)
    assert [e.entity_id for e in again.with_scripts(gun, bag._instances("pistol_single_action"))[-1]["state"]["var_values"][0].items] == [slot]
    producer.try_out(list(added.values()))
    M._active = None


# --- a gun whose mods are shown is carried no more. FOUND 28 December 2026 (RUN by the checks of swarm 17 with the owner's start files): laid
# on the ground, each of its slot things raised KeyError: None in every world message that carried the backpack. In the whole server ---
SHOWN = {"ALTA_DURABILITY": "1", "ALTA_WEAPON_MODS_SHOW": "tooltip", "ALTA_ITEM_DROP": "1", "ALTA_STORAGE": "1", "ALTA_BOX_WEAR": "1"}
BOX = "storage_box_common_t3"


def _whole(**more):
    """The whole server with a stand-in game, a backpack, the mods shown as the owner has them. No port, no game."""
    from tests.test_loot_drag import MODS
    from tests.test_loot_panel import Boxes
    return Boxes(**MODS, **SHOWN, **more)


def _laid_down(c, at, thing):
    """Dropped on the ground: item_moves.ItemMoves.drop."""
    assert "dropped" in c.s.item_moves.drop(c.s.world.bag, at)


def _cleared(c, at, thing):
    """/clearinventory (commands.py)."""
    assert "emptied" in c.s._command("/clearinventory")


def _stored(c, at, thing):
    """Into a storage box of the camp: storage.Storage.put with box_wear.py, by the chat."""
    assert "Put 1" in (said := c.s._command("/camp put shotgun_double_barrel")), said


def _sold(c, at, thing):
    """The two steps of a sale that touch the thing (shop_sale._sell): it leaves the backpack, and nothing of it stays (_gone)."""
    from ds.world import shop_sale, trade
    trade.take_out(c.s.world.bag, {at: 1.0})
    shop_sale._gone(c.s.trade.shops, thing)


def _lost_at_a_death(c, at, thing):
    """What lawless_marks.py does with a marked gun at a death (_parts, take): out of the backpack, and bare of its mods."""
    from ds.world import lawless_marks, trade
    trade.take_out(c.s.world.bag, {at: 1.0})
    lawless_marks.Marks._bare(M._active, thing)


def _broken(c, at, thing):
    """Its row is gone, as durability.py, salvage.py and gameplay.py take a thing that broke or was used up."""
    del c.s.world.bag.slots[at]
    c.s.panels._changed()


def _out_of_the_hand(c, at, thing):
    """Taken into the hand (a right click: weapons.equipper), then lost from there at a death (lawless_marks.Marks._out_of_the_hand)."""
    from ds.world import lawless_marks
    anim = c.s.body_anim
    assert c.s.item_moves.on_equip("shotgun_double_barrel", thing, at)
    place = next(n for n, e in anim.entity.items() if e == thing and n in anim.slots)
    assert M._active.key_of(thing) == "shotgun_double_barrel", "in the hand it is carried"
    lawless_marks.Marks._out_of_the_hand(Holder(server=c.s), place)
    anim.entity.pop(place, None)


WAYS_OUT = (_laid_down, _cleared, _stored, _sold, _lost_at_a_death, _broken, _out_of_the_hand)


def test_a_gun_that_is_carried_no_more_takes_its_mod_things_with_it():
    """Every way out of the backpack that was found in the code, one after the other in one game. Each time: nothing raises when the
    slot things are asked for their scripts (before the repair: KeyError: None), no world message leaves a thing out, the slot things
    and the mod thing leave the game, and the room of the messages is what it was before the mod went in."""
    from tests.test_loot_drag import GUN, fit_shown, give, slot
    with _whole() as c:
        keeper, bag, things = M._active, c.s.world.bag, c.s.world.producer.entities
        assert keeper.here() and keeper.mode == "tooltip"
        give(c, f"{BOX} 1")
        assert "is up" in (said := c.g.say(f"/place {BOX}", 1.0)), said
        give(c, GUN)                                     # the first weapon in the hands of a join books room once, mods or not
        _out_of_the_hand(c, slot(c, GUN), bag.slots[slot(c, GUN)][0])      # (MEASURED here: 5,110 bits): not what this test counts
        c.g.play(seconds=2 * 2.0 + 1.0)
        for way in WAYS_OUT:
            name = way.__name__
            give(c, GUN)
            c.g.play(seconds=2.5)                        # give.py has counted what is carried
            room = c.room()
            thing, mods, mod_thing = fit_shown(c, slot(c, GUN))
            slots = list(keeper.slot_entity[thing])
            assert len(slots) == 3 and c.room() < room, (name, slots)
            way(c, slot(c, GUN) if GUN in c.bag() else None, thing)
            assert keeper.key_of(thing) is None, (name, "it is carried no more")
            for number in slots:                         # at once, before anything has looked: the next message asks just this
                made = bag.live.get(number)
                assert made is None or len(made()) == 2, name
            give(c, "stone 1")                           # the ledger changes: the body and all that is carried go out again
            c.g.play(seconds=2.0)
            assert not c.s.world_errors, (name, [x for x in c.g.faults.lines if "left out" in x][:3])
            assert thing not in keeper.slot_entity and not [k for k in keeper.mod_entity if k[0] == thing], (name, keeper.slot_entity)
            assert thing not in keeper.gun_key and not [n for n in slots if n in bag.live or n in keeper._took], name
            assert all(n not in things or things[n].leaving for n in slots), (name, "the slot things leave the game")
            c.g.play(seconds=2 * 2.0 + 1.0)              # two looks of give.py: the mod thing, which was given, is taken out
            assert mod_thing not in things or things[mod_thing].leaving, name
            assert c.room() == room, (name, c.room(), room)
            c.s._command("/clearinventory")
            c.g.play(seconds=1.0)
        assert not keeper.slot_entity and not keeper.mod_entity and not keeper._took and not keeper._away, vars(keeper)
        c.fine()


def test_a_gun_in_the_hand_and_back_keeps_its_mod_things():
    """Not a way out: the hands are carried. The same slot things stay, and nothing is made anew."""
    from tests.test_loot_drag import GUN, fit_shown, give, mod_things, slot
    from ds.world import weapons
    with _whole(ALTA_WEAPON_OFF="1") as c:
        keeper, bag, anim = M._active, c.s.world.bag, c.s.body_anim
        give(c, GUN)
        thing, mods, mod_thing = fit_shown(c, slot(c, GUN))
        slots, left = list(keeper.slot_entity[thing]), _numbers_left(c)
        assert c.s.item_moves.on_equip(GUN, thing, slot(c, GUN)) and GUN not in c.bag()
        c.g.play(seconds=2.0)
        assert keeper.slot_entity == {thing: slots} and keeper.mod_entity == {(thing, 0): mod_thing} and not keeper._away
        place = next(n for n, e in anim.entity.items() if e == thing and n in anim.slots)
        assert "taken off" in weapons.take_off(anim, bag, place)
        c.s.panels._changed()
        c.g.play(seconds=2.0)
        assert mod_things(c, thing) == (slots, mod_thing) and _numbers_left(c) == left
        c.fine()


def _numbers_left(c) -> int:
    """How many of give.py's numbers for new things this join still has."""
    import copy
    return len(set(copy.deepcopy(c.s.giver._numbers)))


def test_the_same_gun_back_has_its_mod_things_again():
    """A thing can leave the backpack and come back as itself (READ box_wear._as_new: out of an open box it comes as the entity of
    its tile). Played here by its row alone, not through a box: its things leave with it, and are made anew when it is back. A gun
    that came back bare of its mods (sold and bought back without them) gets none."""
    from tests.test_loot_drag import GUN, fit_shown, give, mod_things, slot
    with _whole() as c:
        keeper, bag, things = M._active, c.s.world.bag, c.s.world.producer.entities
        give(c, GUN)
        c.g.play(seconds=2.5)
        at = slot(c, GUN)
        thing, mods, mod_thing = fit_shown(c, at)
        slots, room = list(keeper.slot_entity[thing]), c.room()
        row = bag.slots.pop(at)
        c.s.panels._changed()
        c.g.play(seconds=0.5)
        assert thing not in keeper.slot_entity and keeper._away == {thing: GUN} and all(n not in things or things[n].leaving for n in slots)
        bag.slots[at] = row
        c.s.panels._changed()
        c.g.play(seconds=1.5)                            # the look, and paper_doll.BEFORE: the slots come a moment after the mod
        named, held = mod_things(c, thing)
        assert len(named) == 3 and not set(named) & set(slots) and held == keeper.mod_entity[(thing, 0)] != mod_thing, (named, held)
        assert not keeper._away and keeper.on[thing] == mods
        c.g.play(seconds=2 * 2.0 + 1.0)                  # the first mod thing, which was given, has left; the new one is made here
        assert c.room() < room, "the new mod thing takes its room, as at a join"
        # away again, and its mods are taken from it meanwhile: it comes back bare, and nothing is made for it
        again = list(keeper.slot_entity[thing])
        row = bag.slots.pop(at)
        c.g.play(seconds=0.5)
        assert keeper._away == {thing: GUN}
        keeper.on.pop(thing)
        bag.slots[at] = row
        c.g.play(seconds=1.5)
        assert not keeper._away and thing not in keeper.slot_entity and not keeper.mod_entity and not keeper._took
        assert all(n not in things or things[n].leaving for n in again)
        c.g.play(seconds=3.0)
        c.fine()


if __name__ == "__main__":
    words = sys.argv[1:]
    for name, test in sorted(globals().items()):
        if name.startswith("test_") and callable(test) and (not words or any(w in name for w in words)):
            test()
            M._active = None
            print("ok", name)
    print("all passed")
