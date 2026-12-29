"""The rest of the fighting (swarm 13): the drawn second swing (swing.py, ALTA_SWING_SECOND), ALTA_FIGHT (fight_more.py), arrows that come
back (arrows_back.py), finishing off who is down (finish_off.py) and Berg's Mighty Pick thrown (pick_throw.py), in the whole server
with a stand-in for the game. Standalone: `python tests/test_fight_more.py [test_name ...]`."""
import logging
import math
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import arrows_back, combat as C, downed, fight_more, foliage, loot, red_message, sound, throwing, weapon_mods  # noqa: E402
from ds.world.weapons import AIM, FIRE  # noqa: E402
from tests.support import run  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import view_call  # noqa: E402
from tests.test_swing import ON, axe_out, between, hits, runs, watch  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

BASE = dict(ALTA_BLOWS="1", ALTA_BANDITS="0", ALTA_WILDLIFE="0", ALTA_TIERS="1")


class Heard:
    """What the player is told on the screen and hears, in order."""

    def __enter__(self):
        self.lines, self.sounds, self.kept = [], [], (red_message.say, sound.play)
        red_message.say = lambda text, seconds=3.0: self.lines.append(text) or True
        sound.play = lambda world, name, place=None, after=0.0: self.sounds.append((name, place)) or True
        return self

    def __exit__(self, *_):
        red_message.say, sound.play = self.kept


def here(g):
    """The game says where the player is: before that no bandit looks at anybody."""
    g.game.call(*view_call(*up(g.server.world.player.position)))
    g.play(seconds=0.3)


def man(g, key="bandit", health=5000.0):
    one = next(t for t in g.server.world.things.values() if t.key == key)
    one.health = health
    return one


# -- the second swing --
def held_swings(**env):
    with Started(**{**ON, **env}) as g:
        a, who = axe_out(g)
        rows = watch(g, 100, lambda i: (FIRE,) if i < 70 else (), who)
        assert not g.faults.lines, g.faults.lines
        return runs(rows), hits(rows)


def test_the_second_swing_changes_the_word():
    old, blows = held_swings()
    assert [r[:2] for r in old[:3]] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("Attack", "AttackHorizL")], old
    words, same = held_swings(ALTA_SWING_SECOND="windup")
    assert [r[:2] for r in words[:5]] == [("AttackWindup", "AttackHorizR"), ("Attack", "AttackHorizR"), ("AttackWindup", "AttackHorizL"),
                                          ("Attack", "AttackHorizL"), ("AttackWindup", "AttackHorizR")], words
    assert between(words[2][2], 11, 13) and between(words[3][2], 12, 14) and same == blows, (words, same, blows)
    idle, same = held_swings(ALTA_SWING_SECOND="idle")
    assert [r[:2] for r in idle[1:4]] == [("Attack", "AttackHorizR"), ("Idle", "AttackHorizR"), ("Attack", "AttackHorizL")], idle
    assert between(idle[1][2], 12, 14) and between(idle[2][2], 2, 4) and same == blows, idle
    assert held_swings(ALTA_SWING_SECOND="nonsense") == (old, blows)
    print("the second swing: a new word for the hand, and every blow lands in the message it landed in: OK")


def test_the_second_swing_needs_the_swings():
    with Started(**{**ON, "ALTA_SWING": "0", "ALTA_SWING_SECOND": "windup"}) as g:
        a, who = axe_out(g)
        one = watch(g, 60, lambda i: (FIRE,) if i < 40 else (), who)
    with Started(**{**ON, "ALTA_SWING": "0"}) as g:
        a, who = axe_out(g)
        assert watch(g, 60, lambda i: (FIRE,) if i < 40 else (), who) == one
    print("without ALTA_SWING the word does nothing: OK")


