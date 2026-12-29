"""What the shooter hears of his hits, above all of one in the head (ds/world/headshot.py, ALTA_HEADSHOT_SOUND).

Offline: the whole server with a stand-in for the game, and small fights for the rules. Every message is built for real, so
a value the server cannot write shows here. NOTHING here says that anybody hears it: that needs the game with its sound on.
Standalone: `python tests/test_headshot.py [part of a name]`."""
import hashlib
import json
import math
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALL = "crit,hit,kill,quiet,assist"                       # every word of the switch: one word is one sound
MINE = range(21800, 21900)                               # the announced numbers of headshot.py
OWN = ("ALTA_HEADSHOT_SOUND",)                           # this feature's own switches: headshot.py reads no other
# What run_everything.bat sets of them since 25 December (its note 11: hidden runs 060055 and 061026, sent, NOT heard).
SEEN = {"ALTA_HEADSHOT_SOUND": "all"}


class Even(random.Random):
    """No spread: every shot goes exactly where the player looks (as tests/test_combat.py). Made with a seed here: which
    way a hit man jerks and falls is drawn from it too, and the byte check needs that alike in every run."""
    def uniform(self, a, b):
        return (a + b) / 2


class Lines:
    """What ds.combat writes into the log while this is open, from a warning up."""

    def __enter__(self):
        import logging
        self.lines, self.log = [], logging.getLogger("ds.combat")
        self.handler = logging.Handler(logging.WARNING)
        self.handler.emit = lambda record: self.lines.append(record.getMessage())
        self.log.addHandler(self.handler)
        return self.lines

    def __exit__(self, *_):
        self.log.removeHandler(self.handler)


class Told:
    """What goes to the game of the server's own sounds while this is open: `wire` is every time the script data of a
    DR_OutroSound (1174) is written with "it happened": (its action, the sound's number, what was announced then);
    `asked` is every sound.play: (name, on the player?)."""

    def __enter__(self):
        from ds.world import producer, sound, spawns
        self.wire, self.asked, self.real = [], [], (spawns.encode_ds_data, sound.play)

        def spy(instances, *args, **more):
            for i in instances:
                if i["script"] == 1174 and i.get("actions"):
                    self.wire.append((i["actions"], i["state"]["var_values"][sound.SOUND].netid, dict(producer.ANNOUNCED)))
            return self.real[0](instances, *args, **more)

        def play(world, name, place=None, after=0.0):
            self.asked.append((name, place is None))
            return self.real[1](world, name, place, after)
        spawns.encode_ds_data, sound.play = spy, play
        return self

    def __exit__(self, *_):
        from ds.world import producer, sound, spawns
        spawns.encode_ds_data, sound.play = self.real
        for n in MINE:
            producer.ANNOUNCED.pop(n, None)
        for name in [name for name in sound.MORE if "HitIndicator" in name]:
            del sound.MORE[name]

    def mine(self):
        """The hit sounds that were asked for, in order."""
        return [name.rsplit("_Damage_", 1)[1] for name, on_player in self.asked if "HitIndicator" in name and on_player]

    def sent(self):
        """The numbers of the hit sounds that went out on the player's body."""
        from ds.world import headshot
        ours = {**headshot.NUMBERS, headshot.QUIET: 5911, headshot.ASSIST: 7070}
        return [number for actions, number, _ in self.wire if actions == (2, (0,)) and number in ours.values()]


def start_file(**more):
    """run_everything.bat as it is, without a saved game, and what a test adds. Since 25 December it sets this feature's
    own switch (SEEN): a test that needs the feature OFF, or one word of it alone, takes without() or names its value."""
    from tests.test_everything import switches
    return {**switches(), "ALTA_SAVE": "0", **more}


def without(**more):
    """The start file with this feature's own switches (OWN) taken out, every other line of it as it stands, and what a
    test adds: the "off" that the checks of "nothing of this" and of "the same bytes" stand on."""
    file = start_file()
    for name in OWN:
        file.pop(name, None)
    return {**file, **more}


def aim(server, number, above):
    """The player looks at this height above the feet of `number` (the stand-in game always looks level and east)."""
    fight, (fx, fy, fz) = server.combat, server.world.things[number].place
    for _ in range(3):                                   # the eye moves a little with the look
        ex, ey, ez = fight.eye()
        fight.feed_input(math.degrees(math.atan2(fz + above - ez, math.hypot(fx - ex, fy - ey))),
                         math.degrees(math.atan2(fy - ey, fx - ex)))


def bandit(g, kind="bandit_pistol_t2"):
    """One bandit 6 m in front of the player, who holds a revolver that does not scatter. -> his number."""
    s = g.server
    if not getattr(s.combat, "_still", False):
        s.combat._still = True
        g.say("/freezeai on")
        assert g.say("/equip pistol_single_action", 2.0).startswith("pistol_single_action is in your hands")
        g.say("/ammo 60", 1.0)
        s.combat.rng = Even(11)
    before = set(s.world.things)
    said = g.say(f"/spawn {kind}", 1.0)
    (number,) = set(s.world.things) - before
    assert f"1 {kind} in front of you" in said and s.combat.full_health(s.world.things[number]) > 0, said
    return number


