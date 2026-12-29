"""A second player on the same port: stage 1 (ALTA_SECOND_PLAYER=1, off by default). Two connections, two characters, two saves.
Each is in a world of their own. ALTA_SECOND_PLAYER_SEEN=1 shows each the other's body (other_player.py); one world is stage 3 and later (the plan: project-status/swarm-findings/
swarm9-2026-12-24/15-second-player.md).

HOW. server.DSProtocol holds one connection, one world and one player, and some fifty module variables in ds/world hold "the one of
the newest join". Neither is changed. There is a second DSProtocol, and in front of both a Front, which is what the port talks to:
  Front   looks at the address of each packet and hands it to the server that has this game
  Seat    holds the second player's values of those module variables (SEAT_STATE). `with seat.active():` puts them in place and
          the first player's back afterwards, also after an error. The first player's lie in the modules all the time else, so
          nothing of their way through the code is another one. Everything runs in one thread and nothing in there waits. The
          thread that writes the save uses its Keeper alone (READ persistence.Keeper._work)
  Known   which game is the owner's and which one the second player's, so that the second never gets the owner's things

WHO IS WHO. By the Name in the join address (server.login_name), which stays the same for a PC, and not by the character's name: that
one is sent only when a character is made, "Enter World" sends an empty one (MEASURED: 5 of 341 joins had it; run 20261224-193013 was
turned away for it). So this is for TWO PCs. Two games on one PC probably send the same Name (not tried): the later one is then sent
away as "in already". And another character on the owner's PC is the owner too, as without the switch.
It is decided once ServerBegunPlay is there. The world with the saved things is built later, at ServerPlayerWorldReady, and not before
the Front knows who it is (_gate). The FIRST game that ever joins with the switch on is
the owner's: join with your own first. Another one is the second player. <folder of the save>/second_player.json keeps two salted
check numbers, no names; delete it to begin anew. A game that sends no Name, and a third PC, are not let in: better out than
in the owner's save. A character on the wrong server is moved: the connection goes over, the worlds stay (_exchange).
Nobody loses their place to a game that has not said who it is: when both places are taken and one of the two games is silent, the
new one waits in a third server without a save and a world (the hall) until its name is known. A game that is silent for more than
5 s then makes room for the same character only, also one that was still loading: as without the switch, the newest one counts.
When the second server cannot be made there is still a Front: the owner plays, everybody else is sent away.

THE FIRST PLAYER GOES ON while the second's world is built (half a second, in one piece): between its parts the first server gets
its turn (_build, BREATHES). What the first's game sends in that time is read afterwards.

The second's save lies in a folder of its own, <folder of the save>/second_player/, because progression.json and the list of the
texts' numbers lie beside a save too. Their lines in the log begin with "[2]"; their recordings are in player2/ in the run's folder.

THE RULE FOR OTHER MODULES: a module variable that code changes belongs into SEAT_STATE (of one player) or into SHARED (the same for
all: a table read from a file, what the log has said). tests/test_second_player.py finds and names the ones that are in neither.

NOT SEEN in the game: that a second copy of it starts on this PC, that two have different names, and that the game takes the goodbye
while it is still loading (it is the one of /logout, which was SEEN in the world only)."""
from __future__ import annotations

import asyncio
import contextlib
import copy
import functools
import hashlib
import importlib
import json
import logging
import os
import sys
import threading
import time
import types
from pathlib import Path

from ..unreal import bunch, control
from . import persistence
from .. import switches

log = logging.getLogger("ds.second")

SWITCH = "ALTA_SECOND_PLAYER"
FOLDER, KNOWN = "second_player", "second_player.json"    # beside the first player's save
LOADING = 45.0                                           # seconds: the longest silence of a living game was 39, while it loaded (server.py, GAME_TIMEOUT)
MESSAGE_GAP = 0.005
HALL = 2                                                 # the number of the third server; 0 and 1 are the players'
NAME_LENGTH = 32                                         # the game's own is a PC's name and 32 random signs or so (39 seen); "Player" is nobody
WRITE_AGAIN = 1.0                                        # seconds until who is who is written again when the file was in use
BREATHES = "from_env", "joined", "join", "settle"        # the functions of ds/world that make one part of a join each


def on() -> bool:
    return switches.on(SWITCH)


# --- what belongs to one player ------------------------------------------------------------------------------------------
def _of(make, names: str) -> dict:
    return {name: make for name in names.split()}


