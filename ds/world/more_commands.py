"""/played, /unstuck, /startover, and the game's own words for things the server can do (25 December 2026, swarm 13 worker 15).
commands.Commands takes MoreCommands in, as it does trade_commands.TradeCommands. Nothing here sends the game a new form.

/played     READ (DR_Component_UserMessages): "Played {0} hr {1} min" from an hour on, "Played {0} min" before. The seconds are counted
            here, while the player is in, and are the character's ("played" in progress_save's register). A save from before begins at 0.
/players    READ (DR_Player_ConsoleCommands, Players.List): "List all player names". OURS: how many are in and for how long, and no names: an answer
            stands in the server's log, and no name of a player may.
/unstuck    READ (DR_Player_Support): 30 s of waiting, "Searching for safe location", then the nearest good spot within 50 m (20 m in a
            mine): at most 40 degrees steep, 2.5 m of room each way, nearer is better, 0.25 m above the ground. OURS: the game holds the player
            fast meanwhile; here walking away calls it off. Spots they have walked on come first: those are certainly free.
/startover  start_over.py
/go         go_to.py, OURS: in front of a tree, a chest or a place, to try something out
/kit        kit.py, OURS: every kind of thing to try out
/teleport   teleport.py, OURS: to any place of the map by its name or kind, and the list of them
/switches   OURS: what is switched on in this server. It only looks

  ALTA_GAME_COMMANDS=1   off by default. The game's own words are understood: /wave, /hattip ... play that emote (as /emote wave does),
                         and what the game's console sends (ServerScriptConsoleCommandExec) and stands in CONSOLE is done by the
                         command of ours that means the same. READ: the names. UNKNOWN: whether this game ever sends one but its
                         logout. What is not in the list is never carried out, only counted in the log. Needs ALTA_GIVE_COMMANDS."""
from __future__ import annotations

import logging
import math
import re

from .. import switches

log = logging.getLogger("ds.commands")

WAIT = 30.0                                              # READ: UnstuckTime
FAR, FAR_IN_MINE, STEEP, ROOM, LIFT = 5_000.0, 2_000.0, 40.0, 125.0, 25.0       # READ; ROOM: half of 250 units
LEAST, AWAY = 300.0, 300.0                               # OURS: the spot is not where they stand; walking so far calls it off
RING, WAYS = 200.0, 16                                   # OURS: how close the search looks
SEARCHING = "Searching for safe location"                # READ

# What may come from the game's console -> our command. "{}" is what came with it. Nothing else is ever done.
CONSOLE = {
    "played": "played", "support.unstuck": "unstuck", "createitem": "give {item}", "ci": "give {item}",
    "gold": "money {}", "silver": "money {}", "cash": "money {}", "killallai": "kill all", "destroyallcombatai": "kill all",
    "spawnentity": "spawn {item}", "se": "spawn {item}", "destroyentity": "despawn",
    "climate.setweather": "weather {weather}", "climate.clearweather": "weather clear", "climate.nextweather": "weather next",
    "worldtime.sethour": "time {}", "worldtime.daytimestart": "time 6", "teleport.to": "tp {place}", "god": "god",
    "item.repairall": "repair", "bug": "bug", "bugquick": "bug",
    # swarm 13, second round. Only what a command of ours does already; each name and what it does READ in the game's own scripts
    "players.list": "players", "respawn": "respawn", "suicide": "kill", "revive": "heal", "waypoint.clear": "waypoint off", "worldtime": "time",
    "worldtime.nextday": "time 6", "worldtime.daytimeend": "time dusk", "worldtime.twilightstart": "time dusk", "worldtime.twilightend": "time dawn",
    "jobs.abandon": "job abandon", "jobs.reroll": "job reset", "jobs.resetcooldown": "job reset", "mail.show": "mail open",
    "emote.play": "emote {emote}", "hunger.pause": "hunger 45", "tutorial.complete": "tip skip",
    "discoverable.discoverall": "explored all", "zones.unlockallsubzones": "explored all", "discoverable.undiscoverall": "explored none",
    "invasions.start": "event invasion", "invasions.forcestartnearest": "event invasion",
    "missions.dungeon.start": "bunker here", "missions.dungeon.addcredit": "bunker intel", "missions.dungeon.fail": "bunker stop",
    "fasttravel": "coach list", "recovercorpse": "lostgear", "unlimitedammo": "ammo 100", "ranch.createempty": "build ranch"}
