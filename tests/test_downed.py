"""At 0 health: bleeding out, giving up, dead, up again."""
import os

from ds.world import downed as D, producer

os.environ["ALTA_DOWNED_BODY"] = "crawl"             # no ragdoll that lies for a while, but where a test asks for it

def make():
    return D.Downed(60.0, 2.0, 5.0, clock=lambda: 0.0)


def test_bleeding_out_ends_in_dead_and_then_up():
    d = make()
    assert d.phase == D.UP and not d.tick(1000.0)
    d.fall(10.0)
    assert d.phase == D.BLEEDING and d.version == 1
    d.fall(20.0)                                     # a second hit does not start the bar again
    assert d.since == 10.0 and d.version == 1
    assert not d.tick(69.9) and d.phase == D.BLEEDING
    assert not d.tick(70.0) and d.phase == D.DEAD and d.version == 2
    assert not d.tick(74.9)
    assert d.tick(75.0) and d.phase == D.UP and d.version == 3
    assert not d.tick(76.0)                          # only once


def test_give_up_has_to_be_held():
    d = make()
    d.fall(0.0)
    d.feed_input({D.GIVE_UP}, 1.0)                   # still down from before the fall: does not count
    assert d.held_from is None
    d.feed_input(set(), 1.5)
    d.feed_input({D.GIVE_UP}, 2.0)
    d.feed_input({D.GIVE_UP}, 3.0)
    assert d.held_from == 2.0 and d.version == 2
    d.feed_input(set(), 3.5)                         # let go too early
    d.tick(4.5)
    assert d.phase == D.BLEEDING and d.held_from is None and d.version == 3
    d.feed_input({D.GIVE_UP}, 5.0)
    d.tick(6.9)
    assert d.phase == D.BLEEDING
    d.tick(7.0)
    assert d.phase == D.DEAD


def test_healed_while_down():
    d = make()
    d.fall(0.0)
    d.stand()
    assert d.phase == D.UP and not d.tick(500.0)
    version = d.version
    d.stand()
    assert d.version == version
    d.feed_input({D.GIVE_UP}, 1.0)                   # standing: the key is for other things
    assert d.version == version


def test_health_and_the_phases_go_together():
    import os
    from ds.world import health as H
    assert H.PlayerHealth().downed is None           # off unless asked for
    os.environ["ALTA_DOWNED"] = "1"
    try:
        p = H.PlayerHealth()
    finally:
        del os.environ["ALTA_DOWNED"]
    here = (1.0, 1.0, 1.0)
    p.damage(150, "test", now=0.0)
    assert p.current == 0 and p.downed.phase == D.BLEEDING and p.version == 1 and p.deaths == 1
    p.feed_location(here, 20.0)                      # not back after 5 seconds
    assert p.current == 0 and p.version == 1
    p.feed_input({D.GIVE_UP}, 21.0)
    p.feed_input(set(), 21.2)
    p.feed_input({D.GIVE_UP}, 22.0)
    assert p.version == 2                            # the game is told when the key goes down
    p.feed_location(here, 22.0 + H.GIVE_UP_SECONDS)
    assert p.downed.phase == D.DEAD and p.current == 0 and p.version == 3
    p.feed_location(here, 22.0 + H.GIVE_UP_SECONDS + H.DEAD_SECONDS)
    assert p.downed.phase == D.UP and p.current == 100 and p.version == 4
    p.damage(100, "test", now=100.0)
    p.restore()                                      # the commands /heal and /respawn
    assert p.downed.phase == D.UP and p.current == 100