# "module.name" in ds/world -> what a new server has there, made from the module. The lists that hand out announced numbers
# and producer.ANNOUNCED go together: one without the others gives a number the game was never told, and that crashes it.
SEAT_STATE = {
    **_of(lambda m: None, """buffs._now build_solid._sleds bunker._now challenge_list._now challenge_list._shown_group challenge_window._source
        challenges.current chat._messages company._now craft_window._now discovery._now emotes._now equipment._now fishing._last gameplay._last
        glider._now ladders._now horse_window._now hud_status._now hud_track._now hud_track._rows job_window._now jobs._live lawless._now
        learn_window._now learning._now mail_window._now menu_fill._server outpost_marks._now paper_doll._now party_frame._now
        pickup._now progression._last rest._now tent._now shop_pages._jobs shop_window._now survival._listener throwing._joined
        tip_widget._demo tip_widget._now trampling._now tutorial._live weapon_mods._active company_page._door company_page._now
        lawless_marks._now loot_panel._now gear._now medical._now permission._now quick_slots._now ranch._now red_message._now saddle._now waymarks._now
        events._before cabinets._now candle._now carry_moves._now overflow._now
        cave._now ask_window._now stable_panel._now ranch_panel._now salvage_window._now hold_bar._last hold_bar._now use_bar._now company_window._now
        box_panel._now loot_panel._other station_window._now
        animal_ways._now build_far._now chips._now fires._now fishing_more._now flags._now home_more._now horse_rules._now hud_boxes._now
        hurt_marks._now land_alert._now music_more._now ranch_more._now station_work._now station_work._last subzones._now track_recipe._now
        build_tools._now designs._now furnish._now land_access._now piano._now sign_text._now
        fishing_show._now
        burning_men._now miner_light._now
        second_key._now after_fall._now body_forms._now
        burning_body._now craft_boxes._now outpost_ruin._now place_signs._now station_looks._now
        bullet_holes._now cracks._now job_tent._server left_feather._now trading_stand._now vendor_mark._now"""),
    **_of(lambda m: {}, """company._texts discovery._texts gameplay._kept horse_window._parts hud_track._texts job_window._parts
        job_window._texts job_window._cards mail_window._parts mail_window._texts map_places._texts menu_fill._part menus._names outpost_marks._texts
        people._made pickup._numbers producer.ANNOUNCED progression._kept shop_window._parts shop_window._texts sound._numbers
        stable_panel._names stations._kept storage._kept world_events._titles worn_look._numbers red_message._numbers waymarks._job_titles
        coach_map._texts world_plaque._texts use_bar._numbers use_bar._ended
        furnish._numbers sign_text._numbers
        place_signs._names shop_window._pictures scroll_icons._texts"""),       # scroll_icons: goes with producer.ANNOUNCED
    **_of(lambda m: [], "events._listeners hud_track._pins"),
    **_of(lambda m: False, "mail_window._paged pickup._quiet hold_bar._broken use_bar._broken"),
    "animals.own_time": lambda m: m.Pause(),                                         # /freezeai
    "hud_status._numbers": lambda m: {text: number for number, text in m.FIXED.items()},
    "prompts.VARIANT": lambda m: {"recipe": "arrow", "mode": 2, "socket": True, "spot": m.SPOT},     # view_test: /sign
    "station_work._scrolls": lambda m: m.Scrolls(),                                  # the better recipes a character has got
    "shop_window._shown_pictures": lambda m: set(),                                  # goes with producer.ANNOUNCED
    "scroll_icons._asked": lambda m: [None],
    "true_ground._now": lambda m: (None, None),                                      # the ground learned in this player's own land
    "shop_window._book": lambda m: (None, {}),                                       # the list of numbers beside the save
    "worn_look._next": lambda m: [m.FIRST_INSTANCE],
}