HONEST = {"hunger.pause": " (It is not held there: this was /hunger 45.)", "unlimitedammo": " (It does run out: this was /ammo 100.)",
          "ranch.createempty": " (Nothing is a gift here: this was /build ranch.)", "recovercorpse": " (They have to be fetched: this was /lostgear.)"}


def on() -> bool:
    return switches.on("ALTA_GAME_COMMANDS")


def command(usage: str, what: str):                      # as in commands.py, which takes this module in
    def mark(method):
        method.usage, method.what = usage, what
        return method
    return mark


class Played:
    """The seconds this character was in the world, over all games."""

    def __init__(self, world) -> None:
        self.world, self.before, self.since = world, 0.0, float(world.life_clock)

    def seconds(self) -> float:
        return self.before + max(0.0, float(self.world.life_clock) - self.since)

    def dump(self) -> dict:
        return {"seconds": round(self.seconds(), 1)}

    def load(self, saved) -> None:
        seconds = float(saved["seconds"])
        self.before = seconds if 0.0 <= seconds < 1e9 else 0.0


def played_text(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"Played {minutes // 60} hr {minutes % 60} min" if seconds >= 3600 else f"Played {minutes} min"


def visit_text(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60} hr {minutes % 60} min" if minutes >= 60 else f"{minutes} min" if minutes else "less than a minute"


def joined(server) -> None:
    """Called by server._join_windows at every join."""
    from . import progress_save
    server.played = played = Played(server.world)
    progress_save.keep(progress_save.character_register(server), "played", played.dump, played.load)


# --- a safe spot --------------------------------------------------------------------------------------------------------
def _roomy(ground, x: float, y: float) -> bool:
    if any(not ground.usable(x + dx, y + dy) for dx in (-ROOM, 0.0, ROOM) for dy in (-ROOM, 0.0, ROOM)):
        return False
    slope = ground.slope(x, y)
    return slope is not None and slope <= STEEP


def _free(x: float, y: float) -> bool:
    """No tree or rock that is known stands there."""
    from . import foliage
    known = foliage.load()
    return known is None or not any(one.kind != "pick" and one.far(x, y) < one.radius + 100.0 for one in known.around(x, y, 700.0))


def safe_spot(server) -> tuple | None:
    """Where /unstuck puts them down; None: nothing good is near."""
    from . import respawn, settlement_ground, terrain
    world, here = server.world, tuple(server.world.player.position)
    mine = getattr(getattr(server, "trade", None), "mine", None)
    under = bool(mine is not None and hasattr(mine, "inside") and mine.inside(*here[:2]))
    far, enemies = FAR_IN_MINE if under else FAR, respawn.dangers(world)
    trail = getattr(world, "trail", None)
    walked = [tuple(p) for p in (*getattr(trail, "points", ()), *getattr(trail, "safe", ()))
              if LEAST <= math.dist(p[:2], here[:2]) <= far]
    spot = respawn.nearest(here, respawn.clear_of(walked, enemies))
    if spot is not None:
        return (*spot[:2], spot[2] + LIFT)
    land = terrain.land()
    ground = None if land is None or under else settlement_ground.ground() or land
    if ground is None:
        return None
    for ring in range(math.ceil(LEAST / RING), int(far / RING) + 1):
        for n in range(WAYS):
            x, y = (h + ring * RING * f(math.tau * n / WAYS) for h, f in zip(here, (math.cos, math.sin)))
            if _roomy(ground, x, y) and _free(x, y) and respawn.clear_of([(x, y)], enemies):
                return x, y, max(ground(x, y), land.at(x, y) or -math.inf) + LIFT
    return None


class Search:
    """One /unstuck under way."""

    def __init__(self, server) -> None:
        self.server, self.world, self.off = server, server.world, False
        self.at, self.join = tuple(server.world.player.position), server.commands

    def end(self) -> None:
        """WAIT is over. Called by the world's clock."""
        if self.off or getattr(self.server, "searching", None) is not self:
            return
        self.server.searching = None
        world = self.world
        if self.server.commands is not self.join or self.server.world is not world or world.player is None:
            return                                       # another join
        if world.health.current <= 0:
            return self._tell("The search for a safe place is over: you are down.")
        if math.dist(world.player.position[:2], self.at[:2]) > AWAY:
            return self._tell("The search for a safe place was called off: you walked away, so you are not stuck.")
        try:
            spot = safe_spot(self.server)
        except Exception as ex:  # noqa: BLE001 - a search must not stop the world
            log.warning("[COMMAND] /unstuck: %s: %s", type(ex).__name__, ex)
            spot = None
        if spot is None:
            return self._tell("There is no safe place near. /tp start brings you to the start place.")
        if not world.move_player(spot):
            return self._tell("The game cannot move you right now. Try /unstuck again.")
        self._tell(f"You are moved {math.dist(self.at, spot) / 100:.0f} m, to safe ground.")

    def _tell(self, text: str) -> None:
        from . import hud_status
        log.info("[COMMAND] /unstuck: %s", text)
        chat = getattr(getattr(self.server, "panels", None), "chat", None)
        if chat is not None:
            chat.lines.answer([text])
        elif not hud_status.hint(text):
            log.info("[COMMAND] nobody could be told")


class MoreCommands:
    @command("/bug bow looks wrong", "notes what is wrong, with the time, where you are, what you hold and the end of the server's log; alone: what is noted")
    def cmd_bug(self, rest: str) -> str:
        from . import bug_notes
        return bug_notes.answer(self, rest)

    @command("/note a fence would look good here", "keeps a thought of yours, with the time, where you are, what you hold and what you look at; alone: what is noted. For what is wrong: /bug")
    def cmd_note(self, rest: str) -> str:
        from . import bug_notes
        return bug_notes.answer_note(self, rest)

    @command("/area [list | go chests | fight on | off]", "the test area, only with run_test_area.bat: a street of stands with shops, horses, chests, "
             "benches, animals and bandits, each with its label; list: what there is; go: to one of them; fight on: bandits begin by themselves")
    def cmd_area(self, rest: str) -> str:
        from . import trial_area
        return trial_area.answer(self, rest)

    @command("/kit [list | guns | tools | pistolmods | riflemods | clothes | food | materials | build | fish | horse | other]", "everything there is "
             "to try out: the most needed goes into your backpack, the rest lies in sacks in front of you; with a word: only that, into your backpack")
    def cmd_kit(self, rest: str) -> str:
        from . import kit
        return kit.answer(self, rest)

    @command("/teleport [list | list towns | towns | blackwell | danger 4 mines | 3 | waypoint | ranch | camp | job | start | back]", "to a place of the "
             "map: the nearest of a kind, one by its name, or a number of the last list; list: the words there are, with a word the places")
    def cmd_teleport(self, rest: str) -> str:
        from . import teleport
        from .commands import Refused
        try:
            return teleport.answer(self, rest)
        except Refused:
            raise
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/played", "how long you have played this character")
    def cmd_played(self, rest: str) -> str:
        played = getattr(self.ds, "played", None)
        if played is None:
            from .commands import Refused
            raise Refused("the time is not counted in this game; the log says why")
        return played_text(played.seconds())

    @command("/players", "how many players are in, and for how long")
    def cmd_players(self, rest: str) -> str:
        front = getattr(self.ds, "front", None)          # second_player.Front; None: one player, the usual server
        servers = [s for s in (front.servers.values() if front is not None else (self.ds,)) if s is not None and s.world_ready]
        lines = []
        for one in servers:
            played = getattr(one, "played", None)
            here = max(0.0, float(played.world.life_clock) - played.since) if played is not None else None
            lines.append(("You" if one is self.ds else "Another player") + ("" if here is None else f": here for {visit_text(here)}"))
        lines.sort(key=lambda line: not line.startswith("You"))
        return f"{len(lines)} player{'' if len(lines) == 1 else 's'} in. " + ". ".join(lines) + "."

    @command("/unstuck [stop]", "stuck in a rock or a wall: stand still for 30 seconds and you are put on safe ground near by; stop ends the search")
    def cmd_unstuck(self, rest: str) -> str:
        from . import hud_status
        from .commands import Refused
        now = getattr(self.ds, "searching", None)
        now = now if now is not None and now.join is self else None
        if rest.lower() in ("stop", "off", "cancel"):
            if now is None:
                raise Refused("no search is under way")
            now.off, self.ds.searching = True, None
            return "The search is called off."
        if rest:
            raise Refused("say /unstuck, or /unstuck stop")
        if self.world.health.current <= 0:
            raise Refused("you are down (/respawn)")
        if now is not None:
            return "The search is under way already: stand still. /unstuck stop ends it."
        self.ds.searching = search = Search(self.ds)
        self.world.at(self.world.clock + WAIT, search.end)
        hud_status.hint(SEARCHING)
        return f"{SEARCHING}: stand still for {WAIT:.0f} seconds. /unstuck stop ends it."

    @command("/startover [character yes | world yes | character back yes | off]", "a new character in this world, or a new world for this "
             "character, from the next start of the server on; the old one is put aside and can come back")
    def cmd_startover(self, rest: str) -> str:
        from . import start_over
        return start_over.ask(self._part("keeper", "saving is off for this server: every start is a new one"), rest)


    @command("/go tree | rock | chest | barn 45", "puts you in front of the nearest one: a tree, a rock, a thing that stands here (also by its number), "
             "or a place of the map; a number behind it: so many metres from it")
    def cmd_go(self, rest: str) -> str:
        from . import go_to
        from .commands import Refused
        try:
            return go_to.command(self, rest)
        except Refused:
            raise
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/switches [glider]", "what is switched on in this server; with a word every setting with it in its name, on or not")
    def cmd_switches(self, rest: str) -> str:
        said = switches.report(rest)
        return said if len(said) <= 1200 else said[:1200].rsplit("; ", 1)[0] + "; ... Say a word of the name to see fewer."


# --- the game's own words -----------------------------------------------------------------------------------------------
def slash_word(word: str) -> str | None:
    """HOOK, commands.Commands.run, for a word that is no command of ours. The answer; None: not one of the game's either."""
    if not on():
        return None
    if word in ("feedback", "support"):             # /bug is a command of ours (bug_notes.py)
        return "There is nobody to send it to: this server is only yours. What happened stands in the server's log."
    from . import emotes
    return emotes.command(word) if emotes.find(word) else None


def _item(text: str) -> str:
    """"CreateItem /Game/.../DCR_X.DCR_X, 3" -> "x 3": the key of ours for it."""
    from . import inventory
    asset, _, count = (part.strip().strip("\"'").strip() for part in text.partition(","))
    m = re.search(r"/Game/[^\"']+", asset)
    if m is not None:
        asset = next((key for key, row in inventory.ITEMS.items() if row["asset"].lower() == m[0].lower()), "")
    if not asset or not re.fullmatch(r"[\w ]{1,80}", asset) or not re.fullmatch(r"\d{0,6}", count):
        raise ValueError("there is no such item")
    return f"{asset} {count}".strip()


def translate(line: str) -> str | None:
    """A line of the game's console -> our command, without its slash. None: not in the list. ValueError: in it, but not understood."""
    m = re.fullmatch(r" *([A-Za-z.]{1,40})(?: +(.{0,300}?))? *", line)
    form = CONSOLE.get(m[1].lower()) if m else None
    if form is None:
        return None
    rest = (m[2] or "").strip()
    if form.endswith("{}"):
        if not re.fullmatch(r"-?\d{1,7}(\.\d{1,3})?", rest):
            raise ValueError("a number belongs behind it")
        return form.format(rest)
    if form.endswith("{item}"):
        return form.format(item=_item(rest))
    if form.endswith("{weather}"):
        kind = re.fullmatch(r"\"?(?:STUI_Weather_)?(\w{1,40})\"?", rest)
        if kind is None:
            raise ValueError("the name of a weather belongs behind it")
        return form.format(weather=kind[1].replace("_", " "))
    if form.endswith("{emote}"):
        name = re.fullmatch(r"\"?(?:/Game/[\w/]{1,120}\.)?(?:STUI_Emote_)?(\w{1,40})\"?", rest)
        if name is None:
            raise ValueError("the name of an emote belongs behind it")
        return form.format(emote=name[1])
    if form.endswith("{place}"):
        numbers = re.findall(r"-?\d+(?:\.\d+)?", rest)
        if len(numbers) not in (2, 3):
            raise ValueError("a place belongs behind it")
        return form.format(place=" ".join(numbers))
    return form


def console(server, line: str) -> str | None:
    """HOOK, server._menu_logout, for a console line that is not the logout. -> what the player reads; None: nothing is done."""
    if not on():
        return None
    try:
        ours = translate(line)
    except ValueError as ex:
        return f"Not done: {ex}."
    if ours is None:
        log.info("[COMMAND] the game's console sent a word that is not in the list (%d letters): nothing is done", len(line))
        return None
    said = server._command("/" + ours)
    return said and said + HONEST.get(line.split()[0].lower(), "")
