"""The voices of the animals (ds/world/animal_voice.py: ALTA_ANIMAL_VOICE, ALTA_ANIMAL_VOICE_OWN), in the whole server with a
stand-in for the game. Nothing here says that anybody hears it: the stand-in has no ears.
Standalone: `python tests/test_animal_voice.py [test name ...]`.
`python tests/test_animal_voice.py --bytes [--tree FOLDER]`: a visit with both switches off, one check number for each part of it
(test_switch_off_same_bytes_as_base runs it in this tree and in the tree every copy began from, and compares)."""
import hashlib
import json
import logging
import math
import os
import subprocess
import sys
from types import SimpleNamespace

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TREE = sys.argv[sys.argv.index("--tree") + 1] if "--tree" in sys.argv else HERE
sys.path.insert(0, TREE)
BASE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "base")          # emulator_out/swarm12/base, while it is there

VISIT = ("horse+@900,-650,0|doe+@500,-1500,0|bear_tier2+@2800,0,0|wolf_tier1+@700,-200,0|coyote_base+@2500,900,0|"
         "bison_base+@3000,-1500,0|rabbit_base+@-900,0,0")


def _a_visit() -> None:
    """Both switches off: the join, a wolf that comes and bites, a horse and a bear that are shot dead. Imports nothing of this
    feature, so it runs in the tree from before it too."""
    from tests.test_window_registry import _fixed_dice
    _fixed_dice()
    from tests.test_everything import switches
    from tests.test_trade_play import Started
    seen = [0]

    def told(g, word):
        sent = g.server.transport.sent
        check = hashlib.sha256()
        for data, _addr in sent[seen[0]:]:
            check.update(len(data).to_bytes(4, "little") + data)
        print(f"BYTES {word}: {len(sent) - seen[0]} datagrams, {sum(len(d) for d, _ in sent[seen[0]:])} bytes, {check.hexdigest()[:24]}")
        seen[0] = len(sent)
    with Started(**{**switches(), "ALTA_SPAWNS": VISIT, "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0"}) as g:
        s = g.server
        g.play(seconds=3)
        from tests.test_move_player import up
        from tests.test_rejoin import view_call
        g.game.call(*view_call(*up(s.world.player.position)))                # the game says where it is: the animals know it then
        told(g, "the join")
        g.play(seconds=22)
        told(g, "the wolf comes")
        hurt = 0
        for key in ("horse", "bear_tier2", "doe"):
            number, thing = next((n, t) for n, t in s.world.things.items() if t.key == key)
            hurt += bool(s.combat.strike(number, 5.0) and thing.health > 0)  # a hit it lives through: sound.struck, "Pain"
            g.play(seconds=0.5)
            g.say(f"/kill {number}", 1.5)                                    # and one it does not: "Death"
        told(g, "three are shot")
        print("FACTS strikes %d, sounds %d, things %d, hurt %d" % (
            s.predators.strikes, getattr(getattr(s.world, "_speaker", None), "told", 0), len(s.world.things), hurt))


if "--bytes" in sys.argv:
    logging.disable(logging.CRITICAL)
    _a_visit()
    sys.exit(0)

from ds import normal_start  # noqa: E402,F401
from ds.world import animal_voice as V, animals, producer, sound, spawns, weapons  # noqa: E402
from tests.test_everything import switches as start_file  # noqa: E402
from tests.test_move_player import up  # noqa: E402
from tests.test_rejoin import Clock, view_call  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

N = V.N
# MEASURED from the game's sound banks (emulator_out/swarm12/w10/scratch/sound_ends.py, 25 December 2026): the animal events
# WITHOUT "_Lp" in the name that play on for ever. sound.py refuses "_Lp" by name; these it would play, and nothing could stop them.
ENDLESS = {N + name for name in """Antelope_Vox_Combat_Idle Bat_Vox_Idle Bear_Albino_Vox_Passive_Idle Vox_Bear_Albino_Combat_Idle
    Bear_Vox_Passive_Idle Vox_Bear_Combat_Idle BigHorn_Vox_Combat_Idle Bison_Great_Vox_Combat_Idle Bison_Great_Vox_Passive_Idle
    Bison_Vox_Combat_Idle Bison_Vox_Passive_Idle Boar_Giant_Vox_Combat_Idle Boar_Giant_Vox_Passive_Idle Boar_Vox_Combat_Idle
    Boar_Vox_Passive_Idle Bobcat_Vox_Combat_Idle Bobcat_Vox_Passive_Idle Cougar_BlackPanther_Vox_Combat_Idle
    Cougar_BlackPanther_Vox_Passive_Idle Cougar_Vox_Combat_Idle Cougar_Vox_Passive_Idle Coyote_Vox_Combat_Idle
    Coyote_Vox_Passive_Idle Crow_Vox_Idle Eagle_Vox_Idle Elk_Cow_Vox_Combat_Idle Elk_Vox_Combat_Idle Elk_Vox_Standoff_Idle
    Fox_Vox_Passive_Idle Hawk_Vox_Idle Vox_Wolf_Combat_Idle Rabbit_Vox_Idle Raccoon_Vox_Idle Seagull_Vox_Idle
    Snake_Vox_Combat_Idle Snake_Vox_Passive_Idle Condor_Vox_Idle Vulture_Vox_Idle Wolf_Vox_Passive_Idle
    Wolf_Dire_Vox_Combat_Idle Wolf_Dire_Vox_Passive_Idle""".split()} | {
    "Play_FS_Horse_Slide", "Play_FS_Player_Slide_1P", "Play_FS_Player_Slide_3P", "Play_FS_Player_Slide_Ground_1P",
    "Play_FS_Player_Slide_Ground_3P", "Play_VO_Player_SwimDrowning_1P"}
