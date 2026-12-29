"""Every byte the server sends in two visits full of swings and hits, as one number (for tests/test_swing.py and
tests/test_stagger.py; the way of emulator_out/swarm11/worker4/bytes_of_a_visit.py).

    python tests/swing_visit.py <folder with ds and tests> [kept] [NAME=value ...]

It imports the server from THAT folder, so the same visit can be made in the tree the work began from and in this one. A
visit: the axe is drawn, one click, a button held for three swings, a click at a sprint, the fists, a shot with the pistol;
then hits on a bandit, a tier 5 bandit, a wolf and a doe by hand, by axe and by bullet; then the game leaves and a second
one does the same. Whoever makes a Random without a seed gets 1, 2, 3, ... and the clock is the tests' own."""
import hashlib
import logging
import os
import sys

tree = os.path.abspath(sys.argv[1])
sys.path.insert(0, tree)
os.chdir(tree)
logging.basicConfig(level=logging.CRITICAL)

from tests.test_rejoin import Clock  # noqa: E402
from tests.test_world_start import One, Seeded, START  # noqa: E402
import tests.test_world_save as S  # noqa: E402

MORE = dict(word.split("=", 1) for word in sys.argv[2:] if "=" in word)
KEPT = {"ALTA_WORLD_START": "1"} if "kept" in sys.argv[2:] else {}
ON = {"ALTA_COMBAT": "1", "ALTA_COMBAT_ANIMALS": "1", "ALTA_BLOWS": "1", "ALTA_TIERS": "1", "ALTA_GATHER": "1", "ALTA_TRADE": "1",
      "ALTA_BANDITS": "back", "ALTA_BANDITS_FIGHT": "1", "ALTA_WILDLIFE": "0", "ALTA_SOUNDS": "1", "ALTA_MELEE_SOUND": "1", "ALTA_SPEAR_STAB": "1",
      "ALTA_DURABILITY": "1", "ALTA_GUNFIRE_OWN": "1", "ALTA_PEOPLE": "live,pose",
      "ALTA_SPAWNS": "bandit_pistol+@120,0,0,180|bandit_pistol_t5+@900,300,0,180|wolf_tier1+@1200,300,0|doe+@700,-600,0"}
FIRE, SPRINT, KEY_PISTOL, KEY_AXE = 0, 18, 3, 6


def visit(v):
    s = v.s
    anim = s.body_anim
    front = next(n for n, t in s.world.things.items() if t.key == "bandit")
    s.world.things[front].health = 5000.0                  # he stands in every swing and is to live through them
    v.play(None, 0.4, KEY_AXE)
    v.play(None, 1.4)
    v.play(None, 0.13, FIRE)                               # one click
    v.play(None, 1.3)
    v.play(None, 2.4, FIRE)                                # held: three swings
    v.play(None, 1.2)
    s._command("/heal")
    anim.feed_input((SPRINT,), 0, 127)                     # a click at a sprint
    anim.feed_input((SPRINT, FIRE), 0, 127)
    v.play(None, 1.4)
    said = []
    who = {t.key: n for n, t in s.world.things.items() if n not in s.combat.dead}
    for key in ("bandit", "pistol_tier5", "wolf_tier1", "doe"):
        number = who[key]
        s.world.things[number].health = 5000.0
        s._command("/heal")
        for weapon, jerks, damage in (("", True, 4.0), ("", True, 4.0), ("axe", False, 9.0), ("pistol_single_action", True, 6.0),
                                      ("pistol_single_action", True, 30.0), ("pistol_single_action", True, 6.0)):
            s.combat.last_weapon = weapon
            said.append((key, weapon, s.combat.strike(number, damage, direction=(1.0, 0.0, 0.0), jerks=jerks)))
            v.play(None, 0.5)
        v.play(None, 3.2)
        s.combat.last_weapon = "pistol_single_action"
        said.append((key, "from behind", s.combat.strike(number, 6.0, direction=(-0.6, 0.8, 0.0))))
        v.play(None, 1.6)
    s._command("/heal")
    v.play(None, 0.4, KEY_PISTOL)
    v.play(None, 1.2)
    v.play(None, 0.2, FIRE)
    v.play(None, 1.5)
    return said, (anim.shots, anim.attacks, s.combat.kills, round(s.world.health.current, 3))


with Seeded(), Clock() as clock:
    os.environ.update(MORE)
    S.new_process()
    v = One("swings", clock, **ON, **KEPT, **MORE)
    clock.random.seed(3)
    told = []
    for turn in (1, 2):
        v.join(START, 2.0)
        told.append(visit(v))
        assert v.s.world_errors == 0 and not v.s.errors, (v.s.world_errors, v.s.errors)
        v.leave()
    sent = [d for d, _a in v.s.transport.sent]
    h = hashlib.sha256()
    for data in sent:
        h.update(len(data).to_bytes(4, "little") + data)
    print("SAID", repr(told)[:600])
    print("BYTES", len(sent), h.hexdigest()[:32], hashlib.sha256(repr(told).encode()).hexdigest()[:12])
