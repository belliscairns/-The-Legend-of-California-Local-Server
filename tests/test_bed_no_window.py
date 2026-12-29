"""The owner's note 70 of 28 December 2026: F at a bedroll opened a page of the shop's window, with a button Buy that did nothing. The
game has no window at a bed (READ DR_Bed states 11 and 16: a button, "Claim Bed" and then "Sleep"). So F claims and F sleeps, nothing
opens, and what the page told is a line. With the owner's start files, a stand-in for the game, F as a tap of 0.13 s.
`python tests/test_bed_no_window.py [name]`."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import bed_sleep, building, chat, producer, prompts, red_message, rest as R, shop_pages, sound  # noqa: E402
from tests import support  # noqa: E402
from tests.test_bed_sleep import Fade  # noqa: E402
from tests.test_rest import Home, away  # noqa: E402

QUIET = {"ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_BEACH": "0", "ALTA_STICKS": "0",
         "ALTA_SPAWNS": "stable_vendor+@3000,0,0,180"}


def owner(**more) -> dict:
    """What the owner played with on 28 December: every start file, the last one too (tests/support.py does not read it), without the
    animals that walk into a test. The new switch of the bed's button is off, as it was that day, unless the test asks for it."""
    found = support.start_file()
    with open(os.path.join(support.ROOT, "switches", "swarm17_switches.bat"), encoding="utf-8", errors="replace") as f:
        found.update(re.findall(r'(?m)^\s*set "(ALTA_\w+)=(.*)"\s*$', f.read()))
    assert found.get("ALTA_SMALL_LINES") == "1" and found.get("ALTA_CHAT_MESSAGES") == "0", "the last file is in it, and the chat is off"
    assert found.get("ALTA_REST") == "1" and found.get("ALTA_WINDOW_PAGES") == "1" and found.get("ALTA_HOME") == "1", "the play of note 70"
    return {**found, **QUIET, "ALTA_BED_PROMPT": "0", **more}


def shut(g) -> bool:
    return (g.window is None or not g.window.open) and g.server.panels.open != "shop"


def said(g) -> str:
    return "\n".join(g.told)


def hear(g) -> None:
    """Every line the chat is given, kept: the chat itself forgets a line when it is sent."""
    g.told, real = [], g.server.trade.say
    g.server.trade.say = lambda text: (g.told.append(text), real(text))[1]


def on_screen() -> list:
    """The lines under the compass, as the game is told them now. The chat is off for the owner: this is what he reads."""
    texts = []
    for line in red_message._now.lines:
        assert line.number and producer.ANNOUNCED[line.number] == line.text and len(line.text) <= 60, line.text
        texts.append(line.text)
    return texts


def bed_on_a_ranch(g, key="furniture_bedroll"):
    hear(g)
    away(g)
    bed = g.put(key, 200, 0)
    g.ranch()
    g.server.join_fade = Fade()
    g.go(bed), g.play(seconds=0.6)
    world = g.server.world                               # the stand-in game looks level: here it looks at the bed, as the owner did
    prompts.aim(g.server).target = lambda pitch, yaw: bed if bed in world.things else None
    return bed


def test_f_claims_and_f_sleeps_and_nothing_opens():
    with Home(**owner()) as g:
        s, me = g.server, R.now()
        assert shop_pages.enabled(), "the pages are on: it was a page that opened"
        bed = bed_on_a_ranch(g)
        assert not me.mine(bed) and prompts.shown(s.world, bed).kind == "bed", "without the new switch: the button as it was"
        g.tap()
        assert shut(g), "F at a bed that is nobody's opens no window"
        assert me.mine(bed) and len(building.beds_of(s.world)) == 1, "it claims it"
        assert "This bed is yours now" in said(g) and "Your comfort: 0 of 200, it gives health +0, luck 0%." in said(g), said(g)
        g.health.current = 40.0
        g.play(seconds=0.6), g.tap()
        assert shut(g) and me.left == 0 and "You lie down" in said(g), "a tap at one's own bed: the two seconds begin, no window"
        g.play(seconds=2.2)
        assert shut(g) and 890 < me.left <= 900 and g.health.current == g.health.maximum == 105, (me.left, g.health.current)
        assert "You are well rested for 15 min. Your comfort: 5 of 200, it gives health +5, luck 2%." in said(g), said(g)
        assert not s.world_errors and not s.errors, (s.world_errors, s.errors)
        assert not [x for x in g.faults.lines if "[REST]" in x or "[SHOP WINDOW]" in x or "Traceback" in x], g.faults.lines
    print("F at a bed: claimed, slept, the numbers in a line, and no window: OK")


def test_the_page_is_gone_for_every_bed():
    with Home(**owner()) as g:
        s, me = g.server, R.now()
        away(g)
        for n, key in enumerate(R.BEDS):                 # on open land every bed is one's own
            bed = g.put(key, 200, 0)
            g.go(bed), g.play(seconds=0.6)
            assert shop_pages.at_thing(s.trade, bed) is False and shut(g), key
            assert me.is_bed(bed) and "F sleeps in it" in s.trade.placing.greeting(bed)
            s.trade.placing.take(bed)
            g.play(seconds=0.6)
        assert not hasattr(R, "page") and not hasattr(R, "_page_class")
    print("no bed has a page: OK")


