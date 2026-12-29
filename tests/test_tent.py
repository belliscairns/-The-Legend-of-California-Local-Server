"""The player's own tent, played through with the real server parts (ds/world/tent.py; swarm 12, worker 14).

    crafting -> folded -> U, Tent, the ghost, F -> it stands under the claim rules -> its mailbox opens the mail -> P folds it
    a refusal with its words on the HUD; save and load; a rejoin; a new server; the switch off: the same bytes as base

Run one line, from the server's folder (never all files at once):
    PYTHONPATH=. .venv/Scripts/python.exe tests/test_tent.py [a part of a test's name ...]
`--visit` is not a test: it is the scripted visit that test_off_sends_the_same_bytes runs in a process of its own, with the
tree in the working folder (this one, or the base tree the swarm's copies were taken from)."""
import hashlib
import math
import os
import random
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VISIT = "--visit" in sys.argv
sys.path.insert(0, os.getcwd() if VISIT else ROOT)

U, F, P, RIGHT, ESCAPE = 46, 25, 84, 1, 31
TAP = 0.13                                               # seconds a key is down: a finger's tap
TENT = "building_tent"
ON = {"ALTA_TENT": "1", "ALTA_TENT_MAILBOX": "1"}
OFF = {"ALTA_TENT": "0", "ALTA_TENT_MAILBOX": "0", "ALTA_WEATHER_SEED": "14"}     # the weather's dice are the only ones not fixed


# --- the scripted visit: one process, one tree, the sha256 of every datagram the server sent -------------------------------
def visit(without: bool) -> None:
    """Everything a tent has to do with, with the start file's switches and the tent's own OFF: a tent is crafted (it goes up
    3 m in front, as it always did), F at it, F at its mailbox, P takes it down, U, Tent, the ghost, F. `without`: the module
    is taken out of this tree's hooks, which is what base is."""
    random.seed(14)
    from ds.world import build_place as BP
    from tests.test_build_menu import Flat, TENT_TAKES
    from tests.test_shop_pages_play import Game
    if without:
        from ds.world import tent as T
        T.asked, T.made, T.joined = (lambda *a: False), (lambda *a: None), (lambda server: None)
    with Game(**OFF) as g:
        s = g.server
        p, menu = s.trade.placing, s.trade.placing.building.menu
        x, y, z = s.world.things[g.keeper].place
        s.world.player.position = (x - 9000.0, y, z)
        p.land = Flat(z)
        g.play(seconds=0.5)
        for key, n in TENT_TAKES.items():
            g.give(key, n * 2)
        said = [s._command("/craft tent")]
        g.play(seconds=11)
        number = next((n for n, k in p.up.items() if k == TENT), None)
        said.append(sorted(p.up.values()))
        if number is not None:
            for thing in (number, *p.building.parts.get(number, ())):
                g.stand_at(thing), g.tap()
                g.play(ESCAPE, seconds=TAP), g.play(seconds=0.4)
            g.stand_at(number)
            g.play(P, seconds=TAP), g.play(seconds=0.4)
        said.append(sorted(p.up.values()))
        g.play(U, seconds=TAP), g.play(seconds=0.4)
        g.click("Tent"), g.click("Show it")
        menu.pitch, menu.yaw = -math.degrees(math.atan2(BP.EYE, 600)), 0.0
        menu.shown.moved = -math.inf
        menu._look()
        g.play(F, seconds=TAP), g.play(seconds=2.4)
        said += [sorted(p.up.values()), sorted(g.bag().items()), g.faults.lines]
        total = hashlib.sha256()
        for sent in s.transport.sent:
            data = sent[0] if isinstance(sent, tuple) else sent
            total.update(len(data).to_bytes(4, "big") + data)
        print("SAID", said)
        print("SHA", len(s.transport.sent), total.hexdigest())


if VISIT:
    visit("--without" in sys.argv)
    sys.exit(0)

from ds.world import build_place as BP, building as B, chat, events, hud_status, mail_window  # noqa: E402
from ds.world import prompts, red_message, red_texts, rest as R, tent as T  # noqa: E402
from ds.world.terrain import LOWEST_GROUND  # noqa: E402
from tests.test_build_menu import Built, Flat, TENT_TAKES  # noqa: E402
from tests.test_shop_pages_play import Game  # noqa: E402