def test_no_shooting_while_down():
    """The way the server does it: the keys do not reach the hands, and the weapon works again afterwards."""
    from ds.world import health as H, weapons as W
    now = [100.0]
    gun = next(k for k, w in W.WEAPONS.items() if w.rounds and 1 in w.slots)
    shots = []
    anim = W.WeaponAnimation({1: gun}, clock=lambda: now[0])
    anim.on_shot = lambda *a: shots.append(a)
    p = H.PlayerHealth()
    p.downed = D.Downed(60.0, 2.0, 5.0, clock=lambda: now[0])

    def pull():
        for buttons in ({W.FIRE}, set()):
            anim.feed_input(() if p.down else buttons, 0, 0)
            now[0] += 3.0
    now[0] += 5.0
    anim.tick()
    pull()
    assert len(shots) == 1 and not p.down
    p.damage(100, "test", now=now[0])
    assert p.down
    pull()
    assert len(shots) == 1
    p.restore()
    pull()
    assert len(shots) == 2 and not p.down


def test_a_new_number_is_announced_in_every_message():
    """The bits as the game's reader 1483cecb0 takes them."""
    from ds.unreal.bitio import BitReader, BitWriter
    w = BitWriter()
    producer.write_announced(w, {})
    assert w.num_bits == 1                           # as it was before: one 0
    w = BitWriter()
    producer.write_announced(w, {12300: 0x66EE353F03326DFA})
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1                         # there is an entry
    assert [r.read_bit(), r.read_bit()] == [1, 0] and r.read_bits(16) == 12300
    assert r.read_bit() == 1                         # an asset id
    assert r.read_bits(32) == 0x03326DFA and r.read_bits(32) == 0x66EE353F
    assert r.read_bit() == 0                         # no more
    r = BitReader(w.to_bytes(), w.num_bits)
    assert producer.read_announced(r) == {12300: 0x66EE353F03326DFA}


def test_a_self_moving_value_is_written_as_the_game_reads_it():
    """It goes out once and the game counts on by itself; it only fits a variable of 16 bytes."""
    from ds.world.chaser import Chaser
    from ds.world.script_state import fitting_values
    bar = Chaser.towards(1000, 60.0, 1.0, 0.0)
    assert bar.value(1000) == 60.0 and abs(bar.value(1625) - 50.0) < 1e-6 and bar.at_target(1000 + 3750)
    state = {"var_values": {0: bar, 1: bar}, "var_kinds": [(16, "14d394fa0"), (24, "14d394fa0")]}
    assert fitting_values(state, "test") == {0: bar}


def test_numbers_of_our_own_are_found():
    from ds.world import sim
    assert sim.asset_of(12300) is None
    producer.ANNOUNCED[12300] = 7
    try:
        assert sim.asset_of(12300) == 7
    finally:
        producer.ANNOUNCED.clear()


def test_the_message_with_an_announcement_reads_back():
    prod = producer.WorldStateProducer()
    plain = producer.decode_message(prod.produce_frame(5))
    producer.ANNOUNCED[12300] = 0x66EE353F03326DFA
    try:
        told = producer.decode_message(prod.produce_frame(6))
    finally:
        producer.ANNOUNCED.clear()
    assert len(plain.bodies) == len(told.bodies) == 1


def test_a_new_word_is_announced():
    """The word branch of 1483cecb0, and 142a7e910 for the letters."""
    from ds.unreal.bitio import BitReader, BitWriter
    w = BitWriter()
    producer.write_announced(w, {12300: 0x66EE353F03326DFA, 12302: "Crawl"})
    r = BitReader(w.to_bytes(), w.num_bits)
    for _ in range(1 + 2 + 16 + 1 + 64):
        r.read_bit()
    assert r.read_bit() == 1 and [r.read_bit(), r.read_bit()] == [1, 0] and r.read_bits(16) == 12302
    assert [r.read_bit(), r.read_bit(), r.read_bit()] == [0, 1, 0]       # not an asset; a word; plain letters
    assert r.read_bits(16) == 5 and bytes(r.read_bits(8) for _ in range(5)) == b"Crawl"
    assert r.read_bit() == 0
    r = BitReader(w.to_bytes(), w.num_bits)
    assert producer.read_announced(r) == {12300: 0x66EE353F03326DFA, 12302: "Crawl"}


def test_a_word_is_not_taken_for_a_script():
    from ds.world import sim
    D.announce()
    try:
        assert sim.asset_of(D.NUMBER) == 0x66EE353F03326DFA and sim.asset_of(D.CRAWL_NUMBER) is None
    finally:
        producer.ANNOUNCED.clear()


