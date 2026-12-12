"""What goes in the executable's free space: every block and variable, declared once.

tools/build/build_code_space.py builds the sources, places everything in the regions of `code_space.REGIONS`
and writes generated/code_space.json. Never give a block an address: the builder chooses it.

A source refers to other blocks, variables, the game functions of GAME_SYMBOLS and the bounds of a
region (`<region>_start`, `<region>_end`) by name (an undefined symbol in the source); the builder
resolves those names when it links.
"""

from dataclasses import dataclass

# Room of the key quest table (interface/key_quests/executable/key_quests.py): {u16 quest, u16 kind} pairs and an end
# mark.
KEY_QUEST_ROOM = 256

# Single-screen mode (interface/single_screen/executable/single_screen.py): the draw order table's room, {name hash,
# offset} pairs after a count.
SINGLE_SCREEN = "single_screen"
SINGLE_SCREEN_ROOM = 160
SINGLE_SCREEN_TABLE_SIZE = 4 + 8 * SINGLE_SCREEN_ROOM
# The box's View Mode (interface/single_screen/executable/single_screen_view_mode.py): the groups of the main GUI it
# keeps drawn on the top screen, a count and 7 name hashes
SINGLE_SCREEN_VIEW_KEEP_SIZE = 4 + 4 * 7
CREATION_CAMERA_SIZE = 6 * 8     # the character creation's six camera modes: {target x, eye z} floats
# The menus' frames (interface/single_screen/executable/single_screen_frames.py): the scene count, 19 scenes {all, any,
# none} (each mask two words: 64 group names), 18 sets x 19 scenes of parameters {cx, cy, scale, way}, 160 names {hash,
# rule, set, null hash} with a 0 hash after them, then the wide points' count and 32 wide points {set << 16 | scene,
# way, cx, cy, scale}, then the prompt's rule bit
SINGLE_SCREEN_FRAME_TABLE_SIZE = 4 + 24 * 19 + 16 * 18 * 19 + 16 * (160 + 1) + 4 + 20 * 32 + 4
# The minimap's place name (interface/single_screen/executable/single_screen_frames.py,
# interface/single_screen/executable/single_screen_label.c): its group's name hash, its frame null's name hash and the
# null's {cx, cy, scale, scale - 1} on the top screen
SINGLE_SCREEN_LABEL_TABLE_SIZE = 8 + 16 + 4
# The game GUI engine (interface/game_gui/game_gui_engine.c; interface/game_gui/engine.py builds its table): the table's
# room, which the build fills from the arrangement (header, names, targets, screens, rules, places); raising it is a
# rebuild of the layout
GAME_GUI = "game_gui"
GAME_GUI_TABLE_SIZE = 0xC000


@dataclass(frozen=True)
class BlockSpec:
    """Code (`source`: a path under core/; .s assembled, .c compiled and linked with the .ld of the
    same name) or data (`size` bytes, zero in the layout, written by the patcher with Layout.place).
    `region`: "auto" (any code region, the first where it fits) or the name of one.
    `thumb`: compile a .c source as Thumb (about 35 % smaller); its entry and float code stay ARM and
    game functions are called with long_call.
    `units`: more C sources (paths under core/) compiled one by one and linked into the block with its
    source, each keeping its own static names.
    `defines`: C macros (`NAME=value`) the source is compiled with, for the values a patcher's Python owns.
    `values`: a data block whose format holds only numbers (ids, counts, prices, colours), never an address: the pack
    check (packs.check) does not read its words as pointer slots (B135, "the second place").
    `scene`: when the block's code runs or its data is read (no
    default, the build refuses a block without one): RESIDENT (in the executable; `resident` says why), QUEST, TOWN,
    SCREEN + a screen's name, PORT (the ported monsters' machinery) or a ported monster's key (his pack). The blocks
    of a scene in PACKED_SCENES are its pack, out of the executable and loaded only when the scene needs them
    ("As built: code manager step 2", "step 3"); their region
    is that pack's (`region` stays "auto"). QUEST stays in the executable (no quest pack), and so does a screen of no
    pack's slot.
    `read_in`: a pack's block that words of the game (a patched game word: a table's pointer) name: the scenes those
    words' readers run in, each of which its pack must cover (pack_covers); the build's check refuses such a word
    without it.
    `entries`: the labels of a pack's code block that blocks outside the pack may name: the build makes a resident
    stub for each (block ENTRY_STUBS) and links the name to it. "label" falls back to returning 0 while the pack is
    out; "label=symbol" to the game function GAME_SYMBOLS names, or to a resident code block's global label (a gate's
    "off": the game's own call).
    `opens`: those of `entries` that open a screen (a screen pack's, SCREEN + a name): their stub loads the pack first
    when it is out (pack_loader.c pack_open)."""
    name: str
    feature: str
    source: str | None = None
    size: int = 0
    align: int = 4
    region: str = "auto"
    thumb: bool = False
    units: tuple[str, ...] = ()
    defines: tuple[str, ...] = ()
    values: bool = False
    scene: str | None = None
    resident: str = ""
    read_in: tuple[str, ...] = ()
    entries: tuple[str, ...] = ()
    opens: tuple[str, ...] = ()

    @property
    def pack(self) -> str | None:
        """The pack the block is built into (a name of PACK_SLOTS), or None: in the executable."""
        return self.scene if self.scene in PACK_SLOTS else None


@dataclass(frozen=True)
class VariableSpec:
    """Memory in .bss, zero when the game starts. `debug` variables are only used by diagnostic builds:
    they go after the others and may overlap each other. `scene`: RESIDENT, or a pack's scene (BlockSpec.scene), whose
    loader zeroes the variable each time it loads the pack (it stays in .bss: read while the pack is out, it is 0)."""
    name: str
    feature: str
    size: int
    align: int = 4
    debug: bool = False
    region: str = "bss_tail"
    gap: bool = False       # placed first, in the gap its region's first aligned variable leaves (it must fit)
    scene: str = "resident"


# The scenes (BlockSpec.scene)
RESIDENT = "resident"       # in the executable, every scene: BlockSpec.resident says why
QUEST = "quest"             # a quest's: stays in the executable (no quest pack)
TOWN = "town"               # the town's (aVillage, aEvent, aArena): the town's pack, loaded as a town area starts
SCREEN = "screen:"          # + the screen's name: a screen's own pack, loaded as the screen opens (PACK_SLOTS)
PORT = "port"               # the ported monsters' machinery, loaded with their packs
DIAGNOSTIC = "a diagnostic build's only, never a player's"      # the reason a probe's or a test's block gives
DIAGNOSTIC_SCENE = {"scene": RESIDENT, "resident": DIAGNOSTIC}  # BlockSpec(..., **DIAGNOSTIC_SCENE)


def scene_error(spec: BlockSpec) -> str | None:
    """What is wrong with `spec`'s scene declaration and what to write instead, or None."""
    scene = spec.scene
    if scene is None:
        return (f"{spec.name}: no scene. Write scene=RESIDENT with resident=\"<why>\", QUEST, TOWN, "
                f"SCREEN + \"<screen>\", PORT or a ported monster's key (docs/develop/code_space.md, \"The block's "
                "scene\")")
    if not is_scene(scene):
        return (f"{spec.name}: scene {scene!r} is none of RESIDENT, QUEST, TOWN, SCREEN + a name, PORT or a "
                "monster's key")
    if scene == RESIDENT and not spec.resident.strip():
        return f"{spec.name}: a resident block says why: resident=\"<what runs it in every scene>\""
    if scene != RESIDENT and spec.resident:
        return f"{spec.name}: resident=\"...\" is for scene=RESIDENT only (its scene is {scene!r})"
    if spec.read_in and spec.pack is None:
        return (f"{spec.name}: read_in is for a pack's block, and the block is in the executable (scene {scene!r}): "
                "leave it out")
    for other in spec.read_in:
        if not is_scene(other) or other == RESIDENT:
            return f"{spec.name}: read_in names {other!r}, which is no scene"
        if other not in pack_covers(spec.pack):
            return (f"{spec.name}: read_in names {other!r}, which pack {spec.pack} does not cover (it is loaded in "
                    f"{', '.join(sorted(pack_covers(spec.pack)))}): the game reads those words while the pack may be "
                    "out; keep the block resident")
    if spec.entries and spec.pack is None:
        return (f"{spec.name}: entries are a pack's labels, and the block is in the executable (scene {scene!r}): "
                "leave them out")
    if spec.entries and not spec.source:
        return f"{spec.name}: entries are labels of a code block"
    for entry in spec.entries:
        label, _, fallback = entry.partition("=")
        if not label or "=" in fallback or (_ and not fallback):
            return f"{spec.name}: entry {entry!r} is \"label\" or \"label=game_symbol\""
    labels = {entry.partition("=")[0] for entry in spec.entries}
    for label in spec.opens:
        if label not in labels:
            return f"{spec.name}: opens names {label!r}, which is none of its entries"
        if not scene.startswith(SCREEN):
            return f"{spec.name}: opens is for a screen's pack (SCREEN + a name), and its scene is {scene!r}"
    return None


def is_scene(scene: str) -> bool:
    """Whether `scene` is one BlockSpec.scene may name."""
    return scene in (RESIDENT, QUEST, TOWN, PORT) or scene in PACK_SLOTS or \
        scene.startswith(SCREEN) and len(scene) > len(SCREEN)


def pack_side(pack: str) -> str:
    """"town" for the town's and the screens' packs, "quest" for a quest's (the port machinery and the ported
    monsters'): the two sides are never loaded together, so no reference crosses between them."""
    return "town" if pack == TOWN or pack.startswith(SCREEN) else "quest"


def pack_covers(pack: str) -> frozenset[str]:
    """The scenes pack `pack` is loaded in: a quest's packs (the machinery and the ported monsters') from the quest's
    load to the scene gate, the town's in the town, a screen's while it is open."""
    return frozenset((pack,)) if pack_side(pack) == "town" else frozenset((QUEST, PORT, pack))


# The ported monsters' new items (equipment/new_gear/new_items.py): packed after everything else, so a mod without them
# keeps the pages it had.
ITEMS = "ported_items"

# The ported monsters' armor and create recipes (equipment/new_gear/new_armor.py, new_recipes.py).
GEAR = "ported_gear"

# Features packed after every other block, in this order (tools/build/build_code_space.py): a build's extension only
# takes the pages up to its last block there (code_space.Layout.extend), so a mod without these keeps a page or so of
# it. What the ported monsters share first, then each one's own, then what they bring (their items, their hunter gear:
# new weapons, new armor and recipes; their Felyne gear), then Bubbleblight (Mizutsune's status in the hunter's code,
# gameplay/bubbleblight/bubbleblight.py), last, so the mods without Mizutsune keep every address.
BUBBLEBLIGHT = "bubbleblight"
# The item wheel (interface/radial_menu/radial_menu.py) goes last of the product's
# features (only the diagnostics block after it), so a mod without it carries none of its pages and every
# other block keeps its address. Its data block (interface/radial_menu/radial_menu.py wheel_data) holds the curated
# numbers, the default items and the save zone's place.
RADIAL_MENU = "radial_menu"
RADIAL_DATA_SIZE = 0x40
# The wheel's picture (interface/radial_menu/radial_draw.c, a unit of the wheel's block; radial_draw.py draw_data fills
# the block): the group's and panes' name hashes, its index and draw order, each slot's and its big name's
# place, the places and scales of each position by size and text size, the digits' cells in the wheel's art, the
# quantity's colours, the tables; and Edit Slots' (the START menu's) panes and places by size
RADIAL_DRAW_DATA_SIZE = 3088
# The Radial Menu's screen in Mod Settings (interface/radial_menu/radial_editor.c; radial_editor.py editor_data fills
# the texts' block)
RADIAL_EDITOR_DATA_SIZE = 94
# The cheats of the quest's timers (cheats/quest_timers/quest_timers.py) and of the minimap's skills
# (cheats/map_skills/map_skills.py): their hooks' stubs, the C and the data with each cheat's
# option of Mod Settings. After the item wheel, so they move no block of the product; only a mod with the cheats places
# them.
QUEST_TIMERS = "cheat_quest_timers"
QUEST_TIMERS_DATA_SIZE = 8
MAP_SKILLS = "cheat_map_skills"
MAP_SKILLS_DATA_SIZE = 4
# The cheat Send All to Box (cheats/send_all_box/send_all_box.py): after the Difficulty overhaul,
# so that it moves no other product block, and before a probe's diagnostics; its scene (send_all_box.c) in the
# extension's variables
SEND_ALL_BOX = "cheat_send_all_box"
SEND_ALL_BOX_DATA_SIZE = 8      # send_all_box.c struct send_all_data: the option and the Palico lists' shift
# The game GUI engine (2 KB of code and its 48 KB table) goes first of the rest: after every small option's blocks, so a
# mod without single-screen mode carries none of its pages, and before the ported monsters', so a mod with only
# single-screen mode carries none of theirs.
# Alatreon and Mizutsune (BUILT[:2]) keep their place; every monster after them is packed after Bubbleblight, so the
# mods of the first two keep every address, items and gear included (checked file by file at seed 1234). The cheats'
# block (cheats/cheats.py) goes last of all, so it moves nothing either, and the area move watchdog's after it
# (monsters/routes/patch.py), whose mods are the ones with routes or a ported monster.
MOVE_WATCH = "area_move_watch"
# The ported monsters' severed tail thrown and cooled as in MH Generations (gameplay/tail_fall/tail_fall.py), after
# everything else
TAIL_FALL = "tail_fall"
# The game GUI recorder's frame counters (tools/ui/ui_probe.py): only
# the recording probe places them, never a mod, so they go after everything else and move nothing; built into the
# layout, so the probe needs no ARM toolchain (an edition's developers have none)
GUI_FRAME_MARKS = "game_gui_recorder"
# The debug cheat insta kill (cheats/cheats.py): after the recorder's marks, so it moves no other block either
INSTA_KILL = "cheat_insta_kill"
# The Wyporium's Rare Materials Exchange (gameplay/wyporium/rare_exchange.c): after all of them, so it moves nothing
RARE_EXCHANGE = "rare_exchange"
# One more item in each Meownster Hunters expedition's haul (gameplay/meownster_scrap/meownster_scrap.c): after it too
MEOWNSTER_SCRAP = "meownster_scrap"
# A grey row's item icon in the Wyporium's lists, drawn lighter (gameplay/wyporium/trade_icons.c): every mod made from
# an executable; after the product's blocks, before the probes'
TRADE_ICONS = "trade_icons"
# The aspect ratios (cheats/aspect_ratio.py): the ratio's 3 factors. A mod without the
# option carries none of its pages.
ASPECT_RATIO = "cheat_aspect_ratio"
# The START menu's Mod Settings (interface/mod_settings/mod_settings.py), which every
# mod made from the executable carries: the options a player changes during play and the aspect ratio's list. Its
# data block (settings_data) holds the curated table, the list's (aspect_list_data) its texts, mod_options_data the
# options (their values, defaults and what each writes), mod_raw_table the true attack's table of 100s.
MOD_SETTINGS = "mod_settings"
MOD_SETTINGS_DATA_SIZE = 1388
MOD_SETTINGS_PANE_HASHES = (1260, 1376)   # where struct mod_settings_data holds ui020's pane name hashes (ten_rows.py)
ASPECT_LIST_DATA_SIZE = 28
# The page's rows for the touch screen's buttons (interface/mod_settings/touch_rows.py): touch_rows.c struct
# touch_rows_data (the rows' texts, the wait, the switch's button) and struct touch_rows_state
TOUCH_ROWS_DATA_SIZE = 24
TOUCH_ROWS_STATE_SIZE = 62
# mod_options.c: the header, 64 options (52 of half a byte, a bit option, the card zone's), a pool of 256 values, the
# Cheats group's gate (struct cheats_gate, with the launcher's module), the six wide options' second halves (struct
# wide_option: two of the save zone's, four of the card zone's) and the card zone's place (struct card_zone)
MOD_OPTIONS_DATA_SIZE = 16 + 64 * 4 + 256 * (2 + 8) + 20 + 6 * 2 + 12
# HUD Layout (interface/hud_elements/): struct hud_data (the 32 wrappers' hashes, the
# visible pixels, the sizes and moves, eight elements of 32 bytes) and struct hud_state (the owner, the editor, the
# choices)
HUD_ELEMENTS_DATA_SIZE = 424
HUD_ELEMENTS_STATE_SIZE = 116
MOD_RAW_TABLE_SIZE = 64
# The villages' stage lists with ui413 (gameplay/caravan_hall/village_lists.py): its path strings, up to three lists'
# paths and bytes
CARAVAN_HALL_LISTS_SIZE = 192
CARAVAN_HALL_CARD_SIZE = 488         # caravan_hall.c struct caravan_hall_card (caravan_hall.py card_data)
# The town's stage lists with ui415 (interface/mod_settings/box_appearance.py): six lists' paths and bytes
BOX_APPEARANCE_LISTS_SIZE = 160
APPEARANCE_PEEK_DATA_SIZE = 16       # appearance_peek.c struct peek_data
CARAVAN_HALL_MARKS_SIZE = 1268       # caravan_hall.c struct caravan_hall_marks (caravan_hall.py MARKS_SIZE)
ASPECT_DATA_SIZE = 128
ASPECT_ANCHORS_SIZE = 0x3000
# The split title's two RomFS, `rom:` from the game data title and `mod:` from the title's own (install/title/
# split_romfs.py): only the installed title's build places it. Packed right after Mod
# Settings, which every mod carries, so that build does not take the aspect ratio's pages; its variable goes after the
# debug ones with Bubbleblight's (tools/build/build_code_space.py pack_variables).
SPLIT_ROMFS = "split_romfs"
# Damage Numbers (interface/damage_numbers/damage_numbers.py): the hooks' stubs, the C
# and its data (struct dmg_data). Packed last, so it moves no other block; its state is in the extension's variables.
DAMAGE_NUMBERS = "damage_numbers"
DAMAGE_NUMBERS_DATA_SIZE = 932
DAMAGE_NUMBERS_STATE_SIZE = 1480
# The modern camera (gameplay/modern_camera/modern_camera.py): its code, its tuning
# (struct modern_camera_data) and its state in the extension's variables (struct modern_camera_state). Packed before
# Mod Settings, so the installed title's update RomFS and the aspect ratio stay last.
MODERN_CAMERA = "modern_camera"
MODERN_CAMERA_DATA_SIZE = 56
MODERN_CAMERA_STATE_SIZE = 36
# The quest's layouts of our own (interface/quest_layouts/quest_layouts.py): the frame, load and free hooks Damage
# Numbers and the horn's songs share, their code and their table
# (struct quest_layouts).
QUEST_LAYOUTS = "quest_layouts"
QUEST_LAYOUTS_DATA_SIZE = 384
# The Hunting Horn's songs (interface/horn_songs/horn_songs.py): the C and its data
# (struct horn_data); its state is in the extension's variables.
HORN_SONGS = "horn_songs"
HORN_SONGS_DATA_SIZE = 312
HORN_SONGS_STATE_SIZE = 72
# The World-style sharpness gauge (interface/world_sharpness/world_sharpness.py),
# Jamo's mod adapted: the C and its data (struct world_data).
WORLD_SHARPNESS = "world_sharpness"
WORLD_SHARPNESS_DATA_SIZE = 64
# The Ultimate Move's ring on the quest HUD (gameplay/ultimate/ring.py): the C, its data (struct ring_data), its state
# (struct ring_state) in the extension's variables; it reads the core's ultimate_state (ULTIMATE, below).
ULTIMATE_RING = "ultimate_ring"
ULTIMATE_RING_DATA_SIZE = 280
ULTIMATE_RING_STATE_SIZE = 68
# Item marks (interface/item_marks/item_marks.py): the hook stubs, the C (both ARM: the
# stubs call the C), its data (struct marks_data) and its state in the extension's variables (struct marks_state).
ITEM_MARKS = "item_marks"
ITEM_MARKS_DATA_SIZE = 892
ITEM_MARKS_STATE_SIZE = 4964
# XX's gimmick motions (equipment/mhgen/xx_gimmick.py, xx_gimmick.c): the table xx_gimmick.table writes (the pack's 33
# weapons and their preview copies, about 5 KB, with the
# display blocks of six of them, "XX's display states") and the state (struct state: 16 entries of 44 bytes, a hunter's
# sub-models with a list or a display each)
XX_GIMMICK_TABLE_SIZE = 0x1800
XX_GIMMICK_STATE_SIZE = 16 * 44
# The Smithy's weapon tree (interface/weapon_tree/weapon_tree.py): the C with its hooks,
# its data (struct wt_data) and its state in the extension's variables (struct wt_state). Packed last, so it moves no
# other block.
WEAPON_TREE = "weapon_tree"
WEAPON_TREE_DATA_SIZE = 264 + 4 * 565
# The preload (weapon_tree.h struct wt_preload): the phase, the next recipe, the inputs' sums, 1024 answers
WEAPON_TREE_PRELOAD_SIZE = 12 + 1024
WEAPON_TREE_STATE_SIZE = 94 + 6 * 336
# The new map numbers 28 and 29 (maps/new_map.py): packed after all of them
# too, so that it moves no other block.
NEW_MAP = "new_map"
# Boltreaver Astalos' pulling ball on the hunter (gameplay/boltreaver_pull/boltreaver_pull.py): after the new maps too
BOLTREAVER_PULL = "boltreaver_pull"
# The jukebox (music/jukebox/patch.py): one block of three units and a stub (the
# engine jukebox.c, the card's store and load jukebox_save.c, the house Felyne's menu jukebox_menu.c, jukebox.s), its
# data (jukebox.h struct jukebox_data: the replaced requests, the limits, the defaults, the menu's messages, each track
# id's request) and its state in the extension's variables (struct jukebox_state: the saved block's copy and the
# engine's). Packed after the product's other blocks, so it moves none of them.
JUKEBOX = "jukebox"
# Its resident part (the card file's store and load, which run in every scene)
JUKEBOX_SAVE = "jukebox_save"
# The jukebox's menu (music/jukebox/menu_patch.py): its unit of hook stubs, the
# menu's part at the end of the data block (the page counter's place, the track names' first message, the categories,
# the track list, the counter's way back on a wider picture) and its variable (jukebox.h struct jukebox_menu)
JUKEBOX_MENU_DATA_SIZE = 2 * 2 + 2 + 2 + 8 * 12 + 2 * 256 + 2 * 2
JUKEBOX_MENU_SIZE = 12 + 4 + 4 + 2 * 12 * 10 + 2 * 4 * 10 + 2 * 12 * 2
JUKEBOX_MENU_UNITS = ("music/jukebox/jukebox_menu_stub.s",)
JUKEBOX_MENU_DEFINES = (f"JUKEBOX_MENU_SIZE={JUKEBOX_MENU_SIZE}",)
JUKEBOX_DATA_SIZE = 2 * 16 * 2 + 8 + 8 + 2 * 2 + 2 * 2 + 2 * 64 + 2 * 512 + JUKEBOX_MENU_DATA_SIZE
JUKEBOX_STATE_SIZE = 848 + 8 + 8 + 2 * 6 + 4 * 8 + 40
# The cheats Interruptible Flex and Whetstone Sharpening Cancel (cheats/action_cancel/action_cancel.py; docs/cheats/
# cheats.md): after the item wheel, so that it moves no other product block
ACTION_CANCEL = "cheat_action_cancel"
ACTION_CANCEL_DATA_SIZE = 8
# The Cheats group's damage multipliers (cheats/damage_multipliers/damage_multipliers.py): with
# the other cheats, after the item wheel
DAMAGE_MULTIPLIERS = "cheat_damage"
DAMAGE_MULTIPLIERS_DATA_SIZE = 4
# The cheat Charge Blade Guard Point (cheats/guard_point/guard_point.py): after every other
# product block, so that it moves none, and before a probe's diagnostics, which no product places
GUARD_POINT = "cheat_guard_point"
GUARD_POINT_DATA_SIZE = 4
# Autotarget (interface/autotarget/autotarget.py): the camera follows the Target Cam's
# monster and the shots turn to it. Its code and tuning (struct autotarget_data) packed after Guard Point's, before a
# probe's diagnostics; its state (struct autotarget_state) in the extension's variables
AUTOTARGET = "autotarget"
AUTOTARGET_DATA_SIZE = 64
AUTOTARGET_STATE_SIZE = 32
# Remove Traps (gameplay/trap_remove/trap_remove.py): after the guard point, so that it
# moves no other product block, and before a probe's diagnostics
TRAP_REMOVE = "trap_remove"
TRAP_REMOVE_DATA_SIZE = 8
TRAP_REMOVE_STATE_SIZE = 8      # trap_remove.c struct trap_remove_state: the removal in flight (hunter, trap)
# The cheat Long Sword Spirit Gauge (P3rd) (cheats/spirit_gauge/spirit_gauge.py): after Remove
# Traps, so that it moves no other product block, and before a probe's diagnostics
SPIRIT_GAUGE = "cheat_spirit_gauge"
SPIRIT_GAUGE_DATA_SIZE = 16
# The cheat Quest Rotation Stabilizer, JamoMH's (cheats/quest_rotation/quest_rotation.py): after
# the spirit gauge, so that it moves no other product block, and before a probe's diagnostics
QUEST_ROTATION = "cheat_quest_rotation"
QUEST_ROTATION_DATA_SIZE = 4
# The skills of a set kept (interface/weapon_tree/skill_memo.py;
#  B230): after the Quest Rotation Stabilizer, so that it moves no other product block, and before a probe's
# diagnostics; its slots (skill_memo.c struct skill_memo_state) in the extension's variables
SKILL_MEMO = "skill_memo"
SKILL_MEMO_SLOTS = 4
SKILL_MEMO_STATE_SIZE = 8 + SKILL_MEMO_SLOTS * 288
# The quest's layouts and the target face on MH4G 1.2 (Rev 1) (interface/quest_layouts/quest_layouts_g.c,
# hud/face_loader_g.s, item_marks/item_marks_stub_g.s): the loader hooks
# and the quest pouch's item mark in a version whose functions differ from the update's. After the skill memo, so that
# they move no other product block (a run of another version never places them), and before a probe's diagnostics
MH4G_LAYOUTS = "mh4g_layouts"
# The cheat Skip Smithy Forging Animation, Zarios' (cheats/smithy_skip/smithy_skip.py): after the
# MH4G layouts, so that it moves no other product block, and before a probe's diagnostics
SMITHY_SKIP = "cheat_smithy_skip"
SMITHY_SKIP_DATA_SIZE = 4
# FUN_00922d1c's exit, shared (gameplay/monster_phases/rage_exit.py): the monster phases' speed and the Difficulty
# overhaul's attack each take a slot of its
# table of calls. After Skip Smithy Forging Animation, so that it moves no other product block, and before a probe's
# diagnostics
RAGE_EXIT = "rage_exit"
RAGE_EXIT_SLOTS = 2             # rage_exit.py PHASES, DIFFICULTY
# The Difficulty overhaul (gameplay/difficulty/difficulty.py):
# after the shared exit, so that it moves no other product block, and before a probe's diagnostics. Its data block's
# size is data.DATA_SIZE; its state (difficulty.c struct difficulty_state, the quest's snapshot) is in the extension's
# variables
DIFFICULTY = "difficulty"
DIFFICULTY_MARKS = 16           # the large monsters whose health it scaled that the state remembers (difficulty.c)
DIFFICULTY_STATE_SIZE = 12 + 12 * DIFFICULTY_MARKS
# The cheat Instant Gather (cheats/instant_gather/instant_gather.py): after the Difficulty
# overhaul, so that it moves no other product block, and before a probe's diagnostics. Its data block holds the row's
# option and the curated limit; its state (instant_gather.c struct instant_gather_state: the point the game just
# counted and the counts of the map's points before the count) is in the extension's variables
INSTANT_GATHER = "cheat_instant_gather"
INSTANT_GATHER_DATA_SIZE = 16
INSTANT_GATHER_POINTS = 128     # the points of the map (sPop's list)
INSTANT_GATHER_STATE_SIZE = 4 + 4 * INSTANT_GATHER_POINTS
# The cheat Eat and Drink Faster (cheats/eat_fast/eat_fast.py): after everything of the product,
# so that it moves no other block; the C stands in for the speed code's three skill calls and the drink's last branch,
# the data holds the row's option
EAT_FAST = "cheat_eat_fast"
EAT_FAST_DATA_SIZE = 4
# The Ultimate Move's core (gameplay/ultimate/ultimate.py): L + R starts the weapon
# class's move once the ring is full. After Instant Gather, so that it moves no other product block, and before a
# probe's diagnostics. Its data block holds the row's option, the unlock, the chord's window, each class's move and
# the actions it starts from (ultimate.c struct ultimate_data); its state (ultimate.h struct ult_state), which the
# ring and the moves read, is in the extension's variables
# Scene skip (gameplay/scene_skip/scene_skip.py): hold A to play an event scene faster,
# START to skip it. After the Ultimate Move's blocks, so that no block of another feature moves. Its data block holds
# the row's number, the launcher's switch and the curated numbers (scene_skip.c struct scene_skip_data)
SCENE_SKIP = "scene_skip"
SCENE_SKIP_DATA_SIZE = 12
# Seamless co-op (gameplay/seamless_coop/seamless_coop.py): the members of a session
# seen in every town place. After Scene Skip's blocks, so that no block of another feature moves; its data block holds
# the row's number (seamless_coop.c struct seamless_coop_data)
SEAMLESS_COOP = "seamless_coop"
# The Caravan's quests in the Hall unseen by players without the option (gameplay/caravan_hall/caravan_net.py): the
# capability message, the Quest Board's sends of a
# post member by member and the ticket's. After seamless co-op's blocks, so that no block of another feature moves;
# its data block holds what else the build has and the quests' filters (caravan_net.c struct caravan_net_data)
CARAVAN_NET = "caravan_net"
CARAVAN_NET_DATA_SIZE = 40
CARAVAN_NET_STATE_SIZE = 56
# Village story cutscenes played together online (gameplay/story_cutscenes/story_cutscenes.py; docs/gameplay/
# quest_cutscenes_online.md, "As built"): one block of the glue, the state machine, the message 0x4E and the
# hooks' stubs; after the Caravan's network part (whose receive hook it goes on to and whose bit it reads), so
# that no earlier block moves. Its data block holds the START row's number, the waits and two of the game's offsets
# MH4G holds elsewhere (story_cutscenes.c struct story_data); its state variable the notices' view, the inbox and
# the machine (struct story_state)
STORY_CUTSCENES = "story_cutscenes"
STORY_CUTSCENES_DATA_SIZE = 16
STORY_CUTSCENES_STATE_SIZE = 796
# What players are told while a story cutscene is played together (gameplay/story_cutscenes/notices.py; docs/gameplay/
# quest_cutscenes_online.md, "Notices"): the banner's block (a quest's) and the message box's filler (resident); after
# the story block, so that no earlier block moves. Its data block holds the layout's names, the group's order and the
# texts of every language (story_notices.h struct notices_data); its state variable the panes, the lines shown, the
# names and the message box's lines (struct notices_state)
STORY_NOTICES = "story_notices"
STORY_NOTICES_DATA_SIZE = 5396
STORY_NOTICES_STATE_SIZE = 2364
# Expeditions posted as quests (gameplay/expedition_post/expedition_post.py): the
# Everwood's expedition on the Quest Board; after Seamless co-op's blocks (its row), so that no earlier block moves.
# Its data block holds the row's number (expedition_post.c struct expedition_post_data); its state variable the
# poster's record and rare bit (expedition_post.h struct expedition_post_state: 4 + 0x108 bytes)
EXPEDITION_POST = "expedition_post"
EXPEDITION_POST_DATA_SIZE = 4
EXPEDITION_POST_STATE_SIZE = 4 + 0x108 + 4 + 4
EXPEDITION_POST_MARKS_SIZE = 956       # expedition_post.c struct expedition_post_marks (expedition_post.py MARKS_SIZE)
ULTIMATE = "ultimate"
ULTIMATE_DATA_SIZE = 8 + 12 * 16 + 4 * 64 + 4
ULTIMATE_STATE_SIZE = 32
# ... and the chord's window and the ring's recharge as the Debug menu sets them (ultimate.h struct ult_tune; zero in
# every build without the menu: the data block's)
ULTIMATE_TUNE_SIZE = 8
# The Dalamadur Heart (gameplay/ultimate/heart.py): after the
# Ultimate Move, so that it moves no other product block. Its blocks: the two pouch rooms' answers (assembly), the
# town's frame (heart_town.c) and the rewards screen's cell (heart_reward.c), each with a data block of the curated
# unlock quest
ULTIMATE_HEART = "ultimate_heart"
HEART_TOWN_DATA_SIZE = 4        # heart_town.c struct heart_town_data
HEART_REWARD_DATA_SIZE = 8      # heart_reward.c struct heart_reward_data
# Layered Sets and Combined Sets' save (equipment/layered/layered_sets_save.py): the card's store and load stubs, the C
# and its data word, after the
# Dalamadur Heart (so that it moves no other product block); the loaded hunter's image (the file's format,
# save/c/layered_sets_file.h struct hfls_image) and the state (layered_sets_save.c struct state), in pack_variables'
# tail before Heavenfall Beta's sidecars (so that they move no other product variable)
LAYERED_SETS = "layered_sets"
LAYERED_SETS_IMAGE_SIZE = 0x2000
LAYERED_SETS_STATE_SIZE = 0x28
# The Long Sword's move (gameplay/ultimate/long_sword/long_sword.py): its data block (long_sword.c struct
# long_sword_data): the header, six actions of 88 bytes, seven attack records, 32 transition records
LONG_SWORD_DATA_SIZE = 20 + 88 * 6 + 0x28 * 7 + 22 * 32
# ... its state (long_sword.c struct ls_state): the console's own hunter's action of ours, for its camera shake
LONG_SWORD_STATE_SIZE = 4
# ... and its MH XX effects (long_sword/xx_effects.py): a copy of the class's effect list (the path table's word 9):
# its words (MH4U's eight paths, up to LONG_SWORD_FX_LISTS new ones, two nulls), then the paths it names, each
# LONG_SWORD_FX_PATH bytes with its null
LONG_SWORD_FX_LISTS = 6
LONG_SWORD_FX_PATH = 26
LONG_SWORD_FX_SIZE = 4 * (8 + LONG_SWORD_FX_LISTS + 2) + LONG_SWORD_FX_PATH * (8 + LONG_SWORD_FX_LISTS)
# Heavenfall Beta's sidecars (save/beta_sidecar.py): the four sites' stubs and
# the C with the extras core; its state (struct state in beta_sidecar.c: the slots, the request, the log) and its two
# card images are in the extension's variables, after every variable of the full mod (a full mod's file stops before
# them) and before a probe's diagnostics. After the jukebox too.
SAVE_LAYOUT = "save_layout"
SAVE_LAYOUT_SIZE = 24                           # struct save_layout (game/executable/save_layout.h; save_base.py)
BETA_SIDECAR = "beta_sidecar"
# The launcher's files the game reads (save/launcher_files.py: the 3DS app's cheats flag, Heavenfall for Android's
# options), either edition's: the reader's code and its state (launcher_files.c struct launcher_files_state)
LAUNCHER_FILES = "launcher_files"
LAUNCHER_FILES_STATE_SIZE = 0x11C
BETA_SIDECAR_STATE_SIZE = 0x1FC + 64 * 16
BETA_SIDECAR_CARD_SIZE = 2 * 0x5000 + 16      # the two card images, and the read's sentinel (beta_sidecar.c read_file)
# The Cheats group's gate on a 3DS title (interface/mod_settings/mod_options.py): what the title has read of the
# launcher's flag file (mod_options.c struct cheats_allowed). Its variable goes
# after the debug ones, before the sidecars' (tools/build/build_code_space.py pack_variables): adding it moved no other.
CHEATS_GATE = "cheats_gate"
CHEATS_ALLOWED_SIZE = 12
# The launcher's options on an Android build (interface/mod_settings/launcher_options.h): what the title has read of the
# app's options file. Its variable goes after the
# packs' state bytes, before the sidecars' (tools/build/build_code_space.py pack_variables), in the 8 bytes the
# sidecars' alignment left there: adding it moved no other.
LAUNCHER_GATE = "launcher_gate"
LAUNCHER_OPTIONS_SIZE = 8
# Mod Settings in the app (interface/mod_settings/mod_mailbox.h): the mailbox the game and Heavenfall for Android share,
# a copy of the character's save zone and the app's
# requests. Only an Android build reserves it (it has the sidecars too): after the sidecars, before a probe's
# diagnostics, so that it moves no other variable.
MOD_MAILBOX = "mod_mailbox"
MOD_MAILBOX_SIZE = 180
# What the app shows of the top screen, for HUD Layout's editor (mod_mailbox.h struct hud_view; B366): reserved with
# the mailbox in an Android build, after the other variables but a probe's diagnostics, so that it moves none of them
HUD_VIEW_SIZE = 16
# The app's HUD editor's requests to HUD Layout's minimap and what the minimap has now (mod_mailbox.h struct
# hud_request): reserved with the mailbox in an Android build, among its variables (before hud_view, larger: each
# build's rows file gives both addresses), so it moves only hud_view and a probe's diagnostics
HUD_REQUEST_SIZE = 24
# The new map's fog cycle (maps/misty_peaks/fog_cycle.py), with the map
FOG_CYCLE_DATA_SIZE = 236
# The debug fog control (maps/misty_peaks/fog_debug.py): only a diagnostics file places it, so it goes last of all and
# moves nothing.
MISTY_FOG_DEBUG = "misty_fog_debug"
FOG_DEBUG_DATA_SIZE = 1036
FOG_DEBUG_STATE_SIZE = 296
# The Debug menu of Mod Settings (gameplay/ultimate/debug_menu.py; the main installer's Debug option debug_mod_menu):
# its C, its data (debug_menu.c struct debug_menu_data: the screens it hands on to, the rows' messages, the margins'
# windows and texts) and its state (struct debug_menu_state). Only a build with the option places them: its blocks go
# after every product block and its variable after the fog control's, so they move no product address.
ULTIMATE_DEBUG = "ultimate_debug"
ULTIMATE_DEBUG_DATA_SIZE = 28 + 4 * 8 + 2 * 8 * 8 + 8
ULTIMATE_DEBUG_STATE_SIZE = 4
# The diagnostics block (diagnostics/trio_diag.py): the rings of voice starts, hits and aims, their hook stubs and the
# data of what they watch. Only a diagnostics file places them, so they go
# last of all and move nothing. TRIO_DIAG_LOG_SIZE is struct trio_log (trio_diag.c): the header, 64 voice events of 96
# bytes, 2048 hit events of 32, 256 aim events of 128.
TRIO_DIAG = "trio_diagnostics"
TRIO_DIAG_LOG_SIZE = 0x3A0 + 64 * 96 + 2048 * 32 + 256 * 128
TRIO_DIAG_DATA_SIZE = 32
# The online sync log (diagnostics/sync_diag.py): one ring of 8192 rows of 20 words after a 0x200-byte header (640 KB: a
# 15-minute quest with the watched monsters of a room fits), its hook stubs and the data of what it watches. A probe's
# only, packed after the trio diagnostics.
SYNC_DIAG = "sync_diagnostics"
SYNC_DIAG_LOG_SIZE = 0x200 + 8192 * 20 * 4
SYNC_DIAG_DATA_SIZE = 24
# The sound latch of the Felynes' rocket (diagnostics/sound_latch.py): a ring of the last 256 sound requests and three
# latches of the requests and voices around a rocket hit, its hook stubs and the windows' lengths. A probe's only,
# packed after the online sync log. SOUND_LATCH_LOG_SIZE is struct latch_log (sound_latch.c): the 0x480-byte header,
# 256 requests of 96 bytes, three latches (a 0x60-byte head, 8 hits of 56 bytes, two snapshots of 24 voices of 64
# bytes, 256 requests of 96).
SOUND_LATCH = "sound_latch"
SOUND_LATCH_LOG_SIZE = 0x480 + 256 * 96 + 3 * (0x60 + 8 * 56 + 2 * 24 * 64 + 256 * 96)
SOUND_LATCH_DATA_SIZE = 20
# Its watch of the din (B2; sound_latch.c struct watch_log): the game's aux reverb's input and the Felynes' positions,
# a 0x2650-byte part for the reverb, the checkpoints' 0x1D20 (their head, 160 sites' scratch, a ring of 128 entries of
# 48 bytes) and four Felynes of 0x168 bytes.
SOUND_WATCH_LOG_SIZE = 0x4370 + 4 * 0x168
# The RAM manager's probe log (diagnostics/memory_diag.py): one ring of
# 4088 rows of 16 words after a 0x200-byte header (exactly 64 pages), the hooks' generated stubs (a 24-byte return
# thunk and MEMORY_DIAG_STUBS stubs of MEMORY_DIAG_STUB_SIZE bytes) and its C. A diagnostics run's only: packed after
# the rocket's sound latch, so a player's build carries none of it.
MEMORY_DIAG = "memory_diagnostics"
MEMORY_DIAG_LOG_SIZE = 0x200 + 4088 * 16 * 4
MEMORY_DIAG_THUNK_SIZE = 24
MEMORY_DIAG_STUB_SIZE = 48
MEMORY_DIAG_STUBS = 32
MEMORY_DIAG_STUBS_SIZE = MEMORY_DIAG_THUNK_SIZE + MEMORY_DIAG_STUBS * MEMORY_DIAG_STUB_SIZE
# The heap sizes at boot (game/executable/memory_boot.py):
# FUN_001047c0's hook stub, the C and its rows (memory_boot.c struct memory_row: the memory size, the packs' budget,
# Resource's minimum, the nine heaps' sizes). Every build made from the executable places it, so its feature is packed
# before every other block (PACKED_FIRST, tools/build/build_code_space.py): on the extension's first page, a build with
# nothing else in the extension takes that one page.
MEMORY_BOOT = "memory_boot"
MEMORY_BOOT_ROWS, MEMORY_BOOT_HEAPS = 2, 9
MEMORY_BOOT_ROWS_SIZE = MEMORY_BOOT_ROWS * 4 * (3 + MEMORY_BOOT_HEAPS)
PACKED_FIRST = (MEMORY_BOOT,)
# The packs (code_space.PACKS_START): each pack's slot, which
# gives its fixed range (code_space.PACK_ROOM bytes a slot). A slot is never given to another pack and never
# renumbered, so a pack's range never moves; a new pack takes a free slot. Each ported monster's blocks are his pack (a
# Deviant's needs his base's: monsters/porting/proof_blocks.py), but for the few the study leaves resident ("P2 study
# (S2)", 5).
PACKS = "packs"         # the feature of the packs' machinery: the loader's table and the state bytes
PACK_SLOTS = {
    "alatreon": 0, "mizutsune": 1, "glavenus": 2, "great_maccao": 3, "maccao": 4, "valstrax": 5, "astalos": 6,
    "boltreaver": 7, "hellblade": 8, "soulseer": 9, "nargacuga": 10, "silverwind": 11, "lagiacrus": 12,
    # the ported monsters' machinery (scene PORT: MH Generations' effect player, the carried placement, the proof
    # classes' vtables, Boltreaver's pull), which every ported monster's pack needs ("As built: code manager step 2")
    "port": 13,
    # the town's (scene TOWN: aVillage, aEvent, aArena) and the screens' with a pack of their own, at most one of them
    # in at a time beside the town's ("As built: code manager step 3"). Slot 15 was the Smithy View's screen pack until
    # its blocks moved into the town's and slot 16 the Rare Materials Exchange's until its blocks
    # did (B233): both stay free (never reused); their entries in the loader's table are empty, so nothing is read.
    # The mod has no screen pack now: one is read mid-play, a stutter on an emulator (B229); a new one joins the town's
    "town": 14,
    # the ported monsters built after the packs came (their slots follow the free 15 and 16)
    "thunderlord": 17,
}
# The scenes built as packs: the ported monsters', their machinery's, the town's and the screens'
PACKED_SCENES = frozenset(PACK_SLOTS)
# The resident blocks the game's hooks into a pack go through (code_space.Layout.hook makes an entry stub there for a
# hook whose target is in the pack; a screen's opening hook takes two stubs' room), and their room in stubs
HOOK_STUBS = {"port": ("port_hook_stubs", 16), "town": ("town_hook_stubs", 112)}
# The save's functions, which run in the title, the town and a quest: a hook from them
# into a pack is refused (code_space.Layout.hook), since the pack may be out while they save. (canonical entry, size)
SAVE_FUNCTIONS = (
    (0x2AB95C, 0x50), (0x2ABA04, 0x2A0), (0x2ABCAC, 0x64), (0x2ABEF8, 0x58), (0x2AD088, 0x5E8), (0x2AD6D4, 0x42C),
    (0x2ADB70, 0x114), (0x2ADC98, 0x15C), (0x2ADEDC, 0x128), (0x2AE018, 0x90), (0x2AE0D0, 0x48), (0x2AE168, 0x648),
    (0x2AE7B8, 0x104), (0x2AF114, 0xF4), (0x2AF280, 0xB4), (0x2AF698, 0x88),
)
# The resident block of the stubs the build makes for the packs' declared entries (BlockSpec.entries), one
# PACK_STUB_SIZE stub each, in the order of BLOCKS and of each block's entries (tools/build/build_code_space.py)
ENTRY_STUBS = "pack_entry_stubs"
# The packs' variables beside the state bytes: the calls inside each pack from a thread other than the main one, a word
# a slot (pack_guard.s raises and lowers it; the scene gate waits for it at 0), and the gate's own state
PACK_BUSY = "pack_busy"
SCENE_GATE_STATE_SIZE = 12
# The port machinery's labels the resident blocks call (the packs' loader and the scene gate, pack_loader.c): their
# stubs fall back to returning 0 while the machinery is out (nothing to release, nothing to end)
MACHINERY_ENTRIES = ("proof_4u_end", "proof_shell_mgr_release_files")
# The reasons some generated blocks stay resident (the study's table, "Code manager study (A)")
NEW_ID_WHY = "new-id tables read by the game (quest board, guild card, quest load), the loader"
NEW_MAP_RESIDENT = {
    "new_map_sound": "town, event and quest",
    "new_map_map_layouts": "map GUI (board and quest)",
    "new_map_zone_layouts": "map GUI (board and quest)",
    "new_map_map_textures": "map GUI (board and quest)",
    "new_map_map_hashes": "map hashes (board and quest)",
    "new_map_map_hash_pair": "map hashes (board and quest)",
    "new_map_map_name_message": "map names on the quest board",
}
# The packs' formats (game/executable/pack_table.h; game/executable/packs.py builds them): an entry stub's bytes, the
# loader's table (a head of two u16, a u8 pack per new monster id padded to a word, an entry per slot of PACK_SLOTS up
# to the last: three u32, four u8 and the file's name) and one state byte per slot
PACK_STUB_SIZE = 0x3C
PACK_FILE_SIZE = 32
PACK_ENTRY_SIZE = 16 + PACK_FILE_SIZE
PACK_VARS_SIZE = 8      # after the entries, per slot: its variables' range (start, bytes), zeroed at each load
PACK_GATE_SIZE = 4      # and last, the frames the scene gate waits at most (tuning.json memory.scene_gate_frames)
PACK_TABLE_COUNT = 19   # the code space's table: an entry per slot up to 18, empty for a slot without a pack (B294)
PACK_STATE_BYTES = 64   # a state byte for every slot code_space's range has room for (code_space.PACK_SLOT_COUNT)


def pack_table_size(ids: int) -> int:
    """Bytes of the loader's table with `ids` new monster ids."""
    return 4 + -(-ids // 4) * 4 + (PACK_ENTRY_SIZE + PACK_VARS_SIZE) * PACK_TABLE_COUNT + PACK_GATE_SIZE


def _declared() -> tuple[tuple[str, ...], tuple[BlockSpec, ...]]:
    """PACKED_LAST and BLOCKS, made on first use (`__getattr__`): they take sizes and lists from the ported monsters'
    and the equipment's modules, which a module that only needs a constant or GAME_SYMBOLS (the single-screen mode,
    an edition without the ported monsters) never loads. The list stays at the margin as
    before."""
    from core.monsters.porting.called_small import c_defines as pack_defines
    from core.monsters.porting.ground_shadow import c_defines as shadow_defines
    from core.monsters.porting.hf_records import C_DEFINES as RECORDS_DEFINES, STUBS_SIZE as RECORDS_STUBS
    from core.monsters.porting.motion_places import C_DEFINES as PLACES_DEFINES, table_size as places_table_size
    from core.monsters.porting.new_id_data import C_DEFINES as NEW_ID_DEFINES, LOADER_DEFINES
    from core.monsters.porting.new_id_data import block_specs as new_id_blocks
    from core.monsters.porting.new_id_data import NEW_IDS
    from core.monsters.porting.proof_blocks import (
        PORT_TABLE, SHARED, entries_size, monster_block_specs, resident_names, shared_block_specs,
    )
    from core.monsters.porting.spec import BUBBLE_BIND_BLOCK, BUBBLE_FX_BLOCK, BUBBLE_FX_SIZE, BUILT
    from core.equipment.new_gear import gear_space as gear
    from core.equipment.tables import item_data
    from core.equipment.new_gear import new_weapon_room
    from core.equipment.mhgen.felyne_pack import FELYNE_IDS, FIRST_MODEL, SOUND_SLOT
    from core.equipment.mhgen.felyne_hang import BLOCK_SIZE as FELYNE_HANG_SIZE
    from core.equipment.new_gear.felyne_data import FEATURE as FELYNE
    from core.equipment.new_gear.felyne_data import block_specs as felyne_blocks
    from core.equipment.new_gear.felyne_data import MARK_DEFINES as FELYNE_MARK_DEFINES
    from core.equipment.new_gear.felyne_data import MARK_TABLE_BYTES as FELYNE_MARK_TABLE_BYTES
    from core.gameplay.quests.quest_lists import CARAVAN_LIST_LENGTH, HALL_LIST_LENGTH, NEW_QUEST_ROOM, SAVE_LIST_LENGTH
    from core.gameplay.wyporium import trades as wyporium_trades
    from core.gameplay.tail_fall.tail_fall import ANIMATION_SIZE as TAIL_FALL_ANIMATION_SIZE
    from core.maps.new_map_data import block_specs as new_map_blocks
    from core.gameplay.tail_fall.tail_fall import DATA_SIZE as TAIL_FALL_DATA_SIZE
    packed_last = (GAME_GUI, SHARED, PACKS, *(spec.key for spec in BUILT[:2]), ITEMS, new_weapon_room.FEATURE, GEAR,
                   FELYNE, BUBBLEBLIGHT, *(spec.key for spec in BUILT[2:]), MOVE_WATCH, TAIL_FALL,
                   GUI_FRAME_MARKS, INSTA_KILL, wyporium_trades.FEATURE, RARE_EXCHANGE, MEOWNSTER_SCRAP, MODERN_CAMERA,
                   MOD_SETTINGS, SPLIT_ROMFS, ASPECT_RATIO, WEAPON_TREE, NEW_MAP, BOLTREAVER_PULL, MISTY_FOG_DEBUG,
                   RADIAL_MENU, QUEST_TIMERS, MAP_SKILLS, ACTION_CANCEL, DAMAGE_MULTIPLIERS, JUKEBOX, LAUNCHER_FILES,
                   BETA_SIDECAR, GUARD_POINT, AUTOTARGET, TRAP_REMOVE, SPIRIT_GAUGE, QUEST_ROTATION, SKILL_MEMO,
                   MH4G_LAYOUTS, SMITHY_SKIP, RAGE_EXIT, DIFFICULTY, SEND_ALL_BOX, INSTANT_GATHER, TRADE_ICONS,
                   ULTIMATE, ULTIMATE_HEART, LAYERED_SETS, ULTIMATE_DEBUG, EAT_FAST, SCENE_SKIP, SEAMLESS_COOP,
                   CARAVAN_NET, STORY_CUTSCENES, STORY_NOTICES,
                   TRIO_DIAG, SYNC_DIAG, SOUND_LATCH, MEMORY_DIAG)
    from core.gameplay.difficulty.data import DATA_SIZE as DIFFICULTY_DATA_SIZE, FLOOR_MAX as DIFFICULTY_FLOOR_MAX
    specs = (
    # Makes the extension executable at the game's entry; placed with the first block in "ext"
    # (code_space.Layout.extend).
    BlockSpec("ext_bootstrap", "extension", "game/executable/ext_bootstrap.s", region="text_tail",
              scene=RESIDENT, resident="the bootstrap"),
    # The heap sizes at boot (game/executable/memory_boot.py): the hook's stub, the C and the rows the build fills
    BlockSpec("memory_boot_hook", MEMORY_BOOT, "game/executable/memory_boot_hook.s", region="ext",
              scene=RESIDENT, resident="the heap sizes at boot, before any scene"),
    BlockSpec("memory_boot", MEMORY_BOOT, "game/executable/memory_boot.c", region="ext",
              scene=RESIDENT, resident="the heap sizes at boot, before any scene"),
    BlockSpec("memory_boot_rows", MEMORY_BOOT, size=MEMORY_BOOT_ROWS_SIZE, region="ext",
              scene=RESIDENT, resident="the heap sizes at boot, before any scene"),
    # Where the save object's parts are in the game version (game/executable/save_base.py, save_layout.h): zero in the
    # update, the version's own words written by the rebase; every block that reads the save object reads it
    BlockSpec("save_layout", SAVE_LAYOUT, size=SAVE_LAYOUT_SIZE, region="ext",
              scene=RESIDENT, resident="every block that reads the save object, in any scene or pack"),
    BlockSpec("minimap_wrapper", "hud_scale", "interface/hud/minimap_wrapper.s", scene=QUEST),
    # The minimap icons the placement functions do not project (the zoomed area view's zoom and offsets, the
    # Everwood's fixed points, scaled) and its two floats (scale, 64 (1 - scale)), which
    # code_patch.patch_minimap_icons fills
    BlockSpec("minimap_zoom", "hud_scale", "interface/hud/minimap_zoom.c", region="ext", scene=QUEST),
    BlockSpec("minimap_zoom_data", "hud_scale", size=8, region="ext", scene=QUEST),
    # The talk windows at the HUD size only in a quest (each frame, after the GUI's pop-up update) and their data: the
    # quest game modes' bits and per window its name hash, its null's and the null's x, y and scale in a quest
    # (code_patch.patch_talk_size)
    BlockSpec("talk_size", "hud_scale", "interface/hud/talk_size.c", region="ext",
              scene=RESIDENT, resident="talk size (sMhMain's move)"),
    BlockSpec("talk_size_data", "hud_scale", size=4 + 6 * 20, region="ext",
              scene=RESIDENT, resident="talk size (sMhMain's move)"),
    BlockSpec("target_button", "touchless_target", "interface/hud/target_button.s",
              scene=RESIDENT, resident="text_tail page"),
    BlockSpec("dpad_filter", "touchless_target", "interface/hud/dpad_filter.s",
              scene=RESIDENT, resident="text_tail page"),
    BlockSpec("face_loader", "target_face", "interface/hud/face_loader.s", scene=RESIDENT, resident="text_tail page"),
    BlockSpec("face_free", "target_face", "interface/hud/face_free.s", scene=RESIDENT, resident="text_tail page"),
    BlockSpec("face_show", "target_face", "interface/hud/face_show.s", scene=RESIDENT, resident="text_tail page"),
    BlockSpec("face_params", "target_face", size=16,
              scene=RESIDENT, resident="text_tail page"),  # float x, y, scale (code_patch.face_params), dead shade
    BlockSpec("target_face", "target_face", "interface/hud/target_face.c", thumb=True,
              scene=RESIDENT, resident="text_tail page"),
    BlockSpec("new_game_skip", "skip_intro", "gameplay/new_game_skip/new_game_skip.s",
              scene=RESIDENT, resident="text_tail page"),
    BlockSpec("new_game_data", "skip_intro", size=0x64,
              scene=RESIDENT, resident="text_tail page"),  # gameplay/new_game_skip/new_game_skip.py, new_game_data()
    # skip_caravan_tutorial runs new_game_skip and then writes the caravan tutorial's results. text_tail is full: in the
    # extension, like fast_text, so no older block moves.
    BlockSpec("new_game_tutorial", "skip_caravan_tutorial", "gameplay/new_game_skip/new_game_tutorial.s", region="ext",
              scene=RESIDENT, resident="the title's new game"),
    BlockSpec("new_game_tutorial_data", "skip_caravan_tutorial", size=0x180, region="ext",
              scene=RESIDENT, resident="the title's new game"),  # caravan_tutorial_data()
    BlockSpec("cutscene_map_check", "intro_cutscenes", "gameplay/intro_cutscenes/cutscene_map_check.s",
              scene=RESIDENT, resident="text_tail page"),
    # In the extension, so the older blocks keep their places.
    BlockSpec("fast_text", "fast_text", "interface/fast_text/fast_text.s", region="ext",
              scene=RESIDENT, resident="texts in both scenes"),
    BlockSpec("fast_gathering", "fast_gathering", "gameplay/fast_gathering/fast_gathering.s", region="ext",
              scene=QUEST),
    # Holding A repeats it (gameplay/hold_a/hold_a.py): three entries, one for the hunter's
    # input and one for each panel that takes items one at a time. Resident: the field's A and the quest's rewards run
    # in a quest (B138)
    BlockSpec("hold_a", "hold_a", "gameplay/hold_a/hold_a.c", region="ext",
              scene=RESIDENT, resident="the hunter's A in town and quest, the quest's rewards and the claims (B138)"),
    # The system keyboard (interface/system_keyboard/system_keyboard.py): the poll
    # of the game's keyboard runs the 3DS system keyboard's applet
    BlockSpec("system_keyboard", "system_keyboard", "interface/system_keyboard/system_keyboard.c", region="ext",
              scene=RESIDENT, resident="chat in both scenes"),
    # Select and Start follow the game's option START (gameplay/select_kick/select_kick.py): two entries, one for the
    # SDK's pad step and one for the Game Menu's per-frame logic
    BlockSpec("select_kick", "select_kick", "gameplay/select_kick/select_kick.c", region="ext",
              scene=RESIDENT, resident="town and quest"),
    # START skips a slain monster's death camera (gameplay/death_camera_skip/death_camera_skip.py): one entry, for the
    # camera manager's call of a camera sequence's frame
    BlockSpec("death_camera_skip", "skip_death_camera", "gameplay/death_camera_skip/death_camera_skip.c", region="ext",
              scene=QUEST),
    # START does what the touch screen's Skip does (gameplay/intro_skip/intro_skip.py):
    # three entries, for the touch bar input's call of a button's frame and the event player's two calls of the sound
    # control
    BlockSpec("intro_skip", "skip_monster_intro", "gameplay/intro_skip/intro_skip.c", region="ext", scene=QUEST),
    # The virtual map of monster_routes (monsters/routes/patch.py): its hooks, its
    # (species, real map) entries (patch.ENTRY bytes each, patch.MAX_ENTRIES, plus the end marker) and their
    # translations (patch.TABLE bytes each, patch.MAX_TABLES).
    BlockSpec("virtual_map", "monster_routes", "monsters/routes/virtual_map.s", region="ext", scene=QUEST),
    BlockSpec("virtual_maps", "monster_routes", size=4 * 352 + 4, region="ext", scene=QUEST),
    BlockSpec("virtual_map_tables", "monster_routes", size=32 * 160, region="ext", scene=QUEST),
    # Layered Gear's looks applied, which run in town, quest and online (layered_selector.c: the hooks, the render, the
    # save; the units: the Felynes' looks felyne_looks.c, the online half layered_online.c, the switch, the Guild Card,
    # the item box's stubs layered_box.c) and its catalogs (equipment/layered/layered_equipment.py, layered_data(),
    # felyne_looks_data: felyne_looks.py). The screens only town runs are the block layered_town below.
    # 8-aligned: its size depends on its address mod 8 (alignment padding inside the C block).
    BlockSpec("layered_selector", "layered_equipment", "equipment/layered/layered_selector.c", region="ext", thumb=True,
              align=8, units=("equipment/layered/felyne_looks.c", "equipment/layered/layered_online.c",
                     "equipment/layered/layered_switch.c", "equipment/layered/layered_card.c",
                     "equipment/layered/layered_box.c", "equipment/layered/layered_sets_box.c"),
              scene=RESIDENT, resident="looks applied in town, quest and online"),
    # The Smithy's and the item box's Layered Gear screens, which only town runs (layered_menu.c: the entry, the menus,
    # the box's line; layered_forge.c: the forge-style screens; screen_kit.c). The one block that reads layered_rules
    # (tests/equipment/layered/test_layered_town.py). It calls the resident block by address (LAYERED_TOWN: long
    # calls), and the resident stubs call its eight entries (layered_menu.c, head), each an ARM function that does
    # nothing while the town's pack is out.
    # 8-aligned: its size depends on its address mod 8 (alignment padding inside the C block).
    BlockSpec("layered_town", "layered_equipment", "equipment/layered/layered_menu.c", thumb=True,
              align=8, defines=("LAYERED_TOWN=1",),
              units=("equipment/layered/layered_forge.c", "equipment/layered/layered_sets.c",
                     "equipment/layered/layered_sets_list.c", "interface/screen_kit/screen_kit.c"), scene=TOWN,
              entries=("layered_menu_names", "layered_open", "layered_update", "layered_box_commands",
                       "layered_box_entry", "layered_box_remove", "layered_box_frame", "layered_box_down",
                       "sets_word_hook=sets_column_line5")),
    BlockSpec("layered_data", "layered_equipment", size=0x9000, region="ext",
              scene=RESIDENT, resident="looks applied in town, quest and online"),
    # The Wyporium's Rare Materials Exchange: its menu line and screens (gameplay/wyporium/rare_exchange.c), and its
    # rows and pools (gameplay/wyporium/exchange_data.py). In the town's pack (the Wyporium is in the town scenes only),
    # loaded behind the town's loading screen: a screen pack of its own was read as the Wyporium's menu opened,
    # mid-play. Its five hooks are plain entry stubs that take the
    # game's own path while the pack is out
    BlockSpec("rare_exchange", RARE_EXCHANGE, "gameplay/wyporium/rare_exchange.c", thumb=True, align=8, scene=TOWN),
    BlockSpec("rare_exchange_data", RARE_EXCHANGE, size=0x1000, scene=TOWN),
    # The Meownster Hunters' extra item: the hook's code and the two item ids with their count (meownster_scrap.py)
    BlockSpec("meownster_scrap", MEOWNSTER_SCRAP, "gameplay/meownster_scrap/meownster_scrap.c", align=8, scene=TOWN),
    BlockSpec("meownster_scrap_data", MEOWNSTER_SCRAP, size=8, scene=TOWN),
    # A grey row's icon in the Wyporium's lists: the hook's code and the curated brightness, a float (trade_icons.py)
    BlockSpec("trade_icons", TRADE_ICONS, "gameplay/wyporium/trade_icons.c", align=8, scene=TOWN),
    BlockSpec("trade_icons_data", TRADE_ICONS, size=4, values=True, scene=TOWN),
    BlockSpec("felyne_looks_data", "layered_equipment", size=0x100, region="ext",
              scene=RESIDENT, resident="looks applied in town, quest and online"),
    # When each look appears and what it costs (equipment/layered/layered_rules.py): rules parallel to the catalogs of
    # layered_data, the Felyne rows, the recipes; 0x12000
    # since each look's zenny is a u32; 0x20000 since the search's index (search_index.py, 47 KB with XX's looks) is in
    # it (108 KB in all with XX's looks and no port, 116 KB with every port, December 2026; the rest for next ports).
    # 0x28000 since the run with XX's looks and every port in the pool takes 143,960 bytes (B614).
    BlockSpec("layered_rules", "layered_equipment", size=0x28000, scene=TOWN),
    # The descriptions of the ported monsters' new hunter gear (equipment/new_gear/gear_descriptions.py): the hook of
    # the two description readers and its
    # table (a word per Exp file, 35).
    BlockSpec("gear_desc", "ported_gear_texts", "equipment/new_gear/gear_desc.s", region="ext",
              scene=RESIDENT, resident="descriptions: town, quest, arena"),
    # MHGen's models (equipment/mhgen/tables.py, equipment/mhgen/equipment_pack.py): the gimmick donor hook and the
    # per-model tables moved to hold the pack's ids.
    BlockSpec("gimmick_donor", "mhgen_models", "equipment/mhgen/gimmick_donor.s", region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    BlockSpec("sound_number", "mhgen_models", "equipment/mhgen/sound_number.s", region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    BlockSpec("gimmick_donor_table", "mhgen_models", size=14 * 256, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    BlockSpec("cloth_tables", "mhgen_models", size=2 * 800, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),        # equipment_pack.CLOTH_IDS
    BlockSpec("armor_sound_tables", "mhgen_models", size=8 * 800, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),  # tables.ARMOR_SOUND_IDS
    BlockSpec("hair_tables", "mhgen_models", size=2 * 800 * 4, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),     # tables.HAIR_IDS
    BlockSpec("gun_effects", "mhgen_models", size=3 * 256, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),         # tables.EFFECT_TABLES
    BlockSpec("rod_effects", "mhgen_models", size=3 * 256, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    # tables.HAIR_ROW_ROOM rows of 0x70 bytes, plus the bytes to reach the game's row grid
    BlockSpec("hair_rows", "mhgen_models", size=224 * 0x70 + 0x70 - 4, region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    # XX's gimmick motions on the pack's weapons whose type MH4U lacks (equipment/mhgen/xx_gimmick.py): the C of the
    # load, release and frame hooks (ARM: the stubs call it), the stubs and the table of models, rules and paths
    BlockSpec("xx_gimmick", "mhgen_models", "equipment/mhgen/xx_gimmick.c", region="ext",
              scene=RESIDENT, resident="hunter models load and move in both scenes"),
    BlockSpec("xx_gimmick_stubs", "mhgen_models", "equipment/mhgen/xx_gimmick.s", region="ext",
              scene=RESIDENT, resident="hunter models load and move in both scenes"),
    BlockSpec("xx_gimmick_table", "mhgen_models", size=XX_GIMMICK_TABLE_SIZE, region="ext", values=True,
              scene=RESIDENT, resident="hunter models load and move in both scenes"),
    # MHGen's Felyne models at numbers of their own (equipment/mhgen/felyne_pack.py), FELYNE_IDS (337): the head and
    # body masks (FELYNE_IDS u16 each), the helm cloth bits (FELYNE_IDS
    # bytes) and the weapons' sound table (FELYNE_IDS pointers) moved
    # to hold the new numbers, and the new weapons' sound paths (SOUND_SLOT bytes per number from FIRST_MODEL to
    # FELYNE_IDS - 1)
    BlockSpec("felyne_head_masks", "felyne_models", size=2 * FELYNE_IDS, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_body_masks", "felyne_models", size=2 * FELYNE_IDS, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_head_cloth", "felyne_models", size=FELYNE_IDS, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_sound_table", "felyne_models", size=4 * FELYNE_IDS, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_sound_paths", "felyne_models", size=(FELYNE_IDS - FIRST_MODEL) * SOUND_SLOT, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    # A Felyne takes its body piece's skeleton (felyne_pack.patch_joints): the lobby's C function, two hooks' stubs
    BlockSpec("felyne_joints", "felyne_models", "equipment/mhgen/felyne_joints.c", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_joints_stubs", "felyne_models", "equipment/mhgen/felyne_joints.s", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    # A Felyne carries MH XX's weapons as MH XX does (felyne_pack.patch_weapon_hang; felyne_hang.py): the C of the
    # places and forms, the hooks' stubs and the block of places and forms (felyne_hang.BLOCK_SIZE)
    BlockSpec("felyne_hang", "felyne_models", "equipment/mhgen/felyne_hang.c", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_hang_stub", "felyne_models", "equipment/mhgen/felyne_hang.s", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_weapon_hangs", "felyne_models", size=FELYNE_HANG_SIZE, region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    # A Felyne shows its own coat and fur colour on an MH XX piece's skin patch (felyne_pack.patch_coats): the C of the
    # lobby's and the quest's colouring calls, the cutscene's stubs
    BlockSpec("felyne_coat", "felyne_models", "equipment/mhgen/felyne_coat.c", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    BlockSpec("felyne_coat_stubs", "felyne_models", "equipment/mhgen/felyne_coat.s", region="ext",
              scene=RESIDENT, resident="Palico models load in both scenes"),
    # New quests with ids of their own (gameplay/quests/new_quests.py): the availability
    # hook, its (id, unlocking quest) pairs, and the Gathering Hall's load list and the save's quest list moved to hold
    # the new ids (NEW_QUEST_ROOM at most, the free bits of the save)
    BlockSpec("quest_unlock", "new_quests", "gameplay/quests/quest_unlock.s", region="ext",
              scene=RESIDENT, resident="save and quest bits: both scenes"),
    BlockSpec("new_quest_unlocks", "new_quests", size=4 * (NEW_QUEST_ROOM + 1), region="ext",
              scene=RESIDENT, resident="save and quest bits: both scenes"),
    # the quests' special level: records of two u16 (quest id, level), the last zero (the SDK's quest_special_level)
    BlockSpec("quest_special_levels", "new_quests", size=4 * (NEW_QUEST_ROOM + 1), region="ext",
              scene=RESIDENT, resident="save and quest bits: both scenes"),
    # (the game's two words that name it are read by FUN_0069af48 and FUN_006b2280, under aVillage's move: read_in)
    BlockSpec("hall_quest_list", "new_quests", size=2 * (HALL_LIST_LENGTH + NEW_QUEST_ROOM + 2), scene=TOWN,
              read_in=(TOWN,)),
    # The Caravan's quests in the Hall (gameplay/caravan_hall/caravan_hall.py):
    # the four hooks' code (the Hall's quest list load, its table, its categories and the counter's rank cards, all
    # under aVillage's move), the row, the launcher's byte and the quest holder's field (resident: MH4G's own field is
    # a data word of the version, which the rebase writes in the executable only), and the combined load list (the
    # Hall's list as the run has it, then the Caravan's quests it lacks, 0-ended), which only that code names
    # (the code also draws the R panel and the orange marks, with the screen kit: caravan_hall_marks, a values block,
    # holds the panes' name hashes, the rule's quests and towns and the panel's place and lines)
    BlockSpec("caravan_hall", "caravan_hall", "gameplay/caravan_hall/caravan_hall.c", align=8, scene=TOWN,
              units=("interface/screen_kit/screen_kit.c",)),
    BlockSpec("caravan_hall_marks", "caravan_hall", size=CARAVAN_HALL_MARKS_SIZE, values=True, scene=TOWN),
    # the villages (the quest girl's counter with a room up): their town kinds (curated/difficulty.json caravan_hall)
    BlockSpec("caravan_hall_village", "caravan_hall", size=8, values=True, scene=TOWN),
    # the join card of the quest girl's counter in a village: its panes' hashes and its lines of each language
    BlockSpec("caravan_hall_card", "caravan_hall", size=CARAVAN_HALL_CARD_SIZE, values=True, scene=TOWN),
    # the villages' stage lists with the Quest Board's ui413 (village_lists.py), read as each area loads
    BlockSpec("caravan_hall_lists", "caravan_hall", size=CARAVAN_HALL_LISTS_SIZE, region="ext", scene=RESIDENT,
              resident="the stage lists' table entries of the villages point to it at every area's load"),
    BlockSpec("caravan_hall_data", "caravan_hall", size=8, region="ext", values=True, scene=RESIDENT,
              resident="a version's data word (MH4G's quest holder field), which the rebase writes in the executable"),
    BlockSpec("caravan_hall_list", "caravan_hall",
              size=2 * (HALL_LIST_LENGTH + NEW_QUEST_ROOM + CARAVAN_LIST_LENGTH + 1 + 3), values=True, scene=TOWN),
    # the Hall's list and the posted expeditions' three quests (gameplay/expedition_post/), for a console whose
    # Caravan in the Hall is off or absent
    BlockSpec("caravan_hall_expeditions", "caravan_hall",
              size=2 * (HALL_LIST_LENGTH + NEW_QUEST_ROOM + 3 + 1), values=True, scene=TOWN),
    # a village's load list: the count of the Caravan's own quests, the Caravan's table as the game has it, then the
    # Hall's quests it lacks, 0-ended (the quest girl's counter holds the game's quests, the posts find the Hall's)
    BlockSpec("caravan_hall_village_list", "caravan_hall",
              size=2 * (1 + CARAVAN_LIST_LENGTH + HALL_LIST_LENGTH + NEW_QUEST_ROOM + 1), values=True, scene=TOWN),
    # Seamless co-op (gameplay/seamless_coop/seamless_coop.py): the hunter messages'
    # mark, the motions sent to marked members outside the halls, the draw byte's place test and the Felynes outside
    # the halls; and the row's number
    BlockSpec("seamless_coop", SEAMLESS_COOP, "gameplay/seamless_coop/seamless_coop.c", region="ext",
              scene=RESIDENT, resident="the hunter messages' receiver, on the network's path"),
    BlockSpec("seamless_coop_data", SEAMLESS_COOP, size=4, region="ext", values=True, scene=RESIDENT,
              resident="read by the seamless_coop block's gates"),
    # The Caravan's quests unseen by players without the option (gameplay/caravan_hall/caravan_net.py): the capability
    # message 0x4D, the Quest Board's sends filtered member by member, the board's tick and the ticket's sends; and
    # what else the build has with the quests' filters
    BlockSpec("caravan_net", CARAVAN_NET, "gameplay/caravan_hall/caravan_net.c", region="ext",
              scene=RESIDENT, resident="the Quest Board's sends and the session's receiver, in the hall and a quest"),
    BlockSpec("caravan_net_data", CARAVAN_NET, size=CARAVAN_NET_DATA_SIZE, region="ext", values=True, scene=RESIDENT,
              resident="read by the caravan_net block"),
    # Village story cutscenes played together online (gameplay/story_cutscenes/story_cutscenes.py): the glue, the state
    # machine, the message 0x4E and the hooks' stubs; the START row's number and the waits
    BlockSpec("story_cutscenes", STORY_CUTSCENES, "gameplay/story_cutscenes/story_cutscenes.c", region="ext",
              units=("gameplay/story_cutscenes/story_machine.c", "gameplay/story_cutscenes/story_message.c",
                     "gameplay/story_cutscenes/story_cutscenes_stub.s"),
              scene=RESIDENT,
              resident="the session's receiver, on the network's path; the load's queue and a quest's event player"),
    BlockSpec("story_cutscenes_data", STORY_CUTSCENES, size=STORY_CUTSCENES_DATA_SIZE, region="ext", values=True,
              scene=RESIDENT, resident="read by the story_cutscenes block"),
    # What players are told while a story cutscene is played together (gameplay/story_cutscenes/notices.py): the
    # banner's frame and the lines it queues in the message box; the box's filler of our lines, which the box calls in
    # every scene; the layout's names and the texts
    BlockSpec("story_notices", STORY_NOTICES, "gameplay/story_cutscenes/story_notices.c", region="ext", scene=QUEST),
    BlockSpec("story_notices_fill", STORY_NOTICES, "gameplay/story_cutscenes/story_notices_fill.c", region="ext",
              scene=RESIDENT, resident="the message box's filler, which runs in every scene"),
    BlockSpec("story_notices_data", STORY_NOTICES, size=STORY_NOTICES_DATA_SIZE, region="ext", scene=QUEST),
    # Expeditions posted as quests (gameplay/expedition_post/expedition_post.py): the
    # board's post, the quest's start, its record, the join's gate (the town's pack) and the quest's rare-bit reads
    # (the quest scene stays in the executable); the row's number
    BlockSpec("expedition_post", EXPEDITION_POST, "gameplay/expedition_post/expedition_post.c", scene=TOWN,
              units=("interface/screen_kit/screen_kit.c",)),
    BlockSpec("expedition_post_quest", EXPEDITION_POST, "gameplay/expedition_post/expedition_post_quest.c",
              region="ext", scene=QUEST),
    BlockSpec("expedition_post_data", EXPEDITION_POST, size=EXPEDITION_POST_DATA_SIZE, values=True, scene=TOWN),
    BlockSpec("expedition_post_marks", EXPEDITION_POST, size=EXPEDITION_POST_MARKS_SIZE, values=True, scene=TOWN),
    BlockSpec("save_quest_list", "new_quests", size=2 * (SAVE_LIST_LENGTH + NEW_QUEST_ROOM + 2), region="ext",
              scene=RESIDENT, resident="save and quest bits: both scenes"),
    # the three instructions that address the save's cleared bits: positions 512-543 in one more word of the save data
    BlockSpec("quest_bits", "new_quests", "gameplay/quests/quest_bits.s", region="ext",
              scene=RESIDENT, resident="save and quest bits: both scenes"),
    # Black and Crimson Fatalis and Alatreon at low health (gameplay/monster_phases/monster_phases.py): their speed,
    # their World music by phase and the slain theme at the quest's end; the options and requests the patcher fills in
    # (8 bytes)
    BlockSpec("monster_phases", "monster_phases", "gameplay/monster_phases/monster_phases.s", region="ext",
              scene=QUEST),
    BlockSpec("monster_phase_options", "monster_phases", size=8, region="ext", scene=QUEST),
    # The monster stat table copied with the weak monsters' records past the game's 141 (monsters/stat_table.py): every
    # index a stat byte names, 32 bytes each
    BlockSpec("stat_table", "stat_records", size=32 * 256, region="ext",
              scene=RESIDENT, resident="five game .data words"),
    # The quest list's key quest marks (interface/key_quests/executable/key_quests.py):
    # the row refresh's hook stub, its C (which star a row shows), the marked quests ({u16 quest, u16 kind} and an end
    # mark) and the name hashes of the rows' star nulls (8 red, then 8 green: u32)
    BlockSpec("key_quests", "key_quests", "interface/key_quests/executable/key_quests.s", align=8, scene=TOWN),
    BlockSpec("key_quests_code", "key_quests", "interface/key_quests/executable/key_quests.c", scene=TOWN),
    BlockSpec("key_quest_ids", "key_quests", size=4 * (KEY_QUEST_ROOM + 1), scene=TOWN),
    BlockSpec("key_mark_hashes", "key_quests", size=64, scene=TOWN),
    # The Caravan's quest girl in a randomized game (interface/quest_counter/executable/quest_counter.py): the talk
    # function's hook
    BlockSpec("quest_counter", "quest_counter", "interface/quest_counter/executable/quest_counter.s", align=8,
              scene=TOWN),
    # Single-screen mode (interface/single_screen/executable/single_screen.py): the
    # draw order hook and its table of {name hash, priority offset} pairs, and the yes / no boxes moved to the top
    # screen while a prompt is open
    BlockSpec("single_screen_priority", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_priority.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    BlockSpec("single_screen_priorities", SINGLE_SCREEN, size=SINGLE_SCREEN_TABLE_SIZE, region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    BlockSpec("single_screen_prompt", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_prompt.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... the questions that leave the key hint on the touch screen: FUN_00298560's hook noting the help line, and the
    # prompt block's call answering the groups
    BlockSpec("single_screen_prompt_quiet", SINGLE_SCREEN,
              "interface/single_screen/executable/single_screen_prompt_quiet.c", region="ext", scene=RESIDENT,
              resident="every scene (title, town, quest)"),
    # ... the passes over the GUI's group list that the pad update's blocks make every frame (the prompt's, the town
    # minimap's, the guild card's): placed with the prompt block
    BlockSpec("single_screen_scan", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_scan.c",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the box's View Mode: the groups of the main GUI the
    # game GUI engine's draw keeps on the top screen while it is on
    BlockSpec("single_screen_view_keep", SINGLE_SCREEN, size=SINGLE_SCREEN_VIEW_KEEP_SIZE, region="ext",
              scene=RESIDENT, resident="the GUI engine's draw hook in every scene"),
    # ... and the Canteen's pay buttons driven with left / right: the pay choice's cursor step takes the pad's left and
    # right as up and down
    BlockSpec("single_screen_pay", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_pay.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the touch-panel layout B in every quest (interface/single_screen/executable/single_screen_layout.py): the
    # quest HUD's load of the saved panels asks
    # this block for the record, which hands it layout B when the record is not B and never writes the save, and the
    # HUD's search of record 0 for a panel's slot reads the HUD's runtime copy
    BlockSpec("single_screen_panels", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_panels.c",
              region="ext", scene=QUEST),
    # ... and the creation's Aceptar / AtrÃƒÂ¡s buttons driven with left / right: the menu cursor's call on the main
    # pages takes the pad's left and right as down and up on
    # the buttons
    BlockSpec("single_screen_creation_pad", SINGLE_SCREEN,
              "interface/single_screen/executable/single_screen_creation_pad.s", region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the character creation's camera: the hook of
    # the goal target x and its table of {target x, eye z} per camera mode
    BlockSpec("single_screen_creation", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_creation.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    BlockSpec("single_screen_creation_camera", SINGLE_SCREEN, size=CREATION_CAMERA_SIZE, region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the name boards (ui802) shown only on the pages the curated creation_boards names: the hook of the
    # creation menu's page change, with the pages' mask
    BlockSpec("single_screen_board", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_board.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the name keyboard's virtual finger (interface/single_screen/executable/single_screen_keyboard.py): the
    # hook in the keyboard's input manager, with the curated
    # key names and start point
    BlockSpec("single_screen_keyboard", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_keyboard.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the World Map opened and driven with the pad
    # (interface/single_screen/executable/single_screen_world_map.py):
    # chained into the pad update's call to single_screen_prompt, with the curated buttons
    BlockSpec("single_screen_world_map", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_world_map.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and its "[X] Map" hint (interface/single_screen/executable/single_screen_map_hint.py): chained in front, it
    # calls the world map block and shows or hides
    # the hint's group (the curated name's hash)
    BlockSpec("single_screen_map_hint", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_map_hint.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the town minimap on the top screen (interface/single_screen/executable/single_screen_minimap.py): chained
    # in front of the hint, it turns the map on and off
    # with the curated button (L), moves the map's groups and shows its own hint
    BlockSpec("single_screen_minimap", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_minimap.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the minimap in a Gathering Hall: called by the minimap block every frame, it shows and hides the map with
    # the game's own functions in the
    # hub states where the game hides it (0x12, 0x14)
    BlockSpec("single_screen_minimap_hall", SINGLE_SCREEN,
              "interface/single_screen/executable/single_screen_minimap_hall.c", region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the Palico menus' frames (interface/single_screen/executable/single_screen_frames.py): chained in front of
    # the minimap, it scales and moves the
    # frame null of each framed group by the curated scenes ... and the players' box
    # (interface/single_screen/executable/single_screen_players.c, a unit of this block): after the frames, it keeps the
    # hall's member list up while
    # the hunter walks ... and the town minimap's place name (interface/single_screen/executable/single_screen_label.c,
    # a unit of this block): after the players' box, it scales and
    # moves the name's frame null while its group is on the top screen
    BlockSpec("single_screen_frames", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_frames.c",
              region="ext",
              units=("interface/single_screen/executable/single_screen_players.c",
                     "interface/single_screen/executable/single_screen_label.c"),
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    BlockSpec("single_screen_frame_table", SINGLE_SCREEN, size=SINGLE_SCREEN_FRAME_TABLE_SIZE, region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    BlockSpec("single_screen_label_table", SINGLE_SCREEN, size=SINGLE_SCREEN_LABEL_TABLE_SIZE, region="ext",
              scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the guild card's groups on the top screen and its hint
    # (interface/single_screen/executable/single_screen_card_info.py): chained in front of the frames' block, it keeps
    # the card's groups on the top screen and
    # shows "[Y] Toggle Display" while the photo mode's Y acts
    BlockSpec("single_screen_card_info", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_card_info.s",
              region="ext", scene=RESIDENT, resident="every scene (title, town, quest)"),
    # ... and the Arena's team and weapon choice on the pad (interface/single_screen/executable/single_screen_arena.py):
    # a cursor between the weapon choice and the four buttons of
    # ui497, A pressing a button as a touch does, B closing the mode it opened; the button above each of the five weapon
    # sets is its table (5 bytes, padded)
    BlockSpec("single_screen_arena", SINGLE_SCREEN, "interface/single_screen/executable/single_screen_arena.c", align=8,
              scene=TOWN),
    BlockSpec("single_screen_arena_up", SINGLE_SCREEN, size=8, scene=TOWN),
    # The game GUI engine: every frame, before the render, it applies the arrangement to every GUI manager with absolute
    # values
    # (wrapper nulls' places, priorities), and the draw's view test draws a group in the screen its place names
    BlockSpec("game_gui_engine", GAME_GUI, "interface/game_gui/game_gui_engine.c", region="ext",
              scene=RESIDENT, resident="the GUI engine's frame hook (sMhMain's move) in every scene"),
    BlockSpec("game_gui_table", GAME_GUI, size=GAME_GUI_TABLE_SIZE, region="ext",
              scene=RESIDENT, resident="the GUI engine's frame hook (sMhMain's move) in every scene"),
    # The item wheel (interface/radial_menu/radial_menu.py): the
    # stub that stands in for the call of FUN_00b3d160 in the hunter's input update and calls the wheel, the wheel's
    # logic in C, and its data (curated radial_menu.json, the default items)
    BlockSpec("radial_stub", RADIAL_MENU, "interface/radial_menu/radial_stub.s", region="ext",
              scene=RESIDENT, resident="stubs and the editor (options screen)"),
    # 8-aligned: its size depends on its address mod 8 (alignment padding inside the C block).
    BlockSpec("radial_wheel", RADIAL_MENU, "interface/radial_menu/radial_wheel.c", region="ext", thumb=True, align=8,
              units=("interface/radial_menu/radial_draw.c", "interface/radial_menu/radial_craft.c"),
              scene=RESIDENT, resident="the quest's shared hooks, and the editor's preview (options screen)"),
    BlockSpec("radial_data", RADIAL_MENU, size=RADIAL_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the wheel's data"),
    BlockSpec("radial_draw_data", RADIAL_MENU, size=RADIAL_DRAW_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="read by radial_wheel"),
    # The Radial Menu's screens, Edit Slots and Configuration (interface/radial_menu/radial_editor.c; docs/interface/
    # radial_menu.md, "Editor"): Mod Settings (mod_settings.c) opens them from the wheel's row, in ARM; their texts
    BlockSpec("radial_editor", RADIAL_MENU, "interface/radial_menu/radial_editor.c", region="ext",
              scene=RESIDENT, resident="stubs and the editor (options screen)"),
    BlockSpec("radial_editor_data", RADIAL_MENU, size=RADIAL_EDITOR_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="stubs and the editor (options screen)"),
    # The trigger ZR: the stub that stands in for the pad
    # update's raw read (FUN_005b8460 in FUN_005b8284) and then lets radial_wheel.c take ZR's bit from the raw words
    BlockSpec("radial_pad_stub", RADIAL_MENU, "interface/radial_menu/radial_pad_stub.s", region="ext",
              scene=RESIDENT, resident="stubs and the editor (options screen)"),
    # Bubbleblight (gameplay/bubbleblight/bubbleblight.py): the
    # hunter's code (hit, status, tick, resets), and the entry points of the effects task (bubble_changed) and the large
    # bubbles (bubble_large), each in a block of its own
    BlockSpec("bubbleblight", BUBBLEBLIGHT, "gameplay/bubbleblight/bubbleblight.s", region="ext", scene=QUEST),
    BlockSpec("bubble_fx", BUBBLEBLIGHT, "gameplay/bubbleblight/bubble_fx.s", region="ext",
              scene=RESIDENT, resident="called by bubble_online"),
    BlockSpec("bubble_large", BUBBLEBLIGHT, "gameplay/bubbleblight/bubble_large.s", region="ext", scene=QUEST),
    # ... and the party list's status icon, one more entry of the rotating icon B (bubble_icon: the mask and the cell
    # hooks; bubble_icon_table: B's table copied with the bubbles' entry, 28 entries of 8 bytes)
    BlockSpec("bubble_icon", BUBBLEBLIGHT, "gameplay/bubbleblight/bubble_icon.s", region="ext", scene=QUEST),
    BlockSpec("bubble_icon_table", BUBBLEBLIGHT, size=28 * 8, region="ext", scene=QUEST),
    # ... and the other hunters' bubbles online: the local hunter's state into free bits of its status word, which the
    # game sends; the others' word into the look and the icon
    BlockSpec("bubble_online", BUBBLEBLIGHT, "gameplay/bubbleblight/bubble_online.c", region="ext",
              scene=RESIDENT, resident="the network callback"),
    # ... and the effect class's destructor freeing only its own slot of the effect manager, so that no look leaves
    # the manager's array while it lives
    BlockSpec("effect_slot", BUBBLEBLIGHT, "gameplay/bubbleblight/effect_slot.c", region="ext", scene=QUEST),
    # The ported MH Generations monsters (core/monsters/).
    # What they share (feature SHARED, in whenever one of them is on): MH Generations' effect player and its glue
    # (monsters/porting/mhgen_port.c), the ported monsters' records, the
    # player's classes' vtables and the placement carried from MH Generations' executable
    # (monsters/porting/proof_blocks.py shared_block_specs, product.py, proof_hook.place), and the new monster ids
    # (monsters/porting/new_id.py): their code (monsters/porting/new_id.c), the
    # factory's cases, the stubs and the id tables extended to 200 ids
    # The effect player, its placement and vtables are the port machinery's pack (PORT); the port records stay
    # resident (the new-id tables and the loader read them)
    *(BlockSpec(name, SHARED, source, size=size, align=align, region="ext" if name == PORT_TABLE else "auto",
                defines=shadow_defines() if source else (),     # the effect player's: the shadows' lead (curated)
                entries=MACHINERY_ENTRIES if source else (),
                **({"scene": RESIDENT, "resident": NEW_ID_WHY} if name == PORT_TABLE else {"scene": PORT}))
      for name, source, size, align in shared_block_specs()),
    *(BlockSpec(name, SHARED, source, size=size, region="ext", defines=LOADER_DEFINES if source else (),
                scene=RESIDENT, resident=NEW_ID_WHY)
      for name, source, size in new_id_blocks()),     # new_id.c with the packs' loader's call (pack_loader.c)
    # The ported monsters' pages of the hunting log: the stub that opens a page once its monster was hunted or captured
    # (gameplay/hunting_log/hunting_log.py)
    BlockSpec("hunting_log_unlock", "hunting_log", size=52, region="ext",
              scene=RESIDENT, resident="the hunting log's unlock (save data)"),     # hunting_log.UNLOCK_STUB bytes
    # The hunt records of the monster ids 128-255 in Heavenfall's own save file (core/monsters/porting/hf_records.py):
    # their code, and the stubs the patcher fills (the nine
    # functions' entries and the four hooks of the save)
    BlockSpec("hf_records_code", SHARED, "monsters/porting/hf_records.c", region="ext", defines=RECORDS_DEFINES,
              scene=RESIDENT,
              resident="new-id tables read by the game (quest board, guild card, quest load), the loader"),
    BlockSpec("hf_records_stubs", SHARED, size=RECORDS_STUBS, region="ext",
              scene=RESIDENT,
              resident="new-id tables read by the game (quest board, guild card, quest load), the loader"),
    # Motion list 9 of a ported monster's variant (core/monsters/porting/motion_places.py): the function uEnemy's
    # resource setup calls for each motion list place, and the run's bases'
    # variants blocks it reads
    BlockSpec("motion_places_code", SHARED, "monsters/porting/motion_places.c", region="ext", defines=PLACES_DEFINES,
              scene=RESIDENT,
              resident="new-id tables read by the game (quest board, guild card, quest load), the loader"),
    BlockSpec("motion_places_bases", SHARED, size=places_table_size(BUILT), region="ext",
              scene=RESIDENT,
              resident="new-id tables read by the game (quest board, guild card, quest load), the loader"),
    # Each one's own (feature his spec's key, for each of spec.BUILT, Mizutsune's for his probes;
    # proof_blocks.monster_block_specs): his class's code (Alatreon's monsters/alatreon/alatreon.c, Mizutsune's
    # monsters/mizutsune/mizutsune.c) and the data the patcher fills (product.py): his id, his vtable (97 slots), his
    # break thresholds, his resource and carve sets, his shells' points, his data from his MH Generations module,
    # the paths of his etd / emd, his PEL / PSL / tied sounds images and their resource objects, his shell files
    # as MH Generations' loaders leave them (one image in place per kind, and their rShells' addresses) and his
    # shell classes' vtables (monsters/porting/shell_data.py)
    # (a pack's leader and the small monsters he leads get the pack's numbers as macros: porting/called_small.py)
    # They are his pack, out of the executable (PACK_SLOTS), but for the few proof_blocks.resident_names keeps; the
    # game enters his pack through his base's resident entry stubs (spec.entries_block, game/executable/packs.py)
    *(BlockSpec(name, spec.key, source, size=size, align=align,
                region="ext" if name in resident_names(spec) else "auto",
                units=spec.code_units if name == spec.code_block else (),
                defines=pack_defines(spec.id) if name == spec.code_block else (),
                **({"scene": RESIDENT, "resident": "read by every monster's motion setup, or the next port's "
                    "construct (proof_blocks.resident_names)"} if name in resident_names(spec)
                   else {"scene": spec.key}))
      for spec in BUILT for name, source, size, align in monster_block_specs(spec)),
    *(BlockSpec(spec.entries_block, spec.key, size=entries_size(spec, PACK_STUB_SIZE), region="ext",
                scene=RESIDENT, resident="the game's entries into his pack (the stubs fall back while it is out)")
      for spec in BUILT if not spec.is_variant),
    # The packs' machinery: the loader's table (pack_table.h),
    # filled by monsters/porting/product.py for the run's packs
    BlockSpec("pack_table", PACKS, size=pack_table_size(NEW_IDS), region="ext",
              scene=RESIDENT, resident="the packs' loader reads it at a quest's load and at the scene gate"),
    # and the loader over it ("As built: P2 loader"; game/executable/pack_loader.py), resident with the ported
    # monsters' shared blocks
    BlockSpec("pack_loader", SHARED, "monsters/porting/pack_loader.c", region="ext",
              defines=NEW_ID_DEFINES + (f"PORT_PACK_SLOT={PACK_SLOTS[PORT]}", f"TOWN_PACK_SLOT={PACK_SLOTS[TOWN]}"),
              units=("monsters/porting/pack_guard.s",),
              scene=RESIDENT, resident="the packs' loader and the scene gate: a quest's load and every area's start"),
    # The stubs of the game's hooks into the port machinery's pack (code_space.Layout.hook writes one per hook whose
    # target is in the pack: HOOK_STUBS), resident: the game reaches those sites in every scene
    *(BlockSpec(block, PACKS, size=PACK_STUB_SIZE * room, region="ext",
                scene=RESIDENT, resident="the game's hooks into a pack: they fall back to the game while it is out")
      for block, room in HOOK_STUBS.values()),
    # Mizutsune's Bubbleblight on the hunter (gameplay/bubbleblight/bubble_fx.py): the paths of the two effect lists
    # that list 1's null words get. Feature the key of
    # the first monster that has Bubbleblight: packed with his blocks.
    *(BlockSpec(BUBBLE_FX_BLOCK, spec.key, size=BUBBLE_FX_SIZE, region="ext",
                scene=RESIDENT, resident="the hunter's effect lists, read by bubble_fx (bubble_online)")
      for spec in [next((one for one in BUILT if one.bubbleblight), None)] if spec is not None),
    # ... and the large bubbles' bind in the hunter's code (gameplay/bubbleblight/bubble_bind.py): the entry the small
    # bubbles' code calls, the motion
    # remap and the reaction guard
    *(BlockSpec(BUBBLE_BIND_BLOCK, spec.key, "gameplay/bubbleblight/bubble_bind.s", region="ext", scene=QUEST)
      for spec in [next((one for one in BUILT if one.bubbleblight), None)] if spec is not None),
    # The ported monsters' new items (equipment/new_gear/new_items.py):
    # the item table copied with room for item_data.MAX_NEW_ITEMS records, the 17 icon tints, the code that gives a new
    # id an "ever obtained" bit and the u16 bit numbers it reads (one per new id), and the carve lists: the pointer
    # array copied with room for MAX_CARVE_TABLES windows of four, and the lists they point to
    BlockSpec("item_table", ITEMS, size=item_data.TABLE_BYTES, region="ext", values=True,
              scene=RESIDENT, resident="the item table: 130 game words over the whole game"),
    BlockSpec("item_colours", ITEMS, size=4 * len(item_data.COLOURS), region="ext", values=True,
              scene=RESIDENT, resident="the item table: 130 game words over the whole game"),
    BlockSpec("item_obtained", ITEMS, "equipment/new_gear/item_obtained.s", region="ext",
              scene=RESIDENT, resident="the item table: 130 game words over the whole game"),
    BlockSpec("item_obtained_bits", ITEMS, size=2 * item_data.MAX_NEW_ITEMS, region="ext", values=True,
              scene=RESIDENT, resident="the item table: 130 game words over the whole game"),
    BlockSpec("carve_pointers", ITEMS, size=item_data.CARVE_POINTER_BYTES, region="ext", scene=QUEST),
    BlockSpec("carve_lists", ITEMS, size=item_data.CARVE_LIST_BYTES, region="ext", values=True, scene=QUEST),
    # the part-break reward lists (equipment/new_gear/new_breaks.py): the pointer array copied with room for
    # MAX_BREAK_TABLES places of BREAK_TABLE_ENTRIES entries, and the lists they point to
    BlockSpec("break_pointers", ITEMS, size=item_data.BREAK_POINTER_BYTES, region="ext", scene=QUEST),
    BlockSpec("break_lists", ITEMS, size=item_data.BREAK_LIST_BYTES, region="ext", values=True, scene=QUEST),
    # What the ported monsters bring, packed after them: new hunter weapons (equipment/new_gear/new_weapons.py; docs/
    # equipment_data.md, "New weapons"): the hooks of the readers of the weapon tables, a row per equipment type,
    # the new stat and upgrade records (new_weapon_room.ROOM per class) and the new sharpness profiles
    BlockSpec("new_weapon_code", new_weapon_room.FEATURE, "equipment/new_gear/new_weapons.s", region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    BlockSpec("new_weapon_rows", new_weapon_room.FEATURE, size=new_weapon_room.ROWS_BYTES, region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    BlockSpec("new_weapon_stats", new_weapon_room.FEATURE, size=new_weapon_room.STATS_BYTES, region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    BlockSpec("new_weapon_upgrades", new_weapon_room.FEATURE, size=new_weapon_room.UPGRADE_BYTES, scene=TOWN),
    BlockSpec("new_sharpness", new_weapon_room.FEATURE, size=new_weapon_room.SHARPNESS_BYTES, region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    # The save's marks of the new ids past a class's own bits (equipment/new_gear/weapon_marks.py; docs/equipment/
    # equipment_data.md, "The save"): the function that gives an id its bit, its table and the six accessors' stubs
    BlockSpec("weapon_marks_code", new_weapon_room.FEATURE, "equipment/new_gear/weapon_marks.c", region="ext",
              defines=new_weapon_room.MARK_DEFINES,
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    BlockSpec("weapon_marks_table", new_weapon_room.FEATURE, size=new_weapon_room.MARK_TABLE_BYTES, region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    BlockSpec("weapon_marks_stubs", new_weapon_room.FEATURE, size=new_weapon_room.MARK_STUBS_BYTES, region="ext",
              scene=RESIDENT, resident="stats and hooks reached from town and quest"),
    # The ported monsters' hunter equipment (equipment/new_gear/new_armor.py, new_recipes.py): the armor lookup's and
    # the create recipes' hooks; the new armor records (gear.ARMOR_ROOM per part, parts in layout.ARMOR_PARTS order) and
    # each type's first new id and table base; the new create recipes (gear.*_RECIPE_ROOM) and the runs where they sit
    # in the game's lists
    BlockSpec("new_armor", GEAR, "equipment/new_gear/new_armor.s", region="ext",
              scene=RESIDENT, resident="armor records read in both scenes"),
    BlockSpec("new_recipes", GEAR, "equipment/new_gear/new_recipes.s", align=8, scene=TOWN),
    BlockSpec("gear_armor_new", GEAR, size=gear.ARMOR_NEW_BYTES, region="ext",
              scene=RESIDENT, resident="armor records read in both scenes"),
    BlockSpec("gear_armor_records", GEAR, size=gear.ARMOR_RECORDS_BYTES, region="ext",
              scene=RESIDENT, resident="armor records read in both scenes"),
    BlockSpec("gear_armor_runs", GEAR, size=gear.RUNS_BYTES, scene=TOWN),
    BlockSpec("gear_weapon_runs", GEAR, size=gear.RUNS_BYTES, scene=TOWN),
    BlockSpec("gear_armor_recipes", GEAR, size=gear.ARMOR_RECIPE_ROOM * gear.RECIPE_RECORD, scene=TOWN),
    BlockSpec("gear_weapon_recipes", GEAR, size=gear.WEAPON_RECIPE_ROOM * gear.RECIPE_RECORD, scene=TOWN),
    # New Felyne gear (equipment/new_gear/new_felyne.py): the
    # bodies' and heads' stats and the body and weapon recipes, moved here with room for the new pieces
    # (felyne_data.block_specs). The recipes are the town's: the game's two words that name them are read by
    # FUN_002f80c0, under the lobby's facilities (read_in)
    *(BlockSpec(name, FELYNE, size=size,
                **({"scene": TOWN, "read_in": (TOWN,)} if name.endswith("_recipes") else
                   {"region": "ext", "scene": RESIDENT, "resident": "stats, marks and save: both scenes"}))
      for name, size in felyne_blocks()),
    # The save's marks of the Felyne ids past the window (equipment/new_gear/felyne_marks.py; docs/equipment/
    # equipment_data.md, "What the save keeps"): the function that gives an id its bit, its table (the ids marked in
    # the hunters' equipment arrays) and the four places' stubs
    BlockSpec("felyne_marks_code", FELYNE, "equipment/new_gear/felyne_marks.c", region="ext",
              defines=FELYNE_MARK_DEFINES, scene=RESIDENT, resident="stats, marks and save: both scenes"),
    BlockSpec("felyne_marks_table", FELYNE, size=FELYNE_MARK_TABLE_BYTES, region="ext",
              scene=RESIDENT, resident="stats, marks and save: both scenes"),
    BlockSpec("felyne_marks_stubs", FELYNE, "equipment/new_gear/felyne_marks.s", region="ext",
              scene=RESIDENT, resident="stats, marks and save: both scenes"),
    # A Felyne wearing a new piece is written to the save file wearing a Derring piece, and the real one is put back at
    # load (gameplay/felyne_save/felyne_save.py): both
    # hooks and their table
    BlockSpec("felyne_save", FELYNE, "gameplay/felyne_save/felyne_save.s", region="ext",
              scene=RESIDENT, resident="stats, marks and save: both scenes"),
    # The area move watchdog of monster_routes and the ported monsters (monsters/routes/patch.py): the hook, and the
    # limit in frames it counts a move up to
    BlockSpec("area_move_watch", MOVE_WATCH, "monsters/routes/area_move_watch.s", region="ext", scene=QUEST),
    BlockSpec("area_move_limit", MOVE_WATCH, size=4, region="ext", scene=QUEST),
    # A ported monster's severed tail (gameplay/tail_fall/tail_fall.py): the two hooks in the cut piece's update, the
    # monster's id with the motion's keys as floats, and the name
    # of the material animation that cools the piece
    BlockSpec("tail_fall", TAIL_FALL, "gameplay/tail_fall/tail_fall.c", region="ext", scene=QUEST),
    BlockSpec("tail_fall_data", TAIL_FALL, size=TAIL_FALL_DATA_SIZE, region="ext", scene=QUEST),
    BlockSpec("tail_fall_animation", TAIL_FALL, size=TAIL_FALL_ANIMATION_SIZE, region="ext", scene=QUEST),
    # The recording probe's wrapper of the frame's wait for the GPU (tools/ui/ui_probe.py, patch_frame_marks): it keeps
    # the variable gui_frame_marks
    BlockSpec("gui_frame_marks_probe", GUI_FRAME_MARKS, "interface/game_gui/gui_frame_marks.s", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # The debug cheat insta kill (cheats/cheats.py): the hunter's attack
    # multiplied and capped, and its two words (multiplier, cap) from curated gui_presets.json
    BlockSpec("insta_kill", INSTA_KILL, "cheats/insta_kill.c", region="ext", scene=QUEST),
    BlockSpec("insta_kill_data", INSTA_KILL, size=8, region="ext", scene=QUEST),
    # The Wyporium's trade table with the trades of MH XX's new materials (gameplay/wyporium/trades.py): the game's
    # rows, the new ones and the terminator, with
    # room for one new row per material. The game's words that name it are read by the Wyporium (FUN_009b6d84,
    # FUN_00a53160) and aVillage's loading (FUN_009dd4c8), all the town's (read_in)
    BlockSpec(wyporium_trades.BLOCK, wyporium_trades.FEATURE, size=wyporium_trades.BLOCK_SIZE, scene=TOWN,
              read_in=(TOWN,)),
    # Whether a row of the table is open (gameplay/wyporium/trade_rows.c): a new row opens with its rank, by the lists
    # of what opens each rank (trades.py, `rows_data`)
    BlockSpec(wyporium_trades.CODE_BLOCK, wyporium_trades.FEATURE, "gameplay/wyporium/trade_rows.c", align=8,
              scene=TOWN),
    BlockSpec(wyporium_trades.DATA_BLOCK, wyporium_trades.FEATURE, size=wyporium_trades.DATA_SIZE, scene=TOWN),
    # The aspect ratios (cheats/aspect_ratio.py): the hooks' stubs, the logic, the factors
    BlockSpec("mod_settings_stub", MOD_SETTINGS, "interface/mod_settings/mod_settings_stub.s", region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    BlockSpec("mod_settings_code", MOD_SETTINGS, "interface/mod_settings/mod_settings.c", region="ext",
              units=("interface/mod_settings/aspect_list.c", "interface/mod_settings/mod_options.c",
                     "interface/mod_settings/option_list.c", "interface/appearance_peek/appearance_peek.c",
                     "interface/screen_kit/screen_kit.c", "interface/mod_settings/touch_rows.c",
                     "interface/hud_elements/hud_elements.c", "interface/hud_elements/hud_editor.c",
                     "interface/hud_elements/hud_elements_stub.s"),
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    BlockSpec("mod_settings_data", MOD_SETTINGS, size=MOD_SETTINGS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    BlockSpec("mod_options_stub", MOD_SETTINGS, "interface/mod_settings/mod_options_stub.s", region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    BlockSpec("mod_options_data", MOD_SETTINGS, size=MOD_OPTIONS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    BlockSpec("mod_raw_table", MOD_SETTINGS, size=MOD_RAW_TABLE_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    # Change Appearance at every item box: the town's stage lists with ui415 (box_appearance.py)
    BlockSpec("box_appearance_lists", MOD_SETTINGS, size=BOX_APPEARANCE_LISTS_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    # Holding L in Change Appearance hides the interface (interface/appearance_peek/appearance_peek.py): the cue's
    # names, word and priority
    BlockSpec("appearance_peek_data", MOD_SETTINGS, size=APPEARANCE_PEEK_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    # HUD Layout's data (interface/hud_elements/hud_elements.py data_block): its code is units of mod_settings_code;
    # the card file's hooks run at every save and load of a hunter
    BlockSpec("hud_elements_data", MOD_SETTINGS, size=HUD_ELEMENTS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the card file's hooks at every save and load; the editor opened from a quest"),
    BlockSpec("aspect_list_data", MOD_SETTINGS, size=ASPECT_LIST_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    # The page's rows for the touch screen's buttons (interface/mod_settings/touch_rows.py): their texts, the wait, the
    # switch's button
    BlockSpec("touch_rows_data", MOD_SETTINGS, size=TOUCH_ROWS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the options' gates of every scene; settings screen opened from town and quest"),
    # The split title's RomFS (install/title/split_romfs.py): the mount, the game data's open and the lookup, and the
    # game's nn::fs::FileStream::TryInitialize with its first instruction (the lookup's hook takes it)
    BlockSpec("split_romfs", SPLIT_ROMFS, "install/title/split_romfs.c", region="ext",
              scene=RESIDENT, resident="every file open"),
    BlockSpec("split_romfs_stub", SPLIT_ROMFS, "install/title/split_romfs_stub.s", region="ext",
              scene=RESIDENT, resident="every file open"),
    BlockSpec("aspect_stub", ASPECT_RATIO, "cheats/aspect_stub.s", region="ext",
              scene=RESIDENT, resident="every scene"),
    BlockSpec("aspect_code", ASPECT_RATIO, "cheats/aspect_ratio.c", region="ext",
              scene=RESIDENT, resident="every scene"),
    BlockSpec("aspect_data", ASPECT_RATIO, size=ASPECT_DATA_SIZE, region="ext", scene=RESIDENT, resident="every scene"),
    BlockSpec("aspect_anchors", ASPECT_RATIO, size=ASPECT_ANCHORS_SIZE, region="ext",
              scene=RESIDENT, resident="every scene"),
    BlockSpec("damage_numbers_stub", DAMAGE_NUMBERS, "interface/damage_numbers/damage_numbers_stub.s", region="ext",
              scene=RESIDENT, resident="entry stub"),
    BlockSpec("damage_numbers_code", DAMAGE_NUMBERS, "interface/damage_numbers/damage_numbers.c", region="ext",
              scene=QUEST),
    BlockSpec("damage_numbers_data", DAMAGE_NUMBERS, size=DAMAGE_NUMBERS_DATA_SIZE, region="ext", scene=QUEST),
    # The C-stick turns the camera and the aims analogically: the entries for FUN_00b3cc64's question "is the C-stick
    # tilted", for the cameras' calls of FUN_00bfd028 and for the aim's hooks in FUN_00b2041c, and the curated tuning
    # (modern_camera.py data_block)
    BlockSpec(MODERN_CAMERA, MODERN_CAMERA, "gameplay/modern_camera/modern_camera.c", region="ext",
              defines=(f"DATA_SIZE={MODERN_CAMERA_DATA_SIZE}", f"STATE_SIZE={MODERN_CAMERA_STATE_SIZE}"),
              scene=RESIDENT, resident="the camera in both scenes"),
    BlockSpec("modern_camera_data", MODERN_CAMERA, size=MODERN_CAMERA_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the camera in both scenes"),
    BlockSpec("quest_layouts_stub", QUEST_LAYOUTS, "interface/quest_layouts/quest_layouts_stub.s", region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("quest_layouts_code", QUEST_LAYOUTS, "interface/quest_layouts/quest_layouts.c", region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("quest_layouts_data", QUEST_LAYOUTS, size=QUEST_LAYOUTS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("horn_songs_code", HORN_SONGS, "interface/horn_songs/horn_songs.c", region="ext", scene=QUEST),
    BlockSpec("horn_songs_data", HORN_SONGS, size=HORN_SONGS_DATA_SIZE, region="ext", scene=QUEST),
    BlockSpec("world_sharpness_code", WORLD_SHARPNESS, "interface/world_sharpness/world_sharpness.c", region="ext",
              scene=QUEST),
    BlockSpec("world_sharpness_data", WORLD_SHARPNESS, size=WORLD_SHARPNESS_DATA_SIZE, region="ext", scene=QUEST),
    BlockSpec("ultimate_ring_code", ULTIMATE_RING, "gameplay/ultimate/ring.c", region="ext", scene=QUEST),
    BlockSpec("ultimate_ring_data", ULTIMATE_RING, size=ULTIMATE_RING_DATA_SIZE, region="ext", scene=QUEST),
    BlockSpec("item_marks_stub", ITEM_MARKS, "interface/item_marks/item_marks_stub.s", region="ext",
              scene=RESIDENT, resident="item icons in town and quest"),
    BlockSpec("item_marks_code", ITEM_MARKS, "interface/item_marks/item_marks.c", region="ext",
              scene=RESIDENT, resident="item icons in town and quest"),
    BlockSpec("item_marks_data", ITEM_MARKS, size=ITEM_MARKS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="item icons in town and quest"),
    # 8-aligned: a Thumb block's size depends on its address mod 8
    # In the town's pack (the Smithy is in the town scenes only), loaded behind the town's loading screen: a screen pack
    # of its own was read at the Smithy's first frame, and on an emulator its instruction-cache flush (svc 0x94) drops
    # every compiled translation, a stutter there. Its entries fall back to the game's own path
    # while the pack is out. The Smithy's state jump table's word 7 names weapon_tree_smithy_update's resident stub,
    # never the pack: a recompiler that does not read the mod's manifest takes the table whole when it builds (B398)
    BlockSpec("weapon_tree", WEAPON_TREE, "interface/weapon_tree/weapon_tree.c", thumb=True, align=8,
              units=("interface/screen_kit/screen_kit.c",), scene=TOWN,
              entries=("weapon_tree_entry=forge_join", "weapon_tree_upgrade=smithy_upgrade_game",
                       "weapon_tree_smithy_frame=smithy_tail_game", "weapon_tree_smithy_update=smithy_done")),
    BlockSpec("weapon_tree_data", WEAPON_TREE, size=WEAPON_TREE_DATA_SIZE, scene=TOWN),
    # The new map numbers 28 and 29 (maps/new_map.py): the sound bank's and map piece's switch stubs, the 20 map tables
    # grown to 30 entries and each new map's strings, lists and minimap records
    *(BlockSpec(name, NEW_MAP, source, size=size, region="ext",
                **({"scene": RESIDENT, "resident": NEW_MAP_RESIDENT[name]} if name in NEW_MAP_RESIDENT else
                   {"scene": QUEST}))
      for name, source, size in new_map_blocks()),
    # The new map's fog cycle: ColorFog's slot 10 and its data (each area's distances, the loop, the veils' levels)
    BlockSpec("misty_fog_cycle_code", NEW_MAP, "maps/misty_peaks/fog_cycle.c", region="ext", scene=QUEST),
    BlockSpec("misty_fog_cycle_data", NEW_MAP, size=FOG_CYCLE_DATA_SIZE, region="ext", scene=QUEST),
    # Boltreaver Astalos' pulling ball on the hunter: the hooks' code (its variable, boltreaver_pull_state, is the
    # extension's)
    # (16-aligned in the pack: ld's long-branch veneers back into the game are aligned, so its size depends on its
    # address modulo 16, which a pack's start, where it is first linked, has 0)
    BlockSpec("boltreaver_pull", BOLTREAVER_PULL, "gameplay/boltreaver_pull/boltreaver_pull.c", align=16, scene=PORT),
    # The cheats Interruptible Flex and Whetstone Sharpening Cancel: the hunter's update's call of the action's frame,
    # and the two Mod Settings options' ids (action_cancel.py action_cancel_data)
    BlockSpec("action_cancel", ACTION_CANCEL, "cheats/action_cancel/action_cancel.c", region="ext",
              scene=RESIDENT, resident="the hunter (town and quest)"),
    BlockSpec("action_cancel_data", ACTION_CANCEL, size=ACTION_CANCEL_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the hunter (town and quest)"),
    # The damage multipliers: the hooks' stubs, the C and each row's option (damage_multipliers.py multipliers_data)
    BlockSpec("damage_multipliers_stub", DAMAGE_MULTIPLIERS, "cheats/damage_multipliers/damage_multipliers_stub.s",
              region="ext", scene=RESIDENT, resident="the hunter's health and a hit on a monster (town and quest)"),
    BlockSpec("damage_multipliers", DAMAGE_MULTIPLIERS, "cheats/damage_multipliers/damage_multipliers.c",
              region="ext", scene=RESIDENT, resident="the hunter's health and a hit on a monster (town and quest)"),
    BlockSpec("damage_multipliers_data", DAMAGE_MULTIPLIERS, size=DAMAGE_MULTIPLIERS_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the hunter's health and a hit on a monster (town and quest)"),
    # Charge Blade Guard Point: the action start's stub, the C and the row's option (guard_point.py guard_point_data)
    BlockSpec("guard_point_stub", GUARD_POINT, "cheats/guard_point/guard_point_stub.s", region="ext",
              scene=RESIDENT, resident="the hunter's action start (town and quest)"),
    BlockSpec("guard_point", GUARD_POINT, "cheats/guard_point/guard_point.c", region="ext",
              scene=RESIDENT, resident="the hunter's action start (town and quest)"),
    BlockSpec("guard_point_data", GUARD_POINT, size=GUARD_POINT_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the hunter's action start (town and quest)"),
    # Autotarget: the entries for the quest camera's call of FUN_00bfd028 and the hunter loop's call of FUN_00b17260,
    # and the curated tuning (autotarget.py data_block)
    BlockSpec(AUTOTARGET, AUTOTARGET, "interface/autotarget/autotarget.c", region="ext",
              defines=(f"DATA_SIZE={AUTOTARGET_DATA_SIZE}", f"STATE_SIZE={AUTOTARGET_STATE_SIZE}"),
              scene=RESIDENT, resident="the quest camera and the hunter's input in both scenes"),
    BlockSpec("autotarget_data", AUTOTARGET, size=AUTOTARGET_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the quest camera and the hunter's input in both scenes"),
    # Remove Traps (gameplay/trap_remove/trap_remove.py): the hunter's update's call of
    # the transition list's walk, the trap setting's frame 190, the balloon's choice and its request, and the curated
    # reach (trap_remove.py trap_remove_data)
    BlockSpec("trap_remove", TRAP_REMOVE, "gameplay/trap_remove/trap_remove.c", region="ext",
              defines=(f"STATE_SIZE={TRAP_REMOVE_STATE_SIZE}",),
              scene=RESIDENT, resident="the hunter's update and the HUD's balloon (town and quest)"),
    BlockSpec("trap_remove_data", TRAP_REMOVE, size=TRAP_REMOVE_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the hunter's update and the HUD's balloon (town and quest)"),
    # Long Sword Spirit Gauge (P3rd): the entries of the Long Sword gauge's level drop and of a hit's level gain, the
    # row's option and the curated times (spirit_gauge.py spirit_gauge_data)
    BlockSpec("spirit_gauge", SPIRIT_GAUGE, "cheats/spirit_gauge/spirit_gauge.c", region="ext",
              scene=RESIDENT, resident="the Long Sword's gauge each frame and a hit on a monster (town and quest)"),
    BlockSpec("spirit_gauge_data", SPIRIT_GAUGE, size=SPIRIT_GAUGE_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the Long Sword's gauge each frame and a hit on a monster (town and quest)"),
    # Quest Rotation Stabilizer: the two branches' stub, the C that asks the row and the row's option
    # (quest_rotation.py quest_rotation_data)
    BlockSpec("quest_rotation_stub", QUEST_ROTATION, "cheats/quest_rotation/quest_rotation_stub.s", region="ext",
              scene=RESIDENT, resident="the quest counter's list of Advanced Quests (town)"),
    BlockSpec("quest_rotation", QUEST_ROTATION, "cheats/quest_rotation/quest_rotation.c", region="ext",
              scene=RESIDENT, resident="the quest counter's list of Advanced Quests (town)"),
    BlockSpec("quest_rotation_data", QUEST_ROTATION, size=QUEST_ROTATION_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the quest counter's list of Advanced Quests (town)"),
    # Skip Smithy Forging Animation: the four calls' stub, the C that asks the row and the row's option
    # (smithy_skip.py smithy_skip_data)
    BlockSpec("smithy_skip_stub", SMITHY_SKIP, "cheats/smithy_skip/smithy_skip_stub.s", region="ext",
              scene=RESIDENT, resident="the Smithy's purchases (town)"),
    BlockSpec("smithy_skip", SMITHY_SKIP, "cheats/smithy_skip/smithy_skip.c", region="ext",
              scene=RESIDENT, resident="the Smithy's purchases (town)"),
    BlockSpec("smithy_skip_data", SMITHY_SKIP, size=SMITHY_SKIP_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the Smithy's purchases (town)"),
    # FUN_00922d1c's exit, shared: the stub that calls each slot's function and its table of calls (rage_exit.py)
    BlockSpec("rage_exit", RAGE_EXIT, "gameplay/monster_phases/rage_exit.s", region="ext", scene=QUEST),
    BlockSpec("rage_exit_calls", RAGE_EXIT, size=4 * RAGE_EXIT_SLOTS, region="ext", scene=QUEST),
    # The Difficulty overhaul: the hooks' stubs (every version's; the large monster's health of the update and the base
    # games, MH4G's own), the C and the data block of the tuning (data.py pack_data)
    BlockSpec("difficulty_stub", DIFFICULTY, "gameplay/difficulty/difficulty_stub.s", region="ext", scene=QUEST),
    BlockSpec("difficulty_health_stub", DIFFICULTY, "gameplay/difficulty/difficulty_health.s", region="ext",
              scene=QUEST),
    BlockSpec("difficulty_health_stub_g", DIFFICULTY, "gameplay/difficulty/difficulty_health_g.s", region="ext",
              scene=QUEST),
    BlockSpec("difficulty", DIFFICULTY, "gameplay/difficulty/difficulty.c", region="ext",
              defines=(f"FLOOR_MAX={DIFFICULTY_FLOOR_MAX}", f"DATA_SIZE={DIFFICULTY_DATA_SIZE}",
                       f"STATE_SIZE={DIFFICULTY_STATE_SIZE}", f"MARKS={DIFFICULTY_MARKS}"),
              scene=QUEST),
    BlockSpec("difficulty_data", DIFFICULTY, size=DIFFICULTY_DATA_SIZE, region="ext", values=True, scene=QUEST),
    # Instant Gather: the C that stands in for the gather action's count and give (instant_gather.py
    # instant_gather_data)
    BlockSpec("instant_gather", INSTANT_GATHER, "cheats/instant_gather/instant_gather.c", region="ext", scene=QUEST,
              defines=(f"STATE_SIZE={INSTANT_GATHER_STATE_SIZE}", f"POINTS={INSTANT_GATHER_POINTS}")),
    BlockSpec("instant_gather_data", INSTANT_GATHER, size=INSTANT_GATHER_DATA_SIZE, region="ext", scene=QUEST),
    # The Ultimate Move: the input update's stub, the C and its data (ultimate.py data_block)
    BlockSpec("ultimate_stub", ULTIMATE, "gameplay/ultimate/ultimate_stub.s", region="ext", scene=QUEST),
    BlockSpec("ultimate", ULTIMATE, "gameplay/ultimate/ultimate.c", region="ext", scene=QUEST),
    BlockSpec("ultimate_data", ULTIMATE, size=ULTIMATE_DATA_SIZE, region="ext", scene=QUEST),
    # The Dalamadur Heart: the pouches' rooms (no pouch takes it), the town's frame that puts it in the item box and the
    # rewards screen's cell (heart.py)
    BlockSpec("heart_pouch", ULTIMATE_HEART, "gameplay/ultimate/heart_pouch.s", region="ext",
              scene=RESIDENT, resident="the pouches' room is asked in town and in a quest"),
    BlockSpec("heart_town", ULTIMATE_HEART, "gameplay/ultimate/heart_town.c", align=8, scene=TOWN),
    BlockSpec("heart_town_data", ULTIMATE_HEART, size=HEART_TOWN_DATA_SIZE, values=True, scene=TOWN),
    BlockSpec("heart_reward", ULTIMATE_HEART, "gameplay/ultimate/heart_reward.c", region="ext", scene=QUEST),
    BlockSpec("heart_reward_data", ULTIMATE_HEART, size=HEART_REWARD_DATA_SIZE, region="ext", values=True,
              scene=QUEST),
    # The Long Sword's move: the stubs of the class's dispatcher and of the guard test, the C (its actions, the parry,
    # the counter) and its data (long_sword.py data_block)
    BlockSpec("long_sword_stub", ULTIMATE, "gameplay/ultimate/long_sword/long_sword_stub.s", region="ext",
              scene=QUEST),
    BlockSpec("long_sword", ULTIMATE, "gameplay/ultimate/long_sword/long_sword.c", region="ext", scene=QUEST,
              defines=(f"DATA_SIZE={LONG_SWORD_DATA_SIZE}",)),
    BlockSpec("long_sword_data", ULTIMATE, size=LONG_SWORD_DATA_SIZE, region="ext", scene=QUEST),
    BlockSpec("long_sword_fx", ULTIMATE, size=LONG_SWORD_FX_SIZE, region="ext", scene=RESIDENT,
              resident="the effect manager reads the class's effect list wherever a Long Sword loads, town and quest"),
    # Scene skip: the entries the two scheduler classes' update slots (and one subclass's call) go to, and its data
    BlockSpec("scene_skip", SCENE_SKIP, "gameplay/scene_skip/scene_skip.c", region="ext",
              scene=RESIDENT, resident="the event scenes play in town and in a quest"),
    BlockSpec("scene_skip_data", SCENE_SKIP, size=SCENE_SKIP_DATA_SIZE, region="ext", scene=RESIDENT,
              resident="the event scenes play in town and in a quest"),
    # The skills of a set kept: FUN_00282d38's call of FUN_002f304c (skill_memo.py)
    BlockSpec("skill_memo", SKILL_MEMO, "interface/weapon_tree/skill_memo.c", region="ext",
              scene=RESIDENT, resident="a set's status, in every scene's equipment and status screens"),
    # The same hooks' blocks for MH4G (its loader asks the resource manager by the path; its quest pouch keeps the
    # item in another register): quest_layouts.c as quest_layouts_g.c, the stub's loader without a file loader, the
    # face's loader by path, the pouch's mark
    BlockSpec("quest_layouts_stub_g", MH4G_LAYOUTS, "interface/quest_layouts/quest_layouts_stub_g.s", region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("quest_layouts_code_g", MH4G_LAYOUTS, "interface/quest_layouts/quest_layouts_g.c", region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("face_loader_g", MH4G_LAYOUTS, "interface/hud/face_loader_g.s", region="ext",
              scene=RESIDENT, resident="the GUI loader of every kind"),
    BlockSpec("item_marks_stub_g", MH4G_LAYOUTS, "interface/item_marks/item_marks_stub_g.s", region="ext",
              scene=RESIDENT, resident="item icons in town and quest"),
    # MHGen's models with a pack weapon at id 255 (MH4G's Sword and Shield; equipment/mhgen/tables.py): the
    # sound_number hooks' block that gives that weapon its sound number, placed instead of sound_number
    BlockSpec("sound_number_wide", MH4G_LAYOUTS, "equipment/mhgen/sound_number_wide.s", region="ext",
              scene=RESIDENT, resident="hunter models load in both scenes"),
    # The jukebox, two blocks: `jukebox_save`,
    # resident, holds the card's store and load hooks (jukebox_save_stub.s, jukebox_save.c: FUN_002adedc, the card
    # builder, runs in the title, the town and a quest) and what they reach (jukebox_core.c: the defaults, the owner,
    # the round's draw); `jukebox`, the town's, holds the engine with the menu's unit and the selector's stub (patch.py
    # data_block is the data's). The town's block calls the resident one; the resident one calls nothing of it.
    BlockSpec(JUKEBOX_SAVE, JUKEBOX, "music/jukebox/jukebox_save.c", region="ext",
              units=("music/jukebox/jukebox_core.c", "music/jukebox/jukebox_save_stub.s"),
              defines=(f"JUKEBOX_DATA_SIZE={JUKEBOX_DATA_SIZE}", f"JUKEBOX_STATE_SIZE={JUKEBOX_STATE_SIZE}")
              + JUKEBOX_MENU_DEFINES,
              scene=RESIDENT, resident="the Jukebox's save hooks: the card's builder, in the title, town and quest"),
    BlockSpec(JUKEBOX, JUKEBOX, "music/jukebox/jukebox.c", align=8,
              units=("music/jukebox/jukebox_menu.c", "music/jukebox/jukebox.s") + JUKEBOX_MENU_UNITS,
              defines=(f"JUKEBOX_DATA_SIZE={JUKEBOX_DATA_SIZE}", f"JUKEBOX_STATE_SIZE={JUKEBOX_STATE_SIZE}")
              + JUKEBOX_MENU_DEFINES, scene=TOWN),
    # its data: the resident jukebox_reset and the round's draw read its limits and defaults
    BlockSpec("jukebox_data", JUKEBOX, size=JUKEBOX_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="the resident jukebox_reset and the round's draw read it"),
    # The launcher's files' reader (save/launcher_files.c): mod_options.c's cheats gate and launcher options ask it
    BlockSpec("launcher_files_code", LAUNCHER_FILES, "save/launcher_files.c", region="ext", thumb=True, align=8,
              scene=RESIDENT, resident="the START menu's frame asks it in the title, town and quest"),
    # Heavenfall Beta's sidecars: the stubs of the four sites, and the C linked with the extras core (save/c/extras.c)
    # and what an older Heavenfall left (save/c/heav.c)
    BlockSpec("beta_sidecar_stubs", BETA_SIDECAR, "save/beta_sidecar.s", region="ext",
              scene=RESIDENT, resident="Heavenfall Beta's save, in the title, town and quest"),
    BlockSpec("beta_sidecar_code", BETA_SIDECAR, "save/beta_sidecar.c", region="ext", thumb=True, align=8,
              units=("save/c/extras.c", "save/c/heav.c"),
              scene=RESIDENT, resident="Heavenfall Beta's save, in the title, town and quest"),
    # Layered Sets and Combined Sets' save: the card's store and load stubs (FUN_002ae94c, FUN_002ae018), the C (the
    # pair of files and the image; layered_sets_now, which the town's layered_town calls) and its data word (1: both
    # hooks placed)
    BlockSpec("layered_sets_stubs", LAYERED_SETS, "equipment/layered/layered_sets_save.s", region="ext",
              scene=RESIDENT, resident="the card's save and load run in the title, town and quest"),
    BlockSpec("layered_sets_code", LAYERED_SETS, "equipment/layered/layered_sets_save.c", region="ext", thumb=True,
              align=8, scene=RESIDENT, resident="the card's save and load run in the title, town and quest"),
    BlockSpec("layered_sets_data", LAYERED_SETS, size=4, region="ext", values=True,
              scene=RESIDENT, resident="the card's save and load run in the title, town and quest"),
    # The debug fog control's code and data (a diagnostics file's only)
    BlockSpec("misty_fog_debug_code", MISTY_FOG_DEBUG, "maps/misty_peaks/fog_debug.c", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("misty_fog_debug_data", MISTY_FOG_DEBUG, size=FOG_DEBUG_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # Skip Quest End Timer and No Time Limit on Rewards Screen: the three hooks' stubs, the C, each cheat's option and
    # the countdown's speed (quest_timers.py timers_data)
    BlockSpec("quest_timers_stub", QUEST_TIMERS, "cheats/quest_timers/quest_timers_stub.s", region="ext", scene=QUEST),
    BlockSpec("quest_timers", QUEST_TIMERS, "cheats/quest_timers/quest_timers.c", region="ext", scene=QUEST),
    BlockSpec("quest_timers_data", QUEST_TIMERS, size=QUEST_TIMERS_DATA_SIZE, region="ext", scene=QUEST),
    # Send All to Box: the stubs that take the result scene's two calls, the C and the row's option with the Palico
    # lists' shift (send_all_box.py box_data)
    BlockSpec("send_all_box_stub", SEND_ALL_BOX, "cheats/send_all_box/send_all_box_stub.s", region="ext", scene=QUEST),
    BlockSpec("send_all_box", SEND_ALL_BOX, "cheats/send_all_box/send_all_box.c", region="ext", scene=QUEST),
    BlockSpec("send_all_box_data", SEND_ALL_BOX, size=SEND_ALL_BOX_DATA_SIZE, region="ext", scene=QUEST),
    # Eat and Drink Faster: the C that stands in for the speed code's skill calls and the drink's last branch, and the
    # row's option (eat_fast.py eat_fast_data)
    BlockSpec("eat_fast", EAT_FAST, "cheats/eat_fast/eat_fast.c", region="ext", scene=QUEST),
    BlockSpec("eat_fast_data", EAT_FAST, size=EAT_FAST_DATA_SIZE, region="ext", scene=QUEST),
    # Capture Guru and Autotracker always on: the two hooks' stubs, the C and each cheat's option (map_skills.py
    # skills_data)
    BlockSpec("map_skills_stub", MAP_SKILLS, "cheats/map_skills/map_skills_stub.s", region="ext", scene=QUEST),
    BlockSpec("map_skills", MAP_SKILLS, "cheats/map_skills/map_skills.c", region="ext", scene=QUEST),
    BlockSpec("map_skills_data", MAP_SKILLS, size=MAP_SKILLS_DATA_SIZE, region="ext", scene=QUEST),
    # Expeditions posted as quests in the room (gameplay/expedition_post/expedition_post_net.c; docs/gameplay/
    # expedition_post.md, "In the quest"): the quest's network gates, read as a networked quest's while the quest is a
    # posted expedition
    BlockSpec("expedition_post_net", EXPEDITION_POST, "gameplay/expedition_post/expedition_post_net.c", region="ext",
              units=("gameplay/expedition_post/expedition_post_net.s",), scene=RESIDENT,
              resident="the quest's network gates, reached by the session's sends in every scene"),
    # The Debug menu of Mod Settings: its C and its data (a build with the Debug option's only)
    BlockSpec("ultimate_debug_code", ULTIMATE_DEBUG, "gameplay/ultimate/debug_menu.c", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("ultimate_debug_data", ULTIMATE_DEBUG, size=ULTIMATE_DEBUG_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # The diagnostics block: the hook stubs, the C and the watch lists (a diagnostics file's only)
    BlockSpec("trio_diag_stub", TRIO_DIAG, "diagnostics/trio_diag_stub.s", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("trio_diag_code", TRIO_DIAG, "diagnostics/trio_diag.c", region="ext",
              defines=(f"TRIO_LOG_SIZE={TRIO_DIAG_LOG_SIZE}",),
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("trio_diag_data", TRIO_DIAG, size=TRIO_DIAG_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # The online sync log's block, after the trio diagnostics (a diagnostics file's only)
    BlockSpec("sync_diag_stub", SYNC_DIAG, "diagnostics/sync_diag_stub.s", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("sync_diag_code", SYNC_DIAG, "diagnostics/sync_diag.c", region="ext",
              defines=(f"SYNC_LOG_SIZE={SYNC_DIAG_LOG_SIZE}",),
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("sync_diag_data", SYNC_DIAG, size=SYNC_DIAG_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # The sound latch of the Felynes' rocket, after the online sync log (a diagnostics file's only)
    BlockSpec("sound_latch_stub", SOUND_LATCH, "diagnostics/sound_latch_stub.s", region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("sound_latch_code", SOUND_LATCH, "diagnostics/sound_latch.c", region="ext",
              defines=(f"LATCH_LOG_SIZE={SOUND_LATCH_LOG_SIZE}", f"WATCH_LOG_SIZE={SOUND_WATCH_LOG_SIZE}"),
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("sound_latch_data", SOUND_LATCH, size=SOUND_LATCH_DATA_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    # The RAM manager's probe log, after the sound latch (a diagnostics run's only): the hooks' stubs and the C
    BlockSpec("memory_diag_stubs", MEMORY_DIAG, size=MEMORY_DIAG_STUBS_SIZE, region="ext",
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    BlockSpec("memory_diag_code", MEMORY_DIAG, "diagnostics/memory_diag.c", region="ext",
              defines=NEW_ID_DEFINES + (f"PORT_PACK_SLOT={PACK_SLOTS[PORT]}", f"MDIAG_LOG_SIZE={MEMORY_DIAG_LOG_SIZE}"),
              scene=RESIDENT, resident="a diagnostic build's only, never a player's"),
    )
    # The stubs of the packs' declared entries (BlockSpec.entries), which the build fills: two stubs' room for an
    # entry that opens its screen's pack (BlockSpec.opens)
    entries = sum(len(spec.entries) + len(spec.opens) for spec in specs)
    return packed_last, specs + ((BlockSpec(ENTRY_STUBS, PACKS, size=PACK_STUB_SIZE * entries, region="ext",
                                            scene=RESIDENT, resident="the entries into the packs, which resident "
                                            "blocks call (they fall back while the pack is out)"),) if entries else ())


def __getattr__(name: str):
    if name in ("PACKED_LAST", "BLOCKS"):
        globals()["PACKED_LAST"], globals()["BLOCKS"] = _declared()
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


VARIABLES = (
    # single_screen_keyboard.s: the key the virtual finger is on (+0) and whether its lit look is on (+4); in the 8
    # bytes bss_tail's first aligned variable leaves unused (no other room)
    # The rectangle of the sub-view being opened, moved with the interface (cheats/aspect_ratio.c); FUN_00aee0f0 copies
    # it
    VariableSpec("aspect_state", ASPECT_RATIO, 16),
    VariableSpec("aspect_way", ASPECT_RATIO, 4),
    # ... and the way past the installer's at the top and the bottom (a taller interface), which HUD Layout's editor
    # keeps its elements in (B366)
    VariableSpec("aspect_rise", ASPECT_RATIO, 4),
    # ... and what it moves a group to a side of the wider picture, 200 (w - 1), which the single-screen frames add to
    # a set framed on another side than the aspect table's (single_screen_frames.c, a frame's way; B450)
    VariableSpec("aspect_side_way", ASPECT_RATIO, 4),
    VariableSpec("mod_settings_state", MOD_SETTINGS, 8),
    VariableSpec("aspect_list_state", MOD_SETTINGS, 4),
    VariableSpec("option_list_state", MOD_SETTINGS, 4),
    # HUD Layout's choices, their owner and the editor (hud_elements.h struct hud_state); patch_hud_elements reserves it
    VariableSpec("hud_elements_state", MOD_SETTINGS, HUD_ELEMENTS_STATE_SIZE, region="ext_vars"),
    # mod_options.c struct mod_options_state: its 108 bytes as before, then the card zone's values (card_values)
    VariableSpec("mod_options_state", MOD_SETTINGS, 120, region="ext_vars"),
    VariableSpec("appearance_peek_state", MOD_SETTINGS, 4, region="ext_vars"),   # appearance_peek.c struct peek_state
    # touch_rows.c struct touch_rows_state: the page's line table, its touch rows, a panel's list, the pick waiting for
    # the menu to close
    VariableSpec("touch_rows_state", MOD_SETTINGS, TOUCH_ROWS_STATE_SIZE, region="ext_vars"),
    # appearance_peek.c took view 0 from the main GUI manager; the game GUI engine (single-screen mode) then does not
    # give it back
    VariableSpec("top_screen_hidden", MOD_SETTINGS, 4),
    VariableSpec("fps_carry_state", MOD_SETTINGS, 4),     # mod_options.c: the frame rate's credit, a float
    VariableSpec("keyboard_finger", SINGLE_SCREEN, 8, align=8),
    VariableSpec("target_request", "touchless_target", 4),  # dpad_filter.s -> target_button.s
    VariableSpec("fast_text_state", "fast_text", 8),        # fast_text.s: calls while B is held, last result
    VariableSpec("fast_gathering_state", "fast_gathering", 4),  # fast_gathering.s: the mPlayerSpeed it last wrote
    VariableSpec("select_kick_state", "select_kick", 4),     # select_kick.c: Select held (1), seen by the menu (2)
    # death_camera_skip.c, intro_skip.c -> select_kick.c: frames left in which START belongs to the death camera or to
    # the touch screen's Skip
    VariableSpec("death_camera_skip_state", "skip_death_camera", 4),
    # bubbleblight.s: the local hunter's bubbles (+0 state, +4 timer, +8 unused) and bubble_bind.s' slide velocity
    # (x, z) of the large bubbles at +8 / +12 (`bubble_state + 8`): one variable, because bss_tail had 4 bytes left
    VariableSpec("bubble_state", BUBBLEBLIGHT, 16),
    # split_romfs.c: `mod:` mounted (+0: 0 not tried yet, 1 mounted, 2 not mounted), its buffer (+4) and size (+8), the
    # game data's archive path while the game mounts `rom:` (+12, else 0)
    VariableSpec("split_romfs_state", SPLIT_ROMFS, 16),
    # The looks worn: written by the selector, read by the
    # render.
    VariableSpec("layered_state", "layered_equipment", 0x3C),
    VariableSpec("layered_ui", "layered_equipment", 0x68),     # layered.h: struct ui
    VariableSpec("layered_preview", "layered_equipment", 0x68),  # layered.h: struct preview
    # single_screen_prompt.s reads it (HELP_FLAGS): non-zero while a forge-style screen of Layered Gear is on, which
    # closes the help strips (layered.h screens_open); the Rare Materials Exchange does not use it
    VariableSpec("screens_open", SINGLE_SCREEN, 4),
    # single_screen_prompt.s reads it too (HELP_WHEN_FLAGS): non-zero while Layered Sets' or Combined Sets' list is up,
    # whose help line has a place of its own (layered_sets.c)
    VariableSpec("sets_open", SINGLE_SCREEN, 4),
    # single_screen_frames.c: non-zero once the frames' late pass (before the render, in front of the game GUI engine)
    # ran since the last pad update, whose pass it then skips
    VariableSpec("frames_late", SINGLE_SCREEN, 4),
    VariableSpec("layered_debug", "layered_equipment", 8),     # layered_selector.c: struct debug (probes)
    # struct select: the title's hunter select screen, its hunters wear their slots' looks (bss_tail is full: its
    # 8 bytes came from layered_debug, whose counters became u16)
    VariableSpec("layered_select", "layered_equipment", 8),
    # The looks the other players sent (layered.h struct remote: the hash of what was sent, the sequence, 4 entries)
    VariableSpec("layered_remote", "layered_equipment", 216),
    # The render of the other players' looks (layered.h struct render): the quest's snapshot of their entries and what
    # each hall hunter was last dressed with
    VariableSpec("layered_render", "layered_equipment", 72),
    VariableSpec("felyne_ui", "layered_equipment", 20),        # felyne_looks.h: struct felyne_ui
    # Layered Gear's switch in the game (layered_switch.c struct layered_switch): the value the town's hunters were
    # dressed with, the one a quest's preload took, a re-dress of the local hunter waiting for its load
    VariableSpec("layered_switch", "layered_equipment", 4),
    # The Caravan's quests in the Hall (caravan_hall.c struct caravan_hall_state): the archive held during the load,
    # the load's flag and the counter's view. Resident: the view outlives a reload of the town's pack
    VariableSpec("caravan_hall_state", "caravan_hall", 12),
    # The village join card at the quest girl's cards (caravan_hall.c struct caravan_hall_join): its slot, the frame's
    # flags, its touch keys and box, the board it opened and the counter to go back to; the town pack zeroes it (no
    # card) at each load
    VariableSpec("caravan_hall_join", "caravan_hall", 112, region="ext_vars", scene=TOWN),
    # The Guild Card (layered_card.c struct card): the card its 3D hunter was last built from
    VariableSpec("layered_card", "layered_equipment", 8),
    # The item box's Layered Gear line (layered_box.c struct box_line_state): the line of the box last opened, or none
    VariableSpec("layered_box", "layered_equipment", 4),
    # Layered Sets and Combined Sets (layered_sets.c): the box's column and list (layered.h struct sets_ui), resident
    # for the resident hooks' marks; the records the list screen reads, 40 of the game's 0x56 bytes (town only)
    VariableSpec("layered_sets_ui", "layered_equipment", 36, region="ext_vars"),
    VariableSpec("layered_sets_shadow", "layered_equipment", 40 * 0x56, region="ext_vars", scene=TOWN),
    # Layered Sets' bigger list in a two-screen build (layered_sets_list.c struct list_big): the panes it moved and
    # their places as the list opened (town only)
    VariableSpec("layered_sets_list", "layered_equipment", 4 + 40 * 24, region="ext_vars", scene=TOWN),
    # rare_exchange.c's struct xui, which only it uses: the town's pack's, zeroed each time the pack loads
    VariableSpec("exchange_ui", RARE_EXCHANGE, 72, region="ext_vars", scene=TOWN),
    # Layered Gear's search (layered_forge.c struct search_state: the query, its folded masks, the results and, while
    # it runs, each index term's answer): the town's pack's
    VariableSpec("layered_search", "layered_equipment", 20320, region="ext_vars", scene=TOWN),
    # The game GUI recorder's frame counters (u32 started, done): only the
    # recording probe writes them (tools/ui/ui_probe.py, block gui_frame_marks_probe), never the product. Not a debug
    # variable: the product's own telemetry writes the debug place (Alatreon's shell log); its room came from halving
    # that log's ground ring.
    VariableSpec("gui_frame_marks", "game gui recorder (the recording probe)", 8),
    # The game GUI engine's state (interface/game_gui/game_gui_engine.c, struct state): frames run, the screen chosen
    # (index + 1) for the draw's hook, the watched group's + 0x44 (probes) and the groups of the table met in the last
    # frame
    VariableSpec("game_gui_state", GAME_GUI, 16),
    # The photo mode (interface/game_gui/game_gui_engine.c, struct photo): on (+0, the Guild Card's GUI hidden but the
    # characters, the sky and the greeting), and the raw pad bits it hid from the game last frame (+4)
    VariableSpec("game_gui_photo", GAME_GUI, 8),
    # The name keyboard is open (interface/game_gui/game_gui_engine.c, gui_engine_frame): u32, its line + 1 while a
    # keyboard's group is shown on the top screen, when the draw's hook leaves out the earlier lines' groups there
    VariableSpec("game_gui_keyboard", GAME_GUI, 4),
    # The box's View Mode (interface/game_gui/game_gui_engine.c, struct view_mode): the box menu FUN_00a8bb9c last ran
    # with (+0) and the engine's frames then (+4); single-screen mode only
    VariableSpec("game_gui_view_mode", GAME_GUI, 8),
    # The last help line FUN_00298560 was asked to write (interface/single_screen/executable/
    # single_screen_prompt_quiet.c): kind << 24 | file << 16 | message
    VariableSpec("help_written", SINGLE_SCREEN, 4),
    # The item wheel's state (interface/radial_menu/radial_wheel.c, struct state): the hunter whose use awaits its
    # result (+0), whether the stick came back since the wheel opened or fired (+4), whether the wheel was open last
    # frame (+5), the frames the stick has held one sector (+6) and that sector (+7), the hunter whose item waits for
    # the sheathe (+8) with its time left (+0xC), the actions last seen (+0x10, +0x14) and the item (+0x18); and its
    # diagnostics (struct debug: last angle, magnitude, sector, open flag, uses fired and refused, last item and slot,
    # calls, what the queue did, the aims and cancels of a flick, Auto-Combine's combines and failures and its last
    # mask), which tools/inspect/citra_state.py reads from a save state. Both are written in the product: not debug
    # variables. All of the wheel's are in the extension's variables (the game's .bss is full); patch_radial_menu
    # reserves them.
    VariableSpec("radial_state", RADIAL_MENU, 44, region="ext_vars"),
    VariableSpec("radial_debug", RADIAL_MENU, 64, region="ext_vars"),
    # The wheel's picture (interface/radial_menu/radial_draw.c, struct draw_state): the group it painted and the
    # hunter and open flag the input update left for the quest's frame, what each slot, the chosen slot, the big name
    # and the position last showed, whether the group is shown, the frames a change was left undone for lack of room
    # in the pane pool, the slots painted and the sector the wheel gave for the gold
    VariableSpec("radial_draw_state", RADIAL_MENU, 48, region="ext_vars"),
    # The wheel's picture in Edit Slots (radial_draw.c, struct menu_state): the same fields for ui020's group, then the
    # layout last shown, the frame's parts it hid, whether it cleared the group's cache flag and whether its root shows
    VariableSpec("radial_menu_state", RADIAL_MENU, 52, region="ext_vars"),
    # The Radial Menu's screens (interface/radial_menu/radial_editor.c, struct radial_editor_state): level and rows
    VariableSpec("radial_editor_state", RADIAL_MENU, 8, region="ext_vars"),
    # Edit Slots' hold on the C-stick (radial_choices.h radial_stick_hold): the hunter's frames left during which the
    # camera does not see the C-stick, set by radial_editor.c each frame Edit Slots is open and counted down by
    # radial_wheel.c
    VariableSpec("radial_stick_hold", RADIAL_MENU, 4, region="ext_vars"),
    # The wheel's hold on ZR (radial_wheel.c, struct zr): the pad updates its claim lasts (set by the hunter's frame
    # with L held and the trigger ZR), ZR held at the last raw read, ZR taken from the game until it is released, a
    # press the wheel has not used or dropped yet, and the pad updates its hold with the console's L lasts (set by the
    # hunter's frame with the trigger ZR)
    VariableSpec("radial_zr", RADIAL_MENU, 8, region="ext_vars"),
    VariableSpec("face_dump", "target_face (FACE_DEBUG)", 0x20, align=0x10, debug=True),
    # +0 next entry, +4 call count, +0x10 last values (16 bytes), +0x20 ring of 88 entries of 32 bytes (100 until
    # the merge of xx and main, whose variables left bss_tail no room for more).
    VariableSpec("input_log", "research/probes/asm/input_event_log.s", 0x20 + 88 * 0x20, align=0x10, debug=True),
    # calls per candidate (canary_probe.py)
    VariableSpec("canary_hits", "research/probes/asm/canary.s", 12 * 4, debug=True),
    # Header 0x20, ring of 128 events of 8 bytes, snapshot (0x250 bytes) and 24 page checksums (save_flag_probe.py).
    VariableSpec("save_flag_log", "research/probes/asm/save_flag_log.s", 0x20 + 128 * 8 + 0x250 + 24 * 4, align=0x10,
                 debug=True),
    # Header 0x30, rings of 50 speed entries and 38 music entries of 32 bytes (hunt_probe.py; 56 and 42 until the merge
    # of xx and main, whose variables left bss_tail no room for more).
    VariableSpec("hunt_log", "research/probes/asm/hunt_log.s", 0x30 + (50 + 38) * 0x20, align=0x10, debug=True),
    # The Alatreon probes' telemetry (core/monsters/porting/sdk/telemetry.h, struct probe_log).
    VariableSpec("alatreon_probe", "alatreon (probes, research/probes/alatreon_probe.py)", 0xA20, align=0x10,
                 debug=True),
    # His shells' telemetry in the product (probe F2; core/monsters/porting/shell_log.c, struct shell_log): no
    # probe builds it, so it may share the probes' place.
    VariableSpec("alatreon_shell_log", "alatreon (probe F2, src/shell_log.c)", 0xB50, align=0x10, debug=True),
    # Probe N1 of a new monster id (core/monsters/porting/newid_probe.c, struct newid_log): its telemetry,
    # and the new ids' em data slots (0x404 bytes with 76 new ids: newid_telemetry.SIZE).
    VariableSpec("newid_probe", "new monster id (probe N1, research/probes/newid_probe.py)", 0x500, align=0x10,
                 debug=True),
    # The quest manager's kill records of the new monster ids 124-199, 8 bytes each (core/monsters/porting/new_id.py,
    # KILL_SITES): 76 * 8. In the extension's variables (the patcher calls Layout.reserve).
    VariableSpec("new_id_kills", "new monster id (core/monsters/porting/new_id.py)", 0x260, align=0x10,
                 region="ext_vars"),
    # The em data slots of the new monster ids, 2 words each (new_id.extend_tables, `slots`): 76 * 8.
    VariableSpec("new_id_em_data", "new monster id (core/monsters/porting/new_id.py)", 0x260, align=0x10,
                 region="ext_vars"),
    # The active hunt records of ids 128-255 (128 x 8 bytes) and each save slot's, kept from its file (3 x 0x400): the
    # patcher calls Layout.reserve (core/monsters/porting/hf_records.py)
    VariableSpec("hf_records", "new monster id (core/monsters/porting/hf_records.py)", 0x400, align=0x10,
                 region="ext_vars"),
    VariableSpec("hf_records_slots", "new monster id (core/monsters/porting/hf_records.py)", 0xC00, align=0x10,
                 region="ext_vars"),
    # The packs' state bytes (game/executable/pack_table.h: 1 while a slot's pack is loaded, which the entry stubs
    # read); monsters/porting/product.py reserves it. After the others (build_code_space.pack_variables' tail)
    VariableSpec("pack_state", PACKS, PACK_STATE_BYTES, region="ext_vars"),
    # ... the calls inside each slot's pack from the port machinery's guarded hooks (pack_guard.s; "As built: code
    # manager step 2", risk 3) and the scene gate's state (pack_loader.c struct gate_state)
    VariableSpec(PACK_BUSY, PACKS, 4 * PACK_STATE_BYTES, region="ext_vars"),
    VariableSpec("scene_gate_state", PACKS, SCENE_GATE_STATE_SIZE, region="ext_vars"),
    # Damage Numbers' events, numbers and monsters (damage_numbers.c struct dmg_state); patch_damage_numbers reserves it
    VariableSpec("damage_numbers_state", DAMAGE_NUMBERS, DAMAGE_NUMBERS_STATE_SIZE, align=0x10, region="ext_vars"),
    # The modern camera's kept C-stick, each camera input's turn and the aim's (modern_camera.c struct
    # modern_camera_state); patch_modern_camera reserves it
    VariableSpec("modern_camera_state", MODERN_CAMERA, MODERN_CAMERA_STATE_SIZE, region="ext_vars"),
    # The horn's songs' rows and lights (horn_songs.c struct horn_state); patch_horn_songs reserves it
    VariableSpec("horn_songs_state", HORN_SONGS, HORN_SONGS_STATE_SIZE, align=0x10, region="ext_vars"),
    # The Ultimate Move's ring's state (ring.c struct ring_state); patch_ring reserves it and the core's ultimate_state
    VariableSpec("ultimate_ring_state", ULTIMATE_RING, ULTIMATE_RING_STATE_SIZE, region="ext_vars"),
    # The item marks' noted icons, their stars and the rare effect (item_marks.c struct marks_state); patch_item_marks
    # reserves it
    VariableSpec("item_marks_state", ITEM_MARKS, ITEM_MARKS_STATE_SIZE, align=0x10, region="ext_vars"),
    # The weapon tree's class, placing, cursor and window (weapon_tree.h struct wt_state); patch_weapon_tree reserves
    # it. The town pack's: zeroed each time the pack loads
    VariableSpec("weapon_tree_state", WEAPON_TREE, WEAPON_TREE_STATE_SIZE, align=0x10, region="ext_vars",
                 scene=TOWN),
    # The create recipes' answers the Smithy's menus ask ahead of the tree (weapon_tree.h struct wt_preload;
    #  B229); patch_weapon_tree reserves it. The town pack's too: zeroed as the pack loads (P_IDLE)
    VariableSpec("weapon_tree_preload", WEAPON_TREE, WEAPON_TREE_PRELOAD_SIZE, align=4, region="ext_vars",
                 scene=TOWN),
    # The pull's registration of the hunter and the ball's marks (boltreaver_pull.c struct pull_state: 4 + 4 owners of
    # 20 bytes); patch_boltreaver_pull reserves it
    VariableSpec("boltreaver_pull_state", BOLTREAVER_PULL, 4 + 4 * 20, region="ext_vars", scene=PORT),
    # The jukebox's saved block and its engine (jukebox.h struct jukebox_state); patch_jukebox reserves it
    VariableSpec("jukebox_state", JUKEBOX, JUKEBOX_STATE_SIZE, region="ext_vars"),
    # The jukebox's menu: its screen, cursor and the strings its rows show (jukebox.h struct jukebox_menu);
    # patch_jukebox_menu reserves it. The town pack's (jukebox_menu.c alone uses it): zeroed each time the pack loads
    VariableSpec("jukebox_menu", JUKEBOX, JUKEBOX_MENU_SIZE, region="ext_vars", scene=TOWN),
    # Holding A in the Wyporium's Claim Items (hold_a.c hold_a_claim): the cell the last call's take emptied, which the
    # cursor leaves a call later; patch_hold_a reserves it
    VariableSpec("hold_a_claim_take", "hold_a", 4, region="ext_vars"),
    # Autotarget's clock since a turn by hand and its shots' steps (autotarget.c struct autotarget_state);
    # patch_autotarget reserves it
    VariableSpec("autotarget_state", AUTOTARGET, AUTOTARGET_STATE_SIZE, region="ext_vars"),
    # gameplay/monster_phases/monster_phases.s: the phases of 77, 78 and 124 and the monster whose theme played last
    VariableSpec("monster_phase", "monster_phases", 4),
    # adapter, engine side: the effect player's own managers, which MH4U lacks (core/monsters/porting/sdk/proof_api.h):
    # the variables holding sProofEffect, sFestaProofEffect and
    # sProofEffectSequence, and the count of live cores.
    VariableSpec("proof_registry", "mhgen_port (core/monsters/porting/effect_player)", 4),
    VariableSpec("proof_budget", "mhgen_port (core/monsters/porting/effect_player)", 4),
    VariableSpec("proof_mgr", "mhgen_port (core/monsters/porting/effect_player)", 4),
    VariableSpec("proof_live_cores", "mhgen_port (core/monsters/porting/effect_player)", 4),
    # adapter half 2, the monster side (core/monsters/porting/effect_player/monster_4u.c): the sides of the monsters
    # that play effects, any number of them: the first of their list and how many (sdk/proof_api.h struct
    # proof_side_list)
    VariableSpec("proof_sides", "mhgen_port (core/monsters/porting/effect_player)", 2 * 4),
    # the shells' frame count, which MH4U's sGameControl does not keep (sdk/shell_api.h game_frames): the shell
    # manager's frame adds one (proof/shell_mgr.c)
    VariableSpec("proof_shell_frames", "mhgen_port (core/monsters/porting/effect_player)", 4),
    # the variable holding the shells' manager sShell, which MH4U lacks (MH Generations keeps it at 0xDA95F0;
    # proof/shell_mgr.c, sdk/enemy_4u.h shell_launch_01_from)
    VariableSpec("proof_shell_mgr", "mhgen_port (core/monsters/porting/effect_player)", 4),
    # XX's gimmick motions (equipment/mhgen/xx_gimmick.c struct state): the sub-models' lists and layers;
    # tables.patch_executable reserves it with the hooks
    VariableSpec("xx_gimmick_state", "mhgen_models", XX_GIMMICK_STATE_SIZE, region="ext_vars"),
    # The launcher's files' reader: its request and the last reads' results; patch_launcher_files reserves it
    VariableSpec("launcher_files_state", LAUNCHER_FILES, LAUNCHER_FILES_STATE_SIZE, align=0x10, region="ext_vars"),
    # Heavenfall Beta's sidecars: the slots, the request and the log (beta_sidecar.c struct state), and the two card
    # images the card's split and join read into; patch_beta_sidecar reserves them
    VariableSpec("beta_sidecar_state", BETA_SIDECAR, BETA_SIDECAR_STATE_SIZE, align=0x10, region="ext_vars"),
    VariableSpec("beta_sidecar_card", BETA_SIDECAR, BETA_SIDECAR_CARD_SIZE, align=0x10, region="ext_vars"),
    # Layered Sets and Combined Sets: the loaded hunter's image and the save's state (layered_sets_save.c);
    # patch_layered_sets_save reserves them
    VariableSpec("layered_sets_image", LAYERED_SETS, LAYERED_SETS_IMAGE_SIZE, align=0x10, region="ext_vars"),
    VariableSpec("layered_sets_state", LAYERED_SETS, LAYERED_SETS_STATE_SIZE, region="ext_vars"),
    # The Cheats group's gate on a 3DS title: the flag file's answer, the frames to the next read, the last read's
    # result and the reads (mod_options.c struct cheats_allowed); patch_mod_options reserves it with the gate
    VariableSpec("cheats_allowed", CHEATS_GATE, CHEATS_ALLOWED_SIZE, region="ext_vars"),
    # The launcher's options on an Android build: the options the app's file turns off, the answer's flag, those it
    # turns on, the frames to the next read and the last read's result (launcher_options.h struct launcher_options);
    # patch_mod_options
    # reserves it with the launcher's gate, as does each feature's patch that reads it
    VariableSpec("launcher_options", LAUNCHER_GATE, LAUNCHER_OPTIONS_SIZE, region="ext_vars"),
    # Mod Settings in the app: the game's copy of the character's save zone and the app's requests (mod_mailbox.h
    # struct mod_mailbox); patch_mod_options reserves it in an Android build (`launcher`)
    VariableSpec("mod_mailbox", MOD_MAILBOX, MOD_MAILBOX_SIZE, region="ext_vars"),
    # damage_multipliers.c: what the hunter's last losses left below one point (a float)
    VariableSpec("damage_taken_carry", DAMAGE_MULTIPLIERS, 4, region="ext_vars"),
    # damage_multipliers.c: the factor of the hit whose damage types FUN_00be9c64 is counting (a float, 0: none)
    VariableSpec("damage_type_factor", DAMAGE_MULTIPLIERS, 4, region="ext_vars"),
    # Remove Traps' removal in flight, from A to the trap setting's frame 190 (trap_remove.c struct trap_remove_state);
    # patch_trap_remove reserves it
    VariableSpec("trap_remove_state", TRAP_REMOVE, TRAP_REMOVE_STATE_SIZE, region="ext_vars"),
    # The skills of the last sets and the slots' lock (skill_memo.c struct skill_memo_state); place_skill_memo
    # reserves it
    VariableSpec("skill_memo_state", SKILL_MEMO, SKILL_MEMO_STATE_SIZE, region="ext_vars"),
    # The Difficulty overhaul's snapshot of the quest (difficulty.c struct difficulty_state); patch_difficulty reserves
    # it
    VariableSpec("difficulty_state", DIFFICULTY, DIFFICULTY_STATE_SIZE, region="ext_vars"),
    # Send All to Box: the result scene whose Send to Item Box was handled, 0 none (send_all_box.c); patch_send_all_box
    # reserves it
    VariableSpec("send_all_state", SEND_ALL_BOX, 4, region="ext_vars"),
    # Instant Gather's point and the points' counts before the game's count (instant_gather.c struct
    # instant_gather_state); patch_instant_gather reserves it
    VariableSpec("instant_gather_state", INSTANT_GATHER, INSTANT_GATHER_STATE_SIZE, region="ext_vars"),
    # the Ultimate Move's state (ultimate.h struct ult_state): written by its core, read by its ring and moves
    VariableSpec("ultimate_state", ULTIMATE, ULTIMATE_STATE_SIZE, region="ext_vars"),
    # ... and its window and recharge as the Debug menu sets them (ultimate.h struct ult_tune): read by the core,
    # written only by the menu (gameplay/ultimate/debug_menu.c), zero in every other build
    VariableSpec("ultimate_tune", ULTIMATE, ULTIMATE_TUNE_SIZE, region="ext_vars"),
    # ... and the Long Sword's move's state (long_sword.c struct ls_state): written and read only by long_sword.c
    VariableSpec("long_sword_state", ULTIMATE, LONG_SWORD_STATE_SIZE, region="ext_vars"),
    # What the app shows of the top screen (mod_mailbox.h struct hud_view; B366); patch_mod_options reserves it with the
    # mailbox in an Android build
    VariableSpec("hud_view", MOD_MAILBOX, HUD_VIEW_SIZE, region="ext_vars"),
    # The app's HUD editor's requests to HUD Layout's minimap (mod_mailbox.h struct hud_request); patch_mod_options
    # reserves it with the mailbox in an Android build
    VariableSpec("hud_request", MOD_MAILBOX, HUD_REQUEST_SIZE, region="ext_vars"),
    # Seamless co-op (seamless_coop.c struct seamless_coop_state): the next motion's destination and, by session slot,
    # whether the member's position message carries the mark and its visibility. After the product's other variables
    VariableSpec("seamless_coop_state", SEAMLESS_COOP, 20, region="ext_vars"),
    # The Caravan's network part (caravan_net.c struct caravan_net_state): each session slot's bits and hunter id as
    # its message 0x4D said, our bits, the members that lack our post, the quest list last scanned
    VariableSpec("caravan_net_state", CARAVAN_NET, CARAVAN_NET_STATE_SIZE, region="ext_vars"),
    # Expeditions posted as quests (expedition_post.h struct expedition_post_state): the poster's record and rare bit
    # while this console plays another hunter's expedition; resident: the quest's reads outlive the town's pack
    VariableSpec("expedition_post_state", EXPEDITION_POST, EXPEDITION_POST_STATE_SIZE, region="ext_vars"),
    # Village story cutscenes played together online (story_cutscenes.c struct story_state): the notices' view first,
    # the load's queue, the hidden monsters, the inbox of messages 0x4E and the state machine
    VariableSpec("story_cutscenes_state", STORY_CUTSCENES, STORY_CUTSCENES_STATE_SIZE, region="ext_vars"),
    # What players are told while a story cutscene is played together (story_notices.h struct notices_state): the
    # banner's panes and lines, the names, and the message box's lines its resident filler reads
    VariableSpec("story_notices_state", STORY_NOTICES, STORY_NOTICES_STATE_SIZE, region="ext_vars"),
    # The debug fog control's steps and live text (a diagnostics file's only), after every other variable
    VariableSpec("misty_fog_debug_state", MISTY_FOG_DEBUG, FOG_DEBUG_STATE_SIZE, region="ext_vars"),
    # The Debug menu's screen and cursor (debug_menu.c struct debug_menu_state; a Debug option's build only), after the
    # fog control's
    VariableSpec("ultimate_debug_state", ULTIMATE_DEBUG, ULTIMATE_DEBUG_STATE_SIZE, region="ext_vars"),
    # The diagnostics rings (diagnostics/trio_diag.c struct trio_log; a diagnostics file's only), after the others
    VariableSpec("trio_diag_log", TRIO_DIAG, TRIO_DIAG_LOG_SIZE, align=0x10, region="ext_vars"),
    # The online sync log's ring (diagnostics/sync_diag.c struct sync_log), after the trio's
    VariableSpec("sync_diag_log", SYNC_DIAG, SYNC_DIAG_LOG_SIZE, align=0x10, region="ext_vars"),
    # The sound latch's ring and latches (diagnostics/sound_latch.c struct latch_log), after the sync log's
    VariableSpec("sound_latch_log", SOUND_LATCH, SOUND_LATCH_LOG_SIZE, align=0x10, region="ext_vars"),
    # Its watch of the din (sound_latch.c struct watch_log)
    VariableSpec("sound_watch_log", SOUND_LATCH, SOUND_WATCH_LOG_SIZE, align=0x10, region="ext_vars"),
    # The RAM manager's probe log's ring (diagnostics/memory_diag.c struct mdiag_log), after the sound latch's
    VariableSpec("memory_diag_log", MEMORY_DIAG, MEMORY_DIAG_LOG_SIZE, align=0x10, region="ext_vars"),
)

# Game functions the sources call by name (addresses in the update's executable).
GAME_SYMBOLS = {
    "clear_bss": 0x100024,        # called first by the executable's entry (0x100000)
    "heap_table": 0xF2BB44,       # FUN_0010612c's nine heaps (0x18 bytes: name, index, flags, size; memory_boot.c)
    "panel_update": 0xB94854,     # FUN_00b94854, target camera panel update
    "group_show": 0xAE53E0,       # FUN_00ae53e0(group, visible)
    "group_show_body": 0xAE53E4,  # its second instruction (face_show.s runs the first itself)
    "gui_group_order": 0xAE63C8,  # FUN_00ae63c8(group, layer, priority): bits 27-31 and 19-26 of +0x18, then marked
    "pane_redraw": 0xAE6BCC,
    "node_children": 0xDE4030,    # FUN_00de4030(list, parent): up to 8 child nodes of a pane node, count at +0x20
    "trade_row_dim": 0xA7CB7C,    # FUN_00a7cb7c(obj, row): a ui407 list's grey row, its icon's brightness 0.65
    "gx_frame_wait": 0xBF5FEC,    # FUN_00bf5fec(gx): the frame's wait for the GPU, then the buffers' swap
    "new_profile": 0xC25B50,        # FUN_00c25b50(save, profile), last call of the character creation
    "set_story_flag": 0xC1B0E8,     # FUN_00c1b0e8(save, id)
    "set_quest_cleared": 0xC1F170,  # FUN_00c1f170(save, quest id)
    "free_box_slot": 0xC25918,      # FUN_00c25918(save): first free equipment box slot, or 0xFFFF
    "mark_obtained": 0xC1E274,      # FUN_00c1e274(save, equipment record, 0)
    "equip_from_box": 0xC1B26C,     # FUN_00c1b26c(save, save + 0x5C, 0): worn pieces from their box indices
    "event_seen": 0x1A01B8,       # FUN_001a01b8(event object, event id): non-zero if already seen
    "area_number": 0x69DBF0,      # FUN_0069dbf0(stage, area): the area number scripts see (the Everwood's own)
    "weak_request": 0x93E0AC,     # FUN_0093e0ac(monster, area): ask to go to `area` when weak
    "follow_request": 0x942358,   # FUN_00942358(monster, area, ...): ask to follow a monster or go to `area`
    "enemy_data": 0x688854,       # FUN_00688854(manager, species, variant): its loaded emd, 8 bytes in (routes +0x30)
    "map_rows": 0x68CBC4,         # FUN_0068cbc4(manager, route list, map): the map's row pointers, or 0
    "map_sound_field": 0x30E738,  # FUN_0030e6b0's branch for the field maps' sound bank (`mNN\snd_mNNd`)
    "map_sound_village": 0x30E75C,  # its branch for the villages' (`v%02d`, map - 22)
    "map_jingle_play": 0x2FA914,  # FUN_002fa778's quest-start case of maps 7, 11-13: `bgm_st` 0x0A, player 0
    "map_jingle_none": 0x2FA938,  # its default: no map piece (r5 = -1)
    "map_area_counts": 0xE087B4,  # u8 per map id: its areas (the row pointers of each route list)
    "message_update": 0x5A9310,   # FUN_005a9310(pressed, ?, out, manual): the conversation windows' text
    "motion_speed": 0xB06624,     # FUN_00b06624(hunter, speed in s0): the hunter model's motion speed
    "has_skill": 0xD04F5C,        # FUN_00d04f5c(hunter, skill): non-zero if the hunter has that skill active
    # Bubbleblight (gameplay/bubbleblight/bubbleblight.s; gameplay/bubbleblight/bubbleblight.py)
    "hit_resume": 0xBE9624,       # FUN_00be8dfc's instruction after the load of the hit's status words (0xBE9620)
    "status_apply": 0xB37FE0,     # FUN_00b37fe0(hunter): the hit's statuses; its result is non-zero if one took
    "timer_step": 0xB0709C,       # FUN_00b0709c(hunter, &timer): timer -= the frame delta; 1 when it is <= 0
    "player_reset": 0xB3BAF4,     # FUN_00b3baf4(hunter): the player's reset
    "hunter_init": 0xB0C034,      # FUN_00b0c034(hunter): the constructor's reset of the hunter's fields
    "cure_all_body": 0xB15D50,    # FUN_00b15d4c's second instruction (the cure-all: Nulberry; the hook runs the first)
    "attack_buff": 0xB6AEB4,      # FUN_00b6aeb4(hunter, 1, bonus): the attack bonus (pw+0x276), as the Might Seed's
    "buff_duration": 0xB3B2D8,    # FUN_00b3b2d8(hunter, duration in s0) -> s0: the skills' scaling of an item's time
    "heal": 0xB24580,             # FUN_00b24580(hunter, health, 0): heals, with the food skills' scaling
    "status_icon_resume": 0xB8A5D0,  # FUN_00b8a524: after the cell hook of bubble_icon.s (0xB8A5CC, a strb)
    "hunter_masks": 0xB31630,     # FUN_00b31630(hunter) -> the mask pw + 0x800 (the party list's type 2 entries)
    # Bubbleblight online (gameplay/bubbleblight/bubble_online.c)
    "blight_edges": 0xB3B124,     # FUN_00b3b124(hunter): FUN_00b6c56c's step before the status word's end effects
    # FUN_00c07424(manager, index): the effect manager's word +0x1F8 + 4 * index zeroed, its count byte +0x1F4 lowered
    # (the effect class's destructor's call; gameplay/bubbleblight/effect_slot.c)
    "effect_slot_clear": 0xC07424,
    # Bubbleblight's look and sound (gameplay/bubbleblight/bubble_fx.s): the path FUN_00b3f560 takes for the
    # waterblight's effect
    "effect_request_init": 0xC0CA90,  # FUN_00c0ca90(request): the 0x68-byte effect request with its defaults
    "effect_send": 0xC088D8,      # FUN_00c088d8(*0x10572A4, request) -> effect: makes the effect and attaches it
    "rate_gate": 0xC093F0,        # FUN_00c093f0(s0 now, s1 before, s2 period, s3 phase): 1 when the period was crossed
    "hunter_sound": 0xB15C94,     # FUN_00b15c94(hunter, request id, 0): a sound request of the hunter's bank
    # The lobby's facility menu (lyt\lobby\ui401) and the Smithy.
    "facility_menu_set": 0xA1EA8C,   # FUN_00a1ea8c(obj, menu, row, bright lines)
    "menu_cursor_init": 0x9BC954,    # FUN_009bc954(obj, cursor, count, rows, disabled, a / v / h sounds)
    "menu_cursor_update": 0x9BC9B4,  # FUN_009bc9b4(obj, cursor, 0): 1 A, 2 B
    "facility_pressed": 0x9AC3A4,    # FUN_009ac3a4(obj, GUI bits): pressed this frame
    "facility_dirs": 0x9B3830,       # FUN_009b3830(obj): every GUI bit pressed or repeating (pad + 0x348 | 0x35C)
    "facility_help": 0x298560,       # FUN_00298560(kind, file, message): the help line
    "sound_play": 0x31294C,          # FUN_0031294c(*0xFCCD6C, sound)
    "smithy_done": 0x9AE280,         # the end of the Smithy's per-frame state switch
    "gui_sprite": 0xA397F4,          # FUN_00a397f4(obj, group hash, pane hash, visible): shows / hides a sprite
    "gui_null": 0xA39138,            # FUN_00a39138(obj, group hash, pane hash, visible): shows / hides a null
    "gui_text_ref": 0xC0EFA8,        # FUN_00c0efa8(*0x1057534, &(group hash, 0), &(pane hash, 0)): a text's ref
    "preview_rotate": 0xAABB8C,      # FUN_00aabb8c(obj, preview hunter): turns it with the stick (held 0x400 / 0x800)
    "preview_stick": 0x9AD458,       # FUN_009ad458(obj): the stick's bits (pad + 0x350), 0 while a window is open
    "preview_touch": 0xA272B0,       # FUN_00a272b0(obj): the frame's touch buttons; Zoom adds L / R to pad + 0x340
    "camera_controls": 0xC05990,     # FUN_00c05990(sCamera, buttons, stick): zoom (L / R) and move bits
    "camera_control_set": 0xC056C4,  # FUN_00c056c4(sCamera, bits): sCamera + 0x166D, read by the preview camera
    "text_slot": 0x5A99A8,           # FUN_005a99a8(slot, UTF-16 string, characters): a number node 100 shows slot 0
    "icon_colour": 0xC0E170,         # FUN_00c0e170(&colour, *0x1057534, kind 0-9)
    "text_common": 0x5A9164,         # FUN_005a9164(pane ref, common file, message)
    "text_lobby": 0x5A882C,          # FUN_005a882c(pane ref, lobby file, message)
    "text_show": 0xAE7618,           # FUN_00ae7618(text pane, visible)
    # Hunters' models, the Smithy's preview and the save (layered equipment).
    "armor_model": 0x2F4258,         # FUN_002f4258(equipment, record, gender, fallback): an armor piece's model
    "weapon_model": 0x2F0FD4,        # FUN_002f0fd4(equipment, record): a weapon's model
    "mem_copy": 0x10ED68,            # FUN_0010ed68(dst, src, size)
    "make_record": 0x2F2AA4,         # FUN_002f2aa4(equipment, out, type, id): an equipment record
    "hunter_equip": 0xB0AB90,        # FUN_00b0ab90(hunter, record): a lobby hunter puts an armor piece on
    "hunter_weapon": 0xB0AF84,       # FUN_00b0af84(hunter, record, 1): ... and a weapon
    "hunter_load": 0x65FCA8,         # FUN_0065fca8(0x109D8C4, hunter): requests the models that changed
    "hunter_setup": 0xB099AC,        # FUN_00b099ac(hunter, info): a hunter's status from a player info
    "part_dye": 0xB0A978,            # FUN_00b0a978(hunter, ref, model): a part model's colour, from the real piece
    "model_colour": 0xB05AE4,        # FUN_00b05ae4(model, &rgba, group): a colour on the model's materials of a group
    "hunter_dyes": 0xB0B6CC,         # FUN_00b0b6cc(hunter): FUN_00b0a978 on the five parts
    "preview_start": 0x9EDCEC,       # FUN_009edcec(obj, record, mode): the Smithy's preview (1 armor, 2 weapon)
    "preview_ready": 0xA64E9C,       # FUN_00a64e9c(obj, hunter): every part of the hunter loaded
    "preview_frame_close": 0x59F680,  # FUN_0059f680(obj + 0x104E8)
    "viewport_close": 0xC00EC8,      # FUN_00c00ec8(*0x105729C)
    "save_copy_out": 0xC2789C,       # FUN_00c2789c(save, buffer, 0x12600): save data -> the file's buffer
    "file_checksum": 0x2ABCAC,       # FUN_002abcac(files, buffer, size, write): the save file's checksum
    # The forge-style screens: the forge's
    # materials box and money box, its yes / no window, the hammer scene, payment and the GUI's panes by hash; all in
    # the runs of the base games and the update (eur_base, usa_base, usa_update)
    "materials_box": 0x9F6C10,       # FUN_009f6c10(obj): the materials box (rows at *(obj + 0xB8FC))
    "forge_hide": 0xA1C640,          # FUN_00a1c640(obj): hides the Smithy's panels (ui407, ui402, ui034, the money box)
    "model_frame": 0x2727C8,         # FUN_002727c8(): shows ui034's model frame with its L, R and stick words
    "money_write": 0xA52860,         # FUN_00a52860(obj, money, 1): writes the sum in the money box
    "money_number": 0xC0DA68,        # FUN_00c0da68(gui, text ref, n): "<n>z" in the text, as the money box writes it
    "money_show": 0xA5D424,          # FUN_00a5d424(obj, shown, 0): shows / hides the money box (obj + 0xA010)
    "window_open": 0x2921CC,         # FUN_002921cc(kind, slot, 4[, 1]): the yes / no window of the Smithy (ui006)
    "window_update": 0x2A2414,       # FUN_002a2414(): draws the window every frame
    "window_close": 0x29E5BC,        # FUN_0029e5bc(3, 0)
    "window_answer": 0xA66E60,       # FUN_00a66e60(obj, &answer, input, 0xFFFF): 1 yes, 2 no
    "window_input": 0xAA6480,        # FUN_00aa6480(obj): the window's input
    "hammer_scene": 0x9D61E4,        # FUN_009d61e4(scene, kind): the forging scene (3 when the weapon is a hammer)
    "hammer_scene_busy": 0x9BF778,   # FUN_009bf778(scene): not 0 once the scene has ended
    "hammer_kind": 0xA92AF0,         # FUN_00a92af0(obj): 0 or not, picks the scene's kind
    "money_add": 0xC27764,           # FUN_00c27764(save, amount): the player's zenny (negative pays)
    "item_take": 0xAAB06C,           # FUN_00aab06c(obj, item, quantity): takes the box first, then the pouch
    "item_count": 0xC21B18,          # FUN_00c21b18(save, item): the pouch and the box together
    "item_seen": 0xC1BEF8,           # FUN_00c1bef8(save, data, item): the item has been obtained once
    # The Wyporium's Rare Materials Exchange (gameplay/wyporium/rare_exchange.c): the trade
    # list's drawing and number columns, the box's room, the give, and the places of the Wyporium's FUN_009b6d84 its
    # hooks return to
    "trade_draw": 0x9E2B20,          # FUN_009e2b20(obj, what): 9 the list's groups, 10 its rows, 0xB the item panel
    "trade_hide": 0xA8C1FC,          # FUN_00a8c1fc(obj, which): 0 hides every group of the trade list (ui407, ui402)
    "trade_row_number": 0xA72A80,          # FUN_00a72a80(obj, row, value, kind, money): the row's number column
    "trade_text_colour": 0xAE0F24,         # FUN_00ae0f24(text ref, &rgba)
    "trade_icon_hide": 0xD942D4,         # FUN_00d942d4(sprite ref, shown)
    "item_room": 0xA02C60,           # FUN_00a02c60(_, item, place): room left for it (place non-zero: the item box)
    "item_give": 0xC1EA50,           # FUN_00c1ea50(save, item, quantity, lobby + 0xA3D4): into the item box
    "trade_buttons": 0xA51A24,       # FUN_00a51a24(obj, layout, flags): the bottom buttons (2 list, 4 confirm, 9 done)
    "item_box_close": 0xA981C4,      # FUN_00a981c4(obj): closes the item box viewer the done step opened
    "wyporium_menu_a": 0x9EB38C,     # FUN_009eb38c(obj, cursor, 0): the menu's cursor, 1 on A on a bright line
    "wyporium_cursor_init": 0x9C99CC,   # FUN_009c99cc(obj, cursor, config, 0, line): a cursor from its configuration
    "wyporium_tail": 0x9B7A38,       # FUN_009b6d84: the end of the state switch (state changes, the old state's cases)
    "wyporium_menu": 0x9B729C,       # the menu and its help written for the line highlighted
    "wyporium_chain": 0x9B7018,      # the help chain by line, after its first compare
    "wyporium_leave": 0x9B7B80,      # the new state's cases, after the old state's
    "icon_draw": 0xC118F4,           # FUN_00c118f4(*0x1057534, pane + 0x10, icon, &colour)
    # The item box's Armor Pigment
    "palette_colour": 0xC0E3C8,      # FUN_00c0e3c8(&rgba, gui, i): colour i of the 12 of the pigment's palette
    "sprite_texture": 0xAE5254,      # FUN_00ae5254(ref): the texture a sprite draws (0 if none)
    "texel_colour": 0xD0D76C,        # FUN_00d0d76c(&rgba, gui, texture, xy): a texel of a texture the game can read
    "sub_view_open": 0xC042EC,       # FUN_00c042ec(sCamera, target, &rect, &clear, layer, priority): opens a sub-view
    "smithy_panel": 0x296248,        # FUN_00296248(obj, shown, 0)
    "smithy_panel_b": 0x29E484,      # FUN_0029e484(obj, shown)
    "smithy_panel_c": 0xA8E230,      # FUN_00a8e230(obj, shown)
    "group_sprite_ref": 0xAE5B2C,    # FUN_00ae5b2c(ref, group, key): a sprite of a group
    "group_text_ref": 0xAE5D34,      # FUN_00ae5d34(ref, group, key): a text of a group
    "group_null_ref": 0xAE5AE4,      # FUN_00ae5ae4(ref, group, key): a null of a group
    "group_find": 0xB045A8,          # FUN_00b045a8(*(gui + 0x100), key): the index of a group by name hash
    "group_at": 0xB048F0,            # FUN_00b048f0(*(gui + 0x100), index): that group
    # The monster engine, for the Alatreon port (core/monsters/porting/sdk/enemy_4u.h)
    "fatalis_construct": 0x89F12C,    # the Fatalis family's constructor (ids 77, 78, 79, 117)
    "fatalis_vtable": 0xE69CA4,       # ... its vtable
    "zinogre_construct": 0x8599E8,    # Zinogre's family's constructor (ids 48, 49, 114; Mizutsune's host, spec.ZINOGRE)
    "deviljho_construct": 0x818650,   # Deviljho's family's constructor (ids 42, 43, 113; Glavenus' host, spec.DEVILJHO)
    "gypceros_construct": 0x703364,   # Gypceros' family's constructor (ids 9, 10; Great Maccao's host, spec.GYPCEROS)
    "jaggi_construct": 0x8660B8,      # Jaggi's constructor (id 56 alone; Maccao's host, spec.JAGGI)
    "seregios_construct": 0x8B65B4,   # Seregios' family's constructor (ids 88, 122; Valstrax's host, spec.SEREGIOS)
    "rathian_construct": 0x6EC8D4,    # Rathian's family's constructor (ids 1-6; Astalos' host, spec.RATHIAN)
    "uenemy_vtable": 0xE6B058,
    "uEnemy_construct": 0x955FF4,
    "enemy_set_status": 0x9167EC,
    "enemy_play_motion": 0x9190C4,
    "enemy_motion_ended": 0xB05DF4,
    "model_motion_list_set": 0x95997C,  # FUN_0095997c(model, list, n): uModel's list slot n (motion_places.c)
    # ... the functions Alatreon's decompiled code calls (sdk/em_api.h)
    "anim_find": 0xCFBA14,
    "part_play_anim": 0x636B64,
    "enemy_parts_changed": 0x1A64C0,
    "enemy_part": 0x1A4814,
    "enemy_break_level": 0x94741C,
    "enemy_bits_test": 0x936418,
    "enemy_bits_5893": 0x938620,
    "enemy_act_script": 0x9197C0,
    "enemy_fight_reset": 0x93A6B8,      # (this, n): the fight level's reset (XX 0x8C2AE0, Gen 0x8D38A4)
    "enemy_set_action_0_7": 0x911AD0,
    "enemy_set_float_5c": 0x916140,
    "enemy_data_float_10": 0x93E7B4,
    "enemy_em5915_set_1": 0x930790,
    "enemy_play_motion_blend2": 0x945DB0,
    "enemy_is_angry": 0x954E48,
    "enemy_flags_set": 0x922F9C,
    "enemy_flags_clear": 0x92E87C,
    "enemy_record_start_4u": 0x94E39C,
    "enemy_motion_set": 0x94F440,
    "enemy_motion_play": 0x94E350,
    "enemy_motion_at": 0x91AB1C,
    "enemy_motion_speed": 0x922C78,
    "enemy_base_speed": 0x93D8A8,
    "enemy_rise": 0x92E9D4,
    "enemy_neutral_again_3": 0x94DCBC,
    "enemy_neutral_again_6": 0x9559A8,
    "enemy_rate_clear": 0x916260,
    "enemy_move_by_rate": 0x955478,
    "enemy_next_action": 0x94EF9C,
    "angle_sin": 0x568BF0,
    "angle_cos": 0x568BB8,
    "enemy_set_record2": 0x933144,
    "enemy_set_record2_0": 0x914DFC,
    "enemy_owner_request_4u": 0x93457C,
    "enemy_turn_start": 0x92DC88,
    "enemy_turn_step": 0x92DD04,
    "enemy_turn_table_start": 0x911C44,
    "enemy_turn_table_step": 0x92F720,
    "enemy_rates_clear": 0x91B3F4,
    "enemy_move_by_rate_turned": 0x91150C,
    "enemy_face_homing": 0x91DB84,
    "enemy_fall_start": 0x93CDA8,
    "enemy_fall_step": 0x93CE98,
    "enemy_climb_start": 0x938F10,
    "enemy_climb_step": 0x938FA4,
    "enemy_on_ground": 0x91ADB4,
    "enemy_motion_curve": 0x922288,
    "enemy_turn_over_frames": 0x9175A8,
    "angle_of": 0x568C8C,
    "enemy_scale": 0x911CB4,
    "enemy_no_cancel": 0x922CD8,
    "enemy_no_damage_motion": 0x93C6C8,
    "enemy_attack_end": 0x90F934,
    "enemy_update_target": 0x92D0D4,
    "enemy_point_around": 0x934F7C,
    "enemy_size_ratio": 0x923FC8,
    "enemy_motion_index": 0x90F994,
    "enemy_rate_accelerate": 0x9110C8,
    "enemy_move_turned_at": 0x91B468,
    "enemy_joint_pos": 0x93093C,
    "enemy_is_action": 0x94D788,
    "enemy_motion_at_1": 0x93906C,
    "enemy_part_record_alt": 0x93415C,
    "enemy_part_record_reset": 0x936EA8,
    "enemy_joint_effect_4u": 0x910C6C,
    "enemy_parts_any": 0x91A884,
    "enemy_destruct": 0x956180,       # uEnemy's destructor
    "enemy_class_dti": 0x10B8770,     # uEnemy's DTI (his own class is built on uEnemy's vtable)
    "dti_allocator": 0x1076CC,
    "unit_init": 0x627D14,            # cUnit's constructor (MH Generations 0x879140)
    "unit_fini": 0x627DA0,            # its destructor, empty (0x8791D0)
    "mt_vec_ctor": 0x1001F5,          # the runtime's array constructor, Thumb (0x2EF8E8)
    "mt_vec_dtor": 0x1013E5,          # and destructor, Thumb (0x2F5D80)
    "game_main": 0x1057194,           # the variable holding the main object
    # A new monster id (core/monsters/porting/new_id.c)
    "factory_fail": 0x69144C,          # FUN_00690228's failing default: no object
    "quest_monster_flags": 0x6A74F8,   # FUN_006a74f8(quest, u8 flags[124]): the quest's monsters
    "enemy_data_load": 0x6894B8,       # FUN_006894b8(manager, id, variant): loads its etd/emd
    "monster_data_manager": 0xF32004,  # the variable holding sEnemy: the monsters' data, the spawn requests
    # The packs' loader (monsters/porting/pack_loader.c; 4, and "As
    # built: P2 loader"): nn::fs::FileStream (the stream {file | bit 0, u64 position, u64 size}), the game's panic and
    # a monster's resource set
    "file_stream_open": 0x10BAF8,      # FUN_0010baf8(stream, const u16 *path, mode 1): TryInitialize; <0 failure; the
    #                                    split title hooks its entry (file_stream_open_body)
    "file_stream_size": 0xCEED70,      # FUN_00ceed70(stream, u64 *size): <0 failure
    "file_stream_read": 0x47BFB4,      # FUN_0047bfb4(stream, s32 *read, buffer, size): until size or 0; <0 failure
    "file_stream_close": 0x10BBF8,     # FUN_0010bbf8(stream word 0 & ~1): the file's slot 12 (Finalize is inline)
    "game_panic": 0x10B3C8,            # FUN_0010b3c8(state, format, ...): the text, its handler, *0 = 0xDEADBEEF
    "game_panic_state": 0x10BD2D0,     # the panic's state its callers pass (the literal loaded at 0x693580)
    "enemy_resource_set_load": 0x682CC8,   # FUN_00682cc8(manager, set, id): reads em_resources[id] (its one call:
    #                                        FUN_0068fd94 at 0x68FE20)
    # New quests (gameplay/quests/quest_unlock.s)
    "quest_cleared": 0xC21FE0,         # FUN_00c21fe0(save, quest id): non-zero if cleared
    # The Dalamadur Heart (gameplay/ultimate/heart.py)
    "item_box_count": 0xC21C10,        # FUN_00c21c10(save, item): how many the item box holds (at most 999)
    "quest_result_is": 0x6B4014,       # FUN_006b4014(quest manager, kind): non-zero if the quest's result is that kind
                                       # (1: a clear, the test the rewards' boxes make)
    "quest_no_box_rewards": 0x69AEF8,  # FUN_0069aef8(quest manager): 1 for a quest without box rewards (+0xAD64 bit 30)
    "town_frame_next": 0x9ECBF8,       # FUN_009ecbf8(town): the call at 0x9D9440 in the town's per-frame update
    "result_rewards_build": 0xAB8C70,  # FUN_00ab8c70(result scene): builds the rewards pages' cells (0xACD45C calls it)
    "pouch_room_resume": 0xC21F28,     # FUN_00c21f24 (the town pouch's room for an item), after its first instruction
    "quest_pouch_room_resume": 0x5E59FC,   # FUN_005e59f4 (the quest pouch's room), after its second instruction
    "story_flag": 0xC1C278,            # FUN_00c1c278(save, flag): non-zero if the story flag is set (layered ranks)
    "quest_available_body": 0xA15B64,  # FUN_00a15b60's second instruction (the hook runs the first)
    # The save's cleared bits past 512 (gameplay/quests/quest_bits.s): after each hooked `add rA, rA, #0x3F4`
    "quest_bit_set_resume": 0xC1F1BC,     # FUN_00c1f170 (sets a quest's bit), after 0xC1F1B8
    "quest_bit_count_resume": 0xC21EA8,   # FUN_00c21e24 (counts the cleared quests), after 0xC21EA4
    "quest_bit_read_resume": 0xC22050,    # FUN_00c21fe0 (quest_cleared), after 0xC2204C
    # The save's Felyne marks past the window (equipment/new_gear/felyne_marks.s): after each hooked `add` of the id
    # and the base, and each function's way out with no mark
    "felyne_mark_get_resume": 0xC1E9C4,   # FUN_00c1e998(save, type, id, array): a mark, after 0xC1E9C0
    "felyne_mark_get_none": 0xC1EA44,     # its mov r0, #0; bx lr
    "felyne_mark_set_resume": 0xC1FB04,   # FUN_00c1fadc(save, type, id, array): sets a mark, after 0xC1FB00
    "felyne_mark_set_none": 0xC1FB48,     # its bx lr
    "felyne_mark_clear_resume": 0xC22704,  # FUN_00c226dc(save, type, id, array): clears a mark, after 0xC22700
    "felyne_mark_clear_none": 0xC22748,   # its bx lr
    "felyne_mark_had_resume": 0xC2359C,   # FUN_00c23500(save, data, entry): a piece into the box, after 0xC23598
    "felyne_mark_had_none": 0xC235CC,     # its pop {r4, r5, pc}
    # Monster phases (gameplay/monster_phases/monster_phases.s)
    "monster_theme": 0x30E16C,         # FUN_0030e16c(manager, monster id, u8 *queue, u32 *request)
    "music_play": 0x309D5C,            # FUN_00309d5c(manager, player, state, queue, [request, instance, force])
    "quest_music_start": 0x301BF8,     # FUN_00301bf8(manager): the sound manager's reset at a quest's start
    # The hunt probe (research/probes/asm/hunt_log.s)
    "music_update": 0x308744,          # FUN_00308744(manager): the music state machine, once a frame
    "music_stop": 0x3069E8,            # FUN_003069e8: stops a player
    "rage_recompute": 0x922D1C,        # FUN_00922d1c(monster): rage / Frenzy multipliers
    # New hunter equipment (equipment/new_gear/new_recipes.s)
    "recipe_body": 0x2F2110,           # FUN_002f210c's second instruction (the hook runs the first, cmp r1, #0)
}

# Alatreon's shells in MH4U (core/monsters/porting/sdk/enemy_4u.h): MH4U
# builds uShell<n> from a record (shell_create_4u); the species call each record's wrapper.
GAME_SYMBOLS |= {
    # A Felyne's gear (equipment/layered/felyne_looks.c)
    "felyne_model_weapon": 0x2F6C98,    # FUN_002f6c98(equipment, id): a weapon's model number
    "felyne_model_armor": 0x2F5F24,     # FUN_002f5f24(equipment, type: 0 body, 1 head, id)
    "felyne_model_body": 0x2F6C20,      # FUN_002f6c20(equipment, 0, id, gender): id 0 the base's body
    "felyne_model_pair": 0x2F1438,      # FUN_002f1438(equipment, [kind, 0, id])
    "felyne_model_pair_body": 0x2F1FA8,  # FUN_002f1fa8(equipment, [kind, 0, id], gender)
    "felyne_suit": 0x2F8930,            # FUN_002f8930(equipment, pair): a body that is a whole suit
    "felyne_head_case": 0x2F8A34,       # FUN_002f8a34(equipment, pair): the helm that opens and closes
    "felyne_effect": 0x69998C,          # FUN_0069998c(manager, actor, model, pair): a piece's effect by its real id
    "felyne_quest_effect": 0x699D5C,    # FUN_00699d5c(manager, actor, model, pair): the same in a quest
    "felyne_quest_effect_resume": 0x699D60,   # its second instruction (felyne_joints.s)
    "felyne_scene_effect": 0x6997C4,    # FUN_006997c4(manager, model, pair, record): the same in a cutscene
    "felyne_scene_joints": 0x69A484,    # FUN_0069a484(manager, actor, pair, record): a suit's joints in a cutscene
    "felyne_main_record": 0xC2065C,     # FUN_00c2065c(save): the main cat's record
    "felyne_card_record": 0xC21EE0,     # FUN_00c21ee0(save, i): the board's cat i (below its room, hired), or 0
    "felyne_second_record": 0x697028,   # FUN_00697028(): the second cat's record, or 0
    "felyne_main_active": 0xA2D8D4,     # FUN_00a2d8d4(): the main cat may go on quests
    # A Felyne weapon's place on its back (equipment/mhgen/felyne_hang.c): FUN_00696120's four records
    "felyne_hang_places": 0x10B5300,    # .bss, a vec4 position each (0xD1F5D8 fills it)
    "felyne_hang_angles": 0xFB83A0,     # three u32 angles each
    # The quest cats' loader (FUN_0069a688's; felyne_hang.c, felyne_quest_carry): +0x24 + 4 i cat i, +0x64 + 0x5c i
    # + 4 part cat i's model of each part
    "felyne_cat_loader": 0xFB8328,
    # A Felyne's coat on an MH XX piece's skin patch (equipment/mhgen/felyne_coat.c)
    "felyne_lobby_colour": 0x6973D0,    # FUN_006973d0(manager, actor, part, colour): a lobby cat's colouring
    "felyne_quest_colour": 0x972E78,    # FUN_00972e78(cat): a quest cat's colouring
    "material_texture": 0xCFB540,       # FUN_00cfb540(material, name): the texture object of a texture parameter
    "material_set_texture": 0x636A5C,   # FUN_00636a5c(material, name, texture): sets it (references, GPU word)
    "model_materials_changed": 0x1A64C0,   # FUN_001a64c0(model): drops its cached display lists
    "felyne_actor_update": 0xA3725C,    # FUN_00a3725c(obj, actor, record): a live cat takes a record's gear
    "felyne_town_actor": 0xA5E49C,      # FUN_00a5e49c(obj, 0): the main cat in the area, or 0
    "felyne_second_actor": 0x9FD784,    # FUN_009fd784(obj): the second cat in the area, or 0
    "felyne_try_on": 0xA266A4,          # FUN_00a266a4(obj, part, id, record, mode): opens the Felyne preview
    "felyne_try_on_ready": 0xA64E10,    # FUN_00a64e10(obj): its cats are loaded
    "felyne_try_on_close": 0xA11C54,    # FUN_00a11c54(obj, 1): closes it
    "felyne_try_on_turn": 0xA26910,     # FUN_00a26910(obj, 1): the stick turns it, moves and zooms its camera
    "preview_frame_bind": 0x59E5D0,     # FUN_0059e5d0(frame): the preview's frame widget, bound once
    "preview_frame_show": 0x59F56C,     # FUN_0059f56c(frame, mode)
    "preview_frame_reset": 0x59E8F8,    # FUN_0059e8f8(frame)
}
GAME_SYMBOLS |= {
    "shell_manager_4u": 0xEF3CF0,       # the variable holding the shell manager
    "shell_create_4u": 0x660E88,        # FUN_00660e88(manager, n, record): uShell<n>
    "shell_launch_4u_001": 0x661BEC,    # (manager, owner, info, sub-kind, attack): uShell001
    "shell_launch_4u_005": 0x661D18,    # (manager, owner, pos, sub-kind, attack; scale in s0): uShell005
    "shell_launch_4u_008": 0x661E50,    # (manager, owner, sub-kind, vector): uShell008
    "shell_launch_4u_029": 0x66242C,    # (manager, a, owner, b, pos, area, attack): uShell029
}

# Alatreon's body effects (core/monsters/porting/sdk/enemy_4u.h enemy_effect_request): a monster's motion effect
# component (this+0xC78) plays the records of its two MEFs.
GAME_SYMBOLS |= {
    "mef_find_4u": 0x398F70,            # FUN_00398f70(mef, id): the record object (its record at +8), or 0
    "mef_play_4u": 0x391B50,            # FUN_00391b50(component, record, id): plays it as a motion event does
}

# The network session flag Alatreon reads (core/monsters/porting/sdk/enemy_4u.h quest_value_7d4): MH Generations keeps
# it in its quest manager (+0x7D4), MH4U in its game control.
GAME_SYMBOLS |= {
    "game_control_4u": 0xFB6B7C,        # the variable holding the game control (master_id +0x2F, host_id +0x2E)
    "game_online_4u": 0x2B5AC8,         # FUN_002b5ac8(control): its +0x5D, 0 or 1
}

# MH Generations' effect player, ported (core/monsters/porting/sdk/proof_api.h): the engine functions it calls, under
# the names its C uses (MH Generations': proof/gen_symbols.py).
GAME_SYMBOLS |= {
    "resource_add_ref": 0xBE2734,       # FUN_00be2734(resource): takes a reference
    "resource_release": 0xBE2768,       # FUN_00be2768(resource): drops one
    "mt_memcpy": 0x10ED68,              # FUN_0010ed68(dst, src, size)
    "mt_ceilf": 0xD131E8,               # FUN_00d131e8(s0): ceilf
    "mt_memset": 0x111DF8,              # __aeabi_memset(dst, size, byte)
    "mt_delete": 0x300B04,              # operator delete (one of its three copies)
    "mt_delete_array": 0x2FF4E8,        # operator delete[] (a copy of the same code)
    "mt_memclr": 0x2FF080,              # __aeabi_memclr(dst, size)
    "mt_memset_core": 0x10B920,         # where mt_memset goes on (identical code to MH Generations' 0x2F74B4)
    "mt_cs_enter": 0x10C064,            # a critical section entered
    "mt_cs_leave": 0x10C0C8,            # and left
    "system_init": 0x10724C,            # cSystem's constructor (identical code)
    "system_fini": 0x107288,            # cSystem's destructor (identical code)
    "mt_lock_all": 0x1057180,           # s8 that makes every cSystem lock (MH Generations 0xDB7BB8: both read it
                                        # as ldrsb next to the object's +0x10, 94 and 78 times)
    "mt_vec3_zero": 0x10E6378,          # (0, 0, 0, 0), written at start-up (the math constants block)
    "mt_vec3_one": 0x10E6388,           # (1, 1, 1, 0)
    "game_control": 0xFB6B7C,           # sGameControl (game_control_4u; MH Generations' *0xDA7F80: both hold the
                                        # current area, MH4U at +0xC90)
    "proof_default_color": 0x104DF94,   # a zero color word; MH Generations 0xDAE8E4 (22 readers each)
    "sunit_add": 0x64608C,              # FUN_0064608c(sUnit, line, unit, u64 group): a unit onto a line (0x894E74)
    "sunit": 0x10572F8,                 # the variable holding sUnit (MH Generations 0xDB7EA0)
    # The scene gate (monsters/porting/pack_loader.c scene_gate): the variable holding sMhArea (its area stack: +0x3818
    # the count, +0x3820 eight slots; its
    # move FUN_00642c64 asks each unstarted area's slot 0x18 whether it can start), aQuest's vtable and the town's
    # areas' (aVillage, aEvent, aArena: "Code manager step 3")
    "mh_area": 0x1057298,
    # A New 3DS's packs ("As built: New 3DS without the manager"): the variable holding the system object (its +0x244C
    # is FUN_001067a8's answer, 1 on a New 3DS) and the main loop FUN_00105acc(system), called once at 0x104700
    "game_system": 0x105728C,
    "game_main_loop": 0x105ACC,
    "quest_area_vtable": 0xE655C8,
    "village_area_vtable": 0xE6C170,
    "event_area_vtable": 0xE650F4,
    "arena_area_vtable": 0xE650BC,
    "mt_idivmod": 0x2FE210,             # __aeabi_idivmod (MH Generations 0x2F1DD8)
    "collision_ground": 0x2BA968,       # sCollision's ground query (MH Generations 0x2F8C38)
    "collision_manager": 0x10574FC,     # the variable holding sCollision (MH Generations 0xDB80A4)
    "mt_vec3_up": 0x10E63B8,            # (0, 1, 0, 0), written at start-up (MH Generations 0xE2F450)
    "mt_cosf": 0xD13278,                # cosf (MH Generations 0xB15B68)
    "mt_sinf": 0xD145AC,                # sinf (0xB17950)
    "mt_vec3_x": 0x10E63A8,             # (1, 0, 0, 0), written at start-up (0xE2F440)
    "mt_vec3_z": 0x10E63C8,             # (0, 0, 1, 0) (0xE2F460)
    "mt_quat_identity": 0x10E6568,      # (0, 0, 0, 1) (0xE2F600, past the constants block, at the same offset)
    "effect_on_joint": 0xB001F0,        # uEffect placed on a joint (0x9BF9C8)
    "effect_in_world": 0xB00270,        # in the world (0x9BFA4C)
    "effect_on_axis": 0xB003AC,         # the third placement (0x9BFB94)
    "effect_set_list": 0xAFD76C,        # its resource and element masks (0x9BD1F0, the same code)
    "property_add": 0x342A14,           # MtPropertyList's add (0x4402E0)
    "unit_create_property": 0x627518,   # cUnit's createProperty, slot 4 (0x878AE4)
    # the drawn effect
    "effect_init": 0xB00580,            # uEffect's constructor (0x9C0538)
    "effect_fini": 0xB005FC,            # uEffect's slot 0, its destructor (0x9C05B8)
    "effect_slot52": 0xAFC6F8,          # uEffect's slot 52 (0x9BC570)
    "effect_update": 0xAFCA0C,          # uEffect's slot 10 (0x9BFCB0)
    "unit_angles": 0x6D4708,            # a unit's rotation from three angles (0x94A384)
    "unit_set_matrix": 0x24BE24,        # a unit's rotation and position (0x274508)
    "gen_color_zero": 0x104DF90,        # a zero color word (0xDAE8E0; engine_pairs.json)
    "particle_generator_dti": 0x110C4F8,   # cParticleGenerator's DTI (0xE31028; the same initializer)
    "particle_node_dti": 0x110C7B8,     # cParticleNode's DTI (0xE31048)
    # the tied sounds
    "sound_control": 0xFCCD6C,          # the variable holding sSoundControl (0xDA9A48; engine_pairs.json)
    "sound_bank_get": 0x39D330,         # bank i of a sound set, i < 11 at +0x64 (0x639998: 14 at +0x60)
    "sound_queue_at_pos": 0x312100,     # a sound request queued at a position (0x3F52E8)
    "sound_queue_plain": 0x31218C,      # unplaced (0x3F53E8)
    "sound_queue_on_joint": 0x312200,   # on a unit's joint (0x3F5458)
    "sound_queue_unplaced": 0x312098,   # way 0, no position (MH XX's 0x3F09A4, its entry play's way 3)
}

# adapter, engine side (core/monsters/porting/effect_player/adapter_4u.c)
GAME_SYMBOLS |= {
    "resource_manager": 0x10572EC,      # the variable holding sResource (0xDB7E90); its load is slot 14, not 12
    "effect_list_dti": 0x10E75F0,       # rEffectList's DTI (0xE31288; the static initializer names it)
    "quest_info_tbl_dti": 0x10A02D0,    # rQuestInfoTbl's DTI (FUN_00d3bfb4 registers it): a ported monster's images
                                        # entry's type (effect_player/entry_4u.c)
    "model_dti": 0x10E7530,             # rModel's DTI (0xE311E8)
    "mt_empty_string": 0xDF4FE0,        # the "" MtString::operator= loads (0xDE9A74; engine_pairs.json)
    "player_manager": 0xFB83E8,         # the variable holding sPlayer (0xDA5588; engine_pairs.json)
    "player_get": 0xAF9AB0,             # FUN_00af9ab0(sPlayer, i): hunter i, or 0 (0xAFED1C; engine_pairs.json)
    "proof_hunter_slots": 0x105729C,    # the variable holding sCamera, whose 8 slots of 0x1A8 bytes (0xDB7E18)
}

# adapter half 2, the monster side (core/monsters/porting/effect_player/monster_4u.c): what MH Generations' monster
# slots 39 and 40 do, MH4U's monster code calls directly
GAME_SYMBOLS |= {
    "enemy_hit_flags": 0x911D34,        # the ground query's last argument (slot 39, uFestaEnemy 0xAEF598)
    "enemy_hit_attr_flags": 0x91DFC0,   # its seventh (slot 40, uFestaEnemy 0xAEF77C)
}

# hook (core/monsters/porting/effect_player/hook_4u.c, proof_hook.py): the
# player's classes on MH4U's (their DTIs' parents, the base vtables their slots inherit), and the allocator
GAME_SYMBOLS |= {
    "mt_new": 0xD11E88,                 # operator new, nothrow (MH Generations 0xB1472C; engine_pairs.json)
    "dti_vtable": 0xE64D28,             # MtDTI's vtable, which its constructor 0x5BFABC writes (0xE06554)
    "object_dti": 0x10C1B0C,            # MtObject's DTI: cUnit's DTI's parent (MH Generations 0xE0AD68)
    "system_dti": 0x10E697C,            # cSystem's: sUnit's DTI's parent (0xE30024)
    "unit_dti": 0x10E699C,              # cUnit's, named by its initializer 0xD5ADB4 (0xE30044)
    "ueffect_dti": 0x10E7FB0,           # uEffect's, named by its initializer 0xD2E3C8 (0xE319C0)
    "unit_vtable": 0xE64E78,            # cUnit's, which its constructor (unit_init) writes (0xD6D7F8)
    "ueffect_vtable": 0xE6B990,         # uEffect's, 66 slots (0xD6F6B0)
    # a model's motion start (MH Generations 0x8A997C, "Slots
    "motion_start_4u": 0xB07B20,
                                        # 124 and 77"): its first instruction is hooked, proof_hook.MOTION_START
}

# The engine calls of core/monsters/porting/effect_player/drawn2.c
GAME_SYMBOLS |= {
    "unit_get_angles": 0xD00CC0,        # a unit's angles from its quaternion (MH Generations 0xAFAFE0)
    "effect_finish_step": 0x24EA98,     # uEffect's finish by its +0x118 (0x2771A8)
}

# The engine calls of core/monsters/porting/effect_player/drawn3.c
GAME_SYMBOLS |= {
    "effect_move": 0xAFFE6C,            # uEffect's slot 9 (MH Generations 0x9BF6A8)
    "effect_new": 0xB00624,             # uEffect's operator new (0x9C05E0)
    "sunit_add_like": 0x64605C,         # sunit_add with another unit's group (0x894E44)
}

# The engine's effects on his body (core/monsters/porting/effect_player/engine.c, the glue in hook_4u.c): what MH4U's
# enemy code calls where MH Generations' asks
# his body's PEL (the calls the glue stands in for), and the engine functions MH Generations' routines call, paired
GAME_SYMBOLS |= {
    "enemy_effects_4u": 0x919F38,       # the enemy update's effects (slot 48, the ground, the breath, MEF update)
    "enemy_status_effects_4u": 0x945418,    # the status effects (0x8DD300's place in the enemy update)
    "enemy_bomb_effect_4u": 0x934BDC,   # a bomb's hit (MH Generations' slot 203, 0x8CE66C)
    "mef_request_4u": 0x390F9C,         # FUN_00390f9c(component, id, s32): a record of the monster's MEF
    "mef_update_4u": 0x3933EC,          # FUN_003933ec(component): the motion effects of the frames just played
    "uchar_step_4u": 0xB07D60,          # uEnemy's slot 10 calls it after the enemy update (0x8A2124's place)
    "enemy_out_of_action": 0x94D7A8,    # MH Generations' slot 212 (0xAF0008; em050/pairs.py)
    "enemy_special_state": 0x95557C,    # 0x8F1D40 (the same constants)
    "enemy_positive_58e4": 0x9239FC,    # em+0x7A34 > 0 (0x8BD5D0, em+0x58E4 > 0: the same code)
    "enemy_positive_5978": 0x9306E4,    # em+0x7AC0 > 0 (0x8C9538, em+0x5978 > 0: the same code)
    "enemy_in_control_area": 0x94DEEC,  # mAreaNo is the game's (0x8EAFA8)
    "enemy_species_tuning": 0x93863C,   # the species' tuning record (0x8A1060; sdk/em_api.h)
    # his shells' PEL, list 2: a part's break (0x8DD0C8) and what it calls
    "enemy_break_4u": 0x944E80,         # (monster, part, x): MH4U's break routine (0x8DD0C8's place and code)
    "part_reward_4u": 0x6A8920,         # (quest, id, bit, 0, x): the quest's record of a broken part (0x8A5DA4)
    "quest_manager_4u": 0xFBEFFC,       # the variable holding the quest manager (MH Generations' *0xDA7134)
    "enemy_net_send": 0x917E84,         # (monster, 5, 2) after a reward (0x8B414C; em050/pairs.py)
}
# The Caravan's quests in the Hall (gameplay/caravan_hall/caravan_hall.c)
GAME_SYMBOLS |= {
    "quest_list_load": 0x69B250,       # FUN_0069b250(holder, kind): the counters' list (if none) and categories
    "quest_set_load": 0x69AF48,        # FUN_0069af48(holder, set): the quest files of a set's table, if no list
    "quest_category_add": 0x69CAA8,    # FUN_0069caa8(holder, id, stars, file): one quest into its category
    "counter_cards": 0x9DF900,         # FUN_009df900(lobby, counter): the quest counter's rank cards, a frame
    "counter_cards_open": 0xA19484,    # FUN_00a19484(lobby, counter, 1): which cards open (the game's hub switch)
    "counter_cards_look": 0xA59974,    # FUN_00a59974(lobby): the cards' places, pins, stars, names and board
    "counter_sign": 0xA1EABC,          # FUN_00a1eabc(lobby, mode, message): the counter's sign (0xB the Caravan's)
    "counter_leave": 0x9BAFBC,         # FUN_009bafbc(lobby): the counter's last call when it is left
    "lobby_flag": 0x9E05C0,            # FUN_009e05c0(lobby, flag): a story flag (0x2E the Caravan's High Rank)
    "board_slot": 0x2460FC,            # FUN_002460fc(S, sheet): a Quest Board slot's record (0: no quest posted)
    "board_quest": 0x24350C,           # FUN_0024350c(S, sheet): its quest's id
    "ticket_draw": 0xB8D614,           # FUN_00b8d614(hunter, player): the ticket over a hunter's head, a frame
    "ticket_records": 0x1083824,       # the players' tickets: 12 bytes each (+2 shown, +4 / +8 its shapes' refs)
    "sheet_draw": 0xA48DA0,            # FUN_00a48da0(lobby, sheet): a Quest Board sheet, a frame
    "archive_dti": 0x10E7370,          # rArchive's DTI (the resource manager's class of a .arc)
    "quest00_path": 0xB7E858,          # "loc\data\quest00": the Caravan's quest archive (aVillage's string)
    "quest01_path": 0xB7E870,          # "loc\data\quest01": the Hall's (what a village asks for with the combined list)
    "board_hunter_free": 0x2C9054,     # FUN_002c9054(hunter): the Quest Board's opening clears the hunter's pose
    "board_open": 0x9BCE50,            # FUN_009bce50(lobby, hunter): the Quest Board's state 0x13 of the lobby
    "board_close": 0x9BCDAC,           # FUN_009bcdac(lobby): the Quest Board closed, the lobby's state 0
    "counter_open": 0x9B3864,          # FUN_009b3864(lobby, hunter, npc): a counter opened (its greeting, its state 0)
    "counter_phrase": 0x9BCB90,        # FUN_009bcb90(lobby, phrase, answer): an NPC's fixed line (0 greeting, 1 bye)
    "village_send_off": 0xA65078,      # FUN_00a65078(lobby): a village's accept, the quest girl's send-off phrase
    "message_wait": 0x9AF568,          # FUN_009af568(lobby): the message box's answer (1 A, 2 B, 0 still shown)
    "talk_mode": 0x9D6AA4,             # FUN_009d6aa4(lobby): the town's talk mode (2 networked, 1 quest accepted, 0)
    "button_machine": 0xD8E494,        # FUN_00d8e494(boxes, keys, count): a touch screen's boxes, a frame
    "counter_rows": 0xED8B74,          # the counter's cards in its top and bottom rows, by hub (two bytes each)
    # The Quest Gate's standby
    "corner_prompt": 0xA67AA4,         # FUN_00a67aa4(lobby, slot, a, b, c, message): a corner's button prompt
    "standby_exit": 0x9CA764,          # FUN_009ca764(lobby, hunter): the halls' gate exit point (kind 3): the town's
                                       # mode 0x14, which tells the room and clears the standby
}
# Seamless co-op (gameplay/seamless_coop/seamless_coop.c)
GAME_SYMBOLS |= {
    "lobby_send": 0x244B10,            # FUN_00244b10(S, buffer, size): to the lobby (town: every member, flags 4)
    "session_send_town": 0x2466F8,     # FUN_002466f8(S, buffer, size): to every member (town: flags 0x10)
    "hall_motion_gate": 0x2C1134,      # FUN_002c1134(hunter): our hunter's motions are sent (hall kinds, networked)
    "hunter_drawn": 0xB0A414,          # FUN_00b0a414(hunter): its draw byte set (the remote Felynes' owner test)
    "seamless_cat_spawn": 0xA00708,    # FUN_00a0050c: the remote Felyne's own tests and making (r4, r5, r7 set)
    "seamless_cat_none": 0xA0075C,     # FUN_00a0050c: the next lobby index
    "seamless_spawn_on": 0xA00624,     # FUN_00a0050c: the spawner past its test of Sunsnug Isle (stage kind 8)
    "seamless_cat_keep_on": 0xC3AB70,  # FUN_00c3ab04 (a Felyne's update): its tests after the owner's place
    "seamless_cat_kill": 0xC3AC3C,     # FUN_00c3ab04: the Felyne killed (its vtable +0x40)
}
# The Caravan's quests unseen by players without the option (gameplay/caravan_hall/caravan_net.c)
GAME_SYMBOLS |= {
    "net_send": 0xBB4A44,              # FUN_00bb4a44(net, buffer, size, dest, flags, channel): the transport's send
    "net_system": 0x10572DC,           # the variable holding the network system (+0x64 the transport)
    "net_active": 0xFB813C,            # the variable the hall's senders test first (0: no send)
    "station_list": 0xD0A624,          # FUN_00d0a624(system): the stations (+0x8474 our member number)
    "station_present": 0xD082D4,       # FUN_00d082d4(stations, member): non-zero while the member is connected
    "stream_seek": 0x3423F0,           # FUN_003423f0(stream, offset, whence): the board's message buffer rewound
    "stream_writer": 0xBB0274,         # FUN_00bb0274(writer, stream): a writer of 40 bytes on a stream
    "stream_write": 0xBB0130,          # FUN_00bb0130(writer, bytes, count)
    "stream_u32": 0xBB01CC,            # FUN_00bb01cc(writer, value): 4 bytes, big-endian
    "stream_u16": 0xBB01A4,            # FUN_00bb01a4(writer, value): 2 bytes, big-endian
    "stream_u64": 0xBB01F4,            # FUN_00bb01f4(writer, value): 8 bytes, big-endian
    "stream_writer_end": 0xBB02B4,     # FUN_00bb02b4(writer): the writer's end
    "board_clock": 0x64E864,           # FUN_0064e864(u64 *now): the clock the board times a group's quest with
    "board_update": 0x236398,          # FUN_00236398(QB): the Quest Board's frame (hellos, messages, its view)
    "board_build": 0x2363B8,           # FUN_002363b8(QB): its view built again from the records
    "board_counters": 0xEF3224,        # the posts' key counter, then this console's departures (a kind 4's count)
    "chosen_set": 0x248A20,            # FUN_00248a20(S, player): (s8) the player's chosen set of a quest's own gear
}
# Village story cutscenes played together online (gameplay/story_cutscenes/story_cutscenes.c; docs/gameplay/
# quest_cutscenes_online.md, "As built")
GAME_SYMBOLS |= {
    "event_intro_queue": 0x1A0740,     # FUN_001a0740(ev, quest): the Hall's intro cutscenes queued (0: none)
    "event_queue": 0x19D208,           # FUN_0019d208(ev): the quest's cutscenes queued at the load (state 2)
    "event_start_test": 0x1A2A5C,      # FUN_001a2a5c(ev, slot entry): > 0, the slot's cutscene starts now
    "event_start": 0x1A02F4,           # FUN_001a02f4(ev): the first queued slot that passes its test, started
    "event_frame": 0x19DFB8,           # FUN_0019dfb8(ev): the event player's frame
    "event_end": 0x1A0354,             # FUN_001a0354(ev): a cutscene's end (seen record, Gallery, holds released)
    "event_playing": 0x1A1FF8,         # FUN_001a1ff8(ev): an event plays (state below 6): monsters keep still
    "event_active": 0x19FBF0,          # FUN_0019fbf0(ev): an event is active (the Gallery, +0x20 or +0x21)
    "sound_event_ready": 0x30978C,     # FUN_0030978c(sound): the event's sounds loaded (state 3's wait)
    "enemy_stage": 0x68AA90,           # FUN_0068aa90(sEnemy): the staging of sEnemy + 0x137C's slot (held monsters)
    "quest_condition": 0x6AC148,       # FUN_006ac148(quest, kind, 0, value): a condition met (kind 5: a cutscene's)
    "player_connected": 0x240834,      # FUN_00240834(S, p): quest player p still in the session
    "hunter_alive": 0xB3B344,          # FUN_00b3b344(hunter): HP above 0, not group 9, the quest not over
    "hunter_exit_reset": 0xAF7EF8,     # FUN_00af7ef8(sPlayer, 1): an area exit's first step
    "hunter_exit_stop": 0xB6D468,      # FUN_00b6d468(hunter): ... its second
    "hunter_exit_clear": 0xB24204,     # FUN_00b24204(hunter): ... its third
    "hunter_exit_action": 0xB6D478,    # FUN_00b6d478(hunter, 8): ... its action
    "load_held": 0x2AF7EC,             # FUN_002af7ec(gm): an area change's load is held off
    "area_request": 0x2B16AC,          # FUN_002b16ac(gm, area, door): an area change requested (gm + 0xCC0 bit 1)
    "area_entry": 0x6C276C,            # FUN_006c276c(stage, area, 0, from, position, angle, door): the arrival's entry
    "hunter_area_watched": 0xB08230,   # FUN_00b08230(hunter): his area is the watched one (the
                                       # function hunter_in_watched_area names in parts only the full build has)
    # the notices (gameplay/story_cutscenes/story_notices.c, story_notices_fill.c)
    "message_queue": 0xB8C0F8,         # FUN_00b8c0f8(type, kind, message, a0..a3): a message box entry (0: full)
    "message_append": 0xB83F20,        # FUN_00b83f20(kind, message, a0, a1, a2, a3): a line on the last entry
    "dialog_fill": 0xB9E3CC,           # FUN_00b9e3cc(pane ref, message, a0): a box line of kind 0 (the Dialog file's)
    "text_renderer": 0x109A220,        # the game's text renderer: + 0xA0 the width of the text laid out last (float)
}
# Expeditions posted as quests (gameplay/expedition_post/expedition_post.c)
GAME_SYMBOLS |= {
    "expedition_record_of": 0xC1E46C,  # FUN_00c1e46c(save, rank): the rank's expedition record (0x108 bytes)
    "expedition_rare_of": 0xC22B5C,    # FUN_00c22b5c(save, rank): the rank's rare bit
    "quest_start_clear": 0x6AA194,     # FUN_006aa194(quest manager, quest): a quest's state cleared as it starts
    "session_view": 0x23EB60,          # FUN_0023eb60(S): the group's view of the board (S + 0x620; 0 offline)
    "board_post": 0x23A3CC,            # FUN_0023a3cc(board, most hunters, a, b, message, length, ...): a post sent
    "everwood_open": 0xA13CB0,         # FUN_00a13cb0(lobby, rank): the map's place 7 + rank is open
    "lobby_beep": 0x28A724,            # FUN_0028a724(): the refusal's sound
    "info_frame": 0xA6C234,            # FUN_00a6c234(lobby): the map's expedition window, a frame (1: Depart pressed)
    "board_enter": 0x242F48,           # FUN_00242f48(S, quest, 0, hub): a quest posted to the Quest Board (1: done)
    # The Quest Counter's taking of a quest, which a posted expedition's poster goes through
    "quest_accept": 0x9BCFA0,          # FUN_009bcfa0(lobby, hunter, quest, mode): a quest taken (mode 1 the counter's:
                                       # the host's ticket, the fee paid; 2 the board's): lobby + 0x97C4 / + 0x97C6
    "quest_data": 0x6AE8A4,            # FUN_006ae8a4(quest manager, quest): the quest's loaded data, or 0
    "quest_players": 0x6B9674,         # FUN_006b9674(quest manager, data, arena): the most hunters (4 unless its
                                       # conditions say fewer)
    "quest_fee": 0x6B9784,             # FUN_006b9784(quest manager, quest): its fee
    "money_enough": 0xC27748,          # FUN_00c27748(save, amount): the zenny cover the amount
    # The game's message windows (Yes / No prompts; the window table of 12-byte entries at 0xDF55C2 holds the Lobby's
    # "Depart on the Expedition?" as id 0x66): the one the post's confirmation opens
    "msgwin_open": 0x2A5770,           # FUN_002a5770(id): the window `id` opens (1: done)
    "msgwin_answer": 0x288674,         # FUN_00288674(id, 0 Yes | 1 No): the open window's answer is that one
    "msgwin_close": 0x28A49C,          # FUN_0028a49c(id): the window closes
    "msgwin_is_open": 0x2985E8,        # FUN_002985e8(id): the window is open
    "msgwin_text": 0x28A5CC,           # FUN_0028a5cc(): the active window's text, as its table entry says
    "msgwin_state": 0x109A350,         # the windows' state: +0xE0 the active window's table entry, +0xED the depth
}
# Shells, the hit records (part 1: core/monsters/porting/effect_player/shell_object.c, shell_4u.c): the hit records'
# constructors and destructor (em050/pairs.py SHELL_PAIRS
# "same" rows) and MH4U's uCoord, which the port's shell object stands on (its constructor writes the vtable 0xE65B14;
# slots 0 and 4 from it)
GAME_SYMBOLS |= {
    "hit_atk_init": 0xB70308,           # MhHitAtk's constructor (MH Generations 0x9C86FC)
    "hit_atk_fini": 0xB70404,           # its destructor, empty (0x9C8888 releases its rHitSize)
    "hit_body_init": 0xBDC318,          # MhHitBody's constructor (0xA0880C)
    "ucoord_init_4u": 0x6D4EDC,         # uCoord's constructor (MH Generations 0x94AB9C)
    "ucoord_fini_4u": 0x6D4FB0,         # its slot 0: b cUnit's (0x94AC70)
    "ucoord_create_property_4u": 0x6D3A30,  # its slot 4 (0x94974C)
    "ucoord_dti_4u": 0x10E78B0,         # its DTI (slot 5 0xD00CB4 returns it; MH Generations 0xE31520)
    "ucoord_vtable_4u": 0xE65B14,       # its vtable, 22 slots (0xD6E760)
}

# Shells, the hit records (part 2: core/monsters/porting/effect_player/shell_core.c, shell_4u.c): the hit records'
# functions the core calls (em050/pairs.py SHELL_PAIRS
# "same" rows) and MH4U's attack fill, which the fill adapter runs (SHELL_PAIRS hit_atk_fill_shell)
GAME_SYMBOLS |= {
    "hit_atk_push": 0xB700E4,           # MhHitAtk's slot 7 (MH Generations 0x9C80AC)
    "hit_body_push": 0xBDC1E4,          # MhHitBody's slot 7 (0xA0872C)
    "hit_body_setup": 0xBDC1F8,         # MhHitBody's setup (0xA08740)
    "hit_atk_fill_4u": 0xB700F8,        # (record, kind, owner, source, spheres, +8, +0x66): uShell's 0x9A9624's fill
}

# ==== shells: what MH Generations' shell bases 00, 01 and 11 call of the engine (engine_pairs.json and the shell pairs,
# em050/pairs.py SHELL_PAIRS) ====
GAME_SYMBOLS |= {
    "enemy_copy_joint_matrix": 0x930894,   # 0x8C96B8: a joint's world matrix (engine_pairs.json, verified)
    "bit_ref_copy": 0xD11F98,              # 0xB14824: a bit reference's copy (the same five instructions)
    "mt_mat_identity": 0x10E6448,          # 0xE2F4E0: the identity matrix, written at start-up
    "collision_ray_attr": 0x2B96E4,        # 0x2F6C38: a ray's hit attribute (engine_pairs.json, verified)
    # 0x2F6F1C (MH XX 0x2CEE8C, xx_pairs.json verified): the line query (from, to, area, out, normal, record, kind,
    # mask), MH XX's base 46's setup's (engine_pairs.json: the candidate the line checks 0x2B9888 / 0x2B9CD4 call)
    "collision_line_query": 0x2B9904,
}
# ==== end of shell bases 00, 01 and 11 ====

# ==== shell bases 41 and 02 (core/monsters/porting/effect_player/shell_base41.c, shell_base02.c). Pairs of
# engine_pairs.json (verified), as its rows give them (the
# bit reference copy and the identity matrix are bit_ref_copy and mt_mat_identity above) ====
GAME_SYMBOLS |= {
    "enemy_copy_joint_matrix": 0x930894,    # a joint's world matrix copied (MH Generations 0x8C96B8; votes 6/7)
    "collision_ground_y": 0x2BAD24,         # the ground's height under a point (0x2F9354; votes 6/6)
    "sound_request_unit": 0x312484,         # a sound at a unit's position (0x3F5708; votes 5/5)
    # the owner's playing bank-0 sound moved to a point (0x3EDBF8: the same code; SHELL_PAIRS owner_sound_bank,
    # candidate: no species of both games calls it)
    "owner_sound_bank_play": 0x301074,
    # MH4U's way to put a model in the world, which the adapter takes for MH XX's blob shadows (docs/monsters/
    # effects.md, "The shadow in MH4U"): the effect manager's model request FUN_00c092c8 gets its uModel from its slot
    # 28, this function (r0 unread: uModel's operator new 0x9623F0 for 0xC78 bytes aligned 0x10, then its
    # constructor 0x9620FC; 0 when out of memory)
    "umodel_new": 0xC09264,
}
# ==== end of shell bases 41 and 02 ====
# Shells, the manager (core/monsters/porting/effect_player/shell_mgr.c):
# MtArray's DTI, whose allocator sShell's lists and base 11's float array take. Verified: the same static initializer,
# 0xB3C128 / 0xD43DC4, instruction for instruction ("MtArray", parent MtObject's DTI, size 0x14;
# tests/monsters/alatreon/test_alatreon_shell_classes.py), and each game hands nearly every load of it to the DTI's
# allocator getter (1183 of 1193 in MH Generations, 320 of 326 in MH4U)
GAME_SYMBOLS |= {
    "mt_array_dti": 0x10E65D4,          # MtArray's DTI (MH Generations 0xE2F6AC)
}
# ==== shells: what uShellEnemy and the shared helpers call of the engine (em050/pairs.py SHELL_PAIRS,
# engine_pairs.json) ====
GAME_SYMBOLS |= {
    "mt_acosf": 0xD12B58,                  # 0xB15448: acosf (SHELL_PAIRS acosf, same)
    "mt_atan2f": 0xD12DBC,                 # 0xB156AC: atan2f (engine_pairs.json, verified; inside matrix_to_euler)
    "mt_asinf": 0xD12C84,                  # 0xB15574: asinf (engine_pairs.json, verified; the same)
    "mtx_from_axes": 0xAAD40C,             # 0x9A7C40: a frame's matrix from its front and up (engine_pairs.json)
    "matrix_to_euler": 0xD076B0,           # 0xB0084C: a matrix's angles (engine_pairs.json; proof_math.TARGETS)
}
# ==== end of uShellEnemy and the helpers ====

# Mizutsune's state 2 (core/monsters/mizutsune/em082 state2*.c):
# the MH4U pairs em082/pairs.py GEN_ENGINE_PAIRS gives (MH Generations' address in the comment)
GAME_SYMBOLS |= {
    "enemy_set_action": 0x935AC8,       # 0x8CFA84: setAction(st, no, 2) unless dead
    "enemy_cmd_next": 0x9399C0,         # 0x8D2AA4: the command table chooses now (0x945E60, mode 1)
    "enemy_contact_angle": 0x9276B4,    # 0x8C0710: a collision contact's angle (0x943A18)
    "enemy_contact_find": 0x9128E4,     # 0x8B017C
    "enemy_ground_beyond": 0x924040,    # 0x8BDD20: the ground height at a point beyond an angle
    "enemy_turn_by_joint": 0x9446B4,    # 0x8DC768
}

# Mizutsune's class and action machine (core/monsters/mizutsune/em082, sdk/em_api.h and enemy_4u.h): the MH4U pairs
# em082/pairs.py GEN_ENGINE_PAIRS gives (MH Generations'
# address in the comment)
GAME_SYMBOLS |= {
    "uEnemy_step": 0x955E5C,            # uEnemy's slot 10 (0x8F22FC is uFestaEnemy's)
    "enemy_is_tired": 0x92E998,         # 0xAEF830
    "enemy_homing_point_on_left": 0x91E130,  # 0x8B8AE4 (voted pair, em080/pairs.py; Hellblade's turn choices)
    "enemy_motion_at_frame": 0x941DBC,  # 0x8DA7A0
    "enemy_set_parts_vital": 0x93CFD4,  # 0x8D5DA8
    "enemy_flag_4c7_clear": 0x939090,   # 0x8D24CC
    "enemy_bits_5893_low": 0x940B50,    # 0x8D916C
    "enemy_drop_item": 0x911F58,        # 0x8CA1B8
    "area_ground_4u": 0x6C2888,         # (stage, area): the current area's ground height (0x8A5BC0 takes the area)
    "stage_4u": 0xFCF45C,               # the variable holding the stage object 0x6C2888 reads (MH Generations'
                                        # stage gimmicks, *0xDA9FB8)
    "enemy_motion_at_frame_1": 0x94A50C,    # 0x8E3304
    "enemy_landed": 0x93E4E8,           # 0x8D679C
    "enemy_joint_motion_delta": 0x936960,   # 0x8D0164
    "enemy_sleep_on": 0x91B130,         # 0x8D5724
    "enemy_sleep_off": 0x93C970,        # 0x8D56EC
    "enemy_sleep_start_4u": 0x93BAA8,   # 0x8D4830 takes his sleep's length from the DTP itself
    "enemy_sleep_heal_4u": 0x93BAC0,    # 0x8D4964 reads the period and the rate from the DTP itself
    "enemy_stamina_add": 0x91B7E8,      # 0x8B6BB4
}
# Mizutsune's attacks, state 7 part A
GAME_SYMBOLS |= {
    "enemy_play_motion_if_new": 0x920058,   # 0x8B4CB8 (MH XX's 0x8A6F64: his 1/0x14)
    "enemy_turn_by_joint": 0x9446B4,    # 0x8DC768
    "enemy_set_action": 0x935AC8,       # 0x8CFA84
    "enemy_set_end_flag": 0x927730,     # 0x8C0730
    "enemy_joint_motion_pos": 0xB06408,     # 0x8A9BC8
    "joint_set_quat": 0x960244,         # 0x954ECC
    "joint_update_matrix": 0x960F80,    # 0x955AAC
}
# Mizutsune's attacks, state 7 part B
GAME_SYMBOLS |= {
    "enemy_motion_started": 0x91AD14,   # 0x8B6050
    "enemy_turn_toward_over_frames": 0x93F1FC,  # 0x8C8C4C
    "enemy_turn_share": 0x92FBC4,       # 0x8C8CC4
    "enemy_angle_step": 0x91AB28,       # 0x8B5E88
}
# Mizutsune's state 3
GAME_SYMBOLS |= {
    "enemy_move_accel_turned": 0x9165CC,    # 0x8B29A0
    "enemy_rates_zero": 0x90E4D8,       # 0x8AD5A0
}
# The large bubbles' bind in the hunter's code (gameplay/bubbleblight/bubble_bind.s)
GAME_SYMBOLS |= {
    "hunter_motion": 0xB0C700,          # FUN_00b0c700(hunter, motion; s0 blend): plays a motion
    "hunter_motion_new": 0xB0C838,      # FUN_00b0c838(hunter, motion; s0): ... unless it is the one playing
    "hunter_act_start": 0xB23C98,       # FUN_00b23c98(hunter, act_st, act_no, flags): starts an action
    "hit_reaction_next": 0xB195E8,      # the hit's reaction block, 0xB195E4's second instruction (mov r0, r4)
    "hit_reaction_done": 0xB19690,      # ... the end of the hit's reaction: nothing started
    "slide_resume": 0xB12040,           # the act_st-6 dispatcher's exit (FUN_00b10edc), after the hooked 0xB1203C
    "hunter_is_local": 0xD04FBC,        # FUN_00d04fbc(hunter): the local player's hunter
    "vector_turn": 0xAAD5B0,            # FUN_00aad5b0(vec, angle): turns (x, z) of vec[0] / vec[2] by the angle
    "hunter_push": 0xB2A9B8,            # FUN_00b2a9b8(hunter; s0): the Snowman's push along the facing
    "hunter_dive": 0xB543AC,            # FUN_00b543ac(hunter): the dive (act_st 1, act 0xE), steps 0-3
    "glide_resume": 0xB545D4,           # the dive's epilogue (vpop {d8,d9}) after the hooked 0xB545D0 (add sp, 0x14)
    "hunter_is_snowman": 0xD06158,      # FUN_00d06158(hunter): in the Snowman (family A)
}

# Mizutsune's shells
GAME_SYMBOLS |= {
    "mt_new_array": 0xD11E20,           # 0xB146E8: operator new[] (std::nothrow, unread), the same 17 instructions
}

# New items (equipment/new_gear/item_obtained.s): the second instruction of the "ever obtained" bit's reader and writer,
# after the replaced first one
GAME_SYMBOLS |= {
    "item_get_body": 0xC1BEFC,          # FUN_00c1bef8(save, data, id)
    "item_set_body": 0xC1AC94,          # FUN_00c1ac90(save, data, id)
}

# Glavenus' launchers: the next serial number of a shell launch and the
# manager that counts them (MH Generations 0xA26078, 0xDA4178)
GAME_SYMBOLS |= {
    "global_next_serial": 0xBE9A0C,
    "global_serial_manager": 0xFB6FB8,
}

# Glavenus' states 2, 3, 6 and 8 (core/monsters/glavenus/em080/em080.h):
# engine functions of engine_pairs.json with an MH4U address, under the names his C uses
GAME_SYMBOLS |= {
    "enemy_set_action_0_7": 0x911AD0,           # 0x8AFAAC
    "enemy_hunter_in_reach_ahead": 0x912334,    # 0x8AFEF4
    "enemy_set_float_5c": 0x916140,             # 0x8B270C
    "enemy_hunter_check": 0x92B2E8,             # 0x8C475C
    "enemy_data_float_10": 0x93E7B4,            # 0x8D6BDC
    "enemy_data30_scaled": 0x9355C8,            # 0x8CF264
    "enemy_data_entry_4u": 0x91DF20,            # 0xAEDF50 (MH4U's record is *(result + 0x48))
    "enemy_snap_y_to_joint_status1": 0x94283C,  # 0x8DADC4
}

# Glavenus' states 9 and 13 (core/monsters/glavenus/em080/em080.h): engine
# functions of engine_pairs.json with an MH4U address, under the names his C uses
GAME_SYMBOLS |= {
    "enemy_camera_quake": 0x93E620,             # 0x8D6910
    "enemy_emset_mark_3": 0x948580,             # 0x8E0EA0
    "enemy_vital_add": 0x93BA30,                # 0x8D47D4
    "enemy_tired_add": 0x944C6C,                # 0x8DCE38
    "enemy_snap_to_ground": 0x942258,           # 0x8DAB48 (the rush and the flagged jump)
    "vec3_rotate_yaw": 0xAAD5B0,                # 0x9A7D98
}

# Glavenus' state 7, part B (core/monsters/glavenus/em080/em080.h): two
# engine functions of engine_pairs.json
GAME_SYMBOLS |= {
    "enemy_find_hunter_with": 0x918F70,         # 0x8B4BB0
    "enemy_homing_setup_packed": 0x935FC4,      # 0x8CFDEC
}

# Valstrax' four calls B1 marks "same" (core/monsters/valstrax/em086/pairs.py; each read in the update's code beside
# Generations' function in the comment: the same fields, the same callees)
GAME_SYMBOLS |= {
    "enemy_homing_setup": 0x916BCC,             # 0x8B2DB0: the homing slot's record addresses, then 0x92ED9C
    "enemy_hp_below_border": 0x90F9A0,          # 0x8AED00: mHpVital / mMaxHpVital <= the border rate
    "enemy_set_action_1": 0x91F744,             # 0x8B9B94: unless dead, setAction(st, no, 1, player) (0x90EFAC)
    "model_set_buffer_count": 0x957B84,         # 0x94C594: the model's array of 0x34-byte records, count at +0x234
}

# Three more of his "same" calls (phase D2, read in the update's code): slot 126's alpha, sound and em55d flag
GAME_SYMBOLS |= {
    "sound_request": 0x304C34,                  # 0x3EF4C4: owner (r4) + 0xD90 the sound bank, then the sound lookups
    "enemy_set_alpha": 0x90F7CC,                # 0x8AE474: two alpha floats at +0x7E78 / 0x7E7C (em+0xE28 data)
    "enemy_em55d_flag_80": 0x93A994,            # 0x8D3B74: 0x80 when the byte +0x629 (em+0xE28 data) is 1
}

# One more of his "same" calls (phase D7, research/engine_pairs/engine_pairs.json: verified, 13 of 13 votes): 7/0x30
# and 7/0x31 lower his drawn model by his base speed while in the air
GAME_SYMBOLS |= {
    "enemy_set_draw_ofs_y_by_size": 0x95542C,   # 0x8F1BF0: (this, y) draw_ofs.y (this+0xD14) = y x enemy_size_ratio
}

# Three more of his "same" calls (phase D3, read in the update's code): the motion state test and two turn tables
GAME_SYMBOLS |= {
    "motion_state_ended": 0xD02B48,             # 0xADF7DC: (state[+6] & 4) -> 1, else 0 (halfword here, byte in XX)
    "enemy_turn_table_start_1": 0x91DB5C,       # 0x8AAC3C: calls the turn-table start (0x92F420) with the extra arg 1
    "enemy_turn_table_step_1": 0x91DB7C,        # 0x8AAC5C: r2 = 1, then a tail call to the step (0x92F728)
}

# Valstrax' state 10 (phase D5, read in the update's code): layer 1's weight
GAME_SYMBOLS |= {
    "enemy_set_layer1_weight": 0xB054E0,        # 0x89A5B0: stores s0 at this+0x370+0x48 (+0x378 in XX)
}

# Valstrax' MH4U engine calls (phase G2e; each read in the update's code in Ghidra
# beside XX's function in the comment)
GAME_SYMBOLS |= {
    "mt_tanf": 0xD147B0,                        # 0xAFCCE0: tanf (s0), the shape of XX's, after sinf
    "enemy_aim_at_homing_point": 0x92FCBC,      # 0x8B7E20: (this, pitch step, yaw step) angle_step on em+0x1A8 / 0x1AC
    "enemy_camera_quake_roar": 0x93DEF0,        # 0x8C59A0: (this, entry, b): 0xC037BC(camera, this, kind 5 or 0x13)
    "enemy_camera_quake_end_5_13": 0x93DEB0,    # 0x8C5974: (this, now): ends the quakes of kinds 5 and 0x13
    "sound_stop": 0x2FFF74,                     # 0x3E828C: (manager, id, monster): the bank +0xD90's id, then the stop
    "enemy_get_hunter": 0x92C960,               # 0x8BE6A4: (this, kind, n): hunter n of the player manager, or 0
    "enemy_cat_comrade_pick": 0x92C90C,         # 0x8B89F0: (this, kind, n): the Palico of a target record, or 0
    "ground_query_4u": 0x2BA114,                # 0x895878 with sCollision first: (sCollision, this, top, bottom, area,
                                                # hit, a, flags, info) -> s0 the ground's height
    "enemy_timer_f20_reset": 0xB05184,          # 0x8A8E8C: this+0xD30 = 1.0 (this+0x1020 in XX)
}

# Valstrax' landing deafening (core/monsters/valstrax/em086/engine_4u.c), read in the update's code beside XX's in the
# comment
GAME_SYMBOLS |= {
    "sound_driver": 0x10572D4,                  # the variable holding the sound driver (XX *0xD3ED94 +0x18's): four
                                                # filter groups, 0x18 bytes from +0x9040: +0xC on, +0x10 type, +0x14 Hz
    "sound_layer_request": 0x307758,            # 0x3EAD80: (sSoundControl, layer, bank, id, owner) s0 the priority:
                                                # layer +0x20 + n * 0x14 fades in unless its priority is higher
    "sound_layer_stop": 0x2FAFC4,               # 0x3E43E0: (sSoundControl, code, bank, id, owner): codes 1, 3, 2, 4
                                                # fade layers 1-4 out when bank, id and owner match
    "sound_layer_volume_body_4u": 0x2FA198,     # 0x3E2BE8's pair (sSoundControl, layer) s0 -> s0, after its push
    "math_log10f_4u": 0xD13AA0, "math_powf_4u": 0xD13E38,   # s0 -> s0, (s0, s1) -> s0 (XX 0xAFB550, 0xAFC3B8)
}

# Valstrax's slot 175 and his wings' joint object (em086/engine_hooks_4u.c; "Fix: gaps from xx_not_ported")
GAME_SYMBOLS |= {
    "enemy_damage_part_store_4u": 0x920584,     # the damage function's store of a part's durability
    "enemy_damage_species_test_4u": 0x92053C,   # its Gogmazios test, after the load the hook replaces (0x920538)
    "joint_set_callback_4u": 0x95FAA4,          # XX 0x94D7A8: (joint, object)
    "enemy_joint_callback_4u": 0x91917C,        # uEnemy's joint object's update (this+0x8D30, joint, model): the bends
    "joint_callback_dti_4u": 0xD02710,          # that object's class's DTI (its slot 5)
}

# The game's code and data that the HUD, equipment and save sources once wrote as numbers (.equ / #define / .word):
# named here so their link keeps a relocation for them, which moves them to another game version
# (tests/game/executable/test_code_space_relocs.py refuses a raw address
# in a source)
GAME_SYMBOLS |= {
    "camera_control": 0x105729C,        # the variable holding sCamera (proof_hunter_slots); + 0xED5 the locked target
    "pad_control": 0x10572E0,           # the variable holding the pad object (+0x340 the GUI buttons held)
    "save_control": 0xFCF7EC,           # the variable holding the save object (its data starts 0x5C in)
    "gui_control": 0x1057534,           # the variable holding the GUI object (+ 0x100 the layout manager)
    # The looks message (equipment/layered/layered_online.c)
    "session_control": 0xFB82D0,        # the variable holding the session S (S + 0x87B8: the own slot)
    "session_send_all": 0x248A30,       # FUN_00248a30(S, buffer, size): to every other member, flags 0x10
    "session_send_to": 0x24A2A8,        # FUN_0024a2a8(S, member, buffer, size): to one member, flags 0x10
    "gear_send": 0x247F40,              # FUN_00247f40(S): "my gear changed" (type 0x15 kind 7), also applied to itself
    "game_online": 0x2B5AC8,            # FUN_002b5ac8(game manager): non-zero when networked
    "lobby_index": 0x24339C,            # FUN_0024339c(S, slot): the lobby index of a session slot (4 none)
    "quest_info": 0x2B3664,             # FUN_002b3664(game manager, player): a quest player's info
    "town_update": 0xA0050C,            # FUN_00a0050c(town): the hall's per-frame update
    "felyne_build": 0xC25A3C,           # FUN_00c25a3c(save, record, compact): a Felyne's record built from a compact
    "hall_cat_redress": 0xA47160,       # FUN_00a47160(scene, lobby index, compact): a hall cat takes its compact again
    "hall_cat_actor": 0x9FD790,         # FUN_009fd790(scene, 0, lobby index): the hall cat of that owner, or 0
    "net_receive_done": 0x2498A0,       # the end of FUN_002497d4, the game's message dispatcher
    "effect_control": 0x10572A4,        # the variable holding the effect manager (FUN_00b3f560 loads it)
    "effect_request_vtable": 0xE7F918,  # an effect request's vtable (the literal at 0xB3F95C)
    "hud_object": 0x108260C,            # the HUD object (bubble_icon.s)
    "intro_cutscenes": 0xF027B0,        # {u16 monster, u8 map, u8 area, ptr, ptr arc name}, ends with arc 0
    "equipment_control": 0xF3ED1C,      # the variable holding the equipment data object of the getters
    "lobby_hunter_loader": 0x109D8C4,   # the lobby's hunter model loader
    "preview_hunter": 0x109EB10,        # the variable holding the Smithy's preview hunter, once created
    # The Guild Card's 3D hunter (equipment/layered/layered_card.c): FUN_009fbd08 builds it from this static info
    "card_hunter_info": 0x109E970,
    "card_to_info": 0x9B9F30,           # FUN_009b9f30(screen, card, info): the card shown into its hunter's info
    # The item box's Layered Gear line (equipment/layered/layered_box.c)
    "box_frame_setup": 0x589BF0,        # FUN_00589bf0(frame, box): the box menu's frame object
    "box_menu_update": 0xA55A20,        # FUN_00a55a20(scene, menu): the box menu's commands of the frame
    # Layered Sets and Combined Sets (equipment/layered/layered_sets.c): the item box's Equipment Sets screens
    "sets_record_game": 0xC1B028,       # FUN_00c1b028(save, save + SAVE_DATA, n): equipment set n's record (0x56)
    "sets_registered_game": 0xC1E1B4,   # FUN_00c1e1b4(save, data, n): is it registered
    "sets_status_game": 0xAA35D0,       # FUN_00aa35d0(scene, menu, s): Equip a Set's status at s + 0xA
    "sets_register_game": 0xC1F8E0,     # FUN_00c1f8e0(save, data, n): what is worn registered there, the name kept
    "sets_swap_game": 0xC1E1E0,         # FUN_00c1e1e0(save, data, a, b): two records swapped
    "sets_clear_game": 0xC1CB34,        # FUN_00c1cb34(save, data, n): unregistered, the default name
    "sets_equip_game": 0xA8C884,        # FUN_00a8c884(scene, menu, record): the set's pieces put on
    "sets_any_game": 0xC22AB0,          # FUN_00c22ab0(save, data): any equipment set registered
    "sets_default_name": 0xC1B7C8,      # FUN_00c1b7c8(save, name, number, size): "Set n"
    "sets_list_open_game": 0xA55D78,    # FUN_00a55d78(scene, menu, kind, choice): the sets' list screen up
    "sets_list_close_game": 0xA60450,   # FUN_00a60450(scene, menu): and down (Item Sets' and Equipment Sets')
    "sets_draw_game": 0xA7DA64,         # FUN_00a7da64(scene, menu): screen id 8's commands
    "sets_register_screen_game": 0xA86324,    # FUN_00a86324(scene, menu, s): Register a Set's frame
    "sets_unregister_screen_game": 0xA85C94,  # FUN_00a85c94(scene, menu, s): Unregister a Set's frame
    "sets_panel_pieces": 0x593FC0,      # FUN_00593fc0(ui031, entries): the pieces panel's seven entries
    "sets_panel_skills": 0x595608,      # FUN_00595608(ui031, shown): the skills panel
    "sets_panel_status": 0x595610,      # FUN_00595610(ui031, shown): the status panel
    "sets_equip_screen_game": 0xA7D2C0,       # FUN_00a7d2c0(scene, menu, s): Equip a Set's frame
    "sets_reorder_screen_game": 0xA869A8,     # FUN_00a869a8(scene, menu, s): Reorder Sets' frame
    "sets_help_line": 0x589E2C,         # FUN_00589e2c(frame, kind, file, message): the box's help line
    "sets_column_done": 0xA46AA4,       # FUN_00a46694: its end (r5 its answer)
    "sets_column_line5": 0xA468E0,      # FUN_00a46694: A on a choice of line 5 (its switch's word at 0xA468BC)
    "box_menu_done": 0x9CA31C,          # FUN_009c9ee0: the end of a choice of the box menu (its FUN_00a99430 call)
    "box_states_done": 0x9CA580,        # FUN_009c9ee0: the end of its states (r0 2: back to the menu, rebuilt)
    "facility_menu_draw": 0xA0A708,     # FUN_00a0a708(scene): the facility menu drawn as set (the Smithy's tail's)
    "facility_menu_open": 0xA5D584,     # FUN_00a5d584(scene, menu, row, bright): binds scene + 0x98D0, sets and draws
    "facility_gui_open": 0x9BB2B0,      # FUN_009bb2b0(scene): the Smithy's GUI set up (ui401, ui402, ui407 bound)
    "facility_gui_close": 0x9BB1AC,     # FUN_009bb1ac(scene): the Smithy's end
    "preview_target_make": 0x9C32A0,    # FUN_009c32a0(scene): the preview's camera target and its two objects
    "preview_target_drop": 0x9C3180,    # FUN_009c3180(scene): those destroyed, the preview's viewport closed
    "preview_mode": 0xEDBE90,           # the variable holding the preview's state: + 0x6C 1 / 2 while one is shown
    "menu_line_pictures": 0xE045B2,     # u8 per facility menu line (7: the cursor's copy): its first picture
    "menu_line_texts": 0xE045E6,        # ... and its first text pane
    "menu_lines": 0xDF2814,             # the facility menus' line table, 28 bytes a menu
    "armor_recipes": 0xF400FC,          # the game's create recipe tables (the literals of FUN_002f210c)
    "weapon_recipes": 0xF51DFC,
    "dpad_actions": 0xB3CC64,           # FUN_00b3cc64(hunter)
    "free_group": 0xB044F4,             # FUN_00b044f4(manager, index)
    "load_file": 0x2B51C0,              # FUN_002b51c0(loader, &handle, path, language, 0)
    "create_groups": 0xC0F474,          # FUN_00c0f474(gui, screen, first index, layout) -> groups
    "empty_name": 0xE06604,             # the empty name face_loader.s passes for a resource without one
    "layout_dti": 0x10E9058,            # the layout resource's type
    "ui_paths": 0xEFE17C,               # the quest list's GUI paths (+ 12 * 4: ui601's)
    "extra_layout_paths": 0xEFE1E8,     # the literal FUN_00c1017c loads at 0xC10430 (face_loader.s extra_layouts)
    "target_binder": 0x1085650,         # ui601's binder: panel00, panel01, target00
    # ui202's binder: ui202_tairyoku, the health bar (interface/hud/code_patch.HUD_REF)
    "health_binder": 0x1083EDC,
    # ui202's binder + 0x10: ui202_kireaji, the sharpness gauge's group, which FUN_00b9d0f0 places
    # (interface/world_sharpness/world_sharpness.c)
    "sharpness_binder": 0x1083EE8,
    "selector_binder": 0x1084870,       # ui205's binder: 5 groups first, the 4th the L bar
    "minimap_project": 0x6C40E0,        # FUN_006c40e0
    "minimap_area_zoom": 0x5A5F14,      # FUN_005a5f14(area, &zoom, offset): the zoomed area view's zoom and offset
    "minimap_area_point": 0x5A7BEC,     # FUN_005a7bec(point, area): the Everwood's fixed point of an area (whole map)
    "gui_popup_update": 0x5A805C,       # FUN_005a805c(): the GUI's per-frame update of its pop-up groups
    # equipment/mhgen/sound_number.s: FUN_0030d08c's `bhi` target (no sound path) and the instructions after its lookups
    "sound_skip": 0x30D740,
    "sound_bank_looked_up": 0x30D334,
    "sound_sf_looked_up": 0x30D3F4,
    # equipment/new_gear/new_weapons.s: the instruction after each stat lookup's replaced tail, melee then ranged, and
    # the ends of the upgrade, Insect Glaive
    # and sharpness lookups
    "weapon_back_m1": 0x2F2444, "weapon_back_m2": 0x2F3ED8, "weapon_back_m3": 0x2F78C4, "weapon_back_m4": 0x2F7B8C,
    "weapon_back_m5": 0x2F8AAC, "weapon_back_m6": 0x2F4634,
    "weapon_back_r1": 0x2F1758, "weapon_back_r2": 0x2F23E4, "weapon_back_r3": 0x2F3F4C, "weapon_back_r4": 0x2F43B8,
    "weapon_back_r5": 0x2F4480, "weapon_back_r6": 0x2F4564, "weapon_back_r8": 0x2F5DF0, "weapon_back_r9": 0x2F5EEC,
    "weapon_back_r10": 0x2F7880, "weapon_back_r11": 0x2F7BEC, "weapon_back_r12": 0x2F8AFC,
    "upgrade_lookup_done": 0x2F142C,    # FUN_002f1340: mov r0, r3; pop {r4, pc}
    "glaive_old_record": 0x2F4B0C,      # FUN_002f4ac0: the game's record of ids below 0x87
    "glaive_record_zero": 0x2F4B00,     # ... and its record 0
    "sharpness_lookup_done": 0x2F0FC8,  # FUN_002f0f34: pop {r4, r5, pc}
    # FUN_002f0f34(equipment, weapon): the weapon's sharpness, seven s16, where each colour ends (0 when it has none)
    "sharpness_ends": 0x2F0F34,
}

# The single-screen mode's blocks (interface/single_screen/executable/single_screen.py)
GAME_SYMBOLS |= {
    "gui_priority_resume": 0xAE63CC,    # FUN_00ae63c8(group, layer, priority): after its first instruction
    "gui_group_changed": 0xAE65B0,      # FUN_00ae65b0(group): +0x42 = 3, the revision bumped (after a change)
    "pad_update_body": 0x5B8284,        # FUN_005b8284(pad): the pad update's first call (0x694CE0)
    "prompt_owner": 0x109CDC8,          # ui006's owner: its ten groups, button kinds at +0x1F8, bound at +0x21F
    "prompt_binder_table": 0xDF9E8C,    # ui006's binder table (FUN_0058d75c): 12-byte entries, name hash first
    "creation_resume": 0xB74854,        # FUN_00B74748(scene, mode): after the goal target x load (hook 0xB74850)
    "creation_page_body": 0x22CEC4,     # FUN_0022cec4(owner, kind): the creation menu's page change (0x22CDB4)
    "gui_group_show": 0xAE53E0,         # FUN_00ae53e0(group, shown): shows or hides a GUI group (bit 0x400 of +0x44)
    "monster_hit_damage": 0x921F74,     # FUN_00921f74(uEnemy, region, total, flag): a hit's damage into the frame's
    "blast_damage": 0x9178E8,           # FUN_009178e8(uEnemy): a blast's damage into the region of the last blast hit
    "cursor_step": 0x5E70BC,            # FUN_005e70bc(cursor, count, pressed, prev, next): a cursor step
    "creation_cursor": 0x22B96C,        # FUN_0022b96c(owner, mode, pad, cells, columns): the creation menu's cursor
}

# The name keyboard's virtual finger (interface/single_screen/executable/single_screen_keyboard.s)
GAME_SYMBOLS |= {
    "keyboard_pointer": 0x104DEB4,      # the variable holding the embedded software keyboard (sSoftwareKeyboard)
    "keyboard_input_resume": 0x66766C,  # FUN_0066762c (the keyboard's input manager): after the touch x read (0x667668)
    "gui_named_group": 0x66C854,        # FUN_0066c854(list, name): the entry of a layout's list with that 16-byte name
    "keyboard_look": 0x67977C,          # FUN_0067977c(control, mode): a keyboard control's look (0 pressed, 2 released)
    "keyboard_key_update": 0x679D54,    # FUN_00679d54(control): slot 0x18 of the vtable of the key-like controls (the
    #                                     keys, the buttons, the text area; not the mode tabs nor the arrows)
    "keyboard_tab_update": 0x670A40,    # FUN_00670a40(control): slot 0x18 of the mode tabs' class (one colour pane)
    "keyboard_arrow_update": 0x67381C,  # FUN_0067381c(control): slot 0x18 of the page and suggestion arrows' class
    "keyboard_area_update": 0x678724,   # FUN_00678724(control): slot 0x18 of the suggestion words' class
    "keyboard_anim_play": 0x678DC4,     # FUN_00678dc4(control, animation): starts a control's press animation
    "keyboard_anim_rewind": 0x66A124,   # FUN_0066a124(control, animation): rewinds it to the idle pose (null-safe)
}

# The World Map on the pad (interface/single_screen/executable/single_screen_world_map.s)
GAME_SYMBOLS |= {
    "lobby_scene": 0xEDBE90,            # the variable holding the lobby scene object (the town menu, the world map)
    "lobby_town_active": 0xA40520,      # FUN_00a40520(): the hub's touch menu is up (the hunter free, no queued event)
    "lobby_town_busy": 0xA09ED4,        # FUN_00a09ed4(scene): the touch menu's buttons but the first are locked
    "lobby_click": 0x30013C,            # FUN_0030013c(sound control, sound): the touch buttons' click (0x8D)
}

# The START menu's rows for the touch screen's buttons (interface/mod_settings/touch_rows.c): the rows' conditions, the
# panels' hit tests the hooks stand in for, and what the
# touch menu's first button and the hired hunters' Move to Hall do
GAME_SYMBOLS |= {
    "hunter_search_allowed": 0x2B45A4,  # FUN_002b45a4(game): Hunter Search may run (Solo): its button's light in slot 1
    "hunter_search_open": 0x296A28,     # FUN_00296a28(): Hunter Search's screen is up (touch bar + 0x54C not 0 or 7)
    "touch_bar_ready": 0x2A2C54,        # FUN_002a2c54(): the touch bar's buttons are lit (no busy state, no menu)
    "start_menu_busy": 0x5E716C,        # FUN_005e716c(): the START menu is open or closing
    "hit_rows": 0xD90538,               # FUN_00d90538(touch, ids, count): a list of rows' hit test (0x200 | row: a tap)
    "hit_cards": 0xD90B3C,              # FUN_00d90b3c(touch, ids, count): the same for cards
    "hub_menu_setup": 0xA2E76C,         # FUN_00a2e76c(scene): the hub's state 1 and the first button's close call it
    "hub_buttons_setup": 0xA4EF38,      # FUN_00a4ef38(scene): ... and then this one
    "info_card_close": 0x26DA70,        # FUN_0026da70(): a member's Player Info goes (Players' close, view 1)
    "info_equip_close": 0x5F6778,       # FUN_005f6778(): his equipment goes (view 2)
    "touch_flags_clear": 0x2A03B4,      # FUN_002a03b4(bits): clears bits of the touch bar's flags (Players' close: 4)
    "touch_flags_set": 0x29DF44,        # FUN_0029df44(bits): sets them (8: the hire panel touched; FUN_002c5470 wipes
                                        # the hunter's pad copy)
    "button_feedback": 0xBA1FE8,        # FUN_00ba1fe8(code, press, hold, group, 0): a touch button's feedback
    "lobby_move": 0xA12F20,             # FUN_00a12f20(scene, place, 0): Move to Hall's move (place 1)
    "lobby_sound": 0xAA6B3C,            # FUN_00aa6b3c(scene, cue): the hub's cue before it (1)
    "hunter_in_action": 0x2C5654,       # FUN_002c5654(hunter): with his status 1 or 3, greys Move to Hall
    "player_hunter": 0x109EB00,         # the variable holding the player's hunter (+0xE30 its status record)
}

# The players' box (interface/single_screen/executable/single_screen_players.c)
GAME_SYMBOLS |= {
    "members_refresh": 0xA6EEA0,        # FUN_00a6eea0(scene): fills the member list's four cards (hub state 0x14)
    "group_depth": 0x28BEAC,            # FUN_0028beac(group, 0xff): a group's shift for the touch bar (0xff: its place)
    "online_mode": 0x2B1040,            # FUN_002b1040(): the session's mode, 0 none, 1 local room, 2 online
}

# The touch-panel layout B in every quest (interface/single_screen/executable/single_screen_panels.c): the saved panel
# record and the quest HUD's runtime copy of it
GAME_SYMBOLS |= {
    "panel_record": 0xC1CC9C,           # FUN_00c1cc9c(save, index): the saved touch-panel record (16 bytes each from 0)
    "quest_panels": 0x1287A4,           # FUN_001287a4(): the quest HUD's runtime panel object (+0x7A: the six kinds)
}

# The town minimap in a Gathering Hall (interface/single_screen/executable/single_screen_minimap_hall.c): what the hub
# machine calls to show the map (its state 1) and to
# hide it (on the way to 0x12 and 0x14)
GAME_SYMBOLS |= {
    "lobby_stage": 0x2B5AD8,            # FUN_002b5ad8(game): the lobby stage's kind (game + 0x2F8A; halls 3, 5, 7, 10)
    "town_map_show": 0xA407F8,          # FUN_00a407f8(scene): the map's five groups shown (and placed for kind 2)
    "town_map_place": 0xA13270,         # FUN_00a13270(scene, kind): the stage's map picture and its marks
    "town_map_label": 0xA136C0,         # FUN_00a136c0(scene, kind): the place name's balloon (ui421) and its word
    "town_map_icons": 0x9DABB8,         # FUN_009dabb8(scene, kind): the facilities' icons on the map
    "town_map_hide": 0xAAB4DC,          # FUN_00aab4dc(scene): the five hidden, the marks' animation stopped, ui420's
    #                                     second group hidden
}

# The Arena's pad (interface/single_screen/executable/single_screen_arena.c): the select scene's two calls the block
# stands in for (FUN_00654850's weapon choice calls them in turn
# each frame)
GAME_SYMBOLS |= {
    "arena_touch_original": 0x65178C,   # FUN_0065178c(scene): the touch list's results (+0x1B44 / 48 / 4C)
    "arena_pad_original": 0x650C44,     # FUN_00650c44(scene): the pad of the mode shown
}

# The game GUI engine (interface/game_gui/game_gui_engine.c): the
# vtables that tell a unit of sUnit's lines is a GUI manager (the uLayout family; interface/game_gui/structs.py
# MANAGER_VTABLES)
GAME_SYMBOLS |= {
    "ulayout_vtable": 0xE6BB40,                 # uLayout (DTI 0x10E9118)
    "ulayout_monnyan_vtable": 0xE60E14,         # uLayoutMonnyan: the Meownster Hunters' trip
    "uswkbd_layout_vtable": 0xE5EF3C,           # uSwkbdLayout: the software keyboard, a manager per key row
    "ulayout_scheduler_vtable": 0xE61D68,       # uLayoutScheduler
    "ulyt_anime_scheduler_vtable": 0xE62AC0,    # uLytAnimeScheduler
    "ulyt_message_scheduler_vtable": 0xE63520,  # uLytMessageScheduler
}

# The cheats (cheats/cheats.s): the engine's timing update, and MtGX's draw object (the variable
# holds it; FUN_00bfbb0c builds it, +0x6BA8 is the display mode word its last argument sets, +0x6BA4 the twin the
# display setup tests bit by bit)
GAME_SYMBOLS |= {
    "frame_update": 0x644320,           # FUN_00644320(app): the engine's timing update, once per frame (frame limiter)
    "gx_main": 0x10572CC,               # the variable holding MtGX's draw object
    "gui_projection": 0xB70FC0,         # FUN_00b70fc0(matrix): the GUI's 2D projection from s0, s1 (aspect_stub.s)
    # FUN_00ba106c(icon, place): a minimap icon's place, its group's plus its pane's (aspect_stub.s aspect_icon)
    "minimap_icon_place": 0xBA106C,
    # FUN_002f8f34(table, hunter, stat, flag): a stat of the hunter's equipment (6: the weapon's attack); insta_kill.c
    "hunter_gear_stat": 0x2F8F34,
}

# The item wheel (interface/radial_menu/radial_stub.s, radial_wheel.c): the call the stub stands in for, and what the
# wheel asks of the game to use an item
GAME_SYMBOLS |= {
    # The wheel also uses timer_step, declared above (FUN_00b0709c), for the limit of an item waiting for the sheathe
    "item_mode_buttons": 0xB3D160,      # FUN_00b3d160(hunter): with action 11 (L held), A / Y / X set actions 12-15
    "item_slot": 0xB1093C,              # FUN_00b1093c(hunter, item id): the pouch slot of the first stack, or 0xFFFF
    "pouch_count": 0x5E588C,            # FUN_005e588c(item control, hunter, item id, 1): the quantity over the 46 slots
    "weapon_drawn": 0xB08520,           # FUN_00b08520(hunter): 1 when the weapon is drawn (p + 0x6F9)
    "item_usable": 0xB3D55C,            # FUN_00b3d55c(hunter, item id): the state and item rules (greys the HUD icons)
    "list_has": 0xB2ADFC,               # FUN_00b2adfc(hunter, group, action): the transition list holds the record
    "use_ready": 0xB08F94,              # FUN_00b08f94(hunter): the current list accepts an item (p + 0x6FA, p + 0x93F1)
    "item_control": 0xED2E40,           # the variable FUN_005e588c takes as its first argument
    "pad_raw_read": 0x5B8460,           # FUN_005b8460(pad object, pad + 0x2C, status): the raw words (+0x60 on), which
                                        # radial_pad_stub.s calls before the wheel takes ZR from them
}

# The wheel's picture (interface/radial_menu/radial_draw.c): an item's picture on a sprite (with its colour) and an
# item's name in a text pane
GAME_SYMBOLS |= {
    "item_icon": 0xC0DE18,              # FUN_00c0de18(any, sprite data + 0x10, item): the picture's cell (+0x20, +0x24)
                                        # and the four corners' colour (+0x30 to +0x3C) of that item
    "item_name": 0x5A86F8,              # FUN_005a86f8({group, pane}, item): the item's name in a text pane
}

# Item marks (interface/item_marks/item_marks_stub.s, item_marks.c): the item setters'
# third instructions (where their entry stubs go back to), the vertex builder each drawn sprite goes through, and the
# variable holding the quest result scene's object
GAME_SYMBOLS |= {
    "item_icon_body": 0xC0DE20,         # FUN_00c0de18, after its `stmdb sp!, {r4, r5, r6, lr}`: `cpy r4, r1`
    "item_icon_small_body": 0xC0E270,   # FUN_00c0e268, after the same: `cpy r4, r1`
    "sprite_vertices": 0xAE7098,        # FUN_00ae7098(sprite data + 0x10, context, state): its vertex record
    "result_scene_object": 0xEF32B4,    # the result scene (FUN_00accd24's first argument): + 4 the page, + 0x4A /
                                        # + 0x10A the cells of pages 1 and 2
    "group_set_texture": 0xAE5320,      # FUN_00ae5320(group, slot, texture): below the group's capacity (+ 0x44's low
                                        # byte), the old texture released, the new one stored and referenced
    "texture_dti": 0x10E75D0,           # rTexture's type, as rLayout's load (FUN_00aed0cc) asks sResource for one
}

# The wheel's Auto-Combine (interface/radial_menu/radial_craft.c): the four steps of the game's combining (START menu's
# Combine, the touch Combo List), the checks it makes
# and the recipe tables. It also uses pouch_count, item_slot, use_ready, sound_play and the variables item_control,
# sound_control and player_manager, declared above
GAME_SYMBOLS |= {
    "combine_roll": 0x64199C,           # FUN_0064199c(&qty, a, b, 0 the pouch, 0xFFFF, 0xFFFF): the chance, the rolls,
                                        # one of each ingredient spent; the result's id, or -1 (failed)
    "combine_learn": 0x6422B4,          # FUN_006422b4(recipe): the recipe's learned bit (save data + 0x11E)
    "combine_find": 0x641D20,           # FUN_00641d20(a, b): the recipe of two items both flagged 0x20, or 0
    "combine_chance": 0x641F48,         # FUN_00641f48(recipe, 0 the pouch): the success chance the menu shows (skills,
                                        # Books of Combos), 0 to 100
    "pouch_add": 0xB6D4D4,              # FUN_00b6d4d4(hunter, item, quantity): the pouch's add (the ammo pouch first
                                        # for ammo and coatings): 0 new stack, 1 added, 2 capped, 3 at the limit, 5 no
                                        # slot
    "pouch_room": 0x5E59F4,             # FUN_005e59f4(item control, hunter, item, 1): its limit minus the stack, the
                                        # limit with no stack and a free slot, -1 with neither (0: at the limit)
    "hud_message": 0x5A9FD0,            # FUN_005a9fd0(message, item, quantity): a Dialog message with the item's name
    "local_hunter": 0xAF79A4,           # FUN_00af79a4(player manager): the hunter FUN_0064199c spends from, or 0
    "spend_ready": 0xB0861C,            # FUN_00b0861c(hunter): FUN_0064199c spends (p + 0, p + 0x93D4)
    "combine_index": 0xF2C212,          # the recipes by first ingredient (the smaller id), 68 of 4 bytes: the item
                                        # (u16), its recipes' count and first record (u8 each)
    "combine_records": 0xF2BCD2,        # 168 recipes of 8 bytes: the second ingredient and the result (u16 each), the
                                        # chance's and the quantity's index, the learned bit, the skills' flags (u8
                                        # each)
    "swap_dialog": 0x1083854,           # the "pouch full" dialog (FUN_00b8dac8 opens it): its u8 at +4 is set while
                                        # open
}

# The options a player changes during play (interface/mod_settings/mod_options.c, mod_options_stub.s): where each hook
# goes back to (the instruction after the one it replaced), the bloom pass's body, and the weapon classes' table
GAME_SYMBOLS |= {
    "bloom_body": 0x2BC25C,             # FUN_002bc258 after its first instruction (push {r4-r11, lr})
    "fov_reset_return": 0xBFF448,       # FUN_00bff28c after its two loads of the field of view
    "fov_other_return": 0xC06C8C,       # FUN_00c06a14 after its load of the field of view
    "net_waits_return": 0x533F44,       # FUN_00533e6c after `cmp r2, #120`
    "net_polls_a_return": 0x534B58,     # FUN_005348a8 after `mov r0, #10`
    "net_polls_b_return": 0x5356E0,     # FUN_00535480 after `mov r0, #10`
    "raw_a_return": 0x26E394,           # FUN_0026e33c after its load of the weapon classes' table
    "raw_b_return": 0x27336C,           # FUN_0027335c after its load of the table
    "camera_cap_return": 0xBFD170,      # FUN_00bfd028 after its load of the turn's cap (10.0)
    "camera_rest_return": 0xBFFF7C,     # FUN_00bfff70 after its load of the camera's resting distance (490.0)
    "camera_event_return": 0xC056E0,    # FUN_00c056d4 after its load of an event's zoom-out distance (630.0)
    "camera_state_return": 0xC00AA8,    # FUN_00c009ac after its load of the distance of a state of the hunter (300.0)
    "box_lines_return": 0x9EC8A8,       # FUN_009ec82c after its store of the box menu's count of lines
    "appearance_binds": 0xDFF050,       # FUN_005976a8's table of ui415's ten root groups (12 bytes each, hash first)
    "box_view_mode": 0xA8BB9C,          # FUN_00a8bb9c(scene, menu, mode): the item box's View Mode (START); 1: acted
    "box_view_mode_body": 0xA8BBA0,     # FUN_00a8bb9c after its first instruction (push {r0, r1, r2, r4-r11, lr})
    "facility_help_body": 0x298564,     # FUN_00298560 (the help line) after its first instruction (push {r4, r5})
    "keyboard_poll_body": 0x2B58EC,     # FUN_002b58e8 (the poll of the game's keyboard) after its first instruction
    # Urgent Co-op Clear (gameplay/urgent_coop/urgent_coop.py): FUN_00accd24's two ways from its branch past the clear
    "urgent_clear_continue": 0xACCF70,  # after the branch: the event quests' test, then the quest's clear
    "urgent_clear_skip": 0xACD118,      # the branch's target: past the clear
}

# The system keyboard (interface/system_keyboard/system_keyboard.c): the SDK's calls of a library applet, as the game
# makes them for the Circle Pad Pro's (FUN_00578ee0), and the eShop applet's static buffer (FUN_00476b68, its only user)
GAME_SYMBOLS |= {
    "apt_prepare_library_applet": 0x56F340,  # FUN_0056f340(applet): PrepareToStartLibraryApplet, retried while busy
    "apt_start_library_applet": 0x56EA78,    # FUN_0056ea78(applet, parameter, size, handle): StartLibraryApplet
    "apt_receive_parameter": 0x10AB9C,       # FUN_0010ab9c: waits for the applet's answer (its parameter)
    "svc_create_memory_block": 0x111864,     # FUN_00111864(&handle, address, size, own, other): svc 0x1E
    "memory_block_close": 0x47EFF4,          # FUN_0047eff4(block): closes the SDK's memory block
    "applet_wait_time": 0x1057558,           # u64: the wait FUN_00578ee0 hands FUN_0010ab9c
    "eshop_applet_buffer": 0x10FA000,        # the eShop applet's parameter (page 0) and shared memory (from 0x1000)
    "class_multipliers": 0xED24A0,      # the weapon classes' display multipliers, in percent (16 words)
}

# The START menu's Mod Settings (interface/mod_settings/mod_settings_stub.s, mod_settings.c; docs/interface/
# mod_settings.md): the game's list widgets and where the hooks go back to. It also uses pane_redraw, facility_help,
# sound_play, sound_control, game_main, gui_control, text_slot and text_common, declared elsewhere
GAME_SYMBOLS |= {
    "start_pick_sound": 0x5F746C,       # FUN_005f6c8c: the decide sound (sound in r5) of an action past its table
    "start_help_body": 0x60FC30,        # FUN_0060fc2c: after its first instruction
    "start_subscreen": 0x607910,        # FUN_00607910(menu): the frame of the game's sub-screens
    "start_list_ui": 0x108F608,         # the object binding the START menu's list widgets (ui020)
    "start_page_numbers": 0x608028,     # FUN_00608028(): the menu's "page/pages" in its title bar, from +0x10, +0x11
    "start_list_group": 0xD94358,       # FUN_00d94358(binder, group, shown): marks a widget group (+0x50, a bit each)
    "start_sublist_begin": 0x611B10,    # FUN_00611b10(): what the game's small lists do before opening
    "start_top_cursor": 0x6201DC,       # FUN_006201dc(shown): the page's cursor runs or stops
    "start_sublist_open": 0x5E87B4,     # FUN_005e87b4(action, rows): opens the small list beside the line of the action
    "start_sublist_text": 0x60FBC0,     # FUN_0060fbc0(row, 0, file, message): a row's text
    "start_sublist_cursor": 0x5E84F0,   # FUN_005e84f0(row): moves the cursor and steps its animation, once per frame
    "start_sublist_close": 0x5E86B0,    # FUN_005e86b0(): closes the small list and restores its colours
    "start_sublist_end": 0x60F220,      # FUN_0060f220(): after the small list closes
    "start_step": 0x5E70BC,             # FUN_005e70bc(value, count, keys, minus, plus): steps and wraps, move sound
    "start_help_show": 0x2A4260,        # FUN_002a4260(1, 0xB): shows the description's frame
    "gui_ref_next": 0xD03820,           # FUN_00d03820(&next, &ref): the pane ref after a text pane's
    "gui_anim_bind": 0x585094,          # FUN_00585094(&pane ref, animation, owner, 0): binds a cursor's animation
    "gui_anim_step": 0xAE1DDC,          # FUN_00ae1ddc(animation, s0 the frame's time)
    "start_pager_bind": 0x5EDCF4,       # FUN_005edcf4(x, y): binds the big lists' pager, a counted bind
    "start_pager_release": 0x5EDC88,    # FUN_005edc88(): ends one bind
    "start_pager_show": 0x5ED704,       # FUN_005ed704(page, pages, 0, 0, 1): one frame of "page/pages"; 1 page, nothing
    "start_pager_hide": 0x5EDCBC,       # FUN_005edcbc(): hides the pager's panes
    "text_set": 0xAE4EF0,               # FUN_00ae4ef0(pane, group, text, length, format): 0, 0 blanks a text pane
    "common_files": 0x109A080,          # the table of the common message files, by file number
    "lobby_files": 0x109A19C,           # the scene's message files' tables (FUN_005a8d6c fills it; the lobby's in a
                                        # town: E_makeshop at 6), as FUN_005a882c reads them
    "message_string": 0xCDFA80,         # FUN_00cdfa80(file's table, message): the string entry of its first node
    "start_pager_left": 0x5F1F00,       # FUN_005f1f00(): the pager's left arrow plays its animation
    "start_pager_right": 0x5F1F50,      # FUN_005f1f50(): the pager's right arrow plays its animation
    "item_icon_small": 0xC0E268,        # FUN_00c0e268(any, sprite data + 0x10, item): a list row's item picture
    "item_flags": 0x5E5964,             # FUN_005e5964(any, item, mask): the item record's flags in the mask
}

# The Caravan's quest girl (interface/quest_counter/executable/quest_counter.s)
GAME_SYMBOLS |= {
    "npc_talk": 0x9E29D8,               # FUN_009e29d8(scene, talk, table): starts an NPC's talk
}

# The area move watchdog (monsters/routes/area_move_watch.s): the engine's own crossing
# into the next area when a monster walks to an exit, the position of an entry point, the area change (mode in r1), and
# the end of the action
GAME_SYMBOLS |= {
    "area_cross": 0x930264,             # FUN_00930264(monster): at its exit, the next area's entry point, area changed
    "point_position": 0x936894,         # FUN_00936894(monster, area << 8 | position, out): its position in an area
    "change_area": 0x918A30,            # FUN_00918a30(monster, mode): mAreaNo = mNextArea, the move's state reset
    "action_end": 0x927730,             # FUN_00927730(monster, 0): the action is over (em+0x1DC = 1)
    "script_return": 0x918454,          # FUN_00918454(monster): returns from the script running (one frame popped)
}

# Great Maccao's calls that have an MH4U function of the same code (core/monsters/great_maccao/em085/pairs.py
# `mh4u_names`, the "same" and "like" rows): what
# `research/porting/gen_difftest.py --link-mh4u` links the C against. The XX address is in the comment; uCnsTinyChain is
# the chain of cloth-like joints (Gogmazios and Great Maccao have one: this+0xB788 in XX, em+0x7B00 in MH4U). Two rows
# are candidates in the pairs (XX -> Generations not verified): the last two of the group below
GAME_SYMBOLS |= {
    "tiny_chain_release": 0x2503C0,     # 0x2545F4: uCnsTinyChain's slot 16 (release)
    "tiny_chain_node": 0x31F724,        # 0x3FDF14: node n (this+0xA0)[n], 12 bytes
    "tiny_chain_set_resource": 0x32083C,    # 0x3FEE34: the chain's resource set (MH4U calls it at 0x9312A0)
    "tiny_chain_move": 0x320D38,        # 0x3FF318: slot 9 of its vtable
    "tiny_chain_set_flag_310": 0x32165C,    # 0x3FFC44: this+0x310 = 1
    "tiny_chain_construct": 0x3219D4,   # 0x3FFFB0: the constructor
    "tiny_chain_destruct": 0x321DA0,    # 0x400378: slot 0 of its vtable, the destructor
    "tiny_chain_update": 0xC28A80,      # 0xA20228: slot 24 of its vtable (MH4U calls it at 0x955EB0)
    "enemy_mgr_spawn_units": 0x68251C,  # 0x1C7568: (sEnemy, set id, id, variant, [sp] area, b, now, total, flags, c,
    # position, rotation): wakes up to min(now, total - alive) of the quest's waiting small monsters
    "model_set_motion_speed": 0xB06624,     # 0x1E38D0: (model, float speed) stored at +0x29C (XX +0x2A4)
    "enemy_ceiling_clamp": 0x9236FC,    # 0x8AF95C: (this, float margin): 1 when mPos.y was clamped under the ceiling
    "gen_area_ground": 0x6C2888,        # 0x894F98: Mizutsune's area_ground_4u (the same function; XX's is a thunk)
    "enemy_tuning_table18_entry": 0x92C850,     # 0x88F8B0: (this, i): &tuning->table[i], 16-byte entries (candidate)
    "enemy_base_release": 0x94CCDC,     # 0x8DCFBC: uEnemy's slot 16 (release), which his release calls (candidate)
    # Phase G2: the G rank test of his break thresholds. XX's quest_rank(*sQuest) is 0xAD9604; MH4U's gives the quest's
    # monster rank on *quest_manager_4u (1 low, 3 high, 5 G, 6 G apex)
    "quest_rank_4u": 0x69AE70,
}

# Maccao's calls whose MH4U function phase G2 linked (core/monsters/maccao/ems046/pairs.py ENGINE_PAIRS, the MH4U
# side of research/engine_pairs/engine_pairs.json: verified, but enemy_em5883_set_1 and enemy_homing_setup, candidates).
# The XX address is in the comment
GAME_SYMBOLS |= {
    "enemy_mgr_species_kind": 0x6834B4,     # 0x1C2FA0: (sEnemy, id, sub type) -> the species' kind
    "enemy_mgr_kind_record": 0x683590,      # 0x1C3084: (sEnemy, kind, variant) -> its 0x50-byte record, or 0
    "enemy_set_action_1": 0x91F744,         # 0x8AC0A4: setAction(st, no, 1, player) unless dead (state 11)
    "enemy_restart_flag_clear": 0x932EE4,   # 0x8BBD60: (this, 0): em+0x1DC = 0
    "enemy_fight_reset": 0x93A6B8,          # 0x8C2AE0 (Generations 0x8D38A4): (this, n), the fight level's reset
    "enemy_set_cancel_frames": 0x933DD0,    # Generations 0x8CD910: (this, a, b), the cancel frames
    "enemy_em5883_set_1": 0x922090,         # 0x8AEAE0: em+0x7984 = 1 once, and notice 3 to sEnemy
    "enemy_em5883_set_2": 0x9150FC,         # 0x8A3A78: em+0x7984 = 2 (none for the ids of rocks and objects)
    "enemy_em58e4_positive": 0x9239FC,      # 0x8AFDC8: em+0x7A34 > 0 (enemy_positive_58e4)
    "enemy_em588c_set": 0x91B0C8,           # 0x8A878C: (this, a, b) into em+0x79AF / 0x79B0 (XX's 4th: unread)
    "enemy_set_alpha": 0x90F7CC,            # 0x8A036C: (this, s0 target, s1 speed) into em+0x7E78, 0x7E7C, 0x7E74
    "enemy_homing_setup": 0x916BCC,         # 0x8A4F44: (this, kind, a, b, slot): homing target `slot`'s setup
    "enemy_flag_timer_start": 0x934498,     # 0x8BD12C: (this, n): hunter n's bit of em+0x290, timer em+0x354 + 4n
    "enemy_set_mode": 0x91B158,             # 0x8A8834: (this, mode): em+0x34C, entering 1 clears em+0x34B
    "game_random_4u": 0x2B568C,             # 0x2C8FCC's adapter: (sGameControl, stream) -> a random u16
    "gen_wake_manager": 0xF32004,           # 0xD2CAA0: sEnemy's pointer (monster_data_manager), enemy_gen.h's name
    # His leader's pack in MH4U (porting/sdk/pack.h)
    "enemy_is_live": 0x9124F0,              # (uEnemy): non-zero for a live monster, FUN_0068239c's test of sEnemy's 32
    "enemy_mgr_records": 0x10B04F0,         # sEnemy's 0x80 records of 0x80 bytes: the quest's monsters, waiting or not
    # Maccao online, MH4U's kind-5 path (core/monsters/maccao/ems046/online.c; maccao_port.md "Phase ON: online sync")
    "enemy_factory_4u": 0x690228,           # (factory, id, info, tag) -> the monster: FUN_0068dab8's call, info[2] kind
    "enemy_mgr_record_step": 0x68A268,      # (sEnemy, record): a record's frame (FUN_0068545c's driver hand-over first)
    "enemy_mgr_count_called": 0x68239C,     # (sEnemy, set id, area, flags, large): the alive a call counts (kind 3)
    "enemy_revive_wait": 0x91E218,          # (uEnemy): the wait in 12/0xFF after a death; its end em+0x798A by kind
    "enemy_mgr_record_end": 0x684574,       # (sEnemy, record, from a message): kind 3 back to waiting, kind 5 active
    "enemy_hit_linked": 0xB6FCA8,           # (hit, victim): 1 when the victim is the attacker's linked monster
                                            # (em+0x78E8), the victims' loop's test before a monster is hit ("Phase P2")
}

# The ported monsters' severed tail (gameplay/tail_fall/tail_fall.c):
# the cut piece's state machine and its angles-to-quaternion step, which slot 10 of the piece's class (FUN_00c2f9e8)
# calls, and the piece's record
GAME_SYMBOLS |= {
    "piece_step": 0xC2D364,             # FUN_00c2d364(piece, monster, flag): the cut piece's state machine
    "piece_angles": 0xB059F0,           # FUN_00b059f0(unit): the unit's quaternion (+0x50) from its angles (+0xD20)
    "piece_record": 0x94C45C,           # FUN_0094c45c(monster, flag): the piece's record in the monster's emd, or 0
}

# Holding A repeats it (gameplay/hold_a/hold_a.c): the hunter's item mode call, the quest
# result scene and the Wyporium's claim panel (hunter_is_local, above, tells the hunter this console plays)
GAME_SYMBOLS |= {
    "hunter_item_mode": 0xB28F54,       # FUN_00b28f54(hunter): item mode (L held), called by the hunter's input update
    "result_scene": 0xACCD24,           # FUN_00accd24(scene, ?, ?): the quest result scene, once per frame
    "claim_scene": 0x5E5CB8,            # FUN_005e5cb8(panel): the Wyporium's claim items panel, once per frame
}

# The cheats of the quest's timers and the minimap's skills (cheats/quest_timers/quest_timers_stub.s,
# cheats/map_skills/map_skills_stub.s): the code their hooks go on to with the cheat off
GAME_SYMBOLS |= {
    "rewards_countdown_body": 0xAB88F8,  # FUN_00ab88f4(scene), the result scene's countdown, past its first word
    "has_skill_entry": 0xD04F58,        # FUN_00d04f58(hunter, skill): `mov r0, r0`, then has_skill; the minimap's calls
}

# The cheat Send All to Box (cheats/send_all_box/send_all_box.c): the result scene's step of
# Send to Item Box, one slot at a time, which the cheat runs for every slot
GAME_SYMBOLS |= {
    "box_room": 0xC1DAF0,               # FUN_00c1daf0(save, save + SAVE_DATA): the item box's room left (for box_fits)
    "box_fits": 0xC20590,               # FUN_00c20590(save, item, save + 0x1BA, room): 0 the item does not fit
    "reward_special": 0xABFC3C,         # FUN_00abfc3c(scene, slot): an item with bit 0x10 of its record's byte 2
    "reward_taken": 0xAB8BF0,           # FUN_00ab8bf0(scene, item): the scene's note of an item sent or taken
    "rewards_empty": 0xAB4B64,          # FUN_00ab4b64(scene, 0 / 1): 1 when the hunter's page 1 / 2 has no reward left
    "item_table_word": 0xACD904,        # a literal of FUN_00accd24 holding the item table's address (repointed with it)
}

# The cheat Eat and Drink Faster (cheats/eat_fast/eat_fast.c): the speed an item's action starts
# with, which the drink's last branch goes to (has_skill and hunter_is_local are named above)
GAME_SYMBOLS |= {
    "item_speed": 0xB3CF18,             # FUN_00b3cf18(hunter, kind): the motion speed (+0x39C) an item starts with
}

# Select and Start follow the game's option START (gameplay/select_kick/select_kick.c): the SDK's Select-to-Start step,
# the settings byte reader and the Game Menu's object
GAME_SYMBOLS |= {
    "sdk_select_to_start": 0x571E58,    # FUN_00571e58(status): Select becomes Start in the 3DS pad status
    "hid_select_to_start": 0x571E4C,    # FUN_00571e4c(status): the same, held at +0 (the path without an extra pad)
    "game_setting": 0x2B02FC,           # FUN_002b02fc(settings, index): the settings byte `index`
    "start_menu": 0x108B9BC,            # the Game Menu's object (FUN_0012580c returns it)
}

# START skips a slain monster's death camera (gameplay/death_camera_skip/death_camera_skip.c)
GAME_SYMBOLS |= {
    "camera_play": 0xC03D70,            # FUN_00c03d70(manager, slot, n): one frame of an event camera, 0 when over
}

# Astalos' MH4U engine calls whose function is the same code (phase G2n; the comment
# holds the MH XX address; each pair is a verified row of em081/pairs.py, engine_pairs.json, and the bytes the test of
# tests/monsters/astalos/test_astalos_pairs.py reads)
GAME_SYMBOLS |= {
    "enemy_set_action_kept": 0x92B178,  # 0x8B3820: (this, act_st, act_no): the set action unless mActSt is 0xB
    # 0x8A4840: (this, v): em+0x180 += v x unit_delta, then em+0x1C7 = 1 (em+0x5C, 0x1B9 in XX)
    "enemy_height_step": 0x915D7C,
    # 0x8A6E38: (this): layer 1's weight 0 and the floats em+0x394.. zeroed (em+0x308.. in XX)
    "enemy_clear_em_308": 0x918F28,
    # 0x89A65C: (model, joint, m[16]): the joint record's quaternion from the matrix, +0x58 (+0x60 in XX)
    "model_joint_set_mtx": 0xB05754,
    "enemy_move_turned_land": 0x9165A4,  # 0x8A4AFC: (this, s0): enemy_move_by_rate_turned, then enemy_ground_landed
    # 0x8A6DA0: (this, target, step): em+0x394 toward target by step x unit_delta, clamped to -1..1
    "enemy_approach_f308": 0x918E80,
    "enemy_play_motion_layered": 0x919058,  # 0x8A6F0C: a motion on layer 0 and layer 1 (engine_pairs.json)
    "enemy_motion_no_is": 0x91B250,  # 0x8A8898: (this, no): the motion number is `no`
    "enemy_em4c1_set_2": 0x91B268,  # 0x8A88B0: (this): the byte em+0x539 = 2 (em+0x4C1 in XX)
    # 0x8B673C: (this, max, min, speed): the distance to the homing point / speed, clamped
    "enemy_homing_frames_clamped": 0x92E440,
    # 0x8B68A4: (this, flags): re-picks the route point by his facing every n calls
    "enemy_pick_route_point_by_yaw": 0x92E530,
    # 0x8BD78C: (this, step, offset, point): 1 when facing the point plus offset, after turning
    "enemy_turn_to_point": 0x934AC8,
    # 0x8BF178: (this, motion+, motion-, f, sign): layer 1's motion by em+0x394
    "enemy_play_layer1_motion_by_f308": 0x935FF0,
    "enemy_homing_run_start": 0x938780,  # 0x8C0B4C: (this, rec): plays the record's motion and saves mPos
    # 0x8C0BF8: (this, rec, r2): runs toward the homing point, its layer motions blended
    "enemy_homing_run_step": 0x93886C,
    # 0x8C2E68: (this, fixed, out[4], kind, ...): the position to home on by the homing kind
    "enemy_homing_target_pos": 0x93AAB4,
    # 0x8C5E28: (this, now): stops the quake when the homing hunter 0 is the local player
    "enemy_camera_quake_stop": 0x93E590,
    "enemy_set_timer_310": 0x9427FC,  # 0x8CB244: (this, n, f): layer 1's weight 0, then em+0x39C = n
    # 0x8CD098: a vector turned by his joint's delta (0x936960) added to his position
    "enemy_move_by_turned_vector": 0x94461C,
    # 0x8D1024: (this): the factor em+0x404 = 1.0 and a second factor = 1.0 (em+0x7908)
    "enemy_reset_factors": 0x947258,
    # 0x8DE50C: (this, s16 angle, step, clamp): angle + step x unit_delta, kept within -0x3F49..0x4000
    "enemy_angle_add_scaled_clamp": 0x94D73C,
    "enemy_set_draw_ofs_scaled": 0x94E358,  # 0x8DE7E0: (this, v): draw offset (em+0xD10) = v x enemy_size_ratio, w = 0
    # 0x8E58E0: (this, step): mPos.y toward the homing point's y by step, or onto it when closer
    "enemy_approach_homing_y": 0x955A94,
    # two names of an address already named above or by Valstrax's phase G2e
    "mt_powf": 0xD13E38,                        # 0xAFC3B8: math_powf_4u's address, the name his C and the table use
    "em081_move_turned_ground": 0x91B468,       # 0x8A8EDC: enemy_move_turned_at's address (D14's second name: it
                                                # returns the ground clamp's result, the dive tests it)
    # the shells' bases 14 and 15 (effect_player/gen_symbols.py PENDING_4U's three found here: the same instructions)
    "mt_atanf": 0xD1302C,                       # 0xAFAAE8: atanf (s0), XX's blocks in the same order, same constants
    "random_init": 0xB72354,                    # 0x9924F4: (generator, seed): the xorshift's four words, 100 steps;
                                                # XX's instructions with two registers swapped
    "random_next": 0xB723EC,                    # 0x9924B8: (generator): its next 32 bits, the same fifteen words
    # an adapter's callee (stage_area_position, 0x895240: em081.h)
    "stage_area_position_4u": 0x6C3AF8,         # (sStage, area, out[4]): the area's x, y, z (s16 at sStage+0x166 + 24 x
                                                # the area number) as floats; the adapter sets out[3] = 0
    # phase G2e (em081/engine_4u.c): a joint's matrix his slots call directly, and the line check's callee
    "festachar_joint_matrix": 0xB052EC,         # 0x1E32B0: (out, model, joint) the joint's 4x4 matrix from its record's
                                                # quaternion and translation; XX's adds a warning call, MH4U's records
                                                # are 0xA8 bytes (XX 0xA0)
    "collision_line_4u": 0x2B9CD4,              # 0x2CF17C: (sCollision, this, from, to, area, out, normal, record, b),
                                                # s0 the radius; XX's two virtual calls on `this` are direct uEnemy
                                                # calls (0x911D34, 0x91DFC0); its Rathian calls it at 0x6D6034
}

# Nargacuga's MH4U engine calls (phase G2e; the comment holds the MH XX address; each
# is a verified row of nargacuga/em037/pairs.py, read in both games by phase B1)
GAME_SYMBOLS |= {
    "enemy_fight_point_add": 0x933B30,  # 0x8BC884: (this, points) toward his rage (Boltreaver's name)
    "enemy_set_em59ac": 0x94C57C,       # 0x8D94CC: (this, v) the word em+0x7E6C = v (em+0x5998 in XX)
    # 0x8B6140 / 0x8B6668: (this, st, no) st 10 and no one of nine reactions (0x1F, 0x23 ... 0x85) / the nine after them
    "enemy_is_reaction_a": 0x92D71C,
    "enemy_is_reaction_b": 0x92E37C,
    # 0x8DD018 (uFestaEnemy's slot 9, its two Festa core records and time left out): uEnemy's slot 9, the unit's move
    "enemy_base_slot_9": 0x94CD6C,
    # an adapter's callee (xx_area_pos_test, 0x895574: em037/engine_4u.c)
    "area_zone_test_4u": 0x6C5878,      # (sStage, area, pos, zone out, kind out): pos in one of the area's zone
                                        # cylinders (sStage+0x34C + 4 x area) of an active kind (sStage+0x14)
}

# Lagiacrus' MH4U engine calls (phase G2e; the comment holds the MH XX address; each is
# a row of lagiacrus/em046/pairs.py or names_d3.py, read in both games)
GAME_SYMBOLS |= {
    # 0x8AEEC4: (this, rate) mPos += mRate and mRateG times the unit's delta, mRate += mRateG times it, then falls into
    # the landing test (0x922B68: mPos.y clamped to the ground em+0x624; XX em+0x58C)
    "enemy_move_accel_land": 0x922AE8,
    # 0x8B8730: (this, n, absolute) the angle from his yaw to homing point n, folded when absolute
    "enemy_homing_point_yaw_diff": 0x930830,
    "enemy_stay_times_load": 0x932F54,  # 0x8BBFC4: (this) the area's stay times from the species' data
    "enemy_area_move_timer": 0x93EF30,  # 0x8C6D48: (this) the area move's timer em+0x1FC: 720, 2700 or 3600 frames
    # 0x8CBEBC: (this, action) uEnemy's slot 94 (XX 279): may he take the action a network message asks for (the same
    # jump table of 0x6A actions)
    "enemy_slot237": 0x9431F4,
}

# The C-stick turns the camera analogically (gameplay/modern_camera/modern_camera.c)
GAME_SYMBOLS |= {
    "target_monster": 0xBFEADC,         # FUN_00bfeadc(camera): the Target Cam's monster, the n-th large one of
                                        # sMhCamera + 0xED5 (0 none)
    "hunter_update": 0xB17260,          # FUN_00b17260(hunter): the hunter's update (sPlayer's loop FUN_00af9188 calls
                                        # it, then FUN_00b1cdf0, the hunter's input step)
    "camera_turn_by_input": 0xBFD028,   # FUN_00bfd028(camera, input, flags): sMhCamera::turnByInput, the turn by
    #                                     the camera's buttons; 0xFF no button, 0 the pitch turned, 1 the yaw
    "is_gunner": 0xD04DD4,              # FUN_00d04dd4(hunter, kind): the weapon is a bowgun (kind 0), ranged (1), the
    #                                     Bow (2)
    "aim_speed": 0xB3FE50,              # FUN_00b3fe50(hunter, kind): the Aim Speed option's factor (a float in s0) for
    #                                     the scope (0), over the shoulder (1), the Bow (2)
    "camera_zoom": 0xC00038,            # FUN_00c00038(camera, &zooming, &zoom): the scope's zoom, 0 to 1 (the widest)
    "aim_pitch_view": 0xB1EA04,         # FUN_00b1ea04(hunter, pitch, up, down): the aim's pitch angle (weapon work +
    #                                     0x50E) from its pitch steps; up, down (s0, s1) the degrees of 100 steps
}

# Scene skip (gameplay/scene_skip/scene_skip.c): the two scheduler classes' update, which
# plays an event scene's clock (frame += delta x speed)
GAME_SYMBOLS |= {
    "scheduler_update": 0x1D7B14,       # FUN_001d7b14(unit): uScheduler's update (vtable slot 9)
    "mh_scheduler_update": 0x2D2CD8,    # FUN_002d2cd8(unit): uMhScheduler's update
}

# START does what the touch screen's Skip does (gameplay/intro_skip/intro_skip.c): the
# touch menu bar, its Skip button's handler, the skip checks and calls the handler makes; the calls that stop a
# skipped cutscene's music and sounds
GAME_SYMBOLS |= {
    "touch_bar": 0x109A350,             # the touch menu bar's object (ui002; + 0xCF which skip its Skip button makes)
    "touch_bar_button": 0x292EA4,       # FUN_00292ea4(position, button, kind): a bar button's frame (kind 7, 8, 9, 0xB)
    "event_control": 0xFB5EDC,          # the variable holding the event player (cutscenes)
    "event_skip_offered": 0x1A1CB8,     # FUN_001a1cb8(event): a cutscene plays and the player may skip it
    "event_skip": 0x1A2D4C,             # FUN_001a2d4c(event): asks the event player to skip (70 frames or more left)
    "camera_skip_offered": 0xD0CCB4,    # FUN_00d0ccb4(sCamera): an event camera the player may skip plays
    "camera_skip": 0xBFD3F0,            # FUN_00bfd3f0(sCamera): ends it
    "cutscene_sound_stop": 0x30CB5C,    # FUN_0030cb5c(sound control): a skipped event's sound: fades the event
    #                                     players' streams out (by their records), stops the sounds
    "event_sound_end": 0x30CD10,        # FUN_0030cd10(sound control): the sound control's part of an event's end
    "sound_fade_out": 0xBCAC00,         # FUN_00bcac00(driver, queue, request, set, fade, 0): fades a stream out
}

# The split title's RomFS (install/title/split_romfs.c, split_romfs_stub.s): the SDK's pieces of a RomFS mount, as the
# update's FUN_00108930 mounts `patch:`, the running title's id, and
# nn::fs::FileStream::TryInitialize
GAME_SYMBOLS |= {
    "fs_mount_rom": 0x108930,           # FUN_00108930(max_files, max_dirs): mounts `rom:` once (the update: `patch:`)
    "svc_get_process_info": 0x1091D8,   # FUN_001091d8(&out, process, type): svc 0x2B, the 64-bit answer in *out
    "fs_open_file_directly": 0x10DB9C,  # FUN_0010db9c(&session, &handle, 0, archive, its path's type, path, size, the
    #                                     file path's type, path, size, flags, attributes): FS:OpenFileDirectly
    "fs_user_session": 0x1057D98,       # the FS:USER session's handle (FUN_0010b974 and FUN_0010d9ac pass its address)
    "svc_close_handle": 0x11185C,       # FUN_0011185c(handle): svc 0x23
    "romfs_work_size": 0x10B974,        # FUN_0010b974(max_files, max_dirs, use_cache, path): a RomFS mount's buffer
    "memory_clear": 0x10B91C,           # FUN_0010b91c(address, size): zeroes
    "romfs_archive_open": 0x10D9AC,     # FUN_0010d9ac(&archive, max_files, max_dirs, buffer, size, use_cache, path)
    "fs_register_mount": 0x10BC10,      # FUN_0010bc10(name, archive, 0, 0): a drive in the SDK's 32 mounts, <0 if taken
    "default_allocator": 0x10BDC88,     # the variable holding the SDK's default allocator (+0x20 allocate, +0x38 free)
    "file_stream_open_body": 0x10BAFC,  # nn::fs::FileStream::TryInitialize (FUN_0010baf8) after its first instruction
    "fs_is_not_found": 0xDC0AD8,        # FUN_00dc0ad8(result): an FS "not found" (module 17, descriptions 100-179)
}

# The Hunting Horn's songs (interface/horn_songs/horn_songs.c): the
# tables the equipment menu's list (FUN_00277e68) and the notes' match (FUN_00cbab58) read, and the HUD's note pictures
GAME_SYMBOLS |= {
    "horn_song_notes": 0xF31E3A,        # u8[75][4]: each song's notes, newest first, 0 none (FUN_00cbab58)
    "horn_note_triplets": 0xF31DA4,     # u8[50][3]: a horn's three notes by its note set (work +0x16C; FUN_00cbd81c)
    "horn_song_names": 0xED256A,        # u8[75]: a song's name index (FUN_00277e68 at 0x278120)
    "horn_name_messages": 0xED2858,     # u32[]: a name index's message of the Menu file (common file 3)
    "hud_note_cells": 0xB90EFC,         # u8[9]: a note's cell in the HUD's picture (FUN_00b8f58c's literal)
    "horn_song_effects": 0x100C44C,     # u8[75]: a song's effect (FUN_00b29140); the effects' durations just before
}

# The Smithy's weapon tree (interface/weapon_tree/weapon_tree.c): the class's
# readers, the forge's status view and its way back, and the place of FUN_009ad59c its entry's hook returns to
GAME_SYMBOLS |= {
    "weapon_count": 0x2F457C,           # FUN_002f457c(equipment, type): the ids of an equipment type
    "weapon_stats": 0x2F4694,           # FUN_002f4694(equipment, type, id): a weapon's stat record
    "weapon_melee": 0x2F2170,           # FUN_002f2170(equipment, type): not 0 for a melee class
    "upgrade_record": 0x2F1340,         # FUN_002f1340(equipment, type, id): 24 bytes, record 0 past the table
    "glaive_record": 0x2F4AC0,          # FUN_002f4ac0(equipment, id): the Insect Glaive's, 12 bytes
    "create_recipe": 0x2F210C,          # FUN_002f210c(equipment, 1, index): a weapon create recipe, type 0xFF ends
    "recipe_state": 0x9BE7BC,           # FUN_009be7bc(obj, type, recipe, mode): 0x10 not listed; 8, 4, 2 in mode 0
    "gear_flag": 0xC1FE40,              # FUN_00c1fe40(save, type, id, array): 0 had once, 1 seen, 2 new
    "box_slots": 0xC1E804,              # FUN_00c1e804(unused, save data): the equipment box's slots
    "class_icon": 0xC0E8EC,             # FUN_00c0e8ec(gui, type): a weapon type's 24 px shape (byte table 0xFB8110)
    "icon24_draw": 0xC117D8,            # FUN_00c117d8(gui, pane + 0x10, shape, &rgba): 24 px cells from v 208
    "rarity_colour": 0xC0E170,          # FUN_00c0e170(&rgba, gui, rarity index): the rarity's colour
    "forge_row_show": 0xA38488,         # FUN_00a38488(obj, st): the forge list's row into the status view
    "status_draw": 0x9F95C0,            # FUN_009f95c0(obj, view, 1, 1): the stats panels, materials and page
    "panels_hide": 0x283290,            # FUN_00283290(): hides the two stats panels and the model's frame
    "materials_groups": 0x108A800,      # u32[10]: ui402's groups, the materials box (FUN_009e5734 hides them)
    "forge_menu_close": 0x9E6BE4,       # FUN_009e6be4(obj): the forge's way back to the class menu
    "gui_anim_end": 0x2ED7A4,           # FUN_002ed7a4(animation): ends the lobby GUI's animation
    "lobby_gui_anim": 0x108B40C,        # that animation, which the forge's entry starts
    "forge_join": 0x9ADC1C,             # FUN_009ad59c: the forge's entry, after the class is stored
    # buying
    "forge_price": 0x2F77F0,            # FUN_002f77f0(equipment, type, id): the forge's price (weapons: x 1.5)
    "gear_new_clear": 0xC23604,       # FUN_00c23604(save, type, id, 2): the "new" bit off
    "box_add": 0xC243A8,                # FUN_00c243a8(save, data, type, id): the new piece's box slot, 0xFFFF full
    "forge_tally": 0xC1E618,            # FUN_00c1e618(save, ref): the statistics of a piece made
    "view_kind": 0xA140A8,              # FUN_00a140a8(obj, view, kind): the status view's kind (2 compare)
    "forge_tabs": 0xA6DAE4,             # FUN_00a6dae4(obj, st, shown): the forge's tabs
    "status_reset": 0x9FF2D0,           # FUN_009ff2d0(obj, st, 1): the tabs and the status view as at the entry
    "lobby_anim_step": 0x2ED840,        # FUN_002ed840(animation, step): the lobby GUI's animation (1 a window)
    "box_view": 0xA740EC,               # FUN_00a740ec(obj, slot % 100, slot / 100): the box at a slot
    "box_hide": 0xA980C4,               # FUN_00a980c4(obj): the box hidden
    "panels_bind": 0x27FC9C,            # FUN_0027fc9c(): binds the two stats panels
    "panels_release": 0x27FF58,         # FUN_0027ff58(): releases them
    "wear_new": 0x9FF3EC,               # FUN_009ff3ec(obj): wears the box slot at obj + 0xB958
    "smithy_cue": 0x9BC944,             # FUN_009bc944(obj, cue): 0x65 after a piece is worn
    "box_count_show": 0xA8C1B8,         # FUN_00a8c1b8(obj, count): the box's count
    "box_used": 0xC1AE68,               # FUN_00c1ae68(save, data): the box's pieces
    "money_panel": 0xA90190,            # FUN_00a90190(obj, shown)
    "upgrade_apply": 0xC25824,          # FUN_00c25824(save, data, slot, ref): the box slot becomes ref (glaives: id)
    "hunter_refresh": 0xB0AAEC,         # FUN_00b0aaec(save, hunter, data, 1): the hunter's gear read again
    "slot_worn": 0xC1AD38,              # FUN_00c1ad38(save, data, slot): not 0 when the slot is worn
    "customized": 0x2F3E84,             # FUN_002f3e84(equipment, ref): a customized piece (strengthened, not upgraded)
    "deco_count": 0x2F2CAC,             # FUN_002f2cac(equipment, ref): the piece's decorations
    "deco_ids": 0x2F2260,               # FUN_002f2260(equipment, ref, u16 out[3], 1)
    "deco_record": 0x2F0EBC,            # FUN_002f0ebc(equipment, decoration): its record, the item at + 0
    # entered from Upgrade (FUN_009bdb58, the Smithy's state 8: "Research" 4)
    "upgrade_list": 0xA02048,           # FUN_00a02048(obj, box ref, children, prices): a box weapon's upgrades
    "upgrade_listed": 0x9BDC74,         # FUN_009bdb58: after that call (its result tested)
    "upgrade_shown": 0x9BDD5C,          # FUN_009bdb58: the box hidden and the panels bound when st[1] is not 0
    "box_menu": 0xAA1B60,               # FUN_00aa1b60(obj, *(u8 *)(obj + 0xD3F4)): the box shown again
    # the views X goes round (FUN_009ca7e8's X and its sub-state 0 every frame: "Views")
    "model_open": 0x9EDCEC,             # FUN_009edcec(obj, ref, 2): the try-on view's model, the preview shown
    "model_input": 0xA272B0,            # FUN_00a272b0(obj): the model frame's touch (its L / R into the pad)
    "model_camera": 0x9FC74C,           # FUN_009fc74c(obj, st, 2): turns (stick) and zooms (L / R) in view 3
    "model_ready": 0xA64E9C,            # FUN_00a64e9c(obj, model): 1 once its parts are loaded (or no model)
    "model_wear": 0xB0AF84,             # FUN_00b0af84(model, ref, 1): a weapon on the model
    "weapon_look": 0x2F98B4,            # FUN_002f98b4(equipment, ref, ...): the hunter's weapon look byte
    "gear_armor": 0x2F1020,             # FUN_002f1020(equipment, type): 0 for a weapon
    # L / R on the forge's list (FUN_009ca7e8's sub-state 0): the status view's page
    "pager_step": 0x5ED674,             # FUN_005ed674(value, count, input, back bit, next bit, sound, &way): a wrap
    "pager_left": 0x26F3F4,             # FUN_0026f3f4(): the page mark's L arrow pressed
    "pager_right": 0x271334,            # FUN_00271334(): its R arrow
}
# The new map numbers' stage class and stack tables (maps/new_map_stage.c): map 4's allocation, constructor and vtable
# words, the stage's loaders and the game's MtString routines
# (the stage object is `stage_4u`, above)
GAME_SYMBOLS |= {
    "mt_allocator": 0x10560F8,          # the variable holding the allocator (+0x20 allocate, +0x38 free) of MtStrings
    "empty_string": 0xE087B0,           # the "" the stage paths' builders use for a missing name
    "stage_dir_format": 0xE08878,       # "m%02dd"
    "stage_area_format": 0xE087E4,      # "m%02da%02dd"
    "stage_scene_format": 0x6C3F20,     # "stage\%s\%s\sdl\%s-a%02d" (a literal of FUN_006c3d78)
    "stage_class_new": 0x656560,        # FUN_00656560(size, align): map 4's class operator new (DTI 0x108234C)
    "stage_class_ctor": 0x656514,       # FUN_00656514(object): map 4's constructor (bytes 4-7 zero, its vtable)
    "stage_class_delete": 0x656538,     # FUN_00656538: map 4's deleting destructor (vtable +4)
    "stage_class_word_3": 0xD0785C,     # map 4's vtable +0xC
    "stage_class_word_4": 0xB722A4,     # map 4's vtable +0x10
    "stage_class_get_dti": 0xCFD070,    # map 4's vtable +0x14 (getDTI)
    "stage_class_nop_8": 0xB73E18,      # vtable +0x20 (`bx lr`)
    "stage_class_nop_9": 0xB73E20,      # vtable +0x24 (`bx lr`)
    "stage_init_records": 0x6C2AC8,     # FUN_006c2ac8(stage, width, records, count): the whole map's records (+0x1C)
    "stage_breakable": 0x6C2D4C,        # FUN_006c2d4c(stage, map, area, k): the `-kNN` scheduler
    "stage_scene": 0x6C38FC,            # FUN_006c38fc(stage, slot, &path, 0, 1): the area scene of slot 2..12
    "string_format": 0xB7305C,          # FUN_00b7305c(&MtString, format, ...): a new MtString from a format
    "string_release_ref": 0x110940,     # FUN_00110940(MtString): one reference less, the count left
}

# The diagnostics block (diagnostics/trio_diag.py): the sound driver's mix gains, sHitcheck's placing of the
# spheres and one record's hit on one hunter, and the small functions the rings read the hunters and monsters with
GAME_SYMBOLS |= {
    "voice_mix_gains": 0xBD43FC,        # FUN_00bd43fc(voice): the mix gains from the dry and send gains
    "hit_place_spheres": 0xBF4560,      # FUN_00bf4560(sHitcheck): every record's spheres and the bodies into its arrays
    "hit_apply": 0xBF0D14,              # FUN_00bf0d14(sHitcheck, record, hunter): the sphere test and the hit
    "player_live": 0xB0861C,            # FUN_00b0861c(hunter): non-zero for a hunter in the quest
    "player_down": 0xB4F698,            # FUN_00b4f698(hunter): 1 for a hunter that is out of the fight
    "enemy_get": 0x68FBD0,              # FUN_0068fbd0(sEnemy, i): monster i of 32, or 0
    "hunter_dodging": 0xB69EE8,         # FUN_00b69ee8(hunter): non-zero while the hunter cannot be hit
    "hunter_state_d": 0xD05284,         # FUN_00d05284(hunter): the state test of hits of kind 0xC, 0xD and 0x1E
}

# The online sync log (diagnostics/sync_diag.py): the game's reliable sender and setAction, which its stubs leave by a
# branch after logging, and the second instruction of the synced monster's frame 0x912504 (its first is the hook's)
GAME_SYMBOLS |= {
    "net_send_reliable": 0x688274,      # FUN_00688274(net, sender, 5, event, message, size): the last two on the stack
    "enemy_set_action_main": 0x90EFAC,  # FUN_0090efac(monster, st, no, mode, player): setAction
    "enemy_drive_resume": 0x912508,     # FUN_00912504's second instruction (`mov r6, r0`, after its `push`)
}

# The sound latch of the Felynes' rocket (diagnostics/sound_latch.py): the functions its stubs call in the game's place
# and the rocket's class
GAME_SYMBOLS |= {
    "voice_start": 0xBD0750,            # FUN_00bd0750(driver, handle, context): a wave of a request onto a voice, 1
    "voice_update": 0xBD4D18,           # FUN_00bd4d18(voice): its gains, distance and mix each driver tick
    "hit_sound": 0xBE815C,              # FUN_00be815c(sound, monster, hit, position): the sound of a hit on a monster
    "union_object_update": 0xB0762C,    # FUN_00b0762c(object): the Felynes' union attacks' objects' common move
    "rocket_vtable": 0xE62B60,          # uOtomoSkill_rocket's vtable: the Felynes' rocket (constructor FUN_003d1ce0)
    # its watch of the din (B2)
    "reverb_process": 0x1109E4,         # FUN_001109e4(effect, channels, n): the game's aux bus A reverb
    "dsp_interface": 0x110E784,         # nn::snd's DSP interface object (its regions' mixes and frame counters)
    "felyne_vtable": 0xE6B358,          # the Felyne's class (its constructor's literal; slot 9 its update FUN_00991704)
    # the functions its checkpoints call (sound_latch.py CHECK_SITES): FUN_00991704's mode dispatchers by the mode
    # byte [felyne+0xE28]+0x2DBC (2 the actions of ), its fall's helpers, its other calls
    "felyne_mode0": 0x96F954,
    "felyne_mode1": 0x9A6E2C,
    "felyne_action": 0x96E944,          # FUN_0096e944(felyne): mode 2, the action dispatcher of the union attacks
    "felyne_mode3": 0x96F064,
    "felyne_mode4": 0x9A50A4,
    "felyne_mode_other": 0x9997F0,
    "felyne_integrate": 0x9A7694,       # FUN_009a7694(felyne): the position moved by the work's velocity
    "felyne_landing": 0x986560,         # FUN_00986560(felyne): the landing test
    "felyne_ground": 0x97B4B8,          # FUN_0097b4b8(felyne, out, ...): the ground under the Felyne
    "ground_query": 0x2BA024,           # FUN_002ba024(ctrl, unit, position, previous, area, out, ...)
    "felyne_set_height": 0x9A58B8,      # FUN_009a58b8(felyne): the height set to s0 + s1
    "felyne_call_1d570c": 0x1D570C,
    "felyne_call_1d575c": 0x1D575C,
    "felyne_call_1d5a54": 0x1D5A54,
    "felyne_call_697660": 0x697660,
    "felyne_call_96d06c": 0x96D06C,
    "felyne_call_96d160": 0x96D160,
    "felyne_call_96e1e0": 0x96E1E0,
    "felyne_call_9712d4": 0x9712D4,
    "felyne_call_9721f0": 0x9721F0,
    "felyne_call_972228": 0x972228,
    "felyne_call_976c6c": 0x976C6C,
    "felyne_call_977964": 0x977964,
    "felyne_call_977b60": 0x977B60,
    "felyne_call_97a938": 0x97A938,
    "felyne_call_97c7c0": 0x97C7C0,
    "felyne_call_97e394": 0x97E394,
    "felyne_call_97e6fc": 0x97E6FC,
    "felyne_call_97ffa4": 0x97FFA4,
    "felyne_call_981334": 0x981334,
    "felyne_call_982658": 0x982658,
    "felyne_call_9827d8": 0x9827D8,
    "felyne_call_9829a0": 0x9829A0,
    "felyne_call_982ba8": 0x982BA8,
    "felyne_call_984f84": 0x984F84,
    "felyne_call_985bfc": 0x985BFC,
    "felyne_call_986398": 0x986398,
    "felyne_call_98cc30": 0x98CC30,
    "felyne_call_98d2cc": 0x98D2CC,
    "felyne_call_9a5920": 0x9A5920,
    "felyne_call_b05934": 0xB05934,
    "felyne_call_bdc430": 0xBDC430,
}

# The RAM manager's probe log (diagnostics/memory_diag.c): the root heap's own object (an EXPH heap: +0xC its size,
# +0x88 its free list) and the game's frames presented, a word that counts up (the PC port's frame counter)
GAME_SYMBOLS |= {
    "root_heap_object": 0x10BD718,      # the root heap's object
    "frame_counter": 0x10571D4,         # the frames presented, one a frame
    # the game's fs:USER session: FUN_00106670 gets it from srv ("fs:USER"), FUN_00107800 keeps it here (0x1057D88 +
    # 0x10) and initializes it; the RAM log's file goes through it
    "fs_user_session": 0x1057D98,
}

GAME_SYMBOLS["color_fog_build"] = 0xC29308   # FUN_00c29308: a uColorFog's slot 10, which builds the fog table

# Boltreaver Astalos' pulling ball on the hunter (gameplay/boltreaver_pull/boltreaver_pull.c; docs/monsters/
# boltreaver_port.md, "The pull"): the hunter's game move and turn, the list of monsters, and where the hit goes on
GAME_SYMBOLS |= {
    "hunter_move": 0xB0CD94,            # FUN_00b0cd94(hunter, frames): a move to pw + 0x90, done by the update
    "hunter_turn": 0xB6D944,            # FUN_00b6d944(hunter): the turn toward pw + 0xB0, the update's call at 0xB14CAC
    "enemy_list_get": 0x68FBD0,         # FUN_0068fbd0(sEnemy, index): the monster of a place of the list, or 0
    "boltreaver_hit_resume": 0xBE8FF0,  # FUN_00be8dfc's instruction after the load at 0xBE8FEC (`ldr r0, [r4, #0x3c]`)
    "boltreaver_touch_resume": 0xBE8E00,    # FUN_00be8dfc's second instruction (after its stmdb at 0xBE8DFC)
}

# The cheats Interruptible Flex and Whetstone Sharpening Cancel (cheats/action_cancel/action_cancel.c; docs/cheats/
# cheats.md, "Interruptible Flex and Whetstone Sharpening Cancel"): the hunter's action functions the cancel calls
GAME_SYMBOLS |= {
    "hunter_run_action": 0xB670C0,      # FUN_00b670c0(hunter): the frame of the hunter's action, by its group (p+0x371)
    "hunter_end_action": 0xB1D7B4,      # FUN_00b1d7b4(hunter, pl_st, 4, 0, 0): back to the neutral action, as the
                                        # flex (0xB57F68) and the sharpening (0xB5848C) end themselves
    "hunter_face_stick": 0xB3D128,      # FUN_00b3d128(hunter): the heading (pw + 0xB0) toward the stick
    "hunter_update_check": 0xB18618,    # FUN_00b18618(hunter): the update's first check before the action's frame
                                        # (0xB14960); non-zero when it started an action
    "hunter_update_check_more": 0xB0D784,   # FUN_00b0d784(hunter): its second (0xB1496C), when the first started none
}

# Remove Traps (gameplay/trap_remove/trap_remove.c): the trap's own end, the call the
# trap makes when its time is over (the walk of the transition list, the shell manager, the pad and the local hunter
# are named above)
GAME_SYMBOLS |= {
    "shell_raise_state_4u": 0x6638D8,   # FUN_006638d8(manager, shell, state): raises a registered shell's state;
    #                                     online it sends message 0x11 / 0xD to the quest's party instead
    "balloon_decide": 0xB32F18,         # FUN_00b32f18(hunter): the balloon over the local hunter, pw + 0x981 offered,
    #                                     pw + 0x980 shown (mPickDispType)
    "balloon_fill": 0xB897F0,           # FUN_00b897f0(hunter, request): the HUD's balloon request from pw + 0x980
    "item_color": 0x5E64B0,             # FUN_005e64b0(item_control, n): the item colour n, as the icons take it
}

# The cheat Charge Blade Guard Point (cheats/guard_point/guard_point_stub.s): the action's start its hook goes on to
GAME_SYMBOLS |= {
    "hunter_start_action_body": 0xB1C6F4,   # FUN_00b1c6f0(hunter, group, number, flags), past its first word
}

# The cheat Long Sword Spirit Gauge (P3rd) (cheats/spirit_gauge/spirit_gauge.c): the level change both its entries make
GAME_SYMBOLS |= {
    "spirit_level_add": 0xB3AC5C,           # FUN_00b3ac5c(hunter, delta): the Long Sword's spirit level and its time
}

# The cheat Quest Rotation Stabilizer (cheats/quest_rotation/quest_rotation_stub.s): where the Advanced Quests' list
# builder (FUN_00a197b8) goes on from its two branches
GAME_SYMBOLS |= {
    "quest_list_pool_add": 0xA19840,        # past the not-done branch: the quest goes to the group's pool
    "quest_list_unlock_check": 0xA19858,    # the not-done branch's target: the quest's unlock condition
    "quest_list_roll_add": 0xA1993C,        # past the roll's branch: the pool's quest is listed
    "quest_list_roll_skip": 0xA19964,       # the roll's branch's target: the pool's quest is left out
}

# The damage multipliers (cheats/damage_multipliers/damage_multipliers_stub.s): the calls their dealt hooks replace and
# the health change past the words their taken hook keeps
GAME_SYMBOLS |= {
    "monster_damage_rate": 0x92BF98,    # FUN_0092bf98(uEnemy, total, flag, 1): a hit's final damage, the monster's rate
    "enemy_hit_type": 0x930518,         # FUN_00930518(uEnemy, region, type, value, value2, flag): a type's counters
    "hunter_health_body": 0xB6B4C4,     # FUN_00b6b4bc(hunter, change), the hunter's health change, past its first two
}

# The cheat Instant Gather (cheats/instant_gather/instant_gather.c): the gather
# action's count and give it stands in for, and what the rest of a point calls for each gather (the hunter's local test,
# hunter_is_local, and the variables of the save object, the quest manager and the pouch-full dialog, swap_dialog, are
# named above)
GAME_SYMBOLS |= {
    "pop_control": 0xFB8A1C,            # the variable holding sPop (the map's gathering points: its list at + 0x4A1C)
    "gather_point_count": 0x5B95D8,     # FUN_005b95d8(sPop, area, place, table, &rare): the hunter's point counted
    "gather_point_roll": 0x5B9BA0,      # FUN_005b9ba0(sPop, table): the item table's entry rolled
    "gather_give": 0xB109F4,            # FUN_00b109f4(hunter, type, item, count): the item into the pouch
    "save_count_gather": 0xC234CC,      # FUN_00c234cc(save): the save's gather count, one more
    "save_count_rare": 0xC26140,        # FUN_00c26140(save): the rare gathers' count, one more
    "quest_is_first": 0x6B3CB8,         # FUN_006b3cb8(quest manager): not 0 in the first quest
    "quest_is_second": 0x6B3CD4,        # FUN_006b3cd4(quest manager): ... the second
    "quest_is_third": 0x6B3D08,         # FUN_006b3d08(quest manager): ... the third
    "quest_note": 0xBE28E8,             # FUN_00be28e8(notes, note, 1; s0 the time): a quest's note
}

# The jukebox (music/jukebox/jukebox.c): the town's theme
# selector, the resume list, the queue's lookup and the sound driver's stream voices
GAME_SYMBOLS |= {
    "town_theme": 0x304990,             # FUN_00304990(manager, which): the place's request of bgm_lob
    "resume_list": 0xFCCE54,            # u16 requests whose play position the town keeps (manager + 0x178C + 8 n),
                                        # 0xFFFF after the last (FUN_0030ace0's list)
    "strq_request": 0xCEBBDC,           # FUN_00cebbdc(queue handle, request): its record, 0 when the queue has none
    "stream_voice_newest": 0xBD1580,    # FUN_00bd1580(driver, handle, request, set): the newest live stream voice, 0
    "stream_voice_position": 0xBD2AD0,  # FUN_00bd2ad0(driver, handle, request, set): that voice's position, samples
    "sound_request_play": 0xBCACBC,     # FUN_00bcacbc(driver, handle, request, set, 0, 0): a queue's request played
}

# The jukebox's block in the card file (music/jukebox/jukebox_save_stub.s, save_patch.py)
GAME_SYMBOLS |= {
    "card_read": 0x2ADC98,              # FUN_002adc98(file task): the card file read into the save (1), or refused (0)
}

# HUD Layout's block in the card file (interface/hud_elements/hud_elements_stub.s) and the quest minimap's functions
# its editor runs while a menu is open (hud_elements.c hud_map_hide)
GAME_SYMBOLS |= {
    "card_sets_out": 0xC1AC78,          # FUN_00c1ac78(save, card + 0x75C78, 0x2C00): the save's sets -> the card
    "minimap_update": 0xB866DC,         # FUN_00b866dc(): the minimap's frame: its layouts and icons shown and placed
    "minimap_hide": 0xB98DDC,           # FUN_00b98ddc(): hides them (the quest HUD's hidden paths)
    "minimap_variants": 0x5A7F90,       # FUN_005a7f90(map): hides the map's other layouts
    # FUN_00b84170's other reasons to hide the minimap (besides an open menu, FUN_005e7108)
    "hud_panel_screen": 0xB84F38,       # FUN_00b84f38(panel): the panel layout's place of a panel; the map (6): 1 hides
    "minimap_camera_gate": 0xBFD744,    # FUN_00bfd744(*camera_control): 0 hides the HUD
    "minimap_quest_gate": 0x6B3CB8,     # FUN_006b3cb8(*quest_manager_4u): not 0 hides the HUD
}

# The jukebox's menu (music/jukebox/jukebox_menu.c): the house Felyne's lines, the list
# ui443 and its page counter, the GUI's frames, the exit event and the name keyboard as the equipment sets use it
GAME_SYMBOLS |= {
    "housekeeper_lines": 0xAA771C,      # FUN_00aa771c(obj): the menu's actions (facility + 0x228) and count (+ 0xC)
    "list_bind": 0x59E3AC,              # FUN_0059e3ac(list): ui443's panes looked up into the refs at obj + 0x12C8C
    "list_unbind": 0x59E44C,            # FUN_0059e44c(list): the list's groups closed
    "ribbon_title": 0xA5985C,           # FUN_00a5985c(obj, group hash, pane hash, file, message): a static text shown
    "page_counter": 0x288FAC,           # FUN_00288fac(x, y, page, pages, 0, 0): ui036's counter at (x, y), pages > 1
    "page_arrow_idle": 0x29F084,        # FUN_0029f084(sprite ref): a page arrow's flash fades, every frame
    "page_arrow_flash": 0x29EBAC,       # FUN_0029ebac(sprite ref): a page arrow flashes
    "page_turn_next": 0x28BAE0,         # FUN_0028bae0(): the page counter's next-page animation
    "page_turn_back": 0x28BABC,         # FUN_0028babc(): its previous-page animation
    "touch_owner": 0x289708,            # FUN_00289708(): the touch menus' shared owner (ui036), made once
    "touch_owner_close": 0x289544,      # FUN_00289544(): as the Gallery and the Song Select close their list
    "touch_panels": 0x28BFA0,           # FUN_0028bfa0(0): the lower screen's panels for the place, as the Gallery and
                                        # the Song Select open their list (0x9C5F74, 0x9F80F8)
    "gui_layer_set": 0x29DF10,          # FUN_0029df10(0xB): as the Song Select opens its list
    "menu_close_frames": 0x2A0778,      # FUN_002a0778(): as every Housekeeper screen closes
    "gui_event": 0x288F4C,              # FUN_00288f4c(kind): 1 when the GUI's event record holds an event of the kind
    "house_farewell": 0x9BCB90,         # FUN_009bcb90(obj, 1, 0): the house Felyne's farewell line (state 9 waits)
    "keyboard_open": 0x2B5788,          # FUN_002b5788(manager, 1, characters, 1): the name keyboard set up
    "keyboard_start": 0x2B59DC,         # FUN_002b59dc(manager, 0, text): opened on a text
    "keyboard_poll": 0x2B58E8,          # FUN_002b58e8(manager): 0 open, 1 accepted, -1 cancelled or blank
    "keyboard_text": 0x2AFC2C,          # FUN_002afc2c(manager): the typed text (manager + 0x2FC8)
    "keyboard_copy": 0x2B5F48,          # FUN_002b5f48(manager, out, text, width, width): at most `width` units
    "keyboard_close": 0x2B5DF8,         # FUN_002b5df8(manager): closes an open keyboard
}

# Heavenfall Beta's sidecars (save/beta_sidecar.c, beta_sidecar.s): the file
# manager's requests made at once, and the two copies the join sites replace. file_manager and save_control are named
# again here (the same addresses) so that this feature needs no other's entries.
GAME_SYMBOLS |= {
    "file_manager": 0x104DEB0,          # the variable holding the file thread's manager
    "save_control": 0xFCF7EC,           # the variable holding the save object
    "file_task": 0xF31FC4,              # the variable holding the file task (FUN_005dd674's DAT_005dd7b0)
    "file_request_entry": 0xC19E14,     # FUN_00c19e14(entry, name, buffer, size, flags): a request's file
    "file_read_sync": 0xC1A424,         # FUN_00c1a424(manager, entries, count, archive)
    "file_write_sync": 0xC1A48C,        # FUN_00c1a48c(manager, entries, count, archive, check_free, commit)
    "file_delete_sync": 0xC17ED0,       # FUN_00c17ed0(manager, entries, count, archive, commit)
    "file_exists_sync": 0xC19CE8,       # FUN_00c19ce8(manager, name, archive, &found): 0 when asked
    "file_thread_wait": 0xC17FB8,       # FUN_00c17fb8(thread): until the file thread runs no handler
    "file_extdata_set": 0xC195FC,       # FUN_00c195fc(manager, id): manager + 0x20 = id when it mounts
    "save_copy_in": 0xC27830,           # FUN_00c27830(save, buffer + 8, 0x12600): the file's data -> the save data
    "card_sets_in": 0xC1AC68,           # FUN_00c1ac68(save, card + 0x75C78, 0x2C00): the card's sets -> the save
    "save_sum_cipher": 0x2ABCAC,        # FUN_002abcac(task, file, size, 1): the sum at + 4, then the XOR stream
    "save_blowfish": 0x2AB9B0,          # FUN_002ab9b0(task, file, size): Blowfish on (FUN_002abe04's last step)
}

# Layered Sets and Combined Sets' save (equipment/layered/layered_sets_save.c, layered_sets_save.s): the card's builder
# its store stub calls in the game's place, and the equipment sets' records its tag is made of
GAME_SYMBOLS |= {
    "card_build": 0x2ADEDC,             # FUN_002adedc(file task): the card file built into the task's buffer
    "equipment_set": 0xC1B028,          # FUN_00c1b028(save, save data, index): set `index`'s record (0x56), 0 past 39
}

# XX's gimmick motions (equipment/mhgen/xx_gimmick.c, xx_gimmick.s): FUN_003518e8's calls, the gimmick's update and
# destructor, rMotionList's type
GAME_SYMBOLS |= {
    "motion_list_motion": 0xCD7BD8,     # FUN_00cd7bd8(list, slot): the slot's motion (list + 0x64), 0 for none
    "track_state_init": 0xAE98E0,       # FUN_00ae98e0(state[4], track): a track's sampling state
    "track_sample": 0xAEA788,           # FUN_00aea788(state; s0 frame): the track's value at the frame, in s0-s3
    "joint_set_scale": 0x960270,        # FUN_00960270(joint, vec): + 0x68 = x, y, z, 0
    "motion_list_dti": 0x10E7570,       # rMotionList's DTI (FUN_00350828 asks sResource for the gimmick's list)
    "gimmick_update": 0x34C728,         # FUN_0034c728(gimmick): the weapon gimmick's motions, a frame
    "gimmick_dtor": 0x356C84,           # FUN_00356c84(gimmick): releases its list (+ 0x27C), returns the gimmick
}

# The skills of a set kept (interface/weapon_tree/skill_memo.c): the
# game's call it makes for a set it has not kept
GAME_SYMBOLS |= {
    "set_skills": 0x2F304C,     # FUN_002f304c(manager, pieces, ids, points, kinds): the active skills of seven pieces
}

# The Difficulty overhaul (gameplay/difficulty/difficulty.c, difficulty_stub.s, difficulty_health.s): the large
# monster's maximum health its hook calls (the update's
# and the base games'; MH4G has no such function: curated/version_hooks.json), the quest manager's readers its snapshot
# asks and the quest scene's setup call its hook replaces
GAME_SYMBOLS |= {
    "enemy_max_health": 0x934060,   # FUN_00934060(monster, base): em+0x3EC = base x the hp record (Caravan x0.8, 0.9)
    "quest_header": 0x69DCC4,       # FUN_0069dcc4(qm): the loaded quest's header (+0x22 stars, +0x24 map), 0 for none
    "quest_is_guild": 0x6A2664,     # FUN_006a2664(qm, id): 1 for the Guild Quest ids (45100-45109, 45200-45215)
    "quest_scene_copy": 0x6A92D0,   # FUN_006a92d0(qm): the quest scene's setup copies the loaded quest's words
}

# The Long Sword's Ultimate Move (gameplay/ultimate/long_sword/long_sword.c, long_sword_stub.s; docs/gameplay/
# ultimate_moves.md, "The Long Sword"): the helpers of the class's own action handlers (FUN_00caa434, the Spirit Blades)
# and the places its stubs go back to
GAME_SYMBOLS |= {
    "hunter_motion_ended": 0xB08FDC,    # FUN_00b08fdc(hunter): non-zero once the motion has played to its end
    "hunter_frame_crossed": 0xB0A448,   # FUN_00b0a448(hunter, mode, 0; s0, s1): mode 0, the clip crossed s0 this update
    "hunter_attack_begin": 0xB22734,    # FUN_00b22734(hunter, 0, 1, 0): an attack action's start (p + 0x370, pw + 0xF0)
    "hunter_attack_arm": 0xB327F4,      # FUN_00b327f4(hunter, record, kind, slot, flags): arms pw + 0x164's record
    "hunter_set_1b0": 0xB4239C,         # FUN_00b4239c(hunter; s0): pw + 0x1B0 = s0
    "hunter_list_install": 0xB6B01C,    # FUN_00b6b01c(hunter, list, delay): the action's transition list
    "ls_spirit_change": 0xB34564,       # FUN_00b34564(hunter, delta): the Spirit gauge, clamped to 0-100
    "ls_spirit_flash": 0xCA9C78,        # FUN_00ca9c78(hunter, 0): the Spirit Blades' red flash as they start
    "ls_playing": 0xCAB97C,             # FUN_00cab97c(hunter; s0 -1.0): the Long Sword's update while an attack plays
    "hunter_camera_shake": 0xB3265C,    # FUN_00b3265c(hunter, kind, force): the camera shake at the hunter (sMhCamera's
                                        # request FUN_00bfe9dc), for the console's own hunter in the camera's area
    "ls_dispatch_default": 0xCA9B6C,    # FUN_00ca9444's generic case: mov r0, r4; pop; b FUN_00b1680c
    "guard_test_refused": 0xB6C520,     # FUN_00b6c210's `mov r0, #0` and return: not guarded
    "guard_test_return": 0xB6C4C4,      # FUN_00b6c210's epilogue `ldmia sp!, {r4-r10, pc}`: returns r0
    "hunter_stick_in": 0xB2B21C,        # FUN_00b2b21c(hunter, stick, from, to, relative): the stick tilted (length 0x32
                                        # up) with its angle, as the hunter faces (relative 1), in [from, to]
    "condition_false": 0xB250F0,        # FUN_00b249f4's `mov r0, #0` and return: a transition condition not met
    "condition_true": 0xB250F8,         # ... its `mov r0, #1` and return: met
    "bounce_spirit": 0xCABA64,          # FUN_00cab97c's case of the Spirit Blades: a deflected hit bounces only when
                                        # FUN_00b4440c says a live hit must (`cpy r0, r8; bl FUN_00b4440c`)
    "bounce_default": 0xCABA78,         # ... its default case `mov r5, #0`: a deflected hit bounces (act 4:15)
    # The stance clears the interrupted motion's effects (long_sword.c clear_interrupted): an event id's effect path
    # as the MEF's play FUN_00391b50 (mef_play_4u) finds it, through its own literals (the ports retarget some)
    "mef_element_4u": 0x390C70,         # FUN_00390c70(component, kind, sub, element, u16 *out): the list's element
    "mef_range_4u": 0x390F20,           # FUN_00390f20(component, n, ranges, u16 *out): 1 when n names a range
    "mef_play_kind_lists": 0x392310,    # FUN_00391b50's literal: the u16 effect list of each record kind
    "mef_play_ranges_b": 0x392314,      # ... kind 0xB's list ranges
    "mef_play_ranges_c": 0x392318,      # ... kind 0xC's
    "mef_play_ranges_monster": 0x39231C,    # ... kind 5's (a monster's lists: effect_list.MONSTER_LISTS)
    "effect_fetch_paths": 0xC0A320,     # FUN_00c0a2f8's literal: the path table (effect_list.PATH_TABLE)
}
# Thunderlord Zinogre's MH4U engine calls (phase G2s; each read side by side with the MH XX function the comment names)
GAME_SYMBOLS |= {
    "enemy_create_property": 0x927A10,      # 0x891B04 (a `b` to uEnemy's slot 4, 0x89A834): the base's property list
    "enemy_em4c0_set_1": 0x934508,          # 0x8BD174: em+0x538 = 1 (XX em+0x4F8)
    "enemy_em58c8_set": 0x92213C,           # 0x8AEB4C: em+0x7A1A = 1 and the u16 em+0x7A18 = n (XX em+0x58B2 / 0x58B0)
    "enemy_homing_point_approach": 0x936AC0,   # 0x8BF430: a point toward homing point 0, its yaw
    "enemy_is_charged": 0x90F90C,           # 0x8A04D8: the byte em+0x7E6B (XX em+0x5997)
    "enemy_level_record": 0x92C81C,         # 0x8B5098: the 32-byte level record of byte em+0x414+kind (XX em+0x38C)
    "enemy_pop_remove_id": 0x926014,        # 0x8BEAF0's body: removes the gathering point of an id (sxth id)
    "enemy_rage_multipliers": 0x922D1C,     # 0x8AF138: the rage multipliers em+0x3FC / 0x400 (= rage_recompute)
    "enemy_rage_speed_factor": 0x9472A4,    # 0x8D1064: the speed factor em+0x404 from the tuning's rage table
    "enemy_set_em59ec_clear40": 0x94C5C4,   # 0x8D94E0: em+0x7EAC = v, then enemy_flags_clear(this, 0x40)
    "enemy_set_tuning_entry": 0x9162F8,     # 0x8A4990: em+0x78BD = n, then its load
    "enemy_status_rec08_bit6": 0x9306D0,    # 0x8B85E0: bit 6 of the ground record's flags (XX this+0xD08, em+0x5F8)
    "festachar_update_transform": 0xB05934,   # 0x1E36F0 (B1's adapter): the unit's transform, then slots 0x4C / 0x50
    "joint_set_vector": 0x960270,           # 0x94E808: a joint's vector (the same code as joint_set_scale)
    "model_update_matrix": 0x95BB38,        # 0x949A70
    "mt_property_new": 0x3428AC,            # 0x412990: a 0x38-byte MtProperty node from the pool
    "pop_find_by_id": 0x5B90C0,             # 0xAC73F8: (sPop, id) -> the gathering point or 0
    "s_pop_ptr": 0xFB8A1C,                  # 0xD2F810: the variable holding sPop
}
# ... and phase G2's: the fast sine's table base 18 reads (the
# same literal pool as XX's 0xDA5CE8: 2 pi, 4096 / 2 pi, 1.5 x 2^23, then the table; 0x314AA8), and the gathering point
# MH4U's own Zinogre makes in the reactions where XX's 0x8C113C makes his (uEm048's slot 47, 0x857908)
GAME_SYMBOLS |= {
    "mt_sin_table": 0x10DE258,              # 0xDA5CE8 (.bss): the fast sine's table, 4096 floats a turn
    "pop_create_at": 0x9357EC,              # (this, point record, position, area, 1) -> the gathering point's id
    "zinogre_gather_point": 0xFEC644,       # the point record uEm048 passes it (its literal 0x8579C4)
}
