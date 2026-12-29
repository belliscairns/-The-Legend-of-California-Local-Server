"""The chat commands of gameplay.py's parts: /hunger, /horse (with mount, dismount, gait), /unequip, /repair.
commands.Commands takes this class in, as it does trade_commands.TradeCommands. Each says it is off without its switch."""
from __future__ import annotations


def command(usage: str, what: str):                      # as in commands.py, which takes this module in
    def mark(method):
        method.usage, method.what = usage, what
        return method
    return mark


class GameplayCommands:
    def _game(self, name: str, why: str, do) -> str:
        from .commands import Refused
        part = getattr(self.ds, name, None)
        if part is None:
            raise Refused(why)
        try:
            return do(part) or "Done."
        except Refused:
            raise
        except ValueError as ex:                         # the parts say what is wrong in a sentence for the player
            raise Refused(str(ex)) from None

    @command("/hunger [10]", "how hungry you are, the meal you had and what it does to your health; a number from 0 to 45 sets it")
    def cmd_hunger(self, rest: str) -> str:
        def do(s):
            if rest.strip():
                try:
                    amount = float(rest)
                except ValueError:
                    raise ValueError("Say a number from 0 to 45, like /hunger 10.") from None
                if not s.hunger.minimum <= amount <= s.hunger.maximum:
                    raise ValueError("Say a number from 0 to 45, like /hunger 10.")
                s.hunger.current = amount
                s.hunger.version += 1
            return s.status()
        return self._game("survival", "hunger is off (ALTA_SURVIVAL=1)", do)

    @command("/buff [bleed 5 | off]", "your buffs and ailments, and your comfort; with a name: shows that sign for so many seconds")
    def cmd_buff(self, rest: str) -> str:
        from . import buffs
        return buffs.command(rest)

    @command("/medical [bleed 10 | stop]", "what is switched on for bandages and medicine (ALTA_MEDICAL) and what you used; "
             "bleed 10: you bleed 10 health a second for 5 seconds, stop ends it")
    def cmd_medical(self, rest: str) -> str:
        from . import medical
        return medical.command(self.ds, rest)

    @command("/comfort [claim | sleep]", "your comfort, where it comes from and what it gives; claims the bed next to you, sleeps in it")
    def cmd_comfort(self, rest: str) -> str:
        from . import rest as resting
        return resting.command(rest)

    @command("/view [third | first]", "the view over your shoulder, and back to your own eyes (ALTA_VIEW)")
    def cmd_view(self, rest: str) -> str:
        from . import third_person
        return third_person.command(self.ds, rest)

    @command("/tent [place | fold]", "your tent: where it stands or that you carry it folded; place shows the folded one where you look, "
                                     "fold takes the standing one down (ALTA_TENT)")
    def cmd_tent(self, rest: str) -> str:
        from . import tent
        from .commands import Refused
        try:
            return tent.command(rest)
        except ValueError as ex:                         # the sentence for the player
            raise Refused(str(ex)) from None

    @command("/lawless", "where the nearest lawless land, contraband cache and black market are, and the contraband you carry (ALTA_LAWLESS)")
    def cmd_lawless(self, rest: str) -> str:
        from . import lawless
        from .commands import Refused
        if lawless.now() is None:
            raise Refused("there is no lawless land (ALTA_LAWLESS=1)")
        return lawless.now().answer(*self.world.player.position[:2])

    @command("/lostgear [abandon | abandon yes]", "the boxes with what your deaths cost you: where they lie, what is in them and for how long; "
                                                  "abandon gives the nearest one up for good (ALTA_LOST_GEAR)")
    def cmd_lostgear(self, rest: str) -> str:
        from . import coffin
        from .commands import Refused
        try:
            return coffin.command(self.ds, rest)
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/waypoint [x y | here | off]", "your waypoint on the map: where it is; with a place sets it, off takes it away (ALTA_MAP_MARKS)")
    def cmd_waypoint(self, rest: str) -> str:
        from . import waymarks
        from .commands import Refused
        try:
            return waymarks.command(rest, self.world.player.position)
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/explored [all | none | show 60 | show off]", "how much of the map of the key M is uncovered; all: every region is found; "
                                                         "none: covered again but where you stand; show: a test of the cover's picture, "
                                                         "what you found stays. Fewer regions than before only with ALTA_MAP_FOG's parts")
    def cmd_explored(self, rest: str) -> str:
        from . import map_fog
        from .commands import Refused
        try:
            return map_fog.command(self.ds, rest)
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/bunker [intel | here | stop]", "the Doomsday Bunker: what to do now and the way; intel: one piece as a gift; "
                                             "here: the bunker near you at once; stop: the mission is over")
    def cmd_bunker(self, rest: str) -> str:
        from . import bunker
        return bunker.command(rest)

    @command("/headshot [crit | hit | kill | quiet | assist]", "how many of your hits took health and how many were in the head; "
                                             "with a word: plays that hit sound to you once (ALTA_HEADSHOT_SOUND)")
    def cmd_headshot(self, rest: str) -> str:
        from . import headshot
        return headshot.command(self.ds, rest)

    @command("/horse [sale | buy mule | buy horse 2 | call | follow | stay | feed | bags | put cloth 2 | take cloth | gear | wear saddle | strip saddle | name Molly | mount | dismount | gait trot]",
             "your own mule or horse; buy one at a stable keeper")
    def cmd_horse(self, rest: str) -> str:
        word = (rest.split() or [""])[0].lower()
        if word in ("mount", "dismount", "gait"):        # riding (mounts.py): few names, /help is one chat line
            return self._game("riding", "riding is off (ALTA_HORSES=1 ALTA_MOUNTS=1)", lambda r: r.answer(f"/{rest.strip().lower()}"))
        return self._game("stable", "horses are off (ALTA_HORSES=1)", lambda s: s.answer(f"/horse {rest}".strip()))

    @command("/emote [wave | dance | sit | ... | stop]", "plays one of the game's emotes (ALTA_EMOTES=play); alone: their names")
    def cmd_emote(self, rest: str) -> str:
        from . import emotes
        return emotes.command(rest)

    @command("/unequip hat", "takes off what you wear in that slot (hat, shirt, coat, pants, boots, gloves, bag); alone: what you wear")
    def cmd_unequip(self, rest: str) -> str:
        def do(worn):
            slot = rest.strip().lower()
            if not slot:
                on = ", ".join(f"{s}: {key}" for s, (_e, key) in sorted(worn.worn.items()))
                return f"You wear {on or 'nothing'}. Protection {worn.protection():g}."
            return worn.unequip(slot)
        return self._game("equipment", "equipment is off (ALTA_EQUIPMENT=1)", do)

    @command("/repair axe_t1 [cash]", "repairs that thing with materials from your backpack, or with cash; alone: what is worn down")
    def cmd_repair(self, rest: str) -> str:
        def do(wear):
            words = rest.split()
            if not words:
                rows = [f"{row['key']} {row['now']:g}/{wear.most(row['key']):g}" for _e, row in sorted(wear.state.items())
                        if row["now"] < wear.most(row["key"])]
                return "Worn down: " + (", ".join(rows[:12]) if rows else "nothing") + "."
            key = words[0].lower()
            entity = next((e for e, row in sorted(wear.state.items()) if row["key"] == key), None)
            if entity is None:
                raise ValueError(f"nothing called {key} is worn down")
            cash = len(words) > 1 and words[1].lower() == "cash"
            purse = getattr(getattr(self.ds, "panels", None), "purse", None)
            text = wear.repair(entity, bag=self.world.bag, purse=purse, use_cash=cash)
            changed = getattr(self.panels, "_changed", None)
            if changed is not None:
                changed()
            return text
        return self._game("durability", "durability is off (ALTA_DURABILITY=1)", do)

    @command("/use charred_meat", "a right click on that thing in your backpack: eats it, wears it, puts it up (for a run nobody sits at)")
    def cmd_use(self, rest: str) -> str:
        from . import inventory, item_catalog
        from .commands import Refused
        moves, bag = getattr(self.ds, "item_moves", None), self.world.bag
        if moves is None or bag is None:
            raise Refused("there is no backpack")
        word = "_".join(rest.lower().split())
        key = word if word in inventory.ITEMS else item_catalog.find(rest, inventory.ITEMS) or item_catalog.guess(rest, inventory.ITEMS)
        slot = next((n for n, row in sorted(bag.slots.items()) if row[1] == key), None)
        if slot is None:
            raise Refused(f"there is no {key or rest} in your backpack")
        try:
            done = moves.use(bag, slot)
        except ValueError as ex:
            raise Refused(str(ex)) from None
        changed = getattr(self.panels, "_changed", None)
        if changed is not None:
            changed()
        return f"{key}: {done or 'in use (eating takes a moment)'}."

    @command("/event [ancient | defence | wagon | strongbox | caches | posse | invasion | stop]", "the world's events: how they stand; with a word: that one now, near you")
    def cmd_event(self, rest: str) -> str:
        from . import world_events
        from .commands import Refused
        try:
            return world_events.answer(self.ds, rest)
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/cave [form | rooms | off]", "a trial of one small mine under the ground in front of you (ALTA_CAVE): form: only its values are sent; "
             "rooms: the game is asked to make it; off: takes it away")
    def cmd_cave(self, rest: str) -> str:
        from . import cave
        from .commands import Refused
        try:
            return cave.command(self.ds, rest, self.yaw)
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/seedling [go | take | grow]", "the forest's seedlings: the nearest one and whether it is harvested; go: to the nearest "
             "that stands; take: harvests it, as F does")
    def cmd_seedling(self, rest: str) -> str:
        from . import seedlings
        from .commands import Refused
        try:
            return seedlings.command(self.ds, rest, self.yaw, lambda x, y: self.cmd_tp(f"{x:.0f} {y:.0f}"))
        except ValueError as ex:
            raise Refused(str(ex)) from None

    @command("/door [saloon | bars] [go | look | through | use | bandit]", "the nearest door with a key, of a settlement or of your own building: where it is, how it stands and where to stand; go: puts you there; look, through: turns the view to its button, or level through the doorway (test runs); use: opens or shuts it, as F does; bandit: puts one behind it")
    def cmd_door(self, rest: str) -> str:
        from . import doors
        from .commands import Refused
        try:
            return doors.command(self.ds, rest)
        except ValueError as ex:
            raise Refused(str(ex)) from None
