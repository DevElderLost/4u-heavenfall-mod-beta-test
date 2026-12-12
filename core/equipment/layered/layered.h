/* Layered gear: what the units of the blocks layered_selector (resident: the looks applied in town, quest and online;
 * layered_selector.c, felyne_looks.c, layered_online.c, layered_switch.c, layered_card.c, layered_box.c) and layered_town
 * (the screens, read by town only, the block layered_rules among their data: layered_menu.c, layered_forge.c, screen_kit.c)
 * share: the variables, the data blocks and the game's calls more than one of them makes (docs/equipment/
 * layered_equipment.md, "Two blocks"). */

#ifndef LAYERED_H
#define LAYERED_H

#include "felyne_looks.h"

#define GAME __attribute__((long_call))
#define ARM __attribute__((target("arm"), noinline))
#define STR2(x) #x
#define STR(x) STR2(x)

#include "../../interface/screen_kit/screen_kit.h"

/* ----- the game's calls --------------------------------------------------------------------------------- */

GAME void facility_menu_set(u32 obj, u32 menu, u32 row, u32 bright);   /* FUN_00a1ea8c */
GAME void facility_help(u32 kind, u32 file, u32 message);              /* FUN_00298560 */
GAME void sound_play(u32 manager, u32 sound);                          /* FUN_0031294c */
/* FUN_0010ed68, the game's word copy: ldm / stm with no alignment handling, so `dst` and `src` must be on a word (a real
   3DS faults otherwise; the emulators do not). Called only in place of the game's own call, with its arguments; every
   other copy goes through layered_copy. */
GAME void mem_copy(void *dst, const void *src, u32 size);
GAME void preview_frame_close(u32 frame);                              /* FUN_0059f680 */
GAME void text_slot(u32 slot, const u16 *text, u32 length);            /* FUN_005a99a8 */
GAME void text_lobby(void *ref, u32 file, u32 message);                /* FUN_005a882c */

extern u32 sound_control;
extern const u8 *game_control;
extern u32 save_control;           /* the variable holding the save object; its data starts SAVE_DATA in */
extern u32 equipment_control;
extern u32 preview_hunter;
extern u8 lobby_hunter_loader[];

#include "../../game/executable/save_layout.h"   /* SAVE_DATA, SAVE_OWN_CARDS, CARD_ID: the save object's places, by version */
#define MAKESHOP 6               /* E_makeshop among the lobby's message files */
#define COMMON 0x100             /* a common message file (layered_text_kind) */
#define LAYERED_STATE 3          /* the Smithy's state the screens run in */
#define BOX_STATE 0x14           /* the item box's (FUN_009c9ee0) state they run in from the box: the first past its own */
#define LAYERED_MENU 18          /* the facility menu the block adds: its lines are layered_ui.lines */
#define NO_MENU 0xFF             /* facility_menu_set: FUN_00a0a708 hides ui401's own groups */
#define WEAPON_MENU 6            /* the game's weapon class menus: 6 and 7 */
#define DRAWN_MENU 0x1AC         /* facility object + 0x98D0: obj + 0x9A7C, the menu drawn; + 1 its row */
#define NO_ARMOR 0xFFFE          /* an armor value of layered_state that is no model: the part is drawn as armor id 0
                                    (equipment/layered/layered_equipment.py NO_ARMOR) */
#define OBJ_HUNTER 0xB960        /* the facility object's real hunter, and the preview hunter */
#define OBJ_PREVIEW 0xB964
#define OBJ_FRAME 0x104E8        /* the preview's frame widget */
#define OBJ_MENU 0x98CC          /* the facility menu to show: menu, row, bright lines */
#define MENU_GROUPS 0x98D0       /* its three groups, bound by facility_menu_open */
#define OBJ_SHOWN 0x9A7C         /* the menu drawn; another value redraws it */
#define HUNTER_STATUS 0xE30      /* hunter -> its status: +0x30 kind, +0x33 player index, records below */
#define ST_ARMOR 0x70            /* 5 armor records: body, arms, waist, legs, head */
#define ST_WEAPON 0x1C0
/* What the hunter was asked to put on (FUN_00b0ab90, FUN_00b0af84) and the lobby's loader has not taken yet: it moves
   it to ST_ARMOR and ST_WEAPON next frame, or once the hunter's last load has ended (FUN_0065fca8) */
#define ST_ASKED_ARMOR 0x118     /* the five armor records, then the talisman's, as at ST_ARMOR */
#define ST_ASKED_BITS 0x230      /* u16: those still to be taken, a bit each */
#define ST_ASKED_WEAPON 0x1DC
#define ST_WEAPON_IS_ASKED 0x234 /* u16: not 0 while the weapon's is still to be taken */
#define RECORD 0x1C
#define WEAPON_TYPE 7            /* equipment type of the first weapon class */
#define CLASSES 14

#define BUTTON_X 0x4000           /* FUN_00694ccc's table at 0xFB8140: the X button's only bit */
#define BUTTON_Y 0x2080
#define BUTTON_L 0x100
#define BUTTON_R 0x200
#define BUTTON_A 0x10
#define BUTTON_B 0x20
#define BUTTON_START 0x40
#define DIR_UP 1
#define DIR_DOWN 2
#define DIR_LEFT 4
#define DIR_RIGHT 8
#define SOUND_DECIDE 1
#define SOUND_CANCEL 2
#define SOUND_ERROR 3
#define SOUND_CURSOR 4
#define SOUND_DONE 6
#define SOUND_PAGE 7
#define SOUND_PAY 10

/* ----- the variables ------------------------------------------------------------------------------------ */

struct cursor {                  /* FUN_009bc954 / FUN_009bc9b4 */
    u8 col, row, cols, rows;
    u16 index, pad;
    u32 a_sound, v_sound, h_sound, disabled;
};