CALM = {"ALTA_ANIMAL_FLEE": "0", "ALTA_ANIMAL_ATTACK": "0", "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0"}
HERD = ("horse+@900,-650,0|coyote_base+@1500,600,0|bison_base+@2000,-800,0|doe+@700,900,0|doe+@800,1000,0|doe+@900,900,0|"
        "wolf_tier1+@2500,300,0|bear_tier2+@3000,0,0")


class Heard:
    """Every sound.play of a game: (when, name, place, it went out)."""

    def __init__(self, g):
        self.g, self.all = g, []

    def __enter__(self):
        self.real = sound.play

        def play(world, name, place=None, after=0.0):
            went = self.real(world, name, place, after)
            self.all.append((world.clock, name, place, went))
            return went
        sound.play = play
        return self

    def __exit__(self, *_):
        sound.play = self.real

    def voices(self):
        return [row for row in self.all if row[1] and row[1].startswith(N) and row[3]]


def _thing(server, key, nth=0):
    return [t for t in server.world.things.values() if t.key == key][nth]


def _go(g, place):
    """The server puts him there, and the game says that it is there."""
    assert g.server.world.move_player(place), "he could not be moved"
    g.game.call(*view_call(*up(place)))
    g.play(seconds=0.5)
    assert math.dist(g.server.world.player.position, place) < 100.0, g.server.world.player.position


def _quiet(g):
    assert not [line for line in g.faults.lines if "VOICE" in line or "SOUND" in line or "Traceback" in line], g.faults.lines[-5:]


# --- without a server ---------------------------------------------------------------------------------------------------------
def test_no_endless_sound_is_named():
    """Nothing this file or the animals' table can play through a helper plays on for ever, and every name is the game's."""
    weapons.recorded(12)
    names, creatures = sound.table()["names"], sound.table()["creatures"]
    ours = set(V.NAMES) | {n for day, night in V.IDLE.values() for n in (*day, *night)} | set(V.ATTACK.values())
    ours |= {n for row in V.OF_HORSES.values() for n in row.values()}
    assert ours == set(V.NAMES) and len(V.NAMES) <= V.NUMBERS
    for name in sorted(ours | {n for row in creatures.values() for n in row.values()}):
        assert name in names and name not in ENDLESS and "_Lp" not in name, name
    assert set(V.SMALL.values()) <= ENDLESS and not set(V.SMALL.values()) & ours
    assert set(V.LOOP_OF.values()) <= ENDLESS, "the loops of the game's own script ARE endless: only script 195 may hold them"
    assert not set(V.LOOP_OF.values()) & ours
    assert set(V.BIRDS.values()) <= ENDLESS and not set(V.BIRDS.values()) & ours and not set(V.BIRDS) & set(V.LOOP_OF)
    for kin, of in V.KIN.items():
        assert kin not in creatures and creatures[of], kin


def switches() -> dict:
    """The start file without this file's own switches: since 25 December it sets ALTA_ANIMAL_VOICE itself (alert,attack,kin;
    runs of note 10), so "off" and "this word alone" are no longer the start file as it stands."""
    return {k: v for k, v in start_file().items() if not k.startswith("ALTA_ANIMAL_VOICE")}


def test_the_start_file_sets_what_was_run():
    mine = {k: v for k, v in start_file().items() if k.startswith("ALTA_ANIMAL_VOICE")}
    assert mine in ({}, {"ALTA_ANIMAL_VOICE": "alert,attack,kin"}), (mine, "another value than the one that was run: name its run here")
    with open(os.path.join(HERE, "switches", "playtest_switches.bat"), "rb") as f:
        lines = [line.strip() for line in f]
    assert b'set "ALTA_ANIMAL_VOICE_OWN=gone,birds,small"' in lines        # and the last of the switch files has the birds


def test_the_words_of_the_switches():
    assert V.chosen("") == V.chosen("0") == frozenset() and V.chosen("1") == V.chosen("all") == frozenset(V.PARTS)
    assert V.chosen("idle, kin") == {"idle", "kin"} and V.chosen("idle,loud") == {"idle"}
    assert V.own("") == V.own("0") == V.own("1") == V.own("on") == () and V.own("script") == ("script",)
    assert V.own("body") == ("script", "body") and V.own("LOOP") == ("script", "body", "loop")
    assert V.own("gone") == ("script", "body", "loop", "gone")
    assert V.own("gone,birds,small") == V.own("small , gone") == V.STEPS and V.own("birds") == V.own("birds,small") == ()
    assert V.more("gone,birds,small") == {"birds", "small"} and V.more("loop,birds") == {"birds"}
    assert V.more("gone") == V.more("birds") == V.more("body,birds") == V.more("") == frozenset()
    fam = lambda path: V.family_of({"dcr": f"/Game/x/{path}.{path}"})
    assert fam("DCR_AIAgent_DireWolf_Tier3") == "wolf" and fam("DCR_AIAgent_Bear_Albino_RareSpawn") == "albino"
    assert fam("DCR_PlayerHorse") == "horse" and fam("DCR_Mule") == "mule" and fam("DCR_AIAgent_Deer_Doe_Tier1") is None


