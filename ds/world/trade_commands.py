"""The chat commands of crafting, shops and placing: /recipes, /craft, /shop, /buy, /sell, /buyback, /place.

commands.Commands takes them in as a base class. They need `ds.trade` (trade.Trade), which is there with ALTA_TRADE=1."""
from __future__ import annotations

import re

from . import give
from .trade import Refused

OFF = "crafting, shops and placing are switched off (start the server with run_server.bat, or ALTA_TRADE=1)"


def command(usage: str, what: str):                      # as in commands.py, which takes this module in
    def mark(method):
        method.usage, method.what = usage, what
        return method
    return mark


def whole(count: float) -> int:
    if count != int(count) or count < 1:
        raise Refused(f"{count:g} is not a whole number")
    return int(count)


class TradeCommands:
    def _trade(self):
        trade = getattr(self.ds, "trade", None)
        if trade is None:
            raise Refused(OFF)
        trade.yaw = self.yaw
        return trade

    @command("/fire [3]", "pulls the trigger of what is in your hand, once or so many times: for a test run nobody sits at")
    def cmd_fire(self, rest: str) -> str:
        anim = self.anim
        weapon = getattr(anim, "held", None)
        if weapon is None or not getattr(anim, "ready", False):
            raise Refused("nothing is in your hand, or it is still on its way there")
        times, wait = (whole(float(rest)) if rest else 1), (1.0 / weapon.rate if weapon.rate else weapon.windup + weapon.swing) + 0.05
        before = anim.shots

        def pull(left: int) -> None:
            anim._trigger_used = False
            anim._attack(anim.clock())
            if left > 1:
                self.world.at(self.world.clock + wait, lambda: pull(left - 1))
        pull(times)
        if anim.shots == before:
            raise Refused(f"{anim.slots[anim.slot]} did not go off: it is empty or reloading")
        return f"Pulled the trigger of {anim.slots[anim.slot]}" + (f", {times} times, one every {wait:.2f} seconds." if times > 1 else ".")

    # What is built, was not seen in the game yet and can be switched while the game runs: its setting is read at each use.
    TRIES = {"bang": ("ALTA_GUNFIRE_OWN", "your own gun's bang and flash"),
             "solid": ("ALTA_SOLID", "solid bodies, for whoever comes into the world from now on"),
             "arrow": ("ALTA_TRACER", "an arrow that flies when you shoot the bow", "arrow"),
             "tracer": ("ALTA_TRACER", "the tracer effect of your guns, without its two places", "plain"),
             "beam": ("ALTA_TRACER", "the tracer of your guns from the barrel to where the shot ends (the form never was in a game)", "beam"),
             "impact": ("ALTA_TRACER", "all of a shot: tracer, arrow, and the puff and sound where it hits", "beam,arrow,impact"),
             "arms": ("ALTA_GUN_ARMS", "the arms move while you reload or aim a gun"),
             "stab": ("ALTA_SPEAR_STAB", "the spear's stab as the game's own animation script names it")}

    @command("/try bang [off]", "switches on something that is built but not seen in the game yet, for this run of the server")
    def cmd_try(self, rest: str) -> str:
        import os
        name, _, off = rest.strip().lower().partition(" ")
        if name not in self.TRIES or off not in ("", "off"):
            raise Refused("say which: " + ", ".join(f"/try {k} ({what})" for k, (_s, what, *_v) in self.TRIES.items()))
        setting, what, *value = self.TRIES[name]
        os.environ[setting] = "0" if off else (value[0] if value else "1")
        return f"{what[0].upper()}{what[1:]}: {'off' if off else 'on'} until the server is closed."

    @command("/shore [take | go]", "how much wood and stone lies on the shore; take: the nearest one, as F does; go: to the nearest")
    def cmd_shore(self, rest: str) -> str:
        from . import beach
        shore = getattr(self.ds, "beach", None)
        if rest.strip().lower() == "go" and shore is not None:
            there = [f for f in shore.finds if f.back is None and f.square is None]         # also from far inland, where none is in the game
            tips = getattr(self.ds, "tutorial", None)
            if tips is not None and tips._way_to_debris(tips.current() or {"objectives": []}, near=0.0):      # the first tip asks for debris: not a rock
                there = [f for f in there if beach.KINDS[f.kind][2]] or there
            if there:
                x, y, _ = min(there, key=shore._far).place
                return self.cmd_tp(f"{x - 150:.0f} {y:.0f}")
        return beach.command(getattr(self.ds, "beach", None), rest)

    @command("/fish [cast 80 | pull | reel | auto | bait basic | gut | here | stop | spot | rain]", "fishing by chat: how your line stands, a cast, the pull at a bite, the reel, cutting a fish up")
    def cmd_fish(self, rest: str) -> str:
        return self._told("fishing", "fishing is off (ALTA_FISHING=1)", lambda f: f.command(rest, self.yaw))

    @command("/recipes [axe | learned | locked | learn <name>]", "what you can make here; with a name what it costs and where it is made; "
             "learned, locked, learn: the recipes you have read, have not, or read now (ALTA_LEARN)")
    def cmd_recipes(self, rest: str) -> str:
        from . import crafting, learning, track_recipe
        said = track_recipe.command(rest)                # ALTA_TRACK_RECIPE: /recipes track axe; None when off
        if said is not None:
            return said
        part = learning.now()                            # ALTA_LEARN: /recipes learned, /recipes locked [name], /recipes learn <name>
        if part is not None:
            word, _, more = rest.strip().partition(" ")
            if word.lower() == "learn":
                return part.command(more, getattr(self.world, "bag", None))
            here = {"hand", *self._trade().crafting.stations()}
            said = part.recipes_command(rest, {k: r for k, r in crafting.recipes().items() if here & set(r["by"])})
            if said is not None:
                return said
        return self._trade().crafting.listing(rest)

    @command("/craft [axe 2 | stop]", "makes something out of what is in your backpack; stop ends it and gives the rest back")
    def cmd_craft(self, rest: str) -> str:
        crafting = self._trade().crafting
        if not rest:
            return crafting.listing()
        if rest.lower() in ("stop", "cancel", "off"):
            return crafting.stop()
        name, count = give.read_order(rest)
        return crafting.start(crafting.find(name), whole(count))

    @command("/upgrade [buy]", "what the next upgrade of the station near you takes; buy pays it out of your backpack (ALTA_UPGRADES)")
    def cmd_upgrade(self, rest: str) -> str:
        from . import upgrades
        part = upgrades.of(self._trade())
        if part is None:
            raise Refused("station upgrades are off (ALTA_UPGRADES=1)")
        return part.command(rest)

    @command("/mine [dig]", "how your ranch's mine stands; dig: opens its next level, paid out of your backpack (ALTA_MINE)")
    def cmd_mine(self, rest: str) -> str:
        from . import mine
        part = mine.of(self._trade())
        if part is None:
            raise Refused("the mine is off (ALTA_MINE=1, with ALTA_BUILDING=1)")
        return part.command(rest)

    @command("/salvage [put axe | start | stop | take | back axe]", "the salvage station near you: takes a thing apart, part of what it was made of comes back (ALTA_SALVAGE)")
    def cmd_salvage(self, rest: str) -> str:
        from . import salvage
        part = salvage.of(self._trade())
        if part is None:
            raise Refused("the salvage station is off (ALTA_SALVAGE=1)")
        return part.command(rest)

    @command("/research [put axe | start | stop | take | back axe]", "the research station near you: uses a thing up, may give its recipe (ALTA_RESEARCH)")
    def cmd_research(self, rest: str) -> str:
        from . import research
        part = research.of(self._trade())
        if part is None:
            raise Refused("the research station is off (ALTA_RESEARCH=1)")
        return part.command(rest)

    @command("/shop [ammo | gun store | open | more | close]", "what the shopkeeper in front of you has: all, or one part; the one of an outpost "
             "can have another shop; open, more, close: the game's own shop window")
    def cmd_shop(self, rest: str) -> str:
        from . import shop_window                        # /shop open, /shop close, /shop more
        opened = shop_window.command(self._trade(), rest)
        return opened if opened is not None else self._trade().shops.look(rest)

    @command("/buy 3 [2]", "buys number 3 of the shelves, or something by its name; the second number is how often")
    def cmd_buy(self, rest: str) -> str:
        shops = self._trade().shops
        by_number = re.fullmatch(r"(\d+)(?:\s*[x*]?\s*(\d+))?", rest)
        if by_number:
            return shops.buy(by_number[1], int(by_number[2] or 1))
        name, count = give.read_order(rest)
        return shops.buy(name, whole(count))

    @command("/sell stone 20", "sells to the shopkeeper in front of you, without a number all of it; alone it tells what your things are worth")
    def cmd_sell(self, rest: str) -> str:
        shops = self._trade().shops
        if not rest:
            return shops.offer()
        name, count = give.read_order(rest)
        return shops.sell(name, None if name == rest else count)

    @command("/camp [put wood 20|take wood|take all|ship|fuel wood 5|fuel take|stations|dig|finds|logs]",
             "your storage box, the fuel of a station, digging, collectibles")
    def cmd_camp(self, rest: str) -> str:
        from . import storage
        return storage.camp(self._trade(), rest)

    @command("/buyback", "gets back what you sold last, for the same money")
    def cmd_buyback(self, rest: str) -> str:
        return self._trade().shops.buyback()

    @command("/place campfire", "puts something out of your backpack up in front of you; alone it tells what you have for that")
    def cmd_place(self, rest: str) -> str:
        return self._trade().placing.place(rest)

    @command("/build [cabin | cost cabin | ranch | claim | piece wall4m | furnish chair]",
             "builds one of the game's houses in front of you; ranch: founds a land claim; alone it lists what can be built")
    def cmd_build(self, rest: str) -> str:
        building = getattr(self._trade().placing, "building", None)
        if building is None:
            raise Refused("building is switched off (ALTA_BUILDING=1)")
        return building.command(rest)

    # ---- the reason to play (ds/world/progression.py starts the parts; each has its own switch) ----

    @command("/mod [list | add <mod> | remove <n>]", "the mods of the gun in your hand; add: one from your backpack goes in, at a Weapon Modification Table; remove: it comes out")
    def cmd_mod(self, rest: str) -> str:
        return self._told("weapon_mods", "weapon mods are off (ALTA_WEAPON_MODS=1)", lambda part: part.answer(rest))

    @command("/throw [list | use dynamite | spear]", "throws what is in your auxiliary slot where you look, like the key E; use: puts a thrown weapon there; spear: throws the spear in your hand; list: what you carry")
    def cmd_throw(self, rest: str) -> str:
        return self._told("throwing", "throwing is off (ALTA_THROW=1, with ALTA_COMBAT=1)", lambda t: t.command(rest))

    @command("/slots [put bandage | off e | light]", "what is in the slots of the keys Q, E and T; put: out of the backpack into its slot; off: back into the backpack; light: the torch in the hand or away, like the key T")
    def cmd_slots(self, rest: str) -> str:
        return self._told("quick_slots", "the slots are off (ALTA_QUICK_SLOTS=1)", lambda part: part.command(rest))

    def _told(self, name: str, why: str, do) -> str:
        part = getattr(self.ds, name, None)
        if part is None:
            raise Refused(why)
        try:
            return do(part)
        except Refused:
            raise
        except ValueError as ex:                         # the parts say what is wrong in a sentence for the player
            raise Refused(str(ex)) from None

    @command("/challenges [2 | personal | show 3 | done 3 | tier | pin 3 | unpin]", "the challenges of your tier and how far each is; show: one in full; tier: the company's tier; done: completes one, for a test; pin: "
             "shows one on the screen")
    def cmd_challenges(self, rest: str) -> str:
        word, _, more = rest.strip().partition(" ")
        if word.lower() == "tier":
            return self._told("tiers", "tiers are off (ALTA_PROGRESSION=1)", lambda t: t.status())
        if word.lower() in ("pin", "unpin"):             # ALTA_HUD_TRACK: the challenge on the game's own HUD
            from . import hud_track
            return self._told("challenges", "challenges are off (ALTA_CHALLENGES=1)",
                              lambda c: hud_track.command(c, word.lower(), more))
        do = {"show": lambda c: c.details(more), "done": lambda c: c.force(more)}.get(word.lower(), lambda c: c.listing(rest))
        return self._told("challenges", "challenges are off (ALTA_CHALLENGES=1)", do)

    @command("/mail [take 3 | take | open | close | test]", "your letters; take without a number takes what is in all of them; open, close: the "
             "game's own mail window; test: sends you a letter")
    def cmd_mail(self, rest: str) -> str:
        from . import mail_window                        # /mail open, /mail close, /mail test (ALTA_MAIL_WINDOW)
        opened = mail_window.command(rest)
        if opened is not None:
            return opened
        return self._told("mail", "mail is off (ALTA_MAIL=1)", lambda m: m.command(f"/mail {rest}".strip()) or "Say /mail.")

    @command("/job [list | 2 | take 2 | abandon | reset | open | close]", "your job; list: the jobs of the shopkeeper or board you stand at; reads, takes or gives up one; open, close: "
             "the job window")
    def cmd_job(self, rest: str) -> str:
        word, _, more = rest.strip().partition(" ")
        if word.lower() == "list":
            return self._told("jobs", "there are no jobs (ALTA_JOBS=1)", lambda j: j.listing(more))
        return self._told("jobs", "there are no jobs (ALTA_JOBS=1)", lambda j: j.command(rest))

    @command("/tip [off | on | skip | reset | all]", "the tutorial's current tip and what is left to do for it; all: how far you are")
    def cmd_tip(self, rest: str) -> str:
        why, word = "the tutorial is switched off (ALTA_TUTORIAL=1)", rest.strip().lower()
        if not word:
            return self._told("tutorial", why, lambda t: t.tip())
        return self._told("tutorial", why, lambda t: t.command("" if word == "all" else rest))

    @command("/outpost [new | list | stables | land]", "where the nearest outpost is: how far and in which direction; land: what this spot holds for the axe, the pickaxe and F")
    def cmd_outpost(self, rest: str) -> str:
        if rest.strip().lower() == "land":
            return self._told("gather", "gathering is off (ALTA_GATHER=1)", lambda g: g.describe())
        from . import outposts
        return outposts.command(self.ds, rest)

    @command("/coach [list | 2 | <name>]", "at a coach driver: the outposts he goes to and the fare; with a number or a name you pay and go (ALTA_STAGECOACH)")
    def cmd_coach(self, rest: str) -> str:
        from . import stagecoach
        coaches = stagecoach.of(self.world)
        if coaches is None:
            raise Refused("there are no coaches (ALTA_STAGECOACH=1, with ALTA_OUTPOSTS=1 and ALTA_TRADE=1)")
        return coaches.command(rest)

    @command("/gear [on hat_t2 | off hat | bag | put 3 | take 0 | stats | look | glide | launch]", "what you wear and its Defense; the extra bag; the glider")
    def cmd_gear(self, rest: str) -> str:
        return self._told("equipment", "equipment is off (ALTA_EQUIPMENT=1)", lambda e: e.answer(f"/gear {rest}".strip()))
