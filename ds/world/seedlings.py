"""The seedling harvest: F at one of the game's own seedlings in the forest (swarm 12, worker 9, 24 December 2026).

  ALTA_SEEDLING=aim,told,claim     the seedling's own rules on the server (1: all three); needs ALTA_GATHER=1
  ALTA_SEEDLING_SOUND=1            the game's own harvest sound at the seedling; needs ALTA_SOUNDS=1
  ALTA_SEEDLING_LEAVES=burst       the game's own harvest effect at its foot (1: the same; burst,crown: also in its crown)

Off unless they are set. With all three off nothing here runs and no byte changes: gathering.py asks this module at three
places, and each answers at once with what was there before.

WHAT THE GAME DOES (READ, emulator_out/swarm4/game-side/reader/out):
- The thing is DCR_ResourceNode_Seedling (all_DCR.txt), built on DCR_ResourceNode_Gatherable_Base, script DR_ResourceNode_Base.
  The game draws it itself: young growth 0.6 to 8.2 m tall (elk clover, scrub oak, skunkbrush sumac), set by the terrain
  spawner VTS_BaseBiome_Seedlings. It is no entity until somebody uses it ("an entity realized by this press, e.g. a VTS
  pickup", DR_PlayerBody_Interact action 68). MEASURED: data/foliage_places.json holds 694 of them in its one read circle
  of 750 m, 608 on land the habitat map calls forest; 121 are wider than 2.5 m to each side.
- F, no tool: HarvestingType PickUp, Duration 0.3 s, the prompt "[F] Harvest" with the name "Seedling" (the game shows both
  by itself on what it draws: SEEN for its sticks and stones, run 035528; INFERRED for the seedling, which has the same base).
  The game looks 200 units from the head (DR_PlayerBody_Interact state 4).
- It gives one roll of LootTable_ResourceNode_Branch: 1 to 2 Wood (WIKI: "Wood 100%, x1-2").
- DR_Component_Harvestable, when the roll is done: Harvested is set and saved (action 18, state 13); a DR_OutroSound is made
  at the node with HarvestSound = AAE_Obj_Seedling_Harvest (actions 22, 23); for each OnHarvestVFX a DR_OutroVFX is made
  (action 30): NS_Seedling_Gathering_Leaves at the mesh's socket "VFX_Leaves" and NS_Seedling_Gathering at the node, with the
  node's scale and the parameter "Mesh". The hand is the looter's HandState "Gather" (STUI_EHarvestingType_PickUp).
- DR_ResourceNode_Base: IsRespawning is set and saved (action 30, state 6) and the mesh is no longer drawn (state 24).
- DR_Component_HarvestableRespawnManager: back after 240 to 360 s (WIKI: "4-6 min"), on a land claim after 24 to 48 hours
  (RespawnTimeOnLandClaim 5400000 to 10800000 frames of 62.5 a second), and only when no player is within 5000 units; it
  looks every 30 s (state 8). Then the node goes back into the drawn world (action 30).
- A sapling is another thing: DCR_ResourceNode_Wood_Sapling is a small TREE for the axe (gathering.py chops it), back after
  2 to 4 hours.

WHAT THE SERVER DID BEFORE (MEASURED offline in the whole server, with the start file's switches): F within 2.5 m of a
seedling's stem, where the land was read, gave 1 to 2 Wood once, with the game's notice; the seedling was used up for 240
to 360 s and is saved with the world. No sound of its own, no effect, and the drawn seedling stays as it is. F at a
harvested one was told already: gathering.py's chat line "Nothing is left of this Seedling ..." goes to the HUD as the red
line "Nothing is left here" (red_texts.py, with the start file's ALTA_RED_MESSAGES=1 and ALTA_RED_LINE=own), once for each
seedling in a join.

WHAT IS HERE
  aim     OURS: with nothing else in front, the seedling the look meets within 200 units of the eye comes first, up to the
          edge of its box (a scrub oak reaches up to 3.5 m to each side: at its edge the stem was out of the old reach of
          2.5 m from the feet). What lies in the old reach can still be picked up after it, as before.
  told    OURS: F at a harvested one says so under the compass at every press, in the seedling's own words, in place of
          the old line "Nothing is left here" that came once. It says one of the four sentences of SAID and no other: the
          red line keeps one of its 49 announced numbers for every different text for as long as the server runs
          (red_message.number_for), so a text must never carry the time left. The exact time is in /seedling.
  claim   READ: harvested on the player's own land claim it is back after 24 to 48 hours.
  sound   the form sound.py sends for every sound (DR_OutroSound, SEEN and heard); the sound's number 5886 is in the dictionary.
  leaves  one more DR_OutroVFX, the form of the player's own muzzle flash (SEEN, run 012614), told "play where you stand".
          The effects' numbers are in the dictionary (7601 and 5885). NOT sent: the node's scale and the parameter "Mesh"
          (its member in STU_EffectParameter was not read), so what the effect draws without them is UNKNOWN until a run.

That the harvested one goes from the picture, with its prompt, is plant_gone.py (ALTA_PLANT_GONE; SEEN, runs 112705, 112836).

WHAT CANNOT BE DONE: where the land was not read (outside the circles of data/foliage_places.json) the server knows no seedling at all: F does nothing there.

Entities 10380 and 10381 (swarm 12's numbers for worker 9). Nothing is announced, nothing stands on the body, and nothing
is saved here: a used-up seedling is one of gathering.py's sites, which the world's file keeps."""
from __future__ import annotations