# Changed by code too, and right for both: tables read from files or worked out from them, what the log has said once, classes and
# functions that are made late, and the lists other modules put a FUNCTION of theirs in (the same one is taken once; it asks its
# own module's `_now`, which changes hands).
SHARED = frozenset("""body_forms._numbers place_walls._shapes true_walls._file true_walls._index animal_voice._HEARD clothing_look._black map_fog._kept map_fog._middles map_fog._shows map_fog._warned animals._gaits animals._table animals._told bandit_routes._net bandit_moves._moves bandits._table birds._moves body_anim._numbers
    buffs.ORDER buffs.SIGNS buffs._fit building._data building._meshes building._shared challenge_list._fits challenge_list._tables
    challenge_list._warned challenge_window._warned company._fits company._warned craft_window.joined crafting._by_asset
    crafting._by_item discovery._warned encounters._animals fishing._data foliage._loaded footing._falls gathering._data
    harvesting._data hud_status._warned hud_track._assets hud_track._warned input_actions.ACTIONS input_actions.KEYS
    item_catalog._names item_catalog._rows job_window._warned job_window._window_fit jobs._data learn_window._fit learning._first
    loot._data lost_gear.PROVIDERS lost_gear._made mail_window._fit mail_window._link_hook map_places._warned menu_fill._fit
    menu_fill._warned menus._warned outpost_defence._grounds outpost_marks._warned panels.PANEL_ASSET party_frame._fit patrol._moves plant_gone._loaded
    people._numbers people._table people._told pickup._dictionary pickup._sounds player_starts._cache producer.DS_NODES prompts.KINDS
    salvage._data salvage._pages salvage._places script_state._cache second_player._marking second_player._speaks
    settlement_ground._grounds settlement_ground._kinds shop_pages.KEEPERS shop_pages.THINGS shop_window._fit sim.ADIC_RECORDS solid._sizes spawns.RECIPES
    spawns._interfaces stations._layouts survival._foods survival._recipes terrain._land tip_widget._warned town_chests._data
    townsfolk._data trade._data upgrades._data weapon_mods._mods weapons.WEAPONS weather._data weather._warned window_actions.TYPES
    windows.WINDOWS worn_look._said camp_chests._data lawless_marks._item_of loot_window._made gear_page._Pages gear_show._told mod_tiles._told other_player._data other_player._numbers sound.MORE waymarks._warned map_cards._warned
    use_items._warned quick_slots.PLACES quick_slots.EQUIP quick_slots.WORD
    posts_kept._file posts_kept._rows posts_kept._settings
    station_window._pages station_window._mine
    coach_map._warned map_land._warned ranch_panel._fit comfort_number._fit comfort_number._said ghost._said world_plaque._warned plant_gone._loaded
    window_actions._missed
    animal_ways._clips bandit_camps._faction_moves bandit_lights._checked home_more._Pages land_alert._warned loot.apply_extras ranch_more.CARRIED
    settlement_ground._read station_work._warned subzones._warned survival.INGREDIENTS throwing.THROWN
    designs._Page furnish._Pages furnish._props
        carcass_stays._worth
        settlement_floors._files settlement_floors._made recoil._told
        challenge_summary._rows challenge_summary._texts place_ground._file place_ground._made place_ground._net place_ground._said""".split())


def seat_settings() -> tuple:
    """The settings that are read again while the server runs and are not the same for both: where the save is
    (progress_save.py, shop_window.py), and what the chat command /try switches."""
    from .trade_commands import TradeCommands
    return ("ALTA_SAVE", *sorted({row[0] for row in TradeCommands.TRIES.values()}))


def _set(name: str, value: str | None) -> None:
    if os.environ.get(name) != value:
        if value is None:
            del os.environ[name]
        else:
            os.environ[name] = value


_speaks = threading.local()                              # .second: what this thread logs now is not the first player's; .mark: whose
_marking: list = []                                      # the log's way of making a line before this module marked them


def _mark_the_log() -> None:
    if _marking:
        return
    make = logging.getLogRecordFactory()
    _marking.append(make)

    def marked(*args, **kw):
        record = make(*args, **kw)
        if getattr(_speaks, "second", False):
            record.mark = _speaks.mark
            record.msg = f"{record.mark}{record.msg}"
        return record
    logging.setLogRecordFactory(marked)


def _own_lines(server, mark: str) -> None:
    """The decode log of a server (ds/decode_log.py) hears every line of "ds": it gets those of its own player only, and without
    the mark, which would hide from it the input lines it leaves out."""
    def own(record):
        if getattr(record, "mark", "") != mark:
            return False
        if mark:
            record = copy.copy(record)                   # the other handlers get the marked one
            record.msg = record.msg[len(mark):]
        return record
    if getattr(server, "decode", None) is not None:
        server.decode.addFilter(own)


class Seat:
    """One more player's values of SEAT_STATE and of the settings above."""

    def __init__(self, mark: str = "[2] ") -> None:
        self.mark = mark                                 # of their lines in the log
        self.places = []                                 # (the module's variables, name). KeyError: somebody renamed one
        self.values = []
        for key, make in SEAT_STATE.items():
            stem, name = key.split(".")
            module = importlib.import_module(f"{__package__}.{stem}")
            vars(module)[name]
            self.places.append((vars(module), name))
            self.values.append(make(module))
        self.settings = {name: os.environ.get(name) for name in seat_settings()}
        self.on = False

    def _change(self) -> None:
        """What lies in the modules and what lies here change places."""
        for n, (where, name) in enumerate(self.places):
            self.values[n], where[name] = where[name], self.values[n]
        there = {name: os.environ.get(name) for name in self.settings}
        for name, value in self.settings.items():
            _set(name, value)
        self.settings = there
        self.on = not self.on
        _speaks.second, _speaks.mark = self.on, self.mark

    @contextlib.contextmanager
    def active(self):
        """In here this player is "the player". Never with an `await` in it."""
        if self.on:
            yield
            return
        self._change()
        try:
            yield
        finally:
            self._change()

    @contextlib.contextmanager
    def aside(self):
        """Inside active(): the first player is "the player" again for a moment."""
        self._change()
        try:
            yield
        finally:
            self._change()


