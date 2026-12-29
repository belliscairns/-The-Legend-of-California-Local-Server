"""Medical supplies: bandage, poultice, salve and tonic with what the game does around them (ds/world/medical.py, with
healing.py and quick_slots.py), played in the whole server with a stand-in for the game and the settings of
run_everything.bat. No game, no port.
Standalone: PYTHONPATH=. python tests/test_medical.py [part of a name]

`python tests/test_medical.py --digest <folder of a server> <words> [--deaf]` plays one fixed visit with the code of THAT
folder and prints a number for every byte it sent. `--deaf`: with a stand-in for ds/world/medical.py that does nothing, which
is the same folder as it was before medical.py. test_off_is_the_same_bytes_as_base asks it of this folder with the switch
off and of this folder made deaf: that comparison needs no other folder and holds after any merge. Where this folder is a
worker's copy with the copy it began from beside it, that one is asked too."""
import hashlib
import logging
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIGEST = len(sys.argv) > 2 and sys.argv[1] == "--digest"
TREE = Path(sys.argv[2]).resolve() if DIGEST else ROOT
DEAF = DIGEST and "--deaf" in sys.argv[3:]
sys.path.insert(0, str(TREE))
# What the server asks of ds/world/medical.py, and what a server without that file would have got at each place.
DEAF_NAMES = {"_now": None, "slowed": lambda server: 1.0, "attach": lambda healer: None, "heal_seconds": lambda world, seconds: seconds,
              "joined": lambda server: None, "body_state": lambda net, state: state,
              "command": lambda server, rest: ""}
if DEAF:
    import types
    import ds.world as _world
    _none = types.ModuleType("ds.world.medical")
    _none.__dict__.update(DEAF_NAMES)
    sys.modules["ds.world.medical"] = _world.medical = _none
if DIGEST:                                               # dice with no number of their own get one: the same in every run
    class _Dice(random.Random):
        made = 0

        def __init__(self, x=None):
            if x is None:
                _Dice.made += 1
                x = _Dice.made
            super().__init__(x)
    random.Random = _Dice
    random.seed(7)
BAT = dict(re.findall(r'^set "(ALTA_\w+)=(.*?)"', (TREE / "switches/base_switches.bat").read_text(encoding="utf-8"), re.M))

from ds import server as SV  # noqa: E402
from ds.world import buffs, healing, hud_status, producer  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

SV.DSProtocol.WORLD_MESSAGE_BITS_MAX = SV.bunch_mod.SPLIT_PIECE_BITS * SV.world_packets(BAT["ALTA_WORLD_PACKETS"])   # read at the import
# The start file's settings; nobody else walks about, nothing is written to the owner's files. ALTA_MEDICAL is left
# out: every test here says its own words, and "off" must be off also once the start file switches some of them on.
ON = {k: v for k, v in {**BAT, "ALTA_SPAWNS": "", "ALTA_GIVE_COMMANDS": "1"}.items()
      if k not in ("ALTA_SAVE", "ALTA_SAVE_WORLD", "ALTA_WORLD_START", "ALTA_MEDICAL")}
ALL = "sounds,regen,hold,carry,bleed,slow,arms"
FIRE, HEAL, F = 0, 16, 25
BANDAGE, POULTICE, SALVE, TONIC, GUN = ("bandage_t2", "heal_primitive_poultice", "consumable_healing_salve",
                                        "consumable_healing_tonic", "pistol_single_action")
OUT = ROOT.parents[2] / "swarm4" / "game-side" / "reader" / "out"     # the game's scripts as text, beside a swarm's copy
if not OUT.exists():
    OUT = ROOT.parent / "emulator_out" / "swarm4" / "game-side" / "reader" / "out"


def started(**more):
    return Started(**{**ON, **more})


def given(g, *what):
    g.say("/clearinventory")
    for one in what:
        said = g.say("/give " + one, 1.0)
        assert said.startswith("Given"), said


def at(g, key):
    return next(n for n, row in sorted(g.server.world.bag.slots.items()) if row[1] == key)


def right_click(g, key, seconds=0.2):
    moves, slot = g.server.item_moves, at(g, key)
    done = moves._try("test", lambda: moves.use(g.server.world.bag, slot))
    g.play(seconds=seconds)
    return done


def in_slot(server) -> None:
    """The player puts a bandage or a poultice into its empty slot (a right click does it): Q fetches none by itself."""
    q = server.quick_slots
    if q is not None and "heals" not in q.held and (q.fetch("heals", BANDAGE) or q.fetch("heals", POULTICE)):
        q.changed()


def tap(g, key, seconds=0.5):
    """A tap as a finger does it (0.13 s), then so long with no key. What Q uses is put into its slot before."""
    if key == HEAL:
        in_slot(g.server)
    g.play(key, seconds=0.14)
    g.play(seconds=seconds)


