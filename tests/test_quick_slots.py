"""The slots Q, E and T, the light in the hand and the crosshair, in the whole server with a stand-in for the game.
Standalone: PYTHONPATH=. python tests/test_quick_slots.py"""
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import crosshair, gameplay, hud_status, paper_doll as D, producer as P, quick_slots as Q, torch as T  # noqa: E402
from ds.world.inventory import AssetRef  # noqa: E402
from ds.world.item_moves import Refused  # noqa: E402
from tests.test_persistence import One  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

FIRE, HEAL, THROW, LIGHT, TAB = 0, 16, 15, 48, 53
ON = dict(ALTA_QUICK_SLOTS="1", ALTA_QUICK_HUD="all", ALTA_WINDOWS="character", ALTA_PAPER_DOLL="1", ALTA_EQUIPMENT="1",
          ALTA_WEAPON_ITEM="1", ALTA_COMBAT="1", ALTA_THROW="1", ALTA_DURABILITY="1", ALTA_GIVE_COMMANDS="1", ALTA_PICKUP="1",
          ALTA_HUD_STATUS="banner")


def started(**more):
    return Started(**{**ON, **more})


def given(g, *what):
    g.say("/clearinventory")
    for one in what:
        said = g.say("/give " + one, 1.0)
        assert said.startswith("Given"), said


def at(g, key):
    return next(n for n, row in sorted(g.server.world.bag.slots.items()) if row[1] == key)


def right_click(g, key):
    moves, slot = g.server.item_moves, at(g, key)
    done = moves._try("test", lambda: moves.use(g.server.world.bag, slot))
    g.play(seconds=0.2)
    return done


def tap(g, key, seconds=0.5):
    g.play(key, seconds=0.14)
    g.play(seconds=seconds)


def banner():
    n = hud_status._now
    return next((t for t, k in hud_status._numbers.items() if k == n.active), "")


def body(g, frame=None):
    """{script: its state} of the body as it goes to the game, read out of the server's own hooks."""
    s = g.server
    from ds.world import sim
    from ds.world.script_state import state_for
    entity, numbers = s.panels._instances

    def now(n):
        st = state_for(sim.ADIC_RECORDS[n], 2)
        st = s.body_anim.live_state(n, st) or st
        st = s.panels.live_state(n, st, entity, numbers, s.world.bag.backpack_id) or st
        return Q.live_state(n, crosshair.live_state(n, st, entity, numbers, s.body_anim, s.panels))
    return now


def test_q():
    with started() as g:
        s = g.server
        q = s.quick_slots
        assert q is not None and not q.held, g.faults.lines
        given(g, "bandage_t2 25", "heal_primitive_poultice 2")
        assert right_click(g, "bandage_t2") and q.held["heals"][1:] == ("bandage_t2", 20.0) and g.bag()["bandage_t2"] == 5
        entity = q.held["heals"][0]
        g.play(seconds=6.0)
        assert entity in s.world.producer.entities, "what is in a slot stays in the game (give._tidy)"
        hud = body(g)(279)["var_values"]
        assert hud[16].netid == 5907 and hud[30] == 20.0 and 15 not in hud and 29 not in hud
        # the place in the character window: the thing and how many
        own, box = s.paper_doll.instances("slot_tool_heals")
        assert own["state"]["branch_value"] & D.FULL_BITS and s.paper_doll.item_in("slot_tool_heals") == entity
        # at full health nothing happens, and he is told so on the screen
        tap(g, HEAL)
        assert q.count("heals") == 20 and "full health" in banner(), banner()
        s.world.apply_damage(50.0)
        tap(g, HEAL)
        assert s.item_moves.healing.busy == "bandage_t2" and "..." in banner(), banner()
        g.play(FIRE, seconds=0.14)                       # broken off: nothing is used up
        g.play(seconds=0.4)
        assert not s.item_moves.healing.busy and q.count("heals") == 20 and "broken off" in banner()
        before = s.health.current
        tap(g, HEAL, 3.4)
        assert q.count("heals") == 19 and banner() == "Bandaged"
        g.play(seconds=11.0)
        assert s.health.current > before + 30
        # more of them picked up: first onto the slot, the rest into the backpack; the notice comes all the same
        g.say("/give bandage_t2 3", 1.0)
        assert q.count("heals") == 20 and g.bag()["bandage_t2"] == 7
        # another kind changes places with it; the rest goes up onto nothing
        assert right_click(g, "heal_primitive_poultice") and q.key("heals") == "heal_primitive_poultice"
        assert g.bag()["bandage_t2"] == 27 and "heal_primitive_poultice" not in g.bag()
        # the last one is used: the slot is empty, and nothing fetches bandages but the player
        q.held["heals"] = (*q.held["heals"][:2], 1.0)
        s.world.apply_damage(60.0)
        tap(g, HEAL, 3.6)
        assert "heals" not in q.held, q.held
        g.play(seconds=11.0)
        s.world.apply_damage(60.0)
        tap(g, HEAL, 3.6)
        assert "heals" not in q.held and g.bag()["bandage_t2"] == 27 and "no bandage in its slot" in banner(), banner()
        assert right_click(g, "bandage_t2")
        tap(g, HEAL, 3.6)
        assert q.key("heals") == "bandage_t2" and q.count("heals") + g.bag()["bandage_t2"] == 26
        assert not [x for x in g.faults.lines if "QUICK" in x or "HEAL" in x or "GIVE" in x], g.faults.lines
    print("Q: OK")