import logging
import math
from types import SimpleNamespace

from .. import switches

log = logging.getLogger("ds.seedlings")

SWITCH, SOUND_SWITCH, LEAVES_SWITCH = "ALTA_SEEDLING", "ALTA_SEEDLING_SOUND", "ALTA_SEEDLING_LEAVES"
RULES, EFFECTS_KNOWN = ("aim", "told", "claim"), ("burst", "crown")
KEY = "Seedling"                                         # foliage.Thing.key of DCR_ResourceNode_Seedling; data/gathering.json "picks"
SOUND = "AAE_Obj_Seedling_Harvest"                       # READ: its HarvestSound (number 5886 in the game's dictionary)
_FOLDER = "/Game/Alta/VFX/Particles/Interaction/Gathering/"
EFFECTS = {"burst": _FOLDER + "NS_Seedling_Gathering",   # READ: OnHarvestVFX 1, at the node itself (number 7601)
           "crown": _FOLDER + "NS_Seedling_Gathering_Leaves"}        # READ: OnHarvestVFX 0, at the socket VFX_Leaves (5885)
ENTITIES = {"burst": 10380, "crown": 10381}
VFX_SCRIPT, VFX_MEMBERS, VFX_EFFECT = 2530, 5, 4         # READ DR_OutroVFX: five variables in Remote form, Effect is member 4
LOOK = 200.0                                             # READ DR_PlayerBody_Interact state 4: Radius 200, from the head
SLACK = 25.0                                             # OURS: so far beside its box the look still counts (foliage.SLACK)
WIDEST = 400.0                                           # OURS: no box counts as wider than this (the widest read one: 351)
CROWN = 0.5                                              # OURS: the socket VFX_Leaves is taken to sit at half the height
# What `told` says, ALL of it: every different text takes one of red_message's 49 announced numbers for good, so none of
# these carries a number. (seconds left up to which it is said, the sentence); 60 letters at most (hud_status.LETTERS).
SAID_AWAY = "This seedling is harvested: it grows back when you leave"       # its time is over; READ: nobody within 50 m
SAID = ((600.0, "This seedling is harvested: it grows back in a few minutes"),               # READ: 240 to 360 s
        (5400.0, "This seedling is harvested: it grows back within two hours"),
        (math.inf, "This seedling is harvested: it takes many hours to grow back"))          # READ: on a land claim 24 to 48 h
CLAIM_BACK = (86400.0, 172800.0)                         # READ RespawnTimeOnLandClaim: 5400000 to 10800000 frames / 62.5
MOVES = 0.15                                             # OURS, as sound.MOVES: a helper is moved there so long before it is told