class Shore(Flat):
    """Level land, and the sea beyond a line: every spot nearer than the claim's 22 m to it is refused."""
    def __init__(self, z, edge):
        super().__init__(z)
        self.edge = edge
    at = lambda self, x, y: self.z if x < self.edge else LOWEST_GROUND - 500.0  # noqa: E731


class Heard:
    """What the player is told on the HUD, and the events, while it is open."""

    def __enter__(self):
        self.red, self.events, self._say = [], [], red_message.say

        def say(text, seconds=3.0, **_how):
            ok = self._say(text, seconds)
            self.red.append((text, ok))
            return ok
        red_message.say = say
        self._hear = lambda what, facts: self.events.append((what, facts.get("item"), facts.get("type")))
        events.listen(self._hear, "build", "place", "craft")
        return self

    def __exit__(self, *_):
        red_message.say = self._say
        events.forget(self._hear)

    def shown(self, text):
        """It was said, and the HUD took it."""
        return (text, True) in self.red


class Camp(Game):
    """The start file's switches and the tent's own; level land far from the shop; the tent's materials twice."""

    def __init__(self, **more):
        super().__init__(**{**ON, **more})

    def __enter__(self):
        super().__enter__()
        s = self.server
        x, y, z = s.world.things[self.keeper].place
        s.world.player.position = (x - 9000.0, y, z)
        self.level = z
        self.placing, self.menu = s.trade.placing, s.trade.placing.building.menu
        self.placing.land = Flat(z)
        self.play(seconds=0.5)
        for key, n in TENT_TAKES.items():
            self.give(key, n * 2)
        return self

    def key(self, button, after=0.4):
        self.play(button, seconds=TAP)
        self.play(seconds=after)

    def look(self, x, y=0.0):
        menu = self.menu
        menu.pitch, menu.yaw = -math.degrees(math.atan2(BP.EYE, math.hypot(x, y))), math.degrees(math.atan2(y, x))
        menu.shown.moved = -math.inf
        menu._look()
        return menu.shown.spot

    def tents(self):
        return [n for n, k in self.placing.up.items() if k == TENT and n in self.server.world.things]


def half(bag):
    return {key: float(n) for key, n in TENT_TAKES.items()} == {k: v for k, v in bag.items() if k in TENT_TAKES}


# --- the words ----------------------------------------------------------------------------------------------------
def test_every_sentence_fits_the_hud_and_stays_itself():
    """60 letters, plain letters, and no row of red_texts.py or of chat.HINTS turns it into other words."""
    assert len(set(T.SENTENCES)) == len(T.SENTENCES) - 1, "only HAVE_ONE is used twice"
    for text in T.SENTENCES:
        assert len(text) <= red_texts.LONGEST == hud_status.LETTERS, (len(text), text)
        assert hud_status.plain(text) == text, text
        assert red_texts.words_for(text) is None and chat.hint_for(text) is None, (text, red_texts.words_for(text), chat.hint_for(text))
        assert red_texts.sentence(text) == text[:1].upper() + text[1:], text
    told = {"you have a tent already: take it down first": T.HAVE_ONE,                     # building.check, placing.py: as they say it
            "that claim would lie over your other claim": "too close to your ranch land: set the tent further away",
            "a tent's claim has to be 22 m from the water": "you can not place this near water: go further inland",
            "that is too near the water": "you can not place this near water: go further inland",
            "it is too steep there": "too steep for a tent: look at flatter ground",
            "that is too far away": "too far away: look at ground nearer to you",
            "the ground there is too far up or down": "the ground rises or drops too much there: try elsewhere",
            "something of yours stands there already": "something is in the way: turn or step aside",
            "you lack 5 Cloth": "missing materials: U, then Tent, lists what you have"}
    for why, words in told.items():
        assert T.explain(why) == words, (why, T.explain(why))
        assert ":" in words, "why, and after the colon what to do"
    assert T.explain("look where it should stand") == "look where it should stand", "what has no row stays as it is"
    bare = type("NoMenu", (), {"menu": None, "how": T.Tent.how})()                     # where there is no build menu
    for text in (T.MADE, T.FOLDED, T.CARRIED, T.HAVE_FOLDED):
        other = bare.how(text)
        assert "/tent place" in other and " U " not in other and len(other) <= red_texts.LONGEST, other
        assert red_texts.words_for(other) is None and chat.hint_for(other) is None and red_texts.sentence(other) == other[:1].upper() + other[1:]
    print(f"{len(T.SENTENCES)} sentences, {max(map(len, T.SENTENCES))} letters the longest: OK")


