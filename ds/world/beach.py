"""The first thing a new player does: pick up wood and stone from the shore (ALTA_BEACH=1, off without it).

  ALTA_BEACH=1             debris piles, driftwood and loose rocks lie along the shore round the start; F picks one up
  ALTA_BEACH=8             the same with at most 8 of them in the game at once (12 without a number)
  ALTA_BEACH_SEED=7        other places and other dice
  ALTA_STICKS=1            with ALTA_BEACH: sticks and rocks lie on the ground everywhere, also inland, wherever the player walks
                           (ALTA_STICKS=driftwood: with the driftwood's model, in case the stick's own is not drawn)

  ALTA_GROUND_FINDS=1      (26 December 2026, the owner's notes 4, 7 and 12) they lie ON the ground and along its slope, and none comes or
                           goes before the player's eyes: only farther than UNSEEN, or behind him. Fewer to the square, but farther
                           out; use ALTA_BEACH=24 with it. Sends no new form. How the ground is known: true_ground.py

What is the game's own (READ, emulator_out/swarm4/game-side/reader/out/all_DCR.txt, DCR_ResourceNode_*; data/loot_tables.json):
  - the kinds, their models and what they give: a debris pile cloth and often wood or stone, driftwood 1 to 2 Wood, a
    rock 1 to 2 Stone; F for 0.3 seconds (here the press is enough);
  - debris piles and driftwood are the kind "beach debris" the tutorial's first step counts ("Loot Debris 0/3");
  - on the first beach they are back after 1 to 10 seconds, but never while a player is within 50 m.
What is OURS: where they lie and how many. The game's own places come from its terrain spawner, which nobody has read.

They are real things of the world, drawn as a campfire that was put up is (script 36 with a mesh, loot.placed; that way is
SEEN, these meshes are NOT SEEN yet). The stick (READ DCR_ResourceNode_Branch: 1 to 2 Wood; back after 240 to 360 seconds) has a
model without a number in the game's dictionary: it is announced as 13020 (05-entity-sync/ANNOUNCING_NUMBERS.md). A message has room for some 20 to 30 things in all, so there are many places along the
shore and only the nearest are in the game; they change as the player walks. This module does not need ALTA_GATHER and
nothing here guesses at the drawn trees and rocks. Nothing is saved: with a new start of the server all of them lie there."""
from __future__ import annotations

import logging
import math
import os
import random

from . import events, gathering, loot, prompts, spawns
from .. import switches

log = logging.getLogger("ds.beach")

KINDS = {  # key of data/gathering.json "picks" -> (number of its mesh, what the player reads, is it the tutorial's debris)
    "DebrisPile": (5664, "Debris", True), "DebrisPile_B": (5903, "Debris", True), "DebrisPile_C": (6116, "Debris", True),
    "DebrisWood": (7125, "Driftwood", True), "Rock": (4970, "Rock", False), "Branch": (13020, "Stick", False)}
STICK = ("/Game/Alta/Environments/Biomes/_Custom_Trunks/sculpted_trunks_01/_Gatherable_Pieces/"
         "sculpted_trunk_log_sml_01.sculpted_trunk_log_sml_01")           # READ: in the game's list of files