def shoot(g, number=None, above=None):
    """One shot: with a number and a height through the chat's /fire at that spot, else with the left mouse button, a tap."""
    s = g.server
    if number is None:
        from ds.world.body_anim import FIRE
        g.play(FIRE, seconds=0.13)
        g.play(seconds=1.2)
        return
    aim(s, number, above)
    said = s._command("/fire")                            # in the same breath: the next input looks level again
    assert said.startswith("Pulled the trigger"), said
    g.play(seconds=1.2)


# --- the rule, as the game's scripts have it --------------------------------------------------------------------------
def test_the_rule_in_words():
    from ds.world import headshot as H
    for said, want in (("", ()), ("0", ()), ("off", ()), ("1", ("crit",)), ("on", ("crit",)), ("crit", ("crit",)),
                       ("all", H.KNOWN), ("crit,hit,kill,quiet,assist", H.KNOWN), ("crit,hit,kill", ("crit", "hit", "kill")),
                       ("quiet", ("quiet",)), ("assist, quiet", ("quiet", "assist")), ("Kill + hit", ("hit", "kill")),
                       ("loud", ()), ("crit,hit,kil", ("crit", "hit"))):
        os.environ["ALTA_HEADSHOT_SOUND"] = said
        try:
            assert H.words() == frozenset(want) and H.on() == bool(want), (said, H.words())
            assert H.unknown() == {"loud": ("loud",), "crit,hit,kil": ("kil",)}.get(said, ()), (said, H.unknown())
        finally:
            del os.environ["ALTA_HEADSHOT_SOUND"]
    assert not H.on() and H.unknown() == (), "not set: off"
    assert H.KNOWN == ("crit", "hit", "kill", "quiet", "assist") and set(H.SOUND_OF) == set(H.KNOWN)
    assert len(set(H.SOUND_OF.values())) == 5 and all(H.WORD_OF[H.SOUND_OF[word]] == word for word in H.KNOWN)
    c, d, k, q, a = H.CRIT, H.DEFAULT, H.KILL, H.QUIET, H.ASSIST
    assert H.sounds_of(True, False) == [c] and H.sounds_of(False, False) == [d]
    assert H.sounds_of(True, True, "pistol_single_action") == [c, k], "the killing hit has its own sound AND the kill's"
    assert H.sounds_of(False, True, "") == [d, q] and H.sounds_of(False, True, "axe_t3") == [d, q]
    assert H.sounds_of(True, True, "wooden_bow") == [c, q] and H.sounds_of(True, True, "tomahawk_t1") == [c, k]
    assert H.sounds_of(False, True, "", by_horse=True) == [d, a]
    assert H.sounds_of(False, False, "molotov_t3", over_time=True) == [] and H.sounds_of(False, True, "molotov_t3", over_time=True) == [a]
    assert H.sounds_of(True, True, "rifle_bolt_action", want=frozenset(("crit",))) == [c]
    assert H.sounds_of(True, True, "rifle_bolt_action", want=frozenset(("hit",))) == [], "a word is one sound, never another's"
    assert H.sounds_of(False, True, "rifle_bolt_action", want=frozenset(("kill",))) == [k]
    # each kill sound has a word of its own: without its word that kill is silent, and never has another's sound
    only = lambda *words: frozenset(words)  # noqa: E731
    assert H.sounds_of(False, True, "axe_t3", want=only("crit", "hit", "kill")) == [d], "no quiet: the axe's kill is silent"
    assert H.sounds_of(True, True, "wooden_bow", want=only("kill", "assist")) == [] and H.sounds_of(False, True, "", want=only("kill")) == []
    assert H.sounds_of(False, True, "axe_t3", want=only("quiet")) == [q] and H.sounds_of(False, True, "", want=only("quiet")) == [q]
    assert H.sounds_of(True, True, "rifle_bolt_action", want=only("quiet", "assist")) == [], "a gun's kill is not the quiet one"
    assert H.sounds_of(False, True, "", by_horse=True, want=only("crit", "hit", "kill", "quiet")) == [d], "no assist: silent"
    assert H.sounds_of(False, True, "", by_horse=True, want=only("assist")) == [a]
    assert H.sounds_of(False, True, "molotov_t3", over_time=True, want=only("kill", "quiet")) == []
    assert H.sounds_of(False, True, "molotov_t3", over_time=True, want=only("assist")) == [a]
    # What the hook leans on (for a merge with others who change the hit): `head` is the first thing said after the damage,
    # and `jerks` (False = no jerk: the flames of a fire bomb, the own horse) is there, True unless said, the fourth.
    import inspect
    from ds.world.combat import Combat
    shape = inspect.signature(Combat.strike).parameters
    assert list(shape)[:4] == ["self", "number", "damage", "head"] and shape["head"].default is False, list(shape)
    assert list(shape).index("jerks") == 6 and shape["jerks"].default is True, list(shape)
    quiet = {key for key in ("axe", "axe_t2", "axe_t4", "axe_legendary_one_shot", "pickaxe", "pickaxe_t3", "pickaxe_legendary_thrown",
                             "spear", "spear_white_stag_unique", "wooden_bow", "recurve_bow", "")}
    loud = {"pistol_single_action", "pistol_double_action", "rifle_lever_action", "rifle_bolt_action", "shotgun_pump",
            "shotgun_double_barrel", "powder_rifle", "tomahawk_t1", "tomahawk_legendary_throwing_knives", "dynamite", "molotov_t4"}
    assert all(H.kill_sound(key) == q for key in quiet) and all(H.kill_sound(key) == k for key in loud)
    print("the words of the switch and which sound belongs to which hit: OK")


