"""The player's own tent: made, carried folded, put up where they choose, folded again (swarm 12, worker 14; 24 December 2026).

  ALTA_TENT=1           a tent that is crafted is carried FOLDED and is put up through the build menu's ghost (U, Tent), under the game's claim rules; P folds it again. Rules only: nothing new is sent. Off without it.
  ALTA_TENT_MAILBOX=1   F at the mailbox that stands with the tent opens the mail window, as its button says. Needs ALTA_TENT=1 and ALTA_MAIL_WINDOW. Nothing new is sent: the window is the one of /mail open. Off without it.

WHAT WAS THERE (found before anything was built; note project-status/swarm-findings/swarm12-2026-12-24/14-tent.md):
the build menu (U, Tent, the ghost, F) puts a tent up for its materials, with the claim rules, and it was SEEN in three hidden
runs. Everything that stands is saved with its place (local_world.py) and was back after a rejoin and after a new server in an
offline test. Beds, Well Rested and the place to wake up are rest.py's, the camp's box is storage.py's.

WHAT WAS WRONG, and is put right here while the switch is on:
  1. A tent made in the crafting window or by /craft went up by itself 3 m in front of the player after its 10 seconds, with
     no choice of the place and WITHOUT the claim rules: a second tent could be made that way (MEASURED offline, two stood).
     READ all_DCR.txt 23959 DCR_Building_Tent: the tent is an ITEM first (ITF_IItem, MaxStack 1) and is placed by hand
     (DR_BuildingPlaceable) under RequireFindValidLandClaim and RequireNoOtherClaimsOfType.
     Now: the finished tent is folded (a number the server keeps, saved with the character); U, Tent shows it as the ghost
     and F puts it up under the rules. The item itself is not sent: building_tent is no item of the server's list unless
     ALTA_BUILDING_ITEMS is on, and that form was never seen.
  2. Taking the tent down gave its materials back. READ DR_RanchPanel.txt [13], [52]: the game packs the tent up and lets it
     be placed again ("Move Tent", "Unpack Tent"). Now: P folds it, and it is put up again for nothing.
  3. Nothing told the player on the HUD that the tent stands, and a refusal said why but not what to do. Now: a fixed
     sentence for each (UP, MADE, FOLDED, EXPLAIN), 60 letters at most, none of which red_texts.py turns into other words.
     FIXED because every new sentence takes one of red_message.py's 49 numbers for as long as the server runs.
  4. NOT a fault (the checker, 25 December): the tip "Place a Tent" was done already, by the event "place"
     (data/tutorial.json). READ data/challenges.json CRI_TutorialTip_Camp: in the game it is CRD_Build with BuildingType
     Camp, so the event "build" with type "Camp" is told too, at every putting up. Nothing in the server counts it today.
  5. The tent's mailbox has the button "[F] Access mail" (prompts.py, by its mesh) and F did nothing: mail_window.py opened
     only at the mailbox of ALTA_MAILBOX. Now, with ALTA_TENT_MAILBOX=1, the tent's own mailbox is that mailbox.

OURS: ONE TENT, however it comes: standing, folded and in the making together are never more than one (the game would
make a second and then refuse to place it; here the materials would be stuck, for a folded tent cannot be sold). It is
asked where a tent is paid for, each time: crafting (asked) and every placing.put_up of a tent (_hook_placing), so also
while the other one's 10 seconds run (FOUND by the checker: /craft tent, then U, Tent, F with a second set of materials
gave two). While one is in the making the row "Tent" of the build menu is that one, not a paid one.
MOVE TENT TAKES THE CAMP ALONG (28 December 2026; the owner's note 74: workbench, bedroll, box and furnace stayed 300 m behind).
READ DR_RanchPanel.txt [13], [52]: "Move Tent" places the tent's CLAIM again (ITF_IPlaceable PlaceInteractively). READ
DR_Component_Placeable.txt [53], [74]: what is put up on a claim is one of the claim's PlacedChildren; Proxy13 Place [26], [27] and
Proxy12 [15], [34]: after a Place every child is put at the same place and turn relative to the new one. The game asks no rule for
a child (it is placed even where its own check fails). READ all_DCR.txt 47405, 47438: the two sleds have
DoesNotAssignToClaimOnPlace, so they are no children and stay. Here: Tent.camp() lists what stands on the camp, Tent.bring() takes
each one down and stands it at its place by the new tent, with what is in it (the ways of ranch_more.CARRIED). Rules only: what goes
out is a thing taken away and a thing put up, as Pack Up sends them. OURS: each keeps its height above the server's ground (the game
keeps its height relative to the claim); P and /tent fold fold the tent ALONE and the camp stays (in the game a tent is packed only
by Move, or with all of its camp when its upkeep runs out: DR_LandClaim PackUpClaim).
/tent fold folds from any distance (a command; P needs its reach).
A folded tent stays with the player through death: it is no item, so it is not in the sack of lost gear.
NOT DONE, each with its reason, is in the note: moving once a day, upkeep, travel to the tent, the greeting letter, the
distances from roads and places, the game's own ghost.

HOOKS: ds/server.py joins this module by name; crafting.py asks asked() and made(); gameplay_commands.py has /tent.
The build menu, placing.take and building.tidy are wrapped for the join, as rest.py wraps placing (SERVER_INNER_ORDER.md:
the placing chain has no hook list yet). NOT SEEN in the game: tests/test_tent.py plays it with the real server parts."""
from __future__ import annotations

