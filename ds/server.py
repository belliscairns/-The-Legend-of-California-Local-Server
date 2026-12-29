"""Active local dedicated server (UDP 7777).

Drives the join sequence as far as static knowledge allows:

  handshake (M1)  --HANDSHAKE_OK-->  packet/bunch framing (packet.py) --WALL-->
  control/login (M2 logic ready)     the framing is capture-dependent

When a packet arrives it is classified: handshake packets are answered
(challenge/ack); once the handshake completes, normal packets are handed to the
PacketCodec, which currently raises at the framing wall and tells you to
capture. The DS logs exactly where it stopped so progress is visible.

Use `python -m ds` (listener.py) for pure observe/capture; this module is the
active responder.

Scope: loopback only, owner's own client.
"""
from __future__ import annotations

import argparse
import os
import asyncio
import logging
import sys

from .unreal.handshake import Handshake
from .unreal.packet import Delivery, PacketCodec, PacketError
from .unreal.bitio import BitReader
from .unreal import bunch as bunch_mod
from .unreal import control
from .unreal import actor as actor_mod
from .unreal.control import Session, LoginState
from .world.producer import WorldStateProducer
from .world.sim import Simulation
from .wirelog import WireLog, LEVELS
from .unknown import UnknownLog
from . import join_db
from . import list_answer
from . import switches

log = logging.getLogger("ds.server")

# Default script settings for the player's body (the coast spawn; see ALTA_CONTROLLER_ID in __init__).
# Extra scripts: movement (12, branch c), weapon manager (225) and the HUD (279 with bit 60, the main HUD:
# compass, health bar, hotbar; SEEN on screen 22 December 2026, run 010713). The HUD is only built when the
# body is sent in sync mode 2 (ALTA_DS_MODE, now the default).
# Body branch: 81 (coast spawn) plus bits 10, 14, 146, 148 = the body is "in the world" (Condition 85 on
# BodyInWorld: character side instead of the offline stand-in; hit volumes, bounds). Seen 22 December 2026,
# run 013128: the view sits like a player's and collision is better; no mesh or arms on screen yet.
# 225 bit 59 = first person (not Camera3p). The old values: ALTA_BODY_BRANCH=81, extra "12:c,225,279:...".
# 34 = DR_Component_Health, which the health bar follows (SEEN 22 December 2026, run 021859: 100 full and white,
# 40 = 40 % and orange); its branch bits follow the health, see world/health.py component_branch.
BODY_SCRIPT_DEFAULTS = {"ALTA_BODY_BRANCH": "14000000000000000000000000000000004481", "ALTA_BODY_EXTRA_SCRIPTS": "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0",
    # The game's script libraries do not go here: they sit on an entity of their own (inventory.Bag._library).
    # The main entity's 5577 = the shared script functions, switched on by its only branch bit (SHARED_FUNCTIONS_SCRIPT).
    "ALTA_MAIN_EXTRA_SCRIPTS": "5577:1"}


def login_name(msg) -> str:
    """The Name option of the join address. The game sends 39 characters, the same ones after it was started again
    (MEASURED, run 20261224-193338). "" when there is none. Who it is, for ds/world/second_player.py; never logged."""
    options = (getattr(msg, "request_url", "") or "").partition("?")[2].split("?")
    return next((value for key, _, value in (o.partition("=") for o in options) if key.lower() == "name"), "")


def describe_login(msg) -> str:
    """Summarise the Login request for the log without its values: the option
    names in the join URL with their lengths, and whether an id was sent.
    Names, tokens and ids stay out of the log; the long random Name and the id
    get a short check code (join_db.short), to see whether two games send the same."""
    if msg is None:
        return "not decoded"
    url = msg.request_url or ""
    head, _, rest = url.partition("?")
    parts = []
    for opt in (o for o in rest.split("?") if o):
        key, eq, value = opt.partition("=")
        code = f", code {join_db.short(value)}" if key == "Name" and len(value) >= 32 else ""
        parts.append(f"{key}({len(value)} chars{code})" if eq else key)
    uid = msg.unique_net_id
    return (f"map part {len(head)} chars; options: {', '.join(parts) or 'none'}; "
            f"player id {f'sent, code {join_db.short(uid.id)}' if uid else 'not sent'}; "
            f"platform {msg.online_platform_name or 'none'}")

def keep_hearing(transport) -> bool:
    """Windows reports a packet sent to a closed port as an error on the sender's own socket. Two of them at once (a
    world message is up to four packets) end the reading loop of Python's asyncio for good: after a game was killed or
    crashed the server never heard the next one (MEASURED 22 December 2026, Python 3.12.10; tests/test_rejoin.py).
    SIO_UDP_CONNRESET = off stops these reports. -> False when it could not be set."""
    sock = transport.get_extra_info("socket") if hasattr(transport, "get_extra_info") else None
    if sys.platform != "win32" or sock is None:
        return True
    import ctypes
    from ctypes import wintypes
    ioctl = ctypes.WinDLL("ws2_32", use_last_error=True).WSAIoctl
    ioctl.argtypes = [ctypes.c_size_t, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, ctypes.c_void_p]
    off, returned = wintypes.BOOL(False), wintypes.DWORD()
    return ioctl(sock.fileno(), 0x9800000C, ctypes.byref(off), ctypes.sizeof(off), None, 0,
                 ctypes.byref(returned), None, None) == 0


HOST = "127.0.0.1"
PORT = switches.number("ALTA_PORT", 7777, int)           # ALTA_PORT: only for a second hidden run beside the first (tools/hidden_run.py --slot 2)
NOTHING = ("", "0", "off", "no", "false", "none")        # what ALTA_SPAWNS and ALTA_WILDLIFE may say for "none"


def world_packets(text: str | None, normal: int = 12) -> int:
    """ALTA_WORLD_PACKETS: 1 to 32 (the limit is ours; Unreal itself joins pieces up to 65,536 bytes, 68 packets). A typing mistake must not keep the server from starting."""
    try:
        return max(1, min(32, int(text or normal)))
    except ValueError:
        log.warning("ALTA_WORLD_PACKETS=%s is not a whole number: %d is used", text, normal)
        return normal


