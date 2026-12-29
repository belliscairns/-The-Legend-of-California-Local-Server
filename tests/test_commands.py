"""The chat commands (ds/world/commands.py).
Run: PYTHONPATH=. .venv/Scripts/python.exe tests/test_commands.py"""
import logging
import math
import os
import random
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import animals, combat, commands as K, give, inventory as inv, loot as L, people, purse, spawns as S, weapons as W  # noqa: E402
from ds.world.health import PlayerHealth  # noqa: E402
from ds.world.item_moves import ItemMoves  # noqa: E402
from ds.world.sim import Simulation  # noqa: E402

START = S.COAST_SPAWN
ENV = {"ALTA_PEOPLE": "live,pose", "ALTA_COMBAT": "1", "ALTA_ANIMALS": "wander", "ALTA_GIVE_COMMANDS": "1", "ALTA_GIVE": "",
       "ALTA_WEAPON_ITEM": "1"}


class at_work:
    def __enter__(self):
        self.before = {k: os.environ.get(k) for k in ENV}
        os.environ.update(ENV)

    def __exit__(self, *_):
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def game(items=(("stone", 3),), **more):
    """What the server has in a join, with a stand-in for the HUD."""
    world = Simulation(health=PlayerHealth())
    world.start, world.player, world.bag = START, SimpleNamespace(position=START), inv.Bag(items)
    for e in world.bag.entities():
        world.producer.add_entity(e)
    hud = SimpleNamespace(version=0, purse=purse.Purse({"cash": 125.0}))
    hud._changed = lambda: setattr(hud, "version", hud.version + 1)
    anim = W.WeaponAnimation({3: "pistol_single_action", 1: "rifle_lever_action"}, items=True)
    giver = give.Giver(world, hud, 3)
    ds = SimpleNamespace(world=world, panels=hud, body_anim=anim, giver=giver, heartbeats_sent=5, errors=0,
                         loot=L.Loot(world, giver, None, random.Random(1)),
                         item_moves=ItemMoves(world, hud._changed, 3, W.equipper(anim, world.bag, 3)))
    ds.combat = combat.Combat(world, anim, ds.loot, None, random.Random(1))
    for k, v in more.items():
        setattr(ds, k, v)
    return ds, K.Commands(ds, random.Random(2))


def step(world, seconds):
    for _ in range(round(seconds * 20)):
        world.step(0.05)


def kinds(ds):
    return sorted(people.name_of(t.key) for t in ds.world.things.values())


def test_go_and_the_rest():
    from ds import normal_start, switches
    with at_work():
        ds, c = game()
        moved = []
        ds.world.move_body = lambda place: moved.append(place) or True
        said = c.run("go", "tree")
        from ds.world import foliage
        if foliage.load() is not None:
            tree = min((t for t in foliage.load().things if t.kind == "tree"), key=lambda t: math.dist(moved[0][:2], (t.x, t.y)))
            far = math.dist(moved[0][:2], (tree.x, tree.y)) - tree.radius
            assert "m from Wood_" in said and 60 < far < 120, (said, far)
        c.run("spawn", "chest")
        said, chest = c.run("go", "chest"), next(iter(ds.world.things.values()))
        assert said.startswith("2.0 m from chest_small") and 190 < math.dist(moved[-1][:2], chest.place[:2]) < 210, said
        assert c.run("go", "4711").startswith("Not done: there is no 4711") and c.run("go").startswith("Not done: say what")
        c.run("clearinventory")
        assert c.run("testkit", "throw").startswith("The test gear is in your backpack: 4") and "one of these" in c.run("testkit", "x")
        assert all(item.split("*")[0] in inv.ITEMS for kit in normal_start.TEST_KITS.values() for item in kit.split(","))
        assert "GIVE_COMMANDS=1" in c.run("switches", "give") and switches.report("no such thing").startswith("No setting")
        c.run("spawn", "deer")
        os.environ["ALTA_COMBAT_ANIMALS"] = "1"
        try:
            assert (c.run("kill", "all"), c.run("kill", "animals")) == ("0 bandit(s) killed", "1 animal(s) killed"), "the doe is one, whatever parts can be hit"
        finally:
            del os.environ["ALTA_COMBAT_ANIMALS"]
    print("/go, /testkit with a word, /switches and /kill animals: OK")


