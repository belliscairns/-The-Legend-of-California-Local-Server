"""A weapon in the hand (ALTA_WEAPON): the keys, the shots and the reload, and every value read back the way the game reads it.
Standalone: `python tests/test_weapons.py`. Needs data/script_state.json with the layouts of 22 December 2026, 15:47."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.unreal.bitio import BitReader, BitWriter
from ds.world import producer, weapons
from ds.world.body_anim import FIRE, BodyAnimation
from ds.world.panels import TAB
from ds.world.weapons import AIM, NEXT_SLOT, PREVIOUS_SLOT, RELOAD, SHEATHE, WeaponAnimation
from tests.test_clicks import in_the_world, play
from tests.test_inventory import _STACK_SHAPE, _Game
from tests.test_rejoin import Clock as ServerClock, new_server

KEY = {1: 3, 2: 4, 3: 5, 4: 6}
FORWARD_AND_BACK = {11, 12}                                  # W and S also press "weapon slot 9" and "10"


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def _armed(slots=None, **more):
    c = Clock()
    a = WeaponAnimation({3: "pistol_single_action"} if slots is None else slots, c, **more)
    c.t += 1.0
    return c, a


def _press(a, *buttons, window=False):
    a.feed_input(buttons, 0, 0, window)
    a.feed_input((), 0, 0, window)


def _wait(c, a, seconds):
    for _ in range(round(seconds * 100)):
        c.t += 0.01
        a.tick()


def _words(a):
    v = a.named_values()
    return v["RightHandItem"], v["HandState"]


class _Settings:
    """Environment settings for one test."""

    def __init__(self, **values):
        self.values = values

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.values}
        os.environ.update(self.values)

    def __exit__(self, *_):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


class _Reader(_Game):
    """The game's reader with the two kinds test_inventory does not need."""

    def read(self, shape):
        if shape[0] == "text":
            if not self.ask():
                return None
            self.tag(producer.TAG_STR)
            assert self.r.read_bit() == 1
            return producer.read_netid(self.r)
        if shape[0] == "handle":
            if not self.ask():
                return None
            assert self.ask() and self.ask()
            return tuple(self._node() if k == 2 else self.read(("int",)) for k in range(3))
        return super().read(shape)

    def _node(self):
        if not self.ask():
            return 0
        self.tag(producer.TAG_PRIM)
        return producer._read_int16_delta(self.r) if hasattr(producer, "_read_int16_delta") else self._int16()

    def _int16(self):
        """As _write_int16_delta writes it: 111 = 0; 0, sign, 4 bits; 10, sign, 8 bits; 110, sign, 16 bits."""
        width = 4 if not self.r.read_bit() else 8 if not self.r.read_bit() else 16
        if width == 16 and self.r.read_bit():
            return 0
        sign = self.r.read_bit()
        return self.r.read_bits(width) * (-1 if sign else 1)


def _read_back(state, shapes):
    w = BitWriter()
    producer.write_variable_scope(w, state["var_type"], state["var_members"], values=state["var_values"])
    r = BitReader(w.to_bytes(), w.num_bits)
    assert r.read_bit() == 1
    g = _Reader(r)
    assert all(g.ask() for _ in range(4))
    g.tag(producer.TAG_DSTC)
    assert r.read_bits(3) == 7
    wide = r.read_bit()
    assert not (wide and r.read_bit()) and r.read_bit() == 0 and r.read_bits(16 if wide else 8) == state["var_type"]
    out = [g.read(s) for s in shapes]
    assert g.skip == 0 and g.ask() and r._pos == w.num_bits
    return out


def test_without_the_setting_nothing_changes():
    with _Settings(ALTA_WEAPON="0"):
        assert type(weapons.animation()) is BodyAnimation
    empty = weapons.animation()                              # not named: bare hands, but the backpack can fill them
    assert empty.slots == {} and empty.held is None and weapons.entities(empty, 3, 1) == []
    rows = [(5, 976, {}), (6, 9, {})]
    assert weapons.with_hand(BodyAnimation(), rows, 3, 2) is rows
    assert weapons.entities(BodyAnimation(), 3, 1) == [] and weapons.with_body(None, 1, 0) is None


MORE = {"ALTA_WEAPON_MORE": "1", "ALTA_WEAPON_STAND_IN": "1"}     # the rows of 23 December, and those shown with another mesh


