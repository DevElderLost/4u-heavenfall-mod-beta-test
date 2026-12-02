"""The cheat Long Sword Spirit Gauge (P3rd): the Long Sword's
spirit level loses one colour when its time is over (red to yellow, yellow to white, as in MH Portable 3rd) instead
of all of it, and a Spirit Roundslash that hits at red starts red's time again. From the players' Gateway codes for
the USA and EUR updates ("Long Sword Spirit Gauge MHP3rd Mod"), gated during play by its own option of Mod Settings
(interface/mod_settings/mod_options.c `mod_option_value`): with the option off the game runs as without it.

These functions change, in the update's executable (canonical):

- FUN_00ca9350(hunter), the Long Sword's gauge each frame (its class's vtable + 0x108, the local hunter only): its tail
  branch to FUN_00b3ac5c(hunter, -3) when the level's time is over (DROP_SITE) goes to `spirit_gauge_drop`
  (cheats/spirit_gauge/spirit_gauge.c), which drops one level instead and sets the new level's time.
- FUN_00be9c64, a hit on a monster: its call FUN_00b3ac5c(attacker, 1) for an attack that raises the level (GAIN_CALL)
  goes to `spirit_gauge_gain`, which makes the game's call and then, for the local hunter's Spirit Roundslash at red,
  sets red's time.

The times are curated (tuning.json, section cheats, `spirit_gauge_times`: the Gateway codes' 15300, 23400 and 7200,
the game's units, 60 a second). The version maps carry the patch to the base games. The cheat's option is the number
of its row in Mod Settings (mod_options.py OPTION_IDS), handed in by the caller; without one it is not hooked.
"""

import math
import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.data.tuning import tuning
from core.game.executable.blocks import GAME_SYMBOLS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

# The cheat's option (its key in mod_options.py OPTION_IDS)
SPIRIT_GAUGE_OPTION = "cheat_ls_spirit_gauge"
CHEATS = (SPIRIT_GAUGE_OPTION,)

CODE, DATA = "spirit_gauge", "spirit_gauge_data"

# FUN_00b3ac5c(hunter, delta): the Long Sword's spirit level plus `delta`, and its time (blocks.py GAME_SYMBOLS)
LEVEL_ADD = 0xB3AC5C
# FUN_00ca9350, the Long Sword's gauge each frame (its class's vtable + 0x108): `b FUN_00b3ac5c` with r1 = -3
GAUGE_FRAME = 0xCA9350
LONG_SWORD_VTABLE = 0xE6F4EC        # the Long Sword's class (the factory's table)
DROP_SITE = 0xCA9430
DROP_WORD = struct.pack("<I", 0xEAFA4609)       # b 0xb3ac5c
# FUN_00be9c64, a hit on a monster: `bl FUN_00b3ac5c` with r0 the attacker, r1 = 1
HIT = 0xBE9C64
GAIN_CALL = 0xBEA658
# The game's time of each level (s16, levels 0-3): what FUN_00b3ac5c gives a new level
LEVEL_TIMES = 0x100C254
GAME_NAMES = {"spirit_level_add": LEVEL_ADD}

# The Spirit Roundslash: the Long Sword's group 4 action 0x1E (FUN_00caabb0 through the frame's jump table)
WEAPON_GROUP, ROUNDSLASH = 4, 0x1E
TIMES = ("yellow", "white", "red")          # spirit_gauge.c struct spirit_gauge_data, in order


def supports_spirit_gauge(code: bytes) -> bool:
    """True if both sites hold the update's instructions (not patched yet)."""
    at = DROP_SITE - BASE_ADDRESS
    return len(code) >= at + 4 and bytes(code[at:at + 4]) == DROP_WORD and \
        bl_target(code, GAIN_CALL) == LEVEL_ADD and \
        all(GAME_SYMBOLS[name] == address for name, address in GAME_NAMES.items())


def spirit_gauge_times() -> dict[str, float]:
    """The curated times (tuning.json cheats `spirit_gauge_times`): yellow's after red, white's after yellow, red's
    again after a Spirit Roundslash's hit at red, in the game's units (60 a second)."""
    times = tuning("cheats", "spirit_gauge_times")
    if not isinstance(times, dict) or set(times) != set(TIMES) or not all(
            isinstance(times[key], (int, float)) and not isinstance(times[key], bool) and
            math.isfinite(times[key]) and 0 < times[key] < 1e6 for key in TIMES):
        raise ValueError("tuning.json cheats: spirit_gauge_times needs yellow, white and red, each a time above 0 and "
                         "below 1000000")
    return {key: float(times[key]) for key in TIMES}


def spirit_gauge_data(options: Mapping[str, int]) -> bytes:
    """The block `spirit_gauge_data` (spirit_gauge.c struct spirit_gauge_data): the cheat's option (NO_OPTION without
    one) and the three times as floats."""
    times = spirit_gauge_times()
    return struct.pack("<B3x3f", options.get(SPIRIT_GAUGE_OPTION, NO_OPTION), *(times[key] for key in TIMES))


def patch_spirit_gauge(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat when `option_ids` names its option
    (SPIRIT_GAUGE_OPTION: its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it
    does not."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    if not supports_spirit_gauge(code):
        raise CodeSpaceError("unexpected code at the Long Sword's gauge or a hit's level gain: the cheat needs the "
                             "update's executable")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, CODE)
    layout.place(out, DATA, spirit_gauge_data(options))
    layout.hook(out, DROP_SITE, layout.symbol(CODE, "spirit_gauge_drop"), original=DROP_WORD, link=False)
    layout.hook(out, GAIN_CALL, layout.symbol(CODE, "spirit_gauge_gain"), calls=LEVEL_ADD)
    return bytes(out)


__all__ = ["CHEATS", "CODE", "DATA", "DROP_SITE", "DROP_WORD", "GAIN_CALL", "GAUGE_FRAME", "HIT", "LEVEL_ADD",
           "LEVEL_TIMES", "LONG_SWORD_VTABLE", "ROUNDSLASH", "SPIRIT_GAUGE_OPTION", "TIMES", "WEAPON_GROUP",
           "patch_spirit_gauge", "spirit_gauge_data", "spirit_gauge_times", "supports_spirit_gauge"]