import logging
import math
import re

from .. import switches
from . import events
from .trade import Refused

log = logging.getLogger("ds.tent")

SWITCH, MAILBOX = "ALTA_TENT", "ALTA_TENT_MAILBOX"
TENT, CAMP = "building_tent", "Camp"                     # READ: InBuildingType STUI_TBuildingType_Camp; building.json says "Camp"
REMIND, AWAY = 10.0, 0.1                                 # seconds after a join, after the ghost went, until a carried tent is spoken of (OURS)
NEAR_ITS_PLACE = 50.0                                    # units: the mailbox is the part that stands where building.json puts it

# --- what the player reads on the HUD: fixed, 60 letters at most, no row of red_texts.py fits any of them (the test asks) ---
MADE = "Tent made and folded. Press U and pick Tent to set it up"
FOLDED = "Tent folded. Press U and pick Tent to set it up again"
CARRIED = "You carry a folded tent: press U and pick Tent"
UP = "Tent is up: the land around it is your camp. P folds it"
HAVE_FOLDED = "you carry a folded tent already: press U and pick Tent"
HAVE_ONE = "you have a tent already: P folds it, then you can move it"
ONE_AT_A_TIME = "make one tent at a time: only one can stand"
NONE_FOLDED = "you carry no folded tent: make one first"
NONE_UP = "you have no tent standing"
BEING_MADE = "your tent is still being made: wait until it is done"
MOVED = "Tent moved, and what stood on your camp came with it"
PART_STAYED = "Tent moved, but part of your camp stayed where it was"
PART_CARRIED = "Tent moved, but part of your camp is back in your backpack"
IN_CAMPS_WAY = "you stand where your camp comes: take a step back"
STAYS = ("log_sled", "log_sled_big")                     # READ: DoesNotAssignToClaimOnPlace, no children of the claim (see above)
# why the game's rules refuse a spot -> why, and what to do. The first that fits; a sentence without a row stays as it is.
EXPLAIN = [(re.compile(pattern, re.I), words) for pattern, words in (
    (r"have a tent already", HAVE_ONE),                                               # RequireNoOtherClaimsOfType
    (r"lie over your other claim", "too close to your ranch land: set the tent further away"),
    (r"from the water|too near the water", "you can not place this near water: go further inland"),    # the game's own words, READ
    (r"too steep there", "too steep for a tent: look at flatter ground"),
    (r"^that is too far away", "too far away: look at ground nearer to you"),
    (r"too far up or down", "the ground rises or drops too much there: try elsewhere"),
    (r"stands there already", "something is in the way: turn or step aside"),
    (r"^you lack |you still need ", "missing materials: U, then Tent, lists what you have"),
)]
BY_MENU, BY_COMMAND = "ress U and pick Tent", "ype /tent place"       # without the build menu: how it is put up then
SENTENCES = (MADE, FOLDED, CARRIED, UP, HAVE_FOLDED, HAVE_ONE, ONE_AT_A_TIME, NONE_FOLDED, NONE_UP, BEING_MADE, MOVED, PART_STAYED, PART_CARRIED, IN_CAMPS_WAY,
             *(words for _, words in EXPLAIN))

_now: "Tent | None" = None                               # the Tent of the newest join


def enabled() -> bool:
    return switches.on(SWITCH)


def explain(why: str) -> str:
    """A refusal of the placing rules as the player should read it: why, and what to do."""
    why = str(why)
    return next((words for pattern, words in EXPLAIN if pattern.search(why)), why)