def test_every_weapon_has_all_its_numbers():
    assert [k for k in weapons.WEAPONS if weapons.why_not(k)] == sorted(weapons.NEW, key=list(weapons.WEAPONS).index)
    assert all("ALTA_WEAPON_MORE" in weapons.why_not(k) for k in weapons.NEW), "switched off, each says how to switch it on"
    with _Settings(**MORE):
        assert [k for k in weapons.WEAPONS if weapons.why_not(k)] == []
    for key, w in weapons.WEAPONS.items():
        assert not w.card or weapons.asset_number(weapons._CARDS + w.card), key
        assert weapons.asset_script(w.recipe) in (69, 116, 2806), key
    assert "known:" in weapons.why_not("cannon")


def test_an_old_layouts_file_leaves_the_weapon_out():
    real = weapons.recorded
    try:
        weapons.recorded = lambda netid: None
        with _Settings(ALTA_WEAPON="pistol_single_action"):
            assert type(weapons.animation()) is BodyAnimation
    finally:
        weapons.recorded = real


def test_the_list_fills_the_slots():
    s = weapons.slots_from("rifle_lever_action, wooden_bow,pistol_single_action,axe,shotgun_pump,pistol_double_action,nothing")
    assert s == {1: "rifle_lever_action", 2: "wooden_bow", 3: "pistol_single_action", 4: "axe"}


def test_the_pistol_is_in_the_hand_from_the_start():
    _c, a = _armed()
    assert _words(a) == ("Revolver1A", "Idle") and a.held.word == "Revolver1A"
    out = a.with_hand([(5, 976, {}), (9, 225, {}), (30, 9, {})], 3)
    number, script, state = out[-1]
    assert (number, script, len(out)) == (31, 450, 4)
    text, asset, handle = ("text",), ("asset",), ("handle",)
    got = _read_back(state, [text, text, text, handle, handle, handle, asset, asset, asset, asset, ("entity",)])
    # HideRightHandItem, attach_gun_socket; the body's mesh, its own mesh; the revolver's graph and mesh
    assert got == [649, 340, None, None, (3, 5, 99), (3, 31, 1), None, 701, None, 669, 0]
    assert [r[:2] for r in a.with_hand(out, 3)] == [r[:2] for r in out], "asked again it is the same copy"


def test_all_weapons_are_written_and_fit_their_recorded_kinds():
    from ds.world import script_state
    with _Settings(**MORE):
        for key, w in weapons.WEAPONS.items():
            _c, a = _armed({w.slots[0]: key})
            state = a.with_hand([(5, 976, {})], 3)[-1][2]
            assert script_state.fitting_values(state, 450) == state["var_values"], key
            words = a.live_state(9, weapons.recorded(9))
            assert script_state.fitting_values(words, 9) == words["var_values"] and len(words["var_values"]) == 23, key
            producer.encode_ds_data([(5, 450, state), (6, 9, words)], 2)


def test_shots_and_an_empty_gun():
    c, a = _armed()
    a.feed_input([FIRE], 0, 0)
    assert a.rounds[3] == 5 and _words(a)[1] == "Shoot2" and a.attacks == 0
    _wait(c, a, 0.3)
    a.feed_input([FIRE], 0, 0)
    assert _words(a)[1] == "Idle"
    _wait(c, a, 2.0)
    assert a.rounds[3] == 5, "the trigger is still down: no second shot"
    for _ in range(9):
        _press(a, FIRE)
        _wait(c, a, 0.9)
    assert a.rounds[3] == 0 and a.shots == 6
    v = a.more_values()
    assert (v["AmmoAmount"], v["AmmoCurrent"], v["ShootCounter"]) == ("Empty", 0.0, 6.0)


def test_a_quick_second_click_waits_for_the_gun():
    c, a = _armed()
    _press(a, FIRE)
    c.t += 0.2
    _press(a, FIRE)                                          # too early (1.25 shots a second), and let go
    _wait(c, a, 1.0)
    assert a.rounds[3] == 5
    _press(a, FIRE)
    assert a.rounds[3] == 4 and _words(a)[1] == "Shoot1"


