"""The better axes and pickaxes, one tool at a time (swarm 13, worker 13, 25 December 2026).
ALTA_TOOL_TRY=axe_t2,pickaxe_t2,... (a list of names; "1" = the five of FIRST). Off: weapons.py is what it was (tests/test_tool_try.py).

ALTA_WEAPON_MORE=1 switches on 13 weapons at once, five of them with arms and shots that were never sent. This switches on single tools.
MEASURED 25 Dec (weapons.WEAPONS, compared field by field): a tool of tier 2 to 4 is sent exactly as the axe and the pickaxe of tier 1,
which were SEEN: the same script, the same arms, the same words, the same base recipe (DR_PlayerWeapon_Simple). Other are three numbers:
the mesh, the item's own recipe, the picture on its card. So the risk is that ONE mesh number.
What each can do was in weapons.TOOLS and gathering.py before (READ all_DCR.txt 41051 to 42045): chops of 50, 75, 100; a pickaxe of
strength 3, 9, 27; Heartwood and Tree Sap from tier 2, named logs from tier 3 (named_wood.py), coal and ancient trees from tier 2.
THE ORDER to try them in, each a run of its own: axe_t2 (mesh 1470), pickaxe_t2 (1805), axe_t4 (2686), pickaxe_t3 (4786),
pickaxe_t4 (2541). axe_t3 has no mesh number: it needs ALTA_WEAPON_STAND_IN=1 too and looks like axe_t2. The two legendary tools
stay behind ALTA_WEAPON_MORE."""
from __future__ import annotations

from .. import switches

FIRST = ("axe_t2", "pickaxe_t2", "axe_t4", "pickaxe_t3", "pickaxe_t4")
KNOWN = frozenset(FIRST) | {"axe_t3"}


def allowed() -> frozenset:
    said = switches.text("ALTA_TOOL_TRY").strip().lower()
    return frozenset(FIRST) if switches.is_on(said) else frozenset(w.strip() for w in said.split(",")) & KNOWN


def on(key: str) -> bool:
    """HOOK weapons.why_not: this tool may be taken in the hand without ALTA_WEAPON_MORE."""
    return key in KNOWN and key in allowed()
