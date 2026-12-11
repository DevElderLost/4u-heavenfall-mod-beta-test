"""Scene skip: while one of the game's event scenes plays (a story cutscene, a town's or
the Gathering Hall's, an arrival somewhere new), holding A plays it at `hold_factor` times its own speed and START
skips it, at `skip_factor` times until it ends, so that everything the scene does still happens, in order. Never in a
multiplayer room, local or online. The row is Mod Settings' Scene Skip (`scene_skip`, mod_options.py OPTION_IDS);
the installer's switch is Settings.scene_skip, and a build without it has none of these bytes. In an Android build the
launcher's options file can turn it off (LAUNCHER_OFF_SCENE_SKIP, 0x80).

The structures and the idea are 4u-native's (khorne-hub, EventSkipStep in its hooks.cpp): the units of the classes
uScheduler and uMhScheduler play the scenes, and their speed is what is changed.

These functions change, in the update's executable (canonical):

- uScheduler's update (FUN_001d7b14, vtable slot 9): the slot's words of the vtables of uScheduler (0xE5C7A0) and of
  the class whose slot is the same function (0xE6106C), and the `bl` that class's own update makes of it (0x1D3504, in
  the function at 0x1D34E4), go to `scene_skip_scheduler`, which makes the update with the scene's speed changed;
- uMhScheduler's update (FUN_002d2cd8, vtable slot 9 of 0xE5EDBC): the slot's word (0xE5EDE0) goes to
  `scene_skip_mh_scheduler`, the same for that class.

The numbers (the factors, the hold's time) are curated (scene_skip.json). Update's executable only (the version maps
carry it to the base games and to MH4G); every site is checked first."""

from __future__ import annotations

import json
import struct

from core.game.data.paths import CURATED_DIR
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout

CODE, DATA = "scene_skip", "scene_skip_data"
LAUNCHER_OPTIONS = "launcher_options"       # what an Android build reads (interface/mod_settings/launcher_options.h)
OPTION = "scene_skip"                       # its row (mod_options.py OPTION_IDS)
NO_OPTION = 0xFF

SCHEDULER_UPDATE = 0x1D7B14                 # FUN_001d7b14(unit): uScheduler's update, vtable slot 9
MH_SCHEDULER_UPDATE = 0x2D2CD8              # FUN_002d2cd8(unit): uMhScheduler's update
# The vtable words that hold them (uScheduler 0xE5C77C + 0x24; the other class whose slot 9 is the same function; and
# uMhScheduler 0xE5EDBC + 0x24), and the `bl` another class's update makes of the first (at the function from 0x1D34E4)
VTABLE_WORDS = ((0xE5C7A0, SCHEDULER_UPDATE, "scene_skip_scheduler"),
                (0xE6106C, SCHEDULER_UPDATE, "scene_skip_scheduler"),
                (0xE5EDE0, MH_SCHEDULER_UPDATE, "scene_skip_mh_scheduler"))
DIRECT_CALL = 0x1D3504

DATA_FORMAT = "<BBBxff"                     # scene_skip.c struct scene_skip_data
DATA_SIZE = struct.calcsize(DATA_FORMAT)
MAX_HOLD_TICKS = 20                         # the pad's hold counter (pad + 0x360) stays at 20 to 24 once it passes 24
CURATED_PATH = CURATED_DIR / "scene_skip.json"


def curated() -> dict[str, float | int]:
    """The curated numbers: hold_factor, skip_factor (times the scene's own speed) and hold_ticks (sixtieths of a
    second A is held before the scene speeds up)."""
    data = json.loads(CURATED_PATH.read_text(encoding="utf-8"))
    return {key: data[key]["value"] for key in ("hold_factor", "skip_factor", "hold_ticks")}


def data_block(option: int | None, launcher: bool = False, hold_ticks: int | None = None,
               hold_factor: float | None = None, skip_factor: float | None = None) -> bytes:
    """The block scene_skip_data (scene_skip.c struct scene_skip_data): the row's number (None: no row, always on),
    whether the launcher's options can turn it off, and the curated numbers (or the ones given)."""
    chosen = curated()
    hold_ticks = chosen["hold_ticks"] if hold_ticks is None else hold_ticks
    hold_factor = chosen["hold_factor"] if hold_factor is None else hold_factor
    skip_factor = chosen["skip_factor"] if skip_factor is None else skip_factor
    if not 1 <= hold_ticks <= MAX_HOLD_TICKS:
        raise ValueError(f"scene skip: hold_ticks {hold_ticks} is not 1 to {MAX_HOLD_TICKS}")
    if not 1.0 < hold_factor < skip_factor:
        raise ValueError(f"scene skip: the factors must grow: 1 < hold {hold_factor} < skip {skip_factor}")
    return struct.pack(DATA_FORMAT, NO_OPTION if option is None else option, int(launcher), int(hold_ticks),
                       float(hold_factor), float(skip_factor))


def _word(code: bytes | bytearray, at: int) -> int:
    return struct.unpack_from("<I", code, at - BASE_ADDRESS)[0]


def supports_scene_skip(code: bytes | bytearray) -> bool:
    """True if every site holds the update's word (not patched yet)."""
    try:
        return all(_word(code, at) == update for at, update, _ in VTABLE_WORDS) \
            and bl_target(code, DIRECT_CALL) == SCHEDULER_UPDATE
    except (struct.error, IndexError, ValueError):
        return False


def patch_scene_skip(code: bytes, option_id: int | None, layout: Layout | None = None, launcher: bool = False) -> bytes:
    """`code` (the update's executable, extended, with Mod Settings' code) with Scene Skip: `option_id` its row's
    number in Mod Settings (None: always on); `launcher` (an Android build): the launcher's options file can turn it off
    (the variable LAUNCHER_OPTIONS is the build's own: patch_mod_options reserves it)."""
    if not supports_scene_skip(code):
        raise CodeSpaceError("unexpected code at the scene schedulers' update: Scene Skip needs the update's "
                             "executable (or it is already patched)")
    layout = layout or load_layout()
    out = bytearray(code)
    layout.place(out, CODE)
    layout.place(out, DATA, data_block(option_id, launcher))
    for at, _, label in VTABLE_WORDS:
        struct.pack_into("<I", out, at - BASE_ADDRESS, layout.symbol(CODE, label))
    layout.hook(out, DIRECT_CALL, layout.symbol(CODE, "scene_skip_scheduler"), calls=SCHEDULER_UPDATE)
    return bytes(out)


__all__ = ["CODE", "CURATED_PATH", "DATA", "DATA_SIZE", "DIRECT_CALL", "MAX_HOLD_TICKS", "MH_SCHEDULER_UPDATE",
           "NO_OPTION", "OPTION", "SCHEDULER_UPDATE", "VTABLE_WORDS", "curated", "data_block", "patch_scene_skip",
           "supports_scene_skip"]
