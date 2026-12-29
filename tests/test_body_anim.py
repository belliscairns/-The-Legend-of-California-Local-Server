"""The body's animation state: input in, script variables out, and the text form read back the way the game reads it."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import body_anim, producer, script_state
from ds.world.body_anim import CROUCH, FIRE, JUMP, SPRINT, VAR, BodyAnimation


class Clock:
    t = 100.0
    def __call__(self):
        return self.t


def _anim():
    c = Clock()
    return c, BodyAnimation(c)


def test_walking_states():
    c, a = _anim()
    assert a.named_values()["BaseMovementState"] == "Stand" and a.named_values()["Character_State"] == "Locomotion"
    a.feed_input([], 1, 0)
    assert a.named_values()["MovementState"] == "Walk" and a.version == 1
    a.feed_input([], 1, 0)
    assert a.version == 1                                    # the same state is not sent again
    a.feed_input([SPRINT], 1, 0)
    v = a.named_values()
    assert (v["BaseMovementState"], v["MovementState"], v["IsSprinting"]) == ("Walk", "Sprint", True)
    a.feed_input([CROUCH], 0, 0)
    assert a.named_values()["BaseMovementState"] == "Crouch"
    a.feed_input([JUMP], 0, 0)
    assert a.named_values()["BaseMovementState"] == "Jump"
    c.t += 1.0
    a.feed_input([], 0, 0)
    assert a.named_values()["BaseMovementState"] == "Stand"


def test_punches_follow_the_scripts_rule():
    c, a = _anim()
    a.feed_input([FIRE], 0, 0)
    v = a.named_values()
    assert (v["BaseHandState"], v["AttackCounter"], v["HandState"]) == ("Attack", 1.0, "Shoot2")      # odd: Shoot2
    a.feed_input([], 0, 0)
    assert a.attacking                                       # a tap still plays the whole punch
    c.t += body_anim.ATTACK_SECONDS + 0.01
    a.tick()
    assert a.named_values()["HandState"] == "Idle"
    a.feed_input([FIRE], 0, 0)
    assert a.named_values()["HandState"] == "Shoot1"         # even: the other fist
    c.t += body_anim.ATTACK_SECONDS + 0.01
    a.tick()                                                 # held down: the next punch follows
    assert a.attacks == 3 and a.attacking


def test_one_click_is_one_punch():
    """A clip of 0.733 s starts again when the game is still told "punching" at its end. The word comes with the next world
    message, and waits two input frames more: 0.1 s at most."""
    c, a = _anim()
    told, held = [], [FIRE]
    for n in range(300):                                     # three seconds; the button is let go after 1.7
        a.feed_input(held if c.t < 101.7 else [], 0, 0)
        told.append((a.named_values()["BaseHandState"], a.attacks))
        c.t += 0.01
    for punch in (1, 2, 3):
        shown = 0.01 * told.count(("Attack", punch))
        assert 0.3 < shown and shown + 0.1 < 0.733, (punch, shown)
    assert a.attacks == 3 and told[-1][0] == "Idle"          # begun at 0, 0.8 and 1.6; none after letting go


def test_no_punch_from_a_press_in_a_window():
    c, a = _anim()
    a.feed_input([FIRE], 0, 0, in_window=True)
    c.t += 0.1
    a.feed_input([FIRE], 0, 0)                               # the window shut while the button was down
    c.t += 1.0
    a.tick()
    assert a.attacks == 0 and a.version == 0
    a.feed_input([], 0, 0)
    a.feed_input([FIRE], 0, 0)
    assert a.attacks == 1                                    # let go and pressed again: a punch
    c.t += 0.5
    a.feed_input([FIRE], 0, 0, in_window=True)               # held on into a window: no further punch
    c.t += 1.0
    a.feed_input([FIRE], 0, 0, in_window=True)
    assert a.attacks == 1 and not a.attacking


def test_text_reads_back():
    w = BitWriter()
    producer.Text(922).write_delta(w)
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bits(32) == 0x53747220 and r.read_bit() == 1 and producer.read_netid(r) == 922
    assert r._pos == w.num_bits


def test_standing_pose():
    """The pose of a body that stands still: its clips, the Movement record it travels in, the switch to it."""
    from ds.world import looks
    from ds.world.producer import ds_asset_id, encode_movement_entry, read_movement_entry
    ident = lambda k: ds_asset_id(body_anim.CLIPS[k][0] + "." + body_anim.CLIPS[k][0].rsplit("/", 1)[1])
    c, a = _anim()
    assert a.still and a.pose() == (ident("stand"), 0.0)      # clock 100, a two second clip
    c.t += 0.5
    assert a.pose() == (ident("stand"), 0.25)
    a.feed_input([FIRE], 0, 0)
    a.feed_input([], 0, 0)
    c.t += 0.9                                                # past the attack, still inside the punch clip
    a.tick()
    clip, at = a.pose()
    assert clip == ident("Shoot2") and 0.92 < at < 0.94 and not a.attacking
    c.t += 0.2
    assert a.pose()[0] == ident("stand")
    a.feed_input([], 1, 0)
    assert not a.still
    version = a.version
    a.posing = True
    a.tick()
    assert a.version == version + 1                           # the switch is sent like any other change
    w = encode_movement_entry((1.0, 2.0, 3.0), 2, pose=(clip, 0.25))
    r = BitReader(w.to_bytes(), w.num_bits)
    assert read_movement_entry([r.read_bit() for _ in range(w.num_bits)]) == {
        "AnimationState": [(clip, 0.25)], "TransformLocation": (1.0, 2.0, 3.0), "ControllerId": 2}
    try:
        encode_movement_entry(None, 2, pose=(clip, 0.25))
        raise AssertionError("a pose without a place must be refused")
    except ValueError:
        pass
    root = {"var_values": {looks.IS_MALE_VARIABLE: True}, "branch_value": 0b101}
    assert looks.with_pose(looks.BODY_SCRIPT, root, True)["branch_value"] == 0b101 | 1 << looks.MALE_BIT
    assert looks.with_pose(looks.BODY_SCRIPT, root, False)["branch_value"] == 0b101
    assert looks.with_pose(9, root, True) is None


def test_values_fit_the_recorded_script():
    kinds = [(16, script_state.STRUCT_KIND)] * 67
    for name, value in BodyAnimation().named_values().items():
        kinds[VAR[name]] = ((16, script_state.TEXT_KIND) if isinstance(value, str) else
                            (1, script_state.BOOL_KIND) if isinstance(value, bool) else (4, script_state.NUMBER_KIND))
    st = BodyAnimation().live_state(9, {"branch_bits": 118, "var_type": 210, "var_members": 67, "var_kinds": kinds},
                                    text_number=lambda t: 5)
    assert script_state.fitting_values(st, 9) == st["var_values"] and len(st["var_values"]) == len(VAR)
    assert st["branch_value"] >> 72 & 1 and st["branch_value"] >> 8 & 1
    bad = dict(st, var_values={VAR["HandState"]: 1.0, VAR["AttackCounter"]: producer.Text(3)})
    assert script_state.fitting_values(bad, 9) == {}         # a number in a text variable is never sent, nor the reverse
    assert BodyAnimation().live_state(12, st) is None
    producer.encode_ds_payload([(1, 9, st)], producer.DS_SYNC_SIMULATED)


def test_the_pose_goes_out_with_one_fixed_place():
    spawn = (0.0, 0.0, 14.8)
    p = body_anim.PosePlace(spawn)
    for i, z in enumerate((14.5, 13.3, 18.5, 16.9, 14.9)):          # settling after the spawn, run 040745
        got = p.update(100 + i, (0.0, 0.0, z), None)
        assert got == spawn, (z, got)
    assert not p.shown(104) and p.shown(105)
    assert p.update(110, None, None) is None and not p.shown(120)   # walking, or a crouch under way
    assert p.update(200, (300.0, 0.0, 23.0), None) is None          # stopped a moment ago
    there = (300.0, 0.0, 23.1)
    assert p.update(210, there, there) == there == p.update(211, (300.0, 0.0, 23.4), None)


def test_quick_melee_key():
    """The thumb button gives one blow, not again before swing, recovery and cooldown are over, and never in a window."""
    c, a = _anim()
    heard = []
    a.on_blow = heard.append
    a.feed_input([body_anim.MELEE], 0, 0, in_window=True)
    a.feed_input([], 0, 0)
    assert heard == []
    a.feed_input([body_anim.MELEE], 0, 0)
    a.feed_input([body_anim.MELEE], 0, 0)                    # held: no second one
    assert heard == [body_anim.QUICK_MELEE]
    a.feed_input([], 0, 0)
    c.t += 1.0                                               # 20/30 + .5 s are not over
    a.feed_input([body_anim.MELEE], 0, 0)
    assert heard == [body_anim.QUICK_MELEE]
    a.feed_input([], 0, 0)
    c.t += 0.2
    a.feed_input([body_anim.MELEE], 0, 0)
    assert heard == [body_anim.QUICK_MELEE] * 2
    a.feed_input([], 0, 0)
    c.t += 2.0
    a.feed_input([FIRE], 0, 0)                               # a punch is going on: no quick melee into it
    a.feed_input([FIRE, body_anim.MELEE], 0, 0)
    assert heard == [body_anim.QUICK_MELEE] * 2 + ["fists"]


def test_a_word_for_the_arms():
    """hand(): the word is the HandState for its time, the body goes out again at its start and its end, a punch comes first."""
    c, a = _anim()
    before = a.version
    assert a.hand("Whistle", 35 / 30) and a.named_values()["HandState"] == "Whistle" and a.version == before + 1
    c.t += 1.0
    a.tick()
    assert a.named_values()["HandState"] == "Whistle" and a.version == before + 1
    c.t += 0.2
    a.tick()
    assert a.named_values()["HandState"] == "Idle" and a.version == before + 2
    a.feed_input([FIRE], 0, 0)
    assert not a.hand("Whistle", 1.0) and a.named_values()["HandState"] in ("Shoot1", "Shoot2")


if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); n += 1; print("ok", name)
    print(n, "tests passed")