def test_nothing_is_lost_or_doubled_by_the_mouse():
    with started() as g:
        s, q, bag = g.server, g.server.quick_slots, g.server.world.bag
        given(g, "bandage_t2 12", "tomahawk_t1 3", "tomahawk_t2 2", "torch 1", "stone 5")
        place = {name: D.FIRST + n for n, name in enumerate(D.PLACES)}

        def drag(src, slot, dst, to, mode=0):
            return D.answer(s.item_moves, "Move", {"SourceContainer": src, "SourceSlot": slot, "DestinationContainer": dst,
                                                   "DestinationSlot": to, "SplitMode": mode}, 0)

        def all_of(key):
            return g.bag().get(key, 0) + sum(n for _, k, n in q.held.values() if k == key)

        def no(*what):
            before = dict(bag.slots), dict(q.held)
            try:
                drag(*what)
            except Refused:
                assert (dict(bag.slots), dict(q.held)) == before
                return
            raise AssertionError(what)
        me, count = bag.backpack_id, {k: g.bag()[k] for k in ("bandage_t2", "tomahawk_t1", "tomahawk_t2", "torch", "stone")}
        no(me, at(g, "stone"), place["slot_tool_heals"], 0)
        no(me, at(g, "bandage_t2"), place["slot_auxiliary"], 0)
        no(place["slot_light"], 0, me, None)
        assert drag(me, at(g, "bandage_t2"), place["slot_tool_heals"], 0, 1) and q.count("heals") == 6     # half of them
        assert drag(me, at(g, "bandage_t2"), place["slot_tool_heals"], 0) and q.count("heals") == 12 and "bandage_t2" not in g.bag()
        assert drag(me, at(g, "tomahawk_t1"), place["slot_auxiliary"], 0) and q.key("aux") == "tomahawk_t1"
        no(me, at(g, "tomahawk_t2"), place["slot_auxiliary"], 0, 1)                # half a stack onto another kind
        assert drag(me, at(g, "tomahawk_t2"), place["slot_auxiliary"], 0) and g.bag()["tomahawk_t1"] == 3
        assert drag(place["slot_auxiliary"], 0, me, at(g, "tomahawk_t1")) and q.key("aux") == "tomahawk_t1", "changed places"
        no(place["slot_auxiliary"], 0, me, at(g, "stone"))
        assert drag(me, at(g, "torch"), place["slot_light"], 0)
        free = next(n for n in range(30) if n not in bag.slots)
        assert drag(place["slot_tool_heals"], 0, me, free, 2) and bag.slots[free][2] == 1 and q.count("heals") == 11
        assert D.answer(s.item_moves, "PrimaryAction", {"Slot": 0}, place["slot_tool_heals"]) and "heals" not in q.held
        g.play(seconds=6.0)
        assert {k: all_of(k) for k in count} == count
        assert all(row[0] in s.world.producer.entities for row in (*bag.slots.values(), *q.held.values()))
        # no free slot in the backpack: it stays where it is
        for n in range(30):
            bag.slots.setdefault(n, (at_entity := bag.slots[at(g, "stone")][0], "stone", 1000.0))
        no(place["slot_auxiliary"], 0, me, None)
    print("the mouse: OK")