SQUARE, NEAR, KEEP = 1800.0, 5500.0, 9000.0              # OURS: one find to a square of 18 m; laid so near, forgotten so far
SHARE, INLAND_STEEP = 0.85, 24.0                         # OURS: of the squares that have one; the steepest ground it lies on
ORDER = ("DebrisWood", "Rock", "DebrisPile", "Rock", "DebrisWood", "Rock", "DebrisPile_B", "DebrisWood", "Rock", "DebrisPile_C")
RINGS = ((250.0, 1000.0, 8), (1000.0, 2500.0, 14), (2500.0, 6000.0, 28), (6000.0, 14000.0, 50))   # from, to, how many
LOW, HIGH, STEEP = -20.0, 80.0, 12.0                     # the strip of sand: height in units, slope in degrees
APART, FREE = 220.0, 450.0                               # from each other; from what else stands there (F is theirs)
REACH, IN_VIEW, CLOSE = 250.0, 75.0, 80.0                # as loot.py; one this close needs not be looked at
MOST, FAR = 12, 7000.0                                   # in the game at once; no farther than this
SWAP = 600.0                                             # so much nearer a hidden one must be to take a shown one's room
FIND_BITS = 730                                          # MEASURED: what one find takes of a message
FIRST = 8                                                # OURS: so many in the first seconds of a join
LOOK, CHANGES = 1.0, 3                                   # seconds between two looks; so many come and go in one
AWAY, BACK = 5000.0, (1.0, 10.0)                         # READ DR_Component_HarvestableRespawnManager, the first beach
BETWEEN_GIFTS = 0.3
# ALTA_GROUND_FINDS, all OURS: laid so near and shown so near; the share of the squares; nearer than UNSEEN and inside VIEW degrees to
# either side one would see it come; a jump of the player by more than JUMP between two looks is a new place, where everything may come.
WIDE, WIDE_SHARE, UNSEEN, VIEW, JUMP, SETTLES, ARRIVES = 8000.0, 0.4, 5000.0, 70.0, 3000.0, 2500.0, 8.0
# How deep they lie. MEASURED: the game's own 352 loose rocks of this model have their origin 1 under the ground (median). READ, the models: a
# debris pile and driftwood have it at the foot (2 to 4 above their lowest point), rock and stick near the middle (9 and 10 above it, 13 and 14
# below the top). So 3 deeper, as until 27 December 2026, left little to see of them, and any fault of the ground's height hid them (note 62).
SUNK = 1.0


def most() -> int:
    """How many may be in the game at once; 0: off."""
    text = switches.text("ALTA_BEACH").strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return 0
    return min(40, int(text)) if text.isdigit() and int(text) > 1 else MOST


def sticks() -> str:
    """ALTA_STICKS: "" when nothing lies inland, else "1" or "driftwood"."""
    text = switches.text("ALTA_STICKS").strip().lower()
    return "" if text in ("", "0", "off", "no", "false") else "driftwood" if text == "driftwood" else "1"


class Find:
    def __init__(self, kind: str, place: tuple, yaw: float) -> None:
        self.kind, self.place, self.yaw = kind, place, yaw
        self.number: int | None = None                   # the thing in the world, while it is in the game
        self.back: float | None = None                   # picked up: the clock from which it may lie there again
        self.holds: list | None = None                   # what is still in it, when the backpack was full
        self.square: tuple | None = None                 # one that lies inland: which square of the land is its own


