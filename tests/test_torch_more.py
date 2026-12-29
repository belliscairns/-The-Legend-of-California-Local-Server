"""More of the light in the left hand (ds/world/torch_more.py): the second light, the sound, the lantern, the burning time
and a light over a leave, in the whole server with a stand-in for the game. No port is opened, no game is started.
Standalone: PYTHONPATH=. python tests/test_torch_more.py [part of a name]"""
import ast
import hashlib
import json
import logging
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ds.world import gameplay, producer as P, quick_slots as Q, spawns, torch as T, torch_more as M  # noqa: E402
from ds.world.inventory import AssetRef, Optional_  # noqa: E402
from tests.test_everything import switches  # noqa: E402
from tests.test_persistence import One  # noqa: E402
from tests.test_quick_slots import ON, banner, body, given, started, tap as tap_  # noqa: E402
from tests.test_rejoin import Clock  # noqa: E402
from tests.test_trade_play import Started  # noqa: E402

LIGHT = 48


def at_hand(server) -> None:
    """The player puts the light of the backpack into its slot when that is empty (a right click does it): T fetches none by itself."""
    q = server.quick_slots
    if q is not None and "light" not in q.held:
        for key in ("torch", M.LANTERN):
            if q.fetch("light", key):
                return q.changed()


def tap(g, key, *seconds):
    if key == LIGHT:
        at_hand(g.server)
    tap_(g, key, *seconds)
MINE = ("ALTA_TORCH_GLOW", "ALTA_TORCH_SOUND", "ALTA_TORCH_LANTERN", "ALTA_TORCH_REJOIN", "ALTA_TORCH_BURN")
REAL = dict(ALTA_TORCH="real,light")
BODY = [(7, 976, {}), (9, 9, {})]
NO_WEAR = {**ON, "ALTA_DURABILITY": "0"}                                # as run_everything.bat: nothing wears there


# READ, and written out here as plain numbers on purpose: a member the game does not know crashes it, so the test must
# not take these from the code it tests. emulator_out/swarm4/game-side/reader/out/all_STU.txt 689 to 710 (STU_LightSource,
# type 516) and 2096 to 2112 (STU_StaticMeshParams, type 672); the game's own type table says the same
# (emulator_out/ghidra/out/step6/i1items/global_types.json).
LIGHT_MEMBERS = {0: "LightPosition", 1: "Rotation", 2: "SocketString", 3: "Intensity", 4: "LightColor", 5: "AttenuationRadius",
                 6: "MaxDrawDistance", 7: "MaxDistanceFadeRange", 8: "CastShadows", 9: "IndirectIntensity", 10: "SourceRadius",
                 11: "Temperature", 12: "DistanceFieldShadows", 13: "VolumetricScatteringIntensity", 14: "InnerConeAngle",
                 15: "OuterConeAngle", 16: "LightFunctionMaterial", 17: "LightFallOffExponent", 18: "MineOnly",
                 19: "InverseExposureBlend", 20: "ShadowResolutionScale"}
MESH_MEMBERS = {0: "StaticMesh", 1: "StaticMeshCustomized", 2: "BuildingSchematic", 3: "Prefab", 4: "TEMP_PLA", 5: "RigidBody",
                6: "RigidBodyParams", 7: "DisableCollision", 8: "Scale", 9: "Rotation", 10: "MaterialOverrides",
                11: "DisableNavGeneration", 12: "StaticVFX", 13: "OverrideWithPuppetMesh", 14: "PuppetGraph", 15: "DisableShadowCast"}


def game_file(*path):
    """A file of the game's scripts as text, from this copy or from the server's own folder; None: not on this PC."""
    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        here = os.path.dirname(here)
        found = os.path.join(here, "emulator_out", *path)
        if os.path.exists(found):
            return found
    return None


def members_in_the_games_files(name, type_number):
    """{number: name} of a record as the game's files have it, twice: the scripts as text, and the game's type table."""
    out = []
    text = game_file("swarm4", "game-side", "reader", "out", "all_STU.txt")
    if text:
        rows, inside = {}, False
        for line in open(text, encoding="utf-8", errors="replace"):
            if line.startswith("#### "):
                inside = line.split()[1] == name
            elif inside and (m := re.match(r"  (\d+): (\w+)", line)):
                rows[int(m.group(1))] = m.group(2)
        out.append(("all_STU.txt", rows))
    table = game_file("ghidra", "out", "step6", "i1items", "global_types.json")
    if table:
        rows = json.load(open(table, encoding="utf-8"))[str(type_number)]["members"]
        out.append(("global_types.json", {n: row[0] for n, row in enumerate(rows)}))
    return out


class Log:
    """What the torch writes into the server's log ("ds.torch"), as a hidden run reads it in events.txt."""

    def __enter__(self):
        self.lines, self.log = [], logging.getLogger("ds.torch")
        self.handler, self.level = logging.Handler(logging.INFO), self.log.level
        self.handler.emit = lambda record: self.lines.append(record.getMessage())
        self.log.addHandler(self.handler)
        self.log.setLevel(logging.INFO)
        return self

    def __exit__(self, *_):
        self.log.removeHandler(self.handler)
        self.log.setLevel(self.level)

    def said(self, *words):
        return [line for line in self.lines if any(w in line for w in words)]


def parts():
    return M.with_parts(T.with_parts(BODY, 3), 3)


def numbers(rows):
    return [(row[0], row[1]) for row in rows]


class Heard:
    """What really went to the game: the body's lists of scripts and the things' own scripts."""

    def __enter__(self):
        self.bodies, self.things, self.real = [], [], (P.encode_ds_data, spawns.encode_ds_data)

        def body_spy(instances, *a, **k):
            self.bodies.append(numbers(instances))
            return self.real[0](instances, *a, **k)

        def thing_spy(instances, *a, **k):
            self.things.append(instances)
            return self.real[1](instances, *a, **k)
        P.encode_ds_data, spawns.encode_ds_data = body_spy, thing_spy
        return self

    def __exit__(self, *_):
        P.encode_ds_data, spawns.encode_ds_data = self.real

    def roots(self):
        """The variables of every script 1358 that was sent."""
        return [i["state"]["var_values"] for t in self.things for i in t if i["script"] == T.ROOT]


