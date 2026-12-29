"""The game is sent only the pieces of buildings that are near (ALTA_BUILD_FAR=1, off without it). Needs ALTA_BUILDING=1.

Every thing takes its bits of every message (a wall 730, MEASURED), so 120 walls filled the room and the world stopped there. The limit
READ in the game for a claim is far larger (building.cap). With this switch a wall, floor, roof or stair, and a piece of a house, that is
far away "sleeps": it stands in the server's world, is saved, counts and can be taken down, but the game is not told of it. Near again
it comes as a new thing with a new number: the way animals and people come and go, which was SEEN.

NO NEW FORM. Never asleep: doors, tables, boxes, stations, furniture, tents, posts and the first piece of a house.
OURS: beyond 150 m all sleep. Nearer ones only when the room gets short, the farthest first, and never within 30 m of the player; room
for ROOM_KEPT bits stays free for what lives and lies about. 400 pieces may stand in place of 120.
With ALTA_ROOM_WAITS=1 a wall the game has costs a message nothing, only the server's time, so twice as many bits of things may be awake (limit); a
quarter of the whole room is left at least, or a camp of bandits would find none beside a large ranch.
  ALTA_FAR_THINGS=1    (with ALTA_BUILD_FAR) furniture, boxes and signs sleep in the same way, and so 450 things may stand in place of 40 (READ:
                       what the claim of a ranch holds). Those that never sleep stay at 40: stations, beds, lamps, the claims' own things, houses,
                       doors, sleds, ladders. What is in a box is moved to its new number at once; all else the server knows by the place.
What has no room at a join (local_world.py keeps it in the save) is put up as soon as there is some."""
from __future__ import annotations

import logging
import math
import re
from dataclasses import replace

from .. import switches
from . import building

log = logging.getLogger("ds.build_far")

SWITCH = "ALTA_BUILD_FAR"
FAR, BACK, NEVER = 15_000.0, 12_000.0, 3_000.0           # units: sleeps; comes back; never sleeps nearer than that
ROOM_KEPT, ROOM_MORE = 6_000, 9_000                      # bits: less free than the first: some go to sleep; one wakes only above the second
NEARER = 1_500.0                                         # one wakes in place of another that is so much farther
ROOM_ONE = 1_500                                         # bits: one more piece, and a little
KITS = 400
AT_ONCE, LOOK = 12, 1.0
DOORS = ("kit_piece_door", "kit_piece_door_double")      # by name: that a door is one is noted a little after it stands
THINGS_SWITCH, THINGS = "ALTA_FAR_THINGS", 450           # READ data/building.json: MaxPlacementCost of a ranch
SLEEPS = re.compile(r"^(furniture_|prop_|decoration_|sign_|storage_box|storage_crate|storage_cabinet)")
AWAKE = re.compile(r"bed|cot\b|lamp|light|lantern|sconce|candle|stables")      # state or light that others keep by the thing's number, or ask from afar
_now: "Far | None" = None


def things_on() -> bool:
    return on() and switches.on(THINGS_SWITCH, other=True)


def may_sleep(key: str) -> bool:
    """A piece of furniture, a box or a sign that does nothing by itself."""
    from .trade import data as trade_data
    row = building.data()["placed"].get(key) or trade_data()["placed"].get(key) or {}
    return bool(SLEEPS.match(key)) and not AWAKE.search(key) and not row.get("station") and key not in building.data()["beds"] \
        and key not in building.data()["claims_land"] and key not in building.data()["buildings"]


def most_things(placing) -> int:
    from .placing import MOST_UP
    return THINGS if things_on() and _now is not None else MOST_UP


def refused_at(placing, key: str) -> int:
    """The number for the sentence "so many things stand already"."""
    from .placing import MOST_UP
    return THINGS if things_on() and _now is not None and may_sleep(key) else MOST_UP


def full(placing, key: str | None, count: int) -> bool:
    """HOOK placing.Placing._full, for what is no piece of a wall: `count` things stand."""
    from .placing import MOST_UP
    if not things_on() or _now is None:
        return count >= MOST_UP
    if count >= THINGS or key is None:
        return count >= THINGS
    kit = building.data()["kit"]
    return not may_sleep(key) and sum(k not in kit and not may_sleep(k) for k in placing.up.values()) >= MOST_UP


