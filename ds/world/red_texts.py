"""Which words stand under the compass for which refusal (red_message.py). One table for all.

A row: our words (60 letters at most) | the game's own key for the same thing | its number in the game's dictionary, or None |
the sentences of this server it stands for. READ: the keys are out of the scripts in reader/out (which calls
PlaySystemMessage with the type Error_PlayerInput); the numbers are data/Alta.adic, looked up again before use. The words are
OURS, after the key and the owner's pictures, but for the rows of the land claim: the English text behind the keys was found later (READ,
27 December 2026: ContentStringTable.csv in the game's Alta-WindowsClient.pak), and theirs begin with the game's own. A number is only
given where the game sends the bare key: "NotEnoughCurrency" (7944) and "Broke" (7454) have a place for a name in them
(ServerText with TextArgs), and would show it empty.
The first row that fits counts. QUIET: sentences that are no fault of the player's; nothing is shown for them."""
from __future__ import annotations

import re

PERMISSION = "You don't have permission to do that"
CLAIM = "DR_Component_InteractivePlacementValidator_RequireLandClaim."

_ROWS = [
    # weapons and tools
    ("Out of ammo", "DR_Lib_PlayerWeapons.OutOfAmmo", None, r"^No ammunition for |^No more .* in the backpack\.?$"),
    ("What you were using is broken", "DR_Component_Durability.Broke", None, r"^Your .* is broken\.|^the .* is broken$"),
    ("Axe not strong enough", "Script_LumberJacking_WeakAxeError", None, r"^Axe not strong enough"),
    ("Pickaxe not strong enough", "DR_HarvestableMiningNode.RequiresATierPickaxe", None, r"^Pickaxe not strong enough"),
    ("You need a skinning knife", "ITF_IInteractable.RequiredItemError", None, r"need a skinning knife"),
    ("You cannot skin it while swimming", "", None, r"^You cannot skin it while swimming"),
    ("Nothing is left here", "", None, r"^Nothing is left of|this spot is dug out"),
    # the backpack
    ("No room: it lies at your feet", "DR_PlayerContainers.ItemsDropped", None, r"No room for .*it lies at your feet|it lies on the ground"),
    ("Your backpack could not take all of it", "DR_PlayerContainers.InventoryFull", None,
     r"stays in it,|stays there: |^\d.* is lost: |did not go into your backpack|^Still on the |no room for another (stack|item)"),
    ("Your backpack is full", "DR_PlayerContainers.InventoryFull", 5524,
     r"backpack (is full|has no room)|^there is no more space$|have no room for another"),
    ("Something else is in that place", "DR_Component_PlayerCommands.NoSpaceToSplit", None,
     r"^slot \d+ has something( else)? in it"),
    ("It does not go there", "", None, r"^(?!Lawless ).*does not go (there|into)|nothing can be put into|does not take "),
    ("That is locked or in your hand", "", None, r"slot is locked$|locked or in your hand|is in your hand or locked"),
    ("Empty it first", "DR_PlayerContainers.BagNotEmpty", None,
     r"still holds \d+ stack|with things in it$|bags are not empty|take the fuel out of|take everything out|take things out of it first"),
    ("It is full", "DR_StorageCabinet.NoMoreSpace", None,
     r"^[^.]* is full$|bags are full|^the stack in slot \d+ is full|fuel slots of .* are full|has no room: start it|the output is full"),
    # making, building
    ("You do not have the materials for that", "DR_Component_CraftingManager.MissingIngredients", None,
     r"you still need |you lack |something is missing$|^the materials are not enough"),
    ("You have to be at the right station for that", "DR_Component_CraftingManager.RequiresStation", None,
     r"^(?!.*(company|claim)).* needs (a |an )?(?-i:[A-Z])[^.]*$|no station .* near you|is done at a Weapon Modification Table"),
    ("There is no fuel for it", "", None, r"^you carry no fuel|has no fuel: |^you have no fuel"),
    ("It is too steep there", "Script_Placeable_InvalidPositionError", None, r"too steep there"),
    ("That is too near the water", "Script_Placeable_InvalidPositionError", None, r"too near the water"),
    ("The ground is too uneven there", "Script_Placeable_InvalidPositionError", None,
     r"too uneven there|too far up or down|ground is higher than that floor"),
    ("That is too far away", "Script_Placeable_InvalidPositionError", None, r"^that is too far away"),
    ("Something stands there already", "Script_Placeable_InvalidPositionError", None, r"stands there already"),
    # the land claim. One line for all of it said "It has to stand on your land claim" to a player who stood on it (SEEN, run 232043: the
    # Workbench at the tent). The game has a text for each (CLAIM + ...); what comes after its words is OURS: what to do
    ("Needs a ranch. At a tent use the Makeshift Workbench", CLAIM + "NotAllowedOnClaim", None, r"^Workbench (cannot stand on a tent|has to stand on your ranch)"),
    ("You must be on your ranch to place this: found one first", CLAIM + "MustBeOnClaim", None, r"has to stand on your ranch: found"),
    ("This cannot be placed on this claim: it needs a ranch", CLAIM + "NotAllowedOnClaim", None, r"cannot stand on a .*'s claim: it needs a ranch"),
    ("This cannot be placed on this claim: it needs a tent", CLAIM + "NotAllowedOnClaim", None, r"cannot stand on a .*'s claim: it needs a tent"),
    ("You must be on your land claim to place this: go there", CLAIM + "MustBeOnClaim", None, r"on your land claim: go to your"),
    ("You must be on a land claim: put up a tent first", CLAIM + "MustBeOnClaim", None, r"on your land claim: put up a tent"),
    ("You must be on your land claim to place this", CLAIM + "MustBeOnClaim", None, r"on your land claim"),
    ("This cannot be placed outside of your claim", CLAIM + "MustBeInsideClaim", None, r"is outside your claim"),
    ("Your land claim has no place for one more", "", None,
     r"your claim is full|can stand on one claim|claim has no place|things stand already"),
    ("This cannot be put up yet: the server has no picture", "", None, r"the server has no picture of it"),      # placing.NO_PICTURE
    # learning
    ("Recipes cannot be learned while they are lawless", "DR_Component_CraftingRecipeItem.NoLearnInPvP", None,
     r"cannot be learned while"),
    ("You know that recipe already", "DR_CraftingRecipeItem.AlreadyKnownMsg", None, r"^you know how to make .* already"),
    ("You have not learned to make that", "", None, r"you have not learned to make"),
    ("Your company's tier is too low for that", "", None, r"needs a company of tier"),
    # money
    ("You cannot pay for that", "DR_Component_Vendor.NotEnoughCurrency", None,
     r"^that costs .* and you have|^A \w+ costs .*; you have|the purse is empty$"),
    ("The shop is closed by night", "", None, r"^the shop is closed, it opens"),
    ("That is sold out", "DR_Component_Vendor.OutOfStock", 9379, r" is sold out"),
    # the body
    ("You are already at full health", "DR_Bandage.AlreadyFullHealth", None, r"already at full health"),
    ("You are not injured", "Script_ConsumableHealingSalve_NotInjuredError", None, r"^You are not injured"),
    ("You are too badly injured for that", "Script_ConsumableHealingSalve_TooInjuredError", None, r"too badly injured"),
    ("You used a salve too recently", "Script_ConsumableHealingSalve_TooRecentError", None, r"used a salve too recently"),
    ("You have no bandage", "", None, r"^You have no bandage"),
    ("There is no bandage in its slot", "", None, r"^There is no bandage in its slot"),
    ("You are still busy", "", None, r"^You are still busy|is still eating$|you are still making"),
    ("Not while you are down", "", None, r"^You cannot do that while you are down|^you are down, get up|the player is down$"),
    ("You are starving: eat something", "DR_Hunger.YouAreStarving", None, r"^You are starving"),
    ("You are hungry: eat something", "DR_Hunger.YouAreHungry", 3504, r"^You are hungry"),
    # horses and coaches
    ("Your horse is not nearby", "DR_Consumable_HorseFood.HorseNotNearby", None, r"^Your horse is not nearby"),
    ("Your horse was already fed today", "DR_Consumable_HorseFood.AlreadyFedToday", None, r"was already fed today"),
    ("Get off your horse first", "DR_LocationManager.FastTravelOnHorseError", None, r"^get off your horse first"),
    ("The coach takes nobody who is lawless", "DR_Stagecoach.LawlessCannotRide", None, r"takes nobody who is lawless"),
    ("Not while you are in a fight", "", None, r"^not while you are in a fight"),
    # what is somebody else's or shut
    (PERMISSION, "STU_Permissions.NoPermission", 4, r"have permission|belongs to this place: it stays"),
    ("Locked: defeat its guards first", "DR_Individual_LootContainer.DefeatMore", None, r"more of its guards first"),
]
ROWS = [(words, key, number, re.compile(pattern, re.I)) for words, key, number, pattern in _ROWS]
KEYS = {words.lower(): (key, number) for words, key, number, _ in ROWS if number is not None}      # our words -> the game's own

