"""Outlanders: the bow men of the game's first faction (swarm 12, worker 1, 24 December 2026).

WHO THEY ARE (READ, reader/out/all_DCR.txt and all_STUI.txt): the recipe DCR_AIAgent_Bow, "Bow (Tier 1)", agent types
Humanoid and STUI_TAgentType_Outlander ("Outlander", "Outlanders"), health 70, the weapon script DR_AI_Bow, loot table
LootTable_BowEnemy. The job boards bind the factions to the danger of the land: tier 1 Outlander, 2 Desperado, 3 Syndicate,
4 LegionSangre. The server has had him for long as `bandit_bow` (data/people.json, data/bandits.json): his look, his health,
his arrow (30 damage, 6000 a second, gravity 980, half the damage from 60 to 80 m) and his loot are the game's own.
This file adds what was missing. Every part has its own switch and does nothing without it:

  ALTA_OUTLANDER_PLACES=1   Their own strongholds and hideouts are manned by them, whatever danger the server deals to
                            the land there. Their places are the layouts whose name begins with "Primitive" (READ:
                            data/settlements.json; WIKI: Cave Camp, Fishing Camp, Fort Grizzly, Mining Camp, Training
                            Camp and Trapper Camp are the Outlanders' strongholds, and of the 16 kinds of hideout the
                            wiki gives them the eight Primitive ones are theirs alone; that the two lists are the same
                            is INFERRED from the names). MEASURED for world 622: 6 strongholds and 11 hideouts, 4.4 to
                            7.0 km north of the start, 15 in Modoc and 2 in Klamath, where ds/world/zones.py deals
                            danger 4 and 3, so gun men of the fourth and third faction stood in them. With the switch
                            such a place is of danger 1 for everything that asks who lives there: bow men only, in the
                            numbers of a tier 1 place (townsfolk.VISITORS, hideouts.MEN_EASY), no snipers; a job of
                            danger 1 can name it and a job of danger 3 or 4 cannot (bounty.py); it has no intel for
                            the bunker (bunker.py); its chests are those of a place of danger 1 (town_chests.py).
  ALTA_OUTLANDER_MAP=1      The diamond of such a place on the map has the colour of danger 1 (the form is the one every
                            tier 1 stronghold has today).
  ALTA_OUTLANDER_ARROWS     What an Outlander looses is in the world: the arrow of the player's bow (tracer.py, the form
      =fly (also 1)         the owner has SEEN fly: script 36 showing SM_Arrow_A, which is the mesh the game's own
                            ProjectileSettings of DR_AI_Bow name), moved along the arc the server reckons the hit by.
                            It stays IN_GROUND seconds where it falls (READ: DurationAfterImpact 5) and IN_BODY in who
                            it hits. Until now nothing was drawn at all (barrel.py: "a bow has no streak").
      =fly,hold             the arrow is on his string already while he draws (needs ALTA_OUTLANDER_DRAW), pointing at the player. The
                            owner saw no arrows on 26 December 2026: at 15 m one flies for a quarter of a second, and the game had to
                            put a new thing into the world in that time. Now the thing is there before it flies. No new form.
                            With ALTA_TRUE_GROUND it also falls on the real ground, not on the server's rough map (true_ground.py)
      =fly,thud             and where it falls the game's AAE_Imp_Bow_Arrow_World is heard (sound.py's helpers).
  ALTA_OUTLANDER_DRAW=1     He draws before he looses: DRAW_TIME seconds in which the game's AAE_Wpn_Bow_Draw_Start is
                            heard from where he stands (READ: remote action 1 of DR_AI_Bow; told here by sound.py's
                            helpers, a form that is SEEN, not by the script itself). It is the warning the player has
                            before every arrow. READ: the string is
                            drawn 0.19 s after he wants to aim (ADSTime 0.15 in steps of 0.0625); the script's
                            DrawTime 0.5 is the time to take the bow in the hand.
  ALTA_OUTLANDER_STRING     NOT SEEN, and what it changes on the screen is UNKNOWN. The game's own word for what his
      =word (also 1)        bow hand does: AnimHandState, Remote member 0 of DR_AI_Bow (READ: a text; the script
                            sets "ADS" while he aims, "Reload" for 0.75 s after an arrow, else "Idle"; "Raise" and
                            "Lower" have no number in the game's dictionary). The server tells "ADS" when he begins
                            to draw (needs ALTA_OUTLANDER_DRAW), "Reload" when he looses, "Idle" 0.75 s later. Each
                            time his whole script data goes out once more, as when he dies (solid.py). Nothing in
                            the script reads the word while its states 50 and 87 are off, so this step shows only
                            that the game takes the word.
                            WHY NOTHING IS SEEN (runs 035824, 040326; INFERRED): the word is a wish to the body's own
                            animation, and that is not in charge: the server names the one clip his whole body plays in
                            every message (people.add_pose). So his hand is moved by those clips, and they are there
                            already without this switch: aiming, loosing and reloading (bandits.HOLDS["bow"]).
      =word,graph           and bit 76 of the script: its state 87, the Animation State that hands the word to the
                            body's animation (ITF_Anim_Biped_AI: Hand_State, RightHandItem "Bow"). A bit this server
                            never sent. Whether a body that is shown in a pose the server sends (people.py) listens
                            to it is UNKNOWN.

Arrows, draw and string need ALTA_BANDITS_FIGHT=1 (bandit_fight.Fighters: the hit is decided when the arrow arrives).

NOT KNOWN, and so not built: how the game's own arrow entity (DR_Component_BasicProjectile) is told to a client. The arrow
here is the nearest honest thing: OURS in how it is moved.

Nothing of the player's is touched here: he is hurt by bandit_fight._lands through world.hurt, as before."""
from __future__ import annotations