class SecondKeeper(persistence.Keeper):
    """The same saving; what its thread has to say is marked as the second player's."""

    def _work(self) -> None:
        _speaks.second, _speaks.mark = True, "[2] "      # this thread's own mark, and it ends with it
        super()._work()


# --- who is who ----------------------------------------------------------------------------------------------------------
class Known:
    """The two players' games, as salted check numbers. The names are never written and never logged."""

    def __init__(self, path: Path | None) -> None:
        self.path, self.broken, self.in_use = path, "", False
        self.unwritten, self.tried = False, 0.0          # in use when it was to be written: again() goes on with it
        self.data = {"salt": os.urandom(16).hex(), "first": None, "second": None}
        if path is not None:
            self._read(persistence.TRIES_AT_START)       # up to 10 s, as persistence.load waits for the save

    def _read(self, tries: int) -> None:
        try:
            read = json.loads(persistence._again(functools.partial(self.path.read_text, encoding="ascii"), tries=tries))
            first, second = read["first"], read["second"]
            if not (isinstance(read["salt"], str) and read["salt"] and isinstance(first, str) and first
                    and (second is None or isinstance(second, str))):
                raise ValueError("it does not hold what it should")
            self.data = {"salt": read["salt"], "first": first, "second": second}
            self.broken, self.in_use = "", False
        except FileNotFoundError:                        # a new list. But one that was there a moment ago is not a new one
            pass
        except (OSError, ValueError, KeyError, TypeError) as ex:
            self.broken, self.in_use = type(ex).__name__, isinstance(ex, OSError)     # who is the owner is not known: nobody is let in

    def who(self, name) -> tuple[int | None, str]:
        """(0, ""): the owner's game. (1, ""): the second player's. (None, why not)."""
        if self.in_use:
            self._read(1)                                # it may be free by now
        if self.in_use:
            return None, (f"{self.path} cannot be opened ({self.broken}), so nobody knows whose game this is. Another program "
                          "may be using it: close that one and join again. Do not delete the file, it is not damaged as far as known")
        if self.broken:
            return None, (f"{self.path} is damaged ({self.broken}), so nobody knows whose game this is. Delete that file, "
                          "start again and join from your own PC first")
        if not isinstance(name, str) or len(name.strip()) < NAME_LENGTH:
            return None, "the game sent no Name of its own at the login, so nobody knows whose save it would get"
        check = hashlib.sha256(f"{self.data['salt']}/{name.strip()}".encode("utf-8", "surrogatepass")).hexdigest()[:32]
        for n, word in enumerate(("first", "second")):
            if self.data[word] is None:
                self.data[word] = check
                self._write()
                log.info("[SECOND] this PC is remembered as %s", "the owner's" if n == 0 else "the second player's")
            if self.data[word] == check:
                return n, ""
        return None, (f"it is a third PC. {KNOWN}, beside the save, remembers the two that may come in")

    def _write(self, tries: int = 1) -> None:
        if self.path is None:
            return
        self.tried = time.monotonic()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part = os.fspath(self.path) + ".part"
            persistence._again(functools.partial(Path(part).write_text, json.dumps(self.data), encoding="ascii"), tries=tries)
            persistence._again(persistence._take_place, part, os.fspath(self.path), tries=tries)
        except OSError as ex:
            if not self.unwritten:
                log.warning("[SECOND] who is who could not be written (%s): it is tried again every second", type(ex).__name__)
            self.unwritten = True
            return
        if self.unwritten:
            log.warning("[SECOND] who is who is written now")
        self.unwritten = False

    def again(self, at_the_end: bool = False) -> None:
        """What could not be written, once more. Without it the next run would take whoever comes first for the owner."""
        if self.unwritten and (at_the_end or not 0.0 <= time.monotonic() - self.tried < WRITE_AGAIN):
            self._write(persistence.TRIES if at_the_end else 1)


