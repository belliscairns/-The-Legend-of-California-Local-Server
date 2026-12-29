"""The game's channel-3 input packets (ds/world/input_decode.py) decode to the last bit.

The sample is one captured input packet (inputs only: frame numbers, buttons, throttle, look angles)."""
import glob
import json
import os

from ds.unreal import bunch
from ds.unreal.bitio import BitReader, BitWriter
from ds.world import input_decode, producer, window_actions
from ds.world.input_decode import decode_input_packet, InputTracker

SAMPLE_BITS = 1180
SAMPLE = bytes.fromhex(
    "4d16f910207cac0bbe050000000000000000000000000000706049ee1d87634f72c738400000403f9c2d248024808b2521011c"
    "e80968cb16c51a2d05909e8015820a60c996c7962d0a800227124024808ba527a0d5df6e4bb63cf60fa827a07b1870c704acfe"
    "7603e909e8be06dc7202f730e08e0900e909e83e04dc7702f735e0961300e909e88e045cf404f721e0be13000900")


def test_sample_packet():
    p = decode_input_packet(SAMPLE, SAMPLE_BITS)
    assert p.leftover_bits == 0 and not p.compressed and not p.one_shots
    frames = [c["Frame"]["Value"] for c in p.commands]
    assert frames == list(range(1494, 1502)), frames
    first, last = p.commands[0]["Input"], p.commands[-1]["Input"]
    assert (first["Buttons"], first["ThrottleX"], first["RotationPitch"], first["RotationYaw"]) == \
        ([0, 0, 0], 0, 9392, -7287)
    assert (last["Buttons"], last["ThrottleX"], last["RotationYaw"]) == ([4096, 0, 512], -127, -13271)
    assert p.commands[0]["RewindSeconds"] == 0.75


def test_tracker_logs_changes_once():
    t = InputTracker(clock=lambda: 0.0)
    _, fresh, lines, err = t.feed(SAMPLE, SAMPLE_BITS)
    assert err is None and len(fresh) == 8 and t.last_frame == 1501
    assert any("buttons 12,73" in l for l in lines)
    _, fresh, lines, err = t.feed(SAMPLE, SAMPLE_BITS)      # repeats are not new
    assert err is None and fresh == [] and lines == []
    _, _, _, err = t.feed(SAMPLE[:20], 160)
    assert err and t.failed == 1


class Changes:
    """Writes a value the way the game does: "changed?" answers as run-length codes (input_decode._Q reads them)."""
    RUNS = {1: "01", 3: "001", 2: "0001", 5: "00001", 4: "000001", 6: "00000001"}    # so often unchanged, then changed

    def __init__(self):
        self.w, self.unchanged = BitWriter(), 0
        self.raw("0")                                        # not tagged

    def raw(self, bits):
        for b in bits:
            self.w.write_bit(int(b))

    def same(self, times=1):
        self.unchanged += times

    def changed(self):
        self.raw(self.RUNS[self.unchanged] if self.unchanged else "1")
        self.unchanged = 0

    def number(self, value, wide=32):
        self.changed()
        self.raw("1100")                                     # the longest form of a difference, plus
        self.w.write_bits(value, wide)

    def asset(self, number):
        self.changed(), self.changed()
        self.w.write_bits(number & 0xffffffff, 32), self.w.write_bits(number >> 32, 32)

    def typed(self, name, members):
        """A value of one of the game's own types: three answers, the type store 1, the type's number, the members."""
        self.changed(), self.changed(), self.changed()
        self.raw("001" "1110" "1")
        self.w.write_bits((1 << 64) - int(window_actions.type_key(name), 16), 64)
        for kind, value in members:
            if kind == "map" and value:
                self.changed()                               # the map is not as it was
                for key, entry in value.items():
                    if key == "taken out":
                        continue
                    self.changed()                           # one more
                    self.asset(key)
                    self.box(*entry) if entry else self.empty_box()
                self.same(1 if value.get("taken out") else 2)        # no more; none taken out
                if value.get("taken out"):
                    self.changed()                           # "one more" in the second pass: never seen, refused
            elif kind == "text" and value == "":
                self.changed(), self.raw("0")                # MEASURED: the game sends its empty search text so
            elif kind == "text" and value:
                self.changed(), self.raw("1" "0"), self.w.write_bits(len(value), 8)      # not empty; its length in 8 bits
                self.w.write_bytes(value.encode("utf-16-le"))
            elif not value:
                self.same()
            elif kind == "asset":
                self.asset(value)
            elif kind == "bool":
                self.changed(), self.raw("1")
            else:
                self.typed(kind, value)

    def empty_box(self):
        self.changed(), self.changed(), self.raw("100"), self.w.write_bits(32, 8)        # the box, its kind
        self.same()                                          # READ 149e9d870: no value in it, and none before

    def box(self, name, members, kind=32, wrapper=0x3E2BAB22):
        self.changed(), self.changed()                       # the box, its kind
        self.raw("100"), self.w.write_bits(kind, 8)          # the kind's number in a length's 8-bit form
        self.changed(), self.changed()                       # the pointer in it, its type
        self.raw("1"), self.w.write_bits(wrapper, 32)        # there is a value; the wrapper's type
        self.typed(name, members)