def test_reload_round_by_round():
    c, a = _armed()
    a.rounds[3] = 4
    _press(a, RELOAD)
    assert _words(a)[1] == "ReloadIntro" and a.more_values()["Reloading"] is True
    _wait(c, a, 1.05)
    assert _words(a)[1] == "ReloadLoop" and a.rounds[3] == 4
    _wait(c, a, 0.6)
    assert a.rounds[3] == 5
    _wait(c, a, 1.0)
    assert a.rounds[3] == 6
    _wait(c, a, 0.4)
    assert _words(a)[1] == "ReloadOutro"
    _wait(c, a, 0.5)
    assert _words(a)[1] == "Idle" and a.more_values()["AmmoAmount"] == "Full"
    _press(a, RELOAD)
    assert not a.reload, "a full gun does not reload"


def test_a_shot_ends_the_reload():
    c, a = _armed()
    a.rounds[3] = 1
    _press(a, RELOAD)
    _wait(c, a, 1.0)
    _press(a, FIRE)
    assert a.reload == "ReloadOutro" and a.rounds[3] == 1
    _wait(c, a, 0.6)
    _press(a, FIRE)
    assert a.rounds[3] == 0


def test_changing_weapons():
    c, a = _armed({3: "pistol_single_action", 1: "rifle_lever_action"})
    rows = [(5, 976, {})]
    first = a.with_hand(rows, 3)[-1]
    _press(a, KEY[2])
    assert a.wanted == 3, "nothing in slot 2"
    _press(a, KEY[1])
    assert _words(a) == ("LeverAction", "Swap1") and a.named_values()["PreviousRightHandItem"] == "Revolver1A"
    assert a.with_hand(rows, 3)[-1][0] == first[0], "the pistol is still on its way down"
    _wait(c, a, 0.45)
    second = a.with_hand(rows, 3)[-1]
    assert second[0] == first[0] + 1 and second[2]["var_values"][9].netid == 3155
    _press(a, FIRE)
    assert a.rounds[1] == 15, "not before it is drawn"
    _wait(c, a, 0.8)
    _press(a, FIRE)
    assert a.rounds[1] == 14 and a.rounds[3] == 6
    _press(a, NEXT_SLOT)
    assert a.wanted == 3
    _press(a, PREVIOUS_SLOT)
    assert a.wanted == 1


def test_bare_hands_and_back():
    c, a = _armed()
    _press(a, SHEATHE)
    _wait(c, a, 0.5)
    assert a.with_hand([(5, 976, {})], 3) == [(5, 976, {})] and _words(a) == ("Empty", "Idle")
    a.feed_input([FIRE], 0, 0)
    assert a.attacks == 1 and _words(a)[1] == "Shoot2", "the fists still work"
    a.feed_input([], 0, 0)
    _press(a, SHEATHE)
    _wait(c, a, 0.5)
    assert a.held.word == "Revolver1A"


def test_walking_back_and_forth_changes_no_weapon():
    c, a = _armed({1: "rifle_lever_action", 3: "pistol_single_action"})
    before = a.wanted, a.swaps
    a.feed_input(FORWARD_AND_BACK, 1, 0)
    _wait(c, a, 0.5)
    assert (a.wanted, a.swaps) == before and a.named_values()["MovementState"] == "Walk"


def test_keys_in_a_window_belong_to_the_window():
    c, a = _armed({3: "pistol_single_action", 1: "rifle_lever_action"})
    for b in (KEY[1], FIRE, NEXT_SLOT, SHEATHE):
        _press(a, b, window=True)
    a.rounds[3] = 3
    _press(a, RELOAD, window=True)
    assert a.wanted == 3 and a.rounds[3] == 3 and not a.reload


def test_aiming_and_the_axe():
    c, a = _armed()
    a.feed_input([AIM], 0, 0)
    assert a.more_values()["ADSDesired"] is True
    a.feed_input([], 0, 0)
    assert a.more_values()["ADSDesired"] is False
    c, a = _armed({4: "axe"})
    a.feed_input([AIM, FIRE], 0, 0)
    assert _words(a) == ("Axe", "AttackWindup") and a.more_values()["ADSDesired"] is False
    _wait(c, a, 0.4)
    assert _words(a) == ("Axe", "Attack")
    _wait(c, a, 0.5)
    assert a.shots == 2, "it swings on while the button is held"


