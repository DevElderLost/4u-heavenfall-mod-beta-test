/* The options a player changes during play (interface/mod_settings/mod_options.py): where each lives, what it does each
frame, and what the hooks of
 * mod_options_stub.s read.
 *
 * Each option has a value: a place in its list of values. It is half a byte of the character's save zone (0: no choice
 * yet, else the place + 1; option n in half 20 + n: byte 10 + n / 2, the high half for an odd n; an option of more than
 * 15 values keeps the high four bits in a half of the spare byte 36, mod_options_data.wide), which counts only
 * with the magic and the mod's version (an older zone holds no choice: nothing is carried over from an older save);
 * from CARD_FIRST on, half a byte of the card zone in the slot's own Guild Card (card_zone: its half 16 + n - CARD_FIRST,
 * which counts only with its magic, its version and its check),
 * and without a choice, a save, or on the title screen, the default the mod was installed with
 * (mod_options_data, from the curated gui_defaults.json). mod_frame, which the application's update calls first of all
 * each frame (FUN_00af52a0's call of FUN_00644320), reads every option into mod_options_state.values, where the hooks
 * of the game's functions find them, and does what only a write can do:
 *   - 3D, the frame rate and the camera's field of view are values the game rewrites, so they are written into the
 *     game's objects every frame (the draw object's display mode word, the main object's frame rate, the camera's
 *     field of view). The game's own value is kept the first time the option writes and put back when its value is
 *     "game's own" again;
 *   - the online waits, the camera's literals, the cap of the camera's turn, an item box menu's lines and the true
 *     attack's table are read by the hooks from the variable.
 * The values the writes use are in the option's payload, two words per value.
 *
 * A 3DS title's Cheats group is gated (struct cheats_gate): its options are 0 in the variable, whatever the character
 * chose, until the launcher's flag file has allowed them (cheats_frame), and mod_settings.c leaves its row out of the
 * page until then. Every reader of an option (mod_option_value, the variable's bytes, the payload) sees that 0.
 *
 * An Android build also reads the launcher's options (struct cheats_gate's `launcher`; launcher_frame): what the app's
 * file turns off, into the variable launcher_options, which the features it can turn off read (launcher_options.h);
 * here the quality-of-life module's options (struct cheats_gate's `module`) and the intro skip (mod_new_game). It also
 * shares a mailbox with the app (mod_mailbox.h; mailbox_frame): a copy of the character's save zone each frame, and the
 * app's requests, which it applies once to each character.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM, a unit of the block mod_settings_code, linked with
 * mod_settings.ld); the game's variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef int s32;

#include "../../game/executable/save_layout.h"     /* SAVE_DATA: where the save object's data starts */
#include "launcher_options.h"
#include "mod_mailbox.h"
#include "../radial_menu/radial_choices.h"

#define MOD_OPTIONS 64        /* mod_options.py MAX_OPTIONS (the Cheats gate's two words hold a bit for each) */
#define ZONE_OPTIONS 52         /* mod_options.py ZONE_OPTIONS: the options that keep half a byte of the zone; the next
                                   ones are bit options, whose value is in mod_options_state.bit_values */
#define BIT_BYTE 7              /* mod_options.py BIT_OPTION_BYTE, BIT_OPTION_SHIFT: the bit option's place, the item wheel's
                                   flags byte's high bit (the wheel keeps bits 0-6); 0 no choice or Off, 1 On */
#define BIT_SHIFT 7
#define MOD_POOL 256            /* mod_options.py VALUE_POOL: the values of all the options; the first is none */
#define MOD_WIDE 6              /* mod_options.py WIDE_HALVES, CARD_WIDE_HALVES: the halves of the zone's spare byte,
                                   then the card zone's bytes 6-7 */
#define NO_WIDE 0xFF            /* mod_options.py NO_WIDE */
#define ZONE_WORDS 12           /* the save zone's size in words (curated mod_settings.json) */
#define ZONE_VERSION 4          /* its u16 */
/* The card zone (mod_options.py CARD_*; curated mod_settings.json card_zone): CARD_BYTES bytes in the own Guild Card of
   the slot in play, the options from CARD_FIRST on */
#define CARD_FIRST 53           /* the card zone's first option; the bit options are ZONE_OPTIONS to CARD_FIRST - 1 */
#define CARD_HALF 0x80          /* a struct mod_option's half in the card zone (its low seven bits the half there) */
#define CARD_BYTES 64
#define CARD_VERSION 4          /* its version, a byte */
#define CARD_CHECK 5            /* the byte that makes the zone's bytes add up to 0 */
#define CARD_SLOTS 3            /* the own cards: one a hunter slot, CARD_SIZE apart from SAVE_OWN_CARDS */
#define CARD_SIZE 0x1200
#define LOADED_SLOT 0xA4        /* the game control's s8: the slot in play, 0-2 (music/jukebox/jukebox_save.c) */

/* mod_options.py OPTION_IDS (a number the list skips is an option this code does not have: 27 is Layered Gear's;
   28 on is the Cheats group, whose own code reads its ids from its data block) */
