/* Expeditions posted as quests: the Everwood's expedition (quests 45000-45002, one
 * per rank) posted to the Quest Board as a quest others in the group can join. The poster's record of the rank (0x108
 * bytes) and the rank's rare bit ride in the board post; every console that departs plays that record, with solo-style
 * progress in its own save (the result runs on each console's own save, as for any quest).
 *
 * The post is the game's generic board message (8 bytes: its id and the hub) extended to the header and the record
 * (0x110 bytes). The record is read from the group's view of the board as the quest starts and kept in the variable
 * expedition_post_state, which the quest's rare-bit asks (expedition_post_quest.c) read too; the save's own record and
 * rare bit are never written.
 *
 * Players without the option: the post is a Caravan quest (ids 45000-45002) to the board's per-member filter: it
 * reaches only the members who carry Multijugador total, and the quest
 * file of those ids is in the Hall's load list only on a console with the option (expedition_post.py).
 *
 * The game functions it changes (expedition_post.py; canonical addresses, the version maps carry them):
 *   0x243344  FUN_00242f48's `bl FUN_0023a3cc` (the board post)              -> expedition_post_send
 *   0x69B518  FUN_0069b504's `bl FUN_006aa194` (a quest starts)              -> expedition_start
 *   0x69B9FC  FUN_0069b504's `bl FUN_00c1e46c` (Low Rank's record)           -> expedition_record
 *   0x69BA28  FUN_0069b504's `bl FUN_00c1e46c` (High Rank's)                 -> expedition_record
 *   0x69BA54  FUN_0069b504's `bl FUN_00c1e46c` (G Rank's)                    -> expedition_record
 *   0xA36E04  FUN_00a36d34's `bl FUN_009ac3a4` (A on a Quest Board sheet)     -> expedition_join_gate
 *   0xA61D38  FUN_00a61a0c's `bl FUN_00a6c234` (the expedition window)        -> expedition_info_frame
 * (the quest's four rare-bit reads are expedition_post_quest.c's).
 *
 * The button (layout.py: the window's ui430 keeps the game's panes and gets a second button, a copy of Depart's frame
 * and text, and a copy of the cursor, both hidden): while a post is possible (the row at On, the layouts have the
 * button, and a room is up: the game's networked test) the block squeezes Depart with the fields of the game's panes
 * (place_panes: its null, its frame's null, the cursor and the touch region's rectangle, from the marks' two sets of
 * values), so the game's own touch handling stays Depart's. It adds the pad's way to the new button and its own touch
 * test: the D-pad's left and right move a cursor between Depart and the new button (the window opens with it on
 * Depart; the game's cursor pane is Depart's, the layout's copy the new button's, one hidden), and A presses whichever
 * the cursor is on (A on the new button, which the game takes for its Depart, is not one). A tap on the new button's
 * part of the window (its region is Depart's shifted by expedition_post_marks.post_offset) is a press of it too. A
 * press of the new button asks the game's own Yes / No window (the table's entry 0x66, Depart's prompt, its text
 * replaced by the curated question); Yes posts the window's expedition (the rank at scene + 0x1203B) to the Quest
 * Board and takes it as the Quest Counter does with a quest taken while a room is up (FUN_00242f48 and FUN_009bcfa0,
 * the counter's calls): the poster holds it, the gate offers it Depart and the members go with it; the game's depart
 * is not made and the map closes to the town. No goes back to the window, the cursor on the button.
 *
 * Where no post is possible (the row Off, offline, a game without the layouts' panes) the window is the game's own:
 * Depart has the game's size, place and touch region (the marks' own values, written back only if the squeeze had
 * changed them), the new button and its cursor are hidden, the game's cursor is never left hidden, and every function
 * is the game's own.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with expedition_post.ld).
 */

#include "expedition_post.h"
#include "../../interface/screen_kit/screen_kit.h"

#define NO_OPTION 0xFF            /* expedition_post.py NO_OPTION: the build has no row */

#define LANGUAGES 6               /* expedition_post.py: the data's texts, by GAME_LANGUAGE */
#define LABEL_CHARS 24
#define ASK_CHARS 48
#define PLACES 7                  /* expedition_post.py / layout.py PLACE_FIELDS: the fields of Depart's panes the block writes */

struct expedition_post_data {     /* the block expedition_post_data (expedition_post.py post_data) */
    u8 option;                    /* mod_options.py OPTION_IDS seamless_coop, NO_OPTION: no row */
    u8 pad[3];
};
_Static_assert(sizeof(struct expedition_post_data) == 4, "blocks.py expedition_post_data size");