# --- the play-through -------------------------------------------------------------------------------------------------
def test_crafted_folded_put_up_mailbox_and_folded_again():
    with Camp() as g, Heard() as h:
        s, p, me = g.server, g.placing, T.now()
        assert me is not None and me.menu is g.menu and mail_window._now is not None, "the start file's switches and ALTA_TENT"
        assert "You have no tent" in g.say("/tent") and "15 Cloth" in g.say("/tent")
        # made: 10 seconds, the materials once, and nothing goes up by itself
        assert g.say("/craft tent").startswith("Making 1 Tent, 10 seconds"), "the recipe is the game's (READ, WIKI)"
        assert T.ONE_AT_A_TIME in g.say("/craft tent"), "a second one while the first is being made"
        g.play(seconds=11)
        assert not p.up and me.folded == 1 and half(g.bag()), (p.up, me.folded, g.bag())
        assert h.shown(T.MADE) and ("craft", TENT, None) in h.events and not [e for e in h.events if e[0] != "craft"], (h.red, h.events)
        # a refusal that costs nothing: one is carried already
        assert T.HAVE_FOLDED in g.say("/craft tent") and half(g.bag()) and s.trade.crafting.job is None
        assert "You carry 1 folded tent" in g.say("/tent")
        # U, Tent: the folded one, for nothing; the ghost; F
        g.key(U)
        assert s.panels.open == "shop" and "Tent >" in g.rows(), (s.panels.open, g.rows())
        g.click("Tent")
        assert g.rows() == ["Show it in front of me", "- It costs nothing", "< Back"], g.rows()
        g.click("Show it")
        assert g.menu.shown is not None and getattr(g.menu.item, "folded", False) and not g.tents()
        # ... refused near the water: why and what to do, on the HUD and for the list; nothing is lost
        px = s.world.player.position[0]
        p.land = Shore(g.level, px + 1500.0)
        g.look(600)                                      # the ghost does not know the claim rules: F is what asks them
        g.key(F)
        words = "you can not place this near water: go further inland"
        assert g.menu.why == words and not g.tents() and me.folded == 1, (g.menu.why, p.up, me.folded)
        assert h.shown(words[:1].upper() + words[1:]) and g.menu.shown is not None, h.red
        # ... a right click puts the ghost away: the tent is still carried, and the HUD says how it comes back
        g.key(RIGHT)
        assert g.menu.shown is None and me.folded == 1 and h.shown(T.CARRIED), h.red
        assert "shown where you look" in g.say("/tent place", 0.6) and g.menu.shown is not None
        # ... and where it may stand
        p.land = Flat(g.level)
        assert not g.look(600).why
        g.key(F, after=0.8)
        (tent,) = g.tents()
        assert me.folded == 0 and half(g.bag()) and g.menu.shown is None, "it stands, and it was not paid a second time"
        assert h.shown(T.UP), h.red
        assert h.events.count(("place", TENT, None)) == 1 and h.events.count(("build", TENT, "Camp")) == 1, h.events
        claim = p.building.claim_at(*s.world.things[tent].place[:2])
        assert claim is not None and claim.kind == "tent" and claim.size() == "16 m by 16 m"
        used, room = s.world.used_bits(), s.world.room_bits
        assert room is None or used <= room, (used, room)
        # one tent: the game's rule, also for whoever crafts
        assert T.HAVE_ONE in g.say("/craft tent") and half(g.bag()), "RequireNoOtherClaimsOfType, asked before anything is taken"
        assert "Your tent stands" in g.say("/tent")
        # its mailbox: the button was there, now F opens the mail
        box = me.mailbox()
        assert box is not None and box in p.building.parts[tent] and mail_window._now.box == box
        button = prompts.shown(s.world, box)
        assert button is not None and button.kind == "mailbox" and button.live, "[F] Access mail"
        g.stand_at(box), g.tap()
        assert s.panels.open == mail_window.NAME, s.panels.open
        g.key(ESCAPE)
        assert s.panels.open is None
        # P folds it: nothing comes back twice, the mailbox goes with it
        g.stand_at(tent)
        g.key(P, after=0.8)
        assert not g.tents() and me.folded == 1 and half(g.bag()), (p.up, me.folded, g.bag())
        assert h.shown(T.FOLDED) and mail_window._now.box is None and box not in s.world.things
        # and up again by the list's row of "take down" and /tent place
        assert "shown where you look" in g.say("/tent place", 0.6)
        g.look(600)
        g.key(F, after=0.8)
        (tent,) = g.tents()
        assert me.folded == 0 and mail_window._now.box == me.mailbox() is not None
        assert "It is folded" in g.menu.take(tent, TENT) and me.folded == 1 and not g.tents()
        g.play(seconds=0.5)
        print(f"   messages at their fullest: {used} bits used" + (f" of {room}" if room is not None else ", no limit set"))
        g.fine()
    print("crafted, folded, put up under the rules, mail at its mailbox, folded again: OK")


