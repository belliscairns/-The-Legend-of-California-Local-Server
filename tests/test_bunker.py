"""The Doomsday Bunker (ds/world/bunker.py), played with the server's own parts. Standalone: python tests/test_bunker.py [part of a name]"""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import bunker as B, events, shop_pages  # noqa: E402
from tests.test_town_chests import ON as CHESTS, go  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

F = 25
ON = {**CHESTS, "ALTA_TOWNSFOLK": "1", "ALTA_REWARDS": "1", "ALTA_MAIL": "1", "ALTA_BUNKER": "1", "ALTA_BANDITS_FIGHT": "1",
      "ALTA_BANDITS_WALK": "1", "ALTA_RESPAWN": "near", "ALTA_BUNKER_HOLD": "20"}


def press(g, number, seconds=0.5):
    """Beside it, look at it, one tap of F."""
    place = g.server.world.things[number].place
    go(g, (place[0] + 180.0, place[1], place[2]), 0.5)
    g.server.loot.feed_input((), 180.0)
    g.server.loot.feed_input((F,), 180.0)
    g.server.loot.feed_input((), 180.0)
    g.play(seconds=seconds)


def safe(g):
    """Nobody shoots the player: these tests are about the rules."""
    g.server.health.damage = lambda *a, **k: None
    g.server.mail.letters.clear()                        # without a file progression.py keeps the letters of the join before


def here(g):
    g.server.world.bunker.rng = random.Random(4)
    said = g.say("/bunker here", 1.0)
    assert "Not done" not in said and "failed" not in said, said
    b = g.server.world.bunker
    go(g, b.middle, 2.0)
    assert b.stage == 2 and all(c.number for c in b.charges) and b.plunger, (b.stage, g.faults.lines)
    return b


def kill(g):
    for t in g.server.world.bunker.alive():
        g.server.combat.strike(t.number, 10_000.0, False, (1.0, 0.0, 0.0))


def hold(g, b, charge):
    press(g, charge.number, B.SETS + 0.8)
    assert charge.since is not None, (b.work, b.stage)
    for _ in range(60):
        kill(g)
        g.play(seconds=0.5)
        if charge.held:
            return
    raise AssertionError((charge.since, charge.taken, b.result))


def letters(g):
    return [one for one in g.server.mail.waiting() if one["subject"] == B.NAME]


def test_off_without_the_switch():
    with Started(**{**ON, "ALTA_BUNKER": "0"}) as g:
        assert not hasattr(g.server.world, "bunker") and B._now is None and B.rows(None) == []
        assert g.say("/bunker").startswith("Not done")


def test_intel_from_a_stronghold():
    with Started(**ON) as g:
        safe(g)
        w, b = g.server.world, g.server.world.bunker
        for n in range(B.INTEL):
            place = b.strongholds()[0]
            assert place.tier == 4 and place.key not in b.used
            go(g, place.at, 2.0)
            spot = b._intel_place(place)
            go(g, (spot[0][0] + 180.0, *spot[0][1:]), 1.5)
            assert place.key in b.intel, (place, g.faults.lines)
            needs = w.town_chests.needs(place)
            press(g, b.intel[place.key], 6.0)
            assert needs == 0 or b.credits == n, "its guards still stand"
            w.town_chests.kills[place.key] = needs
            if b.credits == n:
                press(g, b.intel[place.key], 2.0)
                assert b.credits == n and b.work, "it takes five seconds"
                if n == 0:                               # who walks away gets nothing
                    go(g, (spot[0][0] + 900.0, *spot[0][1:]), 5.0)
                    assert b.credits == 0 and b.work is None
                    press(g, b.intel[place.key], 1.0)
                g.play(seconds=5.0)
            assert b.credits == n + 1 or b.stage == 1, (b.credits, b.work)
            assert place.key not in b.intel, "a stronghold gives one"
        g.play(seconds=6.0)
        assert b.stage == 1 and math.dist(b.middle[:2], w.player.position[:2]) >= B.AWAY - 1 and not b.intel
        assert not g.faults.lines, g.faults.lines