def test_every_form_is_from_evidence():
    from ds.world import script_state, sim
    from ds.world.body_anim import dictionary_number
    from ds.world.weapons import asset_number, recorded
    lamp, root, manager = recorded(T.LAMP), recorded(T.ROOT), recorded(225)
    assert (lamp["branch_bits"], lamp["var_members"]) == T.LAMP_SHAPE == (6, 1)
    assert (root["branch_bits"], root["var_members"]) == T.ROOT_SHAPE == (5, 15)
    kinds = root["var_kinds"]
    assert kinds[M.IDLE_SOUND] == kinds[10] == kinds[9], "IdleSound is an asset as Effect and AnimGraph are"
    names = script_state.variable_names(sim.ADIC_RECORDS[T.ROOT], 2)
    assert names[M.IDLE_SOUND] == "IdleSound" and names[4] == "AnimString" and names[0] == "MeshParams"
    names = script_state.variable_names(sim.ADIC_RECORDS[225], 2)
    assert manager["var_members"] == M.MANAGER_MEMBERS and names[M.CAST_SHADOW] == "Cast3pShadow"
    assert manager["start_values"][M.CAST_SHADOW] is True, "it starts true: leaving it out of the values would send true"
    assert asset_number(M.SOUNDS["torch"]) == 1466 and asset_number(M.SOUNDS[M.LANTERN]) is None
    assert dictionary_number(M.LANTERN_SOCKET) == 673 and dictionary_number("Lantern") is None
    assert asset_number(T.LIGHTS[M.LANTERN][1]) == 728 and asset_number(T.LIGHTS[M.LANTERN][2]) == 729
    assert T.LIGHT_SOURCE == (516, 21) and max(M.glow_light(True).values) == M.SHADOW_SCALE == 20
    # the numbers are this file's alone: as whole numbers (120080 or 20080.5 elsewhere would be another number)
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ds")
    mine = re.compile(r"(?<![\d.])(?:%s)(?!\d|\.\d)" % "|".join(str(n) for n in (M.GLOW_AT, M.LANTERN_LAMP_AT, M.LANTERN_SOUND)))
    assert (M.GLOW_AT, M.LANTERN_LAMP_AT, M.LANTERN_SOUND) == (20080, 20081, 21100)
    assert all(mine.search(text) for text in ("x = 20080", "(21100, 1)", "range(20081,", "the number 20080.", "at=20081)"))
    assert not any(mine.search(text) for text in ("120080", "200801", "20080.5", "1.21100"))
    for folder, _dirs, files in os.walk(here):
        for name in files:
            if name.endswith(".py") and name != "torch_more.py":
                text = open(os.path.join(folder, name), encoding="utf-8").read()
                assert not mine.search(text), (name, mine.search(text).group(0))
    print("every form is from evidence: OK")


def test_the_member_numbers_are_the_games():
    """A member number the game does not know, or one of another kind, crashes it. So: every number this file sends in a
    light record or a mesh record is pinned here as a plain number with its name, the names are checked against the game's
    own files, and what is built is looked at by plain number, not through torch_more's names."""
    from ds.world.animals import Vector
    from ds.world.party_frame import Color
    from ds.world.producer import Text
    from ds.world.weapons import recorded
    assert recorded(T.LAMP) is not None, "the game's records are read (the socket's word is looked up in them)"
    L, MESH = {name: n for n, name in LIGHT_MEMBERS.items()}, {name: n for n, name in MESH_MEMBERS.items()}
    assert len(LIGHT_MEMBERS) == T.LIGHT_SOURCE[1] == 21 and len(MESH_MEMBERS) == T.MESH_PARAMS[1] == 16
    assert T.LIGHT_SOURCE[0] == 516 and T.MESH_PARAMS[0] == 672
    # 1. torch_more's names for the numbers
    code = {"PLACE": "LightPosition", "SOCKET": "SocketString", "INTENSITY": "Intensity", "COLOUR": "LightColor",
            "RADIUS": "AttenuationRadius", "DRAW": "MaxDrawDistance", "FADE": "MaxDistanceFadeRange", "SHADOWS": "CastShadows",
            "SOURCE": "SourceRadius", "TEMPERATURE": "Temperature", "OUTER": "OuterConeAngle", "EXPONENT": "LightFallOffExponent",
            "SHADOW_SCALE": "ShadowResolutionScale"}
    for ours, theirs in code.items():
        assert getattr(M, ours) == L[theirs], (ours, getattr(M, ours), theirs, L[theirs])
    assert (M.PLACE, M.SOCKET, M.INTENSITY, M.COLOUR, M.RADIUS, M.DRAW, M.FADE, M.SHADOWS, M.SOURCE, M.TEMPERATURE, M.OUTER,
            M.EXPONENT, M.SHADOW_SCALE) == (0, 2, 3, 4, 5, 6, 7, 8, 10, 11, 15, 17, 20)
    assert (M.MESH_SCALE, M.MESH_ROTATION) == (MESH["Scale"], MESH["Rotation"]) == (8, 9)
    # 2. the game's own files say so (when they are on this PC: they are not part of the server)
    found = 0
    for name, number, pinned in (("STU_LightSource", 516, LIGHT_MEMBERS), ("STU_StaticMeshParams", 672, MESH_MEMBERS)):
        for where, rows in members_in_the_games_files(name, number):
            assert {n: text.lower() for n, text in rows.items()} == {n: text.lower() for n, text in pinned.items()}, (where, name, rows)
            found += 1
    text = game_file("swarm4", "game-side", "reader", "out", "all_STU.txt")
    if text:
        text = open(text, encoding="utf-8", errors="replace").read()
        for line in ("  8: CastShadows: Bool()", "  15: OuterConeAngle: Number()", "  17: LightFallOffExponent: Optional<Number>",
                     "  18: MineOnly: Optional<Bool>", "  20: ShadowResolutionScale: Optional<Number>", "  2: SocketString: String()",
                     "  8: Scale: Vec(1, 1, 1)", "  9: Rotation: Rotator()"):
            assert line in text, line
    # 3. what is built, by plain number and by the kind of each value
    def shape(record):
        return {n: type(v) for n, v in record.values.items()}
    whole = {0: Vector, 3: float, 4: Color, 5: float, 6: float, 7: float, 10: float, 11: float, 15: float, 17: Optional_}
    glow, shadow, lantern = M.glow_light(False), M.glow_light(True), M.lantern_light()
    assert shape(glow) == whole, shape(glow)
    assert shape(shadow) == {**whole, 8: bool, 20: Optional_}, shape(shadow)
    assert shape(lantern) == {**whole, 2: Text}, shape(lantern)
    for light in (glow, shadow, lantern):
        assert (light.type_id, light.members) == (516, 21) and 18 not in light.values and 14 not in light.values
    v = shadow.values
    assert (v[0].xyz, v[3], v[5], v[6], v[7], v[10], v[11], v[15], v[17].value, v[8], v[20].value) == (
        (46.33, 85.33, 0.0), 10.0, 1500.0, 8000.0, 6000.0, 1.0, 3500.0, 8.0, 2.0, True, 0.25)
    v = lantern.values
    assert (v[0].xyz, v[2].number, v[3], v[5], v[6], v[7], v[10], v[11], v[15], v[17].value) == (
        (-23.0, 0.0, -9.0), 673, 10.0, 2000.0, 8000.0, 6000.0, 1.0, 4000.0, 8.0, 2.0)
    gameplay._last, gameplay._kept = None, {}
    with started(**REAL, ALTA_TORCH_LANTERN="1") as g:   # the lantern's mesh record, as it goes to the game
        q = g.server.quick_slots
        given(g, "weapon_lantern 1")
        tap(g, LIGHT, 2.5)
        mesh = q.torch.scripts(q.held["light"][0], M.LANTERN)[-1]["state"]["var_values"][0]
        assert (mesh.type_id, mesh.members) == (672, 16) and shape(mesh) == {0: AssetRef, 8: Vector, 9: Vector}, shape(mesh)
        assert mesh.values[0] == AssetRef(728) and mesh.values[8].xyz == (0.7, 0.7, 0.7) and mesh.values[9].xyz == (0.0, 0.0, 270.0)
    print(f"the member numbers are the game's: pinned as plain numbers, {found} of 4 looks into the game's own files: OK")