class DSProtocol(asyncio.DatagramProtocol):
    def __init__(self, wirelog: WireLog | None = None, log_level: str | None = None) -> None:
        self.handshake = Handshake()
        self.codec = PacketCodec()
        # Wire log (ds/wirelog.py): level from arg, else env ALTA_WIRELOG, else "basic".
        self.wirelog = wirelog or WireLog(log_level, handshake=self.handshake,
                                          framing=self.codec.framing)
        # The server's one world (the player, the things in it, the game step). Shared across the
        # single local player; spawn happens on JOIN. ds/world/sim.py.
        # It holds the ONE player: health, position and the body entity sent to the game are the world's own
        # (until 22 December 2026 the join made a second player here that the game never heard of).
        from .world.health import PlayerHealth
        # ALTA_WORLD_START=1 (world start split, stage 2): the world is started once and kept over the joins. Read ONCE,
        # here. Off (the default): none of the lines behind `keep_world` runs, and every byte is as it was.
        self.keep_world = switches.on("ALTA_WORLD_START")
        World = Simulation
        if self.keep_world:
            from .world.kept import World
        self.world = World(health=PlayerHealth(current=float(switches.text("ALTA_HEALTH", "100"))))
        # After the join, open one Actor channel per entry (see _send_spawns).
        # CAPTURED 2026-12-21: with these two the client begins play and calls
        # ServerBegunPlay.
        self.spawns: list[str] = [f"gamestate@{actor_mod.GAME_STATE_BEGUN_PLAY_HANDLE}", "pc"]
        self.client_calls: dict[str, int] = {}      # call name -> times received
        from .world.body_report import BodyTracker
        self.body_tracker = BodyTracker()            # where the body really is (ds/world/body_report.py)
        self.world.heights = self.body_tracker.heights
        self.joins = 0                              # games that connected since the server was started
        self.last_session: Session | None = None    # of a game that is gone: the one that came furthest in its login
        self.new_connection()
        self.reply_game_params = True
        # Experiment, off by default: ALTA_START_LOCATION="x,y,z" (or "default")
        # sends a spectator class, the controller's spawn location, a state
        # change and ClientSetLocation. CAPTURED 2026-12-21: the game accepts
        # all of them and respawns its spectator, but still reports its
        # position as 0,0,0, and the stock spectator camera handles worse.
        where = switches.text("ALTA_START_LOCATION").strip().lower()
        self.start_location = (None if where in ("", "off") else
                               actor_mod.DEFAULT_START_LOCATION if where == "default"
                               else tuple(float(v) for v in where.split(",")))
        # CAPTURED 2026-12-21: the client names call 107 as ClientSendGameParams.
        # 3 parameter bits are too few and 16 too many, and after one wrong size
        # the client ignores that call for the rest of the connection. So nothing
        # is sent unless a size to try is given: ALTA_GAME_PARAMS_BITS=<n>.
        # READ FROM THE EXECUTABLE 2026-12-21: four parameters (Params struct,
        # DevelopmentLinkAddress str, ServerAddressGuid str, InAdminCapabilities
        # byte), so four zero bits = all four left at their defaults.
        self.game_params_bits = [int(x) for x in switches.text("ALTA_GAME_PARAMS_BITS", "4").split(",") if x]
        # Channel-3 world-state heartbeat (overnight team 2026-12-21, step 3).
        # The client holds its whole simulation behind "Client awaiting first
        # simulation world update" (1483ce540); we have never sent anything on
        # channel 3. Once the client reports ServerPlayerWorldReady, send one
        # empty Simulated partition per tick, FrameRange.Last = server frame at
        # 60 Hz (the client wants one at least every 30 frames past frame 300,
        # 148c29c60). ALTA_WORLD_HEARTBEAT=off turns it off; ALTA_CONTROLLER_ID
        # sets preamble P0 (ControllerId).
        #
        # The coast spawn is the default since 21 December 2026 (seen in runs 170618 to 174117): controller
        # id 2, a Movement entry that is NOT marked synced, the body's script data sent once, the body's root
        # script at branch 81, plus the movement script (NetId 12, branch c) and the camera script (NetId 225). Together they
        # link the body to the local player, land it at the map's player start and attach the game's camera.
        # Each switch still overrides its default; ALTA_CONTROLLER_ID=0 with ALTA_DS_BODY=off gives the old
        # loose camera at the map origin.
        self.heartbeat_on = switches.text("ALTA_WORLD_HEARTBEAT", "on").strip().lower() not in ("off", "0", "no")
        self.controller_id = int(switches.text("ALTA_CONTROLLER_ID", "2"))
        # ALTA_BODY_SYNCED sets bIsSynced in the body's Movement entry. Default off since 21 December 2026:
        # while that flag is on, the client throws away its own keys and mouse and sends empty input
        # (sampler 1483c49f0 tests the copy the movement apply 148c00440 makes of it; seen in runs
        # 201508 synced = empty input, 202357 not synced = W, throttle and mouse look arrive).
        self.body_synced = switches.on("ALTA_BODY_SYNCED")
        # Step 4 (overnight team): a player body entity in the Simulated
        # partition, Leaving=0, BucketMask=0 (no components yet; their bytes are
        # capture-gated). Id 3 matches build_join_seat(). ALTA_BODY_ENTITY_ID=0
        # sends the empty heartbeat only.
        self.body_entity_id = int(switches.text("ALTA_BODY_ENTITY_ID", "3"))
        # Step 5: the body's Movement bucket (bucket 1) with TransformLocation set.
        # ALTA_BODY_LOCATION="x,y,z" (Unreal units), "start..." for one of the map's
        # player starts, or "off" for no Movement bucket. Default: "start". The spot
        # used before (the real session's camera, not a player start) is
        # "-273642,-93569,1500", and is still the fallback when no table is recorded.
        loc = switches.text("ALTA_BODY_LOCATION", "start").strip().lower()
        if loc.startswith("start"):
            # One of the map's own player-start candidates (ds/world/player_starts.py): "start" (nearest
            # the old fixed spot), "start:N" (row N) or "start@x,y" (nearest to x,y).
            from .world import player_starts
            picked = player_starts.pick(loc)
            if picked is None:
                log.warning("[M6] ALTA_BODY_LOCATION=%s: no player-start table recorded "
                            "(tools/export_player_starts.py); using the fixed spot", loc)
                loc = "-273642,-93569,1500"
            else:
                # A player start sits about 3 metres above the ground. The game keeps showing the
                # camera partly at the last position the server sent, so a start in the air makes the
                # camera bounce whenever the player stands near the spawn (seen 21 December 2026, run
                # 221511: a start 5.2 above the resting height gave a 5.1 camera jitter). ALTA_BODY_DROP
                # (default: the table's own 300 lift less 0.1, since the body rests 0.1 above the start point: 14.8 at the coast) is taken off the start height.
                drop = float(switches.text("ALTA_BODY_DROP", str(player_starts.DEFAULT_LIFT - 0.1)))
                picked = ((picked[0][0], picked[0][1], picked[0][2] - drop),) + tuple(picked[1:])
                loc = ",".join(f"{v:.2f}" for v in picked[0])
        self.body_location = None if loc in ("off", "") else tuple(float(v) for v in loc.split(","))
        self.world.start = self.body_location
        # Step 6: the body's ReplicationDesire bucket (bucket 0) names the recipe
        # the client builds the entity from. ALTA_BODY_RECIPE is an asset path
        # ("/Game/.../Asset.Asset"), or "off" to send no recipe.
        from .world.producer import PLAYER_BODY_RECIPE
        recipe = switches.text("ALTA_BODY_RECIPE", PLAYER_BODY_RECIPE).strip()
        self.body_recipe = None if recipe.lower() in ("off", "") else recipe
        # Step 6, fifth part: DeclareScript (DS) data for the body, so the client starts the recipe's root
        # script. ALTA_DS_BODY: "off", "once" (default: in the first world-state message only) or
        # "always" (in every message, dated at the first frame). ALTA_DS_MODE: 0 Remote, 1 Viewed, 2 Simulated (default for the body since 22 December 2026).
        # ALTA_DS_INSTANCE is the root script's instance id (default 1).
        self.ds_body = switches.text("ALTA_DS_BODY", "once").strip().lower()
        self.ds_mode = int(switches.text("ALTA_DS_MODE", "2"))
        # The main entity's own DS sync mode (default: the same as the body's).
        self.main_ds_mode = int(switches.text("ALTA_MAIN_DS_MODE", switches.text("ALTA_DS_MODE", "1")))
        self.ds_instance = int(switches.text("ALTA_DS_INSTANCE", "1"))
        # With DS data on, also send the main entity (id 1, DR_MainEntity). ALTA_MAIN_ENTITY=0 leaves it out.
        self.main_entity = switches.on("ALTA_MAIN_ENTITY", True, other=True, empty=True)
        # The last number of its data: the instance with the shared script functions. "" (default) finds it.
        self.main_entity_value = switches.text("ALTA_MAIN_ENTITY_VALUE").strip()
        # First server frame that carries the body (default 1 = from the start).
        self.body_appear_frame = int(switches.text("ALTA_BODY_FRAME", "1"))
        self.heartbeats_sent = 0

    keeper = None                                   # ALTA_SAVE: the player is kept (ds/world/persistence.py; made in ds/play.py)
    keep_world = world_started = False              # ALTA_WORLD_START: see __init__ and "a world that is kept" below

    def new_connection(self) -> None:
        """Everything that belongs to one connection of the game, as new. The server starts with this and does it again
        for every game that connects, so that a second join is like a first one. There is one player and one codec:
        the newest game takes the place of the one before it, which gets nothing more.
        What stays: the settings, the learned ground heights, the run's log files and its totals (client_calls,
        heartbeats_sent, alta_rx). Health and the player's place are set at the join (Simulation.spawn_player)."""
        import time
        from .world import events
        events.join_begins()                        # who listens from here on is this join's (progression.py forgets the rest)
        if self.keep_world:
            self._before_kept_join()                # the same, and then what the join before left in the kept world goes
        elif self.keeper:
            self.keeper.before_join()               # first of all: the player before may have gone without a goodbye
        self.hs_done: set[tuple] = set()            # the game's address, once its handshake is done
        self.heard_at = time.monotonic()            # when the connected game last sent anything
        self._remember_sessions()
        self.sessions: dict[tuple, Session] = {}
        self.cookie: bytes | None = None            # the handshake cookie this connection was accepted with
        self.codec.restart()
        self.delivery = Delivery()                  # which world messages the game got
        self.codec.framing.aesgcm_loaded = True     # until the game's first packet shows it (_detect_marker)
        self._marker_known = False
        self._partials: dict[tuple, bunch_mod.PartialAssembler] = {}
        self._strangers: set[tuple] = set()         # addresses whose packets are ignored (logged once each)
        self.actor_channels: dict[int, str] = {}
        self.ctrl_out_reliable = 0
        self.init_out_reliable = 0
        self.chan_out_reliable: dict[int, int] = {}
        self.calls_seen: set[str] = set()           # the calls this game has made so far
        self.begun_play = None                      # the client's ServerBegunPlay, once seen
        self.world_ready: dict[tuple, tuple[float, WorldStateProducer]] = {}
        # Its input: frame numbers start again with every game, and no key is held yet.
        self.input_tracker = None                   # world/input_decode.InputTracker, from the first message on
        self._unknown_log().new_game()              # what goes wrong is told again in every game
        self.input_seen = self.input_changed = 0
        self.join_fade = None                       # ALTA_JOIN_FADE: join_fade.JoinFade, from ServerBegunPlay on
        # What the body is doing (walking, punching), from the player's input; for the animation script, NetId 9.
        from .world import body_anim, panels, weapons
        self.body_anim = weapons.animation() if body_anim.enabled() else None      # ALTA_WEAPON: a weapon in the hand
        self.bow_draw = None
        self.panels = panels.HudPanels() if panels.enabled() else None      # the inventory screen (I)
        self.body_tracker.new_join()
        if self.keep_world and self.world_started:
            room = self.world.room_bits             # the world stays, and is as full as it was
            self.world.new_player()
        else:
            self.world.new_game()
        self.world.room_bits = self.WORLD_MESSAGE_BITS_MAX // 3      # until the player's own part is known
        self.world.producer = WorldStateProducer()  # its frames start again; the game's own comes with world ready
        from .world import ghost
        ghost.new_join(self.world, bool(self.keep_world and self.world_started))      # ALTA_GHOST=own. Off: nothing
        self._stepped_at: float | None = None       # when the world last took a step
        if self.keep_world and self.world_started:
            self.world.room_bits = room
            if self.keeper:
                self.keeper.at_join_kept()          # where the player comes in; the world's own parts stay
        elif self.keeper:
            self.keeper.at_join()                   # where the player comes in

    def _remember_sessions(self) -> None:
        for session in self.__dict__.get("sessions", {}).values():
            if self.last_session is None or session.state == control.LoginState.JOINED:
                self.last_session = session

    parting = None                                  # ALTA_LOGOUT_GOODBYE: logout_wait.Goodbye, while the game is leaving by itself

    def logout(self, addr) -> bool:
        """Both menu and chat logout must commit before we close the control channel.
        ALTA_LOGOUT_GOODBYE (ds/world/logout_wait.py): after the save the game is told to leave, by a call of its own, and
        closes the connection itself; the server closes it only for a game that did not. What happens in the world until
        then is the player's, so he is noted once more when he goes (game_left), as with every goodbye of the game. Off:
        the server closes at once, which the game calls a lost connection (MEASURED, its own log of 28 December 2026)."""
        from .world import logout_wait
        if (one := logout_wait.told(self, addr)) is not None:
            if getattr(self, "ends_as", ""):              # /stop meanwhile: the connection is closed before the server is gone
                one.hurry()
            return True                                  # saved, and told to leave: asked again, there is nothing more to do
        if addr not in self.world_ready or not self.keeper or not self.keeper.checkpoint():
            return False
        if logout_wait.goodbye(self, addr):
            return True
        self.keeper.here = False  # checkpoint() already wrote this exact state
        self.close_connection(addr)
        return True

    def close_connection(self, addr) -> None:
        """The server ends the connection itself: it closes the control channel, and the game is gone for it."""
        self.ctrl_out_reliable = (self.ctrl_out_reliable + 1) & 0x3FF
        close = bunch_mod.encode_bunch(
            b"", 0, ch_index=bunch_mod.CONTROL_CHANNEL_INDEX, ch_sequence=self.ctrl_out_reliable,
            name="Control", name_index=bunch_mod.NAME_CONTROL_HARDCODED_INDEX, b_close=True)
        self._sendto(self.codec.wrap_control(*close), addr, connected=True)
        self.game_left(addr)

    def _menu_logout(self, addr, channel, call) -> None:
        # Esc -> Logout sends a string followed by two optional camera vectors (run 114644).
        # Every other console input: only what stands in more_commands.CONSOLE, with ALTA_GAME_COMMANDS. Never forward
        # arbitrary console commands to chat.
        from .unreal.bitio import BitReader
        if addr not in self.world_ready or self.actor_channels.get(channel) != "pc":
            return
        try:
            reader = BitReader(call.params, call.param_bits)
            if not reader.read_bit():
                return
            line = bunch_mod._read_fstring(reader).strip()
        except (EOFError, ValueError):
            return
        if line.casefold() != "altagame.logout":
            from . import hud
            from .world import more_commands
            from .world.chat import LONGEST
            if said := more_commands.console(self, line):
                payload, bits = hud.build_chat_message(message=said[:LONGEST])
                self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                                 name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)
            return
        from .world import logout_wait                   # ALTA_LOGOUT_WAIT: 20 s first. None without it: at once, as before
        if logout_wait.asked(self, addr):
            return
        if self.logout(addr):
            log.info("[SAVE] Esc logout saved the player and %s", "disconnected them" if logout_wait.told(self, addr) is None else
                     "told the game to leave")
            return
        from . import hud
        message = "Logout cancelled. Save not confirmed. Check the local server log."
        log.warning("[SAVE] %s", message)
        payload, bits = hud.build_chat_message(message=message)
        self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                         name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)

    def game_left(self, addr) -> None:
        """The game said goodbye. Nothing more goes to it; what is known about it stays until the next one connects."""
        log.info("[M1] the game has left (%s): ready for the next join", addr)
        if self.parting is not None:
            self.parting.left(addr)                 # ALTA_LOGOUT_GOODBYE: it was told to leave, and now it has
        self.hs_done.discard(addr)
        self._remember_sessions()
        self.sessions.pop(addr, None)
        self.world_ready.pop(addr, None)
        if self.keeper:
            self.keeper.left()
        if self.keep_world:
            self.end_join()                         # after the player is noted: what belonged to this join goes

    @property
    def health(self):
        """The player's health: the world's own, not a copy."""
        return self.world.health

    def connection_made(self, transport):
        self.transport = transport
        if not keep_hearing(transport):
            log.warning("[M1] Windows did not take the setting that keeps the server listening after a game was "
                        "closed: restart the server before each join")
        log.info("active DS on udp://%s:%d", HOST, PORT)
        log.info("handshake framing: %s", self.handshake.framing)
        log.info("packet framing: %s", self.codec.describe())
        if self.wirelog.enabled:
            log.info("wire log (%s): %s", self.wirelog.level, self.wirelog.path)

    recording = True                                # ds/play.py turns it off when the recordings got too big
    errors = 0                                      # errors inside the server while it handled what the game sent

    def _unknown_log(self) -> UnknownLog:
        notes = self.__dict__.get("_unknown")
        if notes is None:
            notes = self._unknown = UnknownLog()
        notes.folder = getattr(self, "private_dir", None)       # the run's folder; set after the server is made
        return notes

    def _note_unknown(self, kind: str, text: str, data: bytes = b"", nbits: int | None = None, **decoded) -> bool:
        """The game sent something the server does not (fully) understand: written down, and on with the next."""
        return self._unknown_log().note(kind, text, data, nbits, **decoded)

    def note_error(self, where: str, ex: BaseException, data: bytes = b"", nbits: int | None = None, **decoded) -> bool:
        """Something went wrong inside the server: written down with its place in the code, and on with the next."""
        self.errors += 1
        return self._unknown_log().error(where, ex, data, nbits, **decoded)

    def error_received(self, exc) -> None:
        log.warning("[M1] the network port reported an error: %s. If the next join gets no answer, restart the server", exc)

    def _sendto(self, data: bytes, addr, *, connected: bool) -> None:
        """transport.sendto + one wire-log 'tx' line (logging never raises)."""
        self.wirelog.record("tx", addr, data, connected=connected)
        self.transport.sendto(data, addr)

    def players_here(self) -> int:
        """How many are in the world, for the server list. A game that was killed says no goodbye: a silent one is not counted."""
        import time
        from .world import persistence
        return len(self.world_ready) if time.monotonic() - self.heard_at <= persistence.SILENT else 0

    def answered_the_list(self, data: bytes, addr, players: int | None = None) -> bool:
        """The game's server list asks whether a server is here (ds/list_answer.py). Whoever asks is not a player."""
        reply = list_answer.answer(data, self.players_here() if players is None else players)
        if reply is None:
            return False
        self.transport.sendto(reply, addr)
        return True

    def datagram_received(self, data: bytes, addr):
        if self.answered_the_list(data, addr):
            return
        # A handshake packet is one from any address, also from the connected one: a game that was started again can
        # get the port of the one before it.
        parsed = self.handshake.parse(data)
        connected = parsed is None and addr in self.hs_done
        # Settle the marker-byte question before logging, so the wire log labels
        # the first normal packet correctly.
        if connected and not self._marker_known:
            self._detect_marker(data)
        self.wirelog.record("rx", addr, data, connected=connected)
        if parsed is not None:
            self._drive_handshake(data, addr, parsed)
        elif connected:
            import time
            self.heard_at = time.monotonic()
            if self.join_fade is not None:
                self.join_fade.packet(self.heard_at)
            self._drive_connection(data, addr)
        elif addr not in self._strangers:
            # Never connected, or no longer. It must not reach the codec, whose numbers belong to the connected game.
            self._strangers.add(addr)
            log.info("non-handshake packet from %s before handshake (len=%d): ignored, and any more of them",
                     addr, len(data))

    def _drive_handshake(self, data, addr, parsed):
        if parsed["stage"] == "initial":
            log.info("[M1] handshake: InitialPacket from %s -> sending Challenge", addr)
            self._sendto(self.handshake.build_challenge(addr, parsed), addr, connected=False)
        elif parsed["stage"] == "response":
            if self.handshake.validate_response(addr, parsed):
                if addr in self.hs_done and self._same_connection(parsed):
                    log.info("[M1] handshake: repeated Response from %s -> the same Ack again", addr)
                    self._sendto(self.handshake.build_ack(addr, dict(parsed, cookie=self.cookie)), addr, connected=False)
                    return
                log.info("[M1] handshake: valid Response from %s -> sending Ack, connection up", addr)
                for old in self.hs_done:
                    log.info("[M1] the connection before it (%s) is over: one game at a time", old)
                self._sendto(self.handshake.build_ack(addr, parsed), addr, connected=False)
                self.new_connection()
                self.joins += 1
                self.hs_done.add(addr)
                self.cookie = parsed["cookie"]
                # From here on every packet carries the client's own SessionID /
                # ClientID, and both ends count sequence numbers from values
                # derived from the authorised cookie (UNetConnection::InitSequence:
                # first sent = ServerSeq, first expected = ClientSeq).
                self.codec.framing.session_id = parsed["session_id"]
                self.codec.framing.client_id = parsed["client_id"]
                server_seq, client_seq = self.handshake.initial_sequences(parsed["cookie"])
                self.codec.restart(server_seq - 1, client_seq - 1)
                self.delivery = Delivery(self.codec.out_seq)
                # Reliable bunch numbering starts from the same value, masked to 10
                # bits (the client logged InitInReliable 936 for server seq 9128).
                self.ctrl_out_reliable = server_seq & 0x3FF
                self.init_out_reliable = server_seq & 0x3FF
                log.info("[M1] ids session=%d client=%d, first seq out=%d in=%d",
                         parsed["session_id"], parsed["client_id"], server_seq, client_seq)
                self.sessions[addr] = Session(addr=addr, state=LoginState.AWAIT_HELLO)
            else:
                log.warning("[M1] handshake: cookie mismatch from %s (ignored)", addr)

    def _same_connection(self, parsed) -> bool:
        """A valid Response from the connected address: the same game again (True), or a new one on the same port?
        The game repeats a packet that is not answered within a second, so a slow server gets the Response twice, or
        one for each of two Challenges; it goes by the first Ack. All of those come before its first normal packet."""
        if parsed["cookie"] == self.cookie:
            return True
        return self.codec.last_rx is None and parsed["client_id"] == self.codec.framing.client_id

    def _send_control(self, addr, payload: bytes):
        """Wrap one control-channel payload: control msg -> bunch -> packet."""
        # The client opened the control channel, so the server never sets bOpen.
        self.ctrl_out_reliable = (self.ctrl_out_reliable + 1) & 0x3FF
        bunch_bytes, bunch_bits = bunch_mod.encode_control_bunch(
            payload, ch_sequence=self.ctrl_out_reliable, b_open=False)
        self._sendto(self.codec.wrap_control(bunch_bytes, bunch_bits), addr, connected=True)

    def _send_bunch(self, addr, payload: bytes, bits: int, *, ch_index: int, name: str,
                    name_index: int | None, b_open: bool = False,
                    has_exports: bool = False) -> int:
        """Send one reliable bunch on any channel. Every channel numbers its
        reliable bunches from the same starting value as the control channel."""
        seq = (self.chan_out_reliable.get(ch_index, self.init_out_reliable) + 1) & 0x3FF
        self.chan_out_reliable[ch_index] = seq
        bunch_bytes, bunch_bits = bunch_mod.encode_bunch(
            payload, bits, ch_index=ch_index, ch_sequence=seq, name=name,
            name_index=name_index, b_open=b_open, has_exports=has_exports)
        self._sendto(self.codec.wrap_control(bunch_bytes, bunch_bits), addr, connected=True)
        return seq

    FIRST_ACTOR_CHANNEL = 10

    def _send_spawns(self, addr) -> None:
        """Open one Actor channel per entry of self.spawns and tell the client to
        spawn that actor (stock UE; see ds/unreal/actor.py). An entry is a name
        from actor.SPAWNABLE, optionally 'name@handle' (also set that bool
        property to true) and/or 'name:padbits' (append zero bits; probing)."""
        guid_of: dict[str, int] = {}

        def guid_index(key: str) -> int:
            return guid_of.setdefault(key, len(guid_of) + 1)

        for n, spec in enumerate(self.spawns):
            kind, _, pad = spec.partition(":")
            kind, _, handle = kind.partition("@")
            package, cdo, is_pc = actor_mod.SPAWNABLE[kind]
            channel = self.FIRST_ACTOR_CHANNEL + n
            properties = [(int(handle), True)] if handle else []
            extra = []
            if kind == "gamestate" and handle:
                # The client's world generation needs GameState->GameModeClass.
                mode = actor_mod.static_guid(guid_index(actor_mod.GAME_MODE_PACKAGE + "." + actor_mod.GAME_MODE_CLASS))
                extra.append((mode, actor_mod.GAME_MODE_CLASS,
                              (actor_mod.static_guid(guid_index(actor_mod.GAME_MODE_PACKAGE)),
                               actor_mod.GAME_MODE_PACKAGE, None)))
                properties.append((actor_mod.GAME_STATE_GAME_MODE_CLASS_HANDLE, mode))
                if self.start_location:
                    # ...and a spectator class, so the player gets a camera it can fly.
                    engine = actor_mod.static_guid(guid_index(actor_mod.SPECTATOR_PACKAGE))
                    spectator = actor_mod.static_guid(guid_index(
                        actor_mod.SPECTATOR_PACKAGE + "." + actor_mod.SPECTATOR_CLASS))
                    extra.append((spectator, actor_mod.SPECTATOR_CLASS,
                                  (engine, actor_mod.SPECTATOR_PACKAGE, None)))
                    properties.append((actor_mod.GAME_STATE_SPECTATOR_CLASS_HANDLE, spectator))
            payload, bits = actor_mod.build_spawn_payload(
                actor_index=16 + n, package_index=guid_index(package),
                cdo_index=guid_index(package + "." + cdo), package=package, cdo=cdo,
                net_player_index=0 if is_pc else None,
                bool_properties=properties or None, extra_exports=extra,
                pad_bits=int(pad or 0))
            seq = self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                                   name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX,
                                   b_open=True, has_exports=True)
            self.actor_channels[channel] = spec
            log.info("[M4] -> spawn %s on channel %d (actor guid %d, %d payload bits, chseq %d)",
                     spec, channel, actor_mod.dynamic_guid(16 + n), bits, seq)

    def send_keepalives(self) -> int:
        """Send one empty packet (header + acks only) to every connected client.
        CAPTURED 2026-12-20: the client sends one about every 0.2 s and closes with
        'ConnectionTimeout' after 60 s if it hears nothing back."""
        import time
        sent = 0
        silent = time.monotonic() - self.heard_at
        if self.hs_done and 0 < self.GAME_TIMEOUT < silent:
            # It crashed or was killed, so there was no goodbye. Until 22 December 2026 the server went on sending and
            # recording 30 world messages a second for it.
            log.info("[M1] nothing heard from the game for %.0f s: it is gone", silent)
            for addr in list(self.hs_done):
                self.game_left(addr)
        for addr in list(self.hs_done):
            self._sendto(self.codec.wrap_control(b"", 0), addr, connected=True)
            sent += 1
        self.send_world_heartbeats()
        return sent

    # Seconds without a packet from the game until it counts as gone; 0 = never. The longest silence of a living game was
    # 39 s, while it loaded the map (SEEN, run 144349).
    GAME_TIMEOUT = float(switches.text("ALTA_GAME_TIMEOUT", "120"))

    ALTA_NETWORK_CHANNEL = 3
    # Server frames a second. The game counts 62.5 (16000 microseconds a frame, READ); at 60 its clock ran away
    # from the server's by 2.5 frames a second (SEEN, run 202727). ALTA_HEARTBEAT_HZ=60 gives the old count.
    HEARTBEAT_HZ = float(switches.text("ALTA_HEARTBEAT_HZ", "62.5"))
    # World messages a second (ds/play.py). Until 22 December 2026 they went out with the keep-alives, 5 a second
    # (SEEN in the wire log of run 032256), so everything the player did showed up to 0.2 s late. 5 = as before.
    WORLD_MESSAGES_HZ = float(switches.text("ALTA_WORLD_HZ", "30"))

    # A world message goes out in up to so many packets (bunch.split_bunch). With one packet as the limit the body's
    # scripts plus the backpack's never fitted, and waited for ever (SEEN, run 032925: no HUD, view underground).
    # The game takes messages of 10 packets (68,705 bits) at 120 FPS and more (SEEN, runs 154551 and 155220). With 8 the
    # plain start left no room for wild animals; with 10 there is room for 14 (SEEN, runs 163808 and 163948), but each new
    # kind of item took the place of one. 12: the game took one of 11 packets with 20 items carried (SEEN, run 172346).
    WORLD_MESSAGE_BITS_MAX = bunch_mod.SPLIT_PIECE_BITS * world_packets(switches.text("ALTA_WORLD_PACKETS", None))

    input_seen = 0                       # the newest frame of the player's input the state below includes
    input_changed = 0                    # the frame of the last input that changed it (a key press)
    INPUT_MARGIN = 2

    # Things in the world may take what a world message has left when all data of the player goes out again (on a key
    # press or a hit), less what that data still grows by: windows that open, money, larger frame numbers. With
    # ALTA_WORLD_SHARE what is due may be spread over two messages (sim.Simulation.set_room).
    ROOM_FOR_GROWTH = 1_500

    def update_frame(self, frame: int) -> int | None:
        """The frame an update of the body's script data is dated at, or None: wait for the next message.
        The game runs the player's keys itself and, on an update dated F, runs them again for the frames after F.
        So the state has to hold every key press up to F and none after it. Dated one frame too early the press
        comes on top of the answer to it: I opened the inventory and shut it again (SEEN, runs 033527 to 034800)."""
        seen, changed = self.input_seen, self.input_changed
        if not seen or abs(frame - seen) > 30:           # no input yet, or the game is paused
            return frame
        if frame < changed or seen < changed + self.INPUT_MARGIN:
            return None                                  # the game has to be past F already, or it skips the update
        return max(changed, min(frame, seen) - self.INPUT_MARGIN)

    def send_world_heartbeats(self, now: float | None = None) -> int:
        """The game step, and then one channel-3 world-state message (Inline=1 + a Simulated partition) to every client
        that reported ServerPlayerWorldReady. Sent unreliable: the next message lists everything again, and what is
        told only once is repeated when the game's packets say that the message was lost (_world_message_answer).
        An error is logged and never ends the sending: the game gives up on a server that falls silent."""
        import time
        now = time.monotonic() if now is None else now
        if not self.world_ready:
            if self.keep_world:
                return self._step_alone(now)             # a kept world that was visited goes on by itself
            self._stepped_at = None                      # the world stands still while nobody is in it
            return 0
        self.step_world(now)
        if self.keeper:
            self.keeper.look()
        sent = 0
        for addr, (t0, prod) in list(self.world_ready.items()):
            try:
                sent += self._send_world_message(addr, t0, prod, now)
            except Exception as ex:  # noqa: BLE001 - this message is lost, the next one is not
                prod.lost(prod.sent)
                self._world_error("a world message", ex)
        if self.join_fade is not None:
            try:
                self.join_fade.step(now)
            except Exception as ex:  # noqa: BLE001
                self._world_error("the black screen of the join", ex)
        return sent

    def step_world(self, now: float) -> None:
        """One step of the world and of the player's own rules, as long as the time since the step before."""
        from .world import quiet                         # ALTA_QUIET_HOLD: a game that fell silent. Nothing without it
        if quiet.holds(self, 0.0 if self._stepped_at is None else now - self._stepped_at):
            self._stepped_at = now
            return
        try:
            self.world.step(0.0 if self._stepped_at is None else now - self._stepped_at)
            if getattr(self, "gameplay", None) is not None:
                self.gameplay.step(0.0 if self._stepped_at is None else now - self._stepped_at)
        except Exception as ex:  # noqa: BLE001 - whatever goes wrong in the rules of the world
            self._world_error("the game step", ex)
        self._stepped_at = now

    def _send_world_message(self, addr, t0: float, prod: WorldStateProducer, now: float) -> int:
        frame = 1 + int((now - t0) * self.HEARTBEAT_HZ)
        if frame <= prod.frame_index:
            return 0
        first = prod.frame_index == 0
        self._wake_up()
        msg = prod.produce_frame_bits(frame, max_bits=self.WORLD_MESSAGE_BITS_MAX - 1)
        for entity_id, ex in prod.failures:
            self._world_error(f"entity {entity_id}, left out of the world message or without its script data", ex)
        payload = WorldStateProducer.build_inline_bunch_payload(msg)
        if payload.num_bits > self.WORLD_MESSAGE_BITS_MAX:
            log.error("[M6] world message of frame %d is too big (%d bits, limit %d): NOT sent. Script data that "
                      "was due in it is lost; let fewer things appear in the same frame", frame,
                      payload.num_bits, self.WORLD_MESSAGE_BITS_MAX)
            prod.sent.data.clear()                       # the same again would be too big again
            prod.lost(prod.sent)
            return 0
        packets = []
        for bunch_bytes, bunch_bits in bunch_mod.split_bunch(payload.to_bytes(), payload.num_bits,
                                                             ch_index=self.ALTA_NETWORK_CHANNEL, name="AltaNetwork"):
            self._sendto(self.codec.wrap_control(bunch_bytes, bunch_bits), addr, connected=True)
            packets.append(self.codec.out_seq)
        prod.sent.packets = len(packets)
        self.delivery.sent(packets, (prod, prod.sent))
        self.heartbeats_sent += 1
        if first:
            log.info("[M6] -> first channel-3 world state: Simulated partition with %d entities, frame %d, "
                     "controller id %d, %d message bits", len(prod.entities), frame,
                     prod.controller_id, msg.num_bits)
        return 1

    def _wake_up(self) -> None:
        """Before a message is built or an input is read: when the time dead is over, the new place, the health and the
        view of the player go out in ONE message. Without this the ragdoll was moved first and stood up one or two
        messages later, or the other way round."""
        if self.health.waking:
            self.health.tick()

    def _world_message_answer(self, message, arrived: bool) -> None:
        """The game's packets settled one world message: it got all of it, or not."""
        prod, sent = message
        if arrived:
            prod.arrived(sent)
            took = getattr(sent, "packets", 0)
            if took > getattr(self, "_largest_taken", 1):
                self._largest_taken = took
                log.info("[WORLD] the game has taken a world message of %d packets (frame %d), the largest so far", took, sent.frame)
            for e in sent.leaving:
                log.info("[WORLD] the game has been told that entity %d is gone (frame %d)", e.entity_id, sent.frame)
            return
        prod.lost(sent)
        if sent.data or sent.leaving:
            log.info("[WORLD] the message of frame %d was lost: script data of %s and the leaving of %s go out again",
                     sent.frame, [e.entity_id for e in sent.data] or "nothing", [e.entity_id for e in sent.leaving] or "nothing")

    world_errors = 0

    def _world_error(self, where: str, ex: Exception) -> None:
        """Something failed in the world or in a message about it: counted, and written down like every error."""
        self.world_errors += 1
        self.note_error(where, ex)

    def _start_world_heartbeat(self, addr) -> None:
        if not self.heartbeat_on or addr in self.world_ready:
            return
        import time
        if self.keep_world:
            return self._kept_join(addr)                 # ALTA_WORLD_START: the same four calls, see "a world that is kept"
        # Four calls in the order the join was always made in (world start split, 23 December 2026: cut, nothing moved).
        prod, what = self._join_body(addr)               # the player's own: body, backpack, weapons, map, giver, commands
        what = self._join_world(prod, what)              # the world: room, spawns, wildlife, loot, trade, combat, zones
        self._join_progress()                            # what counts and what the player can do
        self._join_windows()                             # the game's own windows
        self.world_ready[addr] = (time.monotonic(), prod)
        log.info("[M6] world ready -> channel-3 heartbeat on (%g Hz frames, one message per tick), "
                 "entities: %s", self.HEARTBEAT_HZ, what)
        self.send_world_heartbeats()

    def _join_body(self, addr) -> tuple:
        """The player's own part of a join, to `Commands`. -> (the connection's producer, the words for the log)."""
        from .world.producer import (Entity, encode_movement_bucket, MOVEMENT_BUCKET, ds_asset_id,
                                     encode_replication_desire_bucket, REPLICATION_DESIRE_BUCKET, SentOnce, try_out)
        prod = self.world.producer = WorldStateProducer(controller_id=self.controller_id)
        if self.keep_world:                              # the same, and it asks the things of a kept world in their own frames
            from .world import kept
            prod = self.world.producer = kept.Producer(controller_id=self.controller_id)
        for thing in () if self.world_started else self.world.things.values():      # a kept world that stands: show_again
            prod.add_entity(thing.entity)                # what was put in the world while the game was still loading
        what = "none"
        if self.body_entity_id:
            body = Entity(entity_id=self.body_entity_id, archetype="DR_PlayerBody")
            self.world.adopt_body(body, prod)
            from .world import inventory
            # ALTA_BAG: the backpack and its items. Made here, before the body names the backpack: what is wrong with
            # them must not keep the player out of the world.
            held = []
            try:
                self.world.bag = inventory.bag_from_env()
                if self.keeper:
                    self.keeper.came_in()            # what was saved takes the place of the usual things
                if self.world.bag:
                    held = self.world.bag.entities(self.body_appear_frame)
            except Exception as ex:  # noqa: BLE001 - a missing data file, a wrong branch text
                log.warning("[BAG] the backpack is left out, it could not be made: %s: %s", type(ex).__name__, ex)
                self.world.bag = None
                if self.keeper and not self.keeper.here:
                    self.keeper.came_in()            # the rest of what was saved; the backpack stays in the file
            parts = []
            if self.body_recipe:
                asset = ds_asset_id(self.body_recipe)
                # The entry is dated at frame 1 (the first heartbeat) in every
                # message, so the client creates the entity from it once.
                body.bucket_mask |= 1 << REPLICATION_DESIRE_BUCKET
                appear = max(1, self.body_appear_frame)
                body.appear_frame = appear
                body.bucket_payloads[REPLICATION_DESIRE_BUCKET] = (
                    lambda frame: encode_replication_desire_bucket(asset, frame_offset=max(0, frame - appear)))
                parts.append(f"recipe {self.body_recipe.rsplit('.', 1)[-1]} (asset id {asset:016x})")
            if self.body_location or self.controller_id:
                # The body's ControllerId names the controller that owns it. The
                # same id goes in the preamble (P0), which the client copies
                # into its local-player record (148c2d7c0).
                body.bucket_mask |= 1 << MOVEMENT_BUCKET
                # How the body's Movement entry is dated, ALTA_BODY_MOVE (SEEN, runs 170618 and 171121):
                # Default since 21 December 2026: stop:30 (half a second; run 221047 links and walks). Re-sending the position in every message puts
                # the body back at its start height each time, so it never stops falling (the bounce;
                # seen in run 215922: mode Falling throughout. Run 220122 with stop:400: mode Walking,
                # steady on the ground).
                #   repeat   dated "now" in every message: the game links the body to the
                #            player, simulates it and attaches its camera, but sends empty input.
                #   once     dated at the frame the body appears: input is live, but the game never
                #            links the body (EntityReceivingInput stays 0, the body hangs in the air).
                #   fresh:N  "now" for the first N frames, then dated at frame N (experiment).
                #   stop:N   "now" for the first N frames, then no Movement data, except the exact place
                #            the body stands still at when the bridge reports one (ds/world/body_report.py).
                move_mode = switches.text("ALTA_BODY_MOVE", "stop:30").strip().lower()
                move_kind, _, move_n = move_mode.partition(":")
                move_n = int(move_n or "600")
                move_appear = max(1, self.body_appear_frame)

                pose_on = switches.on("ALTA_POSE")
                # The game reports its place every quarter second, so 0.3 is "the same twice".
                POSE_REST_SECONDS = float(switches.text("ALTA_POSE_REST", "0.3"))
                from .world import downed, emotes
                from .world.body_anim import PosePlace
                from .world.body_report import JUMP_FRAMES, REST_SECONDS
                posed = PosePlace(self.body_location)
                jumps = [0]                      # the last jump (BodyTracker.jump) that `posed` knows of
                kneeling = [False]               # ALTA_DOWNED_REST: bleeding out and not moving, the pose is downed.still_pose
                settling = [False]               # after a jump, until the body has really come to rest there

                # TeleportIndex goes in every entry of the body, not only in those of the jump: an entry replaces the
                # whole record, so one without it says index 0, which is a second jump.
                def move_entry(frame_offset=0):
                    return encode_movement_bucket(self.body_tracker.put_at or self.body_location, frame_offset=frame_offset,
                                                  controller_id=self.controller_id or None, synced=self.body_synced,
                                                  teleport_index=self.body_tracker.teleports)

                def move_none():
                    from .unreal.bitio import BitWriter
                    w = BitWriter()
                    w.write_bit(0)          # HasData = 0: nothing new for this entity
                    return w
                if move_kind == "once":
                    body.bucket_payloads[MOVEMENT_BUCKET] = lambda frame: move_entry(max(0, frame - move_appear))
                elif move_kind == "fresh":
                    body.bucket_payloads[MOVEMENT_BUCKET] = lambda frame: move_entry(max(0, frame - move_n))
                elif move_kind == "stop":
                    if self.body_location:
                        self.body_tracker.note_sent(self.body_location)
                        self.world.move_body = self.body_tracker.jump

                    def move_tracked(frame):
                        # Keep sending the start position until the game reports its view at the body (its
                        # ServerSetSpectatorLocation stops being 0,0,0), then for N more frames. A fixed
                        # half second was a race: in run 223129 the game loaded slowly, missed it, and the
                        # view stayed at the world origin, underground. The start is the resting height,
                        # so repeating it does not lift the body.
                        # A jump to another place (BodyTracker.jump) begins all this again, with that place.
                        tracker = self.body_tracker
                        if jumps[0] != tracker.teleports:
                            jumps[0], posed.at, posed.since = tracker.teleports, tracker.put_at, None
                            settling[0] = tracker.teleports > 0
                            if self.body_anim:
                                self.body_anim.posing = False
                        if tracker.linked_frame is None:
                            if tracker.view_at_body():
                                tracker.linked_frame = frame
                                log.info("[BODY] the game reports its view at the body (frame %d): "
                                         "position sent for %d more frames", frame, move_n)
                            return move_entry()
                        # After a jump the game reports itself there only because it took the new place: somebody who
                        # walks on at once would be held back for nothing.
                        walks = tracker.teleports and self.body_anim and not self.body_anim.still
                        if frame <= tracker.linked_frame + (min(move_n, JUMP_FRAMES) if walks else move_n):
                            return move_entry()
                        # On the ground a place sent again makes the game play its last second once more, and the body's
                        # falling or getting up with it (see downed.quiet).
                        if downed.quiet(self.health) or emotes.outside(self):     # ALTA_EMOTES: seen from outside, the same
                            tracker.drop_repeats()
                            rest = None
                        else:
                            rest = tracker.to_send()
                        # A body standing still gets its pose from the server (body_anim: this client has no leg
                        # controller), with the place it stands at.
                        anim, stands, fallen = self.body_anim, None, self.health.downed and self.health.downed.posing
                        if anim:
                            anim.fallen = self.health.downed.pose if fallen else None
                            # A posed body has no ragdoll, and none of the game's own standing up.
                            kneels = pose_on and downed.lies_still(self.health, anim)       # ALTA_DOWNED_REST: this one gets a pose
                            if kneels and not kneeling[0]:
                                posed.at = posed.since = None       # the place from before the fall is not this one
                            kneeling[0] = kneels
                            limp = (self.health.down and not kneels) or (self.health.downed and self.health.downed.rising)
                            limp = limp or getattr(getattr(self, "riding", None), "path", None) is not None     # in the saddle
                            limp = limp or emotes.outside(self)         # the emote is the pose
                            if not fallen and (limp or not pose_on):
                                anim.posing, anim = False, None
                        if anim:
                            still = anim.still
                            # For about 5 s after a jump the view glides into place, with up to 0.9 s from one report to
                            # the next (run 220632): "the same for 0.3 s" is no rest yet.
                            if settling[0] and tracker.resting_at(REST_SECONDS):
                                settling[0] = False
                            rest_for = REST_SECONDS if settling[0] else POSE_REST_SECONDS
                            stands = posed.update(frame, tracker.resting_at(0.0) if still else None,
                                                  tracker.resting_at(rest_for, looking=not settling[0]) if still else None)
                            anim.posing = posed.shown(frame)
                            if stands and rest is not None:
                                posed.at = stands = rest         # the exact place, told to the game right now
                        pose = None if not (anim and stands) else downed.still_pose(anim.clock()) if kneeling[0] else anim.pose()
                        if stands and rest is None:
                            return encode_movement_bucket(stands, frame_offset=posed.BACK, pose=pose,
                                                          controller_id=self.controller_id or None,
                                                          synced=self.body_synced, teleport_index=tracker.teleports)
                        if rest is None:
                            return move_none()
                        return encode_movement_bucket(rest, controller_id=self.controller_id or None,
                                                      synced=self.body_synced, teleport_index=tracker.teleports,
                                                      pose=pose)
                    body.bucket_payloads[MOVEMENT_BUCKET] = move_tracked
                else:
                    body.bucket_payloads[MOVEMENT_BUCKET] = move_entry()
                if self.body_location:
                    parts.append(f"Movement at {self.body_location[0]:.0f},{self.body_location[1]:.0f},"
                                 f"{self.body_location[2]:.0f}")
                if self.controller_id:
                    parts.append(f"controller {self.controller_id}")
                if self.body_synced:
                    parts.append("synced")
            if self.ds_body in ("once", "always", "recipe") and self.body_recipe:
                from .world.producer import encode_ds_data, MAIN_ENTITY_ID, MAIN_ENTITY_RECIPE, SHARED_FUNCTIONS_SCRIPT
                from .world.sim import name_to_netid
                script = name_to_netid(self.body_recipe + ":RootScript_Compiled")
                main_script = name_to_netid(MAIN_ENTITY_RECIPE + ":RootScript_Compiled")
                if script is None or main_script is None:
                    log.warning("[M6] DS data not sent: the root scripts are not in Alta.adic "
                                "(run emulator_out/recovered/tools/extract_adic.py)")
                else:
                    once, mode, inst = self.ds_body == "once", self.ds_mode, self.ds_instance

                    from .world import script_state, sim as _sim

                    def ds_for(script_id, main_value=None, mode=mode, branch_env="ALTA_BODY_BRANCH",
                               extra_env="ALTA_BODY_EXTRA_SCRIPTS", sweep_env=None):
                        # The summary shape this script expects (branch bits, variables type), recorded
                        # from the client by script_peek.py; without it the summary stays empty.
                        shape = script_state.state_for(_sim.ADIC_RECORDS[script_id], mode)
                        if shape is None:
                            # An empty summary for a script that has state makes the client log
                            # "summary-type-mismatch" and crash a second later (run 140405).
                            log.warning("[M6] no recorded state shape for script NetId %d: no DS data "
                                        "for it (record it with script_peek.py)", script_id)
                            return None
                        # The instance's starting branch bits as a hex number (ALTA_BODY_BRANCH /
                        # ALTA_MAIN_BRANCH / ALTA_CTRL_BRANCH). Default: 81 for the body's root script
                        # (the coast spawn), every branch off for the others.
                        branch = int(switches.text(branch_env, BODY_SCRIPT_DEFAULTS.get(branch_env, "0")) or "0", 16)
                        if branch:
                            shape = dict(shape, branch_value=branch & ((1 << shape["branch_bits"]) - 1))
                        if main_value is not None and self.world.bag:     # where the item library is
                            shape = dict(shape, var_values=self.world.bag.main_var_values(shape["var_members"]))
                        instances = [(inst, script_id, shape)]
                        # More script instances on the same entity (body and controller only),
                        # ALTA_BODY_EXTRA_SCRIPTS="12" or "12:branchhex,831" (script NetId[:branch bits]).
                        # Default for the body: movement (12, branch c), camera and weapon in hand (225), HUD (279),
                        # health (34), animation (9) and the fists (365; they show on a punch, run 031055). "" sends none.
                        extra = switches.text(extra_env, BODY_SCRIPT_DEFAULTS.get(extra_env, "")) if extra_env else ""
                        bag = self.world.bag if extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None else None
                        if bag:
                            extra = bag.body_scripts(extra)
                        if self.panels and mode == 2 and extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None:
                            extra = self.panels.body_scripts(extra)      # the chat box and the money
                            from .world import menus                     # ALTA_MENUS: the name in the character window
                            self.panels.player_name = menus.announce(getattr(self.begun_play, "character_name", ""))
                            from .world import tip_widget                # ALTA_TIP_WIDGET: script 2886, the tutorial box
                            extra = tip_widget.body_scripts(extra, self.world, self.panels)
                        if mode == 2 and extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None:
                            from .world import weapons
                            extra = weapons.body_scripts(self.body_anim, extra)      # the hit mark
                            from .world import outpost_marks             # ALTA_OUTPOST_MARKS: the compass's and the banner's script
                            extra = outpost_marks.body_scripts(extra)
                            from .world import waymarks                  # ALTA_COMPASS: the compass's script
                            extra = waymarks.body_scripts(extra)
                            from .world import track_recipe              # ALTA_TRACK_RECIPE: the HUD's tracking list
                            extra = track_recipe.with_tracker(extra)
                            from .world import discovery                 # ALTA_DISCOVER: the scripts of the two banners
                            extra = discovery.body_scripts(extra)
                            from . import join_fade                      # ALTA_JOIN_FADE=screen: the loading script
                            extra = join_fade.body_scripts(extra)
                            from .world import prompts                   # ALTA_PROMPTS: script 292, the button on things
                            extra = prompts.body_scripts(extra)
                            if self.health.downed:
                                from .world import downed
                                downed.announce()
                                extra = downed.body_scripts(extra)       # the red screen
                                from .world import death                 # ALTA_LIFE_SCRIPT, ALTA_DEATH_SCREEN: last of all
                                extra = death.body_scripts(extra)
                                if self.health.downed.screen is not None:
                                    self.health.downed.screen.arrived = lambda: self.body_tracker.jumping is None
                            from .world import body_sounds, kept_look, looks as _looks     # ALTA_FOOTSTEPS, ALTA_PLAYER_AUDIO, ALTA_MUSIC
                            extra = body_sounds.body_scripts(extra, _looks.is_female(kept_look.of(self)))
                        from .world import daynight                      # ALTA_DAYNIGHT: the time of day
                        if main_value is not None:
                            extra = daynight.main_scripts(extra)
                        elif mode == 2 and extra_env == "ALTA_BODY_EXTRA_SCRIPTS":
                            extra = daynight.body_scripts(extra)
                            from .world import crosshair                 # ALTA_CROSSHAIR=cross: script 876, last of all
                            extra = crosshair.body_scripts(extra)
                            from .world import ladders                   # ALTA_LADDER_BIT, ALTA_LADDER_SCRIPT: after all the others
                            extra = ladders.climbing_scripts(extra)
                            from .world import body_forms                # ALTA_RANCH_TIP, ALTA_UNLOCK_LIST, ALTA_OWN_LAND: behind all the others
                            extra = body_forms.with_forms(extra)
                        for n, item in enumerate(x for x in extra.split(",") if x.strip()):
                            net, _, bits = item.strip().partition(":")
                            asset = _sim.asset_of(int(net))
                            more = script_state.state_for(asset, mode) if asset is not None else None
                            if more is None:
                                log.warning("[M6] no recorded state shape for extra script NetId %s", net)
                                continue
                            if bits:
                                more = dict(more, branch_value=int(bits, 16) & ((1 << more["branch_bits"]) - 1))
                            if int(net) == 12:
                                # DR_CharacterMover: the walking speed is a script variable that the
                                # server sets. Left at its default the top speed is 0 and W does nothing
                                # (seen 21 December 2026, run 215922, and again in sync mode 2 on
                                # 22 December, run 010416). The member numbers differ by sync mode
                                # (25 members Viewed, 38 Simulated): hud_scripts.mover_var_values picks
                                # them. ALTA_WALK_SPEED=0 sends none.
                                from .world import hud_scripts
                                walk = float(switches.text("ALTA_WALK_SPEED", "600"))
                                speeds = hud_scripts.mover_var_values(more.get("var_members", 0), walk)
                                from .world import ladders               # ALTA_LADDER_SPEED: ClimbingMaxSpeed beside them
                                speeds = ladders.mover_values(speeds, more.get("var_members", 0))
                                if speeds:
                                    more = dict(more, var_values=speeds)
                            elif bag and bag.body_var_values(int(net), more.get("var_members", 0)):
                                more = dict(more, var_values=bag.body_var_values(int(net), more["var_members"]))
                            elif switches.on("ALTA_VITALS", True, other=True, empty=True):
                                # Health, comfort and the HUD's own health numbers (vitals.body_var_values);
                                # nothing for other scripts. ALTA_HEALTH sets the number, ALTA_VITALS=0 none.
                                from .world import vitals
                                vals = vitals.body_var_values(int(net), more.get("var_members", 0),
                                                              self.health.current)
                                if vals:
                                    more = dict(more, var_values=vals)
                            instances.append((inst + 1 + n, int(net), more))
                        if main_value is not None:
                            # Where every script finds the game's shared functions: the last number of this data.
                            shared = name_to_netid(SHARED_FUNCTIONS_SCRIPT)
                            main_value = int(main_value) if main_value else next(
                                (i_id for i_id, i_net, _ in instances if i_net == shared), 0)
                            if not main_value:
                                log.warning("[M6] the shared script functions are not sent: things placed in the world "
                                            "stay without a mesh")
                        if (extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None
                                and switches.on("ALTA_LOOK", True)):
                            # The character's look (head, skin, hair): the body's visible parts come from it.
                            from .world import kept_look, looks
                            look = kept_look.of(self)    # ALTA_KEEP_LOOK: the saved one when none was sent
                            if looks.load_type() is None:
                                log.warning("[M6] look not sent: data/look_type.json is missing (no recorded type)")
                            else:
                                instances = [(i_id, i_net, looks.adjust(i_net, i_state, look, _sim.name_to_netid, mode=mode))
                                             for i_id, i_net, i_state in instances]
                                log.info("[M6] character look sent: %s, %d parts", "the player's own" if look.get("Head")
                                         else "a default head", max(1, len(look)))
                        if extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None:
                            from .world import links     # the handles of the body mesh and the HUD (ALTA_LINKS)
                            instances = links.add_links(self.body_entity_id or 3, instances, mode)
                            if self.panels and mode == 2:
                                instances = self.panels.with_copies(instances)    # one per currency (purse.py)
                        sun = daynight.clock_for(self.world, instances) if main_value is not None else None
                        began: list[int] = []
                        given = SentOnce()
                        from .world.health import live_state
                        from .world import looks
                        pose_on = switches.on("ALTA_POSE")
                        is_body = extra_env == "ALTA_BODY_EXTRA_SCRIPTS" and main_value is None
                        if is_body:                  # the component the health bar follows, when it is sent
                            instances = [(a, net, (live_state(net, st, self.health) or st) if net == 34 else st)
                                         for a, net, st in instances]
                        anim = self.body_anim if is_body else None
                        panel = self.panels if is_body else None
                        numbers = {net: a for a, net, _ in instances}
                        backpack = self.world.bag.backpack_id if self.world.bag else 0

                        def state_now(net, st):
                            """One of the body's script states with health, animation, pose and panels as they are now."""
                            st = live_state(net, st, self.health) or st
                            if anim:
                                st = anim.live_state(net, st) or st
                                if pose_on or downed.CLIP in downed.ways():
                                    st = looks.with_pose(net, st, anim.posing) or st
                            if panel:
                                st = panel.live_state(net, st, self.body_entity_id or 3, numbers, backpack) or st
                            from .world import outpost_marks             # ALTA_OUTPOST_MARKS: the compass's list, the banner
                            st = outpost_marks.live_state(net, st) or st
                            from .world import waymarks                  # ALTA_COMPASS: the marks on the compass
                            st = waymarks.live_state(net, st) or st
                            from .world import discovery                 # ALTA_DISCOVER: "DISCOVERED" and a name
                            st = discovery.live_state(net, st) or st
                            from . import join_fade                      # ALTA_JOIN_FADE=screen
                            st = join_fade.live_state(self.join_fade, net, st)
                            from .world import prompts                   # ALTA_PROMPTS
                            st = prompts.live_state(net, st)
                            from .world import crosshair, quick_slots    # ALTA_CROSSHAIR; ALTA_QUICK_SLOTS: Q, E, T on the HUD
                            st = crosshair.live_state(net, st, self.body_entity_id or 3, numbers, anim, panel)
                            st = quick_slots.live_state(net, st)
                            from .world import music_more, track_recipe  # ALTA_MUSIC_MORE, ALTA_TRACK_RECIPE: the same state when off
                            st = track_recipe.with_recipe(net, music_more.with_skip(net, st))
                            from .world import saddle                    # ALTA_RIDE: a horse's speed, the rider's words
                            st = saddle.live_state(self, net, st)
                            st = downed.live_state(net, st, self.health) or st
                            from .world import third_person              # ALTA_VIEW: over the shoulder by /view, after downed.py
                            st = third_person.view_state(self, net, st)
                            from .world import run_anim                  # ALTA_RUN: the mover while sprinting, after downed.py
                            st = run_anim.live_state(self, net, st)
                            from .world import throwing as thrower       # ALTA_THROW=arm: the same state while off
                            st = thrower.body_state(getattr(self, "throwing", None), net, st)
                            from .world import body_moves                # ALTA_MOVES: what gear and food make of the pace
                            st = body_moves.mover_state(self, net, st)
                            from .world import medical                   # ALTA_MEDICAL=slow,arms: the same state while off
                            from .world import emotes, glider            # ALTA_EMOTES: the view; ALTA_GLIDER_FLIGHT: the speed
                            st = glider.body_state(self, net, emotes.body_state(self, net, medical.body_state(net, st)))
                            st = daynight.first_person(net, st)          # ALTA_DAYNIGHT=light: goes by the view emotes.py just set
                            from .world import body_forms                # the same state for every other script
                            return body_forms.state_of(net, st, self.body_entity_id or 3, numbers)
                        from .world import downed, weapons
                        if anim:
                            instances = weapons.with_hand(anim, instances, self.body_entity_id or 3, mode)
                            from .world import throwing as _throwing     # ALTA_THROW=hand: the tomahawk in the left hand
                            instances = _throwing.with_hand(getattr(self, "throwing", None), instances, self.body_entity_id or 3, mode)
                            instances = [(a, net, anim.live_state(net, st) or st) for a, net, st in instances]
                        if panel:
                            instances = [(a, net, panel.live_state(net, st, self.body_entity_id or 3, numbers, backpack)
                                          or st) for a, net, st in instances]
                        if is_body:
                            instances = [(a, net, daynight.first_person(net, downed.live_state(net, st, self.health) or st))
                                         for a, net, st in instances]
                            from .world import death
                            instances = death.with_screen(self.health, instances, 1)
                            self.life_instance = next((a for a, net, _ in instances if net == death.LIFE), None)
                        if is_body:
                            from . import join_fade                      # ALTA_JOIN_FADE=screen
                            instances = [(a, net, join_fade.live_state(self.join_fade, net, st)) for a, net, st in instances]
                            from .world import body_sounds
                            instances = [(a, net, body_sounds.live_state(net, st)) for a, net, st in instances]
                            from .world import prompts                   # ALTA_PROMPTS
                            instances = [(a, net, prompts.live_state(net, st)) for a, net, st in instances]
                            from .world import crosshair, quick_slots    # ALTA_CROSSHAIR, ALTA_QUICK_SLOTS
                            instances = [(a, net, quick_slots.live_state(net, crosshair.live_state(
                                net, st, self.body_entity_id or 3, numbers, anim, panel))) for a, net, st in instances]
                            from .world import body_forms                # ALTA_RANCH_TIP, ALTA_UNLOCK_LIST, ALTA_OWN_LAND
                            instances = [(a, net, body_forms.state_of(net, st, self.body_entity_id or 3, numbers)) for a, net, st in instances]
                        from .world import tip_widget                    # ALTA_TIP_WIDGET: the current tip's copies, last of all
                        if is_body and mode == 2:
                            instances = tip_widget.with_tip(instances, self.body_entity_id or 3)
                            from .world import mail_window               # ALTA_MAIL_WINDOW=page: the page of the chosen letter
                            instances = mail_window.with_page(instances, self.body_entity_id or 3)
                            from .world import worn_look                 # ALTA_WORN_LOOK: worn clothing on the body
                            instances = worn_look.with_worn(instances, self.body_entity_id or 3, getattr(self, "equipment", None))
                        anim_sent = [anim.version if anim else 0]
                        pose_sent = [bool(anim and anim.posing)]       # was the body switched over to the server's pose in it
                        panel_sent = [panel.version if panel else 0]
                        panel_shown = [list(panel.shown) if panel else []]     # the windows that were open then
                        # self.health.version the game was last told about; how much of it was only health coming back; in which frame
                        health_sent = [self.health.version, self.health.rises, 0]
                        health_live = switches.on("ALTA_HEALTH_UPDATES", True, other=True, empty=True)
                        # Experiment switch: step the root instance through branch values in one run,
                        # <sweep_env>="hex,hex,..." with <sweep_env>_START / _EVERY in frames.
                        sweep = [int(v, 16) for v in switches.text(sweep_env).split(",") if v.strip()] if sweep_env else []
                        sweep_start = int(switches.text((sweep_env or "") + "_START", "2400"))
                        sweep_every = int(switches.text((sweep_env or "") + "_EVERY", "420"))

                        def lost(alone=False):
                            """The game never got the newest of this: all of it again, dated as an update is unless
                            it was the very first."""
                            if given.last == given.first:
                                began.clear()
                            again[0] = bool(began)
                            if sun:
                                sun.lost()
                            given.lost()
                        again = [False]

                        def ds_data(frame):
                            data = data_now(frame)
                            if data is not None:
                                given.note(frame)
                                again[0] = False
                            return data

                        def wire_instances(dated):
                            if not is_body or mode != 2:
                                return instances
                            # Keep reusable row slots in the template. A transmitted empty row still
                            # paints an envelope in the inbox, even with all its branch bits off.
                            shown = [row for row in instances if row[2].get("var_values") or
                                     not ("mail_row" in row[2] or "shop_row" in row[2])]
                            if self.bow_draw is not None:
                                shown = self.bow_draw.with_pose(shown, self.body_entity_id or 3, dated)
                            from .world import gun_arms                 # ALTA_GUN_ARMS: reloading and aiming a gun
                            arms = gun_arms.of(anim) if anim is not None else None
                            if arms is not None:
                                shown = arms.with_pose(shown, self.body_entity_id or 3, dated)
                            fishing_arms = getattr(anim, "fishing_arms", None)      # ALTA_FISHING_CAST: winding up, casting, reeling
                            if fishing_arms is not None:
                                shown = fishing_arms.with_pose(shown, self.body_entity_id or 3, dated)
                            from .world import aim_zoom                 # ALTA_AIM_ZOOM: the same list when off
                            shown = aim_zoom.with_parts(self, shown, self.body_entity_id or 3, dated)
                            from .world import crosshair, recoil        # ALTA_CROSSHAIR=circle, ALTA_RECOIL: the same list when off
                            shown = recoil.with_part(self, crosshair.with_circle(shown, self.body_entity_id or 3),
                                                     self.body_entity_id or 3)
                            from .world import swing                    # ALTA_SWING_SPEED: the same list when off
                            shown = swing.with_speed(self, shown, self.body_entity_id or 3)
                            from .world import tool_wheel               # ALTA_TOOL_WHEEL: the same list when off
                            shown = tool_wheel.with_parts(self, shown, self.body_entity_id or 3)
                            from .world import torch                    # ALTA_TORCH: the light in the left hand
                            shown = torch.with_parts(shown, self.body_entity_id or 3)
                            from .world import torch_more               # ALTA_TORCH_GLOW, ALTA_TORCH_LANTERN: the same list when off
                            shown = torch_more.with_parts(shown, self.body_entity_id or 3)
                            from .world import buffs, party_frame       # ALTA_BUFFS, ALTA_PARTY_FRAME: the same list when off
                            shown = party_frame.with_parts(shown, self.body_entity_id or 3)
                            from .world import saddle                   # ALTA_RIDE_PART: the same list when off
                            shown = saddle.with_part(self, shown, self.body_entity_id or 3)
                            from .world import company                  # ALTA_COMPANY_LOCKS=body: the same list when off
                            shown = company.with_parts(shown, self.body_entity_id or 3)
                            from .world import learn_window             # ALTA_LEARN_WINDOW=known: the same list when off
                            from .world import red_message              # ALTA_RED_LINE: the same list when off
                            shown = red_message.with_parts(learn_window.with_parts(buffs.with_parts(shown, self.body_entity_id or 3)),
                                                           self.body_entity_id or 3)
                            from .world import station_window           # ALTA_STATION_WINDOW: the same list while no station is used
                            shown = station_window.with_parts(shown, self.body_entity_id or 3)
                            from .world import company_window           # ALTA_COMPANY_WINDOW: the same list while J is shut
                            shown = company_window.with_parts(shown)
                            from .world import loot_panel               # ALTA_LOOT_PANEL: the same list while no box is open
                            shown = loot_panel.with_parts(shown, self.body_entity_id or 3)
                            from .world import hurt_marks               # ALTA_HURT_MARKS: the same list when off
                            shown = hurt_marks.with_parts(shown)
                            from .world import shop_sale                # ALTA_SHOP_BUYBACK=group: the same list while nothing sold is shown
                            shown = shop_sale.with_parts(shown, self.body_entity_id or 3)
                            from .world import shop_groups              # ALTA_SHOP_GROUPS: the same list when off, or while the shop is shut
                            shown = shop_groups.with_parts(shown, self.body_entity_id or 3)
                            from .world import job_window               # ALTA_JOB_WINDOW: the same list while the window is shut
                            shown = job_window.with_parts(shown, self.body_entity_id or 3)
                            from .world import ranch_panel              # ALTA_RANCH_PANEL: the same list while it is not open
                            shown = ranch_panel.with_parts(shown, self.body_entity_id or 3)
                            from .world import comfort_number           # ALTA_COMFORT_NUMBER: the same list without the character window
                            shown = comfort_number.with_parts(shown, self.panels)
                            from .world import coach_map                # ALTA_COACH_MAP: the same list while the coach's map is not open
                            shown = coach_map.with_parts(self, shown, self.body_entity_id or 3)
                            from .world import salvage_window           # ALTA_SALVAGE_WINDOW: the same list while it is shut
                            shown = salvage_window.with_parts(shown, self.body_entity_id or 3)
                            from .world import hold_bar                 # ALTA_HOLD_BAR: the same list while F is not held
                            shown = hold_bar.with_parts(shown, self.body_entity_id or 3)
                            from .world import use_bar                  # ALTA_USE_BAR: the same list while nothing is eaten or used
                            shown = use_bar.with_parts(shown, self.body_entity_id or 3)
                            from .world import ask_window, stable_panel  # ALTA_STABLE_PANEL, ALTA_HORSE_NAMING: the same list while shut
                            shown = ask_window.with_parts(stable_panel.with_parts(shown, self.body_entity_id or 3), self.body_entity_id or 3)
                            from .world import fishing_hud              # ALTA_FISHING_BARS: the same list while no bar is up
                            shown = fishing_hud.with_parts(self, shown, self.body_entity_id or 3, dated)
                            from .world import ammo_wheel               # ALTA_AMMO_WHEEL: the same list while it is not up
                            shown = ammo_wheel.with_parts(self, shown, self.body_entity_id or 3)
                            from .world import item_menu                # ALTA_ITEM_MENU: the same list while the inventory is shut
                            shown = item_menu.with_parts(self, shown, self.body_entity_id or 3)
                            from .world import emotes                   # ALTA_EMOTES: the same list when off
                            return emotes.with_parts(shown, self.body_entity_id or 3)

                        def data_now(frame):
                            if not began:
                                began.append(frame)
                            since = frame - began[0] - sweep_start
                            if sweep and since >= sweep_every * (len(began) - 1) and len(began) - 1 < len(sweep):
                                value = sweep[len(began) - 1]
                                began.append(frame)             # one entry per step sent
                                log.info("[M6] sweep %s: branch value %x from frame %d", sweep_env, value, frame)
                                instances[0] = (inst, script_id, dict(shape, branch_value=value))
                                return encode_ds_data(instances, mode,
                                                      frame_offset=frame - began[0], main_entity_value=main_value)
                            if anim:
                                downed.empty_hand(self.health, anim)     # ALTA_DOWNED_STILL
                                anim.tick()
                            if is_body:
                                self.health.tick()
                            anim_moved = bool(anim) and anim_sent[0] != anim.version
                            panel_moved = bool(panel) and panel_sent[0] != panel.version
                            if is_body and (anim_moved or panel_moved) and downed.still(self.health):      # ALTA_DOWNED_STILL
                                # ALTA_DOWNED_REST: that the pose comes or goes is told at once, against ALTA_DOWNED_STILL (see downed.lies_still)
                                anim_moved = anim_moved and anim.posing != pose_sent[0] and downed.rest_on()
                                panel_moved = panel_moved and list(panel.shown) != panel_shown[0]
                            if (is_body and frame != began[0] and (again[0] or anim_moved or panel_moved or (
                                    health_live and health_sent[0] != self.health.version
                                    and not self.health.waits(health_sent[:2], frame - health_sent[2])))):
                                # Something changed: all of the body's script records again, with the new
                                # numbers, dated at the player's input they answer (update_frame).
                                dated = self.update_frame(frame)
                                if dated is None:
                                    return None
                                if health_sent[0] != self.health.version:
                                    log.info("[HEALTH] sent to the game: %g of %g",
                                             self.health.current, self.health.maximum)
                                health_sent[:] = self.health.version, self.health.rises, frame
                                pose_sent[0] = bool(anim and anim.posing)
                                from .world import worn_look             # ALTA_WORN_LOOK
                                instances[:] = worn_look.without_worn(instances)
                                instances[:] = weapons.with_hand(anim, tip_widget.without_tip(downed.without_bar(instances)),
                                                                 self.body_entity_id or 3, mode)
                                from .world import throwing as _throwing
                                instances[:] = _throwing.with_hand(getattr(self, "throwing", None), instances, self.body_entity_id or 3, mode)
                                for k, (i_id, i_net, i_state) in enumerate(instances):
                                    instances[k] = (i_id, i_net, state_now(i_net, i_state))
                                if mode == 2:
                                    instances[:] = downed.with_bar(self.health.downed, instances, dated)
                                    instances[:] = death.with_screen(self.health, instances, dated)
                                    instances[:] = tip_widget.with_tip(instances, self.body_entity_id or 3)
                                    from .world import mail_window       # ALTA_MAIL_WINDOW=page
                                    instances[:] = mail_window.with_page(instances, self.body_entity_id or 3)
                                    from .world import worn_look
                                    instances[:] = worn_look.with_worn(instances, self.body_entity_id or 3, getattr(self, "equipment", None))
                                from .world import third_person
                                third_person.feed_view(self)     # the view the game reports from now on
                                if panel_moved:
                                    panel_sent[0], panel_shown[0] = panel.version, list(panel.shown)
                                    log.info("[PANEL] sent to the game: %s", ", ".join(panel.shown) or "no panel")
                                if anim_moved:
                                    anim_sent[0] = anim.version
                                    if any(net == 9 for _i, net, _s in instances):
                                        log.info("[ANIM] sent to the game: %s", anim)
                                back = max(0, frame - dated)
                                if self.world.bag:
                                    self.world.bag.with_body(frame, back)
                                weapons.with_body(anim, frame, back)
                                if getattr(self, "world_map", None):
                                    self.world_map.with_body(frame, back)
                                if getattr(self, "_aim", None) is not None:
                                    self._aim.sign.with_body(frame, back)           # ALTA_PROMPTS
                                if getattr(self, "trade", None) is not None:
                                    self.trade.crafting.with_body(frame, back)       # ALTA_CRAFT_BUTTON=slot
                                return encode_ds_data(wire_instances(dated), mode, frame_offset=back, main_entity_value=main_value)
                            if sun and (frame == began[0] or sun.due(frame)):
                                instances[:] = sun.dated(instances, frame)
                                return encode_ds_data(instances, mode, main_entity_value=main_value)
                            if once and frame != began[0]:
                                return None
                            return encode_ds_data(wire_instances(frame), mode,
                                                  frame_offset=frame - began[0], main_entity_value=main_value)
                        return ds_data, lost
                    send_ds = self.ds_body != "recipe"     # "recipe": the entities, with no script data
                    body_ds = ds_for(script) if send_ds else None
                    if body_ds:
                        body.ds_data, body.ds_lost = body_ds
                        parts.append(f"DS data ({self.ds_body}, mode {mode}): root script NetId {script}, "
                                     f"instance {inst}")
                    if self.main_entity:
                        # The client holds every other entity's DS data until the main entity (id 1) has
                        # its root script instance, so it goes first in the partition.
                        main = Entity(entity_id=MAIN_ENTITY_ID, archetype="DR_MainEntity")
                        main_asset = ds_asset_id(MAIN_ENTITY_RECIPE)
                        main.bucket_mask |= 1 << REPLICATION_DESIRE_BUCKET
                        main.bucket_payloads[REPLICATION_DESIRE_BUCKET] = (
                            lambda frame: encode_replication_desire_bucket(main_asset, frame_offset=max(0, frame - 1)))
                        main_ds = (ds_for(main_script, main_value=self.main_entity_value, mode=self.main_ds_mode,
                                          branch_env="ALTA_MAIN_BRANCH", extra_env="ALTA_MAIN_EXTRA_SCRIPTS")
                                   if send_ds else None)
                        if main_ds:
                            main.ds_data, main.ds_lost = main_ds
                        prod.add_entity(main)
                        parts.append(f"main entity {MAIN_ENTITY_ID} (root script NetId {main_script}"
                                     + (", with DS data)" if main.ds_data else ", no DS data)"))
                    # The player controller entity (the body's ControllerId). In the real game its scripts
                    # hold the ClientInput / ClientView / RegisterMainPlayerBody steps (READ: those step
                    # types exist in the exe and are in none of the body's scripts). Experiment switch
                    # ALTA_CONTROLLER_ENTITY: off (default) | recipe (entity and recipe only) | ds (also its
                    # root script instance; ALTA_CTRL_BRANCH / ALTA_CTRL_EXTRA_SCRIPTS as for the body).
                    ctrl_mode = switches.text("ALTA_CONTROLLER_ENTITY", "off").strip().lower()
                    if ctrl_mode in ("recipe", "ds") and self.controller_id:
                        from .world.producer import PLAYER_BODY_RECIPE as _body_recipe
                        ctrl_recipe = switches.text("ALTA_CONTROLLER_RECIPE", _body_recipe.replace(
                            "DR_PlayerBody", "DR_PlayerController")).strip()
                        ctrl = Entity(entity_id=self.controller_id, archetype="DR_PlayerController")
                        ctrl_asset = ds_asset_id(ctrl_recipe)
                        ctrl.bucket_mask |= 1 << REPLICATION_DESIRE_BUCKET
                        ctrl.bucket_payloads[REPLICATION_DESIRE_BUCKET] = (
                            lambda frame: encode_replication_desire_bucket(ctrl_asset, frame_offset=max(0, frame - 1)))
                        ctrl_script = name_to_netid(ctrl_recipe + ":RootScript_Compiled")
                        ctrl_ds = (ds_for(ctrl_script, branch_env="ALTA_CTRL_BRANCH", extra_env="ALTA_CTRL_EXTRA_SCRIPTS",
                                          sweep_env="ALTA_CTRL_SWEEP")
                                   if ctrl_mode == "ds" and send_ds else None)
                        if ctrl_ds:
                            ctrl.ds_data, ctrl.ds_lost = ctrl_ds
                        prod.add_entity(ctrl)
                        parts.append(f"controller entity {self.controller_id} (recipe asset id {ctrl_asset:016x}, "
                                     f"root script NetId {ctrl_script}" + (", with DS data)" if ctrl.ds_data else ", no DS data)"))
            what = f"player body {self.body_entity_id} with " + (", ".join(parts) or "no components")
            prod.add_entity(body)
            # Experiment switch: ALTA_EXTRA_ENTITY=<id> adds one more entity that carries only the body's
            # recipe, to see whether the client creates a second entity from one message.
            extra_id = int(switches.text("ALTA_EXTRA_ENTITY", "0") or 0)
            if extra_id and self.body_recipe:
                extra = Entity(entity_id=extra_id, archetype="DR_PlayerBody")
                extra_asset = ds_asset_id(self.body_recipe)
                extra.bucket_mask |= 1 << REPLICATION_DESIRE_BUCKET
                extra.bucket_payloads[REPLICATION_DESIRE_BUCKET] = (
                    lambda frame: encode_replication_desire_bucket(extra_asset, frame_offset=max(0, frame - 1)))
                prod.add_entity(extra)
                what += f", extra entity {extra_id} (recipe only)"
            # ALTA_EXTRA_RECIPES="/Game/.../DR_X,..." adds one entity per recipe that carries only its name, so the
            # game loads the recipe's scripts and script_peek.py can record their shapes. Nothing is drawn.
            # "@<file>": one path per line, any number of them (they come a few to a message, as there is room).
            wanted = switches.text("ALTA_EXTRA_RECIPES").strip()
            first_named = 90
            if wanted.startswith("@"):
                with open(wanted[1:], encoding="utf-8") as f:
                    wanted, first_named = ",".join(f.read().split()), 5000
            for n, path in enumerate(x.strip() for x in wanted.split(",") if x.strip()):
                full = path if "." in path else path + "." + path.rsplit("/", 1)[-1]
                named = Entity(entity_id=first_named + n, archetype=full.rsplit(".", 1)[-1])
                named.bucket_mask |= 1 << REPLICATION_DESIRE_BUCKET
                named.bucket_payloads[REPLICATION_DESIRE_BUCKET] = (
                    lambda frame, asset=ds_asset_id(full): encode_replication_desire_bucket(
                        asset, frame_offset=max(0, frame - 1)))
                prod.add_entity(named)
                if first_named + n < 100 or n < 3:
                    what += f", entity {first_named + n} names {named.archetype}"
        from .world import weapons
        for thing in weapons.entities(self.body_anim, self.body_entity_id, self.body_appear_frame):
            thing.ds_leader = self.body_entity_id
            prod.add_entity(thing)
        from .world import worldmap                      # ALTA_MAP: what the key M shows, and the player's arrow on it
        self.world_map, drawn = worldmap.entities(self.body_entity_id, lambda: self.world.player and (
            self.world.player.position, getattr(getattr(self, "commands", None), "yaw", 0.0)), self.body_appear_frame)
        for thing in drawn:
            prod.add_entity(thing)
        from .world import challenge_list                # ALTA_CHALLENGE_LIST: None and nothing added when off
        challenge_list.joined(self.world, self.body_entity_id or 3, getattr(self.panels, "_changed", None))
        if self.world.bag and self.body_entity_id:
            for thing in held:
                thing.ds_leader = self.body_entity_id    # the game replays the player and what it carries together
                prod.add_entity(thing)
            log.info("[BAG] backpack is entity %d; %s", self.world.bag.backpack_id, ", ".join(
                f"slot {n}: {count:g} {key} (entity {eid})" for n, (eid, key, count) in self.world.bag.slots.items()))
            what += f", a backpack with {len(held) - 2} item(s)"
            if self.panels is not None:                  # the changed ledger goes out like a changed window
                from .world import item_moves
                self.item_moves = item_moves.ItemMoves(
                    self.world, self.panels._changed, self.body_entity_id,
                    weapons.equipper(self.body_anim, self.world.bag, self.body_entity_id))
        from .world import give
        self.giver = give.Giver(self.world, self.panels, self.body_entity_id)    # ALTA_GIVE, ALTA_GIVE_COMMANDS
        if getattr(self, "item_moves", None) is not None:
            self.item_moves.giver = self.giver
        from .world import commands
        if self.keep_world and getattr(self, "_first_rng", None) is not None:
            self.commands, self._first_rng = commands.Commands(self, rng=self._first_rng), None    # see start_world
        else:
            self.commands = commands.Commands(self)      # /spawn, /heal, ...: the chat box and ds/mcp.py
        return prod, what

    def _join_world(self, prod, what: str) -> str:
        """The world's part of a join: the room the player's own bits leave, then everything that stands and lives there,
        made in this order (the order gives the things their numbers and frames). -> the words for the log."""
        from .world.producer import try_out
        if self.keep_world:
            return self._join_kept_world(prod, what)     # ALTA_WORLD_START: the world is made once, see below
        # Things the server places in the world. ALTA_SPAWNS="barrel@500,-100|horse@500,200,50,180|stone+@300,0~5-12":
        # recipe key of ds/world/spawns.py @ forward, right[, up[, yaw]] in units from the player's start; "+" also
        # sends its script data; ~5-12 = it comes 5 seconds after the join and goes at 12 seconds. Off by default:
        # what each recipe's scripts need is still being worked out.
        taken = self.world.used_bits()
        own = prod.full_bits() - len(self.world.things) * prod.RECORD_BITS_MOST[0]
        self.world.set_room(self.WORLD_MESSAGE_BITS_MAX, own + self.ROOM_FOR_GROWTH)
        room = self.world.thing_room                     # room_bits, or less with ALTA_WORLD_SHARE
        if taken > room:
            log.warning("[WORLD] what was put in the world while the game was loading takes %d bits of every message; "
                        "there is room for %d", taken, room)
        from .world import world_save                    # ALTA_SAVE: what is the world's and was saved. Nothing without it
        world_save.before_spawns(self)
        spawn_text = switches.text("ALTA_SPAWNS").strip()
        if spawn_text.lower() not in NOTHING:
            from .world import spawns
            now = later = 0
            for item in spawns.split_spawns(spawn_text):
                try:                        # one at a time: a wrong one is left out, the player and the others are not
                    one, = spawns.parse_spawns(item, self.world.start or spawns.COAST_SPAWN)
                    if taken + self.world.bits_of(one) > room:
                        raise ValueError("there is no room for it beside what the player carries and the "
                                         f"{now + later} things before it")
                    if one.after > 0:       # what is wrong with it shows now, not when it is due
                        try_out(spawns.build_entities([one]))
                    self.world.plan_thing(one, self.world.placed_key(item, one))
                    taken += self.world.bits_of(one)
                    now, later = now + (one.after <= 0), later + (one.after > 0)
                except Exception as ex:  # noqa: BLE001 - a wrong name or number, a missing data file
                    log.warning("[SPAWN] %r is left out: %s: %s", item, type(ex).__name__, ex)
            what += f", {now} spawned things" + (f" and {later} to come" if later else "")
        from .world import beach                         # ALTA_BEACH: wood and stone on the shore; None without it
        before = self.world.used_bits()
        self.beach = beach.from_env(self.world, getattr(self, "giver", None), getattr(self.panels, "chat", None))
        taken += self.world.used_bits() - before         # `taken` less what is there now is what is still to come
        # Animals that live around the player: ALTA_WILDLIFE="doe*16" (ds/world/wildlife.py). Off by default.
        wild = switches.text("ALTA_WILDLIFE").strip()
        if wild.lower() not in NOTHING:
            from .world import wildlife
            try:
                what += ", wildlife: " + wildlife.settle(self.world, wild, to_come=taken - self.world.used_bits())
            except Exception as ex:  # noqa: BLE001 - the player comes first
                log.warning("[WILD] no wildlife: %s: %s", type(ex).__name__, ex)
        from .world import loot                          # ALTA_LOOT: chests and dropped things; None without it
        objects = getattr(self.keeper, "objects", None)
        self.loot = loot.from_env(self.world, getattr(self, "giver", None), getattr(self.panels, "chat", None),
                                  populate=objects is None or "containers" not in objects.state)
        if self.loot and getattr(self, "item_moves", None):
            self.item_moves.put_down = self.loot.drop    # what the player drops is a sack to pick up again
        from .world import trade                         # ALTA_TRADE: crafting, shops, putting things up; None without it
        self.trade = trade.from_env(self.world, getattr(self, "giver", None), self.panels, self.loot,
                                    getattr(self, "item_moves", None))
        if objects is not None:
            self.keeper._guarded("restoring camp and loot", lambda: objects.restore(self.trade, self.loot))
        from .world import combat                        # ALTA_COMBAT: shots that hit people; None without it
        self.combat = combat.from_env(self.world, self.body_anim, self.loot)
        from .world import bow
        self.bow_draw = bow.from_env(self.combat)
        from .world import prey                          # ALTA_ANIMAL_FLEE: deer that run from the player
        prey.from_env(self.world, self.combat)
        from .world import predators                     # ALTA_ANIMAL_ATTACK: wolves, bears and their like attack the player
        predators.from_env(self.world, self.combat)
        from .world import encounters                    # ALTA_ZONES: animals and bandits that come by themselves, by area
        try:
            zoned = encounters.from_env(self.world, self.loot, getattr(self.panels, "chat", None))
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[ZONE] nobody comes by zone: %s: %s", type(ex).__name__, ex)
        else:
            if zoned:
                log.info("[ZONE] %s", zoned)
        world_save.world_made(self)
        return what

    def _join_progress(self) -> None:
        """What counts what the player does, and the parts that hang on the player: made anew at every join."""
        from .world import progression                   # the reason to play: challenges, tiers, jobs, mail, tips; None without a switch
        try:
            self.progression = progression.from_env(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            self.progression = None
            log.warning("[PROGRESS] nothing is counted: %s: %s", type(ex).__name__, ex)
        from .world import gameplay                      # hunger, carcasses, clothing, wear, the own mule; None without a switch
        try:
            self.gameplay = gameplay.from_env(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            self.gameplay = None
            log.warning("[GAMEPLAY] nothing of it is on: %s: %s", type(ex).__name__, ex)
        try:                                             # ALTA_ITEM_QUALITY, ALTA_PELT_BONUSES, ALTA_DURABILITY: what each thing is
            from .world import gear
            gear.joined(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[GEAR] left out: %s: %s", type(ex).__name__, ex)
        from .world import weapon_mods                   # ALTA_WEAPON_MODS: what the 48 weapon mods do; None without the switch
        self.weapon_mods = weapon_mods.joined(self)
        from .world import paper_doll                    # ALTA_PAPER_DOLL: clothing and weapons in the character window
        self.paper_doll = paper_doll.joined(self)
        from .world import throwing                      # ALTA_THROW: tomahawks, fire bombs, dynamite, a thrown spear; None without it
        self.throwing = throwing.from_env(self)
        from .world import arrows_back                   # ALTA_ARROWS_BACK: into whose backpack an arrow comes back
        arrows_back.wired(self)
        from .world import quick_slots                   # ALTA_QUICK_SLOTS: Q, E and T are real slots; None without it
        self.quick_slots = quick_slots.joined(self)
        from .world import medical                       # ALTA_MEDICAL: what a bandage does besides healing; nothing while it is off
        self.medical = medical.joined(self)
        try:                                             # ALTA_FISHING: pole, cast, bite, fight, catch; None without it
            from .world import fishing
            self.fishing = fishing.from_env(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            self.fishing = None
            log.warning("[FISH] off: %s: %s", type(ex).__name__, ex)
        from .world import world_save                    # ALTA_SAVE: what is the character's and was saved. Nothing without it
        world_save.player_made(self)
        from .world import torch_more                    # ALTA_TORCH_REJOIN: a light that burned at the leave; nothing without it
        torch_more.joined(self)

    def _join_windows(self) -> None:
        """The game's own windows for all that, and the parts that are joined by name."""
        try:                                             # the game's own windows for all that; each has its own switch
            from .world import hud_status, job_window, mail_window, outpost_marks
            self.outpost_marks = outpost_marks.from_env(self.world, self.body_entity_id or 3,
                                                        getattr(self.panels, "_changed", None))
            job_window.joined(self.world, getattr(self, "jobs", None), getattr(self.panels, "_changed", None))
            from .world import job_board                     # ALTA_JOB_BOARDS: the page is the way out of the job window
            job_board.joined(self)
            mail_window.joined(self)
            hud_status.joined(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[ON SCREEN] a window of the progression is left out: %s: %s", type(ex).__name__, ex)
        # ALTA_COMPANY, ALTA_HUD_TRACK, ALTA_MENUS, ALTA_STORAGE, ALTA_COLLECT, ALTA_STATIONS, ALTA_DIG, ALTA_PARTY_FRAME,
        # ALTA_BUFFS, ALTA_DISCOVER, ALTA_PICKUP, ALTA_UPGRADES (after the stations, whose hooks it wraps); each alone, so one
        for name in ("company", "subzones", "hud_track", "menu_fill", "storage", "stations", "upgrades", "salvage", "research", "station_work", "glider", "trampling", "horse_rules", "mine", "party_frame", "buffs", "rest", "weather", "discovery", "pickup", "red_message", "learn_window", "station_window", "lost_gear", "bunker", "world_events", "world_plaque", "camp_chests", "lawless_marks", "loot_window", "loot_drag", "big_chests", "left_feather", "vendor_mark", "job_tent", "trading_stand", "salvage_window", "item_lock", "box_panel", "permission", "company_page", "company_window", "gear_page", "ranch", "emotes", "ladders", "animal_voice", "tent", "doors", "plant_gone", "fishing_hud", "fish_schools", "ammo_wheel", "feathers", "ranch_panel", "client_settings", "third_person", "more_commands", "camps_kept", "animals_kept", "kept_look", "overflow", "use_items", "carry_moves", "cabinets", "candle", "build_solid", "build_more", "build_far", "ranch_more", "home_more", "build_tools", "fires", "chips", "flags", "swimming", "body_moves", "meals", "body_rules", "sitting", "burning_sign", "animal_lands", "land_alert", "blood_trail", "fishing_show", "music_more", "hurt_marks", "track_recipe", "hud_boxes", "station_looks", "craft_boxes", "outpost_ruin", "burning_body", "place_signs", "tool_wheel", "body_words", "bullet_holes", "cracks", "second_key", "after_fall", "away", "body_forms", "miner_light", "item_menu"):
            try:                                         # that fails does not take the others with it
                import importlib
                importlib.import_module(f".world.{name}", __package__).joined(self)
            except Exception as ex:  # noqa: BLE001 - the player comes first
                log.warning("[ON SCREEN] %s is left out: %s: %s", name, type(ex).__name__, ex)
        try:                                             # ALTA_MAP_PLACES: areas, dangers and places on the map; nothing without it
            from .world import map_places
            map_places.joined(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[ON SCREEN] the map's places are left out: %s: %s", type(ex).__name__, ex)
        try:                                             # ALTA_CARCASS_FALL: a dead animal goes down the way it was hit. Nothing without it
            from .world import carcass
            carcass.joined(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[CARCASS] left out: %s: %s", type(ex).__name__, ex)
        try:                                             # ALTA_MAP_MARKS, ALTA_COMPASS: after the map's places. Nothing without them
            from .world import waymarks
            waymarks.joined(self)
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[ON SCREEN] your own marks are left out: %s: %s", type(ex).__name__, ex)
        from .world import world_save                    # ALTA_SAVE: what the windows keep of the character. Nothing without it
        world_save.windows_made(self)

    # --- a world that is kept: ALTA_WORLD_START=1 (ds/world/kept.py; world start split, stage 2, 23 December 2026) --------
    # Nothing from here to _detect_marker runs without the switch. NOT SEEN in the game: tests/test_world_start.py (K).
    _in_join = False                                     # a join was built and is not ended yet
    _first_rng = None                                    # see start_world
    # What the player's own entities take of a message with the normal start (MEASURED 23 December 2026, BUILD_LOG step 0):
    # the room a world gets that is started before anybody is there. At the join the real room is worked out as always.
    OWN_BITS_USUAL = 38_460

    def start_world(self, in_join: bool = False) -> str:
        """Once in a run of the server: everything that stands and lives in the world, in the order a join always made
        it in (the order gives the things their numbers and their frames). -> the words for the log.
        `in_join`: called while the first game comes in (the world's parts get that join's giver, chat and weapons, as
        they always did). Else nobody is there yet (ds/play.py, right after the Keeper): the parts are made without a
        player and get one with their joined(...) at every join."""
        if not self.keep_world or self.world_started:
            return ""
        import random
        from .world.producer import try_out
        world, what = self.world, ""
        mark, world.planning_for = world.planning_for, None      # what is made here is the world's, not a join's
        try:
            if not in_join:
                # Commands makes the first Random without a seed in a join, before the world makes its own. So that the
                # order stays, it is made first here too, and handed to Commands at the first join (_join_body).
                self._first_rng = random.Random()
                world.set_room(self.WORLD_MESSAGE_BITS_MAX, self.OWN_BITS_USUAL + self.ROOM_FOR_GROWTH)
            giver = getattr(self, "giver", None) if in_join else None
            panels = self.panels if in_join else None
            moves = getattr(self, "item_moves", None) if in_join else None
            chat = getattr(panels, "chat", None)
            if self.keeper:
                self.keeper.open_world()                 # the camp and the chests of the file; the world is saved from here on
            taken = world.used_bits()
            from .world import world_save                # ALTA_SAVE: what is the world's and was saved. Nothing without it
            world_save.before_spawns(self)
            spawn_text = switches.text("ALTA_SPAWNS").strip()
            if spawn_text.lower() not in NOTHING:
                from .world import spawns
                now = later = 0
                for item in spawns.split_spawns(spawn_text):
                    try:                    # one at a time: a wrong one is left out, the others are not
                        one, = spawns.parse_spawns(item, world.start or spawns.COAST_SPAWN)
                        if taken + world.bits_of(one) > world.thing_room:
                            raise ValueError("there is no room for it beside what the player carries and the "
                                             f"{now + later} things before it")
                        if one.after > 0:   # what is wrong with it shows now, not when it is due
                            try_out(spawns.build_entities([one]))
                        world.plan_thing(one, world.placed_key(item, one))
                        taken += world.bits_of(one)
                        now, later = now + (one.after <= 0), later + (one.after > 0)
                    except Exception as ex:  # noqa: BLE001 - a wrong name or number, a missing data file
                        log.warning("[SPAWN] %r is left out: %s: %s", item, type(ex).__name__, ex)
                what += f", {now} spawned things" + (f" and {later} to come" if later else "")
            from .world import beach                     # ALTA_BEACH: wood and stone on the shore; None without it
            before = world.used_bits()
            self.beach = beach.from_env(world, giver, chat)
            taken += world.used_bits() - before          # `taken` less what is there now is what is still to come
            wild = switches.text("ALTA_WILDLIFE").strip()
            if wild.lower() not in NOTHING:
                from .world import wildlife
                try:
                    what += ", wildlife: " + wildlife.settle(world, wild, to_come=taken - world.used_bits())
                except Exception as ex:  # noqa: BLE001 - the world comes first
                    log.warning("[WILD] no wildlife: %s: %s", type(ex).__name__, ex)
            from .world import loot
            objects = getattr(self.keeper, "objects", None)
            self.loot = loot.from_env(world, giver, chat, populate=objects is None or "containers" not in objects.state)
            if self.loot and moves:
                moves.put_down = self.loot.drop
            from .world import kept, trade
            self.trade = (trade.from_env(world, giver, panels, self.loot, moves) if in_join
                          else kept.trade_without_a_player(world, self.loot))
            if objects is not None:
                self.keeper._guarded("restoring camp and loot", lambda: objects.restore(self.trade, self.loot))
            from .world import combat
            self.combat = combat.from_env(world, self.body_anim, self.loot)
            if in_join:
                from .world import bow
                self.bow_draw = bow.from_env(self.combat)
            from .world import prey
            self.prey = prey.from_env(world, self.combat)
            from .world import predators
            self.predators = predators.from_env(world, self.combat)
            from .world import encounters
            try:
                zoned = encounters.from_env(world, self.loot, chat)
            except Exception as ex:  # noqa: BLE001 - the world comes first
                log.warning("[ZONE] nobody comes by zone: %s: %s", type(ex).__name__, ex)
            else:
                if zoned:
                    log.info("[ZONE] %s", zoned)
            world_save.world_made(self)
        finally:
            world.planning_for = mark
        self.world_started = True
        log.info("[WORLD] the world is started, and it is kept over the joins (ALTA_WORLD_START): %d things, %s%s",
                 len(world.things), "with the first game" if in_join else "before anybody is there", what)
        return what

    def start_world_early(self) -> bool:
        """ds/play.py, once the Keeper is there and before the port is open: the kept world is started with nobody in.
        -> it stands. Never raises: when it cannot be made, the world is empty again and the first game starts it."""
        if not self.keep_world or self.world_started:
            return self.world_started
        if self.world.start is None:                     # no start place is known: the first game brings one
            return False
        try:
            self.start_world()
        except Exception as ex:  # noqa: BLE001 - the server must come up; the first join makes the world as it always did
            log.exception("[WORLD] the world could not be started before a game is there (%s: %s): the first game starts it",
                          type(ex).__name__, ex)
            self.world_started, self._first_rng = False, None
            room = self.world.room_bits
            self.world.new_game()
            self.world.room_bits = self.WORLD_MESSAGE_BITS_MAX // 3 if room is not None else None
        return self.world_started

    def _join_kept_world(self, prod, what: str) -> str:
        """The world's part of a join when the world is kept: the room the player's own bits leave; then the world is
        started (the first game of a run without an early start), or it is shown to this connection as it stands and its
        parts get this join's player."""
        world = self.world
        own = prod.full_bits()                           # nothing of the world is in `prod` yet: only the player's own
        world.set_room(self.WORLD_MESSAGE_BITS_MAX, own + self.ROOM_FOR_GROWTH)
        if not self.world_started:
            return what + self.start_world(in_join=True)     # made with this join's giver, chat and weapons, as always
        room, taken = world.thing_room, world.used_bits()
        log.info("[WORLD] of a message of %d bits the player's own data takes %d, the world has room for %d and uses %d",
                 self.WORLD_MESSAGE_BITS_MAX, own, room, taken)
        if taken > room:
            log.warning("[WORLD] the kept world takes %d bits of every message; beside this player there is room for %d",
                        taken, room)
        for number in [n for n in world.things if n in prod.entities]:       # PLAN break 18: a number can stand for one only
            log.error("[WORLD] entity %d of the player's own has the number of a thing of the kept world (%s): the own one "
                      "is left out of this join", number, world.things[number].key)
            prod.remove_entity(number)                   # the game has never heard of it: it is simply not there
        shown = world.show_again(prod)
        what += f", {shown} things of the kept world"
        from .world import bow, encounters, life
        giver, moves, chat = getattr(self, "giver", None), getattr(self, "item_moves", None), getattr(self.panels, "chat", None)
        loot, trade, combat, prey = (getattr(self, name, None) for name in ("loot", "trade", "combat", "prey"))
        beasts = getattr(self, "predators", None)

        def drops() -> None:
            if loot and moves:
                moves.put_down = loot.drop               # what the player drops is a sack to pick up again

        def lives() -> None:
            if world.life is not None:                   # the player and what they carry go to the game first, as always
                world.life._next_look = world.life_clock + life.START_SECONDS
        for name, joined in (("the saving", lambda: self.keeper and self.keeper.kept_join()),
                             ("loot", lambda: loot and loot.joined(giver, chat)), ("dropping", drops),
                             ("the shore", lambda: getattr(self, "beach", None) and self.beach.joined(giver, chat)),
                             ("trade", lambda: trade and trade.joined(giver, self.panels, moves)),
                             ("combat", lambda: combat and combat.joined(self.body_anim)),
                             ("prey", lambda: prey and prey.joined()), ("predators", lambda: beasts and beasts.joined()),
                             ("zones", lambda: encounters.joined(world, chat)), ("what lives", lives)):
            try:
                joined()
            except Exception as ex:  # noqa: BLE001 - the player comes first, and one part never stops another
                self._world_error(f"the kept world, {name} for this join", ex)
        self.bow_draw = bow.from_env(combat)
        return what

    def _kept_join(self, addr) -> None:
        """_start_world_heartbeat for a kept world: the same four calls in the same order. What they plan and put into the
        world is marked as this join's (world.planning_for) and goes with it (end_join); what start_world makes is not."""
        import time
        world = self.world
        if self.keeper and self.world_started:
            self.keeper.join_begins()                    # the world's parts as they are now, for what registers again
        self._in_join = True                             # from here on there is something to end, also when it fails half-way
        world.planning_for = True
        from .world import animals
        own_time = animals.own_time                      # /freezeai: the frames the animals have stood still so far. Commands
        was = own_time.since, own_time.lost              # and still frozen: they stay so, at the same step of their ways
        stood = own_time.lost + (max(0, world.frames_ahead - own_time.since) if own_time.since is not None else 0)
        try:
            prod, what = self._join_body(addr)
            if self.world_started:                       # (made in _join_body) sets them to 0 for a world that is new; the
                animals.own_time.lost = stood            # animals of a kept one would jump that far along their ways
                if animals.own_time.since is not None:   # (Commands knows that /freezeai is still on)
                    animals.own_time.since, animals.own_time.lost = was
            what = self._join_world(prod, what)
            self._join_progress()
            self._join_windows()
            try:                                         # the digging hangs on this join's swings and gathering
                from .world import stations
                made = stations.of(getattr(self, "trade", None))
                if made is not None:
                    made.joined(self.body_anim, getattr(self, "gather", None))
            except Exception as ex:  # noqa: BLE001 - the player comes first
                self._world_error("the kept world, stations for this join", ex)
        finally:
            world.planning_for = None                    # from here on the world plans for itself again
        world.arrived()
        self._stepped_at = None                          # the first step with this game is 0 s long, as it always was
        self.world_ready[addr] = (time.monotonic(), prod)
        log.info("[M6] world ready -> channel-3 heartbeat on (%g Hz frames, one message per tick), "
                 "entities: %s", self.HEARTBEAT_HZ, what)
        self.send_world_heartbeats()

    def _before_kept_join(self) -> None:
        """First in new_connection: the player before may have gone without a goodbye. Noted first, then their join ends."""
        if self.keeper:
            self.keeper.before_join_kept()
        self.end_join()

    def end_join(self) -> None:
        """The join is over: what it put into the kept world goes, the world's own stays. Call it after the player was
        noted for the save (materials of a craft job and thrown things that lie are counted there first). Never raises;
        a second call does nothing."""
        if not self._in_join:
            return
        self._in_join = False

        def gameplay_leaves():
            from .world import gameplay
            mine = getattr(self, "gameplay", None)
            if mine is not None:
                mine.leave()                             # down from the horse, the horse out of the world, hunger stands still
                if gameplay._last is mine:
                    gameplay._last = None                # so that the next join does not do it a second time

        def boards_close():
            jobs = getattr(self, "jobs", None)
            for number in list(getattr(jobs, "mine", None) or ()):
                self.world.remove_thing(number)          # what a job put there to hunt is that game's: the next game's
            if jobs is not None and hasattr(jobs, "close"):      # jobs make their own (review of stage 2: they stood twice)
                jobs.close()
            from .world import job_window
            board = getattr(job_window, "_now", None)
            if board is not None and hasattr(board, "close"):
                board.close()

        def thrown_things_go():
            thrown = getattr(self, "throwing", None)
            if thrown is not None:                       # what lay there is in the saved backpack (Keeper._outside)
                lying = getattr(thrown, "lying", None) or []
                for number in [one.number for one in lying] + list(getattr(thrown, "flying", ())) + list(getattr(thrown, "_shown", ())):
                    if number in self.world.things:
                        thrown._away(number)
                del lying[:]
                thrown.stale = True

        def arrows_go():
            tracer = getattr(getattr(self, "combat", None), "tracer", None)
            if tracer is not None:
                tracer.lower()
                for number in list(tracer.arrows):
                    tracer._away(number)
            from .world import arrows_back               # ALTA_ARROWS_BACK: what lay there is in the saved backpack
            arrows_back.over(self)

        def craft_job_ends():
            trade = getattr(self, "trade", None)
            crafting = getattr(trade, "crafting", None)
            if crafting is not None:
                crafting.job = None                      # its materials are in the saved backpack: no product comes later
            from .world import stations
            made = stations.of(trade)
            if made is not None:
                made.waiting.clear()
                made.jobs.clear()

        def nobody_takes():
            loot = getattr(self, "loot", None)
            if loot is not None:                         # a chest that was being emptied keeps the rest: nobody is there
                loot.giver, loot.say = None, (lambda text: None)      # to take it. The next join brings its own (joined)

        for what, do in (("the own animal and the hunger", gameplay_leaves), ("the job boards", boards_close),
                         ("thrown things", thrown_things_go), ("arrows", arrows_go), ("the craft job", craft_job_ends),
                         ("the chests", nobody_takes), ("the things and plans of the join", self.world.end_join)):
            try:
                do()
            except Exception as ex:  # noqa: BLE001 - one part never stops another
                self._world_error("the end of a join, " + what, ex)

    def _step_alone(self, now: float) -> int:
        """Nobody is in: a kept world that was visited in this run goes on by its clock, at most 1 s a step (a server that
        hung does not jump), without the player's own rules, and is saved now and then. One that nobody has visited yet
        stands still, so that the first join finds what it always found."""
        world = self.world
        if not (self.world_started and world.visited):
            self._stepped_at = None
            return 0
        try:
            world.step(0.0 if self._stepped_at is None else min(1.0, max(0.0, now - self._stepped_at)))
        except Exception as ex:  # noqa: BLE001 - whatever goes wrong in the rules of the world
            self._world_error("the game step with nobody in", ex)
        self._stepped_at = now
        if self.keeper:
            self.keeper.look_world()
        return 0

    def _detect_marker(self, data) -> None:
        """Decide once per connection whether packets carry the AESGCM marker byte.
        CAPTURED 2026-12-20: with encryption allowed the client loads the AESGCM
        component and every packet has the byte; with net.AllowEncryption=0 the
        component is not loaded and the byte is absent. The right reading is the
        one whose sequence number is the next one expected after the handshake."""
        from .unreal.packet import seq_diff
        framing = self.codec.framing
        for loaded in (True, False):
            framing.aesgcm_loaded = loaded
            try:
                pkt = self.codec.unwrap_packet(data, update_state=False)
            except PacketError:
                continue
            if not pkt.is_handshake and seq_diff(pkt.seq, self.codec.in_seq) == 1:
                self._marker_known = True
                log.info("[M1] packet framing: AESGCM marker byte %s",
                         "present" if loaded else "absent (client has encryption off)")
                return
        framing.aesgcm_loaded = True

    def _drive_connection(self, data, addr):
        if not self._marker_known:
            self._detect_marker(data)
        try:
            pkt = self.codec.unwrap_packet(data)
        except PacketError as ex:
            self._note_unknown("packet", f"a packet from {addr} ({len(data)} bytes) was not accepted: {ex}", data)
            return
        if pkt.is_handshake:
            log.info("stray handshake packet from %s after connect (ignored)", addr)
            return
        for message, arrived in self.delivery.heard(pkt):
            self._world_message_answer(message, arrived)
        bunches: list[dict] = []
        try:
            bunch_mod.decode_bunches_ex(BitReader(pkt.payload, pkt.payload_bits), bunches)
        except Exception as ex:  # noqa: BLE001 - framing residuals surface here; the bunches in front of it are good
            self._note_unknown("bunches", f"a packet from {addr} could be split into messages only in part "
                               f"({len(bunches)} read, then {type(ex).__name__}: {ex})", pkt.payload, pkt.payload_bits,
                               read=[{k: v for k, v in b.items() if k != "payload"} for b in bunches])
        sess = self.sessions.get(addr)
        if sess is None:
            return
        asm = self._partials.setdefault(addr, bunch_mod.PartialAssembler())
        for piece in bunches:
            try:
                if not self._drive_bunch(sess, addr, asm, piece):
                    return
            except Exception as ex:  # noqa: BLE001 - one message the server fails on must not cost the others
                self.note_error(f"a message on channel {piece['channel']}", ex, piece["payload"], piece["bits"],
                                header={k: v for k, v in piece.items() if k != "payload"})

    def _drive_bunch(self, sess, addr, asm, piece: dict) -> bool:
        """One message (or a piece of one) from the game. False: the game has left, nothing after it counts."""
        b = asm.add(piece)
        if b is None:
            return True                                    # split bunch: waiting for more pieces
        if b.get("pieces"):
            log.info("[M4] joined a split message on channel %d (%d bits)", b["channel"], b["bits"])
        channel, cpayload, cbits = b["channel"], b["payload"], b["bits"]
        if channel == bunch_mod.CONTROL_CHANNEL_INDEX and b["close"]:
            # Closing the control channel ends the connection: the game's goodbye (CAPTURED, 21 recordings). A game
            # that is killed or crashes sends none; then the next one takes its place.
            self.game_left(addr)
            return False
        if channel in self.actor_channels:
            self._drive_actor_channel(addr, channel, b)
            return addr in self.hs_done  # /logout ends the connection even inside a packet
        cap = self._client_capture()
        if channel == self.ALTA_NETWORK_CHANNEL and not b["open"] and not b["close"]:
            if cap:
                cap.stream(channel, b)
            # CAPTURED 2026-12-21: once our heartbeat starts, the client streams
            # channel-3 data about every 17 ms. Log the first; count the rest.
            self.alta_rx = getattr(self, "alta_rx", 0) + 1
            if self.input_tracker is None:
                log.info("[M6] client channel-3 data started (%d bits): the game's input commands, "
                         "decoded below (ds/world/input_decode.py)", cbits)
            self._on_client_input(cpayload, cbits)
            return True
        if channel != bunch_mod.CONTROL_CHANNEL_INDEX:
            if cap and cbits:
                cap.other(channel, b)
            flags = "".join(f" {k}" for k in ("open", "close", "reliable", "partial", "exports")
                            if b[k])
            name = f" ({b['name']})" if b["name"] else ""
            if channel == self.ALTA_NETWORK_CHANNEL and b["open"]:
                log.info("bunch on channel %d%s from %s:%s chseq=%s bits=%d: the game opens its side of the world channel",
                         channel, name, addr, flags, b["ch_sequence"], cbits)       # in every join
                return True
            self._note_unknown(f"channel {channel}{name}{flags}", f"a message on channel {channel}{name}, which the "
                               f"server does not use ({cbits} bits,{flags or ' no flags'})", cpayload, cbits,
                               header={k: v for k, v in b.items() if k != "payload"})
            return True
        self._drive_control(sess, addr, BitReader(cpayload, cbits))
        return True

    def _slash_command(self, call) -> str:
        """The answer to a line that was typed with a slash in front. The game sends it as a call of its own, without
        the slash, and not as a chat line (SEEN, run 160104: "/give ..." was typed and nothing happened)."""
        from .world.chat import read_command
        try:
            text = read_command(call.params, call.param_bits)
        except (EOFError, ValueError) as ex:
            self._note_unknown(call.name, f"a typed command did not decode: {ex}", call.params, call.param_bits)
            return ""
        return self._command("/" + text) or ""

    def _command(self, text: str) -> str | None:
        """The answer to a typed command (world/commands.py), None when the text is none. The first line of it: the chat
        gets the others by itself, one after the other."""
        commands = getattr(self, "commands", None)       # made with the world
        if commands is None:
            return "The world is not ready yet." if text.startswith("/") else None
        if not self.giver.commands:
            return "Commands are switched off: start the server with ALTA_GIVE_COMMANDS=1" if text.startswith("/") else None
        from .world.chat import LONGEST
        first, *more = self.chat_lines(commands.answer(text), LONGEST) or [None]
        chat = getattr(self.panels, "chat", None)
        if chat is not None:
            chat.lines.answer(more)
        return first

    @staticmethod
    def chat_lines(text: str | None, longest: int) -> list[str]:
        """A text in pieces that fit in a line of the chat, cut between words."""
        import textwrap
        return [piece for line in (text or "").split("\n") for piece in textwrap.wrap(line, longest)]

    def _chat(self, addr, channel, call) -> None:
        """The chat box: what the player typed is sent back, which is what puts it on the screen, and one first line
        some seconds after the box is there (the game reports its camera about twice a second, that is the clock).
        The texts and names stay out of the log."""
        chat = getattr(getattr(self, "panels", None), "chat", None)
        if chat is None:
            return
        from . import hud
        from .world.chat import LONGEST, read_message
        if call.name == "ServerSendChatMessage":
            try:
                where, text = read_message(call.params, call.param_bits)
            except (EOFError, ValueError) as ex:
                self._note_unknown("ServerSendChatMessage", f"a chat message did not decode: {ex}", call.params,
                                   call.param_bits)
                return
            chat.message_sent()
            from .world import word_filter               # ALTA_WORD_FILTER; the same text without it
            text = text if text.lstrip()[:1] in ("/", "!") else word_filter.clean(text)
            who = getattr(self.begun_play, "character_name", "") or "You"
            line = dict(message=text[:LONGEST], channel_name=where or hud.GLOBAL_CHANNEL_NAME,
                        sender_user_id="local-player", sender_display_name=who[:40])
            said = self._command(text) if text.lstrip()[:1] in ("/", "!") else None
            if said:                             # "/give short bow": the answer, not what was typed
                line = dict(message=said[:LONGEST])
        elif call.name == "ServerScriptSlashCommandExec":
            chat.message_sent()
            line = dict(message=self._slash_command(call)[:LONGEST])
        else:
            line = dict(message=chat.hello() if call.name == "ServerSetSpectatorLocation" else "")
        if line["message"] and addr in self.hs_done:
            payload, bits = hud.build_chat_message(**line)
            self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                             name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)
            log.info("[CHAT] -> a line of %d letters", len(line["message"]))

    def _drive_actor_channel(self, addr, channel, b) -> None:
        """A bunch from the client on a channel this server opened: one call
        (RPC) on that actor. Each kind of call is logged the first time only."""
        call = actor_mod.read_client_call(b["payload"], b["bits"])
        cap = self._client_capture()
        if cap:
            if call is None:
                cap.undecoded(channel, self.actor_channels[channel], b)
            else:
                cap.call(channel, self.actor_channels[channel], call, bunch=b)
        if call is None:
            kind = self.actor_channels[channel]
            self._note_unknown(f"not a call on {kind}", f"a message on channel {channel} ({kind}) that is not a call "
                               f"the server can read ({b['bits']} bits)", b["payload"], b["bits"],
                               header={k: v for k, v in b.items() if k != "payload"})
            return
        first = call.name not in self.calls_seen          # by this game: each one gets its own answers
        self.calls_seen.add(call.name)
        self.client_calls[call.name] = self.client_calls.get(call.name, 0) + 1
        if call.name == "ServerScriptConsoleCommandExec":
            self._menu_logout(addr, channel, call)
            return
        from .world import client_settings               # ALTA_TUTORIAL_SETTING: the player's own settings. Nothing without it
        client_settings.heard(self, call)
        if call.name == "ServerSetSpectatorLocation":
            # The game's own report of where its camera is (about 2.5 a second).
            from .world.body_report import read_spectator_location, read_spectator_rotation
            where = read_spectator_location(call.params, call.param_bits)
            if where is not None:
                # Fall damage. The body, not the eye: looking up or down moves the eye's height by up to 70.
                if self.body_tracker.feed_camera(where, rotation=read_spectator_rotation(call.params, call.param_bits)):
                    self.world.player_moved(where if where == (0.0, 0.0, 0.0)
                                            else self.body_tracker._body_from_camera(), self.body_tracker.settled())
                    if where != (0.0, 0.0, 0.0):
                        from .world import true_ground   # ALTA_TRUE_GROUND: where he walks the ground is known. Nothing without it
                        true_ground.heard(self, self.body_tracker._body_from_camera())
        self._chat(addr, channel, call)
        if call.name == "ServerPlayerWorldReady":
            self._start_world_heartbeat(addr)
            if first:
                # One line of text for the player, once per connection (ds/hud.py). ALTA_HUD_HELLO lists the
                # calls to send ("off" for none; kinds: diag, console, chat, message); ALTA_HUD_TEXT is the text.
                from . import hud
                text = switches.text("ALTA_HUD_TEXT", "Local server says hello")
                for kind in switches.text("ALTA_HUD_HELLO", "diag,console").replace(" ", "").split(","):
                    if kind in hud.BUILDERS:
                        payload, bits = hud.build(kind, text)
                        seq = self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                                               name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)
                        log.info("[HUD] -> %s (call %d) on channel %d, %d bits, chseq %d",
                                 hud.call_name(kind), hud.BUILDERS[kind][0], channel, bits, seq)
        if call.name == "ServerBegunPlay":
            try:
                self.begun_play = actor_mod.read_begun_play(call)
            except (EOFError, ValueError) as ex:
                self._note_unknown("ServerBegunPlay", f"ServerBegunPlay did not decode: {ex}", call.params,
                                   call.param_bits)
                return
            bp = self.begun_play
            self._save_begun_play(bp)
            if first:
                self._confirm_character(bp)
            # Names and the session text stay out of the log: lengths only.
            log.info("[M4] client began play: ServerBegunPlay, dictionary hash %s (%s), observer=%s, "
                     "user name %d chars, session text %d chars",
                     f"{bp.dictionary_hash:08x}" if bp.dictionary_hash is not None else "not sent",
                     "matches Alta.adic" if bp.dictionary_hash == actor_mod.ALTA_ADIC_HASH else "UNEXPECTED",
                     bp.observer, len(bp.user_name), len(bp.session_json))
            if self.reply_game_params and first:
                # The server's answer: its session parameters. Parameter types are
                # not known, so every one is left unsent (default): one zero bit
                # per parameter. game_params_bits lists the sizes to send.
                seed = int(switches.text("ALTA_WORLD_SEED", actor_mod.REAL_SESSION_SEED))
                # Optional: only place points of interest within a radius of one
                # spot ("x,y,z,radius" in Unreal units), so the world loads fast.
                near = [float(v) for v in switches.text("ALTA_POI_FILTER").split(",") if v]
                if len(near) == 4:
                    payload, bits = actor_mod.build_game_params(
                        seed=seed, filter_from=tuple(near[:3]), filter_radius=near[3])
                    log.info("[M5] points of interest limited to %.0f units around %.0f,%.0f,%.0f",
                             near[3], *near[:3])
                else:
                    payload, bits = actor_mod.build_game_params(seed=seed)
                self._send_bunch(addr, payload, bits, ch_index=channel, name="Actor",
                                 name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)
                log.info("[M5] -> ClientSendGameParams (call %d) on channel %d, world seed %d, %d bits",
                         actor_mod.CLIENT_SEND_GAME_PARAMS, channel, seed, bits)
                from . import join_fade                  # ALTA_JOIN_FADE: black until the ground stands; None without it
                self.join_fade = join_fade.begin(self, addr, channel)
                if self.start_location:
                    # Set the controller's spawn location, then leave and re-enter
                    # the Spectating state so the camera is respawned there.
                    actor = dict(name="Actor", name_index=bunch_mod.NAME_ACTOR_HARDCODED_INDEX)
                    # Order matters: leave Spectating first (that may store the old
                    # spectator's position), then set the spawn location, then re-enter.
                    payload, bits = actor_mod.build_goto_state("Inactive")
                    self._send_bunch(addr, payload, bits, ch_index=channel, **actor)
                    payload, bits = actor_mod.build_property_update(
                        [(actor_mod.PLAYER_CONTROLLER_SPAWN_LOCATION_HANDLE, self.start_location)])
                    self._send_bunch(addr, payload, bits, ch_index=channel, **actor)
                    payload, bits = actor_mod.build_goto_state("Spectating")
                    self._send_bunch(addr, payload, bits, ch_index=channel, **actor)
                    log.info("[M5] -> spawn location %.0f,%.0f,%.0f (handle %d), then ClientGotoState "
                             "Inactive and Spectating (call %d)", *self.start_location,
                             actor_mod.PLAYER_CONTROLLER_SPAWN_LOCATION_HANDLE, actor_mod.CLIENT_GOTO_STATE)
        elif first:
            log.info("[M4] client call on channel %d: %s (%d parameter bits); repeats are counted, not logged",
                     channel, call.name, call.param_bits)

    def _on_client_input(self, payload: bytes, nbits: int) -> None:
        """Decode one channel-3 message from the game (its input commands). Changes in buttons, movement
        throttle and flags are logged as they happen, look-only changes at most once a second; every new
        command goes to client_inputs.jsonl in the run folder. A message that cannot be read to its end counts up to
        that point, and is written down (_note_input_trouble)."""
        tracker = self.input_tracker
        if tracker is None:
            from .world.input_decode import InputTracker
            tracker = self.input_tracker = InputTracker()
        self._wake_up()
        pkt, fresh, lines, err = tracker.feed(payload, nbits)
        if err is not None:
            self._note_input_trouble(pkt, len(fresh), payload, nbits)
        if pkt.new_one_shots:
            self._on_one_shots(pkt.new_one_shots)
        if tracker.last_one_shot:
            # Confirmed with the next world message (P4); until then the game repeats each of them 60 times a second.
            for _t0, prod in self.world_ready.values():
                prod.oneshot_ack = tracker.last_one_shot
        if pkt.compressed and tracker.compressed <= 3:
            log.info("[INPUT] a compressed input message (%d bits): compressed ones are counted, not decoded",
                     nbits)
        # Acknowledge the input: ALTA_INPUT_ACK = steer (default: P1 and the clock number P3), ack (P1 only),
        # 0 (nothing, as before 21 December 23:40). Until now the game was never told its input arrived and
        # ran 40 to 175 frames behind the server's frame in the first seconds (SEEN, runs 223506, 230845).
        ack_mode = switches.text("ALTA_INPUT_ACK", "steer").strip().lower()
        if ack_mode not in ("0", "off", "no", "false") and tracker.last_frame > 0:
            for _t0, prod in self.world_ready.values():
                if tracker.last_frame > prod.last_ack:
                    if prod.last_ack == 0:
                        log.info("[INPUT] acknowledging input from frame %d on (mode %s)",
                                 tracker.last_frame, ack_mode)
                    prod.last_ack = tracker.last_frame
                prod.steer_clock = ack_mode == "steer"
        for line in lines:
            log.info("[INPUT] decoded: %s", line)
        panels, anim = self.panels, self.body_anim
        if panels is not None or anim is not None:
            from .world.body_anim import CROUCH
            from .world.input_decode import button_bits
            for c in fresh:
                before = (panels and panels.version, anim and anim.version, self.health.version)
                buttons = button_bits(c["Input"]["Buttons"])
                in_window = panels is not None and panels.in_window             # before this command
                able = () if self.health.down or (self.health.downed and self.health.downed.reeling) else buttons       # nothing for the hands to do while bleeding out
                if self.health.downed and self.health.downed.screen is not None:      # also without a key: it must see F let go
                    able = self.health.downed.screen.fresh(able)         # not the F that woke them up (death.py)
                # Nor does somebody who lies there crouch: with the key held at the fall the server took the player who
                # got up again for crouched, half a metre off, until the next crouch.
                self.body_tracker.feed_crouch(CROUCH in able)
                if self.health.down and getattr(anim, "wanted", 0):
                    anim.select(0)                               # and nothing in them
                if self.health.down and getattr(anim, "tool_pick", None) is not None:
                    anim.tool_pick = None                        # ALTA_TOOL_KEY: X let go by the fall draws no tool
                from .world import prompts, build_menu           # ALTA_BUILD_MENU: its keys come first, it shows a thing at the look
                able = build_menu.feed_input(self, able, c["Input"]["RotationPitch"] * 360 / 65536,
                                             c["Input"]["RotationYaw"] * 360 / 65536, in_window, self.health.down)
                aim = prompts.aim(self)                          # ALTA_PROMPTS: one choice of the thing that F is for
                if aim is not None:
                    able = aim.feed(able, c["Input"]["RotationPitch"] * 360 / 65536, c["Input"]["RotationYaw"] * 360 / 65536,
                                    in_window or self.health.down)
                    looks = c["Input"]["RotationYaw"]
                    if aim.late_yaw is not None:                 # ALTA_HOLD_COUNTS: a tap that counts now is for what he looked at then
                        c["Input"]["RotationYaw"] = aim.late_yaw
                from .world import bed_sleep                     # ALTA_SLEEP_HOLD: F held at one's own bed
                able = bed_sleep.feed_input(self, able, c["Input"]["RotationYaw"] * 360 / 65536, in_window or self.health.down)
                from .world import lost_gear                     # ALTA_LOST_GEAR: F at the box of a death
                able = lost_gear.feed_input(self, able, c["Input"]["RotationYaw"] * 360 / 65536, in_window or self.health.down)
                from .world import doors                         # ALTA_DOORS: F at a door of a settlement
                able = doors.feed_input(self, able, c["Input"]["RotationYaw"] * 360 / 65536, in_window or self.health.down)
                if getattr(self, "timber", None) is not None:
                    able = self.timber.controls(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window, self.health.down)
                if getattr(self, "beach", None) is not None:     # before the chest: opening one takes it out of reach
                    from .world import beach
                    self.beach.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window,
                                          beach.somebody_elses(self, c["Input"]["RotationYaw"] * 360 / 65536))
                if getattr(self, "loot", None) is not None:
                    self.loot.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window)
                from .world import horse_window                  # ALTA_HORSE_WINDOW: F at an animal for sale
                able = horse_window.feed_input(self, able, c["Input"]["RotationYaw"] * 360 / 65536, in_window or self.health.down)
                from .world import emotes                        # ALTA_EMOTES: B, the numpad; no fire while the wheel is open
                able = emotes.feed_input(able, in_window or self.health.down)
                if getattr(self, "trade", None) is not None:
                    self.trade.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window)
                from .world import box_panel                     # ALTA_BAGS_PANEL: Z at the own animal opens its bags
                able = box_panel.feed_input(self, able, in_window or self.health.down)
                ride = getattr(self, "riding", None)
                if ride is not None:
                    blocked = in_window or self.health.down or bool(panels and panels.in_window)
                    keeper = None
                    if not blocked and ride.stable.animal is None and getattr(self, "trade", None) is not None \
                            and getattr(self, "gameplay", None) is not None:
                        keeper = self.gameplay.stable_here()
                    ride.controls(able, bool(c["Input"]["ThrottleX"] or c["Input"]["ThrottleY"]), blocked, keeper)
                    from .world import horse_rules               # ALTA_HORSE_RULES=medic: H while bleeding out
                    horse_rules.downed_keys(self, buttons)
                if getattr(self, "progression", None) is not None:
                    self.progression.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window)
                from .world import mail_window                   # ALTA_MAILBOX: F at the mailbox opens the mail window
                # The starter vendor and mailbox are within one interaction radius of each other.
                # A trader already targeted by this press must keep its window.
                mail_window.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536,
                                       in_window or (panels is not None and panels.in_window))
                if getattr(self, "gameplay", None) is not None:
                    self.gameplay.feed_input(able, c["Input"]["RotationYaw"] * 360 / 65536, in_window)
                from .world import glider                        # ALTA_GLIDER: Space in the air opens it, F closes it
                glider.feed_input(self, able, in_window or self.health.down)
                from .world import ladders                       # ALTA_LADDER: the keys of a body that climbs
                ladders.feed_input(self, able, c["Input"]["ThrottleX"], c["Input"]["ThrottleY"])
                from .world import sitting                       # ALTA_SIT: Z at a campfire
                sitting.feed_input(self, able, bool(c["Input"]["ThrottleX"] or c["Input"]["ThrottleY"]), in_window or self.health.down)
                if aim is not None:
                    aim.done()
                    c["Input"]["RotationYaw"] = looks
                from .world import carry_moves                   # ALTA_CARRY_MOVES: DELETE, and R held at a tile of the open inventory
                carry_moves.feed_input(self, buttons, in_window or self.health.down)
                if getattr(self, "item_moves", None) is not None:
                    self.item_moves.feed_input(() if in_window else able)   # Q: the heal key (healing.py)
                if panels is not None:
                    panels.feed_input(build_menu.for_panels(self, buttons))
                self.health.feed_input(() if in_window and not self.health.down else buttons)             # Give Up, while bleeding out
                pitch, yaw = c["Input"]["RotationPitch"] * 360 / 65536, c["Input"]["RotationYaw"] * 360 / 65536
                if getattr(self, "commands", None) is not None:
                    self.commands.look(pitch, yaw)
                if getattr(self, "combat", None) is not None:
                    self.combat.feed_input(pitch, yaw, c["Input"]["ThrottleX"], c["Input"]["ThrottleY"],
                                       c.get("RewindSeconds") or 0.0)
                    from .world import recoil                   # ALTA_RECOIL: the log says what the view did after a shot
                    recoil.looked(self)
                from .world import ping                         # ALTA_PING: the middle mouse button marks what is looked at
                ping.feed_input(self, buttons, pitch, yaw, in_window or self.health.down)
                from .world import saddle                       # ALTA_RIDE: the horse goes where he goes
                saddle.feed(self, c, () if in_window else able)
                from .world import third_person                 # ALTA_VIEW: the key, and first person on a horse
                third_person.feed(self, buttons, in_window)
                if getattr(self, "throwing", None) is not None:  # ALTA_THROW: E throws; before the weapons, for the spear
                    self.throwing.feed_input(able, in_window)
                from .world import quick_slots                   # ALTA_QUICK_SLOTS: T, the light in the left hand
                quick_slots.feed_input(able, in_window)
                if anim is not None:
                    if self.bow_draw is not None:
                        able = self.bow_draw.feed(able, in_window or (panels is not None and panels.in_window))
                    from .world import body_moves                # ALTA_MOVES: auto-run; too wounded to sprint; a load falls
                    able = body_moves.feed_input(self, able, c["Input"]["ThrottleX"], in_window)
                    anim.feed_input(able, c["Input"]["ThrottleX"], c["Input"]["ThrottleY"], in_window)
                    from .world import pickup_hand, run_anim     # ALTA_PICKUP_HAND: the hand that reaches; ALTA_RUN: Shift
                    pickup_hand.feed(self)
                    run_anim.feed(self, c["Input"]["ThrottleX"])
                    body_moves.fed(self, c["Input"]["ThrottleX"])
                self.input_seen = c["Frame"]["Value"]
                if before != (panels and panels.version, anim and anim.version, self.health.version):
                    self.input_changed = self.input_seen
        folder = getattr(self, "private_dir", None)
        if fresh and folder is not None and self.recording:
            import json
            fh = self.__dict__.get("_input_file")
            if fh is None:
                from pathlib import Path
                fh = self._input_file = open(Path(folder) / "client_inputs.jsonl", "a", encoding="utf-8")
            for c in fresh:
                fh.write(json.dumps(c, separators=(",", ":")) + "\n")
            fh.flush()

    def _note_input_trouble(self, pkt, used: int, payload: bytes, nbits: int) -> None:
        """An input message that could not be read to its end."""
        import re
        half = pkt.unfinished if pkt.part == "one-shot" else None
        what = "an input message could be read only in part" if pkt.commands or half else "an input message could not be read"
        # Without the numbers in it: the same trouble is one kind, however often the player right-clicks an item.
        kind = "input, " + re.sub(r"[0-9]+", "#", pkt.problem)
        self._note_unknown(kind, f"{what}: {pkt.problem}. The {len(pkt.commands)} input commands in front of that were "
                           f"read ({used} new)", payload, nbits,
                           part=pkt.part, part_bit=pkt.part_bit, problem_bit=pkt.problem_bit, read_of_it=pkt.unfinished,
                           not_read=pkt.unread, frames=[c["Frame"]["Value"] for c in pkt.commands],
                           one_shots=pkt.one_shots)

    def _on_one_shots(self, shots: list[dict]) -> None:
        """What the player did once, each reported once: clicks in the game's windows, and actions such as a right click on one.
        They are read, shown and saved (client_clicks.jsonl in the run folder). panels.py answers for the windows,
        item_moves.py for the items in them."""
        import json
        from .world.input_decode import describe_one_shot
        for shot in shots:
            log.info("[CLICK] %s", describe_one_shot(shot))
            for leaving in shot["ClientOnlyExitInputs"] if self.panels is not None else ():
                at = leaving["SourceNodeId"]["Data"]         # the X of a window whose frame the game draws by itself
                from .world import coach_map                 # ALTA_COACH_MAP: a coach stop chosen on the map; False when off
                if coach_map.feed_exit(self, at["EntityId"], leaving.get("Data")):
                    self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
                    continue
                if self.panels.feed_exit(at["EntityId"], at["InstanceId"], at["NodeIndex"]):
                    self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
                from .world import pickup                    # ALTA_PICKUP: a notice of a thing picked up has faded
                if pickup.feed_exit(at["EntityId"], at["InstanceId"], at["NodeIndex"], leaving.get("Data")):
                    self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
                from .world import waymarks                  # ALTA_MAP_MARKS: a click on the map, the waypoint
                waymarks.feed_exit(at["EntityId"], leaving.get("Data"))
            for click in shot["UserWidgetInputs"] if self.panels is not None else ():
                at = click["NodeId"]["Data"]
                from .world import death                             # ALTA_DEATH_SCREEN: the button Respawn
                if death.feed_click(self.health, self.body_entity_id or 3, getattr(self, "life_instance", None), click):
                    self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
                    continue
                if self.panels.feed_click(at["EntityId"], at["InstanceId"], at["NodeIndex"], click["PulseName"],
                                          click["Parameters"]):
                    # Dated like a key press (update_frame). Never far ahead: updates wait until that frame is there.
                    self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            if getattr(self, "item_moves", None) and self.item_moves.feed(shot):         # moved, split, locked, sorted
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            if getattr(self, "trade", None) is not None and self.trade.crafting.feed(shot):      # the button in the crafting window
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            from .world import track_recipe                  # ALTA_TRACK_RECIPE: "track" and "favourite" of a row in the crafting window
            if track_recipe.feed(shot, self.body_entity_id or 3):
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            from .world import job_window
            if job_window.feed(shot, self.body_entity_id or 3):                             # the game's own "abandon this job"
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            from .world import challenge_list            # ALTA_CHALLENGE_LIST=follow: the group tab the game chose; False when off
            if challenge_list.feed(shot, self.body_entity_id or 3):
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            from .world import company                   # ALTA_COMPANY: the tab of a tier that was clicked; False when off
            if company.feed(shot, self.body_entity_id or 3):
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
            from .world import company_window            # ALTA_COMPANY_WINDOW: the same in the window whose holder is the body
            if company_window.feed(shot):
                self.input_changed = min(shot["Frame"]["Value"], self.input_seen + 8)
        folder = getattr(self, "private_dir", None)
        if folder is not None:
            with open(os.path.join(folder, "client_clicks.jsonl"), "a", encoding="utf-8") as f:
                for shot in shots:
                    f.write(json.dumps(shot, separators=(",", ":"), ensure_ascii=False) + "\n")

    def _client_capture(self):
        """The private capture of every client message (ds/client_capture.py), made on
        first use when the run has a private folder; None otherwise."""
        cap = self.__dict__.get("_capture")
        if not self.recording:
            return None
        if cap is None:
            folder = getattr(self, "private_dir", None)
            if folder is None or switches.text("ALTA_CAPTURE_CALLS", "1") == "0":
                return None
            from .client_capture import ClientCapture, FILE_NAME
            cap = self._capture = ClientCapture(folder, per_kind=10 ** 9)   # keep every distinct call, not a sample
            log.info("[M4] every message from the game is saved to %s (private, not for Git)", FILE_NAME)
        return cap

    def _save_begun_play(self, bp) -> None:
        """Keep the full ServerBegunPlay contents in the run's private folder (logs/ is
        git-ignored) so the session text can be studied. Never printed or logged."""
        folder = getattr(self, "private_dir", None)
        if folder is None:
            return
        import json
        record = {"user_name": bp.user_name, "dictionary_hash": bp.dictionary_hash,
                  "observer": bp.observer, "session_text": bp.session_json}
        try:
            session = json.loads(bp.session_json)
            record["session_parsed"] = session
        except ValueError:
            pass
        path = folder / "begun_play.private.json"
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        log.info("[M4] full ServerBegunPlay saved to %s (private, not for Git)", path.name)

    def _confirm_character(self, bp) -> None:
        """Mark the joining character as confirmed in the game's saved join database, so the menu offers
        "Enter World" next time. The game's own in-world sync normally does this once the body's scripts
        run (see ds/join_db.py); they don't run yet, so the server does it at the same point. Only the
        record of the server just joined is touched, and only if its name is the one the client sent."""
        # Only the real launcher (ds.play) sets join_db_file, so tests never touch the game's save.
        save_file = getattr(self, "join_db_file", None)
        if save_file is None or not join_db.AUTO_CONFIRM:
            return
        name = join_db.session_name(bp.session_json)
        if not name:
            log.info("[M4] character not confirmed: the client sent no character name")
            return
        try:
            changed = join_db.confirm(save_file, name=name)
        except (OSError, ValueError) as ex:
            log.warning("[M4] character not confirmed: %s", ex)
            return
        if changed:
            log.info("[M4] character confirmed in the game's save (record %s): the menu will offer "
                     "Enter World next time", changed[0].label)
        else:
            log.info("[M4] character save unchanged (already confirmed, or the saved name differs)")

    def _drive_control(self, sess, addr, reader):
        mtype, msg = control.parse_control_message(reader)
        if mtype == control.NMT_Hello:
            if not control.hello_compatible(msg):
                log.warning("[M2] Hello incompatible from %s (netver/features) -> Upgrade", addr)
                self._send_control(addr, control.build_upgrade())
                sess.state = LoginState.FAILED
                return
            log.info("[M2] Hello from %s: features=%d token=%s", addr, msg.network_features,
                     f"present ({len(msg.encryption_token)} chars)" if msg.encryption_token else "empty")
            if msg.encryption_token:
                # The client asked for encryption. Acknowledge it so the client moves
                # on; this server cannot encrypt, so everything it sends stays plain.
                log.info("[M2] -> EncryptionAck (server stays in plain text)")
                self._send_control(addr, control.build_encryption_ack())
            log.info("[M2] Hello OK from %s -> Challenge", addr)
            self._send_control(addr, control.build_challenge("local"))
            sess.state = LoginState.AWAIT_LOGIN
        elif mtype == control.NMT_Login:
            ok, why = sess.prelogin_ok()
            if not ok:
                self._send_control(addr, control.build_failure(why))
                sess.state = LoginState.FAILED
                return
            # Level and game mode exactly as the official server welcomed this client
            # (the user's own 2026-11-16 log).
            log.info("[M2] Login from %s -> Welcome(AltaCalifornia)", addr)
            log.info("[M2] login options: %s", describe_login(msg))
            sess.login_name = login_name(msg)
            self._send_control(addr, control.build_welcome(
                "/Game/Alta/Levels/World/AltaCalifornia",
                "/Game/Alta/Gameplay/GameMode/AltaGameMode.AltaGameMode_C", ""))
            sess.state = LoginState.AWAIT_JOIN
        elif mtype in (control.NMT_Join, control.NMT_JoinNoPawn):
            sess.state = LoginState.JOINED
            # The player starts in the world here; _start_world_heartbeat builds the body the game gets and
            # hands it to the world as this same player.
            self.body_tracker.new_join()
            self.world.spawn_player(self.body_entity_id or 3)
            v = self.world.vitals
            log.info("[M3] Join from %s -> JOINED: health %.0f of %.0f at %s", addr, v.hp, v.max_hp,
                     ",".join("%.0f" % c for c in self.world.player.position))
            self._send_spawns(addr)
        elif mtype in (control.NMT_Netspeed, control.NMT_EncryptionAck):     # part of a normal join, nothing to answer
            log.info("control msg %d from %s (no action)", mtype, addr)
        else:
            self._note_unknown(f"control message {mtype}", f"control message {mtype}, which the server has no answer to",
                               reader._bytes, reader._numbits, message=repr(msg)[:500])



async def serve(log_level: str | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    loop = asyncio.get_running_loop()
    await loop.create_datagram_endpoint(lambda: DSProtocol(log_level=log_level),
                                        local_addr=(HOST, PORT))
    await asyncio.Future()


def main() -> None:
    ap = argparse.ArgumentParser(description="active local DS (loopback only)")
    ap.add_argument("--log-level", choices=LEVELS, default=None,
                    help="wire log: off/basic/full (default: env ALTA_WIRELOG or basic)")
    args, _ = ap.parse_known_args()
    try:
        asyncio.run(serve(args.log_level))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