def test_the_whole_fight():
    with Started(**ON) as g:
        safe(g)
        told = []
        events.listen(lambda what, facts: told.append(facts["state"]), "mission")
        b, w = here(g), g.server.world
        press(g, b.plunger)
        assert b.stage == 2, "the detonator waits for the charges"
        go(g, b.middle, 0.5)
        press(g, b.charges[0].number, B.SETS + 0.8)
        g.play(seconds=6.0)
        assert 3 <= len(b.alive()) <= 4, (b.men, g.faults.lines)
        was = [math.dist(t.place, b.charges[0].at) for t in b.alive()]
        assert "hold the other" in b._set(b.charges[1])
        g.play(seconds=4.0)
        now = [math.dist(t.place, b.charges[0].at) for t in b.alive()]
        assert min(now) < min(was) - 200.0, ("they come nearer", was, now)
        for charge in b.charges:
            if charge.since is None:
                hold(g, b, charge)
            while not charge.held:
                kill(g)
                g.play(seconds=0.5)
            go(g, b.middle, 1.0)
            assert charge.chest is not None, "its War Chest"
        assert b.stage == 3
        cash = g.server.panels.purse.amounts[771]
        chest = b.charges[0].chest
        press(g, chest, 4.0)
        assert g.server.panels.purse.amounts[771] >= cash + 40 and (chest not in w.things or b.charges[0].box.holds)
        press(g, b.plunger, 1.0)
        assert b.stage == 4 and b.result == "done" and b.plunger is None and not b.men
        (letter,) = letters(g)
        assert letter["reward"]["money"] == {"coins": 500.0} and letter["reward"]["items"][0][0].startswith("crafting_recipe_"), letter
        go(g, (b.middle[0] + 12_000.0, *b.middle[1:]), 30.0)
        assert b.stage == 4
        g.play(seconds=35.0)
        assert b.stage == 0 and b.credits == 0 and len(letters(g)) == 1, "all begins anew, and it was paid once"
        assert not [x for x in w.things if w.things[x].place[:2] == (0, 0)] and not b.charges
        assert [t for t in told if t != "held"] == ["begun", "found", "charge", "charge", "charge", "done", "reset"], told
        assert not g.faults.lines, g.faults.lines


def test_they_take_it_and_it_is_set_again():
    with Started(**{**ON, "ALTA_BUNKER_HOLD": "600", "ALTA_BANDITS_FIGHT": "0", "ALTA_BANDITS_WALK": "0"}) as g:
        safe(g)
        b = here(g)
        charge = b.charges[0]
        press(g, charge.number, B.SETS + 0.8)
        go(g, (b.middle[0] * 2 - charge.at[0], b.middle[1] * 2 - charge.at[1], b.middle[2]), 1.0)      # not near it
        b._wave(charge)
        for t in b.alive():
            t.entity.position = (charge.at[0] + 200.0, charge.at[1], charge.at[2])
        g.play(seconds=5.0)
        assert 0.3 < charge.taken < 0.7, charge.taken
        g.play(seconds=6.5)
        assert charge.since is None and not charge.held and b.stage == 2
        assert "seconds" in b._set(charge), "it can be set again"


def test_falls_and_going_away():
    with Started(**{**ON, "ALTA_BUNKER_HOLD": "600"}) as g:
        safe(g)
        b = here(g)
        press(g, b.charges[0].number, B.SETS + 0.8)
        for n in range(B.FALLS + 1):
            assert b.stage == 2 and b.falls == n
            b._is_down = lambda: True
            g.play(seconds=0.6)
            b._is_down = lambda: False
            g.play(seconds=0.6)
        assert b.stage == 4 and b.result.startswith("lost") and not letters(g), (b.stage, b.falls, b.result)
        assert any(one["subject"] == "Mission failed" for one in g.server.mail.waiting())
        g.say("/bunker stop")
        b = here(g)
        press(g, b.charges[0].number, B.SETS + 0.8)
        go(g, (b.middle[0] + 7_000.0, *b.middle[1:]), B.MAY_BE_OUT - 5.0)
        assert b.stage == 2
        g.play(seconds=8.0)
        assert b.stage == 4 and "left" in b.result
        g.say("/bunker stop")
        b = here(g)
        b.elapsed = B.LIMIT - 1.0
        g.play(seconds=2.0)
        assert b.stage == 4 and "time" in b.result
        assert not g.faults.lines, g.faults.lines


