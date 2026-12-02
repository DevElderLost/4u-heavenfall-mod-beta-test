/* The START menu's rows for the touch screen's buttons (interface/mod_settings/touch_rows.py): Hunters for Hire,
Players and Hunter Search, under Mod Settings on the third page,
 * in every mode of the screens.
 *
 * The town's hub around the menu (B198): for as long as the START menu is open or closing the game keeps
 * the hub machine torn down (FUN_009c79d8 calls FUN_009bb54c each frame FUN_005e7108 is not 0: + 0x172D4 and + 0x172D5
 * 0, its panels closed), and once the menu is gone it sets it up again (in the free walk, + 0x9788 0, with + 0x97CC 0):
 * offline back on the map (state 2), in a room with the members' panel (state 0 -> 0x13 -> 0x14, FUN_009bba14). So the
 * page never sees the hub: the town's rows follow what the hub and its first button will be once the menu is gone, and
 * a panel counts as open when it was open on the last frame before the menu (touch_rows_frame keeps the hub's state of
 * the frames the menu is not busy).
 *
 * The page (touch_page, from mod_menu_page each frame FUN_005e8050 runs): after Mod Settings, the rows usable now and
 * nothing else, packed, each with its game's name; the placeholder fills the page's other lines. The game's own
 * conditions decide:
 *   - Hunters for Hire: the town (the menu's context and the game control's scene), its free walk (+ 0x9788 0, + 0x97CC
 *     0: the hub set up again after the menu), the touch menu's buttons lit (FUN_00a40520, which FUN_009c79d8 and
 *     FUN_009f5388 test) and offline (the touch menu's first button opens it then: FUN_009f5388, `!FUN_002b5ac8 ||
 *     !FUN_002b1040` -> state 0x11);
 *   - Players: the same, in a local or an online room (FUN_002b1040 1 or 2 -> state 0x13);
 *   - Hunter Search: the touch bar has its button (kind 4 in slot 1 or 5, the two slots FUN_002951fc's case 4 takes a
 *     tap on), and in slot 1 FUN_002b45a4 allows it (Solo only), as the button's light there.
 *
 * A on a row (touch_pick) closes the menu, and the row's screen opens once it is gone (FUN_005e716c is 0), through the
 * game's own path: touch_rows_frame writes the hub's state as the touch menu's first button does, with its sound, once
 * the hub is back and takes a tap (in a room the game opens the members' panel itself, and the pick ends there), and
 * touch_bar_inject (FUN_002951fc, before its buttons' switch) records a tap on the bar's Hunter Search button, which the
 * game's case 4 takes with its own tests.
 *
 * Hunters for Hire opens as a menu (the hire menu, hire_menu): the menu, open or not, has closed the panel, so the row
 * always opens it again. While it is up the hunter stands still, as while a finger is on the panel (the touch bar's
 * flag 8, FUN_0029df44, which FUN_002c5470 reads: the hunter's pad copy wiped), and the panel's own touch feedback is the
 * cursor: Up and Down step through the shown hunters and Move to Hall (unless greyed), the chosen one held as a finger
 * holds it (FUN_00ba1fe8's press, then its hold); A is a tap on it (a hunter's Guild Card, which the game opens itself:
 * + 0x9788 0x1F while it is up, the menu waits) or does what Move to Hall does; B closes the panel as the touch menu's
 * first button does on it (FUN_009f5388). A real touch on the rows ends the menu and is the game's.
 *
 * Players: with its panel open when the menu opened, A opens a small list of what only a touch reached there
 * (touch_list_*): the members' names (Player Info; the same name again shows the equipment, as a second tap on the card
 * does) and Close. A on its row closes the menu too, and the choice runs once it is gone: a member's name is a tap on
 * his card once the game has the members' panel back (touch_members_hit), and its Close does what the first button
 * does on the open panel (FUN_009f5388). In Hunter Search the bar's switch (kind 10, FUN_0028f99c) also takes a press of
 * the curated button (X).
 *
 * A pick waits at most the curated frames for its screen; past them it plays the error sound and is dropped.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM, a unit of the block mod_settings_code); the game's
 * functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#include "touch_rows.h"
#include "../../game/executable/save_layout.h"     /* SAVE_OBJ */

#define NO_ACTION 0xFF          /* FUN_00600658: a line with no action */
#define PAGE_LINES 8            /* the page's line table: 8 of (file, message) */
#define TOWN 2                  /* the menu's context (+5) and the game control's scene (+0x2B) in the town */
#define M_CONTEXT 5
#define GAME_SCENE 0x2B

enum { TOUCH_HIRE, TOUCH_PLAYERS, TOUCH_SEARCH };
enum { PENDING_NONE, PENDING_OPEN, PENDING_CLOSE, PENDING_INFO, PENDING_SEARCH };
enum { ROW_NAME, ROW_CLOSE };