def banner():
    n = hud_status._now
    return next((t for t, k in hud_status._numbers.items() if k == n.active), "") if n is not None else ""


def red(part):
    """Was he told so in the game's red line (red_message.py; the banner where that is off)?"""
    from ds.world import red_message
    n = red_message._now
    return any(part in text for text in (n.told if n is not None else {})) or part in banner()


def supplies(g, key=BANDAGE):
    """How many of it he has: in the backpack and in the slot of Q."""
    q = g.server.quick_slots
    return g.bag().get(key, 0) + (sum(n for _, k, n in q.held.values() if k == key) if q else 0)


class Heard(logging.Handler):
    """The server's own lines of some kinds, as a run's log would have them."""

    def __init__(self, *marks):
        super().__init__(logging.INFO)
        self.marks, self.lines = marks, []

    def emit(self, record):
        line = record.getMessage()
        if any(mark in line for mark in self.marks):
            self.lines.append(line[:200])

    def __enter__(self):
        self.level_before = logging.getLogger("ds").level
        logging.getLogger("ds").addHandler(self)
        logging.getLogger("ds").setLevel(logging.INFO)
        return self

    def __exit__(self, *_):
        logging.getLogger("ds").removeHandler(self)
        logging.getLogger("ds").setLevel(self.level_before)

    def count(self, text):
        return sum(text in line for line in self.lines)


class Told:
    """What medical.body_state gives the server's own chain for the walk (script 12) and the arms (script 9).
    `grew`: the calls in which the word was announced, that is while a message was being built (there must be none:
    the message's room is worked out before)."""

    def __enter__(self):
        from ds.world import medical
        self.medical, self.real, self.walk, self.arms, self.grew = medical, medical.body_state, [], [], []

        def spy(net, state):
            before = medical.ARMS_NUMBER in producer.ANNOUNCED
            out = self.real(net, state)
            if medical.ARMS_NUMBER in producer.ANNOUNCED and not before:
                self.grew.append(net)
            values = out.get("var_values") or {}
            if net == medical.MOVER:
                self.walk.append(values.get(medical.SPEED_SCALE))
            elif net == medical.ANIMATION:
                word = values.get(medical.HAND_STATE)
                self.arms.append(getattr(word, "number", None))
            return out
        medical.body_state = spy
        return self

    def __exit__(self, *_):
        self.medical.body_state = self.real


# --- one fixed visit, for the bytes ----------------------------------------------------------------------------------------
def visit(g):
    """Bandages by Q with a break, a salve against an injury, a tonic with nothing to heal. Nothing of medical.py is named."""
    s = g.server
    given(g, BANDAGE + " 5", SALVE + " 1", TONIC + " 1")
    tap(g, HEAL)                                         # full health: refused
    s.world.apply_damage(50.0)
    tap(g, HEAL, 1.0)
    tap(g, FIRE, 0.6)                                    # broken off
    tap(g, HEAL, 3.4)
    g.play(seconds=4.0)
    import time
    s.health.injury.until = time.monotonic() + 300.0     # injured, as after getting up again
    right_click(g, SALVE, 4.5)
    right_click(g, TONIC, 2.0)
    g.play(seconds=1.0)


def digest(tree: Path | None = None, words: str = "", deaf: bool = False) -> str:
    """The number of all bytes the server sent in one visit: here, or (`tree`) by the code of another folder, in a
    process of its own with the same dice. `words`: ALTA_MEDICAL for it. `deaf`: with medical.py taken out (DEAF_NAMES)."""
    if tree is not None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=str(tree), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        done = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--digest", str(tree), words] + ["--deaf"] * deaf,
                              cwd=str(tree), env=env, capture_output=True, text=True, timeout=100)
        found = re.findall(r"^DIGEST (\w+) (\d+)$", done.stdout, re.M)
        assert found, (done.stdout[-600:], done.stderr[-1200:])
        return " ".join(found[-1])
    random.seed(7)
    producer.ANNOUNCED.clear()
    more = {"ALTA_MEDICAL": words} if words else {}      # base does not know the name: not even set there
    with started(ALTA_WEATHER_SEED="7", **more) as g:    # the weather's dice are the machine's own without a seed
        visit(g)
        sent = g.server.transport.to(g.game.addr)
        assert not g.faults.lines, g.faults.lines
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    return f"{h.hexdigest()} {len(sent)}"


def base_folder():
    """The copy this one began from, only where this folder is a worker's copy with it beside (<swarm>/base and
    <swarm>/wN/copy) and both have the same start file. Not looked for anywhere else: after a merge the server's bytes
    differ from that old copy by every other worker's work, and that would be laid at this file's door."""
    folder = ROOT.parents[1] / "base"
    if (ROOT.name == "copy" and (folder / "ds" / "world" / "healing.py").exists()
            and not (folder / "ds" / "world" / "medical.py").exists()
            and (folder / "switches/base_switches.bat").read_bytes() == (ROOT / "switches/base_switches.bat").read_bytes()):
        return folder
    return None