def test_saved_at_every_stage():
    with Started(**ON) as g:
        safe(g)
        w = g.server.world

        def again(b):
            saved = json.loads(json.dumps(b.dump()))
            new = B.Bunker(w, g.server.loot)
            new.server = g.server
            new.load(saved)
            assert json.loads(json.dumps(new.dump())) == saved, saved
            return new
        b = w.bunker
        b.add_intel("somewhere")
        assert again(b).credits == 1 and again(b).used == ["somewhere"]
        b = here(g)
        press(g, b.charges[0].number, B.SETS + 0.8)
        new = again(b)
        assert new.stage == 2 and new.started and new.burning() is None and new.may_be_out == B.AFTER_FALL
        hold_left = b.charges[0]
        while not hold_left.held:
            kill(g)
            g.play(seconds=0.5)
        assert [c.held for c in again(b).charges] == [True, False, False]
        go(g, b.middle, 1.0)
        chest = hold_left.chest
        giver, g.server.loot.giver = g.server.loot.giver, None
        g.server.loot.open(chest)
        g.server.loot.giver = giver
        new = again(b)
        assert new.charges[0].box.holds == b.charges[0].box.holds, "what is left in it"
        b._away(chest)
        b.charges[0].box.holds = {}
        assert again(b).charges[0].empty, "an emptied one does not come back full"
        try:
            B.Bunker(w, g.server.loot).load({"stage": 2, "middle": None, "outside": None, "charges": []})
            raise AssertionError("it took nonsense")
        except (ValueError, KeyError):
            pass
        b.ready = True
        before = b.dump()
        b.load({"stage": 0})
        assert b.dump() == before, "a kept world is newer than the file"


def test_left_rejoined_and_restarted():
    """The server's own saved game and kept world, with all switches of run_everything.bat: leave in the middle, come again, restart."""
    from types import SimpleNamespace
    from tests.test_everything import switches
    from tests.test_world_start import Clock, One
    kept = dict(os.environ)
    env = {k: v for k, v in {**switches(), **ON, "ALTA_LOOT": "drops", "ALTA_SAVE_WORLD": "1"}.items() if k != "ALTA_SAVE"}

    def of(v):
        g = SimpleNamespace(server=v.s, play=lambda seconds=0.4: v.play(None, seconds), say=lambda t, seconds=0.4: (v.s._command(t), v.play(None, seconds))[0],
                            faults=SimpleNamespace(lines=[]))
        v.s.health.damage = lambda *a, **k: None
        return g

    def one(g, b, charge):
        go(g, b.middle, 1.0)
        hold(g, b, charge)
        go(g, b.middle, 1.0)
    try:
        with Clock() as clock:
            v = One("bunker", clock, **env).join()
            g = of(v)
            b = here(g)
            one(g, b, b.charges[0])
            press(g, b.charges[1].number, B.SETS + 0.8)
            assert b.charges[1].since is not None
            middle = b.middle
            v.leave()
            v.join(None)                                 # the kept world
            g, b = of(v), v.world.bunker
            assert b.stage == 2 and b.middle == middle and b.charges[0].held and len([m for m in v.world.life.managers if isinstance(m, B.Bunker)]) == 1
            v.leave()
            v = One("bunker", clock, **env).join(None)   # a restart
            g, b = of(v), v.world.bunker
            assert b.stage == 2 and b.middle == middle and [c.held for c in b.charges] == [True, False, False], b.dump()
            for charge in b.charges[1:]:
                one(g, b, charge)
            press(g, b.plunger, 1.0)
            assert b.stage == 4 and len(letters(g)) == 1
            v.leave()
            v = One("bunker", clock, **env).join(None)
            g, b = of(v), v.world.bunker
            v.play(None, 5.0)
            assert b.stage == 4 and b.owed is None and len(letters(g)) == 1, "paid once, also after a restart"
            v.leave()
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_the_next_join_of_a_kept_world():
    with Started(**ON) as g:
        b = here(g)
        events.forget()
        many = len(g.server.world.life.managers)
        assert B.joined(g.server) is b and b.stage == 2 and len(g.server.world.life.managers) == many


