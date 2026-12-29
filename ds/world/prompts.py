"""The button that shows on a thing one can use: a dot, a line to its name and "[F] Harvest" (ALTA_PROMPTS=1, off without it).

How the game does it (READ, emulator_out/swarm4/game-side/reader/out): the script 292 DR_PlayerBody_Interact on the player's body has a
part that the game runs by itself (state 59, branch bit 60). It looks 200 units far and 15 degrees round the middle of the
picture, from the head, for things that offer ITF_IInteractable, and draws the dot, the name and the key's word at the first one.
A thing offers it with the script 10 DR_IInteractableDefault, and has its name from the script 6 DR_Component_WorldObject. This
server sent none of the three; that is why no button was ever there. The game draws, the server only says what can be used.

The word beside the key comes from bit 26 of script 10, and the game takes that bit in Simulated mode only (MEASURED: its mask for
Remote is the bits 0 to 9 and 20; SEEN run 023817: dot and name, no "[F] Open"). Simulated is a matter of the whole entity, and an
animal or a shopkeeper in Simulated mode would think for itself in the game. So the button is an entity of its own (9280 to 9319):
the two scripts and a box to be found by, no body, at the place of the dot. There is only one at a time, at the thing that F is for: what the game shows and
what the server acts on cannot differ.

What is here:
  KINDS          the table: kind -> the word, how long the key is held, how the key is handed on. Another module that has a new thing
                 one can use adds a row, or calls show(world, number, "kind", name=...) for one thing; hide(world, number) takes it off.
  dress(spawn)   every thing that comes into the world (sim.add_thing) is given its kind; nothing more is sent for it
  Sign           the one entity with the button
  Aim            one choice for all: of what has a button, the one nearest to the middle of the picture within reach. While the
                 server reads an input, skips(world, number) is true for every OTHER thing: the modules that own the things ask it in
                 their "nearest", so F goes to the thing that shows the button. With nothing in the middle they choose as before.
                 The game's own stones, branches and plants show their button by themselves once 292 is there (SEEN run 035528);
                 they are in the same choice as ("own", foliage.Thing), and gathering.py takes the very one.
                 A tap is enough, as in the game: DR_PlayerBody_Interact latches the key (READ, "to handle duration-interacts that you
                 don't have to hold"), and the thing goes on by itself for its own seconds. It is broken off by a hit, by Escape and by
                 looking or walking away (READ, its states 17, 23, 43 and action 98). ALTA_HOLD_COUNTS=1 does that (_goes_on, and
                 hold_bar.py for what is over in a moment). ALTA_F_HOLD=1 alone is the strict way, in which 12 taps were lost.
                 ONE PRESS, ONE THING (28 December 2026). What had the button a moment ago keeps it for KEPT seconds while it is
                 still where the game's own press finds it (_kept), so a press just after the head was reckoned anew is not lost.
                 A press with no button shown looks once more, as wide as the game's own press does, and a little farther
                 (pressed_at, PRESS_FAR): the thing he looks at is the one the press is for, with its button and its seconds,
                 where every module took its own "nearest" before (the wrong sack and the body searched at once, the owner's
                 play of 28 December). Only a thing whose own part takes an F from there (_takes, Kind.takes), and never while F has
                 work of its own: in the saddle, with a log in the arms, with a sled on the rope (_busy).
                 While the key is down that thing stays as the game keeps it (_found). meant(world) names
                 the thing he looks at from still farther: such a press was not for a plant (gathering._f_unread, jobs._faced).

ALTA_SLED_BUTTON=1 a log sled, small or big, has its button from where its F is heard: 3.55 m on the map from the feet (timber.nearby_sled),
                 looked at within 15 degrees. Off: within 2 m of the head, as every thing; that is inside the big sled. The button's entity then
                 stands on the line from the head to the sled, 1.7 m from the head, for the game itself looks no farther than 2 m for it. Nothing
                 new is sent: the same entity at another place. NOT SEEN in a game: whether the game draws it there has to be looked at.

A dead animal gets its button when it dies ("carcass"). Data: data/prompt_names.json (the
game's own name texts) and data/prompt_sockets.json (where the dot sits on a mesh), made by emulator_out/swarm5/prompts/*.py."""
from __future__ import annotations

import json
import logging
import math
import os
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.prompts")

BODY, THING, NAME = 292, 10, 6                           # the three scripts
LOOKS_FOR_IT = 1 << 60                                   # 292: state 59
RANGE, ANGLE = {10: 135.0}, {11: 15.0}                   # 292: InteractRange, InteractSearchAngle (READ: its defaults)
BITS = 1 << 4 | 1 << 8 | 1 << 10 | 1 << 20 | 1 << 26     # 10: states 1, 3 (GS_Interact sits at a mesh's socket), 7, 22 (offers), 28 (F)
UI_INTERACT = 20                                         # the text "UI_Interact" in the game's dictionary
SOCKET_MESH = 1383                                       # any mesh whose UI_Interact is next to its middle (5 units)
SPOT = 3471                                              # DR_StaticSpawnPoint: a fixed box and nothing else. Something without
                                                         # bounds is not found by the game's search (SEEN runs 025330, 025543)
