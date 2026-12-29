"""The player made at join and the body sent to the game are one player: same health, position and entity."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.server import DSProtocol
from ds.unreal import control
from ds.unreal.bitio import BitReader
from tests.test_join_world import FakeTransport, _hello_bits, _login_bits, _join_bits

ADDR = ("127.0.0.1", 50002)


def join(p=None, addr=ADDR):
    if p is None:
        p = DSProtocol(log_level="off")
        p.transport = FakeTransport()
        p.codec.framing.aesgcm_loaded = False
    sess = control.Session(addr)
    for bits in (_hello_bits(), _login_bits(), _join_bits()):
        p._drive_control(sess, addr, BitReader(*bits))
    p._start_world_heartbeat(addr)
    return p


def test_the_body_sent_is_the_worlds_player():
    p = join()
    prod = p.world_ready[ADDR][1]
    assert p.world.player is prod.entities[p.body_entity_id] and p.world.producer is prod
    assert p.world.player.bucket_mask and p.world.player.ds_data
    assert p.health is p.world.health is p.world.vitals.health
    assert p.world.player.position == p.body_location


def test_damage_in_the_world_is_sent_to_the_game():
    p = join()
    body = p.world_ready[ADDR][1].entities[p.body_entity_id]
    assert body.ds_data(900) is None                # nothing new
    p.world.apply_damage(30.0)
    assert body.ds_data(901) is not None and body.ds_data(902) is None
    assert p.health.current == p.world.vitals.hp == 70.0


def test_the_player_follows_the_game():
    p = join()
    x, y, z = p.body_location
    p.world.player_moved((0.0, 0.0, 0.0))
    assert p.world.player.position == p.body_location
    p.world.player_moved((x + 100, y, z))
    assert p.world.player.position == (x + 100, y, z)


def test_a_second_join_starts_afresh():
    p = join()
    p.world.apply_damage(60.0)
    p.body_tracker.linked_frame, p.body_tracker.camera = 500, (1.0, 2.0, 3.0)
    second = ("127.0.0.1", 50003)
    join(p, second)
    assert p.health.current == 100.0 and p.body_tracker.linked_frame is None and p.body_tracker.camera is None
    assert p.world.player is p.world_ready[second][1].entities[p.body_entity_id]
    assert not p.world.things


for name, fn in list(globals().items()):
    if name.startswith("test_") and callable(fn):
        fn()
        print("ok", name)