def test_what_the_shopkeeper_says():
    with Started(**ON) as g:
        safe(g)
        b = g.server.world.bunker
        window = type("Window", (), {"keeper": 1, "trade": g.server.trade, "turn": lambda self, page: setattr(self, "page", page)})()
        (line,) = B.rows(window)
        line.go()

        def check():
            lines = window.page.lines()
            assert lines and all(len(one.name) <= shop_pages.LETTERS and one.short for one in lines), [one.name for one in lines]
            return [one.name for one in lines]
        print("   ", check())
        b = here(g)
        print("   ", check())
        for stage in (1, 3, 4):
            b.stage = stage
            print("   ", check())
        assert len(B.STAY) <= 60


def test_there_is_room_in_the_message():
    with Started(**ON) as g:
        b = here(g)
        b.started = True
        b._wave(b.charges[0])
        b._wave(b.charges[0])
        w = g.server.world
        assert len(b.alive()) >= 5 and w.used_bits() <= w.thing_room, (len(b.alive()), g.faults.lines)
        print("   ", w.used_bits(), "of", w.thing_room, "bits,", len(b.alive()), "men")
        b._hide()
        spare = w.life.interest.spare_bits
        b._show()
        assert w.life.interest.spare_bits == spare + B.SPARE
        b._hide()
        assert w.life.interest.spare_bits == spare
        w.room_bits = w.used_bits()                      # not a bit is left: it is said, and tried again
        g.play(seconds=6.0)
        assert b.stage == 2 and not any(c.number for c in b.charges) and b.status()[0][0].startswith("Too much")
        w.room_bits += 10_000
        g.play(seconds=7.0)
        assert all(c.number for c in b.charges) and b.plunger and not b.status()[0][0].startswith("Too much")


def test_the_bang():
    """ALTA_BUNKER_BLAST: the bang is a sound that sound.py knows, and it is told at the bunker's middle; without the switch nothing."""
    from unittest.mock import patch
    from ds.world import sound
    for word in ("1", "0"):
        with Started(**ON, ALTA_BUNKER_BLAST=word, ALTA_SOUNDS="1") as g:
            safe(g)
            b, heard = here(g), []
            b.stage = 3
            real = sound.Speaker.play
            with patch.object(sound.Speaker, "play", lambda self, name, place=None: heard.append((name, place, real(self, name, place))) or True):
                b._trigger()
            bangs = [h for h in heard if "Dynamite" in h[0]]
            assert bangs == ([("Play_Wpn_Dynamite_Explosion", b.middle, True)] if word == "1" else []), heard
            assert not g.faults.lines, g.faults.lines


def test_the_sangre_elite():
    """ALTA_BUNKER_MEN=5: two men whose recipes have a number, with the very scripts of the men of danger 4, who deal 60 % more (READ)."""
    from ds.world import bandit_fight, bandits, people, spawns
    with Started(**{**ON, "ALTA_BUNKER_MEN": "5"}) as g:
        safe(g)
        assert B.men() == ("bandit_pistol_t5", "bandit_carbine_t5")
        shape = lambda name: [(i["script"], i["entry"], {k: v for k, v in i["state"].items() if k != "var_values"},
                               sorted((k, type(v).__name__) for k, v in (i["state"].get("var_values") or {}).items()))
                              for i in spawns.script_data(spawns.RECIPES[people.find(name, spawns.RECIPES)])["instances"]]
        for name in B.men():
            assert people.number_of(people.table()["people"][name]["dcr"]) is not None, name
            assert shape(name) == shape(name.replace("t5", "t4")), name      # only the count of interfaces is the recipe's own
        b = here(g)
        b.started = True
        b._wave(b.charges[0])
        g.play(seconds=1.0)
        men = b.alive()
        names = {t.number: people.name_of(t.key) for t in men}
        assert men and set(names.values()) <= set(B.men()), names
        minds = g.server.combat.bandits.minds
        for t in men:
            mind, name = minds[t.number], names[t.number]
            assert mind.shot.damage == bandits.table()[name]["damage"] * 1.6 and mind.blow == bandit_fight.MELEE[name] * 1.6 == 256.0
        assert abs(g.server.combat._felt(men[0].number, 100.0) - (10.0 if os.environ.get("ALTA_TIERS") == "1" else 100.0)) < 1e-6
    assert all(bandits.dealt(name) == (1.6 if name.endswith("t5") else 1.0) for name in bandits.table())
    with Started(**ON) as g:                             # without the word: the men of danger 4, as they were
        assert not any("t5" in name for name in B.men())


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or sys.argv[1] in name):
            test()
            print(name, "OK")