def test_the_games_words_on_the_button():
    """ALTA_BED_PROMPT: "Claim Bed", then "Sleep" with the game's 2 seconds, over the bed's own name; a tap is held on by itself."""
    assert prompts.KINDS[R.CLAIM].word == (prompts.GAME, "DR_Bed.InteractPrompt.ClaimBed") and prompts.KINDS[R.CLAIM].needs == 0.0
    assert prompts.KINDS[R.SLEEPS].word == (prompts.GAME, "DR_Bed.InteractPrompt.Sleep") and prompts.KINDS[R.SLEEPS].needs == 2.0
    with Home(**owner(ALTA_BED_PROMPT="1")) as g:
        s, me = g.server, R.now()
        heard, real = [], sound.play
        sound.play = lambda world, name, *a, **k: heard.append(name) or True
        try:
            bed = bed_on_a_ranch(g)
            button = prompts.shown(s.world, bed)
            assert (button.kind, button.name) == (R.CLAIM, ("Content", "Furniture_Bedroll.Name")), (button.kind, button.name)
            for kind, seconds, word in ((R.CLAIM, 0.0, 3447), (R.SLEEPS, 2.0, 5416)):       # the texts' numbers in the game's dictionary
                thing, named = (x["state"]["var_values"] for x in prompts.sign_scripts(kind, button.name)[:2])
                words = [(v.file_number, v.key_number) for v in thing.values() if hasattr(v, "key_number")]
                assert words == [(3, word)] and [v for v in thing.values() if isinstance(v, float)] == [seconds], (kind, thing)
                name = named[0].values[0]
                assert (producer.ANNOUNCED[name.file_number], name.key_number) == ("Content", 5347), "Furniture_Bedroll.Name in Content"
            g.play(25, seconds=0.13)
            assert prompts.aim(s).hold[0] == bed, "F went down for the bed's button"
            assert me.mine(bed) and prompts.shown(s.world, bed).kind == R.CLAIM, "while F is down the button stays: no sleep from this press"
            g.play(seconds=1.2)
            assert prompts.shown(s.world, bed).kind == R.SLEEPS and me.going is None and me.left == 0 and shut(g)
            g.health.current = 40.0
            g.play(25, seconds=0.13)                     # a tap: the key stays latched (READ 292), as at a dead animal
            g.play(seconds=1.0)
            assert me.going and me.left == 0 and s.join_fade.sent == [(0.0, 1.0, 0.5, True)], (me.going, s.join_fade.sent)
            g.play(seconds=1.4)
            assert 890 < me.left <= 900 and g.health.current == g.health.maximum and bed_sleep.YAWN in heard, (me.left, heard)
            assert s.join_fade.sent[-1][:2] == (1.0, 0.0) and shut(g), s.join_fade.sent
            g.play(seconds=3.0)
            assert 880 < me.left <= 900 and me.going is None, "once"
            # a bed on open land is one's own from the start
            s.trade.placing.building.claims = lambda: []
            other = g.put("furniture_camp_cot", 900, 0)
            g.play(seconds=1.2)
            button = prompts.shown(s.world, other)
            assert (button.kind, button.name) == (R.SLEEPS, ("Content", "Furniture_CampCot.Name")), (button.kind, button.name)
            assert not s.world_errors and not s.errors, (s.world_errors, s.errors)
        finally:
            sound.play = real
    print("the button: Claim Bed, then Sleep for 2 s, with the bed's name: OK")


def test_what_the_owner_reads():
    """The review of 28 December: his start files keep the server's messages out of the chat, so the bed's numbers reached nobody."""
    with Home(**owner()) as g:
        s, me, lines = g.server, R.now(), []
        real = chat.Lines.append

        def append(self, text):
            before = len(self)
            real(self, text)
            lines.extend(self[before:])
        chat.Lines.append = append
        try:
            bed = bed_on_a_ranch(g)
            g.tap()
            assert "This bed is yours now. F sleeps in it: 15 min well rested" in on_screen(), on_screen()
            g.play(seconds=9.0)
            g.health.current = 40.0
            g.tap()
            assert me.going and R.LIE_DOWN in on_screen(), ("a tap: it is seen that it began", on_screen())
            g.play(seconds=2.2)
            slept = "Well rested for 15 min: comfort 5, health +5, luck 2%"
            assert me.left > 890 and slept in on_screen(), on_screen()
            for press in (0.5, 1.0, 2.4):                # F let go after a tap's time, and held to the end: he sleeps, and is told once
                g.play(seconds=9.5)
                me.left, me.kind = 0.0, ""
                g.play(seconds=0.6)
                shown = red_message._now.shown
                g.play(25, seconds=press), g.play(seconds=2.6 - press)
                assert me.left > 890 and slept in on_screen() and red_message._now.shown == shown + 1, (press, me.left, on_screen())
                assert s.join_fade.sent[-2][:2] == (0.0, 1.0) and s.join_fade.sent[-1][:2] == (1.0, 0.0), "dark, and light again"
            g.play(seconds=9.5)
            s.join_fade.open = False                     # no picture that could go dark: the words say that it began
            g.play(25, seconds=1.0)
            assert me.going and R.LIE_DOWN in on_screen(), on_screen()
            x, y, z = s.world.player.position
            s.world.player.position = (x - 100, y, z)
            g.play(seconds=0.3)
            assert not me.going and "You did not sleep: you left the bed" in on_screen(), on_screen()
            assert not lines, ("nothing of it was in the chat", lines)
            assert not s.world_errors and not s.errors, (s.world_errors, s.errors)
        finally:
            chat.Lines.append = real
    # the longest there can be still fits in a line, which cuts at 60 letters
    assert len("Well rested for 120 min: comfort 200, health +20, luck 60%") <= 60
    assert len("This bed is yours now. F sleeps in it: 120 min well rested") <= 60
    print("what the owner reads at a bed stands under the compass, the chat stays empty: OK")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test()
