"""The options a player changes during play (blocks `mod_options_stub`, `mod_options_data`, `mod_raw_table`, variable
`mod_options_state`, and the unit mod_options.c of `mod_settings_code`).

Each option has a list of values (curated mod_settings.json, `options`) and half a byte of the character's save zone
(option_half; an option of more than MAX_VALUES values also a half of the spare byte, wide_options; the zone counts
only with the magic and the mod's version). The options from ZONE_OPTIONS on (is_bit_option: Solo HP (beta))
keep a single bit of the zone's byte 7 instead, the item wheel's flags byte, whose bits 0-6 are the wheel's: a bit
option has two values (Off first), and 0 in the bit is Off, whether chosen or not. A
character with no choice, and the title screen, take the default the mod is installed with: the Settings field of the
same name, what the player chose in the installer (it starts at gui_defaults.json's). An option with a `default` of its
own in the curated file is the page's only: it has no Settings field, every edition's mod has it, and that value is its
default. The code reads every option once a frame (mod_options.c `mod_frame`).
These functions change, in the update's executable (canonical):

- FUN_00af52a0, the application's update: its call of FUN_00644320 (FRAME_CALL) goes through the stub, which runs
  mod_frame first;
- FUN_002bc258, the bloom and depth of field pass: its first instruction (BLOOM_FILTER) goes through the stub, which
  returns at once while the option is on;
- FUN_00bff28c and FUN_00c06a14, the camera's resets: the loads of the field of view (FOV_SITES) take the mod's value;
- FUN_00533e6c, FUN_005348a8 and FUN_00535480, the multiplayer node's waits (NET_SITES): the numbers come from the mod;
- FUN_0026e33c and FUN_0027335c, which load the weapon classes' table of display multipliers (RAW_SITES): its base
  address is the game's table or one of 100s;
- FUN_00bfd028, the camera's turn by the buttons (the PC port's `sMhCamera::turnByInput`): its load of the cap on how
  long a turn has been held, and so of the turn's top speed (CAMERA_CAP, 10.0), takes the mod's value;
- FUN_009ec82c, which opens an item box's menu: its store of the box's kind (BOX_KIND; 0 the house's, 1 the
  Gathering Hall's) makes every box the house's, and its store of the menu's count of lines (BOX_LINES; 7 at home, 4
  at the Hall's box) keeps Change Appearance only where its screen's layout is loaded (mod_options.c mod_box_count),
  so Manage Equipment, Equipment Sets and Change Appearance are at every box, drawn: every town area's stage list
  loads the layout too (box_appearance.py);
- FUN_00b0b0ac and FUN_00b0a658, which load a Honed weapon's glow and put it on the weapon's models: their reads of
  the weapon's honing (HONING_SITES) see none while the option is No;
- FUN_00ba24f8, which says whether the quest HUD's item selector is hidden: its read of where the touch screen's panels
  put the item bar (ITEM_BAR_MODE) takes "on the touch screen" while the option Hide Item Bar is on, so the selector is
  hidden until L opens the bar;
- FUN_002b58e8, the poll of the game's keyboard: through a gate to the system keyboard (system_keyboard);
- the calls of hold A, fast text, fast gathering, the lock-on's D-pad filter, the death camera skip (FUN_00c006f4's
  call of a camera sequence's frame), the modern camera (FUN_00b3cc64's question "is the C-stick tilted", the
  cameras' calls of FUN_00bfd028), Autotarget (the quest camera's call of FUN_00bfd028 after the modern camera's
  patch, the hunter loop's call of FUN_00b17260), the intro skip (FUN_002951fc's call of a touch bar button's
  frame) and Remove Traps (FUN_00b1471c's call of FUN_00b0d784, the hunter's transition list) go through a gate
  (the modules' own patches, `gated`), which makes the game's call when the option is off.

The game's per-frame writes (3D, the frame rate, the camera) are mod_frame's. Update's executable only; the version maps
carry it to the base games.
"""

import json
import struct
from collections.abc import Collection
from enum import Enum
from pathlib import Path
from typing import Any

from core.game.data.paths import CURATED_DIR
from core.game.executable.blocks import MOD_OPTIONS_DATA_SIZE, MOD_RAW_TABLE_SIZE
from core.game.executable.code_space import BASE_ADDRESS, CodeSpaceError, Layout, bl_target, load_layout
from core.interface.mod_settings.mod_texts import message_indices
from core.save.files import LAUNCHER_OFF_LAYERED, LAUNCHER_OFF_QOL, LAUNCHER_OFF_SCENE_SKIP

SETTINGS_FILE = CURATED_DIR / "mod_settings.json"
STUB, DATA, RAW_TABLE = "mod_options_stub", "mod_options_data", "mod_raw_table"
VARIABLES = ("mod_options_state", "option_list_state")

