"""The cheat Instant Gather: one gather at a gathering point (herbs,
mushrooms, honey, bugs, bones, ore...) or one carve gives everything the point had left, each item through the
game's own steps, instead of A again for each with its animation. Heavenfall for Android's "Gather everything in
one press" (its `gather_all`, mh4n/port/src/gather.cpp), as a cheat of every build, gated during play by its own
option of Mod Settings (interface/mod_settings/mod_options.c `mod_option_value`): with the option off the game runs
as without it.

The hunter's gather and carve actions are one function, FUN_00b56708(hunter, type) (the types 0 to 7 are the actions
0x4D, 0x4E, 0x51, 0x52, 0x53, 0x54, 0x94 and 0x95; type 9, a quest's object, takes another path). At its animation's
moment it counts the point (FUN_005b95d8), rolls the item (FUN_005b9ba0), counts the save's gathers and the first
quests' steps and gives the item (FUN_00b109f4). Two of its calls go to the block `instant_gather`
(cheats/instant_gather/instant_gather.c), in the update's executable (canonical):

- COUNT_CALL, `bl FUN_005b95d8(sPop, area, place, table, &rare)`, the hunter's point counted as the game counts it (a
  sure gather, else the chance that the point ends here, else one less; endless points give 1 and stay): the block
  notes the counts of the map's points, makes the game's call and remembers the point whose counts changed;
- GIVE_CALL, `bl FUN_00b109f4(hunter, type, item, count)`, the item with its tool use and break, the skills and the
  pouch: the block makes the game's call first, then, for this console's hunter, repeats the count, the roll, the
  counts and the give on the same point while it has gathers left (the stop rules are in the C's head comment).

Both calls stand beside Fast Gathering's two (gameplay/fast_gathering/: the motion speed call and the skill check in the
same function). The version maps carry the patch to the base games. The cheat's option is the number of its row in Mod
Settings (mod_options.py OPTION_IDS), handed in by the caller; without one it is not hooked. The limit of extra
gathers is curated (tuning.json, section cheats, `instant_gather_limit`).
"""

import struct
from collections.abc import Mapping

from core.cheats.gates import NO_OPTION, option_numbers
from core.game.data.tuning import tuning
from core.game.executable import session
from core.game.executable.blocks import GAME_SYMBOLS, INSTANT_GATHER_DATA_SIZE
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

# The cheat's option (its key in mod_options.py OPTION_IDS)
INSTANT_GATHER_OPTION = "cheat_instant_gather"
CHEATS = (INSTANT_GATHER_OPTION,)

CODE, DATA, STATE = "instant_gather", "instant_gather_data", "instant_gather_state"

# FUN_00b56708(hunter, type), the gather and carve action: its two calls the block takes (blocks.py GAME_SYMBOLS names
# the callees)
GATHER_ACTION = 0xB56708
POINT_COUNT = 0x5B95D8      # FUN_005b95d8(sPop, area, place, table, &rare): 0 none, 1 a gather, 2 the last, 3 spent
POINT_ROLL = 0x5B9BA0       # FUN_005b9ba0(sPop, table): the table's entry rolled
GIVE = 0xB109F4             # FUN_00b109f4(hunter, type, item, count)
COUNT_CALL = 0xB56BE8       # in FUN_00b56708: `bl FUN_005b95d8`
GIVE_CALL = 0xB56EDC        # in FUN_00b56708: `bl FUN_00b109f4`: r0 the hunter, r1 the type, r2 the item, r3 the count
GAME_NAMES = {"gather_point_count": POINT_COUNT, "gather_point_roll": POINT_ROLL, "gather_give": GIVE}
LIMIT_MAX = 255

# The game's objects' fields the C reads, in the update's layout (the canonical one; both MH4U base games' too) and in
# MH4G's (the data block's words, which the rebase writes: session.note_version_data). The save object's data starts at
# + 0x5C (MH4G + 0x58, save_base.py): the gather counts (u8, the rare ones' after them) are at the data's + 0xF1DA;
# the quest manager keeps the quest's number at + 0xAD50 (MH4G + 0xAD4C: its FUN_00690728, the first quest's test,
# reads it there) and its notes (FUN_00be28e8's object) at + 0xE220 (MH4G + 0xDA18: its gather action adds 0xD800
# and 0x218)
SAVE_GATHERS = 0xF236
QUEST_NUMBER = 0xAD50
QUEST_NOTES = 0xE220
BY_VERSION = {"jpn_base": (0xF232, 0xAD4C, 0xDA18)}


def supports_instant_gather(code: bytes) -> bool:
    """True if both calls hold the update's (not patched yet) and the block's game names are the update's."""
    return len(code) >= max(COUNT_CALL, GIVE_CALL) + 4 - BASE_ADDRESS and \
        bl_target(code, COUNT_CALL) == POINT_COUNT and \
        bl_target(code, GIVE_CALL) == GIVE and all(GAME_SYMBOLS.get(n) == a for n, a in GAME_NAMES.items())


def gather_limit() -> int:
    """The most gathers one press adds to the game's own (curated tuning.json, cheats `instant_gather_limit`)."""
    limit = tuning("cheats", "instant_gather_limit")
    if not (isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= LIMIT_MAX):
        raise ValueError(f"tuning.json cheats: instant_gather_limit must be a whole number from 1 to {LIMIT_MAX}")
    return limit


def instant_gather_data(options: Mapping[str, int]) -> bytes:
    """The block `instant_gather_data` (instant_gather.c struct instant_gather_data): the cheat's option (NO_OPTION
    without one), the limit and the three fields of the game's objects (the update's offsets)."""
    data = struct.pack("<B1xH3I", options.get(INSTANT_GATHER_OPTION, NO_OPTION), gather_limit(), SAVE_GATHERS,
                       QUEST_NUMBER, QUEST_NOTES)
    assert len(data) == INSTANT_GATHER_DATA_SIZE
    return data


def patch_instant_gather(code: bytes, option_ids: Mapping[str, int], layout: Layout | None = None) -> bytes:
    """`code` (the update's executable, extended or not) with the cheat when `option_ids` names its option
    (INSTANT_GATHER_OPTION: its row's number in Mod Settings, e.g. mod_options.py OPTION_IDS); `code` itself when it
    does not."""
    options = option_numbers(option_ids, CHEATS)
    if not options:
        return code
    if not supports_instant_gather(code):
        raise CodeSpaceError("unexpected calls in the gather action (FUN_00b56708): Instant Gather needs the update's "
                             "executable, not patched yet")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, CODE)
    layout.place(out, DATA, instant_gather_data(options))
    for index in range(3):
        session.note_version_data(layout.block(DATA).address + 4 + 4 * index,
                                  {key: words[index] for key, words in BY_VERSION.items()})
    layout.reserve(out, STATE)
    layout.hook(out, COUNT_CALL, layout.symbol(CODE, "instant_gather_count"), calls=POINT_COUNT)
    layout.hook(out, GIVE_CALL, layout.symbol(CODE, "instant_gather_give"), calls=GIVE)
    return bytes(out)


__all__ = ["CHEATS", "CODE", "COUNT_CALL", "DATA", "GATHER_ACTION", "GIVE", "GIVE_CALL", "INSTANT_GATHER_OPTION",
           "BY_VERSION", "LIMIT_MAX", "POINT_COUNT", "POINT_ROLL", "STATE", "gather_limit", "instant_gather_data",
           "patch_instant_gather", "supports_instant_gather"]
