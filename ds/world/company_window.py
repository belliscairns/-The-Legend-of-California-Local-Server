"""The game's own Company Progress window (key J) with the PLAYER'S BODY as the holder of the challenges: no party thing (25 December 2026).

  ALTA_COMPANY_WINDOW=sets   step 1: the first J puts the four challenge sets of the company into the world and names them in the
                             challenge manager that stands on the body already. J still opens our page (company_page.py).
  ALTA_COMPANY_WINDOW=1      step 2: that, and J opens the game's own window: tabs TIER 1 to 4 with locks, Summary, search, a row for each
                             challenge with its count, the track of rewards. A script or a switch that is missing: our page. Little room in the
                             messages: the same window with fewer sets at first, or J waits (`put`, `press`).
  ALTA_COMPANY_WINDOW_TITLE=1     with step 2: the title "<name>'s Company Progress". Without it the window has no title, as L has none.
  ALTA_COMPANY_WINDOW_SUMMARY=1   with step 2: a click on "Summary" is kept when the window opens again. NEVER SENT (a record in a record).
                             SEEN 26 December: without that record the button does nothing at all. ALTA_CHALLENGE_SUMMARY=page (challenge_summary.py)
Off: no byte changes. On: also as before until J is pressed for the first time in a join. NOTHING HERE WAS IN A GAME.
Needs, all in run_everything.bat: ALTA_CHALLENGE_LIST=follow (the manager on the body), ALTA_CHALLENGES, ALTA_WINDOWS (the window's script).
ALTA_COMPANY=manager and up (the party as the holder, company.py) goes before this file: then nothing here does anything.

WHY THE BODY CAN HOLD THEM. READ, emulator_out/swarm4/game-side/reader/out/:
  DR_Player_ChallengesPanel.txt, ClientOnlyInterface state 0: the window (932) asks the entity in its variable ChallengeManager for
    GetInterface. In the game that is the party for J and the body for L (DR_PlayerBody.txt states 121 and 120). Nothing in the window or
    the manager asks whether it is a party: "Self().IParty" is only in the name a procedure has for its makers.
  DR_Component_ChallengeManager.txt (1046), Proxy5: tabs, rows and track come from the manager's Groups, Wrappers and PanelType. So the body's
    manager says "group Ranch, panel type Party, these four sets" while J is open and what it always said at any other time.
  The locks. A tab (RootScript_7_EachSet state 1): Self().IProgression.Data.Tier < the set's RequiredTier. The track (Proxy5 state 31):
    procSrc.ITier.Tier < RequiredTier. On the body both are there already: learn_window.py puts 1858 and 2 on it for the crafting window (its
    tier locks were SEEN). With the party as holder it is UNKNOWN which entity Self() is; with the body both are the body.
Every form was in a game before: the sets' things and rows, the record, the manager's map, groups and panel type (L, runs 103305, 141756), 1858 and 2
  (runs 121039 to 121639), a text of no table as a variable (discovery.py's place name).
New are only the values: group 2526, panel type 3274, sets 2637, 2653, 3126, 3182 (READ index.tsv), and that they change while the game runs.
INFERRED, so a run has to show it: that the manager's groups may change (nothing asks them while no challenge window is open; so J and L never
  change places in one message: the one closes, SWAP seconds later the other opens); that the track of rewards draws (L's sets have none).
NOT SENT: the frame's colour (member 7 of 932), the pin on the screen by a click in this window, the text in the search box and the chosen row
  when another tab is clicked (the server answers a click on a tab with the record, and that holds only the set).

A set's data is 17,000 to 36,000 bits (MEASURED). While the window is shut a count that moves is not told; at J it is.
Entities 12240 to 12243; script instances 21120, 21121 on the body (only without ALTA_LEARN_WINDOW=known); the title's text has company.py's
numbers (12750 to 12799)."""
from __future__ import annotations

import logging

from .. import switches

log = logging.getLogger("ds.company_window")

