"""Where things are in the save object, by version.

The game keeps the save in an object (`*save_control`): a header, then the save data (the character, the equipment box,
the story flags, ...), then the sets block, the Guild Card book (100 cards of 0x1200), the three own Guild Cards and the
Guild Quests of the Quest Pool. MH4U (every version) lays it out as the update does; MH4G's differs in a few places:

* the data starts at `save + 0x58` where the update has `+ 0x5C` (FUN_00c1b0e8 `adds r2, r0, #0x5c` against MH4G's
  `#0x58`); every field of the data sits at the same offset from the data's start in both (the equipment box 0x173E,
  the story flags 0xC9B4, the zenny at the data's 0x34, the profile, ...), so a header field or a field of the data is
  the update's offset plus the data's shift (`data`);
* what follows the data is 8 lower in the object (`after`): the data's start is 4 lower and MH4G's sets block starts
  where the data ends, where the update's has two spare bytes before it and two after (the book at 0x15258, the own
  cards at 0x85A58, the Quest Pool at 0xCA2E0);
* a slot's buffer of the hunter select screen, the save data as read (the data and the sets block), is 4 bytes shorter
  (`slot`: 0x15200, the update's 0x15204);
* inside a Guild Card, MH4G drops 0x48 bytes from its middle (its copy has a block of 0x36 where the update's has
  0x7E), so the hunter's id is at +0x144 (`card`: the update's +0x18C) and the play stamp at +0x1B0; the card's last
  0x30 bytes, where the looks of Layered Gear are kept, are as free there as in the update (the copies of a card move
  the tail from +0x1129 up as one block, +0x1172 in the update);
* MH4G's file task has a byte at +0x27C (`transfer`) that says a transfer of hunters is on: its card writer then takes
  the hunter's id from the transfer's and its reader does not check it; MH4U has no such mode;
* no file of MH4G holds anything of Heavenfall's own saves (`no_heav`): the main edition's records, which the update's
  userN and cardN can carry, are never made there.

A routine of ours that reaches the save object reads these from the resident block `save_layout`
(save_layout.h): the patcher places it (`place`), zero where the update has the layout, and notes the words of the
versions that hold another, which the rebase writes (`session.note_version_data`). A routine of ours that holds the
data's start as the immediate of one `add` takes the version's own from `add_words`, or from `note` when the start is
a word of one of our own data blocks.
"""

from __future__ import annotations

from core.game.executable import session
from core.game.executable.blocks import SAVE_LAYOUT as BLOCK, SAVE_LAYOUT_SIZE
from core.game.executable.code_space import Layout

SAVE_DATA = 0x5C                    # the canonical executable's (the EUR update's; both MH4U base games')
BY_VERSION = {"jpn_base": 0x58}     # the versions whose save object starts its data elsewhere

# struct save_layout (save_layout.h): the words in order, each the version's own value (a shift to the update's offset,
# or for `transfer` the file task's offset itself), by version key; the update's words are 0
LAYOUT = {
    "data": {"jpn_base": 0x58 - SAVE_DATA},
    "after": {"jpn_base": -8},
    "slot": {"jpn_base": -4},
    "card": {"jpn_base": 0x144 - 0x18C},
    "transfer": {"jpn_base": 0x27C},
    "no_heav": {"jpn_base": 1},
}
SIZE = 4 * len(LAYOUT)
assert SIZE == SAVE_LAYOUT_SIZE


def note(at: int) -> None:
    """The word at canonical `at` (a u32 of a data block of ours holding SAVE_DATA) holds the version's own start in
    the versions of BY_VERSION."""
    session.note_version_data(at, BY_VERSION)


def add_words(dest: int, base: int) -> dict[str, int]:
    """For each version of BY_VERSION the word `add r<dest>, r<base>, #start` (ARM, always executed) of a routine of
    ours that holds `add r<dest>, r<base>, #SAVE_DATA`: its immediate is the version's own start (for `session.
    note_version_data`)."""
    return {key: 0xE2800000 | base << 16 | dest << 12 | start for key, start in BY_VERSION.items()}


def words(version: str | None = None) -> tuple[int, ...]:
    """The block's words for `version` (a key of a map; None: the update's, zero)."""
    return tuple(field.get(version, 0) & 0xFFFFFFFF for field in LAYOUT.values())


def place(code: bytearray, layout: Layout) -> None:
    """The block `save_layout` into `code` (the update's, extended), with the words of the versions that hold another
    layout noted for the rebase. Every patcher whose block reads the save object calls it; a second call is the same."""
    notes = session.current()
    if notes is not None and BLOCK in notes.placed:
        return
    layout.place(code, BLOCK, bytes(SIZE))
    at = layout.block(BLOCK).address
    for index, field in enumerate(LAYOUT.values()):
        session.note_version_data(at + 4 * index, {key: value & 0xFFFFFFFF for key, value in field.items()})