def asked_of_medical() -> set:
    """The names the server's files ask of medical.py (read from the code of this folder)."""
    asked = set()
    for path in (ROOT / "ds").rglob("*.py"):
        if path.name != "medical.py":
            asked |= set(re.findall(r"\bmedical\.(?!py\b)(\w+)", path.read_text(encoding="utf-8-sig")))
    return asked


# --- the tests ---------------------------------------------------------------------------------------------------------------
def test_the_numbers_are_the_games():
    """What medical.py took from the game's scripts is in them (where their text is on this machine), and what it sends
    fits the recorded shapes."""
    from ds.world import medical as M, sim, sound, weapons
    assert M.chosen("") == frozenset() and M.chosen("0") == frozenset() and M.chosen("1") == frozenset()
    assert M.chosen("Slow, arms nonsense") == {"slow", "arms"} and M.unknown("slow,nonsense,0") == ["nonsense"]
    assert set(M.KNOWN) == M.chosen(ALL)
    if not sim.ADIC_RECORDS:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    from ds.world.body_anim import dictionary_number
    assert dictionary_number("Bandage") is None, "the word has a number now: send that and announce nothing"
    assert dictionary_number("Idle") is not None
    walk, arms = weapons.recorded(M.MOVER), weapons.recorded(M.ANIMATION)
    assert walk["var_members"] == M.MOVER_MEMBERS and walk["var_kinds"][M.SPEED_SCALE][0] == 4      # a number
    assert arms["var_members"] == M.ANIMATION_MEMBERS and arms["var_kinds"][M.HAND_STATE][0] == 16  # a text
    for name in {*M.START_SOUND.values(), *M.END_SOUND.values()}:
        assert sound.number_of(name) is not None, name
    assert sound.number_of("AAE_Consumable_Drink") is None, "the tonic's own sound never ends: sound.py must leave it out"
    from ds.world import hurt_door
    assert M.BLEED_KIND in hurt_door.KINDS and not hurt_door.KINDS[M.BLEED_KIND].clothing
    if not (OUT / "all_DCR.txt").exists():
        print("     (the game's scripts as text are not on this machine: the numbers were not read again)")
        return
    recipes = (OUT / "all_DCR.txt").read_text(encoding="utf-8", errors="replace")

    def recipe(name):
        return re.search(r"^#### " + name + r" .*?(?=^#### )", recipes, re.M | re.S).group(0)
    base = recipe("DCR_Debuff_BleedDoT_Base")
    assert "DamagePerSecond: 10" in base and "Duration: 5" in base and "TickRate: 1" in base and "STUI_TBuffType_Bleed" in base
    assert M.BLEED_RATE == 10.0 and M.BLEED_SECONDS == 5.0 and M.BLEED_TICK == 1.0
    strongest = recipe("DCR_AIAgent_Coyote_BleedDoT_Tier4")
    assert float(re.search(r"DamagePerSecond: ([\d.]+)", strongest).group(1)) == M.BLEED_MOST
    # nobody is given them: the only lines that name a bleed recipe are the recipes themselves
    named = [line for line in recipes.splitlines() if "BleedDoT" in line and not line.startswith(("####", "built on", "  BaseRecipe"))
             and "StringKey" not in line]
    assert not named, named[:3]
    assert "DebuffAsset:" not in recipes
    salve, tonic = recipe("DCR_Consumable_HealingSalve"), recipe("DCR_Consumable_HealingTonic")
    assert "AAE_Consumable_Bandage_Use" in salve and "AAE_Consumable_Drink_End" in salve and "AAE_Consumable_Drink_End" in tonic
    script = (OUT / "DR_Bandage.txt").read_text(encoding="utf-8", errors="replace")
    assert re.search(r"ScaleMovementSpeed:.*\n\s*Value: 0\.35", script) and 'HandState: "Bandage"' in script
    assert "DesiredSlot: -1" in script and "DropCarriables" in script and "RemoveBuffs" in script
    health = (OUT / "DR_Component_Health.txt").read_text(encoding="utf-8", errors="replace")
    assert "ModifiedDuration = Duration / (Amount > 0 ? ^HealthRegenStatMulti : 1)" in health
    print("the numbers are the game's: OK")


