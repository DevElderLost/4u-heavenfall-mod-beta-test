"""The cheat Quest Rotation Stabilizer, by JamoMH: the Advanced
Quests the quest counters list stop rotating. From JamoMH's codes "Quest Rotation Stabilizer" (EUR 1.1: 00A1983C and
00A19938 become E1A00000, `mov r0, r0`) and "Advanced Quest Stabilizer" (USA 1.1: 00A19804 and 00A19900), gated during
play by its own option of Mod Settings (interface/mod_settings/mod_options.c `mod_option_value`): with the option off
the game runs as without it.

This function changes, in the update's executable (canonical), the list builder of the counters' Advanced Quests
(LIST_BUILDER, FUN_00a197b8; the end of FUN_009b3864, the quest counter menu's start, jumps to it):

- POOL_SITE, `beq` after the compare of the quest's done bit (FUN_00c21fe0 was 0): a quest not done is listed whenever
  its unlock condition holds (FUN_00a15b60), and a quest done goes to its group's pool, which is picked from and
  rolled. The `b` there goes to `quest_rotation_pool_hook` (cheats/quest_rotation/quest_rotation_stub.s).
- ROLL_SITE, `bge` after the compare of the pool's roll with 40: a pool's quest is listed when its roll (0-99, from the
  seed the game keeps at 0x108B47C + 0x18) is under 40. The `b` there goes to `quest_rotation_roll_hook`.

Each hook asks `quest_rotation_on` (quest_rotation.c): on, it goes on as JamoMH's nop does; off, it takes the game's
branch. The version maps carry the patch to the base games. The cheat's option is the number of its row in Mod
Settings (mod_options.py OPTION_IDS), handed in by the caller; without one it is not hooked.
"""

import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.executable.blocks import GAME_SYMBOLS
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, load_layout

# The cheat's option (its key in mod_options.py OPTION_IDS)
QUEST_ROTATION_OPTION = "cheat_quest_rotation"
CHEATS = (QUEST_ROTATION_OPTION,)

STUB, CODE, DATA = "quest_rotation_stub", "quest_rotation", "quest_rotation_data"

# The Advanced Quests' list builder and its two branches (the instruction JamoMH's nop replaces)
LIST_BUILDER = 0xA197B8
POOL_SITE = 0xA1983C
ROLL_SITE = 0xA19938
SITES = {POOL_SITE: struct.pack("<I", 0x0A000005),      # beq 0xA19858
         ROLL_SITE: struct.pack("<I", 0xAA000009)}      # bge 0xA19964
ENTRIES = {POOL_SITE: "quest_rotation_pool_hook", ROLL_SITE: "quest_rotation_roll_hook"}
# The game's code the stub goes on to (blocks.py GAME_SYMBOLS), checked against the sites
GAME_NAMES = {"quest_list_pool_add": POOL_SITE + 4, "quest_list_unlock_check": POOL_SITE + 0x1C,
              "quest_list_roll_add": ROLL_SITE + 4, "quest_list_roll_skip": ROLL_SITE + 0x2C}


def supports_quest_rotation(code: bytes) -> bool:
    """True if both sites hold the update's branches (not patched yet)."""
    return all(len(code) >= site - BASE_ADDRESS + 4 and bytes(code[site - BASE_ADDRESS:site - BASE_ADDRESS + 4]) == word
               for site, word in SITES.items()) and \
        all(GAME_SYMBOLS[name] == address for name, address in GAME_NAMES.items())


def quest_rotation_data(options: Mapping[str, int]) -> bytes:
    """The block `quest_rotation_data` (quest_rotation.c struct quest_rotation_data): the cheat's option, NO_OPTION
    without one."""
    return struct.pack("<B3x", options.get(QUEST_ROTATION_OPTION, NO_OPTION))


def patch_quest_rotation(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat when `option_ids` names its option
    (QUEST_ROTATION_OPTION: its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it
    does not."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    if not supports_quest_rotation(code):
        raise CodeSpaceError("unexpected code at the Advanced Quests' list builder: the cheat needs the update's "
                             "executable")
    layout = layout or load_layout()
    out = bytearray(code)
    for name in (STUB, CODE):
        layout.place(out, name)
    layout.place(out, DATA, quest_rotation_data(options))
    for site, word in SITES.items():
        layout.hook(out, site, layout.symbol(STUB, ENTRIES[site]), original=word, link=False)
    return bytes(out)


__all__ = ["CHEATS", "CODE", "DATA", "ENTRIES", "LIST_BUILDER", "POOL_SITE", "QUEST_ROTATION_OPTION", "ROLL_SITE",
           "SITES", "STUB", "patch_quest_rotation", "quest_rotation_data", "supports_quest_rotation"]