def test_the_sounds_are_the_games_own():
    """Every name is in the game's list of sounds; three are not in its dictionary and get this file's own numbers."""
    from ds.world import headshot as H, producer, sound, weapons
    weapons.recorded(12)                                 # loads the game's dictionary
    names = sound.table()["names"]
    try:
        for name in (H.CRIT, H.DEFAULT, H.KILL, H.QUIET, H.ASSIST):
            path = names[name]
            assert path == "/Game/Alta/Audio/UI/HitIndicator/" + name, path
            in_dictionary = weapons.asset_number(path)
            assert (in_dictionary is None) == (name in H.NUMBERS), (name, in_dictionary)
            if name in H.NUMBERS:
                sound.MORE.setdefault(name, H.NUMBERS[name])
                number, thing = sound.number_of(name)
                assert number == H.NUMBERS[name] and number in MINE and thing == producer.ds_asset_id(path + "." + name)
                assert 12281 < number < 1 << 16, "above the dictionary, and in the 16 bit form of an announced number"
            else:
                assert sound.number_of(name) == (in_dictionary, None)
        assert sound.number_of(H.QUIET)[0] == 5911 and sound.number_of(H.ASSIST)[0] == 7070
        assert len(set(H.NUMBERS.values())) == 3 and not set(H.NUMBERS.values()) & set(range(13250, 13300))
    finally:
        for name in H.NUMBERS:
            sound.MORE.pop(name, None)
    print("Crit, Default and Kill are announced as 21800 to 21802; Quiet and Assist are the dictionary's 5911 and 7070: OK")


# --- small fights: who is told what ------------------------------------------------------------------------------------
def _fight(*spawns, **env):
    """A small world with a fight that tells its shooter (tests/test_combat.py's), and what it asked for."""
    from tests import test_combat as T
    from ds.world import headshot as H
    world, fight, anim, now = T.game(*spawns)
    assert H.join(fight) and H.join(fight), "joined, and a second time changes nothing"
    assert fight.strike.listed() == [(H.ORDER, H.NAME, "around")] and fight.strike.base == type(fight).strike.__get__(fight)
    return T, world, fight, anim


def test_blows_fire_the_horse_and_thrown_things():
    from tests import test_combat as T
    from ds.world import headshot as H
    c, d, k, q, a = (n.rsplit("_Damage_", 1)[1] for n in (H.CRIT, H.DEFAULT, H.KILL, H.QUIET, H.ASSIST))
    with T.at_ease(ALTA_BLOWS="1", ALTA_SOUNDS="1", ALTA_HEADSHOT_SOUND=ALL), Told() as told:
        _, world, fight, anim = _fight("bandit_pistol+@150,0,0,180", "bandit_pistol_t2+@1700,300,0,180",
                                       "bandit_pistol_t2+@1700,-300,0,180", "bandit_pistol_t2+@1700,600,0,180")
        near, two, three, four = world.things.values()
        T.look_at(fight, near, 120)
        fight.blow("fists")                              # the real swing, to the hit
        T.step(world, 0.8)
        assert told.mine() == [d] and anim.hits == 1 and anim.head_hits == 0, "a blow is a hit, never one in the head"
        assert fight.last_weapon == "" and fight.strike(near.number, 1e3, direction=(1.0, 0.0, 0.0)), "the bare hands end him"
        assert told.mine() == [d, d, q], "killed with the bare hands: the quiet kill"
        assert not fight.strike(near.number, 50.0, True) and told.mine() == [d, d, q], "a dead man: no hit, no sound"
        assert not fight.strike(two.number, 0.0, True) and told.mine() == [d, d, q], "no health taken: no sound"
        # the flames of a fire bomb: damage over time (throwing._scorch's call, word for word)
        fight.last_weapon = "molotov_t3"
        assert fight.strike(two.number, 5.0, False, (0.0, 0.0, 1.0), jerks=False) and told.mine() == [d, d, q], "burning: silent"
        assert fight.strike(two.number, 1e3, False, (0.0, 0.0, 1.0), jerks=False) and told.mine()[3:] == [a], "burned to death"
        assert fight.strike(three.number, 5.0, False, (1.0, 0.0, 0.0)) and told.mine()[4:] == [d], "the bottle itself is a hit"
        # the own horse runs somebody down (trampling.trample's call)
        fight.last_weapon, fight.kill_facts = "", {"damage_type": "Trample", "mounted": True}
        assert fight.strike(three.number, 1e3, direction=(1.0, 0.0, 0.0), jerks=False) and told.mine()[5:] == [d, a]
        fight.kill_facts = None
        # a thrown tomahawk in the head (throwing._land's call), and one with the bow
        fight.last_weapon = "tomahawk_t1"
        assert fight.strike(four.number, 20.0, True, (1.0, 0.0, 0.0)) and told.mine()[7:] == [c]
        fight.last_weapon = "wooden_bow"
        assert fight.strike(four.number, 1e3, True, (1.0, 0.0, 0.0)) and told.mine()[8:] == [c, q], "the bow kills quietly"
        assert anim.head_hits == 2 and fight.headshot.heard[-2:] == [H.CRIT, H.QUIET]
    print("blow, bare hands, fire, horse, tomahawk and bow: each hit and each kill has the game's own sound: OK")