def test_e():
    with started() as g:
        s, q = g.server, g.server.quick_slots
        given(g, "tomahawk_t1 3")
        tap(g, THROW, 0.3)                               # an empty slot fetches nothing
        assert "aux" not in q.held and g.bag()["tomahawk_t1"] == 3 and "nothing to throw" in banner()
        assert right_click(g, "tomahawk_t1")
        tap(g, THROW, 0.3)
        assert q.held["aux"][1:] == ("tomahawk_t1", 2.0) and s.throwing.throws + s.throwing.started >= 1 and not g.bag()
        hud = body(g)(279)["var_values"]
        assert hud[15].netid == 8491 and hud[29] == 2.0 and 3.0 <= hud[28] < 3.5 and hud[2].target == 0.0
        tap(g, THROW, 0.3)
        assert q.count("aux") == 2, "the slot waits"
        g.play(seconds=3.5)
        for left in (1.0, 0.0):
            tap(g, THROW, 3.6)
            assert q.count("aux") == left
        assert "aux" not in q.held and 15 not in body(g)(279)["var_values"]
        tap(g, THROW)
        assert "nothing to throw" in banner()
        # they come back: the first into the empty slot, a moment later; the others onto it
        for one in list(s.throwing.lying):
            s.throwing._give_back(one)
            g.play(seconds=1.0)
        have = q.count("aux") + g.bag().get("tomahawk_t1", 0) + len(s.throwing.lying)
        assert q.key("aux") == "tomahawk_t1" and have == 3, (q.held, g.bag(), s.throwing.lying)
        given(g, "candle 4")
        assert right_click(g, "candle") and q.key("aux") == "candle" and g.bag() == {"tomahawk_t1": q.bag.slots[at(g, "tomahawk_t1")][2]}
        tap(g, THROW)
        assert q.count("aux") == 4 and "Candle" in banner()
        # while a window is open the key belongs to the window
        g.play(TAB)
        right = q.count("aux"), s.throwing.started
        tap(g, THROW)
        assert (q.count("aux"), s.throwing.started) == right
        assert not [x for x in g.faults.lines if "QUICK" in x or "THROW" in x], g.faults.lines
    print("E: OK")