def test_one_tent_however_it_comes():
    """Standing, folded and in the making are never more than one, and no materials are taken for a second (FOUND by the
    checker, 25 December: /craft tent, then within its 10 seconds U, Tent, Show, F with a second set of materials gave two)."""
    def one(g, me, where):
        making = 1 if me.making() else 0
        assert len(g.tents()) + me.folded + making <= 1, (where, g.tents(), me.folded, making)

    # 1. the tent is being made; the build menu is asked for one meanwhile
    with Camp() as g, Heard() as h:
        s, p, me = g.server, g.placing, T.now()
        assert me.other() is None and not me.making()
        assert g.say("/craft tent").startswith("Making 1 Tent, 10 seconds") and me.making() and half(g.bag())
        assert me.other() == T.BEING_MADE and T.BEING_MADE in g.say("/tent place") and "is being made" in g.say("/tent")
        g.play(seconds=1.0)
        g.key(U)
        g.click("Tent")
        assert g.rows() == ["Show it in front of me", "- It costs nothing", "< Back"], ("the one in the making, not a paid one", g.rows())
        g.click("Show it")
        g.look(600)
        g.key(F, after=0.8)
        one(g, me, "F while it is made")
        assert not g.tents() and me.folded == 0 and half(g.bag()) and g.menu.why == T.BEING_MADE, (g.tents(), me.folded, g.bag(), g.menu.why)
        assert h.shown(T.BEING_MADE[:1].upper() + T.BEING_MADE[1:]), h.red
        try:                                             # whoever else asks placing for a paid tent meanwhile: the same answer
            p.put_up(TENT, paid=True)
            raise AssertionError("a paid tent went up while another is being made")
        except ValueError as ex:
            assert str(ex) == T.BEING_MADE and not g.tents(), ex
        g.play(seconds=11)
        one(g, me, "made")
        assert not g.tents() and me.folded == 1 and half(g.bag()) and h.shown(T.MADE), (g.tents(), me.folded, g.bag(), h.red)
        try:
            p.put_up(TENT, paid=True)
            raise AssertionError("a paid tent went up while one is carried")
        except ValueError as ex:
            assert str(ex) == T.HAVE_FOLDED and not g.tents() and me.folded == 1, ex
        if g.menu.shown is None:
            g.say("/tent place", 0.6)
        g.look(600)
        g.key(F, after=0.8)
        one(g, me, "up")
        assert len(g.tents()) == 1 and me.folded == 0 and half(g.bag()), "the one that was made stands; the second set was never taken"
        try:
            p.put_up(TENT, paid=True)
            raise AssertionError("a paid tent went up while one stands")
        except ValueError as ex:
            assert str(ex) == T.HAVE_ONE and len(g.tents()) == 1, ex
        g.fine()
    # 2. the other way round: the PAID tent is shown first, then one is crafted
    with Camp() as g, Heard() as h:
        s, p, me = g.server, g.placing, T.now()
        g.key(U)
        g.click("Tent")
        assert len(g.rows()) == 6 and "- 15 Cloth (you have 30)" in g.rows(), ("the paid one: nothing is carried or made", g.rows())
        g.click("Show it")
        assert g.menu.shown is not None and not getattr(g.menu.item, "folded", False)
        assert g.say("/craft tent").startswith("Making 1 Tent, 10 seconds") and half(g.bag())
        assert g.menu.shown is not None and me.making(), "the paid one is still shown while the other is made"
        g.look(600)
        g.key(F, after=0.8)
        one(g, me, "F at the paid one while the other is made")
        assert not g.tents() and half(g.bag()) and g.menu.why == T.BEING_MADE, (g.tents(), g.bag(), g.menu.why)
        g.play(seconds=11)
        one(g, me, "made, the paid one still shown")
        assert me.folded == 1 and not g.tents() and half(g.bag())
        assert g.menu.shown is not None and not getattr(g.menu.item, "folded", False), "the paid one is still shown"
        g.look(600)                                      # F at the paid one now: the carried one goes up, nothing is paid
        g.key(F, after=0.8)
        one(g, me, "F at the paid one, one carried")
        assert len(g.tents()) == 1 and me.folded == 0 and half(g.bag()), (g.tents(), me.folded, g.bag())
        g.fine()
    print("one tent, however it comes: while one is made, carried or standing no second is paid for: OK")