def test_an_animal_has_a_head_too():
    from tests import test_combat as T
    from ds.world import headshot as H
    with T.at_ease(ALTA_ANIMALS="pose", ALTA_COMBAT_ANIMALS="1", ALTA_SOUNDS="1", ALTA_HEADSHOT_SOUND=ALL), Told() as told:
        _, world, fight, anim = _fight(T.DOE)
        doe = T.only(world)
        full = fight.full_health(doe)
        world.producer.produce_frame_bits(5)             # the game was told where she is
        T.look_at(fight, doe, 80)                        # the trunk
        fight.fire("pistol_single_action")
        T.step(world, 0.5)
        assert doe.health == full - 50.0 and told.mine() == ["Default"] and (anim.hits, anim.head_hits) == (1, 0)
        T.look_at(fight, doe, 155 * 0.9)                 # her head
        fight.fire("pistol_single_action")
        T.step(world, 0.5)
        assert doe.health == max(0.0, full - 150.0), "the head counts twice"
        assert told.mine()[1:] == ["Crit"] + (["Kill"] if doe.health == 0 else []) and anim.head_hits == 1, told.mine()
        assert H.CRIT in fight.headshot.heard
    print("a doe: a bullet in the trunk is a hit, one in the head a headshot with its sound: OK")


def test_nothing_is_joined_without_the_switch():
    from tests import test_combat as T
    from ds.world import headshot as H
    for said in (None, "0", "off", "loud"):
        env = {"ALTA_SOUNDS": "1", **({} if said is None else {"ALTA_HEADSHOT_SOUND": said})}
        with T.at_ease(**env), Told() as told, Lines() as lines:
            world, fight, anim, _ = T.game()
            assert not H.join(fight) and fight.strike.names() == [] and not hasattr(fight, "headshot"), said
            assert lines == (["[HEADSHOT] ALTA_HEADSHOT_SOUND: loud is no word of it and is left out; its words are "
                              "crit, hit, kill, quiet, assist"] if said == "loud" else []), (said, lines)
            man = T.only(world)
            assert fight.strike(man.number, 1e3, True) and anim.head_hits == 1 and not told.mine(), "the hit mark as before"
    print("off, not set or a word it does not know: no hook, no sound, the hit as it was: OK")


def test_the_switch_taken_back_while_it_runs():
    from tests import test_combat as T
    with T.at_ease(ALTA_SOUNDS="1", ALTA_HEADSHOT_SOUND=ALL), Told() as told:
        _, world, fight, anim = _fight()
        man = T.only(world)
        os.environ["ALTA_HEADSHOT_SOUND"] = "0"
        assert fight.strike(man.number, 5.0, True) and not told.mine() and anim.head_hits == 1
        os.environ["ALTA_HEADSHOT_SOUND"] = "kill"
        fight.last_weapon = "pistol_single_action"
        assert fight.strike(man.number, 5.0, True) and not told.mine()
        assert fight.strike(man.number, 1e3, True) and told.mine() == ["Kill"]
    print("the switch is read at every hit: OK")


def test_a_fault_in_the_sound_does_not_undo_the_hit():
    from tests import test_combat as T
    from ds.world import sound
    with T.at_ease(ALTA_SOUNDS="1", ALTA_HEADSHOT_SOUND=ALL):
        _, world, fight, anim = _fight()
        man, real = T.only(world), sound.play
        sound.play = lambda *a, **k: 1 / 0
        try:
            assert fight.strike(man.number, 1e3, True) is True and man.health == 0.0 and anim.head_hits == 1
        finally:
            sound.play = real
    print("a sound that cannot be told costs neither the hit nor the kill: OK")