def on() -> bool:
    return switches.on(SWITCH, other=True)


def kits(most: int) -> int:
    """HOOK placing.Placing._full, put_up: how many pieces of walls and floors may stand."""
    return max(most, KITS) if on() and _now is not None else most


def limit(world) -> int:
    """The bits all things may take before pieces go to sleep for it. Not without room_bits."""
    return min(2 * world.near_room, world.thing_room * 3 // 4) if world.producer.waits else world.thing_room


def room() -> None:
    """HOOK placing.picture, building._stand: before one more piece is made, so that a whole house or an unpacked ranch finds room."""
    if _now is None or not on() or not _now.here():
        return
    world = _now.world
    if world.room_bits is None or limit(world) - world.used_bits() >= ROOM_ONE:
        return
    x, y = world.player.position[:2]
    rows = sorted(((math.dist(world.things[n].place[:2], (x, y)), n) for n in _now.pieces() if n not in _now.asleep), reverse=True)
    for far, number in rows[:4]:
        if far > NEVER:
            _now.sleep(number)


class Far:
    def __init__(self, server, b) -> None:
        self.server, self.b, self.world = server, b, b.world
        self._game = self.world.things
        # number -> its bits while it was awake. The world keeps it: a kept world shows all its things to the next join
        self.asleep: dict[int, int] = getattr(self.world, "_far_asleep", None) or {}
        self.world._far_asleep = self.asleep
        self._said: set = set()
        self._never: set = set()                         # rows of the save that cannot be put up in this join

    def here(self) -> bool:
        return self.world.things is self._game and _now is self

    def pieces(self) -> dict[int, tuple]:
        """{number: (house number or None)} of everything that may sleep."""
        from . import prompts
        data, up, out, things = building.data(), self.b.placing.up, {}, things_on()
        for number, key in up.items():
            if key in data["kit"] and key.startswith("kit_piece_") and key not in DOORS:
                out[number] = None
            elif things and may_sleep(key):
                out[number] = None
            elif (data["buildings"].get(key) or {}).get("plan"):
                out.update(dict.fromkeys(self.b.parts.get(number, ()), number))
        for number in list(out):
            thing = self.world.things.get(number)
            if thing is None or getattr(thing.entity, "is_door", None) or getattr(thing.entity, "home_place", None) \
                    or getattr(thing, "spawn", None) is None or prompts.shown(self.world, number) is not None and not (things and may_sleep(up.get(number, ""))):
                del out[number]
        return out

    def free(self) -> float:
        """Bits that are free for what is not an animal of the wild (those make room by themselves)."""
        return math.inf if self.world.room_bits is None else limit(self.world) - self.world.used_bits(wild=False)

    def sleep(self, number: int) -> None:
        thing = self.world.things[number]
        self.asleep[number], thing.bits = thing.bits, 0
        self.world.producer.remove_entity(number)

    def wake(self, number: int, house: int | None) -> int:
        """-> its new number. ValueError: no room, and it sleeps on."""
        old, b = self.world.things[number], self.b
        new = self.world.add_thing(replace(old.spawn, location=tuple(old.place), entity_id=None))
        new.entity.rotation = old.entity.rotation
        self.asleep.pop(number, None)
        del self.world.things[number]                    # the game has not known it for long: nothing to take away
        if house is not None:
            b.parts[house] = [new.number if n == number else n for n in b.parts[house]]
            return new.number
        return self.renumber(b, number, new)

    @staticmethod
    def renumber(b, number: int, new) -> int:
        """What stood as `number` stands as the thing `new` now: whoever keeps it by its number is told. Also for sign_text.py."""
        up = b.placing.up
        key = up.pop(number)
        up[new.number] = key
        from . import storage
        store = storage.of(b.trade)
        if store is not None and number in store.boxes:  # before anybody asks for the new number: what is in the box goes along
            store.boxes[new.number] = store.boxes.pop(number)
        for table in (b.parts, b.drawn):
            if number in table:
                table[new.number] = table.pop(number)
        done = getattr(b, "_more_done", None) is b._seen
        b._seen = frozenset((new.number, k) if n == number else (n, k) for n, k in b._seen or ())      # nothing new stands
        if done:
            b._more_done = b._seen
        more = getattr(b.menu, "more", None)
        if more is not None:
            more.done = [(new.number, *row[1:]) if row[0] == number else row for row in more.done]
        b.placing.trade._told.add(new.number)
        from . import piano
        piano.renumbered(b.world, number, new.number)    # a song goes on
        return new.number

    def step(self, most: int = AT_ONCE) -> None:
        for number in [n for n in self.asleep if n not in self.world.things]:
            del self.asleep[number]                      # it was taken down
        x, y = self.world.player.position[:2]
        all_ = self.pieces()
        away = {n: math.dist(self.world.things[n].place[:2], (x, y)) for n in all_}
        awake = sorted((n for n in all_ if n not in self.asleep), key=lambda n: -away[n])
        went = 0
        while awake and (away[awake[0]] > FAR or self.free() < ROOM_KEPT and away[awake[0]] > NEVER):
            self.sleep(awake.pop(0))
            went += 1
        for number in sorted((n for n in self.asleep if n in all_ and away[n] <= BACK), key=lambda n: away[n])[:most]:
            bits = self.asleep[number]
            while self.free() - bits < ROOM_MORE and awake and away[awake[0]] > max(NEVER, away[number] + NEARER):
                self.sleep(awake.pop(0))
                went += 1
            if self.free() - bits < (ROOM_MORE if away[number] > NEVER else 0):
                break
            try:
                self.wake(number, all_[number])
            except ValueError as ex:                     # the animals have the room now, and give it back by themselves
                log.info("[FAR] a piece comes a little later: %s", ex)
                break
        if went:
            log.info("[FAR] %d pieces are far away or without room now, %d of %d sleep", went, len(self.asleep), len(all_))
        self._bring()

    def _bring(self) -> None:
        """What stands in the save and found no room when the world was made: walls first came, so also the bed behind them."""
        objects = getattr(getattr(self.server, "keeper", None), "objects", None)
        if objects is None or objects.placing is not self.b.placing:
            return
        x, y = self.world.player.position[:2]
        for row in [r for r in objects.pending["camp"] if id(r) not in self._never][:4 * AT_ONCE]:
            if self.free() < 2_000:
                return
            before = set(self.b.placing.up)
            try:
                objects._place(row)
            except Exception as ex:  # noqa: BLE001 - it stays in the save, as before
                if "no room" in str(ex):
                    return
                self._never.add(id(row))                 # no picture for it now: the next join asks again
                continue
            objects.pending["camp"].remove(row)
            number = next(n for n in self.b.placing.up if n not in before)
            if number in self.pieces() and math.dist(self.world.things[number].place[:2], (x, y)) > NEVER:
                self.sleep(number)                       # it wakes by itself when there is room for it

    def look(self) -> None:
        if not self.here() or self.world.player is None:
            return
        # This look is planned while a join is built, but what it puts up is the player's: with the join's mark a kept world would
        # take these walls away when the game leaves, and the next save would lose them (kept.World.end_join; as camps_kept.py)
        mark, self.world.planning_for = getattr(self.world, "planning_for", None), None
        try:
            self.step()
        except Exception as ex:  # noqa: BLE001 - said once: the player comes first
            if str(ex) not in self._said:
                self._said.add(str(ex))
                log.warning("[FAR] a look failed: %s: %s", type(ex).__name__, ex)
        finally:
            self.world.planning_for = mark
        self.world.at(self.world.clock + LOOK, self.look)


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after build_more. A kept world has just handed ALL its things to this connection."""
    global _now
    _now = None
    b = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
    if b is None:
        return
    me = Far(server, b)
    for number, bits in me.asleep.items():
        if number in me.world.things:
            me.world.things[number].bits = bits
    me.asleep.clear()
    if not on():
        return
    _now = me
    b.tidy()
    me.look()
