"""The forge-style screens' panes in the facility menu's layout (lyt\\lobby\\ui401, in core_lobby.arc).

Six root groups go into ui401, copies of the sprites and text panes of the forge's own layouts: ui402's materials frame
and ui034's model panel on the left, ui407's list on the right, with a row of filters over the list, its rows and
buttons, its cursor, and a key bar under it; the last group is START's camera cue, with ui006's key. The game creates
the groups hidden with the layout and no binder names them; the screens' code (layered_forge.c) finds them by the hash
of their names, shows and hides them, and moves their panes. Sprites sit directly in their group: a null per row or
button would cost the GUI's null pool, and a text pane costs one already. Every rectangle, font, colour and icon is
curated (layered_looks.json, `forge_screen`); `forge_screen_data` turns them into what the code reads (struct
forge_screen in layered.h), in the block layered_data.
"""

import struct
from collections.abc import Mapping

from core.game.files import game_layout
from core.equipment.layered.looks import STATE_WEAPONS, load_curated
from core.equipment.layered.box_row import box_row_data, sets_data, sets_list_fit
from core.game.files.arc import ArcEntry, parse_arc, write_arc
from core.game.files.gui.lyt import LYT_TYPE_HASH, Layout, Pane, name_hash, parse_lyt
from core.game.files.gui.tex import TEX_TYPE_HASH

# Screen pixels from the top left corner -> layout units: x grows to the left, y upwards, from the screen's centre.
HALF_WIDTH, HALF_HEIGHT = 200, 120

GROUP_LEFT, GROUP_RIGHT, GROUP_ROWS, GROUP_KEYS, GROUP_CURSOR, GROUP_CUE = (
    "ui401_fg_left", "ui401_fg_right", "ui401_fg_rows", "ui401_fg_keys", "ui401_fg_cursor", "ui401_fg_cue")
GROUPS = (GROUP_LEFT, GROUP_RIGHT, GROUP_ROWS, GROUP_KEYS, GROUP_CURSOR, GROUP_CUE)
GROUP_DYE = "ui401_fg_dye"           # the colour window of the Armor screen (SELECT), over the list
GROUP_TEMPLATE = "ui401_koumoku00"   # any of ui401's root groups: the record the new ones copy

# The layouts the panes copy, in the language's ARCs.
FORGE_LAYOUT = "ui407"               # the list, in core_lobby
MATERIALS_LAYOUT = "ui402"           # the materials' frame, in core_lobby
FRAME_LAYOUT = "lyt\\common\\ui034"  # the model's panel, the key bar and the L and R keys, in core_common
KEY_LAYOUT = "lyt\\common\\ui006"    # the game's key hints: the START key, in core_common
MONEY_LAYOUT = "lyt\\common\\ui024"  # the money window and its second box, in core_common
PIGMENT_LAYOUT = "lyt\\lobby\\ui415"  # the item box's Armor Pigment (and the hunter's colours), in core_title
SETS_SCENE, SETS_MODEL_FRAME = "layered sets", "model frame"    # single_screen.json's frames of the sets' preview

MAX_ROWS = 9
ROW_BUTTONS = (6, 6, 6, 6, 6, 1, 1, 1, 1)   # the buttons each row has panes for: the armor's on the first five rows
BUTTON_PANES = sum(ROW_BUTTONS)
assert len(ROW_BUTTONS) == MAX_ROWS
NAME_ROOM = 32                       # characters of a row's name a text pane holds
FILTER_ROOM = 16
FILTER_VALUES = (4, 3)               # the words of the rank row (low, high, G, All) and of the game row (layered.h)
HINT_ROOM = 64                       # the key bar's line: a search's ("Search: <its first shown_chars>..  ...")
COUNT_ROOM = 8                       # "999/999" and a NUL: layered_ui.counter_text
CUE_ROOM = 14                        # characters of the cue's word: the game's "Camera" and "Show Menu"

# Sprites by group: pane -> (layout, template). The rectangle of each is the curated table's.
LEFT_SPRITES = {"fg_side0": (MATERIALS_LAYOUT, "ui402_waku10_00"), "fg_side1": (MATERIALS_LAYOUT, "ui402_waku10_01"),
                "fg_naka": (MATERIALS_LAYOUT, "ui402_naka10"), "fg_model": (FRAME_LAYOUT, "ui034_ita20")}
RIGHT_SPRITES = {"fg_waku0": (FORGE_LAYOUT, "ui407_waku00_00"), "fg_waku1": (FORGE_LAYOUT, "ui407_waku00_01"),
                 "fg_waku2": (FORGE_LAYOUT, "ui407_waku00_02"), "fg_waku3": (FORGE_LAYOUT, "ui407_waku00_03"),
                 "fg_naka0": (FORGE_LAYOUT, "ui407_naka00"),
                 "fg_bar0_0": (FORGE_LAYOUT, "ui407_waku00_21"), "fg_bar0_1": (FORGE_LAYOUT, "ui407_waku00_20"),
                 "fg_bar1_0": (FORGE_LAYOUT, "ui407_waku00_21"), "fg_bar1_1": (FORGE_LAYOUT, "ui407_waku00_20")}
