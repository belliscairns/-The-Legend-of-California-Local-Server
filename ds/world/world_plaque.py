"""The game's own plaques on the right of the HUD: a world event's (name, timer, bar) and a stronghold's (name, how many are left)
(25 December 2026). OFF without ALTA_WORLD_PLAQUE; NOTHING here was in a game. The warnings, banners and red lines of the events
stay as they are beside it: they go only when a run has shown the plaque.

  ALTA_WORLD_PLAQUE=...    words with commas; each is a step of its own, in this order, each in a run of its own:
      bare        the thing of `caches` or `outpost` with its part for the HUD switched off: shows NOTHING, tells only whether the
                  game takes the script. Goes together with the word it is for: bare,caches
      caches      Contraband Caches (lawless_events.py, ALTA_EVENTS=caches): "Syndicate Caches", "Loot the Caches", and the time. One widget, the smallest
      outpost     outpost defence: "Outpost Defense", "Defend the Outpost", the time, the bar of the attackers and how many they are,
                  and the game's own sign "Defend" 10 m over the outpost's middle
      bunker      a charge of the Doomsday Bunker while it is held. A STAND-IN: the same plaque as `outpost`, so its WORDS ARE WRONG
                  there. The bunker's own script (DR_Dungeons_Objective_Dynamite, part RootScript_HoldoutHUD) has no number in the
                  game's dictionary and no recorded layout, so it cannot be sent
      count       no new form: who comes into a stronghold whose chest is locked reads "Defeat 15 more Outlanders" (treasure.py's line)
      poi0        a stronghold as a thing with its two scripts, nothing switched on, nothing filled. Shows nothing
      stronghold  that, filled: the game makes its stronghold plaque itself. Needs ALTA_HUD_TRACK=area (script 713 on the body)
      music       with outpost or bunker: the game's own music of a defence is let through as well
  ALTA_WORLD_PLAQUE=1         caches and outpost
  ALTA_WORLD_PLAQUE_TEST=8    for a short run: so many seconds after the join one plaque stands where the player is, without any
                              event: 30 s of "it comes", then 60 s of "it runs" with the bar filling. caches if that word is on, else outpost
Nothing of it goes out before the player is within 120 m of an event, a charge or a stronghold, so a fault cannot show at a join.

HOW THE GAME DOES IT (READ, emulator_out/swarm4/game-side/reader/out). A world event is a thing in the world at the event's place;
its component draws the plaque for whoever is within 100 m, in a part that ONLY THE GAME RUNS:
  DR_Component_WorldEvent_PVPChests.txt    script 7130: [16] if Succeeded || Failed (bit 15); under its WhileFalse [17] "Client Only", part
      RootScript_Proxy0: [0] within 10000 units of what one looks from, [1] WBP_WorldEventPlaque under the HUD's Objectives, [2] its child
      "Timer" with Chaser: Ready ? TimeRemaining : StartTimer. Title and description are fixed words in the part itself.
  DR_Component_WorldEvent_OutpostDefense.txt  script 5610: the same with [10] (bit 10) and [11]; and the child "Progress" with
      CaptureProgress and ContestingAICount; [53] if Failed (bit 67), under its WhileFalse the part for the music.
  DR_CombatPoi.txt, DR_Player_LocationManager.txt   the stronghold's: the body's script 713 runs, in the game alone, [15] find a thing
      with IPoi near, [18] inside its Radius, [20] if it is a combat place, [21] run its procedure WhilePlayerInside; that part draws
      WBP_StrongholdPlaque (Title: IPoi.DisplayName; IsUnlocked: ChestKills >= ChestKillsRequired) and in it the row "Defeat {group}"
      with ChestKills of ChestKillsRequired. The plaque goes 2 s after LootedBy holds the player. The parts have no number in the
      dictionary (MEASURED): a server never sends them, the game runs them out of the place's scripts 400 and 681.
SO the server sends the thing and the variables, never a widget and never one of these parts.
SEEN and used: a thing made of a bare script's recipe, Remote, with a place (the marks on the map: map_places.py, script 1656, whose maker is
  repeated here); its script data once more when something in it changed (the map's cover); a "Client Only" part of a Remote thing that runs without
  its bit (the fireflies of the Hideout Stash, script 2405 [12]); a part only the game runs that draws under the HUD's Objectives ("Head
  Back to Safety"); a Chaser on a Remote thing (buffs.py); the first bit of an "Implement in" and the bit of an "Implement Out" on a Remote thing
  (149, the size and danger of a map mark); 713 on the body with its client part (the area's names).
MEASURED (data/script_state.json): members, kinds and bits of 7130, 5610, 400 and 681 as Remote: NEED below, checked before anything is made.
INFERRED, a run has to show it: that 7130 and 5610 stand alone on a thing, without DR_WorldEvent (3227) beside them; that a condition sent
  as 0 runs its WhileFalse; for the stronghold also that 713 finds a thing by the bounds that 681 gives it and that a procedure of
  400 runs with only bit 64 set. If 713 does not find it, nothing is drawn.
OURS: things come at 120 m and go at 150 m; the bar is told anew at most once a second.

NUMBERS. Things 12480 to 12489 (each is used again as late as can be). Announced 27200 to 27299: names of strongholds, first come."""
from __future__ import annotations