QUIET = re.compile(r"is where it is already|in order already|no container of this player|is not the player|does not say which|"
                   r"nothing of it is to be moved|has no answer to|there is no way of splitting|is none of the \d+ slots|^slot \d+ is empty|"
                   r"has nothing to do on a right click|ALTA_|^there is no backpack$|is worn already|the server cannot show|"
                   r"^entity |does not hold entity", re.I)
LONGEST = 60                                             # letters of a banner (hud_status.LETTERS)


def words_for(line: str) -> str | None:
    """The table's words for a sentence of the server; "" when it is QUIET; None when no row fits. A list or a page of text is
    never a refusal."""
    line = str(line).strip()
    if "\n" in line or len(line) > 400:
        return None
    if QUIET.search(line):
        return ""
    return next((words for words, _, _, pattern in ROWS if pattern.search(line)), None)


def sentence(why: str) -> str:
    """A refusal without a row, as short as a line has to be: its first part, or "" when even that is too long."""
    why = " ".join(str(why).replace("_", " ").split())
    for cut in (None, r" \(/", r"\. ", r"; ", r"[:;(]", r", "):
        part = re.split(cut, why)[0].strip(" .") if cut else why.strip(" .")
        if len(part) <= LONGEST:
            return part[:1].upper() + part[1:]
    return ""