def test_what_is_a_command():
    with at_work():
        _, c = game()
        assert c.answer("hello") is None and c.answer("!wow that was close") is None and c.answer("5/2 = 2.5") is None
        assert c.answer("/nonsense") == "There is no command /nonsense. /help lists them all."
        assert c.answer("/time noon").startswith("It is 12:00") and "cannot be changed yet" in c.answer("/weather rain")
        said = c.answer("/help")
        assert all("/" + n in said for n in c.names()) and max(map(len, said.split("\n"))) <= 300, said
        assert c.answer("/HELP spawn").startswith("/spawn bandit 3:") and c.answer("!help /heal").startswith("/heal")
        assert all(getattr(c, "cmd_" + n).usage.startswith("/" + n) for n in c.names())
        c.ds.world.player = None
        assert c.answer("/heal") == "Nobody is in the world yet."
    print("a command is told from talk, and /help knows them all: OK")


def test_spawn():
    with at_work():
        ds, c = game()
        c.look(0.0, 90.0)                                # he looks along +Y
        assert "1 doe in front of you" in c.answer("/spawn deer")
        doe = next(iter(ds.world.things.values()))
        assert abs(doe.place[0] - START[0]) < 1 and abs(doe.place[1] - START[1] - 800) < 1 and doe.entity.ds_data, doe.place
        assert "3 " in c.answer("/spawn bandit pistol t2 3") and kinds(ds) == ["bandit_pistol_t2"] * 3 + ["doe"]
        men = [t for t in ds.world.things.values() if t.kind == "npc"]
        assert len({t.place for t in men}) == 3 and all(abs(t.entity.rotation[1]) % 360 in (90.0, 270.0) for t in men)
        for text in ("horse", "bear", "wolf", "vendor", "chest", "barrel", "medium chest", "Short Bow", "boar", "bison", "cougar",
                     "coyote", "rabbit", "stag", "dummy", "bandit"):
            said = c.answer("/spawn " + text)
            assert said.startswith("There is now 1 "), (text, said)
        assert len(ds.loot.boxes) == 3                   # two chests and the sack with the bow
        before = len(ds.world.things)
        for text, why in (("", "say what"), ("dragon", "no such name"), ("deer 11", "1 to 10"), ("deer 0", "say what")):
            assert why in c.answer("/spawn " + text), c.answer("/spawn " + text)
        assert len(ds.world.things) == before
        assert "camp" in c.answer("/spawn camp") and len(ds.world.things) == before + 5
        ds.world.room_bits = ds.world.used_bits() + 10
        assert "no room" in c.answer("/spawn deer") and len(ds.world.things) == before + 5
        assert "1 chest_small" in c.answer("/nearby") or "chest_small" in c.answer("/nearby 30"), c.answer("/nearby 30")
        assert "loot_container" not in c.answer("/nearby 30")
    print("things are put in front of the player, each with a face to them, and a wrong name is explained: OK")


def test_a_spawned_stronghold_chest_is_not_empty():
    import random
    from ds.world import loot
    with at_work():
        ds, c = game()
        assert "1 " in c.answer("/spawn stronghold_chest")
        box = next(b for b in ds.loot.boxes.values() if b.kind == "poi_main_chest")
        rng = random.Random(5)
        assert not any(loot.roll(box.table, rng) for _ in range(20)), "without a size there is nothing in it"
        assert all(loot.roll(box.table, rng, stats=box.stats) for _ in range(50))
    print("/spawn stronghold_chest has something in it: OK")


def test_spawn_at_a_place():
    with at_work():
        ds, c = game()
        c.look(0.0, 90.0)
        said = c.run("spawn", "doe@25,-10")
        thing = ds.world.things[c.placed[-1]]
        assert said.startswith("There is now 1 doe where you said") and thing.key == "doe", said
        assert abs(thing.place[0] - START[0] - 10) < 1 and abs(thing.place[1] - START[1] - 25) < 1, (thing.place, START)
        for wrong in ("doe@", "doe@a", "doe@1,2,3", "doe@20000", "doe@25 3", "unicorn@25", "stone@25", "doe@nan"):
            assert c.run("spawn", wrong).startswith("Not done"), wrong
        assert len(ds.world.things) == 1