# -- blows --
def test_no_blow_through_a_tree():
    for word, lands in (("walls", False), ("meals", True), ("", True)):
        with Started(**{**ON, "ALTA_SWING": "0", "ALTA_FIGHT": word}) as g:
            a, who = axe_out(g)
            c = g.server.combat
            assert (getattr(c, "more", None) is None) is (not word)
            eye = c.eye()
            tree = SimpleNamespace(x=(eye[0] + who.place[0]) / 2, y=(eye[1] + who.place[1]) / 2, z=who.place[2], radius=15.0,
                                   height=900.0, id=1, key="t", mesh="")
            real = foliage.load()
            foliage_load, foliage.load = foliage.load, lambda: SimpleNamespace(
                around=lambda x, y, far, kind: [tree] if kind == "tree" else [], along=lambda *a: None, known=lambda *a: False)
            try:
                rows = watch(g, 40, lambda i: (FIRE,) if i < 4 else (), who)
            finally:
                foliage.load = foliage_load
            assert bool(hits(rows)) is lands, (word, hits(rows), real)
            assert not [x for x in g.faults.lines if "FIGHT" in x], g.faults.lines
    print("a tree between the axe and the man takes the blow, only with the word: OK")


def test_the_pie_counts_for_blows():
    for word, lost in (("meals", 1.25), ("", 1.0)):
        with Started(**{**ON, "ALTA_SWING": "0", "ALTA_SURVIVAL": "1", "ALTA_FIGHT": word}) as g:
            a, who = axe_out(g)
            eats = g.server.combat._meal_owner
            eats.meal, eats.step = eats.meal or SimpleNamespace(mult=1.0, seconds=9, stats={}), lambda dt: None
            eats.stat = lambda name: {"MeleeDamageMulti": 0.25, "DamageIncrease_FireFromHip": 3.0}.get(name, 0.0)
            eats._attack = ("", False)
            (_, got), = hits(watch(g, 40, lambda i: (FIRE,) if i < 4 else (), who))
            assert got == 50.0 * lost, (word, got)
            eats._attack = ("shot", False)
            (_, got), = hits(watch(g, 40, lambda i: (FIRE,) if i < 4 else (), who))
            assert got == 50.0 * (lost if word else 4.0), (word, got)
    print("the pie counts and the omelette's shot from the hip does not leak into a blow: OK")


# -- who does not know of you --
def test_the_unaware_take_more():
    for word, times in (("unaware", 1.4), ("dummy", 1.0)):
        with Started(**{**ON, "ALTA_SWING": "0", "ALTA_BANDITS": "1", "ALTA_SURVIVAL": "1", "ALTA_FIGHT": word}) as g:
            a, who = axe_out(g)
            here(g)
            c = g.server.combat
            eats, mind = c._meal_owner, c.bandits.minds[who.number]
            eats.meal, eats.step, eats.stat = object(), lambda dt: None, lambda name: 0.4 if name == fight_more.UNAWARE else 0.0
            c.bandits.see = False
            c.bandits.calm(mind, "a test")
            c.strike(who.number, 100.0)
            assert abs(5000.0 - who.health - 100.0 * times) < 0.01, (word, who.health)
            before = who.health
            c.strike(who.number, 100.0)
            assert before - who.health == 100.0, "now he knows"
            if word == "unaware":
                assert c.more.aware(who.number) is True and c.more.aware(999999) is None
                g.play(seconds=11.0)
                c.bandits.calm(mind, "a test")
                assert c.more.aware(who.number) is False
                # a shot is judged by who knew when it left: the bang itself does not take the bonus away
                c.more._shot("pistol_single_action")
                c._alarm("shot", c.eye(), None)
                c.last_weapon, before = "pistol_single_action", who.health
                c.strike(who.number, 100.0)
                assert abs(before - who.health - 140.0) < 0.01
                before = who.health
                c.strike(who.number, 100000.0)
            assert not [x for x in g.faults.lines if "FIGHT" in x], g.faults.lines
    print("who does not know of you takes the meal's 40% more, once, and not a second time: OK")


