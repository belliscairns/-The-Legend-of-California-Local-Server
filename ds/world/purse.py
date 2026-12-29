"""The player's money, shown at the bottom of the inventory (SEEN 22 December 2026, run 145804: 125.00). OFF BY DEFAULT.

READ from the scripts' own rules and data/script_state.json:
- The purse is script 880 (DR_Component_CurrencyManager) on the body. Simulated: 7 branch bits, variables type 11, 6 members;
  member 0, Ledger, is a map from a currency (an asset) to an amount, member 3 is Func_GetAmount.
- The inventory panel (703) asks the purse GetAmount(currency, true) for every currency, shows those above 0, and gets the
  picture for it from GetCurrencyWidget in the currency library: script 4915 (DR_Lib_ICurrency), which belongs on the
  library entity (inventory.Bag._library) as the item library does.
- An amount is a script BigNumber, a double. In the box of a map value (inventory.AnyValue) it is type number 12: the list
  148eb4b70 is 24 types, each plain, list, optional, map: 0 bool, 4 text, 8 number, 12 BigNumber, 16 uint64, ... 32 struct
  (READ: the names from the functions it calls). A plain BigNumber sits in the box itself, with no pointer and no 'Ref '.
  A double travels as a 0 and its 64 bits (149e8e740).

- Func_GetAmount is set by state 6 of 880, function 0 (READ from the saved script of run 142232, out/step6/q1money). In
  Simulated mode the game takes that variable from the server too.
- GetCurrencyWidget splits an amount into dollars and cents with the library's own variable DenominationsByCurrencyType, a
  map from a currency to its list of denominations, the smallest Divisor first (dollar 1, cent 100). It is member 1 of 4915;
  member 0 is CurrencyItemByDenomination, the item for a denomination, only used to make items. In Simulated mode the game
  takes members 0 and 1 from the server (variables mask 3). Member 2, AllDCRs, it does not read.
- A list sits in the box itself, type number 29 for a list of assets, 28 for one asset (READ: 148e1b950, 148e1b720).
- The panel shows the money with a "for each currency" (state 4 of 703), which runs one copy of a small script per currency:
  801 (RootScript_1_EachCurrency). On an entity that comes from a server the game does not make these copies: it takes their
  instance numbers from what the server left for that state (its custom data) and waits for them (READ 1476a4c90, 1472c86f0;
  SEEN run 142921: no copy, and so no money line). So Purse.with_copies sends the copies and the list. The list is, per copy,
  a 1, the instance number (as the difference from the one before) and its currency, then a 0. In that list alone an asset is
  its 8 raw bytes, not its NetId (READ 149e94cc0: the helper 14d509e38 knows no NetIds).
- 801 has 3 variables; the server's are Count and currencyType (mask 6). Branch bit 0 is the link with the panel, bit 1 the
  condition "Count > 0 or the currency is always shown".
- The amount is split by a shared script function, so script 5577 on the main entity is needed too (producer.py,
  SHARED_FUNCTIONS_SCRIPT). Without it the money box is made but stays empty (SEEN run 145210).

Switch: ALTA_MONEY=125 gives 125 of personal cash, ALTA_MONEY="cash*125,coins*20" both. Default: none.

COINS THAT ARE FOUND (23 December 2026). In the game a stack of money is never a thing in a slot: the four money items
(DCR_Item_Currency_Cash_Dollars, _Cents, DCR_Item_Coins_Gold, _Silver; all_DCR.txt lines 15306 to 15390) carry
DR_Component_Currency with a DenomInfo, and ICurrencyManager.AddCurrency of the purse takes them in (READ
DR_Component_CurrencyManager.txt, procedure AddCurrency). A denomination is worth 1 / Divisor of its currency: a cent
and a silver coin are a hundredth (READ all_STUI.txt, the four STUI_CurrencyDenomInfo_ blocks). So take_in() below: money out of a chest, a
sack, a reward or a sale goes into the ledger and no slot is used. Nothing new is sent: the ledger is the same map with
another amount (the shops change it the same way). Without a purse (no ALTA_MONEY) take_in answers None and the caller
does what it did before. ALTA_MONEY_ITEMS=slot switches it off: money is a thing in a slot again."""
from __future__ import annotations