def test_a_torch_from_wood_to_the_light_on_the_ground():
    """The start file's switches and the new ones: wood and cloth, made by hand, T, the lights, the sound, T again."""
    with Heard() as heard, Started(**{**switches(), "ALTA_GIVE_COMMANDS": "1", **REAL, "ALTA_TORCH_GLOW": "1",
                                      "ALTA_TORCH_SOUND": "1", "ALTA_TORCH_BURN": "1"}) as g:
        s, q = g.server, g.server.quick_slots
        from ds.world import red_message
        red, say = [], red_message.say
        red_message.say = lambda text, seconds=3.0: red.append(text) or say(text, seconds)
        try:
            assert s.gameplay is None or s.gameplay.durability is None, "the start file has no wear of things"
            g.say("/clearinventory")
            tap(g, LIGHT)
            assert not q.torch.lit and red[-1] == "There is no torch in its slot.", red
            for what in ("timber_base 10", "cloth 3"):
                assert g.say("/give " + what, 1.0).startswith("Given")
            assert g.say("/craft torch", 0.5).startswith("Making 1 Torch"), list(s.panels.chat.lines)[-3:]
            g.play(seconds=7.0)
            assert g.bag() == {"torch": 1.0}, g.bag()
            heard.bodies.clear(), heard.things.clear()
            tap(g, LIGHT, 2.5)                           # into the slot, and lit
            assert q.torch.lit and q.key("light") == "torch" and g.bag() == {}
            assert numbers(parts())[2:] == [(T.PART_AT, T.PART), (T.LAMP_AT, T.LAMP), (M.GLOW_AT, T.LAMP)]
            sent = [b for b in heard.bodies if (M.GLOW_AT, T.LAMP) in b]
            assert sent and all(b == sorted(b) and (T.LAMP_AT, T.LAMP) in b and (T.PART_AT, T.PART) in b for b in sent)
            assert heard.roots() and all(v[M.IDLE_SOUND] == AssetRef(1466) for v in heard.roots())
            entity = q.held["light"][0]
            g.play(seconds=10.0)
            assert 98.5 < M.left_of(q, entity, "torch") < 99.2, M.left_of(q, entity, "torch")
            heard.bodies.clear()
            tap(g, LIGHT, 1.0)
            assert not q.torch.lit and parts() is BODY
            assert heard.bodies and not any(n in (T.PART, T.LAMP) for b in heard.bodies[-1:] for _a, n in b)
            assert not g.faults.lines, g.faults.lines
        finally:
            red_message.say = say
    print("wood and cloth, a torch, T, two lights and the sound, T: OK")