# The options' numbers: mod_options.c's enum, and the offsets mod_options_stub.s reads (.equ OPT_*)
OPTION_IDS = {
    "cheat_3d_mode": 0, "cheat_no_bloom_dof": 1, "cheat_fps": 2, "cheat_fov": 3, "cheat_net_fix": 4,
    "cheat_raw_unbloat": 5, "touchless_target": 6, "hold_a": 7, "fast_text": 8,
    # Quality of Life's Skip Forging Scene (Zarios' Skip Smithy Forging Animation, cheats/smithy_skip/; first a row of
    # the Cheats group, with the same number and values): number 9, which no released
    # version's list had (Heavenfall Beta 0.2.1 on: its half byte, 14's high one, is zero in every save made so far)
    "cheat_smithy_skip": 9,
    "camera_speed": 10, "box_equipment": 11, "system_keyboard": 12, "skip_death_camera": 13, "damage_numbers": 14,
    "damage_numbers_other": 15, "damage_numbers_style": 16, "damage_numbers_size": 17, "damage_numbers_duration": 18,
    "modern_camera": 19,
    "horn_songs": 20,
    "skip_monster_intro": 21,
    # 23 was Modern Camera's Acceleration, taken out (retired_options: its number and half byte stay reserved, never
    # read and never given to another option)
    "modern_camera_speed": 22,
    "horn_songs_colour": 24,
    "camera_distance": 25,
    "smithy_view": 26,
    "layered_looks": 27,
    # The Cheats group's rows:
    # only a mod built with `cheats_enabled` has them, each kept per character and off at first
    "fast_gathering": 28, "cheat_interruptible_flex": 29, "cheat_whetstone_cancel": 30, "cheat_skip_quest_end": 31,
    "cheat_rewards_no_limit": 32, "cheat_capture_guru": 33, "cheat_autotracker": 34,
    "world_sharpness": 35,
    "upgrade_stars": 36, "rare_rewards": 37, "upgrade_stars_colour": 38,
    "honing_glow": 39,
    "town_map": 40,
    # More of the Cheats group: the extra aspect ratio (cheats/aspect_ratio.c) and the damage multipliers
    # (cheats/damage_multipliers/)
    "cheat_aspect_18_9": 41, "cheat_damage_dealt": 42, "cheat_damage_taken": 43,
    # ... and the Charge Blade's guard point (cheats/guard_point/)
    "cheat_cb_guard_point": 44,
    # Remove Traps (gameplay/trap_remove/): a row of the Cheats group, where the edition does not build it in with no
    # row (gui_presets.json built_in: Heavenfall's)
    "trap_remove": 45,
    # Autotarget (interface/autotarget/): the camera follows the Target Cam's monster
    "autotarget": 46,
    # The camp's Supply Box without the wait after each take (gameplay/supply_box/)
    "supply_no_delay": 47,
    # The item selector hidden until L, as with the touch screen's item bar (interface/mod_settings/mod_options_stub.s)
    "item_bar_hide": 48,
    # The Cheats group's Long Sword spirit gauge as in MH Portable 3rd (cheats/spirit_gauge/)
    "cheat_ls_spirit_gauge": 49,
    # Kick (SELECT): at No, Select is the game's own while the game's START option is Menu (gameplay/select_kick/)
    "select_kick": 50,
    # The Cheats group's Advanced Quests that stop rotating, JamoMH's (cheats/quest_rotation/)
    "cheat_quest_rotation": 51,
    # Solo HP (beta), Heavenfall Beta's Gameplay row (difficulty/solo_hp.py):
    # a bit option, kept in one bit of the zone's byte 7 (BIT_OPTION_BYTE) because the zone's half bytes are all taken
    "solo_hp": 52,
    # The card zone's options (CARD_FIRST_OPTION on: the slot's own Guild Card, curated card_zone), the first zone's
    # room being all taken: the Cheats group's Instant Gather (cheats/instant_gather/) and Send All to Box
    # (cheats/send_all_box/)
    "cheat_instant_gather": 53, "cheat_send_all_box": 54,
    # Urgent Co-op Clear, the Gameplay group's (gameplay/urgent_coop/): an urgent quest joined counts as the poster's
    "urgent_coop": 55,
    # The Ultimate Move, the Gameplay group's (gameplay/ultimate/; the full mod's only): L + R starts the weapon's move
    "ultimate_move": 56,
    # Caravan in the Hall, the Gameplay group's (gameplay/caravan_hall/): L / R at the Hall's rank cards shows the
    # Caravan's quests; Seamless Co-op's row (60) takes it off the page and counts it On
    "caravan_quests": 57,
    # Scene Skip, the Quality of Life group's (gameplay/scene_skip/): A held speeds an event scene, START skips it
    "scene_skip": 58,
    # Eat and Drink Faster, the Cheats group's (cheats/eat_fast/): potions, drinks and meat as with Speed Eating; Faster
    # Still drinks faster again
    "cheat_eat_fast": 59,
    # Seamless Co-op, the Gameplay group's (gameplay/seamless_coop/): the members of a session seen in every town place
    "seamless_coop": 60,
    # Map Always On, the Cheats group's (cheats/map_skills/): the minimap and the touch screen's map show the whole
    # stage as with the Map item or the Outdoorsman skill
    "cheat_map_always_on": 61,
}
# The rows of a feature the installer chooses, which mean nothing without it: the row, the feature's Settings field
# (or property)
FEATURE_ROWS = {"layered_looks": "layered_equipment",  # Layered Gear's switch (equipment/layered/layered_switch.c)
                # the town minimap's start (interface/single_screen/executable/single_screen_minimap_hall.c)
                "town_map": "single_screen",
                # the extra aspect ratio needs the aspect ratio's hooks (Settings.aspect_on: the installer's switch)
                "cheat_aspect_18_9": "aspect_on",
                # Autotarget, not where Heavenfall for Android's own lock-on follows (Settings.autotarget_row)
                "autotarget": "autotarget_row",
                # Scene Skip's hooks are the installer's switch (Settings.scene_skip): a build without it has none
                "scene_skip": "scene_skip"}
CHEATS_ALLOWED = "cheats_allowed"   # the gate's variable (mod_options.c struct cheats_allowed)
LAUNCHER_OPTIONS = "launcher_options"   # the launcher's options read (launcher_options.h struct launcher_options)
MAILBOX = "mod_mailbox"   # Mod Settings in the app: the game's and the app's mailbox (mod_mailbox.h struct mod_mailbox)
HUD_VIEW = "hud_view"     # what the app shows of the top screen, for HUD Layout's editor (mod_mailbox.h; B366)
HUD_REQUEST = "hud_request"   # the app's HUD editor's requests to HUD Layout's minimap (mod_mailbox.h)
# The rows of a feature the launcher's options can turn off in an Android build: off, the row is not on the page, as in
# a build without the feature (mod_settings.c entry_shown): the row -> its LAUNCHER_OFF_* (save/files.py)
LAUNCHER_ROWS = {"layered_looks": LAUNCHER_OFF_LAYERED,
                 "scene_skip": LAUNCHER_OFF_SCENE_SKIP}
# The Radial Menu's row (a screen's row of mod_settings.json, by its name): the wheel is built with the quality-of-life
# module, so the launcher's LAUNCHER_OFF_QOL takes it off with the module's options (patch_mod_options' `module`)
WHEEL_ROW = "radial_menu"
GATE_SIZE = 20                  # struct cheats_gate: two words of gated options, two of the module's, retry, `launcher`
MAX_OPTIONS = 64                # the numbers the code has room for (mod_options.c MOD_OPTIONS): the options of half a
                                # byte (ZONE_OPTIONS, mod_options_state.values), the bit option and the card zone's
                                # (the Cheats gate's two words of a bit per number hold 64; the card zone holds to 163)
ZONE_OPTIONS = 52               # the options that keep half a byte of the zone: bytes 10-35
# A bit option (mod_options.c BIT_BYTE, BIT_SHIFT, value_slot): its choice is one bit of the zone's byte 7, the item
# wheel's flags (bits 0-6: radial_menu.py ZONE_ENABLED), bit 7 is Solo HP (beta)'s; its value is in
# mod_options_state's bit_values (BIT_VALUES_AT, after the fields the hooks read by offset). The app's mailbox has no
# request for it (MAILBOX_OPTIONS places: the installed app's table), so only the page sets it.
BIT_OPTION_BYTE, BIT_OPTION_SHIFT = 7, 7
BIT_VALUES_AT = 104
NO_HALF = 0xFF                  # struct mod_option's half of a bit option
# The card zone (curated card_zone; mod_options.c card_zone): CARD_BYTES bytes in the slot's own Guild Card, ours when
# its magic, its version (CARD_VERSION_AT) and its check (CARD_CHECK_AT: the bytes add up to 0) are right. Option n from
# CARD_FIRST_OPTION on keeps half 2 * CARD_FIRST_BYTE + n - CARD_FIRST_OPTION of it, a struct mod_option's half with the
# zone's bit CARD_HALF; the wide options' second halves are bytes 6-7 (CARD_WIDE_HALVES); the values are in
# mod_options_state's card_values (CARD_VALUES_AT, after bit_values: no offset a hook reads moves).
CARD_FIRST_OPTION = 53
CARD_HALF = 0x80
CARD_FIRST_BYTE = 8
CARD_BYTES = 64
CARD_VERSION_AT, CARD_CHECK_AT = 4, 5
CARD_WIDE_HALVES = (CARD_HALF | 12, CARD_HALF | 13, CARD_HALF | 14, CARD_HALF | 15)
CARD_VALUES_AT = 108
CARD_ZONE_SIZE = 12             # struct card_zone (mod_options_data's last): its place in the card, magic, version
MAILBOX_OPTIONS = 52            # the app's table of requests (mod_mailbox.h MAILBOX_OPTIONS): options 0 to 51
MAX_VALUES = 15                 # a list of values (two pages): a value's place + 1 fits half a byte
# A wide option, of more than MAX_VALUES values (the damage multipliers): its place + 1 keeps its high four bits in a
# half of the zone's spare byte, after the options' bytes and before the item wheel's slots
ZONE_SPARE_BYTE = 36
WIDE_HALVES = (2 * ZONE_SPARE_BYTE, 2 * ZONE_SPARE_BYTE + 1)    # the wide options' second halves, in OPTION_IDS order
MAX_WIDE_VALUES = 0xFE          # a wide option's place + 1 fits a byte
NO_WIDE = 0xFF                  # struct wide_option's id where no option takes the half
NO_HIDE = 0xFF                  # struct mod_options_data's hide_by: no row is hidden by an option
WIDE_SIZE = 2 * (len(WIDE_HALVES) + len(CARD_WIDE_HALVES))  # struct wide_option: the option's number, its half
PAYLOAD_WORDS = 2               # what a value writes or hands to a hook
VALUE_POOL = 256                # the values of all the options together (mod_options.c MOD_POOL); the first is none
ZONE_FIRST_BYTE = 10            # the options' first byte of the save zone (9: the ratio; the wheel's: 6-7, 37-47)
ZONE_BYTES = 48                 # the zone's size (curated mod_settings.json)
OPTION_SIZE = 4                 # struct mod_option: count, default place, first value in the pool, half byte
HEADER_SIZE = 16
GATE_AT = HEADER_SIZE + MAX_OPTIONS * OPTION_SIZE + VALUE_POOL * (2 + 4 * PAYLOAD_WORDS)   # struct cheats_gate's place
NO_MULTIPLIER = 100             # a weapon class's display multiplier in percent: 100 shows the true attack
CLASS_MULTIPLIERS = 16          # the table's words