struct expedition_post_marks {    /* the block expedition_post_marks (expedition_post.py marks_data) */
    u32 window_group;             /* name hashes: ui430_l_tansaku, */
    u32 button;                   /* its new button's null (ui430_g_post), */
    u32 text;                     /* its text pane, */
    u32 cursor;                   /* the game's cursor (on Depart), */
    u32 post_cursor;              /* and the new button's */
    float post_offset;            /* the new button's touch region lies this far (layout units) from Depart's */
    u8 layouts;                   /* 1: the run's layouts have the button (a run with the game's files) */
    u8 hubs[EXPEDITION_RANKS];    /* the hub an expedition's post is made for, by rank */
    u16 label[LANGUAGES][LABEL_CHARS];   /* the new button's text, 0-ended unless full */
    u16 ask[LANGUAGES][ASK_CHARS];       /* the question before a post, 0-ended unless full */
    u32 depart;                   /* Depart's null (g_botan_5) and its frame's null: name hashes, */
    u32 frame;
    float own[PLACES];            /* the game's values of the fields place_panes() writes (layout.py PLACE_FIELDS: Depart's
                                     x, the frame's x and scale x, the cursor's x and scale x, the touch region's left
                                     and right), */
    float squeezed[PLACES];       /* and the values with room for the new button */
};
_Static_assert(sizeof(struct expedition_post_marks) == 956, "blocks.py EXPEDITION_POST_MARKS_SIZE");

extern const struct expedition_post_data expedition_post_data;
extern const struct expedition_post_marks expedition_post_marks;
extern struct expedition_post_state expedition_post_state;
_Static_assert(sizeof(struct expedition_post_state) == 276, "blocks.py EXPEDITION_POST_STATE_SIZE");

/* The game's (blocks.py GAME_SYMBOLS) */
extern u8 *session_control;                                          /* the variable holding the session S */
extern u8 *save_control;                                             /* the variable holding the save object */
extern u8 *lobby_scene;                                              /* the variable holding the lobby scene */
extern int expedition_rare_of(u8 *save, u32 rank);                   /* FUN_00c22b5c */
extern u8 *expedition_record_of(u8 *save, u32 rank);                 /* FUN_00c1e46c: the rank's record */
extern void quest_start_clear(u8 *manager, u32 quest);               /* FUN_006aa194 */
extern u8 *session_view(u8 *session);                                /* FUN_0023eb60: the group's board view (0: none) */
extern int board_post(u8 *board, int most, void *a, void *b, void *message, u32 length, u32 c, u32 d, u32 e);
extern int everwood_open(u8 *lobby, u32 rank);                       /* FUN_00a13cb0: the rank's place is open */
extern int facility_pressed(u8 *lobby, u32 bits);                    /* FUN_009ac3a4 */
extern u8 *board_slot(u8 *session, int sheet);                       /* FUN_002460fc: a sheet's record, 0: none */
extern u32 board_quest(u8 *session, int sheet);                      /* FUN_0024350c: its quest's id */
extern void lobby_beep(void);                                        /* FUN_0028a724 */
extern void lobby_sound(u8 *lobby, u32 cue);                         /* FUN_00aa6b3c */
extern void mem_copy(void *to, const void *from, u32 length);      /*  */
extern int info_frame(u8 *lobby);                                    /* FUN_00a6c234: the expedition window's frame */
extern int board_enter(u8 *session, u16 *quest, u32 a, u32 hub);     /* FUN_00242f48: a quest posted (1: done) */
extern u8 *pad_control;                                              /* the variable holding the pad object */
extern u32 frame_counter;                                            /* the frames presented */
extern int msgwin_open(u32 id);                                      /* FUN_002a5770: a window opens (1: done) */
extern int msgwin_answer(u32 id, u32 answer);                        /* FUN_00288674: 0 Yes, 1 No */
extern void msgwin_close(u32 id);                                    /* FUN_0028a49c */
extern int msgwin_is_open(u32 id);                                   /* FUN_002985e8 */
extern void msgwin_text(void);                                       /* FUN_0028a5cc: the active window's text */
extern u8 msgwin_state[];                                            /* the windows' state (+0xE0 the entry) */
extern u8 *game_control;                                             /* the variable holding the game control */
extern u8 *quest_manager_4u;                                         /* the variable holding the quest manager */
extern u8 *player_hunter;                                            /* the variable holding the player's hunter */
extern u8 *quest_data(u8 *manager, u32 quest);                       /* FUN_006ae8a4: the quest's loaded data, 0: none */
extern u32 quest_players(u8 *manager, u8 *data, u32 arena);          /* FUN_006b9674: the most hunters it takes */
extern u32 quest_fee(u8 *manager, u32 quest);                        /* FUN_006b9784: its fee */
extern int money_enough(u8 *save, u32 amount);                       /* FUN_00c27748: the zenny cover it */
extern void quest_accept(u8 *lobby, u8 *hunter, u32 quest, u32 mode);   /* FUN_009bcfa0: a quest taken */
extern void mt_memclr(void *at, u32 size);                           /* FUN_002ff080 */
extern void gui_null(u32 object, u32 group, u32 pane, u32 visible);  /* FUN_00a39138 */
extern void text_slot(u32 slot, const u16 *text, u32 length);        /* FUN_005a99a8 */
extern void text_common(struct ref *ref, u32 file, u32 message);     /* FUN_005a9164 */
extern u32 game_online(const u8 *game);                              /* FUN_002b5ac8: the game is networked (a room is up) */
extern int mod_option_value(int id);
extern int mod_option_count(int id);

