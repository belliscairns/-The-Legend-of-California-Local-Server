"""The core gameplay parts of team C, started together for one join and hung on the server. Each has its own switch;
without any of them `from_env` gives None and nothing changes.

    server.survival    ALTA_SURVIVAL    survival.py    hunger over time, eating, starving, /hunger
    server.harvest     ALTA_HARVESTING  harvesting.py  a dead animal is a carcass, F held with a knife skins it
                                                       (only with ALTA_GATHER_BODIES=0: gathering.py skins otherwise)
    server.durability  ALTA_DURABILITY  durability.py  things wear with use, /repair
    server.equipment   ALTA_EQUIPMENT   equipment.py   clothing is worn (right click), /unequip
    server.stable      ALTA_HORSES      horses.py      one owned mule or horse, /horse
    server.riding      ALTA_MOUNTS      mounts.py      /mount, /dismount, /gait

Nothing new is sent to the game: the parts reach the player through the backpack, the purse, health, things put into the
world and chat lines, all SEEN before. ALTA_SURVIVAL_HUD, ALTA_EQUIPMENT_LOOK and ALTA_MOUNTS_WIRE are NOT joined here.

OURS, the joins between the parts (each one line, below): a shot wears the gun and a broken gun does not fire; a hit on
the player is lowered by the clothing and wears it; a skinned or gathered thing wears the tool that the event names.
The clothing's part of a hit is reckoned in hurt_door.py, the world's one door for hurting the player (world.hurt):
it asks the Gameplay of this join (`world._gameplay`) for `equipment`, `durability` and `pelts`.

Saving: shares progression.py's keeper when present. The live server saves both with the character.
Within one run of the server what was counted is kept here over a second join, as progression.py does it."""
from __future__ import annotations

import logging
import math
import time
import zlib

from . import habitat, hooks

log = logging.getLogger("ds.gameplay")

AT_STABLES = 2_000.0                                     # units from the middle of a stables outpost (OURS)
SELDOM = 30.0                                            # seconds between two writings (OURS)
NAMES = ("survival", "harvest", "durability", "equipment", "stable", "riding")
SAVED_AS = {"survival": "survival", "harvest": "harvest", "durability": "durability", "equipment": "equipment",
            "stable": "horses", "riding": "mounts"}

# The server's own numbers for worn things that came out of the file. Not 9100 to 9399: those are the letters' things
# (mail_window.LETTER_IDS), and a worn thing that is taken off keeps its number in the backpack (review, 23 December 2026).
# 9080 to 9096 are the places round the body (paper_doll.py), 9400 to 9439 the signs of buffs.py, 9440 to 9479 the
# map's cover and marks (map_places.py).
WORN_IDS = (*range(9000, 9080), *range(9480, 9500))
_last: "Gameplay | None" = None                          # the join before this one, in this run of the server
_kept: dict = {}                                         # saved name -> what that part held when the join before ended


class _Direct:
    """The world as survival.py sees it: its damage (starving) is not lowered by clothing: `apply_damage` here goes
    through the world's door (world.hurt) with the kind "hunger"."""

    def __init__(self, world, raw_damage) -> None:
        self._world, self.apply_damage = world, raw_damage

    def __getattr__(self, name):
        return getattr(self._world, name)


