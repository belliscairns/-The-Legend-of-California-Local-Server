"""Three scripts of the game that belong on the player's body and were never sent (swarm 13, second round).
NEW FORMS: NEVER SENT TO A GAME. Each word in a hidden run of its own first. Off without them: no script, every byte as before.

  ALTA_RANCH_TIP=1      script 2790 (DR_Component_HelpTips): the game's own tip under the button "Ranch" of the window bar, from company
                        tier 2 until the Ranch window was opened once. Needs ALTA_PANELS and the tiers (ALTA_CHALLENGES). Saved with the character
  ALTA_RANCH_TIP=bits   the same with the two widgets' own bits on. ONLY when "1" was in a game and drew nothing
  ALTA_UNLOCK_LIST=1    script 1039 (DR_Component_UnlockManager): what the personal challenges opened (personal_rewards.py), for the game's
                        wardrobe, its wheel of gestures and the piano. Needs ALTA_PERSONAL_REWARDS
  ALTA_OWN_LAND=1       script 1143 (DR_LandClaimOwner): "he is on his own main ranch". The music of coming home asks for it (music_more.py)

READ, emulator_out/swarm4/game-side/reader/out; every shape is the recorded one of data/script_state.json, and `misfit` compares it at the join:
  2790  7 bits, 3 members. [0] Power bit 0; [1] tier > 1 bit 1; [2] VisiblePanels has the ranch bit 2; [3] the tip bit 3, at bar index 5, in member 1;
        [4] a window is open bit 4; [5] while none is: a bar of its own, bit 5, in member 0; [7] the HUD's handle comes in, bit 6.
        Members 0 HUDPanelHandle, 1 navBarHandle, 2 OpenedRanchPanelAfterTier2. The handle is state 25 of the HUD 279 (DR_PlayerBody_HUD [63], [25]).
        When it is over the Power goes off [10]: then only bit 6 and member 2 are left.
  1039  8 bits, 3 members. [0] in bit 0; [1] out bit 1; [3] "it is a player" bit 2; the rest is the server's own. Member 1: Unlocks, a list of
        assets; member 0 the account's (we have no account); member 2 the party's entity (there is none). One is there from the start: Song 1.
  1143  16 bits, 6 members. [0] in bits 0 and 1; [2] out bit 2; [3] in a claim bit 3; [5] his own bit 4; [6] the main ranch bit 5. Member 5 WhileAtOwnedClaim.
INFERRED: a widget's own bit is 0 while it is drawn (SEEN so for script 2886, tip_widget.py), a condition's is its outcome.
UNKNOWN: whether the claim itself (member 3 of 1143) must be named: ours is no DR_LandClaim thing, so it is left out.
MEASURED: 121 of the game's 228 unlocks have a number in its dictionary (data/decode_names.json). One without a number is left out of the list."""
from __future__ import annotations

import json
import logging

from .. import switches

log = logging.getLogger("ds.body_forms")

TIP_SWITCH, UNLOCK_SWITCH, LAND_SWITCH = "ALTA_RANCH_TIP", "ALTA_UNLOCK_LIST", "ALTA_OWN_LAND"
HUD, HUD_LAYER = 279, 25
TIP, UNLOCKS, LAND = 2790, 1039, 1143
SHAPES = {                                               # script -> (bits, the kinds of its members)
    TIP: (7, ((12, "14d394fa0"), (12, "14d394fa0"), (1, "14d447728"))),
    UNLOCKS: (8, ((16, "14d3e92e0"), (16, "14d3e92e0"), (4, "14d394fa0"))),
    LAND: (16, ((16, "14d3f93d0"), (16, "14d3f93d0"), (16, "14d3f93d0"), (4, "14d394fa0"), (4, "14d394fa0"), (1, "14d447728"))),
}
POWER, TIER, RANCH, TIP_WIDGET, WINDOW, BAR_WIDGET, COMES_IN = (1 << n for n in range(7))
BAR_STATE = 5
UNLOCK_BITS = 0b111
AT_HOME, AWAY = 0b111111, 0b101                          # 1143 on the ranch, and elsewhere: linked, giving, no claim
FROM_THE_START = ("MusicPiece_PianoRoll_Song1",)         # READ all_STUI.txt: BeginsUnlocked, the only one
MOST = 40                                                # OURS: names in the list, gestures and tunes first; each is about 53 bits of every message of the body