def test_t():
    for show in ("", "pose,hand", "real,light"):
        gameplay._last, gameplay._kept = None, {}        # a server without a save gives the next join the wear of this one
        with started(ALTA_TORCH=show) as g:
            s, q, hands = g.server, g.server.quick_slots, g.server.body_anim
            given(g, "stone 1")
            tap(g, LIGHT)
            assert not q.torch.lit and banner() == "There is no torch in its slot."
            given(g, "torch 1")
            tap(g, LIGHT)
            assert not q.torch.lit and g.bag()["torch"] == 1, "nothing fetches it but the player"
            assert right_click(g, "torch")
            pistol = next(n for n in hands.slots if n == 3)
            long_gun = next((n for n in hands.slots if n in (1, 2)), None)
            hands.select(pistol)
            g.play(seconds=1.5)
            tap(g, LIGHT, 2.5)
            assert q.torch.lit and hands.wanted == pistol, "the pistol stays beside the torch"
            now, instances = body(g), [(7, 976, {}), (9, 9, {})]
            parts = T.with_parts(instances, 3)
            if not show:
                assert parts is instances
            elif show == "pose,hand":
                assert [r[1] for r in parts] == [976, 9, 450] and now(9)["var_values"][T.LEFT_HAND].number == 3125
                assert P.ANNOUNCED[19920] == "weapon_l_socket"
            else:
                number = q.held["light"][0]
                assert [r[1] for r in parts] == [976, 9, 711, 1684] and number in Q.NUMBERS
                assert now(225)["var_values"][T.LEFT_ENTITY].entity_id == number
                # mesh and arm hang below the condition of bit 1, the flame below 12; bit 0 is the link of a copy
                assert [r[2]["branch_value"] for r in parts[2:]] == [0b1000000000111, 0b10001]
                assert [i["script"] for i in q.torch.scripts(number)] == [160, 15, 1358]
            wear = s.gameplay.durability
            g.play(seconds=10.0)
            left = wear.left(q.held["light"][0])
            assert 98.5 < left < 99.2, left
            tap(g, LIGHT)
            assert not q.torch.lit and T.with_parts(instances, 3) is instances and T.LEFT_ENTITY not in now(225)["var_values"]
            g.play(seconds=3.0)
            assert wear.left(q.held["light"][0]) >= left - 0.11, "out: it does not wear"
            # a long gun makes room and comes back; taking it in the hand puts the torch away
            if long_gun:
                hands.select(long_gun)
                g.play(seconds=1.5)
                tap(g, LIGHT, 1.0)
                assert q.torch.lit and hands.wanted == 0
                tap(g, LIGHT, 1.0)
                assert hands.wanted == long_gun
                tap(g, LIGHT, 1.0)
                hands.select(long_gun)
                g.play(seconds=0.5)
                assert not q.torch.lit and hands.wanted == long_gun
            # burned out
            hands.select(0)
            g.play(seconds=1.5)
            wear.state[q.held["light"][0]]["now"] = 0.15
            tap(g, LIGHT, 3.0)
            assert not q.torch.lit and "burned out" in banner()
            tap(g, LIGHT)
            assert not q.torch.lit
            # taken out of the slot while it burns, and down on the ground
            wear.state[q.held["light"][0]]["now"] = 50.0
            tap(g, LIGHT)
            assert q.torch.lit
            q.off("slot_light", None)
            assert not q.torch.lit and g.bag()["torch"] == 1
            assert right_click(g, "torch")
            tap(g, LIGHT)
            assert q.torch.lit
            s.world.apply_damage(1000.0)
            g.play(seconds=1.0)
            assert not q.torch.lit and q.key("light") == "torch", "out, and still his"
            assert not g.faults.lines, g.faults.lines
    print("T: OK")


SAVED = dict(ALTA_SAVE_WORLD="1", ALTA_TRADE="1", ALTA_CHALLENGES="1", ALTA_HEALING="1", **ON)