def ours() -> bool:
    """With ALTA_BUILDING_ITEMS=1 the tent is an item of the backpack (building.add_items): then nothing is folded here."""
    from . import inventory
    return TENT not in inventory.ITEMS


def tell(text: str) -> bool:
    """On the HUD (the server's chat lines are off for the owner). Never raises."""
    from . import red_message
    return red_message.say(text, 5.0)


class Tent:
    """One for each join. `folded`: tents that were made and do not stand; the standing one is in placing.up."""

    def __init__(self, server) -> None:
        self.server, self.world, self.trade = server, server.world, getattr(server, "trade", None)
        self.placing = getattr(self.trade, "placing", None)
        self.building = self.b = getattr(self.placing, "building", None)      # b: the name ranch_more's ways know it by
        self.menu = getattr(self.building, "menu", None)
        self._game = getattr(self.world, "things", None)
        self.folded = 0
        self.register = None
        self._unfolding = False                          # True while put_up stands the folded one: that one is no second tent
        self._moving = False                             # True while fold_to_move takes it down: folded, also where the tent is an item
        self._moved = ""                                 # what _after says in place of UP: the camp came along, or a part of it stayed

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    def how(self, text: str) -> str:
        """A sentence that says how the folded tent is put up: by the build menu, or by the command where there is none."""
        if self.menu is not None:
            return text
        return text.replace("P" + BY_MENU, "T" + BY_COMMAND).replace("p" + BY_MENU, "t" + BY_COMMAND)

    # -- what there is --
    def standing(self) -> int | None:
        """The number of the tent that stands, or None."""
        return next((n for n, k in self.placing.up.items() if k == TENT and n in self.world.things), None)

    def mailbox(self) -> int | None:
        """The thing that is the standing tent's mailbox (building.tidy raises it; READ: BuildingPlaceObjects)."""
        from . import building
        number, b = self.standing(), self.building
        rows = (building.data()["buildings"].get(TENT) or {}).get("objects") or ()
        parts = [p for p in b.parts.get(number, ()) if p in self.world.things] if number is not None else []
        if not rows or not parts:
            return None
        origin, yaw = b.origin(TENT, self.world.things[number])
        at = b._at(origin, yaw, rows[0]["at"])
        best = min(parts, key=lambda p: math.dist(self.world.things[p].place[:2], at[:2]))
        return best if math.dist(self.world.things[best].place[:2], at[:2]) <= NEAR_ITS_PLACE else None

    def making(self) -> bool:
        """A tent is in the making: its materials are taken, and it is folded when its seconds are over."""
        from .crafting import recipes
        job = getattr(getattr(self.trade, "crafting", None), "job", None)
        return job is not None and (recipes().get(job.recipe) or {}).get("item") == TENT

    def other(self) -> str | None:
        """Why no FURTHER tent may be paid for now: the one the player has, or is getting. None: they have none."""
        if self.making():
            return BEING_MADE
        if self.folded > 0:
            return self.how(HAVE_FOLDED)
        return HAVE_ONE if self.standing() is not None else None

    def item(self):
        """The folded tent as the build menu offers it: nothing to pay."""
        from .build_menu import Item
        item = Item(TENT)
        item.folded = True
        return item

    # -- saved --
    def dump(self) -> dict:
        return {"folded": int(self.folded)}

    def load(self, saved) -> None:
        if isinstance(saved, dict):
            self._set(max(0, int(saved.get("folded") or 0)), save=False)

    def _set(self, folded: int, save: bool = True) -> None:
        self.folded = self.world._tent_folded = int(folded)
        if save and self.register is not None:
            try:
                self.register.save()                     # asks the saved game for a save at the end of this step
            except Exception as ex:  # noqa: BLE001 - the player comes first; the next regular save has it
                log.warning("[TENT] no save was asked for: %s: %s", type(ex).__name__, ex)

    # -- making: crafting.py --
    def asked(self, crafting, times: int) -> None:
        """Before the materials are taken. Raises Refused: then nothing was taken."""
        from .placing import picture
        if times > 1 or crafting.job is not None:
            raise Refused(ONE_AT_A_TIME)
        if self.folded > 0:
            raise Refused(self.how(HAVE_FOLDED))
        if self.standing() is not None:
            raise Refused(HAVE_ONE)
        picture(self.placing.row(TENT))                  # Refused: the server has no picture of it, so it could never stand

    def made(self) -> str:
        """The 10 seconds are over: it is folded, and the player is told how it is put up."""
        self._set(self.folded + 1)
        log.info("[TENT] a tent is made and folded: %d carried", self.folded)
        tell(self.how(MADE))
        return "It is folded: " + ("U, then Tent, shows it where you look, and F puts it up." if self.menu is not None else
                                   "/tent place puts it up in front of you.")

    # -- putting up: the build menu --
    def put_up(self, pose) -> str:
        """The folded tent at the ghost's place, under the game's rules. Raises Refused: then it is still folded."""
        if self.folded < 1:
            raise Refused(BEING_MADE if self.making() else NONE_FOLDED)
        if self.standing() is not None:                  # one tent: also where the claim rules are not asked
            raise Refused(HAVE_ONE)
        self._unfolding = True
        try:
            said = self.placing.put_up(TENT, paid=True, pose=pose)
        finally:
            self._unfolding = False
        self._set(self.folded - 1)
        return said

    def stood(self) -> None:
        """placing.put_up told "place" for a tent: READ, that is CRD_Build with the type Camp. The rest when the caller is done."""
        events.tell("build", item=TENT, type=CAMP)
        self.world.at(self.world.clock, self._after)

    def _after(self) -> None:
        if not self.here() or self.standing() is None:
            return
        self.sync_box()
        said, self._moved = self._moved or UP, ""
        tell(said)

    # -- folding: placing.take --
    def fold(self) -> str:
        self._set(self.folded + 1)
        log.info("[TENT] the tent is folded: %d carried", self.folded)
        tell(self.how(FOLDED))
        return "It is folded: " + ("U, then Tent, puts it up again." if self.menu is not None else "/tent place puts it up again.")

    def fold_to_move(self, number: int) -> str:
        """ranch_panel.move_tent: taken down to be put up again in the same moment. With ALTA_BUILDING_ITEMS a tent that is taken down is an
        item for the backpack: in run 232043 the messages had no room for one more, it lay at the feet, and "you carry no folded tent"
        was all that Move Tent did. On its way it is folded here, whatever the backpack holds."""
        self._moving = True
        try:
            return self.placing.take(number)
        finally:
            self._moving = False

    # -- Move Tent: the camp comes along (ranch_panel.move_tent) --
    def claim_of(self, number: int):
        return next((c for c in self.building.claims() if c.number == number), None)

    def camp(self, number: int | None = None) -> list[dict]:
        """What Move Tent takes along: everything of the player's on the claim of the tent that stands, as it stands now.
        Not: the sleds (STAYS), what founds a claim itself, a saw mill (it comes with its house), a test's thing."""
        from . import build_more, building, lineup, local_world
        number = self.standing() if number is None else number
        claim = self.claim_of(number) if number is not None else None
        if claim is None:
            return []
        data, rows = building.data(), []
        for n, key in self.building.on_claim(claim):
            thing = self.world.things[n]
            if key in STAYS or key == building.RANCH or key in data["claims_land"] or lineup.still(thing) \
                    or build_more.house_of(self.building, n) is not None:
                continue
            rows.append({"n": n, "key": key, "pose": local_world.pose(thing), "state": {}})
        return rows

    def camp_at(self, rows: list, old, new) -> list[tuple]:
        """[(row, place, yaw)]: where each of them stands when the claim `old` lies as `new`. READ: the same place and turn relative
        to the claim. OURS: the height above the server's ground stays (a floor's and what stands on it: above one spot for all of
        it, ranch_more.Ranch._group), for here a thing stands on the ground the server knows, at the old place and at the new."""
        from . import build_place, ranch_more
        ground, out = self.placing._ground, []

        def spot(u: float, v: float) -> tuple:
            dx, dy = build_place.turned(u, v, new.yaw)
            return new.place[0] + dx, new.place[1] + dy
        for row in rows:
            x, y, z = row["pose"]["place"]
            group = ranch_more.Ranch._group(self, row, rows)
            at = spot(*old.local(x, y))
            high = ground(*spot(*old.local(*group))) + z - ground(*group)
            out.append((row, (round(at[0], 1), round(at[1], 1), round(high, 1)), round((row["pose"]["yaw"] + new.yaw - old.yaw) % 360.0, 1)))
        return out

    def in_camps_way(self, number: int, pose) -> bool:
        """The body stands where a solid thing of the camp would come (ALTA_BUILD_SOLID; never without it)."""
        from . import build_solid, building
        from .placing import Pose
        old, rows = self.claim_of(number), self.camp(number)
        if old is None or not rows:
            return False
        new = building.Claim(old.kind, pose.at, round(pose.yaw % 360.0, 1))
        return any(build_solid.in_the_way(self.building, row["key"], Pose(at, yaw)) for row, at, yaw in self.camp_at(rows, old, new))

    def aside(self, numbers):
        """`with`: for the placing rules these things do not stand in the way (READ: the claim's own children are left out of its
        placement check, IgnoreEntities; they move with it)."""
        placing = self.placing

        class Aside:
            def __enter__(self):
                self.was, placing.aside = placing.aside, frozenset(numbers)

            def __exit__(self, *_):
                placing.aside = self.was
        return Aside()

    def bring(self, rows: list, old) -> None:
        """The tent stands at its new place: the camp `rows` (camp(), asked BEFORE the tent was folded, on the claim `old`) comes to it.
        Never raises: what cannot be taken down or stood up stays where it is, with what is in it, and the log says why."""
        self._moved = ""
        number = self.standing()
        new = self.claim_of(number) if number is not None else None
        if not rows or new is None:
            return
        try:
            came, stayed, carried = self._bring(rows, old, new)
        except Exception as ex:  # noqa: BLE001 - the tent stands; a fault here must not end the press
            log.warning("[TENT] the camp did not come along: %s: %s", type(ex).__name__, ex)
            came, stayed, carried = 0, len(rows), 0
        try:
            self.building.tidy()
        except Exception as ex:  # noqa: BLE001
            log.warning("[TENT] the camp was not tidied: %s: %s", type(ex).__name__, ex)
        self._moved = PART_STAYED if stayed else PART_CARRIED if carried else MOVED
        log.info("[TENT] the camp moved with the tent: %d things came along, %d stayed%s", came, stayed,
                 f", {carried} handed over" if carried else "")

    def _bring(self, rows: list, old, new) -> tuple[int, int, int]:
        """-> how many came along, how many stand where they stood, how many could stand nowhere and are the player's again."""
        from . import build_more, building, fires, ranch_more
        data, timber, lamps = building.data(), getattr(self.placing, "timber", None), fires._now
        order = sorted(self.camp_at(rows, old, new), key=lambda t: (t[0]["key"] in data["buildings"], t[0]["key"] in data["kit"]))
        whole = [t for t in order if timber is not None and timber.load_of(t[0]["n"])]      # a log holder with logs in it
        order = [t for t in order if not any(t is w for w in whole)]
        for row, _at, _yaw in order:                     # first all that is in them: a pantry's slots hang on the cabinet's
            row["dark"] = self._lamp_out(lamps, row["n"])
            for name, (out, _back) in ranch_more.CARRIED.items():
                try:
                    state = out(self, row["n"])
                except Exception as ex:  # noqa: BLE001 - it stays in the thing, and the thing stays where it is
                    log.warning("[TENT] %s of %s was not taken out: %s: %s", name, row["key"], type(ex).__name__, ex)
                    row["stays"] = True
                    continue
                if state is not None:
                    row["state"][name] = state
        came = stayed = carried = 0
        for row, at, yaw in order:                       # single things, then walls and floors, houses last (as Pack Up)
            n, key, there = row["n"], row["key"], False
            try:
                if row.get("stays"):
                    raise Refused("what is in it could not be taken out")
                build_more.collected(self.trade, lambda n=n: self.placing.take(n))
            except Exception as ex:  # noqa: BLE001 - Refused: its own rule keeps it (a house with something in it)
                log.info("[TENT] %s (entity %d) stays where it is: %s", key, n, ex)
                there = n in self.world.things and self.placing.up.get(n) == key
            if not there:
                was = n
                try:
                    n = self._stand(key, at, yaw)
                    log.info("[TENT] %s comes along: entity %d is now entity %d at %.0f,%.0f,%.0f", key, was, n, *at)
                    came += 1
                except Exception as ex:  # noqa: BLE001 - no room in the messages: back to where it stood
                    log.warning("[TENT] %s has no room at the new place: %s: %s", key, type(ex).__name__, ex)
                    try:
                        n = self._stand(key, row["pose"]["place"], row["pose"]["yaw"])
                    except Exception as no:  # noqa: BLE001 - nowhere: the thing itself goes into the backpack, never nothing
                        log.warning("[TENT] %s could not stand again: %s: %s; it is handed over", key, type(no).__name__, no)
                        self.trade.hand_over(self.placing.gives_back(key))
                        self._hand_over(key, row["pose"]["place"], row["state"])
                        carried += 1
                        continue
                    stayed += 1
            else:
                stayed += 1
            for name, value in row["state"].items():     # as ranch_more.Ranch._states
                try:
                    ranch_more.CARRIED[name][1](self, n, value)
                except Exception as ex:  # noqa: BLE001 - the thing itself stands
                    log.warning("[TENT] %s of entity %d is not put back: %s: %s", name, n, type(ex).__name__, ex)
            if row["dark"]:
                lamps.out.add(lamps.spot(n))
        for row, at, yaw in whole:                       # it cannot be taken down with its logs: moved as a pulled sled is (timber.pull)
            try:
                self.world.move_thing(row["n"], at, yaw)
                for piece in timber.load_of(row["n"]):
                    timber.render(piece)
                log.info("[TENT] %s comes along with its logs: entity %d at %.0f,%.0f,%.0f", row["key"], row["n"], *at)
                came += 1
            except Exception as ex:  # noqa: BLE001
                log.warning("[TENT] %s with its logs stays: %s: %s", row["key"], type(ex).__name__, ex)
                stayed += 1
        return came, stayed, carried

    def _hand_over(self, key: str, place, state: dict) -> None:
        """What was in a thing that can stand nowhere: nothing of it is lost. It goes the way it goes when such a thing is gone from the
        world: what a box or a station held waits for the next one of its kind (storage.box, station_work.machine, upgrades.take: their
        own rules, and it is saved there); fuel, a cabinet's boxes and a trophy come into the backpack. A bed is claimed anew, and
        a sign's words go with the sign, as when it is taken down. Never raises."""
        from . import build_more, cabinets, home_more, station_work, stations, storage, upgrades
        where = f"{key}@{round(place[0])},{round(place[1])}"
        for name, value in state.items():
            try:
                if name == "box":
                    storage.of(self.trade).kept[where] = value
                elif name == "places":
                    self.trade.hand_over({box: value.count(box) for box in value})
                    cabinets._now.boxes.pop(where, None)
                elif name == "fire":
                    fire = stations.Fire(stations.SPECS[key], self.world.clock)
                    fire.load(value)
                    self.trade.hand_over(fire.take_all())
                elif name == "level":
                    upgrades.of(self.trade).spare.setdefault(key, []).append(int(value))
                elif name == "work":
                    station_work.of(self.trade).machines[where] = station_work.Machine.load(key, value)
                elif name == "trophy":
                    home_more.now().give_back(value)
                elif name == "mill":                     # the saw mill of a Lumber Mill: the same three ways
                    self._hand_over(build_more.MILL, place, value)
                    continue
                elif name in ("bed", "sign"):
                    continue
                else:
                    raise ValueError("nobody knows how it is kept")
                log.info("[TENT] %s of %s is kept", name, key)
            except Exception as ex:  # noqa: BLE001 - the other things in it are still to be kept
                log.warning("[TENT] %s of %s could not be kept: %s: %s: %r", name, key, type(ex).__name__, ex, value)

    @staticmethod
    def _lamp_out(lamps, number: int) -> bool:
        """fires.py keeps a lamp that was put out by its place: taken from there, and True, so that it is dark at the new one."""
        try:
            if lamps is None or not lamps.here() or lamps.spot(number) not in lamps.out:
                return False
            lamps.out.discard(lamps.spot(number))
            return True
        except Exception:  # noqa: BLE001 - a lamp that burns again is no loss
            return False

    def _stand(self, key: str, at, yaw: float) -> int:
        """One thing comes up as placing.put_up sends it; nothing is asked, paid or counted (as ranch_more.Ranch._up and
        local_world._place). Raises Refused or ValueError: no room."""
        from . import loot, placing as rules, spawns
        row = self.placing.row(key)
        own = rules._on("ALTA_PLACE_OWN") and key in spawns.RECIPES and not (row.get("stand_in") or row.get("plan") or row.get("kit"))
        spawn = loot._spawn(key if own else loot.BAG_CARRIER, rules.picture(row), tuple(round(float(v), 1) for v in at), round(yaw % 360.0, 1))
        if row.get("scale"):                             # big_sled.py
            spawn.scale = (float(row["scale"]),) * 3
        number = self.world.add_thing(spawn).number
        self.placing.up[number] = key
        self.trade._told.add(number)                     # who put it there knows
        return number

    # -- the mailbox: mail_window.py --
    def sync_box(self) -> None:
        """mail_window opens at ITS mailbox (`box`). The tent's mailbox is that one unless ALTA_MAILBOX stood one up."""
        if not switches.on(MAILBOX):
            return
        from . import mail_window
        window = mail_window._now
        if window is None or self.building is None:
            return
        old = window.box
        if old is not None and old in self.world.things and not any(old in parts for parts in self.building.parts.values()):
            return                                       # ALTA_MAILBOX's own: that one is the mailbox
        new = self.mailbox()
        if new != old:
            window.box = new
            log.info("[TENT] the mail window opens at the tent's mailbox, entity %s", new)

    # -- the join, /tent --
    def remind(self) -> None:
        """After a join, and when the ghost was put away (right click, U): the tent is still carried, and how it comes back."""
        if self.here() and self.folded > 0 and self.standing() is None and getattr(self.menu, "shown", None) is None:
            tell(self.how(CARRIED))

    def status(self) -> str:
        number = self.standing()
        if number is not None:
            x, y, _ = self.world.things[number].place
            far = math.dist((x, y), self.world.player.position[:2]) / 100.0
            claim = next((c for c in self.building.claims() if c.number == number), None)
            return (f"Your tent stands {far:.0f} m from you" + (f", its camp is {claim.size()}" if claim else "")
                    + ". P at it folds it, and it can be put up again elsewhere."
                    + (f" You also carry {self.folded} folded." if self.folded else ""))
        if self.making() and not self.folded:
            return "Your tent is being made. It is folded when it is done; then " + (
                "U, then Tent, shows it where you look, and F puts it up." if self.menu is not None else "/tent place puts it up in front of you.")
        if self.folded:
            return (f"You carry {self.folded} folded tent{'s' if self.folded > 1 else ''}: "
                    + ("U, then Tent, shows it where you look, and F puts it up." if self.menu is not None else "/tent place puts it up in front of you."))
        from .crafting import costs_text, recipes
        recipe = next((r for r in recipes().values() if r["item"] == TENT), None)
        return "You have no tent. Make one" + (f" ({costs_text(recipe['costs'])})" if recipe else "") + " or choose Tent in the build menu (U)."

    def command(self, rest: str) -> str:
        word = rest.strip().lower()
        if not word:
            return self.status()
        if word == "fold":
            number = self.standing()
            if number is None:
                raise Refused(NONE_UP)
            return self.placing.take(number)
        if word == "place":
            if self.folded < 1:
                raise Refused(BEING_MADE if self.making() else NONE_FOLDED)
            from . import build_menu
            if self.menu is not None and build_menu.enabled():
                self.menu._later(self.item(), None)
                return "The folded tent is shown where you look: F puts it up, right click stops."
            from .placing import AHEAD, Pose               # no build menu: 3 m in front, still under the rules
            x, y, _ = self.world.player.position
            way = math.radians(self.trade.yaw)
            at = (round(x + AHEAD * math.cos(way), 1), round(y + AHEAD * math.sin(way), 1))
            pose = Pose((*at, round(self.placing._ground(*at), 1)), round(self.trade.yaw + 180.0, 1), True, AHEAD)
            try:
                return self.put_up(pose)
            except Refused as ex:
                raise Refused(explain(str(ex))) from None
        raise Refused("say /tent, /tent place or /tent fold")