enum {
    OPT_3D, OPT_BLOOM, OPT_FPS, OPT_FOV, OPT_NET, OPT_RAW, OPT_LOCK, OPT_HOLD_A, OPT_FAST_TEXT,
    OPT_SMITHY_SKIP,                /* read by cheats/smithy_skip/smithy_skip.c through mod_option_value, and in
                                       mod_options_state by the weapon tree and Layered Gear's purchases */
    OPT_CAMERA = 10, OPT_BOX, OPT_KEYBOARD, OPT_DEATH_CAMERA, OPT_DAMAGE_NUMBERS, OPT_DAMAGE_OTHER, OPT_DAMAGE_STYLE,
    OPT_DAMAGE_SIZE, OPT_DAMAGE_DURATION, OPT_MODERN_CAMERA, OPT_HORN_SONGS, OPT_INTRO_SKIP,
    OPT_CAMERA_MAX,                 /* 23: Modern Camera's Acceleration, retired: never read, never reused (retired_options) */
    OPT_HORN_COLOUR = 24, OPT_DISTANCE, OPT_SMITHY_VIEW,
    OPT_LAYERED_LOOKS,
    OPT_FAST_GATHERING = 28, OPT_FLEX, OPT_WHETSTONE, OPT_QUEST_END, OPT_REWARDS, OPT_CAPTURE_GURU, OPT_AUTOTRACKER,
    OPT_WORLD_SHARPNESS = 35, OPT_UPGRADE_STARS, OPT_RARE_REWARDS, OPT_STARS_COLOUR, OPT_HONING_GLOW,
    OPT_TOWN_MAP, OPT_ASPECT_CHEAT, OPT_DAMAGE_DEALT, OPT_DAMAGE_TAKEN, OPT_CB_GUARD_POINT, OPT_TRAP_REMOVE,
    OPT_AUTOTARGET = 46,
    OPT_SUPPLY_NO_DELAY = 47,       /* read by mod_options_stub.s mod_supply_wait */
    OPT_ITEM_BAR_HIDE = 48,         /* read by mod_options_stub.s mod_item_bar_mode */
    OPT_LS_SPIRIT_GAUGE = 49,
    OPT_SELECT_KICK = 50,           /* read by gameplay/select_kick/select_kick.c from its own byte */
    OPT_QUEST_ROTATION = 51,
    OPT_SOLO_HP = 52,               /* a bit option (Solo HP (beta)); read by gameplay/difficulty/difficulty.c through mod_option_value */
    OPT_INSTANT_GATHER = 53,        /* the card zone's: read by cheats/instant_gather/ through mod_option_value */
    OPT_SEND_ALL_BOX = 54,          /* read by cheats/send_all_box/ through mod_option_value */
    OPT_URGENT_COOP = 55,           /* read by mod_options_stub.s gate_urgent_coop (card_values[2]) */
    OPT_ULTIMATE_MOVE = 56,         /* read by gameplay/ultimate/ultimate.c through mod_option_value */
    OPT_CARAVAN_QUESTS = 57,        /* the card zone's: read by gameplay/caravan_hall/ through mod_option_value */
    OPT_SCENE_SKIP = 58,            /* read by gameplay/scene_skip/scene_skip.c through mod_option_value */
    OPT_EAT_FAST = 59,              /* read by cheats/eat_fast/ through mod_option_value and mod_option_payload */
    OPT_SEAMLESS_COOP = 60,         /* the card zone's: read by gameplay/seamless_coop/ through mod_option_value */
    OPT_MAP_ALWAYS_ON = 61          /* the card zone's: read by cheats/map_skills/ through mod_option_value */
};
#define LOCK_ON_YES 1               /* Lock-On's values: 0 No, 1 Yes (L + D-pad up, the face, the hint), 2 Icon Only */

#define SLOT_3D 0               /* mod_options_state.saved: the game's word an option overwrites */
#define SLOT_FPS 1
#define SLOT_FOV 2

#define DISPLAY_MODE 0x6BA8     /* MtGX's draw object: the display mode word */
#define FRAME_RATE 0x30         /* the main object: the frame rate the limiter aims at */
#define LIMITER_BASE 0x2C       /* the main object: the limiter's 60.0 (frames a second at rate 1), a float */
#define FIELD_OF_VIEW 0xED0     /* sCamera: the camera's field of view */

struct mod_option {             /* mod_options.py options_data */
    u8 count;                   /* its values; 0: the mod does not have the option */
    u8 default_value;           /* the place the mod was installed with */
    u8 first;                   /* its first value in the pool (0, the none value, without the option) */
    u8 half;                    /* its half byte of the save zone: byte half / 2, the high half when odd; NO_HALF for a
                                   bit option; with CARD_HALF, the card zone's half (half & ~CARD_HALF) */
};
#define NO_HALF 0xFF            /* mod_options.py NO_HALF */

/* The Cheats group's gate (mod_options.py cheats_gate): a 3DS title has the
 * group's rows and hooks, but they show and act only once the launcher's flag file allows them. All zeros in every
 * other mod: no option is gated and the flag is never read. `launcher` (an Android build's): the launcher's options
 * file is read too (launcher_frame), with the same `retry`, and `module` names the options of the quality-of-life
 * module, 0 while the launcher's options have it off (LAUNCHER_OFF_QOL; their rows are off the page then). */
struct cheats_gate {
    u32 options[2];             /* bit n % 32 of word n / 32: option n at its default while the cheats are not allowed */
    u32 module[2];              /* bit n % 32 of word n / 32: option n is 0 while the launcher has the module off */
    u16 retry;                  /* the frames between two reads of the flag that got no answer */
    u16 launcher;               /* 1: the launcher's options are read into launcher_options; 0: never */
};

/* An option of more than 15 values (mod_options.py wide_options): its place + 1 keeps its high four bits in a half of
 * the zone's spare byte */
struct wide_option {
    u8 id;                      /* the option's number; NO_WIDE: no option takes the half */
    u8 half;                    /* the half: byte half / 2, the high half when odd */
};

