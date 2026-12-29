"""The voices of the animals that nothing started so far (ALTA_ANIMAL_VOICE, ALTA_ANIMAL_VOICE_OWN; both off by themselves).

WHAT THE GAME DOES (READ emulator_out/swarm4/game-side/reader/out: DR_CritterAudioControl, DR_Horse, DR_AIPlayerHorse, all_DCR)
  Every animal carries script 195 DR_CritterAudioControl with its recipe's sounds. It holds LOOPS on while a state lasts (the idle
  voice OutOfCombatLoop at the head of the body, AliveLoop, CombatLoop, FeastLoop) and fires ONE-SHOTS as remote actions (spawn,
  combat start, death, pain, aggro start, alert start 0.1 s into being alert, flee scream). The horse has its own (script 118):
  a summoned horse that is no mule nickers or snorts every 8 to 25 seconds. Attack barks and animal footsteps are named by no
  script: INFERRED to hang on the animation clips.
WHAT THE SERVER DID BEFORE THIS FILE (sound.py, MEASURED in the owner's game of 24 December: the game's sound engine posted them)
  notice, chase/strike (CombatStart), flee scream, pain, death, body fall. Not: any idle voice, the alert call of deer and their
  like, an attack bark. A horse that was hit cried like a man, and bear_tier2 (its recipe is built another way) was mute.
WHICH SOUNDS MAY BE PLAYED ONCE (MEASURED from the game's sound banks, emulator_out/swarm12/w10/scratch/sound_ends.py)
  sound.py plays an event once through a helper and can never stop it. An event is ENDLESS when its container plays on for ever:
  every animal idle event of the game is (Bear_Vox_Passive_Idle, Crow_Vox_Idle ... 41 of them without "_Lp" in the name), so none
  of them is ever told here. Every name in this file came out as "ends"; tests/test_animal_voice.py holds the list of those that
  do not, and fails when one of them gets in.

ALTA_ANIMAL_VOICE=1 (or some of: idle, alert, attack, kin) - only forms that are SEEN (sound.play), needs ALTA_SOUNDS=1
  idle    now and then ONE calm animal near you makes a sound of its own kind that ends: horse (the game's own three, READ),
          wolf and coyote (single bark, sniff, yawn, shake; at night a howl: OURS, the game uses the howl for "noticed you"),
          bison (breath). At most one call in IDLE_GAP seconds for all of them together, the same animal not again within
          SAME_ANIMAL, none while any animal near you is alarmed or within QUIET seconds of a shot or hit, none from the dead.
          Deer, elk and antelope are silent while calm in the game too (READ: their recipes name no idle sound).
          Bear, boar, bobcat, cougar and fox have only an endless idle event: see ALTA_ANIMAL_VOICE_OWN. So have the birds
          and the bat: there too, the word "birds".
  alert   a deer, elk, antelope, fox ... that has just noticed you (prey.py: calm -> alert) gives its recipe's AlertStart.
          One per ALERT_GAP seconds for all, so a herd does not bleat as one.
  attack  a strike (predators.py) sounds as the kind's attack event instead of its CombatStart once more.
  kin     a recipe without sounds of its own speaks as what it is built on: bear_tier2 as the bear; horse and mule get their
          pain and death (READ DR_Horse 207, 208; DR_AIPlayerHorse) and are hit as animals, not as people.
ALTA_ANIMAL_VOICE_OWN=script | body | loop | gone - the game's own way, in steps; each was sent and the game stayed open, nobody listened
  script  script 195 goes with every FOUR-LEGGED animal that has the mover 274 (ALTA_SOLID) and an idle loop in its recipe
          (bear, boar, bobcat, cougar, jaguar, coyote, wolf, dire wolf, bison, fox), as one more instance, with its
          OutOfCombatLoop as variable 12 and bit 0 ("it has a body scene") only: it does nothing yet.
          NOT the birds and the bat: they have no mover, so nothing says their scripts once more when they are shot, and
          the loop of a dead bird could not be taken off. They have an idle voice only with the word "birds" below.
  body    and bits 73 and 76 of the animal's root script 31: it carries ITF_I3PVisuals with its body scene (as people do, SEEN on
          them), which is where 195 hangs its loops.
  loop    and bits 25, 36, 37, 39 of 195: "alive", "no other loop", "not suppressed", "not alert": the game holds the idle loop
          on by itself, at the animal's head, with the game's own loudness over distance. When the animal dies these bits go off
          in the same message that makes its body walkable (solid.Mover.due). While it is not calm bit 39 is off ("not alert",
          READ state 33), and on again when it has been calm for CALM_AGAIN frames: mood(). Each change sends the animal's
          scripts once more.
  gone    as loop, and an animal that dies loses script 195 altogether, in that same message, instead of only its bits. READ:
          the sound belongs to the script's state row, and a row that goes away stops it with a fade of 250 ms, so both ways
          should end it. WHY A SECOND WAY: after run 062922 (loop) the game still drove a sound component on the dead animal.
          That run had no sound engine, so it shows the component and not a sound: whether a dead animal is still HEARD
          after "loop" is UNKNOWN. A script taken out of a list is SEEN on the player's own body only (body_anim: the torch
          put away), never on an animal. Since then on in three runs of the owner's game (26 December, 135852, 181617, 203120):
          the game stayed open, with coyotes and foxes that died. MEASURED, not heard.
ALTA_ANIMAL_VOICE_OWN=gone,birds,small - two words more, each by itself, beside "loop" or "gone" (without one of these they do nothing).
  HOW OFTEN AN ANIMAL CALLS is not ours at all: these "endless loops" are the game's calls with the game's own pauses between them
  (MEASURED from its sound banks, sound_ends.tsv: crow a call every 3 to 11 s, hawk 4 to 12, gull, eagle, condor and vulture 3 to 9,
  bat 5 to 15, raccoon 2 to 7, fox 1.5 to 10.5, wolf 1 to 6, bison 5 to 12). The state is held on, the bank does the rest; how
  far it is heard is in the events too.
  birds   crow, hawk, eagle, gull, condor, vulture and the bat: script 195 with their OutOfCombatLoop, the form of the four-legged.
          A sitting one and one that circles call alike (READ 195 state 40: "using OOC loop for now until unique kettle assets",
          and every KettleLoop names the same sound). It stops the moment the bird means to fly off (READ
          DR_AIBehavior_StationaryBird_Flee_New state 19, DR_AIBehavior_BirdMidFlightFlee state 8: WhileSuppressOOCLoop; the flee
          scream is sound.cry's as before) and when it is shot. They have no mover that says their scripts once more, so Throat does. NEVER SENT on a bird: the form is the bear's, the bird under it is new.
  small   rabbit and raccoon: their recipe names the sound as AliveLoop (READ), which goes on while the animal lives, also while it
          runs from you. Sent as OutOfCombatLoop, the bits that are SEEN, and never switched off before it dies: the same sound at
          the same head. OURS is only that way round; the game's own bits for it would switch on four sound values we do not know.
  NOT IN THE GAME (READ, all_DCR, data/sounds.json): a calm call of deer, elk (no bugle: only an alert, an attack and a stand-off
  loop), antelope, bighorn, tortoise and other people's horses; cattle. Frogs and insects belong to the map and play by themselves.
"""
from __future__ import annotations