def _words(name: str, known: tuple, plain: tuple) -> frozenset:
    """The parts a setting names: a list with commas; an on word means `plain`; an off word or nothing means none."""
    words = {w.strip().lower() for w in switches.text(name).split(",") if w.strip()}
    if not words or words & set(switches.OFF_WORDS):
        return frozenset()
    return frozenset(plain if words & set(switches.ON_WORDS) else ()) | (words & set(known))


def rules() -> frozenset:
    """Which of aim, told, claim are on."""
    return _words(SWITCH, RULES, RULES)


def sounds() -> bool:
    return switches.on(SOUND_SWITCH)


def leaves() -> frozenset:
    """Which of burst, crown are on."""
    return _words(LEAVES_SWITCH, EFFECTS_KNOWN, ("burst",))


def any_on() -> bool:
    return bool(rules() or sounds() or leaves())


def is_one(thing) -> bool:
    return getattr(thing, "key", None) == KEY


def said_for(left: float) -> str:
    """The sentence of `told` for a harvested seedling with so many seconds left: SAID_AWAY or one of SAID, never another."""
    return SAID_AWAY if left <= 0 else next(text for most, text in SAID if left <= most)


def when(seconds: float) -> str:
    """Seconds as the player reads them: "40 s", "4 min", "26 h". For the log and the chat command only: never for a text
    of red_message (see SAID)."""
    return f"{seconds / 3600:.0f} h" if seconds >= 5400 else f"{math.ceil(seconds / 60):.0f} min" if seconds >= 90 else f"{max(1.0, seconds):.0f} s"


# --- the leaves: one effect, once, at a place ---------------------------------------------------------------------------------
class Leaves:
    """The effect helpers of one connection (as sound.Speaker): made at the first harvest, moved to each seedling, told once."""

    def __init__(self, world) -> None:
        self.world, self.producer = world, world.producer
        self.guns: dict = {}                             # "burst" / "crown" -> its gunfire.Gunfire
        self.spots: dict = {name: (0.0, 0.0, 0.0) for name in EFFECTS}
        self.failed: set = set()                         # the helpers that could not be made: said once, then quiet
        self.told = 0                                    # effects the game was told of

    def _make(self, name: str) -> bool:
        from . import own_shot
        world = self.world
        looks = SimpleNamespace(world=world, pitch=0.0, yaw=0.0)     # own_shot asks a combat for these three
        try:
            part = (own_shot.PARTS["flash"][0], VFX_SCRIPT, VFX_MEMBERS, VFX_EFFECT, ENTITIES[name])
            self.guns.update(own_shot.make(looks, {name: part}, lambda name=name: self.spots[name]))
        except Exception as ex:  # noqa: BLE001 - no leaves are better than no harvest
            log.warning("[SEEDLING] no %s effect: %s: %s", name, type(ex).__name__, ex)
            self.failed.add(name)
            return False
        log.info("[SEEDLING] the helper for the %s effect is in the world (entity %d)", name, ENTITIES[name])
        return True

    def play(self, thing, names) -> list:
        """The harvest effects of this seedling -> the names that are on their way to the game."""
        from . import own_shot, weapons
        from .inventory import AssetRef
        world, going = self.world, []
        for name in sorted(names):
            number = weapons.asset_number(EFFECTS[name])
            if number is None:                           # another build of the game: nothing is sent that it may not know
                if name not in self.failed:
                    self.failed.add(name)
                    log.warning("[SEEDLING] no %s effect: the game's dictionary has no number for %s", name, EFFECTS[name])
                continue
            if name in self.failed:
                continue
            self.spots[name] = (thing.x, thing.y, thing.z + (CROWN * thing.height if name == "crown" else 0.0))
            if name in self.guns or self._make(name):    # it comes into the world at the seedling
                going.append((name, number, self.spots[name]))
        if not going:
            return []

        def tell() -> None:
            if self.producer is not world.producer:
                return                                   # a plan of the join before
            frame = max(1, world.producer.frame_index + 1)
            for name, number, spot in going:
                if self.spots[name] != spot:
                    continue                             # a later harvest has moved it on already
                self.guns[name].values[VFX_EFFECT] = AssetRef(number)
                self.guns[name].fire(frame, 0, 0, 0.0)
                self.told += 1
                log.info("[SEEDLING] the %s effect at %.0f, %.0f, %.0f", name, *spot)
        world.at(world.clock + MOVES, lambda: own_shot.when_there(
            world, [ENTITIES[name] for name, _n, _s in going], tell, "the leaves of a seedling"))
        return [name for name, _n, _s in going]