def test_the_bow_takes_the_next_arrow_itself():
    c, a = _armed({1: "wooden_bow"})
    _press(a, FIRE)
    assert a.rounds[1] == 0
    _wait(c, a, 1.3)
    assert a.rounds[1] == 1 and not a.reload


def test_the_picture_on_the_weapon_card():
    c, a = _armed()
    hud = weapons.recorded(279)
    shown = a.live_state(279, hud)
    assert shown["var_values"][26].netid == 4521
    _press(a, SHEATHE)
    _wait(c, a, 0.5)
    assert 26 not in a.live_state(279, shown)["var_values"]
    with _Settings(ALTA_WEAPON_CARD="0"):
        assert a.live_state(279, hud) is None


def test_the_item_and_the_ammo_number():
    _c, a = _armed(items=True)
    a.feed_input([FIRE], 0, 0)
    root, item = a.item_instances(43, "pistol_single_action", 3)
    state = root["state"]
    assert root["script"] == 69 and state["branch_value"] == 1 << 19 and item["script"] == 15 and root["interfaces"] > 0
    w = BitWriter()
    producer.write_variable_scope(w, 124, 1, values={0: state["var_values"][0]})
    r = BitReader(w.to_bytes(), w.num_bits)
    r.read_bit()
    g = _Reader(r)
    [g.ask() for _ in range(4)]
    g.tag(producer.TAG_DSTC)
    r.read_bits(13)
    assert g.read(("optional", _STACK_SHAPE))[:2] == [0, 5.0]
    from ds.world import script_state
    assert script_state.fitting_values(state, 69) == state["var_values"]
    manager = a.live_state(225, weapons.recorded(225))
    assert (manager["var_values"][6], manager["var_values"][11].entity_id) == (3.0, 43)
    thing, = weapons.entities(a, 3, 1)
    assert thing.entity_id == 43 and thing.sync_mode == 2 and thing.ds_data(1) is not None and thing.ds_data(2) is None
    a.with_body(7, 2)
    assert thing.ds_data(7) is not None
    a.rounds[3] = 0
    assert 0 not in a.item_instances(43, "pistol_single_action", 3)[0]["state"]["var_values"]


def test_quick_clicks_do_not_stop_the_bow():
    c, a = _armed({1: "wooden_bow"})
    _wait(c, a, 1.0)
    shots = a.shots
    for _ in range(40):                                                # four clicks a second for ten seconds
        _press(a, FIRE)
        _wait(c, a, 0.25)
    assert a.shots - shots >= 8, a.shots


def test_taking_weapons_from_the_backpack():
    c, a = _armed({}, items=True)
    assert a.equip("rifle_lever_action", 61) == (1, None, None) and a.wanted == 1 and a.previous_word == "Empty"
    _wait(c, a, 1.5)
    assert a.slot == 1 and a.rounds[1] == 15
    _press(a, FIRE)
    _press(a)
    assert a.equip("wooden_bow", 62)[0] == 2, "the second long slot is free"
    _wait(c, a, 1.5)
    slot, old, entity = a.equip("shotgun_pump", 63)                    # both are taken: it changes places with the bow
    assert (slot, old, entity) == (2, "wooden_bow", 62) and a.slot == 0 and a.previous_word == "Bow"
    _wait(c, a, 1.5)
    assert a.slot == 2 and a.held.word == "PumpShotgun" and a.entity == {1: 61, 2: 63}
    a.select(1)
    _wait(c, a, 1.5)
    assert a.equip("rifle_repeater", 64) == (1, "rifle_lever_action", 61) and a.put_away == {62: 1, 61: 14}
    _wait(c, a, 1.5)
    assert a.equip("rifle_lever_action", 61)[2] == 64 and a.rounds[1] == 14, "the shot that was fired stays fired"


def test_the_spear():
    """Run 231544: "spear cannot be put on or taken in the hand yet"."""
    from ds.world import combat
    c, a = _armed({1: "spear"})
    blows = []
    a.on_blow = blows.append
    assert _words(a) == ("Spear", "Idle") and weapons.weapon_of("spear") == "spear"
    a.feed_input([FIRE], 0, 0)
    assert _words(a) == ("Spear", "Attack") and blows == ["spear"], "a stab has no windup"
    _wait(c, a, 0.5)
    assert _words(a) == ("Spear", "Idle") and a.shots == 1
    _wait(c, a, 0.2)
    assert a.shots == 2, "it stabs on while the button is held, every 0.6 seconds"
    assert combat.BLOWS["spear"].damage == 30.0 and weapons.own_fire("spear") is None
    state = a.with_hand([(5, 976, {})], 3)[-1][2]
    assert 0 not in state["var_values"], "only a firearm hides behind HideRightHandItem"
    assert len(a.item_instances(a.entity[1], "spear", 3)) == 2