VARIANT = {"recipe": "arrow", "mode": 2, "socket": True, "spot": SPOT}  # what a test run can change (view_test: /sign)
NAMED = 7                                                # 6: its three bits
INFO, INFO_MEMBERS = 773, 3                              # 6: member 0 is a WorldObjectInfo, whose member 0 is the name
SIGNS = range(9280, 9320)                                # the button's entity; every new one takes the next number
HEAD, CROUCHED = 160.0, 50.0                          # the eye above the feet, standing; how much lower crouching (combat.py)
BEFORE = 60.0                                            # OURS, see Sign.before
F, Z = 25, 26                                            # IA_Interact, IA_AlternateInteract
REACH, CONE = 200.0, 15.0                                # READ, from the head
STAYS, LATCHED, ESCAPE = 300.0, 0.1, 31                  # READ: so far away what was begun goes on; so long after its end the key stays down; IA_Cancel
SLACK, WIDER = 0.0, 0.0                                  # the game asks the same of the button itself
PRESS_WIDER = 15.0                                       # READ (292 states 4 and 23, "InteractSearchAngle + 15"): the game's own search at a
#                                                          press is 15 degrees wider than the one that draws the button (its part's states 27, 41)
KEPT = 0.2                                               # seconds what had the button keeps it. OURS; the number is the game's for a thing its
#                                                          press found and the next search does not find (READ 292 states 56, 57: "Wait State 0.2")
PRESS_FAR = 300.0                                        # OURS: so far from the head a press finds the thing he looks straight at. The game's own
#                                                          press looks 200 far (READ 292 state 4); here the head is only reckoned, and of the 45 boxes
#                                                          he opened on 28 December 15 had no button at the press: the chests among them were
#                                                          211 to 257 units from the reckoned head and 5 to 13 degrees aside (MEASURED, events.txt
#                                                          with body_track.jsonl). 300 is what the game allows a thing that was found (STAYS)
MEANT = 500.0                                            # OURS: so far from the head a thing he looks at is what his F was meant for (meant)
SLED_BUTTON = "ALTA_SLED_BUTTON"                         # a log sled's button from where its F is heard (Kind.heard). NOT SEEN in a game
SEEN_AT = 170.0                                          # OURS, with that switch: so near the head the button's entity stands then. The game
#                                                          itself looks 200 far for it (READ), and the head is reckoned up to 30 off (MEASURED)
FIRST_NUMBER, LAST_NUMBER = 13450, 13499                 # texts without a number of the game's are announced with these
DATA = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Kind:
    word: tuple                                          # (table, key) of the word beside the key
    hold: float = 0.0                                    # seconds F has to be held before the server hears of it
    name: tuple | None = None                            # (table, key) when the thing has no name of its own
    press: int = F                                       # the button the server's modules know for it
    dot: tuple = (0.0, 0.0, 30.0)                        # where the dot sits when its own mesh has no place for it
    needs: float = 0.0                                   # the holding is counted by the module itself (skinning): seconds, to read
    heard: float = 0.0                                   # ALTA_SLED_BUTTON: its own module hears F from so far, feet to its place on the map
    takes: tuple | None = None                           # (units on the map, units up or down) from which its own module takes F: Aim._takes.
    #                                                      None: not known here, so a press finds it only as far as the game's own does (REACH)


GAME, CONTENT = "GameUI", "Content"
LOW, CHEST = (0.0, 0.0, 10.0), (0.0, 0.0, 140.0)          # CHEST: SEEN on the shopkeeper, run 023817
SITS = (0.0, 0.0, 70.0)                                   # one who sits, his chest. MEASURED in his clip: seat 55, chest 80, head 112
SADDLE, LOWER = (-10.0, 0.0, 165.0), (-10.0, 0.0, 145.0)  # SEEN, the horse of run 023018
FRONT = (350.0, 300.0)                                   # Kind.takes, each READ in the module: trade.in_front with the reach of shops.py, placing.py, storage.py,
#                                                          salvage.py, jobs.py, stagecoach.py; horse_window.py


KINDS: dict[str, Kind] = {                               # words and seconds: READ in each thing's own script
    "pick": Kind((CONTENT, "ResourceNode_Gatherable_Base.InteractPrompt"), 0.3, dot=LOW, takes=(250.0, 300.0)),  # Harvest
    "chest": Kind((GAME, "DR_LootContainer.InteractPrompt"), 0.25),                                           # Open
    "sack": Kind((GAME, "DR_DropStorage.InteractPrompt"), 0.0, (CONTENT, "DR_DropStorage.DroppedItems")),        # Open
    "body": Kind((GAME, "DR_Component_Lootable.InteractPrompt"), 0.5, (CONTENT, "DR_DropStorage.DroppedItems")), # Loot
    "carcass": Kind((GAME, "DR_AIDeath.InteractPrompt"), 0.0, dot=(0.0, 25.0, 20.0), needs=5.0, takes=(250.0, 300.0)),  # Skin
    "vendor": Kind((GAME, "DR_Component_Vendor.InteractPrompt"), 0.0, (GAME, "General.GeneralStore"), dot=CHEST, takes=FRONT),
    "seated": Kind((GAME, "DR_Component_Vendor.InteractPrompt"), 0.0, (GAME, "General.GeneralStore"), dot=SITS, takes=FRONT),  # the same words
    "mailbox": Kind((GAME, "DR_Component_Mailbox.InteractPrompt"), 0.0, (CONTENT, "Mailbox.Name"), takes=(300.0, 300.0)),  # Access mail
    "station": Kind((GAME, "DR_Component_CraftingStation.InteractPrompt"), takes=FRONT),  # Craft
    "fire": Kind((GAME, "DR_Component_AutoCrafter.InteractPrompt"), takes=FRONT),  # Craft
    "storage": Kind((GAME, "DR_StorageBox.InteractPrompt"), takes=FRONT),  # Open
    "jobs": Kind((GAME, "DR_Component_JobGiver.InteractPrompt"), 0.0, (CONTENT, "WorldJobGiver.Name"), dot=CHEST, takes=FRONT),
    "board": Kind((GAME, "DR_Component_JobGiver.InteractPrompt"), 0.0, (CONTENT, "WorldJobGiver.Name"), dot=(0.0, 0.0, 0.0), takes=FRONT),  # job_board.py: its middle
    "coach": Kind((GAME, "DR_Stagecoach.InteractPrompt"), 0.0, (CONTENT, "Stagecoach_Ranch.Name"), dot=CHEST, takes=FRONT),  # stagecoach.py
    "log": Kind((GAME, "DR_Component_Carriable.InteractPrompt"), 0.0, (CONTENT, "Log.Name"), dot=(0.0, 0.0, 70.0), takes=(290.0, 230.0)),
    "sled": Kind((GAME, "DR_LogSled.InteractPrompt"), 0.0, (CONTENT, "LogSled.Name"), heard=355.0, takes=(355.0, 230.0)),  # Interact; 355: timber.nearby_sled
    "horse": Kind((GAME, "DR_Horse_Neutral.InteractPrompt"), 0.0, (CONTENT, "DR_HorsePanel.Title"), dot=SADDLE, takes=FRONT),  # Inspect
    "mule": Kind((GAME, "DR_Horse_Neutral.InteractPrompt"), 0.0, (CONTENT, "DR_Horse.DefaultName.Mule"), dot=LOWER, takes=FRONT),  # Inspect
    "own_horse": Kind((GAME, "DR_Horse.InteractPrompt.Mount"), 0.0, (CONTENT, "DR_HorsePanel.Title"), Z, dot=SADDLE, takes=(300.0, 300.0)),  # Mount
    "own_mule": Kind((GAME, "DR_Horse.InteractPrompt.Mount"), 0.0, (CONTENT, "DR_Horse.DefaultName.Mule"), Z, dot=LOWER, takes=(300.0, 300.0)),
    # rest.py, only with ALTA_BED_PROMPT. READ DR_Bed states 16 and 11: Duration 0 at a bed that is nobody's, 2 at one's own
    "bed_claim": Kind((GAME, "DR_Bed.InteractPrompt.ClaimBed"), 0.0, dot=(0.0, 0.0, 60.0)),                   # Claim Bed
    "bed_sleep": Kind((GAME, "DR_Bed.InteractPrompt.Sleep"), 0.0, dot=(0.0, 0.0, 60.0), needs=2.0),            # Sleep
}
SHOPS = {"stables": (CONTENT, "Building_Stables.Name"), "wandering_vendor": (CONTENT, "WorldEvent_WanderingVendor.Name"),
         "fishing_store": (CONTENT, "FishingVendor.FullName"),
         "prospector": (CONTENT, "General.TheProspector"), "black_market": (CONTENT, "BlackMarket")}      # any other: "General Store",