import logging
import math
from collections import deque
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.world_plaque")

SWITCH, TEST = "ALTA_WORLD_PLAQUE", "ALTA_WORLD_PLAQUE_TEST"
WORDS = ("bare", "caches", "outpost", "bunker", "count", "poi0", "stronghold", "music")
IDS = tuple(range(12480, 12490))
TEXT_NUMBERS = range(27200, 27300)
SHOW, HIDE = 12_000.0, 15_000.0                          # OURS; READ: the plaque itself is drawn within 10000
AFTER = 5.0                                              # OURS: seconds of a join before the first
EACH = 1.0                                               # OURS: seconds between two tellings of the bar
GOES = 4.0                                               # a looted stronghold's plaque goes by itself after 2 s (READ), then the thing
ROOM = 1_500                                             # room asked for, bits (MEASURED in the test: the script data takes 460 to 901 of them)
TEXT_SECONDS = 5.0

CACHES, DEFENCE, COMBAT_POI, POI = 7130, 5610, 400, 681
_CONTENT = "/Game/Alta/Gameplay/GameMode/Worldevents/Content/"
RECIPES = {CACHES: _CONTENT + "PvPChests/DR_Component_WorldEvent_PVPChests.DR_Component_WorldEvent_PVPChests",
           DEFENCE: _CONTENT + "OutpostDefense/DR_Component_WorldEvent_OutpostDefense.DR_Component_WorldEvent_OutpostDefense",
           COMBAT_POI: "/Game/Alta/Gameplay/WorldObjects/POI/DR_CombatPoi.DR_CombatPoi"}
_REF, _NUMBER, _YES, _TEXT, _LIST = "14d394fa0", "14d447968", "14d447728", "14d447aa8", "14d3f93d0"
# script -> (members, bits, {member: (bytes, kind)}) as Remote
NEED = {CACHES: (4, 18, {0: (16, _REF), 1: (16, _REF), 3: (1, _YES)}),
        DEFENCE: (13, 69, {1: (16, _REF), 3: (16, _REF), 4: (16, _REF), 5: (4, _NUMBER), 11: (1, _YES)}),
        COMBAT_POI: (28, 82, {4: (16, _LIST), 16: (8, _REF), 19: (4, _NUMBER), 20: (4, _NUMBER), 26: (4, _NUMBER)}),
        POI: (8, 17, {2: (16, _TEXT), 5: (4, _NUMBER)})}
