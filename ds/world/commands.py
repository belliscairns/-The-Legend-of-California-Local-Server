"""The commands of the chat box ("/spawn bandit") and of the direct connection (ds/mcp.py): one list for both.

The game sends a line with a slash as a call of its own (server._slash_command); "!spawn bandit" as an ordinary chat line
means the same. Every command answers with a sentence, also when it cannot be done. ALTA_GIVE_COMMANDS=0 switches all of
them off in the chat. What a command does is done by the part of the server that does it anyway: give.py, combat.py,
health.py, purse.py, weapons.py, loot.py and Simulation.add_thing."""
from __future__ import annotations

import inspect
import logging
import math
import random
import re
from dataclasses import replace

from . import animals, combat, gameplay_commands, give, inventory, item_catalog, more_commands, people, terrain, trade_commands
from .. import switches

log = logging.getLogger("ds.commands")

LINE = re.compile(r"\s*[/!]([a-z_]+)\b[ \t]*(.*?)\s*$", re.I | re.S)
METRE = 100.0
MOST_AT_ONCE = 10
TARGET_REACH, TARGET_ANGLE = 10_000.0, 8.0               # units, degrees beside the crosshair
AFTER_GIVING = give.BEFORE_LEDGER + 0.3                  # seconds until a given item is in the backpack
CASH = 771                                               # purse.CURRENCY["cash"]
BANDITS = ("bandit_pistol_t2", "bandit_shotgunner_t2", "bandit_carbine_t3", "bandit_bow")     # seen in the game
SHORT = {"deer": "doe", "stag": "deer_stag_tier3", "bear": "bear_tier2", "wolf": "wolf_tier1", "rabbit": "rabbit_base",
         "fox": "fox_base", "gull": "gull_flock_member", "crow": "crow_flock_member", "eagle": "eagle_stationary_new",
         "boar": "boar_tier1", "bison": "bison_tier2", "cougar": "cougar_tier3", "coyote": "coyote_tier1",
         "vendor": "vendor_stable", "shopkeeper": "vendor_stable", "dummy": "target_dummy"}
BOXES = {"chest": "chest_small", "small_chest": "chest_small", "medium_chest": "chest_medium", "big_chest": "chest_medium",
         "stash": "chest_hideout_stash", "hideout_stash": "chest_hideout_stash", "stronghold_chest": "poi_main_chest",
         "war_chest": "invasion_dungeon_main_chest", "shipwreck_chest": "spoi_shipwreck_loot", "safehouse_chest": "spoi_safehouse_loot",
         "supply_box": "chest_supply_box", "ammo_box": "chest_ammo_crate", "food_crate": "chest_food_crate"}
FAR = {"npc": 600.0, "vendor": 400.0, "animal": 800.0, "building": 2500.0}      # how far in front of the player, units; the others NEAR
NEAR, SIDE_BY_SIDE = 300.0, 200.0
SAME_FLOOR, STOREY = 2000.0, 450.0                       # OURS: /tp so near stays on the floor one stands on, if it is no higher than this
OVER_THE_MAP = 15.0                                      # /tp puts the feet this far above the height map: it is right to 15 units (terrain.py)
LEVEL = 400.0                                            # OURS: /test counts what stands no more than this above or below his feet
OFF_THE_MAP = 150.0                                      # OURS: so far from the map's height he stands on ground the map does not have
WAYS = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")     # yaw 0, 45, ... (SEEN)
NOT_YET = {
    "weather": "The weather cannot be changed yet: the server does not send the game any."}


class Refused(ValueError):
    """The sentence the player reads."""


def command(usage: str, what: str):
    def mark(method):
        method.usage, method.what = usage, what
        return method
    return mark


def number(text: str, what: str = "a number") -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or abs(value) > 1e6:
        raise Refused(f"{text!r} is not {what}")
    return value