import logging
import os
import struct

from .inventory import TAG_VRNT, Asker, AssetRef, ListOf, _write_count_delta
from .producer import TAG_DSAS, TAG_PRIM, BitWriter, _write_int16_delta, _write_int_delta
from .. import switches

log = logging.getLogger("ds.purse")

PURSE, LIBRARY = 880, 4915
MEMBERS, LEDGER, GET_AMOUNT = 6, 0, 3
CURRENCY = {"cash": 771, "coins": 849}                   # STUI_ECurrencyType_Cash_Personal, _Coins_Ranch
GET_AMOUNT_STATE = 6                                     # the state of 880 that sets Func_GetAmount
DENOMINATIONS = {771: (4678, 4679), 849: (4681, 4680)}   # STUI_CurrencyDenomInfo_: Cash_Dollar, _Cents; Coins_Gold, _Silver
ITEMS = {4678: 299, 4679: 1666, 4681: 350, 4680: 738}    # DCR_Item_: Currency_Cash_Dollars, _Cents; Coins_Gold, _Silver
LIBRARY_ITEMS, LIBRARY_DENOMINATIONS = 0, 1              # members of 4915
PANEL, PANEL_NODES, PANEL_LIST = 703, 27, 4              # the inventory panel: its states and actions, its "for each currency"
COPY, COPY_COUNT, COPY_CURRENCY = 801, 0, 1              # what runs per currency, and the two variables the server sends
COPY_LINKED, COPY_SHOWN = 1, 2                           # its branch bits
ALWAYS_SHOWN = {771}                                     # AlwaysShowInInventory of the currency
# item -> (which money, what one piece is worth): the Divisor of its denomination, READ all_STUI.txt, the four STUI_CurrencyDenomInfo_ blocks
MONEY_ITEMS = {"currency_cash_dollars": ("cash", 1.0), "currency_cash_cents": ("cash", 0.01),
               "coins_gold": ("coins", 1.0), "coins_silver": ("coins", 0.01)}


class BigNumber:
    def __init__(self, amount: float) -> None:
        self.amount = float(amount)

    @property
    def empty(self) -> bool:
        return self.amount == 0

    def write_delta(self, p) -> int:
        p.write_bits(TAG_PRIM, 32)
        p.write_bit(0)                                   # 64 raw bits follow
        low, high = struct.unpack("<2I", struct.pack("<d", self.amount))
        p.write_bits(low, 32)
        p.write_bits(high, 32)
        return 0


class _Box:
    """A map value that sits in the box itself (see inventory.AnyValue, which holds a struct behind a pointer)."""
    TYPES = {BigNumber: 12, AssetRef: 28, ListOf: 29}    # 29: a list of assets

    def __init__(self, value) -> None:
        self.value = value

    def write_delta(self, p) -> int:
        q = Asker(p)
        q.yes(TAG_VRNT)
        _write_count_delta(p, self.TYPES[type(self.value)])
        q.value(self.value)
        return q.noes


class AssetMap:
    """{NetId of an asset: value}. Written like inventory.SlotMap, with an asset as the key."""

    def __init__(self, values: dict) -> None:
        self.values = {k: v for k, v in values.items() if not getattr(v, "empty", False)}

    @property
    def empty(self) -> bool:
        return not self.values

    def write_delta(self, p) -> int:
        q = Asker(p)
        for netid in sorted(self.values):
            q.yes()                                      # one more
            q.value(AssetRef(netid))
            q.value(_Box(self.values[netid]))
        q.no()                                           # no more
        q.no()                                           # none removed
        return q.noes


