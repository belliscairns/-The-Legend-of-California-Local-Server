"""A look for the garments the game's dictionary has no number for (25 December 2026). NOT SEEN IN THE GAME.

What draws clothing today is worn_look.py (one copy of script 458 on the body for each worn piece, SEEN on the doll of the
character window: emulator_out/swarm5/joined-runs/042218-tab2.png, 044529-tab.png) and clothing_icons.py (the tile's picture).
Both can only name an asset by its number in the game's fixed dictionary (data/Alta.adic). MEASURED: of the 41 garments of
data/equipment.json, 8 name a mesh object without a number and were never drawn; 6 name a first-person mesh object
without one (no sleeve or glove on the arms); 1 a colour tag; 17 a picture that data/clothing_icons.json does not have
(black tile). The 41st, test_equip_item, names no mesh object at all: it stays without a look.

Each switch is off by default, and with it off no byte to the game changes:
  ALTA_CLOTHING_MESHES=1      the 8 garments without a mesh number are drawn too: it is announced while the piece is worn
                              (=arms: and the 6 first-person mesh objects, the sleeves and gloves of first person)
  ALTA_CLOTHING_PICTURES=1    the 17 garments with a black tile get their picture: 16 announced, shirt_t4 by a number missed
  ALTA_CLOTHING_TAGS=1        the colour tag of the Legion Sangre boots, announced too (a step of its own: a third form)

They add to what is there: the meshes need ALTA_EQUIPMENT=1 and ALTA_WORN_LOOK=1, the pictures ALTA_CLOTHING_ICONS=1, the
tag ALTA_WORN_LOOK=tags and ALTA_CLOTHING_MESHES on (without its mesh object the boots have no copy to carry a tag).
Three forms nobody has sent: a mesh object, a picture and a colour tag by an ANNOUNCED number. One switch each.

How (project-status/05-entity-sync/ANNOUNCING_NUMBERS.md): a world message can say "from now on number X means this file".
producer.ANNOUNCED holds {number: 64-bit asset id}; every message carries all of it, about 84 bits a number (MEASURED).
  READ      which mesh object, tag and picture a garment has: data/equipment.json (the game's recipes) and the names inside
            each mesh object (emulator_out/swarm5/windows/mmo_names.txt). The files exist in the game's file list.
  MEASURED  the path rule (folder from the file list, "/Game/<folder>/<name>.<name>") gives the dictionary's own number for
            all 48 mesh objects and tags that have one, and the picture rule the same picture for the 23 sent today.
  SEEN      that the game takes announced numbers at all: a script (12300) and a word (12302), run 184311
            (ANNOUNCING_NUMBERS.md). Script 458 with DICTIONARY numbers: the doll in shirt and trousers (the pictures above).
  READ      the game's reader of asset values (148b06090) looks in the very table the announced assets are copied to
            (ANNOUNCING_NUMBERS.md). So an asset member should take an announced number as it takes one of the dictionary.
  MEASURED  an announced asset as the VALUE of an asset member went out and the game played on: the tree of timber.py,
            "asset 13031" in a member of script 36, 22 times in sent.jsonl of the owner's run 20261224-141647. That the
            game DREW the tree is recorded nowhere: this is "sent and no crash", not "seen".
  NOT SEEN  an announced asset as the value of an asset member, by anybody, for any kind of file. A PICTURE by an
            announced number was never sent at all: run 20261224-184514 had ALTA_QUICK_HUD=icons,counts, which sends
            dictionary numbers only (quick_slots.py's word `more`, 19900 to 19908, and weapons.py's cards `all` are
            both "not seen"). So each of the three switches is the FIRST try of its form, not more files of a seen one.
  INFERRED  that the game finds a MESH OBJECT (MMO_*), a picture and a finish asset by an announced number. A number the
            game does not know crashes it, a file it cannot find was never tried: leave all three off until seen.
Numbers: 22000 to 22014 mesh objects and the tag, 22020 to 22035 pictures, fixed for good in data/clothing_look.json (made
and checked by tools/make_clothing_look.py). A mesh number is announced only while its piece is worn; a picture's number
from the first thing with it on for the rest of the run, because nothing tells this module when the last thing with that
picture has left the game (at most 16 x 84 = 1,344 bits a message).

OURS: this module keeps one thing of its own: the pictures that found no room (`_black`). Which of the announced numbers
are its own it knows by what it announces them as.
A mesh number is announced when the piece is put on and at the join (a listener of Equipment, which keeps the world the
join gave it, and two lines in equipment.py), NOT while the message is built: the producer measures a message's room
before it asks for the body's list and writes the numbers last, and the server does not send a message that is over its
limit. A save's pieces are read BEFORE that join hook (MEASURED: gameplay.from_env reads the save, then calls
equipment.join); the read announces nothing, the join hook that follows does, with the room asked.
A picture: inventory.py asks for an item's values again EVERY time its data is written, inside the message build too. So
a picture is decided at the first asking for it: announced, or black for now (`_black`, one line in the log). The first
asking is when the thing is made (give.py and the backpack measure a new thing then; MEASURED outside a message build in
every way played in tests/test_clothing_look.py); a way that makes a thing while a message is built would add 84 bits to
that message. An asking inside a message build never announces one that found no room.
BLACK FOR NOW (27 December 2026, the owner's note 48: "angers hat no icon"). MEASURED, run 20261226-232043: the hat was first
asked for at 23:30:38, when a box was opened: refused for lack of room, and black until the server was started again. The note
came nine minutes later; 98 s after the refusal 13,022 bits were free. So a refused picture is looked at again every RETRY
seconds of the world's clock (`_look`, never while a message is built), as long as a thing with it is in the game; with room
it is announced and the player's things go out again with it. Each grows by one asset value, out of the room that is kept.
Wild animals counted as used room here too, though they make room for everything else: not any more (`_room`).
The room: the numbers' bits are not taken off the world's room (sim.room_bits). Before one is announced the world is
asked (gameplay's; during a join, when gameplay has none yet, the one the join hook gave the teller): the room must keep
2,000 bits (800 for a picture) free beyond the new numbers AND beyond every number of this module that is announced already, so a whole set
at a join is counted piece by piece. With no world at all (a bare Equipment in a test) the answer is yes: no message either.
NOT COVERED: the garments in a SAVED backpack are asked for at the very start of a join (persistence.py gives the backpack
back, MEASURED), before the join has made its world's room and before any hook of this module. In a new run of the server
nobody can be asked then, and their pictures are announced unasked (at most 16, 1,344 bits). They count in every later asking.
NOT DONE: the figure another player sees (other_player.py) still leaves the 8 pieces out."""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from pathlib import Path