#define GAME_LANGUAGE 0x11        /* game control: the text language (0 jpn, 1 eng, 2 fre, 3 spa, 4 ger, 5 ita) */
#define LANGUAGE_ENGLISH 1
#define TEXT_SLOT 0               /* the text renderer's string slot a message's number node 100 shows */
#define MENU_FILE 3               /* FUN_005a9164's common file 3, Menu, */
#define SLOT_ALONE 24             /* message 24: slot 0 alone, in every language */
#define SCENE_DEPART 0x97A0       /* the lobby scene: 1 while the map's own Depart sets a quest off (the board's is 0) */
#define SCENE_RANK 0x1203B        /* the map scene: the expedition window's rank (0-2), */
#define SCENE_GROUP 0x12104       /* the group of its one touch region, */
#define SCENE_PANE 0x12108        /* and the region's pane (the group's first boundary) */
#define NODE_DATA_PTR 8          /* a pane: its data, whose +0x20..+0x2C hold the region's bounds (x low, y low, x
                                     high, y high); the group's own +0x28 / +0x34 and +0x2C / +0x38 its place */
#define BOUNDS_AT 0x20
#define GROUP_X 0x28
#define GROUP_X2 0x34
#define GROUP_Y 0x2C
#define GROUP_Y2 0x38
#define GROUP_PANES 8             /* a root group: its first pane (a pane's +0x14 is its next sibling, +0x20 its first child) */
#define NODE_CHILD 0x20
#define NODE_HASH 0
#define NULL_X 0                  /* a null's data, in words: its x, */
#define NULL_SCALE_X 4            /* and its scale x */
#define RECT_LEFT 0               /* a boundary's rectangle (data + 0x20, in floats): left, top, right, bottom */
#define RECT_RIGHT 2
enum { P_DEPART_X, P_FRAME_X, P_FRAME_SCALE, P_CURSOR_X, P_CURSOR_SCALE, P_RECT_LEFT, P_RECT_RIGHT };
#define PAD_TOUCH 0x3E0           /* the pad object: u16 x, x', y, y' of the last touch down and up (+0x0, +2, +4, +6) */
#define PAD_TOUCHING 0x3E8        /* and 1: a finger is down */
#define TOUCH_CENTRE_X 160.0f     /* FUN_00af3d4c's conversion of a touch into the layout's units (x grows left) */
#define TOUCH_CENTRE_Y 120.0f
#define RESULT_DEPART 1           /* the frame's result: the window's button pressed (2: back) */
#define CURSOR_DEPART 0
#define CURSOR_POST 1
#define FRAME_GAP 3               /* frames without this block's run after which the window was closed in between */
#define CUE_DECIDE 1              /* the lobby's sound cues (FUN_00aa6b3c): the decide sound, */
#define CUE_CURSOR 4              /* and the cursor's */
#define WINDOW_ID 0x66            /* the game's window table: "Depart on the Expedition?" (a Yes / No window), */
#define WINDOW_ENTRY 0xE0         /* msgwin_state: the active window's table entry (12 bytes), */
#define ENTRY_KIND_FLAGS 0x300    /* its kind word (kind 0, flags 3) and the flags' word as the game's entry 0x66 has */
#define ENTRY_FLAGS 0x208
#define ENTRY_TAIL 3
#define ANSWER_YES 0
#define ANSWER_NO 1
#define SESSION_BOARD 0x16C       /* S: the board object */
#define VIEW_SLOTS 4              /* the group's view: four members' posts of 0x2058 bytes */
#define VIEW_SLOT 0x2058
#define VIEW_HEADER 0x14          /* a view slot: the message's header (+2 the quest's id, +5 the free byte), */
#define VIEW_ID 0x16
#define VIEW_MARK 0x19
#define VIEW_DATA 0x1C            /* and its data */
#define MESSAGE_ID 2              /* the post's message: the quest's id, */
#define MESSAGE_MARK 5            /* its free byte */
#define MESSAGE_DATA 8            /* and the data after the 8-byte header */
#define MESSAGE_LENGTH_PLAIN 8    /* what the game sends for an id of no record */
#define BOARD_UI 0x1247C          /* the lobby: the Quest Board sheets' state */
#define BOARD_SHEET 0x247         /* its chosen sheet (a signed byte) */
#define BOARD_MESSAGE 0x37C       /* its refusal message (the id of the Q_bord message) */
#define BOARD_MESSAGE_KIND 0x242  /* and the window's kind, */
#define BOARD_MESSAGE_SHOWN 0x246 /* shown, */
#define BOARD_MESSAGE_TIME 0x380  /* and its time (1.0f) */
#define MESSAGE_REQUIREMENTS 0x18 /* Q_bord 24: "You don't meet the requirements to join this Quest." */
#define MESSAGE_WINDOW 9
#define PAD_A 0x10                /* the GUI button A (FUN_009ac3a4's bits) */
#define PAD_LEFT 0x04             /* the D-pad's left and right (the GUI's pressed word, pad + 0x348) */
#define PAD_RIGHT 0x08
#define PAD_PRESSED 0x348
#define SHEET_STATE_REFUSED 0xD   /* the lobby's cue after a refusal, as the game's own */
#define ONE_BITS 0x3F800000       /* 1.0f */
#define POST_FIRST_ARG 0          /* FUN_00242f48's third argument, as the Quest Counter's call */
#define COUNTER_POST 0x126E4      /* the lobby: the Quest Counter's post (FUN_009b3a2c's state 4: 0xCC bytes cleared, the
                                     quest's id, the most hunters at + 2), which FUN_00242f48 sends */