class Gameplay:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self.survival = self.harvest = self.durability = self.equipment = self.stable = self.riding = None
        self.pelts = None                                # pelt_bonuses.PeltBonuses (ALTA_PELT_BONUSES): hurt_door.py asks for it
        self.keeper, self.own_keeper, self.written, self._respawns = None, False, time.monotonic(), 0
        self._injury, self._lit = 0.0, False

    # -- helpers the parts are given --
    def _chat(self):
        return getattr(getattr(self.server, "panels", None), "chat", None)

    def say(self, line: str) -> None:
        lines = getattr(self._chat(), "lines", None)
        if lines is not None and line:
            lines.append(line)

    def _changed(self) -> None:
        changed = getattr(getattr(self.server, "panels", None), "_changed", None)
        if changed is not None:
            try:
                changed()
            except Exception as ex:  # noqa: BLE001
                log.warning("[GAMEPLAY] the backpack was not sent again: %s: %s", type(ex).__name__, ex)

    def take_item(self, key: str, count: float) -> bool:
        """Exactly `count` of `key` out of the backpack, or nothing."""
        bag = self.world.bag
        if bag is None or count <= 0:
            return False
        here = [(slot, row) for slot, row in sorted(bag.slots.items()) if row[1] == key and slot not in bag.locked]
        from . import extra_count                        # ALTA_CARRY=bag: the rest out of the worn extra bag. Else 0
        if sum(row[2] for _, row in here) + extra_count.count(bag, (key,)) + 1e-9 < count:
            return False
        left = float(count)
        for slot, (entity, _key, there) in here:
            took = min(there, left)
            left -= took
            if there - took > 0:
                bag.slots[slot] = (entity, key, there - took)
            else:
                del bag.slots[slot]
            if left <= 1e-9:
                break
        if left > 1e-9:
            extra_count.draw(bag, key, left)
        self._changed()
        return True

    def give_item(self, key: str, count: float) -> bool:
        giver = getattr(self.server, "giver", None)
        if giver is None:
            return False
        try:
            giver.give(key, count)
            return True
        except Exception as ex:  # noqa: BLE001 - full, or a name it does not know: nothing was put
            log.info("[GAMEPLAY] %g %s did not go into the backpack: %s", count, key, ex)
            return False

    def purse(self):
        purse = getattr(getattr(self.server, "panels", None), "purse", None)
        if purse is None:
            raise ValueError("there is no purse")
        return purse

    def near_stable_keeper(self) -> bool:
        trade = getattr(self.server, "trade", None)
        if trade is None:
            return True                                  # no shops on this server (ALTA_TRADE off): not asked
        return self.stable_here() is not None

    def stable_here(self):
        """The stable keeper in front of the player; by night, when he is gone, the stables they stand at: the mule is still for
        sale there. None: neither."""
        shops = self.server.trade.shops
        number = shops.near()
        if number is not None and shops.keeper(number) == "stables":
            return number
        world, posts = self.world, getattr(self.world, "outposts", None)
        if posts is None or world.player is None or not habitat.sky(habitat.now(world)).night:
            return None
        here = world.player.position
        place = posts.nearest(here[0], here[1], "stables")
        return place.key if place is not None and math.dist(place.at[:2], here[:2]) <= AT_STABLES else None

    def entity_of(self, key: str) -> int:
        """The entity of the thing of this kind in the hand; else of the first one in the backpack; else of the skinning knife in its
        place (ALTA_KNIFE_PLACE); a number of its own for a thing that is in none of them."""
        held = self._in_hands()
        slot = getattr(getattr(self.server, "body_anim", None), "slot", 0)
        for n in sorted(held, key=lambda n: n != slot):
            if held[n][1] == key:
                return int(held[n][0])
        bag = self.world.bag
        for _slot, row in sorted(bag.slots.items()) if bag is not None else ():
            if row[1] == key:
                return int(row[0])
        from . import quick_slots
        if quick_slots.knife() == key:
            return int(quick_slots.now().held["knife"][0])
        return -(zlib.crc32(key.encode()) & 0x7FFFFFFF) - 1

    def _in_hands(self) -> dict:
        """{weapon slot: (its thing, its item)} of the weapons and tools the player has taken out of the backpack."""
        from . import weapons
        anim = getattr(self.server, "body_anim", None)
        things = getattr(anim, "entity", None) or {}
        return {n: (things[n], weapons.item_of(key)) for n, key in (getattr(anim, "slots", None) or {}).items()
                if things.get(n) is not None}

    # -- the joins between the parts (OURS) --
    def whole(self, thing: int, key: str) -> bool:
        """gathering.py asks before a body is skinned: can this very thing still be used? Always, while nothing wears
        (ALTA_DURABILITY off). READ durability.py: broken is DurabilityCurrent <= 0."""
        wear = self.durability
        return wear is None or not key or not wear.broken(thing)     # not usable(): that begins a row for a whole one, and /repair takes the first row of a kind

    def knives_back(self) -> None:
        """world_save.py, once in a join, when the backpack, the wear and the quick slots are all back from the saved game.
        Until 28 December 2026 a knife in its place (ALTA_KNIFE_PLACE) wore under the number of its kind, because entity_of knew the
        hands and the backpack only, and so a saved game has it ("key"). MEASURED: the owner's file of that day has
        ["key", null, "skinning_knife_t2", 0.0, 70], and the knife lies in its place. That row goes to the knife it is about: the one
        in its place, else the first of that kind in the backpack. At the join and not later, for later another knife can lie there.
        When he has none of that kind any more the row is dropped, or the next one he gets would be broken."""
        from . import quick_slots
        wear, q = self.durability, quick_slots.now()
        if wear is None or q is None or any(name == "knife" for name, _row in q.odd):
            return                                       # the knife's place cannot be asked in this join: the row waits in the file
        bag, held = self.world.bag, q.held.get("knife")
        rows = ([held] if held is not None else []) + [row for _slot, row in sorted(bag.slots.items() if bag is not None else ())]
        for own, old in [(n, row) for n, row in wear.state.items() if n < 0 and row["key"].startswith("skinning_knife")]:
            del wear.state[own]
            thing = next((row[0] for row in rows if row[1] == old["key"]), None)
            if thing is not None:                        # it can have a row of its own too, from its time in the backpack: the more worn counts
                mine = wear.state.get(thing, old)
                wear.state[thing] = {**old, "now": min(old["now"], mine["now"]), "life": min(old["life"], mine["life"])}
            log.info("[GAMEPLAY] the wear kept for the kind %s (%g left) %s", old["key"], old["now"],
                     "is dropped: he has no such knife" if thing is None else f"is that of entity {thing} now")

    def _wear(self, key: str, kind: str, amount: float = 1.0, thing: int | None = None) -> bool:
        """One use of a thing. -> False when it is broken and must not be used. `thing`: this very one, for who knows it (heard);
        else the one of this kind in the hand or the first in the backpack (entity_of)."""
        if self.durability is None or not key:
            return True
        from . import durability, gear, weapons
        key = weapons.item_of(key)
        try:
            self.durability.use(self.entity_of(key) if thing is None else thing, key, kind, amount)
        except durability.Broken:
            gear.broken(key)
            self.say(f"Your {key} is broken. /repair {key}")
            return False
        except Exception as ex:  # noqa: BLE001 - wear must never stop the game
            log.warning("[GAMEPLAY] wear of %s not counted: %s: %s", key, type(ex).__name__, ex)
        return True

    def heard(self, what: str, facts: dict) -> None:
        """A gathered thing wears its tool (READ: one per thing looted for the knife; one per blow for axe and pick)."""
        try:
            from . import weapons
            tool = weapons.item_of(facts.get("tool") or "")
            if what == "gather" and tool:
                kind = "harvest" if facts.get("source") == "body" else "pick" if "pick" in tool else "axe"
                thing = None
                if kind == "harvest":                    # the very knife that skinned it (gathering.skin), while he still has it
                    gather = getattr(self.server, "gather", None)
                    cut = getattr(gather, "cut_with", None)
                    if cut is not None and cut[1] == tool and any(cut[0] == one for one, _key in gather._knives()):
                        thing = cut[0]
                self._wear(tool, kind, max(1.0, float(facts.get("count") or 1)) if kind == "harvest" else 1.0, thing)
        except Exception:  # noqa: BLE001
            log.exception("[GAMEPLAY] an event could not be reckoned")

    def _newest(self):
        """The Gameplay of the game that is in: this one. Only with a world that is kept (ALTA_WORLD_START) it can be
        another: the two hooks below are added once for a Combat, and that Combat then lives through later joins."""
        server = self.server
        return (getattr(server, "gameplay", None) or self) if getattr(server, "keep_world", False) else self

    def _join_combat(self) -> None:
        """A shot wears the gun, and a broken gun does not fire. A hit on the own animal goes to horses.py: it is hurt and
        goes down there, and is never a kill, a carcass or a sack."""
        combat = getattr(self.server, "combat", None)
        if combat is None:
            return
        shots = hooks.on(combat, "fire") if self.durability is not None else None
        if shots is not None and not shots.has("wear"):
            def worn_fire(fire, key, *more, **named):
                from . import weapon_mods                             # ALTA_WEAPON_MODS: overpressure rounds, linked hammers
                if self._newest()._wear(key, "shot", weapon_mods.wear(key)):
                    return fire(key, *more, **named)
                return None
            # 20: inside the meal (survival.py, 10), which notes every pull of the trigger, also of a broken gun; and the
            # last before the shot itself, for a broken gun must stop it and one that fires must wear.
            shots.add(worn_fire, order=20, name="wear", kind="around")
            anim = getattr(self.server, "body_anim", None)
            if getattr(anim, "on_shot", None) == shots.base:   # weapons.py was given the bare shot (a fight that made no
                anim.on_shot = shots                           # list of its own: a stand-in of a test): now the list
        hits = hooks.on(combat, "strike") if self.stable is not None else None
        if hits is not None and not hits.has("own animal"):
            def strike_or_hurt(strike, number, damage, *more, **named):
                stable = self._newest().stable
                if stable is not None and number is not None and number == stable.number:
                    if damage <= 0:
                        return False
                    stable.hurt(damage)
                    return True
                return strike(number, damage, *more, **named)
            # 30: the innermost, right before the hit itself: the meal (10) has counted by then, the worn stats (20) have
            # left the own animal alone, and what is left of the damage hurts it in horses.py and never reaches the hit.
            hits.add(strike_or_hurt, order=30, name="own animal", kind="around")

    def _join_damage(self) -> None:
        """The world's door for hurting the player (sim.Simulation.hurt, hurt_door.py) finds the clothing here.
        Until 24 December 2026 this replaced world.apply_damage by a function of its own, so clothing counted only
        for who called that one (an animal's bite) and not for a bullet."""
        self.world._gameplay = self

    # -- every step and every input --
    def step(self, dt: float) -> None:
        """After the world's own step. Never raises."""
        dt = max(0.0, float(dt))
        for name, do in (("survival", lambda p: p.step(dt)), ("harvest", lambda p: p.step(self.world.clock)),
                         ("stable", lambda p: p.step(dt)), ("riding", lambda p: p.step(dt))):
            part = getattr(self, name)
            if part is None:
                continue
            try:
                do(part)
            except Exception:  # noqa: BLE001 - the player comes first
                log.exception("[GAMEPLAY] %s could not step", name)
        if self.survival is not None and getattr(self.world, "respawns", 0) != self._respawns:
            self._respawns = self.world.respawns
            self.survival.on_respawn()
        downed = self.world.health.downed
        lit = downed is not None and downed.screen is not None and downed.screen.moment >= 3
        if lit and not self._lit:                        # ALTA_DEATH_SCREEN
            self.say("Click Respawn, or press F, to wake up.")
        self._lit = lit
        injury = self.world.health.injury                # ALTA_INJURY (death.py): told once for each, when they are up again
        if injury.until != self._injury and not self.world.health.down:
            self._injury = injury.until
            if injury.left() > 0:
                self.say(f"You are injured for {max(1, round(injury.left() / 60))} minutes. Fall again and you die at once and wake up "
                         "farther away. A Healing Salve or a Healing Tonic cures it.")
        if time.monotonic() - self.written >= SELDOM:
            self.save()

    def feed_input(self, buttons, yaw: float, in_window: bool) -> None:
        if self.harvest is None:
            return
        s, taken = self.server, False
        try:                                             # F belongs to a chest, a shopkeeper or a campfire first
            chest, trade = getattr(s, "loot", None), getattr(s, "trade", None)
            taken = (chest is not None and chest.nearest(yaw) is not None) or (
                trade is not None and (trade.shops.near() is not None or trade.placing.near() is not None))
        except Exception:  # noqa: BLE001
            pass
        try:
            self.harvest.feed_input(buttons, yaw, in_window, taken)
        except Exception:  # noqa: BLE001
            log.exception("[HARVEST] a key could not be reckoned")

    # -- saving --
    def parts(self) -> dict:
        return {SAVED_AS[name]: getattr(self, name) for name in NAMES if getattr(self, name) is not None}

    # The condition of a thing is kept by the PLACE of the thing, not by its number: the numbers are dealt anew at every
    # join (world start split, step 5f). durability.py has the rows, the places are known here.
    @staticmethod
    def own_number(key: str) -> int:
        """The number of a thing that is in no slot (a weapon in the hand): of its kind, the same in every join."""
        return -(zlib.crc32(key.encode()) & 0x7FFFFFFF) - 1

    def _places(self) -> dict:
        """number of a thing -> (where, slot): "bag", "hand", "worn", "pouch:<slot of the worn bag>"."""
        out, bag, worn = {}, self.world.bag, self.equipment
        for slot, row in (bag.slots.items() if bag is not None else ()):
            out[row[0]] = ("bag", slot)
        for slot, (entity, _key) in self._in_hands().items():
            out[entity] = ("hand", slot)
        for slot, (entity, _key) in (worn.worn.items() if worn is not None else ()):
            out[entity] = ("worn", slot)
        for slot, pouch in (worn.pouches.items() if worn is not None else ()):
            for n, stack in pouch.slots.items():
                out[stack[0]] = ("pouch:" + slot, n)
        return out

    def _entity_at(self, where: str, slot, key: str):
        """The number of the thing of this kind at that place now; None: another thing or nothing is there; False: the
        place cannot be asked in this join (clothing is switched off): the row waits."""
        bag, worn = self.world.bag, self.equipment
        if where == "key":                               # a file from before: the weapon in the hand was kept by its kind
            return next((entity for entity, k in self._in_hands().values() if k == key), self.own_number(key))
        if where == "hand":
            if not hasattr(getattr(self.server, "body_anim", None), "slots"):
                return False
            pair = self._in_hands().get(int(slot))
            return pair[0] if pair is not None and pair[1] == key else None
        if where == "number":                            # a file from before: good only for a thing of the backpack that
            number = int(slot)                           # has that number again, and for the kinds' own numbers
            if number < 0:
                return number
            row = next((r for r in (bag.slots.values() if bag is not None else ()) if r[0] == number), None)
            if row is not None and row[1] == key:
                return number
            worn_now = getattr(self, "_old_numbers", {}).get(number)   # a worn thing of that file: it has a fresh number now
            return worn_now[0] if worn_now is not None and worn_now[1] == key else None
        if where == "bag":
            row = bag.slots.get(int(slot)) if bag is not None else None
            return row[0] if row is not None and row[1] == key else None
        if worn is None:
            return False
        if where == "worn":
            pair = worn.worn.get(slot)
            return pair[0] if pair is not None and pair[1] == key else None
        if where.startswith("pouch:"):
            pouch = worn.pouches.get(where[6:])
            stack = pouch.slots.get(int(slot)) if pouch is not None else None
            return stack[0] if stack is not None and stack[1] == key else None
        return None

    def _wear_dump(self) -> dict:
        places = self._places()
        return self.durability.dump_at(lambda entity: ("key", None) if entity < 0 else places.get(entity))

    def _wear_load(self, saved) -> None:
        self._wear_saved = saved
        self.durability.load_at(saved, self._entity_at)

    def _worn_dump(self) -> dict:
        """equipment.py's dump without the things' numbers (None in their place): a saved one would be another thing's
        at the next join, and the worn thing was then left out as "also in the backpack" (MEASURED, a hat was lost)."""
        saved = self.equipment.dump()
        return {**saved, "worn": {slot: [None, *list(pair)[1:]] for slot, pair in saved.get("worn", {}).items()},
                "pouches": {slot: {**row, "slots": {n: [None, *list(stack)[1:]] for n, stack in row.get("slots", {}).items()}}
                            for slot, row in saved.get("pouches", {}).items()}}

    def _worn_load(self, saved) -> None:
        """Every worn thing and every stack of a worn bag gets a number of its own for this join (WORN_IDS): none that a
        thing of the backpack has. It is the server's own name for it; the file's number, if it has one, is not used."""
        bag = self.world.bag
        taken = {row[0] for row in bag.slots.values()} if bag is not None else set()
        numbers = (n for n in WORN_IDS if n not in taken)
        old = self._old_numbers = {}                     # the number a file from before has for it -> (its number now, its kind)

        def fresh(row):
            if not isinstance(row, (list, tuple)) or len(row) < 2:
                return row
            number = next(numbers)
            if isinstance(row[0], int) and not isinstance(row[0], bool):
                old[row[0]] = (number, row[1])           # so that its wear, kept by that number, finds it (durability "items")
            return [number, *list(row)[1:]]
        if isinstance(saved, dict):
            saved = dict(saved)
            if isinstance(saved.get("worn"), dict):
                saved["worn"] = {slot: fresh(pair) for slot, pair in saved["worn"].items()}
            if isinstance(saved.get("pouches"), dict):
                saved["pouches"] = {slot: {**row, "slots": {n: fresh(stack) for n, stack in (row.get("slots") or {}).items()}}
                                    if isinstance(row, dict) else row for slot, row in saved["pouches"].items()}
        self.equipment.load(saved)
        if self.durability is not None and getattr(self, "_wear_saved", None) is not None:
            self.durability.load_at(self._wear_saved, self._entity_at)     # what is worn has its number only now

    def save_functions(self, name: str, part) -> tuple:
        """(dump, load) of a part, as it is saved. With the player's saved game the backpack comes back from the same
        file, slot for slot, and the things' numbers are new: wear and clothing are kept by place. Without one the
        backpack is dealt anew with the numbers it always has, and they are kept by number, as before."""
        if getattr(self.keeper, "owner", None) is not None:
            if name == "durability":
                return self._wear_dump, self._wear_load
            if name == "equipment":
                return self._worn_dump, self._worn_load
            if name == "horses":
                return self._horse_dump, self._horse_load
        return part.dump, part.load

    def _horse_dump(self) -> dict:
        """horses.py's dump with "fed_days_ago" in place of "fed_day": that one is a day of the world's clock, and the clock
        begins anew with every game (a dump never holds a time of the clock). None: it never ate."""
        saved = self.stable.dump()
        animal = saved.get("animal")
        if isinstance(animal, dict) and "fed_day" in animal:
            day = int(animal.pop("fed_day"))
            animal["fed_days_ago"] = None if day < 0 else max(0, self.stable._day() - day)
        return saved

    def _horse_load(self, saved) -> None:
        animal = saved.get("animal") if isinstance(saved, dict) else None
        if isinstance(animal, dict) and "fed_days_ago" in animal:
            animal = dict(animal)
            ago = animal.pop("fed_days_ago")
            animal["fed_day"] = -1 if ago is None else self.stable._day() - int(ago)
            saved = {**saved, "animal": animal}
        self.stable.load(saved)

    def save(self) -> None:
        self.written = time.monotonic()
        for name, part in self.parts().items():
            try:
                _kept[name] = self.save_functions(name, part)[0]()
            except Exception as ex:  # noqa: BLE001
                log.warning("[GAMEPLAY] %s could not be noted: %s: %s", name, type(ex).__name__, ex)
        if self.keeper is not None:
            try:
                self.keeper.save()
            except Exception as ex:  # noqa: BLE001
                log.warning("[GAMEPLAY] not written: %s: %s", type(ex).__name__, ex)

    def leave(self) -> None:
        """This join is over: what stands in the world for it goes, what was counted is noted."""
        self.save()
        try:
            if self.riding is not None and getattr(self.riding, "state", "off") != "off":
                self.riding.dismount()
            if self.stable is not None:
                self.stable._hide()
            if self.survival is not None:
                self.survival.on_leave()
        except Exception:  # noqa: BLE001
            log.exception("[GAMEPLAY] the join before did not end cleanly")