import itertools
import logging
import math
from dataclasses import dataclass, replace

from .. import switches
from . import hooks

log = logging.getLogger("ds.outlanders")

PLACES, MAP, ARROWS, DRAW, STRING = ("ALTA_OUTLANDER_PLACES", "ALTA_OUTLANDER_MAP", "ALTA_OUTLANDER_ARROWS",
                                      "ALTA_OUTLANDER_DRAW", "ALTA_OUTLANDER_STRING")
NAME, NAMES = "Outlander", "Outlanders"              # READ: STUI_TAgentType_Outlander, DisplayName One and Other
THEIRS = "Primitive"                                 # READ: how the layouts of their places begin (data/settlements.json)
TIER = 1                                             # READ: STU_TierAgentTypePair{Tier=STUI_ETier_1, Value=..._Outlander}
GUN = "bow"                                          # bandit_fight.Fighter.gun of DCR_AIAgent_Bow
# --- the arrow ---
MESH = "wooden_bow"                                  # tracer.ARROWS: SM_Arrow_A, READ in DR_AI_Bow's ProjectileSettings too
IN_GROUND, IN_BODY = 5.0, 0.3                        # READ DurationAfterImpact 5; in a body as the player's own (tracer.IN_BODY)
MOST = 3                                             # OURS: so many of their arrows are in the world at once
LONGEST = 3.0                                        # OURS: seconds; one that has met nothing by then is gone (180 m; READ: no damage past 80 m)
HAND = (55.0, -25.0)                                 # OURS: where it leaves him, ahead of and below his eye
THUD = "AAE_Imp_Bow_Arrow_World"                     # READ: ImpactWorldSound of the ProjectileSettings
# --- the draw ---
DRAW_TIME, DRAW_HOLDS = 0.19, 2.5                    # READ (see the top); OURS: a draw older than this is begun again
DRAW_SOUND = "AAE_Wpn_Bow_Draw_Start"                # READ: DR_AI_Bow, remote action 1
# --- the bow string (READ: reader/out/DR_AI_Bow.txt) ---
BOW_SCRIPT, HAND_STATE = 217, 0                      # DR_AI_Bow (people.GUNS["bow"]); AnimHandState: "rem 0", a text
HAND_GRAPH = 1 << 76                                 # state 87: Animation State, Hand_State: AnimHandState, RightHandItem "Bow"
DRAWN, RELOADS, RESTS = "ADS", "Reload", "Idle"      # the words the script sets itself: states 67, 57 and 66, 68
RECOVERY = 0.75                                      # action 105: Recovery = .75 after an arrow; so long the word is "Reload"
ORDER_DRAW, ORDER_AIM, ORDER_ARROW, ORDER_LANDS, ORDER_JOIN = 20, 50, 50, 50, 50


