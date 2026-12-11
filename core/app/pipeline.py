"""End-to-end run of Heavenfall Beta: the player's game -> a Citra/Azahar mod folder.

Heavenfall Beta puts the touch screen's menus on the top screen (single-screen mode), shrinks the HUD, adds a page to
the game's START menu, Mod Settings, where the player changes the cheats, the lock-on with L and holding A during play,
shows the Smithy's Forge Weapons as a weapon tree, and adds Layered Gear (the looks of the Smithy's Layered Equipment
line), the Wyporium's new trades and its Rare Materials Exchange, and the house Felyne's Jukebox (playlists of the
game's music for the villages), all for the emulator (docs/how_it_works.md). They
come in three modules, each with a switch of its own (gui_presets.json `install.modules`): single screen (with the HUD
size, the lock-on, the aspect ratio and Select's kick), Layered Gear (with the new trades and the Rare Materials
Exchange) and the quality-of-life one (holding A, fast text, the camera, the item boxes, the weapon tree, the Jukebox,
the intro skip and the cheats); a module that is off leaves the game as it is, but for Layered Gear's new items
(the rare materials of MH XX's monsters, Foreign Scrap), which every run defines so that a save holding them reads
them whatever is on.
Input: the player's decrypted base game, European or American; the executable and the interface's files are read
from it in memory, and the update is never needed. MH XX's decrypted game is optional: with it, Layered Gear also
offers XX's looks and the Wyporium trades the new materials they cost.

Output (copy its contents into the emulator's load/mods/<title>/: 0004000000126100 European, 0004000000126300
American; the program does it for the player):

    romfs/<lang>/data/*.arc        the single-screen layouts, the smaller HUD, the Smithy's and the Wyporium's texts,
                                   the weapon tree's panes
    romfs/...                      with MH XX: the models of XX's looks
    romfs/packs/<pack>.bin         the code the executable keeps out of memory until a scene needs it (only when a
                                   feature has a pack)
    exefs/code.bin, exheader.bin   the whole executable with the patches: written for the canonical executable and
                                   carried onto the player's own version (docs/how_it_works.md, "The executable"); the
                                   exheader is his game's, extended when a patch uses the executable's extension
    settings_<seed>.json           the settings used

The original files are never modified; every run starts from them.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, field, replace
from pathlib import Path

from core.equipment.layered import felyne_looks
from core.equipment.layered.layered_equipment import patch_layered_equipment, supports_layered_equipment
from core.equipment.layered.layered_sets_save import supports_layered_sets_save
from core.equipment.layered.repeats import pack_without_repeats
from core.equipment.layered.texts import layered_text_files, remove_layered_text_files
from core.equipment.layered.xx_materials import add_materials, load_materials
from core.equipment.mhgen import felyne_pack
from core.equipment.mhgen.looks import GenLooks
from core.equipment.mhgen.pack_run import cached_pack, remove_pack_files, write_pack_files
from core.equipment.mhgen.tables import patch_executable
from core.equipment.mhgen.xx_sources import write_sources
from core.equipment.new_gear.new_items import supports_new_items
from core.equipment.new_gear.new_texts import CommonTexts
from core.game.executable.romfs import RomFS
from core.game.files import game_layout
from core.interface.mh4g_english import run as mh4g_english
from core.game.executable.code_bin import is_container
from core.game.executable.containers import kept_reads
from core.game.executable import pack_loader, packs as code_packs, session, titles
from core.cheats.cheats import patch_cheats, supports_cheats, wants_cheats
from core.game.files.text.common_texts import remove_common_text_files
from core.interface.mod_settings.mod_options import (
    OPTION_IDS, available_options, patch_mod_options, supports_mod_options,
)
from core.interface.mod_settings.menu_files import menu_page_files
from core.interface.mod_settings.app_rows import app_rows, write_app_rows
from core.game.executable.memory_boot import check_rows_current, patch_memory_boot
from core.game.executable import port_manifest
from core.game.executable.output import remove_exefs, write_exefs
from core.game.executable.player_code import open_code
from core.game.executable.rebase import feature_gaps
from core.save.beta_sidecar import patch_beta_sidecar, supports_beta_sidecar
from core.save.launcher_files import patch_launcher_files
from core.interface.single_screen.executable.single_screen import patch_single_screen, supports_single_screen
from core.game.executable.versions import VersionMap
from core.gameplay.caravan_hall.caravan_hall import patch_caravan_hall, supports_caravan_hall
from core.gameplay.caravan_hall.village_lists import supports_village_lists
from core.gameplay.caravan_hall.caravan_net import patch_caravan_net, seamless_in
from core.gameplay.story_cutscenes.story_cutscenes import patch_story_cutscenes
from core.gameplay.story_cutscenes.notices import patch_story_notices
from core.gameplay.story_cutscenes.notices_layout import notices_files, remove_notices_files
from core.gameplay.caravan_hall.layout import card_texts, caravan_files, remove_caravan_files
from core.gameplay.expedition_post.expedition_post import patch_expedition_post, supports_expedition_post
from core.gameplay.expedition_post.layout import expedition_files, expedition_places, remove_expedition_files
from core.gameplay.meownster_scrap.meownster_scrap import patch_meownster_scrap
from core.gameplay.new_game_skip.new_game_skip import patch_new_game_skip, supports_new_game_skip
from core.gameplay.select_kick.select_kick import patch_select_kick, supports_select_kick
from core.gameplay.wyporium.exchange_texts import exchange_text_files, remove_exchange_text_files
from core.gameplay.wyporium.rare_exchange import patch_rare_exchange, supports_rare_exchange
from core.gameplay.wyporium.trade_icons import patch_trade_icons, supports_trade_icons
from core.gameplay.wyporium.trades import patch_trades
from core.interface.font.blank_glyphs import font_files
from core.interface.hud.anchors import interface_anchors, remove_backdrop_files
from core.interface.hud.build import hud_files, remove_hud_files
from core.interface.hud.build import hint_files
from core.interface.hud.code_patch import patch_interface, supports_target_face
from core.interface.hud.scale import NO_EDGE
from core.interface.radial_menu.radial_draw import wheel_files
from core.interface.radial_menu.radial_menu import patch_radial_menu, supports_radial_menu
from core.interface.single_screen.layout.single_screen import remove_single_screen_files
from core.interface.damage_numbers.damage_numbers import patch_damage_numbers
from core.interface.damage_numbers.layout import damage_numbers_files, remove_damage_numbers_files
from core.interface.horn_songs.horn_songs import patch_horn_songs
from core.interface.hud_elements.hud_elements import (
    available_elements, patch_hud_elements, supports_hud_elements, wrap_minimap_files,
)
from core.interface.horn_songs.layout import horn_songs_files, remove_horn_songs_files
from core.interface.weapon_tree.tree_layout import weapon_tree_files
from core.interface.weapon_tree.tree_texts import message_base as tree_message_base
from core.interface.weapon_tree.weapon_tree import patch_weapon_tree
from core.interface.world_sharpness.world_sharpness import patch_world_sharpness
from core.interface.item_marks.art import texture_files as item_marks_texture_files
from core.interface.key_quests.executable.key_quests import patch_key_quests, supports_key_quests
from core.interface.key_quests.layout.key_quests import key_files, remove_key_files
from core.interface.mod_settings.box_appearance import lobby_files, patch_stage_lists, supports_stage_lists
from core.interface.appearance_peek.appearance_peek import (
    patch_appearance_peek, peek_files, peek_message, supports_appearance_peek,
)
from core.interface.item_marks.item_marks import OPTIONS as ITEM_MARKS_OPTIONS, patch_item_marks
from core.app import presets
from core.app.record import RunRecord, save_run
from core.app.settings import HudScale, Settings
from core.interface.single_screen.run import single_screen_romfs
from core.music.jukebox import build as jukebox
from core.install import hd_font, hd_textures
from core.install.title.split_romfs import patch_split_romfs, supports_split_romfs, title_exheader

# Stages announced through run(stage=...), in order.
STAGES = ("rom", "write")
# Why a run leaves a feature out (its notice): the game version lacks its code, or the input is no game ROM
NOT_AVAILABLE = "not available on this game version"
NEEDS_ROM = "needs the game ROM"


@dataclass(frozen=True)
class Probe:
    """A developer probe's own executable patch (tools/ui/ui_probe.py's frame counters): `patch` takes the canonical
    executable after every patch of the mod and returns it patched; `layout` places the blocks it places (the committed
    layout plus the probe's), so the run carries them to the player's version like the mod's."""
    patch: Callable[[bytes], bytes]
    layout: object      # exefs.code_space.Layout


@dataclass
class RunResult:
    output_dir: Path
    seed: str
    executable_path: Path | None = None  # exefs/code.bin (None: the run patches no executable)
    hud_scale: HudScale = HudScale.FULL
    hud_paths: list[Path] = field(default_factory=list)  # files of the smaller HUD
    single_screen_paths: list[Path] = field(default_factory=list)  # single-screen layouts
    interface_patched: bool = False  # the executable carries the interface patches
    notices: list[str] = field(default_factory=list)  # features left out (no ROM, or not on this game version)
    # the version map's patch sites the player's version lacks (version_notices): the code's own list, never the
    # player's (a feature they would miss says so itself in `notices`, B272)
    version_gaps: list[str] = field(default_factory=list)
    game_version: str | None = None  # the version the executable was built from (game/executable/versions.py key)
    packs: dict[str, bytes] = field(default_factory=dict)  # the code packs of the player's version (pack -> image)
    pack_paths: list[Path] = field(default_factory=list)  # their files in the mod's RomFS (packs.write_files)
    checksum: None = None  # nothing is randomized: there is no code to compare
    settings_path: Path | None = None  # settings_<seed>.json
    # the mod folder's name: the game's region (game/executable/titles.py)
    mod_title: str = titles.mod_title(titles.EUR)

    @property
    def warnings(self) -> list[str]:
        return list(self.notices)


def game_mod_title(game: Path) -> str:
    """The mod folder's title for the player's game file: its region's (another file: European)."""
    return titles.mod_title_of_file(game) or titles.mod_title(titles.EUR)


def mod_folder(output_dir: Path) -> Path:
    """Root of the mod."""
    return Path(output_dir)


def version_notices(version: VersionMap) -> list[str]:
    """The patch sites the player's version lacks (rebase.feature_gaps), one notice per module that names them: its
    feature cannot patch that version (its own byte checks then leave it out)."""
    return [f"{module}: {NOT_AVAILABLE} ({', '.join(names)})" for module, names in feature_gaps(version).items()]


def left_out(feature: str, kept: str, why: str) -> str:
    """The notice of a feature the run leaves out: `why` (NOT_AVAILABLE or NEEDS_ROM), then what the game keeps."""
    return f"{feature}: {why}; {kept}"


def write_interface_files(result: RunResult, rom: RomFS | None, settings: Settings, with_code_patch: bool,
                          single_screen: bool = False, menu_texts: bool = False,
                          target_switch: bool = False, layered_texts: bool = False, exchange_texts: bool = False,
                          gen_looks: GenLooks | None = None, gear_texts: CommonTexts | None = None,
                          felynes: felyne_looks.FelyneLooks | None = None, damage_numbers: bool = False,
                          horn_songs: bool = False,
                          weapon_tree: bool = False,
                          radial_wheel: bool = False,
                          item_marks: bool = False,
                          box_appearance: bool = False,
                          appearance_peek: bool = False,
                          hud_minimap: bool = False,
                          caravan_marks: bool = False,
                          expedition_marks: bool = False,
                          key_marks: bool = False,
                          story_notices: bool = False) -> tuple[dict[int, int], bytes | None, bytes | None]:
    """The HUD size's, the START menu page's (`menu_texts`), the new items' names (`gear_texts`: the rare materials of
    MH XX's monsters), Layered Gear's (with MH XX's looks: `gen_looks`; the Felynes': `felynes`), the Rare Materials
    Exchange's, the Smithy's weapon tree's (`weapon_tree`: its messages and its panes in the facility menu's layout),
    Damage Numbers', the Hunting Horn's songs' and the item wheel's layouts (`damage_numbers`, `horn_songs`,
    `radial_wheel`: its picture in core_quest and, with `menu_texts`, Edit Slots' in core_common), the
    single-screen mode's RomFS files, the item marks' texture (`item_marks`), Change Appearance's
    layout in the lobby's ARC (`box_appearance`), its L cue and word (`appearance_peek`), HUD Layout's wrappers of
    the minimap's layouts (`hud_minimap`: every map ARC and the icons' ui250), the Caravan's counter in the Hall's R
    panel and orange marks (`caravan_marks`: the lobby's ARC and the Hall towns' rooms), the quest list's red and green
    stars (`key_marks`: the lobby's ARC), the story cutscenes' banner (`story_notices`: core_quest.arc), and with the
    game's
    files always the font's (its blank characters, away from its glyphs). They may change the same ARCs, so each is
    made on the previous
    one's copies and everything is written once; files of an earlier run are removed first (they would still be
    loaded). `target_switch`: the lock-on with L is in the mod, so the item selector shows its hint. Returns the
    single-screen mode's draw order offsets and the game GUI engine's table
    (interface/single_screen/executable/single_screen.patch_single_screen; empty and None without it), and the aspect
    ratio's table of the interface's groups (interface/hud/anchors.py; None without it)."""
    output_dir = result.output_dir
    remove_hud_files(output_dir)
    remove_layered_text_files(output_dir)
    remove_exchange_text_files(output_dir)
    remove_common_text_files(output_dir)
    remove_single_screen_files(output_dir)
    remove_backdrop_files(output_dir)
    remove_damage_numbers_files(output_dir)
    remove_horn_songs_files(output_dir)
    remove_caravan_files(output_dir)
    remove_expedition_files(output_dir)
    remove_key_files(output_dir)
    remove_notices_files(output_dir)
    # the aspect ratio moves the HUD only with the game's files; it needs no more than the executable to work
    edge = settings.hud_edge if rom is not None else NO_EDGE
    resize_hud = settings.hud_scale != HudScale.FULL or edge != NO_EDGE
    target_hint = target_switch and rom is not None  # the L + D-pad up glyph in the item selector
    if resize_hud:
        hud = dict(hud_files(rom, settings.hud_scale.factor, with_code_patch, target_hint, edge))
    else:
        hud = dict(hint_files(rom)) if target_hint else {}
    anchored = settings.aspect_on and rom is not None
    names = gear_texts.files(lambda path: hud.get(path) or rom.read(path)) if gear_texts else {}
    if menu_texts and rom is not None:      # the START menu's third page: its texts, ui020's panes, Edit Slots' picture
        names |= menu_page_files(rom, {**hud, **names}, wheel=radial_wheel)
    texts = dict(layered_text_files(rom, {**hud, **names}, gen=gen_looks, felynes=felynes)) if layered_texts else {}
    if exchange_texts:      # the Wyporium's messages and panes, on top of the other options' copies
        texts.update(exchange_text_files(rom, {**hud, **names, **texts}))
    if weapon_tree and rom is not None:     # its messages after Layered Gear's in E_makeshop, its panes in ui401
        texts.update(weapon_tree_files(rom, {**hud, **names, **texts}))
    if key_marks and rom is not None:       # the quest list's stars in the lobby's ui409 (interface/key_quests/layout/)
        texts.update(key_files(rom, {**hud, **names, **texts}))
    own = {}                # Damage Numbers' layout and picture in core_quest.arc (interface/damage_numbers/layout.py)
    if damage_numbers and rom is not None:
        own = dict(damage_numbers_files(rom, {**hud, **names, **texts}))
    if horn_songs and rom is not None:      # the Hunting Horn's songs', at the HUD's size and sides
        own |= horn_songs_files(rom, {**hud, **names, **texts, **own}, settings.hud_scale.factor, edge)
    if radial_wheel and rom is not None:    # the item wheel's, one size whatever the HUD's
        own |= wheel_files(rom, {**hud, **names, **texts, **own})
    if hud_minimap and rom is not None:     # HUD Layout's minimap: a null around its groups' children
        own |= dict(wrap_minimap_files(rom, {**hud, **names, **texts, **own}))
    # Change Appearance at every item box: the room's ui415 in the lobby's ARC, which every town area's stage list
    # names (interface/mod_settings/box_appearance.py); before the single-screen mode, which places it as the room's
    if box_appearance and rom is not None:
        own |= lobby_files(rom, {**hud, **names, **texts, **own})
    # Change Appearance's cue "L Hide Interface": its group in the lobby's ui401, its word in ItemBox
    # (interface/appearance_peek/appearance_peek.py; the run's patch_appearance_peek)
    if appearance_peek and rom is not None:
        own |= dict(peek_files(rom, {**hud, **names, **texts, **own}))
    # the Caravan's counter in the Hall: the R panel (ui409), the tickets' and the Quest Board tabs' orange halves
    # (ui411, ui413) (gameplay/caravan_hall/layout.py); before the single-screen mode, which places ui409 whole
    if caravan_marks and rom is not None:
        own |= dict(caravan_files(rom, {**hud, **names, **texts, **own}))
    # the map's expedition window: the button that posts the expedition as a quest (gameplay/expedition_post/layout.py)
    if expedition_marks and rom is not None:
        own |= dict(expedition_files(rom, {**hud, **names, **texts, **own}))
    # the story cutscenes' notices: the banner over its black (gameplay/story_cutscenes/notices_layout.py)
    if story_notices and rom is not None:
        own |= dict(notices_files(rom, {**hud, **names, **texts, **own}))
    screens, offsets, engine_table, engine_groups = {}, {}, None, frozenset()
    if single_screen:       # last: it places whole layouts, with what the others added (single_screen.py)
        made = single_screen_romfs(rom, {**hud, **names, **texts, **own}, edge if anchored else None)
        screens, offsets, engine_table, engine_groups = made.files, made.offsets, made.engine_table, made.engine_groups
    written = {**hud, **names, **texts, **own, **screens}
    if item_marks and rom is not None:      # the stars' own texture in each core_common, on the others' copies
        written |= dict(item_marks_texture_files(rom.read, written))
    if rom is not None:     # always: the font's blank characters away from its glyphs (interface/font/blank_glyphs.py)
        written |= font_files(lambda path: written.get(path) or rom.read(path))
    # after all of them: the backdrops of the files as they are, and the table of each layout's final places
    backdrops, anchors = interface_anchors(rom, written, edge, engine_groups) if anchored else ({}, None)
    for path, data in {**written, **backdrops}.items():
        target = output_dir / "romfs" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if path in hud or path in backdrops:
            result.hud_paths.append(target)
        if path in screens:
            result.single_screen_paths.append(target)
    if resize_hud:
        result.hud_scale = HudScale(settings.hud_scale)
    return offsets, engine_table, anchors


@game_layout.during_run
@kept_reads()
@mh4g_english.translated
def run(game: Path, output_dir: Path, settings: Settings, progress: Callable | None = None,
        code_path: Path | None = None, stage: Callable[[str], None] | None = None, record: RunRecord | None = None,
        xx_rom: Path | None = None, console: bool = False, probe: Probe | None = None,
        title_build: bool = False, port: bool = False, rows_left_out: Collection[str] = (),
        android: bool = False, keep: Collection[str] = ()) -> RunResult:
    """`game` is the player's base game (European or American, or Monster Hunter 4G 1.2 (Rev 1): its files where that
    game has them, game/files/game_layout.py, and in English its translation, interface/mh4g_english). The executable is
    his own: the game's, or
    `code_path`'s (a code.bin or game file of any version with a map, for developers and tests). It is laid out as the
    canonical one, every patcher works on that image, and the patched image is carried back onto his bytes
    (game/executable/player_code.py): an executable of no known version raises versions.UnsupportedVersion before any
    work, a patch his version cannot take rebase.RebaseError. A feature whose code his version lacks is left out with a
    notice. `stage` is told when each of STAGES starts. `xx_rom`: MH XX's decrypted .3ds, the only other game a run
    reads, never required: with it (and Layered Gear on) the Smithy also offers XX's looks, whose models are made from
    its files, and the Wyporium trades the rare materials of XX's monsters that MH4U lacks; without it the run has
    MH4U's looks and the Rare Materials Exchange alone. Layered Gear's looks and the new trades open by rank with
    `settings.layered_by_rank`, all at once without it. `progress` and `console` are kept for the installer's sake:
    Heavenfall Beta counts nothing and makes no Luma3DS mod. `title_build`: the mod is for a real 3DS as an installed
    title (install/title/build_title.py): the emulator's form, with the settings a console can use
    (Settings.for_console: no single-screen mode) and the START menu's rows a console allows, the Cheats group always,
    shown and on only once the launcher's flag file allows it (mod_options.py patch_mod_options); its executable reads
    the game from the game data title and the mod's files from its own RomFS first (install/title/split_romfs.py), and
    its exheader may open the game data title. `port`: the mod is for a recompiled game, built from an update it runs
    (`code_path`: USA v1.3.0 or EUR v1.1.0), with the file naming our code for the recompiler
    (game/executable/port_manifest.py); like a title it has the Cheats group behind the flag file, whatever the
    settings' switch. `rows_left_out`: options (keys of the START menu's page) the mod leaves out whole: no row, no hook
    (the app of a recompiled game has its own frame rate, bloom and 3D settings). `android`: the mod is Heavenfall for
    Android's: the game reads the app's options file once a launch (save/launcher_files.py), which turns Layered Gear,
    its looks by rank, the Rare Materials Exchange, the Jukebox, its MH XX songs and the quality-of-life module off and
    the intro skip on without another build.
    `probe`: a developer probe's own patch, after the mod's (Probe). A module whose switch is off in `settings` has
    every field of it at the game's own value (presets.apply_modules) and no row in the START menu's page. Layered
    Gear's new items are defined in every run, its module on or off, so the executable is written even with every
    module off. `keep`: names of a module that is off which the mod keeps all the same (Heavenfall for Android's
    two-screen mod keeps the lock-on: `curated/android_settings.json`, `keep`)."""
    if console:
        raise ValueError("Heavenfall Beta makes no Luma3DS mod; its form for a real 3DS is an installed title")
    # The three modules (gui_presets.json install.modules): one that is off leaves the game as it is in all it holds.
    # Their switches are the player's, read before a console's settings: a console has no single-screen mode but keeps
    # the rest of that module, Select and Start
    off = presets.module_off_fields(settings, keep) | set(rows_left_out)
    settings = presets.apply_modules(settings, keep)
    screen_module = settings.single_screen
    if title_build:
        settings = settings.for_console()
    if not is_container(game):
        raise ValueError(f"{game} is not a decrypted game file (.3ds, .cia, .zcci, .zcia...)")
    if xx_rom is not None and not Path(xx_rom).is_file():
        raise ValueError(f"{xx_rom}: MH XX's decrypted .3ds is not a file")
    announce = stage or (lambda _name: None)
    announce("rom")
    # The player's executable (the game's, or code_path's) as the canonical one: an unknown one fails before any work
    player = open_code(code_path or game, game)
    code = player.image
    if port and (title_build or player.version.key not in port_manifest.TITLES):
        port_manifest.title("the installed title" if title_build else player.version.key)    # raises: not one it runs
    # the installed title reads the game from the game data title: its build refuses an executable that cannot
    if title_build and not (player.exheader is not None and supports_split_romfs(code)):
        raise ValueError("the installed title's build needs the game ROM and its executable's RomFS mount")
    # a feature left out says so itself below (left_out); the map's unpaired sites are the code's list (B272)
    notices: list[str] = []
    version_gaps = version_notices(player.version)
    # The options a player changes in the game (the START menu's Mod Settings, interface/mod_settings/mod_options.py):
    # every mod carries them, with the Settings values as the defaults of a character with no choice. The page needs the
    # executable's extension (the exheader)
    in_menu = player.exheader is not None and supports_mod_options(code)
    # the save's sidecars (below)
    with_sidecar = player.exheader is not None and supports_beta_sidecar(code)
    # the launcher's files' reader (save/launcher_files.py: the cheats flag, the app's options) is in the extension
    readers = player.exheader is not None
    # A 3DS title has the Cheats group behind that flag (More > Cheats turns it on and off without a new title), never
    # by the settings' switch, which is the emulator's. So has a build
    # for a recompiled game (Heavenfall for Android: its app writes the flag file before each start)
    gated_build = title_build or port
    cheats_gate = gated_build and readers
    shown = replace(settings, cheats_enabled=False) if gated_build else settings
    # (the row Kick (SELECT) only with Select's kick, part of the single-screen module)
    menu_options = [key for key in available_options(code, shown, title_build, cheats_gate=cheats_gate)
                    if key not in off and (screen_module or key != "select_kick")] if in_menu else []
    if not in_menu:
        notices.append(left_out("Mod Settings", "the cheats, the lock-on with L and holding A are left out",
                                NEEDS_ROM if player.exheader is None else NOT_AVAILABLE))
    in_menu = in_menu and bool(menu_options or settings.aspect_on)
    target_switch = "touchless_target" in menu_options
    damage = in_menu and "damage_numbers" in menu_options     # its layout and its page's option
    horn = in_menu and "horn_songs" in menu_options           # the Hunting Horn's songs: the same, on by default
    # HUD Layout (interface/hud_elements/): the songs wherever they are, the minimap on an emulator only (every map
    # layout goes in the mod), both with the card file's hooks
    hud = available_elements(minimap=not title_build, horn=horn) if in_menu and supports_hud_elements(code) else ()
    world_sharpness = in_menu and "world_sharpness" in menu_options     # the World-style sharpness gauge: only code
    item_marks = in_menu and any(key in menu_options for key in ITEM_MARKS_OPTIONS)   # code and its texture
    # Change Appearance at every item box: its layout in the lobby's ARC and every town area's stage list, with the
    # box's option (interface/mod_settings/box_appearance.py); both halves or neither
    box_appearance = in_menu and "box_equipment" in menu_options
    # Change Appearance's L, which hides the interface: with Mod Settings (its frame ends the cue) and the quality of
    # life module, its cue in the lobby's ARC (interface/appearance_peek/)
    appearance_peek = in_menu and settings.quality_of_life and supports_appearance_peek(code)
    # Forge Weapons' tree: its files and code whatever the installed view, which its row of the page chooses
    tree = in_menu and "smithy_view" in menu_options
    if in_menu and not tree and "smithy_view" in presets.in_game_fields() and "smithy_view" not in off:
        notices.append(left_out("Smithy View", "Forge Weapons keeps the game's list", NOT_AVAILABLE))
    # The item wheel (interface/radial_menu/): always built with the quality-of-life module, whose Radial Menu row of
    # the page switches it on and off in the game
    wheel = in_menu and settings.quality_of_life and supports_radial_menu(code)
    if in_menu and settings.quality_of_life and not wheel:
        notices.append(left_out("item wheel", "the C-stick does not use items", NOT_AVAILABLE))
    patch_interface_code = settings.hud_scale != HudScale.FULL or target_switch
    # the touch screen's menus on the top screen (interface/single_screen/executable/single_screen.py, single_screen.py)
    single_screen = settings.single_screen and supports_single_screen(code, player.version.key, player.original)
    if settings.single_screen and not single_screen:
        notices.append(left_out("single screen", "the touch screen's menus stay on it", NOT_AVAILABLE))
    cheats = wants_cheats(settings) and supports_cheats(code)
    if wants_cheats(settings) and not cheats:
        notices.append(left_out("cheats", "the game keeps its picture's shape", NOT_AVAILABLE))
    # Select and Start follow the game's option START (gameplay/select_kick/select_kick.py): no option of the program,
    # part of the single-screen module, on a console too
    select_start = screen_module and supports_select_kick(code)
    if screen_module and not select_start:
        notices.append(left_out("Select and Start", "Select opens the menu like Start and there is no kick button",
                                NOT_AVAILABLE))
    layered = settings.layered_equipment and supports_layered_equipment(code)
    if settings.layered_equipment and not layered:
        notices.append(left_out("layered equipment", "the Smithy has no Layered Equipment line", NOT_AVAILABLE))
    # Layered Sets and Combined Sets (equipment/layered/layered_sets_save.py): their save's hooks only where both card
    # sites are the update's, else no set is offered
    if layered and not supports_layered_sets_save(code):
        notices.append(left_out("Layered Sets and Combined Sets", "the Layered Gear screens offer no sets",
                                NOT_AVAILABLE))
    # Without that module Select and Start stay the game's, but their two calls still give Layered Gear's Armor screen
    # its Select (the colour window) and keep the START that skips a death camera or an intro out of the Game Menu
    select_plain = (not screen_module and (layered or "skip_death_camera" in menu_options
                                           or "skip_monster_intro" in menu_options)
                    and supports_select_kick(code))
    # Heavenfall for Android's switches: the START
    # menu's frame reads the app's options file (save/launcher_files.py); the features it turns off or on read its
    # answer (Layered Gear with what is its: the XX trades, the Meownster scraps, the looks by rank, the Rare Materials
    # Exchange; the Jukebox and its MH XX songs; the quality-of-life module's rows, the item wheel and Change
    # Appearance's L; the intro skip)
    launcher = android and readers and in_menu
    # a new character starts at the arrival in Val Habar, without the prologue on the sand ship: the Caravaneer's
    # first talk, the registration and the caravan's tutorial stay the game's (gameplay/new_game_skip/new_game_skip.py;
    # gui_presets.json install.intro_skip_stop). An Android build has it always, with the quality-of-life module:
    # the app's switch turns it on
    intro = (settings.skip_intro or (launcher and settings.quality_of_life)) and supports_new_game_skip(code)
    if settings.skip_intro and not intro:
        notices.append(left_out("skip intro", "new games start with the prologue", NOT_AVAILABLE))
    exchange = layered and settings.rare_exchange and supports_rare_exchange(code)
    if layered and settings.rare_exchange and not exchange:
        notices.append(left_out("rare materials exchange", "the Wyporium has no Rare Materials Exchange line",
                                NOT_AVAILABLE))
    # A grey row's item icon in the Wyporium's lists, lighter (gameplay/wyporium/trade_icons.py): no option, in every
    # run that patches the executable
    grey_icons = supports_trade_icons(code)
    # The quest list's stars (interface/key_quests/): red on a key quest, green on one that opens others, until cleared;
    # no option, in the town's pack, in the executable's extension, which needs the game's exheader
    key_marks = readers and supports_key_quests(code)
    if readers and not key_marks:
        notices.append(left_out("key quest marks", "the quest list does not mark them", NOT_AVAILABLE))
    # The Caravan's quests at the Hall's counters and the quest girl's board in the villages (gameplay/caravan_hall/):
    # its blocks are the town's pack's, in the executable's extension, which needs the game's exheader; no installer
    # switch (Seamless Co-op's row and the Caravan's own row choose in the game)
    caravan = readers and supports_caravan_hall(code)
    if caravan and not supports_village_lists(code):
        notices.append(left_out("Quest Board in the villages", "the quest girl's counter stays the game's",
                                NOT_AVAILABLE))
    # Expeditions posted as quests (gameplay/expedition_post/): the Seamless Co-op row's, in the town's pack and the
    # Hall's load list (caravan_hall.py); the button comes from the game's files (its ui430 as the update's)
    expedition = (in_menu and "seamless_coop" in menu_options and readers and supports_expedition_post(code)
                  and supports_caravan_hall(code))
    expedition_layouts = (expedition_places(RomFS(game)) or False) if expedition else False
    if not grey_icons:
        notices.append(left_out("the Wyporium's grey row icons", "they keep the game's darker grey", NOT_AVAILABLE))
    # the house Felyne's Jukebox (music/jukebox/build.py): its queue and texts in the lobby's ARCs, its block in the
    # extension, which needs the game's exheader
    with_jukebox = settings.jukebox and player.exheader is not None and jukebox.supports(code)
    if settings.jukebox and not with_jukebox:
        notices.append(left_out("jukebox", "the villages keep their own music",
                                NEEDS_ROM if player.exheader is None else NOT_AVAILABLE))
    # the save: MH4U's own files stay clean and what the mod adds lives in sidecar files beside them
    # (save/beta_sidecar.py). No option: every run has it; its blocks are in the extension, which needs the game's
    # exheader. Without it the game keeps MH4U's plain save (no mod content in it either: Layered Gear and the
    # Jukebox need the extension too)
    if not with_sidecar:
        notices.append(left_out("the save's extra files", "the game keeps MH4U's plain save",
                                NEEDS_ROM if player.exheader is None else NOT_AVAILABLE))
    # MH XX's looks, and the rare materials of its monsters that MH4U lacks: only with its game and Layered Gear; the
    # looks the same as an earlier one are left out, with the models only they wore (layered/repeats.py)
    prepared = pack_without_repeats(cached_pack(Path(xx_rom), Path(game))) if layered and xx_rom is not None else None
    materials = load_materials() if prepared else None
    # the items are defined in every run, Layered Gear on or off and XX's game given or not (their records are
    # committed): a save that got one while Layered Gear was on reads it in any build, never an undefined id's junk
    # record; the trades and the Meownster haul need Layered Gear and XX's game (`materials`)
    defined = materials or (load_materials() if player.exheader is not None and supports_new_items(code) else None)
    notes = session.Session()   # what the patchers write that depends on where the game's code sits
    with session.recording(notes):
        added = add_materials(code, Path(xx_rom) if prepared else None, defined) if defined else None

    announce("write")
    output_dir = mod_folder(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    result = RunResult(output_dir=output_dir, seed=settings.seed, notices=notices, version_gaps=version_gaps,
                       mod_title=game_mod_title(game))
    # the models of MH XX's looks (a pack of archives), and the Felynes' looks: the game's own, and MH XX's
    made_from_xx: dict[str, tuple[str, ...]] = {}    # the MH XX files each archive was made from (xx_sources)
    if prepared:
        write_pack_files(output_dir, None, RomFS(game), prepared, RomFS(xx_rom), made_from_xx)
    else:
        remove_pack_files(output_dir)
    felynes = felyne_looks.run_catalog(RomFS(game).exists if layered else None,
                                       RomFS(xx_rom).exists if prepared else None,
                                       xx_names=felyne_pack.xx_felyne_names(RomFS(xx_rom))
                                       if prepared and game_layout.current().untranslated else None)
    felyne_looks_pack = felyne_looks.convert_looks(RomFS(xx_rom), RomFS(game), felynes) if felynes else None
    felyne_pack.remove_files(output_dir)
    code_packs.remove_files(output_dir)     # the code packs of an earlier run (written with the executable)
    if felyne_looks_pack:
        felyne_pack.write_files(output_dir, felyne_looks_pack)
        made_from_xx.update({"romfs/" + path: read for path, read in felyne_looks_pack.sources.items()})
    gen_looks = prepared.gen_looks() if prepared else None
    jukebox.remove_files(output_dir)    # before the interface's: they write the same ARCs
    screen_offsets, engine_table, anchors = write_interface_files(
        result, RomFS(game), settings, patch_interface_code, single_screen, in_menu, target_switch, layered, exchange,
        gen_looks, added.texts if added else None, felynes, damage, horn, tree, wheel, item_marks, box_appearance,
        appearance_peek, "minimap" in hud, caravan, expedition_layouts, key_marks,
        caravan or in_menu and "seamless_coop" in menu_options)
    jukebox_plan = None
    if with_jukebox:    # on what the interface left in the lobby's ARCs; the game's own songs and the shipped ones
        game_files = RomFS(game)
        jukebox_plan = jukebox.jukebox_build(
            lambda path: (output_dir / "romfs" / path).read_bytes() if (output_dir / "romfs" / path).is_file()
            else game_files.read(path),
            game_files.head, settings, single_screen=single_screen,
            xx_read=RomFS(xx_rom).read if xx_rom is not None else None)
        for path, data in jukebox_plan.files.items():
            target = output_dir / "romfs" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        made_from_xx.update(jukebox_plan.made_from_xx)    # the Jukebox's songs of MH XX
    write_sources(output_dir, made_from_xx)    # after every writer of files made from MH XX
    # the weapon tree's first message in E_makeshop, after what the other options appended (tree_texts.message_base)
    tree_base = tree_message_base(lambda path: (output_dir / "romfs" / path).read_bytes()) if tree else None
    game_files = RomFS(game)
    peek_word = peek_message(lambda path: (output_dir / "romfs" / path).read_bytes()
                             if (output_dir / "romfs" / path).is_file() else game_files.read(path)) \
        if appearance_peek else None
    if not (patch_interface_code or single_screen or cheats or select_start or in_menu or layered or exchange or intro
            or jukebox_plan is not None or with_sidecar or added or title_build or probe is not None or caravan
            or expedition or key_marks):
        remove_exefs(output_dir)  # nothing to patch; a patch left by an earlier run would still be applied
        port_manifest.remove(output_dir)
        write_app_rows(output_dir, None)
    else:
        rows_file = None
        with session.recording(notes):
            patched = added.code if added else code
            if materials:   # the Wyporium's trades of XX's new materials (gameplay/wyporium/trades.py)
                patched = patch_trades(patched, materials, by_rank=settings.layered_by_rank, launcher=launcher)
            book = added.book if added else None    # the new items by name
            item_ids = {book.english[key]: item for key, item in book.ids.items()} if book else None
            if intro:       # the character creation's last call
                patched = patch_new_game_skip(patched, prologue_only=presets.intro_skip_stop() == "arrival",
                                              launcher=launcher)
            if layered:
                if felyne_looks_pack:
                    patched = felyne_pack.patch_executable(patched, felyne_looks_pack.needs)
                # the page's Layered Gear row (its place: the block reads that value) shows or hides the looks
                switch = OPTION_IDS["layered_looks"] if in_menu and "layered_looks" in menu_options else None
                # ... and Skip Forging Scene's row: a purchase on its screens then plays no smith's scene (B312)
                skip = OPTION_IDS["cheat_smithy_skip"] if in_menu and "cheat_smithy_skip" in menu_options else None
                patched = patch_layered_equipment(patched, gen=gen_looks, felynes=felynes, item_ids=item_ids,
                                                  by_rank=settings.layered_by_rank, switch=switch, launcher=launcher,
                                                  smithy_skip=skip, single_screen=settings.single_screen)
                if materials and materials.expedition:
                    # the run has XX's looks, so it has the foreign scraps: each Meownster Hunters expedition
                    # brings one more
                    patched = patch_meownster_scrap(patched, materials.expedition, materials.scrap_ids(),
                                                    launcher=launcher)
            if exchange:
                patched = patch_rare_exchange(patched, item_ids=item_ids, launcher=launcher)
            if grey_icons:
                patched = patch_trade_icons(patched)
            if key_marks:
                patched = patch_key_quests(patched)
            if caravan or expedition:     # after the new quests: the combined list starts with theirs
                row = OPTION_IDS["caravan_quests"] if in_menu and "caravan_quests" in menu_options else None
                # the panel at the board's corner: the touch screen's, or the top screen's grown to the installed
                # ratio's picture (interface_anchors grows the backdrops only with the aspect option)
                grown = settings.hud_edge[0] if settings.aspect_on else 1.0
                posts = OPTION_IDS["seamless_coop"] if expedition else False
                seamless = OPTION_IDS["seamless_coop"] if in_menu and "seamless_coop" in menu_options else None
                patched = patch_caravan_hall(patched, option=row, seamless=seamless, marks=caravan,
                                             single_screen=single_screen, edge_width=grown,
                                             card=card_texts(RomFS(game)), caravan=caravan, expeditions=posts)
            if expedition:
                patched = patch_expedition_post(patched, option=OPTION_IDS["seamless_coop"],
                                                layouts=expedition_layouts)
            if select_start or select_plain:
                kick_row = OPTION_IDS["select_kick"] if select_start and "select_kick" in menu_options else None
                patched = patch_select_kick(patched, plain=select_plain, option=kick_row)
            if wheel:       # its blocks, its picture's entry and its screens, which the page's Radial Menu row opens
                patched = patch_radial_menu(patched, launcher=launcher)
            if in_menu:
                # an Android build's: the quality-of-life module's rows, which the launcher's options can take off
                module = presets.modules().get("quality_of_life", ()) if launcher else ()
                patched = patch_mod_options(patched, settings, menu_options, aspect=settings.aspect_on, wheel=wheel,
                                            cheats_gate=cheats_gate, launcher=launcher, module=module,
                                            hud=hud)
                # the app's Mod Settings: the page's rows and the mailbox the game keeps for it (app_rows.py)
                rows_file = app_rows(settings, menu_options, wheel=wheel, cheats_gate=cheats_gate,
                                     module=module) if launcher else None
            if caravan or seamless_in(patched):
                # who may see a post (the Caravan's, Multijugador total's): after Layered Gear, the Caravan's quests
                # and Mod Settings, whose hooks it goes on through
                patched = patch_caravan_net(patched, caravan=caravan, story=True)
                # village story cutscenes played together online (gameplay/story_cutscenes/): on caravan_net's receive
                # hook; a story cutscene skippable with the START row skip_monster_intro when the page has it
                story_skip = OPTION_IDS["skip_monster_intro"] if in_menu and "skip_monster_intro" in menu_options \
                    else None
                patched = patch_story_cutscenes(patched, skip=story_skip)
                # what the players are told meanwhile: the banner (its layout with the game's files) and the box's lines
                patched = patch_story_notices(patched)
            if appearance_peek:     # the hunter edit's calls of its View Mode, to the block patch_mod_options placed
                patched = patch_appearance_peek(patched, peek_word)
            if tree:        # the START menu's row chooses the view: its gates stand before the tree's entries
                patched = patch_weapon_tree(patched, message_base=tree_base, gated=True)
            if cheats:
                patched = patch_cheats(patched, settings, anchors=anchors)
            if patch_interface_code:
                face = target_switch and supports_target_face(patched)
                if target_switch and not face:  # the version loads the stage map another way: the switch stays
                    notices.append(left_out("target face", "the target switch works, the face is not shown on the top "
                                            "screen", NOT_AVAILABLE))
                patched = patch_interface(patched, settings.hud_scale.factor, target_switch, face,
                                          settings.hud_edge, gated=target_switch)
                result.interface_patched = True
            if single_screen:
                patched = patch_single_screen(patched, screen_offsets, engine_table=engine_table)
            # Change Appearance's layout in every town area's stage list: copies of the lists as the patches before
            # left them (the single-screen mode's screen bytes), with the lobby's ARC holding it (the interface files)
            if box_appearance and supports_stage_lists(patched):
                patched = patch_stage_lists(patched)
            if jukebox_plan is not None:    # the Jukebox's engine, the card's hooks and the house Felyne's menu
                patched = jukebox.patch_executable(patched, jukebox_plan, launcher=launcher)
            if with_sidecar:    # after the layered store's and the Jukebox's card hooks: it splits what they wrote
                patched = patch_beta_sidecar(patched)
            if cheats_gate or launcher:     # what mod_options.c's gate and the launcher's options ask
                patched = patch_launcher_files(patched)
            if damage:     # after the target face: its loader and freer hooks go on to the face's
                patched = patch_damage_numbers(patched)
            if horn:        # the quest's hooks it shares with Damage Numbers: whichever comes first places them
                patched = patch_horn_songs(patched)
            if world_sharpness:     # a frame-only entry of the same hooks
                patched = patch_world_sharpness(patched)
            if item_marks:          # another one; no ported monsters' items in this edition
                patched = patch_item_marks(patched, ported=False)
            # HUD Layout: its data and the card file's hooks (its code is in patch_mod_options' block), the minimap's
            # frame another entry of the same hooks
            patched = patch_hud_elements(patched, hud, settings.hud_scale.factor, settings.hud_edge)
            if prepared:    # the executable's tables for the pack's models
                patched = patch_executable(patched, prepared.needs)
            if title_build:     # the installed title's: the game data as `rom:`, its own RomFS first
                patched = patch_split_romfs(patched)
            # the packs' loader, its table and the scene gate, once every patch has placed its blocks: only a run with a
            # pack places them
            patched = pack_loader.patch_run(patched, notes, probe.layout if probe is not None else None)
            # the heap sizes at boot, made for the executable's end: last of its patches (docs/how_it_works.md, "The
            # executable"); a probe's diagnostics after it come out of the root heap's margin
            patched = patch_memory_boot(patched, extensible=player.exheader is not None, version=player.version.key)
            if probe is not None:
                patched = probe.patch(patched)
            else:
                check_rows_current(patched, extensible=player.exheader is not None, version=player.version.key)
        # The patches carried onto the player's own executable, and the whole code.bin written with his game's
        # exheader (extended when a block is in the extension)
        built = player.carry(patched, notes, probe.layout if probe is not None else None)
        result.executable_path = write_exefs(output_dir, player.original, built.code,
                                             title_exheader(player.exheader) if title_build else player.exheader)
        if port:
            port_manifest.write(output_dir, built.code, player.original, player.version.key, images=built.packs)
        else:
            port_manifest.remove(output_dir)    # an earlier run's: it names that run's code
        write_app_rows(output_dir, rows_file)   # an Android build's (None: an earlier run's removed)
        result.game_version = player.version.key
        result.packs = built.packs
        result.pack_paths = code_packs.write_files(output_dir, built.packs)    # read from `rom:` (`mod:` in a title)
    # an Android build's map of the HD letters (the app makes them from a pack made on the update: hd_font.py)
    hd_font.write_app_file(output_dir, android)
    # and of our own textures' HD pictures (the program writes them into the player's packs after it updated the mod
    # itself, as the installer does: hd_textures.py write_app_file)
    hd_textures.write_app_file(output_dir, lambda: RomFS(game), android)
    result.settings_path = output_dir / f"settings_{settings.seed}.json"
    save_run(result.settings_path, settings, record or RunRecord())
    mh4g_english.write_missing(game, output_dir)    # MH4G in English: the archives the run did not write
    return result


__all__ = ["NEEDS_ROM", "NOT_AVAILABLE", "STAGES", "Probe", "RunResult", "game_mod_title", "left_out", "mod_folder",
           "run", "version_notices", "write_interface_files"]