def test_the_string_and_the_blade():
    with Started(**{**BASE, "ALTA_SPAWNS": "bandit_pistol+@120,0,0,180", "ALTA_WEAPON_MODS": "1", "ALTA_FIGHT": "all"}) as g, Heard() as h:
        c, part = g.server.combat, weapon_mods._active
        part.in_hand = lambda: (1, "recurve_bow", 77)
        part.on[77] = [fight_more.STRING]
        c.last_weapon = "recurve_bow"
        assert c.more.more_unaware(True) == 1.0 and c.more.more_unaware(False) == 0.0
        who = man(g)
        part.in_hand, part.on[77] = (lambda: (1, "rifle_repeater", 77)), ["weapon_mod_repeater_carbine_bayonet"]
        g.server.body_anim.slots, g.server.body_anim.slot = {1: "rifle_repeater"}, 1
        g.server.body_anim.on_blow(C.QUICK_MELEE)
        g.play(seconds=0.3)
        assert 5000.0 - who.health == 100.0, who.health                       # READ: 20 x (1 + 4)
        assert "not counted" not in weapon_mods.effect_text(fight_more.STRING)
        assert "not counted here: the push" in weapon_mods.effect_text("weapon_mod_recurve_bow_heavy_limbs")
        fight_more.mod_went_in("weapon_mod_recurve_bow_heavy_limbs", weapon_mods.lost_of("weapon_mod_recurve_bow_heavy_limbs"))
        assert h.lines == ["Recurve bow heavy limbs: the push cannot be felt on this server"], h.lines
        os.environ["ALTA_FIGHT"] = "0"
        assert "not counted here: the stealth bonus" in weapon_mods.effect_text(fight_more.STRING)
        assert "the stab, the blade" in weapon_mods.effect_text("weapon_mod_repeater_carbine_bayonet")
    print("stealth string 100%, bayonet 100 for 20; what cannot be given is said: OK")


def test_looted_guns_have_their_mods():
    with Started(**{**BASE, "ALTA_WEAPON_MODS": "1", "ALTA_FIGHT": "looted"}) as g, Heard() as h:
        s = g.server
        key = "rifle_lever_action"
        said = loot.give_with(s.world, s.giver, key, 1, {"mods": "C_ItemMods_LinearAlwaysModRandomChance"})
        assert said.startswith("Given"), said
        g.play(seconds=1.0)
        entity = next(e for e, k, _ in s.world.bag.slots.values() if k == key)
        have = weapon_mods._active.on[entity]
        assert len(have) == 1 and weapon_mods.mods()[have[0]]["fits"] == "ItemMod_Rifle" and h.lines, (have, h.lines)
        kept = weapon_mods._active.dump()
        assert any(row[3] == have for row in kept["at"]), "saved by its place"
        os.environ["ALTA_FIGHT"] = "0"
        loot.give_with(s.world, s.giver, key, 1, {"mods": "C_ItemMods_LinearAlwaysModRandomChance"})
        assert len(weapon_mods._active.on) == 1
    print("a gun the tables give mods has one, it is saved, and none without the word: OK")


def test_the_red_line_has_the_games_names():
    """SEEN in run 235151: "Pistol single action with sa pistol quick draw grip"."""
    said, real = [], red_message.say
    red_message.say = lambda text, seconds=3.0: said.append(text)
    try:
        fight_more.say_mods("pistol_single_action", ["weapon_mod_sa_pistol_quick_draw_grip"])
    finally:
        red_message.say = real
    assert said == ["Taylor and Shaw Revolver with Quick Draw Grip"], said


def test_a_better_gun_has_more_mods():
    """ALTA_ITEM_QUALITY: the slots are the gun's own, and its quality is there before the mods are thrown."""
    key, curve = "rifle_lever_action", "C_ItemMods_LinearAlwaysModRandomChance"
    for quality, slots in (("Common", 1), ("Uncommon", 2), ("Rare", 3)):
        with Started(**{**BASE, "ALTA_WEAPON_MODS": "1", "ALTA_FIGHT": "looted", "ALTA_ITEM_QUALITY": "1", "ALTA_EQUIPMENT": "1"}) as g, Heard():
            s, many = g.server, []
            assert g.server.gear is not None
            for _ in range(12):
                before = set(weapon_mods._active.on)
                assert loot.give_with(s.world, s.giver, key, 1, {"mods": curve, "quality": quality}).startswith("Given")
                (entity,) = set(weapon_mods._active.on) - before
                have = weapon_mods._active.on[entity]
                assert weapon_mods._own(entity) == slots - 1 and len(have) <= slots
                assert len({t for m in have for t in weapon_mods.mods()[m]["tags"]}) == sum(len(weapon_mods.mods()[m]["tags"]) for m in have)
                many.append(len(have))
                s.giver.waiting.clear()
            print(f"  {quality}: {many}")
            assert max(many) == slots, (quality, many)