class Beach:
    """The finds of one world. giver is give.Giver, say shows a line in the chat; joined() brings them with every join."""

    def __init__(self, world, giver=None, say=None, land=None, seed: str = "", shown: int = MOST) -> None:
        self.world, self.giver, self.say, self.shown = world, giver, say or (lambda text: None), shown
        self.land, self.rng = land, random.Random(f"beach:{seed}")
        self.start = world.start or spawns.COAST_SPAWN
        self.took = False                                # the last input was a press this module used (progression.py asks)
        self._held: frozenset = frozenset(loot.KEYS)     # a key that is down at the join was not pressed for this
        self._told: set = set()
        self._no_room = False
        self.seed, self.sticks = seed, sticks()
        self.lies = switches.on("ALTA_GROUND_FINDS")
        self.near, self.far, self.share = (WIDE, WIDE, WIDE_SHARE) if self.lies else (NEAR, FAR, SHARE)
        self.yaw: float | None = None                    # where the player looks, as the last input said
        self._looked: tuple | None = None                # where he was at the last look
        self._new_until = 0.0                            # the clock until which he has only just come here
        self._joined_until = 0.0                         # the same, for a join only
        self.squares: dict = {}                          # square of the land -> its find, or None: nothing lies there
        self.meshes = {kind: row[0] for kind, row in KINDS.items()}
        if self.sticks:
            self._announce()
        self.finds = self.lay()

    def joined(self, giver=None, chat=None) -> None:
        """A kept world: the next game is in. Its giver and chat; what lies on the shore stays."""
        lines = getattr(chat, "lines", None)
        self.giver, self.say = giver, lines.append if lines is not None else (lambda text: None)
        self._looked = None
        self._held, self._told, self.took = frozenset(loot.KEYS), set(), False

    # -- where they lie --
    def lay(self) -> list[Find]:
        """The same places for the same start and seed. Only flat, dry sand between the water and the slope."""
        if self.land is None:
            return []
        x0, y0 = self.start[:2]
        others = [t.place[:2] for t in self.world.things.values()]
        out: list[Find] = []
        for near, far, count in RINGS:
            have = 0
            for _ in range(count * 60):
                if have == count:
                    break
                way, off = self.rng.uniform(0, math.tau), math.sqrt(self.rng.uniform(near * near, far * far))
                x, y = round(x0 + off * math.cos(way), 1), round(y0 + off * math.sin(way), 1)
                z, slope = self.land.at(x, y), self.land.slope(x, y)
                if (z is None or slope is None or not LOW <= z <= HIGH or slope > STEEP
                        or any(math.dist((x, y), f.place[:2]) < APART for f in out)
                        or any(math.dist((x, y), o) < FREE for o in others)):
                    continue
                out.append(Find(ORDER[len(out) % len(ORDER)], (x, y, round(z, 1)), round(self.rng.uniform(-180, 180), 1)))
                have += 1
        return out

    # -- sticks and rocks inland --
    def _announce(self) -> None:
        """The stick's model gets its number, before the first message that shows one."""
        from . import producer as P
        number, thing = KINDS["Branch"][0], P.ds_asset_id(STICK)
        if self.sticks == "driftwood" or P.ANNOUNCED.setdefault(number, thing) != thing:
            self.meshes["Branch"] = KINDS["DebrisWood"][0]
            return
        if self.world.room_bits is not None:             # every message says it from now on
            said = P.BitWriter()
            P.write_announced(said, {number: thing})
            self.world.room_bits -= said.num_bits

    def _square(self, i: int, j: int) -> Find | None:
        """What lies in this square: always the same one, whenever the player comes by."""
        rng = random.Random(f"sticks:{self.seed}:{i}:{j}")
        if rng.random() > self.share:
            return None
        kind = "Branch" if rng.random() < 0.55 else "Rock"
        for _ in range(4):
            x, y = round((i + rng.random()) * SQUARE, 1), round((j + rng.random()) * SQUARE, 1)
            z, slope = self.land.at(x, y), self.land.slope(x, y)
            if z is None or slope is None or z <= HIGH or slope > INLAND_STEEP:
                continue                                 # the sea, the beach (it has its own finds) or a cliff
            if any(math.dist((x, y), t.place[:2]) < FREE for t in self.world.things.values()
                   if t.kind in ("npc", "vendor") or t.key == "chest_small"):
                continue
            if self.lies and (ground := self._ground()) is not None and ground.built(x, y):
                continue                                 # OURS: in a house it would lie under the floor
            find = Find(kind, (x, y, round(z, 1)), round(rng.uniform(-180, 180), 1))
            find.square = i, j
            return find
        return None

    def _walk(self) -> None:
        """The squares round the player are known, those he left are forgotten. One that was picked is remembered."""
        x, y = self.feet()[:2]
        for f in [f for f in self.finds if f.square is not None and self._far(f) > self.near + KEEP - NEAR and f.back is None and not f.holds]:
            if f.number is not None and f.number in self.world.things:
                self._hide(f)
            self.finds.remove(f)
            self.squares.pop(f.square)
        for key in [k for k, f in self.squares.items() if f is None
                    and math.dist((x, y), ((k[0] + 0.5) * SQUARE, (k[1] + 0.5) * SQUARE)) > self.near + KEEP - NEAR]:
            del self.squares[key]
        reach = math.ceil(self.near / SQUARE)
        a, b = math.floor(x / SQUARE), math.floor(y / SQUARE)
        for i in range(a - reach, a + reach + 1):
            for j in range(b - reach, b + reach + 1):
                if (i, j) in self.squares or math.dist((x, y), ((i + 0.5) * SQUARE, (j + 0.5) * SQUARE)) > self.near:
                    continue
                find = self.squares[i, j] = self._square(i, j)
                if find is not None:
                    self.finds.append(find)

    def feet(self) -> tuple:
        return self.world.player.position if self.world.player is not None else self.start

    def _far(self, find: Find) -> float:
        return math.dist(self.feet()[:2], find.place[:2])

    # -- which of them are in the game --
    def look(self, changes: int = CHANGES) -> None:
        """The nearest ones that lie there are in the game, the others are not; a few change at a time."""
        world = self.world
        if self.sticks and self.land is not None:
            self._walk()
        for f in self.finds:
            if f.number is not None and f.number not in world.things:        # /despawn or a cleared world took it
                f.number = None
            if f.back is not None and world.clock >= f.back and self._far(f) > AWAY:
                f.back = f.holds = None
        shown = sorted((f for f in self.finds if f.number is not None), key=self._far)
        hidden = sorted((f for f in self.finds if f.number is None and f.back is None and self._far(f) <= self.far), key=self._far)
        if self.lies:
            self._look_unseen(shown, hidden, changes)
            return
        while shown and (self._far(shown[-1]) > FAR + SWAP or len(shown) > self.shown
                         or (world.room_bits is not None and world.used_bits(wild=False) > world.room_bits)):
            self._hide(shown.pop())
        for f in hidden[:changes]:
            if len(shown) >= self.shown:
                if self._far(f) + SWAP >= self._far(shown[-1]):
                    break
                self._hide(shown.pop())
            if not self._show(f):
                break
            shown = sorted(shown + [f], key=self._far)

    # -- ALTA_GROUND_FINDS --
    def _seen(self, find: Find) -> bool:
        """The player would see it come or go."""
        far = self._far(find)
        if far > UNSEEN or self.yaw is None:
            return far <= UNSEEN
        x, y = self.feet()[:2]
        off = (math.degrees(math.atan2(find.place[1] - y, find.place[0] - x)) - self.yaw + 180) % 360 - 180
        return far < CLOSE * 3 or abs(off) < VIEW

    def _room_for(self) -> int:
        """OURS: the finds take at most a third of a message's room, or people and animals would have none in a small one. At
        a join the room still looks large (SEEN offline: the body's data comes later), so few are laid then: more would stay for as
        long as the player looks at them."""
        room = self.world.near_room                      # how many at most, whatever else lies there: others do not turn them away
        return FIRST if room is None or self.world.clock <= self._joined_until else max(4, int(room / 3 / FIND_BITS))

    def _look_unseen(self, shown: list, hidden: list, changes: int) -> None:
        world, feet = self.world, self.feet()
        if self._looked is None or math.dist(feet[:2], self._looked[:2]) > JUMP:            # the join, /teleport
            self._new_until = world.clock + ARRIVES
            if self._looked is None:
                self._joined_until = self._new_until
        fresh, self._looked = world.clock <= self._new_until, tuple(feet)

        def full() -> bool:
            return world.room_bits is not None and world.used_bits(wild=False) > world.room_bits
        most = min(self.shown, self._room_for())
        for f in reversed(shown):                        # the farthest first
            if self._far(f) > self.far + SWAP or full() or (len(shown) > most and (fresh or not self._seen(f))):
                self._hide(f)
                shown = [s for s in shown if s is not f]
        for f in [f for f in hidden if fresh or not self._seen(f)][:max(changes, 2 * CHANGES) if fresh else changes]:
            if len(shown) >= most:
                away = next((s for s in reversed(shown) if (fresh or not self._seen(s)) and self._far(s) > self._far(f) + SWAP), None)
                if away is None:
                    break
                self._hide(away)
                shown.remove(away)
            if not self._show(f):
                break
            shown = sorted(shown + [f], key=self._far)
        ground = self._ground()
        for f in shown:                                  # the nearer he comes the better the ground is known
            if ground is not None and self._far(f) <= SETTLES and (z := ground.at(*f.place[:2])) is not None and abs(z - SUNK - f.place[2]) > 4.0:
                f.place = (*f.place[:2], round(z - SUNK, 1))
                world.move_thing(f.number, f.place)

    def _ground(self):
        from . import true_ground
        return true_ground.of(self.land)

    def _lay_down(self, find: Find) -> None:
        """On the real ground, and along the slope."""
        ground = self._ground()
        if ground is None:
            return
        z = ground.at(*find.place[:2])
        if z is not None:
            find.place = (*find.place[:2], round(z - SUNK, 1))
            pitch, roll = ground.lie(*find.place[:2], find.yaw)
            find.turn = (pitch, find.yaw, roll)

    def _show(self, find: Find) -> bool:
        if self.lies:
            self._lay_down(find)
        try:
            find.number = self.world.add_thing(
                loot._spawn(loot.BAG_CARRIER, loot.placed(self.meshes[find.kind]), find.place, find.yaw)).number
        except ValueError as ex:                         # no room in the message: the next look tries again
            if not self._no_room:
                self._no_room = True
                log.info("[BEACH] not all of them are shown: %s", ex)
            return False
        if getattr(find, "turn", None) is not None:
            self.world.things[find.number].entity.rotation = find.turn
        return True

    def _hide(self, find: Find) -> None:
        number, find.number = find.number, None
        self.world.remove_thing(number)

    def tend(self) -> None:
        """One look, and the next one planned. A fault in one look must not end the looking."""
        try:
            self.look()
        except Exception:  # noqa: BLE001
            log.exception("[BEACH] the shore could not be looked after")
        self.world.at(self.world.clock + LOOK, self.tend)

    # -- F --
    def nearest(self, yaw: float | None = None) -> Find | None:
        x, y, z = self.feet()
        best = None
        for f in self.finds:
            if f.number is None or abs(f.place[2] - z) > loot.TOO_HIGH or prompts.skips(self.world, f.number):
                continue
            far = self._far(f)
            if far > REACH or (best and far >= best[0]):
                continue
            if yaw is not None and far > CLOSE:
                off = (math.degrees(math.atan2(f.place[1] - y, f.place[0] - x)) - yaw + 180) % 360 - 180
                if abs(off) > IN_VIEW:
                    continue
            best = (far, f)
        return best and best[1]

    def feed_input(self, buttons, yaw: float | None = None, in_window: bool = False, taken: bool = False) -> None:
        """Every input command of the game. `taken`: a chest or a shopkeeper is in reach, F is for them. Never raises."""
        self.took = False
        try:
            if self.lies:
                self.yaw = yaw if yaw is not None else self.yaw          # where he walks true_ground.heard learns the ground
            held = frozenset(buttons) & loot.KEYS
            pressed, self._held = held - self._held, held
            if in_window or taken or self.world.player is None:
                return
            find = self.nearest(yaw)
            if find is None:
                return
            name = KINDS[find.kind][1]
            if pressed:
                self.took = True
                self.pick(find)
            elif name not in self._told and not prompts.on():                 # once for each kind: there is no "press F" line of the game yet
                self._told.add(name)
                self.say(f"{name}: press F")
        except Exception:  # noqa: BLE001 - in the middle of the server's reading of the input
            log.exception("[BEACH] a key could not be reckoned")

    def pick(self, find: Find) -> None:
        if self.giver is None:
            return log.warning("[BEACH] nothing can be picked up: there is no backpack to put it in")
        again = find.holds is not None                   # it was opened before and something had no room
        if not again:
            from . import rest
            won = gathering.roll(gathering.data()["picks"][find.kind]["table"], self.rng, 1, rest.with_comfort(None))
            find.holds = [(item, int(n)) for item, n in won.items() if n > 0]
        name, debris = KINDS[find.kind][1:]
        log.info("[BEACH] %s (entity %s) is picked up: %s", name, find.number, find.holds)
        self._hide(find)
        find.back = self.world.clock + self.rng.uniform(*(BACK if find.square is None else
                                                          gathering.data()["picks"][find.kind]["back"]))
        if debris and not again:                         # one for each pile, for the tutorial's first step
            events.tell("gather", item="", count=0, tool="", source="debris")
        self._hand_over(find)

    def _hand_over(self, find: Find) -> None:
        """One kind of thing at a time into the backpack; what has no room stays on the sand."""
        if not find.holds:
            return
        item, count = find.holds[0]
        try:
            said = self.giver.give(item, float(count))
        except Exception as ex:  # noqa: BLE001 - no room, no recorded layout
            log.warning("[BEACH] %d %s stays on the shore: %s", count, item, ex)
            from .trade import name_of
            self.say(f"{count} {name_of(item)} stays there: {ex}")
            find.back = None                             # it lies there again at the next look
            return
        find.holds.pop(0)
        from . import pickup
        if not pickup.tells(self.world):                 # ALTA_PICKUP: the game's own notice says it
            self.say("+" + str(said).removeprefix("Given: "))
        events.tell("gather", item=item, count=count, tool="", source="ground")
        self.world.at(self.world.clock + BETWEEN_GIFTS, lambda: self._hand_over(find))