def test_off_is_the_same_bytes_as_base():
    """Without the switch: every hook gives back what it got, nothing is announced, and the bytes of a whole visit are
    those of the copy this one began from."""
    from ds.world import hooks, medical as M, sim
    for word in (None, "", "0", "off"):
        os.environ.pop(M.SWITCH, None) if word is None else os.environ.update({M.SWITCH: word})
        assert not M.chosen()
        assert M.heal_seconds(None, 3.0) == 3.0 and isinstance(M.heal_seconds(None, 3.0), float)
        for net in (M.MOVER, M.ANIMATION, 279):
            state = {"var_members": {M.MOVER: M.MOVER_MEMBERS, M.ANIMATION: M.ANIMATION_MEMBERS}.get(net, 42), "var_values": {21: 1.0}}
            assert M.body_state(net, state) is state
    os.environ.pop(M.SWITCH, None)
    # a healer alone, as tests/test_healing.py makes it: the three lists pass everything on
    from ds.world import inventory, item_moves
    world = sim.Simulation()
    world.bag = inventory.Bag([(BANDAGE, 2.0)])
    world.spawn_player()
    world.health.damage(50.0, "test")
    moves = item_moves.ItemMoves(world, lambda: None, 3)
    moves.use(world.bag, 0)
    healer = moves.healing
    assert all(isinstance(getattr(healer, name), hooks.Hooks) and getattr(healer, name).names() == ["medical"]
               for name in ("use", "stop", "_done"))
    assert healer.busy == BANDAGE and healer.stop("test") and not healer.busy and world.bag.slots[0][2] == 2.0
    moves.use(world.bag, 0)
    for _ in range(40):
        world.step(0.25)
    assert world.bag.slots[0][2] == 1.0 and healer.healed == 50.0 and M.ARMS_NUMBER not in producer.ANNOUNCED
    assert healer._medical.using == "" and not healer._medical.sounds and not healer._medical.bleeding
    # the whole server
    with started() as g:
        s = g.server
        assert s.medical is M.now() and not M.chosen()
        with Told() as told, Heard("[MEDICAL]", "[SOUND]") as heard:
            visit(g)
        assert set(told.walk) <= {1.0, None} and set(told.arms) <= {None, *range(0, 20000)}, (set(told.walk), set(told.arms))
        assert not heard.count("[MEDICAL]") and heard.count("AAE_Consumable_Drink_End") == 0
        assert heard.count("AAE_Consumable_Bandage_Use") == 2, heard.lines            # the two bandages, not the salve
        assert M.ARMS_NUMBER not in producer.ANNOUNCED and not g.faults.lines, g.faults.lines
        assert "switched off" in g.say("/medical bleed 10") and s.health.current > 0 and not s.medical.bleeding
    # The bytes. Always: this folder with the switch off against this folder with medical.py taken out (the same start
    # file, the same other files: nothing but medical.py can make a difference, here and after any merge).
    asked = asked_of_medical()
    assert {"attach", "heal_seconds", "joined", "body_state"} <= asked, asked
    assert asked <= set(DEAF_NAMES), ("the server asks medical.py for something the deaf stand-in of this test does not "
                                      "have: add what a server without medical.py would get there", asked - set(DEAF_NAMES))
    mine, without = digest(ROOT), digest(ROOT, deaf=True)
    assert int(mine.split()[1]) > 1000, mine
    assert mine == without, f"switched off it sends other bytes than without medical.py: {mine} with, {without} without"
    assert digest(ROOT, "slow") != mine, "the comparison is blind: a slow walk was sent and the number is the same"
    print(f"     switched off: the same {mine.split()[1]} messages, byte for byte, as with medical.py taken out "
          f"(sha256 {mine[:16]}...)")
    base = base_folder()
    if base is None:
        print("     (no worker's copy with its base beside it: the comparison above is the proof here)")
    else:
        old = digest(base)
        assert mine == old, f"other bytes than base: {mine} here, {old} there"
        print(f"     and the same as {base.name}, the copy this one began from, sends")
    print("off is the same bytes as base: OK")