def test_the_dummy_says_what_a_hit_did():
    with Started(**{**BASE, "ALTA_SPAWNS": "target_dummy+@300", "ALTA_FIGHT": "dummy"}) as g, Heard() as h:
        c = g.server.combat
        one = next(t for t in g.server.world.things.values() if "dummy" in t.key)
        assert c.strike(one.number, 72.0, False, (1.0, 0.0, 0.0), 9) and c.strike(one.number, 100.0, True)
        assert h.lines == ["72 damage (9 x 8)", "100 damage, in the head"] and one.health == 9828.0, (h.lines, one.health)
        g.play(seconds=1.0)
        c.strike(one.number, 10.0)
        assert one.health == 9990.0, one.health
    print("the target dummy: the damage on the screen, whole again after a moment: OK")


# -- bandits --
def test_the_sniper_warns_and_a_miss_whizzes():
    env = {**BASE, "ALTA_SPAWNS": "sniper_tier5+@6000,0,0,180", "ALTA_BANDITS": "1", "ALTA_BANDITS_FIGHT": "1", "ALTA_FIGHT": "sniper,whizz"}
    with Started(**env) as g, Heard() as h:
        s = g.server
        band = s.combat.bandits
        here(g)
        (mind,) = band.minds.values()
        assert "sniper" in mind.name and not h.lines
        band.step = lambda dt: None                                           # he stands still for this test
        mind.alert, mind.phase = True, "fight"
        mind.seen_at = now = s.world.clock
        mind.may_fire = now + 5.0
        g.play(seconds=0.2)
        assert not h.lines, "too early"
        mind.seen_at, mind.may_fire = s.world.clock + 1.0, s.world.clock + 1.4
        g.play(seconds=0.6)
        assert h.lines == ["A sniper is aiming at you"] and [n for n, _ in h.sounds] == [fight_more.WARNING], (h.lines, h.sounds)
        del h.sounds[:]
        eye, start = s.combat.eye(), mind.eye()
        for beside, heard in ((150.0, True), (900.0, False)):
            to = (eye[0], eye[1] + beside, eye[2] + 10.0)
            size = math.dist(start, to)
            band._lands(mind, start, [tuple((q - p) / size for p, q in zip(start, to))])
            names = [n for n, _ in h.sounds]
            assert (names == ["AAE_Whizby_Bullet_Sniper"]) is heard, (beside, names)
            if heard:
                assert math.dist(h.sounds[0][1], eye) < fight_more.NEAR
            del h.sounds[:]
        assert not [x for x in g.faults.lines if "FIGHT" in x], g.faults.lines
    print("one warning for each shot of a sniper; a bullet 1.5 m past is heard, one 9 m past is not: OK")


# -- arrows --
def bow_out(g):
    s = g.server
    a = s.body_anim
    a.slots, a.slot, a.wanted, a.rounds, a.loaded = {1: "wooden_bow"}, 1, 1, {1: 1}, {1: "arrows_tier2"}
    a.fired_ammo = "arrows_tier2"
    return s, a


def shoot_down(s):
    """An arrow into the ground some metres ahead."""
    s.combat.pitch = -20.0
    s.combat.fire("wooden_bow", True, False)


def stand_at(s, place):
    s.combat.feet = lambda: tuple(place)


ARROWS = {**BASE, "ALTA_SPAWNS": "", "ALTA_TRACER": "arrow", "ALTA_AMMO": "1", "ALTA_BOW_DRAW": "0"}


def test_an_arrow_comes_back():
    with Started(**ARROWS, ALTA_ARROWS_BACK="1") as g:
        s, a = bow_out(g)
        had = g.bag().get("arrows_tier2", 0)
        shoot_down(s)
        (one,) = s.combat.arrows_back.out
        assert one.kind == "arrows_tier2" and one.number in s.world.things and one.since > s.world.clock
        assert (None, "arrows_tier2", 1.0) in s.keeper._outside() if s.keeper else arrows_back.outside(s) == [(None, "arrows_tier2", 1.0)]
        g.play(seconds=12.0)
        assert one.number in s.world.things and g.bag().get("arrows_tier2", 0) == had, "it stays longer than 8 s, and far away is not near"
        stand_at(s, one.place)
        g.play(seconds=1.0)
        assert g.bag().get("arrows_tier2", 0) == had + 1 and one.number not in s.world.things and arrows_back.outside(s) == []
        g.play(seconds=1.0)
        assert g.bag().get("arrows_tier2", 0) == had + 1, "once"
        a.fired_ammo = ""
        shoot_down(s)
        assert not s.combat.arrows_back.out, "one that cost nothing does not come back"
        assert not g.faults.lines, g.faults.lines
    print("an arrow in the ground is had again by walking to it, once: OK")