struct layered_state {           /* the contract with the render hook */
    u8 enabled, reserved;
    u16 armor[5][2];             /* equipment type - 1: body, arms, waist, legs, head; male, female model */
    u16 weapon[CLASSES];         /* equipment type - 7 */
    u16 dye[5];                  /* the colour of each part's look: DYE_OWN, else RGB565 (an equipment reference's +4) */
};
#define ARMOR_PARTS 5            /* layered_state.armor's and dye's parts */
#define DYE_OWN 0                /* a dye: the look's own colour */
#define DYE_BLACK 1              /* pure black (RGB565 0) as a dye holds it: blue's lowest step */

enum { ENTRY, CLASSES_MENU, CATS, FORGE, RELICS, REMOVE };   /* layered_ui.level (REMOVE: the item box's Remove
                                                                Layered Gear list, layered_selector.c) */
enum { M_ARMOR, M_WEAPON, M_FELYNE };         /* layered_ui.mode, on FORGE */
enum { F_LIST, F_PROMPT, F_SCENE_START, F_SCENE, F_CAMERA, F_EQUIP, F_DYE, F_SEARCH };   /* layered_ui.sub, on FORGE
                                                                                         (F_SEARCH: the keyboard) */
enum { FOCUS_ROW, FOCUS_GAME, FOCUS_RANK, FOCUS_OWNED };   /* layered_ui.focus: the list, a filter, or the owned plate */
enum { RANK_LOW, RANK_HIGH, RANK_G, RANK_ALL, RANK_VALUES };   /* layered_ui.rank */
#define RANKS 3
#define UNLOCK_ROOM 4            /* layered_rules.py: entries per rank of struct rules' unlock */
#define UNLOCK_FLAG 0x8000       /* an unlock entry with this bit is a story flag, else a quest id */
#define UNLOCK_OPEN 0xFFFF       /* an unlock entry that always holds (layered_rules.py; layered_by_rank off) */
enum { GAME_MH4U, GAME_GEN, GAME_ALL, GAME_VALUES };           /* layered_ui.game */

/* The colour window of the Armor screen (layered_forge.c, "the colour window"): its whole state. It lives in the room
   of struct ui's two strings, which nothing draws while the window is on (bss_tail has no room for more). */
struct dye_window {
    u8 target, row, col, picking;   /* the target: 0 the whole set, else the armor row's button; the cursor's row and
                                       column; non-zero while the scale's point moves (A on the scale) */
    u8 x, y, held, pad;          /* the scale's point; the time (whole 60ths of a second: frame_ticks) a direction
                                    has been held since it was pressed */
    u16 colour, pad2;            /* what the cursor's cell gives, as a dye */
    u16 before[5];               /* layered_preview.state.dye when the window opened */
};

struct ui {                      /* the variable layered_ui: a screen's whole state, as nothing is cached */
    u8 level, mode, sub, class_index;
    u8 smithy_menu, smithy_row, rank, game;
    u8 focus, button, count, box_cut;   /* the game's box: bit 0 cut, from bit 1 which of its last lines were on */
    u16 grey;                    /* bit rank * GAME_VALUES + game: that filter pair has no row */
    u16 index, top, total;       /* the cursor's and the first shown row, among the rows of the filter pair; how many */
    struct cursor cursor;        /* of the entry list, the classes and the cats */
    u16 lines[4][2];             /* (file, message) of menu 18 */
    union {
        struct {
            u16 counter_text[8]; /* "999/999": the string slot keeps its address */
            u16 price_text[8];   /* a price's six digits at most (kit_number_text, layered_rules.py MAX_ZENNY) */
        };
        struct dye_window dye;   /* while the colour window is on (F_DYE), which draws neither string */
    };
    u8 unlocked;                 /* the highest rank open (RANK_LOW, RANK_HIGH, RANK_G): set when a screen opens */
    u8 hover;                    /* the time (whole 60ths of a second: frame_ticks) the cursor has rested on a
                                    weapon's row, up to the preview's wait */
    u16 held;                    /* the time (60ths of a second) up or down has been held since it was pressed */
    u8 relics, owned_only;       /* relics: non-zero from the entry's Relics line on, its screens list the relics alone;
                                    owned_only: the owned plate is on (a screen opens with it off) */
    u8 from_box, box_state;      /* from_box: the screens were opened from the item box: they equip only (the looks
                                    bought, the owned plate always on and never drawn, no money, no materials box);
                                    box_state: BOX_* below (layered_box.c) */
    u8 refused, pad[3];          /* 1 + the mode of the screen A was refused at the item box (nothing of it bought): the
                                    help line says so until the cursor moves (layered_selector.c) */
};
#define BOX_LEAVING 1            /* B on the entry: the box's menu again (layered_box_frame returns 2) */
#define BOX_DOWN 2               /* the screens taken down (layered_box_down): nothing runs until the next entry */
#define BOX_FRAME 4              /* the box had its preview frame bound when the screens opened: bound again after */
#define UI_LEVEL 0
#define UI_COUNT 0xA
#define UI_LINES 0x2C
_Static_assert(__builtin_offsetof(struct ui, level) == UI_LEVEL, "UI_LEVEL");
_Static_assert(__builtin_offsetof(struct ui, count) == UI_COUNT, "UI_COUNT");
_Static_assert(__builtin_offsetof(struct ui, lines) == UI_LINES, "UI_LINES");
_Static_assert(sizeof(struct ui) == 0x68, "layered_ui size (game/executable/blocks.py)");
_Static_assert(sizeof(struct dye_window) <= 2 * 8 * sizeof(u16) && __builtin_offsetof(struct ui, dye) == 0x3C,
               "the colour window: in the strings' room (test_layered_dye_window.py UI_DYE)");