def test_attack_and_kin():
    said = []
    real, sound.play = sound.play, lambda world, name, place=None, after=0.0: said.append(name) or True
    kept = dict(os.environ)
    os.environ.update({"ALTA_SOUNDS": "1", "ALTA_ANIMALS": "wander"})
    one = lambda key: SimpleNamespace(key=key, place=(0.0, 0.0, 0.0))
    try:
        for word in ("", "attack,kin"):
            os.environ["ALTA_ANIMAL_VOICE"] = word
            del said[:]
            wolf, boar = V.strike(None, one("wolf_tier1")), V.strike(None, one("boar_tier1"))
            sound.struck(None, one("horse"), "pistol_single_action", 0.3, False)
            sound.struck(None, one("mule"), "pistol_single_action", 0.3, True)
            sound.struck(None, one("bear_tier2"), "pistol_single_action", 0.3, True)
            sound.cry(None, one("bear_tier2"), "CombatStart")
            if not word:                                 # as it was: a horse cries like a man, the bear is mute
                assert not wolf and not boar and said == [
                    "AAE_Imp_Bullet_Medium_Unit", "Play_VO_Enemy_PainMedium", "AAE_Imp_Bullet_Medium_Unit", "Play_VO_NPC_Death_Short",
                    "Play_Foley_Player_BodyFall_3P", "AAE_Imp_Bullet_Medium_Unit", None, "AAE_Npc_Animal_BodyFall_Medium"], said
            else:
                assert wolf and not boar and said == [
                    N + "Vox_Wolf_Attack_Bark", "AAE_Imp_Bullet_Medium_Unit", N + "Horse_Vox_Pain", "AAE_Imp_Bullet_Medium_Unit",
                    N + "Mule_Vox_Death", "AAE_Npc_Animal_BodyFall_Medium", "AAE_Imp_Bullet_Medium_Unit", N + "Vox_Bear_Death",
                    "AAE_Npc_Animal_BodyFall_Medium", N + "Vox_Bear_Attack_Growl"], said
    finally:
        sound.play = real
        os.environ.clear()
        os.environ.update(kept)


def test_the_games_own_script():
    """ALTA_ANIMAL_VOICE_OWN, step by step: what an animal is sent with, that it can be written, and what dying changes."""
    from tests.test_solid import S, branch, scripts, spawn, told, world
    kept = dict(os.environ)
    try:
        world("1")
        shape = lambda insts: [(i["id"], i["script"], i["entry"], i["interfaces"], i["state"]["branch_value"],
                                 [(k, v if isinstance(v, (bool, int, float)) else type(v).__name__)
                                  for k, v in sorted((i["state"].get("var_values") or {}).items())]) for i in insts]
        was = {key: scripts(key) for key in ("bear_tier2", "doe", "horse", "crow", "bandit_bow")}
        size = {}
        for step in V.STEPS:
            os.environ[V.OWN] = step
            for key, before in was.items():
                now = scripts(key)
                if key in ("doe", "horse", "crow", "bandit_bow"):
                    assert shape(now) == shape(before), (step, key)    # no idle loop in its recipe, no mover, or no animal: as it was
                    assert not any(i["script"] == 195 for i in now), (step, key)
                    continue
                *old, voice = now
                assert [i["script"] for i in old] == [i["script"] for i in before] and voice["script"] == 195, key
                assert voice["id"] == old[-1]["id"] + 1 and voice["entry"] == 0 and voice["interfaces"] == old[0]["interfaces"]
                assert voice["state"]["branch_bits"] == 50 and voice["state"]["var_members"] == 18
                assert list(voice["state"]["var_values"]) == [V.OUT_OF_COMBAT_LOOP]
                assert voice["state"]["branch_value"] == (1 | V.LOOP_ON if step in ("loop", "gone") else 1), step
                root = old[0]["state"]["branch_value"] ^ before[0]["state"]["branch_value"]
                assert root == (0 if step == "script" else V.AGENT_HAS_VISUALS) and shape(old[1:]) == shape(before[1:]), step
            e, = S.build_entities([spawn("bear_tier2")], appear_frame=10)
            data = e.ds_data(10)
            size[step] = data.num_bits
            assert branch(told(data), 195) == (1 | V.LOOP_ON if step in ("loop", "gone") else 1) and e.ds_data(11) is None
            assert V.has_loop(e) == (step in ("loop", "gone"))
            e.animal.die(20)
            data = e.ds_data(20)                         # the message that makes the body walkable says it too
            assert branch(told(data), 274) == 1 << 6 and not V.has_loop(e), step
            if step == "gone":                           # the script itself is taken out, and nothing else
                left = [i["script"] for i in told(data)]
                assert left == [i["script"] for i in was["bear_tier2"]] and data.num_bits < size[step], left
            else:
                assert branch(told(data), 195) == 1, step
            assert e.ds_data(21) is None
        del os.environ[V.OWN]
        e, = S.build_entities([spawn("bear_tier2")], appear_frame=10)
        plain = e.ds_data(10).num_bits
        assert all(shape(scripts(key)) == shape(before) for key, before in was.items())
        number = V.loop_of(animals.creature_of(spawns.RECIPES["bear_tier2"]))
        assert number == weapons.asset_number(sound.table()["names"][N + "Bear_Vox_Passive_Idle"]) and number < 12281
        print(f"   a bear's scripts, sent once: {plain} bits; with script 195: {size}")
        assert plain < size["script"] == size["body"] == size["loop"] == size["gone"] < plain + 600
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_who_gets_the_games_own_script():
    """Every recipe the server knows, at the last step: the four-legged ones with an idle loop and a mover get script 195, and
    NO bird does. FOUND by the checker, 25 December: the birds were named as served and never were."""
    from ds.world import solid
    kept = dict(os.environ)
    os.environ.update({"ALTA_SOUNDS": "1", "ALTA_ANIMALS": "wander", "ALTA_SOLID": "1", V.OWN: "loop"})
    try:
        weapons.recorded(12)
        got, bare, birds = set(), set(), set()
        for key, recipe in spawns.RECIPES.items():
            creature = animals.creature_of(recipe)
            if creature is None:
                continue
            short = V._short(creature)
            scripts = [i["script"] for i in spawns.script_data(recipe)["instances"]]
            assert scripts.count(195) == (1 if short in V.LOOP_OF and solid.ANIMAL_MOVER in scripts else 0), (key, scripts)
            if 195 in scripts:
                assert V.loop_of(creature) is not None and scripts[-1] == 195, key
                got.add(short.removeprefix("DCR_AIAgent_").split("_")[0])
            elif short in V.LOOP_OF:
                bare.add(short.removeprefix("DCR_AIAgent_"))
            if short in V.BIRDS:
                assert solid.ANIMAL_MOVER not in scripts and V.loop_of(creature) is None, key      # the reason it is not served
                birds.add(short.removeprefix("DCR_AIAgent_").split("_")[0])
        assert got == {"Bear", "Bison", "Boar", "Bobcat", "Cougar", "Coyote", "DireWolf", "Fox", "Jaguar", "Wolf"}, sorted(got)
        assert birds == {"Bat", "Condor", "Crow", "Eagle", "Gull", "Hawk", "Vulture"}, sorted(birds)
        assert bare == {"DireWolf_Feral_RareSpawn"}, sorted(bare)        # its body is not in the game's dictionary: it is not drawn
        for word in ("the birds and the bat", "FOUR-LEGGED"):            # and the text of the switch says so
            assert word in V.__doc__
    finally:
        os.environ.clear()
        os.environ.update(kept)


