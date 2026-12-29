"""What a better thing costs on a shelf (swarm 13, round 2, worker 5).

  ALTA_BETTER_PRICE=1     an Uncommon, Rare or Epic scroll or thing costs what the game asks. Off: the common one's price, as before.
  It counts only what is better here: a scroll with the word scrolls of ALTA_STATION_WORK, a gun, tool or garment with the word loot of
  ALTA_ITEM_QUALITY. RULES ONLY: another number in the price of a row.

READ (DR_Component_Vendorable [6] and Func_GetBuyCost; the two curves in game-side-2026-12-22/README.md): price x (1 + C_Quality_VendorPriceScalar) =
1, 1.4, 2.2, 3.25, and above Common also x (1 + C_Quality_CostScalar_TierCorrection) = 4, 3, 1.5, 1 for tier 1 to 4 ("scales lower quality items,
mostly guns and their recipes, up"); over 10 it is rounded up; the price in things (fish heads) too, always. A scroll's tier is its recipe's
(DR_CraftingRecipeItem [4]). So 1.4, 2.2, 3.25 alone are right for tier 4; the four of tier 3 cost 1.5 times that, the two of tier 2 three times.
gear.py pays by the same factors, a fifth of it: with the common price on the shelf an Epic gun of tier 2 brought more than it cost."""
from __future__ import annotations

import math

from .. import switches

SWITCH = "ALTA_BETTER_PRICE"


def _what(key: str, extras: dict) -> tuple[int, int]:
    """(1 to 3 for a better one that is one here, its tier); (0, 0): a common one."""
    from . import gear, learning, station_work
    q = station_work.grade(key, extras)
    if q:
        from .trade import data
        recipe = learning.teacher(key, q)[0][0]
        return q, min(4, max(1, int((data()["recipes"].get(recipe) or {}).get("tier") or 4)))
    word = str(extras.get("quality") or "")
    if word in gear.QUALITIES[1:gear.BEST + 1] and "loot" in gear.words() and gear.can_vary(key):
        return gear.QUALITIES.index(word), gear.tier_of(key)
    return 0, 0


def scale(key: str, extras: dict) -> float:
    if not extras or not extras.get("quality") or not switches.on(SWITCH):
        return 1.0
    from .gear import CURVES, TIER
    q, tier = _what(key, extras)
    return CURVES["price"][q] * TIER[tier] if q else 1.0


def set_price(row) -> None:
    """HOOK shops.Row: its price and what it takes in things, by its quality."""
    by = scale(row.key, row.extras)
    if by == 1.0:
        return
    price = round(row.price * by, 6)
    row.price = float(math.ceil(price)) if price > 10 else round(price, 2)
    if row.pay:
        row.pay = row.pay[0], float(math.ceil(round(row.pay[1] * by, 6)))
