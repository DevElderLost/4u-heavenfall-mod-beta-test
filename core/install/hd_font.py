"""The game's letters in HD with a texture pack made on the update.

The update moved 78 glyphs of the text font's page (`loc\\lyt\\font\\font_loc_00_AM_NOMIP`, A4, the same in every
language), so its page has another emulator name than the base game's, and the mod always ships the base game's. A
pack made on the update has a picture of the update's page only: the mod's letters find none and stay at 1x. From that
picture `recut_picture` makes one of the mod's page: each glyph of the mod's font cut from where the update's page has
it (generated/font_update_cells.json, numbers only, made once by tools/build/build_font_cells.py), on a transparent
picture of the same size, named after the mod's page. Nothing is made when the pack has its own picture of the mod's
page, or when the mod's page is not the base game's (MH4G's font has no update).

Plain Python (the installer, the web page): the picture is read and written a row at a time, so an 8192 x 8192 one
never sits in memory, and only the rows the glyphs use are read.
"""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from operator import itemgetter
from pathlib import Path

from core.game.data.paths import GENERATED_DIR
from core.game.files.arc import parse_arc
from core.game.files.gui import lfd
from core.game.files.gui.png import png_rows, write_png_rows
from core.game.files.gui.tex import A4, HEADER_SIZE, MORTON_INDEX, TEX_TYPE_HASH, TILE, Tex, parse_tex
from core.install.cityhash import city_hash64

UPDATE_CELLS = GENERATED_DIR / "font_update_cells.json"
FONT_ENTRY = "loc\\lyt\\font\\font_loc"     # the western games' text font, in each <lang>/data/core_common.arc
EMULATOR_A4 = 11                            # the emulator's number for A4, the last of a picture's name
# A byte of an A4 texture holds two texels, the low nibble first
_LOW = bytes(range(16)) * 16
_HIGH = bytes(value >> 4 for value in range(256))
_WIDE = bytes(min(255, value * 17) for value in range(256))     # a 4-bit alpha to 8 bits
# The 64 texels of an 8x8 tile in rows from its top-left, picked from their stored (Morton) order
_TILE_ORDER = itemgetter(*(MORTON_INDEX[x, y] for y in range(TILE) for x in range(TILE)))


class FontError(ValueError):
    pass


# ---- the page and its names -----------------------------------------------------------------------------------------