def test_a_bandage_as_the_game_does_it():
    """Q with a gun in the hand: the gun goes down, the walk is slow, the arms bandage; a click breaks it off and shoots
    nobody; the second one heals, is used up, and the gun is back."""
    from ds.world import medical as M
    with started(ALTA_MEDICAL=ALL) as g:
        s = g.server
        m, anim = s.medical, s.body_anim
        assert m is M.now() and M.chosen() == set(M.KNOWN)
        given(g, BANDAGE + " 5", GUN + " 1")
        assert right_click(g, GUN, 1.5) and anim.wanted and anim.slot == anim.wanted
        gun = anim.wanted
        anim.rounds[gun] = 6                             # loaded: a click would shoot
        # at full health nothing begins: he is told, the gun stays up, nothing is used
        with Told() as told:
            tap(g, HEAL)
            assert red("full health"), banner()
            assert anim.wanted == gun and not m.using and supplies(g) == 5 and M.SLOW not in told.walk
        s.world.apply_damage(50.0)
        g.play(seconds=0.3)
        with Told() as told, Heard("[SOUND]", "[MEDICAL]", "[WEAPON]") as heard:
            tap(g, HEAL, 1.0)
            healer = s.item_moves.healing
            assert healer.busy == BANDAGE and m.using == BANDAGE and "Bandaging" in banner(), banner()
            assert anim.wanted == 0 and anim.slot == 0 and m.put_away == gun, (anim.wanted, anim.slot, m.put_away)
            assert told.walk and told.walk[-1] == M.SLOW, told.walk
            assert told.arms[-1] == M.ARMS_NUMBER and producer.ANNOUNCED.get(M.ARMS_NUMBER) == M.ARMS_WORD, told.arms
            assert not told.grew, "the word was announced while a message was being built: after its room was worked out"
            assert heard.count("AAE_Consumable_Bandage_Use") == 1, heard.lines
            shots = anim.shots
            tap(g, FIRE, 0.1)                            # the click that breaks it off
            assert not healer.busy and not m.using and "broken off" in banner() and supplies(g) == 5
            assert anim.wanted == gun and anim.shots == shots and anim.rounds[gun] == 6, "the gun comes back up and has not fired"
            g.play(seconds=1.5)
            assert anim.slot == gun and told.walk[-1] == 1.0 and told.arms[-1] != M.ARMS_NUMBER, (told.walk[-3:], told.arms[-3:])
            assert M.ARMS_NUMBER not in producer.ANNOUNCED
        before = s.health.current
        with Told() as told:
            tap(g, HEAL, 3.2)
            assert supplies(g) == 4 and banner() == "Bandaged" and not m.using
            assert M.SLOW in told.walk and told.walk[-1] == 1.0 and M.ARMS_NUMBER in told.arms and told.arms[-1] != M.ARMS_NUMBER
            assert anim.wanted == gun
        g.play(seconds=3.5)
        assert s.health.current >= min(100.0, before + 50.0), (before, s.health.current)
        assert s.item_moves.healing.used == {BANDAGE: 1} and anim.slot == gun
        assert "switched on" in g.say("/medical") and "used 1 Bandage" in g.say("/medical")
        assert not g.faults.lines and not s.world_errors, g.faults.lines
    print("a bandage as the game does it: OK")


def test_with_empty_hands_and_parts_alone():
    """Each word by itself does its own thing and nothing of the others."""
    from ds.world import medical as M
    with started(ALTA_MEDICAL="slow") as g:
        s = g.server
        given(g, POULTICE + " 2", GUN + " 1")
        assert right_click(g, GUN, 1.5)
        gun = s.body_anim.wanted
        s.body_anim.rounds[gun] = 6
        s.world.apply_damage(30.0)
        with Told() as told:
            tap(g, HEAL, 1.0)
            assert s.item_moves.healing.busy == POULTICE and told.walk[-1] == M.SLOW
            assert s.body_anim.wanted == gun and M.ARMS_NUMBER not in told.arms and M.ARMS_NUMBER not in producer.ANNOUNCED
            tap(g, FIRE, 0.3)                            # without `hold` the gun is up: the click breaks it off AND shoots, as before
            assert not s.item_moves.healing.busy and s.body_anim.shots == 1 and told.walk[-1] == 1.0 and supplies(g, POULTICE) == 2
            g.play(seconds=1.0)
            tap(g, HEAL, 3.3)
            assert M.SLOW in told.walk and told.walk[-1] == 1.0 and supplies(g, POULTICE) == 1
        os.environ[M.SWITCH] = "arms"                    # as /try would: the hands are full, so nothing is shown
        s.world.apply_damage(30.0)
        with Told() as told:
            tap(g, HEAL, 1.0)
            assert s.item_moves.healing.busy and M.ARMS_NUMBER not in told.arms and M.SLOW not in told.walk
            s.body_anim.select(0)
            g.play(seconds=1.2)                          # put away by hand: now they bandage
            assert told.arms[-1] == M.ARMS_NUMBER and not told.grew, (told.arms, told.grew)
            g.play(seconds=1.5)
            assert told.arms[-1] != M.ARMS_NUMBER and M.ARMS_NUMBER not in producer.ANNOUNCED and supplies(g, POULTICE) == 0
        assert not g.faults.lines, g.faults.lines
    print("each part alone: OK")