def test_the_layout_is_the_one_worked_out_twice():
    import json
    from pathlib import Path
    found = Path(__file__).resolve().parents[2] / "emulator_out/swarm4/downed/shape/predicted_entry.json"
    if not found.exists():
        return
    entry = json.loads(found.read_text(encoding="utf-8"))["66ee353f03326dfa"]
    assert D.LAYOUT["branch_bits"] == entry["branch_bits"][2] and D.LAYOUT["var_type"] == entry["storage"][2]
    assert len(D.LAYOUT["var_kinds"]) == D.LAYOUT["var_members"] == 17


def test_the_bar_is_there_only_while_bleeding():
    now = [100.0]
    d = D.Downed(30.0, 3.0, 5.0, clock=lambda: now[0])
    body = [(1, 72, {}), (450, 450, {})]
    assert D.with_bar(None, body, 500) == body and D.with_bar(d, body, 500) == body
    d.fall()
    first = D.with_bar(d, body, 500)
    number, script, state = first[-1]
    assert first[:-1] == body and script == D.NUMBER and number > 450
    assert state["branch_value"] == 0x4000004 and state["var_values"][D.BAR].value(500) == 30.0
    now[0] += 5.0                                    # an update later on: the same bar goes on, not a new one
    d.feed_input(set())
    d.feed_input({D.GIVE_UP})
    again = D.with_bar(d, first, 812)
    assert len(again) == 3 and again[-1][0] == number
    values = again[-1][2]["var_values"]
    assert again[-1][2]["branch_value"] == 0x6400004
    assert values[D.BAR].frames == 500 and values[D.HOLD].frames == 812
    assert values[D.HOLD].value(812) == 0.0 and values[D.HOLD].target == 3.0
    d.feed_input(set())
    state = D.with_bar(d, again, 900)[-1][2]
    assert state["branch_value"] == 0x4000004 and D.HOLD not in state["var_values"]
    now[0] += 26.0
    d.tick()
    assert d.phase == D.DEAD and D.with_bar(d, again, 3000) == body
    now[0] += 5.0
    assert d.tick()
    d.fall()
    assert D.with_bar(d, body, 4000)[-1][0] == number + 1        # each fall is a new copy of the script


def test_the_bar_goes_out_whole():
    """Every value fits its variable, and the message reads back."""
    from ds.world.script_state import fitting_values
    d = D.Downed(30.0, 3.0, 5.0, clock=lambda: 0.0)
    d.fall()
    d.feed_input(set())
    d.feed_input({D.GIVE_UP})
    state = D.with_bar(d, [], 500)[-1][2]
    assert fitting_values(state, D.NUMBER) == state["var_values"] and len(state["var_values"]) == 5
    assert producer.encode_ds_payload([(1001, D.NUMBER, state)], mode=2).num_bits > 300


def recorded(net, branch=0):
    from ds.server import DSProtocol
    from ds.world import sim, script_state
    DSProtocol(log_level="off")
    return dict(script_state.state_for(sim.asset_of(net), 2), branch_value=branch)