class FunctionRef:
    """A function value (Alta::FDSFunc): entity, script instance, state, and which function of that state."""

    def __init__(self, entity: int, instance: int, state: int, function: int = 0) -> None:
        self.numbers = (entity, instance, state, function)

    def write_delta(self, p) -> int:
        q = Asker(p)
        for k, number in enumerate(self.numbers):
            if number:
                q.yes(TAG_PRIM)
                (_write_int_delta if k < 2 else _write_int16_delta)(p, number)
            else:
                q.no()
        return q.noes


def copies_list(copies: list, asset_id) -> BitWriter:
    """What a "for each asset" state is told about its copies: [(instance number, NetId of its asset)]."""
    w, before = BitWriter(), 0
    for number, netid in copies:
        w.write_bit(1)                                   # one more
        _write_int16_delta(w, number - before)           # 146f1e930; the same as a 16-bit number up to 255
        before = number
        w.write_bit(1)                                   # the value changed (a generic delta against nothing)
        q = Asker(w)
        for _ in range(3):                               # the struct, element 0, its member Value
            q.yes()
        q.yes(TAG_DSAS)
        raw = asset_id(netid)
        w.write_bits(raw & 0xFFFFFFFF, 32)
        w.write_bits(raw >> 32, 32)
        q.yes()                                          # the end
    w.write_bit(0)
    return w


class Purse:
    def __init__(self, amounts: dict) -> None:
        self.amounts = {CURRENCY[name]: float(amount) for name, amount in amounts.items()}

    def add(self, name: str, amount: float) -> float:
        """`name` is "cash" or "coins". -> what the purse holds of it now."""
        key = CURRENCY[name]
        self.amounts[key] = round(max(0.0, self.amounts.get(key, 0.0) + float(amount)), 2)
        return self.amounts[key]

    def body_scripts(self, extra: str) -> str:
        have = {item.strip().partition(":")[0] for item in extra.split(",")}
        return extra if str(PURSE) in have else f"{extra},{PURSE}"

    def live_state(self, netid: int, state: dict, entity: int, instances: dict) -> dict | None:
        held = (state.get("var_values") or {}).get(COPY_CURRENCY)
        if netid == COPY and isinstance(held, AssetRef):          # one of the panel's money lines: its amount now
            return self._line(state, held.netid)
        if (netid, state.get("var_members")) != (PURSE, MEMBERS):
            return None
        return dict(state, var_values={LEDGER: AssetMap({k: BigNumber(v) for k, v in self.amounts.items()}),
                                       GET_AMOUNT: FunctionRef(entity, instances[PURSE], GET_AMOUNT_STATE)})

    def with_copies(self, instances: list) -> list:
        """The body's script instances [(number, script, state)] plus one copy of 801 per currency, and the list of them
        for the panel."""
        shape, numbers = recorded(COPY), {netid: number for number, netid, _ in instances}
        if shape is None or PANEL not in numbers:
            return instances
        first = max(number for number, _, _ in instances) + 1
        copies = [(first + k, netid) for k, netid in enumerate(CURRENCY.values())]
        told = copies_list(copies, asset_id)
        out = [(number, netid, dict(state, nodes=PANEL_NODES, custom_data={PANEL_LIST: told}) if netid == PANEL else state)
               for number, netid, state in instances]
        for number, currency in copies:
            out.append((number, COPY, self._line(dict(shape, parent=numbers[PANEL]), currency)))
        return out

    def _line(self, state: dict, currency: int) -> dict:
        """The state of the copy that shows this currency."""
        amount = self.amounts.get(currency, 0.0)
        values = {COPY_CURRENCY: AssetRef(currency)}
        if amount:
            values[COPY_COUNT] = BigNumber(amount)
        shown = COPY_SHOWN if amount or currency in ALWAYS_SHOWN else 0
        return dict(state, branch_value=COPY_LINKED | shown, var_values=values)


def money_of(key: str) -> tuple | None:
    """("cash" or "coins", what one piece is worth) for one of the four money items, None for anything else."""
    return MONEY_ITEMS.get(key)


