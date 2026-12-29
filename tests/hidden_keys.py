"""Test runs only: the server of tools/hidden_run.py --keys, where the step "press Interact 0.2" holds a button for the player.

The button is added on the SERVER's side, after the game's own input was read: what the server does with the key is tested, not
what the game itself does when a finger presses it (its own windows, its own hands). Never say more than that about such a run."""
import logging
import os
import time
from pathlib import Path

from ds import play
from ds.world import input_decode

log = logging.getLogger("ds.qa")
ORDERS = Path(os.environ["ALTA_QA_KEYS"])                # one line for each press: until when (time.time()), the button's number


def held() -> set[int]:
    try:
        lines = ORDERS.read_text(encoding="ascii").split("\n")[:-1]
    except OSError:
        return set()
    now = time.time()
    return {int(b) for until, b in (x.split() for x in lines) if now < float(until)}


def aim_at_the_nearest() -> None:
    """ALTA_QA_AIM=1: for the server the player looks at the nearest body within 4 m (the picture in the game does not turn),
    and while the test holds Sprint he runs forward."""
    import math
    from ds.world import weapons
    from ds.world.body_anim import SPRINT
    from ds.world.combat import Combat
    feed, move = Combat.feed_input, weapons.WeaponAnimation.feed_input

    def look(self, pitch, yaw, *more, **named):
        feed(self, pitch, yaw, *more, **named)
        try:
            ex, ey, ez = self.eye()
            near = [(math.dist((ex, ey), foot[:2]), foot, box) for _n, foot, boxes, *_ in self.targets() for box in boxes[-1:] if box]
            if near and min(near)[0] < 400.0:
                far, (x, y, z), (low, high, _r) = min(near)
                self.pitch = math.degrees(math.atan2(z + (low + high) / 2 - ez, max(far, 1.0)))
                self.yaw = math.degrees(math.atan2(y - ey, x - ex))
        except Exception:  # noqa: BLE001 - a test's help must not stop the server
            log.exception("[QA] no aim")

    def run(self, buttons, throttle_x, throttle_y, *more, **named):
        move(self, buttons, 127 if SPRINT in held() else throttle_x, throttle_y, *more, **named)
    Combat.feed_input, weapons.WeaponAnimation.feed_input = look, run


def main() -> None:
    real, before = input_decode.button_bits, set()

    def buttons(words):
        nonlocal before
        now = held()
        if now != before:
            log.info("[QA] the test holds the buttons %s", sorted(now))
            before = now
        return sorted({*real(words), *now})
    input_decode.button_bits = buttons
    if os.environ.get("ALTA_QA_AIM"):
        aim_at_the_nearest()
    play.main()


if __name__ == "__main__":
    main()