#define COUNTER_POST_SIZE 0xCC
#define POST_PLAYERS 2
#define NOT_ARENA 0               /* FUN_006b9674's third argument: the counter's + 0x310, 1 only at the Arena's */
#define GAME_QUEST 0xD30          /* game control: the quest taken (u16; 0: none; the counter's own test before a quest) */
#define GAME_HUB 0xD7D            /* and the hub it was taken at (the departure's sound) */
#define ACCEPT_COUNTER 1          /* FUN_009bcfa0's mode: the counter's (the host's ticket, the fee; 2: the board's) */
#define COUNTER_CHOSEN 0x10692    /* the lobby: the counter's (+ 0x10660) chosen quest (+ 0x32, u16), whose fee
                                     FUN_009bcfa0 charges (FUN_006b9784), as the counter's Yes passes it */
#define MAP_STATE 0x12034         /* the lobby: the map's state, which FUN_009de6d8 runs (4: this window), */
#define MAP_CLOSE 6               /* and one past its screens: the map closes to the town as the game closes it */

/* The row (if the build has one) at On, the character's choice or the installed default */
static int feature_on(void)
{
    u32 id = expedition_post_data.option;

    return id == NO_OPTION || mod_option_count((int)id) == 0 || mod_option_value((int)id) != 0;
}

static int is_expedition(u32 quest)
{
    return quest - EXPEDITION_FIRST < EXPEDITION_RANKS;
}

/* 0x243344: the board post. An expedition's, with the row on: the generic 8-byte message becomes the header and the
   poster's record of that rank, its free byte holding the rank's rare bit (and the payload's mark). The caller's
   buffer is the game's own 0x2008 bytes, of which the generic branch sends 8. */
int expedition_post_send(u8 *board, int most, void *a, void *b, u8 *message, u32 length, u32 c, u32 d, u32 e)
{
    u32 quest = *(u16 *)(message + MESSAGE_ID), rank = quest - EXPEDITION_FIRST;

    if (length == MESSAGE_LENGTH_PLAIN && is_expedition(quest) && feature_on() && save_control != 0) {
        mem_copy(message + MESSAGE_DATA, expedition_record_of(save_control, rank), RECORD_SIZE);
        message[MESSAGE_MARK] = (u8)(POST_MARK | (expedition_rare_of(save_control, rank) & RARE_BIT));
        length = MESSAGE_DATA + RECORD_SIZE;
    }
    return board_post(board, most, a, b, message, length, c, d, e);
}

