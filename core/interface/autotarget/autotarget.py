"""Autotarget (code: autotarget): the camera keeps following the monster the Target Cam has chosen, and the shots of the
bowguns and the Bow turn to it (option autotarget, a row of the START menu's Mod Settings only, off by default).
Heavenfall for Android's lock-on, in the game's own frame times and for the Target Cam's
monster only: with none chosen nothing follows.

These functions change, in the update's executable (canonical):

- FUN_00c009ac (the quest camera): its call of FUN_00bfd028 (sMhCamera::turnByInput, QUEST_TURN_CALL) goes to the
  block's `autotarget_turn`, which makes the call the quest camera made before (Better Camera's gate or entry when
  that patch ran first, else FUN_00bfd028; the data block keeps it), notes a turn by hand, then turns the camera's
  input and rig a part of the way toward the monster (autotarget.c);
- FUN_00af9188 (sPlayer's update of its hunters): its call of FUN_00b17260 (the hunter's update, HUNTER_CALL, before
  the hunter's input step) goes to `autotarget_hunter`, which turns the local hunter's facing toward the monster for a
  bowgun's or the Bow's shot and then makes that call.
Through the START menu's gates (`gated`: interface/mod_settings/mod_options_stub.s) each makes the game's own call while
the option is off. The tuning is curated autotarget.json (the block autotarget_data).

Update's executable only; the version maps carry it to the base games.
"""

import json
import math
import struct
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import AUTOTARGET_DATA_SIZE
from core.game.executable.code_space import CodeSpaceError, Layout, bl_target, load_layout

BLOCK, DATA, STATE = "autotarget", "autotarget_data", "autotarget_state"
TUNING_FILE = CURATED_DIR / "autotarget.json"
OPTION = "autotarget"
STUB = "mod_options_stub"
# The row's values (their places in mod_settings.json): No, Yes (the camera follows sideways and up and down),
# Horizontal only (sideways: the camera's height stays the player's)
OFF, YES, HORIZONTAL_ONLY = 0, 1, 2
NO_OPTION = 0xFF                # the data block's option without a row (an ungated patch): the camera follows both ways

# The hooks
QUEST_TURN_CALL = 0xC00AC0      # FUN_00c009ac (the quest camera, its input at sMhCamera + 0xE80): bl FUN_00bfd028
TURN_BY_INPUT = 0xBFD028        # FUN_00bfd028 (sMhCamera::turnByInput)
HUNTER_CALL = 0xAF9260          # FUN_00af9188 (sPlayer's hunters, r5 the hunter): bl FUN_00b17260 (hunter)
HUNTER_UPDATE = 0xB17260        # FUN_00b17260, the hunter's update (then FUN_00b1cdf0, its input step)
# What the quest camera's call may already reach, in autotarget.c's enum chain: FUN_00bfd028, Better Camera's gate or
# its entry (gameplay/modern_camera, patched first)
CHAINS = (None, (STUB, "gate_modern_turn"), ("modern_camera", "modern_camera_turn"))

# Constants of the game's format, shared with autotarget.c and its tests
UNITS_PER_TURN = 0x10000        # a u16 angle
TICKS_PER_SECOND = 60.0         # the camera's and the hunter's frame times count 1/60 s

KEYS = ("ease_seconds", "longest_frame_seconds", "up_soft_degrees", "eye_height", "aim_height", "near_start",
        "near_end", "after_turn_seconds", "range", "shot_after_seconds", "shot_leave_seconds", "bow_shot_seconds",
        "hand_before_seconds", "aim_cone_degrees")


class AutotargetError(ValueError):
    """The curated tuning is not what the code can hold."""


def _value(raw: dict, key: str) -> float:
    entry = raw.get(key)
    if not isinstance(entry, dict) or not isinstance(entry.get("value"), (int, float)) or \
            isinstance(entry.get("value"), bool) or not isinstance(entry.get("description"), str):
        raise AutotargetError(f"autotarget.json: {key} must be {{\"value\": <number>, \"description\": ...}}")
    return float(entry["value"])