# --- in front of the two servers -----------------------------------------------------------------------------------------
class Front(asyncio.DatagramProtocol):
    """What the port talks to. `make_second()` makes the second server, of the same class as the first."""

    # What a connection is, of all that DSProtocol.new_connection sets. The rest there is the player's and the world's.
    CONNECTION = ("hs_done", "heard_at", "sessions", "cookie", "codec", "delivery", "_marker_known", "_partials", "actor_channels",
                  "ctrl_out_reliable", "init_out_reliable", "chan_out_reliable", "calls_seen", "begun_play", "input_tracker",
                  "input_seen", "input_changed", "join_fade")

    def __init__(self, first, make_second) -> None:
        self.first, self.second, self.hall = first, None, None
        self.servers, self.seats = {0: first}, {}
        first.front = self                               # more_commands.py: /players
        keeper = first.keeper
        folder = Path(keeper.path).resolve().parent if keeper else None
        self.known = Known(folder / KNOWN if folder else None)
        self.tags: list[tuple] = []                      # (what a game said at ServerBegunPlay, whose it is, why not)
        self.waits: set = set()                          # addresses whose world is ready and that are not let in yet
        self.turned: set = set()                         # no room for them: logged once each
        self.closed, self.ends_at, self.told = False, None, None
        self.breathed = 0.0                              # when the first had its last turn while the second's world was built
        _mark_the_log()
        _own_lines(first, "")
        self._gate(0)
        try:
            self._make_second(make_second, folder)
        except Exception as ex:  # noqa: BLE001 - the first player comes first, and nobody else gets their save
            log.exception("[SECOND] there is no second player in this run (%s: %s): only the owner is let in",
                          type(ex).__name__, ex)
        from . import other_player                       # ALTA_SECOND_PLAYER_SEEN: each sees the other's body
        self.sight = other_player.Sight(self) if other_player.mode() and self.second is not None else None

    def _make_second(self, make_second, folder: Path | None) -> None:
        first, seat, second = self.first, Seat(), None
        path = folder / FOLDER / "saved_game.json" if folder else None
        seat.settings["ALTA_SAVE"] = str(path) if path else "0"
        try:
            with seat.active():
                second = make_second()
                self._like_the_first(second)
                if path:
                    path.parent.mkdir(parents=True, exist_ok=True)       # shop_window.py puts its list there before the first save
                    second.keeper = SecondKeeper(second, path)
        except Exception:
            if hasattr(second, "close"):
                second.close()                           # its recordings
            raise
        _own_lines(second, seat.mark)
        self.second, self.seat = second, seat
        self.servers[1], self.seats[1] = second, seat
        second.front = self
        self._gate(1)

    def _like_the_first(self, server) -> None:
        first = self.first
        server.handshake.secret = first.handshake.secret             # either answers a cookie of the other
        server.spawns = list(first.spawns)
        if hasattr(first, "stopwatch"):                  # one thread, so one stopwatch: work for one player makes the other wait
            server.stopwatch = first.stopwatch
        # The ground as the first knows it now, and from here on their own: what one of them stands on (a roof, a floor they
        # built) is not in the other's world. The file is the first's, so what is learned here ends with the run.
        ground = server.body_tracker.heights
        ground.cells, ground.save = dict(first.body_tracker.heights.cells), lambda *_, **__: None

    def _open_hall(self):
        """The third server: a game waits there until it has said who it is. Made when it is needed first (4 ms). None: it cannot be."""
        if self.hall is None:
            try:
                from ..server import DSProtocol
                seat = Seat("[3] ")
                seat.settings["ALTA_SAVE"] = "0"
                with seat.active():
                    hall = DSProtocol(log_level="off")       # nothing of it is recorded, until the game has a place
                    self._like_the_first(hall)
                    hall.transport = self.first.transport
                    hall.join_db_file = getattr(self.first, "join_db_file", None)
                self.hall = self.servers[HALL] = hall
                self.seats[HALL] = seat
                self._gate(HALL)
            except Exception as ex:  # noqa: BLE001
                self.first.note_error("a place to wait for a third game", ex)
        return self.hall

    def _as(self, n: int):
        return self.seats[n].active() if n else contextlib.nullcontext()

    # -- the port --
    def connection_made(self, transport) -> None:
        for n, server in self.servers.items():
            with self._as(n):
                server.connection_made(transport)

    def error_received(self, exc) -> None:
        self.first.error_received(exc)

    def datagram_received(self, data: bytes, addr) -> None:
        if len(data) == 8 and self.first.answered_the_list(data, addr, sum(s.players_here() for s in self.servers.values())):
            return                                       # the server list counts both games
        n = next((n for n, server in self.servers.items() if addr in server.hs_done), None)
        if n is None:
            n = 0                                        # not a first packet: the first server says once that it is ignored
            if self.first.handshake.parse(data) is not None and (n := self._place()) is None:
                if addr not in self.turned:
                    self.turned.add(addr)
                    log.info("[SECOND] a third game wants to come in (%s): there is no place for it, it gets no answer", addr)
                return
        if n == 0:
            self.first.datagram_received(data, addr)
        else:
            self._job(n, "a packet from the game", lambda: self.servers[n].datagram_received(data, addr))
        self._settle(n)

    def _job(self, n: int, where: str, job) -> None:
        """A job of the second server or of the hall. An error in it is written down and is not the first player's trouble."""
        with self._as(n):
            try:
                job()
            except Exception as ex:  # noqa: BLE001
                self.servers[n].note_error(where, ex)

    def _quiet(self, n: int) -> float:
        return time.monotonic() - self.servers[n].heard_at

    def _silent(self, n: int) -> bool:
        """The game there says nothing any more: it crashed or was killed. One that loads may be silent for long."""
        return self._quiet(n) > (persistence.SILENT if self.servers[n].world_ready else LOADING)

    def _place(self) -> int | None:
        """The server for a game that is not known yet: a free one, the first before the second. Is there none, but one of the
        games there fell silent, if only for a while because it loads: the hall, where nobody loses their place before it is
        known who comes (_settle: only the same character takes the place of a game that may still be loading)."""
        places = [n for n in (0, 1) if n in self.servers]
        for n in places:
            if not self.servers[n].hs_done:
                return n
        silent = next((n for n in places if self._silent(n)), None)
        if len(places) == 2 and all(self._quiet(n) <= persistence.SILENT for n in places):
            return None
        if self._open_hall() is None:
            return silent
        return HALL if not self.hall.hs_done or self._silent(HALL) else None

    # -- who may come in, and where --
    def _gate(self, n: int) -> None:
        """No world, and with it nothing of a save, before it is known whose character it is."""
        server = self.servers[n]
        build = server._start_world_heartbeat

        def gate(addr) -> None:
            if addr in server.world_ready or self._who(server)[0] == n:
                self._build(build, addr) if n else build(addr)
            else:
                self.waits.add(addr)                     # _settle goes on with it, right after this packet
        server._start_world_heartbeat = gate

    def _build(self, build, addr) -> None:
        """The second's join. It takes up to 0.8 s in one piece, and the first's game wants a message at least every 30 frames
        (server.py): so the first gets its turn before and after each part of it (BREATHES), when one is due."""
        first = self.first
        if not first.world_ready:
            return build(addr)
        wrapped, real = [], first.update_frame
        _, prod = next(iter(first.world_ready.values()))
        still = abs(prod.frame_index - first.input_seen) > 30        # its game was paused before

        def dated(frame: int) -> int | None:
            """The keys pressed since this began are not read yet. An update dated after them would undo them: it waits."""
            return None if first.input_seen and not still and abs(frame - first.input_seen) > 30 else real(frame)

        def with_breath(part):
            @functools.wraps(part)
            def do(*args, **kw):
                self._breathe()
                try:
                    return part(*args, **kw)
                finally:
                    self._breathe()
            return do
        self.breathed = time.monotonic()
        try:
            for name, module in list(sys.modules.items()):
                if name.startswith(__package__ + ".") and module is not None:
                    for each in BREATHES:
                        part = vars(module).get(each)
                        if isinstance(part, types.FunctionType) and part.__module__ == name:
                            wrapped.append((module, each, part))
                            setattr(module, each, with_breath(part))
            first.update_frame = dated
            build(addr)
        finally:
            first.__dict__.pop("update_frame", None)
            for module, each, part in wrapped:
                setattr(module, each, part)

    def _breathe(self) -> None:
        first, now = self.first, time.monotonic()
        if not self.seat.on or now - self.breathed < 1.0 / max(5.0, first.WORLD_MESSAGES_HZ):
            return
        with self.seat.aside():
            try:
                getattr(first, "world_tick", first.send_world_heartbeats)()
            except Exception as ex:  # noqa: BLE001 - as guarded() in ds/play.py
                first.note_error("sending the world", ex)
        self.breathed = time.monotonic()

    def _who(self, server) -> tuple[int | None, str]:
        said = server.begun_play
        if said is None:
            return None, ""
        for tag, n, why in self.tags:
            if tag is said:
                return n, why
        n, why = self.known.who(next((s.login_name for s in server.sessions.values()), ""))
        self.tags = [*self.tags[-3:], (said, n, why)]
        return n, why

    def _settle(self, n: int) -> None:
        """After each packet, and with the keep-alives: a game that has said who it is stays, goes to its own server, waits for a
        moment, or gets the goodbye."""
        server = self.servers[n]
        addr = next(iter(server.hs_done), None)
        if addr is None or addr in server.world_ready:
            return
        want, why = self._who(server)
        if server.begun_play is None:
            if addr in self.waits:
                self._goodbye(n, addr, "its world is ready and it never said who it is")
            return
        if want is None:
            return self._goodbye(n, addr, why)
        if want not in self.servers:
            return self._goodbye(n, addr, "there is no second player in this run, see the error at the start")
        if want != n:
            there = self.servers[want]
            old = next(iter(there.hs_done), None)
            if old is not None and (old in there.world_ready or self._who(there)[0] == want):
                # The same character: nobody plays it twice, so a silent game is a dead one, also when it was still loading.
                quiet = self._quiet(want)
                if quiet <= persistence.QUIET:           # a living game sends something five times a second
                    return self._goodbye(n, addr, "this player is in already (or it is a second game on the same PC, which cannot be told apart)")
                if quiet <= persistence.SILENT:
                    return                               # keepalive_second asks again
                with self._as(want):
                    log.info("[SECOND] the game before it of this player fell silent: this one takes its place")
                    there.game_left(old)
            elif old is not None and self._silent(want):
                with self._as(want):
                    log.info("[SECOND] a game that never said who it is fell silent: it loses its place")
                    there.game_left(old)
            self._exchange(n, want)
            log.info("[SECOND] %s", "the owner is on the first server now" if want == 0 else "the second player is on the second server now")
        if addr in self.waits:
            self.waits.discard(addr)
            with self._as(want):
                self.servers[want]._start_world_heartbeat(addr)

    def _exchange(self, a: int, b: int) -> None:
        """The connections of two servers change places; one of them may be none. Only before a world was built for either:
        what the servers hold else (the world, the save, the windows) begins anew, as with a game that connects."""
        held = {n: {name: getattr(self.servers[n], name) for name in self.CONNECTION} for n in (a, b)}
        for n in (a, b):
            server = self.servers[n]
            server.codec, server.sessions = type(server.codec)(), {}     # new_connection sets the one it finds back
            with self._as(n):
                server.new_connection()
        for n, other in ((a, b), (b, a)):
            server, come, had = self.servers[n], held[other], held[n]
            if come["hs_done"]:
                for name, value in come.items():
                    setattr(server, name, value)
                if server.join_fade is not None:
                    server.join_fade.server = server
                with self._as(n):
                    if any(s.state == control.LoginState.JOINED for s in server.sessions.values()):      # as _drive_control does at Join
                        server.body_tracker.new_join()
                        server.world.spawn_player(server.body_entity_id or 3)
            server.joins += bool(come["hs_done"]) - bool(had["hs_done"])
            server.wirelog.framing = server.codec.framing

    def _goodbye(self, n: int, addr, why: str, what: str = "a game is not let in") -> None:
        """As DSProtocol.logout, without asking for a save first: for a game that has no world yet, or when nothing can be saved."""
        self.waits.discard(addr)
        server = self.servers[n]
        with self._as(n):
            log.warning("[SECOND] %s: %s", what, why)
            server.ctrl_out_reliable = (server.ctrl_out_reliable + 1) & 0x3FF
            server._sendto(server.codec.wrap_control(*bunch.encode_bunch(
                b"", 0, ch_index=bunch.CONTROL_CHANNEL_INDEX, ch_sequence=server.ctrl_out_reliable, name="Control",
                name_index=bunch.NAME_CONTROL_HARDCODED_INDEX, b_close=True)), addr, connected=True)
            server.game_left(addr)

    # -- the regular jobs of the second; the first has its own in ds/play.py --
    def tick(self) -> None:
        """The game step and a world message. Nothing at all while nobody is or was there."""
        second = self.second
        if self.sight is not None:
            try:
                self.sight.step()
            except Exception as ex:  # noqa: BLE001 - as guarded() in ds/play.py
                self.first.note_error("showing the players to each other", ex)
        if second is not None and (second.hs_done or (second.keep_world and second.world_started)):
            self._job(1, "sending the world", getattr(second, "world_tick", second.send_world_heartbeats))

    async def messages(self) -> None:
        """tick() 30 times a second until this task is cancelled; see world_messages in ds/play.py."""
        if self.second is None:
            return
        loop = asyncio.get_running_loop()
        due = loop.time()
        while True:
            self.tick()
            turn = 1.0 / max(5.0, self.second.WORLD_MESSAGES_HZ)
            due = max(due + turn, loop.time() + min(MESSAGE_GAP, turn))
            await asyncio.sleep(due - loop.time())

    def keepalive_second(self) -> None:
        """5 times a second: the keep-alives of the second server and of the hall, and what has to be asked again."""
        self.known.again()
        for n in (1, HALL):
            server = self.servers.get(n)
            if server is not None and server.hs_done:
                self._job(n, "keeping the connection alive", getattr(server, "keepalive_tick", server.send_keepalives))
        for n in list(self.servers):
            self._settle(n)
        second = self.second
        if getattr(second, "ends_as", ""):               # /stop or /initialize in the second player's chat: the server is not theirs
            now = time.monotonic()
            if self.ends_at is None:
                self.ends_at = now + 1.0                 # the answer still reaches the chat box
                with self.seat.active():
                    log.info("[SECOND] the second player asked for the end: only their own game goes back to its menu")
            elif now >= self.ends_at:
                second.ends_as, self.ends_at = "", None
                self.logout_second()

    def logout_second(self) -> None:
        for addr in list(self.second.world_ready) if self.second is not None else ():
            self._job(1, "putting the game back at its menu", lambda: self.second.logout(addr))
            if addr in self.second.world_ready:          # no save in this run, or it was not confirmed: they asked to go all the same
                keeper = self.second.keeper              # one that still works goes on trying to write what it notes now
                self._goodbye(1, addr, "nothing is saved in this run" if keeper is None or keeper.stopped else
                              "the save is not confirmed yet, it is tried on", "the second player's game goes back to its menu")

    # -- the end --
    def save(self) -> None:
        """Saves the second player and says so once; ds/play.py does the same for the first."""
        self.known.again(at_the_end=True)
        if self.second is not None and self.second.keeper:
            with self.seat.active():
                words = self.second.keeper.last_words()
            if words:
                print(f"Second player: {words}", flush=True)

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self.save()
        if hasattr(self.second, "close"):
            with self.seat.active():
                self.second.close()                      # its recordings (RecordingDS)

    def when_the_window_closes(self, loop) -> None:
        """Windows gives 5 s for everything after the X, and the first player's Keeper may take 4 of them. Windows asks the newest
        handler first: this one only starts the second's save and waits less than one second for the disk."""
        if os.name != "nt" or self.second is None or not self.second.keeper:
            return
        import ctypes
        from ctypes import wintypes
        noted = threading.Event()

        def save() -> None:
            try:
                with self.seat.active():
                    self.second.keeper.left()
            finally:
                noted.set()

        def told(kind: int) -> bool:
            if kind in (2, 5, 6):                        # as Keeper.when_the_window_closes
                try:
                    end = time.monotonic() + 0.9
                    loop.call_soon_threadsafe(save)
                    if noted.wait(0.9) and (writes := self.second.keeper.thread):
                        writes.join(max(0.0, end - time.monotonic()))
                except RuntimeError:                     # the server has ended already, and saved
                    pass
            return False
        self.told = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)(told)      # kept: Windows calls it later
        ctypes.windll.kernel32.SetConsoleCtrlHandler(self.told, True)