/* 0x69B518: a quest starts: the poster's record, if the group's board carries it for this quest and the quest is set
   off from the board (not the map's own Depart), goes into the state (expedition_record and the quest's rare-bit reads
   answer with it); else the state is empty and the save's own record is read, as the game does. Then the game's own
   clearing of the quest's state. */
void expedition_start(u8 *manager, u32 quest)
{
    struct expedition_post_state *s = &expedition_post_state;
    const u8 *view = session_control != 0 ? session_view(session_control) : 0;

    s->valid = 0;
    if (view != 0 && lobby_scene != 0 && lobby_scene[SCENE_DEPART] == 0 && is_expedition(quest & 0xFFFF) &&
        feature_on()) {
        for (u32 slot = 0; slot < VIEW_SLOTS; slot++) {
            const u8 *post = view + slot * VIEW_SLOT;

            if (*(const u32 *)post == 0 || *(const u16 *)(post + VIEW_ID) != (quest & 0xFFFF) ||
                (post[VIEW_MARK] & POST_MARK_MASK) != POST_MARK)
                continue;
            mem_copy(s->record, post + VIEW_DATA, RECORD_SIZE);
            s->rank = (u8)((quest & 0xFFFF) - EXPEDITION_FIRST);
            s->rare = post[VIEW_MARK] & RARE_BIT;
            s->valid = 1;
            break;
        }
    }
    quest_start_clear(manager, quest);
}

/* 0x69B9FC, 0x69BA28 and 0x69BA54: the record a quest of that rank starts with: the poster's, or the save's */
u8 *expedition_record(u8 *save, u32 rank)
{
    const struct expedition_post_state *s = &expedition_post_state;

    return s->valid && rank == s->rank ? (u8 *)s->record : expedition_record_of(save, rank);
}

/* 0xA36E04: A on a Quest Board sheet. An expedition whose rank's place is not open for this hunter (the game's own
   test of the map's places 7-9) is refused with the game's message of the requirements, as for any quest. */
int expedition_join_gate(u8 *lobby, u32 bits)
{
    int pressed = facility_pressed(lobby, bits);
    u8 *ui = lobby + BOARD_UI;
    int sheet;
    u32 quest;

    if (!pressed || bits != PAD_A || session_control == 0 || !feature_on())
        return pressed;
    sheet = (s8)ui[BOARD_SHEET];
    if (board_slot(session_control, sheet) == 0)
        return pressed;
    quest = board_quest(session_control, sheet);
    if (!is_expedition(quest) || everwood_open(lobby, quest - EXPEDITION_FIRST))
        return pressed;
    *(u32 *)(ui + BOARD_MESSAGE) = MESSAGE_REQUIREMENTS;
    ui[BOARD_MESSAGE_KIND] = MESSAGE_WINDOW;
    ui[BOARD_MESSAGE_SHOWN] = 1;
    *(u32 *)(ui + BOARD_MESSAGE_TIME) = ONE_BITS;
    lobby_beep();
    lobby_sound(lobby, SHEET_STATE_REFUSED);
    return 0;
}

/* ----- the button ------------------------------------------------------------------------------------------------ */

static u32 language(void)
{
    u32 lang = game_control != 0 ? game_control[GAME_LANGUAGE] : LANGUAGE_ENGLISH;

    return lang < LANGUAGES ? lang : LANGUAGE_ENGLISH;
}

/* The new button, its cursor and the game's cursor shown or hidden with the window, the button's text written (a
   layout's own strings are not drawn). `cursor` is the button the pad chose: its cursor shows, the other's is hidden */
static void show_button(int on, u32 cursor)
{
    const struct expedition_post_marks *m = &expedition_post_marks;
    const u16 *line = m->label[language()];
    struct ref r;
    u32 group = kit_group(m->window_group), length = 0, *text;

    if (group == 0)
        return;
    gui_null(0, m->window_group, m->button, (u32)on);
    gui_null(0, m->window_group, m->post_cursor, (u32)(on && cursor == CURSOR_POST));
    if (on)
        gui_null(0, m->window_group, m->cursor, (u32)(cursor == CURSOR_DEPART));
    if (!on)
        return;
    while (length < LABEL_CHARS && line[length])
        length++;
    if (length == 0 || (text = kit_text(&r, group, m->text)) == 0)
        return;
    text_slot(TEXT_SLOT, line, length);
    text_common(&r, MENU_FILE, SLOT_ALONE);
    text_show((u32)text, 1);
}

