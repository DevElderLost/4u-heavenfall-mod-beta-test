"""The panes of the Caravan's counter in the Hall: the
game's own textures only, cut, tinted and stretched.

* The R panel: at the bottom right corner of the rank cards' board (ui409, core_lobby.arc of each language), at the
  height of the bottom row of cards, two hidden nulls drawn after the cards, one per view: the game's help plate (the
  caps and middle of `ui409_help`'s plates, cmn_win00) tinted and stretched, the R glyph (cmn_win00, as `ui409_key00`
  cuts its X) centred on it, and the other view's name in centred lines (copies of `ui409_m_help`). Each language's
  panel is as wide as its widest line; its null is its right edge's middle, so one place suits every language.
  caravan_hall.c places the null (`panel_place`: the game writes the cards' places itself, so single-screen mode's
  move of the layout reaches the panel but not the cards), shows one and writes its lines (a layout's own strings are
  not drawn). A language whose lines cannot show (its Menu #24 is not the string slot alone, or a line is wider than
  the urgent card leaves room for in its font) gets the panels without lines: R alone on the plate.
* R alone beside the game's X hint: a third hidden null, the last child of `ui409_help` (the hint the game shows with
  the Caravan's Low / High tab), with copies of the hint's own plate pieces as narrow as the R glyph needs, `gap`
  pixels right of the hint's plate at its height, the R where the hint has its X. caravan_hall.c shows it instead of
  the corner's panel while the tab is on the touch screen; as the hint's child it goes and shows with the hint.
* The ticket's mark: in each ticket group of ui411 (core_lobby.arc), a copy of each ticket shape (`ui411_gNN_0`, `_1`)
  cut to its lower half and tinted orange, right after its shape. The game binds ui411's panes by name hash, so the
  new sprites move nothing.
* The board's mark: in ui413 (the Hall towns' room archives v00a00, v05a01, v05a02 of each language; MH4G's stage
  archives), a copy of each sheet's numbered tab (`ui413_qbN_kami4`, a quarter turn and its texture upside down) cut
  to its lower half on the screen, tinted orange, right after the tab (under the sheet's number).

The copies keep their template's texture, rotation and turn; only the size, place, texture region and colour change.
"""

from __future__ import annotations

import json
import math
import struct
from collections.abc import Iterator, Mapping
from functools import partial
from pathlib import Path

from core.game.data.paths import CURATED_DIR
from core.game.files import game_layout
from core.game.files.arc import parse_arc, write_arc
from core.game.files.gui.lyt import LYT_TYPE_HASH, Layout as Lyt, Pane, PaneKind, parse_lyt
from core.interface.game_gui import geometry
from core.interface.hud.build import GameFiles
from core.interface.mod_settings.box_appearance import add_appearance_layout

