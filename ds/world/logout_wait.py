"""Leaving takes 20 seconds, as the game has it (swarm 13, second round). A rule only, no new form. NOT SEEN in a game.

  ALTA_LOGOUT_WAIT=1    Esc -> Logout and /logout first count 20 s down, with a line on the screen at 20, 15, 10 and 5. The world goes on and the
                        body can be hurt. Walking stops it. Off (as before): both leave at once. It makes leaving harder: the owner's choice.

READ, reader/out/DR_Player_Loading.txt: "AltaGame.Logout" and "/logout" both only set DesireLogout [55]; then LogoutChaser runs for
MaintainOfflineBodyTime = 20 s [48], a dialogue "PlayerLoading.LogoutTitle" with a bar and the button "LogoutCancel" stands on the screen [32, 33], and only at the end
is the player disconnected [51]. On his OWN ranch, or in a stagecoach, it takes no time at all [18, 52] unless he was in a fight with players.
The dialogue is drawn by a script of the player that this server does not send, so there is no button here. OURS: walking STEP away from
the spot stops it (the game holds the player's keys back [30], so there he cannot walk; Cancel does it), and so does lying down hurt, for then
"leaving" would be a way out of a fight. INFERRED: the ranch is the claim of the kind "ranch" that he founded.
Not touched: closing the window of the game, /stop, and the second player's own way out, which leave at once. What is saved is what is there at the END.

The goodbye (swarm 18, finding G of the play session of 28 December 2026). A NEW call to the game, so behind its own switch. NOT SEEN in a game.

  ALTA_LOGOUT_GOODBYE=1    before the server closes the connection of a player who logged out, it tells the game to leave: the game's own call 106
                        ClientRequestDisconnectCustomReason("GameUI", "PlayerLoading.LogoutComplete"). The game then has 2 s to close the
                        connection by itself; only if it does not, the server closes it as before. =menu sends the stock Unreal call 43
                        ClientReturnToMainMenuWithTextReason with no reason instead. Off (as before): the server closes at once.

MEASURED, the game's own log of that session (as two readers quote it in the findings of that day): when the server closes the control channel ("Bunch.bClose == true. ChIndex == 0",
"Result=ControlChannelClose") the game calls it "FailureType = ConnectionLost ... Your connection to the host has been lost" and goes
"returning to Entry". So a logout that worked looked like a fault.
READ, how the real game ends one. DR_Player_Loading [19-22]: when the 20 s are over the script waits 0.5 s and then 2 s; in those 2 s a part
that runs on the player's own game only ("Predicting Client Only", [22]) tells its main menu OnLogoutComplete, and DR_MainMenu [93, 94]
answers with "Disconnect from Session": the GAME leaves, the server closes nothing. Only after the 2 s, for a game that is still there,
comes [51] "Disconnect Player Action" with Reason Text("GameUI", "PlayerLoading.LogoutComplete"); GameUI.csv has that row: "You have
safely logged out from the world". The same action with other reasons throws out an idle player and one an admin kicks (DR_Player_Support
[129, 137, 139]).
READ in the game's program (emulator_out/ghidra/out/step6/h2hudmessage/145fee270.c, notes in g6cadence/NOTES.md): its own call 106
ClientRequestDisconnectCustomReason(DSTextFieldId, DSTextStringKey) makes a text of the two, hands it to the part that keeps "the last
disconnect reason" (code 4), and then calls the game instance's slot +0x3f8. INFERRED: that this slot leaves the session.
READ, DR_MainMenu [74, 75, 80, 81]: any kept reason with a code other than 0 opens a window with OK, drawn as a WARNING ("UseWarningDisplay:
true"). So =1 PROBABLY ends in such a window at the menu, which a normal logout of the real game does not have: there the game left by its
own part [22] before the server's reason came. INFERRED, the window's text: two actions write it for code 4, [155] the kept reason ("You
have safely logged out from the world") and [157] Text("FrontEnd", "LoginError.ErrorCode.4"); which of them wins cannot be read there. A
picture of the menu in a hidden game must show it, with =1 and with =menu, before either goes into a start file.
INFERRED, not read: that "Disconnect Player Action" is what sends call 106 (the action takes a table and a key, the call takes a table
and a key, and no other call of the game does), and that the server waits before it closes after it.
OURS: this server does not send the script DR_Player_Loading, so the game cannot leave by its own part [22]; it gets the server's half
at once, the call, and the 2 s the game's script leaves a game to go by itself come after it instead of before. In those 2 s nothing takes
health off the player (`keeps`): he was told that he is saved and logged out, and what he is when he goes is written once more. READ
DR_PlayerBody [17]: with PersistBody false [50] the game's body is gone as soon as its player is; for a game that stays those 2 s it stands
there still, and that it takes no harm then was not read. Both texts are plain
strings, the form the chat lines go in (ds/hud.py; SEEN in a game). Call 43 is stock Unreal 5 (APlayerController): it returns to the main
menu and, in the stock program, does nothing with its reason, so the reason is left at its default (one "not sent" bit) and no engine
text (FText) is written: this server writes none anywhere. Whether this game's call 43 is the stock one was not read.
Not for the second player's game (ds/world/second_player.py logout_second), which is closed at once as before."""
from __future__ import annotations