/* The lobby scene (*0xEDBE90) */
#define HUB_READY 0x172D4       /* u8: the hub machine (FUN_009bba14) is set up */
#define HUB_STATE 0x172D5       /* u8: its state */
#define HUB_BACK 1              /* ... back to idle: the touch menu set up again */
#define HUB_IDLE 2              /* ... the hunter walks, the touch menu's taps are taken (FUN_009f5388) */
#define HUB_HIRE_OPEN 0x11      /* ... Hunters for Hire's panel is built (FUN_00a09d70) */
#define HUB_HIRE 0x12           /* ... and runs (FUN_00a1115c) */
#define HUB_MEMBERS_OPEN 0x13   /* ... Players' panel is built (FUN_009fc5fc) */
#define HUB_MEMBERS 0x14        /* ... and runs */
#define HUB_MAP 0xF             /* ... the World Map (FUN_009f5388's second button), back to + 0x172D6 after it */
#define HUB_STAGE 0x17308       /* u8: the stage the touch menu's map was set up for */
#define LOBBY_MODE 0x9788       /* u8: the interaction mode, 0 none (the free walk: the only one the hub runs in) */
#define SETUP_LOCK 0x97CC       /* u8: not 0 keeps the hub from being set up (FUN_009c79d8) */
#define INPUT_LOCK 0x97D6       /* u16: 0, no input lock */
#define MOVE_LOCK 0x97C6        /* u8: not 0 greys Move to Hall */
#define MEMBERS_SHOWN 0x97AB    /* u8: Player Info is up */
#define MEMBERS_GROUPS 0x171C0  /* the members' panel's groups, its frame first */
#define MEMBERS_VIEW 0x17310    /* u8: 0 the cards, 1 a member's Player Info, 2 his equipment */
#define MEMBERS 0x17320         /* the members' cards, 16 bytes each: the hunter (FUN_00a6eea0 fills them each frame) */
#define MEMBER_FLAGS 0x1732C    /* ... u32 flags: MEMBER_NO_CARD, a card that takes no tap */
#define MEMBER_SIZE 0x10
#define MEMBER_SLOTS 4
#define MEMBER_NO_CARD 8
#define HIRE_ROWS 0x16528       /* the hired hunters' rows' touch object (FUN_00d90538's first argument) */
#define HIRE_GUI 0x171C4        /* the hire panel's GUI: its 7 groups first (FUN_009f5388 hides them on the close) */
#define HIRE_GROUPS 7

/* The hire panel's GUI (FUN_00a1115c) */
#define GUI_ROW_PRESS 0x484     /* the rows' press and hold animations, played on a row's group */
#define GUI_ROW_HOLD 0x488
#define GUI_MOVE_PRESS 0x48C    /* Move to Hall's */
#define GUI_MOVE_HOLD 0x490
#define GUI_MOVE_GROUP 0x23C    /* Move to Hall's group: + 4 its node, whose + 8 is its pane, + 0xC its redraw entry */
#define PANE_COLOR 0x18         /* the colour FUN_00a1115c gives Move to Hall's pane back once a touch ends */
#define MOVE_COLOR 0xFFB8C6D2u
#define REDRAW 0x12             /* a redraw entry's mark (3: draw again) */

/* A touch object's code (FUN_00d90538's; FUN_00ba1fe8 plays the button's feedback from it) */
#define HIT_NONE 0x8000
#define HIT_PRESS 0x4000        /* a finger put down on the button: the press */
#define HIT_HOLD 0x1000         /* held on it, the press not over: its end starts the hold (FUN_00ba1fe8 gives 2) */
#define HIT_HELD 0x2000         /* held, the hold playing */
#define HIT_RELEASED 0x800      /* lifted on it (with TAP, the button's action) */
#define HIT_OFF 0x8100          /* the finger gone off the button: the feedback ends */
#define HIT_LONG 0x40           /* the touch object's + 0x24: the hold is playing (FUN_00a1115c sets it on a 2) */
#define HIT_FLAGS 0x24
#define FEEDBACK_HOLD 2         /* FUN_00ba1fe8's answers: the hold started; */
#define FEEDBACK_ENDED 4        /* the feedback ended, */
#define FEEDBACK_TAPPED 5       /* the button tapped */
#define HIRE_TOUCH 8            /* the touch bar's flags (0x109BD31): the hire panel touched (FUN_00a1115c's own bit) */
#define NO_ENTRY 0xFF
#define MEMBER_CARDS 0x165B8    /* the members' cards' touch object (FUN_00d90b3c's) */

/* A hunter (the player's: *0x109EB00; a member's card) */
#define HUNTER_STATUS 0xE30     /* its status record */
#define STATUS_STATE 0x30       /* u8: 1 or 3 with FUN_002c5654 greys Move to Hall */
#define STATUS_CARD 0x2C        /* its card's data: the name at CARD_NAME */
#define CARD_NAME 0x18

