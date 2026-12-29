"""Who may do what with a thing: the game's own rule, for one player today and for more later (ALTA_PERMISSION, 24 December 2026).

  ALTA_PERMISSION=1    P at one's own thing that cannot be taken now shows the game's red line, why:
                       "You can't pick this up while items are inside", "Remove all buildings and objects to move the claim". The
                       ranch is not taken down while anything stands on it. P at what is not the player's (a settlement's) does nothing.
  ALTA_CLAIM_RULES=1   the two rules of founding: a ranch needs company tier 2, and no claim in or within 10 m of a settlement.
                       A switch of its own: it takes from the player what the server lets him do today.
Nothing here is sent to the game: only red_message.say (worker 3's red line) is called.

FOR THE OTHERS: `allowed("pickup", number)` -> bool, `why("pickup", number)` -> "" or the game's sentence. `what` is a key of
RIGHTS; `thing` is the number of a thing in the world, or a place (x, y): then it is asked of the land claim there. `who`:
an entity number, None is this server's player. More players: put their companies into COMPANY and their things into OWNERS.

READ (emulator_out/swarm4/game-side/reader/out):
  DR_Component_Permissions.txt, Func_ResolvePermissions: resolve() below is that function, line by line.
  DR_Component_Placeable.txt variables 4 to 6: everything put up has Interact (mode Public), Pickup and Customize (mode Party,
    RequireOwnerToPass, HideWhenDenied). RequireOwnerToPass: what belongs to nobody, so all of a settlement, is nobody's to take.
  all_STUI.txt, STUI_ElandClaimType_MainBase and _Tent, AllowedPermissionSettings: CLAIMS below. The first of each is the normal one.
  DR_Component_PlayerPIckup.txt states 6 and 7: P resolves PickupAccess and shows its ErrorMessage as the red line;
    line 47: a thing with HideWhenDenied is not even looked at, so P at a settlement's thing is SILENT in the game.
  DR_Component_PickupValidator_RequireEmptyStorage.txt, ..._RequireNoBuildings.txt: the two sentences for one's own things.
So it is here."""
from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass

from .. import switches

log = logging.getLogger("ds.permission")

SWITCH, FOUNDING = "ALTA_PERMISSION", "ALTA_CLAIM_RULES"
NO = "You don't have permission to do that"              # READ Content: STU_Permissions.NoPermission
NO_LOOT = "You do not have permission to loot that"      # READ Content: DR_Component_Lootable.NoLootPermission
INSIDE = "You can't pick this up while items are inside"  # READ PickupValidator_RequireEmptyStorage.ItemsInside
REMAIN = "Remove all buildings and objects to move the claim"      # READ RequireNoBuildings.BuildingsRemain
NOT_TIER = "Your company must be Tier 2 to place a ranch"          # READ DR_RanchPanel.PlacementNotRightTierError
OCCUPIED = "Land is already occupied"                    # READ, its first sentence: the whole is too long for the line
PUBLIC, PERSONAL, PARTY, LEADER, NONE = "Public", "Personal", "Party", "PartyLeader", "None"
REACH = 200.0                                            # READ DR_Component_PlayerPIckup state 3: Radius
FROM_OUTPOST = 1000.0                                    # READ STUI_LandClaimWorldSettings_Default: DistanceFromOutposts,
FROM_CLAIMS = 200.0                                      # and DistanceFromOtherLandClaims: an outpost is a blocker like a claim
_now = None                                              # the server of the newest join
OWNERS: dict = {}                                        # number of a thing -> entity of its owner; empty: placing.up is this player's
COMPANY: dict = {}                                       # entity -> (the leader's entity, {the members' entities})


@dataclass(frozen=True)
class Access:
    """The game's record Permissions, as far as it is used."""
    mode: str = PUBLIC
    owned: bool = False                                  # RequireOwnerToPass
    allow: frozenset = frozenset()
    block: frozenset = frozenset()
    text: str = NO                                       # ErrorMessage


@dataclass(frozen=True)
class Owner:
    """PersonalOwner and PartyOwner of a thing; both None: it belongs to nobody."""
    personal: int | None = None
    party: int | None = None                             # the company, named by its leader