def test_a_window_without_its_key():
    from ds.world.panels import HudPanels
    os.environ["ALTA_WINDOWS"] = "1"
    try:
        with at_work():
            ds, c = game(panels=HudPanels())
            assert "map" in c.run("window") and c.run("window").endswith("Open: none")
            before = ds.panels.version
            assert c.run("window", "map") == "The window map is open" and ds.panels.open == "map" and ds.panels.version > before
            assert c.run("window", "Inventory") == "The window inventory is open" and ds.panels.open == "inventory"
            assert c.run("window", "inventory") == "The window inventory is closed" and ds.panels.open is None
            assert c.run("window", "door").startswith("Not done: there is no window door")
    finally:
        del os.environ["ALTA_WINDOWS"]


def test_wild_animals_make_room():
    with at_work():
        ds, c = game()
        hidden = []

        class Wild:
            def __init__(self, far):
                self.far, self.thing = far, ds.world.add_thing(S.Spawn("barrel", (START[0] + far, START[1], START[2])))

            def where(self, clock):
                return (START[0] + self.far, START[1], 0.0), 0.0
        shown = {w: w.thing.number for w in (Wild(1000), Wild(9000), Wild(5000))}
        ds.world.life = SimpleNamespace(step=lambda: None, grid=(), interest=SimpleNamespace(
            numbers=shown, hide_one=lambda r: (hidden.append(r.far), ds.world.remove_thing(shown.pop(r)))))
        ds.world.room_bits = ds.world.used_bits() + 10
        assert "1 doe" in c.answer("/spawn deer") and hidden and hidden[0] == 9000 and 1000 not in hidden, hidden
    print("the farthest wild animals make way for what is asked for: OK")


def test_everything_for_testing():
    """/test: the whole set, in front of the player wherever he is; once, however often it is asked for; /test off."""
    from ds import normal_start as N
    from ds.world import terrain
    with at_work():
        ds, c = game()
        wanted = len(S.split_spawns(N.TEST_THINGS)) + len(S.split_spawns(N.TEST_BOXES))
        said = c.answer("/test")
        assert "mailbox" in said and said.startswith(f"{wanted} test things"), said       # no mail window in this stand-in
        assert {"bandit_bow", "bear_tier2", "doe", "vendor_stable", "vendor_outpost", "barrel"} <= set(kinds(ds)), kinds(ds)
        turned = {t.key: ((t.entity.rotation or (0.0, 0.0, 0.0))[1] - c.yaw) % 360.0 for t in ds.world.things.values()}
        assert turned["stable_vendor"] == turned["outpost_vendor"] == 0.0 and turned["bow"] == turned["horse"] == 180.0, turned    # all look at him
        first = set(ds.world.things)
        assert len(ds.loot.boxes) == 6 and all(b.of_camp for b in ds.loot.boxes.values())
        assert all(terrain.land().usable(*t.place[:2]) for t in ds.world.things.values()), "none in the sea"
        far = START[0] + 60_000.0, START[1], START[2]
        ds.world.player.position = far
        c.look(0.0, 90.0)
        assert c.answer("/test").startswith(str(wanted)) and not first & set(ds.world.things) and len(ds.world.things) == wanted
        assert c.yaw == 90.0 and all(math.dist(t.place[:2], far[:2]) < 3_500 for t in ds.world.things.values())
        assert c.answer("/test now").startswith("Not done") and len(ds.world.things) == wanted
        assert c.answer("/test off") == f"The {wanted} test things are gone" and not ds.world.things and not ds.loot.boxes
        assert c.answer("/test off") == "There are no test things" and not c.placed