def worth(contents: dict) -> dict:
    """{"cash": 12.5, "coins": 3.0} of the money items among {item: how many}; other things are not counted."""
    out: dict = {}
    for key, count in contents.items():
        if key in MONEY_ITEMS and count > 0:
            name, each = MONEY_ITEMS[key]
            out[name] = round(out.get(name, 0.0) + each * float(count), 2)
    return out


def money_text(amounts: dict) -> str:
    """"$12.50 and 3.00 coins"."""
    return " and ".join(f"${v:,.2f}" if k == "cash" else f"{v:,.2f} coins" for k, v in amounts.items() if v)


def keeps_slots() -> bool:
    """ALTA_MONEY_ITEMS=slot: found money stays a thing in a slot, as before 23 December 2026."""
    return switches.text("ALTA_MONEY_ITEMS").strip().lower() in ("slot", "slots", "item", "items", "0", "off", "no")


def take_in(panels, key: str, count: float) -> str | None:
    """Found money goes into the purse of this HUD (panels.HudPanels) and not into a slot. -> what was added as a sentence,
    or None when this is no money, when there is no purse, or when ALTA_MONEY_ITEMS=slot: the caller then gives the thing."""
    purse = getattr(panels, "purse", None)
    if key not in MONEY_ITEMS or purse is None or keeps_slots() or not count > 0:
        return None
    name, each = MONEY_ITEMS[key]
    amount = round(each * float(count), 2)
    purse.add(name, amount)
    panels.version = getattr(panels, "version", 0) + 1   # the game gets the ledger again with the next message
    log.info("[PURSE] %g %s is %s more: %.2f now", count, key, money_text({name: amount}), purse.amounts[CURRENCY[name]])
    return f"{money_text({name: amount})} into the purse"


def asset_id(netid: int) -> int:
    from . import sim
    if not sim.ADIC_RECORDS and sim.DEFAULT_ADIC_PATH:
        sim.load_adic(sim.DEFAULT_ADIC_PATH)
    return sim.ADIC_RECORDS[netid]


def recorded(netid: int) -> dict | None:
    """The script's shape in Simulated mode, None when it was never recorded."""
    from . import script_state
    return script_state.state_for(asset_id(netid), 2)


def library_recorded() -> bool:
    return recorded(LIBRARY) is not None


def library_state(netid: int, state: dict | None) -> dict | None:
    """The state of a script on the library entity: the currency library's with its two tables filled in."""
    if netid != LIBRARY or not state or state.get("var_members") != 2:
        return state
    return dict(state, var_values={
        LIBRARY_ITEMS: AssetMap({k: AssetRef(v) for k, v in ITEMS.items()}),
        LIBRARY_DENOMINATIONS: AssetMap({k: ListOf(*map(AssetRef, v)) for k, v in DENOMINATIONS.items()})})


def library_scripts() -> tuple:
    """What the library entity needs for the money, on top of its other scripts."""
    wanted = switches.on("ALTA_MONEY", other=True)
    return (LIBRARY,) if wanted and library_recorded() else ()


def from_env() -> Purse | None:
    text = switches.text("ALTA_MONEY").strip().lower()
    if text in ("", "0", "off", "no", "false"):
        return None
    amounts = {}
    for item in (x.strip() for x in text.split(",") if x.strip()):
        name, star, count = (part.strip() for part in item.partition("*"))
        if not star:
            name, count = "cash", name
        try:
            amounts[name] = float(count)
            if name not in CURRENCY or not 0 <= amounts[name] < float("inf"):
                raise ValueError
        except ValueError:
            amounts.pop(name, None)
            log.warning("ALTA_MONEY: %r is left out; known: 125, %s", item, ", ".join(f"{n}*125" for n in CURRENCY))
    if not amounts:
        return None
    if not library_recorded():
        log.warning("ALTA_MONEY: no money is sent. The layout of the currency library (script %d) is not recorded yet, see "
                    "ds/world/purse.py", LIBRARY)
        return None
    return Purse(amounts)