# --- one join -----------------------------------------------------------------------------------------------------------------
class Seedlings:
    """What this module keeps for one join. `server` gives the land claims; nothing here is saved."""

    def __init__(self, server, gather) -> None:
        self.server, self.gather, self.world = server, gather, gather.world
        self.harvested = 0                               # in this join
        self.refused = 0                                 # F at one that was harvested already
        self._said: set = set()                          # what was logged once

    def once(self, what: str, *args) -> None:
        if what not in self._said:
            self._said.add(what)
            log.info(what, *args)

    def places(self):
        return self.gather._places()

    @property
    def _leaves(self) -> Leaves | None:
        """The effect helpers of this connection, when a harvest has made them (they are the world's, as sound.py's)."""
        kept = getattr(self.world, "_seedling_leaves", None)
        return kept if kept is not None and kept.producer is self.world.producer else None

    def on_claim(self, x: float, y: float) -> bool:
        """Is this spot on a land claim of the player's? False when nobody can say."""
        try:
            building = getattr(getattr(getattr(self.server, "trade", None), "placing", None), "building", None)
            return building is not None and building.claim_at(x, y) is not None
        except Exception:  # noqa: BLE001 - then it is no claim
            log.exception("[SEEDLING] the land claims could not be asked")
            return False

    def left(self, thing) -> float | None:
        """Seconds until this one may be back; 0.0: only the player is in the way; None: it stands (it was not harvested)."""
        site = self.gather.sites.get(("pick", thing.id, 0))
        if site is None or site.back is None:
            return None
        return max(0.0, site.back - self.world.clock)

    # -- aim --
    def looked_at(self, places):
        """The seedling the look meets within LOOK of the eye, the first along the look; None when there is none or the
        look is not known (a server without combat)."""
        from . import foliage
        combat = self.gather.combat
        if combat is None or self.world.player is None:
            return None
        eye = tuple(combat.eye())
        ahead = foliage.facing(combat.pitch, combat.yaw)
        end = tuple(e + LOOK * a for e, a in zip(eye, ahead))
        best = None
        for t in places.around(eye[0], eye[1], LOOK + WIDEST + SLACK, "pick"):
            if not is_one(t):
                continue
            beside, along = foliage._to_upright(eye, end, t)
            if beside <= min(t.radius, WIDEST) + SLACK and (best is None or along < best[0]):
                best = (along, t)
        return best and best[1]

    # -- what gathering.py asks --
    def near(self, places, near: list, own) -> list:
        if own is not None or "aim" not in rules():
            return near
        looked = self.looked_at(places)
        return near if looked is None else [looked, *(t for t in near if t is not looked)]

    def spent(self, thing) -> bool:
        if not is_one(thing) or "told" not in rules():
            return False
        left = self.left(thing)
        if left is None:
            return False
        from . import red_message
        said = bool(red_message.say(said_for(left)))     # a fixed sentence: see SAID for why it names no time
        self.refused += 1
        log.info("[SEEDLING] F at a harvested one (%s): %s", thing.id, "said on the HUD" if said else "the HUD could not say it")
        return said

    def harvested_one(self, thing, site) -> None:
        if not is_one(thing):
            return
        world = self.world
        self.harvested += 1
        claimed = "claim" in rules() and site.back is not None and self.on_claim(thing.x, thing.y)
        if claimed:
            site.back = world.clock + self.gather.rng.uniform(*CLAIM_BACK)
        if any_on():
            log.info("[SEEDLING] harvested: %s, back in %s%s", thing.id, when(max(0.0, (site.back or world.clock) - world.clock)),
                     " (it stands on a land claim)" if claimed else "")
        if sounds():
            from . import sound
            if not sound.play(world, SOUND, place=(thing.x, thing.y, thing.z)):
                self.once("[SEEDLING] the harvest sound is not played (is ALTA_SOUNDS on?)")
        names = leaves()
        if names:
            if self._leaves is None:
                world._seedling_leaves = Leaves(world)
            self._leaves.play(thing, names)

    # -- for the chat command --
    def key_kept(self, yaw: float) -> str:
        """Why a tap of F would not reach gathering.pick now, as a sentence for the player; "" when it would. The questions
        the key itself goes through, in their order: ds/server.py (no key for the hands of one who is down),
        gathering._feed (a window is open; a dead animal in reach is skinned first), progression.feed_input (F belongs to a
        chest, a shopkeeper or a campfire first)."""
        world, server = self.world, self.server
        if world.player is None:
            return "nobody is in the world"
        health = getattr(world, "health", None)
        if getattr(health, "down", False) or getattr(health, "current", 1) <= 0:
            return "you are down, get up first (/respawn)"
        if getattr(getattr(server, "panels", None), "open", None):   # not in_window: that is also true while the chat is typed in,
            return "a window is open: close it first, F does nothing in it"      # and this command may come by the chat
        chest, trade = getattr(server, "loot", None), getattr(server, "trade", None)
        try:                                             # as progression.feed_input asks it
            taken = (chest is not None and chest.nearest(yaw) is not None) or (
                trade is not None and (trade.shops.near() is not None or trade.placing.near() is not None))
        except Exception:  # noqa: BLE001 - then F is free, as it is there
            taken = False
        if taken:
            return "F is for something else here: a chest, a shopkeeper or a campfire is in reach"
        try:
            body = self.gather.body()
        except Exception:  # noqa: BLE001
            body = None
        if body is not None:
            return "F is for the dead animal beside you here"
        return ""

    def nearest(self, fresh: bool = False, far: float = math.inf):
        """(the nearest seedling, how far its stem is), of all that are known; `fresh`: one that was not harvested."""
        places = self.places()
        if places is None or self.world.player is None:
            return None, None
        x, y, _z = self.gather.feet()
        found = [t for t in places.things if is_one(t) and t.far(x, y) <= far and not (fresh and self.left(t) is not None)]
        if not found:
            return None, None
        thing = min(found, key=lambda t: t.far(x, y))
        return thing, thing.far(x, y)

    def describe(self) -> str:
        places = self.places()
        if self.world.player is None:
            return "Nobody is in the world."
        if places is None:
            return "The game's seedlings are not read: there is no data/foliage_places.json."
        x, y, _z = self.gather.feet()
        known = sum(1 for t in places.things if is_one(t))
        spent = sum(1 for key, site in self.gather.sites.items() if key[0] == "pick" and site.what == KEY and site.back is not None)
        if not places.known(x, y):
            return (f"This land was not read: the server knows no seedling here ({known} elsewhere, {spent} of them harvested). "
                    "F does nothing at the ones you see.")
        thing, far = self.nearest()
        if thing is None:
            return f"No seedling is known near you ({known} in the read land, {spent} of them harvested)."
        left = self.left(thing)
        state = ("it stands" if left is None else f"harvested, back in {when(left)}" if left > 0 else
                 "harvested, back when you are 50 m away")
        return (f"The nearest seedling is {far / 100:.1f} m away, {thing.height / 100:.1f} m tall: {state}. "
                f"{known} are known in the read land, {spent} of them harvested; {self.harvested} by you in this visit.")