C_START, C_LEFT, C_READY = 0, 1, 3                       # 7130: StartTimer, TimeRemaining, Ready
D_BAR, D_START, D_LEFT, D_COUNT, D_READY = 1, 3, 4, 5, 11           # 5610: CaptureProgress, StartTimer, TimeRemaining, ContestingAICount, Ready
P_LOOTED, P_GROUP, P_KILLS, P_NEEDS, P_RADIUS = 4, 16, 19, 20, 26   # 400: LootedByCurrent, OwningAgentType, ChestKills, ChestKillsRequired, Radius
N_NAME, N_RADIUS = 2, 5                                  # 681: DisplayName, Radius
C_OVER, D_OVER, D_FAILED = 1 << 15, 1 << 10, 1 << 67     # the conditions over the HUD's part (both) and over the music
POI_BITS = 1 << 0 | 1 << 3 | 1 << 64                     # 400: takes and gives ITF_ICombatPoi (first bit only), the procedure
NAME_BITS = 1 << 0 | 1 << 7                              # 681: takes (first bit only) and gives ITF_IPoi
GROUPS = {1: 2443, 2: 1878, 3: 3472, 4: 5375}            # MEASURED: STUI_TAgentType_Outlander, _Desperado, _Syndicate, _LegionSangre

_texts: dict[str, int] = {}                              # a stronghold's name -> its number, for as long as the server runs
_warned: set = set()


def chosen() -> frozenset:
    names = {n.strip().lower() for n in switches.text(SWITCH).split(",") if n.strip()} - {"0", "off", "no", "false"}
    if names & {"1", "on", "yes", "true"}:
        names = names - {"1", "on", "yes", "true"} | {"caches", "outpost"}
    for name in sorted(names - set(WORDS) - _warned):
        _warned.add(name)
        log.warning("%s: nothing is called %r; there are: %s", SWITCH, name, ", ".join(WORDS))
    return frozenset(names & set(WORDS))


def _shape(script: int) -> dict | None:
    from . import outpost_marks, producer
    return outpost_marks._shape(script, producer.DS_SYNC_REMOTE)


def misfit(script: int) -> str:
    """"" when the recorded layout is the one this file was written for, else what is different: then nothing is made."""
    shape, (members, bits, kinds) = _shape(script), NEED[script]
    if not shape:
        return f"the layout of script {script} is not recorded"
    if (shape.get("var_members"), shape.get("branch_bits")) != (members, bits):
        return f"script {script} has another layout"
    if any(tuple(shape["var_kinds"][m]) != kind for m, kind in kinds.items()):
        return f"a variable of script {script} is of another kind"
    return ""


class Want:
    """What should stand in the world now. `rows(frame)` gives [(script, bits, {member: value})] as they are at that moment."""

    def __init__(self, key: str, at: tuple, script: int, rows, phase, version=(), name: str = "") -> None:
        self.key, self.at, self.script, self.rows = key, tuple(at), script, rows
        self.phase, self.version, self.name = phase, version, name


def _bar(frame: int, taken: float, rate: float):
    """CaptureProgress: `rate` a second, above 0 while they take it, below 0 while it is won back."""
    from .chaser import Chaser
    taken = min(max(float(taken), 0.0), 1.0)
    if rate > 0 and taken < 1.0:
        return Chaser.towards(frame, taken, rate, 1.0)
    if rate < 0 and taken > 0.0:
        return Chaser.towards(frame, taken, -rate, 0.0)
    return Chaser.still(frame, taken)


def _down(frame: int, seconds: float):
    """READ: Chaser(seconds, 1, 0)."""
    from .chaser import Chaser
    return Chaser.towards(frame, max(0.0, float(seconds)), 1.0, 0.0)