/* The save (*0xFCF7EC): the hired hunters */
#define SAVE_HIRED SAVE_OBJ(0xECB8)
#define HIRED_SIZE 0x70
#define HIRED_COUNT 3
#define HIRED_STATE 0x6C        /* u8: more than 1, the panel shows him (FUN_00a1115c) */
#define HIRED_NAME 0x54         /* u16 text */
#define NAME_MAX 12             /* the room a name has in both records */

/* What FUN_00a1115c's Move to Hall does */
#define MOVE_STAGE 1            /* lobby_stage: greys the button */
#define MOVE_PLACE 1            /* FUN_00a12f20's place */
#define MOVE_CUE 1              /* FUN_00aa6b3c's */

/* The touch bar (0x109A350) */
#define BAR_KINDS 0xB4          /* u8 a slot: its button's kind */
#define BAR_SLOTS 7
#define BAR_LOCKS 0xC2          /* u16 two masks: 1 << kind, no tap taken */
#define BAR_LOCKS_MORE 0xC4
#define BAR_HIT 0xCC            /* u16: the tap FUN_002951fc recorded this frame (0x8000 none) */
#define BAR_HIT_KIND 0xCE       /* u8: its button's kind */
#define KIND_SEARCH 4           /* Hunter Search's button */
#define KIND_SWITCH 10          /* the switch in Hunter Search (FUN_0028f99c) */
#define SEARCH_SLOT 1           /* the town's slot of the button: lit with FUN_002a2c54 and FUN_002b45a4 */
#define SEARCH_SLOT_OTHER 5     /* the other slot it has: lit with FUN_002a2c54 */
#define PAD_HELD 0x8C           /* the pad object (*0x10572E0): the raw buttons held */
#define PAD_PRESSED 0x348       /* ... the GUI's buttons pressed this frame (the menus' set) */
#define GUI_UP 0x1
#define GUI_DOWN 0x2
#define GUI_A 0x10
#define GUI_B 0x20

#define TAP 0x200               /* a hit test's code: released on the button whose index is in the low byte */
#define CLICK 0x8D              /* FUN_0030013c: the touch menu's click */
#define SOUND_DECIDE 1          /* FUN_0031294c */
#define SOUND_ERROR 3
#define SOUND_CURSOR 4
#define MEMBERS_HINT 4          /* FUN_002a03b4's bit the members' panel clears on its close */

struct touch_rows_data {        /* touch_rows.py rows_data, from the curated mod_settings.json touch_rows */
    u16 names[TOUCH_KINDS];     /* the rows' messages (the game's names, copied into the menu's file) */
    u16 helps[TOUCH_KINDS];     /* their descriptions */
    u16 list_help;              /* the members' list's description */
    u16 name_row;               /* "{slot}": a name */
    u16 close;                  /* Close */
    u16 wait_frames;            /* how long a pick waits for its screen */
    u32 switch_button;          /* the raw button (pad + 0x8C) of Hunter Search's switch */
};
_Static_assert(sizeof(struct touch_rows_data) == 24, "touch_rows.py DATA_SIZE");

struct touch_rows_state {
    u16 lines[PAGE_LINES][2];   /* the page's line table */
    u8 actions[4];              /* the action of the page's rows 1 on */
    u8 rows;                    /* the touch rows on the page */
    u8 pending;                 /* PENDING_*: what runs once the menu is closed */
    u8 arg;                     /* a member's slot; for PENDING_OPEN and PENDING_CLOSE the panel's row */
    u8 list;                    /* the panel of the list (TOUCH_PLAYERS) */
    u8 count;                   /* the list's rows */
    u8 beside;                  /* the page's row the list stands beside */
    u8 switch_held;             /* the switch's button was held at the touch bar's last update */
    u8 panel;                   /* the hub's state on the last frame the menu was not busy (0: no hub) */
    u8 kinds[TOUCH_LIST_ROWS];  /* each row's ROW_* */
    u8 args[TOUCH_LIST_ROWS];   /* a name row's hunter */
    u16 wait;                   /* frames since the pick */
    u8 menu;                    /* the hire panel is a menu */
    u8 cursor;                  /* its entry: a shown hunter's row, then Move to Hall */
    u8 held;                    /* the entry whose touch feedback plays, NO_ENTRY none */
    u8 ready;                   /* the hub took input on the menu's last frame */
    u8 move_hold;               /* Move to Hall's hold is playing */
};
_Static_assert(sizeof(struct touch_rows_state) == 62, "blocks.py TOUCH_ROWS_STATE_SIZE");
_Static_assert(__builtin_offsetof(struct touch_rows_state, menu) == 56, "test_mod_mailbox.py TOUCH_MENU");