_Static_assert(__builtin_offsetof(struct ui, hover) == 0x5D && __builtin_offsetof(struct ui, held) == 0x5E,
               "test_layered_forge_cursor.py UI_HOVER, UI_HELD");
_Static_assert(__builtin_offsetof(struct ui, relics) == 0x60 && __builtin_offsetof(struct ui, owned_only) == 0x61
               && __builtin_offsetof(struct ui, from_box) == 0x62, "test_layered_selector_run.py ui()");
_Static_assert(__builtin_offsetof(struct layered_state, weapon) == 0x16
               && __builtin_offsetof(struct layered_state, dye) == 0x32 && sizeof(struct layered_state) == 0x3C,
               "layered_state: the contract (0x3C bytes, weapon at +0x16, dye at +0x32)");

struct preview {                 /* the variable layered_preview */
    u32 status, part;            /* noted by the model stubs for layered_*_model */
    u8 active;                   /* the preview hunter wears `state` */
    u8 tried_xx;                 /* bit per part (layered_state order) of the armor tried on: the look it came from is
                                    XX's, or has no piece there (a whole set without it); clear: MH4U's own piece. With
                                    the model it tells the look tried on, whose button alone has the eye
                                    (layered_forge.c tried_by); it counts only while the part differs from what is worn */
    u16 pushed;                  /* 1: the model must be reloaded once the last load has ended */
    u32 loader;                  /* the quest preloader, noted by its stubs */
    struct layered_state state;  /* what the preview hunter wears: the looks worn and the try-ons, their colours */
    union {
        u8 record[RECORD];       /* the weapon the preview hunter holds */
        u32 cat_numbers;         /* what the preview cat wears: the look word's numbers */
    } on;
};
#define P_STATUS 0
#define P_PART 4
#define P_LOADER 0xC
_Static_assert(__builtin_offsetof(struct preview, part) == P_PART, "P_PART");

_Static_assert(__builtin_offsetof(struct preview, loader) == P_LOADER, "P_LOADER");
_Static_assert(sizeof(struct preview) == 0x68 && __builtin_offsetof(struct preview, state) == 0x10,
               "layered_preview size (game/executable/blocks.py)");

extern struct layered_state layered_state;
extern struct ui layered_ui;
extern struct preview layered_preview;
extern u32 screens_open;         /* non-zero while a forge-style screen is on: single_screen.py HELP_FLAGS */
extern u32 sets_open;            /* non-zero while Layered Sets' or Combined Sets' list is up: single_screen.py
                                    HELP_WHEN_FLAGS (B452) */

/* ----- the looks the other players wear (layered_online.c) ------ */

#define REMOTE_ENTRIES 4
#define REMOTE_USED 0x80         /* an entry's flags: bit 7 set when the entry holds a hunter (bits 0-2 as on the wire) */
#define REMOTE_LOOKS 1           /* flags bit 0: the hunter wears its looks */
#define REMOTE_CAT 2             /* bit 1: `cat` is valid */
#define REMOTE_KNOWN 4           /* bit 2 (kept apart from the wire's): this build has every look the hunter wears */
struct layered_remote_entry {    /* what one hunter last sent */
    u8 id[8];                    /* the hunter's id, as in the player info (+0x187) */
    u16 armor[5];                /* the models of its gender, in layered_state order (0 none, NO_ARMOR) */
    u8 weapon[CLASSES];          /* the model of each class (0 none) */
    u8 cat[4];                   /* the Felyne look word, little endian (valid when REMOTE_CAT) */
    u8 flags, gender, seq;
    u8 changed;                  /* grows each time the looks change: the render re-dresses the hunter when it moves */
    u8 cat_changed, pad;         /* grows each time the cat's word (or its validity) changes: the cat is dressed again */
    u16 dye[5];                  /* the colours of its looks (layered_state.dye; 0 from a sender of an earlier build) */
};
_Static_assert(sizeof(struct layered_remote_entry) == 52, "layered_remote entry (game/executable/blocks.py)");
/* The looks of the member in session slot `slot`, or 0: nothing heard, looks off, the member gone, or a look this build
   lacks (the hunter then shows all of its real gear). The entry's `id` is for the render to compare with the info's
   +0x187: a mismatch is a stale entry (no looks). */
const struct layered_remote_entry *layered_remote_by_slot(u32 slot);
/* What the render reads (layered_online.c). Each fills `out` (the getters' own shape: the sender's gender column only)
   and returns it, or returns 0: the hunter shows its real gear. */
const struct layered_state *layered_hall_looks(const u8 *status, struct layered_state *out);   /* a remote hall hunter */
const struct layered_state *layered_quest_looks(u32 player, struct layered_state *out);       /* the quest's snapshot */
int known_armor(u32 part, u32 female, u32 model);     /* layered_selector.c: is it a look this build has */
int known_weapon(u32 index, u32 model);
/* The Felyne look word of the member in session slot `slot` (the mark included), or 0: no cat look, a look this build lacks,
   the member gone or another hunter's entry. Judged apart from the hunter's looks. */
u32 layered_remote_cat(u32 slot);
/* The word the cat of the compact record `compact` (a session member's: S + slot * 0x208 + 0x8980) is to wear, or 0. */
u32 layered_cat_of_compact(const u8 *compact);
/* The word of the other player's cat in the quest's snapshot, if `owner` (a player index) is that player; else 0. */
u32 layered_quest_cat(u32 owner);
/* What is worn changed, or the screens are left (layered_dress_now): tell the other players when the looks changed. */
RESIDENT void layered_net_state_left(void);
/* The hall hunter of lobby index `index` dressed again with the looks of now (layered_online.c): 1 done, or nothing to
   do (no hunter); 0 it is loading, try again later. */
