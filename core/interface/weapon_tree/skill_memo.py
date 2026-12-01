"""The skills of a set kept: the Smithy's List
and weapon tree ask a set's status twice every frame, and the active skills in it cost about 110,000 instructions each
time; `skill_memo` (skill_memo.c) keeps the last sets' skills, so a frame that shows the same sets copies them.

This function changes, in the update's executable (canonical):

- FUN_00282d38(status, hunter, piece, flag), a set's status: its last call, FUN_002f304c(manager, pieces, ids, points,
  kinds) at SITE, goes to `skill_memo_call`, which gives the same lists (the game's call for a set it has not kept).

It is placed with the weapon tree (weapon_tree.py patch_weapon_tree), whatever the Smithy View row says: both views
ask the status every frame. The version maps carry it to the base games.
"""

from core.game.executable.blocks import GAME_SYMBOLS, SKILL_MEMO_SLOTS
from core.game.executable.code_space import Layout, bl_target

BLOCK, STATE = "skill_memo", "skill_memo_state"
SITE = 0x282EFC                 # FUN_00282d38's `bl FUN_002f304c`, its last call
SET_SKILLS = 0x2F304C           # FUN_002f304c(manager, pieces, ids, points, kinds)
SLOTS = SKILL_MEMO_SLOTS
SLOT_SIZE = 288                 # skill_memo.c struct slot: seq, used, manager, the pieces (0xC4), the lists (0x50)
PIECES, IDS, POINTS, KINDS = 0xC4, 0x28, 0x14, 0x14


def supports_skill_memo(code: bytes) -> bool:
    """True if FUN_00282d38's last call is the update's (not patched yet)."""
    return bl_target(code, SITE) == SET_SKILLS and GAME_SYMBOLS["set_skills"] == SET_SKILLS


def place_skill_memo(out: bytearray, layout: Layout) -> None:
    """The block, its slots and the hook, into `out` (the update's executable, supports_skill_memo)."""
    layout.place(out, BLOCK)
    layout.reserve(out, STATE)
    layout.hook(out, SITE, layout.symbol(BLOCK, "skill_memo_call"), calls=SET_SKILLS)


__all__ = ["BLOCK", "IDS", "KINDS", "PIECES", "POINTS", "SET_SKILLS", "SITE", "SLOTS", "SLOT_SIZE", "STATE",
           "place_skill_memo", "supports_skill_memo"]
