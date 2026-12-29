"""The window registry (ds/world/window_registry.py): every window is declared, whole, and the four chains of panels.py are
what they were before the registry: the same parts, in the same order, asked with the same values, and the same bytes.

THE CHAINS BEFORE are written down here twice. BEFORE: who is asked, in which order, as names. And `Before`: the code of
panels.HudPanels as it was until 24 December 2026 (emulator_out/swarm11/base, 20:45), word for word but for `from . import`,
which is `from ds.world import` here. The tests ask both, the old code and the registry, the same things and compare.

Standalone: `python tests/test_window_registry.py [test_name ...]`. The last test starts this file twice more (the stand-in game
of the tests; no game, no port) and takes about 20 s; `--bytes before|registry` is what it starts."""
import ast
import hashlib
import importlib
import logging
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from ds.world import panels, window_registry as R, windows  # noqa: E402
from ds.world.panels import (HUD, HUD_BAR, HUD_MEMBERS, HUD_OPEN_BITS, HUD_PANEL_LAYER, HUD_VISIBLE, INVENTORY, INV_BACKPACK,  # noqa: E402
                             INV_BACKPACK_WIDGET, INV_ENUM, INV_FRAME, INV_MEMBERS, INV_PANEL_WIDGET, INV_PANELS_WIDGET, INV_VISIBLE,
                             PANEL_ASSET, X_BUTTON, HudPanels)

WORLD = os.path.join(ROOT, "ds", "world")
log = panels.log

# --- the chains before the registry, as names: (part, the hook that is asked), in the order of the old code ---------------------
BEFORE = {
    "scripts": ["chat", "purse", "windows", "craft_window", "menus", "challenge_list", "mail_window", "job_window", "hud_status",
                "hud_track", "shop_window", "lawless_marks", "horse_window", "paper_doll"],
    "copies": ["purse", "mail_window", "shop_window", "job_window", "menu_fill", "horse_window", "pickup", "glider"],
    "click": ["chat", "mail_window", "shop_window", "loot_panel", "salvage_window", "horse_window", "ranch_panel", "stable_panel", "ask_window", "emotes", "ammo_wheel", "tool_wheel",
              "red_message", "panels"],
    # every script: the first answer is the state
    "live": [("chat", "live_state"), ("purse", "live_state"), ("panels", "_begin"), ("paper_doll", "live_state"),
             ("hud_status", "live_state"), ("mail_window", "live_state"), ("pickup", "live_state"), ("shop_window", "live_state"),
             ("horse_window", "live_state"), ("glider", "live_state"), ("lawless_marks", "live_state"),
             # every script but the HUD's and the inventory's: menus may answer, then each gets what the one before made
             ("menus", "live_state"), ("windows", "live_state"), ("challenge_window", "live_state"), ("craft_window", "live_state"),
             ("job_window", "live_state"), ("hud_track", "live_state"), ("challenge_list", "live_state"), ("hud_track", "panel_state"),
             ("company", "live_state"), ("company_window", "live_state"), ("menu_fill", "live_state"),
             # the HUD's script and the inventory's
             ("panels", "_own_state"), ("shop_window", "beside"), ("loot_panel", "live_state"), ("salvage_window", "live_state")],
    "key": ["company", "company_window", "company_page", "ranch_panel"],         # all but the third of 25 December 2026
    "opened": ["challenge_window", "ranch_panel"],
}
HOOK_OF = {"scripts": "body_scripts", "copies": "with_copies", "click": "feed_click", "live": "live_state"}
SPIED = ("body_scripts", "with_copies", "feed_click", "live_state", "panel_state", "beside", "key", "opened")