def test_an_arrow_in_somebody_and_a_full_backpack():
    with Started(**{**ARROWS, "ALTA_SPAWNS": "bandit_pistol+@800,0,0,180"}, ALTA_ARROWS_BACK="1") as g, Heard() as h:
        s, a = bow_out(g)
        who = man(g)
        s.combat.arrows_back.out.append(arrows_back.Arrow("arrows_tier1", (0.0, 0.0, 0.0), who.number, s.world.clock))
        s.combat.arrows_back.look()
        give = s.combat.arrows_back.giver.try_give
        s.combat.arrows_back.giver.try_give = lambda *a: "Not given: the backpack has no room"
        stand_at(s, who.place)
        g.play(seconds=1.0)
        assert h.lines == ["No room for your arrow"] and len(s.combat.arrows_back.out) == 1, h.lines
        s.combat.arrows_back.giver.try_give = give
        g.play(seconds=1.0)
        assert not s.combat.arrows_back.out
        s.combat.arrows_back.out.append(arrows_back.Arrow("arrows_tier1", (0.0, 0.0, 0.0), None, s.world.clock - 601.0))
        assert arrows_back.outside(s) == []
        s.combat.arrows_back.out.append(arrows_back.Arrow("arrows_tier1", (0.0, 0.0, 0.0), None, s.world.clock))
        arrows_back.over(s)
        assert arrows_back.outside(s) == [], "the next one to join finds none of them"
    print("an arrow in somebody is had at their feet; a full backpack leaves it there and says so once: OK")


def test_arrows_without_the_switch():
    with Started(**ARROWS) as g:
        s, a = bow_out(g)
        shoot_down(s)
        assert getattr(s.combat, "arrows_back", None) is None and len(s.combat.tracer.arrows) == 1 and arrows_back.outside(s) == []
        g.play(seconds=12.0)
        assert not s.combat.tracer.arrows
    print("without the switch it is gone after its 8 s: OK")


# -- down, and finished off --
def test_finishing_off():
    for on in ("1", "0"):
        with Started(**BASE, ALTA_DOWNED="1", ALTA_FINISH_OFF=on) as g:
            health = g.server.world.health
            g.say("/kill", 0.1)
            assert health.downed.phase == downed.BLEEDING
            g.server.world.hurt(500.0, "too early", "command")
            assert health.downed.phase == downed.BLEEDING, "READ: the first half second counts nothing"
            g.play(seconds=1.0)
            g.server.world.hurt(60.0, "a test", "command")
            assert health.downed.phase == downed.BLEEDING
            g.server.world.hurt(60.0, "a test", "command")
            assert health.downed.phase == (downed.DEAD if on == "1" else downed.BLEEDING), on
            assert not [x for x in g.faults.lines if "HEALTH" in x or "HURT" in x], g.faults.lines
    print("100 damage on the ground is the end, only with the switch: OK")