import logging
import math
import random
import weakref

from .. import switches

log = logging.getLogger("ds.animal_voice")

SWITCH, OWN = "ALTA_ANIMAL_VOICE", "ALTA_ANIMAL_VOICE_OWN"
PARTS = ("idle", "alert", "attack", "kin")
STEPS = ("script", "body", "loop", "gone")               # of ALTA_ANIMAL_VOICE_OWN, each with those before it
MORE = ("birds", "small")                                # and beside them, each by itself

LOOK = 0.5                                               # OURS: seconds between two looks at the animals round the player
HEAR_IDLE = 4_500.0                                      # OURS: idle calls from within 45 m (READ: the events fade out at 50 to 80 m)
HEAR_ALERT = 6_000.0                                     # OURS
IDLE_GAP = (9.0, 22.0)                                   # OURS: seconds between two idle calls, of all animals together
SAME_ANIMAL = 30.0                                       # OURS: the same animal not again within this
ALERT_GAP, ALERT_AGAIN = 1.2, 8.0                        # OURS: between two alert calls; the same animal
QUIET = 8.0                                              # OURS: no idle call so long after a shot or a hit
NEAREST = 3                                              # OURS: the caller is one of the nearest so many
ASKED_GAP = 1.0                                          # OURS: /voices now, not again within this
MOUTH = 60.0                                             # as sound.cry