def test_the_spears_stab_as_the_game_shows_it():
    """Run 003449: the spear is in the hand, a click counts as a stab, and the spear does not move. The game's animation script
    shows a weapon's "Attack" as Shoot1 / Shoot2 unless an axe or a pickaxe is held (DR_PlayerAnimation states 18, 19)."""
    from ds.world.body_anim import dictionary_number
    with _Settings(ALTA_SPEAR_STAB=""):
        c, a = _armed({1: "spear"})
        before = (a.named_values(), a.more_values())
        a.feed_input([FIRE], 0, 0)
        assert _words(a) == ("Spear", "Attack") and a.more_values()["MeleeSwingDirection"] == "AttackHorizR", "as it was"
    with _Settings(ALTA_SPEAR_STAB="1"):
        c, a = _armed({1: "spear"})
        assert a.named_values() == before[0] and {**a.more_values(), "MeleeSwingDirection": "AttackHorizL"} == before[1], \
            "while it only is held nothing differs but the way of a swing, which a spear has none of"
        seen = a.version
        a.feed_input([FIRE], 0, 0)
        v = a.named_values()
        assert (v["BaseHandState"], v["HandState"], v["AttackCounter"]) == ("Attack", "Shoot2", 1.0) and a.version != seen
        assert a.more_values()["MeleeSwingDirection"] == ""
        _wait(c, a, 0.5)
        assert _words(a) == ("Spear", "Idle")
        _wait(c, a, 0.2)
        assert a.named_values()["HandState"] == "Shoot1" and a.shots == 2, "the next stab is the other one"
        for word in ("Shoot1", "Shoot2", "Attack", "Spear"):
            assert dictionary_number(word) is not None, word
        c, a = _armed({1: "pistol_single_action"})
        assert a.more_values()["MeleeSwingDirection"] == "AttackHorizL", "a gun sends what it sent"


def test_the_spears_attack_out_of_a_sprint():
    """READ DR_Component_AttackType_Melee, "Sprint Attack": 0.4 s AttackWindup, 0.467 s attack, all of it "SprintAttack"."""
    from ds.world.body_anim import SPRINT, dictionary_number
    with _Settings(ALTA_SPEAR_STAB="1"):
        c, a = _armed({1: "spear"})
        heard = []
        a.on_blow = lambda how: heard.append((how, a.rushing))
        a.feed_input([SPRINT], 127, 0)
        a.feed_input([SPRINT, FIRE], 127, 0)
        assert heard == [("spear", True)]
        assert _words(a) == ("Spear", "AttackWindup") and a.more_values()["MeleeSwingDirection"] == "SprintAttack"
        a.feed_input([SPRINT], 127, 0)
        _wait(c, a, 0.45)
        assert _words(a) == ("Spear", "Shoot2") and a.more_values()["MeleeSwingDirection"] == "SprintAttack"
        a.feed_input([FIRE], 0, 0)
        a.feed_input([], 0, 0)
        assert a.shots == 1, "no second attack before this one is over"
        _wait(c, a, 0.45)
        assert _words(a) == ("Spear", "Idle") and a.more_values()["MeleeSwingDirection"] == "" and not a.rushing
        a.feed_input([FIRE], 0, 0)
        assert heard[-1] == ("spear", False) and _words(a)[1] == "Shoot1", "standing it is the plain stab again"
        assert dictionary_number("SprintAttack") is not None
        # the body the server poses holds the spear and thrusts it
        from ds.world.producer import ds_asset_id
        stab = weapons.SPEAR_CLIPS["stab"][0]
        assert a.pose()[0] == ds_asset_id(weapons._full(stab))
    with _Settings(ALTA_SPEAR_STAB=""):
        c, a = _armed({1: "spear"})
        a.feed_input([SPRINT], 127, 0)
        a.feed_input([SPRINT, FIRE], 127, 0)
        assert not a.rushing and _words(a) == ("Spear", "Attack"), "as it was"