int layered_redress_index(u32 index);
/* Is `hunter` one of the hall loader's hunters, loading now? 0 also for a hunter the loader does not hold. */
int layered_hunter_loading(u32 hunter);

/* ----- the Guild Card (layered_card.c) ------------------------- */

/* Every town frame: the own card's block of looks is what the hunter wears (so a card sent or saved carries it). */
void layered_card_store(void);
/* Is the status `st` the Guild Card's 3D hunter? */
int layered_card_hunter(const u8 *st);
/* What the card's hunter wears: the own card's looks worn now, another card's from its block (built in `out`), or 0
   (its real gear). Layered Gear's switch is the caller's. */
const struct layered_state *layered_card_looks(struct layered_state *out);
/* The item box's screens (layered_menu.c, the town block): what they need set up at a box, and taken down when they are left. */
void box_screens_open(u32 obj);
void box_screens_close(u32 obj);
GAME void facility_menu_draw(u32 obj);                                 /* FUN_00a0a708 */
GAME void facility_menu_open(u32 obj, u32 menu, u32 row, u32 bright);  /* FUN_00a5d584: binds scene + 0x98D0, draws */

/* ----- Layered Gear's switch in the game (layered_switch.c) ------------------ */

/* 1 while the looks are shown: Mod Settings' row says Yes (a mod without the row: always); in a quest, what its preload
   took. Nothing else of the looks changes with it. */
int layered_shown(void);
/* 1 while an Android build's launcher has Layered Gear off (layered_switch.c; launcher_options.h): every entry point
   acts as a build without the module. Always 0 in every other build. */
RESIDENT int layered_gone(void);
/* 1 while an Android build's launcher has "by rank" off (layered_switch.c): every rank's looks open. 0 in every other. */
RESIDENT int layered_rank_all(void);
/* The smith's scene's kind for a purchase: 0 while Mod Settings' Skip Forging Scene is on, else `kind`. */
RESIDENT u32 layered_scene_kind(u32 kind);
/* The quest's preload begins: the switch's value holds for the quest (its models are the ones loaded). */
void layered_switch_latch(void);
/* Each town frame (layered_town_frame): back from a quest the row's value is live again, and a change dresses the local
   hunter (lobby index `local`) and the own cats of the town object `town` again and tells the other players. */
void layered_switch_frame(u32 town, u32 local);
/* What is worn changed (B190): the real hunter `hunter` wears it now (or once it has loaded: the switch's pending), the
   own cats of the town object `town` theirs when `cats`, and the other players are told. 0 for no hunter. */
RESIDENT void layered_dress_now(u32 town, u32 hunter, u32 cats);
/* The preview hunter takes the colours of layered_preview.state again, at once (layered_selector.c; colours only, no
   model is loaded). The game puts every hunter's colours on again each frame anyway: this saves that frame. */
RESIDENT void layered_dye_refresh(void);

/* ----- the block layered_data (equipment/layered/layered_equipment.py) ------------------------------------- */

#define SET_WHOLE 1              /* a set's flags: bit 0 worn as a whole (2 parts or more), bits 1-2 its rank (1-3) */
#define SET_RANK_SHIFT 1
struct set { u16 male, female, message; u8 parts, flags; };
struct parts { u16 models[5][2]; };                 /* an XX set's models per part */
/* `preview`: the model the screens' preview hunter wears for the look instead of `model` (0: `model`), a copy that draws
   the parts MH XX shows only in its craft display (layered_selector.c preview_model) */
struct weapon { u16 model, name, id; u8 rank, preview; };
_Static_assert(sizeof(struct set) == 8 && sizeof(struct parts) == 20 && sizeof(struct weapon) == 8, "records");
struct catalog {                 /* one game's looks (layered_equipment.py, CATALOG) */
    u32 sets_offset, parts_offset, weapon_offset[CLASSES];   /* parts_offset 0: a set has one model pair for all */
    u16 weapon_count[CLASSES], set_count;
    u16 colours_offset;          /* the sets' own colours, a byte per set (below); 0: none */
};
/* A set's byte: below struct data's palette_count, the palette entry of every part and gender; from there on, the
   struct colours (byte - palette_count) after the palette; NO_COLOUR, none known (the real piece's colour shows). */
#define NO_COLOUR 0xFF
struct colours { u8 entry[5][2]; };                 /* a set whose parts or genders differ: a palette entry each */