# The hooks. (address, the word the game has)
FRAME_CALL, FRAME_UPDATE = 0xAF52E4, 0x644320   # FUN_00af52a0: bl FUN_00644320
BLOOM_FILTER, BLOOM_ORIGINAL = 0x2BC258, 0xE92D4FF0     # FUN_002bc258: push {r4-r11, lr}
FOV_RESET = ((0xBFF440, 0x1D9F0A87), (0xBFF444, 0x0D9F0A87))   # FUN_00bff28c: vldrne s0, [pc, ..]; vldreq s0, [pc, ..]
FOV_OTHER = (0xC06C88, 0xEDDF1A56)                      # FUN_00c06a14: vldr s3, [pc, #0x158]
NET_WAITS = (0x533F40, 0xE3520078)                      # FUN_00533e6c: cmp r2, #120
NET_POLLS = ((0x534B54, 0xE3A0000A), (0x5356DC, 0xE3A0000A))   # FUN_005348a8, FUN_00535480: mov r0, #10
RAW_SITES = ((0x26E390, 0xE59F0020), (0x273368, 0xE59F201C))   # FUN_0026e33c, FUN_0027335c: ldr r0/r2, [pc, ..]
CAMERA_CAP = (0xBFD16C, 0xED9F0A72)                     # FUN_00bfd028: vldr s0, [pc, #0x1c8] (10.0, at 0xBFD33C)
# The camera's distance from the hunter (camera + 0xEB8): its three loads of a literal, each replaced by a jump to its
# stub in CAMERA_DISTANCE_STUBS
CAMERA_DISTANCE = ((0xBFFF78, 0xED9F1A2A),      # FUN_00bfff70: vldr s2, [pc, #0xa8] (490.0, the resting distance)
                   (0xC056DC, 0xEDDF0A09),      # FUN_00c056d4: vldr s1, [pc, #0x24] (630.0, an event's zoom-out)
                   (0xC00AA4, 0xED9F0AAB))      # FUN_00c009ac: vldr s0, [pc, #0x2ac] (300.0, a state of the hunter)
CAMERA_DISTANCE_STUBS = ("mod_camera_rest", "mod_camera_event", "mod_camera_state")
BOX_KIND = (0x9EC870, 0xE5C46002)                       # FUN_009ec82c: strb r6, [r4, #0x2] (the box's kind)
BOX_LINES = (0x9EC8A4, 0xE5C4100A)                      # FUN_009ec82c: strb r1, [r4, #0xa] (the menu's lines)
# The two reads of a weapon's honing (its reference's halfword +0x12, bits 14-15) that give it its glow, each replaced
# by a call of mod_honing_glow
HONING_SITES = ((0xB0B0E0, 0xE1A00720),     # FUN_00b0b0ac: lsr r0, r0, #14 (which glow to load)
                (0xB0A680, 0xE1B00720))     # FUN_00b0a658: lsrs r0, r0, #14 (put it on the weapon's models)
# FUN_00ba24f8 (is the item selector hidden?): `ldr r0, [sp]`, the item bar's place among the touch screen's panels
# (FUN_00ba0ea0's answer: 0 none, 1 to 3 on it); it becomes `bl mod_item_bar_mode`
ITEM_BAR_MODE = (0xBA251C, 0xE59D0000)
CLASS_TABLE = 0xED24A0
CLASS_WORDS = (480, 140, 520, 230, 150, 130, 130, 330, 540, 230, 120, 140, 520, 310, 360, 170)


class ModOptionsError(ValueError):
    """The curated options are not what the code can hold."""


def _words(code: bytes | bytearray, at: int) -> int:
    return struct.unpack_from("<I", code, at - BASE_ADDRESS)[0]


def option_half(number: int) -> int:
    """Option `number`'s half byte: byte (half & 0x7F) // 2 of its zone, its low half for an even half and its high half
    for an odd one, holding the value's place + 1 (0: no choice yet). Below ZONE_OPTIONS the save zone's (20 + n); from
    CARD_FIRST_OPTION the card zone's, with the bit CARD_HALF (CARD_HALF | 16 + n - CARD_FIRST_OPTION). The bit option
    (between them) has none."""
    if 0 <= number < ZONE_OPTIONS:
        return 2 * ZONE_FIRST_BYTE + number
    if is_card_option(number):
        return CARD_HALF | 2 * CARD_FIRST_BYTE + number - CARD_FIRST_OPTION
    raise ValueError(f"option {number} keeps no half byte (the zones' room is 0-{ZONE_OPTIONS - 1} and "
                     f"{CARD_FIRST_OPTION}-{MAX_OPTIONS - 1})")


def is_bit_option(number: int) -> bool:
    """The option keeps one bit of the zone's byte BIT_OPTION_BYTE (bit BIT_OPTION_SHIFT) instead of a half byte."""
    return ZONE_OPTIONS <= number < CARD_FIRST_OPTION


def is_card_option(number: int) -> bool:
    """The option keeps half a byte of the card zone (the slot's own Guild Card) instead of the save zone."""
    return CARD_FIRST_OPTION <= number < MAX_OPTIONS


def value_offset(number: int) -> int:
    """Where option `number`'s value is in mod_options_state (mod_options.c value_slot): values[number], the bit
    option's bit_values, the card zone's card_values."""
    if is_card_option(number):
        return CARD_VALUES_AT + number - CARD_FIRST_OPTION
    if is_bit_option(number):
        return BIT_VALUES_AT + number - ZONE_OPTIONS
    if 0 <= number < ZONE_OPTIONS:
        return number
    raise ValueError(f"option {number} is past the code's room ({MAX_OPTIONS})")


def _wide_halves(keys: Collection[str]) -> dict[str, int]:
    """Each zone's wide options in OPTION_IDS order, with that zone's second halves (WIDE_HALVES, CARD_WIDE_HALVES)."""
    keys = sorted(keys, key=OPTION_IDS.__getitem__)
    first = [key for key in keys if not is_card_option(OPTION_IDS[key])]
    card = [key for key in keys if is_card_option(OPTION_IDS[key])]
    return {**dict(zip(first, WIDE_HALVES)), **dict(zip(card, CARD_WIDE_HALVES))}