def test_lit_while_the_messages_are_full():
    """Note 46 ("torch doesnt work", 26 December 2026): T while the messages had no room. It counted as lit, the weapon was put
    away, and it was never shown, although there was room again a few seconds later. Now it comes as soon as there is some."""
    with Log() as heard, Started(**{**switches(), "ALTA_GIVE_COMMANDS": "1", **REAL}) as g:
        s, q = g.server, g.server.quick_slots
        given(g, "torch 1")
        at_hand(s)
        g.play(seconds=6.0)                              # what the player no longer carries has given its room back
        plain, room = q.held["light"][0], s.world.room_bits
        assert room is not None
        full = s.world.used_bits(wild=False) + 100
        s.world.room_bits = full
        tap(g, LIGHT, 3.0)
        assert q.torch.lit and q.held["light"][0] == plain and parts() is BODY, "lit, and nothing can be shown"
        assert len(heard.said("not shown yet")) == 1, heard.lines             # not one line for each try
        assert plain in s.world.producer.entities and q.key("light") == "torch"
        free = next(iter(q._free))                       # twelve tries later: they did not use up the numbers
        s.world.room_bits += room - full
        g.play(seconds=1.5)
        shown = q.held["light"][0]
        assert shown != plain and free - shown == 1 and q.torch._real() == shown, (plain, shown, free, heard.lines)
        assert {(T.PART_AT, T.PART), (T.LAMP_AT, T.LAMP)} <= set(numbers(parts())) and heard.said("there is room now")
        assert body(g)(225)["var_values"][T.LEFT_ENTITY].entity_id == shown
        g.play(seconds=6.0)                             # two looks of give._tidy
        old = s.world.producer.entities.get(plain)
        assert (old is None or old.leaving) and q.held["light"][0] == shown, "one torch, once"
        tap(g, LIGHT, 1.0)
        assert not q.torch.lit and parts() is BODY
        # put away while it waits: it does not come by itself later
        given(g), q.held.pop("light")
        g.play(seconds=1.0)
        given(g, "torch 1")
        at_hand(s)
        g.play(seconds=6.0)
        plain, room = q.held["light"][0], s.world.room_bits
        s.world.room_bits = full = s.world.used_bits(wild=False) + 100
        tap(g, LIGHT, 1.0), tap(g, LIGHT, 0.5)
        assert not q.torch.lit
        s.world.room_bits += room - full
        g.play(seconds=2.0)
        assert q.held["light"][0] == plain and not q.torch.lit and parts() is BODY
        tap(g, LIGHT, 1.5)
        assert q.torch.lit and q.torch._real() == q.held["light"][0] != plain
        assert not [x for x in g.faults.lines if "[TORCH]" in x and "not shown yet" not in x], g.faults.lines
    print("lit while the messages are full: shown as soon as there is room: OK")


def test_the_second_light_and_its_shadow():
    for word in ("1", "shadow"):
        gameplay._last, gameplay._kept = None, {}
        with Heard() as heard, started(**REAL, ALTA_TORCH_GLOW=word) as g:
            q, now = g.server.quick_slots, body(g)
            given(g, "torch 1")
            tap(g, LIGHT, 2.5)
            rows = parts()
            assert numbers(rows)[2:] == [(T.PART_AT, T.PART), (T.LAMP_AT, T.LAMP), (M.GLOW_AT, T.LAMP)]
            first, second = rows[3][2], rows[4][2]
            # the form of the lamp that is SEEN: the same bits, the same parent, one record of the same type
            assert {k: v for k, v in second.items() if k != "var_values"} == {k: v for k, v in first.items() if k != "var_values"}
            assert second["branch_value"] == 0b10001 and second["parent"] == T.PART_AT
            light, seen = second["var_values"][0], first["var_values"][0]
            assert (light.type_id, light.members) == (seen.type_id, seen.members) == T.LIGHT_SOURCE
            v = light.values
            assert (v[M.INTENSITY], v[M.RADIUS], v[M.TEMPERATURE], v[M.OUTER], v[M.SOURCE]) == (10.0, 1500.0, 3500.0, 8.0, 1.0)
            assert v[M.PLACE].xyz == (46.33, 85.33, 0.0) and isinstance(v[M.EXPONENT], Optional_) and v[M.EXPONENT].value == 2.0
            if word == "shadow":
                assert v[M.SHADOWS] is True and v[M.SHADOW_SCALE].value == 0.25
                assert now(225)["var_values"][M.CAST_SHADOW] is False, "the body casts no shadow of the light in its hand"
            else:
                assert M.SHADOWS not in v and M.SHADOW_SCALE not in v and M.CAST_SHADOW not in now(225)["var_values"]
            assert any((M.GLOW_AT, T.LAMP) in b for b in heard.bodies)
            tap(g, LIGHT, 1.0)
            assert parts() is BODY and M.CAST_SHADOW not in now(225)["var_values"], "out: the start value again"
            # not without the game's own script on the torch: there is no part to hang it on
            os.environ["ALTA_TORCH"] = "pose,hand"
            q.off("slot_light", None)
            tap(g, LIGHT, 2.5)
            assert q.torch.lit and (M.GLOW_AT, T.LAMP) not in numbers(parts())
            assert not g.faults.lines, g.faults.lines
    print("the second light, with and without shadows: OK")


def test_the_lantern():
    for word in ("", "1", "light"):
        gameplay._last, gameplay._kept = None, {}
        with Heard() as heard, started(**REAL, ALTA_TORCH_LANTERN=word, ALTA_TORCH_SOUND="1", ALTA_TORCH_GLOW="1") as g:
            q, now = g.server.quick_slots, body(g)
            given(g, "weapon_lantern 1")
            tap(g, LIGHT, 2.5)
            assert q.torch.lit and q.key("light") == M.LANTERN
            rows, entity = parts(), q.held["light"][0]
            if not word:
                assert rows is BODY and entity not in q.bag.live, "as before: lit, and nothing of it is shown"
                assert M.LANTERN_SOUND not in P.ANNOUNCED and not heard.roots()
                continue
            lamp = [(M.LANTERN_LAMP_AT, T.LAMP)] if word == "light" else []
            assert numbers(rows)[2:] == [(T.PART_AT, T.PART)] + lamp, numbers(rows)
            assert rows[2][2]["branch_value"] == T.PART_ON and rows[2][2]["var_values"][1].entity_id == entity
            scripts = q.torch.scripts(entity, M.LANTERN)
            assert [i["script"] for i in scripts] == [160, 15, T.ROOT] and scripts[0]["interfaces"] == 7
            v = scripts[-1]["state"]["var_values"]
            assert sorted(v) == [0, 4, 7, 8, 9, 11, 12, 13, 14], "no flame and no socket of one: the lantern has neither"
            assert v[0].values[0] == AssetRef(728) and v[9] == AssetRef(729) and v[14] is True and v[12] == 0.1
            assert v[0].values[M.MESH_SCALE].xyz == (0.7, 0.7, 0.7) and v[0].values[M.MESH_ROTATION].xyz == (0.0, 0.0, 270.0)
            assert v[4].number == 19921 and P.ANNOUNCED[19921] == "Lantern"
            assert v[M.IDLE_SOUND] == AssetRef(M.LANTERN_SOUND) and isinstance(P.ANNOUNCED[M.LANTERN_SOUND], int)
            assert heard.roots() and all(r[4].number == 19921 for r in heard.roots()), "it went to the game so"
            assert now(9)["var_values"][T.LEFT_HAND].number == 19921 and now(225)["var_values"][T.LEFT_ENTITY].entity_id == entity
            if lamp:
                light = rows[3][2]["var_values"][0].values
                assert rows[3][2]["branch_value"] == T.LAMP_ON and rows[3][2]["parent"] == T.PART_AT
                assert (light[M.INTENSITY], light[M.RADIUS], light[M.TEMPERATURE]) == (10.0, 2000.0, 4000.0)
                assert light[M.SOCKET].number == 673 and light[M.EXPONENT].value == 2.0 and M.SHADOWS not in light
            wear = g.server.gameplay.durability
            g.play(seconds=10.0)
            assert 198.5 < wear.left(entity) < 199.2, wear.left(entity)
            tap(g, LIGHT, 1.0)
            assert not q.torch.lit and parts() is BODY and T.LEFT_ENTITY not in now(225)["var_values"]
            # the torch beside it is as it was, with its own two lights; the lantern's sound is no longer announced
            q.off("slot_light", None)
            given(g, "torch 1")
            tap(g, LIGHT, 2.5)
            assert numbers(parts())[2:] == [(T.PART_AT, T.PART), (T.LAMP_AT, T.LAMP), (M.GLOW_AT, T.LAMP)]
            assert M.LANTERN_SOUND not in P.ANNOUNCED
            assert not g.faults.lines, g.faults.lines
    print("the lantern: nothing without its switch, mesh and arm with it, its light with `light`: OK")