STATE, PER_GROUP, PER_SET = (f"STU_ChallengeManagerInterfaceState{tail}" for tail in ("", "_PerGroup", "_PerSet"))
PERSONAL, ACHIEVEMENTS, EXPLORATION, ALL, CRITERIA = (0x1122334455667700 + n for n in range(1, 6))    # made-up file numbers


def challenges_click(groups, selected=PERSONAL, text="", number=6, frame=7700, **box):
    """The Challenges window's "Exit to Server" as the game writes it (the layout MEASURED on the owner's records of
    24 December 2026, with made-up numbers) -> a BitReader. `groups`: {group: (selected set, {set: criteria})}; a group
    with None has an empty box; "taken out": True adds a yes in the map's second pass."""
    c = Changes()
    c.changed(), c.changed(), c.number(number), c.changed(), c.number(frame)
    c.same()                                                 # no UserWidgetInputs
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()
    c.changed(), c.changed(), c.changed()
    c.number(3), c.number(17), c.number(6, 16)
    per_group = {}
    for group, entry in groups.items():
        if group == "taken out" or entry is None:            # passed on to the writer: the refusal, an empty box
            per_group[group] = entry
            continue
        chosen, sets = entry
        per_set = {s: (PER_SET, [("asset", criteria)]) for s, criteria in sets.items()}
        per_group[group] = (PER_GROUP, [("bool", 0), ("asset", chosen), ("map", per_set), ("typed", 0)])
    state = [("asset", selected), ("map", per_group), ("list", 0), ("text", text), ("bool", True)]
    if box:                                                  # one value in a box the game was never seen to send
        c.typed("_+DR_Player_ChallengesPanel+RootScript_Proxy0+OutLink0", [])
        c.changed(), c.changed(), c.changed(), c.raw("001" "1110" "1")
        c.w.write_bits((1 << 64) - int(window_actions.type_key(STATE), 16), 64)
        c.asset(selected), c.changed(), c.changed(), c.asset(PERSONAL), c.box(PER_GROUP, [("bool", 0)], **box)
    else:
        c.typed("_+DR_Player_ChallengesPanel+RootScript_Proxy0+OutLink0", [(STATE, state)])
        c.same()
        c.changed()
    return BitReader(c.w.to_bytes(), c.w.num_bits)


def read_click(r):
    return input_decode._Reader(r).value(input_decode.ONE_SHOT, input_decode._default(input_decode.ONE_SHOT))