extern const struct touch_rows_data touch_rows_data;
extern struct touch_rows_state touch_rows_state;

extern char *game_control, *lobby_scene, *pad_control, *save_control, *player_hunter;
extern void *sound_control;
extern char touch_bar[];

int game_online_4u(const char *game);                   /* FUN_002b5ac8 */
int online_mode(const char *game);                      /* FUN_002b1040: 0 none, 1 a local room, 2 online */
int hunter_search_allowed(const char *game);            /* FUN_002b45a4 */
int touch_bar_ready(void);                              /* FUN_002a2c54: the bar's buttons are lit */
int start_menu_busy(void);                              /* FUN_005e716c: the START menu is open or closing */
int lobby_town_active(char *scene);                     /* FUN_00a40520 */
int lobby_stage(const char *game);                      /* FUN_002b5ad8 */
int hunter_in_action(const char *hunter);               /* FUN_002c5654 */
u32 hit_rows(void *rows, const u32 *ids, int count);    /* FUN_00d90538 */
u32 hit_cards(void *cards, const u32 *ids, int count);  /* FUN_00d90b3c */
void lobby_move(char *scene, int place, int zero);      /* FUN_00a12f20 */
void lobby_sound(char *scene, int cue);                 /* FUN_00aa6b3c */
void group_show(void *group, int shown);                /* FUN_00ae53e0 */
void info_card_close(int view);                         /* FUN_0026da70 */
void info_equip_close(int view);                        /* FUN_005f6778 */
void touch_flags_clear(int bits);                       /* FUN_002a03b4 */
void touch_flags_set(int bits);                         /* FUN_0029df44 */
int button_feedback(u32 hit, void *press, void *hold, void *group, int zero);  /* FUN_00ba1fe8 */
void hub_menu_setup(char *scene);                       /* FUN_00a2e76c */
void hub_buttons_setup(char *scene);                    /* FUN_00a4ef38 */
void town_map_show(char *scene);                        /* FUN_00a407f8 */
void town_map_place(char *scene, int stage);            /* FUN_00a13270 */
void town_map_label(char *scene, int stage);            /* FUN_00a136c0 */
void town_map_icons(char *scene, int stage);            /* FUN_009dabb8 */
void lobby_click(void *control, int sound);             /* FUN_0030013c */
void sound_play(void *control, int sound);              /* FUN_0031294c */

static char *pointer_at(const char *object, int at)
{
    return *(char *const *)(object + at);
}

static u32 word_at(const char *object, int at)
{
    return *(const u32 *)(object + at);
}

static u16 half_at(const char *object, int at)
{
    return *(const u16 *)(object + at);
}

static void play(int sound)
{
    if (sound_control != 0)
        sound_play(sound_control, sound);
}

/* ---- the conditions */

/* The town's lobby scene, or 0 */
static char *town(void)
{
    char *game = game_control;

    return game != 0 && game[GAME_SCENE] == TOWN ? lobby_scene : 0;
}

/* The town's hub machine, set up: its scene, or 0 (never while the START menu is open or closing: the game keeps it
   torn down then) */
static char *hub(void)
{
    char *scene = town();

    return scene != 0 && scene[HUB_READY] != 0 ? scene : 0;
}

/* The panel the touch menu's first button opens now: TOUCH_HIRE offline, TOUCH_PLAYERS in a room, -1 for none */
static int first_button(void)
{
    const char *game = game_control;
    int mode;

    if (!game_online_4u(game) || (mode = online_mode(game)) == 0)
        return TOUCH_HIRE;
    return mode == 1 || mode == 2 ? TOUCH_PLAYERS : -1;
}

static int panel_state(int kind)
{
    return kind == TOUCH_HIRE ? HUB_HIRE : HUB_MEMBERS;
}

/* The touch menu takes a tap on its first button (FUN_009f5388's tests, as single_screen_world_map.s "walks freely") */
static int hub_takes(char *scene, int state)
{
    return scene[HUB_STATE] == state && scene[LOBBY_MODE] == 0 && half_at(scene, INPUT_LOCK) == 0 &&
           lobby_town_active(scene);
}

/* The bar's slot holding a button of `kind` (slots 1 and 5 for Hunter Search, as case 4 takes them), or -1 */
static int bar_slot(int kind)
{
    int slot;

    if (kind == KIND_SEARCH)
        return touch_bar[BAR_KINDS + SEARCH_SLOT] == KIND_SEARCH ? SEARCH_SLOT
             : touch_bar[BAR_KINDS + SEARCH_SLOT_OTHER] == KIND_SEARCH ? SEARCH_SLOT_OTHER : -1;
    for (slot = 0; slot < BAR_SLOTS; slot++)
        if (touch_bar[BAR_KINDS + slot] == kind)
            return slot;
    return -1;
}