from .. import switches

log = logging.getLogger("ds.clothing_look")

MESHES, PICTURES, TAGS = "ALTA_CLOTHING_MESHES", "ALTA_CLOTHING_PICTURES", "ALTA_CLOTHING_TAGS"
FILE = Path(__file__).resolve().parents[2] / "data" / "clothing_look.json"
MESH_FIRST, MESH_LAST = 22000, 22019                     # mesh objects and colour tags (15 used)
PICTURE_FIRST, PICTURE_LAST = 22020, 22049               # tile pictures (16 used)
NUMBER_BITS = 84                                         # one announced asset in a message: 1 + 18 + 1 + 64 (MEASURED, test)
ROOM_KEPT = 2_000                                        # bits of a message this module leaves free (OURS)
PICTURE_KEPT = 800                                       # the same for a tile's picture: one sack stays free, as with a new thing (give.py)
RETRY = 2.0                                              # seconds between two looks for room for a refused picture (OURS)


def mode() -> str:
    """"" (off), "1" (the third-person mesh objects) or "arms" (the first-person ones too)."""
    word = switches.text(MESHES, "0").strip().lower()
    return "arms" if word == "arms" else "1" if word in ("1", "on", "yes", "true") else ""


def pictures_on() -> bool:
    return switches.on(PICTURES)