# --- the whole server: a key to the sound on the wire ---------------------------------------------------------------------
def test_a_headshot_is_heard_by_the_shooter():
    """The start file plus the switch. A shot in the body, then the left mouse button with the head in the crosshair."""
    from ds.world import headshot as H, producer
    from tests.test_trade_play import Started
    with Told() as told, Started(**start_file(ALTA_HEADSHOT_SOUND=ALL)) as g:
        s = g.server
        g.play(seconds=3.0)
        assert s.combat.strike.names()[-1] == H.NAME and not g.faults.lines, g.faults.lines
        man = bandit(g)
        full, anim = s.combat.full_health(s.world.things[man]), s.body_anim
        assert not told.mine() and not [n for n in producer.ANNOUNCED if n in MINE], "nothing before the first hit"

        def announced():
            w = producer.BitWriter()
            producer.write_announced(w, producer.ANNOUNCED)
            return w.num_bits
        rest = announced()
        shoot(g, man, 80.0)                              # the trunk
        left = s.world.things[man].health                # 50, less what a man of his tier shrugs off (ALTA_TIERS)
        assert full - 50.0 <= left < full and man not in s.combat.dead and (anim.hits, anim.head_hits) == (1, 0), left
        assert told.mine() == ["Default"] and told.sent() == [H.NUMBERS[H.DEFAULT]], (told.mine(), told.wire)
        assert told.wire[-1][2][21801] == producer.ds_asset_id("/Game/Alta/Audio/UI/HitIndicator/" + H.DEFAULT + "." + H.DEFAULT)
        shoot(g)                                         # the button: he looks level, and the head is where the eye is
        assert man in s.combat.dead and (anim.hits, anim.head_hits) == (1, 1), s.world.things[man].health
        assert told.mine() == ["Default", "Crit", "Kill"], told.mine()
        assert told.sent() == [21801, 21800, 21802], "each went out once, on the player's body"
        last = [row for row in told.wire if row[1] in (21800, 21802)]
        assert all(row[0] == (2, (0,)) and row[2][row[1]] for row in last), "the body's action, and the number is announced with it"
        g.play(seconds=2.0)
        mine = [n for n in producer.ANNOUNCED if n in MINE]
        assert 1 <= len(mine) <= 3 and announced() - rest <= 84 * 3, (mine, announced() - rest)
        assert not [n for n in s.world.producer.entities if 10420 <= n < 10440], "no thing of its own in the world"
        said = g.say("/headshot")
        assert said.startswith("2 of your hits took health since you joined, 1 of them in the head") and "crit, hit, kill" in said
        assert g.say("/headshot crit", 1.0) == f"Played {H.CRIT} to you, once." and told.sent()[-1] == 21800
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    print("body: the plain hit sound; head by the mouse button: the headshot sound and the kill's, each once on the wire: OK")


def test_each_word_alone_and_what_is_refused():
    from ds.world import headshot as H
    from tests.test_trade_play import Started
    with Told() as told, Started(**start_file(ALTA_HEADSHOT_SOUND="crit")) as g:
        s = g.server
        g.play(seconds=2.0)
        man = bandit(g)
        shoot(g, man, 80.0)
        assert s.body_anim.hits == 1 and not told.mine(), "only the headshot was asked for: a hit in the body is silent"
        shoot(g)
        assert man in s.combat.dead and told.mine() == ["Crit"], "and the kill has no sound of its own"
        assert g.say("/headshot kill").startswith("Not done: that sound is off: start the server with ALTA_HEADSHOT_SOUND=crit,kill")
        assert g.say("/headshot loud") == "Not done: say which sound: crit, hit, kill, quiet or assist"
        assert g.say("/headshot quiet").startswith("Not done: that sound is off: start the server with ALTA_HEADSHOT_SOUND=crit,quiet")
        assert "its sounds: crit." in g.say("/headshot") and told.mine() == ["Crit"]
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    with Told() as told, Started(**start_file(ALTA_HEADSHOT_SOUND=ALL, ALTA_SOUNDS="0")) as g:
        s = g.server
        g.play(seconds=2.0)
        man = bandit(g)
        shoot(g)
        assert s.world.things[man].health < s.combat.full_health(s.world.things[man]) and s.body_anim.head_hits == 1
        assert not told.sent() and not told.mine(), "the hit and its mark as ever, and no hit sound goes out"
        assert s.combat.headshot.heard == [] and s.combat.headshot.told == 0
        assert [x for x in g.faults.lines if "HEADSHOT" in x] == ["[HEADSHOT] nothing is heard: ALTA_HEADSHOT_SOUND needs ALTA_SOUNDS=1"]
        assert g.say("/headshot crit") == "Not done: not played: ALTA_SOUNDS=1 is needed"
        assert s.world_errors == 0
    with Told() as told, Started(**without()) as g:                          # the start file without its line for this: nothing of it
        s = g.server
        g.play(seconds=2.0)
        assert set(start_file()) - set(g.extra) == set(OWN), "every other line of the start file is on, and only this one is out"
        assert H.NAME not in s.combat.strike.names() and not hasattr(s.combat, "headshot")
        man = bandit(g)
        shoot(g)
        assert s.world.things[man].health < s.combat.full_health(s.world.things[man]) and s.body_anim.head_hits == 1
        assert not told.mine()
        assert "its sounds are off (ALTA_HEADSHOT_SOUND=crit,hit,kill,quiet,assist)." in g.say("/headshot")
        assert g.say("/headshot crit").startswith("Not done: that sound is off")
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    print("crit alone; a word that is off or unknown; no ALTA_SOUNDS; the start file without the switch: OK")