/* The card zone's place (mod_options.py options_data, curated card_zone) */
struct card_zone {
    u32 at;                     /* in the own Guild Card */
    u32 magic;                  /* what marks it the mod's */
    u16 version;                /* a byte of the zone: an older one holds no choice */
    u16 pad;
};

struct mod_options_data {
    u32 zone_at;                /* the save zone in the save data */
    u32 magic;                  /* what marks it written */
    u16 version;                /* the zone's: an older one holds no choice */
    u16 row, marked;            /* the value list's texts: a row, the row in use (its description is the row's) */
    u8 hide_by;                 /* the option whose On takes off the page the rows with ENTRY_HIDDEN (NO_HIDE: none) */
    u8 hidden_on;               /* the option that reads On while hide_by is On (curated hidden_on: the START row while
                                   Seamless Co-op is On; its choice stays in the zone); NO_HIDE: none */
    struct mod_option options[MOD_OPTIONS];
    u16 names[MOD_POOL];        /* the pool: the message of each value's name */
    u32 payload[MOD_POOL][2];   /* and what each value writes or hands to a hook */
    struct cheats_gate gate;
    struct wide_option wide[MOD_WIDE];
    struct card_zone card;      /* last: the fields before it stay where they were */
};

_Static_assert(sizeof(struct mod_options_data) == 16 + MOD_OPTIONS * 4 + MOD_POOL * 10 + 20 + MOD_WIDE * 2 + 12,
               "blocks.py MOD_OPTIONS_DATA_SIZE");

struct cheats_allowed {         /* blocks.py: the variable cheats_allowed (a title with the gate reserves it) */
    u8 allowed;                 /* 1: the flag file allows the cheats */
    u8 answered;                /* 1: the answer is final; 0: the flag is read again once `wait` is 0 */
    u16 wait;                   /* the frames until the next read */
    s32 io;                     /* the last read's result (launcher_files.c launcher_cheats_flag), for a save state's
                                   reader */
    u32 reads;                  /* the reads so far */
};

_Static_assert(sizeof(struct cheats_allowed) == 12, "blocks.py CHEATS_ALLOWED_SIZE");

struct mod_options_state {      /* mod_options_stub.s has the offsets */
    u8 values[ZONE_OPTIONS];    /* 0: the value of each option of half a byte this frame (a bit option's: bit_values) */
    u16 net_waits;              /* 52: the online waits (frames, polls; mod_options.py NET_LIMIT) */
    u16 net_polls;              /* 54 */
    u32 fov_one;                /* 56: the camera's literal in the reset case with the flags "not equal", and the other */
    u32 fov_other;              /* 60: and in the case "equal" */
    u32 raw_base;               /* 64: the weapon classes' table the menus read */
    u32 saved[3];               /* 68: the game's words (SLOT_*) */
    u32 camera_cap;             /* 80: the cap of how long a camera turn has been held (FUN_00bfd028; a float) */
    u8 hide_face;               /* 84: the mod has the lock-on and it is off: no target face (hud/target_face.c, face_show.s) */
    u8 hide_hint;               /* 85: the mod has the lock-on and it is not Yes (off, or Icon Only): no D-pad hint */
    u8 hide_pad[2];             /* 86 */
    u8 box_lines;               /* 88: a menu's count of lines at a box away from home without Change Appearance's
                                       layout (FUN_009ec82c, mod_box_count); 0: the game's */
    u8 box_away;                /* 89: the box being opened is not the house's (mod_box_kind keeps the game's box) */
    u8 live;                    /* 90: bit n set while the option writes into slot n */
    u8 pad_91;                  /* 91: unused (it counted the frames for the camera's aim, which turns by the stick's
                                   speed alone now); the fields after it keep their offsets, hooks read them */
    u32 camera_rest;            /* 92: the camera's resting distance (FUN_00bfff70; a float, 0 the game's 490) */
    u32 camera_event;           /* 96: an event's zoom-out (FUN_00c056d4; 0 the game's 630) */
    u32 camera_state;           /* 100: the distance in a state of the hunter (FUN_00c009ac; 0 the game's 300) */
    u8 bit_values[4];           /* 104: the value of each bit option (option ZONE_OPTIONS + n), after the fields the
                                   hooks read by offset, which stay where they were */
    u8 card_values[MOD_OPTIONS - CARD_FIRST];   /* 108: the value of each card zone option (option CARD_FIRST + n) */
};