/* The touch at the pad's pixel (x, y) is in a button's region: the game's own test of the region (FUN_00d03988: the
   touch in layout units less the group's place, inside the pane's bounds), the region shifted by `offset` (0: the
   game's own, Depart's) */
static int in_region(const u8 *lobby, u32 x, u32 y, float offset)
{
    const u8 *group = *(u8 **)(lobby + SCENE_GROUP), *pane = *(u8 **)(lobby + SCENE_PANE);
    const float *bounds, *place;
    float fx, fy;

    if (group == 0 || pane == 0 || *(u8 **)(pane + NODE_DATA_PTR) == 0)
        return 0;
    bounds = (const float *)(*(u8 **)(pane + NODE_DATA_PTR) + BOUNDS_AT);
    place = (const float *)group;
    fx = (TOUCH_CENTRE_X - (float)x) - place[GROUP_X / 4] - place[GROUP_X2 / 4] - offset;
    fy = (TOUCH_CENTRE_Y - (float)y) - place[GROUP_Y / 4] - place[GROUP_Y2 / 4];
    return !(fx < bounds[0] || bounds[2] < fx || fy < bounds[1] || bounds[3] < fy);
}

/* The window's expedition (the Everwood's rank at the scene's byte) posted to the Quest Board and taken by the poster,
   as the Quest Counter does with a quest taken while a room is up (FUN_009b3a2c, states 4 and 6):
   the post in the counter's buffer (the quest, the most hunters its conditions allow), then the quest taken with the
   counter's mode (FUN_009bcfa0: the host's ticket over the hunter's head, the fee paid, the quest held, so the gate
   offers its Depart and the members go with it; the counter's chosen quest is the expedition for the call, since the
   fee charged is that quest's, and is put back after), its hub the post's, and the map closed to the town as the map
   closes it. Refused with the game's refusal sound, nothing taken, when a quest is held already, the zenny do not cover the
   fee, or the board takes no post (no group, one posted already). */
static void post_expedition(u8 *lobby)
{
    const struct expedition_post_marks *m = &expedition_post_marks;
    u8 *game = game_control, *manager = quest_manager_4u, *post = lobby + COUNTER_POST;
    u32 rank = lobby[SCENE_RANK], quest = EXPEDITION_FIRST + rank, hub;
    u16 chosen;

    if (rank >= EXPEDITION_RANKS || session_control == 0 || game == 0 || manager == 0 || player_hunter == 0 ||
            save_control == 0 || *(u16 *)(game + GAME_QUEST) != 0 || !money_enough(save_control, quest_fee(manager, quest))) {
        lobby_beep();
        return;
    }
    hub = m->hubs[rank];
    mt_memclr(post, COUNTER_POST_SIZE);
    *(u16 *)post = (u16)quest;
    post[POST_PLAYERS] = (u8)quest_players(manager, quest_data(manager, quest), NOT_ARENA);
    if (board_enter(session_control, (u16 *)post, POST_FIRST_ARG, hub) == 0) {
        lobby_beep();
        return;
    }
    chosen = *(u16 *)(lobby + COUNTER_CHOSEN);
    *(u16 *)(lobby + COUNTER_CHOSEN) = (u16)quest;
    quest_accept(lobby, player_hunter, quest, ACCEPT_COUNTER);
    *(u16 *)(lobby + COUNTER_CHOSEN) = chosen;
    game[GAME_HUB] = (u8)hub;
    lobby[MAP_STATE] = MAP_CLOSE;
}

/* The game's Yes / No window (Depart's prompt, its table entry) with the post's question: the window opens as the game
   opens it, then its text is written again from an entry of ours (the Menu's message of one string, the question in
   the text renderer's slot) put in the active window's place for that one call. A window that cannot open (the game's
   own refusal: no room for another) beeps. */
static void ask_to_post(void)
{
    static const u16 entry[6] = {WINDOW_ID, ENTRY_KIND_FLAGS, (u16)(MENU_FILE << 8), SLOT_ALONE, ENTRY_FLAGS,
                                 ENTRY_TAIL};
    const u16 *line = expedition_post_marks.ask[language()];
    u32 *active = (u32 *)(msgwin_state + WINDOW_ENTRY), saved, length = 0;

    while (length < ASK_CHARS && line[length])
        length++;
    if (length == 0 || !msgwin_open(WINDOW_ID)) {
        lobby_beep();
        return;
    }
    text_slot(TEXT_SLOT, line, length);
    saved = *active;
    *active = (u32)entry;
    msgwin_text();
    *active = saved;
    expedition_post_state.confirm = 1;
}