def wide_options(path: Path = SETTINGS_FILE) -> dict[str, int]:
    """The options of more than MAX_VALUES values, each with the half that keeps the high four bits of its place + 1:
    the save zone's spare byte (WIDE_HALVES) for an option of the save zone, bytes 6-7 of the card zone
    (CARD_WIDE_HALVES) for one of the card zone, given in OPTION_IDS order within each zone, so that a build with or
    without one keeps the others' halves."""
    return _wide_halves([option["key"] for option in load_options(path) if len(option["values"]) > MAX_VALUES])


def load_options(path: Path = SETTINGS_FILE) -> list[dict]:
    """The curated options: {"key", "name", "help", "title", "values": [{"name", "label", "setting",
    "payload": [u32, u32]}]},
    and "default" for an option of the page only, "edition" for one of an edition's switch only, in the order of the
    file (the title is the name, for a row without one of its own). Refuses an option the code has no number for, a
    repeated one, a list of values that is empty or longer than MAX_WIDE_VALUES, more options longer than MAX_VALUES
    than the zone's spare byte has halves for
    (WIDE_HALVES), more values in all than the pool holds, a value with more than PAYLOAD_WORDS numbers or both kinds
    of them, a default that is not one of its values' settings, and a text that is no menu text. A value's `name` is its
    identity (the key of its saved place in `released/ids.json`); its `label` (the `name` unless the file gives one) is
    the menu text shown for it, so a value can be worded anew without renaming the place a save keeps."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("options")
    entries = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        raise ModOptionsError("mod_settings.json: options must be {\"value\": [options], \"description\": ...}")
    known, seen, options = message_indices(), set(), []
    for entry in entries:
        key = entry.get("key")
        if key not in OPTION_IDS or key in seen:
            raise ModOptionsError(f"mod_settings.json: option {key!r} is unknown or repeated (OPTION_IDS)")
        seen.add(key)
        values = entry.get("values")
        if not isinstance(values, list) or not 1 <= len(values) <= MAX_WIDE_VALUES:
            raise ModOptionsError(f"mod_settings.json: {key} must have 1 to {MAX_WIDE_VALUES} values")
        title = entry.get("title", entry.get("name"))
        labels = (value.get("label", value.get("name")) for value in values)
        for text in (entry.get("name"), entry.get("help"), title, *labels):
            if text not in known:
                raise ModOptionsError(f"mod_settings.json: {key}: no menu text {text!r}")
        if is_bit_option(OPTION_IDS[key]) and len(values) != 2:
            raise ModOptionsError(f"mod_settings.json: {key} keeps one bit of the zone: it has exactly two values")
        option = {"key": key, "name": entry["name"], "help": entry["help"], "title": title,
                  "values": [{"name": value["name"], "label": value.get("label", value["name"]),
                              "setting": value["setting"], "payload": _payload(key, value)}
                             for value in values]}
        if entry.get("hidden_by"):
            if entry["hidden_by"] not in OPTION_IDS:
                raise ModOptionsError(f"mod_settings.json: {key}: hidden_by names no option")
            option["hidden_by"] = entry["hidden_by"]
        if entry.get("hidden_on"):
            if not entry.get("hidden_by") or [value["setting"] for value in values] != [False, True]:
                raise ModOptionsError(f"mod_settings.json: {key}: hidden_on needs hidden_by and the values Off, On")
            option["hidden_on"] = True
        if entry.get("cheat"):
            if "default" not in entry:
                raise ModOptionsError(f"mod_settings.json: {key} is a cheat: it needs a default of its own")
            option["cheat"] = True
        if "default" in entry:
            if not any(_same(value["setting"], entry["default"]) for value in values):
                raise ModOptionsError(f"mod_settings.json: {key}: its default is none of its values' settings")
            if is_bit_option(OPTION_IDS[key]) and not _same(values[0]["setting"], entry["default"]):
                raise ModOptionsError(f"mod_settings.json: {key}: a bit option is Off (its first value) until chosen")
            option["default"] = entry["default"]
        if "edition" in entry:
            option["edition"] = entry["edition"]
        options.append(option)
    if 1 + sum(len(option["values"]) for option in options) > VALUE_POOL:
        raise ModOptionsError(f"mod_settings.json: the options have more values than the pool holds ({VALUE_POOL - 1})")
    wide = [option["key"] for option in options if len(option["values"]) > MAX_VALUES]
    for name, card, halves in (("the zone's spare byte", False, WIDE_HALVES), ("the card zone's bytes 6-7", True,
                                                                                 CARD_WIDE_HALVES)):
        mine = [key for key in wide if is_card_option(OPTION_IDS[key]) == card]
        if len(mine) > len(halves):
            raise ModOptionsError(f"mod_settings.json: {', '.join(mine)} have more than {MAX_VALUES} values; {name} "
                                  f"keeps the high bits of {len(halves)} such options")
    return options


def retired_options(path: Path = SETTINGS_FILE) -> dict[str, dict]:
    """The options Mod Settings no longer has (curated `retired_options`): {key: {"number", "values": [the value names
    in place order]}}. Their numbers stay reserved: no option of OPTION_IDS takes one, the code never reads their half
    byte of the save zone (a character's old choice is only ignored), and the released-ids guard keeps their numbers
    and value places (tools/release/released_ids.py). Refuses a retired option that is live again, a number a live
    option takes or outside the code's room, and a list of values that is empty or repeats one."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("retired_options")
    entries = raw.get("value") if isinstance(raw, dict) else None
    if not isinstance(entries, dict):
        raise ModOptionsError("mod_settings.json: retired_options must be {\"value\": {key: {number, values}}, ...}")
    live = {option["key"] for option in load_options(path)}
    taken = set(OPTION_IDS.values())
    for key, entry in entries.items():
        number, values = entry.get("number"), entry.get("values")
        if key in OPTION_IDS or key in live:
            raise ModOptionsError(f"mod_settings.json: {key} is retired and live (OPTION_IDS or options)")
        if not isinstance(number, int) or not 0 <= number < MAX_OPTIONS or number in taken:
            raise ModOptionsError(f"mod_settings.json: retired {key}: its number {number!r} is outside 0-"
                                  f"{MAX_OPTIONS - 1} or a live option's")
        if not isinstance(values, list) or not values or len(set(values)) != len(values):
            raise ModOptionsError(f"mod_settings.json: retired {key}: its values must be a list of different names")
    numbers = [entry["number"] for entry in entries.values()]
    if len(set(numbers)) != len(numbers):
        raise ModOptionsError("mod_settings.json: two retired options share a number")
    return {key: {"number": entry["number"], "values": list(entry["values"])} for key, entry in entries.items()}


def _same(a: Any, b: Any) -> bool:
    return a == b and type(a) is type(b)


def page_only_options(path: Path = SETTINGS_FILE) -> list[str]:
    """The options of the START menu's page only: a `default` of their own in the curated file, no Settings field and
    no installer choice; every edition's mod has them, but for the cheats (`cheat_options`) and those of an edition's
    switch (`edition`: edition.json's, the Ultimate Move's ultimate_moves) in an edition without it."""
    from core.app.edition import edition
    current = edition()
    return [option["key"] for option in load_options(path) if "default" in option and not option.get("cheat")
            and ("edition" not in option or getattr(current, option["edition"]))]


def cheat_options(path: Path = SETTINGS_FILE) -> list[str]:
    """The rows of the Cheats group (`cheat`: true in the curated file): page-only options that only a mod built with
    `cheats_enabled` has, each off at first."""
    return [option["key"] for option in load_options(path) if option.get("cheat")]


def _payload(key: str, value: dict) -> list[int]:
    if "words" in value and "floats" in value:
        raise ModOptionsError(f"mod_settings.json: {key}: a value has words or floats, not both")
    if "floats" in value:
        words = [struct.unpack("<I", struct.pack("<f", number))[0] for number in value["floats"]]
    else:
        words = [int(number) for number in value.get("words", [])]
    if len(words) > PAYLOAD_WORDS or any(not 0 <= word < 1 << 32 for word in words):
        raise ModOptionsError(f"mod_settings.json: {key}: at most {PAYLOAD_WORDS} numbers of 32 bits per value")
    return words + [0] * (PAYLOAD_WORDS - len(words))


def _setting(settings: Any, key: str) -> Any:
    value = getattr(settings, key)
    return value.value if isinstance(value, Enum) else value


def default_value(option: dict, settings: Any) -> int:
    """The place in the option's values of `settings`' value for it (the installed default), or of its own `default`
    for an option of the page only: the value whose `setting` is it, else for a number the nearest, else the first (the
    game's own)."""
    wanted = option["default"] if "default" in option else _setting(settings, option["key"])
    choices = [value["setting"] for value in option["values"]]
    for place, choice in enumerate(choices):
        if _same(choice, wanted):
            return place
    if isinstance(wanted, int) and not isinstance(wanted, bool):
        numbers = [(abs(choice - wanted), place) for place, choice in enumerate(choices)
                   if isinstance(choice, int) and not isinstance(choice, bool)]
        if numbers:
            return min(numbers)[1]
    return 0


def cheats_retry(path: Path = SETTINGS_FILE) -> int:
    """The frames between two reads of the cheats' flag that got no answer (curated `cheats_gate`, `retry_frames`)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8")).get("cheats_gate")
    frames = raw.get("value", {}).get("retry_frames") if isinstance(raw, dict) else None
    if not isinstance(frames, int) or isinstance(frames, bool) or not 1 <= frames <= 0xFFFF:
        raise ModOptionsError("mod_settings.json: cheats_gate must be {\"value\": {\"retry_frames\": 1 to 65535}}")
    return frames


def _mask(keys: Collection[str]) -> int:
    mask = 0
    for key in keys:
        mask |= 1 << OPTION_IDS[key]
    return mask


def gate_data(gated: Collection[str] = (), path: Path = SETTINGS_FILE, launcher: bool = False,
              module: Collection[str] = ()) -> bytes:
    """struct cheats_gate (mod_options.c), the tail of `mod_options_data`: a bit per option of `gated`, the options that
    are 0 while the launcher's flag has not allowed the cheats, a bit per option of `module` (an Android build's: the
    quality-of-life module's options, 0 while the launcher's options have the module off, LAUNCHER_OFF_QOL), the frames
    between two reads of a launcher's file that got no answer (curated `cheats_gate`) and `launcher` (an Android build:
    the launcher's options file is read too, launcher_frame); all zeros without either (every mod but a 3DS title's and
    an Android build's: no file is read). Refuses `module` without `launcher`, and a `retry` the launcher's wait (a
    byte, launcher_options.h) cannot hold."""
    if module and not launcher:
        raise ModOptionsError("the quality-of-life module's options are turned off by the launcher's options only")
    if not gated and not launcher:
        return bytes(GATE_SIZE)
    retry = cheats_retry(path)
    if launcher and retry > 0xFF:
        raise ModOptionsError(f"mod_settings.json: cheats_gate's retry_frames {retry} is past the launcher's wait "
                              "(255)")
    mask, quality = _mask(gated), _mask(module)
    return struct.pack("<4I2H", mask & 0xFFFFFFFF, mask >> 32, quality & 0xFFFFFFFF, quality >> 32, retry,
                       int(launcher))


def options_data(settings: Any, available: set[str] | frozenset[str] | list[str], path: Path = SETTINGS_FILE,
                 gated: Collection[str] = (), launcher: bool = False, module: Collection[str] = ()) -> bytes:
    """The block `mod_options_data` (struct mod_options_data in mod_options.c): the save zone's place, magic and
    version, the value list's texts for a row and the row in use (its help line is the row's own description), per
    option (MAX_OPTIONS of them, in the order of OPTION_IDS) its count of values (0: the mod does not have it), the
    default place, its first value in the pool and its half byte of the zone (option_half), then the pool: each value's
    name and what it writes (PAYLOAD_WORDS words), the options' values one after another from the second; the first is
    none (no name, zeros), which an option the mod lacks points at; last the Cheats group's gate (gate_data of `gated`,
    options of `available`, `launcher` and `module`, options of `available` too), the wide options' second halves
    (WIDE_HALVES, then CARD_WIDE_HALVES: the option's number and its half, NO_WIDE for a half no option takes) and the
    card zone's place in the own Guild Card, magic and version (struct card_zone, curated card_zone)."""
    from core.interface.mod_settings.mod_settings import load_card_zone, load_zone

    zone, card, known = load_zone(path), load_card_zone(path), message_indices()
    if card["size"] != CARD_BYTES:
        raise ModOptionsError(f"mod_settings.json: card_zone holds {CARD_BYTES} bytes (mod_options.c CARD_BYTES)")
    hiders = {OPTION_IDS[option["hidden_by"]] for option in load_options(path)
              if option.get("hidden_by") and option["key"] in available and option["hidden_by"] in available}
    if len(hiders) > 1:
        raise ModOptionsError(f"mod_settings.json: the rows hidden by options name {len(hiders)} options: one only")
    # the row that reads On while its hider is On (the START row while Seamless Co-op is On; its choice stays saved)
    on = [OPTION_IDS[option["key"]] for option in load_options(path)
          if option.get("hidden_on") and option["key"] in available and option["hidden_by"] in available]
    if len(on) > 1:
        raise ModOptionsError(f"mod_settings.json: {len(on)} rows read On while hidden: one only")
    data = struct.pack("<I4s3H2B", zone["offset"], zone["magic"], zone["version"], known["aspect_row"],
                       known["aspect_marked"], next(iter(hiders), NO_HIDE), next(iter(on), NO_HIDE))
    by_id = {OPTION_IDS[option["key"]]: option for option in load_options(path) if option["key"] in available}
    names, payload = [0], [0] * PAYLOAD_WORDS
    for number in range(MAX_OPTIONS):
        option = by_id.get(number)
        half = NO_HALF if is_bit_option(number) else option_half(number)
        if option is None:
            data += struct.pack("<4B", 0, 0, 0, half)
            continue
        values = option["values"]
        data += struct.pack("<4B", len(values), default_value(option, settings), len(names), half)
        names += [known[value["label"]] for value in values]
        payload += [word for value in values for word in value["payload"]]
    names += [0] * (VALUE_POOL - len(names))
    payload += [0] * (PAYLOAD_WORDS * VALUE_POOL - len(payload))
    data += struct.pack(f"<{VALUE_POOL}H", *names) + struct.pack(f"<{PAYLOAD_WORDS * VALUE_POOL}I", *payload)
    if set(gated) - set(available):
        raise ModOptionsError(f"gated options the mod does not have: {sorted(set(gated) - set(available))}")
    if set(module) - set(available):
        raise ModOptionsError(f"module options the mod does not have: {sorted(set(module) - set(available))}")
    data += gate_data(gated, path, launcher, module)
    wide = wide_options(path)
    for halves in (WIDE_HALVES, CARD_WIDE_HALVES):
        taken = {half: OPTION_IDS[key] for key, half in wide.items()}
        data += b"".join(struct.pack("<2B", taken[half], half) if half in taken else struct.pack("<2B", NO_WIDE, 0)
                         for half in halves)
    data += struct.pack("<I4sHH", card["offset"], card["magic"], card["version"], 0)
    if len(data) != MOD_OPTIONS_DATA_SIZE:
        raise ModOptionsError(f"mod_options_data holds {MOD_OPTIONS_DATA_SIZE} bytes, the options make {len(data)}")
    return data


def raw_table() -> bytes:
    """The block `mod_raw_table`: the weapon classes' multipliers, all 100."""
    data = struct.pack(f"<{CLASS_MULTIPLIERS}I", *[NO_MULTIPLIER] * CLASS_MULTIPLIERS)
    assert len(data) == MOD_RAW_TABLE_SIZE
    return data


def _static_ok(code: bytes, sites: tuple[tuple[int, int], ...]) -> bool:
    return all(_words(code, at) == word for at, word in sites)


def supports_option(code: bytes, key: str) -> bool:
    """`code` has what the option's hooks replace (the update's executable, canonical, not patched yet)."""
    from core.gameplay.fast_gathering.fast_gathering import supports_fast_gathering
    from core.gameplay.hold_a.hold_a import supports_hold_a
    from core.interface.fast_text.fast_text import supports_fast_text
    from core.interface.hud.code_patch import supports_target_switch
    if key == "cheat_no_bloom_dof":
        return _words(code, BLOOM_FILTER) == BLOOM_ORIGINAL
    if key == "cheat_fov":
        return _static_ok(code, (*FOV_RESET, FOV_OTHER))
    if key == "cheat_net_fix":
        return _static_ok(code, (NET_WAITS, *NET_POLLS))
    if key == "cheat_raw_unbloat":
        return _static_ok(code, RAW_SITES) and all(
            _words(code, CLASS_TABLE + 4 * place) == word for place, word in enumerate(CLASS_WORDS))
    if key == "camera_speed":
        return _static_ok(code, (CAMERA_CAP,))
    if key == "camera_distance":
        return _static_ok(code, CAMERA_DISTANCE)
    if key == "box_equipment":
        return _static_ok(code, (BOX_KIND, BOX_LINES))
    if key == "honing_glow":
        return _static_ok(code, HONING_SITES)
    if key == "item_bar_hide":
        return _static_ok(code, (ITEM_BAR_MODE,))
    if key == "trap_remove":
        from core.gameplay.trap_remove.trap_remove import supports_trap_remove
        return supports_trap_remove(code)
    if key == "solo_hp":
        from core.gameplay.difficulty.solo_hp import supports_solo_hp
        return supports_solo_hp(code)
    from core.interface.system_keyboard.system_keyboard import supports_system_keyboard
    from core.gameplay.death_camera_skip.death_camera_skip import supports_death_camera_skip
    from core.gameplay.modern_camera.modern_camera import supports_modern_camera
    from core.gameplay.intro_skip.intro_skip import supports_intro_skip
    from core.interface.damage_numbers.damage_numbers import OPTIONS, supports_damage_numbers
    if key in OPTIONS:
        return supports_damage_numbers(code)
    cheat = _cheat_supports().get(key)
    if cheat is not None:
        return cheat(code)
    if key == "smithy_view":
        from core.interface.weapon_tree.weapon_tree import supports_weapon_tree
        return supports_weapon_tree(code)
    if key in ("horn_songs", "horn_songs_colour"):
        from core.interface.horn_songs.horn_songs import supports_horn_songs
        return supports_horn_songs(code)
    if key == "layered_looks":
        from core.equipment.layered.layered_equipment import supports_layered_equipment
        return supports_layered_equipment(code)
    if key == "world_sharpness":
        from core.interface.world_sharpness.world_sharpness import supports_world_sharpness
        return supports_world_sharpness(code)
    if key in ("upgrade_stars", "rare_rewards", "upgrade_stars_colour"):
        from core.interface.item_marks.item_marks import supports_item_marks
        return supports_item_marks(code)
    if key == "autotarget":
        from core.interface.autotarget.autotarget import supports_autotarget
        return supports_autotarget(code)
    if key == "supply_no_delay":
        from core.gameplay.supply_box.supply_box import supports_supply_no_delay
        return supports_supply_no_delay(code)
    if key == "select_kick":
        from core.gameplay.select_kick.select_kick import supports_select_kick
        return supports_select_kick(code)
    if key == "urgent_coop":
        from core.gameplay.urgent_coop.urgent_coop import supports_urgent_coop
        return supports_urgent_coop(code)
    if key == "seamless_coop":
        from core.gameplay.seamless_coop.seamless_coop import supports_seamless_coop
        return supports_seamless_coop(code)
    if key == "caravan_quests":
        from core.gameplay.caravan_hall.caravan_hall import supports_caravan_hall
        return supports_caravan_hall(code)
    if key == "ultimate_move":         # the full mod's only (its row's `edition`): Heavenfall Beta carries no
        from core.gameplay.ultimate.ultimate import supports_ultimate     # gameplay/ultimate/
        return supports_ultimate(code)
    if key == "scene_skip":
        from core.gameplay.scene_skip.scene_skip import supports_scene_skip
        return supports_scene_skip(code)
    checks = {"touchless_target": supports_target_switch, "hold_a": supports_hold_a, "fast_text": supports_fast_text,
              "fast_gathering": supports_fast_gathering, "system_keyboard": supports_system_keyboard,
              "skip_death_camera": supports_death_camera_skip, "modern_camera": supports_modern_camera,
              "modern_camera_speed": supports_modern_camera,
              "skip_monster_intro": supports_intro_skip}
    return checks[key](code) if key in checks else True


def _cheat_supports() -> dict[str, Any]:
    """The check of each cheat's hooks (core/cheats/), by the option key of its row. The modules import this one for
    the number of rows, so they are loaded when asked for."""
    from core.cheats.action_cancel.action_cancel import FLEX_OPTION, WHETSTONE_OPTION, supports_action_cancel
    from core.cheats.aspect_ratio import CHEAT_ROW as ASPECT_ROW, supports_aspect_ratio
    from core.cheats.damage_multipliers.damage_multipliers import (
        CHEATS as DAMAGE_MULTIPLIERS, supports_damage_multipliers,
    )
    from core.cheats.eat_fast.eat_fast import CHEATS as EAT_FAST, supports_eat_fast
    from core.cheats.guard_point.guard_point import CHEATS as GUARD_POINT, supports_guard_point
    from core.cheats.instant_gather.instant_gather import CHEATS as INSTANT_GATHER, supports_instant_gather
    from core.cheats.map_skills.map_skills import CHEATS as MAP_SKILLS, supports_map_skills
    from core.cheats.quest_timers.quest_timers import CHEATS as QUEST_TIMERS, supports_quest_timers
    from core.cheats.quest_rotation.quest_rotation import CHEATS as QUEST_ROTATION, supports_quest_rotation
    from core.cheats.send_all_box.send_all_box import CHEATS as SEND_ALL_BOX, supports_send_all_box
    from core.cheats.smithy_skip.smithy_skip import CHEATS as SMITHY_SKIP, supports_smithy_skip
    from core.cheats.spirit_gauge.spirit_gauge import CHEATS as SPIRIT_GAUGE, supports_spirit_gauge
    return {**dict.fromkeys((FLEX_OPTION, WHETSTONE_OPTION), supports_action_cancel),
            **dict.fromkeys(MAP_SKILLS, supports_map_skills), **dict.fromkeys(QUEST_TIMERS, supports_quest_timers),
            **dict.fromkeys(DAMAGE_MULTIPLIERS, supports_damage_multipliers),
            **dict.fromkeys(GUARD_POINT, supports_guard_point), **dict.fromkeys(SPIRIT_GAUGE, supports_spirit_gauge),
            **dict.fromkeys(QUEST_ROTATION, supports_quest_rotation),
            **dict.fromkeys(SMITHY_SKIP, supports_smithy_skip),
            **dict.fromkeys(INSTANT_GATHER, supports_instant_gather),
            **dict.fromkeys(EAT_FAST, supports_eat_fast),
            **dict.fromkeys(SEND_ALL_BOX, lambda code: supports_send_all_box(code)),
            ASPECT_ROW: lambda code: supports_aspect_ratio(code, menu=False)}


def supports_mod_options(code: bytes) -> bool:
    """The application's update calls the timing update where the update's executable has the call, and the START
    menu has the words the page replaces."""
    from core.interface.mod_settings.mod_settings import supports_mod_settings
    return bl_target(code, FRAME_CALL) == FRAME_UPDATE and supports_mod_settings(code)


def available_options(code: bytes, settings: Any, console: bool = False, cheats_gate: bool = False,
                      built_in: Collection[str] | None = None) -> list[str]:
    """The options the player's game can change during play, in the order of OPTION_IDS: the edition's
    (gui_presets.json, `in_game`) and the page's own (page_only_options), the ones a 3DS can use when `console`, those
    of a feature the run has (FEATURE_ROWS) and those whose hooks the executable has, but those the edition builds in
    with no row (`built_in`, default gui_presets.json's: built_in_options). The Cheats group's only with the
    settings' `cheats_enabled`, or with `cheats_gate` (a 3DS title: the group always there, behind the launcher's flag,
    patch_mod_options)."""
    from core.app.presets import built_in_fields, in_game_fields
    from core.app.settings import EMULATOR_ONLY
    left_out = set(built_in_fields() if built_in is None else built_in)
    with_cheats = cheats_gate or getattr(settings, "cheats_enabled", False)
    cheats = cheat_options() if with_cheats else []     # the Cheats group: only with them
    wanted = [key for key in (*in_game_fields(), *page_only_options(), *cheats)
              if not (console and key in EMULATOR_ONLY) and key not in left_out
              and (key not in FEATURE_ROWS or getattr(settings, FEATURE_ROWS[key]))]
    return sorted((key for key in wanted if supports_option(code, key)), key=OPTION_IDS.__getitem__)


def built_in_options(code: bytes) -> list[str]:
    """The options of the page that the edition builds in, always on and with no row (gui_presets.json `built_in`),
    whose hooks the executable has: patch_mod_options' `built_in`."""
    from core.app.presets import built_in_fields
    return [key for key in built_in_fields() if supports_option(code, key)]


def page_gates(available: Collection[str], wheel: bool = False, cheats_gate: bool = False, launcher: bool = False,
               module: Collection[str] = ()) -> tuple[list[str], list[str], dict[str, int] | None]:
    """What patch_mod_options' page leaves out until something allows it, for its `available`, `wheel`, `cheats_gate`,
    `launcher` and `module`: (the gated cheats of `available`, the quality-of-life module's options of `available`
    (an Android build's), load_settings' `launcher_rows`: None without `launcher`). The app's rows (app_rows.py) take
    the same."""
    gated = [key for key in available if key in cheat_options()] if cheats_gate else []
    quality = [key for key in available if key in set(module)] if launcher else []
    rows = {**LAUNCHER_ROWS, **dict.fromkeys(quality, LAUNCHER_OFF_QOL),
            **({WHEEL_ROW: LAUNCHER_OFF_QOL} if wheel and module else {})} if launcher else None
    return gated, quality, rows


def patch_mod_options(code: bytes, settings: Any, available: list[str], layout: Layout | None = None,
                      aspect: bool = False, wheel: bool = False, cheats_gate: bool = False,
                      launcher: bool = False, module: Collection[str] = (),
                      hud: Collection[str] = (), built_in: Collection[str] = (),
                      ultimate_sounds: bool = False) -> bytes:
    """`code` (the update's executable) with the START menu's page for `available` options, each frame's read of them,
    and the hooks of those that need one. The Settings field of an option is its installed default. `built_in`
    (built_in_options): options the edition builds in with no row, whose hooks go straight to their blocks. `aspect`:
    the aspect ratio's switch is on, so its row is in the page; `wheel`: the mod has the item wheel, so its Radial Menu
    row is (interface/radial_menu/radial_menu.py patches the wheel and its screens' data); `hud`: the elements of
    HUD Layout's list (interface/hud_elements/hud_elements.py patch_hud_elements, after this one, gives them their
    data and hooks). `ultimate_sounds` (the full mod's): the run carries the Ultimate Move's two sounds into the
    hunter's sound file (gameplay/ultimate/sounds.py), so the move plays them. With the box's option a
    run also gives every town area Change Appearance's layout (box_appearance.py: the lobby's ARC and, after the
    single-screen mode's patches, the stage lists).
    `cheats_gate` (a 3DS title): the Cheats group's rows of `available` and
    their hooks are there, but the page leaves the group out and their options are 0 until the launcher's flag file
    allows them, which the game reads once a launch (save/launcher_files.c launcher_cheats_flag: the run must also
    patch_launcher_files). Without it a mod is exactly as before: the group shows
    and acts when `available` has its rows.
    `launcher` (an Android build): the game also reads
    the launcher's options file once a launch (save/launcher_files.c launcher_options_read: the run must also
    patch_launcher_files) into the variable LAUNCHER_OPTIONS, which the features it can turn off read when
    their own patch was given `launcher` too (music/jukebox/patch.py), and the page leaves out the rows of
    LAUNCHER_ROWS while their feature is off. `module` (with `launcher`): the quality-of-life module's options (the
    Beta's gui_presets.json install.modules), whose rows the page leaves out, and the Radial Menu's (WHEEL_ROW) with
    `wheel`, and whose values are 0, the game's own, while the launcher's options have the module off
    (LAUNCHER_OFF_QOL); those `available` lacks are skipped. With `launcher` the game also keeps the mailbox MAILBOX,
    which the app's Mod Settings read and write (mod_mailbox.h; app_rows.py writes the rows file that names it).
    Refuses an executable where a site is not the game's word."""
    from core.interface.mod_settings.mod_settings import load_settings, patch_mod_settings
    if not supports_mod_options(code):
        raise CodeSpaceError("the options' sites are not the update's words: already patched or another game")
    layout = layout or load_layout()
    gated, quality, rows = page_gates(available, wheel, cheats_gate, launcher, module)
    table = load_settings(available=available, aspect=aspect, wheel=wheel, gated=gated, launcher_rows=rows, hud=hud)
    out = bytearray(patch_mod_settings(code, layout, table, bool(getattr(settings, "single_screen", False))))
    layout.place(out, STUB)
    layout.place(out, DATA, options_data(settings, available, gated=gated, launcher=launcher, module=quality))
    if gated:
        layout.reserve(out, CHEATS_ALLOWED)
    if launcher:
        layout.reserve(out, LAUNCHER_OPTIONS, MAILBOX, HUD_VIEW, HUD_REQUEST)
    layout.place(out, RAW_TABLE, raw_table())
    layout.hook(out, FRAME_CALL, STUB, calls=FRAME_UPDATE)
    word = lambda value: value.to_bytes(4, "little")  # noqa: E731
    at = lambda label: layout.symbol(STUB, label)  # noqa: E731
    if "cheat_no_bloom_dof" in available:
        layout.hook(out, BLOOM_FILTER, at("mod_bloom"), original=word(BLOOM_ORIGINAL), link=False)
    if "cheat_fov" in available:
        layout.hook(out, FOV_RESET[0][0], at("mod_fov_reset"), original=word(FOV_RESET[0][1]), link=False)
        layout.hook(out, FOV_OTHER[0], at("mod_fov_other"), original=word(FOV_OTHER[1]), link=False)
    if "cheat_net_fix" in available:
        layout.hook(out, NET_WAITS[0], at("mod_net_waits"), original=word(NET_WAITS[1]), link=False)
        for (site, original), label in zip(NET_POLLS, ("mod_net_polls_a", "mod_net_polls_b")):
            layout.hook(out, site, at(label), original=word(original), link=False)
    if "cheat_raw_unbloat" in available:
        for (site, original), label in zip(RAW_SITES, ("mod_raw_a", "mod_raw_b")):
            layout.hook(out, site, at(label), original=word(original), link=False)
    if "camera_speed" in available:
        layout.hook(out, CAMERA_CAP[0], at("mod_camera_cap"), original=word(CAMERA_CAP[1]), link=False)
    if "camera_distance" in available:
        for (site, original), label in zip(CAMERA_DISTANCE, CAMERA_DISTANCE_STUBS):
            layout.hook(out, site, at(label), original=word(original), link=False)
    if "box_equipment" in available:
        layout.hook(out, BOX_KIND[0], at("mod_box_kind"), original=word(BOX_KIND[1]))
        layout.hook(out, BOX_LINES[0], at("mod_box_lines"), original=word(BOX_LINES[1]), link=False)
    if "honing_glow" in available:
        for site, original in HONING_SITES:
            layout.hook(out, site, at("mod_honing_glow"), original=word(original))
    if "item_bar_hide" in available:
        layout.hook(out, ITEM_BAR_MODE[0], at("mod_item_bar_mode"), original=word(ITEM_BAR_MODE[1]))
    if "supply_no_delay" in available:
        from core.gameplay.supply_box.supply_box import patch_supply_no_delay
        out = bytearray(patch_supply_no_delay(bytes(out), layout))
    if "urgent_coop" in available:
        from core.gameplay.urgent_coop.urgent_coop import patch_urgent_coop
        out = bytearray(patch_urgent_coop(bytes(out), layout))
    if "seamless_coop" in available:
        from core.gameplay.seamless_coop.seamless_coop import patch_seamless_coop
        out = bytearray(patch_seamless_coop(bytes(out), layout, OPTION_IDS["seamless_coop"]))
    if "ultimate_move" in available:
        from core.gameplay.ultimate.ultimate import patch_ultimate
        out = bytearray(patch_ultimate(bytes(out), OPTION_IDS["ultimate_move"], layout, sounds=ultimate_sounds))
    from core.gameplay.fast_gathering.fast_gathering import patch_fast_gathering
    from core.gameplay.hold_a.hold_a import patch_hold_a
    from core.interface.fast_text.fast_text import patch_fast_text
    from core.interface.system_keyboard.system_keyboard import patch_system_keyboard
    from core.gameplay.death_camera_skip.death_camera_skip import patch_death_camera_skip
    from core.gameplay.modern_camera.modern_camera import patch_modern_camera
    from core.gameplay.intro_skip.intro_skip import patch_intro_skip
    from core.interface.autotarget.autotarget import patch_autotarget
    # (Autotarget after the modern camera: it makes the modern camera's call of the quest camera)
    for key, patch in (("hold_a", patch_hold_a), ("fast_text", patch_fast_text),
                       ("fast_gathering", patch_fast_gathering), ("system_keyboard", patch_system_keyboard),
                       ("skip_death_camera", patch_death_camera_skip), ("modern_camera", patch_modern_camera),
                       ("autotarget", patch_autotarget), ("skip_monster_intro", patch_intro_skip)):
        if key in available:
            out = bytearray(patch(bytes(out), layout, gated=True))
    if "trap_remove" in available or "trap_remove" in built_in:     # a cheat row, or built in with no gate
        from core.gameplay.trap_remove.trap_remove import patch_trap_remove
        out = bytearray(patch_trap_remove(bytes(out), layout, gated="trap_remove" in available))
    if "scene_skip" in available:   # the installer's switch and a row of the page: none of its bytes without them
        from core.gameplay.scene_skip.scene_skip import patch_scene_skip
        out = bytearray(patch_scene_skip(bytes(out), OPTION_IDS["scene_skip"], layout, launcher=launcher))
    if "solo_hp" in available:      # a row of the page, no cheat: not behind Enable cheats or the launcher's flag
        from core.gameplay.difficulty.solo_hp import patch_solo_hp
        out = bytearray(patch_solo_hp(bytes(out), {"solo_hp": OPTION_IDS["solo_hp"]}, layout))
    return patch_cheats_options(bytes(out), available, layout)


def patch_cheats_options(code: bytes, available: list[str], layout: Layout) -> bytes:
    """`code` with the hooks of the Cheats group's rows in `available` (a mod without `cheats_enabled` has none of them
    there) and of Quality of Life's Skip Forging Scene (Zarios' code, kept in core/cheats/): each reads its row's number
    in OPTION_IDS (core/cheats/gates.py). The extra aspect ratio's row has no hook here: the aspect ratio's code reads
    it (cheats/aspect_ratio.py CHEAT_ROW). Send All to Box comes after Hold A (patch_mod_options' quality-of-life rows,
    before this): its two calls are the ones Hold A's hooks take, which its stubs then call."""
    from core.cheats.action_cancel.action_cancel import FLEX_OPTION, NO_OPTION, WHETSTONE_OPTION, patch_action_cancel
    from core.cheats.damage_multipliers.damage_multipliers import patch_damage_multipliers
    from core.cheats.eat_fast.eat_fast import patch_eat_fast
    from core.cheats.guard_point.guard_point import patch_guard_point
    from core.cheats.instant_gather.instant_gather import patch_instant_gather
    from core.cheats.map_skills.map_skills import patch_map_skills
    from core.cheats.quest_timers.quest_timers import patch_quest_timers
    from core.cheats.quest_rotation.quest_rotation import patch_quest_rotation
    from core.cheats.send_all_box.send_all_box import patch_send_all_box
    from core.cheats.smithy_skip.smithy_skip import patch_smithy_skip
    from core.cheats.spirit_gauge.spirit_gauge import patch_spirit_gauge
    chosen = {key: OPTION_IDS[key] for key in available if key in OPTION_IDS}
    out = patch_map_skills(patch_quest_timers(code, chosen, layout), chosen, layout)
    out = patch_guard_point(patch_damage_multipliers(out, chosen, layout), chosen, layout)
    out = patch_quest_rotation(patch_spirit_gauge(out, chosen, layout), chosen, layout)
    out = patch_smithy_skip(out, chosen, layout)
    out = patch_send_all_box(patch_instant_gather(out, chosen, layout), chosen, layout)
    out = patch_eat_fast(out, chosen, layout)
    if FLEX_OPTION in chosen or WHETSTONE_OPTION in chosen:
        out = patch_action_cancel(out, layout, (chosen.get(FLEX_OPTION, NO_OPTION),
                                                chosen.get(WHETSTONE_OPTION, NO_OPTION)))
    return out


__all__ = ["BIT_OPTION_BYTE", "BIT_OPTION_SHIFT", "CARD_FIRST_OPTION", "MAILBOX_OPTIONS", "OPTION_IDS",
           "ZONE_OPTIONS",
           "available_options", "built_in_options", "cheat_options", "cheats_retry", "default_value",
           "gate_data",
           "is_bit_option", "is_card_option", "load_options", "option_half", "options_data", "page_only_options",
           "patch_cheats_options", "patch_mod_options", "raw_table", "retired_options", "supports_mod_options",
           "supports_option",
           "value_offset"]