_Static_assert(__builtin_offsetof(struct mod_options_state, values) == 0, "equipment/layered/layered_switch.c reads values[]");
_Static_assert(__builtin_offsetof(struct mod_options_state, net_waits) == 52, "mod_options_stub.s NET_WAITS");
_Static_assert(__builtin_offsetof(struct mod_options_state, net_polls) == 54, "mod_options_stub.s NET_POLLS");
_Static_assert(__builtin_offsetof(struct mod_options_state, fov_one) == 56, "mod_options_stub.s FOV_ONE");
_Static_assert(__builtin_offsetof(struct mod_options_state, fov_other) == 60, "mod_options_stub.s FOV_OTHER");
_Static_assert(__builtin_offsetof(struct mod_options_state, raw_base) == 64, "mod_options_stub.s RAW_BASE");
_Static_assert(__builtin_offsetof(struct mod_options_state, camera_cap) == 80, "mod_options_stub.s CAMERA_CAP");
_Static_assert(__builtin_offsetof(struct mod_options_state, hide_face) == 84, "hud/target_face.c, face_show.s HIDE_FACE");
_Static_assert(__builtin_offsetof(struct mod_options_state, hide_hint) == 85, "hud/target_face.c HIDE_HINT");
_Static_assert(__builtin_offsetof(struct mod_options_state, box_lines) == 88, "mod_options_stub.s BOX_LINES");
_Static_assert(__builtin_offsetof(struct mod_options_state, box_away) == 89, "mod_options_stub.s BOX_AWAY");
_Static_assert(__builtin_offsetof(struct mod_options_state, pad_91) == 91, "the fields after it keep their offsets");
_Static_assert(__builtin_offsetof(struct mod_options_state, camera_rest) == 92, "mod_options_stub.s CAMERA_REST");
_Static_assert(__builtin_offsetof(struct mod_options_state, camera_event) == 96, "mod_options_stub.s CAMERA_EVENT");
_Static_assert(__builtin_offsetof(struct mod_options_state, camera_state) == 100, "mod_options_stub.s CAMERA_STATE");
_Static_assert(__builtin_offsetof(struct mod_options_state, bit_values) == 104, "mod_options.py BIT_VALUES_AT");
_Static_assert(__builtin_offsetof(struct mod_options_state, card_values) == 108, "mod_options.py CARD_VALUES_AT");
_Static_assert(CARD_FIRST - ZONE_OPTIONS <= 4, "mod_options_state.bit_values");
_Static_assert(sizeof(struct mod_options_state) <= 120, "blocks.py: the variable mod_options_state");

extern const struct mod_options_data mod_options_data;
extern struct mod_options_state mod_options_state;
extern struct cheats_allowed cheats_allowed;
int launcher_cheats_flag(s32 *io);      /* save/launcher_files.c: 1 allowed, 0 not (final), -1 not now; only a
                                           title with the gate calls it, which has the reader */
int launcher_options_read(s32 *io);     /* save/launcher_files.c: the options turned off (final), -1 not now; only a
                                           build with the launcher's gate calls it, which has the reader */
int mod_settings_open(void);    /* mod_settings.c: 1 while the page's lists or screens are on the screen */
extern const u32 mod_raw_table[16];
extern const u32 class_multipliers[16];
extern u32 save_control, game_control, gx_main, game_main, camera_control;
extern float fps_carry_state;   /* blocks.py: the vsyncs' fraction frame_rate_word carries */
extern u32 gui_control;         /* the GUI object (+ GUI_LAYOUTS its layout manager) */
extern const u32 appearance_binds[];    /* FUN_005976a8's table of ui415's root groups: 12 bytes each, the hash first */
u32 group_find(u32 manager, const u32 *key);                /* FUN_00b045a8: a group's index by the name's hash */
u32 group_at(u32 manager, u32 index);                       /* FUN_00b048f0: that group, 0 for none */
void appearance_peek_frame(void);       /* interface/appearance_peek/appearance_peek.c: the cue's end */
void touch_rows_frame(void);            /* touch_rows.c: a touch row's screen, once the START menu is closed */
int touch_rows_hire_menu(void);         /* touch_rows.c: Hunters for Hire runs as a menu */

#define GUI_LAYOUTS 0x100

/* The save zone of the character in play, 0 without a save */
static u8 *save_zone(void)
{
    return save_control != 0 ? (u8 *)save_control + SAVE_DATA + mod_options_data.zone_at : 0;
}

int mod_option_saved(void)
{
    return save_zone() != 0;
}

/* The zone holds the mod's choices: its magic and the mod's version (an older zone's bytes mean other things) */
static int zone_ours(const u8 *zone)
{
    return zone != 0 && *(const u32 *)zone == mod_options_data.magic &&
           *(const u16 *)(zone + ZONE_VERSION) == mod_options_data.version;
}

/* The card zone of the character in play: in the own Guild Card of the game control's slot (0-2), 0 without a save,
 * a game control or a slot in play (the title's first frames, no hunter loaded) */
static u8 *card_zone(void)
{
    int slot;

    if (save_control == 0 || game_control == 0)
        return 0;
    slot = (signed char)((const u8 *)game_control)[LOADED_SLOT];
    if (slot < 0 || slot >= CARD_SLOTS)
        return 0;
    return (u8 *)save_control + SAVE_OWN_CARDS + slot * CARD_SIZE + mod_options_data.card.at;
}

/* The card zone holds the mod's choices: its magic, the mod's version and its bytes adding up to 0 (every save made
 * before it holds zeros there: no choice) */
static int card_ours(const u8 *zone)
{
    int i, sum = 0;

    if (zone == 0 || *(const u32 *)zone != mod_options_data.card.magic ||
        zone[CARD_VERSION] != mod_options_data.card.version)
        return 0;
    for (i = 0; i < CARD_BYTES; i++)
        sum += zone[i];
    return (sum & 0xFF) == 0;
}

/* The card zone's check byte set again after a change */
static void card_seal(u8 *zone)
{
    int i, sum = 0;

    zone[CARD_CHECK] = 0;
    for (i = 0; i < CARD_BYTES; i++)
        sum += zone[i];
    zone[CARD_CHECK] = (u8)-sum;
}

/* A mod with the Cheats group's gate (a 3DS title's): some option is gated */
static int cheats_gated(void)
{
    return (mod_options_data.gate.options[0] | mod_options_data.gate.options[1]) != 0;
}

/* The flag file has allowed the cheats this launch (always 0 in a mod without the gate, which never reads it) */
int mod_cheats_allowed(void)
{
    return cheats_gated() && cheats_allowed.answered && cheats_allowed.allowed;
}