def test_without_the_build_menu_the_command_puts_it_up():
    with Built(ALTA_BUILD_MENU="0", ALTA_RED_MESSAGES="1", **ON) as g, Heard() as h:
        s, p, me = g.server, g.server.trade.placing, T.now()
        assert me is not None and me.menu is None
        g.give(**TENT_TAKES)
        assert g.say("/craft tent").startswith("Making 1 Tent")
        g.play(seconds=11)
        assert me.folded == 1 and not p.up and not any(g.bag().get(k) for k in TENT_TAKES)
        assert [text for text, _ in h.red] == ["Tent made and folded. Type /tent place to set it up"], h.red
        x = s.world.player.position[0]
        p.land = Shore(p.land.z, x + 1500.0)
        said = g.say("/tent place")
        assert "you can not place this near water: go further inland" in said and me.folded == 1 and not p.up, said
        p.land = Flat(p.land.z)
        assert "Tent is up" in g.say("/tent place", 0.6) and me.folded == 0 and list(p.up.values()) == [TENT]
        assert T.NONE_FOLDED in g.say("/tent place") and h.events.count(("build", TENT, "Camp")) == 1
        assert "It is folded" in g.say("/tent fold") and me.folded == 1 and not p.up
        assert T.NONE_UP in g.say("/tent fold")
        assert "/tent place" in g.say("/tent nonsense")
        g.ok()
    print("/tent place and /tent fold, with the rules, where there is no build menu: OK")


