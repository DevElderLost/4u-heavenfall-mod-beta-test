"""Single-screen mode, the box's View Mode (START: the camera turns round the hunter; emulator only).

On two screens the View Mode (FUN_00a93250, called by FUN_00a8bb9c, the box menu's first call each frame) takes the
top screen's view from the main GUI's manager (mDrawView 0x80: the touch screen only) and gives it back on leaving
(0x81); the touch screen keeps the key hint. In single-screen mode the game GUI engine gives a manager every view it
places a group in, so the top view came back the next frame and the panels stayed over the hunter.

The engine's block (interface/game_gui/game_gui_engine.c) answers it: FUN_00a8bb9c's first instruction (`push {r0, r1,
r2, r4-r11, lr}`, 0xA8BB9C) becomes a `b` to its stub `gui_engine_view_mode_hook`, which notes the menu's View Mode byte
(menu + 3) and the engine's frame, runs the push and goes on at the second instruction; while the note is this frame's
or the last one's and says on, the draw's view test sends every group of the main GUI drawn on the top screen to view 15
(drawn by no camera) but the groups of the curated `view_mode.keep` (single_screen.json: ui006's key hint), which keep
their place. Nothing of the groups changes (only the draw), so leaving the mode, or the box closing, draws everything
where it was the next frame. The keep list is the block `single_screen_view_keep` (`keep_table`).
"""

import json
import struct
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.files.gui.lyt import name_hash
from core.game.executable.blocks import SINGLE_SCREEN_VIEW_KEEP_SIZE
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, load_layout

SETTINGS_FILE = CURATED_DIR / "single_screen.json"
BLOCK, ENTRY = "game_gui_engine", "gui_engine_view_mode_hook"
TABLE = "single_screen_view_keep"
VIEW_MODE_HOOK = 0xA8BB9C            # FUN_00a8bb9c(scene, menu, mode): the box menu's View Mode, its first instruction
VIEW_MODE_ORIGINAL = struct.pack("<I", 0xE92D4FF7)      # push {r0, r1, r2, r4, r5, r6, r7, r8, sb, sl, fp, lr}
KEEP_ROOM = SINGLE_SCREEN_VIEW_KEEP_SIZE // 4 - 1       # the count, then the hashes


def view_mode_keep(path: Path = SETTINGS_FILE) -> tuple[str, ...]:
    """The groups the View Mode keeps drawn on the top screen (single_screen.json, "view_mode": {"keep": [...]})."""
    record = json.loads(Path(path).read_text(encoding="utf-8")).get("view_mode", {"keep": []})
    names = record.get("keep") if isinstance(record, dict) and set(record) == {"keep"} else None
    if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
        raise ValueError("single_screen.json, view_mode: {\"keep\": [group names]}")
    return tuple(names)


def keep_table(names) -> bytes:
    """The block's table: how many groups, then their name hashes, zero-padded."""
    if len(names) > KEEP_ROOM:
        raise ValueError(f"view_mode.keep: {len(names)} groups, the block holds {KEEP_ROOM}")
    return struct.pack(f"<I{len(names)}I", len(names), *(name_hash(n) for n in names)).ljust(
        SINGLE_SCREEN_VIEW_KEEP_SIZE, b"\0")


def supports_view_mode(code: bytes) -> bool:
    """True if FUN_00a8bb9c's first instruction is the game's (the canonical executable, unpatched)."""
    at = VIEW_MODE_HOOK - BASE_ADDRESS
    return code[at:at + 4] == VIEW_MODE_ORIGINAL


def patch_view_mode(code: bytes, keep, layout: Layout | None = None) -> bytes:
    """`code` (extended, the game GUI engine's block placed: interface/game_gui/engine.py) with the keep list's block
    and FUN_00a8bb9c's first instruction branching to the engine's View Mode stub (checked first)."""
    layout = layout or load_layout()
    if not supports_view_mode(code):
        raise CodeSpaceError(f"View Mode: {VIEW_MODE_HOOK:#x} is not the update's FUN_00a8bb9c entry (another "
                             "executable, or already patched)")
    out = bytearray(code)
    layout.place(out, TABLE, keep_table(keep))
    layout.hook(out, VIEW_MODE_HOOK, layout.symbol(BLOCK, ENTRY), original=VIEW_MODE_ORIGINAL, link=False)
    return bytes(out)