/* The launcher's options `bits` (launcher_options.h LAUNCHER_OFF_*) are all off: only in a build with the launcher's
 * gate (an Android build's), which reads them; 0 in every other, and for no bits. Mod Settings leaves out a row of
 * theirs then (mod_settings.c entry_shown) */
int mod_launcher_off(unsigned int bits)
{
    bits &= ~ENTRY_HIDDEN;      /* the Caravan's bit is no launcher option any more */
    return mod_options_data.gate.launcher && bits &&
           (!launcher_options.answered || (launcher_options.off & bits) == bits);
}

/* The value option `id` is held at whatever the character chose, -1 for none: a gated cheat's default while the cheats
 * are not allowed (a cheat's default is the game's own); in an Android build whose launcher has the quality-of-life
 * module off, the module's options' first value (as a build without the module: the game's own) */
static int forced_value(int id)
{
    const struct cheats_gate *gate = &mod_options_data.gate;

    if (gate->launcher && (gate->module[id >> 5] >> (id & 31) & 1) != 0 && launcher_turned_off(LAUNCHER_OFF_QOL))
        return 0;
    if ((gate->options[id >> 5] >> (id & 31) & 1) != 0 && !mod_cheats_allowed())
        return mod_options_data.options[id].default_value;
    return -1;
}

/* The zone's half `half`: byte half / 2, the high half when odd */
static int half_of(const u8 *zone, int half)
{
    return zone[half >> 1] >> ((half & 1) * 4) & 0xF;
}

static void set_half(u8 *zone, int half, int bits)
{
    int shift = (half & 1) * 4;

    zone[half >> 1] = (zone[half >> 1] & ~(0xF << shift)) | (bits & 0xF) << shift;
}

/* The second half of a wide option (its place + 1's high four bits), -1 for any other */
static int high_half(int id)
{
    int i;

    for (i = 0; i < MOD_WIDE; i++)
        if (mod_options_data.wide[i].id == id)
            return mod_options_data.wide[i].half;
    return -1;
}

/* Where the value of option `id` is held this frame: values[] for an option of half a byte of the save zone,
 * bit_values[] for a bit option, card_values[] for an option of the card zone */
static u8 *value_slot(int id)
{
    if (id >= CARD_FIRST)
        return &mod_options_state.card_values[id - CARD_FIRST];
    return id < ZONE_OPTIONS ? &mod_options_state.values[id] : &mod_options_state.bit_values[id - ZONE_OPTIONS];
}

/* The option keeps half a byte of the card zone */
static int in_card(int id)
{
    int half = mod_options_data.options[id].half;

    return half != NO_HALF && (half & CARD_HALF) != 0;
}

/* The character's choice of option `id` in its zone (the save zone's, or the card zone's for an option of it), the
 * place + 1 (0: no choice yet). A bit option's is 2 (On) while its bit is set, else 0: Off and no choice are the
 * same, and it is Off by default */
static int choice_of(const u8 *zone, int id)
{
    int chosen, high, half = mod_options_data.options[id].half;

    if (half == NO_HALF)
        return zone[BIT_BYTE] >> BIT_SHIFT & 1 ? 2 : 0;
    chosen = half_of(zone, half & ~CARD_HALF);
    high = high_half(id);
    if (high >= 0)
        chosen |= half_of(zone, high & ~CARD_HALF) << 4;
    return chosen;
}

/* The value of an option: the character's choice, else the default; the forced value while there is one, then On for
 * the option hidden_on while hide_by is On (the choice stays in the zone). `zone`, `card`: this frame's zones, each 0
 * when it holds no choice */
static int value_of(int id, const u8 *zone, const u8 *card)
{
    const struct mod_option *option = &mod_options_data.options[id];
    const u8 *mine = in_card(id) ? card : zone;
    int forced = forced_value(id), by = mod_options_data.hide_by;

    if (option->count == 0)
        return 0;
    if (forced >= 0)
        return forced;
    if (id == mod_options_data.hidden_on && by < MOD_OPTIONS && by != id && value_of(by, zone, card) != 0)
        return 1;
    if (mine != 0) {
        int chosen = choice_of(mine, id);

        if (chosen != 0 && chosen <= option->count)
            return chosen - 1;
    }
    return option->default_value;
}

int mod_option_value(int id)
{
    return *value_slot(id);
}

int mod_option_count(int id)
{
    return mod_options_data.options[id].count;
}

/* A row with ENTRY_HIDDEN in its launcher byte is off the page while the option hide_by is On (Seamless Co-op's row
 * takes the Caravan's off: the Caravan in the Hall is part of it then; mod_settings.c entry_shown) */
int mod_row_hidden(unsigned int bits)
{
    u32 id = mod_options_data.hide_by;

    return (bits & ENTRY_HIDDEN) && id < MOD_OPTIONS && mod_options_data.options[id].count != 0 && mod_option_value((int)id) != 0;
}

/* What the option's value in use writes or hands to a hook (two words; Damage Numbers reads its floats); zeros for an
 * option the mod does not have */
const u32 *mod_option_payload(int id)
{
    return mod_options_data.payload[mod_options_data.options[id].first + *value_slot(id)];
}

int mod_option_name(int id, int value)
{
    return mod_options_data.names[mod_options_data.options[id].first + value];
}

/* The value list's texts: 1 a row, 2 the row in use */
int mod_option_text(int which)
{
    return which == 1 ? mod_options_data.row : mod_options_data.marked;
}