_now: "Forms | None" = None
_numbers: dict | None = None


def tip_level() -> str:
    text = switches.text(TIP_SWITCH).strip().lower()
    return "bits" if text == "bits" else "1" if switches.is_on(text) else ""


def wanted() -> tuple:
    return tuple(n for n, there in ((TIP, bool(tip_level())), (UNLOCKS, switches.on(UNLOCK_SWITCH)), (LAND, switches.on(LAND_SWITCH))) if there)


def misfit(netid: int) -> str:
    from .weapons import recorded
    shape = recorded(netid) or {}
    bits, kinds = SHAPES[netid]
    have = tuple(tuple(k) for k in shape.get("var_kinds") or ())
    return "" if shape.get("branch_bits") == bits and have == kinds else f"script {netid} has another layout than the recorded one"


def number_of(name: str) -> int | None:
    """Emote_Sorry -> 1945, the number the game's dictionary has for that unlock; None: it has none."""
    global _numbers
    if _numbers is None:
        from .challenges import DATA
        try:
            rows = json.loads((DATA / "decode_names.json").read_text(encoding="utf-8"))["assets"]
            _numbers = {n[len("STUI_Unlock_"):]: int(k) for k, n in rows.items() if str(n).startswith("STUI_Unlock_")}
        except (OSError, ValueError, KeyError, TypeError) as ex:
            log.warning("[UNLOCKS] no list: data/decode_names.json cannot be read (%s)", ex)
            _numbers = {}
    return _numbers.get(name)


def at_own_ranch(server) -> bool:
    """The player stands on the claim of the ranch that he founded. Never raises."""
    try:
        building = getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None)
        player = server.world.player
        if building is None or player is None:
            return False
        claim = building.claim_at(*player.position[:2])
        return claim is not None and claim.kind == "ranch"
    except Exception as ex:  # noqa: BLE001
        log.info("[LAND] %s", ex)
        return False