# The keys on the filter rows: R on the rank row (L opens the colour window), X (the cell of ui006's own key) on the
# game row.
KEY_SPRITES = {"fg_R": (FRAME_LAYOUT, "ui034_R"), "fg_X": (KEY_LAYOUT, "ui006_key10")}
ROW_PIECES = ("ui407_list00_00", "ui407_list00_20", "ui407_list00_01")
CURSOR_ROW = ("ui407_cursor02_00", "ui407_cursor02_02", "ui407_cursor02_01")
CURSOR_BUTTON = ("ui407_cursor02_10", "ui407_cursor02_11")
SELECTED = "ui407_waku20_01"
PLATE = "ui407_shita00_00"
ICON_HOLDER = "ui407_icon_s00"       # a null of ui407 whose unnamed sprites are the list's item icons
NAME_TEXT = "ui407_m_00_00"
# The game's materials box: ui402's panes the code moves on a screen and puts back on leaving (layered_forge.c).
BOX_GROUPS = ("ui402_hituyo00", "ui402_item10", "ui402_item11", "ui402_item12", "ui402_item13")
BOX_FRAME = ("ui402_waku10_00", "ui402_waku10_01", "ui402_naka10", "ui402_ita10")
BOX_LINES = ("ui402_line10_00", "ui402_line10_01", "ui402_line10_02", "ui402_line10_03", "ui402_line10_04")
BOX_TITLE = ("ui402_m_title10", "ui402_m_title11")
BOX_ROWS = (("ui402_item_s10", "ui402_box02", "ui402_m_10_00", "ui402_m_suji10_00"),
            ("ui402_item_s11", "ui402_box03", "ui402_m_11_00", "ui402_m_suji11_00"),
            ("ui402_item_s12", "ui402_box04", "ui402_m_12_00", "ui402_m_suji12_00"))   # the price's row
KEY_BAR = "ui034_waku22_00"
KEY_TEXT = "ui034_m_90"
CUE_KEY = "ui006_key13"              # the START key of the game's "START Camera" hint
CUE_PANES = ("fg_start_bar", "fg_start", "fg_m_start")   # the plate, the key, the word
SHEET = "cmn_icon_GSM_NOMIP"         # the common icon sheet the icons are cells of
# The try-on mark is the red eye of the status sheet (the monsters' "has discovered you"): a sprite of its own per
# button, a copy of a pane that draws a cell of that texture, with the region of the sheet curated (`icons.try_on`).
EYE_TEXTURE = "lyt\\quest\\texture\\qst_icon_BM_MQ_NOMIP"
EYE_TEMPLATE = "ui034_sprite_001"    # a pane of ui034 on EYE_TEXTURE
EYE_SHEET = (128, 256)               # that texture's size, to turn texels into the region's fractions
# MH4G 1.2 keeps the status sheet in core_quest.arc alone (the same texture), which the town has not loaded, and its
# Japanese ui034 has no pane on it: the template is then a pane of core_quest's ui204, and the Smithy's archive
# carries the sheet before its ui401 (with_title_textures).
QUEST_LAYOUT = "lyt\\quest\\ui204"   # the quest's monster icon, in core_quest
QUEST_EYE = "ui204_boss00"           # a sprite of ui204 on EYE_TEXTURE
TRY_ON_WHAT = "p"

COLOUR_KEYS = ("model", "filter_chosen", "filter", "grey", "bought", "not_bought", "key_bar", "mark", "plate",
               "disabled_plate", "disabled_icon", "not_owned_icon")

# The colour window (layered_forge.c, "the colour window"): the game's own pieces of the item box's Armor Pigment.
SWATCH = "ui415_color_001"           # a colour button's square, which the game tints with the colour
SCALE_FRAME, SCALE, SCALE_POINT = "ui415_waku", "ui415_colorscale", "ui415_colorscale_cursor"
TARGETS = 6                          # the whole set, then the armor row's five pieces (layered.h DYE_TARGETS)
CHIPS = 12                           # the palette's colours (FUN_00c0e3c8)
KEY_SHEET = (256, 256)               # cmn_win00_ID, the START key's texture: its texels as the region's fractions
COLOR_PANES = ("fg_color_bar", "fg_color_L", "fg_m_color")    # L's cue on the Armor list: the plate, the key, "Color"
COLOR_KEY = "ui034_L"                # the game's L key (the model frame's)

# The "owned only" plate over the rank row (layered_forge.c, "the owned plate"): the plate's two pieces (in the list's
# group, under the cursor), the chosen value's box, the ZL key's three pieces, the cursor's two pieces, the word and the
# key's letters. The first OWNED_SPRITES are the sprites, in the order of struct fg_owned's rectangles.
OWNED_PANES = ("fg_own_a", "fg_own_b", "fg_own_sel", "fg_own_key", "fg_cur_o0", "fg_cur_o1", "fg_m_own", "fg_m_zl")
OWNED_SPRITES = 6
OWNED_BAR = ("fg_bar0_0", "fg_bar0_1")                       # the rank row's bar pieces the plate is cut from
OWNED_CURSOR = ("fg_r_0", "fg_r_2")                          # the row cursor's end pieces its cursor is cut from


def dye_pane_names() -> list[str]:
    """The colour window's panes the code moves, in the order of layered.h's DH_* indices (all in GROUP_DYE but
    SELECT's cue, in GROUP_CUE): each target's plate, icon and swatch, the title, the chips, Default's plate and word,
    the scale's frame, scale and point, the cursor's two halves, L and R, then L's cue on the list."""
    names = [f"fg_dye_t{target}_{what}" for target in range(TARGETS) for what in ("ita", "ico", "sw")]
    names += ["fg_m_dye_title", *(f"fg_dye_c{chip}" for chip in range(CHIPS)), "fg_dye_def", "fg_m_dye_def"]
    names += ["fg_dye_waku", "fg_dye_scale", "fg_dye_point", "fg_dye_cur0", "fg_dye_cur1", "fg_dye_L", "fg_dye_R"]
    return names + list(COLOR_PANES)


def row_pane(row: int, piece: int) -> str:
    return f"fg_r{row}_{piece}"


def name_pane(row: int) -> str:
    return f"fg_m{row}"


def button_pane(row: int, button: int, what: str) -> str:
    return f"fg_b{row}_{button}_{what}"


def filter_pane(row: int, value: int) -> str:
    return f"fg_m_f{row}_{value}"


def cursor_panes() -> tuple[str, ...]:
    return ("fg_cur_00", "fg_cur_02", "fg_cur_01", "fg_cur_10", "fg_cur_11")