/* The character's choice, used from the next frame. A new character's zone is zeros; one that is not the mod's (no
 * magic, or an older version; for the card zone a check that does not add up too) is made anew first: zeros, the magic
 * and the version. A choice in the card zone sets its check again. Without the zone (no save, no slot in play) nothing
 * is written */
void mod_option_choose(int id, int value)
{
    const struct mod_option *option = &mod_options_data.options[id];
    int card = in_card(id);
    u8 *zone = card ? card_zone() : save_zone();
    int word, high = option->half != NO_HALF ? high_half(id) : -1, forced;

    if (zone == 0)
        return;
    if (card && !card_ours(zone)) {
        for (word = 0; word < CARD_BYTES / 4; word++)
            ((u32 *)zone)[word] = 0;
        *(u32 *)zone = mod_options_data.card.magic;
        zone[CARD_VERSION] = (u8)mod_options_data.card.version;
    } else if (!card && !zone_ours(zone)) {
        for (word = 0; word < ZONE_WORDS; word++)
            ((u32 *)zone)[word] = 0;
        *(u32 *)zone = mod_options_data.magic;
        *(u16 *)(zone + ZONE_VERSION) = mod_options_data.version;
    }
    if (option->half == NO_HALF) {  /* one bit; the byte's other bits are the item wheel's */
        zone[BIT_BYTE] = (zone[BIT_BYTE] & ~(1u << BIT_SHIFT)) | (value != 0) << BIT_SHIFT;
    } else {
        set_half(zone, option->half & ~CARD_HALF, value + 1);
        if (high >= 0)
            set_half(zone, high & ~CARD_HALF, (value + 1) >> 4);
    }
    if (card)
        card_seal(zone);
    forced = forced_value(id);
    *value_slot(id) = forced >= 0 ? forced : value;    /* the cheats' gate and the launcher's module */
}

/* A word of one of the game's objects: written while the option is on, the game's own put back when it goes off */
static void write_word(u32 object, int offset, int active, u32 word, int slot, u32 own)
{
    u32 *at = (u32 *)(object + offset);

    if (object == 0)
        return;
    if (active) {
        if (!(mod_options_state.live & (1u << slot))) {
            mod_options_state.saved[slot] = *at;
            mod_options_state.live |= 1u << slot;
        }
        *at = word;
    } else if (mod_options_state.live & (1u << slot)) {
        *at = own != 0 ? own : mod_options_state.saved[slot];
        mod_options_state.live &= ~(1u << slot);
    }
}

static const u32 *payload_of(int id)
{
    return mod_option_payload(id);
}

/* The camera's own field of view: the literal FUN_00bff28c loads for the camera's state, 58.0 when the state byte
 * (+0xE34) is 8 and the next is 1, else 50.0. The camera object is built again with every scene, so no word kept from
 * another scene is the camera's now; 0 while the camera does not exist */
static u32 game_fov(void)
{
    const u8 *state = (const u8 *)(camera_control + 0xE34);

    if (camera_control == 0)
        return 0;
    return state[0] == 8 && state[1] == 1 ? 0x42680000 : 0x42480000;
}

/* The camera's literals of its distance from the hunter (FUN_00bfff70, FUN_00c056d4, FUN_00c009ac) */
#define CAMERA_REST 490.0f
#define CAMERA_EVENT 630.0f
#define CAMERA_STATE 300.0f

/* A distance of the camera, the game's `game` times the option's factor (a float word): 0, the game's own literal, at
 * the factor 1 or without one (a mod without the row reads a zero payload) */
static u32 camera_distance(float game, u32 factor_word)
{
    union { u32 bits; float number; } factor, out;

    factor.bits = factor_word;
    if (!(factor.number > 0.0f) || factor.number == 1.0f)
        return 0;
    out.number = game * factor.number;
    return out.bits;
}

/* The frame rate word the limiter (FUN_00644320) is given. The limiter sleeps until a frame lasted base / word (in 60ths
 * of a second) after the last one, and the GX wait (FUN_00bf5fec) ends every frame on a vsync, so a frame lasts a whole
 * number of vsyncs and a target between them sleeps the frame off its vsync (50 fps ran as 45 when drawing took four
 * fifths of one: the overshoot is the frame's time, never given back). Each frame is given 1 or more whole vsyncs instead, the fractions added up in
 * fps_carry_state: 45 fps is three frames in every four vsyncs. 0 again when the option is off. */
static u32 frame_rate_word(u32 rate_word, int active)
{
    union { u32 bits; float number; } in, out;
    float rate, base, vsyncs;
    int whole;

    in.bits = rate_word;
    rate = in.number;
    if (!active)
        fps_carry_state = 0.0f;
    if (!active || game_main == 0)
        return rate_word;
    base = *(float *)(game_main + LIMITER_BASE);
    if (!(rate > 0.0f) || !(base > 0.0f))
        return rate_word;
    vsyncs = fps_carry_state + base / rate;
    if (!(vsyncs >= 1.0f && vsyncs < 4.0f))         /* not a value this wrote: start again */
        vsyncs = 1.0f;
    whole = (int)vsyncs;
    fps_carry_state = vsyncs - (float)whole;
    out.number = base / (float)whole;
    return out.bits;
}

/* The flag file read for the gate until it gave a final answer (allowed, or not: a file missing or not allowing):
 * one read, then none for `retry` frames when it got none (the extdata not mounted yet, the file thread busy, the file
 * unreadable). Never while the page is open, so its rows never change under the player; a read never waits for the
 * file thread (launcher_cheats_flag). Nothing in a mod without the gate. */
