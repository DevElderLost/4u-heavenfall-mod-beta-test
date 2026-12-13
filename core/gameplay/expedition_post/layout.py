"""The button of the map's expedition window: lobby layout ui430
(core_lobby.arc of each language), group ui430_l_tansaku. The game's own panes only (HD texture packs apply: the new
button is a copy of `g_botan_5`'s frame (its nine sprites) and its text, which keep the game's texture and colours).

* The file keeps every pane of the game as it is: Depart, its frame, its text, the cursor and the touch region are the
  game's own, so a window in which nothing can be posted (row Off, no room up, a game without these files) is the
  game's pixel for pixel. The new button and a copy of the cursor of its own are added, hidden.
* When a post is possible expedition_post.c squeezes Depart at run time, with the fields of the game's panes: its null
  moved to the screen's left, its frame and its cursor `stretch` times as wide about their middles (the text keeps the
  game's box, centred on the frame as before), and the touch region (the game's one boundary pane, `b_botan_5`, which
  the game's code finds as the group's first boundary) over Depart's frame alone, so the game's own touch handling
  (press, hold, tap) stays Depart's; the new button's region is the same one shifted (`post_offset`), which
  expedition_post.c tests itself. `places_of` computes both sets of values (the game's, read from the file, and the
  squeezed ones) and expedition_post.py writes them into the marks data.
* The new button's text is a pane without a string (a layout's own strings are not drawn): expedition_post.c
  writes it, as caravan_hall.c writes its panel's lines. The pane's font width is set per language so that the label
  fits whole inside the text box: its width is measured with the language's own font file (each glyph's advance,
  scaled by the font's size / 14) and, when it is over `text_room` of the box, the glyphs are narrowed by the ratio
  (the font's height is kept), the way the game narrows a long name. The same layout file serves the HD packs; MH4G's
  one language gets its own label measured the same way.

A language whose Menu #24 is not the text renderer's string slot alone gets no text pane (the button stays blank).
"""

from __future__ import annotations

import json
import struct
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.files import game_layout
from core.game.files.arc import parse_arc, write_arc
from core.game.files.gui import lfd
from core.game.files.gui.lyt import LYT_TYPE_HASH, Layout as Lyt, Pane, PaneKind, parse_lyt
from core.interface.hud.build import GameFiles

SETTINGS_FILE = CURATED_DIR / "expedition_post.json"
LOBBY_ARC = "core_lobby.arc"
COMMON_ARC = "core_common.arc"
MAP = "ui430"
WINDOW_GROUP = "ui430_l_tansaku"        # the expedition window's group
BUTTON = "ui430_g_botan_5"              # Depart: its null (frame + text)
FRAME = "ui430_FL_button_05"            # its frame's null (the nine sprites)
TEXT = "ui430_m_botan_005"
CURSOR = "ui430_botan_cursor_003"
BOUNDARY = "ui430_b_botan_5"
POST = "ui430_g_post"                   # the new button's null, the group's last child
POST_FRAME = "ui430_g_post_FL"
POST_TEXT = "ui430_m_post"
POST_CURSOR = "ui430_g_post_cursor"     # the new button's cursor: a copy of the game's, hidden until the pad chose it
BOUNDARY_ORIGIN_AT = 0x24             # a boundary pane's record: its origin byte
PLACE_FIELDS = ("depart_x", "frame_x", "frame_scale", "cursor_x", "cursor_scale", "rect_left", "rect_right")
REQUIRED = (WINDOW_GROUP, BUTTON, FRAME, TEXT, CURSOR, BOUNDARY)


class ExpeditionLayoutError(ValueError):
    pass


