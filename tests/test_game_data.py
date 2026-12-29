"""tools/game_data.py: the list of the game data files is whole and names no contents. `python tests/test_game_data.py`"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import game_data as G  # noqa: E402


def test_every_file_the_server_reads_is_in_the_table():
    """The names in ds/: also on a PC without data/."""
    known, asked = {n.rsplit("/", 1)[-1] for n in G.TABLE}, set()
    for path in (G.SERVER / "ds").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        asked |= {m for m in re.findall(r'(?:DATA|"data") ?/ ?"([\w.]+\.(?:json|bin|adic))"', text)}
    asked = {n for n in asked if not n.startswith(G.SAVES)}
    assert len(asked) > 20 and not asked - known, ("a row in tools/game_data.py is missing", asked - known)


def test_the_tools_in_git_are_there_and_the_page_is_the_table():
    for name, (source, tools, _more) in G.TABLE.items():
        assert source in (G.FILES, G.GAME, G.HAND, G.SERVER_SELF), name
        assert (source == G.HAND) <= (not tools), name
        for tool in tools:
            assert tool.startswith(G.E) or G.tool_there(tool), (name, tool)
    if G.PAGE.is_file():
        assert G.PAGE.read_text(encoding="utf-8") == G.page(), "run python tools/game_data.py --page"


if __name__ == "__main__":
    from tests.support import run
    run(globals())
