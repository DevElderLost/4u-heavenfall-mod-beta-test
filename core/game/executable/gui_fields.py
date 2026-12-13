"""The GUI object's fields in our own blocks, per game version.

The GUI object (`*gui_control`, an sMhLayout, 0x248 bytes in MH4U) has its fields from +0x214 on four bytes later in
MH4G 1.2 (Rev 1): the pool of pane references (+0x218 used, +0x21C array in MH4U), the pool of animation players
(+0x220...) and the two screen bytes (+0x245 top, +0x246 touch screen). A block is linked once, for MH4U's offsets;
after a patcher places it, `note_gui_fields` finds its loads and stores through those offsets (an immediate-offset
word whose base is not the pc) and notes the word each version holds instead (`session.note_version_data`), so the
update's and the other versions' bytes are not touched. `USES` says how many loads and stores each block has, by
offset; a block that gains or loses one makes the patch raise until it is counted again. `OTHER_OBJECTS` and
`ELSEWHERE` list the matches that read another object's field with the same number, so
`tests/game/executable/test_gui_fields.py` can tell a new read of the GUI object from them.
"""

import struct

from core.game.executable import session
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout

JPN = "jpn_base"                       # Monster Hunter 4G 1.2 (Rev 1)

# the version's offset of each field of the GUI object that our blocks read, by MH4U's
GUI_FIELDS: dict[str, dict[int, int]] = {JPN: {0x218: 0x21C, 0x21C: 0x220, 0x245: 0x249, 0x246: 0x24A}}
# how many loads and stores through such an offset (immediate, base not pc) each block has, by offset
USES: dict[str, dict[int, int]] = {
    "single_screen_prompt": {0x245: 1, 0x246: 1},
    "single_screen_frames": {0x245: 2},
    "single_screen_minimap": {0x218: 2, 0x21C: 1, 0x245: 2, 0x246: 1},
    "single_screen_card_info": {0x218: 2, 0x21C: 1, 0x245: 2},
    "single_screen_map_hint": {0x218: 2, 0x21C: 1, 0x245: 1},
}
# blocks whose every load and store through an offset of GUI_RANGE reads another object's field (audited: the source
# of each, and MH4G's executable for the ones that read the game's own functions)
OTHER_OBJECTS: dict[str, str] = {
    "alatreon_code": "a monster's object",
    "astalos_code": "a monster's object",
    "lagiacrus_code": "a monster's object",
    "maccao_code": "a monster's object",
    "mizutsune_code": "a monster's object",
    "nargacuga_code": "a monster's object",
    "valstrax_code": "a monster's object",
    "thunderlord_code": "a monster's object (and the stack's frame: sp-based stores)",
    "mhgen_port_code": "a monster's object",
    "xx_gimmick": "a monster's object",
    "trio_diag_code": "a monster's object (a probe's log)",
    "sound_latch_code": "a model's words (a probe's log)",
    "felyne_joints": "a model's joints (uModel)",
    "item_obtained": "the save data's words",
    "quest_counter": "the quest's scene object",
    "jukebox": "its own state",
    "beta_sidecar_code": "its own state",
    "meownster_scrap": "the lobby's byte at +0x9246 (an add of 0x9000 first)",
    "seamless_coop": "the lobby's hunter pointers (lobby_hunter_loader + 0x123C + 4 * index, read from a fixed base)",
    "mod_settings_code": "another object's (r4 = the word at +0x1C4 of the menu's object)",
}
# the matches that are another object's in a block that also reads the GUI object's fields (or that has the offsets of
# the table): block -> {offset: (count, whose)}
_OWNER = "ui006's owner (prompt_owner): the button kinds are bound at +0x21F"
_MARKS = ("its own state (item_marks.c marks_state): the tracked icons' stars and keepsake glow, 0x24 bytes each from "
          "+0x208")
ELSEWHERE: dict[str, dict[int, tuple[int, str]]] = {
    "single_screen_prompt": {0x21F: (1, _OWNER)},
    "single_screen_frames": {0x21F: (1, _OWNER)},
    "item_marks_code": {0x214: (4, _MARKS), 0x218: (2, _MARKS), 0x21C: (2, _MARKS), 0x220: (1, _MARKS),
                        0x224: (1, _MARKS), 0x228: (1, _MARKS)},
}
GUI_RANGE = (0x214, 0x248)             # the GUI object's fields the table may need: its end is MH4U's 0x248
PC = 15


def gui_loads(words: bytes, offsets=None) -> list[tuple[int, int, int]]:
    """(byte offset, word, immediate offset) of every ARM load or store of `words` through one of `offsets` (the
    fields of GUI_FIELDS by default; `GUI_RANGE` for the whole range): immediate offset addressing added to a base
    other than pc, any condition but never."""
    watched = {offset for table in GUI_FIELDS.values() for offset in table} if offsets is None else set(offsets)
    found = []
    for at in range(0, len(words) - 3, 4):
        word = struct.unpack_from("<I", words, at)[0]
        if (word >> 26 & 3 == 1 and not word >> 25 & 1 and word >> 23 & 1 and word >> 28 != 0xF
                and word >> 16 & 15 != PC and word & 0xFFF in watched):
            found.append((at, word, word & 0xFFF))
    return found


def note_gui_fields(out: bytearray, layout: Layout, block: str) -> None:
    """After `block` is placed in `out`: for each version of GUI_FIELDS, the words of its loads and stores of the
    GUI object's fields with that version's offsets (noted for the rebase). CodeSpaceError when the block does not
    read the fields USES says it does (its source changed: count them again)."""
    spec = layout.block(block)
    found = gui_loads(bytes(out[spec.address - BASE_ADDRESS:spec.end - BASE_ADDRESS]))
    counts: dict[int, int] = {}
    for _at, _w, offset in found:
        counts[offset] = counts.get(offset, 0) + 1
    if counts != USES[block]:
        raise CodeSpaceError(f"{block} reads the GUI object's fields {counts}, not the {USES[block]} that "
                             "gui_fields.USES lists: count them again")
    for at, word, offset in found:
        session.note_version_data(spec.address + at, {key: word & ~0xFFF | fields[offset]
                                                      for key, fields in GUI_FIELDS.items()})