# --- for the others ------------------------------------------------------------------------------------------------
def now() -> Tent | None:
    return _now if _now is not None and _now.here() else None


def asked(crafting, item: str, times: int) -> bool:
    """HOOK crafting.Crafting.start, before the materials are taken. -> True: this module takes the tent, and the question
    "can it stand in front of you" is not asked, for it is put up later. Raises Refused. False without the switch."""
    me = now()
    if me is None or item != TENT or not ours():
        return False
    me.asked(crafting, times)
    return True


def made(item: str) -> str | None:
    """HOOK crafting.Crafting._deliver. -> what the player reads; None: not ours, it goes up at once as it did."""
    me = now()
    return me.made() if me is not None and item == TENT and ours() else None


def command(rest: str) -> str:
    """HOOK gameplay_commands.GameplayCommands.cmd_tent."""
    me = now()
    if me is None:
        raise Refused(f"the folded tent is off ({SWITCH}=1, and it needs ALTA_BUILDING=1)")
    return me.command(rest)


def _heard(what: str, facts: dict) -> None:
    me = now()
    if me is not None and facts.get("item") == TENT:
        me.stood()


# --- the wraps, once for each object (a kept world has the same ones at every join) -------------------------------------
def _hook_placing(placing) -> None:
    if getattr(placing, "_tent_hooked", False):
        return
    placing._tent_hooked, take, put_up = True, placing.take, placing.put_up

    def tent_put_up(key: str, *args, **kw) -> str:
        """Every tent that comes to stand comes through here. One that is paid for (the build menu's own row) is refused
        while the player has a tent or is getting one: before anything is taken. The folded one is put up by Tent.put_up."""
        me = now()
        if me is not None and key == TENT and ours() and not me._unfolding:
            no = me.other()
            if no:
                raise Refused(no)
        return put_up(key, *args, **kw)

    def tent_take(number: int) -> str:
        """P at the tent, or its row of "take something down": it is folded, the materials are not given a second time."""
        me = now()
        if me is None or placing.up.get(number) != TENT or not (ours() or me._moving):
            return take(number)
        had = placing.__dict__.get("gives_back")
        placing.gives_back = lambda key: {}              # only for this call: trade.outside still counts what a tent is worth
        try:
            said = take(number)                          # raises Refused: then nothing changed
        finally:
            if had is None:
                placing.__dict__.pop("gives_back", None)
            else:
                placing.gives_back = had
        return f"{said} {me.fold()}"
    placing.take, placing.put_up = tent_take, tent_put_up


