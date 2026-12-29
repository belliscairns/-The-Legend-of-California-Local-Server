"""ALTA_POST (ds/world/post.py) and ALTA_PERSONAL_REWARDS (ds/world/personal_rewards.py), in the real server with a saved
game: a letter takes its time, has its own words, is paid once, and comes back after a rejoin and after a restart."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import events, mail, post, red_message, sound, spawns  # noqa: E402
from ds.world.purse import CURRENCY  # noqa: E402
from tests.support import run  # noqa: E402

ON = dict(ALTA_POST="1", ALTA_PERSONAL_REWARDS="1", ALTA_JOURNAL="1")
BEAR = "CRI_Journal_Player_Animals_Birds_Mastery"


class World:
    """A player with a saved game: again(restart) leaves and comes back, to the same server or a new one."""

    def __init__(self, name, **more):
        self.name, self.more = name, more

    def __enter__(self):
        from tests.test_everything import switches
        from tests.test_world_save import new_process
        from tests.test_world_start import Clock, One
        self.One, self.fresh = One, new_process
        self.settings = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_BEACH": "0", "ALTA_STICKS": "0",
                         "ALTA_SPAWNS": "", "ALTA_LOOT": "drops", "ALTA_START_KIT": "game", "ALTA_TUTORIAL": "0", **self.more}
        self.held = Clock()
        self.clock = self.held.__enter__()
        self.red, self.say = [], red_message.say
        red_message.say = lambda text, seconds=3.0: self.red.append(text) or True
        new_process()
        self.v = One(self.name, self.clock, **self.settings).join()
        return self

    def __exit__(self, *_):
        red_message.say = self.say
        self.held.__exit__(None, None, None)

    def again(self, restart=False, **more):
        self.v.leave()
        self.clock.now += 300.0
        if restart:
            self.fresh()
            self.v = self.One(self.name, self.clock, **{**self.settings, **more})
        self.v.join()
        self.v.play(None, 1.0)
        return self.s

    s = property(lambda self: self.v.s)

    def cash(self):
        return self.s.panels.purse.amounts.get(CURRENCY["cash"], 0.0)

    def tent(self):
        """A tent stands for two seconds: its number in placing.up is that of a thing that is there."""
        thing = self.s.world.add_thing(spawns.Spawn("barrel", tuple(self.s.world.player.position)))
        self.s.trade.placing.up[thing.number] = post.TENT
        self.v.play(None, 2.0)
        self.s.trade.placing.up.pop(thing.number, None)
        self.s.world.remove_thing(thing.number)

    def finish(self, key):
        return self.s.challenges.force(key)


def test_off_changes_nothing():
    """Without the switches a letter is there at once, no part is kept in the save, nobody hangs on the mail."""
    with World("post_off") as w:
        s = w.s
        assert s.post is None and s.personal is None and s.mail.post is None
        s.mail.send("A", "B", {"money": {"cash": 1}})
        assert len(s.mail.letters) == 1 and set(s.mail.dump()) == {"next", "letters"}
        w.finish(BEAR)
        assert len(s.mail.letters) == 1, "a personal challenge paid nothing before, and does not now"
        w.v.leave()
        kept = w.v.file["progression"]["parts"]
        assert "post" not in kept and "personal_rewards" not in kept


def test_a_personal_challenge_is_paid_by_letter_once():
    with World("post_personal", **ON) as w:
        s = w.s
        before = w.cash()
        w.finish(BEAR)
        (letter, left), = s.mail.pending
        assert letter.sender == "Journal" and letter.subject == "Bird Mastery Complete" and "Bird Mastery" in letter.text and left > 590, (letter.view(), left)
        pay = letter.money["cash"]
        assert pay >= 10 and not s.mail.letters and "1 on the way, the next in 10 min" in s.mail.command("/mail")
        assert s.personal.unlocked and "Unlocked by" in s.challenges.listing("unlocks")
        assert s.mail.take() == [], "what is on its way cannot be taken"
        w.v.play(None, 30.0)
        w.again()                                        # the same server
        (letter, left), = w.s.mail.pending
        assert 540 < left < 575, left
        w.again(restart=True)                            # a new one
        (letter, now), = w.s.mail.pending
        assert left - 5 < now <= left and w.s.personal.unlocked, (left, now)
        w.s.mail.pending[0][1] = 2.0
        del w.red[:]
        w.v.play(None, 4.0)
        assert not w.s.mail.pending and len(w.s.mail.letters) == 1 and w.red == ["New mail: Bird Mastery Complete"], w.red
        w.s.mail.command("/mail take")
        assert w.cash() == before + pay
        w.again(restart=True)
        w.finish(BEAR)
        w.s.personal.catch_up()
        assert w.cash() == before + pay and not w.s.mail.pending, "paid twice"


def test_what_was_done_before_is_paid():
    with World("post_before") as w:
        w.finish(BEAR)
        s = w.again(restart=True, **ON)
        assert [row[0].subject for row in s.mail.pending] == ["Bird Mastery Complete"]
        s = w.again()
        assert len(s.mail.pending) == 1, "again at the next join"


def test_switch_off_brings_what_was_on_its_way():
    with World("post_then_off", **ON) as w:
        w.finish(BEAR)
        s = w.again(restart=True, ALTA_POST="0", ALTA_PERSONAL_REWARDS="0")
        assert len(s.mail.letters) == 1 and not s.mail.pending


def test_the_company_letter_has_the_games_words():
    with World("post_company", ALTA_POST="text") as w:
        s = w.s
        w.finish("CRI_Journal_Cooking_2")
        letter = s.mail.letters[-1]                      # no "wait": here at once
        assert (letter.sender, letter.subject) == ("Journal", "The Cook") and len(letter.text) > 40 and letter.items == [["crafting_recipe_food_biscuits", 1.0]]
        s.mail.send("Rosie May", "Well Done", {"money": {"coins": 100}}, text="Unlock Tier 3")      # as company_page.py sends it
        assert len(s.mail.letters[-1].text) > 100
        s.mail.send("Somebody", "Something else", {}, text="as it was")
        assert s.mail.letters[-1].text == "as it was"
    with World("post_company_time", ALTA_POST="wait") as w:
        w.finish("CRI_Journal_Cooking_2")
        (letter, left), = w.s.mail.pending
        assert left == 300.0 and letter.sender == "The Company"
        w.s.mail.send("The job board", "Pay", {"money": {"cash": 1}})
        assert w.s.mail.pending[-1][1] == 600.0


def test_the_first_tent_brings_a_letter():
    with World("post_tent", ALTA_POST="tent") as w:
        s = w.s
        w.v.play(None, 2.0)
        assert not s.mail.letters
        w.tent()
        letter, = s.mail.letters
        assert letter.sender == "The Watcher" and letter.items == [["animal_hide", 1.0], ["sinew", 2.0]] and letter.text
        w.tent()                                         # another one
        assert len(s.mail.letters) == 1
        s = w.again(restart=True)
        w.tent()
        assert len(s.mail.letters) == 1, "once in a life"


def test_the_sound():
    with World("post_sound", ALTA_POST_SOUND="1", ALTA_SOUNDS="1") as w:
        w.v.play(None, 5.0)
        heard, kept = [], sound.play
        sound.play = lambda world, name, place=None, after=0.0: heard.append(name) or kept(world, name, place, after)
        try:
            w.s.mail.send("A", "B", {})
            assert heard == [post.SOUND] and sound.number_of(post.SOUND)[0] in (post.SOUND_NUMBER, sound.MORE[post.SOUND])
            assert w.s.world._speaker.told >= 0
        finally:
            sound.play = kept


def test_recipes_of_letters_and_unlocks_are_learned():
    from ds.world import personal_rewards as P
    assert P.recipe_of("STUI_Unlock_Recipe_Axe_T4_Uncommon") == ("axe_t4", "uncommon")
    assert P.recipe_of("STUI_Unlock_Recipe_SkinningKnife_T4_Uncommon") == ("skinning_knife_t4", "uncommon")
    assert P.recipe_of("STUI_Unlock_Recipe_FishingPole_T4_Uncommon") == ("fishing_pole_t4", "uncommon")
    with World("post_recipes", ALTA_LEARN="1", **ON) as w:
        s = w.s
        assert not s.learning.known("axe_t4")
        s.personal.pay("x", "X", {"unlocks": ["STUI_Unlock_Recipe_Axe_T4_Uncommon"]})
        assert s.learning.known("axe_t4") and s.learning.book()["axe_t4"] == 1
        s.mail.arrive(mail.Letter(99, "A", "B", "", {}, [], ["pickaxe_t4"]))
        s.mail.take(99)
        assert s.learning.known("pickaxe_t4") and not s.mail.learned
    box = mail.Mail()                                    # nobody to teach: noted, saved, taught later
    box.send("A", "B", {"recipes": ["pistol"]})
    box.take()
    again = mail.Mail()
    again.load(box.dump())
    assert again.learned == ["pistol"]
    taught = []
    again.teach = taught.extend
    again.load(box.dump())
    assert not taught, "the book of recipes is loaded after the mail and would write over it"
    again.settle()                                       # progression.from_env, once the book is open
    assert taught == ["pistol"] and "learned" not in again.dump()


if __name__ == "__main__":
    run(globals())
