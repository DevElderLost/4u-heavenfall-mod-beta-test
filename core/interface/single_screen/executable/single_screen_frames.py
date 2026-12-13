"""Single-screen mode, the frames of the Palico menus (emulator
only), executable side.

The layout side puts everything under each framed root group in one null, `<group>_frame`
(interface/single_screen/layout/single_screen_frames.py, curated single_screen.json, "frames"). Block
`single_screen_frames` (interface/single_screen/executable/single_screen_frames.c) is chained in front of the town
minimap's block in the pad update's call: every frame it finds the curated scene from the groups shown and gives each
framed group's null the scale and position of its set's frame there (the identity with no scene); with the game GUI
engine the pass runs at the render's load instead, after the game moved its groups (`patch_frames_late`, B462). Its
data is the
separate block `single_screen_frame_table`, written here (`frame_table`). The block also carries the minimap's place
name unit (interface/single_screen/executable/single_screen_label.c), which scales and moves the frame null of the
name's group the same way while the group is on the top screen (interface/single_screen/layout/single_screen_minimap.py,
the curated minimap's "label"): its data is the block `single_screen_label_table` (`label_table`).

Applied by `patch_single_screen` (interface/single_screen/executable/single_screen.py) on the canonical executable like
every patcher: the block's code and table are placed by the code space.
"""

import struct

from core.game.files.gui.lyt import name_hash
from core.interface.single_screen.layout.single_screen_frames import (
    FRAME_SUFFIX, MAX_NAMES, MAX_RULES, MAX_SCENES, MAX_SETS, MAX_WIDE, PROMPT_RULE, Frames, frame_settings,
)
from core.interface.single_screen.layout.single_screen_minimap import (
    Minimap, MinimapLabel, arranged_label, minimap_settings,
)
from core.game.executable.blocks import SINGLE_SCREEN_FRAME_TABLE_SIZE, SINGLE_SCREEN_LABEL_TABLE_SIZE
from core.game.executable.gui_fields import note_gui_fields
from core.game.executable.code_space import CodeSpaceError, Layout, load_layout

BLOCK = "single_screen_frames"
ENTRY = "frames_pad"
# the late pass: its stub, put in front of the game GUI engine at the render's load
# (patch_frames_late), and the pass it runs
LATE_ENTRY, LATE_PASS = "frames_frame_hook", "frames_frame"
TABLE = "single_screen_frame_table"
LABEL_TABLE = "single_screen_label_table"
LABEL_TABLE_SIZE = SINGLE_SCREEN_LABEL_TABLE_SIZE
MINIMAP_BLOCK, MINIMAP_ENTRY = "single_screen_minimap", "minimap_pad"
# FUN_00ae5e68 (a root group's first pane, the item lists' first row): its first instruction becomes `b` to the block's
# `frames_first_pane`, which skips the null single-screen mode put under a group
FIRST_PANE_SITE = 0xAE5E68
FIRST_PANE_ORIGINAL = bytes.fromhex("082091e5")     # ldr r2, [r1, #8]
FIRST_PANE_ENTRY = "frames_first_pane"
SCREEN_HALF = (200.0, 120.0)        # the top screen's centre, the layouts' origin (screen = (200 - x, 120 - y))
RULE_WORDS = 2                      # a scene's masks: MAX_RULES bits each, in words, the low one first
SCENE_SIZE, PARAM_SIZE, NAME_SIZE, WIDE_SIZE = 3 * 4 * RULE_WORDS, 16, 16, 20
PARAMS_AT = 4 + SCENE_SIZE * MAX_SCENES
NAMES_AT = PARAMS_AT + PARAM_SIZE * MAX_SETS * MAX_SCENES
WIDE_AT = NAMES_AT + NAME_SIZE * (MAX_NAMES + 1)     # the wide points' count, then the points
PROMPT_RULE_AT = WIDE_AT + 4 + WIDE_SIZE * MAX_WIDE  # 1 + the bit of PROMPT_RULE in the scenes' masks, 0: none
TABLE_SIZE = PROMPT_RULE_AT + 4
IDENTITY = (0.0, 0.0, 1.0, 0.0)
PROMPT_OFF = 0x100               # in a name's set field: the set is left alone while a yes / no prompt is open
assert TABLE_SIZE == SINGLE_SCREEN_FRAME_TABLE_SIZE, "game/executable/blocks.py and the block's table disagree"