/* The numbers of a screen (equipment/layered/menu_layout.py, forge_screen_data): all from the curated `forge_screen`. */
struct fg_mode {
    u8 rows, pitch, first_y, name_dy;
    u16 name_x;
    u8 name_w, name_h;
    u8 buttons, button_pitch, button_dy, pad;
    u16 button_x, pad2;
};
struct fg_rect { u16 x, y, w, h; };
/* The panes the code moves, in forge_screen.hashes (menu_layout.py, pane_hashes). */
#define H_ROW 0                  /* 3 per row, 9 rows */
#define H_NAME 27                /* 1 per row */
#define H_BUTTON 36              /* 3 per button: plate, icon, mark; 6 buttons on rows 0-4, 1 on rows 5-8 */
#define H_SELECTED 138           /* 2: behind the chosen value of each filter */
#define H_FILTER 140             /* the rank row's words, then the game row's */
#define H_CURSOR 147             /* the row's bar: 3; the button's bracket: 2 */
#define H_HINT 152
#define H_COUNT 153
#define H_CUE 154                /* START's cue: the plate, the key, the word */
#define H_TRY_ON 157             /* the buttons' try-on marks, one per button, in the order of the buttons */
#define H_BOX_GROUPS 191         /* the game's materials box (ui402): its 5 root groups, frame and title first */
#define H_BOX_FRAME 196          /* 4 */
#define H_BOX_LINES 200          /* 5 */
#define H_BOX_TITLE 205          /* 2 */
#define H_BOX_ROWS 207           /* 4 per row, 3 rows: icon, count box, name, count */
#define H_OWNED 219              /* the owned plate's panes (menu_layout.py OWNED_PANES): after the game's box */
#define OWNED_PLATE 0            /* its sprites: 2 pieces of the plate, the chosen value's box, the ZL key, 2 of the cursor */
#define OWNED_SELECTED 2
#define OWNED_KEY 3
#define OWNED_CURSOR 4
#define OWNED_WORD 6             /* then its texts: the word, the key's letters */
#define OWNED_LETTERS 7
#define OWNED_SPRITES 6
#define FORGE_HASHES 227
/* The colour window's panes, in forge_screen.dye.hashes (menu_layout.py, dye_pane_names). */
#define DH_TARGET 0              /* 3 per target: plate, icon, swatch */
#define DH_TITLE 18
#define DH_CHIP 19
#define DH_DEFAULT 31            /* the plate, the word */
#define DH_FRAME 33
#define DH_SCALE 34
#define DH_POINT 35
#define DH_CURSOR 36             /* 2 halves */
#define DH_KEYS 38               /* L, R */
#define DH_COLOR 40              /* L's cue on the Armor list: the plate, the game's L key, "Color" */
#define DYE_HASHES 43
#define DYE_TARGETS 6            /* the whole set and the armor row's five pieces */
#define DYE_CHIPS 12             /* the pigment's palette (FUN_00c0e3c8) */
#define HOLD_STEPS 4             /* menu_layout.py HOLD_STEPS */
struct fg_dye {                  /* the colour window's numbers (menu_layout.py, DYE_SCREEN): from the curated `dye` */
    u32 group;                   /* ui401_fg_dye's hash */
    u16 priority, columns;       /* its priority; the chips of a row */
    struct fg_rect title, deflt, deflt_text, scale, keys[2];
    struct fg_rect cue[3];       /* L's cue on the Armor list, as DH_COLOR */
    struct fg_rect start_cue[3]; /* START's cue on the Armor list (above L's): the plate, the key, the word */
    u16 target_x, target_y, target_pitch, swatch_dx, swatch_dy, swatch_w, swatch_h;
    u16 chip_x, chip_y, chip_dx, chip_dy, chip_w, chip_h;
    u16 range_x, range_y, start_x, start_y, cursor_w, cursor_h;   /* the scale's point: 0..range, where it starts */
    short bracket[4];            /* the cursor around a cell: dx, dy, dw, dh, in two halves */
    u16 steps[HOLD_STEPS][2];    /* a direction held on the scale: from [0] frames on, [1] units a step */
    u16 msg_keys, pad[2];        /* E_makeshop: the window's key bar */
    u32 hashes[DYE_HASHES];
};
enum { C_MODEL, C_CHOSEN, C_FILTER, C_GREY, C_BOUGHT, C_NOT_BOUGHT, C_KEY_BAR, C_MARK, C_PLATE, C_DISABLED_PLATE,
       C_DISABLED_ICON, C_NOT_OWNED_ICON, FORGE_COLOURS };
struct fg_owned {                /* the owned plate (menu_layout.py _owned_data): the letters' colour, the sprites' rectangles, */
    u32 letters_colour;
    struct fg_rect rect[OWNED_SPRITES];
    u16 msg_word, msg_letters;   /* E_makeshop messages of the word and of the key's letters */
};
#define LEFT_PANES 4             /* the left column's sprites (menu_layout.py LEFT_SPRITES): two sides, its ground, the model's */
struct fg_box {                  /* the screens opened from the item box (menu_layout.py BOX_SCREEN): the curated `box` */
    int camera[4];               /* the model's rectangle: left, top, right, bottom */
    struct fg_rect left[2][LEFT_PANES];   /* the left column's panes: [0] the Smithy's, [1] the box's */
    u32 left_hashes[LEFT_PANES];
};
#define BOX_GAME_ROWS 7          /* the box menu's rows (ui406; box_row.py GAME_ROWS) */
#define BOX_PLACES 3              /* the lines the Layered Gear line can be at (box_row.py LINES) */
struct fg_box_line {             /* one of them: */
    u8 line, kind, own_frame, pad;   /* its line, the frame it shows in (0 the 7-row one, 1 the 4-row one), ours drawn */
    u32 panes[3];                /* our copy of the row there: the plate pair, the text */
};
struct fg_box_row {              /* the item box's Layered Gear line (box_row.py BOX_ROW, layered_box.c) */
    u32 groups[3];               /* ui406's roots of the frames, the plates, the texts */
    u32 frames[2][2][3];         /* [kind][the game's, ours]: the frame's two sides and middle */
    u32 rows[BOX_GAME_ROWS][3];  /* the game's rows: the plate pair, the text */
    struct fg_box_line lines[BOX_PLACES];
    u16 msg_entry;               /* E_makeshop: the line's word */
    u16 msg_remove;              /* E_makeshop: the first of Remove Layered Gear's messages (REMOVE_* below) */
    u32 choices_group;           /* Change Appearance's list (ui406_subwaku03) and its Remove Layered Gear row's text */
    u32 remove_text;
};
_Static_assert(sizeof(struct fg_box_row) == 204, "box_row.py BOX_ROW");
/* Remove Layered Gear's messages, from msg_remove (texts.py REMOVE_KEYS): the row, its help, the help of the list's
   Felynes, Weapons and Armor, the help once A took looks off, and once it found none worn. */