def tags_on() -> bool:
    """The announced colour tag: its own switch, and only where worn_look sends tags at all (ALTA_WORN_LOOK=tags)."""
    return switches.on(TAGS)


@lru_cache(maxsize=1)
def _data() -> dict:
    """{"meshes": {name: {"number", "path"}}, "pictures": {item key: {"path"[, "number"]}}}; empty without the file, or
    when a number of it is outside this module's own."""
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        meshes, pictures = data["meshes"], data["pictures"]
        numbers = [row["number"] for row in meshes.values()] + [row["number"] for row in pictures.values() if "number" in row]
        if (len(set(numbers)) != len(numbers) or not all(MESH_FIRST <= row["number"] <= MESH_LAST for row in meshes.values())
                or not all(PICTURE_FIRST <= row.get("number", PICTURE_FIRST) <= PICTURE_LAST for row in pictures.values())
                or not all(str(row["path"]).startswith("/Game/") for row in (*meshes.values(), *pictures.values()))):
            raise ValueError("a number is given twice or is not one of 22000 to 22049, or a path is no asset path")
        return {"meshes": meshes, "pictures": pictures}
    except (OSError, ValueError, KeyError, TypeError) as ex:
        log.warning("[CLOTHING] %s cannot be used (%s: %s): garments without a number keep no look", FILE.name, type(ex).__name__, ex)
        return {"meshes": {}, "pictures": {}}


_black: dict = {}                                        # picture number -> (path, key) when it found no room, None when it was taken


def reset() -> None:
    """Forgets which pictures found no room (tests: a new run of the server)."""
    _black.clear()


def _world():
    """The world whose messages carry the numbers: that of the game in play (gameplay._last). During a join there is none
    yet (gameplay.from_env sets it last of all): then the world the join hook gave to this join's teller. None: nobody
    to ask (a bare Equipment in a test; the start of a join, before equipment.join)."""
    from . import equipment, gameplay
    world = getattr(gameplay._last, "world", None)
    if world is None:
        world = next((tell.world for tell in getattr(equipment.now(), "listeners", ()) if isinstance(tell, _Teller)), None)
    return world


def _own_bits() -> int:
    """What this module's numbers take of every message now. The world's room does not count them (sim.room_bits is what
    the things may take), so every asking does."""
    from . import producer
    return NUMBER_BITS * sum(1 for number in producer.ANNOUNCED if MESH_FIRST <= number <= PICTURE_LAST)


def _room(numbers: int, kept: int | None = None) -> bool:
    """Is there room for so many more announced numbers in every message, beside the ones of this module that are
    announced already? True when there is no world to ask or the world has no limit. Wild animals do not count: they make
    room by themselves (interest.py), and give.py and the windows ask in the same way. `kept`: what stays free, else ROOM_KEPT."""
    try:
        world = _world()
        if world is None or world.room_bits is None:
            return True
        return world.room_bits - world.used_bits(wild=False) - _own_bits() >= numbers * NUMBER_BITS + (ROOM_KEPT if kept is None else kept)
    except Exception:  # noqa: BLE001 - no world to ask
        return True


def _announce(number: int, path: str) -> bool:
    """The number means this file from now on. False: something else has the number, and it is not used."""
    from . import producer
    asset = producer.ds_asset_id(path)
    if producer.ANNOUNCED.setdefault(number, asset) == asset:
        return True
    log.error("[CLOTHING] the announced number %d is taken by something else: %s is not sent", number, path.rsplit(".", 1)[-1])
    return False


@lru_cache(maxsize=1)
def _mesh_assets() -> dict:
    """{number: the asset id this module announces it as}"""
    from . import producer
    return {row["number"]: producer.ds_asset_id(row["path"]) for row in _data()["meshes"].values()}