def test_saved_and_back():
    with Clock() as clock:
        v = One("quick", clock, **{**SAVED, "ALTA_QUICK_SLOTS": "0"}).join()

        def have(v, key):
            q = v.s.quick_slots
            return v.count(key) + (sum(n for _, k, n in q.held.values() if k == key) if q else 0)
        for what in ("tomahawk_t1 2", "bandage_t2 7", "torch 1"):
            v.s.giver.give(*[f(x) for f, x in zip((str, float), what.split())])
            v.play(None, 1.0)
        assert v.s.quick_slots is None
        v.s.throwing.use("tomahawk_t1")
        many = have(v, "bandage_t2")
        v.leave()
        # an older file: what E threw goes into the slot
        w = One("quick", clock, **SAVED).join()
        q = w.s.quick_slots
        assert q.held["aux"][1:] == ("tomahawk_t1", 2.0) and w.count("tomahawk_t1") == 0
        for key in ("bandage_t2", "torch"):
            slot = next(n for n, row in w.world.bag.slots.items() if row[1] == key)
            q.put(slot)
        wear = w.s.gameplay.durability
        wear._row(q.held["light"][0], "torch")["now"] = 41.5
        w.play(None, 1.0)
        held = {k: row[1:] for k, row in q.held.items()}
        w.leave()
        for again in (False, True):
            x = One("quick", clock, **SAVED) if again else w
            x.join()
            q = x.s.quick_slots
            assert {k: row[1:] for k, row in q.held.items()} == held, (again, q.held)
            assert x.s.gameplay.durability.left(q.held["light"][0]) == 41.5, again
            assert have(x, "bandage_t2") == many and have(x, "tomahawk_t1") == 2 and have(x, "torch") == 1, (again, q.held, x.rows)
            assert all(row[0] in x.world.producer.entities for row in q.held.values()), again
            assert {row[0] for row in q.held.values()} <= set(Q.NUMBERS)
            x.play(None, 1.0)
            x.leave()
        # with the switch off for one run they wait in the file, and are there again
        y = One("quick", clock, **{**SAVED, "ALTA_QUICK_SLOTS": "0"}).join()
        assert y.s.quick_slots is None and y.count("torch") == 0
        y.leave()
        z = One("quick", clock, **SAVED).join()
        assert {k: row[1:] for k, row in z.s.quick_slots.held.items()} == held
        # a row nobody can use is not lost and stops nothing
        q = z.s.quick_slots
        q.held.clear()
        q.load({"slots": {"heals": ["no_such_thing", 3], "aux": 7, "light": ["torch", 1.0, 12.0, 100.0]}})
        assert q.key("light") == "torch" and q.dump()["slots"]["heals"] == ["no_such_thing", 3] and q.dump()["slots"]["aux"] == 7
        # without a register of the character they go into the saved backpack, once
        q.held.clear()
        q.odd.clear()
        q.load({"slots": {"heals": ["bandage_t2", 5]}})
        assert z.s.keeper._outside() == []
        q.saved = False
        assert z.s.keeper._outside() == [(None, "bandage_t2", 5.0)]
        q.saved = True
        z.leave()
    print("saved and back: OK")


def test_pictures_without_a_number():
    with started(ALTA_QUICK_HUD="icons") as g:
        given(g, "dynamite 2", "torch 1")
        assert right_click(g, "dynamite") and 15 not in body(g)(279)["var_values"], "`icons` announces nothing"
        os.environ["ALTA_QUICK_HUD"] = "icons,more"
        assert body(g)(279)["var_values"][15].netid == 19905 and 19905 in P.ANNOUNCED
        right_click(g, "torch")
        assert body(g)(279)["var_values"][17].netid == 6874 and 29 not in body(g)(279)["var_values"]
        g.server.quick_slots.off("slot_auxiliary", None)
        body(g)(279)
        assert not [n for n in P.ANNOUNCED if 19900 <= n < 20000], "a picture that is gone costs nothing"
    print("pictures without a number: OK")


