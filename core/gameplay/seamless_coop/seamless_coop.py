"""Seamless co-op (option seamless_coop, Seamless Co-op, a row of Mod Settings' Gameplay group; docs/gameplay/
seamless_coop.md): the members of a session see each other, with their name tags, and each other's Felynes, in every
town place but the rooms, not only in the Gathering Hall, and the town's story runs in a session as offline outside the
halls. seamless_coop.c does it from the sites below; this patcher places its block, the row's number and its state, and
points the sites at it.

The game's network code already keeps the session and every member's hunter in every town place; outside the halls it
hides them (no motion message, no visible byte). Our motions go only to the members whose game marks its position
message (the row on), one by one, so a game without the mod sees nothing new.

Update's executable; every site's word is checked first. The version maps carry the sites to the base games and MH4G.
"""

from __future__ import annotations

import struct

from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

BLOCK = "seamless_coop"
DATA = "seamless_coop_data"
STATE = "seamless_coop_state"
NO_OPTION = 0xFF                    # seamless_coop.c NO_OPTION: the build has no row

# The calls the block takes over: site -> (the game function called there, the block's function)
CALLS = {
    0x2C7050: (0x244B10, "seamless_position_send"),   # FUN_002c6f48: kind 2 (the position) sent to the lobby
    0xAF67A0: (0x24339C, "seamless_receive_hook"),    # FUN_00af66fc: a hunter message received, its lobby index
    0x2C63CC: (0x2C1134, "seamless_motion_gate"),     # FUN_002c62b0: a motion change sent only in the halls
    0x2C1554: (0x2C1134, "seamless_entry_gate"),      # FUN_002c12c8: the area entry's kind 1, the same gate
    0x2C6F34: (0x2466F8, "seamless_motion_send"),     # FUN_002c6df4: kind 1 to every member
    0x2C7188: (0x2466F8, "seamless_motion_send"),     # FUN_002c7060: kind 6 to every member
    0xA76DF0: (0x2B5AC8, "seamless_leave_online"),    # FUN_00a7660c: networked, before Sunsnug Isle's prompt to leave
    0xA76E3C: (0x2B5AC8, "seamless_leave_online"),    # FUN_00a7660c: the same before Dundorma's first visit
    0xB7C63C: (0x2B5AC8, "seamless_leave_online"),    # FUN_00b7c4dc: the place change's, for both
    0x9F2AE4: (0x2B5AC8, "seamless_leave_online"),    # FUN_009f21b0: Sunsnug Isle's hint that the session ends
    0x9F2B50: (0x2B5AC8, "seamless_leave_online"),    # FUN_009f21b0: the same for Dundorma's first visit
    0xA76BB4: (0x2B5AC8, "seamless_leave_online"),    # FUN_00a7660c: the same in the destination menu's list
    0x9E0748: (0x2B5AC8, "seamless_town_story"),      # FUN_009e06d0: a place's story scenes queued only offline
    0xA0821C: (0x2B5AC8, "seamless_town_story"),      # FUN_00a081d8: an arrival's NPC talk found only offline
    0x9BE930: (0x2B5AC8, "seamless_town_story"),      # FUN_009be920: that talk pending, only offline
    0x9D6AC8: (0x2B5AC8, "seamless_town_story"),      # FUN_009d6aa4: the talks' mode (networked: group lines)
    0xA56C38: (0x2B5AC8, "seamless_town_story"),      # FUN_00a56934: a place's story step on load, only offline
    0x9E03F0: (0x2B5AC8, "seamless_town_story"),      # FUN_009e03dc: the story flags cleared quests give, offline
    0xA088FC: (0x2B5AC8, "seamless_town_story"),      # FUN_00a08898: whether a place's scene is due, offline
    0xA09A44: (0x2B5AC8, "seamless_town_story"),      # FUN_00a099dc: the scenes after a quest queued, offline
    0xA12F80: (0x2B5AC8, "seamless_town_story"),      # FUN_00a12f20: Harth's story step on a reload, offline
    0xA5AC5C: (0x2B5AC8, "seamless_town_story"),      # FUN_00a5ac48: whether an NPC has a story talk due, offline
    0xB9211C: (0x2B5AD8, "seamless_tag_stage"),       # FUN_00b91b64: a session's name tags drawn only in hall kinds
}
# Instructions a call to the block replaces: site -> (the game's word, the block's function). The two
# `ldrb r4, [r0, #1]` take a lobby hunter's st + 1 for its draw byte (FUN_002ca828, the draw method; FUN_002cef18, the
# per-frame one); the `strb r7, [r0, #1]` is FUN_002c4128's (the lobby hunter's update) clearing of a member's st + 1
# outside the halls
WORDS = {
    0x2CA888: (0xE5D04001, "seamless_draw_hook"),
    0x2CEFCC: (0xE5D04001, "seamless_draw_hook"),
    0x2C43D0: (0xE5C07001, "seamless_refresh_hook"),
}
# Branches the block takes over, each keeping its condition: site -> (the game's word, the block's label).
# FUN_00a0050c's `b 0xA0075C`: no Felyne for an owner outside the halls (the block goes on at 0xA00708, the game's own
# making of one, or to 0xA0075C). FUN_00c3ab04's `bne 0xC3AC3C`: a member's Felyne killed when its owner is in no hall
# (the block goes on at 0xC3AB70, the update's next test, or to 0xC3AC3C, the kill). FUN_00a0050c's `beq 0xA0075C`:
# no member's hunter on Sunsnug Isle (the block goes on at 0xA00624, the spawner's next test, or to 0xA0075C)
JUMPS = {
    0xA00654: (0xEA000040, "seamless_cat_hook"),
    0xC3AB6C: (0x1A000032, "seamless_cat_keep_hook"),
    0xA00620: (0x0A00004D, "seamless_sunsnug_hook"),
}


def _word(code: bytes, address: int) -> int:
    return struct.unpack_from("<I", code, address - BASE_ADDRESS)[0]


def supports_seamless_coop(code: bytes) -> bool:
    """True if every site holds the update's call or word (not yet patched)."""
    try:
        return (all(bl_target(code, at) == callee for at, (callee, _) in CALLS.items()) and
                all(_word(code, at) == word for at, (word, _) in {**WORDS, **JUMPS}.items()))
    except struct.error:
        return False


def coop_data(option: int | None = None) -> bytes:
    """The block seamless_coop_data (seamless_coop.c struct seamless_coop_data): the row's number (None: no row)."""
    return struct.pack("<B3x", NO_OPTION if option is None else option)


def patch_seamless_coop(code: bytes, layout: Layout | None = None, option: int | None = None) -> bytes:
    """`code` (the update's executable, extended) with seamless co-op. `option`: the number of Mod Settings' row
    (mod_options.py OPTION_IDS seamless_coop) when the build has it; without it the feature is always on."""
    if not supports_seamless_coop(code):
        raise CodeSpaceError("seamless co-op: a hunter message's send, receive or draw site is not the update's "
                             "(another executable, or already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, BLOCK)
    layout.place(out, DATA, coop_data(option))
    layout.reserve(out, STATE)
    for at, (callee, function) in CALLS.items():
        layout.hook(out, at, layout.symbol(BLOCK, function), calls=callee)
    for at, (word, function) in WORDS.items():
        layout.hook(out, at, layout.symbol(BLOCK, function), original=struct.pack("<I", word))
    for at, (word, label) in JUMPS.items():
        layout.hook(out, at, layout.symbol(BLOCK, label), original=struct.pack("<I", word), link=False,
                    cond=word >> 28)
    return bytes(out)