#                                                          also at an outpost's gun or food store: the game has no text for those
ANIMALS = {"bear": "Bear_Tier2", "bison": "Bison_Base", "boar": "Boar_Base", "cougar": "Cougar_Base", "coyote": "Coyote_Base",
           "deer": "Deer_Base", "stag": "Deer_Base", "doe": "Deer_Base", "elk": "Elk_Base", "rabbit": "Rabbit_Base", "vulture": "Vulture",
           "wolf": "Wolf_Base", "antelope": "Antelope_Base", "big_horn": "BigHorn_Base", "bobcat": "Bobcat_Base", "fox": "Fox_Base",
           "raccoon": "Raccoon", "tortoise": "Tortoise", "crow": "Crow", "gull": "Gull", "hawk": "Hawk", "condor": "Condor", "bat": "Bat"}
UNNAMED = ("eagle", "jaguar", "panther", "snake")                            # can be skinned too; the game's dictionary has no name text for them


def on() -> bool:
    return switches.on("ALTA_PROMPTS", other=True)


def hold_of(kind: str) -> float:
    """Seconds F has to be down before the server hears of it: none, unless ALTA_F_HOLD asks for the game's own times."""
    return KINDS[kind].hold if switches.on("ALTA_F_HOLD") or switches.on("ALTA_HOLD_COUNTS") else 0.0      # the second: hold_bar.py


@lru_cache(None)
def _file(name: str) -> dict:
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex:
        log.warning("[PROMPT] %s is not there (%s)", name, type(ex).__name__)
        return {}


# --- texts ----------------------------------------------------------------------------------------------------
def number(text: str) -> int | None:
    """The number of one of the game's texts keys: its own, else one that is announced from the next message on."""
    from . import producer
    from .body_anim import dictionary_number
    if text != CONTENT:                                  # number 0 was never sent by anybody: announced instead
        own = dictionary_number(text)
        if own is not None:
            return own
    for n in range(FIRST_NUMBER, LAST_NUMBER + 1):
        if producer.ANNOUNCED.setdefault(n, text) == text:
            return n
    log.warning("[PROMPT] no number left for %s", text)
    return None


def text(pair):
    """(table, key) as a value for a script; None when it cannot be said."""
    from .challenge_window import GameText
    table, key = number(pair[0]), number(pair[1])
    return None if table is None or key is None else GameText(table, key)


# --- which kind a thing is ------------------------------------------------------------------------------------
def _mesh(instances: list) -> tuple[int | None, int | None]:
    """(the mesh, the painted one) that the scripts 36 or 468 of a thing draw."""
    from . import loot
    from .placing import PAINTED
    for inst in instances:
        if inst["script"] in (loot.PLACEABLE, loot.CHEST_LOOKS):
            values = getattr((inst["state"].get("var_values") or {}).get(loot.PLACED_MESH), "values", {})
            return getattr(values.get(0), "netid", None) or None, getattr(values.get(PAINTED), "netid", None)
    return None, None


@lru_cache(None)
def _picks() -> dict:
    from . import beach
    names = {"DebrisPile": "DebrisPile", "DebrisPile_B": "DebrisPile", "DebrisPile_C": "DebrisPile"}
    return {row[0]: (CONTENT, f"ResourceNode_{names.get(kind, kind)}.Name") for kind, row in beach.KINDS.items()}


@lru_cache(None)
def _placed() -> dict:
    """mesh, or ("painted", mesh) -> (kind, name) of the things a player puts up, when F does something with them."""
    from . import storage, timber
    from .trade import data, name_of
    out = {}
    for key, row in data()["placed"].items():
        kind = ("sled" if key == timber.SLED else "storage" if key in storage.BOXES or key in storage.REMOTE
                else "fire" if row.get("station") == "campfire" else "station" if row.get("station") else None)
        if kind:
            for at in (row.get("mesh"), ("painted", row.get("painted"))):
                if at not in (None, ("painted", None)):
                    out.setdefault(at, (kind, _file("prompt_names.json").get(name_of(key))))
    return out


def kind_of(spawn, recipe) -> tuple | None:
    """(kind, name or None, mesh or None) of a thing that is about to come into the world."""
    from . import animals, loot, mail_window, people, timber
    if people.kind_of(spawn.recipe) == "vendor":
        from .shops import SHOP_OF, people_name
        who = people_name(spawn.recipe)
        # Salvador Rojas sits. At 140 the dot was over his head, 20 degrees beside the look of who looks at him: no button (the owner's note 43)
        return "seated" if who == "vendor_wandering" else "vendor", SHOPS.get(SHOP_OF.get(who)), None
    asset = recipe.dcr.rsplit(".", 1)[-1]
    if asset in ("DCR_Horse", "DCR_NPCHorse", "DCR_PlayerHorse"):
        return "horse", None, None
    if asset == "DCR_Mule":
        return "mule", None, None
    if asset == "DCR_WorldJobGiver":
        return "jobs", None, None
    if recipe.kind == "animal":
        creature = animals.creature_of(recipe) or {}
        words = f"{spawn.recipe} {creature.get('name') or ''}".lower()
        name = next((ANIMALS[w] for w in ANIMALS if w in words), None)
        if name is None and any(w in words for w in UNNAMED):
            return "carcass", None, None
        return ("carcass", (CONTENT, f"AIAgent_{name}.Name"), None) if name else None
    mesh, painted = _mesh(spawn.ds["instances"])
    if mesh in _picks():
        return "pick", _picks()[mesh], mesh
    if mesh == loot.BAG_MESH:
        return "sack", None, None
    if mesh == mail_window.MAILBOX_MESH:
        return "mailbox", None, mesh
    if mesh == timber.LOG:
        return "log", None, None
    chest = next((row for row in loot.boxes().values() if row["guid"] == recipe.guid), None)
    if chest is not None:
        return "chest", _file("prompt_names.json").get(chest["name"]), mesh
    at = mesh if mesh in _placed() else ("painted", painted)
    if at in _placed():
        return (*_placed()[at], mesh)
    return None