N = "Play_Npc_Animal_"
# family: the first whose word is in the recipe's short name (lower case). (word, family)
FAMILIES = (("direwolf", "wolf"), ("wolf", "wolf"), ("coyote", "coyote"), ("bison", "bison"), ("playerhorse", "horse"),
            ("npchorse", "horse"), ("dcr_horse", "horse"), ("mule", "mule"), ("bear_albino", "albino"), ("bear", "bear"),
            ("bobcat", "bobcat"), ("blackpanther", "panther"), ("cougar", "cougar"), ("jaguar", "cougar"), ("elk", "elk"),
            ("bighorn", "bighorn"), ("snake", "snake"))
# family -> (by day, by night). Horse: READ DR_Horse 137-142, 257-261 (nicker 50 %, else snort medium or short).
IDLE = {
    "horse": ((N + "Horse_Vox_Nicker_Medium", N + "Horse_Vox_Nicker_Medium", N + "Horse_Vox_Snort_Medium", N + "Horse_Vox_Snort_Short"),) * 2,
    "wolf": ((N + "Wolf_Vox_Bark_Single",), (N + "Vox_Wolf_Aggro_Howl", N + "Wolf_Vox_Bark_Single")),
    "coyote": ((N + "Coyote_Vox_Bark_Single", N + "Coyote_Vox_Sniff_Short", N + "Coyote_Vox_Yawn_Short", N + "Coyote_Foley_Shake_Short"),
               (N + "Coyote_Vox_Aggro_Howl", N + "Coyote_Vox_Bark_Single", N + "Coyote_Vox_Sniff_Short")),
    "bison": ((N + "Bison_Vox_Breath",),) * 2,
}
ATTACK = {"wolf": N + "Vox_Wolf_Attack_Bark", "coyote": N + "Coyote_Vox_Attack_Bark", "bear": N + "Vox_Bear_Attack_Growl",
          "albino": N + "Vox_Bear_Albino_Attack_Growl", "bobcat": N + "Bobcat_Vox_Attack", "cougar": N + "Cougar_Vox_Attack",
          "panther": N + "Cougar_BlackPanther_Vox_Attack", "elk": N + "Elk_Vox_Attack", "bighorn": N + "BigHorn_Vox_Attack",
          "snake": N + "Snake_Vox_Attack"}
KIN = {"DCR_AIAgent_Bear_Tier2": "DCR_AIAgent_Bear_Base"}                # READ all_DCR: BaseRecipe of the one is the other
OF_HORSES = {"horse": {"Pain": N + "Horse_Vox_Pain", "Death": N + "Horse_Vox_Death"},
             "mule": {"Pain": N + "Mule_Vox_Pain", "Death": N + "Mule_Vox_Death"}}
# Names without a number in the game's dictionary get one of ours while a helper names them (sound.MORE). A new name goes to
# the END: a number keeps its meaning for as long as a game runs. ANNOUNCING_NUMBERS.md: 21700 to 21799 are this file's.
FIRST_NUMBER, NUMBERS = 21700, 100
NAMES = tuple(dict.fromkeys([name for day, night in IDLE.values() for name in (*day, *night)] + list(ATTACK.values())
                            + [name for row in OF_HORSES.values() for name in row.values()]))