import logging
import math
import time

from .. import switches

log = logging.getLogger("ds.logout_wait")

SWITCH = "ALTA_LOGOUT_WAIT"
SECONDS = 20.0                                           # READ, MaintainOfflineBodyTime
SAID_AT = (20, 15, 10, 5)                                # OURS
STEP, LOOK = 100.0, 0.1                                  # OURS: how far one may be shoved and still leaves; how often it is looked
STAYS, FELL = "You stay", "You cannot leave while you are down"
NOT_SAVED = "Not logged out: the save failed"


def on() -> bool:
    return switches.on(SWITCH)


def words(left: float) -> str:
    return f"Logging out in {left:.0f} s. Walk to stay"


class Wait:
    """One wish to leave. `server.leaving` is the one that counts; a new join has none (its plans went with the old one)."""

    def __init__(self, server, addr) -> None:
        self.server, self.world, self.addr = server, server.world, addr
        self._game = getattr(self.world, "things", None)
        self.at, self.ends, self.said = tuple(self.world.player.position), self.world.clock + SECONDS, SECONDS + 1.0

    def here(self) -> bool:
        return (getattr(self.server, "leaving", None) is self and self.addr in self.server.world_ready
                and getattr(self.world, "things", None) is self._game)

    def left(self) -> float:
        return max(0.0, self.ends - self.world.clock)

    def _over(self, text: str) -> None:
        from . import hud_status
        self.server.leaving = None
        hud_status.hint(text)
        log.info("[LOGOUT] %s", text)

    def look(self) -> None:
        if not self.here():
            return
        from . import hud_status
        health = self.world.health
        if health.down or health.current <= 0:
            return self._over(FELL)
        if math.dist(self.at, self.world.player.position) > STEP:
            return self._over(STAYS)
        left = self.left()
        if left <= 1e-6:
            self.server.leaving = None
            if self.server.logout(self.addr):
                log.info("[LOGOUT] 20 s are over: saved and %s", "disconnected" if told(self.server, self.addr) is None else "told to leave")
            else:
                self._over(NOT_SAVED)
            return
        now = next((n for n in SAID_AT if n < self.said and left <= n + 1e-6), None)
        if now is not None:
            self.said = min(n for n in SAID_AT if left <= n + 1e-6)
            hud_status.hint(words(self.said))
        self.world.at(self.world.clock + LOOK, self.look)