def test_bleeding_and_what_ends_it():
    from ds.world import hurt_door, medical as M
    with started(ALTA_MEDICAL="bleed") as g:
        s = g.server
        m, w = s.medical, s.world
        given(g, BANDAGE + " 3")
        through, kinds = hurt_door.through, []

        def door(world, amount, why, kind="world", now=None):
            kinds.append((kind, amount))
            return through(world, amount, why, kind, now)
        hurt_door.through = door
        try:
            # 15 a second for 5 s, through the one door, and the game's own sign
            assert m.bleed(15.0, "test") and m.bleeding == 15.0
            g.play(seconds=0.5)
            assert buffs._now is not None and "bleed" in buffs._now.given and red("You are bleeding"), banner()
            g.play(seconds=5.6)
            assert kinds == [(M.BLEED_KIND, 15.0)] * 5 and s.health.current == 25.0 and not m.bleeding, (kinds, s.health.current)
            assert m.bled == 75.0 and (m.bleeds, m.stopped) == (1, 0)
            g.play(seconds=1.0)
            assert "bleed" not in buffs._now.given
            # a bandage begun in time ends it: 3 s of 10 a second and no more
            s.health.restore()
            kinds.clear()
            w.apply_damage(20.0)
            kinds.clear()
            assert "10 health a second" in g.say("/medical bleed 10", 0.1)
            tap(g, HEAL, 3.3)
            assert not m.bleeding and (m.bleeds, m.stopped) == (2, 1) and "bleed" not in buffs._now.given
            assert kinds == [(M.BLEED_KIND, 10.0)] * 3, kinds
            g.play(seconds=3.0)
            assert kinds == [(M.BLEED_KIND, 10.0)] * 3 and supplies(g) == 2
            # a bandage that is broken off ends nothing; the command does
            w.apply_damage(10.0)
            assert M.command(s, "bleed 50").startswith("You bleed 50") and "above 0" in M.command(s, "bleed 500")
            tap(g, HEAL, 0.3)
            tap(g, FIRE, 0.1)
            assert m.bleeding == 50.0 and supplies(g) == 2
            assert g.say("/medical stop") == "The bleeding is over." and not m.bleeding and g.say("/medical stop") == "You are not bleeding."
            # who goes down stops bleeding health: bleeding out is another thing
            s.health.restore()
            g.play(seconds=1.0)
            w.apply_damage(85.0)
            kinds.clear()
            assert m.bleed(10.0, "test")
            g.play(seconds=6.0)
            assert s.health.current <= 0 and len(kinds) == 2 and not m.bleeding, (kinds, s.health.current)
        finally:
            hurt_door.through = through
        assert not g.faults.lines, g.faults.lines
    print("bleeding and what ends it: OK")


def test_a_real_coyote_bites_and_nothing_bleeds():
    """As in the game: a coyote of tier 2 runs up and bites (its own test's den), and the bite is all it does."""
    from ds.world import medical as M
    from tests.test_predators import ON as ANIMALS, at_ease, den, live
    with at_ease(**ANIMALS, ALTA_MEDICAL="bleed"):
        world, pack, (coyote,) = den("coyote_tier2+@2200,0,0,180")
        kinds, bite = [], world.hurt
        world.hurt = lambda amount, why, kind, now=None: (kinds.append(kind), bite(amount, why, kind, now))[1]
        before, M._now = M._now, M.Medical(None, world)
        try:
            for _ in range(200):
                live(world, 0.1)
                if "bite" in kinds:
                    break
            assert "bite" in kinds, "the coyote never bit"
            live(world, 1.3)
            assert not M._now.bleeding and M._now.bleeds == 0 and "bleeding" not in kinds, kinds
            assert not pack._faults, pack._faults
        finally:
            M._now = before
    print("a real coyote bites, and nothing bleeds: OK")


def test_salve_and_tonic_are_heard_and_a_meal_speeds_a_bandage():
    import time
    from ds.world import medical as M
    with started(ALTA_MEDICAL="sounds,regen") as g:
        s = g.server
        given(g, SALVE + " 2", TONIC + " 1", BANDAGE + " 2")
        healer = s.item_moves.healer()
        with Heard("[SOUND]") as heard:
            # not injured: refused as the game does it, nothing heard, nothing used
            assert not right_click(g, SALVE) and not healer.busy and supplies(g, SALVE) == 2 and not heard.lines
            s.health.injury.until = time.monotonic() + 300.0
            assert healer.minor == 1
            right_click(g, SALVE, 1.0)
            assert healer.busy == SALVE and heard.count("AAE_Consumable_Bandage_Use") == 1, heard.lines
            g.play(seconds=3.4)
            assert not healer.busy and supplies(g, SALVE) == 1 and healer.minor == 0 and s.health.injury.left() == 0
            assert heard.count("AAE_Consumable_Drink_End") == 1, heard.lines
            assert healer.salve_ready > s.world.clock + 3500
            s.health.injury.until = time.monotonic() + 300.0
            assert not right_click(g, SALVE) and supplies(g, SALVE) == 1          # too soon after the first
            right_click(g, TONIC, 0.5)
            assert healer.busy == TONIC and heard.count("AAE_Consumable_Bandage_Use") == 1
            g.play(seconds=1.4)
            assert supplies(g, TONIC) == 0 and healer.minor == 0 and heard.count("AAE_Consumable_Drink_End") == 2, heard.lines
        # a meal with HealthRegenRateMulti +1/3 (the stew): 3 s become 2.25 s
        survival = s.gameplay.survival
        assert survival is not None and M.heal_seconds(s.world, 3.0) == 3.0
        survival.meal, survival.meal_left, survival.meal_stats = "stew", 600.0, {"HealthRegenRateMulti": 1 / 3}
        assert abs(M.heal_seconds(s.world, 3.0) - 2.25) < 1e-9
        s.world.apply_damage(70.0)
        g.play(seconds=0.2)
        tap(g, HEAL, 2.0)
        while supplies(g) == 2:                          # the moment it is used up, by the world's own clock
            g.play(seconds=1 / 30)
        used_at = s.world.clock
        while healer.healed < 60.0 - 1e-6 and s.world.clock < used_at + 5.0:
            g.play(seconds=1 / 30)
        took = s.world.clock - used_at
        assert survival.meal == "stew" and 2.1 < took < 2.4, took        # 3 s without the meal
        assert not g.faults.lines, g.faults.lines
    print("salve and tonic are heard, a meal speeds a bandage: OK")