def test_the_burning_time():
    gameplay._last, gameplay._kept = None, {}
    with started(**{**NO_WEAR, **REAL, "ALTA_TORCH_BURN": "1"}) as g:
        q = g.server.quick_slots
        assert q._wear() is None
        given(g, "torch 1")
        plain = next(row[0] for row in g.server.world.bag.slots.values() if row[1] == "torch")
        tap(g, LIGHT, 2.5)
        entity = q.held["light"][0]
        assert q.torch.lit and entity != plain and plain not in M._lefts(q), "the thing with the game's script has a new number"
        g.play(seconds=10.0)
        left = M.left_of(q, entity, "torch")
        assert 98.5 < left < 99.2, left
        tap(g, LIGHT)
        g.play(seconds=3.0)
        assert M.left_of(q, entity, "torch") >= left - 0.11, "out: it does not burn down"
        assert q.dump()["slots"]["light"] == ["torch", 1.0, M.left_of(q, entity, "torch"), 100.0], q.dump()
        # low, then out
        M._lefts(q)[entity] = 10.25
        tap(g, LIGHT, 4.0)
        assert q.torch.lit and banner() == "Your torch is burning low.", banner()
        M._lefts(q)[entity] = 0.25
        g.play(seconds=4.0)
        assert not q.torch.lit and "burned out" in banner() and M.left_of(q, entity, "torch") == 0.0
        tap(g, LIGHT)
        assert not q.torch.lit and "burned out" in banner(), "T says why"
        # a lantern has 200
        q.off("slot_light", None)
        given(g, "weapon_lantern 1")
        tap(g, LIGHT, 5.0)
        assert q.torch.lit and 199.3 < M.left_of(q, q.held["light"][0], M.LANTERN) < 199.8
        assert not g.faults.lines, g.faults.lines
    # the wear of things counts it itself when it is on; and without the switch nothing counts it, as before
    for more in ({**ON, "ALTA_TORCH_BURN": "1"}, NO_WEAR):
        gameplay._last, gameplay._kept = None, {}
        with started(**{**more, **REAL}) as g:
            q = g.server.quick_slots
            given(g, "torch 1")
            tap(g, LIGHT, 5.0)
            assert q.torch.lit and M._lefts(q) is None and M.left_of(q, q.held["light"][0], "torch") is None
            assert not M.burned_out(q) and not M.burn(q, 5.0) and "_worn" not in vars(q)
    print("the burning time: OK")


SAVED = dict(ALTA_SAVE_WORLD="1", ALTA_WORLD_START="1", ALTA_TRADE="1", ALTA_CHALLENGES="1", ALTA_HEALING="1", **NO_WEAR, **REAL,
             ALTA_TORCH_BURN="1", ALTA_TORCH_REJOIN="1", ALTA_TORCH_GLOW="1")