static void cheats_frame(void)
{
    struct cheats_allowed *gate = &cheats_allowed;
    int answer;

    if (!cheats_gated() || gate->answered)
        return;
    if (gate->wait != 0) {
        gate->wait--;
        return;
    }
    if (mod_settings_open())
        return;
    gate->reads++;
    answer = launcher_cheats_flag(&gate->io);
    if (answer < 0) {
        gate->wait = mod_options_data.gate.retry;
        return;
    }
    gate->allowed = answer == 1;
    gate->answered = 1;
}

/* The launcher's options file read, the same way as the flag (cheats_frame): until a final answer (the options it
 * turns off; none for a file missing or not the launcher's), one read, then none for `retry` frames when it got none,
 * and none while the page is open. Nothing in a mod without the launcher's gate, which never reserves the variable. */
static void launcher_frame(void)
{
    struct launcher_options *read = &launcher_options;
    int answer;

    if (!mod_options_data.gate.launcher || read->answered)
        return;
    if (read->wait != 0) {
        read->wait--;
        return;
    }
    if (mod_settings_open())
        return;
    answer = launcher_options_read(&read->io);
    if (answer < 0) {
        read->wait = (u8)mod_options_data.gate.retry;     /* a byte in an Android build (mod_options.py gate_data) */
        return;
    }
    read->off = (u8)answer;
    read->on = (u8)(answer >> 8);
    read->answered = 1;
}

/* The character creation's last call, FUN_00c25b50(save, profile), in an Android build with the intro skip
 * (gameplay/new_game_skip/new_game_skip.py's `launcher`): the skip (new_game_skip.s, which makes that call first) when
 * the launcher's options turned it on and do not have the quality-of-life module off, else the game's call alone, as in
 * a build without the skip. Nothing calls it in another build. */
u32 new_profile(u32 save, u32 profile);         /* FUN_00c25b50 */
u32 new_game_skip(u32 save, u32 profile);       /* gameplay/new_game_skip/new_game_skip.s */

u32 mod_new_game(u32 save, u32 profile)
{
    if (mod_options_data.gate.launcher && launcher_turned_on(LAUNCHER_ON_SKIP_INTRO) &&
        !launcher_turned_off(LAUNCHER_OFF_QOL))
        return new_game_skip(save, profile);
    return new_profile(save, profile);
}

/* ---- Mod Settings in the app (an Android build's: mod_mailbox.h)
------------------------------------------------------------------------------------------------------------ */

_Static_assert(MAILBOX_OPTIONS <= ZONE_OPTIONS && MAILBOX_ZONE == ZONE_WORDS * 4, "mod_mailbox.h");
_Static_assert(ZONE_SERIAL == 9, "the byte before the options' halves (curated mod_settings.json save_zone)");
_Static_assert(CHOOSE_TEXT == CHOOSE_POSITION + MAILBOX_WHEEL - 1, "radial_choices.h: the wheel's fields in a row");

int mod_settings_has_wheel(void);       /* mod_settings.c: the page has the Radial Menu's row (the mod, the wheel) */
void radial_choose(u32 which, u32 value);       /* radial_wheel.c, the wheel's block: only with the wheel */

/* The codes a wheel field's request may hold (its value + 1), in CHOOSE_POSITION's order: position, on / off, size,
 * Auto-Combine, trigger, text size; radial_choose takes a size or a text size past the mod's own as its default */
static const u8 wheel_codes[MAILBOX_WHEEL] = {POSITIONS, 2, MAX_SIZES, 2, TRIGGERS, MAX_TEXTS};

/* A request asked at serial `at` is one the zone has not seen: the zone's mark is 0 (none applied), or `at` comes after
 * the mark and no later than the newest serial. Serials count 1 to 255 and then 1 again, so a request is newer when it
 * is fewer steps after the mark than the newest is */
static int asked_since(u32 at, u32 mark, u32 newest)
{
    u32 step = (at - mark) & 0xFF;

    if (at == 0)
        return 0;
    return mark == 0 || (step != 0 && step <= ((newest - mark) & 0xFF));
}

/* The app's requests the character's zone has not seen, applied as the page's own choices (mod_option_choose,
 * radial_choose: a zone not the mod's is made anew), then the newest serial marked in the zone. A request of a value
 * the option does not have (another mod's, a damaged table) and the wheel's without the wheel are skipped; a table
 * that is not the app's (`asked`, its version) or has no serial changes nothing. Never while the page is open, so a
 * value never changes under the player's cursor */
static void mailbox_apply(u8 *zone)
{
    const struct mod_mailbox *box = &mod_mailbox;
    u32 newest = box->serial, mark = zone_ours(zone) ? zone[ZONE_SERIAL] : 0;
    int id, wheel = mod_mailbox.wheel;

    if (box->asked != MAILBOX_ASKED || box->asked_version != MAILBOX_VERSION || newest == 0 || mark == newest ||
        mod_settings_open())
        return;
    for (id = 0; id < MAILBOX_OPTIONS; id++) {      /* (a bit option is out of the app's table: only the page sets it) */
        u32 code = box->code[id];

        if (code != 0 && code <= mod_options_data.options[id].count && asked_since(box->at[id], mark, newest))
            mod_option_choose(id, code - 1);
    }
    for (id = 0; wheel && id < MAILBOX_WHEEL; id++) {
        u32 code = box->wheel_code[id];

        if (code != 0 && code <= wheel_codes[id] && asked_since(box->wheel_at[id], mark, newest))
            radial_choose(CHOOSE_POSITION + id, code - 1);
    }
    if (zone_ours(zone))            /* (a zone no request made the mod's keeps no mark: it holds no choice) */
        zone[ZONE_SERIAL] = (u8)newest;
}