def load_settings(curated: Mapping | None = None) -> dict:
    """curated/expedition_post.json as {key: value}, checked."""
    raw = curated if curated is not None else json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    settings = {key: entry["value"] for key, entry in raw.items() if key != "description"}
    button = settings.get("button", {})
    for key in ("stretch", "depart_shift", "post_shift", "text_margin", "boundary_pad", "text_room"):
        if not isinstance(button.get(key), (int, float)):
            raise ExpeditionLayoutError(f"expedition_post.json button.{key}: a number")
    if not 0.5 <= button["text_room"] <= 1.0:
        raise ExpeditionLayoutError("expedition_post.json button.text_room: from 0.5 to 1")
    if not 0.2 <= button["stretch"] <= 1.0 or button["depart_shift"] <= button["post_shift"]:
        raise ExpeditionLayoutError("expedition_post.json button: stretch from 0.2 to 1 and Depart left of the "
                                    "new button (depart_shift above post_shift)")
    hubs = settings.get("hubs")
    if not (isinstance(hubs, list) and len(hubs) == 3 and all(isinstance(hub, int) and 0 <= hub <= 4 for hub in hubs)):
        raise ExpeditionLayoutError("expedition_post.json hubs: three hubs from 0 to 4")
    labels = settings.get("labels", {})
    if "eng" not in labels or not all(isinstance(text, str) and 0 < len(text) <= 24 for text in labels.values()):
        raise ExpeditionLayoutError("expedition_post.json labels: English text, every text 1 to 24 characters")
    asks = settings.get("asks", {})
    if "eng" not in asks or not all(isinstance(text, str) and 0 < len(text) <= 48 for text in asks.values()):
        raise ExpeditionLayoutError("expedition_post.json asks: English text, every text 1 to 48 characters")
    return settings


def label(settings: Mapping, lang: str) -> str:
    """The new button's text for `lang`'s files (MH4G: its chosen language)."""
    return game_layout.pick(settings["labels"], lang)


def ask(settings: Mapping, lang: str) -> str:
    """The question before a post, for `lang`'s files (MH4G: its chosen language)."""
    return game_layout.pick(settings["asks"], lang)


def glyph_advances(common_arc: bytes) -> dict[int, float]:
    """Each character's advance in the language's font (core_common.arc's lfd files), in the font's own texels."""
    return {g.code: g.advance for e in parse_arc(common_arc).entries if e.type_hash == lfd.LFD_TYPE_HASH
            for g in lfd.glyphs(e.data)}


def text_width(text: str, advances: Mapping[int, float], font_size: float, spacing: float = 0.0) -> float:
    """The width the game lays `text` out in: each glyph's advance scaled by size / the font's native 14, plus the
    spacing. A character the font lacks counts as a full-width one (14)."""
    return sum(advances.get(ord(c), 14) for c in text) * font_size / 14 + spacing * max(0, len(text) - 1)


def fitted_font_width(text: str, advances: Mapping[int, float], font_size: float, spacing: float, room: float) -> float:
    """The font width (the pane's `font_size[0]`) that lays `text` out within `room` units: `font_size` when it fits
    already, else narrowed by the ratio (the spacing stays)."""
    width = text_width(text, advances, font_size, spacing)
    if width <= room or width <= 0:
        return font_size
    return font_size * max(0.0, room - spacing * max(0, len(text) - 1)) / (width - spacing * max(0, len(text) - 1))


def supports_map(layout: Lyt) -> bool:
    """Whether the layout is ui430 as the update's (every pane the button is made from, the touch region's origin the
    one the rectangle's arithmetic below follows)."""
    try:
        return all(layout.find(name) is not None for name in REQUIRED) and _origin(layout.find(BOUNDARY)) == 0
    except (KeyError, ValueError):
        return False


def post_offset(settings: Mapping) -> float:
    """How far the new button's touch region lies from Depart's, in the group's units (x grows left: negative is
    to the right): the shifts' difference."""
    button = settings["button"]
    return float(button["post_shift"] - button["depart_shift"])


def _f32(value: float) -> float:
    """`value` as the game's single-precision float."""
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _origin(boundary: Pane) -> int:
    """A touch region's origin byte (0: its x, y is the corner whose rectangle extends to lower x and y)."""
    return boundary.layout.data[boundary.offset + BOUNDARY_ORIGIN_AT]


def _rect(x: float, width: float, scale: float) -> tuple[float, float]:
    """The touch region's rectangle (left, right) as the game makes it (FUN_00ae87dc, origin 0): left = x - width *
    scale, right = left + width * scale, in single precision."""
    span = _f32(width * scale)
    left = _f32(x - span)
    return left, _f32(left + span)


def _extent(pane: Pane) -> float:
    """The width a null's sprites cover: from the highest x to the lowest x less its width (a sprite lies from x
    toward lower x, so the frame's pieces abut at 0, -49, -87...)."""
    sprites = [child for child in pane.children if child.kind == PaneKind.SPRITE]
    return max(child.position[0] for child in sprites) - min(child.position[0] - child.size[0] * child.scale[0]
                                                             for child in sprites)


@dataclass(frozen=True)
class Places:
    """The fields of Depart's panes the code writes at run time (expedition_post.c: struct expedition_post_marks), in
    the order of PLACE_FIELDS: `own` are the game's, `squeezed` those that leave room for the new button."""
    own: tuple[float, ...]
    squeezed: tuple[float, ...]