def test_saved_and_back_after_a_leave():
    def light(v):
        q = v.s.quick_slots
        return q, q.held.get("light"), v.count("torch") + sum(n for _, k, n in q.held.values() if k == "torch")

    with Clock() as clock:
        v = One("torchmore", clock, **SAVED).join()
        v.s.giver.give("torch", 1.0)
        v.play(None, 1.0)
        at_hand(v.s), v.play(None, 0.14, LIGHT)
        v.play(None, 6.0)
        q, row, many = light(v)
        assert q.torch.lit and many == 1 and row[1] == "torch"
        left = M.left_of(q, row[0], "torch")
        assert 99.2 < left < 99.7, left
        v.leave()                                        # with the torch burning
        for again in (False, True):                      # the same server (a kept world), then a new one (a restart)
            x = One("torchmore", clock, **SAVED) if again else v
            x.join()
            q, row, many = light(x)
            assert many == 1 and row[1] == "torch" and not q.torch.lit, "there at once, lit a moment later"
            back = M.left_of(q, row[0], "torch")
            assert left - 0.01 <= back + 0.6 and back <= left, (again, left, back)
            x.play(None, 4.0)
            q, row, many = light(x)
            assert q.torch.lit and many == 1, (again, "lit again by itself")
            assert row[0] in x.world.bag.live and [i["script"] for i in q.torch.scripts(row[0])] == [160, 15, T.ROOT]
            x.play(None, 1.0)
            assert numbers(parts())[2:] == [(T.PART_AT, T.PART), (T.LAMP_AT, T.LAMP), (M.GLOW_AT, T.LAMP)], again
            left = M.left_of(q, row[0], "torch")
            assert left < back, "and it burns on from where it was"
            x.leave()
        # put out and into the backpack: what is left of it comes back with it; nothing is lit by itself
        y = One("torchmore", clock, **SAVED).join()
        y.play(None, 4.0)
        q, row, _ = light(y)
        at_hand(y.s), y.play(None, 0.14, LIGHT)
        y.play(None, 0.5)
        assert not q.torch.lit
        left = M.left_of(q, row[0], "torch")
        q.off("slot_light", None)
        q.changed()
        y.play(None, 0.5)
        assert y.count("torch") == 1 and "light" not in q.held
        y.leave()
        z = One("torchmore", clock, **SAVED).join()
        z.play(None, 5.0)
        q, row, many = light(z)
        assert row is None and many == 1 and not q.torch.lit
        entity = next(e for e, k, _ in z.world.bag.slots.values() if k == "torch")
        assert M.left_of(q, entity, "torch") == left, (left, M.left_of(q, entity, "torch"))
        at_hand(z.s), z.play(None, 0.14, LIGHT)                        # out of the backpack again
        z.play(None, 3.0)
        q, row, many = light(z)
        assert q.torch.lit and many == 1 and left - 0.5 < M.left_of(q, row[0], "torch") < left
        # burned out while it is lit: out, and not lit again at the next join
        M._lefts(q)[row[0]] = 0.05
        z.play(None, 3.0)
        assert not q.torch.lit
        z.leave()
        a = One("torchmore", clock, **SAVED).join()
        a.play(None, 6.0)
        q, row, many = light(a)
        assert not q.torch.lit and many == 1 and M.left_of(q, row[0], "torch") == 0.0 and M.burned_out(q)
        a.leave()
    # without ALTA_TORCH_REJOIN: lit at the leave, out at the join, as before; the torch and what is left of it are there
    with Clock() as clock:
        less = {**SAVED, "ALTA_TORCH_REJOIN": "0"}
        v = One("torchless", clock, **less).join()
        v.s.giver.give("torch", 1.0)
        v.play(None, 1.0)
        at_hand(v.s), v.play(None, 0.14, LIGHT)
        v.play(None, 4.0)
        assert v.s.quick_slots.torch.lit
        v.leave()
        w = One("torchless", clock, **less).join()
        w.play(None, 6.0)
        q, row, many = light(w)
        assert not q.torch.lit and many == 1 and 99.0 < M.left_of(q, row[0], "torch") < 99.8
        at_hand(w.s), w.play(None, 0.14, LIGHT)
        w.play(None, 2.0)
        assert q.torch.lit, "T lights it"
        w.leave()
    print("saved and back: lit again after a rejoin and after a restart, what is left is kept: OK")


def test_what_the_log_says_while_it_burns():
    """The hidden run of ALTA_TORCH_BURN reads the log: these are the lines the code writes, to the letter."""
    gameplay._last, gameplay._kept = None, {}
    with Log() as heard, started(**{**NO_WEAR, **REAL, "ALTA_TORCH_BURN": "1"}) as g:
        given(g, "torch 1")
        tap(g, LIGHT, 2.5)
        assert heard.lines[0] == "[TORCH] torch in the left hand", heard.lines
        assert heard.said(" of 100 left") == ["[TORCH] torch: 99.9 of 100 left"], "one second after it is lit"
        g.play(seconds=7.0)
        assert heard.said(" of 100 left") == ["[TORCH] torch: 99.9 of 100 left"], heard.lines
        g.play(seconds=3.0)                              # 12.5 s lit
        assert heard.said(" of 100 left") == ["[TORCH] torch: 99.9 of 100 left", "[TORCH] torch: 98.9 of 100 left"], heard.lines
        assert not heard.said("99 of 100 left"), "a whole number is never written while a whole torch burns down"
        assert not g.faults.lines, g.faults.lines
    gameplay._last, gameplay._kept = None, {}
    with Log() as heard, started(**{**NO_WEAR, **REAL}) as g:     # without the switch: no such line
        given(g, "torch 1")
        tap(g, LIGHT, 12.0)
        assert g.server.quick_slots.torch.lit and not heard.said(" of 100 left") and heard.lines == ["[TORCH] torch in the left hand"]
    print("what the log says while it burns: 99.9 after a second, 98.9 after eleven: OK")


def test_each_player_has_their_own_count():
    """second_player.py: a module variable that code changes is one for BOTH players, unless it is named there. The burning
    time and what is owed after a leave lie on the slots of the join instead: this file changes no variable of its own."""
    tree = ast.parse(open(M.__file__, encoding="utf-8").read())
    assert not [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Global)], "a module variable is changed by code"
    top = {t.id for n in tree.body if isinstance(n, (ast.Assign, ast.AnnAssign))
           for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(t, ast.Name)}
    assert "_left" not in top and {"LEFTS", "DUE", "SOUNDS"} <= top
    changed = {"append", "add", "update", "clear", "pop", "setdefault", "extend", "remove", "discard", "insert", "popitem"}
    for n in ast.walk(tree):                             # as the watchman of tests/test_second_player.py looks
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in changed:
            assert not (isinstance(n.func.value, ast.Name) and n.func.value.id in top), n.lineno
        if isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
            front = n.value
            while isinstance(front, (ast.Subscript, ast.Attribute)):
                front = front.value
            assert not (isinstance(front, ast.Name) and front.id in top), n.lineno

    class Slots:                                         # two players' slots, as far as the count looks at them
        held, _wear = {}, (lambda self: None)
    before = dict(os.environ)
    try:
        os.environ["ALTA_TORCH_BURN"] = "1"
        one, two = Slots(), Slots()
        assert M.left_of(one, 7, "torch") == 100.0
        M._lefts(one)[7] = 12.5
        assert M._lefts(two) == {} and M.left_of(two, 7, "torch") == 100.0 and M.left_of(one, 7, "torch") == 12.5
        assert M._lefts(one) is not M._lefts(two) and vars(one)[M.LEFTS] == {7: 12.5}
    finally:
        os.environ.clear()
        os.environ.update(before)
    print("each player has their own count: nothing of it lies in the module: OK")