def join(server) -> Seedlings | None:
    """HOOK ds/world/progression.py, when this join's gathering is made. None without gathering."""
    gather = getattr(server, "gather", None)
    if gather is None:
        server.seedlings = None
        return None
    part = server.seedlings = gather.seedlings = Seedlings(server, gather)
    if any_on():
        log.info("[SEEDLING] on: rules %s; sound %s; leaves %s", ",".join(sorted(rules())) or "none",
                 "on" if sounds() else "off", ",".join(sorted(leaves())) or "none")
    return part


def _part(gather) -> Seedlings | None:
    return getattr(gather, "seedlings", None) if any_on() else None


# --- the three questions of gathering._pick_real. Each one never raises, and answers as before when nothing here is on. ---
def near(gather, places, near: list, own) -> list:
    """Which loose things F is for, the first that is left wins: `near` as gathering.py found them, with the seedling the
    look meets before them (aim)."""
    part = _part(gather)
    if part is None:
        return near
    try:
        return part.near(places, near, own)
    except Exception:  # noqa: BLE001 - the key works as it did before
        log.exception("[SEEDLING] the look could not be reckoned")
        return near


def spent(gather, thing) -> bool:
    """F at a thing that is used up. True: it is a seedling and the HUD has said so (told); then gathering.py says nothing."""
    part = _part(gather)
    if part is None:
        return False
    try:
        return part.spent(thing)
    except Exception:  # noqa: BLE001
        log.exception("[SEEDLING] a harvested one could not be told")
        return False


