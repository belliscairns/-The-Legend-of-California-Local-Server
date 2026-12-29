"""A button held on the server's side WHILE the next step of a hidden run goes on (25 December 2026, swarm 12, worker 2's repair).

  python tools/hold_key.py Sprint 6          from now on, for 6 seconds; comes back at once

tools/hidden_run.py --keys has the step "press Sprint 3", which waits until the button is let go: nothing can be filmed
meanwhile. This writes the same order into the same file (logs/keys.txt beside ds, read by tests/hidden_keys.py) and does not
wait. So a run can film while the button is down:

  python tools/hidden_run.py --keys ... "wait 4" "program python tools/hold_key.py Sprint 6" "film run 5"

As with "press": the button is added on the SERVER's side, after the game's own input was read. The game itself sees no key.
It starts nothing, opens no port and reads no setting. NOT TRIED in a run yet."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORDERS = ROOT / "logs" / "keys.txt"                       # tools/hidden_run.py: env["ALTA_QA_KEYS"]


def button(name: str) -> int:
    """The number of a button: by its number or its name in the game (Interact, Sprint ...). As tools/hidden_run.py."""
    if name.isdigit():
        return int(name)
    sys.path.insert(0, str(ROOT))
    from ds.world import input_actions
    if not input_actions.ACTIONS:
        input_actions.load()
    return next(n for n, b in input_actions.ACTIONS.items() if b.lower() in (name.lower(), "ia_" + name.lower()))


def order(name: str, seconds: float, orders: Path = ORDERS, now: float | None = None) -> str:
    """Writes the order: this button is down until `seconds` from now. -> the line written."""
    line = f"{(time.time() if now is None else now) + float(seconds):.3f} {button(name)}\n"
    orders.parent.mkdir(exist_ok=True)
    with orders.open("a", encoding="ascii") as f:
        f.write(line)
    return line


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not 1 <= len(args) <= 2:
        print(__doc__)
        return 1
    try:
        line = order(args[0], float(args[1]) if len(args) == 2 else 0.2)
    except (StopIteration, ValueError) as ex:
        print(f"no such button or no number of seconds: {args} ({type(ex).__name__})")
        return 1
    print(f"held on the server's side only: button {line.split()[1]} until {line.split()[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
