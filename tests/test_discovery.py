"""The banner "DISCOVERED" and its sound (ds/world/discovery.py, ALTA_DISCOVER). Offline: no game.
Standalone: PYTHONPATH=. .venv/Scripts/python tests/test_discovery.py"""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import discovery as D, events, hud_track, outposts, producer, script_state, sim, spawns, zones  # noqa: E402
from tests.support import shape  # noqa: E402

START = spawns.COAST_SPAWN
NAMES = (D.SWITCH, "ALTA_OUTPOSTS", "ALTA_HUD_TRACK", "ALTA_MAP", "ALTA_MAP_ZOOM", "ALTA_OUTPOST_MARKS")
BODY = "12:c,225:0800000000000000,279:1000000000000000,34:50,9:0,365:0"
HERE = START[:2]


class switches:
    def __init__(self, what=None, **more):
        self.now = {"ALTA_OUTPOSTS": "1", **({D.SWITCH: what} if what else {}), **more}

    def __enter__(self):
        self.before = {k: os.environ.pop(k, None) for k in NAMES}
        os.environ.update(self.now)
        self.kept = dict(producer.ANNOUNCED)
        producer.ANNOUNCED.clear(), D._texts.clear(), events.forget()
        D._now = None

    def __exit__(self, *_):
        D._now = None
        D._texts.clear(), events.forget(), producer.ANNOUNCED.clear()
        producer.ANNOUNCED.update(self.kept)
        for k, v in self.before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def join(saved=None, fade=None):
    """(server, outposts, discovery, chat lines, sounds told) as ds/server.py has them after a join."""
    lines, sounds = [], []
    known = outposts.make(START, lines.append)
    world = SimpleNamespace(producer=producer.WorldStateProducer(), things={}, room_bits=None, clock=0.0, outposts=known, start=START,
                            player=SimpleNamespace(position=START, entity_id=3), life=SimpleNamespace(managers=[known]), THING_BITS=730)
    known.world = world
    world.used_bits = lambda wild=True: 0
    world.at = lambda when, do: None
    if saved:
        known.restore(saved)
    hud = SimpleNamespace(version=0)
    hud._changed = lambda: setattr(hud, "version", hud.version + 1)
    server = SimpleNamespace(world=world, panels=hud, body_entity_id=3, join_fade=fade)
    made = D.joined(server)
    if made is not None:
        made._play = sounds.append
    return server, known, made, lines, sounds


def walk(server, x, y, seconds=0.25):
    world = server.world
    world.player.position = (x, y, 0.0)
    for _ in range(round(seconds * 4)):
        world.clock += 0.25
        for m in list(world.life.managers):
            m.step(world.clock, x, y)


def written(netid):
    """The script's state as the hook gives it, and how many bits it takes in a message."""
    state = D.live_state(netid, shape(netid)) or shape(netid)
    bits = spawns.encode_ds_data([{"id": 1, "script": netid, "state": state}], producer.DS_SYNC_SIMULATED, 0).num_bits
    return state, bits


def test_off():
    with switches():
        server, known, made, lines, _ = join()
        assert made is None and D.body_scripts(BODY) == BODY and D.live_state(D.PLACES, shape(D.PLACES)) is None
        assert D.place_here(server.world, *HERE) is None
        assert any(p.name.startswith("Barn of Stockton") for p in known.places)
        barn = next(p for p in known.places if p.name.startswith("Barn of Stockton"))
        walk(server, *barn.at[:2])
        assert any("Barn of Stockton" in line for line in lines) and not producer.ANNOUNCED


def test_a_name_with_an_accent():
    from ds.unreal.bitio import BitReader, BitWriter
    names = {13750: "Presidio del Pac\u00edfico", 13751: "Barn", 13752: "\u4e2d"}
    w = BitWriter()
    producer.write_announced(w, names)
    assert producer.read_announced(BitReader(w.getvalue() if hasattr(w, "getvalue") else w.to_bytes())) == names
    assert producer._wide_letter(0xED) == b"\x81\x6d"


