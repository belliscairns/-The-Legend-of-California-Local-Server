"""What the log of the evening of 26 December 2026 (run 203120) showed: banners behind the join's black screen (ds/world/hint_rules.py, the word
`dark`), a man's blow that nobody heard land (ds/world/sound.py, ALTA_BLOW_HEARD), the Weapons challenges without the text under each goal
(ALTA_CHALLENGE_LIST_MOST in switches/playtest_switches.bat). Offline. Standalone: `python tests/test_evening_log.py`."""
import os
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.test_trade_play import Started                                                  # noqa: E402
from ds import join_fade as J                                                              # noqa: E402
from ds.world import challenge_list as L, hud_status as U, producer, sim, sound as S       # noqa: E402

OPENS = 12.0
HURT, AWAY = "Injured: the next fall kills you at once", "8 hours went by while you were away"


def banners(**now) -> list:
    """[(seconds, is the picture open, what stands there)] of two hints said while it is black, at each change. It opens after OPENS, as in the log."""
    out = []
    with Started(ALTA_HUD_STATUS="1", **now) as g:
        part = U._now
        part.queue.clear(), part.over()
        g.play(seconds=1.0)
        fade = g.server.join_fade = SimpleNamespace(open=False, packet=lambda now: None, step=lambda now: None)
        U.hint(HURT)
        for step in range(200):
            if step == 40:
                U.hint(AWAY)
            fade.open = step * 0.2 >= OPENS
            g.play(seconds=0.2)
            text = next((t for t, n in U._numbers.items() if n == part.active), "")
            if not out or out[-1][2] != text:
                out.append((round(step * 0.2, 1), fade.open, text))
        assert part.active is None and not part.queue and not g.server.world_errors, (out, g.server.world_errors)
    return out


def test_no_banner_behind_the_black_screen():
    before = [row for row in banners(ALTA_HINT_RULES="short") if row[2]]
    assert [row[2] for row in before] == [HURT, AWAY] and not any(row[1] for row in before), before      # as in the log: nobody saw them
    after = [row for row in banners(ALTA_HINT_RULES="short,dark") if row[2]]
    assert [row[2] for row in after] == [HURT, AWAY] and all(row[1] for row in after), after
    assert OPENS + J.OPENING - 0.3 <= after[0][0] <= OPENS + J.OPENING + 0.6, "when it has cleared up, and not much later"


def test_without_a_black_screen_nothing_waits():
    with Started(ALTA_HUD_STATUS="1", ALTA_HINT_RULES="dark") as g:
        assert g.server.join_fade is None
        U._now.queue.clear(), U._now.over()
        g.play(seconds=1.0)
        U.hint(HURT)
        assert U._now.active is not None and not U._now.waits
        U.hint(AWAY)
        g.play(seconds=1.0)
        assert next(t for t, n in U._numbers.items() if n == U._now.active) == AWAY, "a newer hint takes its place, as before"


def test_a_blow_is_heard():
    kept, S.play = S.play, lambda world, name, *a, **k: told.append(name) if name else None
    old = os.environ.pop("ALTA_BLOW_HEARD", None)
    try:
        told: list = []
        S.hurt(None, "blow")
        assert told == ["AAE_VO_Player_PainMedium"], "off: as before"
        os.environ["ALTA_BLOW_HEARD"] = "1"
        told.clear(), S.hurt(None, "blow")
        assert told == ["AAE_Imp_GetHit_Fist", "AAE_VO_Player_PainMedium"], told      # READ DR_AIBehavior_IC_PointBlank Proxy2 [2]
        told.clear(), S.hurt(None, "arrow")
        assert told == ["AAE_Imp_GetHit_Bow_Arrow", "AAE_VO_Player_PainMedium"], told
        assert S.number_of("AAE_Imp_GetHit_Fist") is not None, "the game has it"
    finally:
        S.play = kept
        os.environ.pop("ALTA_BLOW_HEARD", None)
        if old is not None:
            os.environ["ALTA_BLOW_HEARD"] = old


def test_the_weapons_challenges_are_whole():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "switches", "playtest_switches.bat"), encoding="ascii") as f:
        most = re.findall(r'(?m)^set "ALTA_CHALLENGE_LIST_MOST=(\d+)"', f.read())
    assert len(most) == 1, most
    name = "STUI_ChallengeSet_PlayerChallenges_Weapons"
    for limit, texts in (("", 1), (most[0], 2)):
        with Started(ALTA_CHALLENGE_LIST="follow", ALTA_CHALLENGE_LIST_MOST=limit, ALTA_WORLD_PACKETS="24") as g:
            g.play(seconds=12.0)
            lists = g.server.challenge_list if hasattr(g.server, "challenge_list") else L._now
            made = lists.wrappers[name]
            assert made.texts == texts, (limit, made.texts)
            assert all(w.named for w in lists.wrappers.values()), "every set reached the game"
            bits = made.data().num_bits
            print(f"   {limit or 'as before'}: {bits} bits, all texts: {made.texts == 2}")
            assert not g.server.world_errors, g.server.world_errors


if __name__ == "__main__":
    sim.load_adic(sim.DEFAULT_ADIC_PATH)
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or any(a in name for a in sys.argv[1:])):
            test(), print(name, "OK")