def test_what_the_other_scripts_are_told():
    from ds.world import health as H
    now = [0.0]
    p = H.PlayerHealth()
    os.environ["ALTA_DOWNED_BODY"] = "ragdoll"
    p.downed = D.Downed(30.0, 3.0, 5.0, clock=lambda: now[0])
    st = {n: recorded(n, b) for n, b in ((D.CAMERA, 1 << 59), (D.ANIMATION, 0x100), (D.MOVER, 0xC), (D.SCREEN, 0x100))}

    def step():
        for n in st:
            st[n] = D.live_state(n, st[n], p)
        return {n: (st[n]["branch_value"], st[n]["var_values"]) for n in st}
    up = step()
    assert up[D.CAMERA] == (1 << 59, {D.CAMERA_3P: False}) and up[D.ANIMATION][0] == 0x100
    assert up[D.MOVER][1][D.SPEED_SCALE] == 1.0 and up[D.SCREEN][0] == 0x100 and up[D.SCREEN][1][14] == 0.5
    p.damage(60, "test", now=0.0)
    assert step()[D.SCREEN][0] == 0x300 and st[D.SCREEN]["var_values"][D.IS_LOW_HEALTH] is True
    p.damage(60, "test", now=0.0)
    from ds.world.body_anim import dictionary_number
    knocked, version = step(), p.version             # first the ragdoll lies there and cannot move
    assert knocked[D.ANIMATION][0] == 0x100 | 1 << 47 and knocked[D.MOVER][1][D.SPEED_SCALE] == 0.0
    assert D.MOVEMENT_STATE not in knocked[D.ANIMATION][1]       # the game's second chain does not know the word
    assert knocked[D.ANIMATION][1][D.CHARACTER_STATE].number == dictionary_number("Knockdown") == 5537
    assert knocked[D.CAMERA] == (0, {D.CAMERA_3P: True})
    p.tick(D.KNOCKED_SECONDS)
    assert p.version == version + 1                  # the game is told
    down = step()
    assert down[D.CAMERA] == (0, {D.CAMERA_3P: True})
    assert down[D.ANIMATION][0] == 0x100 | 1 << 46 | 1 << 100 and down[D.ANIMATION][1][D.IS_CRAWLING] is True
    assert down[D.ANIMATION][1][D.CHARACTER_STATE].number == D.CRAWL_NUMBER
    assert down[D.MOVER][1][D.SPEED_SCALE] == 0.25 and down[D.SCREEN][0] == 0x301
    p.tick(30.0)
    dead = step()
    assert dead[D.CAMERA][0] == 0 and dead[D.ANIMATION][0] == 0x100 | 1 << 44 | 1 << 98 and dead[D.MOVER][1][D.SPEED_SCALE] == 0.0
    assert dead[D.ANIMATION][1][D.IS_DEAD] is True and dead[D.ANIMATION][1][D.IS_CRAWLING] is False
    p.tick(35.0)
    assert p.current == 100
    back = step()
    assert {n: back[n][0] for n in back} == {n: up[n][0] for n in up}
    assert back[D.CAMERA][1] == {D.CAMERA_3P: False} and back[D.MOVER][1][D.SPEED_SCALE] == 1.0
    assert D.live_state(279, recorded(279), p) is None
    os.environ["ALTA_DOWNED_BODY"] = "crawl"


def test_another_time_for_the_bar():
    for text, wanted in (("", 30.0), ("8", 8.0), ("0", 30.0), ("-3", 30.0), ("nan", 30.0), ("soon", 30.0)):
        os.environ["ALTA_DOWNED_SECONDS"] = text
        assert D.bleed_seconds(30.0) == wanted, text
    del os.environ["ALTA_DOWNED_SECONDS"]


def test_the_ways_of_falling():
    d = make()
    for text, wanted in (("", ["ragdoll"] * 3), ("ragdoll,crawl,clip", ["ragdoll", "crawl", "clip"]), ("clip", ["clip"] * 3),
                         ("nonsense", ["ragdoll"] * 3)):
        os.environ["ALTA_DOWNED_BODY"] = text
        seen = []
        d.falls = 0
        for _ in range(3):
            d.fall(0.0)
            seen.append(d.way)
            assert d.knocked == (d.way == "ragdoll") and d.posing == (d.way == "clip")
            d.stand()
            assert not d.knocked and not d.posing
        assert seen == wanted, (text, seen)
    os.environ["ALTA_DOWNED_BODY"] = "crawl"