def null_place(scale: float, at: tuple[float, float]) -> tuple[float, float, float]:
    """The frame null's (cx, cy, scale) for a frame (scale, at): cx = 200 (1 - scale) - at x, cy = 120 (1 - scale) - at
    y, so a point at (x, y) on the screen goes to (scale x + at x, scale y + at y) whatever the group's translate, which
    the block adds times scale - 1. + 0.0: no negative zero (the block compares the bits it writes with the null's)."""
    return SCREEN_HALF[0] * (1 - scale) - at[0] + 0.0, SCREEN_HALF[1] * (1 - scale) - at[1] + 0.0, scale


def frame_table(frames: Frames) -> bytes:
    """The block's table for `frames`: the scene count; per scene its all / any / none masks (bit n: the n-th name
    `Frames.rules` gives; each RULE_WORDS words, the low one first); per set and scene the null's (cx, cy, scale, way)
    (`null_place`; way: the frame's, the block takes way times aspect_side_way from cx), the identity where the scene
    does not frame the set; per name, in ascending hash order (the block's binary search B230), its hash,
    1 + the number of its rule bit (0: no scene reads it), its set + 1 (0: a rule only; bit 8 more for a set of
    `prompt_off`) and its null's hash; a 0 hash after the last name; then the wide points' count and per wide point,
    by set and scene and then ascending width, its set << 16 | scene, its aspect_side_way (200 (width - 1)) and its
    null's (cx, cy, scale), which the block goes through in straight lines from the frame's as aspect_side_way grows;
    then 1 + the rule bit of `PROMPT_RULE` (0: no scene reads it; the block sets that bit while a yes / no prompt is
    open), which has no name entry (no group)."""
    rules = frames.rules()
    bit = {name: 1 << n for n, name in enumerate(rules)}
    if len(frames.scenes) > MAX_SCENES or len(frames.sets) > MAX_SETS or len(rules) > MAX_RULES:
        raise CodeSpaceError("frames: more scenes, sets or scene groups than the block holds")
    out = bytearray(TABLE_SIZE)
    struct.pack_into("<I", out, 0, len(frames.scenes))
    for j, scene in enumerate(frames.scenes):
        masks = [sum(bit[name] for name in names) for names in (scene.all, scene.any, scene.none)]
        words = [mask >> 32 * w & 0xFFFFFFFF for mask in masks for w in range(RULE_WORDS)]
        struct.pack_into(f"<{3 * RULE_WORDS}I", out, 4 + SCENE_SIZE * j, *words)
    wides = []
    for i, (set_name, _groups) in enumerate(frames.sets):
        for j in range(MAX_SCENES):
            frame = frames.scenes[j].frame(set_name) if j < len(frames.scenes) else None
            values = IDENTITY
            if frame is not None:
                values = (*null_place(frame.scale, frame.at), float(frame.way))
                for width, scale, at in frame.wide:
                    wides.append((i << 16 | j, SCREEN_HALF[0] * (width - 1), *null_place(scale, at)))
            struct.pack_into("<4f", out, PARAMS_AT + PARAM_SIZE * (i * MAX_SCENES + j), *values)
    if len(wides) > MAX_WIDE:
        raise CodeSpaceError(f"frames: {len(wides)} wide points, the block's table holds {MAX_WIDE}")
    struct.pack_into("<I", out, WIDE_AT, len(wides))
    for n, (key, way, cx, cy, s) in enumerate(wides):
        struct.pack_into("<I4f", out, WIDE_AT + 4 + WIDE_SIZE * n, key, way, cx, cy, s)
    struct.pack_into("<I", out, PROMPT_RULE_AT, 1 + rules.index(PROMPT_RULE) if PROMPT_RULE in rules else 0)
    names: dict[str, list[int]] = {name: [1 + n, 0, 0] for n, name in enumerate(rules) if name != PROMPT_RULE}
    for i, (set_name, groups) in enumerate(frames.sets):
        for group in groups:
            flag = PROMPT_OFF if set_name in frames.prompt_off else 0
            names.setdefault(group, [0, 0, 0])[1:] = [i + 1 | flag, name_hash(group + FRAME_SUFFIX)]
    if len(names) > MAX_NAMES:
        raise CodeSpaceError(f"frames: {len(names)} group names, the block's table holds {MAX_NAMES}")
    hashes = [name_hash(name) for name in names]
    if len(set(hashes)) != len(hashes) or 0 in hashes:
        raise CodeSpaceError("frames: two group names with one hash")
    by_hash = sorted(names.items(), key=lambda item: name_hash(item[0]))
    for n, (name, (rule, set_number, wrapper)) in enumerate(by_hash):
        struct.pack_into("<4I", out, NAMES_AT + NAME_SIZE * n, name_hash(name), rule, set_number, wrapper)
    return bytes(out)


