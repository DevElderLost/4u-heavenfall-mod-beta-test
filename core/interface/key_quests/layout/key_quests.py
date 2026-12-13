"""The quest list's key quest marks: a star the game already has, red or green.

The quest list (layout `ui409`, in core_lobby.arc, one per language) has eight rows. Each row has a null,
`ui409_list_<n>_clear`, holding the orange "cleared" stamp that FUN_00a774f8 shows for a cleared quest, and a sprite,
`ui409_list<n>_fukidasi`, the request bubble it shows for a quest an NPC asked for. This module adds to each row two
nulls (hidden when the layout loads), each with one sprite, a copy of `ui409_L1_hosi`, the star behind the rank
numbers of the list's left tabs (same texture, boad001_GSM_NOMIP, and UVs; no texture edited and nothing drawn):

* `ui409_list_<n>_key`: the star tinted the cleared stamp's red (its corners keep the star's own shading): a quest
  the rank's urgent quest needs;
* `ui409_list_<n>_unlock`: the star in its own green: a quest whose clearing opens other quests.

Both sit where the game draws the bubble, whose left edge they keep, and the bubble moves right by what the star takes,
over the row's striped end as the cleared stamp is drawn, so the bubble and a star never overlap and nothing moves
nearer the quest's title than the game's own bubble (each layout's own panes say where: MH4G's ui409 places its rows
otherwise; the bubble's right edge stays inside the row's paper). The executable patch
(interface/key_quests/executable/key_quests.py) shows one of them for a listed quest not yet cleared. Only the layout
changes, so every ARC of an earlier step (the HUD size, the icons) is patched as it is.
"""

from collections.abc import Iterator, Mapping
from pathlib import Path

from core.game.files import game_layout
from core.game.files.arc import parse_arc, write_arc
from core.game.files.gui.lyt import LYT_TYPE_HASH, Layout, Pane, name_hash, parse_lyt
from core.interface.game_gui import geometry
from core.interface.hud.build import GameFiles

ARC = "core_lobby.arc"
LAYOUT = "ui409"
ROWS = 8
STAR = "ui409_L1_hosi"          # the existing sprite shown as the mark (rank tab star: tex boad001_GSM_NOMIP)
STAMP_RED = "ui409_l1_clear_fusenkami"     # the cleared stamp's red paper: the colour of the red star
STAR_SIZE = (14.0, 14.0)        # on the screen: the null's scale is 1
KINDS = ("key", "unlock")       # red: the urgent quest needs it; green: it opens other quests
SCREEN = "bottom"               # the quest list's screen (any: only differences of x are used)
GAP = 1.0                       # pixels between the star and the bubble


def clear_null(row: int) -> str:
    """The cleared stamp's null of row `row` (1-8), as the game names it (row 7 has an odd suffix)."""
    return "ui409_list_7_clear_000" if row == 7 else f"ui409_list_{row}_clear"


def bubble(row: int) -> str:
    """The request bubble of row `row` (1-8)."""
    return f"ui409_list{row}_fukidasi"


def paper(row: int) -> str:
    """The right half of row `row`'s paper strip: its right edge is the row's end."""
    return f"ui409_list{row}_kami2"


def mark_null(row: int, kind: str) -> str:
    return f"ui409_list_{row}_{kind}"


def key_null(row: int) -> str:
    return mark_null(row, "key")


def clear_hashes() -> tuple[int, ...]:
    """The game's table of the rows' cleared stamps (0xED9ED0): their name hashes."""
    return tuple(name_hash(clear_null(row)) for row in range(1, ROWS + 1))


def mark_hashes() -> tuple[int, ...]:
    """The name hashes of the new nulls (block key_mark_hashes): the eight rows' red ones, then their green ones."""
    return tuple(name_hash(mark_null(row, kind)) for kind in KINDS for row in range(1, ROWS + 1))