def test_bandits_go_on_at_who_is_down():
    """bandits.py and bandit_fight.py ask finish_off.py before they calm down."""
    for on, moves in (("1", "1"), ("0", "1"), ("1", ""), ("0", "")):
        env = {**BASE, "ALTA_BANDITS": "1", "ALTA_BANDITS_FIGHT": moves, "ALTA_PEOPLE": "live,pose", "ALTA_DOWNED": "1", "ALTA_FINISH_OFF": on,
               "ALTA_SPAWNS": "bandit_carbine_t2+@700,0,0,180"}
        with Started(**env) as g:
            here(g)
            world, health, them = g.server.world, g.server.world.health, g.server.combat.bandits
            health.current = health.maximum = 1e6
            g.play(seconds=6.0)                          # they leave alone who has just come
            (mind,) = them.minds.values()
            them.rouse(mind, "is hit")
            g.play(seconds=2.5)
            assert mind.alert, "he fights"
            g.say("/kill", 0.1)
            assert health.downed.phase == downed.BLEEDING
            shots, fell = them.shots, world.clock
            g.play(seconds=0.3)
            fights = mind.alert and getattr(mind, "phase", "fight") in ("", "fight")
            assert fights == (on == "1"), (on, moves, "at the fall itself")
            while health.downed.phase == downed.BLEEDING and world.clock - fell < 25.0:
                g.play(seconds=0.5)
            if on == "1":
                assert health.downed.phase == downed.DEAD
                assert world.clock - fell < health.downed.bleed_seconds - 1, "it was not the bleeding"
                print(f"  {'walking' if moves else 'standing'} bandit: over after {world.clock - fell:.1f} s, {them.shots - shots} shots")
                g.play(seconds=0.5)
                assert not mind.alert or mind.phase == "home", "then he leaves the dead alone"
            else:
                assert health.downed.phase == downed.BLEEDING and them.shots <= shots, "without the switch nobody shoots at who is down"
            assert not [x for x in g.faults.lines if "HEALTH" in x or "BANDIT" in x], g.faults.lines


# -- the pick, the digging, the hands --
def test_the_pick_is_thrown():
    env = {**BASE, "ALTA_SPAWNS": "bandit_pistol+@700,0,0,180;bandit_pistol+@800,100,0,180", "ALTA_THROW": "1"}
    with Started(**env) as g:
        assert "pickaxe_legendary_thrown" not in throwing.THROWN
    with Started(**env, ALTA_THROW_PICK="1", ALTA_FIGHT="throw") as g, Heard() as h:
        s = g.server
        t, a = s.throwing, s.body_anim
        key = "pickaxe_legendary_thrown"
        men = [x for x in s.world.things.values() if x.key == "bandit"]
        assert len(men) == 2, [x.key for x in s.world.things.values()]
        for one in men:
            one.health = 1000.0
        a.slots[4], a.entity[4], a.slot, a.wanted = key, 555, 4, 4
        t._held = frozenset((AIM,))
        a.on_blow(key)
        assert 4 not in a.slots and fight_more.threw(s.world, key), "it left the hand, and digs nothing"
        g.play(seconds=1.0)
        first = [1000.0 - one.health for one in men]
        assert first == [200.0, 0.0] and len(t.lying) == 1, first
        g.play(seconds=2.0)
        assert [1000.0 - one.health for one in men] == [400.0, 200.0] and ("AAE_Wpn_Pickaxe_Legendary_Explosion" in [n for n, _ in h.sounds])
        stand_at(s, t.lying[0].place)
        g.play(seconds=1.5)
        assert not t.lying and g.bag().get(key) == 1, (t.lying, g.bag())
        t._held = frozenset()
        a.on_blow("axe")
        assert not fight_more.threw(s.world, "axe")
        assert not [x for x in g.faults.lines if "THROW" in x or "FIGHT" in x], g.faults.lines
    throwing.THROWN.pop("pickaxe_legendary_thrown", None)
    print("the pick: 200 when it hits, 200 to all round it two seconds later, and back into the backpack: OK")


def test_the_hands_keep_what_others_added():
    from ds.world import weapons
    for word, kept in (("hands", True), ("", False)):
        with Started(**BASE, ALTA_FIGHT=word) as g:
            s = g.server
            bag, a = s.world.bag, s.body_anim
            before = bag.in_hands
            bag.in_hands = lambda: list(before()) + [4242]
            weapons.equipper(a, bag, s.body_entity_id)                        # as fishing.py does
            a.entity[9], a.slots[9] = 777, "axe"
            assert (4242 in bag.in_hands()) is kept and 777 in bag.in_hands(), (word, bag.in_hands())
            del a.slots[9], a.entity[9]
    print("with the fishing on, what is worn is still known to the backpack: OK")


