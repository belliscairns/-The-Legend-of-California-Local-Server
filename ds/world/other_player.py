"""Each of two players sees the other: stage 2 of the second player (ALTA_SECOND_PLAYER_SEEN=1, off by default; needs ALTA_SECOND_PLAYER).

  ALTA_SECOND_PLAYER_SEEN=1        the other one's body stands and walks in my world, and what each of them types is read by both
  ALTA_SECOND_PLAYER_SEEN=mirror   for a test with ONE game: everybody sees a copy of themself, 6 m to the east (+x)

Still two worlds: the other one's animals, chests and shots are not in mine. Only the body is.

HOW. Thirty times a second Sight (called by second_player.Front.tick) asks each server where its player is, where they look, what they hold and
wear, and what they do. The other server's message then has one entity more, a Figure, number 9900 to 9919. It lies in the producer alone and
not in world.things: so no bandit's bullet, no F and no save knows it.
- The body is a person as people.py makes them (SEEN: bandits and shopkeepers), but with the player's own parts: head, hair, beard, skin and hair
  colour as chosen when the character was made, the undergarment every player's body has (READ DR_PlayerBody 496), and each worn piece.
  Which part a choice stands for: data/other_player.json (READ in the game's files; made by emulator_out/swarm9/worker15/seen/make_other_player.py).
- A part without a number in the game's dictionary (four heads, one hair) is announced under one of 19500 to 19599.
- The thing in the hand is the script of the bandits' named guns (138), which hangs any mesh with its graph on "attach_gun_socket" (READ).
- The place comes from the game about 2.5 times a second. The figure is shown DELAY behind it, on the straight line between two places, and the legs
  go as far as the clip carries them, so they do not slide. Who is put more than JUMP away is put there at once.
OURS: DELAY, the distances, when a walk is a run, and that a rider is shown on foot (the horse is in their own world)."""
from __future__ import annotations

import json
import logging
import math
import os
import time
from collections import deque
from pathlib import Path

from . import producer as P
from .. import switches

log = logging.getLogger("ds.other")

SWITCH = "ALTA_SECOND_PLAYER_SEEN"
FILE = Path(__file__).resolve().parents[2] / "data" / "other_player.json"
FIRST, LAST = 9900, 9919                                 # numbers of the figure: a new one whenever they look otherwise
ANNOUNCED, ANNOUNCED_LAST = 19500, 19599                 # numbers for parts the game's dictionary does not have
AS = "bandit_pistol"                                     # the person whose recipe the figure is made with
DELAY = 0.6                                              # seconds behind: a little more than the time between two reports
JUMP = 2_000.0                                           # units: farther than that between two reports nobody walks
COMES, GOES = 20_000.0, 25_000.0                         # units: how near they have to be to be shown, and how far to be taken away
FIRST_FRAME = 120                                        # frames of a join before anybody comes: the player's own body goes first
STILL, RUNS, STROLLS = 25.0, 300.0, 90.0                 # units a second
MIRROR = 600.0                                           # units to the east
BODY_ID, HAND_ID = 2, 3                                  # numbers of the script copies: the root is 1
_data: dict = {}
_numbers: dict = {}                                      # path -> announced number; the same for both players


def mode() -> str:
    """"" (off), "1" or "mirror"."""
    word = switches.text(SWITCH).strip().lower()
    return "mirror" if word == "mirror" else "1" if word in ("1", "on", "yes", "true") else ""


def data() -> dict:
    if not _data:
        _data.update(json.loads(FILE.read_text(encoding="utf-8")))
    return _data


def asset(path: str | None) -> int | None:
    """The number of an asset; one that has none is announced to whoever the message goes to (P.ANNOUNCED is that player's)."""
    from . import people
    if not path:
        return None
    number = people.number_of(path)
    if number is None:
        if path not in _numbers:
            if ANNOUNCED + len(_numbers) > ANNOUNCED_LAST:
                return None
            _numbers[path] = ANNOUNCED + len(_numbers)
        number = _numbers[path]
        P.ANNOUNCED[number] = path
    return number