def load_tuning(path: Path = TUNING_FILE) -> dict:
    """The curated tuning, checked: every key as its number. Refuses a time constant, the longest frame, the soft
    upward limit, the range or the shot's times not above 0, the other times below 0, a hold under the monster that
    does not end past its start, and angles outside a quarter turn."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    tuning = {key: _value(raw, key) for key in KEYS}
    if any(not tuning[key] > 0 for key in ("ease_seconds", "longest_frame_seconds", "up_soft_degrees", "range",
                                           "shot_after_seconds", "bow_shot_seconds")):
        raise AutotargetError("autotarget.json: the ease, the longest frame, the soft limit, the range and the shots' "
                              "times above 0")
    if any(tuning[key] < 0 for key in ("after_turn_seconds", "shot_leave_seconds", "hand_before_seconds",
                                       "near_start")):
        raise AutotargetError("autotarget.json: the pause after a turn by hand, the shot's leave, the aim's time "
                              "before a draw and the hold under the monster not below 0")
    if not tuning["near_end"] > tuning["near_start"]:
        raise AutotargetError("autotarget.json: near_end past near_start")
    if not tuning["shot_leave_seconds"] <= tuning["shot_after_seconds"]:
        raise AutotargetError("autotarget.json: shot_leave_seconds within shot_after_seconds")
    if not 0 < tuning["up_soft_degrees"] < 90 or not 0 < tuning["aim_cone_degrees"] <= 90:
        raise AutotargetError("autotarget.json: up_soft_degrees and aim_cone_degrees within a quarter turn")
    if not all(math.isfinite(value) for value in tuning.values()):
        raise AutotargetError("autotarget.json: every value finite")
    return tuning


def ticks(seconds: float) -> float:
    """Game frames (1/60 s)."""
    return seconds * TICKS_PER_SECOND


def units(degrees: float) -> float:
    """u16 angle units."""
    return degrees * UNITS_PER_TURN / 360.0


def data_block(chain: int = 0, tuning: dict | None = None, option: int = NO_OPTION) -> bytes:
    """The block autotarget_data (autotarget.c struct autotarget_data); `chain` the call FUN_00c009ac made before (its
    place in CHAINS), `option` the row's number in Mod Settings, whose value says Horizontal only (NO_OPTION without
    a row)."""
    tuning = tuning or load_tuning()
    data = struct.pack("<14fII", ticks(tuning["ease_seconds"]), ticks(tuning["longest_frame_seconds"]),
                       units(tuning["up_soft_degrees"]), tuning["eye_height"], tuning["aim_height"],
                       tuning["near_start"], tuning["near_end"], ticks(tuning["after_turn_seconds"]), tuning["range"],
                       ticks(tuning["shot_after_seconds"]), ticks(tuning["shot_leave_seconds"]),
                       ticks(tuning["bow_shot_seconds"]), ticks(tuning["hand_before_seconds"]),
                       units(tuning["aim_cone_degrees"]), chain, option)
    if len(data) != AUTOTARGET_DATA_SIZE:
        raise AutotargetError(f"autotarget_data holds {AUTOTARGET_DATA_SIZE} bytes, made {len(data)}")
    return data


def chained(layout: Layout) -> list[int]:
    """The addresses of CHAINS."""
    return [TURN_BY_INPUT if chain is None else layout.symbol(*chain) for chain in CHAINS]


def supports_autotarget(code: bytes, layout: Layout | None = None) -> bool:
    """True if the quest camera's call reaches FUN_00bfd028 (or Better Camera's entry, patched first) and the hunter
    loop's call is FUN_00b17260's, as the update's executable has them (not patched by Autotarget)."""
    layout = layout or load_layout()
    try:
        return bl_target(code, QUEST_TURN_CALL) in chained(layout) and bl_target(code, HUNTER_CALL) == HUNTER_UPDATE
    except (struct.error, IndexError, ValueError):
        return False


def patch_autotarget(code: bytes, layout: Layout | None = None, gated: bool = False) -> bytes:
    """`code` (the update's executable) where the camera follows the Target Cam's monster and the shots turn to it.
    Patch Better Camera first, when it is in: Autotarget makes its call. `gated`: the hooks go through the gates of the
    START menu's options (interface/mod_settings/mod_options_stub.s), which make the earlier calls while the option is
    off."""
    layout = layout or load_layout()
    if not supports_autotarget(code, layout):
        raise CodeSpaceError(f"autotarget: the quest camera's call at {QUEST_TURN_CALL:#x} or the hunter loop's at "
                             f"{HUNTER_CALL:#x} is not the update's (another executable, or already patched)")
    out = bytearray(code)
    turn = bl_target(out, QUEST_TURN_CALL)
    layout.place(out, BLOCK)
    option = NO_OPTION
    if gated:
        from core.interface.mod_settings.mod_options import OPTION_IDS
        option = OPTION_IDS[OPTION]
    layout.place(out, DATA, data_block(chained(layout).index(turn), option=option))
    layout.reserve(out, STATE)

    def entry(gate: str, block: str) -> int:
        return layout.symbol(STUB, gate) if gated else layout.symbol(BLOCK, block)

    layout.hook(out, QUEST_TURN_CALL, entry("gate_autotarget_turn", "autotarget_turn"), calls=turn)
    layout.hook(out, HUNTER_CALL, entry("gate_autotarget_hunter", "autotarget_hunter"), calls=HUNTER_UPDATE)
    return bytes(out)