_COMPANY_ONLY = {"interact": PARTY, "mine": PARTY, "mark": PARTY, "enter": PARTY, "build": PARTY, "place": PARTY, "respawn": PARTY,
                 "move": LEADER}
CLAIMS = {"ranch": _COMPANY_ONLY,                        # "Company Only"; with "Public" only `enter` is Public
          "tent": {**dict.fromkeys(_COMPANY_ONLY, PERSONAL), "enter": PARTY}}      # "Personal"
RIGHTS = {"interact": Access(), "open": Access(), "loot": Access(text=NO_LOOT),
          "pickup": Access(PARTY, True), "customize": Access(PARTY, True), "manage": Access(PARTY, True), "upgrade": Access(PARTY, True)}


def on(name: str = SWITCH) -> bool:
    return switches.on(name, other=True)


# ---- the game's rule ---------------------------------------------------------------------------------------------
def _company(who) -> tuple:
    return COMPANY.get(who, (who, frozenset({who})))


def resolve(owner: Owner, access: Access, who: int) -> bool:
    """READ DR_Component_Permissions, Func_ResolvePermissions."""
    if access.mode == NONE:
        return False
    if owner.personal is None and owner.party is None and not access.owned:
        return True
    if access.mode in ("", PUBLIC):
        return who not in access.block
    if access.mode == PERSONAL:
        return who == owner.personal or who in access.allow
    company = owner.party if owner.party is not None else _company(owner.personal)[0] if owner.personal is not None else None
    leader, members = _company(company) if company is not None else (None, frozenset())
    if access.mode == LEADER:
        return leader is not None and who == leader
    if access.mode == PARTY:
        return who in members or who == owner.personal or who in access.allow
    return False


# ---- what stands in this server's world ----------------------------------------------------------------------------
def _placing(server=None):
    return getattr(getattr(server or _now, "trade", None), "placing", None)


def me(server=None) -> int:
    return getattr(server or _now, "body_entity_id", None) or 3


def owner_of(thing: int, server=None) -> Owner:
    """Whose this thing is. What the player put up, and the pieces that belong to it, are his; all the rest is nobody's."""
    if thing in OWNERS:
        return Owner(personal=OWNERS[thing])
    placing = _placing(server)
    if placing is None:
        return Owner()
    building = placing.building
    if thing in placing.up or building is not None and any(thing in parts for parts in building.parts.values()):
        return Owner(personal=me(server))
    return Owner()


def claim_owner(claim, server=None) -> Owner:
    """READ all_STUI.txt: the tent is a person's (UsesPlayerOwner), the ranch the company's."""
    who = OWNERS.get(claim.number, me(server))
    return Owner(personal=who) if claim.kind == "tent" else Owner(party=_company(who)[0])


def why(what: str, thing=None, who: int | None = None, server=None) -> str:
    """"" when `who` may do `what`, else the sentence for the red line. An unknown `what` is a fault of the caller: ValueError."""
    who = me(server) if who is None else who
    at = thing if isinstance(thing, tuple) else None
    if at is not None or what in _COMPANY_ONLY and what != "interact":
        if what not in _COMPANY_ONLY:
            raise ValueError(f"{what!r} is not asked of a place")
        building = getattr(_placing(server), "building", None)
        if building is None:
            return ""
        if at is None and thing is not None:
            claim = next((c for c in building.claims() if c.number == thing), None)
            if claim is None and thing in building.world.things:
                at = building.world.things[thing].place
        if at is not None:
            claim = building.claim_at(*at[:2])
        elif thing is None:
            claim = building.claim_at(*building.world.player.position[:2])
        if claim is None:
            return ""                                    # the open land: nobody's
        from . import land_access                        # ALTA_LAND_ACCESS: the claim's second setting; the same without it
        mode = land_access.mode(claim, what, CLAIMS.get(claim.kind, _COMPANY_ONLY)[what])
        return "" if resolve(claim_owner(claim, server), Access(mode), who) else NO
    if what not in RIGHTS:
        raise ValueError(f"nobody knows the right {what!r}")
    return "" if resolve(owner_of(thing, server), RIGHTS[what], who) else RIGHTS[what].text