SETTINGS_FILE = CURATED_DIR / "caravan_hall.json"
LOBBY_ARC = "core_lobby.arc"
COMMON_ARC = "core_common.arc"
MAP_ARCS = ("v00a00_map.arc", "v05a01_map.arc", "v05a02_map.arc")   # the Hall towns' rooms: ui413
CARDS, TICKETS_LAYOUT, BOARD = "ui409", "ui411", "ui413"
CARDS_GROUP = "ui409_ticket"            # the rank cards' group: the panels go last in it
BOARD_GROUP = "ui413_questboad"
BOARD_PATH = "lyt\\lobby\\ui413"      # the Quest Board's path in a stage list
VIEWS = ("caravan", "hall")             # the name a panel shows: the Caravan's (in the Hall's view), the Hall's
LINES = 3
TICKETS = 4
SHEETS = 4
LINE_CHARS = 15                         # caravan_hall.c LINE_CHARS, less its 0
# the game's panes the panel copies (ui409_help's): the plate's left cap, right cap (its texture mirrored) and middle,
# the key glyph and the help text
LEFT_CAP, RIGHT_CAP, MIDDLE, KEY, TEXT = "ui409_ita00", "ui409_ita01", "ui409_ita02", "ui409_key00", "ui409_m_help"
CAP_REGION = (161, 208, 14, 16)         # cmn_win00 pixels: the plate's cap and middle (ui409_ita00, _ita02)
MIDDLE_REGION = (170, 208, 2, 16)
R_REGION = (72, 0, 16, 16)              # cmn_win00 pixels: the R glyph (ui445_icon_R, ui041_R)
TEXTURE_SIZE = 256                      # cmn_win00_ID
CENTRED = 2                             # a text's lines centred in its box
ROTATION_AT = 0x48                      # a sprite record's rotation (lyt.py's record layout)
# caravan_hall.c MENU_FILE, SLOT_ALONE: the message the panel's lines are written with, core_common's Menu #24, the
# text renderer's string slot 0 alone in every language (Common #0 adds "z" B464)
MENU_STEM = "Menu"
SLOT_ALONE = 24
CARD = "ui409_join"                     # the join card: a hidden null of the cards' group (the Event card's pieces)
CARD_PIECES = ("ui409_Le_kamikage", "ui409_Le_kami", "ui409_Le_mark", "ui409_Le_kaeru_pin")
CARD_MARK = "ui409_Le_mark"             # the Event card's mark: smaller, above the lines
CARD_TEXT = "ui409_Le_moji"             # the Event card's text pane: the lines' template
CARD_LINES = 2
SLOTS = 4                               # caravan_hall.c JOIN_SLOTS: the bottom row's columns the card may take
SCREEN_X, SCREEN_Y = 160, 120           # a touch-screen pixel (x, y) is the layout point (160 - x, 120 - y)
LOBBY_MESSAGE = "msg\\lobby\\Lobby_{lang}"
HELP = "ui409_help"                     # the game's X hint (shown with the Caravan's Low / High tab and heading)
KEY_NULL = "ui409_caravan_r_key"        # R alone beside it


class CaravanLayoutError(ValueError):
    pass


def load_settings(curated: Mapping | None = None) -> dict:
    """curated/caravan_hall.json as {key: value}, checked."""
    raw = curated if curated is not None else json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    settings = {key: entry["value"] for key, entry in raw.items() if key != "description"}
    orange = settings.get("orange")
    if not (isinstance(orange, list) and len(orange) == 4 and all(isinstance(c, int) and 0 <= c <= 255
                                                                  for c in orange)):
        raise CaravanLayoutError("caravan_hall.json orange: four numbers from 0 to 255")
    names = settings.get("names", {})
    for view in VIEWS:
        for lang, lines in names.get(view, {}).items():
            if not (isinstance(lines, list) and 1 <= len(lines) <= LINES
                    and all(isinstance(line, str) and 0 < len(line) <= LINE_CHARS for line in lines)):
                raise CaravanLayoutError(f"caravan_hall.json names.{view}.{lang}: 1 to {LINES} lines of 1 to "
                                         f"{LINE_CHARS} characters")
        if "eng" not in names.get(view, {}):
            raise CaravanLayoutError(f"caravan_hall.json names.{view}: no English lines")
    card = settings.get("join_card", {})
    numbers = ("tab_column", "heading_shift", "message", "font", "min_font", "box", "line", "text_top")
    slots, corner, cursor = card.get("slots", ()), card.get("corner", ()), card.get("cursor", {})
    mark = card.get("mark", {})
    if not (len(slots) == SLOTS and all(len(slot) == 3 for slot in slots) and len(corner) == 4
            and 0.8 <= corner[3] <= 1.0 and all(isinstance(card.get(k), (int, float)) for k in numbers)
            and 0 <= card["tab_column"] < SLOTS and 0 < card["min_font"] <= card["font"]
            and cursor.get("scale", 0) > 0 and len(cursor.get("bright", ())) == 2 and len(card.get("hit", ())) == 2
            and len(mark.get("place", ())) == 2 and mark.get("scale", 0) > 0):
        raise CaravanLayoutError("caravan_hall.json join_card: slots (four x, y, degrees), corner (x, y, degrees, a "
                                 "scale from 0.8 to 1), tab_column (a slot), heading_shift, cursor (scale, bright: "
                                 "two), hit (width, height), mark (place, scale), message, font, min_font (at most "
                                 "font), box, line, text_top")
    if "eng" not in settings.get("join_names", {}):
        raise CaravanLayoutError("caravan_hall.json join_names: no English lines")
    return settings