/* The window's answer, each frame while it is open: Yes posts (and the map closes), No goes back to the window (the
   cursor stays on the new button). A window that vanished (closed by the game) ends the question. */
static void answer_post(u8 *lobby)
{
    struct expedition_post_state *s = &expedition_post_state;

    if (!msgwin_is_open(WINDOW_ID)) {
        s->confirm = 0;
    } else if (msgwin_answer(WINDOW_ID, ANSWER_YES)) {
        msgwin_close(WINDOW_ID);
        s->confirm = 0;
        post_expedition(lobby);
    } else if (msgwin_answer(WINDOW_ID, ANSWER_NO)) {
        msgwin_close(WINDOW_ID);
        s->confirm = 0;
    }
}

/* A pane of a sibling chain by its name hash (0: none) */
static u8 *pane_named(u8 *node, u32 hash)
{
    for (; node != 0; node = *(u8 **)(node + NODE_NEXT))
        if (*(u32 *)(node + NODE_HASH) == hash)
            return node;
    return 0;
}

/* A pane by its name hash anywhere under a sibling chain, each pane before what is under it (0: none): the
   single-screen layout puts Depart and the game's cursor inside wrapper nulls of their own */
static u8 *pane_found(u8 *node, u32 hash)
{
    for (; node != 0; node = *(u8 **)(node + NODE_NEXT)) {
        u8 *inside;

        if (*(u32 *)(node + NODE_HASH) == hash)
            return node;
        inside = pane_found(*(u8 **)(node + NODE_CHILD), hash);
        if (inside != 0)
            return inside;
    }
    return 0;
}

static u32 float_bits(float value)
{
    union { float value; u32 bits; } number = {value};

    return number.bits;
}

/* A field of a pane's data put as `value`, the pane redrawn when it changed */
static void put_field(u32 group, u8 *node, u32 *at, float value)
{
    struct ref r = {group, node};

    if (*at == float_bits(value))
        return;
    *at = float_bits(value);
    kit_sprite_changed(&r);
}

/* Depart's panes at the places `to` (the marks' own or squeezed set): its null, its frame's null (inside it) and the
   game's cursor, each a null whose data holds its x at word 0 and its scale x at word 4, and the touch region's
   rectangle (the scene's boundary pane, which FUN_00d03988 and in_region() compare the touch with). A value already
   there is not written, so the game's own places cost nothing. Returns 1 when the panes were the squeezed ones and
   are now the game's. */
static int place_panes(const u8 *lobby, const float *to)
{
    const struct expedition_post_marks *m = &expedition_post_marks;
    u32 group = kit_group(m->window_group);
    u8 *first = group != 0 ? *(u8 **)(group + GROUP_PANES) : 0, *depart = pane_found(first, m->depart);
    u8 *frame = depart != 0 ? pane_named(*(u8 **)(depart + NODE_CHILD), m->frame) : 0, *cursor = pane_found(first, m->cursor);
    const u8 *region = *(u8 **)(lobby + SCENE_PANE);
    int was_squeezed = 0;

    if (depart != 0) {
        u32 *data = *(u32 **)(depart + NODE_DATA);

        was_squeezed = to == m->own && data[NULL_X] == float_bits(m->squeezed[P_DEPART_X]) &&
                       m->own[P_DEPART_X] != m->squeezed[P_DEPART_X];
        put_field(group, depart, data + NULL_X, to[P_DEPART_X]);
    }
    if (frame != 0) {
        u32 *data = *(u32 **)(frame + NODE_DATA);

        put_field(group, frame, data + NULL_X, to[P_FRAME_X]);
        put_field(group, frame, data + NULL_SCALE_X, to[P_FRAME_SCALE]);
    }
    if (cursor != 0) {
        u32 *data = *(u32 **)(cursor + NODE_DATA);

        put_field(group, cursor, data + NULL_X, to[P_CURSOR_X]);
        put_field(group, cursor, data + NULL_SCALE_X, to[P_CURSOR_SCALE]);
    }
    if (region != 0 && *(u8 **)(region + NODE_DATA_PTR) != 0) {
        float *bounds = (float *)(*(u8 **)(region + NODE_DATA_PTR) + BOUNDS_AT);
        int squeezed = float_bits(bounds[RECT_LEFT]) == float_bits(m->squeezed[P_RECT_LEFT]) &&
                       float_bits(bounds[RECT_RIGHT]) == float_bits(m->squeezed[P_RECT_RIGHT]);

        if (to != m->own || squeezed) {                  /* the game's own rectangle is never rewritten */
            bounds[RECT_LEFT] = to[P_RECT_LEFT];
            bounds[RECT_RIGHT] = to[P_RECT_RIGHT];
        }
    }
    return was_squeezed;
}

