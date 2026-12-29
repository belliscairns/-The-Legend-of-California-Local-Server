"""Local server-browser helper (workstream D).

Decision: NO _P patch container is built. The browser's server ROWS are not
data-driven, so a patch has nothing to add:

  * The rows come from the online platform client's FindSessions, not from
    assets. STU_ServerBrowserOption / WBP_ServerBrowser_FilterOption* are FILTER
    options, not server rows.
  * With the NULL subsystem the client uses UAltaMockClient. Its rows are
    hard-wired in code (SEEN in the exe):
      - name    "Mock Server %d"       (UTF-16, rva 0xd7906e0, used at 0x8cf5941)
      - id      "MockSession%d"        (rva 0xd7ba350, used at 0x8cf58d8)
      - address "mock%d.invalid:7777"  (rva 0xd7ba370, used at 0x8cf5a30)
    Only the row COUNT is configurable: cvar alta.ServerBrowser.MockSessionCount
    (rva 0xd7ba0d0; help text at 0xd7b9f00: "Mock online client only:
    fabricated server browser rows to list ...").
  * The real client fetches rows from the gateway (gateway/server.py already
    answers with a "Local" row), but it reaches the gateway only after a genuine
    EOS Connect login (project-status/06-gateway-login/EOS_GATE.md). That is not bypassed here.

So this tool only PRINTS the config and launch lines for the fallbacks. It never
writes game files: Engine.ini is edited by hand, after a backup, by the user
(or by the workstream that owns it).

Usage (from alta-local-server/):
    .venv/Scripts/python.exe tools/build_local_browser_patch.py [--port 7777] [--mock-rows N]
"""
from __future__ import annotations

import argparse

GAME_REL = "The Legend of California Playtest/The Legend of California Playtest/Alta"
EXE_REL = f"{GAME_REL}/Binaries/Win64/AltaClient-Win64-Test.exe"
ENGINE_INI_REL = f"{GAME_REL}/Saved/Config/WindowsClient/Engine.ini"


def direct_connect_lines(port: int) -> list[str]:
    addr = f"127.0.0.1:{port}"
    return [
        "# Path 3 (in place): join the local DS without the browser.",
        "# A) launch straight into the server (UE takes the first non-dash arg as the travel URL):",
        f'"{EXE_REL}" {addr} -log',
        "# B) or, from the main menu, open the console (~) and type:",
        f"open {addr}",
    ]


def mock_rows_snippet(n: int) -> list[str]:
    return [
        f"# Optional, cosmetic only: make the NULL/mock browser list {n} fabricated row(s).",
        "# The rows are named 'Mock Server N' at mockN.invalid:7777 (hard-wired), so they",
        "# show the browser populated but do NOT point at the local server.",
        f"# Add to {ENGINE_INI_REL} (back the file up first):",
        "[SystemSettings]",
        f"alta.ServerBrowser.MockSessionCount={n}",
    ]


def gateway_lines() -> list[str]:
    return [
        "# Path 2 (ready, but not reached by the stock client in NULL/mock mode):",
        "# run the gateway:  .venv/Scripts/python.exe -m gateway",
        "# it serves ws://127.0.0.1:5100/ws-proto and answers server_query with one 'Local' row.",
        "# Client knob (real online branch only; same as the built-in default):",
        "[/Script/AltaGame.AltaOnlineConfig]",
        "GatewayUrl=ws://127.0.0.1:5100/ws-proto",
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=7777, help="local DS UDP port")
    ap.add_argument("--mock-rows", type=int, default=0,
                    help="also print the MockSessionCount snippet with N rows")
    a = ap.parse_args(argv)

    out = ["# No _P patch built: browser rows are code-driven (see module docstring).", ""]
    out += direct_connect_lines(a.port) + [""]
    out += gateway_lines()
    if a.mock_rows > 0:
        out += [""] + mock_rows_snippet(a.mock_rows)
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