# --- what a thing is told apart by ----------------------------------------------------------------------------
def dress(spawn):
    """The spawn with its kind noted, or the same one when it is nothing one can use. Never raises."""
    if not on() or not spawn.ds or not spawn.ds["instances"]:
        return spawn
    try:
        from . import spawns
        found = kind_of(spawn, spawns.RECIPES[spawn.recipe])
        return replace(spawn, ds=dict(spawn.ds, prompt=found)) if found else spawn
    except Exception:  # noqa: BLE001 - a thing without a button is better than none
        log.exception("[PROMPT] %s has no button", spawn.recipe)
        return spawn


class Shown:
    """The button of one thing in the world (entity.prompt)."""

    def __init__(self, entity, kind: str, name=None, mesh: int | None = None) -> None:
        self.entity, self.kind, self.name, self.mesh = entity, kind, name, mesh
        self._live = None if kind == "carcass" else True
        self.version = 0
        self.face = None                                 # a big flat thing (doors.py): (eye, ahead) -> where the look meets it, or None
        self.met: tuple | None = None                    # that place, while the look meets it and the dot is too far aside

    @property
    def live(self) -> bool:
        if self._live is None:                           # an animal: when it is dead
            from .solid import lies_dead
            return bool(lies_dead(self.entity))
        return self._live

    @property
    def dot(self) -> tuple:
        """Where the dot is, in the thing's own axes."""
        return tuple(_file("prompt_sockets.json").get(str(self.mesh)) or KINDS[self.kind].dot)

    def place(self) -> tuple:
        """Where the dot is in the world."""
        if self.met is not None:
            return self.met
        x, y, z = self.entity.position
        turn = math.radians((self.entity.rotation or (0.0, 0.0, 0.0))[1])
        a, b, up = self.dot
        if self.kind == "log":                           # it lies: its own upward axis is level
            a, up = up, 0.0
        return x + a * math.cos(turn) - b * math.sin(turn), y + a * math.sin(turn) + b * math.cos(turn), z + up

    def set(self, live: bool | None = None, kind: str | None = None, name=None) -> None:
        self._live = self._live if live is None else live
        self.kind, self.name = kind or self.kind, name or self.name
        self.version += 1


def of(entity, ds: dict) -> Shown | None:
    """The button of an entity that is being built (spawns.build_entity); None when it has none."""
    return Shown(entity, *ds["prompt"]) if ds.get("prompt") else None


def shown(world, number: int) -> Shown | None:
    thing = getattr(world, "things", {}).get(number)
    return getattr(getattr(thing, "entity", None), "prompt", None)


def show(world, number: int, kind: str | None = None, name=None) -> None:
    """For the other modules: this thing has a button now, of this kind (a key of KINDS). `name`: (table, key) of a text."""
    button = shown(world, number)
    if button is not None:
        button.set(True, kind, name)
    elif on() and kind in KINDS and number in world.things:      # a thing sent without script data (the bought animal)
        entity = world.things[number].entity
        entity.prompt = Shown(entity, kind, name)


def hide(world, number: int) -> None:
    button = shown(world, number)
    if button is not None:
        button.set(False)


# --- the player's body ----------------------------------------------------------------------------------------
def body_scripts(extra: str) -> str:
    """The body's list of scripts with 292 at its end. HOOK: ds/server.py, where weapons.body_scripts is called."""
    if not on() or not extra or any(i.strip().partition(":")[0] == str(BODY) for i in extra.split(",")):
        return extra
    return f"{extra},{BODY}:{LOOKS_FOR_IT:x}"


def live_state(net: int, state: dict) -> dict:
    return dict(state, var_values={**RANGE, **ANGLE}) if net == BODY and on() and state.get("var_members") == 27 else state


# --- one choice for F -----------------------------------------------------------------------------------------
def skips(world, number) -> bool:
    """While an input is read: another thing has the button, F is not for this one."""
    aimed = getattr(world, "aimed", None)
    return aimed is not None and number != aimed


def meant(world):
    """While an input is read with nothing at the button: the thing with a button that he looks at from too far for it (a number,
    or ("own", thing)), or None. A press of F then was meant for that thing and not for a plant or a stone at his feet
    (gathering._f_unread), nor for the job giver who stands nearest (jobs._faced). None with the buttons off and outside an input."""
    aim = getattr(world, "aiming", None)
    return aim.meant() if aim is not None else None


def has_it(world, number) -> bool:
    """While an input is read: F is for this thing, and it is still as near the head as the game lets a thing be that was found (STAYS,
    READ). For the modules whose own reach is counted on the map from the last reported place (loot.py: 250): what the player
    looked at when he pressed F is not refused a few steps farther. False with the buttons off and outside an input."""
    aim = getattr(world, "aiming", None)
    if aim is None or isinstance(number, tuple) or getattr(world, "aimed", None) != number:
        return False
    dot = aim._dot(number)
    return dot is not None and math.dist(dot, aim.eye()) <= STAYS


def own_thing(world):
    """The game's own stone, branch or plant (foliage.Thing) that shows its button now, or None."""
    aimed = getattr(world, "aimed", None)
    return aimed[1] if isinstance(aimed, tuple) else None