class Before:
    """panels.HudPanels of the base, 24 December 2026, 20:45: the four chains written by hand, and the two single hooks."""

    def body_scripts(self, extra: str) -> str:
        for part in (self.chat, self.purse):
            extra = part.body_scripts(extra) if part else extra
        from ds.world import craft_window, menus
        extra = menus.body_scripts(craft_window.body_scripts(windows.body_scripts(extra, self.windows)))
        from ds.world import challenge_list, hud_status, hud_track, job_window, mail_window, shop_window
        for part in (challenge_list, mail_window, job_window, hud_status, hud_track, shop_window):
            extra = part.body_scripts(extra)
        from ds.world import lawless_marks
        extra = lawless_marks.body_scripts(extra)
        from ds.world import horse_window, paper_doll
        return paper_doll.body_scripts(horse_window.body_scripts(extra))

    def with_copies(self, instances: list) -> list:
        from ds.world import mail_window
        from ds.world import job_window, menu_fill, shop_window
        made = menu_fill.with_copies(job_window.with_copies(shop_window.with_copies(
            mail_window.with_copies(self.purse.with_copies(instances) if self.purse else instances))))
        from ds.world import horse_window, pickup
        from ds.world import glider
        return glider.with_copies(pickup.with_copies(horse_window.with_copies(made)))

    def feed_click(self, entity: int, instance: int, state: int, event: str, texts=()) -> bool:
        if self.chat and self.chat.feed_click(entity, instance, state, event, texts):
            return True
        from ds.world import mail_window
        if mail_window.feed_click(entity, instance, state, event):
            return True
        from ds.world import shop_window
        if shop_window.feed_click(entity, instance, state, event, texts):      # the texts: since the tabs of the shop (ALTA_SHOP_CLEAN)
            return True
        from ds.world import loot_panel                  # of 25 December 2026, later than the rest
        if loot_panel.feed_click(entity, instance, state, event):
            return True
        from ds.world import salvage_window              # and this one
        if salvage_window.feed_click(entity, instance, state, event):
            return True
        from ds.world import horse_window
        if horse_window.feed_click(entity, instance, state, event):
            return True
        from ds.world import ranch_panel                 # of 25 December 2026, later than the rest
        if ranch_panel.feed_click(entity, instance, state, event):
            return True
        from ds.world import ask_window, stable_panel    # of 25 December 2026 too
        if stable_panel.feed_click(entity, instance, state, event) or ask_window.feed_click(entity, instance, state, event, texts):
            return True
        from ds.world import emotes
        if emotes.feed_click(entity, instance, state, event):
            return True
        from ds.world import ammo_wheel                  # declared on 25 December 2026, later than the rest
        if ammo_wheel.feed_click(self, instance, state, event):
            return True
        from ds.world import tool_wheel                  # of 25 December 2026, later than the rest
        if tool_wheel.feed_click(self, instance, state, event):
            return True
        from ds.world import red_message                 # of 27 December 2026, later than the rest
        if red_message.feed_click(entity, instance, state, event):
            return True
        if (entity, instance, state) == self._bar:
            name = windows.BY_EVENT.get(event)
            if name in self.windows:
                self.toggle(name)
                return True
            if event == "CloseAll" and self.open is not None:
                self._show(None)
                return True
            if name:
                log.info("[PANEL] the window %s is not switched on: %s", name,
                         windows.WINDOWS[name].why_not or "add it to ALTA_WINDOWS")
            return False
        if self.open is None:
            return False
        for name in self.shown:
            window = windows.WINDOWS[name]
            frame, x = (self._frame, X_BUTTON) if name == "inventory" else (self._part(window.frame, name), window.x)
            if event == x and (entity, instance, state) == frame:
                self.close(name)
                return True
        return False

    def toggle(self, name: str) -> None:
        from ds.world import company, company_page, company_window       # the first and the last of 25 December 2026
        if company.key(self, name) or company_window.key(self, name) or company_page.key(self, name):
            return
        from ds.world import ranch_panel
        if ranch_panel.key(self, name):
            return
        self.close(name) if name in self.shown else self._show(name)

    def _show(self, name) -> None:
        side = windows.together(self.windows)
        stay = [n for n in self.shown if n != name and n in side] if name in side else []
        before = [n for n in self.shown if n not in stay and n != name]
        self.shown = stay + ([name] if name else [])
        self.version += 1
        log.info("[PANEL] %s", "closed" if name is None else f"{name} opened" + (
            f" beside {', '.join(stay)}" if stay else "") + (f", {', '.join(before)} closed" if before else ""))
        from ds.world import challenge_window
        challenge_window.opened(name, getattr(self.chat, "lines", None))
        from ds.world import ranch_panel
        ranch_panel.opened(self, name)

    def live_state(self, netid: int, state: dict, entity: int, instances: dict, backpack: int = 0):
        from ds.world.inventory import AssetRef, EntityRef, ListOf
        from ds.world.producer import NodeHandle
        for part in (self.chat, self.purse):
            mine = part.live_state(netid, state, entity, instances) if part else None
            if mine:
                return mine
        members = state.get("var_members", 0)
        self._instances = (entity, instances)
        from ds.world import paper_doll
        worn = paper_doll.live_state(netid, state)
        if worn:
            return worn
        from ds.world import glider, horse_window, hud_status, lawless_marks, mail_window, pickup, shop_window
        for part in (hud_status, mail_window, pickup, shop_window, horse_window, glider, lawless_marks):
            mine = part.live_state(netid, state, entity, instances)
            if mine:
                return mine
        if (netid, members) not in ((HUD, HUD_MEMBERS), (INVENTORY, INV_MEMBERS)):
            from ds.world import craft_window, menus
            named = menus.live_state(netid, state, self.player_name)
            if named:
                return named
            from ds.world import challenge_window
            made = windows.live_state(netid, state, entity, instances, self.windows, self.shown)
            made = craft_window.live_state(netid, challenge_window.live_state(netid, made) or made, state, backpack)
            from ds.world import challenge_list, job_window
            made = job_window.live_state(netid, made or state, entity) or made
            from ds.world import company, hud_track, menu_fill
            made = hud_track.live_state(netid, made or state) or made
            made = hud_track.panel_state(netid, challenge_list.live_state(netid, made, state, entity))
            from ds.world import company_window          # of 25 December 2026, later than the rest
            made = company_window.live_state(netid, company.live_state(netid, made, state, entity), entity)
            return menu_fill.live_state(netid, made, state, entity, instances, self.open)
        values = dict(state.get("var_values") or {})
        assets = [PANEL_ASSET[name] for name in self.shown if PANEL_ASSET.get(name)]
        visible = ListOf(*map(AssetRef, assets)) if assets else None
        branch = state.get("branch_value", 0)
        if netid == HUD:
            self._bar = (entity, instances[HUD], HUD_BAR)
            branch = branch & ~HUD_OPEN_BITS | (HUD_OPEN_BITS if assets else 0)
            values.pop(HUD_VISIBLE, None)
            if visible:
                values[HUD_VISIBLE] = visible
        else:
            branch = branch & ~1 | (1 if "inventory" in self.shown else 0)
            own = instances[INVENTORY]
            self._frame = (entity, own, INV_FRAME)
            values = {INV_ENUM: AssetRef(PANEL_ASSET["inventory"]), INV_PANEL_WIDGET: NodeHandle(entity, own, INV_FRAME),
                      INV_BACKPACK_WIDGET: NodeHandle(entity, own, 3)}
            if HUD in instances:
                values[INV_PANELS_WIDGET] = NodeHandle(entity, instances[HUD], HUD_PANEL_LAYER)
            if backpack:
                values[INV_BACKPACK] = EntityRef(backpack)
            if visible:
                values[INV_VISIBLE] = visible
        from ds.world import loot_panel, salvage_window, shop_window
        made = loot_panel.live_state(netid, shop_window.beside(netid, dict(state, branch_value=branch, var_values=values), self.open))
        return salvage_window.live_state(netid, made)