enum { REMOVE_ROW, REMOVE_HELP, REMOVE_HELP_FELYNES, REMOVE_HELP_WEAPONS, REMOVE_HELP_ARMOR, REMOVE_DONE, REMOVE_NONE };
struct fg_sets {                 /* the item box's sets (box_row.py SETS_COLUMN, sets_data; layered_sets.c) */
    u32 column;                  /* line 5's choices (ui406_subwaku00) */
    u32 frame[2][3];             /* its frame's two sides and middle: the game's (four rows), ours (three) */
    u32 last_row[3];             /* its fourth row: the plate pair, the text */
    u32 texts[3];                /* rows 0-2's texts */
    int camera[4];               /* the preview's rectangle: left, top, right, bottom (single-screen mode's in that
                                    mode's build) */
    u32 pieces, titles;          /* the list's pieces panel (ui031): the group of its rows, the group of its titles */
    u32 piece_texts[7];          /* its rows' names: weapon, head, body, arms, waist, legs, talisman */
    u32 title;                   /* its title */
    u32 preview_frame;           /* the preview's frame (ui034_model_waku: FUN_002727c8 shows it) */
    u16 msg_first;               /* E_makeshop: the first of texts.py SETS_KEYS */
    u16 pad;
    u32 title_bar[3];            /* the pieces panel's title bar under `title` (ui031_title_shita's sprites), */
    u32 name_tab[5];             /* the set's name tab over it (ui031_set_title's sprites) and its text: the tab */
    u32 name_text;               /* gives way to the list's type while ours is up (the name is on the list's plate) */
    u32 title_width;             /* `title`'s box width then (layout units: across the bar), the float's word */
    int camera_wide[4];          /* the preview's rectangle on a picture as wide as single-screen mode's wide frames */
    float wide_way;              /* the aspect_side_way where they apply whole (single_screen.json frames' wide_width:
                                    200 (w - 1)); 0: the one rectangle (two screens; layered_sets.c sets_camera_now) */
};
struct forge_screen {
    u32 groups[6];               /* left, right, rows, keys, cursor, START's cue: the names' hashes */
    u8 priority[6], pad0[2];
    int camera[4];               /* the preview camera's rectangle: left, top, right, bottom */
    struct fg_mode modes[3];
    struct fg_rect filters[2][RANK_VALUES];   /* rank, game: the game row has one value less */
    u16 piece_x[3], piece_w[3];  /* the three pieces of a row's background, and of the cursor's bar */
    u16 bar_y[2], bar_h, selected_h;
    u8 plate_w, plate_h, icon_dx, icon_dy, mark_dx, mark_dy, icon_w, icon_h;
    signed char bracket[4];      /* from the plate: x, y of the bracket's two pieces */
    u8 bracket_w, bracket_h;
    u32 colours[FORGE_COLOURS];  /* as the panes hold them: R in the low byte */
    u8 armor_icons[6], felyne_icons[4], weapon_icons[CLASSES], mark_icon, pad4[3];
    u32 disabled_u, disabled_v;  /* the icon sheet's cell of a disabled button: floats */
    u8 try_on_dx, try_on_dy, try_on_w, try_on_h;   /* the try-on mark, from the plate */
    u16 box_cut;                 /* how much shorter the game's materials box is, in layout units; */
    u16 price_widen;             /* how much wider its price row's count is */
    int camera_full[4];          /* the camera mode's rectangle: the game's frame */
    struct fg_rect cue[2][3];    /* START's cue on the list and in the camera mode: the plate, the key, the word */
    u16 hold[HOLD_STEPS][2];     /* up or down held: from [0] frames on, [1] rows a step; 0 frames ends the steps */
    u16 preview_frames, pad5;    /* the frames on a weapon's row before the model shows its look */
    struct fg_owned owned;
    u32 hashes[FORGE_HASHES];
    struct fg_dye dye;
    struct fg_box box;
    struct fg_box_row box_row;
    struct fg_sets sets;
};
_Static_assert(sizeof(struct fg_mode) == 16, "menu_layout.py ROWS_RECORD");
_Static_assert(sizeof(struct fg_dye) == 172 + 4 * DYE_HASHES, "menu_layout.py DYE_SCREEN");
_Static_assert(sizeof(struct fg_box) == 96, "menu_layout.py BOX_SCREEN");
_Static_assert(sizeof(struct fg_sets) == 176, "box_row.py SETS");
_Static_assert(sizeof(struct forge_screen) == 372 + 56 + 4 * FORGE_HASHES + sizeof(struct fg_dye) + sizeof(struct fg_box)
               + sizeof(struct fg_box_row) + sizeof(struct fg_sets), "menu_layout.py FORGE_SCREEN");

struct data {                    /* the block layered_data (layered_equipment.py, HEADER) */
    u32 magic;
    struct catalog catalogs[2];  /* MH4U's, XX's (empty without its pack) */
    u16 msg_desc, msg_blank, msg_counter, msg_weapons;
    u8 chooser_weapons[CLASSES];
    u16 msg_row_weapons;         /* the weapons' key bar: no Y there */
    u8 menu_icons[38], menu_text[19];
    u8 palette_count;            /* the palette's colours; the struct colours records follow them */
    u16 palette;                 /* the offset of the sets' colours: RGB, 3 bytes each */
    struct forge_screen screen;
};
#define DATA_MSG_DESC 0xC4
_Static_assert(__builtin_offsetof(struct data, msg_desc) == DATA_MSG_DESC, "DATA_MSG_DESC");
_Static_assert(__builtin_offsetof(struct data, palette_count) == 0x115 && __builtin_offsetof(struct data, palette) == 0x116
               && sizeof(struct colours) == 10,
               "layered_equipment.py HEADER, COLOUR_RECORD");
_Static_assert(__builtin_offsetof(struct data, menu_icons) == 0xDC && __builtin_offsetof(struct data, screen) == 0x118,
               "layered_equipment.py HEADER");
/* Both data blocks start 4-aligned (blocks.py BlockSpec.align): word and halfword fields are read whole, not by bytes. */
extern const u8 layered_data[] __attribute__((aligned(4)));
#define D ((const struct data *)layered_data)