def test_a_leave_before_it_is_lit_again():
    """What burned at the leave is OWED until it is lit: a second leave, a save or a restart in the first seconds of a join
    must not forget it. And it is owed no longer once the player has used the key or the slot."""
    def now(v):
        q = v.s.quick_slots
        return q, q.torch.lit, sum(n for _, k, n in q.held.values() if k == "torch") + v.count("torch")

    with Log() as heard, Clock() as clock:
        v = One("torchquick", clock, **SAVED).join()
        v.s.giver.give("torch", 1.0)
        v.play(None, 1.0)
        at_hand(v.s), v.play(None, 0.14, LIGHT)
        v.play(None, 6.0)
        assert now(v)[1:] == (True, 1)
        v.leave()
        v.join(seconds=1.0)                              # join 2: gone again before the three seconds are over
        q, lit, many = now(v)
        assert not lit and many == 1 and M._due(q) == 0 and M._dump(q) == {"lit": True, "before": 0}, M._dump(q)
        v.leave()
        assert not heard.said("burned at the leave"), heard.lines
        x = One("torchquick", clock, **SAVED).join(seconds=1.0)                # join 3: a NEW server reads the file
        q, lit, many = now(x)
        assert not lit and many == 1 and M._dump(q)["lit"] is True, "the file still says that it burned"
        x.leave()
        x.join()                                         # join 4: stays
        x.play(None, 12.0)
        q, lit, many = now(x)
        assert lit and many == 1 and M._due(q) is None and M.DUE not in vars(q), "lit again, three joins later"
        assert heard.said("burned at the leave") == ["[TORCH] it burned at the leave: lit again"], heard.lines
        # the game goes without a goodbye (a crash; the hidden run's step "rejoin 5") and comes back
        clock.now += 5.0
        x.join()
        x.play(None, 6.0)
        q, lit, many = now(x)
        assert lit and many == 1 and heard.said("burned at the leave") == ["[TORCH] it burned at the leave: lit again"] * 2
        x.leave()
        # the player is faster than the server: T (lit), T (out) in the first two seconds. It stays out, now and next time
        x.join(seconds=0.5)
        q = now(x)[0]
        assert M._due(q) == 0
        at_hand(x.s), x.play(None, 0.14, LIGHT)
        x.play(None, 0.3)
        assert q.torch.lit and M._due(q) is None and M._dump(q)["lit"] is True
        at_hand(x.s), x.play(None, 0.14, LIGHT)
        x.play(None, 0.3)
        assert not q.torch.lit and M._dump(q) == {"lit": False, "before": 0}
        x.play(None, 8.0)
        assert not now(x)[1] and M.DUE not in vars(q)
        assert heard.lines[-1] == "[TORCH] it burned at the leave: not lit again (the key or the slot was used first)", heard.lines[-3:]
        x.leave()
        x.join()
        x.play(None, 8.0)
        q, lit, many = now(x)
        assert not lit and many == 1 and M.DUE not in vars(q), "out at the leave: out after the join"
        # lit again, and taken out of the slot in the first second of the next join: nothing lights itself in the backpack
        at_hand(x.s), x.play(None, 0.14, LIGHT)
        x.play(None, 2.0)
        assert now(x)[1]
        x.leave()
        x.join(seconds=0.5)
        q = now(x)[0]
        assert M._due(q) == 0
        q.off("slot_light", None)
        q.changed()
        x.play(None, 8.0)
        q, lit, many = now(x)
        assert not lit and many == 1 and "light" not in q.held and M._dump(q) == {"lit": False, "before": 0}
        assert not [line for line in heard.lines if "is not lit again:" in line or "not kept" in line], heard.lines
        x.leave()
    print("a leave before it is lit again: owed over three joins and a crash, not after the key or the slot: OK")


def test_without_a_saved_game_the_log_says_so():
    """ALTA_TORCH_REJOIN keeps the light in the character's saved game. A run without ALTA_SAVE keeps nothing of the
    character, the torch in its slot neither: then the log must say why nothing is lit again."""
    line = "[TORCH] ALTA_TORCH_REJOIN: nothing of the character is kept in this run (no ALTA_SAVE), so no light is lit again"
    for rejoin in ("1", "0"):
        with Log() as heard, Clock() as clock:
            v = One("", clock, **{**SAVED, "ALTA_TORCH_REJOIN": rejoin}).join()
            assert v.s.keeper is None
            v.s.giver.give("torch", 1.0)
            v.play(None, 1.0)
            at_hand(v.s), v.play(None, 0.14, LIGHT)
            v.play(None, 6.0)
            q = v.s.quick_slots
            assert q.torch.lit and q.key("light") == "torch"
            v.game.leave()
            v.join()
            v.play(None, 12.0)
            q = v.s.quick_slots
            assert not q.torch.lit and "light" not in q.held and v.count("torch") == 0, "nothing of the character is kept"
            assert heard.said("ALTA_TORCH_REJOIN") == ([line] * 2 if rejoin == "1" else []), heard.lines
            assert not heard.said("burned at the leave")
    print("without a saved game: nothing is lit again and the log says why: OK")


def visit(**more):
    """One visit with a torch and a lantern: how many datagrams the server sent after the join, and their hash.
    MEASURED: the datagrams of the join itself differ a little from visit to visit, with and without this file (the same
    30 or so, in the first second); after it every byte is the same."""
    gameplay._last, gameplay._kept = None, {}
    P.ANNOUNCED.clear()
    random.seed(3)
    with started(**{**NO_WEAR, **REAL, "ALTA_DAYNIGHT": "1", **more}) as g:
        q = g.server.quick_slots
        g.play(seconds=2.0)
        joined = len(g.server.transport.to(g.game.addr))
        given(g, "torch 1", "weapon_lantern 1")
        tap(g, LIGHT, 3.0)
        assert q.torch.lit and q.key("light") == "torch"
        g.play(seconds=3.0)
        tap(g, LIGHT, 1.0)
        q.off("slot_light", None)
        q.put(next(n for n, row in g.server.world.bag.slots.items() if row[1] == M.LANTERN))
        q.changed()
        tap(g, LIGHT, 3.0)
        assert q.torch.lit and q.key("light") == M.LANTERN
        tap(g, LIGHT, 1.0)
        sent = g.server.transport.to(g.game.addr)[joined:]
        assert not g.faults.lines, g.faults.lines
        return joined, len(sent), hashlib.sha256(b"|".join(sent)).hexdigest()