def view_lines(settings: Mapping, view: str, lang: str) -> list[str]:
    """The lines of the panel `view` for `lang`'s files (MH4G: its chosen language)."""
    return list(game_layout.pick(settings["names"][view], lang))


# ---- names

def panel_null(view: str) -> str:
    return f"ui409_caravan_r_{view}"


def panel_line(view: str, k: int) -> str:
    return f"{panel_null(view)}_m{k}"


def ticket_shape(i: int, k: int) -> str:
    return f"ui411_g{i:02d}_{k}"


def ticket_copy(i: int, k: int) -> str:
    return f"{ticket_shape(i, k)}_caravan"


def sheet_tab(n: int) -> str:
    return f"ui413_qb{n}_kami4"


def sheet_copy(n: int) -> str:
    return f"{sheet_tab(n)}_caravan"


# ---- the panel

def panel_size(widths: list[int], settings: Mapping) -> tuple[int, int]:
    """(width, height) in pixels (at the layout's own scale) of a panel whose lines are `widths` pixels wide (none:
    R alone)."""
    p = settings["panel"]
    width = max(max(widths, default=0) + p["padding"], p["min_width"])
    return width, p["key"] + p["gap"] + p["line"] * len(widths) + p["bottom_pad"]


def panel_place(screen_width: int, settings: Mapping) -> tuple[float, float]:
    """The panels' null (their right edge's middle) in the cards' group, in layout units, on a screen `screen_width`
    pixels wide whose whole width the board covers (the touch screen, 320; single-screen mode's top screen at the
    game's 5:3, 400): `margin` in from its right edge, at the height of the bottom row of cards."""
    p = settings["panel"]
    return p["margin"] - screen_width / 2, geometry.SCREEN_SIZES["bottom"][1] / 2 - p["row"]


def _region(pixels: tuple[int, int, int, int]) -> tuple[float, float, float, float]:
    return tuple(v / TEXTURE_SIZE for v in pixels)


def _sprite(layout: Lyt, parent: Pane, template: str, name: str, at: tuple[float, float],
            size: tuple[float, float], region: tuple[int, int, int, int], colour) -> Pane:
    sprite = layout.insert_sprite(parent, layout.find(template), name, at, region=_region(region))
    sprite.size = size
    sprite.scale = (1.0, 1.0)
    if colour is not None:
        sprite.colors = [tuple(colour)] * 4
    return sprite


def add_panel(layout: Lyt, view: str, lines: list[str], widths: list[int], settings: Mapping) -> Pane:
    """The hidden null of the panel `view` with its plate, R glyph and lines, the last child of the cards' group: the
    null is the panel's right edge's middle, at its place on the touch screen."""
    p = settings["panel"]
    width, height = panel_size(widths, settings)
    group = layout.find(CARDS_GROUP)
    null = layout.insert_null(group, layout.plain_null(), panel_null(view),
                              panel_place(geometry.SCREEN_SIZES["bottom"][0], settings), visible=False)
    cap = p["cap"]

    def at(dx: float, dy: float) -> tuple[float, float]:       # pixels right and down of the panel's top-left corner
        return width - dx, height / 2 - dy

    plate = p["plate"]
    _sprite(layout, null, LEFT_CAP, f"{panel_null(view)}_ita00", at(0, 0), (cap, height), CAP_REGION, plate)
    _sprite(layout, null, MIDDLE, f"{panel_null(view)}_ita02", at(cap, 0), (width - 2 * cap, height), MIDDLE_REGION,
            plate)
    _sprite(layout, null, RIGHT_CAP, f"{panel_null(view)}_ita01", at(width - cap, 0), (cap, height), CAP_REGION,
            plate)
    _sprite(layout, null, KEY, f"{panel_null(view)}_key", at((width - p["key"]) / 2, p["key_top"]),
            (p["key"], p["key"]), R_REGION, None)
    template = layout.find(TEXT)
    box = width - p["padding"]
    for k, line in enumerate(lines):
        place = at(p["padding"] / 2, p["text_top"] + p["line"] * k)
        text = layout.insert_text(null, template, panel_line(view, k), place, (box, p["line"]), line)
        text.font_size = (p["font"], p["font"])
        text.text_align = CENTRED
        text.text_origin = 0
    return null