# --- the game's own script (ALTA_ANIMAL_VOICE_OWN) ---------------------------------------------------------------------------
CRITTER_AUDIO = 195                                      # DR_CritterAudioControl; Remote: 50 bits, 18 variables (script_state.json)
OUT_OF_COMBAT_LOOP = 12                                  # its variable, an asset (READ: the 13th of its Remote variables)
HAS_BODY_SCENE = 1 << 0                                  # READ state 0: "if BodyScene"
NOT_ALERT = 1 << 39                                      # READ state 33: "if !IsAlert && outOfCombatLoop"
LOOP_ON = 1 << 25 | 1 << 36 | 1 << 37 | NOT_ALERT         # READ: second Implement-in active; alive; not suppressed; not alert
CALM_AGAIN = 180                                         # OURS: so many frames calm before the idle voice comes back (3 s)
AGENT_HAS_VISUALS = 1 << 73 | 1 << 76                    # script 31, READ states 71, 74: "if BodyScene", carries ITF_I3PVisuals
# The idle loop each recipe names (READ all_DCR.txt, ITF_ICritterAudioControl.OutOfCombatLoop, with what it is built on).
# Only events with a number in the game's dictionary: the four rare ones and the snake have none and are left out.
_LOOPS = {
    "Bear_Vox_Passive_Idle": "Bear_Base Bear_Tier2 Bear_Tier3 Bear_Tier4 Bear_Tier5",
    "Bison_Vox_Passive_Idle": "Bison_Base Bison_Temp_PreyOnly Bison_Tier2 Bison_Tier3 Bison_Tier4 Bison_Tier5",
    "Boar_Vox_Passive_Idle": "Boar_Base Boar_Tier1 Boar_Tier2 Boar_Tier3 Boar_Tier4 Boar_Tier5",
    "Bobcat_Vox_Passive_Idle": "Bobcat_Base Bobcat_Tier1 Bobcat_Tier2 Bobcat_Tier3 Bobcat_Tier4 Bobcat_Tier5",
    "Cougar_Vox_Passive_Idle": "Cougar_Base Cougar_Tier3 Cougar_Tier4 Cougar_Tier5 Jaguar_Base Jaguar_Tier3 Jaguar_Tier4 Jaguar_Tier5",
    "Coyote_Vox_Passive_Idle": "Coyote_Base Coyote_Tier1 Coyote_Tier2 Coyote_Tier3 Coyote_Tier4 Coyote_Tier5 Coyote_Erin_HighHP",
    "Fox_Vox_Passive_Idle": "Fox_Base Fox_Grey_RegionalColorVariant Fox_Kit_RegionalColorVariant Fox_Red_RegionalColorVariant",
    "Wolf_Dire_Vox_Passive_Idle": "DireWolf_Feral_RareSpawn DireWolf_Tier3 DireWolf_Tier4 DireWolf_Tier5",
    "Wolf_Vox_Passive_Idle": "DireWolf_StaticSpawn Wolf_Base Wolf_StaticSpawn Wolf_Tier1 Wolf_Tier2 Wolf_Tier3 Wolf_Tier4 Wolf_Tier5",
}
LOOP_OF = {"DCR_AIAgent_" + short: N + event for event, shorts in _LOOPS.items() for short in shorts.split()}
# READ in the same place: the birds and the bat, with the word "birds". Without it they are not served: no solid.Mover says their
# scripts once more when they die (Throat does).
_BIRDS = {
    "Bat_Vox_Idle": "Bat Bat_POIPerch",
    "Condor_Vox_Idle": "Condor Condor_Kettle Condor_POIPerch Condor_Stationary",
    "Crow_Vox_Idle": "Crow Crow_FlockMember Crow_POIPerch Crow_Stationary Crow_Stationary_NoNest",
    "Eagle_Vox_Idle": "Eagle_Kettle Eagle_New Eagle_POIPerch_New Eagle_Stationary_New",
    "Hawk_Vox_Idle": "Hawk Hawk_Kettle Hawk_POIPerch Hawk_Stationary",
    "Seagull_Vox_Idle": "Gull Gull_FlockMember Gull_Kettle Gull_POIPerch Gull_Stationary",
    "Vulture_Vox_Idle": "Vulture Vulture_Kettle Vulture_POIPerch Vulture_Stationary",
}
BIRDS = {"DCR_AIAgent_" + short: N + event for event, shorts in _BIRDS.items() for short in shorts.split()}
SMALL = {"DCR_AIAgent_Rabbit_Base": N + "Rabbit_Vox_Idle", "DCR_AIAgent_Raccoon": N + "Raccoon_Vox_Idle"}      # READ: AliveLoop


# --- the settings ------------------------------------------------------------------------------------------------------------
def chosen(text: str | None = None) -> frozenset:
    """The parts of ALTA_ANIMAL_VOICE that are on. "1": all of them."""
    text = (switches.text(SWITCH) if text is None else text).strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return frozenset()
    if text in ("1", "on", "yes", "true", "all"):
        return frozenset(PARTS)
    return frozenset(word.strip() for word in text.split(",")) & frozenset(PARTS)      # joined() says what it does not know


def own(text: str | None = None) -> tuple:
    """The steps of ALTA_ANIMAL_VOICE_OWN that are on: () or the first one, two, three or all of STEPS."""
    text = (switches.text(OWN) if text is None else text).strip().lower()
    asked = [STEPS.index(word.strip()) for word in text.split(",") if word.strip() in STEPS]
    return STEPS[:max(asked) + 1] if asked else ()                                      # joined() says what it does not know