static int bar_locked(int kind)
{
    return ((half_at(touch_bar, BAR_LOCKS) | half_at(touch_bar, BAR_LOCKS_MORE)) & (1u << kind)) != 0;
}

/* A town's row, drawn while the menu has the hub torn down: the hub will be set up again once the menu is gone (the
   free walk, FUN_009c79d8's lock clear) and its first button, lit (FUN_00a40520), opens this row's panel */
static int row_usable(const char *menu, int kind)
{
    char *scene;
    int slot;

    if (kind == TOUCH_SEARCH) {
        slot = bar_slot(KIND_SEARCH);
        return slot == SEARCH_SLOT_OTHER || (slot == SEARCH_SLOT && hunter_search_allowed(game_control));
    }
    if (menu[M_CONTEXT] != TOWN || (scene = town()) == 0 || scene[LOBBY_MODE] != 0 || scene[SETUP_LOCK] != 0)
        return 0;
    return lobby_town_active(scene) && first_button() == kind;
}

/* FUN_00a1115c's greyed Move to Hall */
static int move_blocked(char *scene)
{
    const char *hunter = player_hunter;
    u8 state;

    if (!lobby_town_active(scene) || lobby_stage(game_control) == MOVE_STAGE || scene[MOVE_LOCK] != 0)
        return 1;
    if (hunter == 0 || pointer_at(hunter, HUNTER_STATUS) == 0)
        return 0;
    state = (u8)pointer_at(hunter, HUNTER_STATUS)[STATUS_STATE];
    return (state == 1 || state == 3) && hunter_in_action(hunter);
}

/* ---- the page */

int touch_page(const char *menu, const u16 *first, int file, int placeholder)
{
    struct touch_rows_state *state = &touch_rows_state;
    int kind, line, rows = 0;

    state->lines[0][0] = first[0];
    state->lines[0][1] = first[1];
    for (kind = 0; kind < TOUCH_KINDS; kind++) {
        if (!row_usable(menu, kind))
            continue;
        state->actions[rows++] = (u8)(TOUCH_ACTION + kind);
        state->lines[rows][0] = (u16)file;
        state->lines[rows][1] = touch_rows_data.names[kind];
    }
    for (line = rows + 1; line < PAGE_LINES; line++) {
        state->lines[line][0] = (u16)file;
        state->lines[line][1] = (u16)placeholder;
    }
    state->rows = (u8)rows;
    return rows;
}

const void *touch_lines(void)
{
    return touch_rows_state.lines;
}

int touch_line_action(int row)
{
    return row >= 1 && row <= touch_rows_state.rows ? touch_rows_state.actions[row - 1] : NO_ACTION;
}

int touch_help(int action)
{
    return touch_rows_data.helps[action - TOUCH_ACTION];
}

/* ---- the lists */

static int name_length(const u16 *name)
{
    int length = 0;

    while (length < NAME_MAX && name[length] != 0)
        length++;
    return length;
}

static void list_add(int kind, int arg)
{
    struct touch_rows_state *state = &touch_rows_state;

    if (state->count < TOUCH_LIST_ROWS) {
        state->kinds[state->count] = (u8)kind;
        state->args[state->count] = (u8)arg;
        state->count++;
    }
}

static const u16 *hired_name(int row)
{
    const char *hired = save_control != 0 ? save_control + SAVE_HIRED : 0;
    int entry, shown = 0;

    for (entry = 0; hired != 0 && entry < HIRED_COUNT; entry++) {
        const char *one = hired + entry * HIRED_SIZE;

        if ((u8)one[HIRED_STATE] > 1 && shown++ == row)
            return (const u16 *)(one + HIRED_NAME);
    }
    return 0;
}

static const u16 *member_name(char *scene, int slot)
{
    const char *hunter = pointer_at(scene, MEMBERS + slot * MEMBER_SIZE);
    const char *status, *card;

    if (hunter == 0 || (word_at(scene, MEMBER_FLAGS + slot * MEMBER_SIZE) & MEMBER_NO_CARD) != 0)
        return 0;
    status = pointer_at(hunter, HUNTER_STATUS);
    card = status != 0 ? pointer_at(status, STATUS_CARD) : 0;
    return card != 0 ? (const u16 *)(card + CARD_NAME) : 0;
}

/* The members' panel's list: the members whose card takes a tap, Close */
static void build_list(char *scene)
{
    struct touch_rows_state *state = &touch_rows_state;
    int row;

    state->list = TOUCH_PLAYERS;
    state->count = 0;
    for (row = 0; row < MEMBER_SLOTS; row++)
        if (member_name(scene, row) != 0)
            list_add(ROW_NAME, row);
    list_add(ROW_CLOSE, 0);
}

static void wait_for(int pending, int arg)
{
    touch_rows_state.pending = (u8)pending;
    touch_rows_state.arg = (u8)arg;
    touch_rows_state.wait = 0;
}