def _forget(keep=()) -> None:
    """Takes this module's mesh numbers that no worn piece needs out of what is announced. Only what it put there itself:
    one of its numbers that means something else (nobody should have it) is left alone."""
    from . import producer
    if not any(MESH_FIRST <= n <= MESH_LAST for n in producer.ANNOUNCED):
        return
    ours = _mesh_assets()
    for number in [n for n, thing in producer.ANNOUNCED.items() if n not in keep and ours.get(n) == thing and thing is not None]:
        del producer.ANNOUNCED[number]


class _Teller:
    """Stands in Equipment.listeners: called at once when a piece is put on or taken off, before the next message.
    `world`: the one the join hook gave, for the room (`_world`); None when nobody gave one."""
    __slots__ = ("worn", "world")

    def __init__(self, worn, world=None) -> None:
        self.worn, self.world = worn, world

    def __call__(self) -> None:
        told(self.worn)


def _watched(worn) -> bool:
    return any(isinstance(tell, _Teller) for tell in getattr(worn, "listeners", ()))


def joined(worn, world=None) -> None:
    """Once per join, with what the player wears then (a save's pieces too): their numbers are announced now, and from
    now on at every change. So a number is in `producer.ANNOUNCED` BEFORE the message that uses it is measured: the
    producer measures a message's room first and writes the announced numbers last, and a message that grew over the
    limit by a number added meanwhile is not sent at all (server.py, "too big"). `world`: the server's, whose room is
    asked; gameplay does not know its world yet at this point of a join (MEASURED: gameplay._last is None). Never raises.
    HOOK: ds/world/equipment.py `join`."""
    try:
        if worn is None or not mode():
            _forget()
            return
        teller = next((tell for tell in worn.listeners if isinstance(tell, _Teller)), None)
        if teller is None:
            worn.listeners.append(_Teller(worn, world))
        elif world is not None:
            teller.world = world
        told(worn)
    except Exception as ex:  # noqa: BLE001 - the join comes first
        log.error("[CLOTHING] the worn pieces were not announced at the join: %s: %s", type(ex).__name__, ex)


def told(worn) -> None:
    """What is worn has changed (put on, taken off, joined, read from a save): announces what the pieces need and takes
    back what none needs. Nothing while the switch is off. Never raises.
    HOOK: ds/world/equipment.py `Equipment.load` (a read tells no listener). MEASURED: a join reads the save BEFORE
    `joined` is called (gameplay.from_env), when no world can be asked for its room. So a read on an Equipment the join
    has not reached yet announces nothing: `joined` follows in the same join, before any message, and asks the room."""
    try:
        from . import worn_look
        if not mode() or not worn_look.mode():
            _forget()                                    # nothing of ours is drawn: nothing is needed
            return
        if not _watched(worn):
            return                                       # before its join: `joined` does it, with a world to ask
        _filled(worn_look.plan(worn), worn, "tell")
    except Exception as ex:  # noqa: BLE001 - what is worn comes first
        log.error("[CLOTHING] the worn pieces were not announced: %s: %s", type(ex).__name__, ex)


def fill(rows: list, worn, send: bool = True) -> list:
    """worn_look.plan's rows with an announced number where the dictionary has none: `mesh_3p`, with "arms" `mesh_1p`, and
    with ALTA_CLOTHING_TAGS=1 beside ALTA_WORN_LOOK=tags the colour tags. The very same list while ALTA_CLOTHING_MESHES is
    off. `send` False: only asked (the chat's /gear look says what is on the body now), nothing is announced or taken
    back. Never raises.
    HOOK: ds/world/worn_look.py, `_copies` (the body's list for a message) and `answer`."""
    return _filled(rows, worn, "use" if send else "ask")