def _voice(entity) -> int | None:
    """The bits of script 195 as the server holds them for this entity; None: it has none."""
    return next((i["state"]["branch_value"] for i in entity.ds_instances if i["script"] == 195), None)


def test_birds_and_small_ones_get_the_script():
    """The words "birds" and "small": who gets script 195 beside the four-legged, with which sound, and all of it can be written."""
    from tests.test_solid import S, branch, spawn, told, world
    kept = dict(os.environ)
    try:
        world("1")
        got = {}
        for words in ("gone", "gone,birds", "gone,small", "gone,birds,small"):
            os.environ[V.OWN] = words
            got[words] = {key for key, r in spawns.RECIPES.items() if animals.creature_of(r) is not None
                          and any(i["script"] == 195 for i in spawns.script_data(r)["instances"])}
        birds, small = got["gone,birds"] - got["gone"], got["gone,small"] - got["gone"]
        assert got["gone,birds,small"] == got["gone"] | birds | small and small == {"rabbit_base", "raccoon"}, small
        assert {V._short(animals.creature_of(spawns.RECIPES[k])) for k in birds} == set(V.BIRDS), birds
        for key in ("crow_stationary", "hawk_kettle", "gull_flock_member", "bat", "rabbit_base", "raccoon"):
            os.environ[V.OWN] = "gone"
            plain, = S.build_entities([spawn(key)], appear_frame=10)
            before = told(plain.ds_data(10))
            assert plain.throat is None if key not in small else plain.mover is not None, key
            os.environ[V.OWN] = "gone,birds,small"
            e, = S.build_entities([spawn(key)], appear_frame=10)
            now = told(e.ds_data(10))
            assert [i["script"] for i in now] == [i["script"] for i in before] + [195] and branch(now, 195) == 1 | V.LOOP_ON, key
            values = next(i for i in spawns.script_data(spawns.RECIPES[key])["instances"] if i["script"] == 195)["state"]["var_values"]
            name = {**V.BIRDS, **V.SMALL}[V._short(animals.creature_of(spawns.RECIPES[key]))]
            assert list(values) == [12] and values[12].netid == weapons.asset_number(sound.table()["names"][name]), key
            assert all(e.ds_data(n) is None for n in range(11, 40)) and V.has_loop(e), key
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_a_bird_falls_silent_when_it_flies_off_or_dies():
    """In the whole server: one that sits flies away and stops calling at once; a shot one loses the script; a message that did not
    arrive is said again; one that is taken away says nothing more. A rabbit that runs calls on, a dead one does not."""
    env = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "1", "ALTA_ANIMAL_ATTACK": "0", V.OWN: "gone,birds,small",
           "ALTA_SPAWNS": "crow_stationary+@9000,0,0|crow_stationary+@9000,900,0|gull_kettle+@9000,-3000,0|rabbit_base+@9000,2000,0"}
    with Started(**env) as g:
        s = g.server
        g.play(seconds=3)
        crow, shot = _thing(s, "crow_stationary"), _thing(s, "crow_stationary", 1)
        gull, rabbit = _thing(s, "gull_kettle"), _thing(s, "rabbit_base")
        on = 1 | V.LOOP_ON
        assert all(_voice(t.entity) == on for t in (crow, shot, gull, rabbit)), [hex(_voice(t.entity) or 0) for t in (crow, shot, gull, rabbit)]
        assert all(V.has_loop(t.entity) for t in (crow, shot, gull, rabbit))
        frame = lambda: s.world.producer.frame_index
        assert crow.entity.animal.take_off(frame())
        g.play(seconds=0.2)                              # it has not left the ground yet (0.33 s)
        assert _voice(crow.entity) == on & ~V.NOT_ALERT and _voice(shot.entity) == on
        g.play(seconds=6)
        assert _voice(crow.entity) == on & ~V.NOT_ALERT, "it flies: it does not begin again"
        assert crow.entity.ds_data(frame()) is None
        crow.entity.ds_lost(True)                        # that message was lost
        assert crow.entity.ds_data(frame() + 1) is not None
        for thing in (shot, gull, rabbit):
            if thing is rabbit:
                rabbit.entity.animal.mind = SimpleNamespace(phase="flee")
                g.play(seconds=0.5)
                assert _voice(rabbit.entity) == on, "READ AliveLoop: it goes on while it lives"
                rabbit.entity.animal.mind = None
            g.say(f"/kill {thing.number}", 1.0)
            assert _voice(thing.entity) is None and not V.has_loop(thing.entity), thing.key
        s.world.remove_thing(crow.number)
        g.play(seconds=1)
        assert crow.number not in s.world.things
        _quiet(g)