def more(text: str | None = None) -> frozenset:
    """The words beside the step; none of them without the loop itself."""
    text = (switches.text(OWN) if text is None else text).strip().lower()
    return frozenset(word.strip() for word in text.split(",")) & frozenset(MORE) if "loop" in own(text) else frozenset()


def _misspelt() -> None:
    asked = {word.strip() for word in switches.text(SWITCH).lower().split(",") if word.strip()}
    if asked - set(PARTS) - {"0", "off", "no", "false", "1", "on", "yes", "true", "all"}:
        log.warning("%s=%s: only 0, 1 or some of %s", SWITCH, switches.text(SWITCH), ", ".join(PARTS))
    step = switches.text(OWN).strip().lower()
    words = {word.strip() for word in step.split(",")} - {"", "0", "off", "no", "false"}
    if words and not words & set(STEPS):
        log.warning("%s=%s is none of %s: it stays off", OWN, step, ", ".join(STEPS))
    elif words - set(STEPS) - set(MORE) or words & set(MORE) and not more():
        log.warning("%s=%s: only one of %s, and beside loop or gone also %s", OWN, step, ", ".join(STEPS), ", ".join(MORE))


def _short(creature: dict) -> str:
    return creature["dcr"].rsplit("/", 1)[-1].partition(".")[0]


def family_of(creature: dict | None) -> str | None:
    short = _short(creature).lower() if creature else ""
    return next((family for word, family in FAMILIES if word in short), None)


# --- kin (HOOK: sound.of_creature and sound.struck, one line each) -------------------------------------------------------------
def of_kin(creature: dict, what: str) -> str | None:
    """The sound of a recipe that has no row of its own in data/sounds.json. None without "kin"."""
    if "kin" not in chosen():
        return None
    from . import sound
    short = _short(creature)
    if short in KIN:
        return sound.table()["creatures"].get(KIN[short], {}).get(what)
    return OF_HORSES.get(family_of(creature) or "", {}).get(what)


def beast(creature: dict | None) -> bool:
    """A horse or a mule is hit as an animal is. False without "kin": then it is as it was."""
    return creature is not None and "kin" in chosen() and family_of(creature) in OF_HORSES


# --- attack (HOOK: predators.Predators._strike, one line) ---------------------------------------------------------------------
def strike(world, thing) -> bool:
    """The kind's own attack sound. False: there is none or it is off, and the caller says what it said before."""
    if "attack" not in chosen():
        return False
    try:
        from . import animals, sound, spawns
        name = ATTACK.get(family_of(animals.creature_of(spawns.RECIPES[thing.key])) or "")
        if name is None:
            return False
        x, y, z = thing.place
        return sound.play(world, name, (x, y, z + MOUTH))
    except Exception as ex:  # noqa: BLE001 - a sound must never stop a fight
        log.error("[VOICE] an attack could not be told: %s: %s", type(ex).__name__, ex)
        return False


