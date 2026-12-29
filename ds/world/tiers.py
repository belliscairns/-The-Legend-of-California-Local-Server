"""Company tiers: the party's rank (1..4) that climbs as its company challenges are done.

"Tier" is an overloaded word in this server; this module is only the FIRST of the three:
  * company progression tier (here): the party/company rank 1..4, read off the party entity's
    ITier.Tier (READ DR_Component_ProgressionRedirector_Player/_Party RootScript state 1);
  * zone danger tier (ds/world/zones.py): how dangerous an area is, 1..4, dealt out at each start;
  * enemy toughness tier (ds/world/combat.py, ALTA_TIERS): how much of a hit a tough person shrugs off.
They are different things; this module touches none of the others and uses the switch ALTA_PROGRESSION.

What the game's own scripts say (READ, source named):
  * The company rank is one value, ITier.Tier, held on the PARTY entity. A player has no rank of its
    own: DR_Component_ProgressionRedirector_Player RootScript[1] redirects Tier -> PartyEntity.ITier.Tier,
    while DR_Component_ProgressionRedirector_Party RootScript[1] gives Tier -> Self().ITier.Tier. So for a
    single player the party IS the company, and its one tier is what we keep here.
  * Each challenge SET carries a RequiredTier; a set is locked until the rank reaches it
    (DR_Component_ChallengeManager RootScript_7_EachSet[1] IsLocked: Tier.Value < Set.RequiredTier.Value,
    and RootScript_Proxy5[31] SelectedSet_IsTierLocked). So challenges of a tier above the current one
    cannot be completed early -> a later tier never counts before its own.
  * Completing enough challenges of a set grants its NextTier reward: a set reward whose RewardType is
    STUI_EChallengeRewardType_NextTier, shown as NextTier = RequiredTier.Value + 1
    (DR_Component_ChallengeManager RootScript_9_EachChallengeRewardNode[1] IsTierUpgrade / NextTier).
    That is the rank going up by one.
  * Challenges complete one at a time and are counted per set (DR_ChallengeSetWrapper RootScript,
    ChallengesComplete map, NumChallengesDispatchedComplete). We only count company challenges here.
  * The ranch is the company's land claim, owned by the party; being in the company is what grants access
    (DR_AutomationBehavior_CompanyRanchAccess, DR_CompanyOnlyDoor Passable for AllowedParty.IParty.Members).

What is OURS / from the owner's brief, NOT read: how many challenges each tier has and how many are needed
to climb (10/7, 17/14, 14/11, 14), and that the ranch opens at tier 2. Those counts live in the challenge
SET data assets, which are not in the script text; claude-code-3 extracts them to data/company_tiers.json
this round. Until that file exists we fall back to the owner's figures, marked unverified.

This module sends NOTHING to the game. It keeps the rank, listens for "challenge" events, and tells a
"tier" event when the rank climbs, for rewards.py / mail.py and the chat to pick up."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from . import events
from .. import switches

log = logging.getLogger("ds.tiers")

SWITCH = "ALTA_PROGRESSION"
TABLE_FILE = Path(__file__).resolve().parents[2] / "data" / "company_tiers.json"

# OURS: the owner's brief, NOT yet verified against the game's challenge-set assets. Shape matches the
# company_tiers.json that claude-code-3 writes this round ({"tiers": [...], "source": ...}); when that file
# is present it wins over this. "needed" null on the top tier means it never climbs further.
FALLBACK = {
    "tiers": [
        {"tier": 1, "name": "Outlanders", "challenges": 10, "needed": 7, "unlocks": []},
        {"tier": 2, "name": "", "challenges": 17, "needed": 14, "unlocks": ["ranch"]},
        {"tier": 3, "name": "", "challenges": 14, "needed": 11, "unlocks": []},
        {"tier": 4, "name": "", "challenges": 14, "needed": None, "unlocks": []},
    ],
    "source": "from the owner's brief, not yet verified against the game files",
}


def _on(name: str) -> bool:
    return switches.on(name)


def _read_file_table():
    """The table claude-code-3 wrote, or None if it is not there yet or cannot be read."""
    try:
        if TABLE_FILE.exists():
            table = json.loads(TABLE_FILE.read_text(encoding="utf-8"))
            if isinstance(table, dict) and table.get("tiers"):
                return table
    except Exception:  # noqa: BLE001 - a bad or half-written file must not stop the server
        log.exception("[TIER] could not read %s; using the built-in fallback", TABLE_FILE)
    return None


class Tiers:
    """Keeps one company rank and climbs it as company challenges are reported done.

    table: a ready {"tiers": [...]} dict (tests pass one); None means read company_tiers.json lazily,
    then fall back to the owner's figures."""

    def __init__(self, table: dict | None = None) -> None:
        self._given = table
        self._loaded: dict | None = None
        self.tier = 1
        self.done: set[str] = set()          # company challenge names already counted
        self._tier_of: dict[str, int] = {}   # name -> the tier it belongs to, so a climb can count per tier

    # -- the table --
    def _table(self) -> dict:
        if self._given is not None:
            return self._given
        if self._loaded is None:
            self._loaded = _read_file_table() or FALLBACK
        return self._loaded

    def _rows(self) -> list[dict]:
        return list(self._table().get("tiers", []))

    def _row(self, tier: int) -> dict:
        for row in self._rows():
            if row.get("tier") == tier:
                return row
        return {}

    def _top(self) -> int:
        tiers = [r.get("tier", 0) for r in self._rows()]
        return max(tiers) if tiers else self.tier

    def _needed(self, tier: int):
        """How many company challenges of this tier climb to the next; None = top tier, never climbs."""
        return self._row(tier).get("needed")

    def _count(self, tier: int) -> int:
        return sum(1 for t in self._tier_of.values() if t == tier)

    # -- counting challenges --
    def on_event(self, what: str, facts: dict) -> None:
        """A listener for "challenge". Counts a company challenge the first time it is reported done,
        then climbs if the current tier has enough. Never raises: a counting fault must not stop a run."""
        try:
            if what != "challenge" or facts.get("set") != "company" or facts.get("state") != "done":
                return
            name = facts.get("name")
            if not name or name in self.done:
                return
            tier = facts.get("tier")
            tier = self.tier if tier is None else int(tier)
            self.done.add(name)
            self._tier_of[name] = tier
            self._climb()
        except Exception:  # noqa: BLE001 - see the docstring
            log.exception("[TIER] bad challenge event ignored: %r", facts)

    def _climb(self) -> None:
        """One tier at a time, several if a batch earned it; tell "tier" for each step up."""
        while self.tier < self._top():
            need = self._needed(self.tier)
            if need is None or self._count(self.tier) < need:
                break
            self.tier += 1
            log.info("[TIER] company reached tier %d (%s)", self.tier, self._row(self.tier).get("name") or "")
            events.tell("tier", tier=self.tier)

    # -- what the rest of the world asks --
    def unlocked(self, what: str) -> bool:
        """True when some tier at or below the current one unlocks `what` (for example "ranch")."""
        want = str(what).strip().lower()
        for row in self._rows():
            if row.get("tier", 99) <= self.tier:
                if want in (str(u).strip().lower() for u in row.get("unlocks", []) or []):
                    return True
        return False

    def status(self) -> str:
        """One chat line, e.g. "Tier 1 Outlanders: 3 of 7"."""
        name = self._row(self.tier).get("name") or ""
        head = f"Tier {self.tier}" + (f" {name}" if name else "")
        need = self._needed(self.tier)
        if need is None:
            return f"{head}: {self._count(self.tier)} done (top tier)"
        return f"{head}: {self._count(self.tier)} of {need}"

    # -- saving --
    def dump(self) -> dict:
        return {"tier": self.tier, "done": dict(self._tier_of)}

    def load(self, data: dict) -> None:
        try:
            self.tier = int(data.get("tier", 1)) or 1
            self._tier_of = {str(k): int(v) for k, v in dict(data.get("done", {})).items()}
            self.done = set(self._tier_of)
            self._climb()                                # FOUND 25 Dec: a save whose count is there already stayed in the old tier
        except Exception:  # noqa: BLE001 - a bad save must not stop the server
            log.exception("[TIER] bad saved progression ignored: %r", data)


def from_env(table: dict | None = None) -> Tiers | None:
    """Off unless ALTA_PROGRESSION is set. When on, keeps the rank and starts counting challenges."""
    if not _on(SWITCH):
        return None
    tiers = Tiers(table)
    events.listen(tiers.on_event, "challenge")
    log.info("[TIER] company progression on (top tier %d, table %s)",
             tiers._top(), "given" if table is not None else ("file" if _read_file_table() else "fallback"))
    return tiers