def test_the_spear_is_raised_and_thrown():
    """READ DR_PlayerWeapon_Throwable: the aim button raises it in 0.2 s, in which no attack begins; thrown, the hand state is
    "AttackADS" with the spear's word still in the hand, for its OutroTime."""
    from ds.world import gun_arms
    with _Settings(ALTA_SPEAR_STAB="1", ALTA_SPEAR_AIM="1", ALTA_GUN_ARMS="1"):
        c, a = _armed({1: "spear"}, items=True)
        heard, body = [], [(5, 976, {}), (6, 9, {"var_members": 67, "var_values": {}})]
        a.on_blow = heard.append
        arms = gun_arms.of(a)
        assert arms.with_pose(body, 3, 100) == body, "held low nothing is sent"
        a.feed_input([AIM, FIRE], 0, 0)
        assert a.aiming and not heard, "it is on its way up"
        out = arms.with_pose(body, 3, 100)
        assert len(out) == 3 and out[1][2]["var_values"][48] is True and out[1][2]["var_values"][0].value(200) == 1.0
        part = out[2]
        assert part[1] == 2798 and part[2]["branch_value"] == 1 << 21 | 1 << 29 | 1 << 30 and part[2]["link"][0] == 3
        assert part[2]["var_values"][1].value(200) == 1.0 and part[2]["var_values"][6] is True
        _wait(c, a, 0.3)
        assert heard == ["spear"], "then the click counts"
        a.select(0)                                                  # what throwing.throw_held does
        a.slot, a._swing_at = 0, float("-inf")
        a.slots.pop(1), a.rounds.pop(1)
        a.threw(0.666667)
        assert _words(a) == ("Spear", "AttackADS") and arms.with_pose(body, 3, 130)[1][2]["var_values"][0].value(130) == 1.0
        assert a.held is None and a.with_hand(body, 3) == body, "the spear itself is gone from the hand"
        a.feed_input([AIM, FIRE], 0, 0)
        assert _words(a) == ("Spear", "AttackADS") and heard == ["spear"], "the button still down: no punch with the arm that threw"
        a.feed_input([], 0, 0)
        _wait(c, a, 0.7)
        assert _words(a) == ("Empty", "Idle")
        a.feed_input([], 0, 0)
        assert arms.with_pose(body, 3, 200) == body
        a.slots[3], a.rounds[3] = "pistol_single_action", 6
        a.threw(0.666667)
        a.select(3)
        assert not a.thrown and _words(a)[0] != "Spear", "the next weapon that is drawn ends the throw"
    with _Settings(ALTA_SPEAR_STAB="1", ALTA_SPEAR_AIM="0"):
        c, a = _armed({1: "spear"})
        a.feed_input([AIM], 0, 0)
        assert not a.aiming


def test_others_see_the_axe_swing():
    """The pose of the standing body (ALTA_POSE): wind-up, swing, and back to the hold."""
    from ds.world.producer import ds_asset_id
    clip = lambda name: ds_asset_id(weapons._full(weapons.TOOL_CLIPS[name]))
    with _Settings(ALTA_SPEAR_STAB="1"):
        for key in ("axe", "pickaxe"):
            c, a = _armed({1: key})
            w = a.held
            assert a.pose()[0] == clip("stand")
            a.feed_input([FIRE], 0, 0)
            assert a.pose()[0] == clip("windup")
            _wait(c, a, w.windup + w.swing / 2)
            number, part = a.pose()
            assert number == clip(a.shots % 2) and 0.2 < part < 0.8


def test_a_fishing_pole_is_not_held_like_a_spear():
    from ds.world.body_anim import BodyAnimation
    from ds.world.fishing import pole_rows
    key, row = next(iter(pole_rows().items()))
    weapons.WEAPONS[key] = row
    try:
        with _Settings(ALTA_SPEAR_STAB="1"):
            _c, a = _armed({6: key})
            assert a.pose() == BodyAnimation.pose(a)
    finally:
        del weapons.WEAPONS[key]