def test_everything_for_testing_in_a_settlement():
    """/test where the game raises the land: nothing under the ground, and as much as can be at his own height (run 110216)."""
    from ds.world import settlement_ground
    ground = settlement_ground.ground()
    if ground is None or not hasattr(ground, "_squares"):
        print("no settlements on this PC: not looked at")
        return
    with at_work():
        ds, c = game()
        ds.world.player.position = feet = (-283034.9, -60044.8, 809.0)          # the owner's own place at the Alcatraz lighthouse
        c.look(0.0, 13.5)
        said = c.answer("/test")
        things = [t.place for t in ds.world.things.values()]
        assert things and all(abs(z - ground.at(x, y)) < 1.0 for x, y, z in things), (said, things)
        level = sum(abs(z - feet[2]) <= K.LEVEL for _, _, z in things)
        assert level >= 17 and len(things) >= 18 and c.yaw == 13.5, (level, said)
        assert min(math.dist(a, b) for i, a in enumerate(things) for b in things[:i]) >= 150.0, things
        assert c.answer("/spawn deer").startswith("There is now 1 ")
        x, y, z = ds.world.things[c.placed[-1]].place
        assert abs(z - ground.at(x, y)) < 1.0, "/spawn too"
        print("in a settlement /test and /spawn use its own ground:", level, "level with him;", said)


def test_old_start_chests_stay_away():
    """A save from before 24 December holds the chests that stood at the start: the unopened ones go, everything else comes back."""
    from ds.world import local_world
    with at_work():
        for loot_is, stay in (("drops", 3), ("around", 4)):
            os.environ["ALTA_LOOT"] = loot_is
            ds, _ = game()
            x, y, z = START
            rows = [{"place": [x + ahead, y + right, z], "yaw": 0.0, "kind": kind, "name": "a box", "holds": holds}
                    for ahead, right, kind, holds in ((800, 0, "chest_small", None), (800, 300, "chest_small", {"stone": 2}),
                                                      (800, 600, None, {"stone": 2}), (8000, 0, "chest_small", None))]
            local_world.LocalWorld({"containers": rows}).restore(None, ds.loot)
            assert len(ds.loot.boxes) == stay, loot_is
        del os.environ["ALTA_LOOT"]


def test_despawn_and_target():
    with at_work():
        ds, c = game()
        c.look(0.0, 0.0)
        c.answer("/spawn barrel"), c.answer("/spawn bandit"), c.answer("/spawn chest")
        chest = list(ds.world.things)[-1]
        ds.world.move_thing(chest, (START[0], START[1] + 500, START[2]))
        c.look(-15.0, 90.0)
        assert "chest" in c.answer("/despawn") or chest not in ds.world.things
        assert chest not in ds.world.things and chest not in ds.loot.boxes
        assert "not looking at" in c.answer("/despawn")
        c.look(0.0, 0.0)
        assert "bandit" in c.answer("/kill target") and len(ds.combat.dead) == 1
        assert "(dead)" in c.answer("/nearby")
        assert c.answer("/despawn last").startswith("bandit") and kinds(ds) == ["barrel"]
        number = next(iter(ds.world.things))
        assert "nothing with the number 4711" in c.answer("/despawn 4711") and "is not last" in c.answer("/despawn it")
        assert c.answer(f"/despawn {number}") == "barrel is gone" and "nothing that you spawned" in c.answer("/despawn last")
        c.answer("/spawn deer 3")
        assert c.answer("/despawn all").startswith("3 thing") and not ds.world.things
    print("/despawn takes what is looked at, the last, all or one by number: OK")


def test_health():
    with at_work():
        ds, c = game()
        h = ds.world.health
        assert c.answer("/damage 30") == "Health: 70 of 100" and c.answer("/heal 10") == "Health: 80 of 100"
        assert c.answer("/heal") == "Health: 100 of 100" and "say how much" in c.answer("/damage")
        assert "above 0" in c.answer("/heal -5") and "not a number" in c.answer("/damage lots")
        c.answer("/kill")
        assert h.current == 0 and c.answer("/respawn").startswith("Full health") and h.current == 100
        c.answer("/spawn bandit 2")
        assert "target" in c.answer("/damage 20 him") and h.current == 100
        c.look(0.0, 0.0)
        c.answer("/spawn vendor")
        ds.world.move_thing(c.placed[-1], (START[0], START[1] + 300, START[2]))
        c.look(0.0, 90.0)
        assert "cannot be hurt" in c.answer("/damage 20 target")
        assert c.answer("/kill all") == "2 bandit(s) killed" and c.answer("/kill all") == "0 bandit(s) killed"
    print("health goes down and up, a shopkeeper stays unhurt: OK")