def at_once(server) -> bool:
    """READ [18]: on the player's own ranch, or in a stagecoach, there is no wait."""
    world = server.world
    if world.player is None:
        return True
    try:
        building = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
        claim = building.claim_at(*world.player.position[:2]) if building is not None else None
        if claim is not None and claim.kind == "ranch":
            return True
        from . import stagecoach
        coaches = stagecoach.of(world)
        return bool(getattr(coaches, "ride", None))
    except Exception as ex:  # noqa: BLE001 - then he waits as anywhere else
        log.warning("[LOGOUT] the land here is not known: %s: %s", type(ex).__name__, ex)
        return False


def asked(server, addr) -> str | None:
    """HOOK: server._menu_logout and commands.cmd_logout, before they leave. -> what to tell the player; None: leave now, as without the switch."""
    if not on() or told(server, addr) is not None or at_once(server):
        return None                                      # (told to leave already: server.logout answers that)
    now = getattr(server, "leaving", None)
    if now is not None and now.here():
        return words(math.ceil(now.left()))              # asking again does not begin anew, nor make it shorter
    health = server.world.health
    if health.down or health.current <= 0:
        return FELL
    server.leaving = Wait(server, addr)
    server.leaving.look()
    log.info("[LOGOUT] asked: 20 s from now, unless he walks")
    return words(SECONDS)


# --- the goodbye: the game is told to leave, and closes the connection itself (ALTA_LOGOUT_GOODBYE; see the top) -----------
GOODBYE = "ALTA_LOGOUT_GOODBYE"
REASON = ("GameUI", "PlayerLoading.LogoutComplete")      # READ [51]: the Reason of the game's own Disconnect Player Action
WITH_REASON, TO_THE_MENU = "ClientRequestDisconnectCustomReason", "ClientReturnToMainMenuWithTextReason"      # calls 106 and 43
GRACE = 2.0                                              # READ [21]: so long the game's script lets a game leave by itself (OURS: after the call)
GRACE_AT_THE_END = 0.3                                   # OURS: at /stop the server itself ends 0.5 s later (ds/play.py)
LATE = 1.0                                               # OURS: so long after that nobody has ended it: then it does not count
SILENT = 1.0                                             # OURS: a game sends something 5 times a second (CAPTURED); so long nothing: it is gone


def goodbye_form() -> str:
    """-> "" (off: the server closes at once, as before), "reason" (1, on: the game's own call 106) or "menu" (stock call 43)."""
    word = switches.text(GOODBYE).strip().lower()
    return word if word in ("reason", "menu") else "reason" if switches.is_on(word) else ""


def goodbye_call(form: str) -> tuple[str, bytes, int]:
    """-> the call's name and its content block for the player controller's channel, as ds/hud.py makes the text calls."""
    from .. import hud
    from ..unreal import rpc_table
    from ..unreal.bitio import BitWriter
    name = TO_THE_MENU if form == "menu" else WITH_REASON
    p = BitWriter()
    for text in ("",) if form == "menu" else REASON:     # "": the reason stays at its default, one bit "not sent"
        hud._text_param(p, text, False)
    return (name,) + hud._call(rpc_table.index_of(name), p)