class Forms:
    """One for each join; it looks four times a second and has the body's scripts sent again when something is another."""

    def __init__(self, server, scripts: tuple) -> None:
        self.server, self.world, self.scripts = server, server.world, scripts
        self._game = getattr(self.world, "things", None)
        self.opened, self.home, self._said = False, False, None

    def here(self) -> bool:
        return _now is self and getattr(self.world, "things", None) is self._game

    # -- the saved part: only the tip's --
    def dump(self) -> dict:
        return {"opened_ranch": self.opened}

    def load(self, saved) -> None:
        self.opened = bool((saved or {}).get("opened_ranch"))

    # -- what is true now --
    def _shown(self) -> list:
        return list(getattr(getattr(self.server, "panels", None), "shown", ()) or ())

    def tier(self) -> int:
        tiers = getattr(self.server, "tiers", None)
        return int(getattr(tiers, "tier", 1) or 1)

    def unlocks(self) -> tuple:
        names = getattr(getattr(self.server, "personal", None), "unlocked", None) or ()
        names = sorted((*FROM_THE_START, *names), key=lambda n: not n.startswith(("Emote_", "MusicPiece_")))       # else in the order they came
        numbers = (number_of(n) for n in names)
        return tuple(dict.fromkeys(n for n in numbers if n is not None))[:MOST]

    def step(self, clock: float, x: float, y: float) -> None:
        if not self.here():
            return
        if TIP in self.scripts and not self.opened and self.tier() > 1 and "ranch" in self._shown():
            self.opened = True                           # READ [9]
            log.info("[TIP] the Ranch window was opened: its tip is over for good")
        if LAND in self.scripts:
            self.home = at_own_ranch(self.server)
        now = (self.opened, self.tier() > 1, self.home, self.unlocks() if UNLOCKS in self.scripts else ())
        if now != self._said:
            first, self._said = self._said is None, now
            changed = getattr(getattr(self.server, "panels", None), "_changed", None)
            if callable(changed) and not first:
                changed()

    # -- the states --
    def tip(self, state: dict, entity: int, instances: dict) -> dict:
        from .producer import NodeHandle
        own, hud = instances.get(TIP), instances.get(HUD)
        if self.opened or own is None or hud is None:
            return dict(state, branch_value=COMES_IN, var_values={2: True} if self.opened else {})
        shown, bits, values = self._shown(), POWER | COMES_IN, {0: NodeHandle(entity, hud, HUD_LAYER)}
        if shown:
            bits |= WINDOW
        if self.tier() > 1:
            bits |= TIER | (RANCH if "ranch" in shown else 0)
            if not shown:                                # its own bar stands only while no window is open
                values[1] = NodeHandle(entity, own, BAR_STATE)
                if tip_level() == "bits":
                    bits |= TIP_WIDGET | BAR_WIDGET
        return dict(state, branch_value=bits, var_values=values)

    def unlocked(self, state: dict) -> dict:
        from .inventory import AssetRef, ListOf
        numbers = self.unlocks()
        return dict(state, branch_value=UNLOCK_BITS, var_values={1: ListOf(*map(AssetRef, numbers))} if numbers else {})

    def land(self, state: dict) -> dict:
        return dict(state, branch_value=AT_HOME if self.home else AWAY, var_values={5: True} if self.home else {})


# --- for ds/server.py (no window: these three stand behind every window's scripts, so not in window_registry.py)
def with_forms(extra: str) -> str:
    """HOOK: the scripts that are wanted, behind all the others, so that those keep their numbers. They sleep (no bit) until `state_of` says more."""
    have = {item.strip().partition(":")[0] for item in extra.split(",")}
    if str(HUD) not in have:
        return extra
    for netid in wanted():
        try:
            why = misfit(netid) if str(netid) not in have else "it is there already"
        except Exception as ex:  # noqa: BLE001 - this is the making of the player's body: without it no world
            why = f"{type(ex).__name__}: {ex}"
        if why:
            log.warning("[BODY] script %d is left out: %s", netid, why)
            continue
        extra = f"{extra},{netid}"
    return extra


def state_of(netid: int, state: dict, entity: int, instances: dict) -> dict:
    """HOOK: the state of one of the three as it is now; the same object for every other script. Never raises."""
    if netid not in SHAPES or _now is None or netid not in _now.scripts or not _now.here() or state.get("var_members") != len(SHAPES[netid][1]):
        return state
    try:
        return _now.tip(state, entity, instances) if netid == TIP else _now.unlocked(state) if netid == UNLOCKS else _now.land(state)
    except Exception as ex:  # noqa: BLE001 - the player comes first
        log.error("[BODY] script %d could not be written: %s: %s", netid, type(ex).__name__, ex)
        return state


def joined(server) -> Forms | None:
    """HOOK: ds/server.py _join_windows, by name."""
    global _now
    before, _now = _now, None
    life = getattr(server.world, "life", None)
    if before is not None and life is not None and before in life.managers:
        life.managers.remove(before)
    scripts = tuple(n for n in wanted() if not misfit(n))
    if not scripts or life is None:
        return None
    _now = Forms(server, scripts)
    if TIP in scripts:
        from . import progress_save
        progress_save.keep(progress_save.character_register(server), "ranch_tip", _now.dump, _now.load)
    if LAND in scripts:
        _now.home = at_own_ranch(server)
    life.managers.append(_now)
    changed = getattr(getattr(server, "panels", None), "_changed", None)
    if callable(changed):
        changed()                                        # the join's own message was made before this part was there
    return _now
