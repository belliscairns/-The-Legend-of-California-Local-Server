"""One small mine under the ground, made by the game itself: a trial, only on the command /cave (25 December 2026, swarm 14).

  ALTA_CAVE=1    /cave form, /cave rooms and /cave off work. Without it the command says it is off, and nothing is ever sent.

WHO MAKES THE ROOMS. INFERRED (strong): the game, from the numbers alone. READ: the state "Create Hub and Spoke Mineable
Region" has a seed, a size, tags and a table of minerals as inputs and no ground; the game's own test text for it has only
these; the game has a check "MINE DETERMINISM MISMATCH" that compares its OWN rooms with the server's. MEASURED: what only
this state uses is sent in the Remote form (26 of 26 variables), as with every state that the game draws; what only
the digging state uses is not (3 of 19). NOT SEEN: no cave was ever in a game of ours.

WHAT IS SENT (READ: emulator_out/swarm4/game-side/reader/out/DR_Component_VignetteMine_Dungeon.txt, script 1785; the layout
MEASURED in data/script_state.json). One thing without a body: the map mark of an outpost (1656, 137, 159: the form of
outpost_marks.py) with 1785 as its fourth script, Remote. The real carrier, DR_VignetteMineEntrance, is not used: its
finished recipe is not in the game's fixed list. That 1785 works on this carrier is INFERRED (155 is added to it like that).
  0  MineLocation   the entrance, on the natural ground. The form of tracer.ParentTransform; as a bare variable NOT SEEN yet
  3  MineRoomTags   1561 Vignette, 2060 VignetteEntrance_Slope: READ, DCR_MiningVignette_Base: one walks in, there is no lift
  4  PickerResults  one STU_DataPicker_Result (289, 4 members), Asset = 4898 AMDT_Vignette_T1, which the picker has for tier 1
  7  Dimensions     3, 3, 3 rooms: READ, the same DCR
  10 MaxCeilingZ    the lowest natural ground around the entrance. READ: the real server works it out and sends the number
Seed 1, 1000 attempts and "simple shaft entrance" are fixed in the game's own script: they are not sent.
  form    the values and no branch bit: the game reads the script and does nothing with it.
  rooms   bits 0, 2 and 3: Defer, "has a tier", "has a result"; the mine state hangs on the last. Its own two bits, 4 and 5, are NOT sent:
          MEASURED over all printed scripts, such bits are the outcomes of a state and not "it runs" ("Validate ..." 2 bits: valid,
          invalid; "Find Entity" 2: found, nothing; "Wait" 1; WhileActive has none). So they most likely say "unable to create" and
          "all room entities created", and which is which is UNKNOWN. Bit 1 (makes a tier component) is
          left out, as that component is not sent. Nor are the rooms' own things: ore, lamps and critters are things of the
          server (CreatedEntities) and there are none.

WHAT THE SERVER DOES NOT KNOW: where the floor and the walls down there are. The player is where the game says. Animals, men,
shots and falls go by the natural ground above. sim.Simulation._falls_through puts a player who was moved by the server less than
60 seconds ago back up. A place under the ground beside a cave is not kept as a height of the ground (below, HOOK body_report.py).

One cave at a time; it is not saved, and a new join has none."""
from __future__ import annotations

import logging
import math

from .. import switches

log = logging.getLogger("ds.cave")

SWITCH = "ALTA_CAVE"
STEPS = {"form": 0, "rooms": 1 << 0 | 1 << 2 | 1 << 3}

MINE, MINE_BITS, MINE_TYPE = 1785, 26, 59                # Remote
PLACE, LIST_ASSET, RECORDS, NUMBER = "14d394fa0", "14d3e92e0", "14d401fb8", "14d447968"
MINE_KINDS = [(40, PLACE), (16, LIST_ASSET), (16, "14d3f93d0"), (16, LIST_ASSET), (16, RECORDS), (16, RECORDS), (16, LIST_ASSET),
              (12, PLACE), (12, PLACE), (8, PLACE), (4, NUMBER)]