# --- what one player looks like and does, asked while that player is "the player" ---------------------------------------
def looks_of(server) -> tuple:
    """Everything that is drawn on them, in a form that can be compared: (look, worn pieces)."""
    from . import equipment, kept_look, looks, worn_look
    look = kept_look.of(server)
    look = look if look.get("Head") else looks.DEFAULT_LOOK
    worn = equipment.now()
    rows = worn_look.plan(worn) if worn is not None else []
    return tuple(sorted(look.items())), tuple((r["mesh_3p"], tuple(r["tags"])) for r in rows if r["mesh_3p"] is not None)


def hand_of(anim) -> tuple | None:
    """(mesh, graph, how they stand with it, its key) of what they hold; None: nothing, or nothing that can be shown."""
    from . import weapons
    held = getattr(anim, "held", None)
    mesh = held and weapons.shown_mesh(held)
    if not mesh:
        return None
    word = "none" if not held.rounds else "bow" if "Bow" in held.word else "pistol" if 3 in held.slots else "carbine"
    return weapons._full(mesh), weapons._full(held.graph), word


class Moment:
    """What a server knows of its player now."""

    def __init__(self, server, now: float) -> None:
        world, anim = server.world, server.body_anim
        self.place = tuple(world.player.position) if world.player is not None else (0.0, 0.0, 0.0)
        self.report, self.yaw = world.reports, float(getattr(server.commands, "yaw", 0.0) or 0.0)
        self.looks, self.hand = looks_of(server), hand_of(anim)
        self.crouched = getattr(anim, "movement", "") == "Crouch" or server.body_tracker.crouched
        shot = getattr(anim, "_shot_at", float("-inf"))
        self.aims = bool(getattr(anim, "aiming", False)) or anim is not None and anim.clock() - shot < 2.0
        self.fallen = anim is not None and anim.fallen is not None
        self.pose = anim.pose() if anim is not None else None


class Track:
    """Where they were, so that they can be shown DELAY later without a jerk."""

    def __init__(self) -> None:
        self.places: deque = deque(maxlen=60)            # (when, place)
        self.looks: deque = deque(maxlen=90)             # (when, yaw)
        self.report = None

    def feed(self, now: float, m: Moment) -> None:
        self.looks.append((now, m.yaw))
        if m.report == self.report and self.places:
            return
        self.report = m.report
        if self.places and math.dist(self.places[-1][1], m.place) > JUMP:
            self.places.clear()
        self.places.append((now, m.place))

    def at(self, now: float) -> tuple:
        """(place, yaw, (speed along x, along y))"""
        then, rows = now - DELAY, self.places
        yaw = next((y for t, y in reversed(self.looks) if t <= then), self.looks[0][1])
        if len(rows) == 1 or then <= rows[0][0]:
            return rows[0][1], yaw, (0.0, 0.0)
        if then >= rows[-1][0]:
            return rows[-1][1], yaw, (0.0, 0.0)
        n = next(n for n in range(len(rows) - 1, 0, -1) if rows[n - 1][0] <= then)
        (t0, a), (t1, b) = rows[n - 1], rows[n]
        long = max(1e-3, t1 - t0)
        share = (then - t0) / long
        return (tuple(p + (q - p) * share for p, q in zip(a, b)), yaw, ((b[0] - a[0]) / long, (b[1] - a[1]) / long))