OLD = ("body_scripts", "with_copies", "feed_click", "live_state", "toggle", "_show")


class OldPanels(HudPanels):
    """A HudPanels with the chains of before."""
    body_scripts, with_copies, feed_click, live_state = Before.body_scripts, Before.with_copies, Before.feed_click, Before.live_state
    toggle, _show = Before.toggle, Before._show


# --- stand-ins: every hook writes down that it was asked, and with what ---------------------------------------------------------
def plain(value):
    """A value as plain data, so that two of them can be compared: a HudPanels is its name, a game value its type and members."""
    if isinstance(value, HudPanels):
        return "<the panels>"
    if isinstance(value, dict):
        return {plain(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if value is None or isinstance(value, (str, int, float, bool, bytes)):
        return value
    members = getattr(value, "__dict__", None)
    if members is None:
        members = {name: getattr(value, name, None) for name in getattr(type(value), "__slots__", ())}
    return [type(value).__name__, plain(members)]


class Held:
    """The chat or the purse of a HudPanels."""

    def __init__(self, name, spies):
        self.name, self.spies, self.lines, self.typing = name, spies, [], False

    def __getattr__(self, hook):
        if hook not in SPIED:
            raise AttributeError(hook)
        return self.spies.spy(self.name, hook)


class Spies:
    """While it is on, every hook of every declared window answers `answer(part, hook, args)` and is written into `log`."""

    def __init__(self, answer):
        self.answer, self.log, self.kept = answer, [], []

    def spy(self, name, hook):
        def asked(*args):
            self.log.append([name, hook, plain(args)])
            return self.answer(name, hook, args)
        return asked

    def __enter__(self):
        for part in R.PARTS:
            if part.held or part.name == "panels":
                continue
            module = importlib.import_module("ds.world." + part.name)
            for hook in SPIED:
                if callable(getattr(module, hook, None)):
                    self.kept.append((module, hook, getattr(module, hook)))
                    setattr(module, hook, self.spy(part.name, hook))
        return self

    def __exit__(self, *_):
        for module, hook, real in self.kept:
            setattr(module, hook, real)

    def panels(self, kind, held=True, shown=()):
        """A HudPanels (or the one of before) with stand-ins for the chat and the money, that knows where its scripts run."""
        made = kind()
        made.chat, made.purse = (Held("chat", self), Held("purse", self)) if held else (None, None)
        made.windows = [n for n, w in windows.WINDOWS.items() if not w.why_not]
        made.shown = list(shown)
        made._bar, made._frame, made._instances = (3, 7, HUD_BAR), (3, 8, INV_FRAME), (3, {HUD: 7, INVENTORY: 8, 932: 9})
        return made


def both(answer, do, held=True, shown=()):
    """The same thing asked of the old chains and of the registry. -> (what both answered, who was asked, in order)."""
    out = []
    for kind in (OldPanels, HudPanels):
        with Spies(answer) as spies:
            p = spies.panels(kind, held, shown)
            said = do(p)
            out.append((plain(said), spies.log, plain([p.shown, p.version, p._bar, p._frame, p._instances])))
    old, new = out
    assert old[1] == new[1], ("not asked the same way", [a for a, b in zip(old[1], new[1]) if a != b][:1], len(old[1]), len(new[1]))
    assert old[0] == new[0] and old[2] == new[2], ("another answer", old[0], new[0], old[2], new[2])
    return old[0], [(name, hook) for name, hook, _ in old[1]]


# --- the declarations ---------------------------------------------------------------------------------------------------------------
def test_every_declaration_is_whole():
    assert R.FAULTS == () and R.check(stop=True) == (), R.FAULTS
    assert R.strict(), "this file is a test: a fault would stop it"
    HudPanels()                                              # the hook: nothing is raised
    for part in R.PARTS:
        assert len(part.what) > 15 and part.opens and part.closes and len(part.rejoin) > 15, part.name
        assert part.held == (part.name in ("chat", "purse")), part.name
    assert [p.name for p in R.PARTS if p.held] == ["chat", "purse"]


def test_the_chains_are_those_of_before_by_name():
    for chain in ("scripts", "copies", "click", "key", "opened"):
        assert [part.name for part, _ in R.BUILT[chain]] == BEFORE[chain], chain
    assert [part.name for part, _ in R.BUILT["live"]] == [name for name, _ in BEFORE["live"]]
    kinds = [(step.first, step.on) for _, step in R.BUILT["live"]]
    assert kinds[:11] == [(True, R.ANY)] * 11 and kinds[11] == (True, R.OTHER)
    assert kinds[12:22] == [(False, R.OTHER)] * 10 and kinds[22:] == [(False, R.OWN)] * 4
    for chain, rows in R.BUILT.items():
        orders = [step.order for _, step in rows]
        assert orders == sorted(set(orders)), (chain, orders)


def test_a_window_that_forgets_a_part_stops_a_test_and_only_warns_in_a_real_run():
    whole = dict(what="a window that is new", opens="a key", closes="its X", rejoin="made anew at every join",
                 scripts=R.at(500, lambda m, p, extra: extra), copies=R.no("one script"),
                 click=R.at(500, lambda m, p, c: False), live=R.first(500, lambda m, p, c: None))
    assert R.faults((*R.PARTS, R.declare("mail", **whole))) == []
    for word in ("what", "opens", "closes", "rejoin", "scripts", "copies", "click", "live"):
        found = R.faults((*R.PARTS, R.declare("mail", **{k: v for k, v in whole.items() if k != word})))
        assert len(found) == 1 and "mail" in found[0] and f"`{word}`" in found[0], (word, found)
        try:
            R.check(found)                                   # a test run
        except R.Forgotten as ex:
            assert "mail" in str(ex) and word in str(ex)
        else:
            raise AssertionError(f"a window without `{word}` went through a test")
    assert len(R.faults((*R.PARTS, R.declare("mail", **{**whole, "copies": R.no("  ")})))) == 1         # no reason is none
    assert len(R.faults((*R.PARTS, R.declare("mail", **{**whole, "click": "feed_click"})))) == 1        # neither a step nor no()
    assert len(R.faults((*R.PARTS, R.declare("mail", **{**whole, "scripts": R.at(10, len)})))) == 1     # the chat's place
    assert len(R.faults((*R.PARTS, R.declare("no_such_module", **whole)))) == 1
    assert len(R.faults((*R.PARTS, R.declare("mail_window", **{**whole, "scripts": R.at(501, len)})))) >= 1    # declared twice
    # a real run: the same faults are a warning each, the server goes on, and the window's other steps are in the chains
    forgetful = R.declare("mail", **{k: v for k, v in whole.items() if k != "click"})
    found = R.faults((*R.PARTS, forgetful))
    heard, real = [], sys.argv[0]

    class Ear(logging.Handler):
        def emit(self, record):
            heard.append((record.levelno, record.getMessage()))
    ear, kept = Ear(), R.FAULTS
    logging.getLogger("ds.windows").addHandler(ear)
    try:
        sys.argv[0] = os.path.join(ROOT, "ds", "play.py")
        assert not R.strict() or "pytest" in sys.modules
        assert R.check(found, stop=False) == tuple(found)
        assert len(heard) == 1 and heard[0][0] == logging.WARNING and "forgot the chain `click`" in heard[0][1], heard
        R.FAULTS = tuple(found)                              # what the first HudPanels of a real run would find
        if not R.strict():
            HudPanels()                                      # warns again, raises nothing
            assert len(heard) == 2
        sys.argv[0] = real
        try:
            HudPanels()                                      # the same in a test: it stops at the start
        except R.Forgotten:
            pass
        else:
            raise AssertionError("a HudPanels was made in a test with a window that forgot a chain")
    finally:
        sys.argv[0], R.FAULTS = real, kept
        logging.getLogger("ds.windows").removeHandler(ear)
    built = R.chains((*R.PARTS, forgetful))
    assert [p.name for p, _ in built["scripts"]][-1] == "mail" and "mail" not in [p.name for p, _ in built["click"]]


def test_a_faulty_declaration_never_stops_a_join_in_a_real_run():
    """What `faults` complains of is in no chain, so a real run warns and every chain still runs. (The checker of swarm 11
    found two that raised at the join right after the warning: a step that cannot be called, a name that is no module.)
    And the warning says what really happens: two windows at the same place are both asked."""
    asked = []

    def step(chain, answer=None):
        return lambda m, p, value: asked.append(chain) or (answer(value) if answer else None)
    whole = dict(what="a window that is new", opens="a key", closes="its X", rejoin="made anew at every join",
                 scripts=R.at(500, step("scripts", lambda extra: extra + ",NEW")), copies=R.no("one script"),
                 click=R.at(500, step("click")), live=R.first(500, step("live")))
    cases = {                                                # the declaration, what its warning says, which of its steps are asked
        "cannot be called": (R.declare("mail", **{**whole, "scripts": R.at(500, "body_scripts")}), "That step is left out", {"click", "live"}),
        "an `on` that is none": (R.declare("mail", **{**whole, "live": R.first(500, step("live"), on="others")}), "That step is left out",
                                 {"scripts", "click"}),
        "a place that is no number": (R.declare("mail", **{**whole, "click": R.at("500", step("click"))}), "That step is left out",
                                      {"scripts", "live"}),
        "no module": (R.declare("mial_window", **whole), "All its steps are left out", set()),
        "the same place": (R.declare("mail", **{**whole, "scripts": R.at(10, step("scripts", lambda extra: extra + ",NEW"))}),
                           "Both are asked", {"scripts", "click", "live"}),
    }
    heard, real, kept = [], sys.argv[0], (R.BUILT, R.FAULTS)

    class Ear(logging.Handler):
        def emit(self, record):
            heard.append((record.levelno, record.getMessage()))
    ear = Ear()
    logging.getLogger("ds.windows").addHandler(ear)
    p = HudPanels()                                          # made while the declarations are whole
    plain_scripts = p.body_scripts("279")
    try:
        for word, (part, says, still) in cases.items():
            parts = (*R.PARTS, part)
            found = R.faults(parts)
            R.BUILT = R.chains(parts)                        # raises nothing, whatever stands in a declaration
            del asked[:], heard[:]
            said = p.body_scripts("279")                     # the four chains of a join and of a click: nothing is raised
            p.with_copies([])
            assert p.feed_click(1, 2, 3, "x") is False
            p.live_state(932, {"var_members": 9}, 3, {HUD: 7, INVENTORY: 8, 932: 9})
            assert set(asked) == still, (word, asked)
            assert said == plain_scripts + (",NEW" if "scripts" in still else ""), (word, said)
            assert len(found) == 1 and says in found[0], (word, found)
            assert R.check(found, stop=False) == tuple(found)
            assert len(heard) == 1 and heard[0][0] == logging.WARNING and says in heard[0][1] and "goes on" in heard[0][1], (word, heard)
            try:
                R.check(found)                               # a test run still stops at each of them
            except R.Forgotten:
                pass
            else:
                raise AssertionError(f"{word}: went through a test")
            R.FAULTS = tuple(found)                          # what the first HudPanels of a real run would find
            sys.argv[0] = os.path.join(ROOT, "ds", "play.py")
            if not R.strict():
                again = HudPanels()                          # warns again, is made, and its chains run
                assert len(heard) == 2 and again.body_scripts("279") == said
            sys.argv[0] = real
            R.BUILT, R.FAULTS = kept
    finally:
        sys.argv[0] = real
        R.BUILT, R.FAULTS = kept
        logging.getLogger("ds.windows").removeHandler(ear)


def test_the_panels_really_walk_the_registry():
    """A window that is declared is asked by HudPanels itself: in each of the four chains, at a key, and when a window opens.
    The comparing tests below cannot see this: were the chains of panels.py written by hand again, the old code and the new
    would still be equal, the registry dead, and a newly declared window dead in silence (the checker of swarm 11)."""
    asked = []

    def step(chain, answer):
        def asks(m, p, value):
            assert isinstance(p, HudPanels) and m is not None, (chain, m, p)
            asked.append(chain)
            return answer(value)
        return asks
    new = R.declare("mail", what="a window that is new", opens="a key", closes="its X", rejoin="made anew at every join",
                    scripts=R.at(999, step("scripts", lambda extra: extra + ",NEW")),
                    copies=R.at(999, step("copies", lambda made: [*made, "NEW"])),
                    click=R.at(5, step("click", lambda c: c.event == "NewWindow")),
                    live=R.first(5, step("live", lambda c: {"by": "the new window"} if c.netid == 4242 else None)),
                    key=R.at(5, step("key", lambda name: name == "map")),
                    opened=R.at(5, step("opened", lambda name: None)))
    parts = (*R.PARTS, new)
    assert R.faults(parts) == []
    numbers = {HUD: 7, INVENTORY: 8}
    p = HudPanels()
    before = (p.body_scripts("279"), p.with_copies([]), p.feed_click(1, 2, 3, "NewWindow"), p.live_state(4242, {"var_members": 9}, 3, numbers))
    assert before[2] is False and not before[3] and not asked, before
    kept = R.BUILT
    R.BUILT = R.chains(parts)
    try:
        assert p.body_scripts("279") == before[0] + ",NEW"
        assert p.with_copies([]) == [*before[1], "NEW"]
        assert p.feed_click(1, 2, 3, "NewWindow") is True
        assert p.live_state(4242, {"var_members": 9}, 3, numbers) == {"by": "the new window"}
        p.toggle("map")
        assert p.shown == [], "the new window took the key: the game's own window stays shut"
        p._show("character")
        assert p.shown == ["character"]
        assert asked == ["scripts", "copies", "click", "live", "key", "opened"], asked
    finally:
        R.BUILT = kept


def test_a_file_that_looks_like_a_window_must_be_declared():
    import tempfile
    assert R.undeclared(R.PARTS) == []
    with tempfile.TemporaryDirectory() as folder:
        for name in ("mail_window.py", "trade_window.py", "shop_pages.py", "sim.py", "notes_page.txt", "window_registry.py"):
            open(os.path.join(folder, name), "w").close()
        found = R.undeclared(R.PARTS, folder)
        assert len(found) == 1 and "trade_window.py" in found[0], found


def _hooks_by_module() -> dict:
    """{module of ds/world: the functions at its top level that have the name of a hook}. Reads the code, runs nothing."""
    out = {}
    for name in sorted(os.listdir(WORLD)):
        if name.endswith(".py"):
            with open(os.path.join(WORLD, name), encoding="utf-8-sig") as f:
                tree = ast.parse(f.read())
            out[name[:-3]] = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    return out


def test_every_window_module_is_declared_or_an_exception_with_its_reason():
    declared = {part.name for part in R.PARTS if not part.held}
    hooks = _hooks_by_module()
    by_name = {m for m in hooks if m.endswith(("_window", "_page", "_pages")) or m.startswith("window")}
    by_hook = {m for m, have in hooks.items() if have & set(HOOK_OF.values())}
    nobody = sorted((by_name | by_hook) - declared - set(R.EXCEPTIONS) - R.SERVER_PARTS)
    assert not nobody, ("these modules look like a window (their name, or a hook of panels.py) and are neither declared in "
                        "window_registry.PARTS nor in its EXCEPTIONS or SERVER_PARTS", nobody)
    assert all(len(why) > 20 for why in R.EXCEPTIONS.values()), "an exception needs its reason"
    assert len(R.EXCEPTIONS) <= 6 and len(R.SERVER_PARTS) <= 16, "the list of exceptions is to stay short"
    # nothing is on a list for nothing: every name is a file, is on one list only, and a server part is asked by the server
    lists = [declared, set(R.EXCEPTIONS), set(R.SERVER_PARTS)]
    assert all(not (a & b) for n, a in enumerate(lists) for b in lists[n + 1:])
    assert (declared | set(R.EXCEPTIONS) | R.SERVER_PARTS) <= set(hooks), (declared | set(R.EXCEPTIONS) | R.SERVER_PARTS) - set(hooks)
    with open(os.path.join(ROOT, "ds", "server.py"), encoding="utf-8-sig") as f:
        server = f.read()
    with open(os.path.join(WORLD, "weapons.py"), encoding="utf-8-sig") as f:
        server += f.read()                                   # weapons.body_scripts asks worldmap for the server
    for name in sorted(R.SERVER_PARTS):
        assert name in by_hook, (name, "has no hook of that name any more: take it off SERVER_PARTS")
        used = re.search(rf"\b{name}\.(body_scripts|with_copies|feed_click|live_state)\b|from \.world\.{name} import [^\n]*live_state", server)
        assert used, (name, "ds/server.py does not ask it: is it a window of panels.py now?")


def test_a_hook_that_a_module_has_is_in_its_chain():
    """The fault the review named: a window has feed_click, and nobody asks it."""
    hooks = _hooks_by_module()
    for part in R.PARTS:
        if part.held or part.name == "panels":
            continue
        for chain, hook in HOOK_OF.items():
            steps, _ = R._steps(getattr(part, chain))
            assert bool(steps) == (hook in hooks[part.name]), (part.name, hook, "the module has it" if hook in hooks[part.name] else
                                                               "the module has no such function", getattr(part, chain))
    # and the other way round: every step asks a function that is there (the stand-ins of the next tests are asked by each)
    asked = set()

    def answer(name, hook, args):
        asked.add((name, hook))
        return None
    for netid, members in ((932, 9), (HUD, HUD_MEMBERS), (INVENTORY, INV_MEMBERS)):
        both(answer, lambda p: (p.body_scripts("279"), p.with_copies([]), p.feed_click(1, 2, 3, "x"), p.toggle("map"),
                                p.live_state(netid, {"var_members": members}, 3, {HUD: 7, INVENTORY: 8, 932: 9})))
    steps = {(part.name, chain) for chain, rows in R.BUILT.items() for part, _ in rows if part.name != "panels"}
    for name, chain in sorted(steps):
        wanted = {"key": ("key",), "opened": ("opened",), "live": ("live_state", "panel_state", "beside")}.get(chain, (HOOK_OF.get(chain),))
        assert any((name, hook) in asked for hook in wanted), (name, chain, "its step asked no hook of its module")


KNOWN_FAULTS = {}                                        # found by this test and not repaired yet: "module.hook" -> why
# challenge_window.announce stood here until 25 December 2026: menus.announce calls it now (tests/test_ready_rows.py)


def test_what_a_window_needs_at_a_join_is_called_by_somebody():
    """A window that is forgotten at the join keeps the state of the join before, or announces nothing."""
    hooks, texts = _hooks_by_module(), {}
    for folder in (os.path.join(ROOT, "ds"), WORLD):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".py"):
                with open(os.path.join(folder, name), encoding="utf-8-sig") as f:
                    texts[os.path.join(folder, name)] = f.read()
    by_name = set(re.findall(r'"(\w+)"', re.search(r'for name in \(("company".*?)\):', texts[os.path.join(ROOT, "ds", "server.py")]).group(1)))
    lost = {}
    for part in R.PARTS:
        if part.held or part.name == "panels":
            continue
        for hook in ("joined", "announce"):
            if hook not in hooks[part.name]:
                continue
            own = os.path.join(WORLD, part.name + ".py")
            called = any(re.search(rf"\b{part.name}\.{hook}\(", text) for path, text in texts.items() if path != own)
            called = called or (hook == "joined" and part.name in by_name)
            called = called or bool(re.search(rf"(?<![\w.])(?<!def ){hook}\(", texts[own]))      # its own code calls it
            if not called:
                lost[f"{part.name}.{hook}"] = "nobody calls it"
        assert ("joined(" in part.rejoin) == ("joined" in hooks[part.name]), (part.name, "`rejoin` must name its `joined`, or say that it has none")
    assert set(lost) == set(KNOWN_FAULTS), ("a hook of a join that nobody calls (or one that is repaired: then take it off KNOWN_FAULTS)",
                                            sorted(set(lost) ^ set(KNOWN_FAULTS)))


# --- the same parts, in the same order, asked the same way ------------------------------------------------------------------------
def test_scripts_and_copies_as_before():
    for held in (True, False):
        said, asked = both(lambda name, hook, args: f"{args[0]},{name}", lambda p: p.body_scripts("12:c,279"), held)
        names = [n for n in BEFORE["scripts"] if held or n not in ("chat", "purse")]
        assert asked == [(n, "body_scripts") for n in names] and said == "12:c,279," + ",".join(names)
        said, asked = both(lambda name, hook, args: [*args[0], (len(args[0]), name, {})], lambda p: p.with_copies([(1, 12, {})]), held)
        names = [n for n in BEFORE["copies"] if held or n != "purse"]
        assert asked == [(n, "with_copies") for n in names] and [row[1] for row in said[1:]] == names


def test_a_click_as_before():
    names = BEFORE["click"][:-1]
    for held in (True, False):
        for mine in (None, *names):
            said, asked = both(lambda name, hook, args: name == mine, lambda p: p.feed_click(3, 9, 5, "OnClosed", ("a text",)), held)
            there = [n for n in names if held or n != "chat"]
            assert asked == [(n, "feed_click") for n in (there[:there.index(mine) + 1] if mine in there else there)]
            assert said is (mine in there)
    # nobody's: the bar and the X are the last to be asked (the game's own windows, the list window's key, the chat's telling)
    quiet = lambda name, hook, args: False                   # noqa: E731
    said, asked = both(quiet, lambda p: (p.feed_click(3, 7, HUD_BAR, "Map"), p.shown[:], p.feed_click(3, 7, HUD_BAR, "Map"), p.shown[:]))
    assert said == [True, ["map"], True, []] and asked.count(("company_page", "key")) == 2 and asked.count(("challenge_window", "opened")) == 2
    said, _ = both(quiet, lambda p: (p.feed_click(3, 8, INV_FRAME, X_BUTTON), p.shown[:]), shown=("inventory",))
    assert said == [True, []]
    said, _ = both(quiet, lambda p: (p.feed_click(3, 7, HUD_BAR, "CloseAll"), p.feed_click(3, 7, HUD_BAR, "Nothing"), p.feed_click(3, 1, 1, "x")),
                   shown=("map",))
    assert said == [True, False, False]
    # the page of the list window takes the key: the game's own window stays shut, and nobody is told of an opening
    said, asked = both(lambda name, hook, args: hook == "key", lambda p: (p.toggle("challenges_party"), p.shown[:]))
    assert said == [None, []] and asked == [("company", "key")]


SCRIPTS = (("another script", 932, {"var_members": 9, "branch_value": 5, "var_values": {1: "kept"}}),
           ("the HUD's", HUD, {"var_members": HUD_MEMBERS, "branch_value": 1 << 57 | 4, "var_values": {HUD_VISIBLE: "old", 9: "kept"}}),
           ("the inventory's", INVENTORY, {"var_members": INV_MEMBERS, "branch_value": 3, "var_values": {6: "gone"}}),
           ("the HUD's number in another form", HUD, {"var_members": 7}))


def test_the_state_of_a_script_as_before():
    instances = {HUD: 17, INVENTORY: 18, 932: 19}            # other numbers than the panels knew: who remembers them, and when
    for what, netid, state in SCRIPTS:
        own = (netid, state["var_members"]) in ((HUD, HUD_MEMBERS), (INVENTORY, INV_MEMBERS))
        ask = lambda p: p.live_state(netid, state, 5, instances, 44)                         # noqa: E731
        # nobody has anything to say: all are asked, in the order that is written down
        said, asked = both(lambda name, hook, args: None, ask, shown=("inventory", "map"))
        wanted = [row for row in BEFORE["live"] if row[0] != "panels"]
        first, other, last = wanted[:10], wanted[10:21], wanted[21:]
        assert asked == first + (last if own else other) and said is None, (what, said, asked)
        # each one alone has an answer; then every pair of neighbours; then all of them
        every = sorted(set(wanted))
        plans = [{one} for one in every] + [{a, b} for a, b in zip(wanted, wanted[1:])] + [set(every), set(other), set(last)]
        for plan in plans:
            def answer(name, hook, args, plan=plan):
                if (name, hook) not in plan:
                    return None
                given = next((a for a in args[1:] if isinstance(a, dict) and "by" in a), None)
                return {"by": f"{name}.{hook}", "after": given and given["by"], "var_members": state["var_members"]}
            for held in (True, False):
                both(answer, ask, held, shown=("inventory",))
    # the real parts (no stand-ins), every window of the table open in turn, every script of the table
    from ds.world import producer, script_state, sim
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    old, new = OldPanels(), HudPanels()
    for p in (old, new):
        p.windows = [n for n, w in windows.WINDOWS.items() if not w.why_not]
    scripts = sorted({w.script for w in windows.WINDOWS.values() if w.script} | {HUD, INVENTORY})
    numbers = {net: 5 + n for n, net in enumerate(scripts)}
    shapes = {net: script_state.state_for(sim.ADIC_RECORDS[net], producer.DS_SYNC_SIMULATED) for net in scripts}
    assert sum(shape is not None for shape in shapes.values()) >= 9, shapes
    for shown in ([], *([n] for n in old.windows), ["character", "inventory", "crafting"]):
        old.shown, new.shown = list(shown), list(shown)
        for net in scripts:
            if shapes[net] is not None:
                a, b = (p.live_state(net, shapes[net], 3, numbers, 44) for p in (old, new))
                assert plain(a) == plain(b), (shown, net)
        assert (old._bar, old._frame, old._instances) == (new._bar, new._frame, new._instances)


# --- the same bytes in a whole game ------------------------------------------------------------------------------------------------
def _fixed_dice():
    """The same dice in every run: random.Random() and SystemRandom() without a seed take theirs from the system."""
    import random
    count = [0]

    class Dice(random.Random):
        def __init__(self, x=None):
            if x is None:
                count[0] += 1
                x = 7919 * count[0]
            super().__init__(x)
    random.seed(20261224)
    random.Random = random.SystemRandom = Dice


def _a_visit(which: str) -> None:
    """`--bytes before|registry`: a join and a walk through the windows; one check number for each part of it."""
    _fixed_dice()
    if which == "before":
        for name in OLD:
            setattr(HudPanels, name, getattr(Before, name))
    from ds.world import shop_window
    from ds.world.panels import ESCAPE, TAB
    from tests.test_everything import switches
    from tests.test_trade_play import F, Started
    settings = {**switches(), "ALTA_SPAWNS": "vendor_outpost+@180,0,0,180", "ALTA_WILDLIFE": "0", "ALTA_LOOT": "chest_small@700,-500",
                "ALTA_MAILBOX": "270,0", "ALTA_SHOP_WINDOW": "sell", "ALTA_CHALLENGE_WINDOW": "1", "ALTA_JOBS": "1",
                "ALTA_JOB_WINDOW": "accept,objective", "ALTA_EMOTES": "wheel", "ALTA_GLIDER": "1", "ALTA_GLIDER_FLIGHT": "1",
                "ALTA_LAWLESS_SIGN": "1", "ALTA_MENUS": "1", "ALTA_HUD_TRACK": "area,pin,pinrows,tracked,warning"}
    seen = [0]

    def told(g, word):
        sent = g.server.transport.sent
        check = hashlib.sha256()
        for data, _addr in sent[seen[0]:]:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {word}: {len(sent) - seen[0]} datagrams, {sum(len(d) for d, _ in sent[seen[0]:])} bytes, {check.hexdigest()[:24]}, "
              f"open: {g.server.panels.open}")
        seen[0] = len(sent)
    with Started(**settings) as g:
        s = g.server
        g.play(seconds=3)
        told(g, "the join")
        for name in ("inventory", "character", "crafting", "map", "ranch", "challenges_personal", "challenges_party"):
            g.play(windows.WINDOWS[name].key)
            g.play(seconds=0.2)
            told(g, f"the key of {name}")
            g.play(ESCAPE)
            g.play(seconds=0.2)
        g.play(TAB)
        g.play(seconds=0.2)
        told(g, "Tab")
        g.play(TAB)
        for text in ("/window map", "/window map", "/shop", "/job"):
            g.say(text, 0.2)
        told(g, "commands")
        g.play(F)
        g.play(seconds=0.3)
        rows = shop_window._parts.get("rows") or [0]
        s.panels.feed_click(s.body_entity_id or 3, rows[0], 2, "OnLeftClicked")
        g.play(seconds=0.5)
        told(g, "F at the shopkeeper and a click")
        g.play(ESCAPE)
        g.play(seconds=0.2)
        if shop_window._now is not None:
            x, y, z = s.world.player.position
            s.world.move_thing(shop_window._now.keeper, (x + 900, y, z))
        s.mail.send("The Company", "A reward", {"money": {"cash": 10}, "items": [["stone", 1]]}, "Well done.")
        g.play(seconds=0.6)
        g.play(F)
        g.play(seconds=0.8)
        told(g, "a letter and F at the mailbox")
        g.play(ESCAPE)
        g.say("/give stone 3", 0.5)
        told(g, "the end")
        print(f"BYTES faults: {len(g.faults.lines)} {bool(s.world_errors)} {bool(s.errors)}")