LOCATION, ROOM_TAGS, PICKED, DIMENSIONS, CEILING = 0, 3, 4, 7, 10
RESULT, RESULT_MEMBERS, RESULT_ASSET = 289, 4, 0         # STU_DataPicker_Result
MINING = "/Game/Alta/Gameplay/Systems/Mining/"
ASSETS = {1561: "MineRoomTags/STU_EMineRoomTag_Vignette", 2060: "MineRoomTags/STU_EMineRoomTag_VignetteEntrance_Slope",
          4898: "MineralPlacements/Vignettes/AMDT_Vignette_T1"}      # numbers in the game's fixed list, checked by misfit()
TAGS, MINERALS = (1561, 2060), 4898
SIZE = (3.0, 3.0, 3.0)

NUMBERS = tuple(range(12560, 12600))                     # entities; each used once in a join
ROOM = 400                                               # bits in every message: 359 (MEASURED: the test)
FIRST = 2600                                             # and in the one that brings the scripts: 2159 (MEASURED: the test)
AHEAD = 2000.0                                           # OURS: so far in front of the player
AROUND = 1500.0                                          # OURS: the ceiling is the lowest ground so far around the entrance
NEAR, DEEP = 20_000.0, 150.0                             # OURS: a place this near a cave and so far under the ground is in it

_now: "Cave | None" = None


def enabled() -> bool:
    return switches.on(SWITCH)


def misfit() -> str:
    """"" when the game's recorded layout and its fixed list are what this file was written for; else what is different."""
    from . import outpost_marks, producer, sim
    shape = outpost_marks._shape(MINE, producer.DS_SYNC_REMOTE)
    if not shape:
        return f"the layout of script {MINE} is not recorded (data/script_state.json)"
    if (shape["branch_bits"], shape["var_type"], shape["var_members"]) != (MINE_BITS, MINE_TYPE, len(MINE_KINDS)) or [
            tuple(k) for k in shape.get("var_kinds") or ()] != MINE_KINDS:
        return f"script {MINE} has another layout"
    for number, path in ASSETS.items():
        if sim.name_to_netid(f"{MINING}{path}.{path.rsplit('/', 1)[-1]}") != number:
            return f"{path} is not number {number} of the game's list"
    return outpost_marks.kinds_fit("marks")


def ceiling(land, x: float, y: float) -> float:
    """The lowest natural ground at the entrance and in eight directions around it."""
    around = [(x + AROUND * math.cos(a), y + AROUND * math.sin(a)) for a in (n * math.pi / 4 for n in range(8))]
    return min(z for z in (land.at(*p) for p in [(x, y), *around]) if z is not None)