def front(first, run_dir, capture_stem):
    """HOOK: ds/play.py, once the first server has its Keeper and its world, before the port is open. -> what the port talks to:
    `first` itself, the same object, without the switch. With it always a Front, also when the second server cannot be made:
    `first` alone asks nobody who they are, and the second player would play with the owner's save."""
    if not on():
        return first

    def make_second():
        folder = Path(run_dir) / "player2"
        folder.mkdir(parents=True, exist_ok=True)
        return type(first)(folder, Path(f"{capture_stem}-player2"))
    made = Front(first, make_second)
    try:
        made.when_the_window_closes(asyncio.get_running_loop())
    except RuntimeError:                                 # a test without a loop
        pass
    except Exception as ex:  # noqa: BLE001 - the regular saves are there
        log.warning("[SECOND] closing the window will not save the second player: %s: %s", type(ex).__name__, ex)
    from .. import console
    line = r"^(?:\[[23]\] )?\[SECOND\] (.*)", "Two players: {0}"
    if line not in console.SERVER_LINES:
        console.SERVER_LINES.insert(0, line)
    log.info("[SECOND] %s. %s", "two players can join" if made.second is not None else "only the owner can join", "The next PC that joins counts as the owner's: join from your own first"
             if made.known.data["first"] is None else "The owner's PC is known")
    return made