def test_a_full_message_makes_the_voice_wait():
    """Near a full settlement: a message without room for the bird's scripts goes out without them, and they come with a later one."""
    from ds.world import producer as P
    from tests.test_solid import S, branch, spawn, told, world
    kept = dict(os.environ)
    try:
        world("1", ALTA_SMALL_GAME="1")
        os.environ[V.OWN] = "gone,birds"
        prod = P.WorldStateProducer()
        e, = S.build_entities([spawn("crow_stationary")], appear_frame=1)
        prod.add_entity(e)
        for _ in range(8):
            still = prod.produce_frame_bits().num_bits   # its place and what is announced, no scripts
        tight = still + 900                              # its scripts are some 1250
        assert _voice(e) == 1 | V.LOOP_ON, (_voice(e), e.animal.pose(8), e.animal.flight, prod.frame_index, [i["script"] for i in e.ds_instances])
        assert e.animal.die(prod.frame_index)
        sizes = [prod.produce_frame_bits(max_bits=tight).num_bits for _ in range(3)]
        assert max(sizes) <= tight and _voice(e) is None, (sizes, _voice(e))
        big = prod.produce_frame_bits(max_bits=still + 6000).num_bits
        assert big > tight, (sizes, big)                  # now it was said
        assert prod.produce_frame_bits(max_bits=still + 6000).num_bits <= tight
    finally:
        os.environ.clear()
        os.environ.update(kept)


# --- the whole server -----------------------------------------------------------------------------------------------------------
def test_off_nothing_is_there():
    for name in V.NAMES:
        sound.MORE.pop(name, None)
    with Started(**{**switches(), **CALM, "ALTA_SPAWNS": HERD}) as g, Heard(g) as heard:
        s = g.server
        g.play(seconds=20)
        assert s.animal_voice is None and not set(V.NAMES) & set(sound.MORE) and not V.chosen() and not V.own()
        assert not heard.voices(), heard.voices()
        assert g.say("/voices").startswith("Animal voices are off (ALTA_ANIMAL_VOICE).")
        assert not V.strike(s.world, _thing(s, "wolf_tier1")) and not V.beast(animals.creature_of(spawns.RECIPES["horse"]))
        assert sound.of_creature(s.world, _thing(s, "bear_tier2"), "Death") is None
        assert not any(i["script"] == 195 for t in s.world.things.values() for i in getattr(getattr(t.entity, "mover", None), "instances", ()))
        _quiet(g)


