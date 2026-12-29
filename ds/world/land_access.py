"""Who may enter a land claim: the game's two settings, on the claim's own page (ALTA_LAND_ACCESS=1, off without it; with ALTA_COMPANY_PAGE).

READ all_STUI.txt, AllowedPermissionSettings, two of each kind of claim; the first is the one a new claim has:
  ranch   "Company Only": everything is the company's, moving the claim its leader's
          "Public" (the second): only PhysicalAccess, to walk on it, is everybody's. BUILDING STAYS THE COMPANY'S in both, and so do doors,
          boxes and stations: the game has no setting that lets strangers build, and none is made here.
  tent    "Personal": all is its owner's, only his company walks on it
          the second: the company also uses things and puts things up there; building, mining and moving stay his. Its name is in a text
          this project has not read: "Party" is OURS.
WHAT IT DOES TODAY: one player, whose claim it is, may do everything in both. permission.why() asks it for everybody else (permission.COMPANY),
and the page "What you may do here" shows it to them. Who may change it: him who may move the claim (OURS; the game's page was not read).
Saved with the world by the claim's place; a claim that stands anew elsewhere begins with the first setting. Nothing new is sent."""
from __future__ import annotations

import logging

from .. import switches
from .trade import Refused

log = logging.getLogger("ds.land_access")

SWITCH = "ALTA_LAND_ACCESS"
PUBLIC, PARTY = "Public", "Party"
NAMES = {"ranch": ("Company Only", PUBLIC), "tent": ("Personal", PARTY)}
CHANGES = {"ranch": {"enter": PUBLIC}, "tent": {"interact": PARTY, "place": PARTY}}          # READ: what the second one says otherwise
SAYS = {"ranch": ("Only your company may enter now.", "Everybody may enter now. Only your company builds and uses things."),
        "tent": ("Only you use what stands here now.", "Your company may use things and put things up here now.")}
_now: "LandAccess | None" = None


def on() -> bool:
    return switches.on(SWITCH, other=True)


def now() -> "LandAccess | None":
    return _now if _now is not None and on() and _now.world.things is _now._game else None


def mode(claim, what: str, normal: str) -> str:
    """HOOK permission.why: the mode of this right on this claim now."""
    me = now()
    return normal if me is None or not me.second(claim) else CHANGES.get(claim.kind, {}).get(what, normal)


def name(claim) -> str | None:
    """HOOK ranch.Ranch.hint: the setting's name; None without the switch."""
    me = now()
    return None if me is None or claim.kind not in NAMES else NAMES[claim.kind][me.second(claim)]


def rows(page, claim) -> list:
    """HOOK ranch.Ranch.lines."""
    from . import permission
    from .shop_pages import Line
    me = now()
    if me is None or claim.kind not in NAMES or permission.why("move", claim.number):
        return []
    names, second = NAMES[claim.kind], me.second(claim)
    return [Line(f"Access: {names[second]}. Make it {names[not second]}", act=lambda: me.change(claim), short=f"Make it {names[not second]}")]


class LandAccess:
    def __init__(self, server) -> None:
        self.server, self.world = server, server.world
        self._game = self.world.things
        kept = getattr(self.world, "_land_access", None)     # a kept world without a saved game
        self.open: set[str] = kept if kept is not None else set()
        self.world._land_access = self.open

    @staticmethod
    def _key(claim) -> str:
        return f"{claim.kind}@{round(claim.place[0])},{round(claim.place[1])}"

    def second(self, claim) -> bool:
        return self._key(claim) in self.open

    def change(self, claim) -> str:
        from . import permission
        no = permission.why("move", claim.number)
        if no:
            raise Refused(no)
        building = self.server.trade.placing.building
        if not any(c.number == claim.number for c in building.claims()):
            raise Refused("it does not stand any more")
        key = self._key(claim)
        self.open ^= {key}
        self.open &= {self._key(c) for c in building.claims()}       # of those that are gone nothing is kept
        log.info("[LAND] %s is now %s", key, NAMES[claim.kind][key in self.open])
        return SAYS[claim.kind][key in self.open]

    def dump(self) -> list:
        return sorted(self.open)

    def load(self, saved) -> None:
        if not isinstance(saved, list):
            raise ValueError("no settings of land claims")
        self.open.clear()
        self.open |= {k for k in saved if isinstance(k, str) and k.partition("@")[0] in NAMES}


def joined(server) -> None:
    """Called by build_tools.joined."""
    global _now
    _now = None
    if not on() or getattr(getattr(getattr(server, "trade", None), "placing", None), "building", None) is None:
        return
    from . import progress_save
    me = LandAccess(server)
    progress_save.keep(progress_save.world_register(server), "land_access", me.dump, me.load)
    _now = me