# --- saved ------------------------------------------------------------------------------------------------------------
def _saved(restart: bool):
    from tests.test_everything import switches
    from tests.test_world_save import bag, given, new_process, say
    from tests.test_world_start import Clock, One, START
    settings = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_BEACH": "0", "ALTA_STICKS": "0",
                "ALTA_SPAWNS": "", "ALTA_LOOT": "drops", "ALTA_START_KIT": "game", "ALTA_TUTORIAL": "0", **ON}
    name = "tent_restart" if restart else "tent_rejoin"

    def again(v, clock):
        """The player is away for five minutes; then the same server again, or a new one that reads the file."""
        v.leave()
        saved = v.file
        clock.now += 300.0
        if restart:
            new_process()
            T._now = R._now = None
            v = One(name, clock, **settings)
        v.join()
        v.s.trade.placing.land = Flat(START[2])
        v.play(None, 1.0)
        return v, saved

    def materials(v):
        return {k: n for k, n in bag(v).items() if k in TENT_TAKES}

    with Clock() as clock, Heard() as h:
        new_process()
        T._now = None
        v = One(name, clock, **settings).join()
        v.s.trade.placing.land = Flat(START[2])
        say(v, "/clearinventory")
        given(v, *(f"{key} {n}" for key, n in TENT_TAKES.items()), "furniture_bedroll", "storage_crate", "stone 9")
        assert say(v, "/craft tent").startswith("Making 1 Tent")
        v.play(None, 11.0)
        assert T.now().folded == 1 and not materials(v) and not v.s.trade.placing.up
        # 1. a folded tent is the character's: it is in the file, and back
        v, saved = again(v, clock)
        assert saved["progression"]["parts"]["tent"] == {"folded": 1}, saved["progression"]["parts"].get("tent")
        assert not [row for row in saved.get("local_world", {}).get("camp", []) if row["key"] == TENT]
        me, p = T.now(), v.s.trade.placing
        assert me is not None and me.folded == 1 and not p.up and not materials(v), "not lost, not doubled, not paid back"
        try:                                             # one tent, also after the join: no paid one beside the carried one
            p.put_up(TENT, paid=True)
            raise AssertionError("a paid tent went up beside the folded one")
        except ValueError as ex:
            assert str(ex) == T.HAVE_FOLDED and not p.up and me.folded == 1, ex
        v.play(None, T.REMIND + 1.0)
        assert h.shown(T.CARRIED), h.red
        # 2. it is put up, with a bed and the camp's box: all of it is in the file, and back
        menu = p.building.menu
        (item,) = [i for i in menu.lands(set()) if i.key == TENT]
        assert getattr(item, "folded", False) and not item.costs
        menu.server = v.s
        menu.choose(item)
        v.play(None, 0.6)
        menu.pitch, menu.yaw = -math.degrees(math.atan2(BP.EYE, 600)), 0.0
        menu.shown.moved = -math.inf
        menu._look()
        assert "Tent is up" in menu.confirm(), menu.why
        v.play(None, 0.6)
        x, y, z = v.world.player.position
        v.play((x + 300, y + 300, z), 1.0)
        assert "is up" in say(v, "/place bedroll", 1.0)
        v.play((x + 300, y - 300, z), 1.0)
        assert "is up" in say(v, "/place storage_crate", 1.0)
        assert not say(v, "/camp put stone 7").startswith("Not done")
        v.play((x + 300, y + 300, z), 1.0)
        assert "lie down" in say(v, "/comfort sleep", 2.6), "the bedroll on the camp is the bed (READ: only beds are wake-up places)"
        assert T.now().folded == 0 and R.now().kind == "furniture_bedroll" and v.world.health.maximum == 105
        v, saved = again(v, clock)
        assert saved["progression"]["parts"]["tent"] == {"folded": 0}
        assert sorted(row["key"] for row in saved["local_world"]["camp"]) == [TENT, "furniture_bedroll", "storage_crate"]
        me, p = T.now(), v.s.trade.placing
        p.building.tidy()
        assert sorted(p.up.values()) == [TENT, "furniture_bedroll", "storage_crate"] and me.folded == 0, (p.up, me.folded)
        tent = me.standing()
        assert [c.kind for c in p.building.claims()] == ["tent"] and len(B.beds_of(v.world)) == 1
        assert me.mailbox() in p.building.parts[tent] and mail_window._now.box == me.mailbox(), "the mailbox is raised again"
        assert R.now().kind == "furniture_bedroll" and v.world.health.maximum == 105, "Well Rested is still there"
        crate = next(n for n, k in p.up.items() if k == "storage_crate")
        assert v.s.trade.storage.box(crate).items() == {"stone": 7.0} and bag(v).get("stone") == 2
        try:                                             # the backpack has no materials now: the rule itself is asked
            T.asked(v.s.trade.crafting, TENT, 1)
            raise AssertionError("a second tent may be made while one stands")
        except ValueError as ex:
            assert str(ex) == T.HAVE_ONE, ex
        # 3. it is folded: the tent is the character's again, the rest of the camp stays where it stands
        assert "It is folded" in say(v, "/tent fold") and me.folded == 1
        v, saved = again(v, clock)
        assert saved["progression"]["parts"]["tent"] == {"folded": 1}
        me, p = T.now(), v.s.trade.placing
        assert me.folded == 1 and me.standing() is None and sorted(p.up.values()) == ["furniture_bedroll", "storage_crate"]
        assert not materials(v), "a folded tent never pays its materials back"
        assert not v.s.world_errors and not v.s.errors, (v.s.world_errors, v.s.errors)
        v.leave()
        new_process()
        T._now = R._now = None


def test_saved_and_back_after_a_rejoin():
    _saved(False)
    print("folded, standing with bed and box, folded again: each is back after a rejoin in a kept world: OK")