@dataclass(frozen=True)
class Geometry:
    """Depart's panes as the game's file has them (x grows left; a pane lies from its x toward lower x)."""
    depart_x: float
    frame_x: float
    frame_scale: float
    frame_width: float          # what the frame's sprites cover, before the scale
    cursor_x: float
    cursor_scale: float
    cursor_width: float
    boundary_x: float
    boundary_width: float
    boundary_scale: float


def geometry_of(layout: Lyt) -> Geometry:
    """Depart's panes of `layout` (ui430 as the game's file has it)."""
    depart, frame, cursor = layout.find(BUTTON), layout.find(FRAME), layout.find(CURSOR)
    boundary = layout.find(BOUNDARY)
    return Geometry(depart.position[0], frame.position[0], frame.scale[0], _extent(frame), cursor.position[0],
                    cursor.scale[0], _extent(cursor), boundary.position[0], boundary.size[0], boundary.scale[0])


def squeezed_frame_x(geometry: Geometry, stretch: float) -> float:
    """Where the frame's null lies when it is `stretch` times as wide and keeps its middle (the scale is about x)."""
    return geometry.frame_x - geometry.frame_width * geometry.frame_scale * (1.0 - stretch) / 2


def squeezed_cursor_x(geometry: Geometry, stretch: float, shift: float) -> float:
    """Where a cursor's null lies, moved by `shift` and `stretch` times as wide about its middle."""
    return geometry.cursor_x + shift - geometry.cursor_width * geometry.cursor_scale * (1.0 - stretch) / 2


def places_of(geometry: Geometry, settings: Mapping) -> Places:
    """The game's values of Depart's panes and the squeezed ones: Depart's null moved `depart_shift`, its frame and its
    cursor `stretch` times as wide about their middles, the touch region over the frame with `boundary_pad` at each
    end. Every value a float of the game (single precision)."""
    button = settings["button"]
    stretch, shift, pad = button["stretch"], button["depart_shift"], button["boundary_pad"]
    own_rect = _rect(geometry.boundary_x, geometry.boundary_width, geometry.boundary_scale)
    depart_x = geometry.depart_x + shift
    frame_x = squeezed_frame_x(geometry, stretch)
    right = depart_x + frame_x
    left = right - geometry.frame_width * geometry.frame_scale * stretch
    own = (geometry.depart_x, geometry.frame_x, geometry.frame_scale, geometry.cursor_x, geometry.cursor_scale,
           *own_rect)
    squeezed = (depart_x, frame_x, geometry.frame_scale * stretch, squeezed_cursor_x(geometry, stretch, shift),
                geometry.cursor_scale * stretch, left - pad, right + pad)
    return Places(tuple(_f32(v) for v in own), tuple(_f32(v) for v in squeezed))


def window_places(layout: Lyt, settings: Mapping) -> Places:
    """`places_of` the layout's own Depart."""
    return places_of(geometry_of(layout), settings)


def _add_post(layout: Lyt, settings: Mapping, with_text: bool, fit: tuple[str, Mapping[int, float]] | None) -> Pane:
    """The new button: a copy of Depart's frame and text pane, `stretch` times as wide about its middle, to the right
    of where Depart is squeezed to, with a copy of the cursor of its own; the game's own panes stay as the file has them
    (expedition_post.c squeezes Depart's when a post is possible). The text pane has no string (expedition_post.c writes
    it) and the nulls start hidden (expedition_post.c shows them when a post is possible)."""
    button = settings["button"]
    group = layout.find(WINDOW_GROUP)
    depart, frame, text = layout.find(BUTTON), layout.find(FRAME), layout.find(TEXT)
    cursor = layout.find(CURSOR)
    geometry = geometry_of(layout)
    stretch = button["stretch"]
    frame_x = squeezed_frame_x(geometry, stretch)
    x = depart.position[0] + button["post_shift"]
    null = layout.insert_null(group, depart, POST, (x, depart.position[1]), visible=False)
    copy = layout.insert_null(null, frame, POST_FRAME, (frame_x, frame.position[1]))
    copy.scale = (frame.scale[0] * stretch, frame.scale[1])
    for k, sprite in enumerate(child for child in frame.children if child.kind == PaneKind.SPRITE):
        layout.insert_sprite(copy, sprite, f"{POST_FRAME}_{k}", sprite.position)
    if with_text:
        width = geometry.frame_width * geometry.frame_scale * stretch - 2 * button["text_margin"]
        pane = layout.insert_text(null, text, POST_TEXT, (frame_x - button["text_margin"], text.position[1]),
                                  (width, text.size[1]), "")
        if fit is not None:     # the label narrowed to fit its box (the language's own font)
            label, advances = fit
            size, spacing = pane.font_size, (pane.spacing or (0.0, 0.0))[0]
            pane.font_size = (fitted_font_width(label, advances, size[1], spacing, width * button["text_room"]),
                              size[1])
    pointer = layout.insert_null(group, cursor, POST_CURSOR,
                                 (squeezed_cursor_x(geometry, stretch, button["post_shift"]), cursor.position[1]),
                                 visible=False)
    pointer.scale = (cursor.scale[0] * stretch, cursor.scale[1])
    for k, sprite in enumerate(child for child in cursor.children if child.kind == PaneKind.SPRITE):
        layout.insert_sprite(pointer, sprite, f"{POST_CURSOR}_{k}", sprite.position)
    return null