/* Each frame of an Android build: the mailbox live (its magic, its version, whether the mod has the wheel), the app's
 * requests applied to the character the save object holds, a copy of that zone for the app (zeros without one) and
 * the mod's screens the app counts as menus, as the last frame left them (B235). Nothing in another build, which never
 * reserves the variable */
static void mailbox_frame(void)
{
    struct mod_mailbox *box = &mod_mailbox;
    u8 *zone = save_zone();
    int at;

    if (!mod_options_data.gate.launcher)
        return;
    box->magic = MAILBOX_MAGIC;
    box->version = MAILBOX_VERSION;
    box->wheel = (u8)mod_settings_has_wheel();
    box->frame++;
    if (zone != 0)
        mailbox_apply(zone);
    box->character = zone != 0;
    for (at = 0; at < MAILBOX_ZONE; at++)
        box->zone[at] = zone != 0 ? zone[at] : 0;
    box->screens = touch_rows_hire_menu() ? SCREEN_HIRE_MENU : 0;
}

/* What the app shows of the top screen, for HUD Layout's editor (B366): the minimap's rectangle (`map`) or the game's
 * pixels'; 0 in another build, which never reserves it, or while it holds no rectangle (an older app never writes it) */
const short *mod_hud_view(int map)
{
    const short *box;

    if (!mod_options_data.gate.launcher)
        return 0;
    box = map ? hud_view.map : hud_view.screen;
    return box[2] > box[0] && box[3] > box[1] ? box : 0;
}

/* The app's HUD editor's requests to HUD Layout's minimap (hud_elements.c app_request); 0 in another build, which never
 * reserves them */
struct hud_request *mod_hud_request(void)
{
    return mod_options_data.gate.launcher ? &hud_request : 0;
}

/* FUN_00644320's caller, once per frame in every scene, before the engine's timing update */
void mod_frame(void)
{
    struct mod_options_state *state = &mod_options_state;
    const u8 *zone, *card;
    int id;

    cheats_frame();
    launcher_frame();
    mailbox_frame();
    zone = save_zone();
    card = card_zone();
    zone = zone_ours(zone) ? zone : 0;
    card = card_ours(card) ? card : 0;
    for (id = 0; id < MOD_OPTIONS; id++)
        *value_slot(id) = value_of(id, zone, card);
    write_word(gx_main, DISPLAY_MODE, state->values[OPT_3D] != 0, payload_of(OPT_3D)[0], SLOT_3D, 0);
    write_word(game_main, FRAME_RATE, state->values[OPT_FPS] != 0,
               frame_rate_word(payload_of(OPT_FPS)[0], state->values[OPT_FPS] != 0), SLOT_FPS, 0);
    write_word(camera_control, FIELD_OF_VIEW, state->values[OPT_FOV] != 0, payload_of(OPT_FOV)[0], SLOT_FOV,
               game_fov());
    state->fov_one = payload_of(OPT_FOV)[0];
    state->fov_other = payload_of(OPT_FOV)[1];
    state->net_waits = (u16)payload_of(OPT_NET)[0];
    state->net_polls = (u16)payload_of(OPT_NET)[1];
    state->raw_base = state->values[OPT_RAW] != 0 ? (u32)mod_raw_table : (u32)class_multipliers;
    state->hide_face = mod_options_data.options[OPT_LOCK].count != 0 && state->values[OPT_LOCK] == 0;
    state->hide_hint = mod_options_data.options[OPT_LOCK].count != 0 && state->values[OPT_LOCK] != LOCK_ON_YES;
    state->camera_cap = payload_of(OPT_CAMERA)[0];
    state->box_lines = (u8)payload_of(OPT_BOX)[0];
    state->camera_rest = camera_distance(CAMERA_REST, payload_of(OPT_DISTANCE)[0]);
    state->camera_event = camera_distance(CAMERA_EVENT, payload_of(OPT_DISTANCE)[0]);
    state->camera_state = camera_distance(CAMERA_STATE, payload_of(OPT_DISTANCE)[0]);
    appearance_peek_frame();
    touch_rows_frame();
}

/* The hunter's edit screen (Change Appearance) binds ui415's root groups, which only some areas load (the rooms', and
   the Gathering Hall's with interface/mod_settings/box_appearance.py): 1 when its first group is loaded. */
static int appearance_loaded(void)
{
    u32 manager, key[2] = {appearance_binds[0], 0};

    if (gui_control == 0 || (manager = *(u32 *)(gui_control + GUI_LAYOUTS)) == 0)
        return 0;
    return group_at(manager, group_find(manager, key)) != 0;
}

/* mod_box_lines (FUN_009ec82c's store of an item box menu's count of lines): the count to store. At a box away from
   home (mod_box_kind kept the game's box) with the option on, `lines` is the house's (the box became the house's) and
   its last line, Change Appearance, stays only where its screen's layout is loaded; else the option's count, which
   leaves it out. Off, at home, or before mod_frame has
   run, the game's. */
u32 mod_box_count(u32 lines)
{
    const struct mod_options_state *state = &mod_options_state;

    if (state->box_away == 0 || state->box_lines == 0)
        return lines;
    return appearance_loaded() ? lines : state->box_lines;
}