def test_each_word_of_the_hud_by_itself():
    """`more` for the lantern, `cooldown` alone: what is sent, and that nothing is without the word."""
    from ds.world import sim, torch_more
    from ds.world.script_state import state_for
    with started(ALTA_QUICK_HUD="icons,counts", ALTA_DURABILITY="0", ALTA_TORCH_BURN="1", ALTA_TORCH="real,light",
                 ALTA_TORCH_LANTERN="light") as g:
        s, q = g.server, g.server.quick_slots

        def hud(words):
            os.environ["ALTA_QUICK_HUD"] = words
            return body(g)(279)["var_values"]
        hud("all")
        assert Q.shows() == set(Q.KNOWN)
        given(g, "weapon_lantern 1", "torch 1", "tomahawk_t1 3")
        # the lantern: `icons` has no number for it, `more` announces one while it is in the slot
        assert right_click(g, "weapon_lantern") and 17 not in hud("icons,counts")
        assert hud("icons,counts,more")[17].netid == 19901 and 19901 in P.ANNOUNCED
        assert right_click(g, "torch") and hud("icons,counts,more")[17].netid == 6874 and 19901 not in P.ANNOUNCED
        # burned out: its picture stays, as in the game
        torch_more._lefts(q)[q.held["light"][0]] = 0.0
        assert q.torch._broken() and hud("icons,counts")[17].netid == 6874 and q.key("light") == "torch"
        # the clock over E: a number and a chaser, of the kinds the game has recorded for these two members
        hud("icons,counts")
        assert right_click(g, "tomahawk_t1")
        tap(g, THROW, 0.3)
        off, on = hud("icons,counts"), hud("icons,counts,cooldown")
        assert 28 not in off and 2 not in off and {k: on[k] for k in off} == off and set(on) - set(off) == {2, 28}
        assert on[28] == q.cool[0] > 0 and on[2].target == 0.0
        kinds = state_for(sim.ADIC_RECORDS[279], 2)["var_kinds"]
        assert len(kinds) == Q.HUD_MEMBERS and kinds[28] != kinds[2], (kinds[28], kinds[2])
        q.off("slot_auxiliary", None)
        gone = hud("icons,counts,cooldown")
        assert 28 not in gone and 2 not in gone, "no clock over an empty slot"
        assert not g.faults.lines, g.faults.lines
    print("each word of the HUD: OK")


def test_crosshair():
    with started(ALTA_CROSSHAIR="hide,cross") as g:
        s, hands = g.server, g.server.body_anim
        g.play(seconds=1.0)
        entity, numbers = s.panels._instances
        assert 876 in numbers and all(n < numbers[876] for net, n in numbers.items() if net in (9, 225, 279, 34, 12)), numbers
        now = body(g)
        hands.select(3)
        g.play(seconds=1.5)
        hud, cross = now(279), now(876)
        assert hud["branch_value"] >> 71 & 1 and not hud["branch_value"] >> 65 & 1 and cross["branch_value"] == 7
        assert vars(hud["var_values"][10]) == vars(cross["var_values"][0])
        hands.select(0)
        g.play(seconds=1.5)
        hud = now(279)
        assert not hud["branch_value"] >> 71 & 1 and 10 not in hud["var_values"] and now(876)["branch_value"] == 0
        g.play(TAB, seconds=0.14)
        assert now(279)["branch_value"] >> 65 & 1
        g.play(seconds=0.3)
        g.play(TAB, seconds=0.14)
        assert not now(279)["branch_value"] >> 65 & 1
        assert not g.faults.lines or not [x for x in g.faults.lines if "failed" in x or "876" in x], g.faults.lines
    state = {"var_members": 42, "branch_value": 5}
    assert crosshair.live_state(279, state, 3, {}, None, None) is state and crosshair.body_scripts("1,279") == "1,279"
    print("crosshair: OK")


def test_the_command():
    with started() as g:
        q = g.server.quick_slots
        given(g, "bandage_t2 5", "torch 1")
        assert "Q Bandage x5, E empty, T empty" in g.say("/slots put bandage"), g.say("/slots")
        assert "light is on" not in g.say("/slots light") and right_click(g, "torch")
        assert "light is on" in g.say("/slots light") and q.key("light") == "torch"
        assert "Q empty" in g.say("/slots off q") and g.bag()["bandage_t2"] == 5
        assert "Not done" in g.say("/slots off q") or "nothing" in g.say("/slots off q")
        assert "light is off" in g.say("/slots light")
        # many torches lit one after the other: each number is used once
        seen = {q.number() for _ in range(40)}
        assert len(seen) == 40
    print("/slots: OK")