class Legs:
    """Which clip, and how far into it."""

    def __init__(self) -> None:
        self.word, self.share = "", 0.0

    def step(self, dt: float, m: Moment, yaw: float, speed: tuple) -> tuple:
        """-> ((clip's number, share), the direction the body is turned)"""
        from . import people
        fast, stance = math.hypot(*speed), m.hand[2] if m.hand else "none"
        moves = data()["moves"][stance]
        if m.fallen and m.pose:
            return m.pose, yaw
        if fast < STILL:
            if stance == "none" and m.pose:              # the server's own pose of them: standing, crouching, a blow
                self.word = ""
                return m.pose, yaw
            clip = moves["creep_idle" if m.crouched else "aim" if m.aims else "idle"]
            return self._on(clip, dt / clip["seconds"]), yaw
        heading = math.degrees(math.atan2(speed[1], speed[0]))
        off = (heading - yaw + 180.0) % 360.0 - 180.0
        way = ("", "_right", "_back", "_left")[round(off / 90.0) % 4]
        if m.crouched:
            word, moves = "creep" + way, moves if "creep" + way in moves else data()["moves"]["pistol"]
        elif fast >= RUNS and (not way or "run" + way in moves):
            word = "run" + way
        elif stance != "none" and (m.aims or fast >= STROLLS or way):
            word = "aim_walk" + way
        else:
            word = "walk" + way
        clip = moves[word]
        long = math.hypot(clip.get("travel", 0.0), clip.get("side", 0.0)) or 100.0
        turned = yaw if way or m.aims else heading       # going ahead the body follows its way: a slant would slide
        return self._on(clip, fast * dt / long), turned

    def _on(self, clip: dict, part: float) -> tuple:
        from . import people
        if clip["clip"] != self.word:
            self.word, self.share = clip["clip"], 0.0
        self.share = (self.share + part) % 1.0
        return people.clip_number(clip["clip"]), min(self.share, 0.999)


# --- the figure in the other one's world --------------------------------------------------------------------------------
def outfit(looks: tuple):
    """The look script's variable 0. -> (value, is it a woman)"""
    from . import looks as L, people
    look, worn = dict(looks[0]), looks[1]
    parts, known = [], data()["parts"]
    for name in ("Head", "Hair", "FacialHair_Mustache", "FacialHair_Beard"):
        number = asset(known.get(look.get(name)))
        if number is not None:
            parts.append((number, ()))
        elif name == "Head":
            parts.append((asset(known[L.DEFAULT_LOOK["Head"]]), ()))
    parts.append((asset(data()["undergarment"]), ()))
    parts += [(mesh, tags) for mesh, tags in worn]
    tags = [people.number_of(look[name]) for name in ("SkinTone", "HairColor", "Gender") if look.get(name)]
    return people.Outfit(tuple(parts), tuple(n for n in tags if n is not None), 0).value(), L.is_female(look)


def scripts(looks: tuple, hand: tuple | None, hand_id: int) -> list:
    """The script copies of a figure, in the form spawns.encode_ds_data takes."""
    from . import people, script_state, sim, spawns
    from .inventory import AssetRef, StructOf
    recipe = spawns.RECIPES[people.find(AS, spawns.RECIPES)]
    graph = people.number_of(people.table()["people"][AS]["graph"]["male"])      # every clip above is made for this one's bones
    value, female = outfit(looks)
    body = spawns.OwnState(people.BODY, instance=BODY_ID)
    look = {people.OUTFIT: value, people.BODY_SCENE: spawns.OwnState(people.BODY), people.GRAPH: AssetRef(graph), people.BODY_SCALE: 1.0}
    if female:
        look[people.FEMALE] = True
    rows = [(1, people.AGENT, people.AGENT_BRANCH, {people.AGENT_BODY: body, people.AGENT_GRAPH: AssetRef(graph), people.AGENT_SCALE: 1.0,
                                                    people.AGENT_HIT_VOLUMES: AssetRef(people.number_of(people.HIT_VOLUMES))}),
            (BODY_ID, people.LOOK, people.LOOK_BRANCH, look)]
    mesh, graph = (asset(hand[0]), asset(hand[1])) if hand else (None, None)
    if mesh is not None and graph is not None:
        gun = people.GUNS["named"]
        rows.append((hand_id, gun.script, gun.branch, {
            gun.handle: spawns.OwnState(gun.mesh), people.NAMED_MESH: AssetRef(mesh),
            people.NAMED_ANIMATION: StructOf(*people.ANIMATION_TYPE, {0: AssetRef(graph)})}))
    made, faces = [], spawns.interface_count(recipe.guid_bytes)
    for number, netid, branch, values in rows:
        shape = script_state.state_for(sim.ADIC_RECORDS[netid], P.DS_SYNC_REMOTE)
        if shape is None:
            raise ValueError(f"the layout of script {netid} is not in data/script_state.json")
        made.append({"id": number, "script": netid, "entry": 0, "interfaces": faces, "state": dict(shape, branch_value=branch, var_values=values)})
    return made