def patch_cards(raw: bytes, lang: str, font: bytes, settings: Mapping, slot: bool = True,
                card: tuple[list[str], int] | None = None) -> bytes:
    """`lang`'s ui409 with the two panels (each as wide as its lines at the panel's font size in `font`), R alone
    beside the X hint and the join card (`card`: its lines and their font size, `card_lines`). The panels have no
    lines (R alone on the plate) when their message cannot show them (`slot` False: its Menu #24 is not the string
    slot alone) or a line is wider than the urgent card leaves room for (`clear_width`)."""
    from core.interface.appearance_peek.appearance_peek import text_width     # (it imports the executable's blocks)
    layout = parse_lyt(raw)
    for view in VIEWS:
        lines = view_lines(settings, view, lang)
        widths = [text_width(font, line, settings["panel"]["font"]) for line in lines]
        if not slot or max(widths) > settings["clear_width"][view]:
            lines, widths = [], []
        add_panel(layout, view, lines, widths, settings)
    add_key(layout, settings)
    if card is not None:
        add_card(layout, *card, settings)
    return layout.to_bytes()


def help_boxes(layout: Lyt) -> dict[str, tuple[float, float, float, float]]:
    """Each sprite of the X hint (`ui409_help`, nulls under it included): its box in touch-screen pixels from the
    hint's null (x right, y down)."""
    cx, cy = geometry.screen_centre("bottom")
    boxes = {}

    def walk(pane: Pane, frame: geometry.Frame) -> None:
        for child in pane.children:
            if child.kind == PaneKind.NULL:
                walk(child, frame.child(child.position, child.scale))
            elif child.kind == PaneKind.SPRITE:
                corners = geometry.quad("bottom", frame, child.position, child.size, child.scale, 0.0, child.origin)
                boxes[child.name] = geometry.bounds((x - cx, y - cy) for x, y in corners)
    walk(layout.find(HELP), geometry.Frame())
    return boxes


def add_key(layout: Lyt, settings: Mapping) -> Pane:
    """R alone beside the game's X hint: a hidden null, the last child of `ui409_help`, `gap` pixels right of the
    hint's plate with its top and height, holding copies of the hint's plate pieces (their texture, region and
    colours) as wide as the R glyph and the hint's margins around its X need, and the R glyph where the hint has its
    X. The null is its plate's top left corner."""
    boxes = help_boxes(layout)
    left, top, right, bottom = geometry.union(boxes[name] for name in (LEFT_CAP, MIDDLE, RIGHT_CAP))
    key = boxes[KEY]
    cap = layout.find(LEFT_CAP).size[0]
    margin = key[0] - left
    width = max(2 * margin + key[2] - key[0], 2 * cap)
    null = layout.insert_null(layout.find(HELP), layout.plain_null(), KEY_NULL,
                              (-(right + settings["key_beside_help"]["gap"]), -top), visible=False)
    for template, dx, w in ((LEFT_CAP, 0, cap), (MIDDLE, cap, width - 2 * cap), (RIGHT_CAP, width - cap, cap)):
        piece = layout.insert_sprite(null, layout.find(template), f"{KEY_NULL}_{template[-5:]}", (-dx, 0.0))
        piece.size = (w, bottom - top)
    glyph = layout.insert_sprite(null, layout.find(KEY), f"{KEY_NULL}_key", (-margin, -(key[1] - top)),
                                 region=_region(R_REGION))
    glyph.size = (key[2] - key[0], key[3] - key[1])
    return null


# ---- the join card

def card_line(k: int) -> str:
    return f"{CARD}_m{k}"


def lobby_message(lobby_arc: bytes, lang: str, number: int) -> str | None:
    """Message `number` of `lang`'s Lobby message file in a core_lobby.arc, None if it is missing."""
    from core.game.files.text.lmd import LMD_TYPE_HASH, parse_lmd
    name = game_layout.entry(lang, LOBBY_MESSAGE.format(lang=lang))
    entry = next((e for e in parse_arc(lobby_arc).entries if e.type_hash == LMD_TYPE_HASH and e.name == name), None)
    if entry is None:
        return None
    lmd = parse_lmd(entry.data)
    return lmd.message(number) if number < lmd.message_count else None