# --- the switches ----------------------------------------------------------------------------------------------------
def places() -> bool:
    return switches.on(PLACES)


def on_map() -> bool:
    return switches.on(MAP)


def arrow_parts() -> set:
    """{"fly"}, that with "hold", with "thud" or with both, or nothing. A thud alone is nothing: there is no arrow to fall."""
    asked = switches.text(ARROWS).strip().lower()
    if not asked or asked in switches.OFF_WORDS:
        return set()
    words = {"fly"} if asked in switches.ON_WORDS else {w.strip() for w in asked.split(",")} & {"fly", "hold", "thud"}
    return words if "fly" in words else set()


def draws() -> bool:
    return switches.on(DRAW)


def string_parts() -> set:
    """{"word"}, {"word", "graph"} or nothing. The bit alone is nothing: there is no word for the state to hand on."""
    asked = switches.text(STRING).strip().lower()
    if not asked or asked in switches.OFF_WORDS:
        return set()
    words = {"word"} if asked in switches.ON_WORDS else {w.strip() for w in asked.split(",")} & {"word", "graph"}
    return words if "word" in words else set()


def fights() -> bool:
    """Is any of the parts that join a fight asked for?"""
    return bool(arrow_parts()) or draws() or bool(string_parts())


# --- their places ----------------------------------------------------------------------------------------------------
def home(place) -> bool:
    """Is this one of the Outlanders' own strongholds or hideouts?"""
    return getattr(place, "what", "") != "outpost" and str(getattr(place, "kind", "")).startswith(THEIRS)


def tier(place):
    """The danger of a place for everything that asks who lives there: who mans it (townsfolk.posts_of, hideouts.many),
    which job names it (bounty.choose, bounty.men), whether it has intel for the bunker (bunker.strongholds) and what
    its chests are (town_chests.spots_of, _show, needs). 1 for their own places with ALTA_OUTLANDER_PLACES, else the
    place's own, untouched. The land round it keeps its danger (zones.py): the wild camps and the animals there.
    ALTA_INVASION: 5 while the Sangre Elite hold it (invasion.py)."""
    return getattr(place, "invaded", None) or (TIER if places() and home(place) else place.tier)


def map_tier(place):
    """The danger whose colour the place's diamond has (map_places.py)."""
    return TIER if on_map() and home(place) else place.tier


def is_one(mind) -> bool:
    return getattr(mind, "gun", None) == GUN


# --- in a fight ------------------------------------------------------------------------------------------------------
@dataclass
class Arrow:
    number: int                                      # its thing in the world; below 0: there was no room for one, only its trail flies
    way: object                                      # tracer.Flight: from his eye along his aim, pulled down
    began: float                                     # the world's clock when it left him
    ways: list                                       # the very list bandit_fight.fire planned _lands with: how it is known again
    fell: bool = False
    trail: object = None                             # arrow_trail.py: what flies behind it