def test_a_walk_among_them():
    """Key and command to result, the limits, a refusal, and what it costs."""
    from tests.test_sound import _Heard
    from tests.test_world_start import Records
    with _Heard() as sent, Records() as seen, Started(**{**switches(), **CALM, "ALTA_SPAWNS": HERD, "ALTA_ANIMAL_VOICE": "1"}) as g, \
            Heard(g) as heard:
        s, world = g.server, g.server.world
        g.play(seconds=3)
        g.game.call(*view_call(*up(world.player.position)))                  # the game says where it is: then it can be moved
        made = s.animal_voice
        assert made is not None and made.parts == set(V.PARTS) and sound.MORE[V.NAMES[0]] == V.FIRST_NUMBER
        said = g.say("/voices")
        assert said.startswith("Animal voices: idle, alert, attack, kin. Near you: 1 horse from 11 m") and "3 doe from" in said, said
        assert "Idle calls 0 by themselves and 0 asked for, alert calls 0" in said, said
        assert "rain, thunder, wind" in s.commands.answer("/voices"), said
        assert g.say("/voices loud") == "Not done: /voices or /voices now."
        # the command: THE nearest with a sound of its own, the horse; five typed at once are one call
        used = world.used_bits(wild=False)
        asked_at, was_due = world.clock, made.next_idle
        five = [s._command("/voices now") for _ in range(5)]
        assert five[0].startswith("Told: horse ") and all(line.startswith("Not done: one was asked") for line in five[1:]), five
        assert len(heard.voices()) == 1 and made.asked_told == 1 and made.idle_told == 0
        assert made.next_idle >= max(was_due, asked_at + V.IDLE_GAP[0]), "the next one by itself is a whole gap away"
        g.play(seconds=1.0)
        told = five[0]
        key = told.split()[1]
        name, place = heard.voices()[-1][1:3]
        thing = _thing(s, key)
        assert name in V.IDLE[V.family_of(animals.creature_of(spawns.RECIPES[key]))][0] and name not in ENDLESS
        assert math.dist(place, thing.place) < 250.0 and place[2] > thing.place[2], "at its mouth (it has walked on since)"
        actions, values, announced = sent.told[-1]       # the helper's own data went out with it (the form of sound.py, SEEN)
        number, need = sound.number_of(name)
        assert values[sound.SOUND].netid == number and (need is None or announced.get(number) == need)
        assert need is None or V.FIRST_NUMBER <= number < V.FIRST_NUMBER + V.NUMBERS
        helpers = sound.OF_WORLD + sound.OF_PLAYER
        assert world.used_bits(wild=False) - used in (0, helpers * world.THING_BITS), "only sound.py's helpers, once"
        # by itself: a minute among calm animals
        start, count = world.clock, len(heard.voices())
        g.play(seconds=75)
        calls = heard.voices()[count:]
        assert 3 <= len(calls) <= 75 / V.IDLE_GAP[0] and made.idle_told == len(calls), (len(calls), made.idle_told)
        assert made.asked_told == 1 and f"Idle calls {len(calls)} by themselves and 1 asked for" in g.say("/voices")
        times = [asked_at] + [t for t, *_ in calls]
        assert all(b - a >= V.IDLE_GAP[0] - 0.6 for a, b in zip(times, times[1:])), times
        idle = {n for day, night in V.IDLE.values() for n in (*day, *night)}
        assert all(n in idle and n not in ENDLESS for _, n, _, _ in calls), calls
        by = {}
        for t, n, place, _ in calls:                     # the same animal not twice within half a minute
            assert t - by.get(place[:2], -99.0) >= V.SAME_ANIMAL - 0.6, calls
            by[place[:2]] = t
        does = [_thing(s, "doe", n) for n in range(3)]
        assert not any(place[:2] == d.place[:2] for _, _, place, _ in calls for d in does), "a calm deer is silent, as in the game"
        # a herd notices him: one of them calls, the next a moment later, and nobody idles meanwhile
        for d in does:
            d.entity.animal.mind = SimpleNamespace(phase="calm")
        g.play(seconds=1.0)
        count, idles = len(heard.voices()), made.idle_told
        for d in does:
            d.entity.animal.mind.phase = "alert"
        g.play(seconds=0.9)
        assert [n for _, n, _, _ in heard.voices()[count:]] == [N + "Doe_Vox_Alert"], heard.voices()[count:]
        g.play(seconds=25)
        alerts = [n for _, n, _, _ in heard.voices()[count:]]
        assert alerts == [N + "Doe_Vox_Alert"] and made.alert_told == 1 and made.idle_told == idles, (alerts, made.idle_told, idles)
        for d in does:
            d.entity.animal.mind.phase = "calm"
        # a shot: quiet for a while; the dead do not call; at night the wolf may howl
        made.loud_at, made.next_idle = world.clock, world.clock
        g.play(seconds=V.QUIET - 1.0)
        assert made.idle_told == idles
        near = made.near(V.HEAR_ALERT)
        horse = _thing(s, "horse")
        assert horse in [t for t, _ in made.callers(near, world.clock + 99)]
        horse.health = 0.0
        assert horse not in [t for t, _ in made.callers(made.near(V.HEAR_ALERT), world.clock + 99)]
        wolf = _thing(s, "wolf_tier1")
        _go(g, (wolf.place[0] - 500, wolf.place[1], wolf.place[2]))
        assert {t.number: names for t, names in made.callers(made.near(V.HEAR_ALERT), world.clock + 99)}[wolf.number] == V.IDLE["wolf"][0]
        assert g.say("/time night").strip() and made.night()
        assert {t.number: names for t, names in made.callers(made.near(V.HEAR_ALERT), world.clock + 99)}[wolf.number] == V.IDLE["wolf"][1]
        # a refusal: nobody near
        _go(g, (wolf.place[0] + 60_000, wolf.place[1], wolf.place[2]))
        assert g.say("/voices now") == "Not done: no living animal with an idle sound that ends is within 45 m."
        assert "Near you: no animal" in g.say("/voices")
        _quiet(g)
        most = max(sum(b for b, _ in rec.values()) for _, rows in seen.by.values() for _, rec, _ in rows)
        ours = [rec[n][0] for _, rows in seen.by.values() for _, rec, _ in rows for n in rec
                if sound.FIRST_ENTITY <= n < sound.FIRST_ENTITY + helpers]
        print(f"   {len(calls)} idle calls in 75 s; a helper's record: {min(ours)} to {max(ours)} bits; the largest message: {most} bits; "
              f"room {world.room_bits}")


def test_the_games_own_script_in_the_whole_server():
    with Started(**{**switches(), **CALM, "ALTA_SPAWNS": HERD, "ALTA_ANIMAL_VOICE": "1", V.OWN: "loop"}) as g, Heard(g) as heard:
        s = g.server
        g.play(seconds=3)
        bear, coyote, horse = (_thing(s, key) for key in ("bear_tier2", "coyote_base", "horse"))
        assert V.has_loop(bear.entity) and V.has_loop(coyote.entity) and not V.has_loop(horse.entity)
        assert not V.has_loop(_thing(s, "doe").entity)
        made = s.animal_voice
        can = [t.key for t, _ in made.callers(made.near(V.HEAR_ALERT), s.world.clock + 99)]
        assert "coyote_base" not in can and "wolf_tier1" not in can and "horse" in can, can      # the game holds theirs on itself
        assert "the game's own script: loop" in g.say("/voices")
        assert g.say(f"/kill {bear.number}", 1.5)
        assert not V.has_loop(bear.entity) and V.has_loop(coyote.entity)
        g.play(seconds=3)
        assert not [n for _, n, _, _ in heard.voices() if n in ENDLESS]
        _quiet(g)