def to_layout(x: float, y: float) -> tuple[float, float]:
    """Layout units of the screen pixel (x, y)."""
    return float(HALF_WIDTH - x), float(HALF_HEIGHT - y)


def forge_settings(curated: Mapping | None = None) -> Mapping:
    """The curated `forge_screen`."""
    return (curated or load_curated())["forge_screen"]


def _drawn_colours(template: Pane) -> list[tuple[int, ...]]:
    """A sprite's corners as the game draws them: its own times the colours of the nulls above it, which a copy placed
    directly in a group no longer has above it."""
    colours = list(template.colors)
    parent = template.parent
    while parent is not None:
        if parent.tint is not None:
            colours = [tuple(c * t // 255 for c, t in zip(corner, parent.tint)) for corner in colours]
        parent = parent.parent
    return colours


class PaneBuilder:
    """Adds panes to one layout. A template comes from another layout of the language, so each copy takes the index of
    the same texture in ui401's table."""

    def __init__(self, layout: Layout, sources: Mapping[str, Layout]):
        self.layout = layout
        self.sources = sources

    def template(self, source: str, name: str) -> Pane:
        return self.sources[source].find(name)

    def _texture(self, template: Pane) -> int | None:
        index = template.texture
        textures = template.layout.textures
        return self.layout.add_texture(textures[index]) if index is not None and index < len(textures) else None

    def sprite(self, group: str, template: Pane, name: str, rect, colour=None, region=None) -> None:
        texture = self._texture(template)          # first: adding a texture makes earlier panes stale
        colours = _drawn_colours(template)
        pane = self.layout.insert_sprite(self.layout.find(group), template, name, to_layout(rect[0], rect[1]),
                                         region=region, texture=texture)
        pane.size = (float(rect[2]), float(rect[3]))
        pane.origin = template.origin & 0x100      # placed by its top left corner, keeping a mirrored piece mirrored
        pane.scale = (1.0, 1.0)
        pane.visible = True
        pane.colors = colours if colour is None else [(*colour, *(255,) * (4 - len(colour)))] * 4

    def text(self, group: str, template: Pane, name: str, rect, room: int, font: float,
             align: int | None = None, colour=(230, 230, 230)) -> None:
        pane = self.layout.insert_text(self.layout.find(group), template, name, to_layout(rect[0], rect[1]),
                                       (float(rect[2]), float(rect[3])), " " * room)
        pane.font_size = (float(font), float(font))
        pane.colors = [(*colour, 255)] * 3 + [pane.colors[3]]
        if align is not None:
            pane.text_align = align
        pane.text_origin = 0


def eye_template(sources: Mapping[str, Layout]) -> Pane:
    """The try-on mark's template: ui034's pane on the status sheet, else ui204's, which forge_sources takes from
    core_quest.arc when the game's core_common holds no sheet (MH4G: its Japanese ui034 has no such pane, Klark231's
    has it on a dummy texture)."""
    frame = sources[FRAME_LAYOUT]
    try:
        pane = frame.find(EYE_TEMPLATE)
    except KeyError:
        pane = None
    if pane is not None and pane.texture is not None and pane.texture < len(frame.textures) \
            and frame.textures[pane.texture] == EYE_TEXTURE:
        return pane
    return sources[QUEST_LAYOUT].find(QUEST_EYE)


def eye_region(screen: Mapping) -> tuple[float, float, float, float]:
    """The red eye's region of the status sheet, as the layout holds one: u, v, width, height, in fractions."""
    x, y, width, height = screen["icons"]["try_on"]["texels"]
    return x / EYE_SHEET[0], y / EYE_SHEET[1], width / EYE_SHEET[0], height / EYE_SHEET[1]


def _row_rect(screen: Mapping, row: int, kind: str = "armor") -> tuple[int, int]:
    rows = screen["rows"][kind]
    return rows["first_y"] + row * rows["pitch"], rows["pitch"]


def add_forge_panes(data: bytes, sources: Mapping[str, Layout], curated: Mapping | None = None) -> bytes:
    """A ui401 layout with the forge-style screens' groups (unchanged if it has them). `sources`: the language's layouts
    the panes copy (FORGE_LAYOUT, MATERIALS_LAYOUT, FRAME_LAYOUT, KEY_LAYOUT)."""
    layout = parse_lyt(data)
    if any(pane.name == GROUP_LEFT for pane in layout.panes):
        return bytes(data)
    screen = forge_settings(curated)
    panes, colours = screen["panes"], screen["colours"]
    build = PaneBuilder(layout, sources)
    template = layout.find(GROUP_TEMPLATE)
    for name in GROUPS:
        layout.insert_group(template, name)
        template = layout.find(GROUP_TEMPLATE)

    for name, (source, piece) in LEFT_SPRITES.items():
        colour = colours["model"] if name == "fg_model" else None
        build.sprite(GROUP_LEFT, build.template(source, piece), name, panes[name], colour)
    for name, (source, piece) in RIGHT_SPRITES.items():
        build.sprite(GROUP_RIGHT, build.template(source, piece), name, panes[name])

    # Behind the cursor's bar: the rows' backgrounds, with the frame.
    for row in range(MAX_ROWS):
        y, height = _row_rect(screen, row % screen["rows"]["armor"]["count"])
        for piece, name in enumerate(ROW_PIECES):
            rect = panes[f"fg_r_{piece}"]
            build.sprite(GROUP_RIGHT, build.template(FORGE_LAYOUT, name), row_pane(row, piece),
                         (rect[0], y, rect[2], height))

    # In front of it, back to front: the keys of the rank row, the chosen values, the buttons, the words.
    for name, (source, piece) in KEY_SPRITES.items():
        build.sprite(GROUP_ROWS, build.template(source, piece), name, panes[name])
    chosen = build.template(FORGE_LAYOUT, SELECTED)
    for row in range(2):
        rect = panes[filter_pane(row, 0)]
        build.sprite(GROUP_ROWS, chosen, f"fg_sel{row}", (rect[0], rect[1], rect[2], panes["fg_sel"][3]))
    plate = build.template(FORGE_LAYOUT, PLATE)
    icon = build.template(FORGE_LAYOUT, ICON_HOLDER).children[0]
    button = screen["button"]
    eye, region = eye_template(sources), eye_region(screen)
    for row, count in enumerate(ROW_BUTTONS):
        y, _ = _row_rect(screen, row % screen["rows"]["armor"]["count"])
        for k in range(count):
            x = screen["rows"]["armor"]["buttons"]["x"] + k * screen["rows"]["armor"]["buttons"]["pitch"]
            build.sprite(GROUP_ROWS, plate, button_pane(row, k, "ita"), (x, y, *button["plate"]))
            for what, spot in (("ico", button["icon"]), ("e", button["mark"])):
                build.sprite(GROUP_ROWS, icon, button_pane(row, k, what), (x + spot[0], y + spot[1], spot[2], spot[3]))
            spot = button["try_on"]       # in front of the icon and the E, in the cell's own colours
            build.sprite(GROUP_ROWS, eye, button_pane(row, k, TRY_ON_WHAT),
                         (x + spot[0], y + spot[1], spot[2], spot[3]), (255, 255, 255), region)
    words = build.template(FORGE_LAYOUT, NAME_TEXT)
    font = screen["fonts"]
    for row in range(2):
        for value in range(FILTER_VALUES[row]):
            name = filter_pane(row, value)
            build.text(GROUP_ROWS, words, name, panes[name], FILTER_ROOM, font["filter"], align=0)  # centred in its box
    name_rect = screen["rows"]["armor"]["name"]
    for row in range(MAX_ROWS):
        y, _ = _row_rect(screen, row % screen["rows"]["armor"]["count"])
        build.text(GROUP_ROWS, words, name_pane(row), (name_rect[0], y + name_rect[1], name_rect[2], name_rect[3]),
                   NAME_ROOM, font["name"])

    # The key bar, its words over it.
    build.sprite(GROUP_KEYS, build.template(FRAME_LAYOUT, KEY_BAR), "fg_keybar", panes["fg_keybar"],
                 colours["key_bar"])
    keys = build.template(FRAME_LAYOUT, KEY_TEXT)
    build.text(GROUP_KEYS, keys, "fg_m_hint", panes["fg_m_hint"], HINT_ROOM, font["key_bar"])
    build.text(GROUP_KEYS, keys, "fg_m_count", panes["fg_m_count"], COUNT_ROOM, font["key_bar"])

    # The cursor: the row's bar, and over the buttons (the top group) the button's bracket.
    y, height = _row_rect(screen, 0)
    for name, piece, rect in zip(cursor_panes()[:3], CURSOR_ROW, [panes[f"fg_r_{i}"] for i in range(3)]):
        build.sprite(GROUP_CURSOR, build.template(FORGE_LAYOUT, piece), name, (rect[0], y, rect[2], height),
                     colours["cursor_bar"])
    first, second, width, tall = button["bracket"]
    x = screen["rows"]["armor"]["buttons"]["x"]
    for name, piece, spot in zip(cursor_panes()[3:], CURSOR_BUTTON, (first, second)):
        build.sprite(GROUP_KEYS, build.template(FORGE_LAYOUT, piece), name,
                     (x + spot[0], y + spot[1], width, tall))

    # START's cue: a plate like the key bar's, the game's key on it and its word; the code moves them with the mode.
    cue = screen["cue"]["list"]
    build.sprite(GROUP_CUE, build.template(FRAME_LAYOUT, KEY_BAR), CUE_PANES[0], cue[CUE_PANES[0]], colours["key_bar"])
    build.sprite(GROUP_CUE, build.template(KEY_LAYOUT, CUE_KEY), CUE_PANES[1], cue[CUE_PANES[1]])
    build.text(GROUP_CUE, keys, CUE_PANES[2], cue[CUE_PANES[2]], CUE_ROOM, font["hint"])
    _add_color_cue(build, screen, keys)
    _add_dye_window(build, screen, words, layout)
    _add_owned_plate(build, screen, words, keys)
    return layout.to_bytes()


def owned_key_pieces(screen: Mapping) -> list[tuple[int, ...]]:
    """The ZL key's rectangle on the screen (the game has no picture of it: its blank white key, with the letters
    over it)."""
    return [tuple(screen["owned"]["key"])]


def _owned_key_region(screen: Mapping) -> tuple[float, float, float, float]:
    """The game's blank white key in the key sheet (cmn_win00_ID, `key_cell` in texels), as a region."""
    x, y, width, height = screen["owned"]["key_cell"]
    return x / KEY_SHEET[0], y / KEY_SHEET[1], width / KEY_SHEET[0], height / KEY_SHEET[1]


def _cut(template: Pane, drawn_width: int, piece_width: int, from_end: bool) -> tuple[float, float, float, float]:
    """The region of the first (or last) `piece_width` texels of a piece drawn 1:1 over `drawn_width`; a piece drawn
    mirrored (the cursor's right end) keeps its texels' order under the mirror, so its far end is the region's start."""
    u, v, width, height = template.region
    part = width * piece_width / drawn_width
    return (u + width - part if from_end else u, v, part, height)


def _add_owned_plate(build: PaneBuilder, screen: Mapping, words: Pane, keys: Pane) -> None:
    """The "owned only" plate above the rank row: a bar cut from the rank row's pieces, the
    ZL key and its word, the chosen value's box, and a cursor of its own (the row cursor's ends)."""
    owned, panes, colours, font = screen["owned"], screen["panes"], screen["colours"], screen["fonts"]
    left, right = (build.template(FORGE_LAYOUT, name) for name in ("ui407_waku00_21", "ui407_waku00_20"))
    a, b = owned["plate"]["fg_own_a"], owned["plate"]["fg_own_b"]
    build.sprite(GROUP_RIGHT, left, OWNED_PANES[0], a, region=_cut(left, panes[OWNED_BAR[0]][2], a[2], False))
    build.sprite(GROUP_RIGHT, right, OWNED_PANES[1], b, region=_cut(right, panes[OWNED_BAR[1]][2], b[2], True))
    build.sprite(GROUP_ROWS, build.template(FORGE_LAYOUT, SELECTED), OWNED_PANES[2], owned["selected"])
    build.sprite(GROUP_ROWS, build.template(FRAME_LAYOUT, "ui034_L"), OWNED_PANES[3], owned["key"],
                 region=_owned_key_region(screen))
    for name, bar, source in zip(OWNED_PANES[4:6], OWNED_CURSOR, CURSOR_ROW[::2]):
        template = build.template(FORGE_LAYOUT, source)
        rect = owned["cursor"][name]
        build.sprite(GROUP_CURSOR, template, name, rect, colours["cursor_bar"],
                     _cut(template, panes[bar][2], rect[2], False))
    build.text(GROUP_ROWS, words, OWNED_PANES[6], owned["word"], FILTER_ROOM, font["filter"], align=0)
    build.text(GROUP_ROWS, keys, OWNED_PANES[7], owned["key_text"], FILTER_ROOM, owned["key_font"], align=2,
               colour=tuple(owned["key_word"]))


def _add_color_cue(build: PaneBuilder, screen: Mapping, keys: Pane) -> None:
    """L's cue under START's, on the Armor list: a plate, the game's L key and the word "Color" (the game's ItemBox)."""
    cue, colours, font = screen["color_cue"], screen["colours"], screen["fonts"]
    build.sprite(GROUP_CUE, build.template(FRAME_LAYOUT, KEY_BAR), COLOR_PANES[0], cue[COLOR_PANES[0]],
                 colours["key_bar"])
    build.sprite(GROUP_CUE, build.template(FRAME_LAYOUT, COLOR_KEY), COLOR_PANES[1], cue[COLOR_PANES[1]])
    build.text(GROUP_CUE, keys, COLOR_PANES[2], cue[COLOR_PANES[2]], CUE_ROOM, font["hint"])


def _add_dye_window(build: PaneBuilder, screen: Mapping, words: Pane, layout: Layout) -> None:
    """The colour window's group, in front of the list's background: the targets as the armor row's buttons with a
    swatch under each, the target's name between L and R, the palette's chips, Default and the colour scale (the item
    box's own pieces, ui415), and a cursor."""
    dye, button = screen["dye"], screen["button"]
    layout.insert_group(layout.find(GROUP_TEMPLATE), GROUP_DYE)
    plate = build.template(FORGE_LAYOUT, PLATE)
    icon = build.template(FORGE_LAYOUT, ICON_HOLDER).children[0]
    swatch = build.template(PIGMENT_LAYOUT, SWATCH)
    targets = dye["targets"]
    for target in range(TARGETS):
        x, y = targets["x"] + target * targets["pitch"], targets["y"]
        spot = button["icon"]
        build.sprite(GROUP_DYE, plate, f"fg_dye_t{target}_ita", (x, y, *button["plate"]))
        build.sprite(GROUP_DYE, icon, f"fg_dye_t{target}_ico", (x + spot[0], y + spot[1], spot[2], spot[3]))
        dx, dy, width, height = dye["swatch"]
        build.sprite(GROUP_DYE, swatch, f"fg_dye_t{target}_sw", (x + dx, y + dy, width, height))
    build.text(GROUP_DYE, words, "fg_m_dye_title", dye["title"], FILTER_ROOM, screen["fonts"]["filter"], align=0)
    for chip, rect in enumerate(chip_rects(screen)):
        build.sprite(GROUP_DYE, swatch, f"fg_dye_c{chip}", rect)
    build.sprite(GROUP_DYE, plate, "fg_dye_def", dye["default"])
    build.text(GROUP_DYE, words, "fg_m_dye_def", dye["default_text"], FILTER_ROOM, screen["fonts"]["filter"], align=0)
    scale = dye["scale"]
    build.sprite(GROUP_DYE, build.template(PIGMENT_LAYOUT, SCALE_FRAME), "fg_dye_waku", scale["rect"])
    build.sprite(GROUP_DYE, build.template(PIGMENT_LAYOUT, SCALE), "fg_dye_scale", scale["rect"])
    build.sprite(GROUP_DYE, build.template(PIGMENT_LAYOUT, SCALE_POINT), "fg_dye_point",
                 point_rect(screen, scale["start"]))
    for name, piece in zip(("fg_dye_cur0", "fg_dye_cur1"), CURSOR_BUTTON):
        build.sprite(GROUP_DYE, build.template(FORGE_LAYOUT, piece), name, (targets["x"], targets["y"], 16, 20))
    for name, rect in dye["keys"].items():          # fg_dye_L, fg_dye_R: the game's L and R keys
        build.sprite(GROUP_DYE, build.template(FRAME_LAYOUT, f"ui034_{name[-1]}"), name, rect)


def chip_rects(screen: Mapping) -> list[tuple[int, int, int, int]]:
    """Each chip's rectangle on the screen, in the palette's order, rows of `columns`."""
    chips = screen["dye"]["chips"]
    return [(chips["x"] + chip % chips["columns"] * chips["pitch"][0],
             chips["y"] + chip // chips["columns"] * chips["pitch"][1], *chips["size"]) for chip in range(CHIPS)]


def point_rect(screen: Mapping, point) -> tuple[int, int, int, int]:
    """The scale's cursor around the point (x, y) of the scale, as the item box centres the point's range on it."""
    scale = screen["dye"]["scale"]
    x, y, width, height = scale["rect"]
    (range_x, range_y), (cursor_w, cursor_h) = scale["range"], scale["cursor"]
    return (x + (width - range_x) // 2 + point[0] - cursor_w // 2,
            y + (height - range_y) // 2 + point[1] - cursor_h // 2,
            cursor_w, cursor_h)


def _layouts(arc_data: bytes, lang: str, names: tuple[str, ...]) -> dict[str, Layout]:
    entries = {e.name: e for e in parse_arc(arc_data).entries if e.type_hash == LYT_TYPE_HASH}
    return {name: parse_lyt(entries[game_layout.entry(lang, name)].data) for name in names}


def forge_sources(arc: bytes, lang: str, common_arc: bytes, title_arc: bytes,
                  quest_arc: bytes | None = None) -> dict[str, Layout]:
    """The layouts the screens' panes copy: ui407 and ui402 of the lobby's `arc`, ui034, ui006 and ui024 of the
    core_common.arc `common_arc`, ui415 of the core_title.arc `title_arc`, and ui204 of the core_quest.arc
    `quest_arc` when given (all of the language `lang`)."""
    sources = _layouts(common_arc, lang, (FRAME_LAYOUT, KEY_LAYOUT, MONEY_LAYOUT)) | _layouts(title_arc, lang,
                                                                                            (PIGMENT_LAYOUT,))
    for layout in (FORGE_LAYOUT, MATERIALS_LAYOUT):
        sources[layout] = _layouts(arc, lang, (f"lyt\\lobby\\{layout}",))[f"lyt\\lobby\\{layout}"]
    if quest_arc is not None:
        sources |= _layouts(quest_arc, lang, (QUEST_LAYOUT,))
    return sources


def with_ui401(arc: bytes, lang: str, common_arc: bytes, title_arc: bytes, add,
               quest_arc: bytes | None = None) -> bytes:
    """`arc` with `add(ui401 bytes, sources)` in place of its ui401 of `lang` (unchanged if it has no such layout): the
    one way a feature adds groups to the facility menu's layout. Each feature's adder leaves a layout that already has
    its groups as it is, so two features (layered gear, the Rare Materials Exchange) call this in turn and the groups
    they share (add_forge_panes') exist once."""
    parsed = parse_arc(arc)
    name = game_layout.entry(lang, "lyt\\lobby\\ui401")
    entry = next((e for e in parsed.entries if e.name == name and e.type_hash == LYT_TYPE_HASH), None)
    if entry is None:
        return arc
    entry.data = add(entry.data, forge_sources(arc, lang, common_arc, title_arc, quest_arc))
    return write_arc(parsed)


def with_title_textures(arc: bytes, lang: str, title_arc: bytes, quest_arc: bytes | None = None) -> bytes:
    """`arc` with the textures its ui401 of `lang` draws from core_title.arc (ui415's, the colour window's swatches,
    scale and point), and the status sheet from the core_quest.arc `quest_arc` when given (MH4G's: its core_common
    has none), copied just before ui401. The Smithy has not loaded core_title or core_quest, and a texture the layout
    cannot find draws blank; the layout finds one placed before it in its own archive. Each goes in once."""
    parsed = parse_arc(arc)
    names = [e.name for e in parsed.entries]
    ui401 = game_layout.entry(lang, "lyt\\lobby\\ui401")
    if ui401 not in names:
        return arc
    textures = set(parse_lyt(parsed.entries[names.index(ui401)].data).textures)
    wanted = [e for e in parse_arc(title_arc).entries
              if e.type_hash == TEX_TYPE_HASH and e.name in textures and e.name not in names]
    if quest_arc is not None and EYE_TEXTURE in textures and EYE_TEXTURE not in names:
        wanted += [e for e in parse_arc(quest_arc).entries if e.type_hash == TEX_TYPE_HASH and e.name == EYE_TEXTURE]
    if not wanted:
        return arc
    at = names.index(ui401)
    parsed.entries[at:at] = [ArcEntry(e.name, e.type_hash, e.data, e.flags) for e in wanted]
    return write_arc(parsed)


def add_forge_screen(arc: bytes, lang: str, common_arc: bytes, title_arc: bytes,
                     curated: Mapping | None = None, quest_arc: bytes | None = None) -> bytes:
    """`arc` with the screens' panes in its ui401 of `lang`, if it has that layout; their pieces come from its ui407 and
    ui402, from ui034 and ui006 in the core_common.arc `common_arc` and from ui415 in the core_title.arc `title_arc` of
    that language (whose textures go into `arc`: with_title_textures). `quest_arc`: the core_quest.arc of a game whose
    core_common holds no status sheet (MH4G), which then gives the try-on mark's template and sheet."""
    arc = with_ui401(arc, lang, common_arc, title_arc, lambda data, sources: add_forge_panes(data, sources, curated),
                     quest_arc)
    return with_title_textures(arc, lang, title_arc, quest_arc)


# ----- what the code reads (struct forge_screen in layered.h) ---------------------------------------------------------

MODES = ("armor", "weapons", "felyne")       # layered.h: M_ARMOR, M_WEAPON, M_FELYNE
# Rows: count, pitch, first y, name's dy; name's x, width, height; buttons: count, pitch, dy, 0; x
ROWS_RECORD = struct.Struct("<4BH2B4BH2x")
RECT = struct.Struct("<4H")
HOLD_STEPS = 4             # layered.h: the steps of the cursor held up or down (frames held, rows a step)
PREVIEW_MAX = 0x7F         # struct ui's u8 count of the 60ths of a second on a weapon's row: twice the frames
# ... then the "owned only" plate (struct fg_owned): the key word's colour, the 6 sprites' rectangles, the messages
FORGE_SCREEN = struct.Struct(f"<6I6B2x4i48s64s6H4H8B4b2B2x12I6B4B14BB3x2I4B2H4i24H{2 * HOLD_STEPS}HH2x"
                             f"I{4 * OWNED_SPRITES}H2H")
assert FORGE_SCREEN.size == 372 + 56


def pane_names() -> list[str]:
    """Every pane the code moves, in the order of layered.h's H_* indices: the rows' pieces, the rows' names, the
    buttons (plate, icon, mark), the chosen values, the filters' words, the cursor's pieces, the hint, the counter,
    START's cue and the buttons' try-on marks."""
    names = [row_pane(row, piece) for row in range(MAX_ROWS) for piece in range(3)]
    names += [name_pane(row) for row in range(MAX_ROWS)]
    names += [button_pane(row, k, what) for row, count in enumerate(ROW_BUTTONS) for k in range(count)
              for what in ("ita", "ico", "e")]
    names += ["fg_sel0", "fg_sel1"]
    names += [filter_pane(row, value) for row in range(2) for value in range(FILTER_VALUES[row])]
    names += list(cursor_panes())
    names += ["fg_m_hint", "fg_m_count"]
    names += CUE_PANES
    names += [button_pane(row, k, TRY_ON_WHAT) for row, count in enumerate(ROW_BUTTONS) for k in range(count)]
    return names


def pane_hashes() -> list[int]:
    """What the code searches by: the panes of `pane_names`, then the game's box (layered.h, H_BOX_*)."""
    box = [*BOX_GROUPS, *BOX_FRAME, *BOX_LINES, *BOX_TITLE, *(name for row in BOX_ROWS for name in row)]
    return [name_hash(name) for name in (*pane_names(), *box, *OWNED_PANES)]


def _colour(rgb) -> int:
    """A colour word as the game's panes hold it: R in the low byte, full alpha."""
    return rgb[0] | rgb[1] << 8 | rgb[2] << 16 | 0xFF000000


def _float_bits(value: float) -> int:
    return struct.unpack("<I", struct.pack("<f", value))[0]


def _hold_steps(screen: Mapping) -> list[int]:
    """The curated `cursor`, (frames held, rows a step) each, as HOLD_STEPS pairs with 0 for the unused."""
    return _steps(screen["cursor"], "forge_screen.cursor", 0x7FFF)     # (a u16 count of 60ths: twice the frames)


def _steps(steps, where: str, most: int) -> list[int]:
    """(frames held, units a step) pairs as HOLD_STEPS pairs with 0 for the unused; frames up to `most`."""
    frames = [step[0] for step in steps]
    if not 1 <= len(steps) <= HOLD_STEPS or any(len(step) != 2 for step in steps):
        raise ValueError(f"{where}: 1 to {HOLD_STEPS} [frames, units] pairs")
    if (frames[0] < 1 or any(b <= a for a, b in zip(frames, frames[1:])) or any(units < 1 for _, units in steps)
            or frames[-1] > most):
        raise ValueError(f"{where}: frames from 1 and growing up to {most}, at least one unit a step")
    return [value for step in steps for value in step] + [0] * (2 * (HOLD_STEPS - len(steps)))


# struct fg_dye in layered.h: the group, its priority and the chips a row; the title, Default's plate and word, the
# scale, L and R, L's cue (3), START's cue on the Armor list (3); the targets, their swatch; the chips; the scale's
# point; the cursor; the steps; the window's key bar's message; the hashes
DYE_SCREEN = struct.Struct(f"<I2H{4 * 12}H7H6H6H4h{2 * HOLD_STEPS}H3H{len(dye_pane_names())}I")
assert DYE_SCREEN.size == 172 + 4 * len(dye_pane_names())
POINT_HELD_MAX = 0x7F        # struct dye_window's u8 count of the 60ths a direction is held: twice the frames


def dye_screen_data(screen: Mapping) -> bytes:
    """The colour window's numbers and pane hashes, as struct fg_dye in layered.h (the curated `dye` and
    `color_cue`)."""
    from core.equipment.layered.texts import message_id   # texts.py imports this module
    dye, cue = screen["dye"], screen["color_cue"]
    chips, scale = dye["chips"], dye["scale"]
    start_out = any(not 0 <= value <= limit for value, limit in zip(scale["start"], scale["range"]))
    if not 1 <= chips["columns"] <= CHIPS or start_out or max(scale["range"]) > 0xFF:
        raise ValueError("forge_screen.dye: 1 to 12 chips a row, the point's range under 256 and its start in it")
    keys = [dye["keys"][name] for name in ("fg_dye_L", "fg_dye_R")]
    rects = [dye["title"], dye["default"], dye["default_text"], scale["rect"], *keys,
             *(cue[name] for name in COLOR_PANES), *(cue["start"][name] for name in CUE_PANES)]
    targets = dye["targets"]
    return DYE_SCREEN.pack(
        name_hash(GROUP_DYE), dye["priority"], chips["columns"], *(value for rect in rects for value in rect),
        targets["x"], targets["y"], targets["pitch"], *dye["swatch"],
        chips["x"], chips["y"], *chips["pitch"], *chips["size"],
        *scale["range"], *scale["start"], *scale["cursor"], *dye["bracket"],
        *_steps(scale["steps"], "forge_screen.dye.scale.steps", POINT_HELD_MAX),
        message_id("dye_keys"), 0, 0,
        *(name_hash(name) for name in dye_pane_names()))


# struct fg_box in layered.h: the model's rectangle, the left column's panes as the Smithy has them and as the item
# box's screens have them (LEFT_SPRITES' order), their hashes
BOX_SCREEN = struct.Struct(f"<4i{2 * 4 * len(LEFT_SPRITES)}H{len(LEFT_SPRITES)}I")
assert BOX_SCREEN.size == 96


def box_screen_data(screen: Mapping) -> bytes:
    """The item box's screens (the curated `box`), as struct fg_box in layered.h."""
    box, panes = screen["box"], screen["panes"]
    if set(box["panes"]) != set(LEFT_SPRITES) or len(box["camera"]) != 4:
        raise ValueError(f"forge_screen.box: the model's camera rectangle and the panes {', '.join(LEFT_SPRITES)}")
    rects = [panes[name] for name in LEFT_SPRITES] + [box["panes"][name] for name in LEFT_SPRITES]
    return BOX_SCREEN.pack(*box["camera"], *(value for rect in rects for value in rect),
                           *(name_hash(name) for name in LEFT_SPRITES))


def _preview_frames(screen: Mapping) -> int:
    frames = screen["weapon_preview_frames"]
    if not 1 <= frames <= PREVIEW_MAX:
        raise ValueError(f"forge_screen.weapon_preview_frames: 1 to {PREVIEW_MAX}")
    return frames


def _owned_data(screen: Mapping) -> list[int]:
    """struct fg_owned: the ZL key's word colour, the rectangles of OWNED_PANES' sprites, the messages of the word and
    the key's letters."""
    from core.equipment.layered.texts import message_id   # texts.py imports this module
    owned = screen["owned"]
    rects = [*owned["plate"].values(), owned["selected"], *owned_key_pieces(screen), *owned["cursor"].values()]
    if list(owned["plate"]) != list(OWNED_PANES[:2]) or list(owned["cursor"]) != list(OWNED_PANES[4:6]):
        raise ValueError("forge_screen.owned: plate and cursor name their two pieces, in order")
    return [_colour(owned["key_word"]), *(value for rect in rects for value in rect),
            message_id("owned_only"), message_id("zl_key")]


def sets_camera(screen: Mapping, single_screen: bool) -> tuple[int, int, int, int]:
    """Layered Sets' preview rectangle (the curated `forge_screen.sets`): in the frame at the top screen's left, where
    single-screen mode's arrangement puts it in that mode."""
    return tuple(screen["sets"]["camera_single_screen" if single_screen else "camera"])


def sets_camera_wide(screen: Mapping, single_screen: bool) -> tuple[tuple[int, int, int, int], float] | None:
    """In single-screen mode, the preview's rectangle in the wide frame of its frame ui034_model_waku (the curated
    `forge_screen.sets.camera_single_screen_wide` B458) and the aspect_side_way where that frame applies
    whole (200 (w - 1), the width of its one wide point in single_screen.json's scene "layered sets"); None in a
    two-screen build or without a wide point."""
    if not single_screen:
        return None
    from core.interface.single_screen.layout.single_screen_frames import frame_settings
    scene = next((s for s in frame_settings().scenes if s.name == SETS_SCENE), None)
    frame = scene.frame(SETS_MODEL_FRAME) if scene is not None else None
    if frame is None or not frame.wide:
        return None
    if len(frame.wide) != 1:
        raise ValueError(f"single_screen.json, {SETS_SCENE}, {SETS_MODEL_FRAME}: one wide point (the camera's)")
    return tuple(screen["sets"]["camera_single_screen_wide"]), 200.0 * (frame.wide[0][0] - 1.0)


def sets_list_box(screen: Mapping, single_screen: bool) -> tuple[int, int, int, int] | None:
    """The box of the touch screen Layered Sets' list is drawn larger into (the curated `forge_screen.sets.list_box`),
    in a two-screen build only: single-screen mode places the list with its frames (single_screen.json)."""
    return None if single_screen else tuple(screen["sets"]["list_box"])


def forge_screen_data(curated: Mapping | None = None, single_screen: bool = False) -> bytes:
    """The screens' numbers and pane hashes, as struct forge_screen in layered.h: read from the curated `forge_screen`
    only."""
    screen = forge_settings(curated)
    panes = screen["panes"]
    rows = b""
    for mode in MODES:
        row, buttons = screen["rows"][mode], screen["rows"][mode]["buttons"]
        name = row["name"]
        rows += ROWS_RECORD.pack(row["count"], row["pitch"], row["first_y"], name[1], name[0], name[2], name[3],
                                 buttons["count"], buttons["pitch"], buttons["dy"], 0, buttons["x"])
    filters = b"".join(RECT.pack(*(panes[filter_pane(row, value)] if value < FILTER_VALUES[row] else (0, 0, 0, 0)))
                       for row in range(2) for value in range(max(FILTER_VALUES)))
    pieces = [panes[f"fg_r_{i}"] for i in range(3)]
    button, icons = screen["button"], screen["icons"]
    first, second, bracket_w, bracket_h = button["bracket"]
    head = FORGE_SCREEN.pack(
        *(name_hash(name) for name in GROUPS), *(screen["priority"][name] for name in GROUPS), *screen["camera"],
        rows, filters, *(piece[0] for piece in pieces), *(piece[2] for piece in pieces),
        panes["fg_bar0_0"][1], panes["fg_bar1_0"][1], panes["fg_bar0_0"][3], panes["fg_sel"][3],
        *button["plate"], *button["icon"][:2], *button["mark"][:2], *button["icon"][2:],
        *first, *second, bracket_w, bracket_h,
        *(_colour(screen["colours"][key]) for key in COLOUR_KEYS),
        *icons["armor"], *icons["felyne"], *(icons["weapons"][key] for key in STATE_WEAPONS), icons["mark"],
        _float_bits(icons["disabled"]["u"]), _float_bits(icons["disabled"]["v"]), *button["try_on"],
        screen["materials"]["cut"], screen["materials"]["price_widen"], *screen["camera_full"],
        *(value for state in ("list", "camera") for name in CUE_PANES for value in screen["cue"][state][name]),
        *_hold_steps(screen), _preview_frames(screen), *_owned_data(screen))
    from core.equipment.layered.texts import SETS_KEYS, message_id   # texts.py imports this module
    hashes = pane_hashes()
    return (head + struct.pack(f"<{len(hashes)}I", *hashes) + dye_screen_data(screen) + box_screen_data(screen)
            + box_row_data(message_id("entry"), message_id("remove"))
            + sets_data(message_id(SETS_KEYS[0]), sets_camera(screen, single_screen),
                        sets_list_fit(sets_list_box(screen, single_screen)), sets_camera_wide(screen, single_screen)))