class Band:
    """What this file adds to the fights of one bandit_fight.Fighters."""

    def __init__(self, fighters) -> None:
        self.them, self.world, self.combat = fighters, fighters.world, fighters.combat
        self.arrows: dict[int, Arrow] = {}           # thing number -> the arrow, the oldest first
        self.held: dict[int, int] = {}               # bandit's thing number -> the arrow on his string ("hold")
        self.aim = None                              # (mind, ways) between directions() and the end of fire()
        self.drawn: dict[int, float] = {}            # bandit's thing number -> when he began to draw
        self.words: dict[int, str] = {}              # bandit's thing number -> the word his bow hand was told last
        self.mute = False                            # said once that the word cannot be told
        self.unseen = itertools.count(1)             # numbers for the arrows that found no room
        self.flown = self.struck = self.fallen = self.draws = self.failed = self.told = 0

    # -- the draw: outside the shot, it decides whether it happens now --
    def fire(self, go, mind, feet, now):
        if not is_one(mind):
            return go(mind, feet, now)
        number, began = mind.thing.number, None
        from . import arrow_trail                        # ALTA_ARROW_TRAIL: its helpers are there before he looses
        arrow_trail.draws(self.them.combat)
        try:
            began = self.drawn.get(number)
            if not self._may(mind, now):
                return None
        except Exception as ex:  # noqa: BLE001 - a fault here must never keep him from shooting
            self._fault("the draw", ex)
        log.info("[OUTLANDER] entity %d looses%s", number, "" if began is None else " %.2f s after he began to draw" % (now - began))
        return go(mind, feet, now)

    def _may(self, mind, now: float) -> bool:
        """May he loose now? With the draw he first draws for DRAW_TIME."""
        if not draws():
            return True
        number = mind.thing.number
        began = self.drawn.get(number)
        if began is not None and now - began <= DRAW_HOLDS:                  # held longer: he draws again
            if now - began < DRAW_TIME:
                return False                                                 # he is drawing
            del self.drawn[number]
            return True
        self.drawn = {n: t for n, t in self.drawn.items() if now - t <= DRAW_HOLDS}     # who fell in his draw is forgotten
        self.drawn[number] = now
        self.draws += 1
        mind.may_fire = max(mind.may_fire, now + DRAW_TIME)
        from . import sound                                                  # ALTA_SOUNDS; False without it
        sound.play(self.world, DRAW_SOUND, place=mind.eye())
        self._word(mind, DRAWN)
        self._hold(mind, now)
        return False

    # -- the bow string: the game's own word for his bow hand (ALTA_OUTLANDER_STRING) --
    def _word(self, mind, word: str, after: str | None = None) -> None:
        """Tells the game AnimHandState of his bow. `after`: only when the word told last is this one. His whole script
        data goes out once more: the list is the one his messages are made from (solid.Mover and gunfire.Gunfire hold
        it), and Entity.ds_lost is how the producer itself asks for it again."""
        parts = string_parts()
        if "word" not in parts:
            return
        try:
            thing = mind.thing
            number, entity = thing.number, thing.entity
            if (after is not None and self.words.get(number) != after) or self.world.things.get(number) is not thing:
                return
            from . import solid
            if solid.lies_dead(entity) or not callable(getattr(entity, "ds_lost", None)) or not self._write(entity, word, parts):
                return                                                       # nobody to tell it of, or nothing to tell it by
            entity.ds_lost(True)
            self.words[number] = word
            self.told += 1
        except Exception as ex:  # noqa: BLE001 - the fight goes on without the word
            self._fault("the bow string", ex)

    def _write(self, entity, word: str, parts=frozenset()) -> bool:
        """Puts the word into his bow's script, where his next script data is made from. -> False when it cannot be."""
        from . import body_anim
        from .producer import Text
        holder = getattr(entity, "mover", None) or getattr(entity, "gunfire", None)
        rows = getattr(holder, "instances", None)
        at = next((n for n, inst in enumerate(rows or ()) if inst["script"] == BOW_SCRIPT), None)
        text = body_anim.dictionary_number(word)
        if at is None or text is None:
            if not self.mute:
                self.mute = True
                log.warning("[OUTLANDER] %s cannot be told: %s", STRING, "his script data is out of reach (it needs ALTA_SOLID "
                            "for people, or ALTA_GUNFIRE)" if at is None else f"the game's dictionary has no number for {word!r}")
            return False
        inst = rows[at]
        state = dict(inst["state"], var_values={**(inst["state"].get("var_values") or {}), HAND_STATE: Text(text)})
        if "graph" in parts:
            state["branch_value"] = state.get("branch_value", 0) | HAND_GRAPH
        rows[at] = dict(inst, state=state)
        return True

    # -- the arrow --
    def _hold(self, mind, began: float) -> None:
        """The arrow on his string, from the beginning of the draw until it flies ("hold")."""
        if "hold" not in arrow_parts() or self.world.player is None or mind.thing.number in self.held:
            return
        number, world = mind.thing.number, self.world

        def pose():
            from .bandits import CHEST
            eye, feet = mind.eye(), self.combat.feet()
            far = math.dist(eye, (feet[0], feet[1], feet[2] + CHEST)) or 1.0
            ahead = tuple((q - p) / far for p, q in zip(eye, (feet[0], feet[1], feet[2] + CHEST)))
            return self._way(eye, ahead, mind.shot.speed)
        try:
            way = pose()
            thing = self._make(way.shown(0.0), way.turned(0.0)[1])
            if thing is None:
                return
            self.held[number] = thing.number
            self._put(thing.entity, way, 0.0)
        except Exception as ex:  # noqa: BLE001 - he draws without it
            self._fault("an arrow on the string", ex)
            return

        def follow() -> None:
            if self.held.get(number) != thing.number:
                return                                                       # it flies, or it was taken away
            if (world.clock - began > DRAW_HOLDS or number in self.combat.dead or world.things.get(number) is not mind.thing
                    or world.player is None or world.things.get(thing.number) is None):
                self._drop(number)
                return
            self._put(thing.entity, pose(), 0.0)
            world.at(world.clock, follow)
        world.at(world.clock, follow)

    def _drop(self, number: int) -> None:
        arrow = self.held.pop(number, None)
        if arrow is not None:
            self.world.remove_thing(arrow)

    @staticmethod
    def _way(start, ahead, speed: float):
        from .tracer import Flight
        flat = math.hypot(ahead[0], ahead[1]) or 1.0
        hand = (start[0] + ahead[0] / flat * HAND[0], start[1] + ahead[1] / flat * HAND[0], start[2] + HAND[1])
        return Flight(start, hand, ahead, speed, LONGEST, None)

    def _ground(self):
        """The ground an arrow falls on: the real one where it is known (ALTA_TRUE_GROUND), else the server's map."""
        from . import settlement_ground, terrain, true_ground
        ground = self.combat.ground
        known = true_ground.of(terrain.land()) if true_ground.on() and ground is not None else None
        if known is None:
            return ground
        known.walk(self.combat.feet())
        places = settlement_ground.ground()
        inside = getattr(places, "_inside", lambda _x, _y: None)
        return lambda x, y: ground(x, y) if inside(x, y) is not None else known.at(x, y)

    def directions(self, go, mind, feet):
        ways = go(mind, feet)
        self.aim = (mind, ways) if is_one(mind) and ways else None
        return ways

    def fired(self, mind, feet, now) -> None:
        aim, self.aim = self.aim, None
        if aim is None or aim[0] is not mind:
            return
        if string_parts():
            self._word(mind, RELOADS)
            self.world.at(self.world.clock + RECOVERY, lambda: self._word(mind, RESTS, after=RELOADS))
        if "fly" not in arrow_parts() or self.world.player is None:
            return
        try:
            self._loose(mind, aim[1])
        except Exception as ex:  # noqa: BLE001 - no arrow to see is better than no shot
            self._fault("an arrow", ex)

    def _loose(self, mind, ways) -> None:
        from .combat import STEP
        from .tracer import down
        world, ground = self.world, self._ground()
        start, ahead, speed = mind.eye(), ways[0], mind.shot.speed
        way = self._way(start, ahead, speed)
        step, t = min(STEP, 500.0 / speed), 0.0
        while ground is not None and t < LONGEST:
            t = min(LONGEST, t + step)
            x, y, z = way.at(t)
            low = ground(x, y)
            if low is not None and z < low:
                way = replace(way, seconds=down(way, ground, t - step, t))
                break
        from . import cover                              # ALTA_COVER: a trunk, a rock or a house ends it before that
        stop = cover.stop(self.combat, start, ahead, speed, way.seconds)
        if stop is not None:
            way = replace(way, seconds=stop[0], cover=stop[1:])
        for old in list(self.arrows)[:max(0, len(self.arrows) - MOST + 1)]:
            self.away(old)
        thing = world.things.get(self.held.pop(mind.thing.number, None)) or self._make(way.shown(0.0), way.turned(0.0)[1])
        # Until 27 December 2026 an arrow that found no room in the messages had no trail either. In the owner's run (bug 59) none
        # of the three shots just before his note has its line "a trail" in the log, and the shots before and after have it. MEASURED: at the
        # first of them the arrow found no room. INFERRED for the other two: only the first three faults are written down, and the room was
        # full still. The trail needs none: its helpers are in the world already.
        number = thing.number if thing is not None else -next(self.unseen)
        self.arrows[number] = Arrow(number, way, world.clock, ways)
        if thing is not None:
            self.flown += 1
            self._put(thing.entity, way, 0.0)
        from . import arrow_trail                        # ALTA_ARROW_TRAIL
        self.arrows[number].trail = arrow_trail.theirs(self.them.combat, mind.thing, way)

        def fly() -> None:
            arrow, there = self.arrows.get(number), world.things.get(number)
            if arrow is None or there is None and number > 0:
                self.arrows.pop(number, None)
                return
            t = world.clock - arrow.began
            if there is not None:
                self._put(there.entity, arrow.way, t)
            if t < arrow.way.seconds:
                world.at(world.clock, fly)                                   # the next step of the world
                return
            arrow.fell = True
            if arrow.way.hit is not None:
                world.at(world.clock + IN_BODY, lambda: self.away(number))
            elif arrow.way.seconds >= LONGEST:
                self.away(number)                                            # it met nothing: gone
            else:
                self.fallen += 1
                if "thud" in arrow_parts():
                    from . import sound
                    sound.play(world, THUD, place=arrow.way.at(arrow.way.seconds))
                world.at(world.clock + IN_GROUND, lambda: self.away(number))
        world.at(world.clock, fly)

    def lands(self, mind, start, ways) -> None:
        """bandit_fight._lands is about to decide the hit: the arrow of this shot ends in the player if it meets him."""
        try:
            arrow = next((a for a in self.arrows.values() if a.ways is ways), None)
            if arrow is None or arrow.fell:
                return
            from .combat import BODY, HEAD
            hit, _ = self.combat.trace(start, ways[0], mind.shot, [(0, self.combat.feet(), (HEAD, BODY))])
            if hit is not None:
                arrow.way = replace(arrow.way, seconds=max(0.0, min(arrow.way.seconds, hit.after)), hit=0)
                from . import arrow_trail
                arrow_trail.ends(arrow.trail, arrow.way)
                self.struck += 1
        except Exception as ex:  # noqa: BLE001 - the hit itself is bandit_fight's and must happen
            self._fault("an arrow that arrives", ex)

    def _make(self, tip, yaw):
        from . import loot, people, tracer
        mesh = people.number_of(tracer.ARROWS[MESH])
        if mesh is None:
            return None
        try:
            spawn = loot._spawn(loot.BAG_CARRIER, loot.placed(mesh), tip, yaw)
            self._makes_way(self.world.bits_of(spawn))
            return self.world.add_thing(spawn)
        except Exception as ex:  # noqa: BLE001 - no room in the message, no layout
            self._fault("an arrow to see", ex)
            return None

    def _makes_way(self, bits: int) -> None:
        """The wild animals fill what is free in the messages: the farthest of them makes way for the arrow, as for a thing that is given
        (commands.Commands._make_room). It lives on, and is shown again when there is room."""
        world, life = self.world, self.world.life
        interest = getattr(life, "interest", None)
        if world.room_bits is None or interest is None or world.player is None or world.used_bits(wild=False) + bits > world.thing_room:
            return                                       # the last: it would not fit without any of them either, so they stay
        clock, here = getattr(world, "life_clock", world.clock), world.player.position[:2]
        kept = getattr(interest, "thrown_at", list)()                     # whom a thrown weapon flies at stays (interest.Interest.thrown_at)
        for resident in sorted(interest.numbers, key=lambda r: -math.dist(r.where(clock)[0][:2], here)):
            if world.used_bits() + bits <= world.thing_room:
                return
            if resident in kept:
                continue
            interest.hide_one(resident)

    def _put(self, entity, way, t: float) -> None:
        """As tracer.Tracer._pose puts the player's arrow: the thing lies ARROW_BACK behind its tip, the mesh across it."""
        from . import spawns
        from .tracer import ARROW_BACK, ARROW_TURN
        pitch, yaw = way.turned(t)
        tip = way.shown(t)
        ahead = (math.cos(math.radians(pitch)) * math.cos(math.radians(yaw)),
                 math.cos(math.radians(pitch)) * math.sin(math.radians(yaw)), math.sin(math.radians(pitch)))
        place = tuple(p - ARROW_BACK * a for p, a in zip(tip, ahead))
        spawns.put(entity, place, None, max(1, self.world.producer.frame_index + 1) + getattr(self.world, "frames_ahead", 0))
        entity.rotation = (0.0, yaw + ARROW_TURN, -pitch)

    def away(self, number: int) -> None:
        if self.arrows.pop(number, None) is not None and number > 0:
            self.world.remove_thing(number)

    def joined(self) -> None:
        """A kept world, the next game is in: the arrows shot at the one before are gone, and nobody has drawn."""
        for number in list(self.arrows):
            self.away(number)
        for number in list(self.held):
            self._drop(number)
        self.aim = None
        self.drawn.clear()
        for number, word in list(self.words.items()):    # the next game is told everybody anew: nobody is left in his draw
            thing = self.world.things.get(number)
            try:
                if word != RESTS and thing is not None:
                    self._write(thing.entity, RESTS)
            except Exception as ex:  # noqa: BLE001 - a join comes first
                self._fault("the bow string at a join", ex)
        self.words.clear()

    def _fault(self, what: str, ex: Exception) -> None:
        self.failed += 1
        if self.failed <= 3:
            log.warning("[OUTLANDER] %s: %s: %s", what, type(ex).__name__, ex)