def _filled(rows: list, worn, act: str) -> list:
    """`act`: "tell" outside a message (announces, with room), "use" while a message is built (what is announced already;
    it announces itself only when nobody told before: no join hook), "ask" (changes nothing)."""
    how = mode()
    try:
        if not how:
            if act != "ask":
                _forget()
            return rows
        from . import producer, worn_look
        table, assets, with_tags = _data()["meshes"], _mesh_assets(), worn_look.mode() == "tags" and tags_on()
        late = act == "use" and not _watched(worn)       # nobody told at the join: this call has to
        out, needed = [], {}
        for row in rows:
            item, more = worn.items.get(row["item"], {}), {}
            third, first = table.get(item.get("mesh_3p") or ""), table.get(item.get("mesh_1p") or "")
            if row["mesh_3p"] is None and third is None:
                out.append(row)                          # no mesh object at all (test_equip_item): as before
                continue
            new = dict(row)
            if row["mesh_3p"] is None:
                more[third["number"]] = third["path"]
                new.update(mesh_3p=third["number"], why_not="")
            if how == "arms" and row["mesh_1p"] is None and first is not None:
                more[first["number"]] = first["path"]
                new["mesh_1p"] = first["number"]
            names = list(item.get("mesh_tags") or ())
            if with_tags and names and not row["tags"] and all(name in table for name in names):
                more.update({table[name]["number"]: table[name]["path"] for name in names})
                new["tags"] = [table[name]["number"] for name in names]
            if not more:
                out.append(row)                          # the dictionary has all it needs: as before
                continue
            missing = [n for n in more if producer.ANNOUNCED.get(n) != assets[n]]
            if missing and (act == "tell" or late):
                if any(n in producer.ANNOUNCED for n in missing):
                    worn_look._once("[WORN] %s keeps the look it had: one of its numbers (%s) means something else",
                                    row["item"], missing)
                elif not _room(len(missing)):
                    worn_look._once("[WORN] %s keeps the look it had until the next change: the messages have no room "
                                    "for %d numbers more", row["item"], len(missing))
                elif all(_announce(number, more[number]) for number in missing):
                    missing = []
            if missing:
                out.append(row)                          # not announced (no room, a taken number): the look it had
                continue
            needed.update(more)
            out.append(new)
        if act != "ask":
            _forget(needed)
        if late and hasattr(worn, "listeners"):
            worn.listeners.append(_Teller(worn))         # the next change is told before its message
        return out
    except Exception as ex:  # noqa: BLE001 - the body comes first
        log.error("[CLOTHING] the garments without a number keep no look: %s: %s", type(ex).__name__, ex)
        if act != "ask":
            _forget()
        return rows


def picture_values(key: str) -> dict:
    """The one variable of the item's script 15 (OverrideIconIn) for a garment data/clothing_icons.json has no picture for;
    {} while the switch is off, for any other thing, or when the number cannot be used. A picture's number is announced
    or refused at the FIRST asking for it, and a refused one is tried again later (see the module's text). Never raises.
    HOOK: ds/world/clothing_icons.py `values`, which has asked its own switch and the form (Simulated) already."""
    if not pictures_on():
        return {}
    try:
        row = _data()["pictures"].get(key)
        if row is None:
            return {}
        from . import clothing_icons, sim
        from .inventory import AssetRef
        if "number" not in row:                          # it has a number of the dictionary: nothing is announced
            if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
                sim.load_adic(sim.DEFAULT_ADIC_PATH)
            number = sim.name_to_netid(row["path"])
            return {} if number is None else {clothing_icons.OVERRIDE_ICON: AssetRef(number)}
        return announced_picture(row, key)
    except Exception as ex:  # noqa: BLE001 - the thing comes first, its picture stays black
        log.error("[CLOTHING] no picture for %s: %s: %s", key, type(ex).__name__, ex)
        return {}


def _in_the_game(world, key: str) -> bool:
    """Is a thing of this kind in the game now? `key`: ours, or the recipe's own name (the sign)."""
    from .inventory import ITEMS
    name = ITEMS[key]["asset"].rsplit(".", 1)[-1] if key in ITEMS else key
    return any(e.archetype == name for e in world.producer.entities.values())


