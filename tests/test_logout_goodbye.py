"""ALTA_LOGOUT_GOODBYE (ds/world/logout_wait.py, ds/server.py logout): a player who logged out is told to leave by a call of the game,
and the GAME closes the connection; the server closes it only for a game that did not. Finding G of the play session of 28 December 2026:
the server closed the connection itself, and the game showed the logout as "connection lost". In the real server with a saved game and
the owner's own switches (every start file, swarm17 too). Offline.
Run: PYTHONPATH=. python tests/test_logout_goodbye.py"""
import logging
import os
import re
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds import hud  # noqa: E402
from ds.unreal import actor, bunch, rpc_table  # noqa: E402
from ds.unreal.bitio import BitReader  # noqa: E402
from ds.world import logout_wait as L, persistence as P, purse  # noqa: E402
from tests import support  # noqa: E402
from tests.test_leave_and_away import Kept  # noqa: E402
from tests.test_logout import menu_command  # noqa: E402
from tests.test_world_start import Clock, One  # noqa: E402

CASH = purse.CURRENCY["cash"]
REASON_CALL, MENU_CALL = rpc_table.index_of(L.WITH_REASON), rpc_table.index_of(L.TO_THE_MENU)
PC = 11                                                  # the player controller's channel


def owner(**more) -> dict:
    """What run_server.bat sets, in its order; swarm17 comes last and support.start_file() does not read it. Nobody else walks about."""
    env = support.start_file()
    with open(os.path.join(support.ROOT, "switches", "swarm17_switches.bat"), encoding="utf-8", errors="replace") as f:
        env.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    env.pop("ALTA_SAVE", None)
    return {**env, "ALTA_SPAWNS": "", "ALTA_WILDLIFE": "0", **more}


class Heard(logging.Handler):
    """What the logout says in the server's log."""

    def __enter__(self):
        logging.Handler.__init__(self, logging.INFO)
        self.lines, self.log = [], logging.getLogger("ds.logout_wait")
        self.was = self.log.level
        self.log.setLevel(logging.INFO)
        self.log.addHandler(self)
        return self

    def emit(self, record):
        self.lines.append(record.getMessage())

    def __exit__(self, *_):
        self.log.removeHandler(self)
        self.log.setLevel(self.was)

    def said(self, words: str) -> bool:
        return any(words in line for line in self.lines)


def start(name, clock, **more):
    v = One(name, clock, **owner(**more)).join()
    v.play(None, 7.0)
    return v


def money(v):
    return v.s.panels.purse.amounts


