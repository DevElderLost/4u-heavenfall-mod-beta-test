"""Key quest marks in the quest list's code (blocks `key_quests` and `key_quests_code`,
interface/key_quests/executable/key_quests.s and key_quests.c).

FUN_00a774f8 refreshes the quest list's eight rows (layout ui409): for each row it shows or hides the new quest's
bubble, the "cleared" stamp (a null) and a third sprite. Its last call of each row, `bl FUN_00a397f4` at 0xA77918
(the sprite shown for the third state), becomes a call to the stub, which makes that call and hands the row to the C
code: it shows the row's red star (`ui409_list_<n>_key`) for a quest the rank's urgent quest needs, or its green star
(`ui409_list_<n>_unlock`) for a quest that opens other quests, while the quest is not cleared
(interface/key_quests/layout/key_quests.py adds both stars to the layout; the lists: game/data/curated/key_quests.json).

Not an option: pipeline.run patches it in every mod made from the ROM (a fix regenerates the same executable). It
only draws; no game state changes. Written for the update's executable (canonical); every version gets it.
"""

import struct

from core.interface.key_quests.data.key_quests import mark_kinds
from core.interface.key_quests.layout import key_quests as art
from core.game.executable.blocks import KEY_QUEST_ROOM
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

HOOK = 0xA77918                      # FUN_00a774f8: bl FUN_00a397f4, the third state's sprite (r4 = the row)
GUI_SPRITE = 0xA397F4                # FUN_00a397f4(layout, group hash, pane hash, visible)
CLEAR_TABLE = 0xED9ED0               # u32[8]: the rows' cleared stamps' name hashes (FUN_00a774f8's table)
SAVE = 0xFCF7EC                      # the variable holding the save data
MAX_KEY_QUESTS = KEY_QUEST_ROOM      # room of the table ({quest, kind} pairs and a 0 end)
ENTRY_SIZE = 4                       # key_quests.c struct key_entry: u16 quest, u16 kind
KIND_CODES = {kind: code for code, kind in enumerate(art.KINDS, start=1)}   # key_quests.c KIND_KEY, KIND_UNLOCK


def supports_key_quests(code: bytes) -> bool:
    """True if the hook is the update's call and the row table holds the cleared stamps' hashes."""
    try:
        return (bl_target(code, HOOK) == GUI_SPRITE
                and struct.unpack_from("<8I", code, CLEAR_TABLE - BASE_ADDRESS) == art.clear_hashes())
    except struct.error:
        return False


def id_table(kinds: dict[int, str]) -> bytes:
    """Block `key_quest_ids`: each quest of `kinds` (quest id -> "key" or "unlock") as u16 id and u16 kind, in id
    order, then zeros (the first 0 id ends the list)."""
    if len(kinds) > MAX_KEY_QUESTS or not all(0 < i < 0x10000 for i in kinds):
        raise CodeSpaceError(f"{len(kinds)} marked quests: the table holds {MAX_KEY_QUESTS} ids of 1 to 65535")
    pairs = [value for quest in sorted(kinds) for value in (quest, KIND_CODES[kinds[quest]])]
    return struct.pack(f"<{len(pairs)}H", *pairs).ljust(ENTRY_SIZE * (MAX_KEY_QUESTS + 1), b"\0")


def patch_key_quests(code: bytes, layout: Layout | None = None, kinds: dict[int, str] | None = None) -> bytes:
    """`code` (the update's executable, extended) where the quest list marks the quests of `kinds` (default: the
    curated lists, mark_kinds) that are not cleared."""
    if not supports_key_quests(code):
        raise CodeSpaceError("unexpected code at the quest list's refresh (0xA77918): the key quest marks need the "
                             "update's executable (or it is already patched)")
    table = id_table(mark_kinds() if kinds is None else kinds)
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, "key_quests")
    layout.place(out, "key_quests_code")
    layout.place(out, "key_quest_ids", table)
    layout.place(out, "key_mark_hashes", struct.pack(f"<{2 * art.ROWS}I", *art.mark_hashes()))
    layout.hook(out, HOOK, layout.symbol("key_quests", "key_mark"), calls=GUI_SPRITE)
    return bytes(out)