def sign_scripts(kind: str, name=None) -> list:
    """The two scripts of the button. Raises when one of them was never recorded."""
    from . import script_state, sim, spawns
    from .inventory import AssetRef, StructOf
    from .producer import Text
    row, mode = KINDS[kind], VARIANT["mode"]
    word, called = text(row.word), text(name or row.name) if name or row.name else None
    thing, named = (script_state.state_for(sim.ADIC_RECORDS[n], mode) for n in (THING, NAME))
    member = {n: i for i, n in enumerate(script_state.variable_names(sim.ADIC_RECORDS[THING], mode))}
    if word is None or len(member) != thing["var_members"]:
        raise ValueError("the text or the script's layout is not known")
    # The seconds are the module's own when it counts them itself. HideProgressBar: READ, DR_Component_Harvestable state 2 sets it for
    # all that is harvested, a dead animal too, and DR_LootContainer for a chest. The bar would be script 10's own part
    # EachInteractor (branch bit 19), which is not sent here. The owner's picture debris-prompt.webp does have a ring round the
    # crosshair at a debris pile: what draws that one is NOT known.
    values = {"InteractPrompt": word, "DurationMax": float(row.needs or hold_of(kind)), "HideProgressBar": True,
              "ResetOnComplete": True, "InteractSocket": Text(UI_INTERACT), "InteractSocketMesh": AssetRef(SOCKET_MESH)}
    if not VARIANT["socket"]:
        del values["InteractSocketMesh"]
    scripts = [{"id": 1, "script": THING, "state": dict(thing, branch_value=BITS if VARIANT["socket"] else BITS & ~(1 << 8),
                var_values={member[k]: v for k, v in values.items() if k in member})},
               {"id": 2, "script": NAME, "state": dict(named, branch_value=NAMED,
                var_values={0: StructOf(INFO, INFO_MEMBERS, {0: called})} if called is not None else {})}]
    if VARIANT["spot"]:
        shape = script_state.state_for(sim.ADIC_RECORDS[VARIANT["spot"]], mode)
        scripts.append({"id": 3, "script": VARIANT["spot"], "state": dict(shape, branch_value=0)})
    if VARIANT["recipe"] != "arrow":
        count = spawns.interface_count(spawns.RECIPES[VARIANT["recipe"]].guid_bytes)
        scripts = [dict(s, entry=0, interfaces=count) for s in scripts]
    return scripts


def heard_far(kind: str) -> float:
    """ALTA_SLED_BUTTON=1: so far from the feet this kind of thing has its button (a log sled: where timber.py hears its F), else 0.
    MEASURED 28 December 2026 (events.txt 16:19:38.612 and 16:19:39.371): F at the big sled was answered 0.76 s before it had a button;
    the button needs the head within 200 units of a dot 30 above the sled's own place, which is inside the sled."""
    row = KINDS.get(kind)
    return row.heard if row is not None and row.heard and switches.on(SLED_BUTTON) else 0.0


class Sign:
    """The one entity that has the button, put at the dot of the thing that is aimed at."""

    def __init__(self, server, eye) -> None:
        self.server, self.world, self.eye = server, server.world, eye
        self.at: tuple | None = None                     # (the thing, its button's version)
        self.number: int | None = None
        self.since = 0.0                                 # the world's clock when it was put there
        self._next, self._again, self._back, self.broken = 0, None, 0, set()      # broken: (kind, name)

    def with_body(self, frame: int, back: int) -> None:
        """HOOK ds/server.py: the body's script data goes out again in this message, the button's goes with it (worldmap.py)."""
        self._again, self._back = frame, back

    def entity(self, number: int, scripts: list, place: tuple, appear: int):
        from . import producer, spawns
        from .worldmap import ARROW_RECIPE               # a recipe with a place and nothing to see (SEEN there)
        mode, recipe = VARIANT["mode"], spawns.RECIPES.get(VARIANT["recipe"])
        asset, guid, row = producer.ds_asset_id(ARROW_RECIPE), None, ()
        if recipe is not None:
            asset, guid, row = recipe.recipe_asset, recipe.guid_bytes, spawns.guid_row(recipe) or ()
        e = producer.Entity(entity_id=number, archetype="DR_NavigationMarker_Player", sync_mode=mode,
                            appear_frame=appear)
        e.bucket_mask = 1 << producer.REPLICATION_DESIRE_BUCKET | 1 << producer.MOVEMENT_BUCKET
        e.bucket_payloads[producer.REPLICATION_DESIRE_BUCKET] = lambda frame: producer.encode_replication_desire_bucket(
            asset, frame_offset=max(0, frame - appear), guid=guid)
        spawns.put(e, place, 0.0, appear)
        e.bucket_payloads[producer.MOVEMENT_BUCKET] = lambda frame: producer.encode_movement_bucket(
            e.position, frame_offset=max(0, frame - e.moved_frame - 30), rotation=e.rotation)
        sent = producer.SentOnce()

        def ds_data(frame):
            if not sent.due(frame) and frame != self._again:
                return None
            sent.note(frame)
            return spawns.encode_ds_data(scripts, mode, min(self._back, frame - sent.first), *row)
        e.ds_data, e.ds_lost, e.ds_leader = ds_data, sent.lost, getattr(self.world.player, "entity_id", 0) or 3
        return e

    def before(self, button: Shown) -> tuple:
        """The button's place: on the line from the eye to the dot, a little before it. The game looks for something in the
        way (RequireLineOfSight), and the thing itself would be; on the screen it is the same point."""
        eye, dot = self.eye(), button.place()
        far = max(1.0, math.dist(eye, dot))
        back = min(BEFORE, far / 2)
        if far - back > SEEN_AT and heard_far(button.kind):
            back = far - SEEN_AT                         # ALTA_SLED_BUTTON: the game looks 200 units far for the button's entity itself
        return tuple(d + (e - d) * back / far for e, d in zip(eye, dot))

    def show(self, number: int | None) -> None:
        """The button is at this thing now; None: nowhere."""
        from . import producer, spawns
        button = shown(self.world, number) if number is not None else None
        want = (number, button.version) if button is not None else None
        prod = self.world.producer
        if want == self.at and (want is None or self.number in prod.entities):         # (not there: the player joined again)
            if want is not None:
                e = prod.entities[self.number]
                if math.dist(place := self.before(button), e.position) > 4.0:       # a horse walks
                    spawns.put(e, place, None, max(1, prod.frame_index + 1))
            return
        if self.number is not None:
            prod.remove_entity(self.number)
            # 28 December 2026: only "is at" was written, so no log told how long before a press the button had gone
            log.info("[PROMPT] the button is taken away from entity %d after %.2f s", self.at[0], self.world.clock - self.since)
        self.at = self.number = None
        if want is None or str((button.kind, button.name)) in self.broken:
            return
        free = next((n for n in (SIGNS[(self._next + i) % len(SIGNS)] for i in range(len(SIGNS))) if n not in prod.entities), None)
        if free is None:
            return
        try:
            appear, scripts = max(1, prod.frame_index + 1), sign_scripts(button.kind, button.name)
            producer.try_out([self.entity(free, scripts, self.before(button), appear)])
            prod.add_entity(self.entity(free, scripts, self.before(button), appear))
        except Exception:  # noqa: BLE001 - the keys work without it
            self.broken.add(str((button.kind, button.name)))
            log.exception("[PROMPT] no button for %s", button.kind)
            return
        self.at, self.number, self._next, self.since = want, free, free - SIGNS[0] + 1, self.world.clock
        log.info("[PROMPT] the button is at %s (entity %d)", button.kind, number)