def _wait() -> None:
    """Plans the next look for room, once for each world. The world keeps the time: a new one, or a clock that began anew, plans again."""
    world = _world()
    if not hasattr(world, "at"):
        return
    due = getattr(world, "pictures_due", None)
    if due is None or not world.clock <= due <= world.clock + RETRY:
        world.pictures_due = world.clock + RETRY
        world.at(world.pictures_due, lambda: _look(world))


def _look(world) -> None:
    """Outside of any message: the refused pictures that have room now are announced, and what the player has goes out again."""
    world.pictures_due = None
    if world is not _world():
        return
    shown = []
    for number, (path, key) in [(n, what) for n, what in _black.items() if what is not None]:
        if not _in_the_game(world, key):
            del _black[number]                           # nothing has it any more: the next thing with it asks for itself
        elif _room(1, PICTURE_KEPT):
            if _announce(number, path):
                del _black[number]
                shown.append(key)
            else:
                _black[number] = None
    if shown:
        from . import gameplay
        log.info("[CLOTHING] there is room now for the picture of %s", ", ".join(shown))
        changed = getattr(getattr(getattr(gameplay._last, "server", None), "panels", None), "_changed", None)
        if callable(changed):
            changed()                                    # as after a thing was given: the body, the bag and its things go out again
    if any(what is not None for what in _black.values()):
        _wait()


def announced_picture(row: dict, key: str) -> dict:
    """The same variable for a picture without a number of the dictionary, {"number", "path"}, one of 22020 to 22049. Asks no
    switch. Also for scroll_icons.py (the sign, 22036) and item_pictures.py (22037 to 22039). Never raises."""
    try:
        from . import clothing_icons, producer
        from .inventory import AssetRef
        number = row["number"]
        if producer.ANNOUNCED.get(number) == producer.ds_asset_id(row["path"]):
            return {clothing_icons.OVERRIDE_ICON: AssetRef(number)}     # decided at its first asking: yes
        if number in _black:
            if _black[number] is not None:
                _wait()                                  # decided at its first asking: not now
            return {}
        # The first asking for this picture: inventory.py asks again each time the item's data is written, inside the
        # message build too, and nothing may be announced there. So only `_look` changes a no.
        if not _room(1, PICTURE_KEPT):
            _black[number] = (row["path"], key)
            log.warning("[CLOTHING] no room yet for the picture of %s (84 bits in every message): its tile stays black until "
                        "there is", key)
            _wait()
            return {}
        if not _announce(number, row["path"]):
            _black[number] = None                        # taken by something else: a number never changes its meaning
            return {}
        return {clothing_icons.OVERRIDE_ICON: AssetRef(number)}
    except Exception as ex:  # noqa: BLE001 - the thing comes first, its picture stays black
        log.error("[CLOTHING] no picture for %s: %s: %s", key, type(ex).__name__, ex)
        return {}


def report(worn=None) -> dict:
    """For tests and notes: what each garment of data/equipment.json has to be drawn with, counted.
    {"drawn": [...], "announced": [...], "arms": [...], "arms_announced": [...], "no_look": [...], "pictures": [...]}"""
    from . import equipment
    items = worn.items if worn is not None else equipment.load_data()
    table = _data()
    out = {"drawn": [], "announced": [], "arms": [], "arms_announced": [], "tags_announced": [], "no_look": [], "pictures": []}
    for key, row in sorted(items.items()):
        if not any(str(kind).startswith("Apparel_") for kind in row.get("types", ())):
            continue
        if row.get("mesh_3p_number") is not None:
            out["drawn"].append(key)
        elif row.get("mesh_3p") in table["meshes"]:
            out["announced"].append(key)
        else:
            out["no_look"].append(key)
        if row.get("mesh_1p_number") is not None:
            out["arms"].append(key)
        elif row.get("mesh_1p") in table["meshes"]:
            out["arms_announced"].append(key)
        names = row.get("mesh_tags") or ()
        if names and len(row.get("mesh_tag_numbers") or ()) != len(names) and all(n in table["meshes"] for n in names):
            out["tags_announced"].append(key)
        if key in table["pictures"]:
            out["pictures"].append(key)
    return out