def test_an_alarmed_animal_stops_its_idle_voice():
    """READ state 33 of script 195: the loop is on only while the animal is not alert. One message at each change, none between."""
    from types import SimpleNamespace
    from tests.test_solid import S, branch, spawn, told, world
    kept = dict(os.environ)
    try:
        world("1")
        os.environ[V.OWN] = "loop"
        e, = S.build_entities([spawn("bear_tier2")], appear_frame=10)
        assert branch(told(e.ds_data(10)), 195) == 1 | V.LOOP_ON
        full = e.ds_data(10).num_bits
        assert all(e.ds_data(n) is None for n in range(11, 40)), "calm: nothing is sent"
        e.animal.mind = mind = SimpleNamespace(phase="calm")
        assert e.ds_data(40) is None
        for phase, frame in (("alert", 50), ("chase", 60), ("strike", 70), ("return", 80)):
            mind.phase = phase
            data = e.ds_data(frame)
            if phase == "alert":
                assert branch(told(data), 195) == (1 | V.LOOP_ON) & ~V.NOT_ALERT and data.num_bits == full
                assert branch(told(data), 274) & 1 << 11, "it is as solid as it was"
                assert e.ds_data(50) is not None and e.ds_data(51) is None, "said again only in its own frame"
                e.ds_lost(True)                      # that message was lost: it is said again
                assert branch(told(e.ds_data(52)), 195) == (1 | V.LOOP_ON) & ~V.NOT_ALERT and e.ds_data(53) is None
            else:
                assert data is None, phase
        mind.phase = "calm"
        assert all(e.ds_data(n) is None for n in range(81, 80 + V.CALM_AGAIN)), "calm for a moment only"
        mind.phase = "alert"
        assert e.ds_data(80 + V.CALM_AGAIN) is None
        mind.phase = "calm"
        at = 80 + 2 * V.CALM_AGAIN
        assert e.ds_data(at - 1) is None and branch(told(e.ds_data(at)), 195) == 1 | V.LOOP_ON and e.ds_data(at + 1) is None
        mind.phase = "alert"
        assert e.ds_data(at + 5) is not None
        e.animal.die(at + 9)                         # it dies alarmed: silent, and it stays so
        assert branch(told(e.ds_data(at + 9)), 195) == 1
        mind.phase = "calm"
        assert all(e.ds_data(n) is None for n in range(at + 10, at + 20 + V.CALM_AGAIN))
        for step in ("", "body"):                    # nothing of it without the loop
            os.environ[V.OWN] = step
            e, = S.build_entities([spawn("bear_tier2")], appear_frame=10)
            assert e.ds_data(10) is not None
            e.animal.mind = SimpleNamespace(phase="alert")
            assert all(e.ds_data(n) is None for n in range(11, 60)), step
    finally:
        os.environ.clear()
        os.environ.update(kept)


def test_a_wolf_wakes_and_calms_in_the_whole_server():
    """It notices the player by itself, its idle voice stops, and comes back when it is calm again."""
    env = {**switches(), "ALTA_WILDLIFE": "0", "ALTA_ZONES": "0", "ALTA_SMALL_GAME": "0", "ALTA_SPAWNS": VISIT, "ALTA_ANIMAL_VOICE": "0",
           V.OWN: "loop"}
    with Started(**env) as g:
        s = g.server
        wolf = _thing(s, "wolf_tier1")
        g.play(seconds=3)
        from tests.test_move_player import up
        from tests.test_rejoin import view_call
        g.game.call(*view_call(*up(s.world.player.position)))     # the game says where it is: the animals know it then
        on = lambda: next(i["state"]["branch_value"] for i in wolf.entity.mover.instances if i["script"] == 195) & V.NOT_ALERT
        assert on()
        for _ in range(40):
            g.play(seconds=0.5)
            if not on():
                break
        assert not on() and wolf.entity.animal.mind.phase != "calm", "it never noticed the player"
        g.say("/freezeai")
        wolf.entity.animal.mind.forget()
        wolf.entity.animal.mind.phase = "calm"
        g.play(seconds=1)
        assert not on()
        g.play(seconds=4)
        assert on()
        _quiet(g)


def test_saved_loaded_and_joined_again():
    """Nothing of it is kept and nothing has to be: it begins again with every join, once, also in a kept world after a restart."""
    from tests.test_world_start import KEPT, One
    env = {"ALTA_SOUNDS": "1", "ALTA_ANIMALS": "wander", "ALTA_ANIMAL_VOICE": "1", "ALTA_SOLID": "1",
           "ALTA_SPAWNS": "vendor_outpost+@650,450,0|horse+@900,-650,0|coyote_base+@1500,600,0"}
    for name, more in (("animal_voice_new", {}), ("animal_voice_kept", KEPT)):
        looks = []
        real, V.Voices.look = V.Voices.look, lambda self: looks.append((self, self.world.clock)) or real(self)
        try:
            with Clock() as clock:
                v = One(name, clock, **env, **more)
                v.join(seconds=3.0)
                first = v.s.animal_voice
                assert v.s._command("/voices now").startswith("Told: "), v.s._command("/voices")
                v.play(None, 1.0)
                assert first.asked_told == 1 and first.idle_told == 0
                v.leave()
                v.join(place=False, seconds=3.0)             # the same server, the next game
                second = v.s.animal_voice
                assert second is not first and second.idle_told == second.asked_told == 0
                del looks[:]
                v.play(None, 2.0)
                assert {id(who) for who, _ in looks} == {id(second)} and 3 <= len(looks) <= 5, len(looks)
                assert v.s._command("/voices now").startswith("Told: ")
                v.play(None, 1.0)
                v.s._command("/save")
                v.leave()
            assert "voice" not in open(v.path, encoding="utf-8").read().lower()
            with Clock() as clock:                           # the server stops and starts with its file
                v = One(name, clock, **env, **more)
                v.join(place=False, seconds=3.0)
                assert v.s.animal_voice is not None and v.s.animal_voice.idle_told == v.s.animal_voice.asked_told == 0
                assert v.s._command("/voices now").startswith("Told: "), v.s._command("/voices")
                v.play(None, 1.0)
                assert sound.MORE[V.NAMES[-1]] == V.FIRST_NUMBER + len(V.NAMES) - 1
                v.leave()
        finally:
            V.Voices.look = real
            for n in range(V.FIRST_NUMBER, V.FIRST_NUMBER + V.NUMBERS):
                producer.ANNOUNCED.pop(n, None)