# --- idle and alert -------------------------------------------------------------------------------------------------------------
class Voices:
    """The animals round the player of one join. Made by joined(); looks every LOOK seconds for as long as that join lasts."""

    def __init__(self, server, parts: frozenset, rng: random.Random | None = None) -> None:
        self.server, self.world, self.parts, self.rng = server, server.world, parts, rng or random.Random()
        self.idle_told = self.alert_told = 0             # idle_told: those that came by themselves
        self.asked_told = 0                              # and those of /voices now, counted apart
        self.next_idle = self.world.clock + self.rng.uniform(*IDLE_GAP)
        self.next_alert, self.loud_at, self.asked_at = 0.0, -QUIET, -ASKED_GAP
        self._called: dict[int, float] = {}              # entity -> when it called last (idle)
        self._alerted: dict[int, float] = {}
        self._phase: dict[int, str] = {}                 # entity -> what it was doing at the last look
        self.last = ""                                   # the last call, for /voices

    def _alarm(self, kind: str, place, number) -> None:
        """A shot or a hit (combat.on_alarm, through _listen: one listener for each Combat, whatever the number of joins)."""
        self.loud_at = self.world.clock

    def near(self, within: float) -> list:
        """[(how far, thing, creature, mover)] of the living animals within reach, the nearest first."""
        from . import animals, spawns
        player, out = self.world.player, []
        if player is None:
            return out
        for thing in list(self.world.things.values()):
            if thing.kind != "animal" or math.dist(thing.place, player.position) > within:
                continue
            mover = getattr(thing.entity, "animal", None)
            if (mover is not None and mover.dead) or (thing.health is not None and thing.health <= 0):
                continue
            creature = mover.creature if mover is not None else animals.creature_of(spawns.RECIPES[thing.key])
            if creature is not None:
                out.append((math.dist(thing.place, player.position), thing, creature, mover))
        out.sort(key=lambda row: (row[0], row[1].number))
        return out

    @staticmethod
    def _doing(mover) -> str:
        return getattr(getattr(mover, "mind", None), "phase", "calm") or "calm"

    def night(self) -> bool:
        from . import daynight, habitat
        return daynight.sun_phase(daynight.hour_of(habitat.now(self.world))[0]) == 2

    def look(self) -> None:
        from . import animals, sound
        world, now = self.world, self.world.clock
        if world.player is None or not sound.on() or animals.own_time.since is not None:       # nobody there; /freezeai
            return
        those = self.near(HEAR_ALERT)
        was, self._phase = self._phase, {thing.number: self._doing(mover) for _, thing, _, mover in those}
        if "alert" in self.parts:
            for far, thing, creature, mover in those:
                if self._phase[thing.number] != "alert" or was.get(thing.number) != "calm":
                    continue
                if now < self.next_alert or now - self._alerted.get(thing.number, -ALERT_AGAIN) < ALERT_AGAIN:
                    continue
                name = sound.of_creature(world, thing, "AlertStart")
                if name and self._say(thing, name):
                    self.alert_told += 1
                    self.next_alert, self._alerted[thing.number] = now + ALERT_GAP, now
        if "idle" in self.parts and now >= self.next_idle:
            self.next_idle = now + self.rng.uniform(*IDLE_GAP)
            if now - self.loud_at >= QUIET and all(doing == "calm" for doing in self._phase.values()):
                self.idle(those, now)

    def callers(self, those, now: float) -> list:
        """Who may make an idle sound now: [(thing, its sounds)]."""
        loops, night, out = "loop" in own(), self.night(), []
        for far, thing, creature, mover in those:
            names = IDLE.get(family_of(creature) or "")
            if names is None or far > HEAR_IDLE or now - self._called.get(thing.number, -SAME_ANIMAL) < SAME_ANIMAL:
                continue
            if loops and has_loop(thing.entity):
                continue                                 # the game holds its own idle voice on
            out.append((thing, names[1] if night else names[0]))
        return out

    def idle(self, those, now: float, anyway: bool = False) -> str | None:
        """One idle call. By itself: one of the NEAREST callers. `anyway` (/voices now): THE nearest, also when it has just
        called; it is counted apart, and the next call that comes by itself is a whole IDLE_GAP away from it."""
        can = self.callers(those, now if not anyway else now + SAME_ANIMAL)
        if not can:
            return None
        thing, names = can[0] if anyway else self.rng.choice(can[:NEAREST])
        name = self.rng.choice(names)
        if not self._say(thing, name):
            return None
        if anyway:
            self.asked_told += 1
            self.asked_at, self.next_idle = now, max(self.next_idle, now + self.rng.uniform(*IDLE_GAP))
        else:
            self.idle_told += 1
        self._called[thing.number] = now
        return name

    def _say(self, thing, name: str) -> bool:
        from . import sound
        x, y, z = thing.place
        if not sound.play(self.world, name, (x, y, z + MOUTH)):
            return False
        self.last = f"{thing.key} (entity {thing.number}): {name.removeprefix(N)}"
        log.info("[VOICE] %s", self.last)
        return True


def joined(server) -> Voices | None:
    """For ds/server.py, by name, at every join. Nothing is made, planned or named without ALTA_ANIMAL_VOICE."""
    parts = chosen()
    server.animal_voice = None
    _misspelt()
    if not parts:
        return None
    from . import sound
    sound.MORE.update({name: FIRST_NUMBER + n for n, name in enumerate(NAMES)})
    world = server.world
    made = server.animal_voice = Voices(server, parts)
    _listen(server)
    things = world.things
    log.info("[VOICE] animal voices: %s%s", ", ".join(p for p in PARTS if p in parts),
             "" if sound.on() else " (ALTA_SOUNDS is off: nothing is played)")

    def look() -> None:
        if world.things is not things or server.animal_voice is not made:                      # that join is over
            return
        world.at(world.clock + LOOK, look)
        try:
            made.look()
        except Exception as ex:  # noqa: BLE001 - the animals live on without a voice
            log.error("[VOICE] a look failed: %s: %s", type(ex).__name__, ex)
    if parts & {"idle", "alert"}:
        world.at(world.clock + LOOK, look)
    return made