def test_saved_and_back_after_a_restart():
    _saved(True)
    print("folded, standing with bed and box, folded again: each is back in a new server that reads the file: OK")


# --- off ----------------------------------------------------------------------------------------------------------
def test_off_is_as_before():
    """Without the switch nothing of this module is there: the tent goes up in front, and P gives its materials back."""
    with Camp(ALTA_TENT="0", ALTA_TENT_MAILBOX="0") as g, Heard() as h:
        s, p = g.server, g.placing
        assert T.now() is None and not hasattr(p, "_tent_hooked") and not hasattr(g.menu, "_tent_hooked")
        assert not hasattr(p.building, "_tent_hooked") and "gives_back" not in p.__dict__
        assert T.asked(s.trade.crafting, TENT, 1) is False and T.made(TENT) is None
        assert "ALTA_TENT=1" in g.say("/tent")
        g.say("/craft tent")
        g.play(seconds=11)
        (tent,) = g.tents()
        assert half(g.bag()) and not h.red and ("build", TENT, "Camp") not in h.events, (h.red, h.events)
        assert mail_window._now.box is None, "its mailbox opens nothing, as before"
        g.stand_at(tent)
        g.key(P, after=0.8)
        assert not g.tents() and {k: g.bag().get(k) for k in TENT_TAKES} == {k: 2.0 * n for k, n in TENT_TAKES.items()}
        g.fine()
    with Camp(ALTA_TENT_MAILBOX="0") as g:               # the tent's switch alone: the mailbox stays as it was
        me = T.now()
        g.say("/craft tent")
        g.play(seconds=11)
        g.say("/tent place", 0.6)
        g.look(600)
        g.key(F, after=0.8)
        assert g.tents() and me.mailbox() is not None and mail_window._now.box is None
    print("off: nothing of it is there, and each switch alone does only its own: OK")


def test_off_sends_the_same_bytes():
    """The scripted visit (`visit`, above) three times, each in a process of its own: this tree with the switches off, this
    tree with the module taken out of its hooks, and the base tree the swarm's copies were taken from, when it is there
    (TENT_BASE names another one). Never more than two at once. Where there is no base tree, as in the real server folder
    after the merge, only the first two are compared: the test says so."""
    base = os.environ.get("TENT_BASE") or os.path.normpath(os.path.join(ROOT, "..", "..", "base"))
    runs = {"off": (ROOT, []), "taken out": (ROOT, ["--without"])}
    if os.path.isdir(os.path.join(base, "ds")) and os.path.isdir(os.path.join(base, "tests")):
        runs["base"] = (base, [])

    def begin(name):
        tree, more = runs[name]
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=tree, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", ALTA_WORLD_PACKETS="24")
        return subprocess.Popen([sys.executable, os.path.abspath(__file__), "--visit", *more], cwd=tree, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    waiting, going, shas = list(runs), {}, {}
    while waiting or going:
        while waiting and len(going) < 2:                # at most two visits at once
            name = waiting.pop(0)
            going[name] = begin(name)
        name = next(iter(going))
        process = going.pop(name)
        out = process.communicate(timeout=100)[0].decode("utf-8", "replace")
        line = next((x for x in out.splitlines() if x.startswith("SHA ")), None)
        assert process.returncode == 0 and line, (name, out[-1500:])
        said = next(x for x in out.splitlines() if x.startswith("SAID "))
        assert "['building_tent']" in said and said.rstrip().endswith("[]]"), (name, said)       # a tent stood, and no fault
        shas[name] = (line, said)
    assert len(set(shas.values())) == 1, shas
    print(f"   {shas['off'][0].split()[1]} datagrams, sha256 {shas['off'][0].split()[2][:16]}..., the same for: {', '.join(shas)}")
    if "base" not in shas:
        print("   (no base tree here: compared with the module taken out of the hooks only)")
    print("off: the bytes sent are those of base: OK")


if __name__ == "__main__":
    wanted = [a for a in sys.argv[1:] if not a.startswith("-")]
    for test in [f for n, f in list(globals().items()) if n.startswith("test_") and (not wanted or any(w in n for w in wanted))]:
        test()
        print(f"{test.__name__}: OK", flush=True)