def test_layouts_and_scripts():
    with switches("1"):
        assert D.fits("place") == "" and D.fits("zone") == ""
        assert D.body_scripts(BODY) == BODY + ",1179,857"
        assert D.body_scripts(BODY + ",1179:3") == BODY + ",1179:3,857"


def test_names():
    with switches("names"):
        _, known, *_ = join()
        again = outposts.make(START)
        assert [p.name for p in known.places] == [p.name for p in again.places]                  # the same at every start
        points = [p for p in known.places if p.what == "poi"]
        assert {p.key for p in points}                                                          # keys as before: the save stays good
        assert next(p for p in points if p.kind == "Prison").name == "Dread Rock"
        assert next(p for p in points if p.kind == "Presidio").name == "Presidio del Pac\u00edfico"
        assert all("{" not in p.name and "Barn" in p.name for p in points if p.kind == "Barn")
        print("   ", [p.name for p in points][:12])


def two(known):
    a = next(p for p in known.places if p.kind == "Outpost_Weapons" and p.at[0] == -194000.0)
    b = next(p for p in known.places if p.kind == "Prison")
    return a, b


def test_once_in_turn_and_never_again():
    with switches("1"):
        server, known, made, lines, sounds = join()
        a, b = two(known)
        walk(server, *a.at[:2], 3)
        first = made.banner
        assert first is not None and producer.ANNOUNCED
        seen, names = [], []
        for _ in range(60):
            walk(server, *a.at[:2], 1)
            if made.banner and (not seen or made.banner is not seen[-1]):
                seen.append(made.banner)
                names.append([D.text_of(n) for n in made.numbers()])
                state, bits = written(D.PLACES if made.banner[0] == "place" else D.ZONES)
                want = D.PLACE_BITS if made.banner[0] == "place" else D.ZONE_BITS
                assert state["branch_value"] & want == want
                other, _ = written(D.ZONES if made.banner[0] == "place" else D.PLACES)
                assert not other["branch_value"] & (D.ZONE_BITS if made.banner[0] == "place" else D.PLACE_BITS)
                print("   ", made.banner, names[-1], bits, "bits")
        assert [a.name] in names and len(names) == len({tuple(n) for n in names}) == len(sounds)
        assert D.PLACE_SOUND in sounds and made.banner is None and not made.queue
        written(D.PLACES)
        assert not [n for n in producer.ANNOUNCED if 13750 <= n < 13800]                          # nothing stays in the messages
        assert not any(a.name in line and line.startswith("Discovered") for line in lines)       # the banner says it, not the chat
        count = made.shown
        walk(server, *a.at[:2], 20)
        assert made.shown == count                                                               # a later look: nothing
        walk(server, *b.at[:2], 30)
        assert made.shown > count and "Dread Rock" in D._texts
        saved = known.state()
    with switches("1"):                                                                         # the server was started again
        server, known, made, lines, sounds = join(saved)
        walk(server, *b.at[:2], 20)
        assert made.shown == 0 and not sounds


def test_a_town_is_found_at_its_edge():
    with switches():
        prison = next(p for p in outposts.make(START).places if p.kind == "Prison")
        assert prison.reach == 3000.0
    with switches("1"):
        server, known, made, _, _ = join()
        prison = next(p for p in known.places if p.kind == "Prison")
        assert prison.reach == 13489.0
        x, y = prison.at[:2]
        assert D.place_here(server.world, x + 10000, y)[0] == "Dread Rock"
        assert (D.place_here(server.world, x + 11000, y) or ("",))[0] != "Dread Rock"
        walk(server, x + 13000, y)
        assert prison.key in known.found["poi"]


