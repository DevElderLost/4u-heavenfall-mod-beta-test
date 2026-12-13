"""The story cutscenes' notices' game files: a layout of our own
in each language's core_quest.arc, which the quest loads with its other layouts (the quest's shared hooks,
interface/quest_layouts/), and nothing else: the texts are the executable's data (notices.py) and the message box's
lines are the game's own box.

The layout `lyt\\quest\\hf_story` has one root group, `hf_story`, which story_notices.c shows over every other group
(curated story_notices.json `group`). Its panes draw in file order:

* `hf_story_black` (hidden when the layout loads), a null holding one sprite of the game's own black: the texel of
  cmn_win00_ID that ui006's panel stretches (`ui006_naka00`), tinted black and stretched past every picture the mod
  offers (`black`).
* `hf_story_lines`, the banner's null, its first line `top` units under the picture's top, and in it LINES line nulls
  (hidden when the layout loads) `pitch` apart, each a copy of the message box's one-line box (ui000's `ui000_waku00`):
  the left cap's, the right cap's and the middle piece's nulls with their sprites (cmn_win01_ID), then the text (white,
  font 12, centred in a 300 wide box). story_notices.c sizes each line to its text as the game sizes the box.

The records are copies of the game's own, from the language's core_common.arc (ui000, ui006), and so are the textures'
names: an HD pack's pictures of those textures serve ours. The group stays in the middle of a wider picture and keeps
to the top of a taller one (curated aspect_ratio.json `corners`), so the banner stays the same distance under the
picture's top and the black covers it whole at every ratio.
"""

import json
import struct
from collections.abc import Iterator, Mapping
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.files import game_layout
from core.game.files.arc import ArcEntry, parse_arc, write_arc
from core.game.files.gui.lyt import HEADER, LYT_TYPE_HASH, MAGIC, RECORD_SIZES, VERSION, Layout, PaneKind, name_hash, \
    parse_lyt
from core.interface.hud.build import GameFiles

TUNING_FILE = CURATED_DIR / "story_notices.json"
ARC, COMMON_ARC = "core_quest.arc", "core_common.arc"
NAME = "hf_story"                       # the layout's short name
LAYOUT_PATH = "lyt\\quest\\hf_story"    # what the quest's shared hooks load; the entry is "<lang>\\" + it
GROUP, BLACK, LINES_NULL = "hf_story", "hf_story_black", "hf_story_lines"
LINES = 6                               # story_notices.h NOTICE_LINES
BOX = "lyt\\common\\ui000"              # the message box: its one-line box is copied
PANEL = "lyt\\common\\ui006"            # the key hints' panel: its black
TEMPLATE_GROUP, TEMPLATE_NULL, TEMPLATE_TEXT = "ui000_waku00", "ui000_null00", "ui000_msg_000"
TEMPLATE_BLACK = "ui006_naka00"
# a line's pieces in story_notices.c's order: (the box's null, its sprite, our name's part)
PIECES = (("ui000_left00", "ui000_00_00", "left"), ("ui000_right00", "ui000_01_00", "right"),
          ("ui000_center00", "ui000_center00_00", "centre"))
CENTRE_WIDTH = 64.0                     # the middle piece's width: FUN_00b80684 scales it by the text's width / 64
LINE_ROOM = 63                          # story_notices.h LINE_CHARS less its NUL: each text's room
CENTRE = 4                              # a sprite's origin: its x, y is its centre
BLACK_COLOUR = (0, 0, 0, 255)
SCREEN_HALF_HEIGHT = 120.0              # the game's picture: 400 x 240, y upwards from its centre


class NoticesLayoutError(ValueError):
    pass