def split_card_text(text: str, widths, settings: Mapping) -> list[str]:
    """`text` in CARD_LINES lines: at its own line break, else at the space or hyphen that leaves the widest line the
    narrowest (`widths(line)`: its pixels), else (no space: a word, or Japanese) between two characters likewise."""
    own = [part.strip() for part in text.replace("\r", "").split("\n") if part.strip()]
    if len(own) >= CARD_LINES:
        return own[:CARD_LINES - 1] + [" ".join(own[CARD_LINES - 1:])]
    text = " ".join(own)
    cuts = [i + 1 for i, c in enumerate(text) if c == "-" and i + 1 < len(text)]
    spaces = [i for i, c in enumerate(text) if c == " "]
    options = ([(text[:i].rstrip(), text[i:].lstrip()) for i in cuts]
               + [(text[:i], text[i + 1:]) for i in spaces])
    if not options:
        options = [(text[:i], text[i:]) for i in range(1, len(text))]
    if not options:
        return [text]
    return list(min(options, key=lambda pair: max(widths(pair[0]), widths(pair[1]))))


def card_lines(lobby_arc: bytes, font: bytes, lang: str, settings: Mapping) -> tuple[list[str], int]:
    """(the join card's lines, their font size) for `lang`'s files: the game's own message `message` of its Lobby file
    in CARD_LINES lines at the largest size from `font` down to `min_font` at which the widest fits the card's `box`
    (at the smallest it is the card's best); the English names when the file has no such message."""
    from core.interface.appearance_peek.appearance_peek import text_width
    card = settings["join_card"]
    text = lobby_message(lobby_arc, lang, card["message"]) or " ".join(settings["join_names"]["eng"])
    size = card["font"]
    while True:
        def wide(line: str, size: int = size) -> int:
            return text_width(font, line, size)
        lines = split_card_text(text, wide, settings)
        if max(wide(line) for line in lines) <= card["box"] or size <= card["min_font"]:
            return lines, size
        size -= 1


def card_texts(rom: GameFiles, curated: Mapping | None = None) -> dict[str, list[str]]:
    """Each language's join card lines as the game's files give them (`card_lines`; the executable's data)."""
    settings = load_settings(curated)
    return {lang: card_lines(rom.read(game_layout.lang_arc(lang, LOBBY_ARC)), font_of(rom, lang), lang, settings)[0]
            for lang in game_layout.languages()}


def slot_place(slot) -> tuple[float, float]:
    """The layout point (x to the left, y up) of a card slot given as touch-screen pixels (x, y, ...)."""
    return SCREEN_X - slot[0], SCREEN_Y - slot[1]


def add_card(layout: Lyt, lines: list[str], size: int, settings: Mapping) -> Pane:
    """The join card: a hidden null, the last child of the cards' group, holding copies of the Event card's shadow,
    paper, mark and frog pin as the Event card has them (no clear bar), the mark at `mark.place` and `mark.scale` above
    its lines (copies of the Event card's text pane at font size `size`, at the card's middle as that pane is, no
    wider than the `box`). caravan_hall.c writes
    the null's place, turn, scale and brightness as the game does its cards'; the file's place is the bottom row's
    right end."""
    card = settings["join_card"]
    group = layout.find(CARDS_GROUP)
    null = layout.insert_null(group, layout.plain_null(), CARD, slot_place(card["slots"][-1]), visible=False)
    mark = card["mark"]
    for name in CARD_PIECES:
        template = layout.find(name)
        place = tuple(mark["place"]) if name == CARD_MARK else template.position
        piece = layout.insert_sprite(null, template, card_piece(name), place)
        if name == CARD_MARK:
            piece.scale = (template.scale[0] * mark["scale"], template.scale[1] * mark["scale"])
    template = layout.find(CARD_TEXT)
    for k, line in enumerate(lines[:CARD_LINES]):
        # (at the card's middle with the Event card text's own origin, its top centre: the game starts a text at its
        # origin, and shows the Event card's centred on its card)
        place = (template.position[0], card["text_top"] - card["line"] * k)
        text = layout.insert_text(null, template, card_line(k), place, (card["box"], card["line"]), line)
        text.font_size = (size, size)
        text.text_align = CENTRED
        text.text_origin = template.text_origin
    return null