class Figure:
    """The other player, as an entity in one player's messages. Made and changed while THAT player is "the player"."""

    def __init__(self, number: int, m: Moment, at: tuple, frame: int) -> None:
        from . import people, spawns
        self.looks, self.hand, self.hand_id = m.looks, m.hand, HAND_ID
        self.place, self.yaw, self.pose = at[0], at[1], at[2]
        recipe = spawns.RECIPES[people.find(AS, spawns.RECIPES)]
        self.row = spawns.guid_row(recipe) or (None, None)
        self.sent = P.SentOnce()
        self.entity = e = P.Entity(entity_id=number, archetype="other_player", sync_mode=P.SYNC_REMOTE, appear_frame=frame)
        self._write()
        e.position, e.rotation, e.moved_frame = self.place, (0.0, self.yaw, 0.0), frame
        e.bucket_mask = (1 << P.REPLICATION_DESIRE_BUCKET) | (1 << P.MOVEMENT_BUCKET)
        e.bucket_payloads[P.REPLICATION_DESIRE_BUCKET] = lambda now: P.encode_replication_desire_bucket(
            recipe.recipe_asset, frame_offset=max(0, now - frame), guid=recipe.guid_bytes)
        e.bucket_payloads[P.MOVEMENT_BUCKET] = lambda now: P.encode_movement_bucket(
            e.position, rotation=e.rotation, pose=self.pose)
        e.ds_data, e.ds_lost = self._ds_data, lambda alone=False: self.sent.lost(True)     # it is always all of it

    def _write(self) -> None:
        from . import spawns
        self.instances = spawns.with_links(scripts(self.looks, self.hand, self.hand_id), self.entity.entity_id)

    def _ds_data(self, frame: int):
        from . import spawns
        if not self.sent.due(frame):
            return None
        self.sent.note(frame)
        return spawns.encode_ds_data(self.instances, P.DS_SYNC_REMOTE, 0, *self.row)

    def show(self, at: tuple, hand: tuple | None) -> None:
        self.place, self.yaw, self.pose = at
        self.entity.position, self.entity.rotation = self.place, (0.0, self.yaw, 0.0)
        if hand != self.hand:                            # another thing in the hand is another copy: the one before ends
            self.hand, self.hand_id = hand, self.hand_id + 1
            self._write()
            self.sent = P.SentOnce()


