"""The game's own ranch window, "Ranch Management", with its inside (swarm 14, worker 7; 25 December 2026). OFF BY DEFAULT.

  ALTA_RANCH_PANEL=1       U, or "Ranch" on the bar, opens it, with the buttons of what the player has: Build Mode (our build menu), Found
                           Ranch, Move or Unpack for the tent, Pack Up, Demolish. U or Escape closes it. F at the post opens what it did.
  ALTA_RANCH_PANEL_ASK=1   "Pack Up" is asked in the game's own dialog, with the price. Without it: a second click, and the price on the HUD.
  ALTA_BUILD_NEEDS_RANCH=1 Build Mode is grey without a ranch, and away from it, with the game's own reason: a tent's camp has no build mode
                           (READ DR_RanchPanel, states 39 to 42; the owner's note of 29 December 2026). A text in member 1, as in 3 to 5.
  Pack Up itself is ranch_more.py (ALTA_RANCH_MORE=pack); without it that button is grey and says so.
Off: every byte is as before. On: nothing new goes out until U is pressed, and all of it goes with the closing. It needs ALTA_BUILD_MENU
and the window "ranch" of ALTA_WINDOWS; without them, or with no room in the messages, U asks for the build menu as it did. NOT SEEN YET.
THE ROOM. With ALTA_WORLD_SHARE a full world is no reason: the window goes out with the player's own data, which has its room first in every
message, and the things of the world take turns in the rest (producer._fit). It was asked as if they did not: in run 232043 the world was
full at the tent (61270 of 61542 bits), and U gave the build menu's list instead, with no row in it for the same reason.

READ (emulator_out/swarm4/game-side/reader/out/DR_RanchPanel.txt): the root 1105 draws the frame (state 4, SEEN empty, run 160846) and
calls GetRanchPanelUI on the same body (state 5, bit 17), whose part is 6134: state 2 of it is the widget WBP_RanchManage, which reads
the root's variables. Its buttons are events of that state. THE FORM is the horse window's (6157 calls, 6270 answers; PLAYED): the
caller with the bit of its call, the part started by the caller's instance with its link and "Procedure In" on, the handles in both.
menu_fill.py's step "ranchui" left the call's bit off and stood on the body from the join on; this one replaces it.
The dialog: DR_SharedUIProcedures, 6101 started by 6134, and for the one target 7479, whose widget sends OKPressed and CancelPressed.
INFERRED, so a run has to show it: that the root may be caller and definer at once; that a condition that is off runs what hangs on
its "while false" (7479, state 1); that the buttons are told as events of state 2.
NEVER SENT: bit 10 of 6134 (the location bonuses, "Create Component": the crash of run 153701), its bits 8 and 9 (the permission
lists: their record's type number is in no file here), bit 11 (a part only the game runs), the root's conditions 32 to 43.

OURS: Build Mode is never grey, because the tent is put up there; the tent may be moved more than once a day; Fence and Entrance say
that they are not here yet. After Demolish the button says "Found Ranch" (the game keeps the packed claim: "Unpack Ranch").
Numbers: announced 26700 to 26799 (a text goes out only while the window shows it), script instances 21140 to 21142."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.ranch_panel")

SWITCH, ASK, NAME = "ALTA_RANCH_PANEL", "ALTA_RANCH_PANEL_ASK", "ranch"
NEEDS_RANCH = "ALTA_BUILD_NEEDS_RANCH"
ROOT, UI, DIALOG, EACH, SIM = 1105, 6134, 6101, 7479, 2
ON_BODY = {UI: 21140, DIALOG: 21141, EACH: 21142}
STRUCT, NUMBER, BOOL = "14d394fa0", "14d447968", "14d447728"
BUILD_ERROR, FOUND_TEXT, DEMOLISH_ERROR, PICKUP_ERROR, FOUND_ERROR, TENT_ERROR, TENT_TEXT = 1, 2, 3, 4, 5, 6, 7
RANCH_WIDGET, PRICE, BUILD_SHOW, VALID, DEMOLISH_SHOW, PICKUP_SHOW, FOUND_SHOW = 9, 12, 14, 17, 19, 21, 22
CALL = 1 << 17
HANDLE, WIDGET, LINK_IN, POWER, ASKS = 0, 2, 1 << 4 | 1 << 5, 1 << 0, 1 << 1      # of 6134
D_MESSAGE, D_OK, D_CANCEL, D_WIDGET, D_LETTERS, D_ENTITY, D_IN = 0, 1, 2, 9, 10, 11, 1 << 0 | 1 << 1      # of 6101
E_LINK, E_WIDGET = 1 << 2, 1                             # of 7479
TEXT, HANDLE_KIND, ENTITY = (40, STRUCT), (12, STRUCT), (4, STRUCT)
SHAPES = {ROOT: (25, 44, {**{m: TEXT for m in range(8)}, RANCH_WIDGET: HANDLE_KIND, PRICE: (4, NUMBER),
                          **{m: (1, BOOL) for m in (BUILD_SHOW, VALID, DEMOLISH_SHOW, PICKUP_SHOW, FOUND_SHOW)}}),
          UI: (1, 12, {HANDLE: HANDLE_KIND}),
          DIALOG: (16, 8, {D_MESSAGE: TEXT, D_OK: TEXT, D_CANCEL: TEXT, D_WIDGET: HANDLE_KIND, D_LETTERS: (4, NUMBER), D_ENTITY: ENTITY}),
          EACH: (1, 7, {0: (1, BOOL)})}                  # MEASURED, data/script_state.json

GAME_UI, CONTENT = "GameUI", "Content"
T_FOUND, T_MOVE = (GAME_UI, "RanchManage.Btn_FoundRanch.ButtonText"), (GAME_UI, "RanchManage.Btn_MoveTent.ButtonText")
T_UNPACK = (GAME_UI, "RanchManage.Btn_UnpackTent.ButtonText")
NO_TENT, LOW_TIER = (CONTENT, "DR_RanchPanel.TentNoTentError"), (CONTENT, "DR_RanchPanel.PlacementNotRightTierError")
CONFIRM, CANCEL = (CONTENT, "DR_RanchPanel.PackUpDialog.Confirm"), (CONTENT, "DR_RanchPanel.PackUpDialog.Cancel")
NO_RANCH, NOT_AT_RANCH = (CONTENT, "DR_RanchPanel.BuildModeNoRanchError"), (CONTENT, "DR_RanchPanel.BuildModeNotAtRanchError")      # READ, states 39, 41
UNFINISHED = (CONTENT, "DR_RanchPanel.PackUpUnfinishedBuilding")                  # READ, state 32: while a building site is there
NOT_EMPTY = (None, "Pick up everything on the ranch before demolishing it.")      # READ, literal texts of the script
HOUSES = (None, "Demolish needs an empty ranch. Use Pack Up to take your buildings with you.")
EMPTY = (None, "Your ranch is empty. Use Demolish instead.")
HOUSES_ALONE = (None, "Take your buildings down first.")                          # OURS, while Pack Up is not there
NOT_HERE = (None, "Packing up is not possible on this server yet.")               # OURS
NOT_FOLDED = (None, "Take your tent down with P, then put it up again.")          # OURS, without ALTA_TENT
NUMBERS = {CONTENT: 26700, **{pair[1]: 26701 + n for n, pair in enumerate((
    T_UNPACK, LOW_TIER, CONFIRM, CANCEL, NOT_EMPTY, HOUSES, EMPTY, HOUSES_ALONE, NOT_HERE, NOT_FOLDED, UNFINISHED))}}
QUESTION_FIRST = 26750                                   # one number for each price: a number never means a second thing
QUESTION = "Pack up the ranch and every building on it for {} gold? The price doubles with each move."      # READ Content
ROOM = 6000                                              # bits of a message the open window may take (MEASURED, the test)
WATCH, AFTER, WALK = 0.5, 1.0, 600.0                     # seconds; units one may walk while it is open, as the build menu
LATER = {"CustomizeFenceClicked": "You can not change the fence yet", "CustomizeEntranceClicked": "You can not change the entrance yet"}

_now: "Panel | None" = None
_fit: list = []


def on() -> bool:
    return switches.on(SWITCH)


def fits() -> str:
    """"" when the recorded layouts are the ones this file was written for: a value of another kind crashes the game."""
    if not _fit:
        from . import party_frame
        _fit.append(party_frame.differs(SHAPES))
    return _fit[0]


def money(amount: float) -> str:
    return f"{amount:g}" if amount < 1e6 else f"{amount:.0f}"


class Panel:
    """One for each join."""

    def __init__(self, server) -> None:
        from . import ranch_more                         # ALTA_RANCH_MORE=pack: packing up and unpacking is its work
        self.server, self.world, self.trade, self.panels = server, server.world, server.trade, server.panels
        self.b = self.trade.placing.building
        self.menu = self.b.menu
        self._things = self.world.things
        self.more = ranch_more
        self.asking = False                              # the dialog is up
        self.sure_until = -1.0                           # without the dialog: a second click before this packs up
        self.at = None
        self._round = 0
        self._said = None                                # what the window was told last; None: it is not open
        self.booked = 0                                  # what the open window has taken off the world's room
        self.live = True                                 # False: a fault while it was written; not again in this join

    # -- as a window --
    def here(self) -> bool:
        return _now is self and self.world.things is self._things and self.server.panels is self.panels

    @property
    def open(self) -> bool:
        return self.panels.open == NAME

    def usable(self) -> str:
        """Why the game's window cannot be shown now; "" when it can."""
        if not self.live or not self.here():
            return "it failed before in this join"
        have = self.panels._instances[1]
        if NAME not in self.panels.windows or ROOT not in have:
            return "script 1105 is not on the body (ALTA_WINDOWS)"
        if set(ON_BODY) & set(have):
            return "its parts are on the body already (ALTA_MENUS=ranchui)"
        if self.world.room_bits is not None and ROOM > self._free():
            return "there is no room in the messages"
        from . import producer
        bad = [n for text, n in NUMBERS.items() if producer.ANNOUNCED.get(n, text) != text]
        return f"the numbers {bad} mean something else" if bad else ""

    def show(self) -> bool:
        no = self.usable()
        if no:
            log.info("[RANCH PANEL] the build menu instead: %s", no)
            return False
        self._book(self._spare())
        self.asking, self.at = False, tuple(self.world.player.position[:2])
        self.panels._show(NAME)
        self._round += 1
        self._tell_texts()
        self.world.at(self.world.clock + WATCH, lambda this=self._round: self._watch(this))
        return True

    def hide(self) -> None:
        if self.open:
            self.panels._show(None)
        self.closed()

    def closed(self) -> None:
        """An announced text is in every message: it goes a moment after the last message that names it."""
        self.asking = False
        self.world.at(self.world.clock + AFTER, lambda: None if _now is not None and _now.open else forget())
        if not self.open:
            self._book(0)

    def _free(self) -> int:
        """The bits of a message the window may have."""
        room = self.world.room_bits + self.booked
        return room if self.world.producer.share else room - self.world.used_bits(wild=False)

    def _spare(self) -> int:
        """What of ROOM can be booked and leave everything there that is in the world now: a thing must not go because U was pressed."""
        if self.world.room_bits is None or not self.world.producer.share:
            return ROOM
        # sim.thing_room shrinks at most SHARE_ROOM times as fast as room_bits
        free = (self.world.thing_room - self.world.used_bits(wild=False)) // self.world.SHARE_ROOM
        return max(0, min(ROOM, free + self.booked))

    def _book(self, bits: int) -> None:
        """What comes into the world while the window is open does not take its place in the messages. A new join counts anew."""
        if self.world.room_bits is not None and self.world.things is self._things:
            self.world.room_bits += self.booked - bits
            self.booked = bits

    def _watch(self, this: int) -> None:
        import math
        if this != self._round or not self.here():
            return
        down = getattr(getattr(self.server, "health", None), "down", False)
        if self.open and (down or self.world.player is None or math.dist(self.at, self.world.player.position[:2]) > WALK):
            self.hide()
        if not self.open:
            self.closed()
            return
        self._tell_texts()                               # something was taken down, or the tent's seconds are over
        self.world.at(self.world.clock + WATCH, lambda: self._watch(this))

    # -- what there is --
    def post(self) -> int | None:
        claim = next((c for c in self.b.claims() if c.kind == "ranch"), None)
        return None if claim is None else claim.number

    @property
    def mover(self):
        """ranch_more.Ranch when it packs up ranches, else None."""
        return self.more.now() if self.more.on("pack") else None

    def on_ranch(self) -> list:
        """What stands on the ranch: [(number, key)]."""
        claim = next((c for c in self.b.claims() if c.kind == "ranch"), None)
        return [] if claim is None else self.b.on_claim(claim)

    def unfinished(self) -> bool:
        """A building site is open (ALTA_BUILD_MORE=site)."""
        sites = getattr(getattr(self.menu, "more", None), "sites", None)
        return bool(sites is not None and sites.sites)

    def state(self) -> dict:
        """{member: a pair of texts, a yes or a number}: what the window reads, by the script's own rules (states 16 to 51)."""
        from . import building, permission, tent
        out = {FOUND_TEXT: T_FOUND, TENT_TEXT: T_MOVE, BUILD_SHOW: True, VALID: True}
        mine = tent.now()
        if any(c.kind == "tent" for c in self.b.claims()):
            if mine is None:
                out[TENT_ERROR] = NOT_FOLDED
        elif mine is not None and mine.folded > 0 or self.carried():
            out[TENT_TEXT] = T_UNPACK
        else:
            out[TENT_ERROR] = NO_TENT
        if switches.on(NEEDS_RANCH) and (why := self._no_build_mode()) is not None:
            out[BUILD_ERROR] = why
        if self.post() is None:
            out[FOUND_SHOW] = True
            tiers = getattr(self.server, "tiers", None)
            if permission.on(permission.FOUNDING) and tiers is not None and not tiers.unlocked("ranch"):
                out[FOUND_ERROR] = LOW_TIER
            return out
        out[PICKUP_SHOW] = out[DEMOLISH_SHOW] = True
        there = self.on_ranch()
        site = self.unfinished()
        houses = site or any(k in building.data()["buildings"] for _, k in there)
        if there or site:
            out[DEMOLISH_ERROR] = NOT_EMPTY if not houses else HOUSES if self.mover is not None else HOUSES_ALONE
        if self.mover is None:
            out[PICKUP_ERROR] = NOT_HERE
        else:
            out[PRICE] = self.mover.price()
            if site:
                out[PICKUP_ERROR] = UNFINISHED
            elif not there:
                out[PICKUP_ERROR] = EMPTY
            elif self.mover.packed:
                out[PICKUP_ERROR] = NOT_HERE
        return out

    def _no_build_mode(self) -> tuple | None:
        """Why Build Mode is grey, by the game's own rule: no ranch, or he does not stand on it. A tent's camp has no build mode."""
        claim = next((c for c in self.b.claims() if c.kind == "ranch"), None)
        if claim is None:
            return NO_RANCH
        at = self.world.player.position if self.world.player is not None else None
        return None if at is None or claim.holds(at[0], at[1]) else NOT_AT_RANCH

    def _question(self) -> tuple:
        return None, QUESTION.format(money(self.mover.price()))

    def _tell_texts(self) -> None:
        """Announces the texts the window shows now, and has the body told again when something changed."""
        from . import producer
        from .body_anim import dictionary_number
        pairs = [v for v in self.state().values() if isinstance(v, tuple)]
        if self.asking:
            pairs += [CONFIRM, CANCEL, self._question()]
        want = {}
        for table, text in pairs:
            if table == CONTENT:
                want[NUMBERS[CONTENT]] = CONTENT
            if text in NUMBERS:
                want[NUMBERS[text]] = text
            elif table is None:
                want[QUESTION_FIRST + min(self.mover.moves, 30)] = text
            elif dictionary_number(text) is None:
                raise ValueError(f"no number for {text!r}")
        said = (self.state(), self.asking)
        if said != self._said or any(producer.ANNOUNCED.get(n) != t for n, t in want.items()):
            producer.ANNOUNCED.update(want)
            self._said = said
            self.panels._changed()

    @staticmethod
    def text(pair):
        """The value of one text; None when its number is not announced (then it is not sent: an unknown number crashes the game)."""
        from . import producer
        from .body_anim import dictionary_number
        from .mail_window import PlainText
        from .menu_fill import GameText

        def number(text):
            own = NUMBERS.get(text) or next((n for n in range(QUESTION_FIRST, 26800) if producer.ANNOUNCED.get(n) == text), None)
            return (own if producer.ANNOUNCED.get(own) == text else None) if own else dictionary_number(text)
        table, key = pair
        at = number(key)
        if table is None:
            return None if at is None else PlainText(at)
        first = number(table)
        return None if at is None or first is None else GameText(first, at)

    # -- what the body says --
    def rows(self, instances: list, entity: int) -> list:
        from . import party_frame
        from .inventory import EntityRef
        from .producer import NodeHandle
        root = next((row for row in instances if row[1] == ROOT), None)
        if root is None or set(ON_BODY.values()) & {row[0] for row in instances}:
            return instances
        number, _, state = root
        here = ON_BODY[UI]
        values = dict(state.get("var_values") or {})
        for member, value in self.state().items():
            value = self.text(value) if isinstance(value, tuple) else value
            if value is not None:
                values[member] = value
        inside = NodeHandle(entity, here, WIDGET)
        values[RANCH_WIDGET] = inside
        asks = self.asking and all(self.text(p) is not None for p in (CONFIRM, CANCEL, self._question()))
        parts = [(here, UI, dict(party_frame.shape_of(UI), parent=number, var_values={HANDLE: inside},
                                 branch_value=LINK_IN | (POWER | ASKS if asks else 0)))]
        if asks:
            dialog, each = ON_BODY[DIALOG], ON_BODY[EACH]
            parts.append((dialog, DIALOG, dict(party_frame.shape_of(DIALOG), parent=here, branch_value=D_IN, var_values={
                D_MESSAGE: self.text(self._question()), D_OK: self.text(CONFIRM), D_CANCEL: self.text(CANCEL),
                D_WIDGET: NodeHandle(entity, each, E_WIDGET), D_LETTERS: 26.0, D_ENTITY: EntityRef(entity)})))
            parts.append((each, EACH, dict(party_frame.shape_of(EACH), parent=dialog, branch_value=E_LINK, var_values={})))
        rows = [(number, ROOT, dict(state, branch_value=state.get("branch_value", 0) | CALL, var_values=values)) if row is root else row
                for row in instances]
        return sorted([*rows, *parts], key=lambda row: row[0])

    # -- the clicks --
    def say(self, text: str) -> None:
        from . import red_message
        red_message.say(text)

    def refuse(self, pair) -> bool:
        """A grey button sends nothing in the game; asked all the same, because a click can be on its way when something changes."""
        from .ranch_more import SITE_FIRST as FINISH_FIRST
        from .tent import NONE_UP
        words = {UNFINISHED: FINISH_FIRST, LOW_TIER: "Your company must be Tier 2 to place a ranch", NO_TENT: NONE_UP[:1].upper() + NONE_UP[1:],
                 NO_RANCH: "You need a ranch for that", NOT_AT_RANCH: "You are not at your ranch"}
        self.say(words.get(pair, pair[1].rstrip(".")[:60]))
        return True

    def click(self, instance: int, state: int, event: str) -> bool:
        if (instance, state) == (ON_BODY[EACH], E_WIDGET) and event in ("OKPressed", "CancelPressed"):
            asked, self.asking = self.asking, False
            if asked and event == "OKPressed":
                self.pack_up()
            else:
                self._tell_texts()
            return True
        if (instance, state) != (ON_BODY[UI], WIDGET):
            return False
        if self.asking:                                  # the dialog has the mouse
            return True
        now = self.state()
        log.info("[RANCH PANEL] %s", event)
        if event == "BuildModeClicked" and BUILD_ERROR in now:
            return self.refuse(now[BUILD_ERROR])
        elif event == "BuildModeClicked":
            from . import build_menu
            self.then(lambda: self.menu.open(build_menu.Main(self.menu)))
        elif event == "FoundRanch" and now.get(FOUND_SHOW):
            return self.refuse(now[FOUND_ERROR]) if FOUND_ERROR in now else self.ghost(self._ranch_item())
        elif event == "PackUpClicked":
            return self.refuse(now[TENT_ERROR]) if TENT_ERROR in now else self.move_tent()
        elif event == "FreeRelocateClicked" and now.get(DEMOLISH_SHOW):
            return self.refuse(now[DEMOLISH_ERROR]) if DEMOLISH_ERROR in now else self.demolish()
        elif event == "PickupRanch" and now.get(PICKUP_SHOW):
            return self.refuse(now[PICKUP_ERROR]) if PICKUP_ERROR in now else self.ask()
        elif event in LATER:
            self.say(LATER[event])
        else:
            return False
        return True

    def then(self, do) -> bool:
        """The window goes, and after this input `do` comes: what it opens needs the place."""
        self.hide()
        self.world.at(self.world.clock, lambda: do() if self.here() and self.world.player is not None else None)
        return True

    @staticmethod
    def _ranch_item():
        from . import build_menu, building
        return build_menu.Item(building.RANCH)

    def ghost(self, item, put=None, ask=None) -> bool:
        """The build menu's ghost of `item`; `put(pose)`: what F does instead of putting a new one up; `ask(pose)`: what it would say,
        for the ghost's colour (ghost.py; None: the rules for a new one)."""
        def begin():
            self.menu._begin(item, None)
            if put is not None and self.menu.shown is not None:
                self.menu.shown.do = put
                self.menu.shown.ask = ask
        return self.then(begin)

    # -- the tent: "Move" or "Unpack" --
    def carried(self) -> bool:
        """The tent is in the backpack: with ALTA_BUILDING_ITEMS it is an item there, and nothing is folded (tent.ours)."""
        from . import tent
        from .trade import have
        return not tent.ours() and have(self.trade.bag, tent.TENT) >= 1

    def move_tent(self) -> bool:
        from . import build_solid, tent
        from .trade import Refused
        mine = tent.now()
        if mine is None or mine.standing() is None and mine.folded < 1:
            from .build_menu import Item
            return self.ghost(Item(tent.TENT, own=True))
        if mine.standing() is None:
            return self.ghost(mine.item())

        def place(number: int, pose) -> None:
            up = mine.placing.up
            kept = dict(up)
            camp = [row["n"] for row in mine.camp(number)]           # READ: the camp moves with it, so it is in nobody's way (tent.py)
            del up[number]                               # the rules, as if it did not stand
            try:
                with mine.aside([number, *camp]):        # nor is the tent itself: it may be turned where it stands
                    mine.placing._spot_at(mine.placing.row(tent.TENT), tent.TENT, pose)
            finally:
                up.clear()
                up.update(kept)
            if build_solid.in_the_way(self.b, tent.TENT, pose):      # ALTA_TENT_SOLID: asked by put_up, too, but then it is down already
                raise Refused("you stand in its way: take a step back")
            if mine.in_camps_way(number, pose):          # ALTA_BUILD_SOLID: no box or bench comes up where he stands
                raise Refused(tent.IN_CAMPS_WAY)

        def ask(pose) -> str | None:
            number = mine.standing()
            if number is None:
                return None
            try:
                place(number, pose)
            except ValueError as ex:                     # trade.Refused
                return str(ex)
            return ""

        def put(pose) -> str:
            """The place is asked first; then the tent is folded and put up there, and what stands on its camp comes to the same
            place beside it (READ: the game moves the claim's children with it; tent.py). Refused in between: the tent is folded,
            not lost, and the camp stands where it stood."""
            number = mine.standing()
            if number is None:
                return mine.put_up(pose)
            place(number, pose)
            camp, old = mine.camp(number), mine.claim_of(number)     # before it is folded: then the claim is gone
            mine.fold_to_move(number)
            try:
                with mine.aside([row["n"] for row in camp]):
                    said = mine.put_up(pose)
            except Refused as ex:
                raise Refused(f"{ex}; your tent is folded now") from None
            mine.bring(camp, old)
            return said
        item = mine.item()
        return self.ghost(item, put, ask)

    # -- Demolish --
    def demolish(self) -> bool:
        from .trade import Refused
        number = self.post()
        try:
            self.menu.take(number, self.b.placing.up[number])
            self.say("Your ranch is demolished")
        except Refused as ex:
            self.say(str(ex)[:60])
        self._tell_texts()
        return True

    # -- Pack Up --
    def ask(self) -> bool:
        if self.mover.packed:
            self.say("Unpack what is packed first: F at the post")
            return True
        from .purse import CURRENCY
        coins = float(self.panels.purse.amounts.get(CURRENCY["coins"], 0.0)) if getattr(self.panels, "purse", None) is not None else 0.0
        if coins < self.mover.price():
            self.say(f"Not enough gold: it takes {money(self.mover.price())}")
            return True
        if switches.on(ASK):
            self.asking = True
            self._tell_texts()
        elif self.world.clock <= self.sure_until:
            self.sure_until = -1.0
            self.pack_up()
        else:
            self.sure_until = self.world.clock + 15.0
            self.hide()                                  # the HUD's line lies behind a window: closed, the price can be read
            self.say(f"Pack up for {money(self.mover.price())} gold? Press U, Pack Up again")
        return True

    def pack_up(self) -> None:
        """All of it goes into the pack; F at the post of the next ranch unpacks it (ranch_more.py)."""
        from .trade import Refused
        self.hide()
        try:
            said = self.mover.pack(self.post())
        except Refused as ex:
            said = str(ex)
        self.say(said[:60])