def patch_map(raw: bytes, settings: Mapping, with_text: bool = True,
              fit: tuple[str, Mapping[int, float]] | None = None) -> bytes | None:
    """`raw` (ui430) with the new button and its cursor added (Depart's panes untouched), or None when it is not the
    layout the button is made from. `fit`: the label and the language's glyph advances, which set the text's font
    width so the label fits its box."""
    layout = parse_lyt(raw)
    if not supports_map(layout):
        return None
    _add_post(layout, settings, with_text, fit)
    return layout.to_bytes()


# ---- the archives

def _patch_entry(raw: bytes, name: str, patch) -> bytes:
    arc = parse_arc(raw)
    entries = [e for e in arc.entries if e.type_hash == LYT_TYPE_HASH and e.name.endswith("\\" + name)]
    if len(entries) != 1:
        raise ExpeditionLayoutError(f"expected one {name} layout, found {len(entries)}")
    done = patch(entries[0].data)
    if done is None:
        return raw
    entries[0].data = done
    return write_arc(arc)


def _first_window(rom: GameFiles) -> Lyt | None:
    """The first language's ui430 when the file has one (every language's is the same shape)."""
    languages = game_layout.languages()
    if not languages:
        return None
    arc = parse_arc(rom.read(game_layout.lang_arc(languages[0], LOBBY_ARC)))
    entries = [e for e in arc.entries if e.type_hash == LYT_TYPE_HASH and e.name.endswith("\\" + MAP)]
    return parse_lyt(entries[0].data) if len(entries) == 1 else None


def has_expedition_layout(rom: GameFiles) -> bool:
    """Whether the game's ui430 is the layout the button is made from: the run may write the buttons and the code show
    them."""
    window = _first_window(rom)
    return window is not None and supports_map(window)


def expedition_places(rom: GameFiles, curated: Mapping | None = None) -> Places | None:
    """The fields of Depart's panes the code writes (the game's and the squeezed ones) from the game's ui430, None when
    the file is not the layout the button is made from."""
    window = _first_window(rom)
    if window is None or not supports_map(window):
        return None
    return window_places(window, load_settings(curated))


def expedition_files(rom: GameFiles, files: Mapping[str, bytes] | None = None,
                     curated: Mapping | None = None) -> Iterator[tuple[str, bytes]]:
    """(RomFS path, new ARC) of every language's core_lobby.arc with the expedition window's two buttons. An ARC
    already in `files` is patched as it is; the others start from the game's (`rom`). A game whose ui430 is not the
    update's (a pane missing) gives no file."""
    from core.gameplay.caravan_hall.layout import slot_alone
    files = files or {}
    settings = load_settings(curated)
    for lang in game_layout.languages():
        path = game_layout.lang_arc(lang, LOBBY_ARC)
        common = rom.read(game_layout.lang_arc(lang, COMMON_ARC))
        slot = slot_alone(common)
        raw = files.get(path) or rom.read(path)
        fit = (label(settings, lang), glyph_advances(common))
        done = _patch_entry(raw, MAP, partial(patch_map, settings=settings, with_text=slot, fit=fit))
        if done is not raw:
            yield path, done


def expedition_paths(mod_dir: Path) -> list[Path]:
    """Every file the button can leave in a mod folder."""
    return [Path(mod_dir) / "romfs" / path for path in game_layout.lang_arcs(LOBBY_ARC)]


def remove_expedition_files(mod_dir: Path) -> None:
    for path in expedition_paths(mod_dir):
        path.unlink(missing_ok=True)