def test_kill_says_what_comes_next():
    """At 0 health three things can follow; the answer has to be true for the one that is switched on."""
    for downed, death, told in (("1", "0", "bleed out for 30 seconds"), ("1", "1", "bleed out for 30 seconds"),
                                ("0", "1", "back in 5 seconds"), ("0", "0", "by yourself in 5 seconds")):
        with at_work():
            before = {k: os.environ.get(k) for k in ("ALTA_DOWNED", "ALTA_PLAYER_DEATH")}
            os.environ.update(ALTA_DOWNED=downed, ALTA_PLAYER_DEATH=death)
            try:
                ds, c = game()
                h = ds.world.health
                answer = c.answer("/kill")
                assert told in answer and h.current == 0 and h.down == (downed == "1" or death == "1"), answer
                assert ("Give Up for 3 seconds" in answer) == (downed == "1"), answer
                assert "down already" in c.answer("/kill") and h.deaths == 1
                assert c.answer("/respawn").startswith("Full health") and h.current == 100 and not h.down
                assert told in c.answer("/kill")                  # and once more after getting up
            finally:
                for k, v in before.items():
                    os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    print("/kill says what comes next, with and without bleeding out: OK")


def test_money():
    with at_work():
        ds, c = game()
        assert c.answer("/money") == "Money: 125.00" and ds.panels.version == 0
        assert c.answer("/money 500") == "Money: 625.00" and ds.panels.version == 1
        assert c.answer("/money -1000") == "Money: 0.00" and c.answer("/money =12.5") == "Money: 12.50"
        line = ds.panels.purse._line({"nodes": 3}, K.CASH)
        again = ds.panels.purse.live_state(purse.COPY, dict(line, var_values={purse.COPY_CURRENCY: inv.AssetRef(K.CASH)}), 3, {})
        assert again["var_values"][purse.COPY_COUNT].amount == 12.5 and again["nodes"] == 3       # the panel's own line
        ds.panels.purse = None
        assert "switched off" in c.answer("/money 5")
    print("money is added, taken, set, and the inventory's line follows: OK")


def test_weapons():
    with at_work():
        ds, c = game([("stone", 3), ("shotgun_pump", 1)])
        anim, bag = ds.body_anim, ds.world.bag
        assert "key 1" in c.answer("/equip rifle_lever_action") and anim.wanted == 1
        assert "out of your backpack" in c.answer("/equip pump shotgun") and "shotgun_pump" in anim.slots.values(), anim.slots
        assert "on its way" in c.answer("/equip rifle_bolt_action") and "rifle_bolt_action" not in anim.slots.values()
        step(ds.world, 1.2)
        assert "rifle_bolt_action" in anim.slots.values() and anim.coming.word == "BoltAction", anim.slots
        assert "cannot be held yet" in c.answer("/equip potato") and "say which" in c.answer("/equip")
        for key in W.WEAPONS:                           # the rows of 23 December wait behind ALTA_WEAPON_MORE
            assert ("ALTA_WEAPON_MORE" in W.why_not(key)) if key in W.NEW else not W.why_not(key), (key, W.why_not(key))
        anim.slot = anim.wanted
        anim.rounds[anim.slot] = 1
        assert c.answer("/ammo 60").startswith("rifle_bolt_action is loaded: 5 of 5. Given: 60 "), c.answer("/ammo 60")
        assert anim.rounds[anim.slot] == 5
        step(ds.world, 1.0)
        assert ("ammo_rifle_tier2" in {k for _, k, _ in bag.slots.values()})
        anim.slot = anim.wanted = 0
        assert "take a gun" in c.answer("/ammo")
        bag.locked.add(0)
        assert "1 locked" in c.answer("/clearinventory") and list(bag.slots) == [0]
        ds.world.bag = None
        assert "no backpack" in c.answer("/clearinventory")
    print("weapons come out of the backpack or new, guns are loaded, the backpack is emptied: OK")