def test_a_map_in_a_map_reads_to_the_last_bit():
    """The record the Challenges window sends with every tab: a map of groups, and in each group a map of sets."""
    groups = {PERSONAL: (EXPLORATION, {EXPLORATION: CRITERIA}), ACHIEVEMENTS: (ALL, {})}
    for text in ("", None):                                  # the search text sent as empty, and left as it was
        shot = read_click(challenges_click(groups, selected=ACHIEVEMENTS, text=text))
        state = shot["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]
        value = state["Value"]
        assert state["Name"] == STATE and value["SelectedGroup"] == ACHIEVEMENTS and value["GroupByChallengeSet"] == 1
        assert value["TrackedChallengeCriteria"] == [] and value["SearchString"] == ""
        assert sorted(value["PerGroup"]) == [PERSONAL, ACHIEVEMENTS]
        personal, achievements = (value["PerGroup"][g] for g in (PERSONAL, ACHIEVEMENTS))
        assert personal["Name"] == PER_GROUP and personal["Type"] == window_actions.type_key(PER_GROUP)
        assert personal["Value"]["SelectedSet"] == EXPLORATION and personal["Value"]["ShowGrid"] == 0
        assert personal["Value"]["Summary"] is None and achievements["Value"] == dict(
            ShowGrid=0, SelectedSet=ALL, PerSet={}, Summary=None)
        inner = personal["Value"]["PerSet"][EXPLORATION]
        assert inner["Name"] == PER_SET and inner["Value"] == {"SelectedChallengeCriteria": CRITERIA}
        from ds.world import challenge_list
        assert challenge_list.chosen_set(value) == ALL and challenge_list.chosen_set({}) == 0
        assert challenge_list.chosen_set({"SelectedGroup": 5, "PerGroup": {5: None}}) == 0
    r = challenges_click(groups)
    read_click(r)
    assert r.bits_left == 0                                  # nothing over: the end bit was the last one


def test_a_typed_text_behind_the_map_stays_out_of_the_log():
    """The search text of the window is what the player typed. It is read now (it stood behind the map), and it must not
    reach the log line or the decode log: only how long it is."""
    from ds import decode_log
    secret = "Qzx vwk 17"
    r = challenges_click({PERSONAL: (EXPLORATION, {})}, text=secret)
    shot = read_click(r)
    data = shot["ClientOnlyExitInputs"][0]["Data"]
    assert r.bits_left == 0 and data["Value"]["InterfaceState"]["Value"]["SearchString"] == secret
    line = input_decode.describe_one_shot(shot)
    assert secret not in line and f"a text of {len(secret)} characters" in line, line
    assert secret not in json.dumps(decode_log.without_texts(data["Value"]))
    assert str(PERSONAL) in line and "ChallengeManagerInterfaceState_PerGroup" in line     # the map is in the line


def test_an_empty_box_and_an_entry_taken_out():
    """READ in the game's writer, never seen from the game: a box with nothing in it is one "unchanged" where the value's
    type would stand, and gives None. An entry taken out cannot be in a one-shot: refused, with what was read before it."""
    r = challenges_click({PERSONAL: None, ACHIEVEMENTS: (ALL, {})})
    value = read_click(r)["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]["Value"]
    assert r.bits_left == 0 and value["PerGroup"][PERSONAL] is None and value["PerGroup"][ACHIEVEMENTS]["Value"]["SelectedSet"] == ALL
    try:
        read_click(challenges_click({PERSONAL: (EXPLORATION, {}), "taken out": True}))
        raise AssertionError("read, though an entry was taken out")
    except input_decode.InputDecodeError as e:
        assert "taken out of a map" in str(e), e
        state = e.partial["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]["Value"]
        assert state["PerGroup"][PERSONAL]["Value"]["SelectedSet"] == EXPLORATION        # what was read stays


def test_values_inside_one_another_without_end_are_stopped():
    """A message read out of step can name a value inside itself for ever. The reader stops with its own error, which
    read_input_packet turns into "read in part"; it does not run out of stack."""
    c = Changes()
    c.changed(), c.changed(), c.number(6), c.changed(), c.number(7700), c.same()
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()
    c.changed(), c.changed(), c.changed(), c.number(3), c.number(17), c.number(6, 16)
    key = (1 << 64) - int(window_actions.type_key("_+DR_Player_ChallengesPanel+RootScript_Proxy0+OutLink0"), 16)
    for _ in range(600):                                     # its one member InterfaceState is again a value of this type
        c.changed(), c.changed(), c.changed(), c.raw("001" "1110" "1"), c.w.write_bits(key, 64)
    try:
        read_click(BitReader(c.w.to_bytes(), c.w.num_bits))
        raise AssertionError("read to the end")
    except input_decode.InputDecodeError as e:
        assert "inside one another" in str(e), e


def test_what_was_never_seen_is_refused_not_guessed():
    """A box of another kind, another wrapper: the click is read in part as before, with what stood in front of it."""
    for box, word in ((dict(kind=7), "of kind 7"), (dict(wrapper=0x12345678), "wrapper 12345678")):
        try:
            read_click(challenges_click({}, **box))
            raise AssertionError("read, though this form was never seen")
        except input_decode.InputDecodeError as e:
            assert word in str(e), e
            state = e.partial["ClientOnlyExitInputs"][0]["Data"]["Value"]["InterfaceState"]["Value"]
            assert state["SelectedGroup"] == PERSONAL and state["PerGroup"] == {}
    # a length that starts 111: the game cannot write it (146f32ed0 writes 110 and 32 bits), so it stays an error
    w = BitWriter()
    for b in "111":
        w.write_bit(int(b))
    try:
        input_decode._read_array_len_delta(BitReader(w.to_bytes(), w.num_bits))
        raise AssertionError("a length 111 was read")
    except input_decode.InputDecodeError:
        pass


def test_the_types_of_the_maps_are_listed():
    window_actions.load()
    kinds = {name: dict((m, k) for m, k, _ in members) for name, members in window_actions.TYPES.values()}
    assert kinds[STATE]["PerGroup"] == "map" == kinds[PER_GROUP]["PerSet"] and kinds[PER_GROUP]["Summary"] == "typed"
    assert list(kinds[PER_SET]) == ["SelectedChallengeCriteria"] and kinds[STATE + "_Summary"]["IsSelected"] == "bool"
    assert window_actions._member("M", "Map<\r\nAsset<STUI<X>>,\r\nY\r\n>", [])[1:] == ("map", ("asset", None))
    assert window_actions._member("M", "Map<Number, Y>", [])[1] == "opaque"            # a key that was never seen


def test_the_owners_stored_messages():
    """The messages the server had kept as unreadable in the owner's two sessions of 24 December 2026 (18 of them, on
    this computer only: logs/ is not in Git). Nothing of them is printed or kept here. Skipped where they are not."""
    logs = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs")
    found = 0
    for run, stored in (("respond-20261224-011759", 13), ("respond-20261224-141647", 5)):
        before = found
        for path in glob.glob(os.path.join(logs, run, "unknown_messages.private.jsonl")):
            for line in open(path, encoding="utf-8"):
                row = json.loads(line) if line.strip() else {}
                if not row.get("hex") or not str(row.get("kind", "")).startswith("input"):
                    continue
                pkt = input_decode.read_input_packet(bytes.fromhex(row["hex"]), row["bits"])
                assert pkt.problem is None and pkt.leftover_bits == 0 and pkt.one_shots, (run, pkt.problem)
                found += 1
        assert found - before in (0, stored), (run, found - before)          # all of a run's, or the run is not here
    return found

# --- what one member that cannot be read costs (the module text of input_decode.py) --------------------------------
# The game's own message of run 021645, as tests/test_pickup.py has it: one command, and one one-shot (Id 1) with two
# exits whose values are of one type.
PICKUP_BITS = 677
PICKUP = bytes.fromhex(
    "43060b0a047c4403be05000000000000000000000000000000a4573a101fce1670311570024e688011cf406642e7352acdd16be445ac390fda68a07a13"
    "00c0339099d0798d4a73f41a79116b4ea2f9024c27000010")
NOT_KNOWN = "1" * 40            # stands where a member without a reading has its bits: whatever they are, nobody looks
TAB, CROUCH = 12, 73            # two of the keys of SAMPLE


def command(frame, held=(), unchanged=14, behind=""):
    """The first input command of a message, as tests/test_rejoin.input_packet writes it: the frame number, the keys held.
    Behind the keys the answers come from the server's own writer (producer._write_run): 14 members left as they were and
    the end; or 11 and then "ImguiInputEvents changed", the one member of a command that has no reading."""
    w = BitWriter()
    for b in (0, 1, 1,  1, 1,  1, 1, 0, 0):                  # value, whole, element; Frame, Value; int32, 32-bit form
        w.write_bit(b)
    w.write_bits(frame, 32)
    for b in (1, 1, 1):                                      # Input changed; Buttons changed, and their number
        w.write_bit(b)
    w.write_bits(96, 32)
    for word in range(3):
        w.write_bits(sum(1 << b % 32 for b in held if b // 32 == word), 32)
    producer._write_run(w, unchanged)
    for b in behind:
        w.write_bit(int(b))
    return w


def next_command(unchanged=6, behind=""):
    """A command behind another one, one frame on and nothing else changed (the seven of SAMPLE behind its first are of
    this form): the frame number as a difference in 8 bits, then 6 members left as they were and the end; or 3 and then
    "ImguiInputEvents changed"."""
    w = BitWriter()
    for b in (0, 1, 1,  1, 1,  0, 0):                        # value, whole, element; Frame, Value; 8-bit form, plus
        w.write_bit(b)
    w.write_bits(1, 8)
    producer._write_run(w, unchanged)
    for b in behind:
        w.write_bit(int(b))
    return w


def click(number, frame, name="WidgetClicked", left_as_they_were=2):
    """A one-shot with one click in a window, in the form of the recorded ones (tests/test_clicks.py, run 140234)."""
    c = Changes()
    c.changed(), c.changed(), c.number(number), c.changed(), c.number(frame)
    c.changed(), c.changed(), c.raw("00"), c.w.write_bits(1, 4), c.same()        # UserWidgetInputs: one, nothing to compare
    c.changed(), c.changed(), c.changed(), c.number(3), c.number(9), c.number(3, 16)
    c.changed(), c.raw("10"), c.w.write_bits(len(name), 8), c.w.write_bytes(name.encode("utf-16-le"))
    c.same(left_as_they_were), c.changed()                   # no Parameters, no ClientOnlyExitInputs; the end
    return c.w


def message(commands, shots=(), says=None):
    """The game's channel-3 message. `says`: so many bits fewer in its envelope than it holds."""
    w = BitWriter()
    w.write_bit(0)                                           # not compressed
    for part in (commands, shots):
        bunch.write_serialize_int_packed(w, len(part))
        for one in part:
            producer.append_bits(w, one)
    out = BitWriter()
    bunch.write_serialize_int_packed(out, 1)
    bunch.write_serialize_int_packed(out, w.num_bits - (says or 0))
    producer.append_bits(out, w)
    return out.to_bytes(), out.num_bits


class no_reading_for:
    """For the length of a `with`: the reader has no reading for this member of a table (kind "opaque"), as it has none
    for ImguiInputEvents. So a message of the game's own holds a member that cannot be read, and not one bit of it is
    made up."""

    def __init__(self, table, name):
        self.table, self.at = table, [m[0] for m in table].index(name)

    def __enter__(self):
        self.real = self.table[self.at]
        self.table[self.at] = (self.real[0], "opaque", None)

    def __exit__(self, *_):
        self.table[self.at] = self.real


def frames(commands):
    return [c["Frame"]["Value"] for c in commands]


def test_a_command_that_stops_at_a_member_without_a_reading_keeps_its_keys():
    """The fault: a command with ImguiInputEvents changed was dropped whole, though its frame, keys and look stand in
    front of that member. Its frame was never confirmed, so the game sent it again in front of everything else: no key
    and no click reached the server any more. Now it counts, and what stood behind it comes with the next message."""
    stopped = message([command(501, (TAB, CROUCH), unchanged=11, behind=NOT_KNOWN)], [click(1, 500)])
    p = input_decode.read_input_packet(*stopped)
    assert p.part == "command" and p.member == "ImguiInputEvents" and p.no_reading and not p.commands and not p.one_shots
    assert "ImguiInputEvents changed: not modelled" in p.problem and p.unfinished["Frame"]["Value"] == 501
    try:
        decode_input_packet(*stopped)
        raise AssertionError("the strict form read it")
    except input_decode.NotModelled:
        raise AssertionError("the strict form tells no kinds apart")
    except input_decode.InputDecodeError:
        pass
    t = InputTracker(clock=lambda: 0.0)
    _, fresh, _, err = t.feed(*message([command(500)]))
    assert err is None and frames(fresh) == [500]
    pkt, fresh, lines, err = t.feed(*stopped)
    assert frames(fresh) == [501] and input_decode.button_bits(fresh[0]["Input"]["Buttons"]) == [TAB, CROUCH]
    assert fresh[0]["NotRead"] == ["ImguiInputEvents", "DSSyncHash", "ButtonPressCounts"] and "NotRead" not in pkt.unfinished
    assert t.last_frame == 501 and (t.decoded, t.partly, t.failed) == (1, 1, 0)      # its frame is confirmed (server.py)
    assert "are used" in err and any("buttons 12,73" in line for line in lines), (err, lines)
    assert pkt.one_shots == [] and pkt.new_one_shots == [] and t.last_one_shot == 0   # behind it: not looked for
    _, fresh, lines, err = t.feed(*stopped)                  # the game repeats it until the confirmation arrives
    assert fresh == [] and lines == [] and err and t.last_frame == 501
    pkt, fresh, _, err = t.feed(*message([command(502, (TAB,))], [click(1, 500)]))   # confirmed: dropped by the game
    assert err is None and frames(fresh) == [502] and [s["Id"] for s in pkt.new_one_shots] == [1]
    # The same in a command that is not the first: the ones in front count as ever, and this one with them. Its keys are
    # those of the command before it, and that is read, not taken for granted: the answer "Input unchanged" stands there.
    t = InputTracker(clock=lambda: 0.0)
    pkt, fresh, _, err = t.feed(*message([command(700, (TAB,)), next_command(), next_command(3, NOT_KNOWN), next_command()],
                                         [click(1, 699)]))
    assert frames(pkt.commands) == [700, 701] and frames(fresh) == [700, 701, 702] and t.last_frame == 702 and "are used" in err
    assert [input_decode.button_bits(c["Input"]["Buttons"]) for c in fresh] == [[TAB]] * 3 and "NotRead" not in fresh[1]
    assert pkt.new_one_shots == []                           # nor is the command behind it (703) looked for


def test_a_message_of_the_games_own_with_a_member_that_has_no_reading():
    """SAMPLE, not one bit changed; the reader is told it has no reading for the last member of a command. What it gives
    for the first command is, member for member, what the whole reading gives."""
    whole = decode_input_packet(SAMPLE, SAMPLE_BITS).commands
    with no_reading_for(input_decode.INPUT_COMMAND, "ButtonPressCounts"):
        t = InputTracker(clock=lambda: 0.0)
        pkt, fresh, lines, err = t.feed(SAMPLE, SAMPLE_BITS)
    assert pkt.part == "command" and pkt.member == "ButtonPressCounts" and pkt.no_reading and pkt.commands == []
    assert frames(fresh) == [1494] == [t.last_frame] and fresh[0]["NotRead"] == ["ButtonPressCounts"] and "are used" in err
    assert all(fresh[0][name] == whole[0][name] for name in InputTracker.ACTED_ON)
    assert fresh[0]["ButtonPressCounts"] != whole[0]["ButtonPressCounts"]              # not read, and it says so
    assert decode_input_packet(SAMPLE, SAMPLE_BITS).commands == whole                  # the table is as it was
    # No reading for the look to the side: the keys stand in front of it, the look does not. A command without its look
    # is not one the server may act on, and a look that is taken from the command before is a guess: not used.
    with no_reading_for(input_decode.PLAYER_SIM_INPUT, "RotationYaw"):
        t = InputTracker(clock=lambda: 0.0)
        pkt, fresh, lines, err = t.feed(SAMPLE, SAMPLE_BITS)
    assert pkt.member == "Input" and pkt.no_reading and pkt.unfinished["Input"]["Buttons"] == whole[0]["Input"]["Buttons"]
    assert fresh == [] and lines == [] and t.last_frame == -1 and t.failed == 1 and "are used" not in err


def test_bits_that_are_not_as_expected_prove_nothing():
    """A command that stops because its bits are not as the reader expects them (here a length no writer of the game's
    can write) was read out of step somewhere in front of that: its keys are not proven, it is not used and its frame is
    not confirmed. As before."""
    t = InputTracker(clock=lambda: 0.0)
    t.feed(*message([command(500)]))
    pkt, fresh, _, err = t.feed(*message([command(501, (TAB,), unchanged=13, behind="1" "111")], [click(1, 500)]))
    assert pkt.member == "ButtonPressCounts" and not pkt.no_reading and "array length prefix 111" in err
    assert fresh == [] and t.last_frame == 500 and t.failed == 1 and pkt.new_one_shots == []


def test_what_stands_behind_it_in_the_same_one_shot_is_not_looked_for():
    """An exit's value of a type the reader does not know, in a message of the game's own (the type is taken off the
    list, the bits are as they came). Used: the command, the click of the one-shot in front of it, the exit's source,
    the one-shot's Id (so it is confirmed and the game drops it). Not found: that exit's LinkIndex and the second exit,
    which come only once; and for this one message the click behind it, which the game sends again."""
    whole = input_decode.read_input_packet(PICKUP, PICKUP_BITS)
    exits = whole.one_shots[0]["ClientOnlyExitInputs"]
    kind, = {e["Data"]["Type"] for e in exits}
    assert whole.problem is None and len(exits) == 2 and whole.one_shots[0]["Id"] == 1
    known = dict(window_actions.TYPES)
    try:
        del window_actions.TYPES[kind]
        t = InputTracker(clock=lambda: 0.0)
        pkt, fresh, _, err = t.feed(PICKUP, PICKUP_BITS)
        half, = pkt.new_one_shots
        assert kind in err and len(fresh) == 1 and pkt.part == "one-shot" and pkt.member == "ClientOnlyExitInputs"
        assert half["Id"] == 1 == t.last_one_shot and half["Unread"] and len(half["ClientOnlyExitInputs"]) == 1
        assert half["ClientOnlyExitInputs"][0]["SourceNodeId"] == exits[0]["SourceNodeId"]
        assert half["ClientOnlyExitInputs"][0]["Data"] == {"TypeStore": exits[0]["Data"]["TypeStore"], "Type": kind}
        assert "not read to its end" in input_decode.describe_one_shot(half)
        # the game's own one-shot (its bits run from where it starts to the end of the message) between two clicks
        r = BitReader(PICKUP, PICKUP_BITS)
        r.read_bits(pkt.part_bit)
        real = BitWriter()
        real.write_bits(r.read_bits(r.bits_left), PICKUP_BITS - pkt.part_bit)
        both = message([command(900)], [click(0, 899), real, click(2, 899)])
        t = InputTracker(clock=lambda: 0.0)
        t.last_one_shot = -1                                 # the stand-in's first click has the Id 0
        pkt, fresh, _, err = t.feed(*both)
        assert frames(fresh) == [900] and [(s["Id"], bool(s.get("Unread"))) for s in pkt.new_one_shots] == [(0, False), (1, True)]
        assert t.last_one_shot == 1                          # confirmed with the next world message; then the game sends
        pkt, _, _, err = t.feed(*message([command(901)], [click(2, 899)]))
        assert err is None and [s["Id"] for s in pkt.new_one_shots] == [2]
    finally:
        window_actions.TYPES.clear()
        window_actions.TYPES.update(known)
    pkt = input_decode.read_input_packet(*both)              # with the type on the list: all three at once
    assert pkt.problem is None and [s["Id"] for s in pkt.one_shots] == [0, 1, 2]
    assert pkt.one_shots[1]["ClientOnlyExitInputs"] == exits


def test_nothing_is_read_behind_the_bits_the_message_says_it_has():
    """The envelope names the number of bits. A reading that runs on behind them reads what is not the message's. A
    one-shot that is read but for its end is kept as read in part, with its Id: one that is dropped is never confirmed,
    and the game sends it again in front of every later click."""
    r = BitReader(PICKUP, PICKUP_BITS)
    header, n = input_decode.read_varint(r), input_decode.read_varint(r)
    held = r.read_bits(n)
    assert r.bits_left == 0
    for fewer, exits in ((1, 2), (2, 2), (60, 2), (200, 1), (400, None)):
        w = BitWriter()
        bunch.write_serialize_int_packed(w, header)
        bunch.write_serialize_int_packed(w, n - fewer)
        end = w.num_bits + n - fewer
        w.write_bits(held, n)                                # all of them: the message holds more than it says
        t = InputTracker(clock=lambda: 0.0)
        pkt, fresh, _, err = t.feed(w.to_bytes(), w.num_bits)
        assert err and "read past end" in err and pkt.problem_bit == end and pkt.part == "one-shot", (fewer, err)
        assert len(fresh) == 1 and pkt.commands[0]["Frame"] == fresh[0]["Frame"]             # the command in front counts
        if exits is None:
            assert pkt.new_one_shots == [] and t.last_one_shot == 0
        else:
            shot, = pkt.new_one_shots
            assert shot["Id"] == 1 == t.last_one_shot and shot["Unread"] and len(shot["ClientOnlyExitInputs"]) == exits
    # The same for an end that is there and is not as expected: a click with one answer more than it has members. Until
    # 24 December 2026 such a one-shot was dropped whole and never confirmed, and no click behind it was ever read.
    t = InputTracker(clock=lambda: 0.0)
    pkt, fresh, _, err = t.feed(*message([command(500)], [click(1, 499, left_as_they_were=3), click(2, 499)]))
    shot, = pkt.new_one_shots
    assert "left over at the end" in err and frames(fresh) == [500] and pkt.member == "" and not pkt.no_reading
    assert shot["Id"] == 1 == t.last_one_shot and shot["Unread"] and shot["UserWidgetInputs"][0]["PulseName"] == "WidgetClicked"
    pkt, _, _, err = t.feed(*message([command(501)], [click(2, 499)]))           # confirmed and gone: the one behind it
    assert err is None and [s["Id"] for s in pkt.new_one_shots] == [2]


def test_damaged_messages_never_raise_and_never_read_past_their_end():
    """4,000 damaged copies of the game's own messages and of built ones, through the tracker and the two log lines:
    flipped bits, a message cut short, a run of random bytes. Whatever they hold, nothing may come out as an exception
    (the server's loop would lose the whole message), and no reading may stand behind the message's last bit."""
    import random
    state = challenges_click({PERSONAL: (EXPLORATION, {EXPLORATION: CRITERIA}), ACHIEVEMENTS: (ALL, {})}, text="Qzx vwk 17")
    record = BitWriter()
    record.write_bits(state.read_bits(state.bits_left), state._numbits)
    whole = [(SAMPLE, SAMPLE_BITS), (PICKUP, PICKUP_BITS),
             message([command(500, (TAB,)), next_command(), next_command()], [click(1, 499), record, click(3, 499)]),
             message([command(500), next_command(3, NOT_KNOWN)], [click(1, 499)])]
    assert [input_decode.read_input_packet(*m).problem is None for m in whole] == [True, True, True, False]
    rng, problems = random.Random(11), 0
    for n in range(4000):
        data, bits = whole[n % len(whole)]
        data, how = bytearray(data), rng.randrange(4)
        if how == 0:
            for _ in range(rng.randrange(1, 5)):
                k = rng.randrange(bits)
                data[k >> 3] ^= 1 << (k & 7)
        elif how == 1:
            bits = rng.randrange(bits)
        elif how == 2:
            k = rng.randrange(len(data))
            data[k:k + 11] = bytes(rng.randrange(256) for _ in data[k:k + 11])
        else:
            k = rng.randrange(bits)
            data[k >> 3] ^= 1 << (k & 7)
            bits = rng.randrange(bits // 2, bits + 1)
        t = InputTracker(clock=lambda: 0.0)
        pkt, fresh, lines, err = t.feed(bytes(data), bits)           # an exception here fails the test
        assert pkt.problem_bit <= bits and pkt.leftover_bits >= 0 and bool(err) == bool(pkt.problem), (n, how)
        assert all(isinstance(c["Frame"]["Value"], int) and isinstance(c["Input"]["Buttons"], list) for c in fresh)
        for c in fresh:
            input_decode.describe(c)
        for shot in pkt.new_one_shots:
            input_decode.describe_one_shot(shot)
            assert isinstance(shot["UserWidgetInputs"], list) and isinstance(shot["ClientOnlyExitInputs"], list), (n, how)
            assert all(isinstance(c["NodeId"]["Data"]["EntityId"], int) and isinstance(c["PulseName"], str)
                       and isinstance(c["Parameters"], list) for c in shot["UserWidgetInputs"]), (n, how)
            assert all(isinstance(a["SourceNodeId"]["Data"]["EntityId"], int) and isinstance(a["LinkIndex"], int)
                       and isinstance(a.get("Data"), (dict, type(None))) for a in shot["ClientOnlyExitInputs"]), (n, how)
        problems += bool(err)
    assert 2000 < problems < 4000, problems                  # both happen: damage that is noticed, and damage that is not


def test_the_decode_log_takes_a_member_that_was_not_read_for_unchanged():
    """The decode log compares each command's press counts with the last. Those of a command that stopped in front of
    them are not read (an empty list): they are not a change, and the counts of the next command are compared with the
    last ones that were read."""
    import collections
    import types
    from ds import decode_log
    t = InputTracker(clock=lambda: 0.0)
    _, (half,), _, _ = t.feed(*message([command(501, (TAB,), unchanged=11, behind=NOT_KNOWN)]))
    wrote = []
    log = types.SimpleNamespace(held=(TAB,), moving="", counts=[0, 4, 0], pressed=collections.Counter(), odd={},
                                files={"actions": types.SimpleNamespace(add=wrote.append)},
                                _held=decode_log.DecodeLog._held, _count=lambda *_: None)
    decode_log.DecodeLog._command(log, 1.0, 7, half)
    assert half["ButtonPressCounts"] == [] and log.counts == [0, 4, 0] and wrote == [], wrote
    decode_log.DecodeLog._command(log, 1.1, 8, dict(half, ButtonPressCounts=[0, 5, 0], NotRead=[]))
    assert log.counts == [0, 5, 0] and len(wrote) == 1 and list(wrote[0]["pressed so often"].values()) == [5], wrote


if __name__ == "__main__":
    test_sample_packet(); test_tracker_logs_changes_once()
    test_a_map_in_a_map_reads_to_the_last_bit(); test_what_was_never_seen_is_refused_not_guessed()
    test_a_typed_text_behind_the_map_stays_out_of_the_log(); test_an_empty_box_and_an_entry_taken_out()
    test_values_inside_one_another_without_end_are_stopped()
    test_the_types_of_the_maps_are_listed()
    test_a_command_that_stops_at_a_member_without_a_reading_keeps_its_keys()
    test_a_message_of_the_games_own_with_a_member_that_has_no_reading(); test_bits_that_are_not_as_expected_prove_nothing()
    test_what_stands_behind_it_in_the_same_one_shot_is_not_looked_for()
    test_nothing_is_read_behind_the_bits_the_message_says_it_has()
    test_damaged_messages_never_raise_and_never_read_past_their_end()
    test_the_decode_log_takes_a_member_that_was_not_read_for_unchanged()
    print("ok;", test_the_owners_stored_messages(), "of the owner's stored messages read whole (0: they are not on this computer)")
