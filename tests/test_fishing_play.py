"""Fishing with the pole in the hand (ALTA_FISHING=1), played through in the whole server with the switches of run_everything.bat.

From the pole and the bait to the catch, what one does with the fish, and everything that can come between; the player only clicks and
reads the banners (the chat is off there). Every message is built for real. Standalone: `python tests/test_fishing_play.py [part of a name]`."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_everything import switches  # noqa: E402 - sets the message size too
from tests.test_trade_play import Started  # noqa: E402
from ds.world import chat, events, fishing, hud_status, loot, producer, sound, terrain  # noqa: E402

FIRE, AIM = 0, 1
POLE, BAIT = "fishing_pole_t1", "fishing_bait_basic"
SHORE = (-282800.0, -89212.0)                            # 8 m west of the normal start; the sea is west of it (yaw 180)
FISH = fishing.data()["fish"]


class Play:
    """The whole server, the player at the shore with a pole in the hand and bait in the backpack."""

    def __init__(self, seed="3", pole=True, bait=5, **more):
        self.g = Started(**{**switches(), "ALTA_FISHING": "1", "ALTA_FISHING_SEED": seed, **more})
        self.pole, self.bait = pole, bait

    def __enter__(self):
        g = self.g.__enter__()
        self.s, self.world, self.hands = g.server, g.server.world, g.server.body_anim
        self.banners, self.heard, self.events = [], [], []
        self.kept = hud_status.hint, sound.play
        hud_status.hint = lambda text, *a, **k: (self.banners.append(text), self.kept[0](text, *a, **k))[1]
        sound.play = lambda world, name, place=None, *a, **k: (self.heard.append(name), self.kept[1](world, name, place, *a, **k))[1]
        g.play(seconds=2.0)
        g.say("/clearinventory", 1.0)
        self.f = self.s.fishing
        self.stand(*SHORE)
        self.look(180.0)
        if self.bait:
            self.give(f"{BAIT} {self.bait}")
        if self.pole:
            self.give(POLE)
            self.take_in_hand(POLE)
        return self

    def __exit__(self, *a):
        hud_status.hint, sound.play = self.kept
        self.g.__exit__(*a)

    def give(self, what):
        said = self.g.say("/give " + what, 1.0)
        assert said.startswith("Given"), said

    def take_in_hand(self, key):
        at = next(n for n, (_e, k, _c) in self.world.bag.slots.items() if k == key)
        self.s.item_moves.use(self.world.bag, at)        # what the right click in the backpack does
        self.g.play(seconds=2.0)

    def stand(self, x, y):
        self.world.player.position = (x, y, terrain.land().at(x, y))

    def look(self, yaw):
        self.f.yaw = lambda: yaw                         # the stand-in for the game always looks to yaw 0 in its inputs
        self.s.commands.look(0.0, yaw)
        self.s.trade.yaw = self.s.combat.yaw = yaw

    def click(self, button=FIRE):
        self.g.play(button, seconds=0.13)
        self.g.play(seconds=0.1)

    def until(self, true, most=40.0):
        for _ in range(int(most / 0.1)):
            if true():
                return True
            self.g.play(seconds=0.1)
        return bool(true())

    phase = property(lambda self: self.f.cast.phase if self.f.cast else None)

    def fish_out(self, most=100.0):
        """Follow the banners alone, half a second after each."""
        n = max(i for i, text in enumerate(self.banners) if text.startswith("A bite"))
        while self.f.cast is not None and most > 0:
            self.g.play(seconds=0.5)
            most -= 0.5
            new, n = self.banners[n:], len(self.banners)
            for text in new:
                want = None if "eft click reels" not in text and "tight" not in text and "tired" not in text else "tight" not in text
                if want is not None and self.f.cast is not None and self.f.reeling != want:
                    self.click()

    def catch(self, want=lambda bag: any(k in FISH for k in bag)):
        """Casts until there is a fish."""
        for _ in range(12):
            self.click()
            assert self.until(lambda: self.phase == "biting"), (self.phase, self.banners[-3:])
            self.g.play(seconds=0.6)
            self.click(AIM)
            self.fish_out()
            self.g.play(seconds=1.5)
            if want(self.g.bag()):
                return
            self.give(f"{BAIT} 1")
        raise AssertionError(("no fish in 12 casts", self.g.bag(), self.banners))

    def well(self):
        bad = [x for x in self.g.faults.lines]
        assert not bad, bad


def test_make_the_pole_cast_and_catch():
    with Play(pole=False, bait=0) as p:
        g = p.g
        told = []
        events.listen(lambda what, facts: told.append((what, facts)), "cast", "fish")
        p.click()
        assert p.phase is None, "no pole, no cast"
        for what in ("timber_base 25", "sinew 5", "fish_guts 2"):
            p.give(what)
        assert "not learned" in g.say("/craft fishing_pole_t1"), "a new character learns it from the trader's plan first"
        p.give("crafting_recipe_fishing_pole_t1")
        g.say("/recipes learn crude fishing pole", 1.0)
        said = g.say("/craft fishing_pole_t1", 8.0)
        assert g.bag().get(POLE) == 1, (said, g.bag())
        p.give("crafting_recipe_fishing_bait_basic")
        g.say("/recipes learn basic bait", 1.0)
        said = g.say("/craft fishing_bait_basic", 6.0)
        assert g.bag().get(BAIT) == 5, (said, g.bag())
        p.take_in_hand(POLE)
        assert p.f.pole() == POLE and "Go near the water, face it, left click to cast" in p.banners, p.banners
        assert p.hands.named_values()["RightHandItem"] == "FishingPole"
        p.click()
        assert p.phase == "flying", (p.phase, p.banners)
        assert p.hands.named_values().get("HandState") not in ("AttackWindup", "Attack"), "a pole does not strike"
        assert p.until(lambda: p.phase == "waiting", 4) and p.f.cast.water == "sea"
        p.click()
        assert p.phase == "waiting", "a click while one waits does nothing"
        assert p.until(lambda: p.phase == "biting") and p.until(lambda: any("A bite" in b for b in p.banners), 2)
        p.click()
        assert p.phase == "pulling", p.phase
        p.fish_out()
        p.catch()
        fish = next(k for k in g.bag() if k in FISH)
        assert p.f.caught and p.f.caught[-1][0] == fish
        for name in ("cast", "splash", "bite", "hook", "caught"):
            assert fishing.SOUNDS[name] in p.heard, (name, p.heard)
        assert g.bag().get(BAIT, 0) < 5 + 12
        p.g.play(seconds=1.0)
        assert told and any("cast" in str(t) for t in told) and any(fish in str(t) for t in told), told[:3]
        p.well()


def test_the_sounds_and_banners_are_ones_the_game_has():
    for name in fishing.SOUNDS.values():
        assert sound.number_of(name), name
        assert not name.endswith("_Lp")
    assert all(len(short) <= 60 for _, short in chat.HINTS)


def test_what_one_does_with_the_fish():
    with Play() as p:
        g = p.g
        p.give("fish_copper_rockfish 3")
        assert "ut" in g.say("/fish gut copper rockfish", 6.0)
        g.play(seconds=2.0)
        bag = g.bag()
        assert bag["fish_copper_rockfish"] == 2 and len(bag) > 3, bag
        for what in ("processing_station_campfire 1", "timber_base 10"):
            p.give(what)
        assert "up" in g.say("/place campfire", 1.0)
        said = g.say("/craft cooked fish", 25.0)
        assert g.bag().get("cooked_food_cooked_fish") == 1, (said, g.bag())
        left = g.bag()["fish_copper_rockfish"]
        p.give("fish_copper_rockfish 2")
        keeper = next((n for n in p.world.things if p.s.trade.shops.keeper(n)), None)
        x, y, z = p.world.things[keeper].place
        p.world.player.position = (x - 200, y, z)
        p.look(0.0)
        g.say("/shop", 1.0)
        said = g.say("/sell copper rockfish 1", 1.0)
        assert said.startswith("Sold 1") and g.bag()["fish_copper_rockfish"] == left + 1, said
        p.well()


def test_the_card_shows_the_bait_and_a_spear_is_as_before():
    with Play(bait=1) as p:
        slot = next(n for n, k in p.hands.slots.items() if k == POLE)
        root = lambda key, n: p.hands.item_instances(n, key, 1)[0]["state"]["var_values"]
        assert root(POLE, p.hands.entity[slot])[46] == 1.0
        p.give("spear")
        p.take_in_hand("spear")
        at = next(n for n, k in p.hands.slots.items() if k == "spear")
        assert root("spear", p.hands.entity[at]).get(46, 0.0) == 0.0
        p.hands.select(slot)
        p.g.play(seconds=2.0)
        p.click()
        assert p.until(lambda: p.phase == "waiting", 5) and p.hands.rounds[slot] == 1
        p.well()


def test_no_water_and_too_close():
    with Play() as p:
        p.look(0.0)                                      # inland
        p.click()
        assert p.until(lambda: p.f.cast is None, 5) and p.g.bag()[BAIT] == 5, "no bait is lost"
        p.g.play(seconds=2.0)
        assert p.banners.count("Go near the water, face it, left click to cast") == 2, p.banners
        p.well()


def test_what_comes_between():
    with Play() as p:
        def out():
            p.stand(*SHORE)
            p.look(180.0)
            p.g.play(seconds=0.5)
            p.click()
            assert p.until(lambda: p.phase == "waiting", 5), (p.phase, p.banners[-3:])
        out()                                            # another weapon in the hand
        p.give("spear")
        p.take_in_hand("spear")
        assert p.f.cast is None and p.f.pole() is None
        p.take_in_hand(POLE) if POLE in p.g.bag() else p.g.say("/weapon", .1)
        if p.f.pole() is None:
            slot = next(n for n, k in p.hands.slots.items() if k == POLE)
            p.hands.select(slot) if hasattr(p.hands, "select") else None
            p.g.play(seconds=2.0)
        assert p.f.pole() == POLE, p.hands.slots
        out()                                            # walks away
        p.stand(SHORE[0] + 9000, SHORE[1])
        p.g.play(seconds=1.0)
        assert p.f.cast is None
        out()                                            # a window: nothing is reeled, clicks are the window's
        p.g.say("/window map", 0.5)
        assert p.until(lambda: p.phase == "biting")
        p.click()
        assert p.phase == "biting"
        p.g.say("/window map", 0.2)
        assert p.until(lambda: p.phase == "waiting", 8), "the bite passes; the line stays out, as in the game"
        p.click(AIM)
        assert p.phase == "pulling", (p.phase, p.banners[-3:], p.s.panels.open, p.f.presses, p.f.pole())
        assert p.until(lambda: p.f.cast is None, 20), (p.f._far(p.f.cast.at), "the empty hook comes in by itself")
        out()                                            # hurt: goes on; dead: over
        p.world.apply_damage(5.0)
        p.g.play(seconds=0.5)
        assert p.phase in ("waiting", "biting")
        p.world.apply_damage(1e4)
        p.g.play(seconds=0.6)
        assert p.f.cast is None, "dead"
        p.click()
        assert p.f.cast is None
        p.g.play(seconds=20.0)
        p.well()


def test_a_full_backpack_loses_nothing():
    with Play() as p:
        most = p.world.bag.kind["slot_count"]
        for _ in range(most + 5):
            if p.g.say("/give spear", 0.6).startswith("Not given"):
                break
        lying = []
        real = p.f.spill
        p.f.spill = lambda key, n: (lying.append((key, n)), real(key, n))[1]
        p.f.give, give = (lambda key, n: (_ for _ in ()).throw(ValueError("full"))), p.f.give
        for _ in range(6):
            p.click()
            if not p.until(lambda: p.phase == "biting"):
                continue
            p.g.play(seconds=0.6)
            p.click()
            p.fish_out()
            if lying:
                break
        p.g.play(seconds=1.0)
        assert lying, p.banners[-4:]
        # the sack itself is asked for, not how many things there are: an animal that leaves in the same second hid it
        sacks = [n for n, b in p.s.loot.boxes.items() if lying[0][0] in (b.holds or {})]
        assert sacks and all(n in p.world.things for n in sacks), (lying, sacks, p.banners[-4:])
        p.f.give = give


def test_the_never_sent_forms_can_be_built():
    with Play(ALTA_FISHING_BOBBER="1", ALTA_FISHING_ARMS="1") as p:
        assert not {18700, 18701, 18702, 18703} & set(producer.ANNOUNCED)
        many = len(p.world.things)
        p.click()
        assert producer.ANNOUNCED.get(18701) == "Casting"
        assert p.until(lambda: p.phase == "waiting", 5)
        p.g.play(seconds=0.5)
        assert producer.ANNOUNCED.get(18702) == "LineOut" and 18700 in producer.ANNOUNCED and len(p.world.things) == many + 1
        assert p.until(lambda: p.phase == "biting")
        p.click()
        p.fish_out()
        p.g.play(seconds=1.0)
        assert not {18700, 18701, 18702, 18703} & set(producer.ANNOUNCED)
        assert len(p.world.things) == many
        p.well()


def test_an_empty_hook_keeps_the_line_out():
    """ALTA_FISHING_ARMS. READ DR_Component_AttackType_Fishing [19][20], [59][61]: pulled in with nothing on it the word stays "LineOut"."""
    from types import SimpleNamespace as Cast
    before = {n: producer.ANNOUNCED.pop(n) for n in (18701, 18702, 18703) if n in producer.ANNOUNCED}
    kept = os.environ.pop("ALTA_FISHING_ARMS", None)
    try:
        arms = fishing._Shown._arms
        assert arms(Cast(phase="pulling", hooked=None)) is None and 18702 not in producer.ANNOUNCED, "off"
        os.environ["ALTA_FISHING_ARMS"] = "1"
        for phase, hooked, word in (("flying", None, "Casting"), ("waiting", None, "LineOut"), ("biting", {}, "LineOut"),
                                    ("pulling", None, "LineOut"), ("pulling", {"key": "trout"}, "FishingLineIn"),
                                    ("landed", {"key": "trout"}, "FishingLineIn")):
            text, number = arms(Cast(phase=phase, hooked=hooked))
            assert text == word and {n for n in producer.ANNOUNCED if n in (18701, 18702, 18703)} == {number}, (phase, text)
        assert arms(None) is None and not {18701, 18702, 18703} & set(producer.ANNOUNCED)
    finally:
        os.environ.pop("ALTA_FISHING_ARMS", None)
        if kept is not None:
            os.environ["ALTA_FISHING_ARMS"] = kept
        producer.ANNOUNCED.update(before)


def test_the_pole_in_the_hand_is_there_after_a_restart():
    from tests.test_world_start import Clock, One
    from tests.test_world_save import given, bag
    more = dict(ALTA_SAVE_WORLD="1", ALTA_WORLD_START="1", ALTA_TRADE="1", ALTA_COMBAT="1", ALTA_FISHING="1")
    with Clock() as clock:
        v = One("pole", clock, **more).join()
        given(v, POLE, f"{BAIT} 5")
        at = next(n for n, row in v.world.bag.slots.items() if row[1] == POLE)
        v.s.item_moves.use(v.world.bag, at)
        v.play(None, 2.0)
        assert v.s.fishing.pole() == POLE
        v.leave()
        for again in (False, True):                      # a rejoin, then a new server
            if again:
                fishing._last = None
                from ds.world import weapons
                for key in fishing.data()["poles"]:
                    weapons.WEAPONS.pop(key, None)       # as in a new process
                v = One("pole", clock, **more)
            v.join()
            v.play(None, 1.0)
            assert v.s.fishing.pole() == POLE and POLE not in bag(v) and bag(v)[BAIT] == 5, (again, v.s.body_anim.slots, bag(v))
            v.leave()


if __name__ == "__main__":
    import traceback
    part, wrong = (sys.argv[1:] or [""])[0], 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test) and part in name:
            try:
                test(); print("ok", name, flush=True)
            except Exception:  # noqa: BLE001
                wrong += 1
                print("WRONG", name); traceback.print_exc(limit=3)
    print("all right" if not wrong else f"{wrong} wrong")
    sys.exit(bool(wrong))
