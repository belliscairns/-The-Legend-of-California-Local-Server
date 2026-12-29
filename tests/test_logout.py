"""Local save and logout checks using the offline game. Run python -B -m tests.test_logout."""
import json
import math
import shutil
from types import SimpleNamespace
from unittest.mock import patch

from tests.test_persistence import CASH, FOLDER, Clock, One, P
from tests.test_gameplay import fresh
from tests.test_everything import switches
from ds import hud
from ds.unreal import actor
from ds.unreal.bitio import BitWriter

SETTINGS = {**switches(), "ALTA_SAVE_WORLD": "1", "ALTA_SURVIVAL": "1", "ALTA_WILDLIFE": "0",
            "ALTA_SPAWNS": "vendor_outpost+@650,450,0", "ALTA_LOOT": "chest_small@500,0", "ALTA_LOOT_WINDOW": "0"}     # F takes all
SETTINGS.pop("ALTA_SAVE", None)


def start(name, clock, *, resume=False):
    # Each save gets its own directory so even an old progression file is isolated.
    fresh()
    client = One(name + "/player", clock, **SETTINGS)
    return client.join(None, 0.4) if resume else client.join(seconds=0.4)


def test_logout_and_restart():
    with Clock() as clock:
        v = start("logout", clock)
        s = v.s
        assert s.keeper.progress is s.gameplay.keeper is s.progression.keeper
        for i in range(1, 8):
            s._command(f"/challenges done {i}")
        assert s.tiers.tier == 2 and s.mail.letters
        v.play(seconds=0.3)
        v.end()
        assert P.read(v.path)[1]["progression"]["parts"]["tiers"]["tier"] == 2
        assert "Took" in s._command("/mail take")
        v.play(seconds=1)
        cloth = v.count("cloth")
        v.money[CASH] = 456
        assert "saved" in s._command("/save") and v.game.addr in s.world_ready
        assert v.saved["money"]["cash"] == 456
        v.money[CASH] = 457
        s.survival.load({"hunger": 14.0})
        writer = BitWriter()
        hud._text_param(writer, "logout", True)
        s._chat(v.game.addr, 11, SimpleNamespace(name="ServerScriptSlashCommandExec",
                                                  params=writer.to_bytes(), param_bits=writer.num_bits))
        assert not s.hs_done and not s.world_ready and not s.keeper.here
        assert v.game.bunches()[-1]["close"] and v.game.bunches()[-1]["channel"] == 0
        assert v.saved["money"]["cash"] == 457
        v.join(seconds=0.3)
        assert v.money[CASH] == 457 and v.s.tiers.tier == 2
        v.money[CASH] = 458
        v.leave()
        w = start("logout", clock)
        assert w.money[CASH] == 458 and w.s.tiers.tier == 2
        assert 13 < w.s.survival.hunger.current <= 14
        assert w.count("cloth") == cloth and w.s._command("/mail take") == "Nothing to take."
        assert not w.s.errors and not w.s.keeper.stopped
        w.leave()


def test_periodic_and_shutdown():
    with Clock() as clock:
        v = start("timer", clock)
        v.money[CASH] = 777
        v.s.keeper.last = v.world.clock - P.EVERY
        v.s.keeper.look()
        v.end()
        assert v.saved["money"]["cash"] == 777
        v.s._command("/challenges done 1")
        v.money[CASH] = 778
        assert v.s.keeper.close()
        w = start("timer", clock)
        assert w.money[CASH] == 778 and "1 of 10" in w.s._command("/challenges 1")
        w.leave()


def menu_command(v, text):
    writer = BitWriter()
    hud._text_param(writer, text, True)
    for _ in range(2):
        writer.write_bit(1)
        writer.write_bytes(bytes(24))
    v.game.call(*actor.build_server_call(138, writer.num_bits, writer.to_bytes(), index_bits=8))