def test_the_quiet_and_the_assist_kill_alone():
    """The two kill sounds of the game's dictionary, each with only its own word: by the chat's word (what a hidden run
    does first), by a kill before any shot, and by a fire bomb thrown with the server's own command."""
    from ds.world import headshot as H, producer
    from tests.test_trade_play import Started
    with Told() as told, Started(**start_file(ALTA_HEADSHOT_SOUND="quiet")) as g:
        s = g.server
        g.play(seconds=3.0)
        g.say("/freezeai on")
        assert s._command("/headshot quiet") == f"Played {H.QUIET} to you, once."
        assert s._command("/headshot quiet") == ("Not done: not played: the same sound went out a moment ago, or three sounds "
                                                 "are on their way; try again in a second"), "twice in one breath: the reason"
        g.play(seconds=1.0)
        assert told.mine() == ["Kill_Quiet"] * 2 and told.sent() == [5911], "asked twice, sent once"
        assert g.say("/headshot assist").startswith("Not done: that sound is off: start the server with ALTA_HEADSHOT_SOUND=quiet,assist")
        assert g.say("/headshot kill").startswith("Not done: that sound is off: start the server with ALTA_HEADSHOT_SOUND=kill,quiet")
        assert "its sounds: quiet." in g.say("/headshot")
        before = set(s.world.things)
        g.say("/spawn bandit_pistol", 1.0)
        (man,) = set(s.world.things) - before
        assert not getattr(s.combat, "last_weapon", ""), "nothing was fired or swung yet: the bare hands"
        asked = len(told.mine())
        assert "killed" in g.say("/kill all", 2.0) and man in s.combat.dead
        assert set(told.mine()[asked:]) == {"Kill_Quiet"} and told.sent() == [5911, 5911], (told.mine(), told.sent())
        assert not [n for n in producer.ANNOUNCED if n in MINE], "both are the dictionary's: nothing is announced for them"
        asked, heads = len(told.mine()), s.body_anim.head_hits
        man = bandit(g)                                  # and a gun's kill is not the quiet one: silent with this word alone
        shoot(g, man, 80.0)
        shoot(g)
        assert man in s.combat.dead and s.body_anim.head_hits == heads + 1, s.world.things[man].health
        assert len(told.mine()) == asked and told.sent() == [5911, 5911], (told.mine(), told.sent())
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    with Told() as told, Started(**start_file(ALTA_HEADSHOT_SOUND="assist")) as g:
        s = g.server
        g.play(seconds=3.0)
        g.say("/freezeai on")
        assert g.say("/headshot assist", 1.0) == f"Played {H.ASSIST} to you, once." and told.sent() == [7070]
        before = set(s.world.things)
        g.say("/spawn bandit_pistol", 1.0)
        (man,) = set(s.world.things) - before
        assert g.say("/give molotov_t3 3", 1.0).startswith("Given: 3") and "E throws it" in g.say("/throw use molotov_t3", 1.0)
        for _ in range(3):                               # the bottle hits him (a hit, not asked for), the flames kill him
            if man in s.combat.dead:
                break
            s.world.things[man].health = 40.0
            aim(s, man, 60.0)
            assert "thrown" in s._command("/throw")
            g.play(seconds=8.0)
        assert man in s.combat.dead and told.mine() == ["Kill_Assist"] * 2 and told.sent() == [7070, 7070], (told.mine(), told.sent())
        assert not [n for n in producer.ANNOUNCED if n in MINE]
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    print("quiet alone and assist alone: the chat's word, a kill before any shot, a fire bomb; nothing announced: OK")


# --- the start file: what it sets of this ---------------------------------------------------------------------------------
def test_the_start_file_names_what_was_seen():
    """run_everything.bat sets this feature's switch since 25 December. It sets exactly the value whose runs were seen,
    every word of that value is one the module knows, what the feature needs is set beside it, and with the file as it
    stands (all its other lines too) the hook is the innermost of the hit and each sound it names goes out on the wire."""
    from ds import switches as S
    from ds.world import headshot as H
    from tests.test_trade_play import Started
    file = start_file()
    owned = {row[0] for row in S.SWITCHES if row[3] == "ds/world/headshot.py"}
    assert set(OWN) == owned == {name for name in file if "HEADSHOT" in name}, (owned, [n for n in file if "HEADSHOT" in n])
    assert {name: file[name] for name in OWN} == SEEN, "the start file changed: say here what it sets now, and which run saw it"
    assert S.is_on(file.get("ALTA_SOUNDS", "")), "the feature needs ALTA_SOUNDS=1 (sound.py sends it)"
    assert set(without()) == set(file) - set(OWN) and all(without()[name] == file[name] for name in without())
    os.environ["ALTA_HEADSHOT_SOUND"] = file["ALTA_HEADSHOT_SOUND"]
    try:
        named = [word for word in H.KNOWN if word in H.words()]
        assert H.on() and H.unknown() == (), ("a word of the start file that the module does not know", H.unknown())
    finally:
        del os.environ["ALTA_HEADSHOT_SOUND"]
    assert named == list(H.KNOWN), "=all: the five words, each with its own sound"
    numbers = {**H.NUMBERS, H.QUIET: 5911, H.ASSIST: 7070}
    with Told() as told, Started(**file) as g:
        s = g.server
        g.play(seconds=3.0)
        assert s.combat.strike.names()[-1] == H.NAME and s.combat.strike.names().count(H.NAME) == 1, s.combat.strike.listed()
        assert f"its sounds: {', '.join(named)}." in g.say("/headshot") and not told.mine()
        for word in named:                               # each word of the file alone, by the chat's word: once on the wire
            assert g.say(f"/headshot {word}", 1.5) == f"Played {H.SOUND_OF[word]} to you, once.", word
            assert told.sent()[-1] == numbers[H.SOUND_OF[word]] and len(told.sent()) == named.index(word) + 1, (word, told.sent())
        man = bandit(g)
        shoot(g, man, 80.0)                              # the trunk, then the left mouse button with the head in the crosshair
        shoot(g)
        want = H.sounds_of(False, False, "pistol_single_action") + H.sounds_of(True, True, "pistol_single_action")
        assert man in s.combat.dead and (s.body_anim.hits, s.body_anim.head_hits) == (1, 1)
        assert told.sent()[len(named):] == [numbers[name] for name in want] == [21801, 21800, 21802], told.sent()
        assert not g.faults.lines and s.world_errors == 0, g.faults.lines
    print(f"the start file sets ALTA_HEADSHOT_SOUND={file['ALTA_HEADSHOT_SOUND']}: {len(named)} words, all known; with every "
          "line of it on, each sound goes out once and a hit and a headshot sound as they should: OK")


