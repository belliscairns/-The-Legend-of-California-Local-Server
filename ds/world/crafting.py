"""Crafting: "/craft axe" in the chat, or the button in the game's own crafting window (window_actions, when that is shown).
What the window needs to show its list is windows.py (ALTA_CRAFT_INSIDE); what its button needs is craft_window.py
(ALTA_CRAFT_BUTTON). The click itself is answered here (feed), whatever those two are set to.

The window's clicks (23 December 2026, MEASURED on the six of run respond-20261223-013116): the game names a recipe or an item
by the 64-bit number of its file, and writes TWO "changed?" answers in front of it, not one (READ: 149e9e190 opens a scope of
its own and then says "changed"; emulator_out/ghidra/out/step6/inputw). input_decode reads one, so every such click came out
one bit out of step: the recipes it named were no recipes, and the click on Craft would have named none either. read_again()
reads such a click from its bits with the second answer; window_says() puts into the server's log what the window should
show for the recipe the player picked (have/need of each ingredient, the number, whether the button is lit), so that a run
can be compared with it. A click on Craft also says which thing was picked for "any wood" (SpecificItems): that one is used.

The rules are the game's, READ in DR_Component_CraftingManager and DR_CraftingSlot
(project-status/swarm-findings/game-side-2026-12-22/08-crafting-and-shops.md):
  * all materials for the whole number are taken at the click, one piece is made after the other, each in the recipe's seconds;
  * by hand one kind of thing at a time; more of the same can be added while it is being made;
  * stopping gives back the materials of what was not made; what has no room lies at the player's feet;
  * a recipe is for the hand or for certain stations. The station has to be near (REACH, ours): here one that the player put up.
Not built: the fuel of a campfire or a furnace, better pieces from special ingredients, and that a recipe has to be learned from
its scroll or needs a higher tier. The server knows no tier of the player, so every recipe is open."""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from . import events, inventory
from .trade import Refused, data, find, have, missing, name_of, pieces

log = logging.getLogger("ds.craft")

REACH = 500.0                                            # how near a station has to be, units
MOST = 100                                               # of one recipe at once
TESTS = ("automation_test", "stui_test", "ea_test")
# The button of the crafting window, as window_actions.exit_of names it. READ, reader/out/DR_Component_CraftingManager.txt: part
# RootScript_Proxy5 (made by state 16 of script 356) hands eight values on to the server, and the eighth (Out.Pulses[7]) is
# ClientRequest_Craft {Crafter, ExtraRecipeManagers, Recipe, Amount, SpecificItems, Slot}. The first seven are the window's
# own settings (recipes seen, station shown, locked shown, ...): they are read and need no answer.
CRAFT_EXIT = ("DR_Component_CraftingManager", 5, 7)
CRAFT_REQUEST = "GetCraftingInterface_ClientRequest_Craft"
# The first of the eight (Out.Pulses[0]) leaves whenever another recipe is picked and it is not a locked one (READ: part
# RootScript_Proxy6, actions 51 and 52): {Crafter, Recipes = [the recipe]}. SEEN six times in run respond-20261223-013116.
PICK_EXIT = ("DR_Component_CraftingManager", 5, 0)
PICK_REQUEST = "GetCraftingInterface_ClientRequest"