def test_esc_menu():
    with Clock() as clock:
        v = start("esc", clock)
        v.s.giver.commands = False
        menu_command(v, "AltaGame.Logout other")
        assert v.game.addr in v.s.world_ready
        v.money[CASH] = 654
        x, y, _ = v.world.player.position
        v.walk(x + 3000, y)
        v.play(v.world.player.position, 2.0)
        stood = tuple(v.world.player.position)
        assert stood[0] > x + 2900
        menu_command(v, "AltaGame.Logout")
        assert not v.s.world_ready and v.game.bunches()[-1]["close"]
        assert math.dist(stood, v.saved["place"]) < 1
        w = start("esc", clock, resume=True)
        assert math.dist(stood, w.world.player.position) < 1
        assert math.dist(stood, w.s.body_location) < 1
        assert w.money[CASH] == 654
        w.leave()


def test_save_failure_keeps_session():
    with Clock() as clock:
        v = start("failure", clock)
        v.end()
        with patch.object(P, "write", side_effect=OSError("full")):
            menu_command(v, "AltaGame.Logout")
            assert v.game.addr in v.s.world_ready and v.s.keeper.here
            assert "not confirmed" in v.s._command("/logout")
            assert v.game.addr in v.s.world_ready and v.s.keeper.here
        v.end()
        assert "saved" in v.s._command("/save")
        v.leave()


def test_camp_and_loot():
    with Clock() as clock:
        v = start("camp", clock)
        chest, = v.s.loot.boxes.values()
        chest.holds = {"stone": 2.0}
        v.s.loot.drop({"cloth": 5.0}, tuple(v.world.player.position))
        v.s.trade.yaw = 180.0  # keep the camp clear of the new beach finds in front of spawn
        v.s.trade.placing.put_up("processing_station_campfire")
        fire, = v.s.trade.placing.up
        position = v.world.things[fire].place
        original = v.rows
        before_pickup = v.count("cloth")
        v.leave()
        w = start("camp", clock)
        assert w.rows == original, "placed items must not also be refunded"
        restored, = w.s.trade.placing.up
        assert w.world.things[restored].place == position
        assert [b.holds for b in w.s.loot.boxes.values()] == [{"stone": 2.0}, {"cloth": 5.0}]
        for number in list(w.s.loot.boxes):              # a window opens only for somebody who stands there
            place = w.world.things[number].place
            w.world.move_player(place)
            w.play(place, seconds=0.5)
            w.s.loot.open(number)
            w.play(seconds=1.5)
            if w.s.loot.window is not None and w.s.loot.window.mine():       # a dropped sack shows what is in it (ALTA_LOOT_PANEL)
                w.s.loot.window.take_all()
                w.play(seconds=1.5)
        w.s.trade.placing.take(restored)
        w.play(seconds=1)
        after_pickup = w.count("cloth")
        w.leave()
        x = start("camp", clock)
        assert not x.s.trade.placing.up and not any(b.holds for b in x.s.loot.boxes.values())
        assert x.count("cloth") == after_pickup == before_pickup + 5, (x.count("cloth"), after_pickup, before_pickup)
        x.leave()


def test_lost_connection():
    with Clock() as clock:
        v = start("silent", clock)
        v.s._command("/challenges done 1")
        v.money[CASH] = 55
        clock.now += P.QUIET + 0.2
        v.s.send_world_heartbeats()
        # No client packets after this point. Simulated changes to the abandoned body must not stick.
        v.money[CASH] = 0
        v.s._command("/challenges done 2")
        clock.now += max(P.SILENT, v.s.GAME_TIMEOUT) + 1
        v.s.send_keepalives()
        v.end()
        assert not v.s.world_ready
        w = start("silent", clock)
        assert w.money[CASH] == 55 and "1 of 10" in w.s._command("/challenges 1")
        w.leave()


def test_legacy_progression():
    with Clock() as clock:
        folder = FOLDER / "legacy"
        P.write(1, json.dumps({"version": 1, "parts": {"unloaded": {"ok": True}}}).encode(),
                folder / "progression.json")
        v = start("legacy", clock)
        v.leave()
        assert P.read(v.path)[1]["progression"]["parts"]["unloaded"]["ok"]


if __name__ == "__main__":
    try:
        for test in (test_logout_and_restart, test_periodic_and_shutdown, test_save_failure_keeps_session,
                     test_legacy_progression, test_camp_and_loot, test_lost_connection, test_esc_menu):
            test()
            print(test.__name__, "OK")
    finally:
        fresh()
        shutil.rmtree(FOLDER, ignore_errors=True)