# --- a save, a load, a second join -----------------------------------------------------------------------------------------
def _world_start():
    """tests/test_world_start.py, which silences every warning of the process when it is loaded: here they go on counting."""
    import logging
    level = logging.getLogger().level
    from tests import test_world_start
    logging.getLogger().setLevel(level)
    return test_world_start


class _Settings:
    """What a One sets stays set when it is over: this puts the settings of the process back as they were."""

    def __enter__(self):
        self.before = dict(os.environ)

    def __exit__(self, *_):
        os.environ.clear()
        os.environ.update(self.before)


def _one(name, clock, **more):
    return _world_start().One(name, clock, ALTA_SPAWNS="bandit_pistol_t2+@600,0,0,180;bandit_pistol_t2+@900,0,0,180;bandit_pistol_t2+@1200,0,0,180",
               ALTA_WEAPON="pistol_single_action", ALTA_COMBAT="1", ALTA_BANDITS="0", ALTA_SOUNDS="1", ALTA_LOOT="0", **more)


def _carried(v):
    out = {}
    for _, key, n in v.world.bag.slots.values():
        out[key] = out.get(key, 0) + n
    return out


def _a_headshot(v, told):
    """The nearest living bandit in front is shot in the head, by the trigger. -> his number."""
    s, before = v.s, len(told.mine())
    s.combat.rng = Even(11)
    living = sorted({n for n, *_ in s.combat.targets()})          # everybody who can be hit now: the bandits still alive
    man = min(living, key=lambda n: v.world.things[n].place[0])
    s.body_anim.select(next(iter(s.body_anim.slots)))
    v.play(seconds=2.0)
    aim(s, man, 159.0)
    assert s._command("/fire").startswith("Pulled the trigger"), "the revolver is in the hand"
    v.play(seconds=1.5)
    assert man in s.combat.dead and told.mine()[before:] == ["Crit", "Kill"], (told.mine(), v.world.things[man].health)
    return man


def test_a_second_join_of_a_kept_world():
    """ALTA_WORLD_START=1: the fight lives on over a leave. The hook is there once, and the next game hears its hits through
    helpers of its own."""
    from tests.test_rejoin import Clock
    from ds.world import headshot as H
    KEPT = _world_start().KEPT
    with _Settings(), Clock() as clock, Told() as told:
        v = _one("headshot-kept", clock, ALTA_HEADSHOT_SOUND=ALL, **KEPT)
        v.join()
        fight, heads = v.s.combat, v.s.combat.headshot
        first = _a_headshot(v, told)
        speaker, sent = v.world._speaker, len(told.sent())
        assert sent == 2 and fight.strike.names().count(H.NAME) == 1
        v.leave()
        for _ in range(2):
            v.join()
            assert v.s.combat is fight and fight.headshot is heads and fight.strike.names().count(H.NAME) == 1
            assert first in fight.dead, "who was killed stays killed"
            _a_headshot(v, told)
            assert v.world._speaker is not speaker and v.world._speaker.producer is v.world.producer, "this game's helpers"
            assert len(told.sent()) == sent + 2 and told.sent()[-2:] == [21800, 21802] and v.s.world_errors == 0
            speaker, sent = v.world._speaker, len(told.sent())
            v.leave()
    print("a kept world: one hook for good, and every game that comes in hears its own headshots: OK")