class Cave:
    """The one that stands, in the world of one join."""

    def __init__(self, world, body: int, step: str, at: tuple, top: float) -> None:
        self.world, self.body, self.step, self.at, self.top = world, body, step, at, top
        self.producer, self.number = world.producer, None

    def stands(self) -> bool:
        entity = self.producer.entities.get(self.number) if self.world.producer is self.producer else None
        return entity is not None and not entity.leaving

    def scripts(self) -> list:
        from . import outpost_marks as M, producer
        from .animals import Vector
        from .inventory import AssetRef, EntityRef, ListOf, StructOf
        from .tracer import ParentTransform
        remote = producer.DS_SYNC_REMOTE
        mine = {LOCATION: ParentTransform(self.at), ROOM_TAGS: ListOf(*map(AssetRef, TAGS)),
                PICKED: ListOf(StructOf(RESULT, RESULT_MEMBERS, {RESULT_ASSET: AssetRef(MINERALS)})),
                DIMENSIONS: Vector(SIZE), CEILING: float(self.top)}
        rows = ((M.MARK, 0, {M.MARK_ICON: AssetRef(M.ICON_OF_GENERAL)}), (M.ANNOTATION, 0, {M.LAYER: AssetRef(M.LAYER_DEFAULT)}),
                (M.SEEN_BY, 0, {0: ListOf(EntityRef(self.body))}), (MINE, STEPS[self.step], mine))
        return [{"id": n, "script": script, "state": dict(M._shape(script, remote), branch_value=bits, var_values=values)}
                for n, (script, bits, values) in enumerate(rows, 1)]

    def entity(self, number: int, appear: int):
        """As outpost_marks.Marks.mark_entity: a thing with a place and no body."""
        from . import outpost_marks, producer, spawns
        asset, instances = producer.ds_asset_id(outpost_marks.MARK_RECIPE), self.scripts()
        e = producer.Entity(entity_id=number, archetype="cave", sync_mode=producer.DS_SYNC_REMOTE, appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=None)
        spawns.put(e, self.at, 0.0, appear)
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
            e.position, frame_offset=max(0, frame - e.moved_frame - outpost_marks.FRAMES_HOLD), rotation=e.rotation)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame):
                return None
            sent.note(frame)
            return spawns.encode_ds_data(instances, producer.DS_SYNC_REMOTE)
        e.ds_data, e.ds_lost = ds_data, sent.lost
        return e

    def add(self) -> None:
        """Into the world; ValueError with a sentence for the player when it cannot be."""
        from . import producer
        world, room = self.world, getattr(self.world, "room_bits", None)
        used = self.producer.__dict__.setdefault("cave_numbers", set())      # every join has a producer of its own
        number = next((n for n in NUMBERS if n not in used and n not in self.producer.entities), None)
        if number is None:
            raise ValueError("all numbers for a cave were used in this join; join again")
        if room is not None and world.used_bits() + FIRST > room:
            raise ValueError("there is no room in the messages for a cave here; go where less is around")
        appear = max(1, self.producer.frame_index + 1)
        producer.try_out([self.entity(number, appear)])  # what is wrong with it shows here, not in a message
        self.producer.add_entity(self.entity(number, appear))
        used.add(number)
        world._numbers.update(NUMBERS)                   # no thing of the world takes one of them
        self.number = number
        if room is not None:
            world.room_bits -= ROOM

    def remove(self) -> None:
        if self.stands() and self.producer.remove_entity(self.number) and getattr(self.world, "room_bits", None) is not None:
            self.world.room_bits += ROOM


def standing(world=None) -> Cave | None:
    """The cave that is in the world now."""
    return _now if _now is not None and _now.stands() and (world is None or _now.world is world) else None


def below(place) -> bool:
    """HOOK body_report.BodyTracker: this place is under the ground beside a cave, so it is no height of the ground."""
    cave = standing()
    if cave is None or math.dist(place[:2], cave.at[:2]) > NEAR:
        return False
    from . import terrain
    land = terrain.land()
    ground = land.at(*place[:2]) if land is not None else None
    return ground is not None and place[2] < ground - DEEP


def command(server, rest: str, yaw: float) -> str:
    """HOOK gameplay_commands.GameplayCommands.cmd_cave. ValueError: a sentence for the player."""
    global _now
    if not enabled():
        raise ValueError(f"caves are off ({SWITCH}=1)")
    from . import terrain
    world, word = server.world, rest.strip().lower()
    cave = standing(world)
    if word == "off":
        if cave is None:
            return "There is no cave."
        cave.remove()
        _now = None
        log.info("[CAVE] - %d", cave.number)
        return "The cave is taken away."
    if not word:
        return "There is no cave." if cave is None else "The cave (%s) has its entrance at %.0f %.0f, height %.0f." % (cave.step, *cave.at)
    if word not in STEPS:
        raise ValueError("say /cave form, /cave rooms or /cave off")
    if cave is not None:
        raise ValueError("there is a cave already; /cave off takes it away")
    why = misfit()
    if why:
        raise ValueError(why)
    land = terrain.land()
    x, y = world.player.position[:2]
    x, y = x + AHEAD * math.cos(math.radians(yaw)), y + AHEAD * math.sin(math.radians(yaw))
    if land is None or not land.usable(x, y):
        raise ValueError("there is no dry, even ground in front of you; look another way")
    cave = Cave(world, int(getattr(server, "body_entity_id", None) or 3), word, (x, y, land.at(x, y)), ceiling(land, x, y))
    cave.add()
    _now = cave
    log.info("[CAVE] + %d (%s) at %.0f, %.0f, %.0f, ceiling %.0f", cave.number, word, *cave.at, cave.top)
    return "A trial cave (%s) is sent: its entrance should be %.0f metres in front of you." % (word, AHEAD / 100)