/* A on a row: Hunter Search, Hunters for Hire (always opened again, as the menu: the START menu closed it) and the
   members' panel closed when the menu opened wait for the menu to go; the members' panel open then (the menu has closed
   it since) gives its list */
int touch_pick(int action)
{
    struct touch_rows_state *state = &touch_rows_state;
    int kind = action - TOUCH_ACTION, row;
    char *scene = town();

    if (kind == TOUCH_SEARCH) {
        wait_for(PENDING_SEARCH, 0);
        return 0;
    }
    if (kind == TOUCH_HIRE || scene == 0 || state->panel != panel_state(kind)) {
        wait_for(PENDING_OPEN, kind);
        return 0;
    }
    for (row = 0; row < state->rows; row++)
        if (state->actions[row] == action)
            state->beside = (u8)(row + 1);
    build_list(scene);
    return state->count;
}

int touch_list_count(void)
{
    return touch_rows_state.count;
}

int touch_list_beside(void)
{
    return touch_rows_state.beside;
}

int touch_list_help(void)
{
    return touch_rows_data.list_help;
}

int touch_list_row(int row, const u16 **name, int *length)
{
    const struct touch_rows_state *state = &touch_rows_state;
    const u16 *text = 0;
    char *scene = lobby_scene;

    *name = 0;
    *length = 0;
    if (state->kinds[row] == ROW_CLOSE)
        return touch_rows_data.close;
    if (scene != 0)
        text = member_name(scene, state->args[row]);
    if (text != 0) {
        *name = text;
        *length = name_length(text);
    }
    return touch_rows_data.name_row;
}

void touch_list_choose(int row)
{
    const struct touch_rows_state *state = &touch_rows_state;
    int kind = state->kinds[row];

    if (kind == ROW_CLOSE)
        wait_for(PENDING_CLOSE, state->list);
    else
        wait_for(PENDING_INFO, state->args[row]);
}

/* ---- once the menu is closed */

static void done(void)
{
    touch_rows_state.pending = PENDING_NONE;
}

/* What the touch menu's first button does on an open panel (FUN_009f5388, 0x9F5B60): the members' frame hidden and a
   member's Player Info closed, or the hire panel's 7 groups hidden; the hub back to idle, the touch menu and its map
   set up again, the click */
static void close_panel(char *scene)
{
    char *groups;
    int stage, group;

    if (scene[HUB_STATE] == HUB_MEMBERS) {
        groups = pointer_at(scene, MEMBERS_GROUPS);
        if (groups != 0 && pointer_at(groups, 0) != 0)
            group_show(pointer_at(groups, 0), 0);
        if (scene[MEMBERS_VIEW] == 1)
            info_card_close(1);
        else if (scene[MEMBERS_VIEW] == 2)
            info_equip_close(2);
        scene[MEMBERS_SHOWN] = 0;
        touch_flags_clear(MEMBERS_HINT);
    } else if (scene[HUB_STATE] == HUB_HIRE && (groups = pointer_at(scene, HIRE_GUI)) != 0) {
        for (group = 0; group < HIRE_GROUPS; group++)
            if (pointer_at(groups, group * 4) != 0)
                group_show(pointer_at(groups, group * 4), 0);
    }
    scene[HUB_STATE] = HUB_BACK;
    hub_menu_setup(scene);
    hub_buttons_setup(scene);
    town_map_show(scene);
    stage = lobby_stage(game_control);
    town_map_place(scene, stage);
    town_map_label(scene, stage);
    town_map_icons(scene, stage);
    scene[HUB_STAGE] = (char)stage;
    if (sound_control != 0)
        lobby_click(sound_control, CLICK);
}

/* The touch menu's first button opens `kind`'s panel now, as a tap on it would: its state and the button's sound */
static int open_panel(char *scene, int kind)
{
    if (!hub_takes(scene, HUB_IDLE) || first_button() != kind)
        return 0;
    scene[HUB_STATE] = kind == TOUCH_HIRE ? HUB_HIRE_OPEN : HUB_MEMBERS_OPEN;
    play(SOUND_DECIDE);
    return 1;
}

/* ---- Hunters for Hire as a menu */

#define MOVE_ENTRY HIRED_COUNT  /* the held entry of Move to Hall (the rows are 0 to 2) */

/* The hunters the panel shows (FUN_00a1115c: those of state over 1, in order) */
static int hire_hunters(void)
{
    int rows = 0;

    while (rows < HIRED_COUNT && hired_name(rows) != 0)
        rows++;
    return rows;
}

static void menu_start(void)
{
    struct touch_rows_state *state = &touch_rows_state;

    state->menu = 1;
    state->cursor = 0;
    state->held = NO_ENTRY;
    state->ready = 0;
    state->move_hold = 0;
}