def allowed(what: str, thing=None, who: int | None = None, server=None) -> bool:
    return not why(what, thing, who, server)


# ---- P -------------------------------------------------------------------------------------------------------------
def say(text: str) -> bool:
    """The red line. Never raises."""
    try:
        from . import red_message
        return bool(red_message.say(text))
    except Exception as ex:  # noqa: BLE001 - the keys come first
        log.warning("[PERMISSION] no red line: %s: %s", type(ex).__name__, ex)
        return False


SHORT = (("empty", "first", INSIDE), ("take the fuel out", "first", INSIDE),
         ("uses the slots", "take things out", INSIDE), ("belongs to this place", "stays", NO), ("stays where it is", "", NO))


def short(text: str) -> str:
    """What the server says, in the game's own words where it has some."""
    low = text.lower()
    return next((said for one, two, said in SHORT if one in low and two in low), text[:1].upper() + text[1:].partition(": ")[0])


def _hook(trade) -> None:
    """P, once for each trade.Trade (a kept world has the same one at every join)."""
    if trade is None or getattr(trade, "_permission_hooked", False):
        return
    from .building import RANCH
    from .trade import TAKE, Refused
    trade._permission_hooked, placing = True, trade.placing
    keys, take, put_up = trade._keys, placing.take, placing.put_up

    def _keys(pressed) -> None:
        if TAKE not in pressed or not on():
            return keys(pressed)
        try:
            keys(pressed)
        except Refused as ex:
            no = short(str(ex))
            if no == NO:                                 # READ: HideWhenDenied, the key is silent there
                return log.info("[PERMISSION] P at something that is not the player's: nothing")
            say(no)
            raise Refused(no) from None                  # in these words: ALTA_RED_MESSAGES tells a refusal too, one text only once

    def _take(number: int) -> str:
        if on():
            no = why("pickup", number)
            if no:
                raise Refused(no)
            if placing.up.get(number) == RANCH and placing.building is not None:
                claim = next((c for c in placing.building.claims() if c.number == number), None)
                if claim is not None and placing.building.on_claim(claim):
                    raise Refused(REMAIN)
        return take(number)

    def _put_up(key: str, *args, **kw) -> str:
        no = founding(key, trade, kw.get("pose")) if on(FOUNDING) else ""
        if no:
            say(no)
            raise Refused(no)
        return put_up(key, *args, **kw)
    trade._keys, placing.take, placing.put_up = _keys, _take, _put_up


def founding(key: str, trade, pose=None) -> str:
    """ALTA_CLAIM_RULES: why this claim cannot be founded here, "" when it can or when `key` founds none."""
    from .building import RANCH, data
    kind = "ranch" if key == RANCH else data()["claims_land"].get(key)
    if not kind:
        return ""
    tiers = getattr(_now, "tiers", None)
    if kind == "ranch" and tiers is not None and not tiers.unlocked("ranch"):
        return NOT_TIER
    x, y = (pose.at if pose is not None else trade.world.player.position)[:2]
    # READ ..Validator_RequireFindValidLandClaim [17] and DR_Outpost [10]: the two circles may not touch. The claim's own is its half
    # side x 1.414 and its buffer ("radius": tent 1181, ranch 6656), not the half side alone.
    around = float(data()["claims"].get(kind, {}).get("radius") or 0.0) + FROM_CLAIMS
    from .outposts import FOUND_WITHIN                   # a place's reach goes so far past its last house
    for place in getattr(getattr(trade.world, "outposts", None), "places", ()) or ():
        if place.what == "outpost" and math.dist((x, y), place.at[:2]) < around + place.reach - FOUND_WITHIN + FROM_OUTPOST:
            return OCCUPIED
    return ""


def joined(server) -> None:
    """HOOK: ds/server.py, by name, after storage, stations, upgrades and rest, whose take() this one wraps. Never raises."""
    global _now
    _now = server
    if on() or on(FOUNDING):
        try:
            _hook(getattr(server, "trade", None))
        except Exception as ex:  # noqa: BLE001 - the player comes first
            log.warning("[PERMISSION] left out: %s: %s", type(ex).__name__, ex)