def test_a_carried_log_is_dropped():
    """READ DR_Bandage [25]. The server's one thing that is carried is timber.py's log."""
    from types import SimpleNamespace
    from ds.world import medical as M
    os.environ[M.SWITCH] = "carry,hold"
    try:
        put, chosen = [], []
        anim = SimpleNamespace(wanted=0, version=0, select=chosen.append)
        timber = SimpleNamespace(hand=object(), slot=3)
        timber.put = lambda n: (put.append((n, timber.slot)), setattr(timber, "hand", None))
        m = M.Medical(SimpleNamespace(body_anim=anim, timber=timber, world=None))
        m.began(BANDAGE)
        assert put == [(None, None)] and m.dropped == 1 and m.put_away == 3 and not chosen, (put, chosen)
        m.ended(BANDAGE, True)
        assert chosen == [3] and not m.put_away
        timber.hand, timber.slot = object(), 3
        os.environ[M.SWITCH] = "carry"
        m.began(BANDAGE)
        assert put[-1] == (None, 3) and not m.put_away      # timber.put brings the weapon back itself
        timber.hand = object()
        m.began(SALVE)
        assert len(put) == 2, "a salve drops nothing: it is not DR_Bandage"
    finally:
        os.environ.pop(M.SWITCH, None)
    print("a carried log is dropped: OK")


def test_where_they_come_from():
    """Bought at the general store, made by hand out of cloth, found in Medical Supplies: as the game has it. All of it
    was there before medical.py; this is the proof that it still is."""
    on = {k: v for k, v in ON.items() if k != "ALTA_SPAWNS"}          # the test's shopkeepers stand at hand
    on["ALTA_LOOT_WINDOW"] = "all"                       # the box is looked into before anything is taken
    with Started(**on, ALTA_MEDICAL=ALL) as g:
        s = g.server
        g.say("/clearinventory")
        keeper = next(n for n in s.world.things if s.trade.shops.keeper(n) == "general_store")
        x, y, z = s.world.things[keeper].place
        s.world.player.position = (x - 200, y, z)
        g.say("/money 500")
        s.trade.yaw = s.commands.yaw = 0.0
        assert s._command("/shop").startswith("General store"), g.faults.lines
        assert g.say("/buy bandage", 1.0) == "Bought 5 Bandage for $15.00." and g.bag() == {BANDAGE: 5.0}
        assert g.say("/give cloth 2", 1.0).startswith("Given")
        assert g.say("/craft bandage", 0.5).startswith("Making 1 Bandage, 1 seconds")
        g.play(seconds=2.0)
        assert g.bag() == {BANDAGE: 6.0}, g.bag()
        # Medical Supplies: the game's own box with the game's own table
        s.loot.rng = random.Random(15)
        px, py, pz = s.world.player.position
        found = {}
        for n in range(8):
            number = s.loot.add_box("flavor_med_supplies", (px + 300 + 60 * n, py + 300, pz))
            box = s.loot.boxes[number]
            assert box.name == "Medical Supplies", box.name
            s.loot.open(number)
            for key, count in (box.holds or {}).items():
                found[key] = found.get(key, 0) + count
            g.play(seconds=0.2)
        assert set(found) == {"cloth", BANDAGE}, found
        assert not [x for x in g.faults.lines if "MEDICAL" in x or "HEAL" in x], g.faults.lines
    print(f"where they come from: OK (8 boxes of Medical Supplies held {found})")