class Sight:
    """HOOK: second_player.Front makes one and calls step() with each tick."""

    def __init__(self, front) -> None:
        self.front = front
        self.mirror = mode() == "mirror"
        self.pairs = {0: 0, 1: 1} if self.mirror else {0: 1, 1: 0}       # who looks -> whom they see
        self.tracks: dict = {}
        self.legs: dict = {}
        self.figures: dict = {}                          # who looks -> (their producer, Figure)
        self.next = {0: FIRST, 1: FIRST}
        self.failed: set = set()
        self.last = None
        for n in (0, 1):
            if n in front.servers:
                self._hear(n)

    # -- the body --
    def step(self) -> None:
        now = time.monotonic()
        dt = 0.0 if self.last is None else min(0.2, max(0.0, now - self.last))
        self.last = now
        seen = {}
        for n in (0, 1):
            server = self.front.servers.get(n)
            if server is None or not server.world_ready:
                self.tracks.pop(n, None)
                continue
            with self.front._as(n):
                m = Moment(server, now)
            if m.place == (0.0, 0.0, 0.0):               # the game does not know yet where it is
                self.tracks.pop(n, None)
                continue
            if n not in self.tracks:
                self.tracks[n], self.legs[n] = Track(), Legs()
            self.tracks[n].feed(now, m)
            place, yaw, speed = self.tracks[n].at(now)
            pose, turned = self.legs[n].step(dt, m, yaw, speed)
            seen[n] = m, (place, turned, pose)
        for viewer, whom in self.pairs.items():
            server = self.front.servers.get(viewer)
            if server is None:
                continue
            with self.front._as(viewer):
                try:
                    self._show(viewer, server, seen.get(viewer), seen.get(whom))
                except Exception as ex:  # noqa: BLE001 - without the figure the game goes on
                    self._away(viewer)
                    if viewer not in self.failed:
                        self.failed.add(viewer)
                        log.exception("[OTHER] the other player cannot be shown: %s", type(ex).__name__)

    def _show(self, viewer: int, server, own, other) -> None:
        prod, figure = self.figures.get(viewer, (None, None))
        now = next(iter(server.world_ready.values()))[1] if server.world_ready else None
        if prod is not None and prod is not now:         # a new join: its game never heard of this one
            self.figures.pop(viewer)
            figure = None
        if now is None or viewer in self.failed:
            return
        far = math.dist(own[1][0], other[1][0]) if own and other else math.inf
        if other is None or own is None or far > (GOES if figure else COMES):
            if figure:
                self._away(viewer)
                log.info("[OTHER] the other player is gone from here")
            return
        m, at = other
        if self.mirror:
            at = ((at[0][0] + MIRROR, at[0][1], at[0][2]), *at[1:])      # to the east: it does not turn with the view
        if figure and figure.looks != m.looks:
            self._away(viewer)
            figure = None
        if figure:
            return figure.show(at, m.hand)
        if now.frame_index < FIRST_FRAME:
            return
        number = self.next[viewer]
        if number in now.entities:                       # it has not left yet
            return
        self.next[viewer] = FIRST + (number + 1 - FIRST) % (LAST + 1 - FIRST)
        figure = Figure(number, m, at, now.frame_index + 1)
        P.try_out([Figure(number, m, at, now.frame_index + 1).entity])      # everything is written once here, not first in a message
        now.add_entity(figure.entity)
        self.figures[viewer] = now, figure
        log.info("[OTHER] the other player is shown as entity %d, %.0f m away: %d worn pieces, %s in the hand", number, far / 100.0,
                 len(m.looks[1]), m.hand[0].rsplit(".", 1)[1] if m.hand else "nothing")

    def _away(self, viewer: int) -> None:
        prod, figure = self.figures.pop(viewer, (None, None))
        if figure:
            prod.remove_entity(figure.entity.entity_id)

    # -- the chat --
    def _hear(self, n: int) -> None:
        """What one types comes to the other too; commands and their answers do not."""
        server = self.front.servers[n]
        own = server._chat

        def chat(addr, channel, call) -> None:
            own(addr, channel, call)
            if call.name == "ServerSendChatMessage" and not self.mirror and getattr(getattr(server, "panels", None), "chat", None):
                self._tell(1 - n, call)
        server._chat = chat

    def _tell(self, n: int, call) -> None:
        from .. import hud
        from ..unreal import bunch
        from .chat import LONGEST, read_message
        other = self.front.servers.get(n)
        try:
            _where, text = read_message(call.params, call.param_bits)
        except (EOFError, ValueError):
            return                                       # the server of who typed it has written it down
        if other is None or not text.strip() or text.lstrip()[:1] in ("/", "!"):
            return
        with self.front._as(n):
            for addr in list(other.world_ready):
                channel = next((c for c, kind in other.actor_channels.items() if kind == "pc"), None)
                if channel is not None:
                    payload, bits = hud.build_chat_message(text[:LONGEST], sender_user_id=f"player-{2 - n}", sender_display_name=f"Player {2 - n}")
                    other._send_bunch(addr, payload, bits, ch_index=channel, name="Actor", name_index=bunch.NAME_ACTOR_HARDCODED_INDEX)
                    log.info("[OTHER] a line of %d letters from the other player", len(text))