def test_every_hand_weapon_swings():
    """All that can be held and is no gun: one click, one blow that combat.py knows, and a swing that is over before the next."""
    from ds.world import combat
    with _Settings(ALTA_SPEAR_STAB="1", ALTA_WEAPON_MORE="1", ALTA_WEAPON_STAND_IN="1"):
        for key, w in weapons.WEAPONS.items():
            if w.rounds:
                continue
            c, a = _armed({w.slots[0]: key})
            heard = []
            a.on_blow = heard.append
            _press(a, FIRE)
            assert heard == [key] and key in combat.BLOWS, key
            seen = set()
            for _ in range(100):
                seen.add(_words(a)[1])
                c.t += 0.01
                a.tick()
            assert seen == ({"Shoot2", "Idle"} if w.word == "Spear" else {"AttackWindup", "Attack", "Idle"}), (key, seen)


def test_the_players_own_bang_and_flash():
    """Run 231544: "me shooting has no sound". Run 234505: a bandit's gun script on the player's own body crashed the game,
    so nothing of it may be on the body; two helpers of their own make the bang and the flash (own_shot.py)."""
    from ds.world import own_shot, spawns
    body = [(5, 976, {})]
    for setting in ({}, {"ALTA_GUNFIRE_OWN": "1"}):
        with _Settings(**setting):
            for key, w in weapons.WEAPONS.items():
                c, a = _armed({w.slots[0]: key})
                a.feed_input([FIRE], 0, 0)
                assert [net for _n, net, _s in a.with_hand(body, 3)] == [976, 450], (key, "only the weapon in the hand")
    for key, w in weapons.WEAPONS.items():
        numbers = weapons.own_fire(key)
        assert (numbers is not None) == bool(w.rounds), key              # an axe and a spear make no bang
        assert numbers is None or (numbers[0] and (numbers[1] is None) == key.endswith("_bow")), (key, numbers)
    assert own_shot.PARTS["sound"][1:4] == (1174, 4, 2) and own_shot.PARTS["flash"][1:4] == (2530, 5, 4)

    told, real = [], spawns.encode_ds_data

    def spy(instances, *args, **more):
        told.extend((i["script"], i.get("actions"), dict(i["state"]["var_values"])) for i in instances if i["script"] in (1174, 2530))
        return real(instances, *args, **more)

    def act(server, game, clock, expect=True):
        play(server, game, clock, seconds=0.5)
        assert not {47, 48} & set(server.world.producer.entities), "nothing before the first shot"
        play(server, game, clock, [FIRE])
        play(server, game, clock, seconds=1.0)
        there = {47, 48} <= set(server.world.producer.entities)
        assert there == expect, sorted(server.world.producer.entities)
        if not expect:
            return
        shots = [t for t in told if t[1]]
        assert sorted(t[0] for t in shots) == [1174, 2530] and all(t[1] == (2, (1,)) for t in shots), told
        assert all(len(t[2]) == 1 for t in shots) and shots[0][2] != shots[1][2], "each says which sound or which effect"
        assert server.combat.own_shot.told == 1
        e = server.world.producer.entities[47]
        eye = server.combat.eye()
        assert 60.0 < sum((a - b) ** 2 for a, b in zip(e.position, eye)) ** 0.5 < 90.0, "it stands where the barrel is"
        del told[:]
        play(server, game, clock, [FIRE])
        play(server, game, clock, seconds=0.5)
        assert sorted(t[0] for t in told if t[1]) == [1174, 2530], "the second shot is told at once, by the same two"
        assert {47, 48} <= set(server.world.producer.entities) and server.combat.own_shot.told == 2
    spawns.encode_ds_data = spy
    try:
        _run({"ALTA_WEAPON": "pistol_single_action", "ALTA_GUNFIRE_OWN": "1", "ALTA_COMBAT": "1"}, act)
        _run({"ALTA_WEAPON": "pistol_single_action", "ALTA_COMBAT": "1"}, lambda s, g, c: act(s, g, c, expect=False))
    finally:
        spawns.encode_ds_data = real


def _run(settings, script):
    """A game joins a server with these settings and does `script`; returns the server and, for every time the body's script
    data was written, its [(copy number, script)] of the body and of the weapon in the hand."""
    sent = []
    real = producer.encode_ds_data

    def spy(instances, *args, **more):
        if any(net == 976 for _n, net, _s in instances):
            sent.append([(n, net) for n, net, _s in instances if net in (450, 976)])
        return real(instances, *args, **more)
    producer.encode_ds_data = spy
    try:
        with _Settings(**settings), ServerClock() as clock:
            server = new_server()
            game = in_the_world(server, clock)
            script(server, game, clock)
            return server, sent
    finally:
        producer.encode_ds_data = real