def test_saved_while_the_ragdoll_lies_there():
    """From Knockdown the body only gets up with the word GetUp; back to Locomotion at once and it stays on the ground."""
    from ds.world import health as H
    from ds.world.body_anim import BodyAnimation, dictionary_number
    now = [0.0]
    os.environ["ALTA_DOWNED_BODY"] = "ragdoll"
    p, anim, st = H.PlayerHealth(), BodyAnimation(), recorded(D.ANIMATION, 0x100)
    p.downed = D.Downed(30.0, 3.0, 5.0, clock=lambda: now[0])

    def step():
        nonlocal st
        st = D.live_state(D.ANIMATION, anim.live_state(D.ANIMATION, st) or st, p)
        return st["branch_value"] >> 44 & 31, st["var_values"][D.CHARACTER_STATE].number
    walking = step()
    assert walking == (0, dictionary_number("Locomotion")) and not p.downed.rising
    p.damage(100, "test", now=0.0)
    assert step() == (1 << 3, dictionary_number("Knockdown"))
    now[0] = 1.0
    p.restore()
    assert p.downed.phase == D.UP and p.downed.rising and step() == (1 << 4, dictionary_number("GetUp"))
    version = p.version
    now[0] = 1.0 + D.RISE_SECONDS
    p.tick(now[0])
    assert p.version == version + 1 and step() == walking and not p.downed.rising
    p.damage(100, "test", now=10.0)                  # later, from the crawl, there is a way straight back
    p.tick(14.0)
    assert step() == (1 << 2, D.CRAWL_NUMBER)
    now[0] = 14.0
    p.restore()
    assert not p.downed.getting_up and p.downed.rising and step() == walking
    os.environ["ALTA_DOWNED_BODY"] = "crawl"


def test_the_text_of_the_body_comes_back_after_getting_up():
    """live_state is given what was sent last; the animation puts its own text in before, every time."""
    from ds.world import health as H
    from ds.world.body_anim import BodyAnimation, dictionary_number
    p, anim, st = H.PlayerHealth(), BodyAnimation(), recorded(D.ANIMATION)
    p.downed = D.Downed(30.0, 3.0, 5.0, clock=lambda: 0.0)

    def step(st):
        st = anim.live_state(D.ANIMATION, st) or st
        return D.live_state(D.ANIMATION, st, p) or st
    p.damage(100, "test", now=0.0)
    p.tick(4.0)
    st = step(st)
    assert st["var_values"][D.CHARACTER_STATE].number == D.CRAWL_NUMBER
    p.restore()
    st = step(st)
    assert st["var_values"][D.CHARACTER_STATE].number == dictionary_number("Locomotion")


def test_a_camera_that_is_always_third_person_stays_so():
    from ds.world import health as H
    p = H.PlayerHealth()
    p.downed = D.Downed(30.0, 3.0, 5.0, clock=lambda: 0.0)
    assert D.live_state(D.CAMERA, recorded(D.CAMERA, 0), p) is None and p.downed.first_person is False
    p.damage(100, "test", now=0.0)
    assert D.live_state(D.CAMERA, recorded(D.CAMERA, 0), p) is None


def test_the_place_is_right_through_a_change_of_view():
    """The reported point drops 160 when the camera leaves the eye. The body did not move, and nothing says it did."""
    from ds.world.body_report import BodyTracker, HeightMap
    t = BodyTracker(HeightMap("no such file"))
    t.note_sent((0.0, 0.0, 100.0))
    t.feed_camera((5.0, 5.0, 420.0), 0.0, (0.0, 0.0, 0.0))
    assert t.first_person is True
    t.feed_view(False, 1.0)
    t.feed_view(False, 1.0)
    assert t.resting_at(0.1, 1.5) is None            # not known until the report shows it
    t.feed_camera((5.0, 5.0, 260.0), 1.6, (0.0, 0.0, 0.0))
    assert t.first_person is False and t.resting_at(0.1, 2.0) == (5.0, 5.0, 100.0)
    t.feed_view(True, 3.0)
    t.feed_camera((5.0, 5.0, 420.0), 3.2, (0.0, 0.0, 0.0))
    assert t.first_person is True and t.resting_at(0.1, 3.5)[2] == 100.0


def test_the_red_screen_is_in_the_list_once():
    import os
    assert D.body_scripts("12:c,34") == "12:c,34"
    os.environ["ALTA_DOWNED"] = "1"
    try:
        assert D.body_scripts("12:c,34") == "12:c,34,457:100"
        assert D.body_scripts("12:c,34,457:100") == "12:c,34,457:100" and D.body_scripts("") == ""
    finally:
        del os.environ["ALTA_DOWNED"]