def test_animals_stand_still():
    with at_work():
        ds, c = game()
        c.answer("/spawn deer")
        doe, prod = next(iter(ds.world.things.values())), ds.world.producer
        move = doe.entity.bucket_payloads[1] if 1 in doe.entity.bucket_payloads else None
        from ds.world.producer import MOVEMENT_BUCKET
        move = doe.entity.bucket_payloads[MOVEMENT_BUCKET]

        def at(frame):
            prod.frame_index = frame
            move(frame)
            return doe.place, doe.entity.rotation
        places = [at(f) for f in range(200, 2000, 100)]
        assert len(set(places)) > 5                      # it walks
        assert "stand still" in c.answer("/freezeai")
        still = at(1900)
        assert at(5000) == still and at(9000) == still and "go on" in c.answer("/freezeai")
        after = at(9001)
        assert math.dist(after[0], still[0]) < 10        # it does not jump ahead
        assert len({at(f) for f in range(9100, 11000, 100)}) > 3
        c.answer("/freezeai on"), c.answer("/freezeai on")
        assert animals.own_time.since is not None and "write /freezeai" in c.answer("/freezeai maybe")
        game()                                           # the next game begins with animals that walk
        assert animals.own_time.since is None and animals.own_time.lost == 0
    print("/freezeai stops the animals where they are and lets them go on from there: OK")


def test_looking_about():
    with at_work():
        ds, c = game()
        ds.world.player.position = (START[0] + 300, START[1] + 400, START[2])
        c.look(350.0, -90.0)
        assert "5 m from the start, looking north (yaw -90, pitch -10)" in c.answer("/coords"), c.answer("/coords")
        assert c.answer("/nearby") == "Nothing is here"
        c.look(0.0, 0.0)
        c.answer("/spawn deer"), c.answer("/spawn barrel")
        assert "8 m ahead" in c.answer("/nearby") and "barrel" in c.answer("/nearby 1") and "doe" not in c.answer("/nearby 1")
        c.look(0.0, 90.0)
        assert "8 m left" in c.answer("/nearby")
        ds.world.room_bits = 40000
        assert c.answer("/entities").startswith("2 in the world: 1 placed animals, 1 things; ") and "% of the room" in c.answer("/entities")
        assert "no animals live here" in c.answer("/population") and "0 errors" in c.answer("/debug")
        c.cmd_debug = lambda rest: 1 / 0
        logging.disable(logging.CRITICAL)
        assert "failed on the server (ZeroDivisionError)" in c.answer("/debug")
        logging.disable(logging.NOTSET)
    print("/coords, /nearby, /entities and /debug: OK")


def test_in_the_server():
    """Typed in the chat of a whole join: the answer is a line of the chat, a long one comes in pieces."""
    from ds import hud
    from ds.unreal.bitio import BitWriter
    from tests.test_rejoin import Clock, Game, new_server, play_a_while
    lines, build = [], hud.build_chat_message
    hud.build_chat_message = lambda **line: (lines.append(line["message"]), build(**line))[1]
    try:
        with at_work(), Clock() as clock:
            server = new_server()
            g = Game(server, 50001).join()
            play_a_while(server, g, clock, 300)

            def call(name, *texts):
                w = BitWriter()
                for text in texts:
                    hud._text_param(w, text, True)
                server._chat(g.addr, 3, SimpleNamespace(name=name, params=w.to_bytes(), param_bits=w.num_bits))
                return lines[-1]
            assert call("ServerScriptSlashCommandExec", "damage 25") == "Health: 75 of 100" and server.health.current == 75
            assert call("ServerSendChatMessage", "", "!heal") == "Health: 100 of 100"
            assert call("ServerSendChatMessage", "", "hello") == "hello"
            assert call("ServerScriptSlashCommandExec", "help").startswith("Commands: ")
            assert server.panels.chat.lines[-1] == "/help spawn tells how one of them is written."     # the list takes the lines it needs
            assert server.chat_lines("a b " * 100, 300)[0].endswith("b") and max(map(len, server.chat_lines("a b " * 200, 300))) <= 300
            server.giver.commands = False
            assert "switched off" in call("ServerScriptSlashCommandExec", "heal")
    finally:
        hud.build_chat_message = build
    print("commands typed in the game's chat are answered there: OK")


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("all command tests passed")