def harvested(gather, thing, site) -> None:
    """A loose thing was just picked up and its site noted. For a seedling: it is counted (for the chat command; that is
    all while the switches are off), then the claim's time, the sound, the leaves, each by its own switch."""
    part = getattr(gather, "seedlings", None)
    if part is None:
        return
    try:
        part.harvested_one(thing, site)
    except Exception:  # noqa: BLE001 - the Wood is given already
        log.exception("[SEEDLING] the harvest could not be shown")


# --- the chat command /seedling ----------------------------------------------------------------------------------------------
STAND, NEAREST = 150.0, 240.0                            # OURS: "/seedling go" puts the player so far before its box, and never
#                                                          farther from its stem than the second (gathering.REACH is 250)


def command(server, rest: str, yaw: float, move) -> str:
    """/seedling, /seedling go, /seedling take, /seedling grow. `move(x, y)` is the chat's own /tp to a spot on the ground. Raises ValueError
    with a sentence for the player when it cannot be done. `take` is refused where the key F would do nothing (key_kept):
    down, in a window, F belonging to something else."""
    part, word = getattr(server, "seedlings", None), rest.strip().lower()
    if part is None:
        raise ValueError("gathering is off (ALTA_GATHER=1): the server knows no seedling")
    if not word:
        return part.describe()
    if word == "go":
        thing, _far = part.nearest(fresh=True)
        if thing is None:
            raise ValueError("no seedling that stands is known: " + part.describe())
        way = math.radians(yaw)                          # he keeps looking the way he looks, and it stands right ahead
        gap = min(STAND + thing.radius, NEAREST)
        said = move(thing.x - gap * math.cos(way), thing.y - gap * math.sin(way))
        return f"{said} A seedling {thing.height / 100:.1f} m tall stands {gap / 100:.1f} m ahead of you: F harvests it."
    if word == "take":
        from . import gathering
        kept = part.key_kept(yaw)
        if kept:
            raise ValueError(kept)
        thing, far = part.nearest()
        gather = part.gather
        reach = LOOK + min(thing.radius, WIDEST) + SLACK if thing is not None and "aim" in rules() else gathering.REACH
        if thing is None or far > reach or abs(thing.z - gather.feet()[2]) > 300.0:          # F's own reach, see `aim`
            raise ValueError("no seedling is within reach: " + part.describe())
        left, before = part.left(thing), part.harvested
        gather.pick(thing)
        if part.harvested > before or (left is None and part.left(thing) is not None):
            return f"The seedling {far / 100:.1f} m from you is harvested, as F does it."
        if left is not None:
            raise ValueError("that seedling is harvested already: it grows back " +
                             (f"in {when(left)}" if left > 0 else "when you are 50 m away"))
        raise ValueError("the seedling could not be harvested: its table is not in data/gathering.json")
    if word == "grow":                                   # for trying it out: without the wait and without going 50 m away
        gather = part.gather
        due = [key for key, site in gather.sites.items() if key[0] == "pick" and site.what == KEY and site.back is not None]
        for key in due:
            del gather.sites[key]
        gather._watch()
        return f"{len(due)} harvested seedling(s) stand again."
    raise ValueError("say /seedling, /seedling go, /seedling take or /seedling grow")