def test_one_listener_however_many_joins():
    """FOUND by the checker, 25 December: in a kept world the Combat lives on, and every join hung one more listener on it."""
    from tests.test_world_start import KEPT, One
    env = {"ALTA_SOUNDS": "1", "ALTA_ANIMALS": "wander", "ALTA_ANIMAL_VOICE": "1", "ALTA_SOLID": "1", "ALTA_COMBAT": "1",
           "ALTA_COMBAT_ANIMALS": "1", "ALTA_SPAWNS": "vendor_outpost+@650,450,0|horse+@900,-650,0|coyote_base+@1500,600,0"}
    for name, more in (("animal_voice_ears_new", {}), ("animal_voice_ears_kept", KEPT)):
        try:
            with Clock() as clock:
                v = One(name, clock, **env, **more)
                seen, combats = [], []
                for n in range(4):
                    v.join(seconds=3.0) if n == 0 else v.join(place=False, seconds=3.0)
                    combat, made = v.s.combat, v.s.animal_voice
                    seen.append(made)
                    combats.append(combat)
                    ours = [cb for cb in combat._alarms if getattr(cb, "__module__", "") == V.__name__
                            or isinstance(getattr(cb, "__self__", None), V.Voices)]
                    assert len(ours) == 1, (name, n + 1, len(ours), len(combat._alarms))
                    for old in seen:
                        old.loud_at = -99.0
                    combat._alarm("shot", v.s.world.player.position, None)       # as every shot and hit does
                    assert made.loud_at == v.s.world.clock, "the newest join hears it"
                    assert all(old.loud_at == -99.0 for old in seen[:-1]), "and none of those before"
                    made.next_idle = v.s.world.clock                             # one is due, and the shot keeps it back
                    v.play(None, 1.5)
                    assert made.idle_told == 0
                    v.leave()
                assert len(set(map(id, seen))) == 4
                if more:
                    assert len(set(map(id, combats))) == 1, "a kept world: the same Combat all along"
        finally:
            for n in range(V.FIRST_NUMBER, V.FIRST_NUMBER + V.NUMBERS):
                producer.ANNOUNCED.pop(n, None)


def test_the_first_hidden_run_reads_the_same_every_time():
    """FOUND by the checker, 25 December: the answer of /voices counted the calls that come by themselves together with those
    asked for, so the count the hidden run looks for depended on which animals stood near. The steps of that run, with calls
    by themselves made due in between."""
    with Started(**{**switches(), "ALTA_ANIMAL_VOICE": "1"}) as g, Heard(g) as heard:
        s = g.server
        g.play(seconds=3)
        g.game.call(*view_call(*up(s.world.player.position)))
        made = s.animal_voice
        made.next_idle = s.world.clock                                           # one by itself while the game loads
        g.play(seconds=5)
        assert "There is now 1 horse" in g.say("/spawn horse@500,0", 1.0)
        first = g.say("/voices now", 1.0)
        made.next_idle, made.loud_at = s.world.clock, -99.0                      # and one between the two that are asked for
        g.play(seconds=2.0)
        second = g.say("/voices now", 1.0)
        said = g.say("/voices", 1.0)
        assert first.startswith("Told: horse ") and second.startswith("Told: horse "), (first, second)
        assert first.split(":")[0:2] == second.split(":")[0:2], "the same horse both times: THE nearest"
        assert " and 2 asked for, alert calls " in said and made.asked_told == 2, said
        assert made.idle_told >= 1, "no call came by itself: this run showed nothing"
        assert f"Idle calls {made.idle_told} by themselves" in said and made.idle_told + 2 == len(
            [n for _, n, _, _ in heard.voices() if n in {x for day, night in V.IDLE.values() for x in (*day, *night)}]), said
        _quiet(g)


def test_switch_off_same_bytes_as_base():
    """With both switches off every datagram of a visit is the same as in the tree the copies began from."""
    if not os.path.isdir(os.path.join(BASE, "ds")):
        print("   (no emulator_out/swarm12/base here: not compared)")
        return
    out = {}
    for tree in (BASE, HERE):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ALTA_")}
        env.update(PYTHONPATH=tree, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        got = subprocess.run([sys.executable, os.path.abspath(__file__), "--bytes", "--tree", tree], cwd=tree, env=env,
                             capture_output=True, text=True, timeout=100)
        out[tree] = [line for line in got.stdout.splitlines() if line.startswith(("BYTES", "FACTS"))]
        assert len(out[tree]) == 4, (tree, got.stdout[-600:], got.stderr[-1200:])
    assert out[BASE] == out[HERE], json.dumps(out, indent=1)
    facts = dict(zip(out[HERE][-1].replace(",", "").split()[1::2], map(int, out[HERE][-1].replace(",", "").split()[2::2])))
    assert facts["strikes"] >= 1 and facts["sounds"] >= 4, facts          # the edited lines of predators.py and sound.py were walked
    assert facts["hurt"] == 3, facts                                      # each of the three was hit and lived: the "Pain" branch too
    print("   the same in both trees: " + "; ".join(line.split(" ", 1)[1] for line in out[HERE]))


if __name__ == "__main__":
    logging.getLogger("ds").setLevel(logging.ERROR)
    asked = [a for a in sys.argv[1:] if a.startswith("test_")]
    for name, test in list(globals().items()):
        if name.startswith("test_") and (not asked or name in asked):
            test()
            print("ok", name)