_HEARD = weakref.WeakKeyDictionary()                     # Combat -> [the server whose voices hear its shots and hits]


def _listen(server) -> None:
    """The voices hear every shot and hit (QUIET). ONE listener for each Combat: in a kept world (ALTA_WORLD_START) the Combat
    lives on from join to join, and a listener can not be taken off it again. It tells the Voices of the newest join."""
    combat = getattr(server, "combat", None)
    if combat is None or not hasattr(combat, "on_alarm"):
        return
    whose = _HEARD.get(combat)
    if whose is not None:
        whose[0] = weakref.ref(server)
        return
    whose = _HEARD[combat] = [weakref.ref(server)]

    def heard(kind: str, place, number) -> None:
        made = getattr(whose[0](), "animal_voice", None)
        if made is not None:
            made._alarm(kind, place, number)
    combat.on_alarm(heard)


# --- the game's own script on the animal (HOOK: spawns.script_data and solid.Mover.due, one line each) -------------------------------
def loop_of(creature: dict | None) -> int | None:
    """The number of the idle loop this animal's recipe names; None: it has none, or the game's dictionary has no number for it."""
    short, words = _short(creature) if creature else "", more()
    name = (LOOP_OF.get(short) or (BIRDS.get(short) if "birds" in words else None)
            or (SMALL.get(short) if "small" in words else None))
    if name is None:
        return None
    from . import sound, weapons
    path = sound.table()["names"].get(name)
    return weapons.asset_number(path) if path else None


def add_scripts(instances: list, recipe, mode: int) -> None:
    """After solid.add_scripts: an animal with a mover gets script 195 with its idle loop, and a bird with the word for it.
    Nothing without the switch."""
    steps = own()
    if not steps or not instances:
        return
    from . import animals, solid
    from . import producer as P
    from .inventory import AssetRef
    if (mode != P.DS_SYNC_REMOTE or instances[0]["script"] != animals.AGENT
            or any(inst["script"] == CRITTER_AUDIO for inst in instances)):
        return
    creature = animals.creature_of(recipe)
    if creature is None or _short(creature) not in BIRDS and not any(inst["script"] == solid.ANIMAL_MOVER for inst in instances):
        return
    loop = loop_of(creature)
    if loop is None:
        return
    bits = HAS_BODY_SCENE | (LOOP_ON if "loop" in steps else 0)
    if solid._append(instances, CRITTER_AUDIO, bits, {OUT_OF_COMBAT_LOOP: AssetRef(loop)}, mode) and "body" in steps:
        solid._switch(instances, 0, on=AGENT_HAS_VISUALS)


def has_loop(entity) -> bool:
    """The game has this animal's idle voice (it was sent with script 195 and the loop's bits), also while it is alarmed."""
    mover = getattr(entity, "mover", None) or getattr(entity, "throat", None)
    return mover is not None and any(inst["script"] == CRITTER_AUDIO and inst["state"].get("branch_value", 0) & LOOP_ON
                                     for inst in mover.instances)


class Throat:
    """What solid.Mover does for the voice of a four-legged animal, for a bird: its scripts go out once more when it means to fly
    off or dies. Asked in the same places of spawns.build_entity."""

    def __init__(self, entity, instances: list) -> None:
        self.entity, self.instances = entity, instances
        self.off = self._turned = False
        self._told: int | None = None                    # the frame of the message that said the newest

    def due(self, frame: int) -> bool:
        from . import solid
        if not self.off and solid.lies_dead(self.entity):
            falls_silent(self.instances)
            self.off, self._told = True, None
        elif not self.off:
            mood(self, frame)
        return (self.off or self._turned) and self._told in (None, frame)

    def again(self) -> None:
        self._turned, self._told = True, None

    def note(self, frame: int) -> None:
        if self.off or self._turned:
            self._told = frame

    def lost(self) -> None:
        self._told = None


def throat_of(entity, instances: list) -> Throat | None:
    """HOOK: spawns.build_entity, for one without a solid.Mover. `instances`: the list its messages are made from."""
    return Throat(entity, instances) if any(inst["script"] == CRITTER_AUDIO for inst in instances) else None