def test_the_pull_takes_as_long_as_it_looks():
    from tests.test_bow import equip, game
    for word, seconds in (("pull", 1.0), ("", 0.5)):
        os.environ["ALTA_BOW_PULL"] = "1"
        with Heard() as h, game() as g:
            os.environ.update(ALTA_FIGHT=word, ALTA_BOW_PULL="1")
            s, hands = equip(g)
            hands.pulls = True
            assert s.bow_draw.draws == seconds
            g.play(AIM, seconds=0.1)
            g.play(AIM, FIRE, seconds=0.1)
            assert not hands.shots and ("Draw the bow further" in h.lines) is bool(word), (hands.charge, h.lines)
            g.play(AIM, seconds=0.45)
            g.play(AIM, FIRE, seconds=0.04)
            assert hands.shots == 1 and 0.3 < hands.pull < 0.95
            assert s.combat.shot_of("wooden_bow").speed == 6000.0 * hands.pull
        os.environ.pop("ALTA_BOW_PULL", None)
    print("the arms draw for the second the pull takes; a click too early says so; the arrow flies as far as it was drawn: OK")


# -- a kept world, the file, the next join; everything off --
EVERYTHING = dict(ALTA_SWING="1", ALTA_SWING_SECOND="windup", ALTA_FIGHT="all", ALTA_ARROWS_BACK="1", ALTA_FINISH_OFF="1", ALTA_THROW="1",
                  ALTA_THROW_PICK="1")


def test_a_kept_world_and_the_next_join():
    from tests.test_rejoin import Clock
    from tests.test_world_start import One, Seeded, START
    import tests.test_world_save as S
    with Seeded(), Clock() as clock:
        S.new_process()
        v = One("fight-more", clock, ALTA_WORLD_START="1", ALTA_BLOWS="1", ALTA_COMBAT="1", ALTA_PEOPLE="live,pose", ALTA_AMMO="1",
                ALTA_BANDITS="1", ALTA_BANDITS_FIGHT="1", ALTA_TRACER="arrow", ALTA_SPAWNS="bandit_pistol+@900,900,0,180", **EVERYTHING)

        def arrows():
            return sum(n for _, key, n in v.s.world.bag.slots.values() if key == "arrows_tier2")
        v.join(START, 2.0)
        more, back = v.s.combat.more, v.s.combat.arrows_back
        had = arrows()
        v.s.body_anim.fired_ammo = "arrows_tier2"
        shoot_down(v.s)
        assert len(back.out) == 1 and back.giver is v.s.giver
        v.play(None, 3.0)
        number = back.out[0].number
        v.leave()
        assert not back.out and (number is None or number not in v.s.world.things)
        v.join(START, 2.0)
        assert v.s.combat.more is more and v.s.combat.arrows_back is back and back.giver is v.s.giver and not back.out
        assert arrows() == had + 1, (had, arrows())                            # it is in the backpack now, and nowhere else
        blows = v.s.body_anim.on_blow
        assert "fight: a blow" in blows.names() and more._looks is v.s.world.producer
        v.play(None, 1.0)
        v.leave()
        v.join(START, 2.0)
        assert arrows() == had + 1, "not a second time"
        assert v.s.world_errors == 0 and not v.s.errors, (v.s.world_errors, v.s.errors)
        v.leave()
        S.new_process()
    throwing.THROWN.pop("pickaxe_legendary_thrown", None)
    print("a kept world: the arrow out there is in the backpack at the next join, once; the rules hang on the new game's weapons: OK")


def test_off_sends_the_same_bytes():
    from tests import test_swing as T
    zero = [f"{name}=0" for name in ("ALTA_SWING_SECOND", "ALTA_FIGHT", "ALTA_ARROWS_BACK", "ALTA_FINISH_OFF", "ALTA_THROW_PICK")]
    off = T._visit(T.HERE)
    assert T._visit(T.HERE, *zero) == off
    if os.path.isdir(os.path.join(T.BASE, "ds")):
        assert T._visit(T.BASE) == off, "not the bytes of the tree the work began from"
        print("off: the same bytes as in the tree the work began from: OK")
    else:
        print("off: the same bytes unset and set to 0; no older tree to compare with at", T.BASE)


if __name__ == "__main__":
    logging.basicConfig(level=logging.CRITICAL)
    run(globals(), sort=False, end="all passed")
