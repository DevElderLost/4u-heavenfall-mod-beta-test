"""The cheat Eat and Drink Faster: the hunter's potions, drinks and meat
play as fast as with the Speed Eating skill (skill 0xD1) without having it; the row's third value, Faster Still, drinks
faster again (the row's value hands the speed, curated in mod_settings.json: 2.5 against the skill's 1.7). Only this
console's hunter. Heavenfall for Android's "eat_fast" option (4u-native's `EatFastStep`, hooks.cpp) found the skill and
the speeds; it wrote the skill into the hunter's active list every frame. Here nothing is written to the list (the
game's own state, read by every skill check): the game's own speed code asks the skill where it chooses the speed,
and the block answers yes for Speed Eating. Gated during play by its own option of Mod Settings (interface/mod_settings/
mod_options.c `mod_option_value`): with the option off the game runs as without it.

The game (the update's executable, canonical). The hunter's state `p = *(hunter + 0xE30)` keeps the motion speed at
`p + 0x39C` (f32). Three places choose it from the skills, each asking `FUN_00d04f5c(hunter, 0xD1)`:

- FUN_00b3cf18(hunter, kind), the speed an item's action starts with: kind 0 (the drink, action 0x55, whose start
  ends with a branch to it, 0xB57CB8) 1.7 for Speed Eating (or skill 0x10F), kind 1 and the others 1.8 (skill 0xD2 or
  0xD1 or 0x10F); the call for skill 0xD1 of each (SKILL_CALLS[0], SKILL_CALLS[1]);
- FUN_00b57b7c(hunter, 0 drink / 1 meal), the action itself: in the meal's motion window each frame writes 1.8 with
  skills 0xD2, 0xD1 or 0x10F, else 1.0 (SKILL_CALLS[2]).

Hooks (the three skill calls are the `bl` to has_skill, the drink's tail the `b` to FUN_00b3cf18 with r1 = 0):
`eat_fast_skill(hunter, skill)` makes the game's call and answers yes for 0xD1 while the option is on and the hunter is
this console's (FUN_00d04fbc); `eat_fast_drink(hunter, 0)` makes the game's call and, with the option at Faster Still,
turns the 1.7 it wrote into the row's speed. FUN_00b4d838 (another item's action, USA 0xB4D7E8 in
4u-native) sets a fixed 1.7 and asks no skill: not touched.

The version maps carry the sites and the functions to the base games and to MH4G (all inside runs of every map; the
hunter's offsets are the same). The option is the number of its row in Mod Settings (mod_options.py OPTION_IDS), handed
in by the caller; without one the cheat is not hooked.
"""

import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.executable.blocks import GAME_SYMBOLS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, branch_word, load_layout

# The cheat's option (its key in mod_options.py OPTION_IDS)
EAT_FAST_OPTION = "cheat_eat_fast"
CHEATS = (EAT_FAST_OPTION,)

CODE, DATA = "eat_fast", "eat_fast_data"

HAS_SKILL = 0xD04F5C            # FUN_00d04f5c(hunter, skill)
ITEM_SPEED = 0xB3CF18           # FUN_00b3cf18(hunter, kind): the speed an item's action starts with
# The three calls of has_skill(hunter, 0xD1) in the speed code: FUN_00b3cf18's two (the drink's, the other items') and
# FUN_00b57b7c's (the meal's window)
SKILL_CALLS = (0xB3CF64, 0xB3CFA0, 0xB57DA8)
SKILL_SETUP = 0xE3A010D1        # the `mov r1, #0xD1` two words before each call
DRINK_TAIL = 0xB57CB8           # in FUN_00b57b7c: `b FUN_00b3cf18` (r1 = 0, after the drink's first frame)
GAME_NAMES = {"has_skill": HAS_SKILL, "item_speed": ITEM_SPEED}


def supports_eat_fast(code: bytes) -> bool:
    """True if the three skill calls and the drink's tail are the update's (not patched yet)."""
    if len(code) < DRINK_TAIL + 4 - BASE_ADDRESS or any(GAME_SYMBOLS.get(n) != a for n, a in GAME_NAMES.items()):
        return False
    return all(bl_target(code, at) == HAS_SKILL and
               struct.unpack_from("<I", code, at - 8 - BASE_ADDRESS)[0] == SKILL_SETUP for at in SKILL_CALLS) and \
        bytes(code[DRINK_TAIL - BASE_ADDRESS:DRINK_TAIL - BASE_ADDRESS + 4]) == branch_word(DRINK_TAIL, ITEM_SPEED)


def eat_fast_data(options: Mapping[str, int]) -> bytes:
    """The block `eat_fast_data` (eat_fast.c struct eat_fast_data): the cheat's option, NO_OPTION without one."""
    return struct.pack("<B3x", options.get(EAT_FAST_OPTION, NO_OPTION))


def patch_eat_fast(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat when `option_ids` names its option
    (EAT_FAST_OPTION: its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it does
    not."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    if not supports_eat_fast(code):
        raise CodeSpaceError("unexpected code at the item actions' speed (FUN_00b3cf18, FUN_00b57b7c): Eat and Drink "
                             "Faster needs the update's executable, not patched yet")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, CODE)
    layout.place(out, DATA, eat_fast_data(options))
    for at in SKILL_CALLS:
        layout.hook(out, at, layout.symbol(CODE, "eat_fast_skill"), calls=HAS_SKILL)
    layout.hook(out, DRINK_TAIL, layout.symbol(CODE, "eat_fast_drink"), original=branch_word(DRINK_TAIL, ITEM_SPEED),
                link=False)
    return bytes(out)


__all__ = ["CHEATS", "CODE", "DATA", "DRINK_TAIL", "EAT_FAST_OPTION", "HAS_SKILL", "ITEM_SPEED", "SKILL_CALLS",
           "eat_fast_data", "patch_eat_fast", "supports_eat_fast"]