def test_a_whole_fall_through_the_server():
    """A stand-in game joins the server as a normal start sets it up (gun in the hand), is hurt, holds Give Up, gets up.
    Looks at the list of scripts the server writes for the body, message by message."""
    import os
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call     # clears the ALTA_ settings
    from ds import normal_start
    from ds.world import health as H, producer as P
    before, sent, writer = dict(os.environ), [], P.encode_ds_data
    normal_start.apply()
    os.environ["ALTA_DOWNED"] = "1"

    def noted(instances, mode, **more):
        if any(net == 225 for _n, net, *_ in instances):
            sent.append([(n, net, dict(st)) for n, net, st in instances])
        return writer(instances, mode, **more)
    P.encode_ds_data = noted

    def last(net):
        return next((st for _n, script, st in sent[-1] if script == net), None)
    try:
        with Clock() as clock:
            server = new_server()
            game = Game(server, 50001).join()
            game.call(*view_call(-282000.0, -89200.0, 320.0))
            play_a_while(server, game, clock, 26, seconds=2.0)
            assert P.ANNOUNCED[D.NUMBER] and P.ANNOUNCED[D.CRAWL_NUMBER] == "Crawl"
            hand = next(n for n, net, _st in sent[-1] if net == 450)
            assert last(D.NUMBER) is None and last(225)["branch_value"] >> 59 & 1 and last(9)["branch_value"] >> 9 & 1
            server.health.damage(100.0, "test")
            play_a_while(server, game, clock, 150, seconds=6.0)
            bar = last(D.NUMBER)
            assert server.health.down and bar["branch_value"] == 0x4000004
            assert last(225)["branch_value"] >> 59 & 1 == 0 and last(9)["branch_value"] >> 9 & 1 == 0
            assert last(9)["branch_value"] >> 46 & 1 and last(9)["var_values"][D.CHARACTER_STATE].number == D.CRAWL_NUMBER
            assert last(12)["var_values"][D.SPEED_SCALE] == 0.25 and last(457)["branch_value"] == 0x301
            assert last(450) is None                                     # the gun is put away
            assert all(n == hand for row in sent for n, net, _st in row if net == 450)
            begin = bar["var_values"][D.BAR].frames
            assert begin >= 100
            play_a_while(server, game, clock, 520, D.GIVE_UP, seconds=2.0)
            bar = last(D.NUMBER)
            assert bar["branch_value"] == 0x6400004 and bar["var_values"][D.BAR].frames == begin
            assert bar["var_values"][D.HOLD].frames >= 520
            play_a_while(server, game, clock, 640, D.GIVE_UP, seconds=1.5)
            assert server.health.downed.phase == D.DEAD and last(D.NUMBER) is None
            assert last(9)["branch_value"] >> 44 & 1
            play_a_while(server, game, clock, 740, seconds=H.DEAD_SECONDS + 1)
            assert not server.health.down and server.health.current == 100.0
            assert last(225)["branch_value"] >> 59 & 1 and last(12)["var_values"][D.SPEED_SCALE] == 1.0
            assert last(9)["branch_value"] & (1 << 46 | 1 << 44 | 1 << 98 | 1 << 100) == 0 and last(457)["branch_value"] == 0x100
            assert last(9)["var_values"][D.CHARACTER_STATE].number != D.CRAWL_NUMBER
    finally:
        P.encode_ds_data = writer
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()