def read_again(shot: dict) -> dict:
    """A click that input_decode could not read to its end carries its bits ("Unread": from the click's first bit to the end
    of the message). Read here with a file's number as the game writes it: its own scope's answer, "changed", 64 bits.
    -> the click read whole, or `shot` itself when there are no bits or they do not read to the end this way either.
    It does the same once input_decode is repaired (see the note crafting-button.md): then no click comes with bits."""
    bits = shot.get("Unread")
    if not bits or not set(bits) <= {"0", "1"}:
        return shot
    from . import input_decode as d
    from .producer import BitReader

    class Reader(d._Reader):
        def member(self, name, kind, extra, base):
            if kind == "asset":
                return (self.r.read_bits(32) | self.r.read_bits(32) << 32) if self.q() and self.q() else base
            return super().member(name, kind, extra, base)
    try:
        r = BitReader(int(bits[::-1], 2).to_bytes((len(bits) + 7) // 8, "little"), len(bits))
        return Reader(r).value(d.ONE_SHOT, d._default(d.ONE_SHOT))
    except d._READ_ERRORS:
        return shot


def recipe_named(number) -> str | None:
    """The recipe a click names. A number that was read one bit out of step (see read_again) is the right one doubled, plus
    one: that is undone here, for a click that input_decode read to its end all the same."""
    known = by_asset()
    if not isinstance(number, int) or isinstance(number, bool):
        return None
    return known.get(number) or (known.get(number >> 1) if number & 1 else None)


def recipes() -> dict:
    return {k: r for k, r in data()["recipes"].items() if not k.startswith(TESTS)
            and not (r["by"] and all(b.startswith(TESTS) for b in r["by"]))}


def station_name(word: str) -> str:
    return next((name_of(k) for k, p in data()["placed"].items() if p.get("station") == word), word.replace("_", " "))


def costs_text(costs, times: float = 1) -> str:
    return missing([([k] if isinstance(k, str) else k, n * times) for k, n in costs])


@dataclass
class Job:
    recipe: str
    left: int                                            # pieces to make, the one in work included
    seconds: float
    used: list = field(default_factory=list)             # what was taken: [{item: how many}] for each piece, oldest first
    made: float = 0.0


class Crafting:
    def __init__(self, trade) -> None:
        self.trade, self.world = trade, trade.world
        self.job: Job | None = None
        self.clicks = 0                                  # clicks on the window's button that came in, answered or refused
        self.picks = 0                                   # recipes picked in the window (read for the log only)
        from . import craft_window                       # ALTA_CRAFT_BUTTON: what makes the button live. Off: nothing
        self.button = craft_window.joined(self.world, trade.changed)

    # -- what there is --
    def stations(self) -> dict[str, int]:
        """{station: the thing} of what stands near the player."""
        x, y = self.world.player.position[:2]
        near = [(math.dist((x, y), self.world.things[n].place[:2]), n, data()["placed"][key].get("station"))
                for n, key in self.trade.placing.up.items() if n in self.world.things]
        return {word: n for far, n, word in sorted(near, reverse=True) if word and far <= REACH}

    def open_here(self) -> dict:
        """The recipes that can be made where the player stands."""
        here = {"hand", *self.stations()}
        from . import learning                           # ALTA_LEARN: only what is known; the same dict while it is off
        return learning.allowed({k: r for k, r in recipes().items() if here & set(r["by"])})

    def find(self, text: str) -> str:
        """The recipe for what the player calls it: by the thing it makes first, then by its own name. A short name means what can
        be made here: "axe" with bare hands is the crude one. The full name always means that thing."""
        everything, here = recipes(), self.open_here()
        word = " ".join(text.lower().replace("_", " ").split())
        if not any(word in (r["item"].replace("_", " "), name_of(r["item"]).lower()) for r in everything.values()):
            try:
                item = find(text, sorted({r["item"] for r in here.values()}))
                return next(k for k, r in here.items() if r["item"] == item)
            except Refused:
                pass
        try:
            item = find(text, sorted({r["item"] for r in everything.values()}))
        except Refused as ex:
            try:
                return find(text, everything)
            except Refused:
                raise ex from None
        fit = [k for k, r in everything.items() if r["item"] == item]
        return next((k for k in fit if k in here), fit[0])

    def most(self, recipe: str) -> int:
        """How often the player's materials are enough."""
        from . import materials                          # ALTA_STATION_WORK=boxes: the cabinet too; the backpack alone without it
        costs, low, high = recipes()[recipe]["costs"], 0, MOST
        while low < high:
            mid = (low + high + 1) // 2
            low, high = (low, mid - 1) if materials.plan(self.trade, costs, mid)[1] else (mid, high)
        return min(MOST, low + len(self._logs(costs, MOST)))

    # -- making --
    def start(self, recipe: str, times: int = 1, near: bool = True, picked=()) -> str:
        """`near` False: the game's own window has seen to the station. `picked`: the things the window's click names for the
        ingredients (SpecificItems): where the recipe says "one of these", the named one is taken and no other.
        -> what the player reads. Raises Refused."""
        r = recipes().get(recipe)
        if r is None:
            raise Refused(f"there is no recipe {recipe}")
        if picked:
            r = dict(r, costs=narrowed(r["costs"], picked))
            from . import gear                           # ALTA_PELT_BONUSES: one more line for a pelt that is named
            r = gear.with_pelt(r, picked)
        what = name_of(r["item"])
        from . import learning
        learning.refuse(recipe)                          # ALTA_LEARN: Refused with the reason; nothing while it is off
        if not 1 <= times <= MOST:
            raise Refused(f"{times} is not a number from 1 to {MOST}")
        if r["item"] not in inventory.ITEMS and r["item"] not in data()["placed"]:
            raise Refused(f"the server cannot make {what} yet")
        if near and recipe not in self.open_here():
            raise Refused(f"{what} needs " + " or ".join(dict.fromkeys(station_name(b) for b in r["by"] if not b.startswith(TESTS)))
                          + " near you")
        from . import materials, station_work            # ALTA_STATION_WORK=queue: the station makes it by itself; None without it
        if near and (said := station_work.instead(self.trade, recipe, times, picked)) is not None:
            return said
        self.trade.awake()
        if self.job is not None and self.job.recipe != recipe:
            raise Refused(f"you are still making {name_of(recipes()[self.job.recipe]['item'])}; /craft stop ends that")
        logs = [] if picked else self._logs(r["costs"], times)
        short = materials.plan(self.trade, r["costs"], times - len(logs))[1] if times > len(logs) else None
        if short:
            raise Refused(f"for {pieces(times * r['count'], r['item'])} you still need {missing(short)}")
        from . import tent                               # ALTA_TENT: a tent is folded first and put up later; False without it
        if not tent.asked(self, r["item"], times) and r["item"] not in inventory.ITEMS and not r.get("table"):   # a tent: no item, it goes up at once. Can it stand here?
            from .placing import picture
            if times > 1 or self.job is not None:
                raise Refused(f"one {what} at a time: it goes up in front of you")
            picture(data()["placed"][r["item"]])
            self.trade.placing.spot(data()["placed"][r["item"]])
        used = [{"log": len(pieces_)} for pieces_ in logs]
        used += [materials.take_out(self.trade, materials.plan(self.trade, r["costs"])[0]) for _ in range(times - len(logs))]
        for piece in (p for pieces_ in logs for p in pieces_):
            self.trade.placing.timber.logs.remove(piece)
            self.trade.placing.timber.hide(piece)
        self.trade.changed()
        from . import named_wood                         # ALTA_NAMED_WOOD: which logs these were
        named_wood.paid(used, logs)
        seconds = max(0.1, float(r.get("seconds", 3.0)))
        if self.job is None:
            self.job = Job(recipe, times, seconds, used)
            self._next(self.job)
        else:
            self.job.left += times
            self.job.used += used
            if self.button.work is not None:
                self.button.work.left = self.job.left    # trade.changed above sends it
        log.info("[CRAFT] %d times %s begins, %g s each", times, recipe, seconds)
        from . import upgrades                           # ALTA_UPGRADES: a faster station, more lanes; the plain sum while it is off
        return f"Making {pieces(self.job.left * r['count'], r['item'])}, {upgrades.left(self.trade, self.job):g} seconds."

    def _logs(self, costs: list, times: int) -> list[list]:
        """A saw takes the logs that lie ready near it before those in the backpack, for a felled log never gets there (ALTA_BUILD_LOGS,
        building.logs_near). -> for each time that can be paid so, its logs. Only where a recipe asks for logs and nothing else."""
        if len(costs) != 1 or "log" not in ([costs[0][0]] if isinstance(costs[0][0], str) else costs[0][0]):
            return []
        from .building import logs_near
        each, near = max(1, int(costs[0][1])), logs_near(self.trade.placing, self.world)
        return [near[i * each:(i + 1) * each] for i in range(min(times, len(near) // each))]

    def _next(self, job: Job) -> None:
        from . import upgrades                           # job.seconds while ALTA_UPGRADES is off
        seconds = upgrades.piece(self.trade, job)
        self.begun(job, seconds)
        self.world.at(self.world.clock + seconds, lambda: self._made(job))

    def _ended(self) -> None:
        button = getattr(self, "button", None)           # none while a test looks at the sums alone
        if button is not None:
            button.ends()

    def begun(self, job: Job, seconds: float | None) -> None:
        """HOOK: also stations.Stations, which has a _next of its own. ALTA_CRAFT_BAR: the bar on the HUD; None: it waits."""
        r = recipes()[job.recipe]
        if "id" in r and getattr(self, "button", None) is not None:
            self.button.begins(int(r["id"]), job.left, r["count"], max(0.1, float(r.get("seconds", 3.0))), seconds)

    def _made(self, job: Job) -> None:
        if job is not self.job:                          # it was stopped
            return
        r = recipes()[job.recipe]
        job.left -= 1
        used = job.used.pop(0)
        job.made += r["count"]
        last = job.left <= 0
        if last:
            self.job = None
            self._ended()
        else:
            self._next(job)
        handed = False
        from . import gear                               # ALTA_ITEM_QUALITY, ALTA_PELT_BONUSES: what the new piece is
        there = gear.before(self.trade)
        try:
            came: dict[str, float] = {}
            from . import named_wood
            said = self._deliver(r["item"], r["count"], r.get("table"), came, named_wood.stats_of(used))
            handed = True
            gear.made(self.trade, there, job.recipe, r["item"], used)
            for item, n in (came or {r["item"]: r["count"]}).items():      # READ DR_Component_CraftingManager [37]: one CRD_Craft
                events.tell("craft", item=item, count=n, used=dict(used))  # for each thing that came out, with its own number
        except Refused as ex:                            # a tent, and the player went where it cannot stand
            job.made -= r["count"]
            self.trade.say(f"{name_of(r['item'])}: {ex}. The materials are back. {self.trade.hand_over(used)}".rstrip())
            return
        except Exception:  # noqa: BLE001 - one piece is lost, the others go on
            log.exception("[CRAFT] a finished %s could not be handed over", r["item"])
            said = f"{name_of(r['item'])} could not be handed over; the server's log says why."
            if not handed:                               # FOUND 24 Dec: the materials were lost with the piece. Not when only a
                job.made -= r["count"]                    # listener failed after the hand-over: then the piece is there
                try:
                    said += f" The materials are back. {self.trade.hand_over(used)}".rstrip()
                except Exception:  # noqa: BLE001
                    log.exception("[CRAFT] the materials of %s could not be given back either: %s", r["item"], used)
        if last:
            self.trade.say(f"Made {pieces(job.made, r['item'])}." + (f" {said}" if said else ""))
        elif said:
            self.trade.say(said)

    def _deliver(self, item: str, count: float, table: str | None = None, came: dict | None = None, stats: dict | None = None) -> str:
        """`stats`: what went in says to the table (named_wood.py). `came`: filled with what a recipe with a table of its own gave (lumber out of a log), for who counts it."""
        if table:                                        # crushed stone: every time something else (READ: a table of its own)
            from . import loot
            got: dict[str, float] = {}
            for _ in range(int(count)):
                for key, n in loot.roll(table, self.trade.rng, getattr(self.trade.loot, "tier", 1), stats).items():
                    got[key] = got.get(key, 0) + n
            if came is not None:
                came.update(got)
            return " ".join(s for s in (f"Out came {', '.join(pieces(n, k) for k, n in got.items()) or 'nothing'}.",
                                        self.trade.hand_over(got)) if s)
        if item in inventory.ITEMS:
            return self.trade.hand_over({item: count})
        from . import tent                               # ALTA_TENT: it is folded, and put up through the build menu; None without it
        folded = tent.made(item)
        return self.trade.placing.put_up(item) if folded is None else folded      # a tent is no item: it is put up at once

    def stop(self) -> str:
        job, self.job = self.job, None
        if job is None:
            raise Refused("you are not making anything")
        self._ended()
        back: dict[str, float] = {}
        for piece in job.used:
            for key, n in piece.items():
                back[key] = back.get(key, 0) + n
        said = self.trade.hand_over(back)
        return f"Stopped. Back in your backpack: {', '.join(pieces(n, k) for k, n in back.items())}." + (f" {said}" if said else "")

    # -- lists for the chat --
    def listing(self, text: str = "") -> str:
        """What can be made here, or everything whose name has this in it, with what it costs."""
        text = text.strip()
        if text:
            word = text.lower()
            by = {k: r for k, r in recipes().items() if word in name_of(r["item"]).lower() or word in k.replace("_", " ")
                  or any(word in station_name(b).lower() for b in r["by"])}
            if not by:
                raise Refused(f"no recipe has {text!r} in its name")
            rows = sorted(by.items(), key=lambda kr: name_of(kr[1]["item"]))
            from . import learning
            lines = [f"{pieces(r['count'], r['item'])}: {costs_text(r['costs'])} (" + ", ".join(
                     "by hand" if b == "hand" else station_name(b) for b in r["by"] if not b.startswith(TESTS)) + ")" + learning.note(k) for k, r in rows[:12]]
            return "\n".join(lines + ([f"... and {len(rows) - 12} more"] if len(rows) > 12 else []))
        here = self.open_here()
        now = sorted({name_of(r["item"]) for k, r in here.items() if self.most(k)})
        other = sorted({name_of(r["item"]) for r in here.values()} - set(now))
        at = [station_name(s) for s in self.stations()]
        return (f"By hand{' or at ' + ', '.join(at) if at else ''}, you have what it takes for: {', '.join(now) or 'nothing'}.\n"
                f"Also: {', '.join(other)}.\n/recipes axe tells what something costs, /craft axe makes it.")

    # -- the game's own window --
    def _body(self) -> int:
        return getattr(getattr(self.world, "player", None), "entity_id", 0) or 3

    def with_body(self, frame: int, back: int = 0) -> None:
        """The body's script data goes out again in the message of `frame`: the crafting slot's goes with it.
        HOOK: ds/server.py calls this where it calls world_map.with_body."""
        self.button.with_body(frame, back)

    def window_count(self, recipe: str, picked=()) -> int:
        """The number the window's list puts behind a recipe, by the game's own rule (READ: part
        RootScript_PopulateCraftingListGroupRow state 7 of script 356): the smallest over the ingredients of have / need,
        rounded down; for "one of these" the sum over the kinds the player carries, each rounded down by itself, without the
        kinds another line of the recipe names. Not most(): that one may mix two kinds of wood for one axe, the game not.
        With `picked` (the click's SpecificItems) it is the number beside the button (state 21 of part RootScript_Proxy6)."""
        costs = recipes()[recipe]["costs"]
        costs = narrowed(costs, picked) if picked else costs
        named = {k for k, _ in costs if isinstance(k, str)}
        bag, least = self.trade.bag, None
        for keys, need in costs:
            if need <= 0:
                continue
            kinds = [keys] if isinstance(keys, str) else [k for k in keys if k not in named]
            n = sum(int(have(bag, k) // need) for k in kinds)
            least = n if least is None else min(least, n)
        return max(0, least or 0)

    def window_says(self, recipe: str) -> str:
        """What the game's window should show for this recipe now: for the server's log, to hold a run against."""
        r, bag = recipes()[recipe], self.trade.bag
        parts = []
        for keys, need in r["costs"]:
            if isinstance(keys, str):
                parts.append(f"{name_of(keys)} {have(bag, keys):g}/{need:g}")
            else:
                there = sorted(((have(bag, k), k) for k in keys), reverse=True)
                parts.append(f"a + to pick one of {len(keys)} kinds, {need:g} needed ("
                             + (", ".join(f"{name_of(k)} {n:g}" for n, k in there[:3] if n > 0) or "you carry none") + ")")
        count = self.window_count(recipe)
        choice = any(not isinstance(k, str) for k, _ in r["costs"])
        button = ("grey until one is picked for every +" if choice else "lit, with 1 beside it (or the most, if the menu starts at the most)" if count else
                  "grey: missing ingredients")
        if self.job is not None and self.job.recipe != recipe:
            button += "; the server is still making something else and would refuse"
        return f"{name_of(r['item'])}" + (f" ({count})" if count else " (no number)") + f": {'; '.join(parts)}; the button {button}"

    def window_rows(self) -> str:
        """The rows of the hand's list that should have a number behind them."""
        rows = sorted((name_of(recipes()[k]["item"]), self.window_count(k)) for k in self.open_here()
                      if "hand" in recipes()[k]["by"])
        return ", ".join(f"{name} ({n})" for name, n in rows if n) or "none: the backpack holds nothing a recipe asks for"

    def _picked(self, value: dict) -> None:
        """The player picked a recipe in the window. Nothing is answered (the real server notes it as seen, for the "new"
        mark); the log gets what the window should show now."""
        for number in value.get("Recipes") or ():
            recipe = recipe_named(number)
            if recipe is None:
                log.info("[CRAFT] the window: a recipe was picked that is not in the server's list (%s)",
                         f"{number:012x}" if isinstance(number, int) else number)
                continue
            if not self.picks:
                log.info("[CRAFT] the window's list should have these numbers: %s", self.window_rows())
            self.picks += 1
            log.info("[CRAFT] the window: picked %s. It should show %s", recipe, self.window_says(recipe))

    def feed(self, shot: dict) -> bool:
        """A one-shot of the game. -> True: it was the button of the crafting window, and something was begun."""
        from . import window_actions
        done = False
        for act in read_again(shot).get("ClientOnlyExitInputs") or ():
            if not isinstance(act, dict) or not isinstance(act.get("Data"), dict):       # of a click read in part
                continue
            leaving = window_actions.exit_of(act.get("Data"))
            if self.button.cancels(((act.get("SourceNodeId") or {}).get("Data") or {}).get("EntityId"), leaving):
                try:
                    self.trade.say(self.stop())
                    log.info("[CRAFT] the cross on the bar: stopped")
                    done = True
                except Refused as ex:                    # the last piece was ready a moment before
                    log.info("[CRAFT] the cross on the bar: %s", ex)
                continue
            if leaving == PICK_EXIT:
                what = window_actions.content(act.get("Data"))
                try:
                    if what is not None and what[0] == PICK_REQUEST:
                        self._picked(what[1])
                except Exception as ex:  # noqa: BLE001 - only a line for the log
                    log.warning("[CRAFT] a pick in the window could not be read: %s: %s", type(ex).__name__, ex)
                continue
            if leaving != CRAFT_EXIT:
                continue
            what = window_actions.content(act.get("Data"))
            self.clicks += 1
            try:
                if what is None or what[0] != CRAFT_REQUEST:
                    raise Refused("the click does not say what to make")
                who = what[1].get("Crafter") or 0
                if who and who != self._body():          # the window is the player's own: nobody else crafts through it
                    raise Refused(f"the click is for entity {who}, not for you")
                asset, amount = what[1].get("Recipe") or 0, what[1].get("Amount") or 1
                recipe = recipe_named(asset)
                if recipe is None:
                    raise Refused(f"the recipe {asset:012x} is not in the list" if isinstance(asset, int) else
                                  "the click does not say what to make")
                if by_asset().get(asset) != recipe:      # read one bit out of step: what follows the recipe is not to be trusted
                    log.warning("[CRAFT] the click on Craft was read one bit out of step (input_decode, see the note "
                                "crafting-button.md): the recipe is %s, the number is taken as 1", recipe)
                    amount, what = 1, (what[0], dict(what[1], SpecificItems=[]))
                picked = [item_named(n) for n in what[1].get("SpecificItems") or ()]
                # The game sends the number as it stands in the window; it is whole there (Floor and Clamp, READ: Proxy6
                # [21] and [26]). Anything else is refused by start().
                self.trade.say(self.start(recipe, int(amount) if amount == amount and abs(amount) < 1e6 else 0,
                                          picked=[k for k in picked if k]))
                log.info("[CRAFT] the window's button: %s, %g times%s", recipe, amount,
                         f", with {', '.join(k for k in picked if k)}" if any(picked) else "")
                done = True
            except Refused as ex:
                self.trade.say(str(ex)[:1].upper() + str(ex)[1:] + ".")
                from . import red_message                # ALTA_RED_MESSAGES
                red_message.refused(ex)
                log.info("[CRAFT] the window's button was refused: %s", ex)
            except Exception as ex:  # noqa: BLE001 - a message of the game must not end the server's reading
                log.exception("[CRAFT] the button could not be answered: %s", type(ex).__name__)
        return done


_by_asset: dict | None = None


def by_asset() -> dict[int, str]:
    """{the 64-bit number of a recipe's file, as a click names it: its short name here}."""
    global _by_asset
    if _by_asset is None:
        from .purse import asset_id
        _by_asset = {}
        for k, r in recipes().items():
            if "id" in r:
                try:
                    _by_asset[asset_id(r["id"])] = k
                except KeyError:
                    pass
    return _by_asset


_by_item: dict | None = None


def item_named(number) -> str | None:
    """The thing a click names by the number of its file (SpecificItems), as the server calls it; None for none or unknown."""
    global _by_item
    if _by_item is None:
        _by_item = {item["asset_id"]: key for key, item in inventory.ITEMS.items() if item.get("asset_id")}
    if not isinstance(number, int) or isinstance(number, bool) or not number:
        return None
    return _by_item.get(number)


def narrowed(costs, picked) -> list:
    """The recipe's costs with every "one of these" line cut down to the kind the window's click names for it. A line the
    click names nothing for stays as it is (the server then chooses, as for /craft). The game sends one name for each line, in
    the recipe's order; they are matched by what they are, so the order need not be ours. One name serves one line."""
    left = [k for k in picked if k]
    for keys, _ in costs:                                # what the click names for a line with one kind is not a choice
        if isinstance(keys, str) and keys in left:
            left.remove(keys)
    out = []
    for keys, need in costs:
        if not isinstance(keys, str):
            mine = next((k for k in left if k in keys), None)
            if mine is not None:
                left.remove(mine)
                keys = mine
        out.append([keys, need])
    return out