def test_region_at_a_border():
    with switches("zone"):
        server, known, made, _, sounds = join()
        a, b = two(known)[0], next(p for p in known.places if p.kind == "Outpost_Woodworking" and p.at[0] == -313200.0)
        known.found["area"] = list(known.areas.areas)                                            # every area is known
        walk(server, *a.at[:2], 5)
        assert made.shown == 0
        walk(server, *b.at[:2], 5)
        here, there = known.areas.areas[known.areas.at(*a.at[:2])]["region"], known.areas.areas[known.areas.at(*b.at[:2])]["region"]
        assert here != there and made.shown == 1 and made.banner[4] is False and sounds == [D.REGION_SOUND], (here, there, made.banner)
        state, _ = written(D.ZONES)
        assert D.ZONE_NAME in state["var_values"] and D.SUB_ZONE_NAME not in state["var_values"]


def test_waits_for_the_picture():
    with switches("1"):
        fade = SimpleNamespace(open=False)
        server, _, made, _, _ = join(fade=fade)
        walk(server, *HERE, 10)
        assert made.banner is None and made.queue
        fade.open = True
        walk(server, *HERE, 1)
        assert made.banner is None
        walk(server, *HERE, 3)
        assert made.banner is not None


def test_sound_helper():
    with switches("sound,place"):
        server, known, made, _, _ = join()
        made._make_sound()
        assert made.gun is not None and made.gun.actions.shot == (0,)
        del made._play
        producer_frames = server.world.producer
        for f in range(1, 40):
            producer_frames.produce_frame_bits(f, max_bits=120000)
        made._play(D.PLACE_SOUND)
        assert made._told is None and made.gun.values[D.SOUND]
        for n, name in enumerate(D.SOUNDS):
            made._play(name)
            assert made._told == D.SOUND_NUMBER + n and [x for x in producer.ANNOUNCED if x >= D.SOUND_NUMBER] == [made._told]
            producer_frames.produce_frame_bits(40 + n, max_bits=120000)
        assert not producer_frames.failures


def test_nothing_is_left_in_the_messages():
    with switches("1"):                                                                         # a rejoin after a region's sound
        server, _, made, _, _ = join()
        del made._play
        made._make_sound()
        for f in range(1, 40):
            server.world.producer.produce_frame_bits(f, max_bits=120000)
        made._play(D.REGION_SOUND)
        assert D.SOUND_NUMBER in producer.ANNOUNCED
        server.world.producer = producer.WorldStateProducer()
        again = D.joined(server)
        assert D.SOUND_NUMBER not in producer.ANNOUNCED and again.gun is None
        again._make_sound()                                                                      # and it is made again
        for f in range(1, 40):
            server.world.producer.produce_frame_bits(f, max_bits=120000)
        again._play(D.REGION_SOUND)
        assert again._told == D.SOUND_NUMBER and D.SOUND_NUMBER in producer.ANNOUNCED
    with switches("names", ALTA_HUD_TRACK="area"):                                              # the line alone, no banner scripts
        server, known, _, _, _ = join()
        track = hud_track.joined(server)
        for place in [p for p in known.places if p.kind == "Barn"][:6]:
            walk(server, *place.at[:2], 1)
            track.step()
            walk(server, *place.at[:2], 1)
        assert len(D._texts) > 1 and [n for n in producer.ANNOUNCED if 13750 <= n < 13790] == [track.numbers[1]]
        hud_track._now = None


def test_line_at_the_top():
    with switches("1", ALTA_HUD_TRACK="area"):
        server, known, made, _, _ = join()
        track = hud_track.joined(server)
        a, _ = two(known)
        x, y = a.at[:2]
        server.world.player.position = (x, y, 0.0)
        track.step()
        assert track.area[1] == a.name and track.numbers[1] == D._texts[a.name]
        state = track.location_state(shape(713))
        assert state["var_values"][hud_track.SUB_ZONE_NAME] and state["var_values"][hud_track.ZONE_NAME]
        bits = spawns.encode_ds_data([{"id": 1, "script": 713, "state": state}], producer.DS_SYNC_SIMULATED, 0).num_bits
        D._forget()
        assert D._texts[a.name] in producer.ANNOUNCED                                            # the line still names it
        server.world.player.position = (x + a.reach + 100, y, 0.0)
        track.step()
        assert track.area[1] and track.area[1] != a.name
        hud_track._now = None


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            print(name)
            test()
    print("all passed")