def test_off_is_off():
    """With the five switches off: the hooks hand back what they were given, and the server sends the very bytes it sends
    when this file's hooks are taken out again (which is the server as it was before)."""
    for name in MINE:                                    # a test before (One) leaves its settings standing
        os.environ.pop(name, None)
    values, state = {4: 1}, {"var_members": 45}
    with started(**{**NO_WEAR, **REAL}) as g:
        q = g.server.quick_slots
        given(g, "torch 1")
        tap(g, LIGHT, 2.5)
        rows = T.with_parts(BODY, 3)
        assert M.with_parts(rows, 3) is rows and M.thing_values(values, "torch") is values
        assert M.manager_values(q.torch, state, values, q.held["light"][0]) is values and M.real_keys() == ("torch",)
        assert M._lefts(q) is None and not M.burned_out(q) and not M.burn(q, 500.0) and M.LEFTS not in vars(q)
        assert M.torch_lamp("torch") and M.torch_lamp(M.LANTERN) and M.torch_lamp(None)
        assert sorted(q.torch.scripts(q.held["light"][0])[-1]["state"]["var_values"]) == [0, 4, 6, 7, 8, 9, 10, 12, 13, 14]
        assert not [n for n in P.ANNOUNCED if 21100 <= n < 21200]
    with Clock() as clock:                               # nothing of it is registered in the saved game
        v = One("torchoff", clock, **{k: v for k, v in SAVED.items() if k not in MINE}).join()
        v.s.giver.give("torch", 1.0)
        v.play(None, 1.0)
        at_hand(v.s), v.play(None, 0.14, LIGHT)
        v.play(None, 2.0)
        register = v.s.keeper.progress
        assert v.s.quick_slots.torch.lit and register is not None
        assert M.SAVED not in register._stored and M.SAVED_BURN not in register._stored
        assert "quick_slots" in register._stored
        v.leave()
    visit()                                              # the first visit of a run learns the ground's heights: not compared
    unset = visit()
    zero = visit(**{name: "0" for name in MINE})
    real = {name: getattr(M, name) for name in ("with_parts", "thing_values", "manager_values", "real_keys", "burned_out",
                                                "burn", "renumbered", "joined", "torch_lamp")}
    try:                                                 # the server as it was: these nine calls are all that was added
        M.torch_lamp = lambda key: True
        M.with_parts, M.thing_values = (lambda instances, body: instances), (lambda values, key: values)
        M.manager_values, M.real_keys = (lambda torch, state, values, number: values), (lambda: ("torch",))
        M.burned_out, M.burn = (lambda q: False), (lambda q, loss: False)
        M.renumbered = M.joined = lambda *a: None
        before = visit()
    finally:
        for name, function in real.items():
            setattr(M, name, function)
    assert unset == zero == before and unset[1] > 500, (unset, zero, before)
    again = visit()
    assert again == unset, "the measure itself is steady"
    on = visit(ALTA_TORCH_GLOW="shadow", ALTA_TORCH_SOUND="1", ALTA_TORCH_LANTERN="light", ALTA_TORCH_BURN="1")
    assert on[2] != unset[2], "and switched on they do change what is sent"
    print(f"off is off: {unset[1]} datagrams after the join, the same bytes as without this file's hooks: OK")


def test_what_it_costs():
    """MEASURED: bits in a message that carries the body's scripts (only when the light changes), and the thing's own."""
    from ds.world.weapons import recorded
    gameplay._last, gameplay._kept = None, {}
    with started(**REAL, ALTA_TORCH_LANTERN="light") as g:
        q = g.server.quick_slots
        given(g, "torch 1")
        tap(g, LIGHT, 2.5)
        rows = T.with_parts(BODY, 3)
        base = P.encode_ds_data(rows, 2).num_bits

        def more(lamp):
            return P.encode_ds_data(sorted([*rows, lamp], key=lambda r: r[0]), 2).num_bits - base
        glow, shadow = more(M._lamp(M.GLOW_AT, M.glow_light(False))), more(M._lamp(M.GLOW_AT, M.glow_light(True)))
        lantern = more(M._lamp(M.LANTERN_LAMP_AT, M.lantern_light()))
        entity = q.held["light"][0]
        table, size = 0, 4096
        silent = spawns.encode_ds_data(q.torch.scripts(entity), 2, 0, table, size).num_bits
        os.environ["ALTA_TORCH_SOUND"] = "1"
        loud = spawns.encode_ds_data(q.torch.scripts(entity), 2, 0, table, size).num_bits
        room = g.server.world.room_bits
        assert 800 < glow < 1400 and glow < shadow < 1500 and 800 < lantern < 1500 and 0 < loud - silent < 80
        assert recorded(T.LAMP) is not None and room and glow + shadow < room / 4
        print(f"what it costs: the second light {glow} bits, with shadows {shadow}, the lantern's light {lantern}, "
              f"the sound {loud - silent}; room for things {room}: OK")


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.CRITICAL)
    logging.getLogger("ds").setLevel(logging.WARNING)
    words = [w for w in sys.argv[1:] if not w.startswith("-")]
    tests = [(name, test) for name, test in list(globals().items()) if name.startswith("test_") and callable(test)]
    wrong = [w for w in words if not any(w in name for name, _ in tests)]
    if wrong:
        raise SystemExit(f"no test with {', '.join(wrong)} in its name")
    for name, test in tests:
        if not words or any(w in name for w in words):
            test()
    print("ALL OK")