def test_what_the_checker_found():
    from types import SimpleNamespace
    with started(ALTA_TIMBER="1", ALTA_GATHER="1") as g:
        s, q, bag, hands = g.server, g.server.quick_slots, g.server.world.bag, g.server.body_anim
        # the last free place belongs to what was given a moment ago: it was taken away for a stack out of a slot
        given(g, "bandage_t2 5", "stone 5", "torch 1")
        assert right_click(g, "bandage_t2")
        size, stone = bag.kind["slot_count"], bag.slots[at(g, "stone")][0]
        while len(bag.slots) < size - 1:
            bag.slots[next(n for n in range(size) if n not in bag.slots)] = (stone, "stone", 1000.0)
        assert s.giver.try_give("iron_bar", 1).startswith("Given") and s.giver.waiting
        free = next(n for n in range(size) if n not in bag.slots)
        for to in (None, free):
            try:
                q.take_off("heals", to)
                raise AssertionError("there was no room")
            except Refused:
                assert q.count("heals") == 5
        g.play(seconds=1.5)
        assert g.bag()["iron_bar"] == 1 and q.count("heals") == 5
        # and when something else does fill it, what was given waits for a place and is not destroyed
        del bag.slots[max(n for n, row in bag.slots.items() if row[1] == "stone")]
        assert s.giver.try_give("copper_bar", 1).startswith("Given")
        free = next(n for n in range(size) if n not in bag.slots)
        bag.slots[free] = (stone, "stone", 1000.0)       # as a hat taken off or a stack split would
        version = s.panels.version
        g.play(seconds=3)
        assert [row[1] for row in s.giver.waiting] == ["copper_bar"] and s.panels.version - version < 3, (s.giver.waiting, s.panels.version - version)
        assert s.giver.waiting[0][0] in s.world.producer.entities
        del bag.slots[free]
        g.play(seconds=1.5)
        assert not s.giver.waiting and sum(row[2] for row in bag.slots.values() if row[1] == "copper_bar") == 1, g.bag()
        # a row of another version that waits in the file is not pushed out by what is in the slot now
        given(g, "torch 1")
        q.odd.append(("heals", ["from_another_version", 3]))
        saved = q.dump()
        assert saved["slots"]["heals"][:2] == ["bandage_t2", 5] and saved["odd"] == [["heals", ["from_another_version", 3]]]
        q.held.clear(), q.odd.clear()
        q.load(saved)
        assert q.key("heals") == "bandage_t2" and q.dump() == saved
        # with a log on the shoulder T does nothing: putting the light away took a rifle into the hands that carry
        hands.select(1)
        g.play(seconds=1.5)
        assert right_click(g, "torch")
        tap(g, LIGHT, 1.0)
        assert q.torch.lit and hands.wanted == 0
        s.timber.hand = SimpleNamespace(sled=None, pos=(0.0, 0.0, 0.0), yaw=0.0)
        tap(g, LIGHT, 1.0)
        assert q.torch.lit and hands.wanted == 0 and "carry" in banner()
        q.torch.out("burned out")
        assert hands.wanted == 0
        tap(g, LIGHT, 1.0)
        assert not q.torch.lit
        s.timber.hand = None
        # nor while something is being put up
        menu = SimpleNamespace(shown=object())
        real, s.trade.placing.building = s.trade.placing.building, SimpleNamespace(menu=menu)
        q.torch.feed_input((), False), q.torch.feed_input((LIGHT,), False)
        assert not q.torch.lit
        menu.shown = None
        q.torch.feed_input((), False), q.torch.feed_input((LIGHT,), False)
        assert q.torch.lit
        s.trade.placing.building = real
    print("what the checker found: OK")


def test_off_is_off():
    with started(ALTA_QUICK_SLOTS="0") as g:
        s = g.server
        assert s.quick_slots is None and Q.now() is None
        given(g, "bandage_t2 5", "tomahawk_t1 2", "torch 1")
        s.world.apply_damage(50.0)
        tap(g, HEAL, 3.5)
        assert g.bag()["bandage_t2"] == 4
        tap(g, THROW, 0.5)
        assert g.bag()["tomahawk_t1"] == 1
        state = {"var_members": 42}
        assert Q.live_state(279, state) is state and len(s.paper_doll.instances("slot_light")) == 1
        tap(g, LIGHT)
        assert not [n for n in P.ANNOUNCED if 19900 <= n < 20000]
    print("off is off: OK")


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
    print("ALL OK")