class Aim:
    """What the player has in front of him, and how long F has been down for it."""

    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.hold: tuple | None = None                   # (the thing, the clock when F went down, whether it was handed on)
        self.down = True                                 # a key that is down at the join was not pressed for this
        self.sign, self.failed = Sign(server, self.eye), False
        self._health = 0.0                               # at the last input: less now is a hit
        self.late_yaw: int | None = None                 # hold_bar.tap: where a key that comes up late has to look, 0 to 65535
        self.last: tuple | None = None                   # (what had the button by the plain rule, the clock then): _kept
        self.look = (0.0, 0.0)                           # pitch and yaw of the input that is being read: meant

    def eye(self) -> tuple:
        """The head: straight above the feet, however he looks. combat.eye() goes 57 units ahead when he looks 54 degrees down, but
        what lies 110 away is in the middle of the picture at -54.7 degrees then (SEEN run 030251), which is this place."""
        combat = getattr(self.server, "combat", None)
        if combat is None:
            x, y, z = self.world.player.position
            return x, y, z + HEAD
        x, y, z = combat.feet()
        if getattr(combat, "_report", None) != getattr(self.world, "reports", getattr(combat, "_report", None)):
            # MEASURED 28 December 2026 (events.txt 16:11:58.148, body 906): combat.feet() is the reported place and what was walked
            # since; the walk is set back to nothing in combat.feed_input, which runs AFTER this in the same input. So in the first
            # input after every report (4 a second) the walk since the report BEFORE was added to the NEW place: the head was reckoned
            # 68 units too far ahead there, the body he looked straight at (1.4 degrees) was 22 degrees aside, and the press of that
            # very input found no button. The same input put a button for 1/60 s at things 2.5 m away (15:54:30.170, 16:09:25.410).
            x, y, z = self.world.player.position
        return x, y, z + HEAD - (CROUCHED if combat.stance_name == "crouch" else 0.0)

    def _own(self) -> list:
        """The game's own loose things round the player that gathering.py can give: [(("own", thing), its dot)]."""
        gather = getattr(self.server, "gather", None)
        places = gather._places() if gather is not None else None
        if places is None:
            return []
        from .gathering import data
        x, y, _z = self.eye()                            # the dot: OURS, the middle of it, at most 30 up
        return [(("own", t), (t.x, t.y, t.z + min(30.0, t.height / 2)), False) for t in places.around(x, y, REACH, "pick")
                if data()["picks"].get(t.key, {}).get("table")]

    def target(self, pitch: float, yaw: float):
        """Of what has a button: the nearest to the middle of the picture within reach. -> the thing's number, ("own", thing) or None"""
        ex, ey, ez = self.eye()
        p, w = math.radians(pitch), math.radians(yaw)
        ahead = (math.cos(p) * math.cos(w), math.cos(p) * math.sin(w), math.sin(p))
        best, near, faces = None, self._own(), []
        for number, thing in self.world.things.items():
            button = getattr(thing.entity, "prompt", None)
            if button is None:
                continue
            x, y, _z = thing.place
            if abs(x - ex) > 400 or abs(y - ey) > 400:
                continue
            if not button.live or self._no_use(button):
                continue
            button.met = None
            heard = heard_far(button.kind)               # ALTA_SLED_BUTTON: as timber.near asks it, on the map and 230 up or down
            near.append((number, button.place(), bool(heard) and math.hypot(x - ex, y - ey) <= heard and abs(_z - ez + HEAD) <= 230.0))
            if button.face is not None:
                faces.append((number, button))
        for number, dot, from_far in near:
            to = tuple(i - j for i, j in zip(dot, (ex, ey, ez)))
            far = math.hypot(*to)
            if far > REACH + SLACK and not from_far:
                continue
            off = math.degrees(math.acos(max(-1.0, min(1.0, sum(i * j for i, j in zip(ahead, to)) / max(far, 1.0)))))
            if off <= CONE + WIDER and (best is None or off < best[0]):
                best = (off, number)
        if best is not None:
            return best[1]
        for number, button in faces:                     # no dot is near the middle, but he looks at the thing all the same
            met = button.face((ex, ey, ez), ahead)
            if met is not None and (far := math.dist(met, (ex, ey, ez))) <= REACH + SLACK and (best is None or far < best[0]):
                best = (far, number, button, met)
        if best is None:
            return None
        best[2].met = best[3]
        return best[1]

    def seconds(self, number) -> float:
        """READ: a chest that was opened before opens at once."""
        if isinstance(number, tuple):
            return hold_of("pick")
        box = getattr(getattr(self.server, "loot", None), "boxes", {}).get(number)
        kind = shown(self.world, number).kind
        return 0.0 if box is not None and box.holds is not None and kind == "chest" else hold_of(kind)

    def whole(self, number) -> float:
        """All the seconds of it, those that its own module counts included (skinning, the big chests)."""
        button = None if isinstance(number, tuple) else shown(self.world, number)
        if button is None:
            return self.seconds(number) if isinstance(number, tuple) else 0.0
        from . import big_chests
        return self.seconds(number) + KINDS[button.kind].needs + big_chests.needs(self.server, number)

    def _goes_on(self, buttons, pitch: float, yaw: float, hurt: bool) -> bool:
        """READ (292, "Latched"): the key is up, and what it began goes on by itself. Only for what takes longer than a tap."""
        from . import hold_bar
        if self.hold is None or not hold_bar.counts():
            return False
        number, since, _passed = self.hold
        if isinstance(number, tuple) or number not in self.world.things or shown(self.world, number) is None:
            return False
        whole = self.whole(number)
        if whole <= hold_bar.TAP or not since <= self.world.clock <= since + whole + LATCHED or hurt or ESCAPE in buttons:
            return False
        if shown(self.world, number).kind == "carcass" and getattr(getattr(self.server, "gather", None), "_skin", None) is None:
            return False                                 # no knife, or it is done
        return self.target(pitch, yaw) == number or self._found(number, pitch, yaw)

    def _from_the_head(self, dot, pitch: float, yaw: float) -> tuple:
        """(how far this place is from the head, how many degrees it is beside the middle of the picture)."""
        p, w = math.radians(pitch), math.radians(yaw)
        to = tuple(i - j for i, j in zip(dot, self.eye()))
        far = math.hypot(*to)
        ahead = (math.cos(p) * math.cos(w), math.cos(p) * math.sin(w), math.sin(p))
        return far, math.degrees(math.acos(max(-1.0, min(1.0, sum(i * j for i, j in zip(ahead, to)) / max(far, 1.0)))))

    def _dot(self, what):
        """Where the dot of this is in the world: a thing's number, or ("own", thing) as _own gives it. None: it has no button now."""
        if isinstance(what, tuple):
            return what[1].x, what[1].y, what[1].z + min(30.0, what[1].height / 2)
        button = shown(self.world, what)
        return button.place() if button is not None and button.live and not self._no_use(button) else None

    def _riding(self) -> bool:
        ride = getattr(self.server, "riding", None)
        return ride is not None and bool(ride.mounted)

    def _no_use(self, button: Shown) -> bool:
        """F is not for this thing as things are now: nobody gets on the horse he sits on; and with a log in the arms no second one is
        taken up. READ (DR_Component_Carrier, PickupCarriable [4][5]): the game only says "AlreadyCarrying" then and the log stays in
        the arms. Here F puts the log down (OURS, timber.py), so a log that lay before the sled made him drop the one he was loading."""
        return (button.kind.startswith("own_") and self._riding()
                or button.kind == "log" and getattr(getattr(self.server, "timber", None), "hand", None) is not None)

    def _busy(self) -> bool:
        """F has work of its own, whatever he looks at: it gets him off the horse (mounts.f_gets_off), puts the log in his arms on the
        sled before him or on the ground, lets go of the sled he pulls (timber.controls). Then only a thing that really shows its button
        is before that, as it was; a press with no button is not looked at any wider."""
        timber = getattr(self.server, "timber", None)
        return self._riding() or timber is not None and (timber.hand is not None or timber.tow is not None)

    def _takes(self, number, button: Shown, yaw: float) -> bool | None:
        """Does the module this thing belongs to take an F from here? None: not known (Kind.takes). It has to be asked before a press is
        given to a thing without a button: all others are skipped then, so a thing that refuses it would make the key dead
        (the sack of 15:54:30.310, 260 units off on the map and 210 up, where loot.py's own reach was 250)."""
        x, y, z = self.world.things[number].place
        loot = getattr(self.server, "loot", None)
        if number in getattr(loot, "boxes", ()):
            from .loot import TOO_HIGH
            return abs(z - self.world.player.position[2]) <= TOO_HIGH      # how far: loot.py asks has_it
        row = KINDS.get(button.kind)
        if row is None or row.takes is None:
            return None
        combat = getattr(self.server, "combat", None)
        reach, high = row.takes                          # some count from the last report of his place, some from what he walked since too
        for px, py, pz in (self.world.player.position, *((combat.feet(),) if combat is not None else ())):
            far = math.hypot(x - px, y - py)
            off = (math.degrees(math.atan2(y - py, x - px)) - yaw + 180.0) % 360.0 - 180.0
            if far > reach or abs(z - pz) > high or (far > 60.0 and abs(off) > 60.0):      # 60 and 60: trade.in_front, the narrowest
                return False
        return True

    def _found(self, number, pitch: float, yaw: float) -> bool:
        """READ (292 state 23): what was begun has to stay within 300 units and 15 degrees more than it is found by."""
        if isinstance(number, tuple) or shown(self.world, number) is None:
            return False
        far, off = self._from_the_head(shown(self.world, number).place(), pitch, yaw)
        return far <= STAYS and off <= CONE + PRESS_WIDER

    def _kept(self, pitch: float, yaw: float):
        """What had the button a moment ago and has it still, or None. OURS, for the head is only reckoned: its place comes 4 times a
        second and is walked on from in between, so a thing at the edge of the reach is lost and found again with every report
        (MEASURED 28 December 2026, events.txt 16:20:03.973 to 16:20:04.233: the button was put at the same chest three times in
        0.26 s). For KEPT seconds it stays where the game's own press still finds it (READ 292 states 4 and 23: 15 degrees wider than
        the button is drawn, and what was found stays found within 300 units). The button's entity stays there as long, so what
        the game shows and what F is for are still the same thing; the game itself draws the button only where IT finds it."""
        if self.last is None or not 0.0 <= self.world.clock - self.last[1] <= KEPT:
            return None
        dot = self._dot(self.last[0])
        if dot is None:
            return None
        far, off = self._from_the_head(dot, pitch, yaw)
        return self.last[0] if far <= STAYS and off <= CONE + PRESS_WIDER else None

    def _looked_at(self, pitch: float, yaw: float, *within, usable: bool = False, heard: bool = False):
        """Of what has a button: the nearest to the middle of the picture that is within one of these (units from the head, degrees
        beside the middle). As target(), with other numbers and without the big flat things (doors: their own rule is in target).
        `usable`: only what takes an F from here (_takes; what does not say so: within REACH). `heard`: and what he looks straight at
        (CONE), from as far as its own module says that it takes F. Changes nothing."""
        ex, ey, _ez = self.eye()
        best, reach = None, max(MEANT if heard else 0.0, *(far for far, _cone in within))
        near = [(what, dot, True) for what, dot, _far in self._own()]
        boxes = getattr(getattr(self.server, "loot", None), "boxes", ())
        for number, thing in self.world.things.items():
            button = getattr(thing.entity, "prompt", None)
            if button is None or abs(thing.place[0] - ex) > reach + 200.0 or abs(thing.place[1] - ey) > reach + 200.0:
                continue
            if button.live and not self._no_use(button) and str((button.kind, button.name)) not in self.sign.broken:
                near.append((number, button.place(), self._takes(number, button, yaw) if usable else True))
        for what, dot, takes in near:
            far, off = self._from_the_head(dot, pitch, yaw)
            if takes is False or takes is None and far > REACH + SLACK:
                continue
            # a box of loot.py says nothing of how far it is opened from: for it PRESS_FAR stays the most
            straight = heard and takes is True and not isinstance(what, tuple) and what not in boxes and off <= CONE
            if (straight or any(far <= most and off <= cone for most, cone in within)) and (best is None or off < best[0]):
                best = (off, what)
        return best and best[1]

    def pressed_at(self, pitch: float, yaw: float):
        """What a press of F is for when nothing has the button: the thing he looks at, or None. Two ways to be that:
          - as the game's own press finds it (READ 292 state 4: as far as the button is drawn, REACH, and 15 degrees wider);
          - OURS: as its button is drawn (CONE), only from a little too far, up to PRESS_FAR. The head is only reckoned here.
        MEASURED 28 December 2026 (events.txt): at 15:54:30.310 he looked straight at one sack (0.9 degrees) from 265 units, nothing
        had the button, and loot.py opened its own "nearest", the sack beside it; at 16:09:25.510 a body 249 units off, 7 degrees
        aside, was searched at once, without the 0.5 s its button asks. Wider than this it is not: a thing that only stands behind
        the one he is at must not take the press from it (tests/test_shop_pages_play.py, a chest with a storage box behind it).
        And only a thing that takes the key from there (_takes), and none while F has work of its own (_busy).
        FOUND at the merge of 29 December 2026: the sled and the shopkeeper hear F from farther than PRESS_FAR (355, 350), and who looked
        straight at one of them from 3.3 m got on his own horse, which stood nearer and aside. So what hears it counts from there too (`heard`)."""
        if self._busy():
            return None
        return self._looked_at(pitch, yaw, (REACH + SLACK, CONE + PRESS_WIDER), (PRESS_FAR, CONE + WIDER), usable=True, heard=True)

    def meant(self):
        """The thing with a button that he looks at as its button asks (15 degrees), only from too far for it: up to MEANT units from
        the head. MEASURED 28 December 2026 (events.txt 16:19:36.751): he looked at the big sled, 7 degrees beside its dot, from 4.1 m;
        F found nothing, the job giver behind his back answered, and the red line of the land that was not read came as if he had
        pressed it for a plant."""
        return self._looked_at(*self.look, (MEANT, CONE)) if getattr(self.world, "aimed", None) is None else None

    def feed(self, buttons, pitch: float, yaw: float, blocked: bool):
        """Every input command, before the modules get it -> the buttons they get. Sets world.aimed until done(). Never
        raises: it stands in the middle of the server's reading of the input."""
        self.late_yaw = None
        try:
            return self._feed(buttons, pitch, yaw, blocked)
        except Exception:  # noqa: BLE001 - the keys work as they did without the buttons
            if not self.failed:                          # once: this comes 60 times a second
                self.failed = True
                log.exception("[PROMPT] the thing in front could not be found")
            self.world.aimed = self.world.aiming = self.hold = None
            return buttons

    def _feed(self, buttons, pitch: float, yaw: float, blocked: bool):
        world, was = self.world, self.down
        self.down = F in buttons
        world.aimed = world.aiming = None
        now = getattr(getattr(world, "health", None), "current", 0.0)
        hurt, self._health = now < self._health, now
        if blocked or world.player is None:
            self.hold = self.last = None
            self.sign.show(None)
            return buttons
        pitch = (pitch + 180.0) % 360.0 - 180.0
        self.look = (pitch, yaw)
        from . import view_test
        if view_test.on():
            view_test.follow(self.server, pitch, yaw)
        if was and not self.down and self._goes_on(buttons, pitch, yaw, hurt):
            self.down, buttons = True, sorted({*buttons, F})
        aimed = self.target(pitch, yaw)
        if aimed is not None:
            self.last = (aimed, world.clock)
        else:
            aimed = self._kept(pitch, yaw)               # a moment ago it had the button, and the game's press finds it still
        if aimed is None and self.down and not was:
            aimed = self.pressed_at(pitch, yaw)          # the thing he looks at: it gets its button and its seconds from here on
        elif aimed is None and self.down and self.hold is not None and not self.hold[2] and self.hold[1] != math.inf \
                and not isinstance(self.hold[0], tuple) and self.hold[0] in world.things and self._found(self.hold[0], pitch, yaw):
            aimed = self.hold[0]                         # READ (292 state 23): while the key is down, what the press found stays found
        if self.down and self.hold is not None and self.hold[2] and (
                self.hold[0] in world.things or isinstance(self.hold[0], tuple)):
            aimed = self.hold[0]                         # READ (292, "Latched"): the held key stays with its thing, skinning takes 5 s
        world.aimed, world.aiming = aimed, self          # aiming: an input is being read with the buttons on (meant, loot._asks)
        self.sign.show(aimed)
        if not self.down:
            from . import hold_bar
            late = hold_bar.tap(self)                    # ALTA_HOLD_COUNTS: a key let go early was a tap, and does its work now
            self.hold = None
            if late is not None:
                world.aimed = late
                x, y = (late[1].x, late[1].y) if isinstance(late, tuple) else world.things[late].place[:2]
                px, py = world.player.position[:2]       # he may look elsewhere by now, and the modules ask where he looks
                self.late_yaw = round(math.degrees(math.atan2(y - py, x - px)) * 65536 / 360) & 0xFFFF
                button = None if isinstance(late, tuple) else shown(world, late)
                return sorted({*buttons, F if button is None else KINDS[button.kind].press})
            return buttons
        if not was:
            if aimed is None:
                return buttons
            self.hold = (aimed, world.clock, False)
            log.info("[PROMPT] F goes down for %s", f"the game's own {aimed[1].key}" if isinstance(aimed, tuple)
                     else f"{shown(world, aimed).kind} (entity {aimed})")
        if self.hold is None:
            return buttons
        number, since, passed = self.hold
        from . import hold_bar
        if (not passed and number != aimed and hold_bar.counts() and self.whole(number) > hold_bar.TAP
                and not self._found(number, pitch, yaw)):
            self.hold = (number, math.inf, False)        # READ: he looked or walked away: broken off until F is pressed anew
            return [b for b in buttons if b != F]
        if not passed and number == aimed and world.clock - since >= self.seconds(number):
            self.hold = (number, since, passed) = (number, since, True)
        if not passed:
            return [b for b in buttons if b != F]        # not yet, or he looked away: let go and press again
        if (button := shown(world, number)) is not None and KINDS[button.kind].press != F:
            return sorted({b for b in buttons if b != F} | {KINDS[button.kind].press})
        return buttons

    def done(self) -> None:
        """The modules have had this input."""
        from . import hold_bar
        hold_bar.follow(self)                            # ALTA_HOLD_BAR: the game's own bar while F is held
        self.world.aimed = self.world.aiming = None


def aim(server) -> Aim | None:
    """The one Aim of this server and its world; None without the switch."""
    if not on():
        return None
    have = getattr(server, "_aim", None)
    if have is None or have.world is not server.world:
        have = server._aim = Aim(server)
    return have