def test_nothing_but_the_fall_goes_out_while_down():
    """ALTA_DOWNED_STILL: a key to move that is held, let go or pressed again sends the body's scripts no more; up again they do.
    F (Give Up) and the keys of windows still send them: tests/test_downed_rest.py."""
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call
    from ds import normal_start
    from ds.world import producer as P
    before, writer, count = dict(os.environ), P.encode_ds_data, {}
    try:
        for word in ("0", "1"):
            os.environ.clear()
            os.environ.update(before)
            normal_start.apply()
            os.environ.update(ALTA_DOWNED="1", ALTA_DOWNED_STILL=word, ALTA_DOWNED_BODY="ragdoll")
            sent = []

            def noted(instances, mode, **more):
                if any(net == 225 for _n, net, *_ in instances):
                    sent.append({net: dict(st) for _n, net, st in instances})
                return writer(instances, mode, **more)
            P.encode_ds_data = noted
            with Clock() as clock:
                server = new_server()
                game = Game(server, 50001).join()
                game.call(*view_call(-282000.0, -89200.0, 320.0))
                play_a_while(server, game, clock, 26, seconds=2.0)
                server.health.damage(100.0, "test")
                play_a_while(server, game, clock, 150, seconds=0.5)
                begin, frame, version = len(sent), 200, server.health.version
                for n in range(5):
                    server.body_anim.feed_input((), 127 * (n % 2), 0)
                    play_a_while(server, game, clock, frame, seconds=0.2)
                    frame += 15
                count[word] = len(sent) - begin - (server.health.version - version)      # the end of the fall itself is told
                if word == "1":
                    from ds.world.body_anim import VAR, dictionary_number
                    stand = dictionary_number("Stand")
                    assert sent[-1][9]["var_values"][D.MOVEMENT_STATE].number == stand
                    assert sent[-1][9]["var_values"][VAR["BaseMovementState"]].number == stand
                    play_a_while(server, game, clock, frame, seconds=2.0)
                    assert len(sent) > begin, "the crawl is told"
                    assert sent[-1][9]["var_values"][D.CHARACTER_STATE].number == D.CRAWL_NUMBER
    finally:
        P.encode_ds_data = writer
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()
    assert count["1"] <= 1 and count["0"] >= count["1"] + 2, count            # 1: the fall itself, told with the first input after it


def test_the_weapon_goes_with_the_fall():
    """The axe hung in the air for 3 s (run 135852): with ALTA_DOWNED_STILL the message of the fall itself has no weapon any more, and it
    costs no message more. Without the switch the weapon takes its time to be put away, as before."""
    from tests.test_rejoin import Clock, Game, new_server, play_a_while, view_call
    from ds import normal_start
    from ds.world import producer as P, weapons
    from dataclasses import replace
    before, writer, seen, axe = dict(os.environ), P.encode_ds_data, {}, weapons.WEAPONS["axe"]
    weapons.WEAPONS["axe"] = replace(axe, stow=1.5)          # longer than the message of the fall waits for the game's input here
    try:
        for word in ("0", "1"):
            os.environ.clear()
            os.environ.update(before)
            normal_start.apply()
            os.environ.update(ALTA_DOWNED="1", ALTA_DOWNED_STILL=word, ALTA_DOWNED_BODY="ragdoll", ALTA_WEAPON="axe", ALTA_WEAPON_START="hand")
            sent = []

            def noted(instances, mode, **more):
                if any(net == 225 for _n, net, *_ in instances):
                    sent.append([net for _n, net, _st in instances])
                return writer(instances, mode, **more)
            P.encode_ds_data = noted
            with Clock() as clock:
                server = new_server()
                game = Game(server, 50001).join()
                game.call(*view_call(-282000.0, -89200.0, 320.0))
                play_a_while(server, game, clock, 26, seconds=2.0)
                assert server.body_anim.slot and weapons.MESH_SCRIPT in sent[-1], (server.body_anim.slots, sent)
                begin = len(sent)
                server.health.damage(100.0, "test")
                play_a_while(server, game, clock, 150, seconds=2.0)
                fall = sent[begin:]
                seen[word] = [weapons.MESH_SCRIPT in one for one in fall]
                assert server.health.down and not server.body_anim.wanted * int(word)
    finally:
        P.encode_ds_data, weapons.WEAPONS["axe"] = writer, axe
        os.environ.clear()
        os.environ.update(before)
        P.ANNOUNCED.clear()
    assert seen["1"] and not any(seen["1"]) and len(seen["1"]) <= len(seen["0"]), seen
    assert seen["0"][0], seen