def test_the_whole_server_with_a_pistol():
    def act(server, game, clock):
        play(server, game, clock, seconds=0.5)
        play(server, game, clock, [FIRE])
        play(server, game, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock, [SHEATHE])                 # belongs to the window
        play(server, game, clock)
        play(server, game, clock, [TAB])
        play(server, game, clock, seconds=0.5)
        assert server.body_anim.rounds == {3: 5} and server.body_anim.slot == 3
        play(server, game, clock, [SHEATHE])
        play(server, game, clock, seconds=1.0)
        assert server.body_anim.slot == 0
    for items in ("0", "1"):
        _server, sent = _run({"ALTA_WEAPON": "pistol_single_action", "ALTA_WEAPON_ITEM": items}, act)
        assert len(sent[0]) == 2 and sent[0][-1][1] == 450, "in the first message already"
        assert len(sent[-1]) == 1 and len(sent) > 5, "and gone after the sheathe key"


def test_the_whole_server_without():
    _server, sent = _run({"ALTA_WEAPON": "0"}, lambda server, game, clock: play(server, game, clock, [FIRE]))
    assert type(_server.body_anim) is BodyAnimation and all(len(s) == 1 for s in sent)


def test_a_weapon_from_the_start_can_be_thrown_away():
    """The pistol in the hand goes into the backpack when another is taken; dropped from there it leaves the game."""
    def act(server, game, clock):
        world, bag, moves = server.world, server.world.bag, server.item_moves
        play(server, game, clock, seconds=2.5)
        room = world.room_bits
        slot = next(n for n, stack in bag.slots.items() if stack[1] == "pistol_double_action")
        assert moves._try("PrimaryAction", lambda: moves.use(bag, slot))
        play(server, game, clock, seconds=2.5)
        slot, (old, key, _) = next((n, s) for n, s in bag.slots.items() if s[1] == "pistol_single_action")
        assert old == 43 and abs(world.room_bits - room) <= 450, (old, room, world.room_bits)
        bag.slots.pop(slot)                                           # what a drop does
        play(server, game, clock, seconds=6.0)
        there = {n for n, e in world.producer.entities.items() if not e.leaving}
        assert old not in there and {41, server.body_anim.entity[3]} <= there, sorted(there)
        assert world.room_bits > room + 700, (room, world.room_bits)
    _run({"ALTA_WEAPON": "pistol_single_action,rifle_lever_action", "ALTA_BAG": "stone*3,pistol_double_action*1"}, act)


def test_a_right_click_in_the_backpack_arms_the_player():
    def act(server, game, clock):
        bag, moves = server.world.bag, server.item_moves
        (rifle, _, _), (pistol, _, _) = bag.slots[1], bag.slots[2]
        play(server, game, clock, seconds=0.3)
        assert server.body_anim.held is None
        for slot in (1, 2, 3):
            assert moves._try("PrimaryAction", lambda: moves.use(bag, slot)), slot
            play(server, game, clock, seconds=1.5)
        assert server.body_anim.slots == {1: "rifle_lever_action", 3: "pistol_double_action"}
        assert bag.slots == {0: bag.slots[0], 3: (pistol, "pistol_single_action", 1.0)}, "the first pistol came back"
        root = bag.live[rifle]()[0]
        assert root["script"] == 69 and server.world.producer.entities[rifle].ds_data is not None
        prod = server.world.producer
        bag.slots.pop(0)                                              # the stones are gone: they leave the game, the guns stay
        play(server, game, clock, seconds=5.0)
        there = {n for n, e in prod.entities.items() if not e.leaving}
        assert 61 not in there and {rifle, pistol, 64} <= there, (sorted(there), rifle, pistol, server.world.clock)
        server.giver.give("wooden_bow", 1)
        play(server, game, clock, seconds=1.0)
        assert bag.slots[0] == (8000, "wooden_bow", 1.0) and 8000 in prod.entities
    _server, sent = _run({"ALTA_BAG": "stone*3,rifle_lever_action*1,pistol_single_action*1,pistol_double_action*1"}, act)
    assert len(sent[0]) == 1 and sent[-1][-1][1] == 450


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