def join(fighters) -> Band | None:
    """Called by bandit_fight.from_env with the Fighters of a join. None, and nothing is hung on them, unless one of
    ALTA_OUTLANDER_ARROWS, _DRAW, _STRING is on. The numbers say who hears of a shot first (hooks.py: small is outside):
    20 the draw, because it decides whether he shoots now at all; 50 the arrow, which only follows a shot
    that happens. Nothing else hangs on these lists today."""
    if not fights() or fighters is None:
        return None
    band = getattr(fighters, "outlanders", None)
    if band is not None:
        return band
    band = fighters.outlanders = Band(fighters)
    hooks.on(fighters, "fire", "bandits.fire").add(band.fire, order=ORDER_DRAW, name="outlander draw", kind="around")
    hooks.on(fighters, "fire").add(band.fired, order=ORDER_ARROW, name="outlander arrow", kind="after")
    hooks.on(fighters, "directions", "bandits.directions").add(band.directions, order=ORDER_AIM, name="outlander aim", kind="around")
    hooks.on(fighters, "_lands", "bandits.lands").add(band.lands, order=ORDER_LANDS, name="outlander arrow", kind="before")
    hooks.on(fighters, "joined", "bandits.joined").add(band.joined, order=ORDER_JOIN, name="outlander arrows go", kind="after")
    log.info("[OUTLANDER] in a fight: %s", ", ".join(
        word for word, asked in (("their arrows are seen", "fly" in arrow_parts()), ("and heard to fall", "thud" in arrow_parts()),
                                 ("they draw %.2f s before they loose" % DRAW_TIME, draws()),
                                 ("the game is told the word of the bow hand", "word" in string_parts()),
                                 ("and bit 76 of the bow's script", "graph" in string_parts())) if asked))
    return band