def test_the_clip_of_falling_over():
    """Only when asked for, here from the second fall on. It runs once and holds its end."""
    import os
    from ds.world.body_anim import BodyAnimation
    now = [0.0]
    d, anim = D.Downed(30.0, 3.0, 5.0, clock=lambda: now[0]), BodyAnimation(clock=lambda: now[0])
    d.fall()
    assert not d.posing
    os.environ["ALTA_DOWNED_BODY"] = "ragdoll,clip"
    try:
        assert not d.posing
        d.stand()
        assert not d.posing
        d.fall()
        assert d.posing
        now[0] = 10.0                                # begins when it is first shown, not at the fall
        anim.fallen = d.pose
        clip, at = anim.pose()
        assert at == 0.0 and clip == producer.ds_asset_id(D.FALL_CLIP[0] + ".CLP_CHAR_AI_Bow_Death_Head_Front_03")
        now[0] = 11.0
        assert abs(anim.pose()[1] - 1 / 2.533) < 1e-9
        now[0] = 25.0
        assert anim.pose() == (clip, D.LYING)
        anim.fallen = None
        assert anim.pose()[0] != clip
    finally:
        del os.environ["ALTA_DOWNED_BODY"]


def test_a_new_largest_health_alone_is_not_told_while_down():
    """ALTA_DOWNED_STILL, downed.largest_waits: the step of health.version that only a new largest health made is taken back while
    somebody bleeds out or is dead. A step that came with the phase, with Give Up, with the health itself or with a second step
    stays, and so does every step while they are up or with the switch off. The whole fall: tests/test_downed_rest.py."""
    import os
    from ds.world import health as H
    keep = {k: os.environ.get(k) for k in ("ALTA_DOWNED", "ALTA_DOWNED_STILL")}
    os.environ.update(ALTA_DOWNED="1", ALTA_DOWNED_STILL="1")
    try:
        p = H.PlayerHealth()

        def look():                                  # what server.data_now sees after its hook
            D.largest_waits(p)
            return p.version

        def other(by):                               # as rest.Rest.fit and equipment.fit_health do it
            p.maximum += by
            p.version += 1
        v = look()
        other(5.0)
        assert look() == v + 1, "up: told as before"
        v = look()
        p.damage(500, "test", now=0.0)
        other(5.0)
        assert p.downed.phase == D.BLEEDING and look() == v + 2, "in the same moment as the fall: it goes with the fall"
        v = look()
        other(-5.0)
        assert look() == v and p.maximum == 105.0, "alone: its message waits; the largest health itself is the new one"
        other(-5.0)
        assert look() == v and look() == v and p.maximum == 100.0, "the next one too, and looking twice changes nothing"
        p.feed_input(set(), 1.0)                     # F was not down: from now on it counts
        other(5.0)
        p.feed_input({D.GIVE_UP}, 2.0)
        assert look() == v + 2, "with Give Up: not taken back"
        p.feed_input(set(), 2.1)
        v = look()
        other(5.0)
        other(5.0)
        assert look() == v + 2, "two steps are not taken for one"
        v = look()
        p.version += 1                               # somebody else's reason (third_person.again): the largest health is the same
        assert look() == v + 1
        v = look()
        p.downed.die(3.0, "test")
        p.version += 1                               # as health.tick does for a new phase
        assert p.downed.phase == D.DEAD and look() == v + 1
        other(-5.0)
        assert look() == v + 1, "dead: it waits too"
        p.restore()
        assert p.downed.phase == D.UP and look() == v + 2 and p.current == p.maximum == 110.0, "up: the next message has it"
        os.environ["ALTA_DOWNED_STILL"] = "0"
        p.damage(500, "test", now=10.0)
        v = look()
        other(5.0)
        assert p.downed.down and look() == v + 1, "without the switch nothing waits"
    finally:
        for k, value in keep.items():
            os.environ.pop(k, None) if value is None else os.environ.__setitem__(k, value)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
    print("all passed")