def _start(name: str, make):
    try:
        return make()
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.warning("[GAMEPLAY] %s is left out: %s: %s", name, type(ex).__name__, ex)
        return None


def from_env(server) -> Gameplay | None:
    """Starts the parts that are switched on. Called once per join, after progression.from_env (which takes out the
    listeners of the join before)."""
    global _last
    if _last is not None:
        _last.leave()
    _last = None
    from . import durability, equipment, events, gear, harvesting, horses, mounts, pelt_bonuses, progress_save, survival
    world = server.world
    g = Gameplay(server)
    for name in NAMES:
        setattr(server, name, None)

    g.durability = _start("durability", durability.from_env)
    if g.durability is not None:
        g.durability.roomy = gear.roomy()                # until gear.joined has read what each thing is
    g.equipment = _start("equipment", lambda: equipment.from_env(
        world.bag, g.durability.left if g.durability is not None else None, g._changed))
    raw = world.apply_damage                             # a world without the door (hurt_door.py): as it has it
    if hasattr(world, "hurt"):                           # READ: starving is no damage, clothing never counts ("hunger")
        raw = lambda amount: world.apply_damage(amount, "starving", "hunger")  # noqa: E731
    g.survival = _start("survival", lambda: survival.from_env(_Direct(world, raw), g._chat()))
    g.harvest = _start("harvesting", lambda: harvesting.from_env(world, getattr(server, "giver", None), g._chat()))
    world.harvest = g.harvest                            # combat.py asks for it when an animal dies
    g.stable = _start("horses", lambda: horses.from_env(world, g.purse, take_item=g.take_item, give_item=g.give_item,
                                                        near_keeper=g.near_stable_keeper, say=g.say))
    g.riding = _start("mounts", lambda: mounts.from_env(g.stable, say=g.say, server=server))
    g.pelts = _start("pelt bonuses", pelt_bonuses.from_env)      # None without ALTA_PELT_BONUSES; needs the equipment
    world._gameplay = None
    if not g.parts():
        return None
    for name in NAMES:
        setattr(server, name, getattr(g, name))

    # saving: the keeper of progression.py when there is one, else one of our own (never two on one file)
    progress = getattr(server, "progression", None)
    g.keeper = getattr(progress, "keeper", None)
    if g.keeper is None:
        g.keeper, g.own_keeper = _start("saving", lambda: progress_save.from_env(server)), True
    if getattr(g.keeper, "owner", None) is not None:
        _kept.clear()
    back = []
    # Carcasses lie in the WORLD (world start split, 23 December 2026): with a saved game they go to its world register,
    # which is asked again at every join (the Harvester is made anew). The other five are the character's.
    world_parts = progress_save.world_register(server) if g.harvest is not None else None
    if g.keeper is not None:
        for name, part in g.parts().items():
            if not (name == "harvest" and world_parts is not None):
                g.keeper.add(name, *g.save_functions(name, part))
        if g.own_keeper:
            g.keeper.load()
    if world_parts is not None:
        if progress_save.keep(world_parts, "harvest", g.harvest.dump, g.harvest.load) and "harvest" in world_parts._stored \
                and "harvest" not in world_parts.failed_loads:
            back.append("harvest")
        progress_save.moved(g.keeper, world_parts, "harvest")
    stored = getattr(g.keeper, "_stored", {}) if g.keeper is not None else {}
    for name, part in g.parts().items():                 # within one run what was kept here is the newest
        if name == "harvest" and world_parts is not None:
            continue
        value = _kept.get(name, stored.get(name))
        if value is None:
            continue
        try:
            g.save_functions(name, part)[1](value)
            back.append(name)
        except Exception as ex:  # noqa: BLE001
            log.warning("[GAMEPLAY] %s is not back: %s: %s", name, type(ex).__name__, ex)

    g._wear_saved = None                                 # every place could be asked by now
    # the joins
    items = getattr(server, "item_moves", None)
    if g.survival is not None:
        g._respawns = getattr(world, "respawns", 0)
        world._died[:] = [do for do in getattr(world, "_died", []) if getattr(do, "__func__", None) is not survival.Survival.on_player_died]
        world.on_player_died(g.survival.on_player_died)
        g.survival.on_join()
        if items is not None:
            items.on_eaten = g.survival.on_eaten
    if g.equipment is not None and items is not None:
        # 20: clothing and bags are put on here, inside what is thrown (throwing.py, 10) and before the weapons, which
        # stand behind the list (item_moves.py was given them; fishing.py gives it new ones). The Equipment of an older
        # join on the same backpack gives way to this one.
        hooks.on(items, "on_equip").add(lambda go, key, entity, at: g.equipment.equipper(go if go.more else None)(key, entity, at),
                                        order=20, name="clothing", kind="around", replace=True)
    g._join_damage()                                     # also without clothing: the meals, the own horse and its bags ask for it there
    g._join_combat()
    equipment.join(server, g)
    if g.survival is not None:                           # the meal's stats reach the fight and the wear
        g.survival.join(getattr(server, "combat", None), g.durability)
    if items is not None:                                # healing.py: horse food by right click
        items.stable = g.stable
    g.listener = g.heard
    events.listen(g.listener, "gather")
    _last = g
    log.info("[GAMEPLAY] on: %s%s", ", ".join(g.parts()), f"; back from before: {', '.join(sorted(back))}" if back else "")
    return g