def test_saved_and_back_and_a_rejoin():
    """What he has of them is saved and there again after the server began anew; a game that leaves in the middle of a
    bandage and comes back has lost nothing, bleeds no more, and the next bandage works as before."""
    from ds.world import medical as M
    from tests.test_persistence import One
    from tests.test_rejoin import Clock
    saved = {**{k: v for k, v in ON.items() if k not in ("ALTA_SPAWNS", "ALTA_WILDLIFE", "ALTA_LOOT")},
             "ALTA_SAVE_WORLD": "1", "ALTA_MEDICAL": ALL}

    def have(v, key):
        q = v.s.quick_slots
        return v.count(key) + (sum(n for _, k, n in q.held.values() if k == key) if q else 0)
    with Clock() as clock:
        v = One("medical", clock, **saved).join()
        for key, count in ((BANDAGE, 7.0), (SALVE, 2.0), (TONIC, 1.0)):
            v.s.giver.give(key, count)
            v.play(None, 1.0)
        first = v.s.medical
        assert first is M.now() and have(v, BANDAGE) == 7
        v.world.apply_damage(40.0)
        in_slot(v.s)
        v.play(None, 0.14, HEAL)
        v.play(None, 3.4)
        assert have(v, BANDAGE) == 6 and v.s.quick_slots.key("heals") == BANDAGE
        import time
        v.s.health.injury.until = time.monotonic() + 300.0
        moves = v.s.item_moves
        slot = next(n for n, row in v.world.bag.slots.items() if row[1] == SALVE)
        moves.use(v.world.bag, slot)
        v.play(None, 4.5)
        assert have(v, SALVE) == 1 and moves.healing.salve_ready > v.world.clock + 3500
        # he leaves in the middle of a bandage, bleeding
        v.world.apply_damage(30.0)
        assert first.bleed(10.0, "test")
        v.play(None, 0.14, HEAL)
        v.play(None, 0.5)
        assert moves.healing.busy == BANDAGE and first.using == BANDAGE
        v.leave()
        for again in (False, True):                      # the same server, then a new one from the file
            x = One("medical", clock, **saved) if again else v
            x.join()
            m = x.s.medical
            assert m is M.now() and m is not first and not m.using and not m.bleeding and not m.put_away, again
            left = 5 if again else 6                     # the bandage he left in the middle of was not used up
            assert have(x, BANDAGE) == left and have(x, SALVE) == 1 and have(x, TONIC) == 1, (again, x.rows, x.s.quick_slots.held)
            assert x.s.quick_slots.key("heals") == BANDAGE, again
            assert M.ARMS_NUMBER not in producer.ANNOUNCED, again
            x.play(None, 1.0)
            health = x.s.health.current
            if health >= x.s.health.maximum:
                x.world.apply_damage(30.0)
                health = x.s.health.current
            with Told() as told:
                x.play(None, 0.14, HEAL)
                x.play(None, 1.0)
                healer = x.s.item_moves.healing
                assert healer.busy == BANDAGE and m.using == BANDAGE and told.walk[-1] == M.SLOW, (again, told.walk)
                assert healer.use.names() == ["medical"], "one hook, not one for each join"
                x.play(None, 2.4)
                assert have(x, BANDAGE) == left - 1 and told.walk[-1] == 1.0, (again, x.rows)
            wait = x.s.item_moves.healer().salve_ready - x.world.clock
            assert 3000 < wait <= 3600, (again, wait)       # the wait after the salve came along
            x.play(None, 1.0)
            x.leave()
    print("saved and back, and a rejoin: OK")


def test_what_it_costs_in_a_message():
    """MEASURED: the announced word is the only thing that makes a message longer, and only while the arms bandage."""
    from ds.world import medical as M
    from ds.unreal.bitio import BitWriter

    def size(numbers):
        w = BitWriter()
        producer.write_announced(w, numbers)
        return w.num_bits
    cost = size({M.ARMS_NUMBER: M.ARMS_WORD}) - size({})
    used = {}
    for words in ("0", "", ALL):                         # the first server of a process leaves more room than the next ones
        with started(ALTA_MEDICAL=words) as g:
            w = g.server.world
            given(g, BANDAGE + " 2")
            w.apply_damage(40.0)
            tap(g, HEAL, 1.0)
            assert g.server.item_moves.healing.busy and (M.ARMS_NUMBER in producer.ANNOUNCED) == (words == ALL)
            used[words] = w.used_bits(), w.room_bits, len(w.things)
            g.play(seconds=3.0)
            assert not g.faults.lines and not g.server.world_errors, g.faults.lines
    assert used[""] == used[ALL], used                   # no thing more in the world, no room taken
    assert 0 < cost < 200, cost
    print(f"what it costs in a message: {cost} bits for the announced word while the arms bandage, nothing else "
          f"({used[ALL][0]} of {used[ALL][1]} bits of the world used, with it and without): OK")


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    if DIGEST:
        print("DIGEST", digest(words=sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "--deaf" else ""))
        sys.exit(0)
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(word in name for word in sys.argv[1:])):
            test()