def alpha(tex: Tex) -> bytes:
    """An A4 texture's alpha, 0-15, a byte per texel in rows from the top."""
    if tex.format != A4:
        raise FontError(f"not an A4 texture (format {tex.format})")
    width, height = tex.width, tex.height
    stored = bytes(tex.raw[HEADER_SIZE:HEADER_SIZE + width * height // 2])
    texels = bytearray(len(stored) * 2)
    texels[0::2], texels[1::2] = stored.translate(_LOW), stored.translate(_HIGH)
    out = bytearray(width * height)
    tiles = width // TILE
    for tile in range(len(texels) // (TILE * TILE)):
        rows = bytes(_TILE_ORDER(texels[tile * TILE * TILE:(tile + 1) * TILE * TILE]))
        left, top = tile % tiles * TILE, tile // tiles * TILE
        for row in range(TILE):
            at = (top + row) * width + left
            out[at:at + TILE] = rows[row * TILE:(row + 1) * TILE]
    return bytes(out)


def page_names(tex: Tex) -> tuple[int, int]:
    """The emulator's names of an A4 page: (old naming, new naming). The old naming hashes the page decoded as the
    emulator decodes A4, black with the texel's alpha, in rows from the bottom; the new one the bytes as stored."""
    texels = alpha(tex)
    width = tex.width
    rgba = bytearray(len(texels) * 4)
    rgba[3::4] = b"".join(texels[at:at + width] for at in range(len(texels) - width, -1, -width)).translate(_WIDE)
    stored = bytes(tex.raw[HEADER_SIZE:HEADER_SIZE + tex.width * tex.height // 2])
    return city_hash64(bytes(rgba)), city_hash64(stored)


def file_name(width: int, height: int, name: int) -> str:
    """A picture's file name, as the emulator looks for an A4 texture's."""
    return f"tex1_{width}x{height}_{name:016X}_{EMULATOR_A4}.png"


def _font_and_page(arc: bytes) -> tuple[bytes, str, Tex] | None:
    """(the text font, its first page's entry name, that page) of a core_common.arc; None when it has no such font."""
    entries = {entry.name: entry for entry in parse_arc(arc).entries}
    font = entries.get(FONT_ENTRY)
    if font is None or font.type_hash != lfd.LFD_TYPE_HASH:
        return None
    names = lfd.page_names(font.data)
    page = entries.get(names[0]) if names else None
    if page is None or page.type_hash != TEX_TYPE_HASH:
        return None
    return font.data, names[0], parse_tex(page.data)


# ---- the update's cells (tools/build/build_font_cells.py) -----------------------------------------------------------

def _hex(names: tuple[int, int]) -> dict[str, str]:
    return {"old": f"{names[0]:016X}", "new": f"{names[1]:016X}"}


def _cell(texels: bytes, width: int, glyph) -> bytes:
    return b"".join(texels[(glyph.y + row) * width + glyph.x:(glyph.y + row) * width + glyph.x + glyph.width]
                    for row in range(glyph.height))


def font_cells(base_arc: bytes, update_arc: bytes) -> dict:
    """generated/font_update_cells.json from a language's core_common.arc of the base game and of its update: the
    page's entry and size, both pages' names, and for each glyph of the base game's font, in its table order, its code
    and the cell of the update's page that holds its art (x, y, width, height): among the update's glyphs of that code
    and size, the one whose cell has the same texels, else the one with the fewest different (the update swapped the
    art of its two `~`; a faint mark that stayed where it was falls into other cells of `Δ` and `Ε`)."""
    base, update = _font_and_page(base_arc), _font_and_page(update_arc)
    if base is None or update is None:
        raise FontError("an archive without the text font")
    (base_font, name, base_page), (update_font, update_name, update_page) = base, update
    if name != update_name or (base_page.width, base_page.height) != (update_page.width, update_page.height):
        raise FontError("the update's font page is another texture")
    width = base_page.width
    base_texels, update_texels = alpha(base_page), alpha(update_page)
    theirs = [g for g in lfd.glyphs(update_font) if g.page == 0]
    cells = []
    for glyph in lfd.glyphs(base_font):
        if glyph.page != 0:
            continue
        own = _cell(base_texels, width, glyph)
        same = [g for g in theirs if (g.code, g.width, g.height) == (glyph.code, glyph.width, glyph.height)]
        if not same:
            raise FontError(f"the update's font has no glyph {glyph.code:#x} of {glyph.width} x {glyph.height}")
        best = min(same, key=lambda g: sum(a != b for a, b in zip(own, _cell(update_texels, width, g))))
        cells.append([glyph.code, best.x, best.y, best.width, best.height])
    return {"description": "For each glyph of the base game's font, in its table order, the cell of the update's font "
                           "page that holds its art (core/install/hd_font.py, 'Packs made "
                           "on the update'). Written by tools/build/build_font_cells.py from the base game and its "
                           "update; never edit by hand.",
            "page": name, "width": width, "height": base_page.height,
            "base": _hex(page_names(base_page)), "update": _hex(page_names(update_page)), "cells": cells}


@dataclass(frozen=True)
class UpdateFont:
    """generated/font_update_cells.json, read."""
    page: str
    width: int
    height: int
    base: tuple[int, int]               # the base game's page: (old naming, new naming)
    update: tuple[int, int]             # the update's
    # A glyph of the base game's font, as (code, which of that code's glyphs it is in table order; the font has two
    # `*` and two `~`) -> the update's cell holding its art (x, y, width, height)
    cells: dict[tuple[int, int], tuple[int, int, int, int]]


def _names(value: dict) -> tuple[int, int]:
    return int(value["old"], 16), int(value["new"], 16)


def _numbered(codes) -> list[tuple[int, int]]:
    """(code, how many glyphs of that code came before) of each glyph, in table order."""
    seen: dict[int, int] = {}
    out = []
    for code in codes:
        out.append((code, seen.get(code, 0)))
        seen[code] = seen.get(code, 0) + 1
    return out


@lru_cache(maxsize=4)
def update_font(path: Path = UPDATE_CELLS) -> UpdateFont:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    keys = _numbered(code for code, *_ in data["cells"])
    cells = {key: tuple(cell[1:]) for key, cell in zip(keys, data["cells"])}
    return UpdateFont(data["page"], data["width"], data["height"], _names(data["base"]), _names(data["update"]), cells)


# ---- the map from the update's page to the mod's ---------------------------------------------------------------------

@dataclass(frozen=True)
class Recut:
    """How to make a picture of the mod's font page from one of the update's."""
    width: int                          # the page, in texels
    height: int
    source: tuple[int, int]             # the update's page's names (old naming, new naming)
    target: tuple[int, int]             # the mod's page's names
    rects: tuple[tuple[int, int, int, int, int, int], ...]  # (from x, from y, to x, to y, width, height), texels

    def source_name(self, new_naming: bool) -> str:
        return file_name(self.width, self.height, self.source[new_naming])

    def target_name(self, new_naming: bool) -> str:
        return file_name(self.width, self.height, self.target[new_naming])


def recut_of(arc: bytes, update: UpdateFont | None = None) -> Recut | None:
    """The map for a core_common.arc of the mod: each glyph of its font with ink in its page, from the update's cell
    holding that glyph's art (the mod's font is the base game's in the same order; only its blank glyphs have other
    cells). None when the archive has no text font, its page is not the base game's, or a glyph with ink has no cell
    of its size in the update's page (the picture would miss or cut a letter)."""
    update = update or update_font()
    found = _font_and_page(arc)
    if found is None:
        return None
    font, name, page = found
    if name != update.page or page.format != A4 or (page.width, page.height) != (update.width, update.height):
        return None
    if page_names(page) != update.base:
        return None
    texels = alpha(page)
    rects = []
    glyphs = lfd.glyphs(font)
    for key, glyph in zip(_numbered(glyph.code for glyph in glyphs), glyphs):
        if glyph.page != 0 or not glyph.width or not glyph.height:
            continue
        if not any(texels[(glyph.y + row) * page.width + glyph.x:(glyph.y + row) * page.width + glyph.x + glyph.width]
                   .strip(b"\0") for row in range(glyph.height)):
            continue                                    # blank (the spaces): nothing to draw
        x, y, width, height = update.cells.get(key, (0, 0, 0, 0))
        if (width, height) != (glyph.width, glyph.height):
            return None
        rects.append((x, y, glyph.x, glyph.y, width, height))
    return Recut(page.width, page.height, update.update, update.base, tuple(rects))


# ---- Heavenfall for Android -----------------------------------------------------------------------------------------

APP_FILE = "hd_font.json"     # at an Android build's mod root (core/install/title/patchset.py ROOT_FILES)
APP_FORMAT = "heavenfall.hd_font"


def app_file(recut: Recut) -> str:
    """The map as the app reads it (its HD texture loader: the pack's picture of the update's page, decoded, becomes the
    mod's page's picture with the rectangles copied, in memory)."""
    head = {"format": APP_FORMAT, "version": 1, "width": recut.width, "height": recut.height,
            "source": _hex(recut.source), "target": _hex(recut.target)}
    lines = [json.dumps(head)[:-1] + ', "rects": [']
    lines += ["  " + json.dumps(list(rect)) + ("," if at < len(recut.rects) - 1 else "")
              for at, rect in enumerate(recut.rects)]
    return "\n".join(lines + ["]}"]) + "\n"


def write_app_file(mod: Path, on: bool, update: UpdateFont | None = None) -> Path:
    """An Android build's APP_FILE, from its first language's core_common.arc (the font is the same in every language);
    removed when `on` is false (an earlier run's) or the build's font has no map (MH4G). Returns its path."""
    out = Path(mod) / APP_FILE
    arcs = sorted((Path(mod) / "romfs").glob("*/data/core_common.arc"))
    recut = recut_of(arcs[0].read_bytes(), update) if on and arcs else None
    if recut is None:
        out.unlink(missing_ok=True)
        return out
    out.write_text(app_file(recut), encoding="utf-8", newline="\n")
    return out


# ---- the picture ----------------------------------------------------------------------------------------------------

def _span(start: int, size: int, scale: float, limit: int) -> tuple[int, int]:
    """A cell's first pixel and pixel count along one side of a picture `scale` times the page, inside it."""
    first = min(limit, round(start * scale))
    return first, max(0, min(limit - first, round(size * scale)))


def recut_picture(source: bytes, recut: Recut, target: Path, upside_down: bool = False) -> Path:
    """Write at `target` the picture of the mod's page made from `source`, a PNG of the update's page (any size; stored
    upside down when `upside_down`, the copy then too): transparent but the mod's glyph cells, each copied from its
    cell in `source`. Read and written a row at a time; written beside `target` first, so a stopped write leaves no
    picture the emulator would load."""
    width, height, rows = png_rows(source)
    scale_x, scale_y = width / recut.width, height / recut.height
    plan: dict[int, list[tuple[int, int, int, int]]] = {}       # file row -> (source row, from x, to x, pixels)
    for from_x, from_y, to_x, to_y, cell_width, cell_height in recut.rects:
        source_left, pixels = _span(from_x, cell_width, scale_x, width)
        target_left, target_pixels = _span(to_x, cell_width, scale_x, width)
        source_top, lines = _span(from_y, cell_height, scale_y, height)
        target_top, target_lines = _span(to_y, cell_height, scale_y, height)
        pixels, lines = min(pixels, target_pixels), min(lines, target_lines)
        for line in range(lines):
            row_from, row_to = source_top + line, target_top + line
            if upside_down:
                row_from, row_to = height - 1 - row_from, height - 1 - row_to
            plan.setdefault(row_to, []).append((row_from, source_left, target_left, pixels))
    wanted = {row_from for parts in plan.values() for row_from, _, _, _ in parts}
    kept: dict[int, bytes] = {}
    if wanted:
        last = max(wanted)
        for number, row in enumerate(rows):
            if number in wanted:
                kept[number] = row
            if number == last:
                break
        if len(kept) != len(wanted):
            raise FontError("the picture ends before the rows its glyphs need")
    blank = bytes(width * 4)

    def made():
        for number in range(height):
            parts = plan.get(number)
            if not parts:
                yield blank
                continue
            row = bytearray(blank)
            for row_from, source_left, target_left, pixels in parts:
                row[target_left * 4:(target_left + pixels) * 4] = kept[row_from][source_left * 4:
                                                                                 (source_left + pixels) * 4]
            yield bytes(row)

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".tmp")
    with partial.open("wb") as file:
        write_png_rows(file, width, height, made())
    os.replace(partial, target)
    return target