/* ----- the block layered_rules (equipment/layered/layered_rules.py) ---------------------------------------- */

#define RULE_ALWAYS 0xFFFF       /* a condition word: the list holds */
#define RULE_GEAR 0x8000         /* the low 15 bits: a bit of "had it once", as FUN_00c1fe40 reads it */
#define RULE_MALE 0x4000         /* else an item in bits 0-12, which counts for that gender only */
#define RULE_FEMALE 0x2000
#define RULE_ITEM 0x1FFF
struct recipe { struct { u16 item, quantity; } materials[4]; };   /* *(obj + 0xB8FC) takes it directly; the zenny is
                                                                     the look's own (struct rules' *_zenny) */
struct felyne_row { u16 number, message; u8 parts, rank, game, pad; };    /* game: 0 MH4U, 1 Generations (a filter's) */
enum { MSG_RANK_LOW, MSG_RANK_HIGH, MSG_RANK_G, MSG_GAME_MH4U, MSG_GAME_GEN, MSG_GAME_ALL, MSG_ARMOR, MSG_HELP_WEAPONS,
       MSG_HELP_ARMOR, MSG_HELP_FELYNE, MSG_HELP_ROW, MSG_HELP_FILTER, RULE_MESSAGES };
struct rules {
    u32 magic;
    u32 armor_rules[2];                  /* parallel to each catalog's sets */
    u32 weapon_rules[2][CLASSES];        /* parallel to each catalog's weapons of the class */
    u32 armor_recipes[2];                /* u16 indexes into `recipes`, in the same order */
    u32 weapon_recipes[2][CLASSES];
    u32 felyne_rows, felyne_rules, felyne_recipes, conds, recipes;
    u16 armor_count[2], weapon_count[2][CLASSES], rows_count, recipes_count, conds_count, pad;
    u32 zone_at;                         /* the owned bits, in the game's data; the zones in it: */
    u16 zone_armor[2], zone_weapons[CLASSES], zone_felyne, zone_size;
    u16 messages[RULE_MESSAGES];
    u16 unlock[RANKS - 1][UNLOCK_ROOM];  /* what opens rank 2 (high), rank 3 (G): quests, UNLOCK_FLAG story flags; 0 ends */
    u32 armor_zenny[2];                  /* u32 zenny of each look, parallel to the rules (layered_rules.py, zenny.py) */
    u32 weapon_zenny[2][CLASSES];
    u32 felyne_zenny;
    u32 armor_order;                     /* the lists' order (look_order.py): u16 entries, a position over both */
    u32 weapon_order[CLASSES];           /* catalogs (look_at's), ORDER_EVERY: under every rank and game filter */
    u32 felyne_order;
    u32 armor_bits[2];                   /* u16 owned bit of each armor look, parallel to the rules: a model, never a
                                            place (layered_rules.py armor_bits) */
    u16 zone_format_at, zone_format;     /* the zone's format byte: where in it, and what each purchase writes there */
    u16 msg_relics, msg_help_relics;     /* E_makeshop: the entry's Relics line, its help */
    u16 msg_none[3], pad2;               /* E_makeshop: the help line of a screen refused at the item box, by mode
                                            (M_ARMOR, M_WEAPON, M_FELYNE; layered_rules.py NONE_KEYS) */
    u32 search;                          /* the search index: struct search_index (search_index.py) */
};
/* The search index (search_index.py): a list per screen kind, armor, the 14 classes, the Felyne rows. */
#define SEARCH_LISTS (2 + CLASSES)
#define SEARCH_LIST_FELYNE (1 + CLASSES)
#define SEARCH_ROWS 1536         /* the most rows of a list (layered_forge.c's arrays; search_index.py SEARCH_ROWS) */
#define SEARCH_TERMS 8192        /* the most terms of the index (its answers' cache; search_index.py SEARCH_TERMS) */
#define TERM_SHIFT 14            /* a term: its kind in the top bits, */
#define TERM_NUMBER 0x3FFF       /* its number below */
#define WEAPON_SHIFT 10          /* a weapon term's number: its class (STATE_WEAPONS) above, its id below */
enum { TERM_ITEM, TERM_WEAPON, TERM_MONSTER };   /* itemName, a class' weapon names, emName */
#define TERMS_END 0xFFFF         /* a row's terms end */
struct search_list { u16 rows, pad; u32 row_at; };
struct search_index {
    u32 magic;
    u8 typos[32 + 1];            /* the typos a word of each folded length may have (curated) */
    u8 hold;                     /* SELECT held this long (frames at 30 a second) clears the search (curated) */
    u16 rows, terms;             /* layered_search.h SEARCH_ROWS, SEARCH_TERMS, as the build checked the index */
    u16 count;                   /* the index's terms */
    u32 term_at, pool_at;        /* the terms (u16 each), the rows' lists of term indices */
    u16 msg_line, msg_none;      /* E_makeshop: the key bar of a search (its query in the string slot), the notice of
                                    one that found nothing */
    u8 shown, pad[3];            /* the query's characters the key bar shows (curated) */
    struct search_list lists[SEARCH_LISTS];
};
_Static_assert(sizeof(struct search_list) == 8 && sizeof(struct search_index) == 60 + 8 * SEARCH_LISTS,
               "search_index.py HEADER, LIST");
#define ORDER_EVERY 0x8000
#define ORDER_RELIC 0x4000       /* a relic: on the Relics screens (layered_ui.relics) and no other */
#define ORDER_POSITION 0x3FFF
_Static_assert(__builtin_offsetof(struct rules, zone_at) == 332, "layered_rules.py HEADER");
_Static_assert(__builtin_offsetof(struct rules, messages) == 372, "layered_rules.py HEADER");
_Static_assert(__builtin_offsetof(struct rules, unlock) == 396 && __builtin_offsetof(struct rules, armor_bits) == 600
               && sizeof(struct rules) == 628, "layered_rules.py HEADER");