def load_tuning(path: Path = TUNING_FILE) -> dict:
    """The layout's part of the curated story_notices.json: banner (top, pitch) and black (width, height), checked."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    banner, black = raw["banner"]["value"], raw["black"]["value"]
    if not (0 < banner["top"] < SCREEN_HALF_HEIGHT and 0 < banner["pitch"] and
            banner["top"] + (LINES - 1) * banner["pitch"] < 2 * SCREEN_HALF_HEIGHT):
        raise NoticesLayoutError(f"{path.name}: the banner's {LINES} lines leave the picture")
    if not (black["width"] > 0 and black["height"] > 0):
        raise NoticesLayoutError(f"{path.name}: the black has no size")
    return {"top": float(banner["top"]), "pitch": float(banner["pitch"]), "black": (float(black["width"]),
                                                                                  float(black["height"]))}


def line_name(line: int, part: str = "line") -> str:
    """A line's pane: its null (`line`), its pieces' nulls and sprites (`left`, `left_s`, ...) or its `text`."""
    return f"hf_story_{part}{line}"


def _padded(text: str) -> bytes:
    encoded = text.encode("ascii") + b"\x00"
    return encoded + b"\x00" * (-len(encoded) % 4)


def _skeleton(source: Layout, textures: list[str]) -> Layout:
    """A layout of one empty root group GROUP (a copy of the box's group record) and `textures`."""
    group = source.find(TEMPLATE_GROUP)
    texture_word = struct.unpack_from("<I", source.data, source.texture_table)[0]
    last = source.panes[-1]
    last_end = last.offset + RECORD_SIZES[last.kind]
    record = bytearray(source.data[group.offset:group.offset + RECORD_SIZES[PaneKind.GROUP]])
    names = b"".join(_padded(name) for name in textures)
    texture_table = HEADER.size
    pane_table = texture_table + 8 * len(textures) + len(names)
    name_at = pane_table + 8 + len(record)
    tail = name_at + len(_padded(GROUP))
    struct.pack_into("<III2f", record, 0, name_hash(GROUP), name_at, RECORD_SIZES[PaneKind.GROUP], 0.0, 0.0)
    record[-8:] = source.data[last_end - 8:last_end]          # the end of the pane table
    out = bytearray(HEADER.pack(MAGIC, VERSION, 1, len(textures), 0, 0, 0, 0, 0, texture_table, pane_table, tail))
    at = texture_table + 8 * len(textures)
    for name in textures:
        out += struct.pack("<II", texture_word, at)
        at += len(_padded(name))
    out += names + struct.pack("<II", PaneKind.GROUP, 0) + record + _padded(GROUP) + bytes(4)
    return parse_lyt(bytes(out))


def build_layout(box: bytes, panel: bytes, tuning: dict | None = None) -> bytes:
    """Our layout, its records copied from the message box's layout `box` (ui000) and the key hints' panel `panel`
    (ui006) of one language."""
    tuning = tuning or load_tuning()
    source, keys = parse_lyt(box), parse_lyt(panel)
    null_t, text_t, black_t = source.find(TEMPLATE_NULL), source.find(TEMPLATE_TEXT), keys.find(TEMPLATE_BLACK)
    pieces = [(source.find(null), source.find(sprite), part) for null, sprite, part in PIECES]
    pill_texture = source.textures[pieces[0][1].texture]
    if any(source.textures[sprite.texture] != pill_texture for _, sprite, _ in pieces):
        raise NoticesLayoutError(f"{BOX}: the box's pieces are not of one texture")
    layout = _skeleton(source, [keys.textures[black_t.texture], pill_texture])
    black_texture, box_texture = 0, 1
    group = layout.find(GROUP)
    holder = layout.insert_null(group, null_t, BLACK, (0.0, 0.0), visible=False)
    black = layout.insert_sprite(holder, black_t, f"{BLACK}_s", (0.0, 0.0), texture=black_texture)
    black.size = tuning["black"]
    black.origin = CENTRE
    black.colors = [BLACK_COLOUR] * 4
    lines = layout.insert_null(group, null_t, LINES_NULL, (0.0, SCREEN_HALF_HEIGHT - tuning["top"]))
    for n in range(LINES):
        line = layout.insert_null(lines, null_t, line_name(n), (0.0, -n * tuning["pitch"]), visible=False)
        for null, sprite, part in pieces:
            piece = layout.insert_null(line, null, line_name(n, part), null.position)
            layout.insert_sprite(piece, sprite, line_name(n, f"{part}_s"), sprite.position, texture=box_texture)
        layout.insert_text(line, text_t, line_name(n, "text"), text_t.position, text_t.size, " " * LINE_ROOM)
    # the loader takes a node for each null and one for each text's holder
    nulls = sum(1 for p in layout.panes if p.kind in (PaneKind.NULL, PaneKind.TEXT))
    struct.pack_into("<I", layout.data, 0x10, nulls)
    return layout.to_bytes()


def patch_arc(raw: bytes, lang: str, common: bytes, tuning: dict | None = None) -> bytes:
    """core_quest.arc of `lang` with our layout added after its own entries, its records copied from `common` (the
    game's own core_common.arc of `lang`). An ARC that already has it is returned as it is."""
    arc = parse_arc(raw)
    entry_name = game_layout.entry(lang, LAYOUT_PATH)
    if any(entry.name == entry_name for entry in arc.entries):
        return raw
    found = {e.name: e for e in parse_arc(common).entries if e.type_hash == LYT_TYPE_HASH}
    box, panel = found.get(game_layout.entry(lang, BOX)), found.get(game_layout.entry(lang, PANEL))
    if box is None or panel is None:
        raise NoticesLayoutError(f"{COMMON_ARC} of {lang} has no {BOX} or {PANEL}")
    flags = next((e.flags for e in arc.entries if e.type_hash == LYT_TYPE_HASH), box.flags)
    arc.entries.append(ArcEntry(entry_name, LYT_TYPE_HASH, build_layout(box.data, panel.data, tuning), flags))
    return write_arc(arc)


def notices_files(rom: GameFiles, files: Mapping[str, bytes] | None = None) -> Iterator[tuple[str, bytes]]:
    """(RomFS path, new ARC) of each language's core_quest.arc with our layout; an ARC already in `files` (an earlier
    step's) is patched as it is, the others start from the game's. The records are copied from the game's own
    core_common.arc, never an earlier step's copy."""
    files = files or {}
    tuning = load_tuning()
    for lang in game_layout.languages():
        path = game_layout.lang_arc(lang, ARC)
        yield path, patch_arc(files.get(path) or rom.read(path), lang, rom.read(game_layout.lang_arc(lang, COMMON_ARC)),
                              tuning)


def notices_paths(mod_dir: Path) -> list[Path]:
    """Every file the layout can leave in a mod folder."""
    return [Path(mod_dir) / "romfs" / path for path in game_layout.lang_arcs(ARC)]


def remove_notices_files(mod_dir: Path) -> None:
    for path in notices_paths(mod_dir):
        path.unlink(missing_ok=True)


__all__ = ["ARC", "BLACK", "CENTRE_WIDTH", "GROUP", "LAYOUT_PATH", "LINES", "LINES_NULL", "NAME", "NoticesLayoutError",
           "build_layout", "line_name", "load_tuning", "notices_files", "notices_paths", "patch_arc",
           "remove_notices_files"]