def command(beach: Beach | None, rest: str = "") -> str:
    """/shore: what lies there. /shore take: what F does, at the nearest one in reach, wherever the player looks."""
    if beach is None:
        return "Not done: nothing lies on the shore (ALTA_BEACH=1)"
    if beach.world.player is None:
        return "Not done: nobody is in the world."
    if rest.strip().lower() == "take":
        find = beach.nearest()
        if find is None:
            return "Not done: nothing to pick up is in reach."
        beach.pick(find)
        return f"You pick up: {KINDS[find.kind][1]}."
    there = [f for f in beach.finds if f.back is None]
    shown = sorted((f for f in there if f.number is not None), key=beach._far)
    near = f"; the nearest is {KINDS[shown[0].kind][1]}, {beach._far(shown[0]) / 100:.1f} m away" if shown else ""
    return f"{len(there)} of {len(beach.finds)} finds lie {'here and ' if beach.sticks else ''}along the shore, {len(shown)} of them in the game{near}."


def somebody_elses(server, yaw: float) -> bool:
    """A chest, a shopkeeper or something that was put up is in reach: F is for that."""
    chest, trade = getattr(server, "loot", None), getattr(server, "trade", None)
    try:
        from . import skinning
        return skinning.takes_f(server) or (chest is not None and chest.nearest(yaw) is not None) or (
            trade is not None and (trade.shops.near() is not None or trade.placing.near() is not None))
    except Exception:  # noqa: BLE001
        return False


def from_env(world, giver=None, chat=None) -> Beach | None:
    """The shore of this world, or None without ALTA_BEACH. Call it before wildlife and chests: it comes first."""
    try:
        shown = most()
        if not shown:
            return None
        from .terrain import land
        lines = getattr(chat, "lines", None)
        beach = Beach(world, giver, lines.append if lines is not None else None, land(),
                      switches.text("ALTA_BEACH_SEED").strip(), shown)
        if not all(k in gathering.data()["picks"] for k in KINDS) or not (beach.finds or beach.sticks and beach.land):
            log.warning("[BEACH] nothing lies on the shore: %s", "no flat sand is known round the start" if not beach.finds
                        else "data/gathering.json is not made")
            return None
        beach.look(shown)
        world.at(world.clock + LOOK, beach.tend)
        log.info("[BEACH] %d finds along the shore, %d of them in the game", len(beach.finds),
                 sum(f.number is not None for f in beach.finds))
        return beach
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[BEACH] nothing lies on the shore: %s: %s", type(ex).__name__, ex)
        return None