_Static_assert(sizeof(struct recipe) == 16 && sizeof(struct felyne_row) == 8, "records");
extern const u8 layered_rules[] __attribute__((aligned(4)));
#define R ((const struct rules *)layered_rules)

/* ----- the item box's line: layered_box.c (resident) <-> layered_menu.c (town) ------------------------------------- */

#define MENU_STATE 0             /* the box menu (scene + 0xE8B8): FUN_009c9ee0's state, */
#define MENU_KIND 2              /* the box's kind (0 the 7-row frame, else the 4-row one), */
#define MENU_LINE 6              /* the cursor's line, */
#define MENU_CHOICE 7            /* the cursor's choice in a line's choices, */
#define MENU_COLUMN 9            /* the column the cursor is in (0 the lines, 1 a line's choices), */
#define MENU_COUNT 0xA           /* the lines, */
#define MENU_CHOICES 0xB         /* the choices of the line opened, */
#define MENU_FRAME 0x1D54        /* the frame object FUN_00589bf0 sets up (+0: bit HELP_SHOWN, the help line drawn), */
#define NO_LINE 0xFF
#define SETS_LINE 5              /* the game's Equipment Sets line (layered_sets.c) */
#define APPEARANCE_LINE 6        /* the game's Change Appearance line and its choices: */
#define REMOVE_CHOICE 5          /* the game's five, then ours, Remove Layered Gear (layered_box.c), */
#define APPEARANCE_CHOICES 6     /* six in all */
#define BR (&D->screen.box_row)
/* The line of this menu, or 0: set by its opener, and still the last of its lines. */
RESIDENT const struct fg_box_line *box_line_of(const u8 *menu);
RESIDENT u32 layered_box_is_line(const u8 *menu, u32 line);
/* Line 5's column (Equipment Sets) as Layered Sets and Combined Sets want it: after the game's commands of the box menu,
   `shown` when the column was shown, `cursor` when its cursor moved (layered_sets.c) */
void sets_column_commands(u8 *menu, u32 shown, u32 cursor);
/* Line 5's word while it opens the type column ("Sets": its first type is the game's Equipment Sets), else 0 (the
   game's word stays; layered_sets.c) */
u32 sets_line_message(void);

/* ----- Layered Sets and Combined Sets: layered_sets_box.c (resident) <-> layered_sets.c (town) -------------------------- */

struct sets_ui {                 /* the variable layered_sets_ui */
    u8 column, type, list, pick; /* the box's line 5 column, the type picked, whose records the list reads, a Combined
                                    Set's register step (layered_sets.c COL_*, T_*, L_*, P_*) */
    u8 slot, equipment;          /* the Combined Set being registered: its slot, the equipment set picked */
    u8 second;                   /* Unregister: the slot the second question is about */
    u8 panel;                    /* a Combined list's top-left panels (layered_sets.c PANEL_*) */
    u8 preview;                  /* the preview: layered_sets.c PV_* bits */
    u8 notice;                   /* a word for the list's next help line: layered_sets.c SM_* + 1, 0 none */
    u8 naming;                   /* a Combined Set just registered: its name's keyboard (layered_sets.c NAMING_*) */
    u8 rows_hidden;              /* the pieces panel's rows a Layered list hid (a bit per row), shown again after it */
    u32 menu;                    /* the box menu of the list up */
    u32 cleared[2];              /* equipment sets the game cleared while no sets were at hand (a bit per set) */
    u16 count_text[3];           /* the second question's count (40 at most), the string slot's text (it keeps the
                                    address) */
    u8 cursor_was, pad;          /* a Combined list's set at the cursor at the last draw (0xFF: none yet) */
    u32 title_was;               /* the pieces panel title's box width before ours, the float's word, 0 none
                                    (layered_sets.c title_set) */
};
_Static_assert(sizeof(struct sets_ui) == 36, "layered_sets_ui size (game/executable/blocks.py)");
extern struct sets_ui layered_sets_ui;

/* ----- layered_selector.c <-> layered_forge.c (the town block) ------------------------------------------------------ */

/* The weapon of a lobby hunter's status: the one it was just asked to put on, else the one it wears. */
static inline const u8 *weapon_on(const u8 *status)
{
    return status + (*(const u16 *)(status + ST_WEAPON_IS_ASKED) ? ST_ASKED_WEAPON : ST_WEAPON);
}
/* A lobby hunter puts its pieces on again (as FUN_0065e31c does), the ones the game has just asked it to put on
   included, so the getters run with the looks of now. `weapon`: this one instead of its own, or 0. */
RESIDENT void hunter_reload(u32 hunter, const u8 *weapon);
/* a / b for the small numbers here: the ARM11 has no divide instruction and no library is linked. */
RESIDENT u32 small_divide(u32 a, u32 b);
RESIDENT void layered_clear(void *at, u32 size);
/* A byte copy, for addresses that need not be on a word (mem_copy needs them there). */
RESIDENT void layered_copy(void *to, const void *from, u32 size);
/* The screens: `mode`'s opens in the Smithy's state 3 (1 if it did); every frame, and the key presses, while on FORGE. */
int forge_open(u32 obj, u32 mode);
void forge_update(u32 obj);
/* The level to go back to has just been shown again (layered_selector.c): the screen is closed. */
void forge_back_to_menu(u32 obj);
void forge_shut(u32 obj);
void forge_preview_on(u32 obj, const int *rectangle);
void forge_preview_off(u32 obj);
void forge_preview_controls(u32 obj, u32 touch);   /* touch: the board's touch buttons count too */
u32 help_message(void);

static inline void play(u32 sound)
{
    sound_play(sound_control, sound);
}

#endif