# --- the hooks --------------------------------------------------------------------------------------------------------
def forget() -> None:
    from . import producer
    for n in [n for n in producer.ANNOUNCED if n in range(26700, 26800)]:
        del producer.ANNOUNCED[n]
    if _now is not None:
        _now._said = None


def _open_now() -> Panel | None:
    return _now if _now is not None and _now.live and _now.here() and _now.open and _now._said is not None else None


def with_parts(instances: list, entity: int) -> list:
    """The body's script instances with the inside of the ranch window while it is open, else the same list. HOOK: ds/server.py,
    beside loot_panel.with_parts. Never raises."""
    panel = _open_now()
    if panel is None:
        return instances
    try:
        return panel.rows(instances, entity)
    except Exception as ex:  # noqa: BLE001
        log.error("[RANCH PANEL] the window could not be written: %s: %s", type(ex).__name__, ex)
        panel.live = False
        return instances


def is_open(server) -> bool:
    return _now is not None and _now.server is server and _now.here() and _now.open


def toggle(server=None) -> bool:
    """U, or the window's name on the bar. -> True: it was opened or closed here. False: the caller does what it always did."""
    panel = _now
    if panel is None or not panel.here() or server is not None and server is not panel.server:
        return False
    try:
        if panel.open:
            panel.hide()
            return True
        return panel.show()
    except Exception as ex:  # noqa: BLE001 - then the build menu, as without this file
        log.error("[RANCH PANEL] it cannot be opened: %s: %s", type(ex).__name__, ex)
        panel.live = False
        panel.hide()
        return False