class Goodbye:
    """The game was told to leave. `server.parting` is the one that counts. It is over when the game has closed the connection
    (server.game_left calls left), or when the time is up: then the server closes it, as it did before."""

    def __init__(self, server, addr, name: str, grace: float) -> None:
        self.server, self.world, self.addr, self.name, self.grace = server, server.world, addr, name, grace
        self.session = server.sessions.get(addr)
        self.told = time.monotonic()
        self.closed = False                              # the server closed it itself: the time was up
        self.world.parting = self                        # for `keeps`: the world knows no server

    def waited(self) -> float:
        return time.monotonic() - self.told

    def here(self) -> bool:
        """It is this connection that was told, and it is still there."""
        s = self.server
        return (getattr(s, "parting", None) is self and self.session is not None and self.addr in s.hs_done
                and s.sessions.get(self.addr) is self.session)

    def late(self) -> bool:
        return self.waited() > self.grace + LATE

    def hurry(self) -> None:
        """The server ends (/stop) while the game is still leaving: it has no 2 s any more. ds/play.py asks 0.5 s before the end."""
        if self.grace > GRACE_AT_THE_END:
            self.grace = GRACE_AT_THE_END
            self.watch()                                 # told longer ago than that: closed now

    def watch(self) -> None:
        """From now on it is looked at: with the world's steps, and by the server's own clock when the time is up. With
        ALTA_QUIET_HOLD the world of a game that fell silent stands still, and its plans with it (MEASURED in
        tests/test_logout_goodbye.py with the owner's start file): a game that went without a word would stay for 120 s."""
        try:
            import asyncio
            asyncio.get_running_loop().call_later(self.grace + 0.02, self.look)
        except RuntimeError:                             # no loop runs here (a test, another thread): the world's steps alone
            pass
        self.look()

    def look(self) -> None:
        if not self.here():
            return
        if self.waited() < self.grace - 1e-6:
            self.world.at(self.world.clock + LOOK, self.look)
            return
        self.closed = True
        quiet = time.monotonic() - getattr(self.server, "heard_at", self.told)
        if quiet > SILENT:
            log.info("[LOGOUT] the game has sent nothing for %.1f s after %s: it left without closing the connection, which is "
                     "closed here now", quiet, self.name)
        else:
            log.warning("[LOGOUT] the game did not leave by itself in %.1f s after %s: the server closes the connection, and the "
                        "game will call that a lost connection", self.waited(), self.name)
        self.server.close_connection(self.addr)

    def left(self, addr) -> None:
        """HOOK: server.game_left, before the connection is forgotten."""
        if self.server.parting is self:
            self.server.parting = None
        if addr == self.addr and not self.closed and self.server.sessions.get(addr) is self.session and not self.late():
            log.info("[LOGOUT] the game closed the connection by itself, %.2f s after %s: for the game that is no lost connection",
                     self.waited(), self.name)


def told(server, addr):
    """-> the Goodbye of this connection that is under way, or None."""
    one = getattr(server, "parting", None)
    return one if one is not None and one.addr == addr and one.here() and not one.late() else None


def keeps(world, kind: str) -> bool:
    """HOOK, hurt_door.through: this takes no health now, the player is saved and his game was told to leave. OURS, see the top.
    What somebody types (/kill, /damage) still does, as with /god. Never true without ALTA_LOGOUT_GOODBYE: nobody is told then."""
    one = getattr(world, "parting", None)
    return one is not None and kind != "command" and one.here() and not one.late()


def goodbye(server, addr) -> bool:
    """HOOK: server.logout, after the save, in place of closing the connection. -> True: the game was told to leave, and the
    closing waits for it. False: nothing was sent (the switch is off, or it could not be made): the server closes at once."""
    form = goodbye_form()
    channel = next((c for c, kind in server.actor_channels.items() if kind == "pc"), None)
    if not form or channel is None or server.sessions.get(addr) is None:
        return False
    if getattr(getattr(server, "front", None), "second", None) is server:
        return False                                     # the second player's own way out is not touched: it counts on a logout that is over at once
    stale = getattr(server, "parting", None)
    if stale is not None and stale.addr == addr and stale.session is server.sessions.get(addr):
        return False                                     # told once, and nobody ended it in time: no second call, the server closes
    try:
        from ..unreal import bunch
        name, payload, bits = goodbye_call(form)
        server._send_bunch(addr, payload, bits, ch_index=channel, name="Actor", name_index=bunch.NAME_ACTOR_HARDCODED_INDEX)
    except Exception as ex:  # noqa: BLE001 - then he leaves as before
        log.warning("[LOGOUT] the game could not be told to leave, the server closes at once: %s: %s", type(ex).__name__, ex)
        return False
    grace = GRACE_AT_THE_END if getattr(server, "ends_as", "") else GRACE
    server.parting = one = Goodbye(server, addr, name, grace)
    log.info("[LOGOUT] the game is told to leave by itself (%s, %d bits): it has %.1f s to close the connection", name, bits, grace)
    one.watch()
    return True