class Commands(trade_commands.TradeCommands, gameplay_commands.GameplayCommands, more_commands.MoreCommands):
    """One for each join. `ds` is the server (server.DSProtocol): what it has is looked up when it is needed."""

    def __init__(self, ds, rng: random.Random | None = None) -> None:
        self.ds, self.rng = ds, rng or random.Random()
        self.placed: list[int] = []                      # numbers of the things that /spawn made, oldest first
        self.pitch = self.yaw = 0.0
        if ds is not None and getattr(ds, "world", None) is not None:
            ds.world.god = False                         # /god: a new game begins without it
        self.left: tuple | None = None                   # where the player was before the last /tp
        animals.own_time.__init__()                      # a new game begins with animals that walk,
        if getattr(ds, "ai_frozen", False) and switches.on("ALTA_FREEZEAI_KEEP"):      # with it /freezeai stays over a rejoin
            animals.own_time.freeze(0)
            log.info("[COMMAND] /freezeai is still on: animals stand still and bandits hold their fire. /freezeai off ends it")

    # -- what it works with --
    world = property(lambda self: self.ds.world)
    panels = property(lambda self: getattr(self.ds, "panels", None))
    anim = property(lambda self: getattr(self.ds, "body_anim", None))
    frame = property(lambda self: self.world.producer.frame_index + getattr(self.world, "frames_ahead", 0))

    def _part(self, name: str, why: str):
        part = getattr(self.ds, name, None)
        if part is None:
            raise Refused(why)
        return part

    def look(self, pitch: float, yaw: float) -> None:
        self.pitch, self.yaw = (pitch + 180.0) % 360.0 - 180.0, (yaw + 180.0) % 360.0 - 180.0

    # -- the way in --
    @classmethod
    def names(cls) -> list[str]:
        return [n[4:] for n, m in inspect.getmembers(cls, inspect.isfunction) if n.startswith("cmd_")]

    def answer(self, text: str) -> str | None:
        """The answer to a chat line that begins with a slash or "!"; None: it is something the player says."""
        m = LINE.match(text)
        if m is None or (text.lstrip().startswith("!") and m[1].lower() not in (*self.names(), *NOT_YET)):
            return None
        return self.run(m[1], m[2])

    def run(self, word: str, rest: str = "") -> str:
        word = word.lower()
        method = getattr(self, "cmd_" + word, None)
        from . import view_test
        if view_test.on() and word in view_test.WORDS:   # ALTA_TEST_VIEW: hidden test runs only
            return view_test.run(self.ds, word, rest, self.yaw)
        if method is None:
            return NOT_YET.get(word) or more_commands.slash_word(word) or f"There is no command /{word}. /help lists them all."
        if self.world.player is None:
            return "Nobody is in the world yet."
        try:
            said = method(rest.strip())
        except (Refused, KeyError, ValueError, FileNotFoundError) as ex:
            said = f"Not done: {ex.args[0] if ex.args else ex}"
        except Exception as ex:  # noqa: BLE001 - a fault in one command must not stop the player's messages
            log.exception("[COMMAND] /%s failed", word)
            said = f"/{word} failed on the server ({type(ex).__name__}); the log has the details."
        log.info("[COMMAND] /%s: %s", word, said.replace("\n", " | "))
        return said

    # -- help --
    @command("/help [command]", "this list, or how one command is written")
    def cmd_help(self, rest: str) -> str:
        if rest:
            method = getattr(self, "cmd_" + rest.lstrip("/!").lower(), None)
            if method is None:
                raise Refused(f"there is no command /{rest.lstrip('/!')}")
            return f"{method.usage}: {method.what}"
        lines = ["Commands:"]                            # a chat line holds 300 letters: the list goes over as many as it needs
        for name in self.names():
            if len(lines[-1]) + len(name) + 3 > 300:
                lines.append("")
            lines[-1] += (" /" if lines[-1] in ("Commands:", "") else ", /") + name
        from . import view_test
        tests = "\nFor hidden test runs (ALTA_TEST_VIEW): " + ", ".join("/" + w for w in view_test.WORDS) if view_test.on() else ""
        return "\n".join(lines) + tests + "\n/help spawn tells how one of them is written."

    @command("/save", "save your character and progress now, without leaving")
    def cmd_save(self, rest: str) -> str:
        if rest:
            raise Refused("use /save without arguments")
        keeper = self._part("keeper", "saving is off for this server")
        if not keeper.checkpoint():
            raise Refused("save not confirmed. Stay connected and check the server log.")
        return "Character and progress saved."

    @command("/logout", "save your character and progress, then disconnect from this server")
    def cmd_logout(self, rest: str) -> str:
        if rest:
            raise Refused("use /logout without arguments")
        if len(self.ds.world_ready) != 1:
            raise Refused("no active game to log out of")
        from . import logout_wait                        # ALTA_LOGOUT_WAIT; None without it
        if said := logout_wait.asked(self.ds, next(iter(self.ds.world_ready))):
            return f"{said}."
        if not self.ds.logout(next(iter(self.ds.world_ready))):
            raise Refused("save not confirmed. Stay connected and check the server log.")
        return "Saved and logged out."

    def _end(self, rest: str, name: str, how: str) -> str:
        if rest:
            raise Refused(f"use /{name} without arguments")
        from ds import typed
        try:
            return typed.ask(self.ds, how)
        except RuntimeError as ex:
            raise Refused(str(ex)) from None

    @command("/stop", "save everything and end the server")
    def cmd_stop(self, rest: str) -> str:
        return self._end(rest, "stop", "stop")

    @command("/initialize", "save everything and start the server again from nothing, with your saved character")
    def cmd_initialize(self, rest: str) -> str:
        return self._end(rest, "initialize", "again")

    @command("/time [noon]", "the time of day; with a word or an hour it becomes that: /time night, /time 18:30")
    def cmd_time(self, rest: str) -> str:
        from . import daynight
        return daynight.answer(self.ds, rest)

    @command("/voices [now]", "the animals near you and what they may say, and what the world's sound is made of; "
                              "now: the nearest one that has an idle sound makes it")
    def cmd_voices(self, rest: str) -> str:
        from . import animal_voice
        return animal_voice.answer(self.ds, rest)

    @command("/weather [rain]", "the weather where you are; with a word it becomes that, if this area has it: /weather clear, rain, storm, fog, "
                                "snow, dust; /weather snow anyway: also where it never is; next: what comes by itself; list: what this area has")
    def cmd_weather(self, rest: str) -> str:
        from . import weather
        return weather.answer(self.ds, rest) if weather.enabled() else NOT_YET["weather"]

    # -- things --
    @command("/give potato 20", "puts an item in your backpack, by the name in the game or in the files")
    def cmd_give(self, rest: str) -> str:
        giver = self._part("giver", "there is no backpack")
        name, count = give.read_order(rest)
        return giver.try_give(name, count)

    @command("/testkit [throw | heal | light | tools | guns | bow | fish | camp | horse]", "puts the test gear in your backpack: guns, bow, spear, "
             "tools, rounds, food, a hat and 125 cash; with a word: what it takes to try that one thing")
    def cmd_testkit(self, rest: str) -> str:
        from .. import normal_start
        kit = normal_start.TEST_KITS.get(rest.lower()) if rest else normal_start.TEST_KIT
        if kit is None:
            raise Refused("write /testkit, or one of these behind it: " + ", ".join(normal_start.TEST_KITS))
        giver, given, wrong = self._part("giver", "there is no backpack"), 0, []
        for item in kit.split(","):
            name, count = give.read_order(item)
            said = giver.try_give(name, count)
            given += said.startswith("Given")
            if not said.startswith("Given"):
                wrong.append(said.removeprefix("Not given: "))
        purse = getattr(self.panels, "purse", None)
        purse = purse if not rest else None              # the money comes with the whole gear only
        if purse is not None:
            purse.amounts[CASH] = round(min(1e6, purse.amounts.get(CASH, 0.0) + normal_start.TEST_MONEY), 2)
            self.panels._changed()
        return (f"The test gear is in your backpack: {given} kinds of things" if given else "No test gear was given") + (
            f" and {normal_start.TEST_MONEY:g} cash" if purse is not None else "") + (
            f". {len(wrong)} left out: {wrong[0]}" if wrong else ". Right click takes a weapon in your hands")

    @command("/spawn bandit 3", "puts things in front of you: bandit, deer, horse, bear, wolf, vendor, chest, camp, barrel or any "
                                "name of the game; an item comes as a sack. /spawn deer@300,-100: 3 m in front of you, 1 m to the left")
    def cmd_spawn(self, rest: str) -> str:
        try:
            name, count = give.read_order(rest)
        except ValueError:
            raise Refused("say what, and how many if you want more than one, like /spawn bandit 3") from None
        count = int(count)
        if not 1 <= count <= MOST_AT_ONCE:
            raise Refused(f"1 to {MOST_AT_ONCE} at once")
        name, at, place = name.partition("@")
        key = re.sub(r"[\s\-]+", "_", name.strip().lower())
        if at:
            return self._spawn_at(key, place, count)
        if key == "camp":
            return self._camp()
        made = []
        try:
            for n in range(count):
                made.append(self._spawn_one(name, key, (n - (count - 1) / 2) * SIDE_BY_SIDE))
        except ValueError as ex:
            if not made:
                raise
            return f"Only {len(made)} of {count}: {ex}"
        kinds = sorted({people.name_of(self.world.things[m].key) for m in made})
        return f"There {'is' if len(made) == 1 else 'are'} now {len(made)} {' and '.join(kinds)} in front of you" + (
            f" (number {made[0]})" if len(made) == 1 else "")

    def clear_test(self) -> int:
        """Takes away what /test put there. -> how many things"""
        world = self.world
        old = [n for n in getattr(world, "test_things", ()) if n in world.things]
        gone = sum(self._remove(n) for n in old)
        up = getattr(getattr(getattr(self.ds, "trade", None), "placing", None), "up", {})
        for n in old:
            up.pop(n, None)                              # /test stations
        world.test_things, self.placed = [], [n for n in self.placed if n not in old]
        return gone

    @command("/test [npcs | animals | chests | stations | build | who | off]", "puts everything there is for testing in front of you: shopkeepers, bandits, animals, a "
             "horse, chests, a barrel and a mailbox; with a word all of one kind in a row: people and animals that stay where they are, full chests, "
             "stations with materials, building pieces and furniture; npcs 2: the next page; who: the name of the one you look at; off: takes it all away")
    def cmd_test(self, rest: str) -> str:
        if rest.lower() not in ("", "off"):
            from . import lineup
            return lineup.answer(self, rest)
        world, gone = self.world, self.clear_test()           # the set is there once: a second /test moves it here
        if rest:
            return f"The {gone} test things are gone" if gone else "There are no test things"
        from .. import normal_start
        from . import spawns
        things = [(self._test_thing, item) for item in spawns.split_spawns(normal_start.TEST_THINGS)]
        things += [(self._test_box, item) for item in spawns.split_spawns(normal_start.TEST_BOXES)]
        things.append((self._test_mailbox, "mailbox@{:g},{:g}".format(*normal_start.TEST_MAILBOX)))
        looks, land, feet = self.yaw, terrain.land(), world.player.position[2]

        def seen(turn: float) -> tuple[int, int]:
            """How many of them would stand on good ground and about as high as he does, and how many on good ground, were they that way."""
            self.yaw = looks + turn
            spots = [self._spot(*self._test_place(item)[:2]) for _, item in things]
            good = [z for x, y, z in spots if self._good_ground(x, y)]
            return sum(abs(z - feet) <= LEVEL for z in good), len(good)
        left_out, taken = [], []
        try:
            turn = max((0.0, 45.0, -45.0, 90.0, -90.0, 135.0, -135.0, 180.0), key=seen) if land else 0.0      # the first of equals
            self.yaw = looks + turn
            for make, item in things:
                name = item.partition("@")[0].rstrip("+")
                ahead, right = self._test_place(item)
                try:
                    if land:
                        ahead, right = self._free_place(ahead, right, taken)
                    world.test_things.append(make(name, ahead, right))
                    taken.append((ahead, right))
                except Exception as ex:  # noqa: BLE001 - one that cannot be made must not keep the others away
                    log.info("[COMMAND] /test: %s is left out: %s: %s", name, type(ex).__name__, ex)
                    left_out.append(name)
        finally:
            self.yaw = looks
        way = {0: "in front of you", 180: "behind you"}.get(abs(round(turn)), f"to your {'right' if turn > 0 else 'left'}")
        return f"{len(world.test_things)} test things are {way}. /test off takes them away." + (
            f" No room or no good ground for: {', '.join(left_out)}" if left_out else "") + (
            ". Try it again on open, flat ground" if len(left_out) > len(things) // 4 else "")

    @command("/god [off]", "nothing takes your health, and your hunger stands still, until /god off or the next join; /kill still works")
    def cmd_god(self, rest: str) -> str:
        from . import god
        return god.answer(self, rest)

    def _free_place(self, ahead: float, right: float, taken) -> tuple[float, float]:
        """That place, or the nearest one within 8 m of it on good ground, about as high as he stands and not on another thing."""
        feet, second = self.world.player.position[2], None
        for ring in range(9):
            for n in range(max(1, 6 * ring)):
                turn = math.tau * n / max(1, 6 * ring)
                a, r = ahead + ring * METRE * math.cos(turn), right + ring * METRE * math.sin(turn)
                if ring and (math.hypot(a, r) < NEAR or any(math.dist((a, r), t) < SIDE_BY_SIDE for t in taken)):
                    continue
                x, y, z = self._spot(a, r)
                if not self._good_ground(x, y):
                    continue
                if abs(z - feet) <= LEVEL:
                    return a, r
                second = second or (a, r)
        if second is None:
            raise Refused("water, a cliff or a house")
        return second

    @staticmethod
    def _test_place(item: str) -> tuple[float, float]:
        ahead, right = item.partition("@")[2].split(",")[:2]
        return float(ahead), float(right)

    def _test_thing(self, name: str, ahead: float, right: float) -> int:
        return self._thing(name, ahead, right)

    def _test_box(self, name: str, ahead: float, right: float) -> int:
        made = self._box(name, ahead, right)
        self.ds.loot.boxes[made].of_camp = True          # local_world.py: an unopened one is not saved
        return made

    def _test_mailbox(self, _name: str, ahead: float, right: float) -> int:
        from . import mail_window
        window, start = mail_window._now, self.world.start or self.world.player.position
        if window is None:
            raise Refused("the mail window is off (ALTA_MAIL_WINDOW)")
        x, y, z = self._spot(ahead, right)
        plain = terrain.land().at(x, y) if terrain.land() else None
        up = 0.0 if plain is None else z - plain              # place_box() knows the plain map only
        self._make_room(self.world.THING_BITS)
        window.place_box(f"{x - start[0]},{y - start[1]},{up},{(self.yaw + 360.0) % 360.0 - 180.0}")     # counted from the start
        return self._note(window.box)

    def _spawn_at(self, name: str, place: str, count: int) -> str:
        """One thing so many units in front of the player and to his right: also inside of him, to see whether it is solid."""
        numbers = [number(part) for part in place.split(",")]
        if len(numbers) not in (1, 2) or count != 1 or max(map(abs, numbers)) > 10_000:
            raise Refused("write one thing with one or two numbers up to 10000, like /spawn doe@300,-100")
        from . import spawns
        key = people.find(SHORT.get(name, name), spawns.RECIPES)
        if key not in spawns.RECIPES or people.kind_of(key) == "item":
            raise Refused(item_catalog.no_such(name, spawns.RECIPES))
        made = self._thing(key, numbers[0], numbers[1] if len(numbers) > 1 else 0.0)
        return f"There is now 1 {people.name_of(key)} where you said (number {made})"

    def _camp(self) -> str:
        made = [self._box("chest_small", 1200.0, 0.0)]
        try:
            for bandit, (ahead, right) in zip(BANDITS, ((1000, -250), (1050, 250), (1400, -250), (1350, 250))):
                made.append(self._thing(bandit, float(ahead), float(right)))
        except ValueError as ex:
            return f"Only a part of the camp: {ex}"
        return "A bandit camp: a chest with four bandits round it, 12 m in front of you"

    def _spawn_one(self, name: str, key: str, right: float) -> int:
        from . import loot, spawns
        if key == "bandit":
            return self._thing(self.rng.choice(BANDITS), FAR["npc"], right)
        if key in BOXES or key in loot.boxes():
            return self._box(BOXES.get(key, key), NEAR, right)
        key = people.find(SHORT.get(key, key), spawns.RECIPES)
        if key not in spawns.RECIPES:
            key = item_catalog.find(name, spawns.RECIPES) or key
        if key not in spawns.RECIPES:
            raise Refused(item_catalog.no_such(name, spawns.RECIPES))
        kind = people.kind_of(key)
        if kind == "item":
            box = self._part("loot", "items can only lie on the ground with ALTA_LOOT").drop({key: 1}, self._spot(NEAR, right))
            return self._note(box)
        return self._thing(key, FAR.get(kind, NEAR), right)

    def _spot(self, ahead: float, right: float, as_he_stands: bool = False) -> tuple:
        """A place on the ground, seen from where the player stands and looks. `as_he_stands` (OURS, the sacks of /kit): the map's
        height there, as much higher or lower as he stands himself than the map says where he is: the map keeps its slope, his feet
        say how high it really is. MEASURED 28 December 2026, 15:54:00: the sacks lay at the map's height, 342 to 676 on a slope.
        MEASURED in that session's 7512 reports: his body is within 50 of the map in 66 % of them, but 262 to 322 under it in all 123
        at that place: the map is about 3 m too high at that place, and so high over the ground hung the sacks."""
        from . import spawns, terrain
        x, y, z = spawns.in_front(self.world.player.position, ahead, right, 0.0, self.yaw)
        land = self._land()
        ground = land.at(x, y) if land else None
        if ground is None:
            return x, y, z
        feet = self.world.player.position
        if self._unread(land, *feet[:2]) and abs(feet[2] - (land.at(*feet[:2]) or feet[2])) > OFF_THE_MAP:
            ground += feet[2] - land.at(*feet[:2])           # nobody knows the ground of this place: as much higher as he stands
        elif as_he_stands and land.at(*feet[:2]) is not None:
            ground += feet[2] - land.at(*feet[:2])           # the same rule wherever he is: the map can be metres off anywhere
        return x, y, round(ground, 1)

    @staticmethod
    def _land():
        """The land with the settlements in it: the game shapes it anew there, at the Alcatraz lighthouse 8 m higher than the plain
        map. What /test and /spawn put there lay under the ground until 25 December (the owner's /test, run 110216)."""
        try:
            from . import settlement_ground
            return settlement_ground.ground() or terrain.land()
        except Exception as ex:  # noqa: BLE001 - then the height map alone
            log.warning("[COMMAND] no ground of the settlements: %s: %s", type(ex).__name__, ex)
            return terrain.land()

    @staticmethod
    def _unread(land, x: float, y: float) -> bool:
        """Is this in a settlement whose ground was never read?"""
        there = land._inside(x, y) if hasattr(land, "_squares") else None
        return there is not None and there[0] is None

    def _good_ground(self, x: float, y: float) -> bool:
        """Dry, not too steep, and not in a house as far as that is known."""
        land = self._land()
        return terrain.land().usable(x, y) if self._unread(land, x, y) else land.usable(x, y)

    def _thing(self, key: str, ahead: float, right: float) -> int:
        from . import spawns
        key = people.find(key, spawns.RECIPES)
        recipe = spawns.RECIPES[key]
        if recipe.kind == "animal" and animals.creature_of(recipe) is None:
            raise Refused(f"{key} has no body the server can send")
        try:
            one, = spawns.parse_spawns(key + "+")            # "+": with its scripts, or there is nothing to see
        except KeyError as ex:
            raise Refused(f"{key} cannot be shown yet: {ex.args[0] if ex.args else ex}") from None
        # He looks at the player. A shopkeeper looks to the side opposite to his yaw (SEEN runs 162232 and 004441, people.py).
        turn = 0.0 if "vendor" in key else 180.0
        spawn = replace(one, location=self._spot(ahead, right), yaw=round(self.yaw + turn, 1))
        self._make_room(self.world.bits_of(spawn))
        return self._note(self.world.add_thing(spawn).number)

    def _box(self, kind: str, ahead: float, right: float) -> int:
        boxes = self._part("loot", "boxes need ALTA_LOOT")
        self._make_room(self.world.THING_BITS)
        made = self._note(boxes.add_box(kind, self._spot(ahead, right), round(self.yaw + 180.0, 1)))
        if kind == "poi_main_chest":                     # what is in it goes by the size of its place, and here is none: without this it is empty
            boxes.boxes[made].stats = {"POI_Enemy_Bandit": 1.0, "POI_IsMedium": 1.0}
        return made

    def _note(self, made: int) -> int:
        self.placed.append(made)
        return made

    def _make_room(self, bits: int) -> None:
        """The wild animals fill what is free in the messages: the farthest of them make way."""
        world, life = self.world, self.world.life
        if world.room_bits is None or life is None:
            return
        shown = sorted(life.interest.numbers, key=lambda r: -math.dist(r.where(getattr(world, "life_clock", world.clock))[0][:2],
                                                                        world.player.position[:2]))
        kept = getattr(life.interest, "thrown_at", list)()                # whom a thrown weapon flies at stays (interest.Interest.thrown_at)
        for resident in shown:
            if world.used_bits() + bits <= world.thing_room:
                return
            if resident in kept:
                continue
            life.interest.hide_one(resident)

    @command("/despawn [last|all|placed|number]", "takes away what you look at, the last thing you spawned, all of them, one by its number, or "
             "placed: everything you put up or built, without giving it back")
    def cmd_despawn(self, rest: str) -> str:
        self.placed = [n for n in self.placed if n in self.world.things]
        what = rest.lower()
        if what == "all":
            gone = [n for n in self.placed if self._remove(n)]
            self.placed = []
            return f"{len(gone)} thing(s) that you spawned are gone"
        if what == "placed":
            placing = self._trade().placing
            gone = [n for n in placing.up if self._remove(n)]
            placing.up.clear()
            if placing.building is not None:
                placing.building.tidy()                  # the pieces of a house go with it
            return f"{len(gone)} thing(s) that you put up are gone"
        if what == "last":
            if not self.placed:
                raise Refused("nothing that you spawned is left")
            target = self.placed.pop()
        elif what:
            target = int(number(what, "last, all or a number from /nearby"))
        else:
            target = self._target()
        thing = self.world.things.get(target)
        if thing is None:
            raise Refused(f"there is nothing with the number {target}")
        self._remove(target)
        return f"{people.name_of(thing.key)} is gone"

    def _remove(self, target: int) -> bool:
        boxes = getattr(self.ds, "loot", None)
        if boxes is not None:
            boxes.boxes.pop(target, None)
        return self.world.remove_thing(target)

    def _target(self, people_only: bool = False) -> int:
        """The number of the thing on the crosshair, or the one next to it."""
        x, y, z = self.world.player.position
        start = (x, y, z + 160.0)                        # the eye, see combat.py
        way = combat.facing(self.pitch, self.yaw)
        end = tuple(p + TARGET_REACH * w for p, w in zip(start, way))
        best, fight = None, getattr(self.ds, "combat", None)            # animals too, when they can be hurt
        for n, thing in self.world.things.items():
            if people_only and people.kind_of(thing.key) not in ("npc", "vendor") and not (fight and fight._is_creature(thing)):
                continue
            away, along = combat.closest(start, end, thing.place, 0.0, 170.0)
            far = along * TARGET_REACH
            angle = math.degrees(math.atan2(max(0.0, away - 40.0), far)) if far > 1 else 180.0
            if along < 1.0 and angle <= TARGET_ANGLE and (best is None or (angle, far) < best[:2]):
                best = angle, far, n
        if best is None:
            raise Refused("you are not looking at " + ("anybody" if people_only else "anything the server put there"))
        return best[2]

    # -- the player --
    @command("/heal [20]", "gives you health back: all of it, or so much")
    def cmd_heal(self, rest: str) -> str:
        health = self.world.health
        if health.current <= 0 or not rest:
            health.restore()
        else:
            amount = number(rest)
            if amount <= 0:
                raise Refused("a number above 0")
            health.heal(amount)
        return f"Health: {health.current:g} of {health.maximum:g}"

    @command("/respawn", "full health; when you are down you wake up at once, where you would after dying")
    def cmd_respawn(self, rest: str) -> str:
        world = self.world
        if world.health.current > 0 or not world.health.waking:
            world.health.restore()
            return "Full health again."
        body = world.player.position
        world.respawn()
        return f"Full health again, {math.dist(body, world.player.position) / METRE:.0f} m from where you fell."

    @command("/damage 20 [target]", "takes health from you, or from the one you look at")
    def cmd_damage(self, rest: str) -> str:
        words = rest.split()
        amount = number(words[0]) if words else 0.0
        if amount <= 0:
            raise Refused("say how much, like /damage 20")
        if len(words) > 1:
            if words[1].lower() != "target":
                raise Refused("write /damage 20 for yourself or /damage 20 target for the one you look at")
            return self._hurt(self._target(people_only=True), amount)
        health = self.world.health
        self.world.hurt(amount, "the command /damage", "command")
        return f"Health: {health.current:g} of {health.maximum:g}"

    @command("/kill [target|all|animals|number]", "ends you, the one you look at, all bandits, all animals near, or one by its number")
    def cmd_kill(self, rest: str) -> str:
        what = rest.lower()
        if what in ("", "me"):
            return self._kill_player()
        fight = self._part("combat", "bandits can only be hurt with ALTA_COMBAT")
        if what in ("all", "animals"):
            targets = dict.fromkeys(n for n, *_ in fight.targets() if fight._is_creature(self.world.things[n]) == (what == "animals"))      # an animal is several
            return f"{sum(bool(fight.strike(n, 1e6)) for n in targets)} {'animal' if what == 'animals' else 'bandit'}(s) killed"
        if what.isdecimal():
            if int(what) not in self.world.things:
                raise Refused(f"there is nothing with the number {what}; /nearby tells the numbers")
            return self._hurt(int(what), 1e6)
        if what != "target":
            raise Refused("write /kill, /kill target, /kill all, /kill animals or /kill and a number")
        return self._hurt(self._target(people_only=True), 1e6)

    def _kill_player(self) -> str:
        """What comes next depends on ALTA_DOWNED (on in a normal start) and ALTA_PLAYER_DEATH, see health.py."""
        from .health import DOWN_SECONDS, RESPAWN_SECONDS
        health = self.world.health
        if health.current <= 0:
            return "You are down already. /respawn gets you up at once."
        self.world.hurt(health.current, "the command /kill", "command")
        if health.downed and health.downed.phase == "dead":
            return "You are dead at once: you were injured. The button Respawn comes in 5 seconds, or /respawn gets you up now."
        if health.downed:
            return (f"You bleed out for {health.downed.bleed_seconds:g} seconds. Hold Give Up for "
                    f"{health.downed.give_up_seconds:g} seconds to end it sooner. /respawn gets you up at once.")
        if health.dead:
            return f"You are dead. You are back in {RESPAWN_SECONDS:g} seconds, or at once with /respawn."
        return f"You are down. You get up again by yourself in {DOWN_SECONDS:g} seconds."

    def _hurt(self, target: int, amount: float) -> str:
        fight, thing = self._part("combat", "bandits can only be hurt with ALTA_COMBAT"), self.world.things[target]
        if not fight.strike(target, amount):
            raise Refused(f"{people.name_of(thing.key)} cannot be hurt")
        return f"{people.name_of(thing.key)}: " + (f"{thing.health:g} health left" if thing.health else "dead")

    @command("/money [500]", "adds so much to your money (-500 takes it, =500 sets it); alone it tells what you have")
    def cmd_money(self, rest: str) -> str:
        purse = getattr(self.panels, "purse", None)
        if purse is None:
            raise Refused("the money is switched off (ALTA_MONEY)")
        have = purse.amounts.get(CASH, 0.0)
        if rest:
            amount = number(rest.lstrip("=$ "))
            purse.amounts[CASH] = round(min(1e6, max(0.0, amount if rest.startswith("=") else have + amount)), 2)
            self.panels._changed()
        return f"Money: {purse.amounts.get(CASH, 0.0):.2f}"

    # -- weapons and the backpack --
    def _weapons(self):
        from .weapons import WeaponAnimation
        if not isinstance(self.anim, WeaponAnimation):
            raise Refused("weapons are switched off (ALTA_WEAPON)")
        return self.anim

    @command("/equip rifle_bolt_action", "takes a weapon in your hands, out of the backpack or a new one")
    def cmd_equip(self, rest: str) -> str:
        from . import weapons
        anim, moves = self._weapons(), self._part("item_moves", "there is no backpack")
        if not rest:
            raise Refused("say which, like /equip rifle_bolt_action")
        item_of = {weapons.weapon_of(k): k for k in inventory.ITEMS if weapons.weapon_of(k)}
        key = re.sub(r"[\s\-]+", "_", rest.lower())
        if key not in item_of:
            item = item_catalog.find(rest, inventory.ITEMS) or item_catalog.guess(rest, inventory.ITEMS)
            key = weapons.weapon_of(item) if item else None
            if key is None:
                raise Refused(f"{item or rest} cannot be held yet; these can: {', '.join(sorted(item_of))}")
        why = weapons.why_not(key)
        if why:
            raise Refused(why)
        slot = next((n for n, k in anim.slots.items() if k == key), None)
        if slot is not None:
            anim.select(slot)
            return f"{key} is in your hands (key {slot})"
        if self._from_backpack(moves, item_of[key]):
            return f"{key} comes out of your backpack"
        said = self._part("giver", "there is no backpack").try_give(item_of[key], 1.0)
        if not said.startswith("Given"):
            return said
        self.world.at(self.world.clock + AFTER_GIVING, lambda: self._new_in_hand(moves, item_of[key], key))
        return f"{key} is on its way to your hands"

    def _new_in_hand(self, moves, item: str, key: str) -> None:
        """A gun that /equip itself made comes loaded: with ALTA_AMMO a new one is empty, and a test then pulls a dead trigger."""
        at = next((n for n, (_, k, _) in self.world.bag.slots.items() if k == item), None)
        anim = self.anim
        if at is None:
            return
        from . import weapons
        entity, rounds = self.world.bag.slots[at][0], weapons.WEAPONS[key].rounds
        if rounds and entity not in anim.put_away:
            anim.put_away[entity] = rounds
        self._from_backpack(moves, item)

    def _from_backpack(self, moves, item: str) -> bool:
        at = next((n for n, (_, k, _) in self.world.bag.slots.items() if k == item), None)
        if at is None:
            return False
        return moves._try("a command", lambda: moves.use(self.world.bag, at))

    @command("/ammo [100 | what | use <kind>]", "loads the gun in your hands and puts so much of its ammunition in the backpack; what, use: "
                                              "the kind of round it takes")
    def cmd_ammo(self, rest: str) -> str:
        anim = self._weapons()
        word, _, kind = rest.partition(" ")
        if word in ("use", "what"):                      # ALTA_AMMO: the kind of round
            try:
                return anim.choose_ammo(kind.strip()) if word == "use" and kind.strip() else anim.ammo_report()
            except ValueError as ex:
                raise Refused(str(ex)) from None
        w, slot = anim.held, anim.slot
        if w is None or not w.rounds:
            raise Refused("take a gun in your hands first")
        anim.rounds[slot] = w.rounds
        said = f"{anim.slots[slot]} is loaded: {w.rounds} of {w.rounds}"
        if rest:
            count = number(rest)
            if count < 1:
                raise Refused("a number above 0")
            kinds = item_catalog.rows().get(anim.slots[slot], {}).get("ammo") or ()
            if kinds:
                said += ". " + self._part("giver", "there is no backpack").try_give(kinds[0], float(int(count)))
        return said

    @command("/clearinventory", "empties the backpack, except what you locked")
    def cmd_clearinventory(self, rest: str) -> str:
        bag = self.world.bag
        if bag is None or self.panels is None:
            raise Refused("there is no backpack")
        going = [n for n in bag.slots if n not in bag.locked]
        for n in going:
            del bag.slots[n]
        self.panels._changed()
        return f"{len(going)} slot(s) emptied" + (f", {len(bag.slots)} locked one(s) kept" if bag.slots else "")

    # -- looking about --
    def _way(self, place) -> str:
        """"17 m ahead" of the player, for the way he looks."""
        x, y = self.world.player.position[:2]
        far = math.dist((x, y), place[:2])
        off = (math.degrees(math.atan2(place[1] - y, place[0] - x)) - self.yaw + 180.0) % 360.0 - 180.0
        side = ("ahead" if abs(off) <= 30 else "behind" if abs(off) >= 150 else "right" if off > 0 else "left")
        return f"{far / METRE:.0f} m {side}"

    @command("/window map", "opens a window without its key, or closes it; alone it tells which there are")
    def cmd_window(self, rest: str) -> str:
        panels, name = self._part("panels", "the windows are switched off (ALTA_PANELS)"), rest.lower()
        known = ["inventory", *(n for n in panels.windows if n != "inventory")]
        if not name:
            return f"Windows: {', '.join(known)}. Open: {', '.join(panels.shown) or 'none'}"
        if name not in known:
            raise Refused(f"there is no window {name}; there are {', '.join(known)}")
        panels.toggle(name)
        from . import company_page                       # ALTA_COMPANY_PAGE: that one is a page of the list window
        shown = name in panels.shown or company_page.shown(name)
        return f"The window {name} is {'open' if shown else 'closed'}"

    @command("/coords", "where you are and which way you look")
    def cmd_coords(self, rest: str) -> str:
        x, y, z = self.world.player.position
        start = self.world.start or self.world.player.position
        return (f"x {x:.0f}, y {y:.0f}, height {z:.0f}; {math.dist((x, y), start[:2]) / METRE:.0f} m from the start, looking "
                f"{WAYS[round(self.yaw / 45.0) % 8]} (yaw {self.yaw:.0f}, pitch {self.pitch:.0f})")

    @command("/tp [150 | back | start | x y]", "moves you that many metres ahead; also /tp back, /tp start and /tp x y [height]")
    def cmd_tp(self, rest: str) -> str:
        words, here = rest.lower().split(), self.world.player.position
        if self.world.health.current <= 0:
            raise Refused("you are down, get up first (/respawn)")
        tracker = getattr(self.ds, "body_tracker", None)
        if tracker is not None and not tracker.place_known():          # /tp back would put you into the ground
            raise Refused("you are crouching, or the view is just changing: stand up and try again")
        if words == ["back"]:
            if self.left is None:
                raise Refused("you were not moved yet")
            place = self.left
        elif words == ["start"]:
            place = self.world.start_place()
        elif len(words) == 1:
            far, way = number(words[0], "a distance in metres") * METRE, math.radians(self.yaw)
            place = self._on_the_ground(here[0] + far * math.cos(way), here[1] + far * math.sin(way))
            if abs(far) <= SAME_FLOOR and place[2] < here[2] <= place[2] + STOREY:       # a floor the height map does not know
                place = (*place[:2], here[2] + OVER_THE_MAP)     # (SEEN 075127: under the saloon's): from there one falls a little
        elif len(words) in (2, 3):
            place = tuple(number(w, "a place") for w in words)
            place = place if len(place) == 3 else self._on_the_ground(*place)
        else:
            raise Refused("say how many metres ahead, like /tp 150, or /tp back, /tp start, /tp x y")
        if not self.world.move_player(place):
            raise Refused("the game cannot move you right now: you are not in the world yet, or the last move is not over")
        self.left = here
        from . import view_test
        view_test.let_go(self.ds)                        # test runs only: a turn from before must not go on there
        return f"You are moved {math.dist(here, place) / METRE:.0f} m. The ground there can take some seconds. /tp back returns you."

    @staticmethod
    def _on_the_ground(x: float, y: float) -> tuple[float, float, float]:
        ground = terrain.land()
        if ground is None:
            raise Refused("the ground heights are missing (data/terrain_map.bin): give the height too, /tp x y height")
        if not ground.usable(x, y):
            raise Refused("there is water, a steep slope or the end of the map: turn, or take another distance")
        z = ground.at(x, y)
        try:                                               # a settlement's levelled ground can lie metres above the height map (SEEN 043941)
            from . import settlement_ground
            built = settlement_ground.ground()
            level = built(x, y) if built is not None else None
            z = z if level is None else max(z, level)
        except Exception as ex:  # noqa: BLE001 - then the height map alone
            log.warning("[COMMAND] no ground of the settlements: %s: %s", type(ex).__name__, ex)
        return x, y, z + OVER_THE_MAP

    @command("/entities", "how much is in the world")
    def cmd_entities(self, rest: str) -> str:
        wild = set(self.world.life.interest.numbers.values()) if self.world.life else set()
        counts: dict[str, int] = {}
        for n, thing in self.world.things.items():
            kind = "wild animals" if n in wild else {"npc": "people", "vendor": "people", "animal": "placed animals", "prop": "things",
                                                     "building": "buildings", "item": "items"}.get(people.kind_of(thing.key), "others")
            counts[kind] = counts.get(kind, 0) + 1
        said = f"{len(self.world.things)} in the world" + (": " if counts else "") + ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
        room, used = self.world.thing_room, self.world.used_bits()
        return said + (f"; {100 * used / room:.0f}% of the room for them is used ({used} of {room} bits)" if room else "")

    @command("/nearby [20]", "the nearest things, with their numbers for /despawn")
    def cmd_nearby(self, rest: str) -> str:
        many = int(number(rest)) if rest else 8
        x, y = self.world.player.position[:2]
        near = sorted(self.world.things.values(), key=lambda t: math.dist(t.place[:2], (x, y)))[:max(1, min(many, 50))]
        dead = getattr(getattr(self.ds, "combat", None), "dead", ())
        boxes = getattr(getattr(self.ds, "lost_gear", None), "things", ())       # drawn with the carrier of a stone (coffin.py)
        return "; ".join(f"{t.number} {'your lost things' if t.number in boxes else people.name_of(t.key)} {self._way(t.place)}" + (" (dead)" if t.number in dead else "") for t in near) \
            or "Nothing is here"

    @command("/population", "how many wild animals live around you")
    def cmd_population(self, rest: str) -> str:
        life = self.world.life
        if life is None:
            raise Refused("no animals live here (ALTA_WILDLIFE)")
        kinds: dict[str, int] = {}
        for resident in life.grid:
            kinds[resident.spawn.recipe] = kinds.get(resident.spawn.recipe, 0) + 1
        return (f"{len(life.grid)} wild animals live around you ({', '.join(f'{n} {k}' for k, n in sorted(kinds.items())) or 'none'}), "
                f"{len(life.interest.numbers)} are near enough to see") + (
                    "; they are frozen" if animals.own_time.since is not None else "")

    @command("/freezeai [on|off]", "animals stand still and bandits hold their fire, or go on")
    def cmd_freezeai(self, rest: str) -> str:
        what = rest.lower()
        if what not in ("", "on", "off"):
            raise Refused("write /freezeai, /freezeai on or /freezeai off")
        if what == "on" or (not what and animals.own_time.since is None):
            animals.own_time.freeze(self.frame)
            self.ds.ai_frozen = True
            return "The animals stand still and the bandits hold their fire. /freezeai again lets them go on."
        animals.own_time.go_on(self.frame)
        self.ds.ai_frozen = False
        return "The animals and the bandits go on."

    @command("/debuginfo [on | off]", "the server's own messages in this chat box, on or off; alone: the other way round")
    def cmd_debuginfo(self, rest: str) -> str:
        from . import chat
        word = rest.lower()
        if word not in ("", "on", "off"):
            raise Refused("say /debuginfo, /debuginfo on or /debuginfo off")
        on = word == "on" if word else not chat.messages_on()
        chat.show_messages(on)
        if not on and getattr(self.panels, "chat", None) is not None:
            self.panels.chat.lines.clear()               # what still waited does not come any more
        log.info("[CHAT] the server's messages are %s", "on" if on else "off")
        return ("Server messages are on. /debuginfo turns them off." if on else
                "Server messages are off. What you type is still answered.")

    @command("/debug", "how the server is doing")
    def cmd_debug(self, rest: str) -> str:
        world, ds = self.world, self.ds
        parts = [f"world {world.clock:.0f} s old", f"{getattr(ds, 'heartbeats_sent', 0)} updates sent",
                 f"{getattr(ds, 'errors', 0)} errors", f"health {world.health.current:g} of {world.health.maximum:g}"]
        held = getattr(self.anim, "held", None)
        if held is not None:
            left = f" {self.anim.rounds[self.anim.slot]} of {held.rounds}" if held.rounds else ""
            parts.append(f"in hand {self.anim.slots[self.anim.slot]}{left}")
        fight = getattr(ds, "combat", None)
        if fight is not None:
            beasts = getattr(fight, "beasts", 0)
            parts.append(f"{fight.kills - beasts} bandit(s) killed" + (f", {beasts} animal(s)" if beasts else ""))
        return "; ".join(parts) + "\n" + self.cmd_entities("")