def _span(pane: Pane) -> tuple[float, float]:
    """A sprite's left and right edge in screen pixels, under its parent (whose frame is the same for its siblings)."""
    corners = geometry.quad(SCREEN, geometry.Frame(), pane.position, pane.size, pane.scale, 0.0, pane.origin)
    xs = [x for x, _ in corners]
    return min(xs), max(xs)


def places(layout: Layout, row: int) -> tuple[float, float]:
    """(the stars' x, the request bubble's new x) of row `row`, in layout units under the row's null: the star's left
    edge at the bubble's, the bubble GAP pixels right of the star. Refused when the moved bubble leaves the row's
    paper."""
    pane = layout.find(bubble(row))
    left, right = _span(pane)
    move = STAR_SIZE[0] + GAP
    end = _span(layout.find(paper(row)))[1]
    if right + move > end:
        raise ValueError(f"row {row}: the bubble moved right by {move:g} pixels would end {right + move - end:g} "
                         "pixels past the row's paper")
    star = geometry.to_layout(SCREEN, left + STAR_SIZE[0] / 2, 0.0)[0]
    return star, pane.position[0] - move


def red_colors(star: Pane, stamp: Pane) -> list[tuple[int, int, int, int]]:
    """The star's corner colours moved to the stamp's red: each channel times the stamp's over the star's first corner,
    so the star's shaded corner stays darker."""
    base, red = star.colors[0], stamp.colors[0]
    return [tuple(min(255, round(c * r / b)) if b else r for c, r, b in zip(corner[:3], red[:3], base[:3]))
            + (corner[3],) for corner in star.colors]


def patch_layout(raw: bytes) -> bytes:
    """The ui409 layout with each row's two hidden stars (`ui409_list_<n>_key` red, `ui409_list_<n>_unlock` green),
    beside the cleared stamp in the tree and where the request bubble was on the screen, the bubble moved right of
    them."""
    layout = parse_lyt(raw)
    star = layout.find(STAR)
    colors = {"key": red_colors(star, layout.find(STAMP_RED)), "unlock": list(star.colors)}
    for row in range(1, ROWS + 1):
        stamp = layout.find(clear_null(row))
        star_at, bubble_at = places(layout, row)
        pane = layout.find(bubble(row))
        pane.position = (bubble_at, pane.position[1])
        place = (star_at, stamp.position[1])
        behind = stamp
        for kind in KINDS:
            null = layout.insert_null(stamp.parent, stamp, mark_null(row, kind), place, visible=False, behind=behind)
            null.scale = (1.0, 1.0)
            sprite = layout.insert_sprite(null, star, f"{mark_null(row, kind)}_star", (0.0, 0.0))
            sprite.size = STAR_SIZE
            sprite.colors = colors[kind]
            behind = null
    return layout.to_bytes()


def patch_arc(raw: bytes) -> bytes:
    """core_lobby.arc with the rows' stars in its quest list layout."""
    arc = parse_arc(raw)
    entries = [e for e in arc.entries if e.type_hash == LYT_TYPE_HASH and e.name.endswith("\\" + LAYOUT)]
    if len(entries) != 1:
        raise ValueError(f"expected one {LAYOUT} layout in {ARC}, found {len(entries)}")
    entries[0].data = patch_layout(entries[0].data)
    return write_arc(arc)


def key_files(rom: GameFiles, files: Mapping[str, bytes] | None = None) -> Iterator[tuple[str, bytes]]:
    """(RomFS path, new ARC) of core_lobby.arc for every language. An ARC already in `files` is patched as it is; the
    others start from the base game's (`rom`)."""
    files = files or {}
    for lang in game_layout.languages():
        path = game_layout.lang_arc(lang, ARC)
        yield path, patch_arc(files.get(path) or rom.read(path))


def key_paths(mod_dir: Path) -> list[Path]:
    """Every file the marks can leave in a mod folder."""
    return [Path(mod_dir) / "romfs" / path for path in game_layout.lang_arcs(ARC)]


def remove_key_files(mod_dir: Path) -> None:
    for path in key_paths(mod_dir):
        path.unlink(missing_ok=True)