/* Move to Hall's touch feedback, as FUN_00a1115c plays it for a finger on the button (0xA119EC): the hold noted, the
   pane's colour given back once it ends */
static void move_feedback(char *scene, u32 hit)
{
    char *gui = pointer_at(scene, HIRE_GUI), *node, *pane, *redraw;
    int answer;

    if (gui == 0)
        return;
    answer = button_feedback(hit, pointer_at(gui, GUI_MOVE_PRESS), pointer_at(gui, GUI_MOVE_HOLD), gui + GUI_MOVE_GROUP,
                             0);
    if (answer == FEEDBACK_HOLD) {
        touch_rows_state.move_hold = 1;
    } else if ((answer == FEEDBACK_ENDED || answer == FEEDBACK_TAPPED) &&
               (node = pointer_at(gui, GUI_MOVE_GROUP + 4)) != 0) {
        if ((pane = pointer_at(node, 8)) != 0)
            *(u32 *)(pane + PANE_COLOR) = MOVE_COLOR;
        if ((redraw = pointer_at(node, 0xC)) != 0)
            redraw[REDRAW] = 3;
    }
}

/* The cursor's feedback, one change a frame: the entry held before let go (a row's by the code this hit test gives
   back, FUN_00a1115c's FUN_00ba1fe8 and FUN_005a0608 do it), then the cursor's entry pressed and held as a finger does */
static u32 menu_feedback(char *scene, char *rows, int target)
{
    struct touch_rows_state *state = &touch_rows_state;
    int held = state->held;

    if (held == target) {
        if (target == MOVE_ENTRY)
            move_feedback(scene, state->move_hold ? HIT_HELD : HIT_HOLD);
        else if (target != NO_ENTRY)
            return ((u8)rows[HIT_FLAGS] & HIT_LONG ? HIT_HELD : HIT_HOLD) | target;
        return HIT_NONE;
    }
    if (held != NO_ENTRY && held != MOVE_ENTRY) {
        state->held = NO_ENTRY;
        return HIT_OFF | held;
    }
    if (held == MOVE_ENTRY)
        move_feedback(scene, HIT_OFF);
    state->held = (u8)target;
    if (target == MOVE_ENTRY) {
        state->move_hold = 0;
        move_feedback(scene, HIT_PRESS);
    } else if (target != NO_ENTRY) {
        rows[HIT_FLAGS] = (char)(rows[HIT_FLAGS] & ~HIT_LONG);
        return HIT_PRESS | target;
    }
    return HIT_NONE;
}

/* The hire menu's frame, from the panel's hit test (FUN_00a1115c, the START menu gone): the hunter still (the touch
   bar's flag of a finger on the panel), the pad's Up, Down, A and B once the hub took input on this frame and the last
   (a card shown, + 0x9788 0x1F, and the frame it closes on keep them from the panel), the cursor's feedback; what it
   gives back is the rows' code FUN_00a1115c goes on with */
static u32 hire_menu(char *scene, char *rows, u32 hit)
{
    struct touch_rows_state *state = &touch_rows_state;
    int hunters = hire_hunters(), entries = hunters + !move_blocked(scene), target;
    int ready = scene[LOBBY_MODE] == 0 && half_at(scene, INPUT_LOCK) == 0 && lobby_town_active(scene);
    u32 pressed = ready && state->ready && pad_control != 0 ? word_at(pad_control, PAD_PRESSED) : 0;

    state->ready = (u8)ready;
    if (hit != HIT_NONE) {                      /* a finger on the rows: the game's */
        state->menu = 0;
        return hit;
    }
    touch_flags_set(HIRE_TOUCH);
    if (!ready)
        return HIT_NONE;
    if (state->cursor >= entries)
        state->cursor = (u8)(entries > 0 ? entries - 1 : 0);
    target = entries == 0 ? NO_ENTRY : state->cursor < hunters ? state->cursor : MOVE_ENTRY;
    if (pressed & GUI_B) {
        wait_for(PENDING_CLOSE, TOUCH_HIRE);    /* closed in touch_rows_frame, as the first button does */
        state->menu = 0;
        return menu_feedback(scene, rows, NO_ENTRY);
    }
    if (pressed & GUI_A && target != NO_ENTRY && state->held == target) {
        if (target != MOVE_ENTRY) {
            state->held = NO_ENTRY;
            return TAP | HIT_RELEASED | target; /* the panel's tap: the game opens his card, with its sound */
        }
        move_feedback(scene, TAP | HIT_RELEASED);
        state->held = NO_ENTRY;
        state->menu = 0;
        lobby_sound(scene, MOVE_CUE);           /* what the panel's Move to Hall does (0xA11A2C) */
        lobby_move(scene, MOVE_PLACE, 0);
        play(SOUND_DECIDE);
        return HIT_NONE;
    }
    if (pressed & (GUI_UP | GUI_DOWN) && entries > 1) {
        if (pressed & GUI_UP)
            state->cursor = (u8)(state->cursor == 0 ? entries - 1 : state->cursor - 1);
        else
            state->cursor = (u8)(state->cursor + 1 == entries ? 0 : state->cursor + 1);
        target = state->cursor < hunters ? state->cursor : MOVE_ENTRY;
        play(SOUND_CURSOR);
    }
    return menu_feedback(scene, rows, target);
}