SWITCH = "ALTA_COMPANY_WINDOW"
WINDOW, PERSONAL = "challenges_party", "challenges_personal"          # their names in windows.py
NUMBERS = range(12240, 12244)
ON_BODY = {1858: 21120, 2: 21121}                        # gives the progression out; the tier (learn_window.py has them, else these)
WAIT, LOOK, SWAP = 8.0, 0.1, 0.3                         # seconds: for the sets to arrive; between two looks; from one window to the other
MORE = 1.0                                               # between two tries to add what had no room
CROWDED = "Too much is around you: try it farther off"
NOT_NOW = "Company Progress cannot open now: try again"  # OURS: the same for a reason that is not the room
OPEN_BITS = 1500                                         # what the open window adds to the body's data (MEASURED, the test)
_now: "Window | None" = None


def level() -> int:
    """0 off, 1 the sets only, 2 the window."""
    if switches.on(SWITCH):
        return 2
    return 1 if switches.text(SWITCH).strip().lower() == "sets" else 0


class NoRoom(ValueError):
    """The messages have no room for one set more."""


class Window:
    """One for each join. To challenge_list.Wrapper it is what challenge_list.Lists is: .table, .rows_wanted, .stamp, .seen()."""

    def __init__(self, server) -> None:
        self.server, self.world, self.panels = server, server.world, server.panels
        self._things = self.world.things                 # sim.new_game makes a new one: then this join is over
        self.table, self.rows_wanted, self.stamp = None, True, 0
        self.sets: dict = {}                             # set name -> its Wrapper
        self.waiting = 0.0                               # until when J waits for the sets; 0: it does not
        self.why, self.crowded = "", False               # why the last try brought no set; whether that was the room
        self.said = False                                # this wait's red line was said
        self.picked, self.summary = "", False            # the tab that was clicked last
        self.kept = False                                # ALTA_CHALLENGE_SUMMARY=keep: Summary, as the record says it now
        self.choice = None                               # ALTA_CHALLENGE_SUMMARY=follow: what the window told last (challenge_summary.Choice)
        self.room = 0                                    # what this took of the messages' room
        self.with_title = False                          # its title has room (ALTA_COMPANY_WINDOW_TITLE)
        self.late = False                                # it waited long enough: it opens with the sets the game has
        self.told_open = None                            # J or L, as the body's scripts last said it
        self._going = 0                                  # goes up with every press: a plan of an earlier one does nothing

    def here(self) -> bool:
        return _now is self and self.world.things is self._things

    @property
    def open(self) -> bool:
        return WINDOW in self.panels.shown and level() == 2

    @property
    def ready(self) -> bool:
        """The sets may be named; those that found room later come into the open window one by one."""
        named = [one.named for one in self.sets.values()]
        return any(named) and (all(named) or self.late or self.open)

    def tier(self) -> int:
        from . import company_page
        return company_page._tier(self.server)

    def selected(self) -> str:
        from .company import SET_NAMES
        return self.picked if self.picked in SET_NAMES else SET_NAMES[self.tier() - 1]

    # -- the sets --
    def why_not(self) -> str:
        """What is missing for it; "" when nothing is."""
        from . import challenge_list, company, party_frame, windows
        if WINDOW not in self.panels.windows:
            return "ALTA_WINDOWS has not the window"
        if challenge_list.level() < 1 or challenge_list.kinds_fit(1):
            return "the challenge manager is not on the body (ALTA_CHALLENGE_LIST)"
        if challenge_list.copy_number() != challenge_list.COPY_NUMBER:
            return "the rows' script has no number in the game's dictionary"
        return (company.fits(4) or challenge_list.kinds_fit(4) or
                party_frame.differs({1858: (0, 2, {}), 2: (3, 3, {0: (8, company.STRUCT_KIND), 1: (8, company.STRUCT_KIND)})}))

    def put(self) -> None:
        """The four sets' things into the world, or as many as the messages have room for: the company's own tier first, the others when
        there is more (OURS; `_more`). Raises when it cannot be; then nothing new of it is there."""
        from . import challenge_list, company, producer
        why = self.why_not()
        if why:
            raise ValueError(why)
        prod, room = self.world.producer, self.world.room_bits
        self.table = challenge_list.table()
        number_of = {n: number for n, number in zip(company.SET_NAMES, NUMBERS) if self.table.sets.get(n)}
        wanted = [n for n in number_of if n not in self.sets]
        if len(number_of) != len(NUMBERS) or any(number_of[n] in prod.entities for n in wanted):
            raise ValueError("the four sets or their numbers are not free")
        if not wanted and (self.with_title or not self.titled()):
            return
        text = f"{self.name()} Progress" if self.titled() and not self.with_title else ""
        first, title = 0 if self.sets else OPEN_BITS, 40 + 8 * len(text) if text else 0
        free = float("inf") if room is None else room - self.world.used_bits(wild=False)
        own = self.selected()
        wanted = sorted(wanted, key=lambda n: n != own)[:int(min(len(NUMBERS), max(0, free - first) // challenge_list.RECORD_ROOM))]
        need = first + len(wanted) * challenge_list.RECORD_ROOM
        if need > free or not (wanted or self.sets):
            raise NoRoom("the messages have no room")
        appear = max(1, prod.frame_index + 1)
        producer.try_out([Set(self, name, number_of[name], appear).entity() for name in wanted])
        if text and len(self.sets) + len(wanted) == len(NUMBERS) and need + title <= free:       # the sets come before it
            company.number_for(text)
            self.with_title, need = True, need + title
        for name in sorted(wanted, key=company.SET_NAMES.index):
            self.sets[name] = one = Set(self, name, number_of[name], appear)
            prod.add_entity(one.entity())
        if room is not None:
            self.world.room_bits -= need
            self.room += need
        if wanted:
            log.info("[COMPANY WINDOW] %d of the company's %d sets are in the world: %s", len(self.sets), len(NUMBERS), ", ".join(wanted))

    def _try(self) -> None:
        """`put`, and what stood in the way is kept for the log and for the player. A fault that is none of ours is a warning."""
        try:
            self.put()
            self.why, self.crowded = "", False
        except Exception as ex:  # noqa: BLE001 - it is tried again
            why, had = str(ex) if isinstance(ex, ValueError) else f"{type(ex).__name__}: {ex}", self.why
            self.why, self.crowded = why, isinstance(ex, NoRoom)
            if why != had:
                log.log(logging.INFO if isinstance(ex, ValueError) else logging.WARNING, "[COMPANY WINDOW] not yet: %s", why)

    def _say(self) -> None:
        """J did something: the player must know what. Once for each wait."""
        if not self.said:
            self.said = True
            from . import red_message
            red_message.say(CROWDED if self.crowded or self.sets else NOT_NOW)       # (sets the game was not sent: no room as well)

    def _more(self, this: int) -> None:
        """What had no room when the window was asked for, once there is some."""
        if this != self._going or not self.here() or not (self.open or self.waiting) or (
                len(self.sets) == len(NUMBERS) and (self.with_title or not self.titled())):
            return
        had = self.with_title
        self._try()
        if self.open and self.with_title != had:
            self.panels._changed()
        self.world.at(self.world.clock + MORE, lambda: self._more(this))

    def take_away(self) -> None:
        for one in self.sets.values():
            self.world.producer.remove_entity(one.number)
        self.sets, self.with_title = {}, False
        if self.world.room_bits is not None:
            self.world.room_bits += self.room
        self.room = 0

    def seen(self, one, frame: int) -> None:
        """challenge_list.Wrapper, while a message is made: the game has had this set for NAME_AFTER messages, so it may be named."""
        from .challenge_list import NAME_AFTER
        if one.named:
            return
        if one.number not in self.world.producer._shown:
            one.shown_frame = None
        elif one.shown_frame is None:
            one.shown_frame = frame
        elif frame - one.shown_frame >= NAME_AFTER:
            one.named = True
            if level() == 1 and self.ready or self.open: # step 1: the manager's map goes out with them now; open: one more set came
                self.panels._changed()
                log.info("[COMPANY WINDOW] the game has the sets, the manager names them")

    def named(self) -> dict:
        """{set's number: entity} for the manager's map."""
        from .challenge_list import SETS
        entities, shown = self.world.producer.entities, self.world.producer._shown
        return {SETS[name]: one.number for name, one in self.sets.items()
                if one.named and one.number in shown and one.number in entities and not entities[one.number].leaving}

    # -- opening --
    def press(self) -> bool:
        """J, or the company's name on the bar. -> True: it is done here; False: our page (company_page.key is asked next), only when a
        switch or a script is missing for this window. With no room in the messages it waits for some, and never brings another one (27
        December 2026; the owner: "company pregress wrong menu too". MEASURED, run 20261226-232043: 1,716 bits were free, 2,260 were asked for).
        J again before the window is there changes nothing: it still comes (OURS, 28 December 2026, as F at the job board. Until then a J
        within 1 s ended it without a word, and the window needs about 0.8 s: MEASURED offline, never in a game). J on the open window
        does not come here: `key` leaves it to the panels, which close it."""
        why = "" if self.sets else self.why_not()
        if not why:
            self._try()                                  # _more tries again
        if why:
            log.warning("[COMPANY WINDOW] not the game's own window: %s", why)
        if why or level() == 1:
            return False
        if self.waiting:                                 # J again while it is on its way: the wait goes on
            if not self.sets:                            # MEASURED, the same run: J, and J again 2 s later. He is told why nothing
                self._say()                              # comes
            else:
                log.info("[COMPANY WINDOW] J again while it is on its way: it still comes")
            return True
        self._going += 1
        self.waiting, self.late, self.said = self.world.clock + WAIT, False, False
        self._more(self._going)
        self._look(self._going, list(self.panels.shown), 0)
        return True

    def _look(self, this: int, before: list, swapped: float) -> None:
        """Opens it when the game has the sets. `before`: what was open at the press; whoever opened something else since then wants that."""
        if this != self._going or not self.waiting or not self.here():
            return
        now = self.world.clock
        self.late = now >= self.waiting
        if self.panels.shown != before and self.panels.shown:
            self.waiting = 0.0
            return
        if self.ready and PERSONAL in self.panels.shown:     # never from one to the other in one message
            self.panels._show(None)
            swapped = now + SWAP
        if self.ready and now >= swapped and self.told_open != PERSONAL:     # (a message with L shut was made)
            self.waiting = 0.0
            self.stamp += 1                              # the counts are looked at again
            self.kept = self.summary
            self.panels._show(WINDOW)
            log.info("[COMPANY WINDOW] it is open with %d of the %d sets", len(self.named()), len(NUMBERS))
        elif now >= self.waiting + (SWAP + 2 * LOOK if self.ready else 0):       # (it had to shut L first)
            self.waiting = 0.0
            log.warning("[COMPANY WINDOW] it does not open after %g s: %s", WAIT, "the game did not get the sets" if self.sets else self.why)
            self._say()
            self.take_away()
        else:
            self.world.at(now + LOOK, lambda: self._look(this, before, swapped))

    def to_personal(self) -> bool:
        """L while J is open: the one closes, a moment later the other opens."""
        if self.panels.shown == [WINDOW]:
            self.panels._show(None)
        self._going += 1
        this = self._going

        def then() -> None:
            if this != self._going or not self.here() or self.panels.open is not None:
                return
            if self.told_open == WINDOW:                 # no message with J shut was made yet: the game gave no input
                self.world.at(self.world.clock + LOOK, then)
                return
            self.panels._show(PERSONAL)
        self.world.at(self.world.clock + SWAP, then)
        return True

    # -- what the body says --
    def name(self) -> str:
        from .company import company_name
        return company_name(getattr(getattr(self.server, "begun_play", None), "character_name", ""))

    @staticmethod
    def titled() -> bool:
        return switches.on(SWITCH + "_TITLE")

    def followed(self):
        """ALTA_CHALLENGE_SUMMARY=follow: the choice of this window in this join; at first the tier's tab."""
        from . import challenge_list as L, challenge_summary as S, company
        if self.choice is None:
            self.choice = S.Choice(S.Told(company.GROUP, ((company.GROUP, S.Group(L.SETS[self.selected()], summary=self.summary)),)))
        return self.choice

    def record(self):
        """The window's record InterfaceState: the same forms as challenge_list.interface_state."""
        from . import challenge_list as L, challenge_summary, company
        from .inventory import AnyValue, AssetRef, StructOf
        if challenge_summary.follows():
            return self.followed().record()
        inner, on = {L.G_SET: AssetRef(L.SETS[self.selected()])}, challenge_summary.words()
        if "page" in on:
            inner[L.G_SUMMARY] = challenge_summary.part("keep" in on and self.kept)
        if self.summary and switches.on(SWITCH + "_SUMMARY"):
            inner[L.G_SUMMARY] = StructOf(*L.SUMMARY_TYPE, {L.SUM_SELECTED: True})
        return StructOf(*L.STATE_TYPE, {L.I_BY_SET: True, L.I_GROUP: AssetRef(company.GROUP),
                                        L.I_PER_GROUP: L.AssetMap({company.GROUP: AnyValue(StructOf(*L.PER_GROUP_TYPE, inner))})})

    def manager(self, made: dict) -> dict:
        from . import challenge_list as L, company
        from .inventory import AssetRef, EntityRef, ListOf
        values, mine = dict(made.get("var_values") or {}), {k: L.Box(L.BOX_ENTITY, EntityRef(v)) for k, v in self.named().items()}
        if self.open:
            values.update({L.GROUPS: ListOf(AssetRef(company.GROUP)), L.PANEL_TYPE: AssetRef(company.PARTY_PANEL),
                           L.WRAPPERS: L.AssetMap(mine)})
        elif level() == 1 and self.ready:
            old = values.get(L.WRAPPERS)
            values[L.WRAPPERS] = L.AssetMap({**(old.values if old is not None else {}), **mine})
        else:
            return made
        return dict(made, var_values=values)

    def frame(self, made: dict, entity: int) -> dict:
        from . import challenge_list as L, company
        from .inventory import EntityRef
        values = {L.PANEL_MANAGER: EntityRef(entity or 3), L.PANEL_STATE: self.record()}
        number = company._told(f"{self.name()} Progress") if self.with_title and self.titled() else None
        if number is not None:
            from .mail_window import PlainText
            values[company.PANEL_TITLE] = PlainText(number)
        return company.dress(made, values)

    def tiers(self, instances: list) -> list:
        """The body's 2 and 1858 while the window is open: with the company's tier (learn_window.py may tell a higher one to somebody who
        knows recipes of a higher tier; the locks here are the company's)."""
        from . import company, learn_window, party_frame
        from .inventory import AssetRef
        tier = AssetRef(company.TIERS[self.tier()])
        have = {row[1] for row in instances}
        if 1436 in have:                                 # somebody gives the progression out in the other way: never two
            return instances
        out = [(at, net, dict(st, var_values={0: tier, 1: tier}) if net == 2 else st) for at, net, st in instances]
        out += [(ON_BODY[net], net, dict(party_frame.shape_of(net), branch_value=learn_window.OUT[net],
                                         var_values={0: tier, 1: tier} if net == 2 else {})) for net in ON_BODY if net not in have]
        return sorted(out, key=lambda row: row[0])

    # -- what the window tells --
    def told(self, shot: dict) -> bool:
        from . import challenge_list as L, challenge_summary, company
        again, follows = False, challenge_summary.follows()
        for value in L._states(shot):
            if (value.get("SelectedGroup") or 0) != L._asset64(company.GROUP):
                continue
            if follows:
                kept, sets = self.followed(), {L.SETS[n]: n for n in company.SET_NAMES}
                if kept.told(challenge_summary.read(value, {company.GROUP: list(sets)}), challenge_summary.frame_of(shot)):
                    one = kept.of(company.GROUP)
                    if (sets[one.chosen], one.summary) != (self.selected(), self.summary):
                        log.info("[COMPANY WINDOW] the player looks at %s%s", sets[one.chosen], ", Summary" if one.summary else "")
                    again, self.picked, self.summary = True, sets[one.chosen], one.summary
                continue
            number, entry = L.chosen_set(value), (value.get("PerGroup") or {}).get(value["SelectedGroup"]) or {}
            name = next((n for n in company.SET_NAMES if number and L._asset64(L.SETS[n]) == number), "")
            page = (entry.get("Value") or {}).get("Summary")
            summary = bool(isinstance(page, dict) and (page.get("Value") or {}).get("IsSelected"))
            if not name or (name, summary) == (self.selected(), self.summary):
                continue
            log.info("[COMPANY WINDOW] the player looks at %s%s", name, ", Summary" if summary else "")
            # Summary alone gets no answer: the window keeps its own page (when it has the record Summary). A tab gets one, as L's group does.
            again = name != self.selected() or switches.on(SWITCH + "_SUMMARY")
            self.picked, self.summary = name, summary
        if again:
            self.kept = self.summary
            self.panels._changed()
        return again

    def heard(self, what: str = "", facts=None) -> None:
        self.stamp += 1
        if what == "tier":
            self.picked, self.summary, self.kept, self.choice = "", False, False, None      # a new tier: its tab is the one that is shown next
            if self.open:
                self.panels._changed()


def _set_class():
    from .challenge_list import Wrapper

    class Set(Wrapper):
        """A set's thing. While the window is shut its counts stay as the game was last told: nobody looks at them."""

        def now(self) -> tuple:
            return self.told if self.told is not None and not self.lists.open else super().now()
    return Set


Set = _set_class()


# --- the hooks ----------------------------------------------------------------------------------------------------------
def _mine() -> "Window | None":
    """The window of this join, when it is this file's to say something."""
    from . import company
    return _now if _now is not None and level() and company.level() < 2 and _now.here() else None


def _open_now() -> "Window | None":
    window = _mine()
    return window if window is not None and window.open and window.ready else None


def key(panels, name: str) -> bool:
    """HOOK: window_registry.py, the chain `key`, before company_page. Never raises."""
    window = _mine()
    if window is None or panels is not window.panels or name not in (WINDOW, PERSONAL) or name in panels.shown:
        return False
    try:
        if name == WINDOW:
            return window.press()
        return window.to_personal() if window.open or window.told_open == WINDOW and not panels.shown else False
    except Exception as ex:  # noqa: BLE001 - then our page
        log.warning("[COMPANY WINDOW] %s: %s", type(ex).__name__, ex)
        return False


def live_state(netid: int, made: dict | None, entity: int = 0) -> dict | None:
    """The window's script (932) and the manager's (1046) on the body. HOOK: window_registry.py, the chain `live`, after company. Never raises."""
    from . import challenge_list as L
    if made is None or netid not in (L.PANEL, L.MANAGER):
        return made
    window = _mine()
    if window is not None and netid == L.PANEL:
        window.told_open = next((name for name in (WINDOW, PERSONAL) if name in window.panels.shown), None)
    if window is None or not window.sets:
        return made
    try:
        if netid == L.MANAGER:
            return window.manager(made) if made.get("var_members") == L.MANAGER_MEMBERS else made
        if made.get("var_members") != L.PANEL_MEMBERS:
            return made
        from . import company
        return window.frame(made, entity) if window.open and window.ready else company.undress(made)
    except Exception as ex:  # noqa: BLE001
        log.error("[COMPANY WINDOW] it could not be written: %s: %s", type(ex).__name__, ex)
        return made


def with_parts(instances: list) -> list:
    """The body's script instances with the company's tier in them while the window is open, else the same list. HOOK: ds/server.py,
    wire_instances, after learn_window. Never raises."""
    window = _open_now()
    if window is None:
        return instances
    try:
        return window.tiers(instances)
    except Exception as ex:  # noqa: BLE001
        log.error("[COMPANY WINDOW] the tier could not be written: %s: %s", type(ex).__name__, ex)
        return instances


def feed(shot: dict) -> bool:
    """HOOK: ds/server.py, _on_one_shots, after company.feed. -> True when the body's scripts have to go out again. Never raises."""
    window = _open_now()
    if window is None:
        return False
    try:
        return window.told(shot)
    except Exception as ex:  # noqa: BLE001 - a message of the game must not end the server's reading
        log.warning("[COMPANY WINDOW] the choice could not be read: %s: %s", type(ex).__name__, ex)
        return False


def joined(server) -> "Window | None":
    """HOOK: ds/server.py, by name in _join_windows. Nothing is made and nothing is sent before the first J."""
    global _now
    from . import company, events, producer, progress_save
    if _now is not None:
        events.forget(_now.heard)
        for text, number in company._texts.items():      # a text of the join before is not told at this one
            if text.endswith(" Progress") and not company.level() and producer.ANNOUNCED.get(number) == text:
                del producer.ANNOUNCED[number]
    _now = None
    if not level() or getattr(server, "panels", None) is None:
        return None
    _now = window = Window(server)
    events.listen(window.heard)

    def back(saved) -> None:
        if saved in company.SET_NAMES:
            window.picked = saved
    progress_save.keep(progress_save.character_register(server), "company_tab", lambda: window.picked, back)
    return window