def test_a_save_and_a_load():
    """Nothing of this is saved (there is nothing to keep), and a server that starts from the file hears as the first did."""
    from tests.test_rejoin import Clock
    from ds.world import headshot as H
    with _Settings(), Clock() as clock, Told() as told:
        v = _one("headshot-saved", clock, ALTA_HEADSHOT_SOUND=ALL)
        v.join()
        v.s.giver.try_give("potato", 3)
        v.play(seconds=1.0)
        _a_headshot(v, told)
        assert v.s._command("/save") == "Character and progress saved.", "the chat's save"
        v.play(seconds=1.0)
        had = _carried(v)
        v.leave()
        text = open(v.path, encoding="utf-8").read()
        assert "eadshot" not in text and "HitIndicator" not in text and v.file["players"], "the file knows nothing of it"
        saved = {}
        for row in v.file["players"]["1"].get("bag", ()):
            saved[row[1]] = saved.get(row[1], 0) + row[2]
        assert saved == had and had["potato"] >= 3, (saved, had)
        w = _one("headshot-saved", clock, ALTA_HEADSHOT_SOUND=ALL)          # another server, the same file
        w.join()
        assert w.s.combat is not v.s.combat and w.s.combat.strike.names().count(H.NAME) == 1
        assert _carried(w) == had, "what he had is there again, nothing lost and nothing twice"
        _a_headshot(w, told)
        assert w.s.world_errors == 0
        w.leave()
    print("save, a new server from the file: nothing of it in the file, the backpack is back, a headshot is heard: OK")


# --- with the switch off the bytes are those of the server before this file ---------------------------------------------
def _fixed_dice():
    """The same dice in every run (as tests/test_window_registry.py's byte check): random.Random() and SystemRandom()
    without a seed take theirs from the system."""
    count = [0]

    class Dice(random.Random):
        def __init__(self, x=None):
            if x is None:
                count[0] += 1
                x = 7919 * count[0]
            super().__init__(x)
    random.seed(20261224)
    random.Random = random.SystemRandom = Dice


def _visit(variant):
    """Everything the server sends in a visit with a hit in the body and a kill by a headshot, with the start file's
    settings. `variant`: "start" = run_everything.bat as it stands, with what it sets of this. Every other one stands on
    without(), the start file with this feature's own switch taken out: "base" = as the server was before this file (its
    one line in combat.from_env does nothing); else the value of the switch, None = not set."""
    _fixed_dice()                                        # before anything of the server is loaded
    from tests.test_trade_play import Started
    more = {}
    if variant == "base":
        try:
            from ds.world import headshot
            headshot.join = lambda combat: False
        except ImportError:                              # this file in a copy of the server before headshot.py
            pass
    elif variant is not None:
        more["ALTA_HEADSHOT_SOUND"] = variant
    with Told() as told, Started(**(start_file() if variant == "start" else without(**more))) as g:
        assert ("ALTA_HEADSHOT_SOUND" in g.extra) == (variant not in ("base", None)), (variant, "the switch is only there when said")
        s = g.server
        g.clock.random.seed(3)
        g.play(seconds=3.0)
        man = bandit(g)
        shoot(g, man, 80.0)
        shoot(g)
        assert man in s.combat.dead and (s.body_anim.hits, s.body_anim.head_hits) == (1, 1)
        g.play(seconds=6.0)
        assert s.world_errors == 0 and not g.faults.lines, g.faults.lines
        return list(s.transport.to(g.game.addr)), told.mine()


def _visit_main(key):
    sent, mine = _visit(json.loads(key))
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    print(len(sent), sum(map(len, sent)), h.hexdigest()[:32], ",".join(mine) or "-")


def _visit_bytes(variant):
    """(packets, bytes, a number for all of them, the hit sounds) of _visit in a process of its own: what a server draws by
    chance depends on everything made in the process before it (as tests/test_world_start.py's byte check)."""
    out = subprocess.run([sys.executable, os.path.abspath(__file__), "--visit", json.dumps(variant)], capture_output=True, text=True,
                         timeout=100, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
                                           "PYTHONHASHSEED": "0"})
    assert out.returncode == 0, out.stderr[-2000:]
    return tuple(out.stdout.split()[-4:])


def test_with_the_switch_off_the_bytes_are_the_same():
    """The start file's whole visit, packet for packet, on the start file WITHOUT its line for this (without()): not set,
    "0" and a word it does not know send exactly what the server sends when this file's join does nothing at all; with
    the switch on the visit differs, by the three sounds; and the start file as it stands (it sets the switch since
    25 December) sends exactly what its value over that base sends: its line adds the sounds and nothing else."""
    base = _visit_bytes("base")
    assert int(base[0]) > 200 and base[3] == "-", base
    for variant in (None, "0", "loud"):
        assert _visit_bytes(variant) == base, (variant, "packets, bytes, their number, the sounds")
    on = _visit_bytes(ALL)
    assert on[3] == "Default,Crit,Kill" and on[2] != base[2] and int(on[1]) > int(base[1]), (on, base)
    as_it_stands, its_value = _visit_bytes("start"), _visit_bytes(SEEN["ALTA_HEADSHOT_SOUND"])
    assert as_it_stands == its_value == on, ("the start file as it stands", as_it_stands, its_value, on)
    print(f"{base[0]} packets, {base[1]} bytes: the same without the switch as without the file; "
          f"{int(on[1]) - int(base[1])} bytes more with all three sounds, and that is the start file as it stands: OK")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--visit"]:
        _visit_main(sys.argv[2])
    else:
        from tests.support import run
        run(globals(), end="all passed")