class Plaques:
    """A manager of life.Life, one for each world."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._free = deque(IDS)
        self.joined(server)

    def joined(self, server) -> None:
        self.server, self.words = server, chosen()       # what was shown went with the connection
        self.shown: SimpleNamespace | None = None
        self._first = self._clock = None
        self._until: dict[int, float] = {}               # announced number -> until when it is needed
        self._looted: dict[str, float] = {}              # stronghold -> since when its chest was looted while its plaque stood
        self._inside = None                              # `count`: the stronghold the player is in
        self.fault = ""
        need = {"caches": (CACHES,), "outpost": (DEFENCE,), "bunker": (DEFENCE,), "poi0": (COMBAT_POI, POI), "stronghold": (COMBAT_POI, POI)}
        for word in sorted(self.words & set(need)):
            why = next(filter(None, map(misfit, need[word])), "")
            if why:
                log.warning("[PLAQUE] no %s in this join: %s", word, why)
                self.words -= {word}
        from . import producer                           # what the join before had no time to take back
        for number in TEXT_NUMBERS:
            producer.ANNOUNCED.pop(number, None)

    # -- what there is to show --
    def _cache_bits(self) -> int:
        return C_OVER if "bare" in self.words else 0

    def _defence_bits(self) -> int:
        return (D_OVER if "bare" in self.words else 0) | (0 if "music" in self.words and "bare" not in self.words else D_FAILED)

    def _event(self, word: str):
        from . import world_events
        hub = world_events.of(self.world)
        return next((e for e in hub.events if e.word == word and e.phase in ("soon", "on")), None) if hub is not None else None

    def _of_caches(self) -> Want | None:
        event = self._event("caches")
        return self._caches(event.place.key, event.place.at, event.phase, lambda: event.left) if event is not None else None

    def _caches(self, key: str, at: tuple, phase: str, left) -> Want:
        bits = self._cache_bits()

        def rows(frame):
            values = {C_START: _down(frame, left())} if phase == "soon" else {C_LEFT: _down(frame, left()), C_READY: True}
            return [(CACHES, bits, {} if bits else values)]
        return Want(f"caches:{key}", at, CACHES, rows, phase)

    def _of_outpost(self) -> Want | None:
        event = self._event("defence")
        if event is None:
            return None
        return self._defence(f"outpost:{event.place.key}", event.middle, event.phase, lambda: event.left, lambda: event.taken, event.trend)

    def _defence(self, key: str, at: tuple, phase: str, left, taken, trend: tuple) -> Want:
        bits, (rate, count) = self._defence_bits(), trend

        def rows(frame):
            values = {D_START: _down(frame, left())}
            if phase == "on":
                values = {D_BAR: _bar(frame, taken(), rate), D_LEFT: _down(frame, left()), D_COUNT: float(count), D_READY: True}
            return [(DEFENCE, bits, {} if bits & D_OVER else values)]
        moving = (rate > 0 and taken() < 1.0) or (rate < 0 and taken() > 0.0)
        return Want(key, at, DEFENCE, rows, phase, (round(rate, 4) if moving else 0.0, count) if phase == "on" else ())

    def _of_bunker(self) -> Want | None:
        bunker = getattr(self.world, "bunker", None)
        charge = bunker.burning() if bunker is not None and bunker.stage == 2 else None
        if charge is None:
            return None
        return self._defence(f"bunker:{charge.at}", charge.at, "on", lambda: max(0.0, bunker.hold() - (charge.since or 0.0)),
                             lambda: charge.taken, charge.trend)

    def _of_test(self) -> Want | None:
        try:
            wait = switches.number(TEST, 0)
        except ValueError:
            return None
        since = lambda: self._clock - self._first - max(wait, AFTER)  # noqa: E731
        gone = since()
        if wait <= 0 or gone < 0 or gone > 90.0:
            return None
        if not hasattr(self, "_test_at") or self._test_join is not self._first:
            self._test_at, self._test_join = tuple(self.world.player.position), self._first
        phase, end = ("soon", 30.0) if gone < 30.0 else ("on", 90.0)
        if "caches" in self.words:
            return self._caches("test", self._test_at, phase, lambda: end - since())
        return self._defence("outpost:test", self._test_at, phase, lambda: end - since(), lambda: max(0.0, since() - 30.0) / 60.0, (1 / 60.0, 3))

    # -- a stronghold --
    def _stronghold(self, x: float, y: float):
        """(place, kills, needed, it was looted) of the stronghold the player is at, with the reach of its plaque; None without one."""
        from . import town_chests
        chests = getattr(self.world, "town_chests", None)
        if chests is None:
            return None
        near = [(math.dist(p.at[:2], (x, y)), p) for p in chests.places if "main" in (town_chests.layouts().get(p.kind) or {})]
        near = [(far, p) for far, p in near if far <= 1.5 * town_chests.RADIUS[chests.size[p.kind]]]
        if not near:
            return None
        far, place = min(near, key=lambda row: row[0])
        need = chests.needs(place)
        if need <= 0:
            return None
        spots = chests.spots.get(place.key)
        if spots is None:
            row = (chests.saved.get(place.key) or {}).get("main") or {}
            looted = bool(row.get("gone") or row.get("holds"))
        else:
            spot = next((s for s in spots if s.sort == "main"), None)
            looted = spot is None or spot.gone or spot.opened()
        return SimpleNamespace(place=place, far=far, radius=town_chests.RADIUS[chests.size[place.kind]], need=need,
                               kills=min(chests.kills.get(place.key, 0), need), looted=looted)

    def _of_stronghold(self, x: float, y: float) -> Want | None:
        from . import outlanders
        one = self._stronghold(x, y)
        if one is None:
            return None
        key, tier, bare = f"stronghold:{one.place.key}", min(max(outlanders.tier(one.place) or 1, 1), 4), "stronghold" not in self.words
        if one.looted:                                   # READ: no plaque where one has looted; it fades when that happens
            if self.shown is None or self.shown.want.key != key or self._clock - self._looted.setdefault(key, self._clock) > GOES:
                return None
        name = self._name(one.place.name)

        def rows(frame):
            from .inventory import AssetRef, EntityRef, ListOf
            from .producer import Text
            if bare:
                return [(COMBAT_POI, 0, {}), (POI, 0, {})]
            poi = {P_GROUP: AssetRef(GROUPS[tier]), P_KILLS: float(one.kills), P_NEEDS: float(one.need), P_RADIUS: one.radius}
            if one.looted:
                poi[P_LOOTED] = ListOf(EntityRef(self._body()))
            return [(COMBAT_POI, POI_BITS, poi), (POI, NAME_BITS, {N_RADIUS: one.radius, **({N_NAME: Text(_texts[name])} if name else {})})]
        return Want(key, one.place.at, COMBAT_POI, rows, one.looted, () if bare else (one.kills, one.need), "" if bare else name)

    @staticmethod
    def _name(name: str) -> str:
        """The name as it can be announced; "" when all numbers are used: the plaque then has no title."""
        from .hud_status import plain
        text = plain(name)
        if text and text not in _texts:
            if len(_texts) >= len(TEXT_NUMBERS):
                return ""
            _texts[text] = TEXT_NUMBERS[len(_texts)]
        return text

    def _count(self, x: float, y: float) -> None:
        """`count`: coming into a stronghold whose chest is still locked."""
        from . import outlanders, treasure
        one = self._stronghold(x, y)
        here = one.place.key if one is not None and one.far <= one.radius else None
        if here is None:
            if one is None or one.place.key != self._inside or one.far > 1.2 * one.radius:
                self._inside = None
            return
        if here != self._inside:
            self._inside = here
            if not one.looted and one.kills < one.need:
                tier = outlanders.tier(one.place)
                treasure._say(treasure.defeat(one.need - one.kills, tier), treasure.text_number(one.need - one.kills, tier), calm=True)

    # -- the thing --
    def _body(self) -> int:
        return getattr(self.server, "body_entity_id", None) or 3

    def _announce(self, name: str) -> None:
        from . import producer
        if name:
            number = _texts[name]
            if producer.ANNOUNCED.setdefault(number, name) != name:
                raise ValueError(f"the announced number {number} belongs to something else")
            self._until[number] = self._clock + TEXT_SECONDS

    def _forget(self) -> None:
        """Every announced text is in every message: out with those the game has by now (it keeps them)."""
        from . import producer
        for number in [n for n, until in self._until.items() if self._clock > until]:
            del self._until[number]
            producer.ANNOUNCED.pop(number, None)

    def _thing(self, number: int, one: SimpleNamespace):
        """The maker of map_places.py (SEEN), for a script of this file. `one.want` is what it says now."""
        from . import producer, spawns
        appear, asset = max(1, self.world.producer.frame_index + 1), producer.ds_asset_id(RECIPES[one.want.script])
        e = producer.Entity(entity_id=number, archetype=RECIPES[one.want.script].rsplit(".", 1)[-1], sync_mode=producer.DS_SYNC_REMOTE,
                            appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        spawns.put(e, one.want.at, 0.0, appear)
        from .map_places import FRAMES_HOLD
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
            e.position, frame_offset=max(0, frame - e.moved_frame - FRAMES_HOLD), rotation=e.rotation)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and not one.due:
                return None
            self._announce(one.want.name)                # an unknown number crashes the game: never without its announcement
            sent.note(frame)
            one.due = False
            return spawns.encode_ds_data([{"id": n, "script": script, "state": dict(_shape(script), branch_value=bits, var_values=values)}
                                          for n, (script, bits, values) in enumerate(one.want.rows(max(1, frame)), 1)], producer.DS_SYNC_REMOTE)

        def lost(alone=False):
            sent.first = sent.last = None                # each telling is the whole of it, with the times of that moment
            if self.shown is one:
                self._announce(one.want.name)
        e.ds_data, e.ds_lost, e.quiet = ds_data, lost, True
        return e

    def _make(self, want: Want) -> None:
        from . import producer
        prod, room = self.world.producer, getattr(self.world, "room_bits", None)
        number = next((n for n in self._free if n not in prod.entities), None)
        if number is None or (room is not None and self.world.used_bits(wild=False) + ROOM > room):
            return                                       # with a later look; the banners tell it as always
        one = SimpleNamespace(want=want, number=number, due=False, told=self._clock)
        producer.try_out([self._thing(number, one)])     # what is wrong with it shows here and not in a message
        one.due = False
        prod.add_entity(self._thing(number, one))
        self._free.remove(number)
        self._free.append(number)
        self.shown = one
        log.info("[PLAQUE] entity %d: %s (%s)", number, want.key, want.phase)

    def hide(self) -> None:
        if self.shown is not None:
            self.world.producer.remove_entity(self.shown.number)
            log.info("[PLAQUE] entity %d goes: %s", self.shown.number, self.shown.want.key)
            self.shown = None

    # -- four times a second --
    def _wanted(self, x: float, y: float) -> Want | None:
        """One at a time: an event, a charge, then the stronghold one stands in."""
        makers = [self._of_test] if self.words & {"caches", "outpost"} else []
        makers += [make for word, make in (("caches", self._of_caches), ("outpost", self._of_outpost), ("bunker", self._of_bunker))
                   if word in self.words]
        for make in makers:
            want = make()
            if want is not None:
                reach = HIDE if self.shown is not None and self.shown.want.key == want.key else SHOW
                if math.dist(want.at[:2], (x, y)) <= reach:
                    return want
        return self._of_stronghold(x, y) if self.words & {"poi0", "stronghold"} else None

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.words or self.fault:
            return
        self._clock = clock
        if self._first is None:
            self._first = clock
        self._forget()
        if clock - self._first < AFTER:
            return
        try:
            if "count" in self.words:
                self._count(x, y)
            want, one = self._wanted(x, y), self.shown
            if one is not None and (want is None or want.key != one.want.key):
                self.hide()
                one = None
            if want is None:
                return
            if one is None:
                self._make(want)
            elif want.phase != one.want.phase or (want.version != one.want.version and clock - one.told >= EACH):
                before, one.want = one.want, want
                try:
                    self._thing(one.number, SimpleNamespace(want=want, due=False)).ds_data(self.world.producer.frame_index + 1)
                except Exception:
                    one.want = before
                    raise
                one.due, one.told = True, clock
        except Exception as ex:  # noqa: BLE001 - the event goes on without its plaque
            self.fault = f"{type(ex).__name__}: {ex}"
            log.warning("[PLAQUE] none in this join: %s", self.fault)
            self.hide()


def joined(server) -> Plaques | None:
    """HOOK: ds/server.py, _join_windows, after the bunker and the world's events. None, and nothing touched, without the switch."""
    world = server.world
    made, life = getattr(world, "plaques", None), getattr(world, "life", None)
    if not chosen():
        if made is not None and life is not None and made in life.managers:
            life.managers.remove(made)
            world.plaques = None
        return None
    if life is None:
        log.warning("[PLAQUE] nothing lives in this world (ALTA_OUTPOSTS=1): no plaques")
        return None
    if made is not None and made in life.managers:       # a kept world: another join
        made.joined(server)
    else:
        made = world.plaques = Plaques(server)
        life.managers.append(made)
        world._numbers.update(IDS)                       # no thing of the world takes one of these numbers
    log.info("[PLAQUE] on: %s", ", ".join(sorted(made.words)) or "nothing fits")
    return made