def label_table(label: MinimapLabel | None) -> bytes:
    """The label unit's table: the place name's group hash, its frame null's hash, the null's (cx, cy, scale,
    scale - 1) on the top screen, worked out as the frames' (above: a point at (x, y) goes to (scale x + at x, scale y +
    at y)), and the hash of the group's null that is shrunk to nothing there (`hide`: the shop-name bar); all zero with
    no label (the unit does nothing)."""
    if label is None:
        return bytes(LABEL_TABLE_SIZE)
    s, (ax, ay) = label.scale, label.at
    # + 0.0: no negative zero (the unit compares the bits it writes with the null's)
    return struct.pack("<2I4fI", name_hash(label.group), name_hash(label.frame), SCREEN_HALF[0] * (1 - s) - ax + 0.0,
                       SCREEN_HALF[1] * (1 - s) - ay + 0.0, s, s - 1 + 0.0, name_hash(label.hide))


def patch_frames(code: bytes, hook: int, layout: Layout | None = None, frames: Frames | None = None,
                 minimap: Minimap | None = None) -> bytes:
    """`code` (extended, the minimap's block already hooked at `hook`, the pad update's call) with the frames' block,
    its table (the curated frames by default) and the table of the minimap's place name (`minimap`'s label: the curated
    minimap by default; its place from the arranged map's corner,
    interface/single_screen/layout/single_screen_minimap.arranged_label) placed, called first by the pad update (it
    calls the minimap's block itself), and FUN_00ae5e68 branching to the block's first pane (`FIRST_PANE_SITE`). Each
    hook checks the instruction it replaces."""
    layout = layout or load_layout()
    frames = frame_settings() if frames is None else frames
    minimap = minimap or minimap_settings()
    out = bytearray(code)
    try:
        layout.place(out, TABLE, frame_table(frames))
        layout.place(out, LABEL_TABLE, label_table(arranged_label(minimap)))
        layout.place(out, BLOCK)
        note_gui_fields(out, layout, BLOCK)
        layout.hook(out, hook, layout.symbol(BLOCK, ENTRY), calls=layout.symbol(MINIMAP_BLOCK, MINIMAP_ENTRY))
        layout.hook(out, FIRST_PANE_SITE, layout.symbol(BLOCK, FIRST_PANE_ENTRY), original=FIRST_PANE_ORIGINAL,
                    link=False)
    except CodeSpaceError as error:
        raise CodeSpaceError(f"frames: {error}") from None
    return bytes(out)


def patch_frames_late(code: bytes, layout: Layout | None = None) -> bytes:
    """`code` with the frames' block placed and the game GUI engine's hook at the render's load
    (game_gui.patch_game_gui) with the frames' late stub in front of the engine: the load's site
    calls the stub, which runs the pass with the translates the render will see and goes on to the engine's entry.
    The site must call the engine's entry."""
    from core.interface.game_gui import engine
    layout = layout or load_layout()
    out = bytearray(code)
    try:
        layout.hook(out, engine.FRAME_HOOK, layout.symbol(BLOCK, LATE_ENTRY),
                    calls=layout.symbol(engine.BLOCK, engine.FRAME_ENTRY))
    except CodeSpaceError as error:
        raise CodeSpaceError(f"frames' late pass: {error}") from None
    return bytes(out)