/* Hunters for Hire runs as a menu (the hunter held still): what an Android build tells the app (mod_mailbox.h
   SCREEN_HIRE_MENU, B235) */
int touch_rows_hire_menu(void)
{
    return touch_rows_state.menu != 0;
}

/* mod_frame, each frame in every scene: while the menu is not busy, the hub's state the player sees (the panel a pick
   finds open); the hire menu ends with its panel; once the menu is gone, the pick's screen as soon as the hub is back
   and takes the tap. The ones a hook runs (a member's name, Hunter Search) only wait here */
void touch_rows_frame(void)
{
    struct touch_rows_state *state = &touch_rows_state;
    int pending = state->pending, busy = start_menu_busy();
    char *scene = hub();

    if (!busy)
        state->panel = scene != 0 ? (u8)scene[HUB_STATE] : 0;
    if (state->menu && (scene == 0 || (scene[HUB_STATE] != HUB_HIRE_OPEN && scene[HUB_STATE] != HUB_HIRE &&
                                       scene[HUB_STATE] != HUB_MAP)))
        state->menu = 0;
    if (pending == PENDING_NONE)
        return;
    if (++state->wait > touch_rows_data.wait_frames) {
        done();
        play(SOUND_ERROR);
        return;
    }
    if (busy || scene == 0)
        return;
    if (pending == PENDING_OPEN) {
        if (state->arg == TOUCH_PLAYERS && (scene[HUB_STATE] == HUB_MEMBERS_OPEN || scene[HUB_STATE] == HUB_MEMBERS)) {
            done();                             /* in a room the game opens it itself when it sets the hub up */
        } else if (open_panel(scene, state->arg)) {
            done();
            if (state->arg == TOUCH_HIRE)
                menu_start();
        }
    } else if (pending == PENDING_CLOSE && hub_takes(scene, panel_state(state->arg))) {
        close_panel(scene);
        done();
    }
}

/* FUN_00a1115c's hit test of the hired hunters' rows (0xA11938): the hire menu's, while it is up */
u32 touch_hire_hit(void *rows, const u32 *ids, int count)
{
    u32 hit = hit_rows(rows, ids, count);

    if (!touch_rows_state.menu || start_menu_busy())
        return hit;
    return hire_menu((char *)rows - HIRE_ROWS, rows, hit);
}

/* FUN_009bba14's hit test of the members' cards (0x9BC1C8, state 0x14): a chosen name is a tap on its card */
u32 touch_members_hit(void *cards, const u32 *ids, int count)
{
    struct touch_rows_state *state = &touch_rows_state;
    u32 hit = hit_cards(cards, ids, count);

    if (state->pending != PENDING_INFO || start_menu_busy())
        return hit;
    done();
    return TAP | state->arg;
}

static void record_tap(int kind, int slot)
{
    touch_bar[BAR_HIT_KIND] = (char)kind;
    *(u16 *)(touch_bar + BAR_HIT) = (u16)(TAP | slot);
}

/* FUN_002951fc, after it recorded this frame's tap and before its buttons' switch (stub_bar, 0x295844): Hunter Search
   picked from the menu is a tap on its button once it is lit; in Hunter Search a fresh press of the switch's button
   (its own edge, from the held word at each update) is a tap on the switch */
void touch_bar_inject(void)
{
    struct touch_rows_state *state = &touch_rows_state;
    const char *game = game_control, *pad = pad_control;
    int held = pad != 0 && (word_at(pad, PAD_HELD) & touch_rows_data.switch_button) != 0;
    int fresh = held && !state->switch_held, slot;

    state->switch_held = (u8)held;
    if (start_menu_busy())
        return;
    if (state->pending == PENDING_SEARCH) {
        slot = bar_slot(KIND_SEARCH);
        if (slot >= 0 && touch_bar_ready() && (slot != SEARCH_SLOT || hunter_search_allowed(game)) &&
            !bar_locked(KIND_SEARCH)) {
            record_tap(KIND_SEARCH, slot);
            done();
        }
        return;
    }
    if (fresh && game != 0 && game[GAME_SCENE] == TOWN && (slot = bar_slot(KIND_SWITCH)) >= 0 &&
        !bar_locked(KIND_SWITCH))
        record_tap(KIND_SWITCH, slot);
}