def key(panels, name: str) -> bool:
    """HOOK: window_registry.py, the chain `key`: "Ranch" on the bar. With no room the build menu is asked, not the empty frame."""
    if name != NAME or _now is None or panels is not _now.panels or not _now.here():
        return False
    return toggle() or bool(_now.then(lambda: _now.menu.open()))


def opened(panels, name: str | None) -> None:
    """HOOK: window_registry.py, the chain `opened`: another window took its place, or it was closed by Escape or its X."""
    if _now is not None and panels is _now.panels and name != NAME:
        _now.closed()


def feed_click(entity: int, instance: int, state: int, event: str) -> bool:
    """HOOK: window_registry.py, the chain `click`."""
    panel = _open_now()
    if panel is None or entity != (panel.server.body_entity_id or 3):
        return False
    try:
        return panel.click(instance, state, event)
    except Exception as ex:  # noqa: BLE001
        log.error("[RANCH PANEL] the click %s: %s: %s", event, type(ex).__name__, ex)
        return False


def joined(server) -> Panel | None:
    """Once for each join. HOOK: ds/server.py, by name, after "tent"."""
    global _now
    if _now is not None:
        _now._book(0)
    forget()                                             # what the join before had open
    _now = None
    if not on():
        return None
    b = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
    if getattr(b, "menu", None) is None or getattr(server, "panels", None) is None:
        log.warning("[RANCH PANEL] off: it needs the HUD (ALTA_PANELS) and the build menu (ALTA_BUILD_MENU)")
        return None
    why = fits()
    if why:
        log.warning("[RANCH PANEL] off: %s", why)
        return None
    _now = Panel(server)
    log.info("[RANCH PANEL] on; Pack Up %s", "works" if _now.mover is not None else "is grey")
    return _now