def read_call(payload, bits):
    """One call of the server -> (number, parameter bits, parameters). The two calls of this file are read with the width their
    number is written in (rpc_table.rep_index_bits): actor.read_client_call tries widths, and takes the one bit of call 43
    for two bits behind a number of 6 bits."""
    for index in (REASON_CALL, MENU_CALL):
        r = BitReader(payload, bits)
        if r.read_bit() or not r.read_bit() or bunch.read_serialize_int_packed(r) != r.bits_left:
            break
        if r.read_bits(rpc_table.rep_index_bits(index)) == index and bunch.read_serialize_int_packed(r) == r.bits_left:
            n = r.bits_left
            return index, n, bytes(sum(r.read_bit() << k for k in range(min(8, n - 8 * i))) for i in range((n + 7) // 8))
    c = actor.read_client_call(payload, bits)
    return None if c is None else (c.rep_index, c.param_bits, c.params)


def calls(v):
    """The calls the server made on the player controller, in order: (number, parameter bits, parameters)."""
    read = (read_call(b["payload"], b["bits"]) for b in v.game.bunches() if b["channel"] == PC and not b["open"])
    return [c for c in read if c is not None]


def closes(v):
    """How often the SERVER closed the control channel: what the game calls a lost connection."""
    return sum(1 for b in v.game.bunches() if b["channel"] == bunch.CONTROL_CHANNEL_INDEX and b["close"])


def logged_out(v):
    """Esc -> Logout, and the game's 20 s (ALTA_LOGOUT_WAIT is on in the owner's start file)."""
    assert L.on(), "the owner plays with the 20 s"
    menu_command(v, "AltaGame.Logout")
    v.play(None, 19.0)
    assert v.s.world_ready and not closes(v)
    v.play(None, 1.5)


# --- the calls themselves ------------------------------------------------------------------------------------------------
def test_the_call_is_the_games_own_with_its_own_reason():
    name, payload, bits = L.goodbye_call("reason")
    number, param_bits, params = read_call(payload, bits)
    assert name == "ClientRequestDisconnectCustomReason" and number == 106 == REASON_CALL
    assert rpc_table.TABLE[106].params == (("DSTextFieldId", "Str", "in"), ("DSTextStringKey", "Str", "in"))
    assert (number, param_bits, params) == tuple(getattr(actor.read_client_call(payload, bits), k) for k in ("rep_index", "param_bits", "params"))
    r = BitReader(params, param_bits)
    texts = []
    for _ in range(2):                                   # every parameter: one bit "sent", then the string, as in the chat's call
        assert r.read_bit() == 1
        texts.append(bunch._read_fstring(r))
    assert texts == ["GameUI", "PlayerLoading.LogoutComplete"] and r.bits_left == 0, (texts, r.bits_left)
    script = os.path.join(support.ROOT, "..", "emulator_out", "swarm4", "game-side", "reader", "out", "DR_Player_Loading.txt")
    if os.path.exists(script):                           # READ: the reason of the game's own Disconnect Player Action
        with open(script, encoding="utf-8", errors="replace") as f:
            assert 'Reason: Text("GameUI", "PlayerLoading.LogoutComplete")' in f.read()


def test_the_stock_call_carries_no_reason():
    name, payload, bits = L.goodbye_call("menu")
    number, param_bits, params = read_call(payload, bits)
    assert name == "ClientReturnToMainMenuWithTextReason" and number == 43 == MENU_CALL
    assert rpc_table.TABLE[43].params == (("ReturnReason", "Text", "in"),)
    assert (param_bits, params) == (1, b"\x00"), "one bit: the reason was not sent. No engine text is written"
    assert (payload, bits) == actor.build_server_call(43, 1, b"\x00", index_bits=7)
    assert hud.build_console_message("") == actor.build_server_call(98, 1, b"\x00", index_bits=7), "the form of a text call that exists"


def test_the_words_of_the_switch():
    for word, form in (("", ""), ("0", ""), ("off", ""), ("1", "reason"), ("on", "reason"), ("Reason", "reason"), ("menu", "menu"),
                       (" MENU ", "menu"), ("perhaps", "")):
        assert support.with_env(L.goodbye_form, ALTA_LOGOUT_GOODBYE=word) == form, word
    with Kept():
        os.environ.pop("ALTA_LOGOUT_GOODBYE", None)
        assert L.goodbye_form() == "", "not set: off"


# --- in the server -------------------------------------------------------------------------------------------------------
def test_off_the_server_closes_at_once_as_before():
    with Kept(), Clock() as clock, Heard() as heard:
        v = start("off", clock)
        assert "ALTA_LOGOUT_GOODBYE" not in os.environ, "it is in no start file: new, so off until a hidden game saw it"
        logged_out(v)
        assert not v.s.world_ready and not v.s.hs_done and v.s.parting is None
        last = v.game.bunches()[-1]
        assert last["close"] and last["channel"] == 0 and closes(v) == 1
        assert not {REASON_CALL, MENU_CALL} & {n for n, _, _ in calls(v)}, "nothing new is sent"
        assert heard.said("20 s are over: saved and disconnected") and not heard.said("told to leave")
        v.end()


def test_the_game_is_told_and_leaves_by_itself():
    with Kept(), Clock() as clock, Heard() as heard:
        v = start("told", clock, ALTA_LOGOUT_GOODBYE="1")
        money(v)[CASH] = 321
        logged_out(v)
        v.end()
        # The finding: the server must not close the connection of a logout that worked. The game is told, and still there.
        assert closes(v) == 0, "the server closed the connection itself: the game shows 'connection lost'"
        assert [n for n, _, _ in calls(v)].count(REASON_CALL) == 1, "the game's own call, once"
        assert v.game.bunches()[-1]["channel"] != 0 or not v.game.bunches()[-1]["close"]
        assert v.s.world_ready and v.game.addr in v.s.hs_done and v.s.parting is not None
        assert v.file["players"]["1"]["money"]["cash"] == 321, "saved BEFORE the game is told"
        assert heard.said("the game is told to leave by itself (ClientRequestDisconnectCustomReason") and heard.said("saved and told to leave")
        assert v.s._command("/logout") == "Saved and logged out.", "asked again while it leaves: nothing more to do"
        menu_command(v, "AltaGame.Logout")
        assert [n for n, _, _ in calls(v)].count(REASON_CALL) == 1 and v.s.leaving is None, "no second call and no second countdown"
        money(v)[CASH] = 322                             # what happens until it is gone is his
        v.play(None, 0.1)
        v.game.leave()                                   # the game closes the connection: its own goodbye
        v.end()
        assert not v.s.world_ready and not v.s.hs_done and v.s.parting is None
        assert closes(v) == 0, "the server never closed it"
        assert heard.said("the game closed the connection by itself") and not heard.said("did not leave")
        assert v.file["players"]["1"]["money"]["cash"] == 322
        v.play(None, 3.0)                                # nothing comes after it
        assert closes(v) == 0 and not heard.said("did not leave")
        v.join(None)
        v.play(None, 3.0)
        assert v.s.world_ready and v.s.parting is None and money(v)[CASH] == 322 and not v.s.errors
        v.leave()


def test_a_game_that_does_not_leave_is_closed_after_two_seconds():
    with Kept(), Clock() as clock, Heard() as heard:
        v = start("stays", clock, ALTA_LOGOUT_GOODBYE="1")
        logged_out(v)
        told = len(v.game.bunches())
        assert closes(v) == 0 and v.s.world_ready
        v.play(None, 1.0)
        assert closes(v) == 0 and v.s.world_ready, "READ: the game's script gives a game 2 s to go by itself"
        money(v)[CASH] = 77
        v.play(None, 1.5)
        v.end()
        assert not v.s.world_ready and not v.s.hs_done and v.s.parting is None
        after = v.game.bunches()[told:]
        assert closes(v) == 1 and after[-1]["close"] and after[-1]["channel"] == 0, "then as before: the server closes"
        assert heard.said("did not leave by itself in 2.0 s") and not heard.said("closed the connection by itself")
        assert v.file["players"]["1"]["money"]["cash"] == 77, "noted as he was when he went"
        v.join(None)
        v.play(None, 2.0)
        assert v.s.world_ready and money(v)[CASH] == 77 and not v.s.errors
        v.leave()


def test_a_game_that_went_without_a_word():
    """ALTA_QUIET_HOLD is on in the owner's start file: the world of a game that fell silent stands still, and the plans in it.
    So the time is also looked at by the server's own clock (the loop ds/play.py runs in), which is the one that ends it here."""
    import asyncio

    async def silence(v, clock):
        assert v.s.logout(v.game.addr) and closes(v) == 0
        for n in range(75):                              # 2.5 s in which the game sends nothing more
            clock.now += 1 / 30
            v.s.send_world_heartbeats()
            await asyncio.sleep(0)
            if n == 56:
                assert v.s.world_ready and closes(v) == 0, "not before the 2 s"
        await asyncio.sleep(0)

    with Kept(), Clock() as clock, Heard() as heard:
        v = start("silent", clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
        assert os.environ.get("ALTA_QUIET_HOLD") == "1", "the owner plays with it"
        was = v.world.clock
        asyncio.run(silence(v, clock))
        v.end()
        assert v.world.clock - was < 2.0, "the world stood still meanwhile: its own plans could not have ended it"
        assert not v.s.world_ready and v.s.parting is None and closes(v) == 1
        assert heard.said("it left without closing the connection") and not heard.said("did not leave by itself")


def test_the_stock_call_on_request_and_the_chat_command():
    with Kept(), Clock() as clock, Heard() as heard:
        v = start("menu", clock, ALTA_LOGOUT_GOODBYE="menu", ALTA_LOGOUT_WAIT="0")
        assert v.s._command("/logout") == "Saved and logged out."
        sent = [(n, bits) for n, bits, _ in calls(v) if n in (REASON_CALL, MENU_CALL)]
        assert sent == [(MENU_CALL, 1)] and closes(v) == 0 and v.s.world_ready, sent
        assert heard.said("ClientReturnToMainMenuWithTextReason")
        v.game.leave()
        v.end()
        assert not v.s.world_ready and closes(v) == 0 and heard.said("closed the connection by itself")


def test_when_the_server_ends_it_does_not_wait_long():
    with Kept(), Clock() as clock:
        v = start("ends", clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
        v.s.ends_as = "stop"                             # /stop: ds/play.py logs the player out and ends 0.5 s later
        assert v.s.logout(v.game.addr) and closes(v) == 0 and v.s.parting.grace == L.GRACE_AT_THE_END < 0.5
        v.play(None, 0.45)
        v.end()
        assert closes(v) == 1 and not v.s.world_ready, "closed before the server is gone"


def test_a_stop_while_the_game_is_leaving():
    """/stop just after a logout: ds/play.py waits 1.0 s, logs out who is still there, and ends 0.5 s later."""
    for before, at_once in ((0.2, True), (0.0, False)):
        with Kept(), Clock() as clock, Heard() as heard:
            v = start("stop%d" % at_once, clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
            assert v.s.logout(v.game.addr) and v.s.parting.grace == L.GRACE
            if at_once:
                v.play(None, before + 1.0)
            v.s.ends_as = "stop"
            assert closes(v) == 0 and v.s.world_ready
            assert v.s.logout(v.game.addr)
            assert closes(v) == at_once, "told longer ago than the 0.3 s: closed now; else it still has them"
            v.play(None, 0.45)
            v.end()
            assert closes(v) == 1 and not v.s.world_ready and v.s.parting is None, "closed before the server is gone"
            assert [n for n, _, _ in calls(v)].count(REASON_CALL) == 1 and heard.said("did not leave by itself")


def test_who_is_saved_and_leaving_takes_no_harm():
    """He was told "Saved and logged out.", and he is written once more when he goes: a wolf in those 2 s must not be in that."""
    with Kept(), Clock() as clock:
        v = start("harm", clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
        health = v.world.health
        v.world.hurt(10, "a test", "fall")
        was = health.current
        assert was < health.maximum, "in the world he can be hurt"
        assert v.s._command("/logout") == "Saved and logged out."
        for kind in ("bite", "bullet", "fall", "bleeding", "hunger"):
            assert v.world.hurt(1000, "a test", kind) == was, kind
        v.world.apply_damage(1000)
        assert health.current == was
        v.game.leave()
        v.end()
        assert not v.s.world_ready and v.file["players"]["1"]["health"]["now"] == was, "saved as he was told"
        v.join(None)
        v.play(None, 3.0)
        health = v.world.health
        was = health.current
        v.world.hurt(10, "a test", "fall")
        assert health.current == was - 10, "the next time in the world he can be hurt again"
        assert v.s.logout(v.game.addr)
        v.world.hurt(5, "a test", "command")
        assert health.current == was - 15, "who types it means it"
        v.leave()


def test_the_log_of_esc_logout_says_what_was_done():
    for word, said in (("1", "told the game to leave"), ("0", "disconnected them")):
        with Kept(), Clock() as clock:
            v = start("log" + word, clock, ALTA_LOGOUT_GOODBYE=word, ALTA_LOGOUT_WAIT="0")
            with patch("ds.server.log.info") as info:
                menu_command(v, "AltaGame.Logout")
            lines = [c.args[0] % c.args[1:] for c in info.call_args_list]
            assert [x for x in lines if "Esc logout" in x] == [f"[SAVE] Esc logout saved the player and {said}"], lines
            if v.s.world_ready:
                v.game.leave()
            v.end()


def test_a_failed_save_tells_nobody():
    with Kept(), Clock() as clock:
        v = start("full", clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
        v.end()
        with patch.object(P, "write", side_effect=OSError("full")):
            assert not v.s.logout(v.game.addr)
            assert v.s.world_ready and v.s.parting is None and closes(v) == 0
            assert REASON_CALL not in [n for n, _, _ in calls(v)], "not saved: he stays, and the game is told nothing"
        v.end()
        v.leave()


def test_the_second_players_way_out_is_not_touched():
    from types import SimpleNamespace
    sent, addr = [], ("127.0.0.1", 50009)
    server = SimpleNamespace(actor_channels={PC: "pc"}, sessions={addr: object()}, hs_done={addr}, parting=None,
                             world=SimpleNamespace(clock=0.0, at=lambda when, do: None), _send_bunch=lambda *a, **k: sent.append(k["ch_index"]))
    with Kept():
        os.environ["ALTA_LOGOUT_GOODBYE"] = "1"
        server.front = SimpleNamespace(second=server)    # ds/world/second_player.py: logout_second counts on a logout that is over at once
        assert not L.goodbye(server, addr) and not sent and server.parting is None
        server.front = SimpleNamespace(second=None)      # the first player of two
        assert L.goodbye(server, addr) and sent == [PC] and L.told(server, addr) is server.parting


def test_the_next_game_is_not_the_one_that_was_told():
    with Kept(), Clock() as clock, Heard() as heard:
        v = start("next", clock, ALTA_LOGOUT_GOODBYE="1", ALTA_LOGOUT_WAIT="0")
        assert v.s.logout(v.game.addr) and v.s.parting is not None
        first = v.game
        v.join(None)                                     # the game was killed, and a new one joins inside the 2 s
        v.play(None, 4.0)
        v.end()
        assert v.s.world_ready and L.told(v.s, v.game.addr) is None, "the new game was told nothing"
        assert not any(b["close"] for b in v.game.bunches() if b["channel"] == 0), "and is not closed"
        assert not any(b["close"] for b in first.bunches() if b["channel"] == 0) and not heard.said("did not leave")
        v.leave()


if __name__ == "__main__":
    import shutil
    import traceback
    from tests.test_world_start import FOLDER
    failed = 0
    try:
        for name, test in sorted((n, t) for n, t in globals().items() if n.startswith("test_") and callable(t)):
            try:
                test()
                print("ok  ", name)
            except Exception:  # noqa: BLE001
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    finally:
        shutil.rmtree(FOLDER, ignore_errors=True)
    print("FAILED: %d" % failed if failed else "all passed")
    sys.exit(1 if failed else 0)