def _hook_building(b) -> None:
    if getattr(b, "_tent_hooked", False):
        return
    b._tent_hooked, tidy = True, b.tidy

    def tent_tidy() -> None:
        tidy()                                           # the mailbox comes and goes with the tent, and has a new number each time
        me = now()
        if me is not None:
            try:
                me.sync_box()
            except Exception as ex:  # noqa: BLE001 - what stands comes first
                log.warning("[TENT] the mailbox was not looked for: %s: %s", type(ex).__name__, ex)
    b.tidy = tent_tidy


def _hook_menu(menu) -> None:
    if menu is None or getattr(menu, "_tent_hooked", False):
        return
    menu._tent_hooked = True
    lands, put_up, begin = menu.lands, menu._put_up, menu._begin

    def tent_lands(kinds: set) -> list:
        """The row "Tent": the folded one, for nothing, as long as one is carried or in the making (F says to wait for that one)."""
        out, me = lands(kinds), now()
        if me is None or (me.folded < 1 and not me.making()):
            return out
        return [me.item() if item.key == TENT else item for item in out]

    def tent_put_up(pose) -> str:
        me, item = now(), menu.item
        if me is None or item is None or item.key != TENT:
            return put_up(pose)
        if getattr(item, "folded", False) or me.folded > 0:      # also a paid one that was shown before the folded one was made:
            return me.put_up(pose)                               # the one that is carried goes up, and nothing is paid
        return put_up(pose)                                      # paid: placing.put_up (tent_put_up) asks whether it is the only one

    def tent_begin(item, page) -> None:
        begin(item, page)
        shown = menu.shown
        if now() is None or shown is None or item.key != TENT:
            return
        put = shown.put

        def explained() -> str:
            try:
                return put()
            except Refused as ex:                        # why, and what to do: the menu says it on the HUD and over its rows
                raise Refused(explain(str(ex))) from None
        shown.put = explained
        if getattr(item, "folded", False):               # put away without putting it up: say that it is still carried
            end = shown.end

            def ended() -> None:
                end()
                me = now()
                if me is not None:
                    me.world.at(me.world.clock + AWAY, me.remind)
            shown.end = ended
    menu.lands, menu._put_up, menu._begin = tent_lands, tent_put_up, tent_begin


def joined(server) -> Tent | None:
    """Once for each join. HOOK: ds/server.py, by name, the last of the row (after "rest", "ranch" and the mail window, whose
    objects it reads). Raises nothing that the caller does not log."""
    global _now
    _now = None
    events.forget(_heard)
    if not enabled():
        return None
    me = Tent(server)
    if me.placing is None or me.building is None:
        log.info("[TENT] off: a tent needs trading and ALTA_BUILDING=1")
        return None
    from . import progress_save
    _now = me
    events.listen(_heard, "place")
    _hook_placing(me.placing)
    _hook_building(me.building)
    _hook_menu(me.menu)
    me.register = progress_save.character_register(server)
    saved = progress_save.keep(me.register, "tent", me.dump, me.load)
    if not saved:                                        # no saved game: a kept world keeps the number for its next join
        me.folded = int(getattr(me.world, "_tent_folded", 0) or 0)
    me.sync_box()
    if me.folded > 0:
        me.world.at(me.world.clock + REMIND, me.remind)
    log.info("[TENT] on: %s, %d folded%s%s", "one stands" if me.standing() is not None else "none stands", me.folded,
             "" if saved else "; not saved (no saved game)", "" if me.menu is not None else "; no build menu, so /tent place puts it up")
    return me