def card_piece(template: str) -> str:
    """The join card's copy of the Event card's piece `template`."""
    return f"{CARD}_{template.split('_', 2)[2]}"


# ---- the lower halves

def _rotation(pane: Pane) -> float:
    return struct.unpack_from("<f", pane.layout.data, pane.offset + ROTATION_AT)[0]


def _frame_scale(pane: Pane) -> tuple[float, float]:
    sx = sy = 1.0
    parent = pane.parent
    while parent is not None:
        if parent.kind == PaneKind.NULL:
            sx, sy = sx * parent.scale[0], sy * parent.scale[1]
        parent = parent.parent
    return sx, sy


def lower_half(pane: Pane) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float, float, float]]:
    """(position, size, texture region) of a copy of the sprite `pane` (same origin, rotation and texture turn) that
    covers the half of it lower on the screen and shows the same texels there."""
    width, height = pane.size
    scale_x, scale_y = pane.scale
    angle = 2 * math.pi * _rotation(pane) / geometry.ANGLE_UNITS
    cos, sin = math.cos(angle), math.sin(angle)
    along_s = abs(sin) > abs(cos)            # the quad's u side runs down the screen (a quarter turn)
    downward = (sin if along_s else cos) > 0
    low, high = (0.5, 1.0) if downward else (0.0, 0.5)
    fx, fy = geometry.origin_point(pane.origin)
    if along_s:
        anchor, size, span = (low + fx * (high - low), fy), (width / 2, height), ((low, high), (0.0, 1.0))
    else:
        anchor, size, span = (fx, low + fy * (high - low)), (width, height / 2), ((0.0, 1.0), (low, high))
    frame_x, frame_y = _frame_scale(pane)
    w, h = width * scale_x * frame_x, height * scale_y * frame_y   # on the screen, as geometry.quad sizes the box
    ds, dt = (anchor[0] - fx) * w, (anchor[1] - fy) * h
    dx, dy = ds * cos - dt * sin, ds * sin + dt * cos           # pixels, as geometry.quad turns the box
    x, y = pane.position
    position = (x - dx / frame_x, y - dy / frame_y)              # layout units grow left and up
    turn = geometry.texture_turn(pane.origin)
    corners = [geometry.turned(turn, s, t) for s in span[0] for t in span[1]]
    u, v, du, dv = pane.region
    a0, a1 = min(c[0] for c in corners), max(c[0] for c in corners)
    b0, b1 = min(c[1] for c in corners), max(c[1] for c in corners)
    return position, size, (u + a0 * du, v + b0 * dv, (a1 - a0) * du, (b1 - b0) * dv)


def add_half(layout: Lyt, template: str, name: str, colour) -> Pane:
    """A copy of the sprite `template` cut to its lower half on the screen, tinted `colour`, right after it, hidden
    until caravan_hall.c shows it."""
    pane = layout.find(template)
    position, size, region = lower_half(pane)
    copy = layout.insert_sprite(pane.parent, pane, name, position, region=region, behind=pane)
    copy.size = size
    copy.colors = [tuple(colour)] * 4
    copy.visible = False
    return copy


def patch_tickets(raw: bytes, settings: Mapping) -> bytes:
    """ui411 with the orange lower half of each ticket shape, after it in its ticket's group."""
    layout = parse_lyt(raw)
    for i in range(TICKETS):
        for k in (0, 1):
            add_half(layout, ticket_shape(i, k), ticket_copy(i, k), settings["orange"])
    return layout.to_bytes()


def patch_board(raw: bytes, settings: Mapping) -> bytes:
    """ui413 with the orange lower half of each sheet's numbered tab, after the tab."""
    layout = parse_lyt(raw)
    for n in range(1, SHEETS + 1):
        add_half(layout, sheet_tab(n), sheet_copy(n), settings["orange"])
    return layout.to_bytes()


# ---- the archives