def test_the_same_bytes_in_a_whole_game():
    """Every switch of run_everything.bat and the windows it leaves off; the chains of before against the registry."""
    env = {**{k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}, "PYTHONPATH": ROOT, "PYTHONHASHSEED": "0",
           "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "ALTA_WORLD_PACKETS": os.environ.get("ALTA_WORLD_PACKETS", "24")}
    runs = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--bytes", which], cwd=ROOT, env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT) for which in ("before", "registry")]
    said = []
    for run in runs:
        try:
            said.append(run.communicate(timeout=95 if not said else 10)[0].decode("utf-8", "replace"))
        except subprocess.TimeoutExpired:
            run.kill()
            said.append("TOO SLOW " + run.communicate()[0].decode("utf-8", "replace"))
    lines = [[line.strip() for line in text.splitlines() if line.startswith("BYTES ")] for text in said]
    assert all(run.returncode == 0 for run in runs) and len(lines[0]) == 14, (said[0][-800:], said[1][-800:])
    assert lines[0][-1] == "BYTES faults: 0 False False", lines[0][-1]
    assert sum(int(line.split(": ")[1].split()[0]) for line in lines[0][:-1]) > 1500, lines[0]
    opened = [line.rsplit("open: ", 1)[1] for line in lines[0][:-1]]
    assert {"inventory", "character", "crafting", "map", "challenges_personal", "shop", "mail"} <= set(opened), opened
    assert lines[0] == lines[1], [(a, b) for a, b in zip(*lines) if a != b]
    return lines[0]


if __name__ == "__main__":
    if sys.argv[1:2] == ["--bytes"]:
        _a_visit(sys.argv[2])
        sys.exit(0)
    wanted, failed = sys.argv[1:], 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn) and (not wanted or name in wanted):
            try:
                out = fn()
                print("ok  ", name)
                for line in out or ():
                    print("     ", line)
            except Exception as ex:                          # noqa: BLE001 - show every one that fails
                import traceback
                failed += 1
                print("FAIL", name, "-", type(ex).__name__, str(ex)[:1500], traceback.format_exc().splitlines()[-3])
    print("all passed" if not failed else f"{failed} failed")
    sys.exit(bool(failed))
