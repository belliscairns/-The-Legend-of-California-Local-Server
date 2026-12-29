"""Where the work of 24 December's workers meets: each part alone was right, together something was doubled or left out.
Run: PYTHONPATH=. <python> tests/test_joined.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ds.world import barrel, buffs, gameplay, mail_window, map_places, melee_sound, paper_doll, pickup, prompts, sound  # noqa: E402
from test_bandit_fight import Fight, OPEN  # noqa: E402


class Env:
    def __init__(self, **more):
        self.more = more

    def __enter__(self):
        self.old = {k: os.environ.get(k) for k in self.more}
        os.environ.update(self.more)

    def __exit__(self, *_):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)


def test_a_swing_is_heard_once():
    heard, real = [], sound.play
    sound.play = lambda world, name, *a, **k: heard.append(name)
    try:
        for key in ("axe", "pickaxe", "spear"):
            with Env(ALTA_SOUNDS="1", ALTA_MELEE_SOUND="0"):
                heard.clear(), sound.swing(None, key)
                assert any(n and "Swing" in n for n in heard), (key, heard)
            with Env(ALTA_SOUNDS="1", ALTA_MELEE_SOUND="1"):
                heard.clear(), sound.swing(None, key)
                assert melee_sound.row_of(key) and not any(n and "Swing" in n for n in heard), (key, heard)
    finally:
        sound.play = real


def test_a_hit_is_heard_once():
    told, real = [], melee_sound._safely
    melee_sound._safely, of = (lambda me, which, path: told.append(which)), melee_sound._of
    melee_sound._of = lambda combat: None
    try:
        with Env(ALTA_SOUNDS="1", ALTA_MELEE_SOUND="1"):
            melee_sound.hits(None, "spear")
        assert not told                                      # sound.struck plays it, at the one who is hit
        with Env(ALTA_SOUNDS="0", ALTA_MELEE_SOUND="1"):
            melee_sound.hits(None, "spear")
        assert told == ["hit"]
    finally:
        melee_sound._safely, melee_sound._of = real, of


def test_a_moving_bandit_shouts_and_his_bullet_is_seen():
    said, hurt, streaks = [], [], []
    old = sound.play, sound.hurt, barrel.bandit
    sound.play = lambda world, name, *a, **k: said.append(name)
    sound.hurt = lambda world, by: hurt.append(by)
    barrel.bandit = lambda *a: streaks.append(a)
    try:
        with Env(ALTA_GUN_BARREL="1", ALTA_SOUNDS="1", ALTA_GUNFIRE="1", ALTA_PEOPLE="live,pose"):
            f = Fight(OPEN, ("bandit_pistol", 900.0, 0.0, 180.0))
            f.go(12.0)
            assert f.them.shots and said.count("Play_VO_NPC_Alert_Short") == 1, (f.them.shots, said)
            assert len(streaks) == (f.them.shots if f.men[0].entity.gunfire else 0) > 0, (len(streaks), f.them.shots)
            assert bool(hurt) == bool(f.them.hits), (hurt, f.them.hits)
    finally:
        sound.play, sound.hurt, barrel.bandit = old


def test_no_number_is_used_twice():
    blocks = {"letters": mail_window.LETTER_IDS, "worn": gameplay.WORN_IDS, "signs": buffs.ENTITIES, "prompts": prompts.SIGNS,
              "doll": range(paper_doll.FIRST, paper_doll.FIRST + len(paper_doll.PLACES)), "melee": melee_sound.ENTITIES.values(),
              "pickup": pickup.ENTITIES.values(), "sound": range(sound.FIRST_ENTITY, sound.FIRST_ENTITY + 40),
              "barrel": (barrel.FLASH_NUMBER, *barrel.STREAK_NUMBERS, barrel.WARM_NUMBER),
              "map": (map_places.FOG_ID, *map_places.OUTLINE_IDS.values(), *map_places.INFO_IDS, *map_places.MARK_IDS)}
    owner = {}
    for name, numbers in blocks.items():
        for n in numbers:
            assert owner.setdefault(n, name) == name, (n, name, owner[n])


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