/* A post is possible: the row at On, the layouts have the button, and a room is up (the game's networked test, the
   villages' card's: an expedition is posted to the group's Quest Board). Else the window is the game's own. */
static int can_post(const u8 *pad)
{
    return feature_on() && expedition_post_marks.layouts && gui_control != 0 && pad != 0 && game_control != 0 &&
           game_online(game_control) != 0;
}

/* 0xA61D38: the expedition window's frame. The game's own frame (Depart's touch and the pad's A, back), plus the
   cursor: the D-pad's left and right move it between Depart and the new button, a touch that came down on a button
   chooses it, and a press of the new button (the pad's A with the cursor on it, which the game reports as its Depart; or
   a touch that came down and went up on it) asks whether to post. While the question is open the window does nothing
   else. */
int expedition_info_frame(u8 *lobby)
{
    const struct expedition_post_marks *m = &expedition_post_marks;
    struct expedition_post_state *s = &expedition_post_state;
    const u8 *pad = pad_control;
    int result, press = 0, restored = 0, drawn = m->layouts && gui_control != 0, on = can_post(pad);

    if (drawn)
        restored = place_panes(lobby, on ? m->squeezed : m->own);
    if (!on) {
        if (s->confirm && msgwin_is_open(WINDOW_ID))     /* the room was left under the question: it goes with it */
            msgwin_close(WINDOW_ID);
        s->confirm = 0;
        s->cursor = CURSOR_DEPART;
        s->touching = s->began = 0;
        result = info_frame(lobby);
        if (drawn) {
            show_button(0, CURSOR_DEPART);
            if (restored)                                /* the game's cursor, which ours may have hidden */
                gui_null(0, m->window_group, m->cursor, 1);
        }
        return result;
    }
    if (frame_counter - s->frame > FRAME_GAP) {         /* the window opens: the cursor on Depart */
        s->cursor = CURSOR_DEPART;
        s->touching = s->began = 0;
    }
    s->frame = frame_counter;
    if (s->confirm) {
        answer_post(lobby);
        show_button(1, CURSOR_POST);
        return 0;
    }
    {
        u32 pressed = *(const u32 *)(pad + PAD_PRESSED);
        const u16 *touch = (const u16 *)(pad + PAD_TOUCH);
        u32 touching = pad[PAD_TOUCHING];

        if ((pressed & PAD_RIGHT) && s->cursor == CURSOR_DEPART) {
            s->cursor = CURSOR_POST;
            lobby_sound(lobby, CUE_CURSOR);
        } else if ((pressed & PAD_LEFT) && s->cursor == CURSOR_POST) {
            s->cursor = CURSOR_DEPART;
            lobby_sound(lobby, CUE_CURSOR);
        }
        if (touching && !s->touching) {                  /* a finger came down: on a button, its cursor */
            s->began = (u8)in_region(lobby, touch[0], touch[2], m->post_offset);
            if (s->began)
                s->cursor = CURSOR_POST;
            else if (in_region(lobby, touch[0], touch[2], 0.0f))
                s->cursor = CURSOR_DEPART;
        } else if (!touching && s->touching && s->began && in_region(lobby, touch[1], touch[3], m->post_offset)) {
            press = 2;                                   /* it went up on the same button */
        }
        if (!touching)
            s->began = 0;
        s->touching = (u8)touching;
    }
    result = info_frame(lobby);
    if (result == RESULT_DEPART && s->cursor == CURSOR_POST) {
        press = 1;                                       /* the pad's A on the new button: the game's Depart is not */
        result = 0;
    }
    if (press) {
        if (press == 2)
            lobby_sound(lobby, CUE_DECIDE);              /* the game plays it for its own press of A */
        ask_to_post();
    }
    if (result != 0)                                     /* Depart or back: the window closes, the next one opens on Depart */
        s->cursor = CURSOR_DEPART;
    show_button(1, s->cursor);
    return result;
}