def _uneasy(mover) -> bool:
    """Its idle voice is silent now: it is not calm, or it is a bird that has made up its mind to fly off (or does)."""
    animal = getattr(mover.entity, "animal", None)
    return Voices._doing(animal) != "calm" or getattr(animal, "flight", None) is not None


def mood(mover, frame: int) -> None:
    """HOOK: solid.Mover.due and Throat.due, for one who lives. The idle voice of an animal that is not calm stops, as in the game;
    that of a rabbit and a raccoon does not (READ: AliveLoop)."""
    at = mover.__dict__.get("voice_at")
    if at is None:                                       # looked for once: only an animal sent with the loop has one
        at = mover.voice_at = next((n for n, inst in enumerate(mover.instances) if inst["script"] == CRITTER_AUDIO
                                    and inst["state"].get("branch_value", 0) & LOOP_ON), -1)
        creature = getattr(getattr(mover.entity, "animal", None), "creature", None)
        if creature and _short(creature) in SMALL:
            at = mover.voice_at = -1
        mover.alarmed_at = -CALM_AGAIN
    if at < 0:
        return
    from . import solid
    on = bool(mover.instances[at]["state"]["branch_value"] & NOT_ALERT)
    if _uneasy(mover):
        mover.alarmed_at = frame
        if on:
            solid._switch(mover.instances, at, off=NOT_ALERT)
            mover.again()
    elif not on and frame - mover.alarmed_at >= CALM_AGAIN:
        solid._switch(mover.instances, at, on=NOT_ALERT)
        mover.again()


def falls_silent(instances: list) -> None:
    """It died (solid.Mover.due, which sends the scripts once more): the game stops holding its idle loop on.
    With "gone" the script itself goes, when it is the last of the list (add_scripts puts it there): no other changes its place."""
    from . import solid
    if "gone" in own() and instances and instances[-1]["script"] == CRITTER_AUDIO:
        del instances[-1]
        return
    for at, inst in enumerate(instances):
        if inst["script"] == CRITTER_AUDIO and inst["state"].get("branch_value", 0) & LOOP_ON:
            solid._switch(instances, at, off=LOOP_ON)


# --- /voices ---------------------------------------------------------------------------------------------------------------------
WORLD = ("The world's own sound is the game's: the bed of the area, trees, grass, insects, frogs, rivers and the shore are placed in "
         "the map and play without the server; rain, thunder, wind, dust and snow follow the weather the server sends "
         "(ALTA_WEATHER_SEND with ALTA_PLAYER_AUDIO); the music follows the time of day (ALTA_MUSIC, ALTA_DAYNIGHT).")


def answer(server, rest: str) -> str:
    """/voices: what is on and who is near; /voices now: the nearest animal that has an idle sound makes one (not more
    often than once in ASKED_GAP seconds: five typed at once are one call, not five)."""
    from . import sound
    made = getattr(server, "animal_voice", None)
    parts, steps = chosen(), own()
    if made is None or server.world.player is None:
        return ("Animal voices are off (ALTA_ANIMAL_VOICE). " if not parts else "Animal voices begin with the next join. ") + WORLD
    if not sound.on():
        return "Animal voices need ALTA_SOUNDS=1. " + WORLD
    those = made.near(HEAR_ALERT)
    word = rest.strip().lower()
    if word == "now":
        if server.world.clock - made.asked_at < ASKED_GAP:
            return "Not done: one was asked to call this very moment. Once in %g s at most." % ASKED_GAP
        name = made.idle(those, server.world.clock, anyway=True)
        if name is None:
            return "Not done: no living animal with an idle sound that ends is within %.0f m." % (HEAR_IDLE / 100)
        return "Told: " + made.last
    if word:
        return "Not done: /voices or /voices now."
    kinds: dict = {}
    for far, thing, creature, mover in those:
        kinds.setdefault(thing.key, []).append(far)
    near = ", ".join(f"{len(fars)} {key} from {min(fars) / 100:.0f} m" for key, fars in sorted(kinds.items(), key=lambda kv: min(kv[1]))[:6])
    return ("Animal voices: %s%s. Near you: %s. Idle calls %d by themselves and %d asked for, alert calls %d%s. " % (
        ", ".join(p for p in PARTS if p in parts), f"; the game's own script: {', '.join([steps[-1], *(w for w in MORE if w in more())])}" if steps else "",
        near or "no animal", made.idle_told, made.asked_told, made.alert_told, f"; last: {made.last}" if made.last else "")) + WORLD