def _patch_entry(raw: bytes, name: str, patch) -> bytes:
    arc = parse_arc(raw)
    entries = [e for e in arc.entries if e.type_hash == LYT_TYPE_HASH and e.name.endswith("\\" + name)]
    if len(entries) != 1:
        raise CaravanLayoutError(f"expected one {name} layout, found {len(entries)}")
    entries[0].data = patch(entries[0].data)
    return write_arc(arc)


def font_of(rom: GameFiles, lang: str) -> bytes:
    """The text font of `lang`'s core_common.arc (the game's: the panel's widths)."""
    from core.interface.appearance_peek.appearance_peek import font_of as common_font
    return common_font(rom.read(game_layout.lang_arc(lang, COMMON_ARC)), lang)


def slot_alone(common_arc: bytes) -> bool:
    """Whether a core_common.arc's Menu message SLOT_ALONE shows the text renderer's string slot 0 and nothing else
    (a number node 100, no text) in every Menu file the archive holds: the message caravan_hall.c writes the panel's
    lines with."""
    from core.game.files.text.lmd import END, LMD_TYPE_HASH, NUMBER, SLOT_NUMBER, TEXT, parse_lmd
    menus = [e for e in parse_arc(common_arc).entries if e.type_hash == LMD_TYPE_HASH
             and e.name.rsplit("\\", 1)[-1].rsplit("_", 1)[0] == MENU_STEM]

    def alone(lmd) -> bool:
        if SLOT_ALONE >= lmd.message_count:
            return False
        node, shown, strings = lmd.labels[SLOT_ALONE][1] & 0x3FFFFF, [], lmd.strings
        while node < len(lmd.nodes) and lmd.nodes[node][0] != END:
            kind, value = lmd.nodes[node][:2]
            if kind != TEXT or strings[value]:
                shown.append((kind, value))
            node += 1
        return shown == [(NUMBER, SLOT_NUMBER)]

    return bool(menus) and all(alone(parse_lmd(e.data)) for e in menus)


def caravan_files(rom: GameFiles, files: Mapping[str, bytes] | None = None,
                  curated: Mapping | None = None) -> Iterator[tuple[str, bytes]]:
    """(RomFS path, new ARC) of every language's core_lobby.arc (the panels in ui409, the ticket marks in ui411, and the
    Quest Board's ui413 for the villages' stage lists: `BOARD_PATH`) and of the Hall towns' room archives (the board's
    marks in ui413). An ARC already in `files` is patched as it is; the others start from the game's (`rom`)."""
    files = files or {}
    settings = load_settings(curated)
    for lang in game_layout.languages():
        slot = slot_alone(rom.read(game_layout.lang_arc(lang, COMMON_ARC)))
        path = game_layout.lang_arc(lang, LOBBY_ARC)
        font = font_of(rom, lang)
        lobby = files.get(path) or rom.read(path)
        data = _patch_entry(lobby, CARDS, partial(patch_cards, lang=lang, font=font, settings=settings, slot=slot,
                                                  card=card_lines(lobby, font, lang, settings)))
        data = _patch_entry(data, TICKETS_LAYOUT, lambda raw: patch_tickets(raw, settings))
        rooms = {}
        for name in MAP_ARCS:
            room_path = game_layout.lang_arc(lang, name)
            rooms[room_path] = _patch_entry(files.get(room_path) or rom.read(room_path), BOARD,
                                            lambda raw: patch_board(raw, settings))
        # the board with its marks, in the lobby's ARC: a village's list names it, and an archive whose entry's path is
        # registered already only takes a reference to the first (the Hall towns' rooms take this copy too)
        yield path, add_appearance_layout(data, rooms[game_layout.lang_arc(lang, MAP_ARCS[0])], lang, BOARD_PATH)
        yield from rooms.items()


def caravan_paths(mod_dir: Path) -> list[Path]:
    """Every file the panel and the marks can leave in a mod folder."""
    return [Path(mod_dir) / "romfs" / path for name in (LOBBY_ARC, *MAP_ARCS) for path in game_layout.lang_arcs(name)]


def remove_caravan_files(mod_dir: Path) -> None:
    for path in caravan_paths(mod_dir):
        path.unlink(missing_ok=True)
