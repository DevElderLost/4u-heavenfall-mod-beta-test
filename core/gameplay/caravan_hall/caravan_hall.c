/* The Caravan's quests in the Gathering Hall.
 *
 * The quest holder (*0xFBEFFC) keeps the quest files of the town's counters: FUN_0069b250(holder, kind), called by the
 * lobby's start (0x9FEB38: kind 1 in the Hall's towns, 0 in the Caravan's), has FUN_0069af48(holder, set) load the
 * files of a set's id table (set 0 the Caravan's 0xEFCE2C, 1 the Hall's, which new quests may move to a block), each
 * through the resource manager from the archive the town loaded (quest00.arc the Caravan's, quest01.arc the Hall's),
 * and then puts each loaded quest into its category (FUN_0069caa8, by its stars) for the counter's cards. In the Hall,
 * with the feature on, the load takes the combined table (caravan_hall_list: the Hall's list as the run has it, then
 * the Caravan's quests it lacks) with quest00.arc asked for meanwhile, so the holder's list has both; the categories
 * take one view at a time (the Hall's quests, or the Caravan's: ids up to 9999). A posted quest of either view is in
 * the list of every console with the feature on, so any of them can join it (the game's start path finds the quest's
 * file in the list by id).
 *
 * The Caravan's view is the Caravan's whole counter: R at the Hall's Low Rank counter (hub 2) presents hub 0, at its
 * High Rank counter (hub 3) hub 1, as the counter's two bytes (hub + 0x1B3, look + 0x1B4) the cards, the list, the
 * board, the pins and the sign are drawn from; the counter's real hub stays here, and the two loads that carry a hub
 * on (the online post, the accept) read it. Presented, the counter is the Caravan's in everything: with the Caravan's
 * High Rank (story flag 0x2E) its heading, help and Low / High tab show and X (or the tab) switches hub 0 and 1, the
 * game's own toggle; either Caravan hub is presented while the real hub is kept. The G Rank counter (hub 4) has no
 * Caravan view. A panel at the bottom right corner of the board (ui409, made by layout.py), at the height of the
 * bottom row of cards, shows R and the other view's name; it is placed each time it shows. On the touch screen, while
 * the game shows the Caravan's Low / High tab in that corner (FUN_00a496b0's own test: hub 0 or 1 and flag 0x2E), R
 * stands alone instead, beside the game's X hint (a null layout.py puts in ui409_help, so it goes where the hint
 * goes and only while the game shows it).
 *
 * The marks: a Caravan quest taken or posted in a Hall town shows the lower half of its ticket over the hunter's head
 * (ui411) and of its Quest Board sheet's numbered tab (ui413) in orange: copies of those sprites cut to their lower
 * half, which layout.py adds, shown and placed here after the game has drawn the originals.
 *
 * A Caravan quest's unlock test at a presented counter follows the Caravan's rules (the game's picks them by the
 * town's kind, and in a Hall's kind every Caravan number would be open), so the cards and lists show what the
 * village's counter shows.
 *
 * In a village (Multijugador total: a room is up and the feature is on), the quest girl's counter takes the same
 * part: the village's load takes the combined list whenever the feature is on (the session may come up after the
 * place's load: the Caravan's own table, from the quest00.arc the town loaded, then the Hall's quests, from quest01.arc
 * asked for meanwhile; the categories hold the Caravan's own quests, the game's), the networked counter
 * posts to the room as the Hall's counters do (its stand-in answers "the Hall's kind", its post and accept read the
 * hub as the Hall's Caravan hubs 2 and 3) and the Quest Board's sheets and join test take the village as a Hall; the
 * village's canteen bench stays the village's (B580), and a
 * member standing by at the village's Quest Gate leaves the standby with A as in the halls (B587).
 * The Quest Board is the village's too: a join card (layout.py: the Event card's pieces, the game's own Quest Board
 * name in two lines) is one more card of the board while the group is up: in the bottom row's first free column after
 * the cards shown (the board's top right corner when the game's Low / High tab covers that column), the game's cursor
 * moving onto it from its neighbours (the hooks of the pad's two direction tests take the moves that reach or leave
 * it), A on it or a tap (one more box and key in the game's button machine) leaving the counter as B does; when
 * caravan_hall_leave runs, the Hall's own board opening (FUN_002c9054, FUN_009bce50) starts the board.
 *
 * The game functions it changes (hooks, caravan_hall.py):
 *   0x69B26C  FUN_0069b250's `bleq FUN_0069af48` (the Hall's set, kind 1) -> caravan_hall_load
 *   0x69B27C  FUN_0069b250's `bleq FUN_0069af48` (the village's set 0) -> caravan_hall_village_load
 *   0x9EBBBC  the quest girl's `bl FUN_002b5ac8` (networked: she does not open the counter) -> caravan_hall_net
 *   0x9EC534, 0x9EC56C  her talk start's `bl FUN_002b5ac8` (NPC 2, NPC 0x47: networked marks the talk, + 0x43, and the
 *             end leaves without the counter) -> caravan_hall_net
 *   0xA144B0  FUN_00a1445c's `bl FUN_009d6aa4` (an NPC's lines by the talk mode: networked takes stage 0x54's, the
 *             girl's "counter closed") -> caravan_hall_talk_mode
 *   0xA40BEC  FUN_00a40b94's `bl FUN_002b5ac8` (its idle picker: networked takes stage 0x54's too) ->
 *             caravan_hall_idle_net
 *   0x2CFA28, 0x9ACDA4, 0x9AD3CC  the bench's (FUN_002cf934), FUN_009acd44's and the town's state 0xD's
 *             `bl FUN_002b5ac8` (networked: a village's kitchen stays closed, "I'll open for business soon") ->
 *             caravan_hall_kitchen_net
 *   0x9DF8C8  FUN_009df264's `bl FUN_00a67aa4` (the Quest Gate's state 6: a member's "(A) Exit Standby", which only
 *             the halls' exit point ends) -> caravan_hall_standby
 *   0x9B3DD8, 0x9B4318  FUN_009b3a2c's `bl FUN_009bcb90` (the cards left: the goodbye) and state 0xB's `bl FUN_009af568`
 *             (its wait) -> caravan_hall_leave_phrase, caravan_hall_leave_wait
 *   0xAA73A4  FUN_00aa6b4c's `bl FUN_009bcdac` (sub-state 8's close: B at its list) -> caravan_hall_board_back
 *   0xAA6DA0, 0xAA7484  its other `bl FUN_009bcdac` (the session checks', a quest joined) -> caravan_hall_board_done
 *   0x9B3990, 0x9B3AA0  FUN_009b3864's `bl FUN_009bcb90` (a counter's greeting) and state 0's `bl FUN_009af568` (its
 *             wait) -> caravan_hall_greeting, caravan_hall_greeting_wait
 *   0x9B3EF4, 0x9B3F10, 0x9B3F24  FUN_009b3a2c's `bl FUN_002b5ad8` (the accept's kind tests) -> caravan_hall_stage
 *   0x9B4008, 0x9B4280, 0x9B42F4  FUN_009b3a2c's `bl FUN_009bcb90` (a Hall's accept done: the Guildmarm's send-off,
 *             phrase 4) -> caravan_hall_send_off
 *   0xA48F54, 0xA36FC0  the board's sheet and join test `bl FUN_002b5ad8` -> caravan_hall_sheet_kind, caravan_hall_join_kind
 *   0x69B1BC  FUN_0069af48's `str r0, [sb]` (the set's table into holder + 0xE604) -> caravan_hall_table_hook
 *   0x69B360  FUN_0069b250's `bl FUN_0069caa8` (one quest into its category) -> caravan_hall_category
 *   0x9B3C00  FUN_009b3a2c's `bl FUN_009df900` (the counter's state 1: the rank cards, a frame) -> caravan_hall_cards
 *   0x9B419C  FUN_009b3a2c's `ldrb r3, [r4, #0x1B3]` (state 6: the online post's hub) -> caravan_hall_post_hub
 *   0x9BCFE4  FUN_009bcfa0's `ldrb r0, [r8, #0x1B3]` (the accept's hub, game control + 0xD7D) ->
 *             caravan_hall_accept_hub
 *   0x9B4604  FUN_009b3a2c's `bl FUN_009bafbc` (the counter left: states 6 and 11) -> caravan_hall_leave
 *   0x660B78  FUN_00660ad0's `bleq FUN_00b8d614` (a hunter's ticket, a frame) -> caravan_hall_ticket
 *   0x9CA648  FUN_009ca5f0's `bl FUN_00a48da0` (a Quest Board sheet, a frame) -> caravan_hall_sheet
 *   0x9DF954  FUN_009df900's `bl FUN_009ac3a4` (A at the cards) -> caravan_hall_pad_a
 *   0x9DFEE4, 0x9DFFDC  FUN_009df900's `bl FUN_009b3830` (the pad's vertical, then horizontal test) ->
 *             caravan_hall_dirs, caravan_hall_dirs_gate
 *   0xA69DF4  FUN_00a69c10's `bl FUN_00d8e494` (the cards' touch boxes, a frame) -> caravan_hall_touch
 *   0xA15B80, 0xA15B98  FUN_00a15b60's `bl FUN_002b5ad8` (a quest's unlock test, its rules by the town's kind) ->
 *             caravan_hall_unlock_kind
 * The block is the town's pack's: with the pack out each site does what the game did.
 *
 * Off (Seamless Co-op's row at No and the Caravan's own row at Off): the Hall's list is the game's, no archive is
 * asked for and R does nothing at the cards; a Caravan's view goes back to the Hall's. The marks show whatever the row
 * says (a quest already taken stays the Caravan's). Seamless Co-op at On counts the Caravan's row as On, and hides it.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with caravan_hall.ld and the screen kit).
 */

#include "../../interface/screen_kit/screen_kit.h"

#define NO_OPTION 0xFF            /* caravan_hall.py NO_OPTION: the build has no row */
#define ABSENT 0xFE               /* caravan_hall.py ABSENT: the build has no Caravan in the Hall (a build that only
                                     posts expeditions: the list below is all it takes from this block) */
#define EXPEDITION_FIRST 45000    /* the Everwood's expeditions: 45000 + rank (expedition_post.h), */
#define EXPEDITION_RANKS 3        /* in the Caravan's archive, which a posted expedition needs in the Hall's list */
#define SET_HALL 1                /* FUN_0069af48's set of the Hall (kind 1 of FUN_0069b250) */
#define KIND_CATEGORIES 0         /* FUN_0069b250's kind 0: with the list there, only the categories again */
#define LOBBY_COUNTER 0x10660     /* the lobby's quest counter */
#define COUNTER_HUB 0x1B3         /* the counter: which counter, by its star ranges (0xED8B88), */
#define COUNTER_LOOK 0x1B4        /* and its look (0 the Caravan's, 1 the Hall's) */
#define HUB_HALL_LOW 2            /* the Hall's Low Rank counter (stars 1-3), */
#define HUB_HALL_HIGH 3           /* High Rank's (4-7); G Rank's is 4 */
#define HUB_SHIFT 2               /* the Caravan's counter of the same rank: hub 0 (Low), 1 (High); hubs below
                                     HUB_HALL_LOW are the Caravan's */
#define LOOK_CARAVAN 0
#define SIGN_CARAVAN 0xB          /* FUN_00a1eabc's mode of look 0, */
#define SIGN_HALL 1               /* of the others */
#define SIGN_TEXT 231             /* Lobby #231, Quest Counter: the sign's text at both */
#define CARDS_REFRESH 1           /* FUN_00a19484's third argument, as the game's own hub switch (0x9DF9FC) */
#define PAD_R 0x200               /* the GUI button R (FUN_009ac3a4's bits) */
#define SOUND_PAGE 0x9B           /* the quest list's sound when L / R turn its page (0x9C8B10) */
#define CARAVAN_LAST 9999         /* the Caravan's quests: ids 1-9999 (the game's test, 0x6A22FC) */
#define GET_RESOURCE 0x38         /* sResource's vtable: getResource(rm, DTI, path, mode) */
#define LOAD_NOW 1                /* ... mode 1: read before it returns (2: queued) */
#define VIEW_HALL 0
#define VIEW_CARAVAN 1
#define COMBINE_VILLAGE 2         /* caravan_hall_state.combining during a village's load */
#define KIND_CARAVAN_TOWN 2       /* Val Habar: a town kind FUN_00a15b60 tests a quest by the Caravan's rules in */
#define PANEL_NONE 0              /* else 1 + the panel shown: 1 the Caravan's name (the Hall's view), 2 the Hall's, */
#define PANEL_KEY 3               /* 3 R alone beside the X hint (the touch screen, with the Low / High tab) */
#define PANELS 3
#define FLAG_CARAVAN_HIGH 0x2E    /* FUN_009e05c0's story flag: the Caravan's High Rank (its heading, X hint and tab) */
#define GAME_LANGUAGE 0x11        /* game control: the text language (0 jpn, 1 eng, 2 fre, 3 spa, 4 ger, 5 ita) */
#define LANGUAGE_ENGLISH 1
#define TEXT_SLOT 0               /* the text renderer's string slot (FUN_005a99a8) a message's number node 100 shows */
#define MENU_FILE 3               /* FUN_005a9164's common file 3, Menu, */
#define SLOT_ALONE 24             /* message 24: slot 0 alone, in every language (common file 0's message 0 is the
                                     money's, the slot then "z" B464) */
#define LOBBY_QUEST 0x97C4        /* the lobby: the quest the player took (u16) */
#define LOBBY_SHEETS 0x126CE      /* the lobby: the Quest Board's sheets (s16) */
#define SLOT_MEMBERS 0x2020       /* a board slot's record (FUN_002460fc): its members, */
#define SLOT_MEMBER 0x2028        /* each one's session slot (12 bytes apart) */
#define MEMBER_SIZE 12
#define MEMBERS_MAX 4
#define LANGUAGES 6               /* caravan_hall.py: the data's texts, by GAME_LANGUAGE */
#define VIEWS 2
#define LINES 3
#define LINE_CHARS 16
#define TICKETS 4
#define SHEETS 4
#define KINDS 4
#define NPC_QUEST_GIRL 2          /* the quest girl's NPC id (record + 0x2C: Val Habar's), */
#define NPC_QUEST_GIRL_COPY 0x47  /* her copy's (the other villages') */
#define KIND_HALL 1               /* a Hall town's kind: the Low / High Rank counters and the Quest Board (hubs 2, 3, 5) */
#define KIND_HALL_G 0xF           /* the G Rank counter's (hub 4) */
#define KIND_HALL_BIG 0xE         /* the hub 6 board's */
#define KIND_HALL_ROOM 0xC        /* the Gathering Hall's other kind (FUN_009b3a2c's accept tests it with 1) */
#define HUB_G 4
#define HUB_BIG 6
#define VILLAGE_KINDS 7           /* caravan_hall.py VILLAGE_KINDS */
#define CARD_LINES 2              /* the join card's lines */
#define COUNTER_HUNTER 0x107B4    /* the lobby: the hunter at the counter (u32 pointer, FUN_009b3864's second argument), */
#define COUNTER_NPC 0x107B8       /* the counter's NPC (its third) */
#define MESSAGE_DONE 1            /* FUN_009af568's answer: the line was read (A) */
#define RECORD_NPC 0x2C           /* an NPC's record (NPC + 0xE2C): its id */
#define LOBBY_ACCEPTED 0x97C6     /* the lobby: a quest accepted (FUN_009d6aa4's mode 1): 1 its holder, 2 a member, */
#define STANDING_BY 6             /* a member (2) standing by at the Quest Gate (4): the halls' exit point's own test */
#define LOBBY_GATE_HUNTER 0x126E0 /* the lobby: the hunter at the Quest Gate (FUN_00a2d08c's second argument) */
#define PAD_A 0x10                /* the GUI button A (FUN_009ac3a4's bits) */
#define TALK_NONE 0               /* FUN_009d6aa4's talk modes: none, */
#define TALK_ACCEPTED 1           /* a quest accepted (stage 0x55's lines), */
#define TALK_NETWORKED 2          /* networked (stage 0x54's: the quest girl's "counter closed") */
#define BOARD_SUBSTATE 0x126BE    /* the lobby: the Quest Board's sub-state (the board at + 0x1247C, its + 0x242), */
#define SUBSTATE_B 8              /* B at its list (case 1 sets it, case 8 closes the board) */
#define RESULT_LEAVE 2            /* FUN_009df900's result: the cards are left (B) */
#define COUNTER_COLUMN 0x14       /* the counter: the cursor's column, */
#define COUNTER_ROW 0x15          /* row (0 top, 1 bottom), */
#define COUNTER_CARD 0x16         /* card (top row's count x row + column), */
#define COUNTER_MOVED 0x2C0       /* and 1 when it moved (FUN_00a6e094 then draws it, at 0x9B4738) */
#define COUNTER_OPEN 0x2D9        /* the open cards (a byte each, by card) */
#define CARDS_MAX 7
#define COUNTER_TOUCH 0x2B4       /* FUN_00a69c10's results: the button machine's (TOUCH_NONE: not touched), */
#define COUNTER_PRESSED 0x2B8     /* the box pressed this frame (its key's index + 1), */
#define COUNTER_RELEASED 0x2BC    /* and released */
#define TOUCH_NONE 0x8000
#define COUNTER_MACHINE 0x250     /* the button machine (FUN_00d8e494): its boxes (group, node) and their count */
#define MACHINE_COUNT 20          /* (in words) */
#define MACHINE_BOXES 10
#define DIR_UP 1                  /* FUN_009b3830's bits (FUN_005e91ac: up and left go back) */
#define DIR_DOWN 2
#define DIR_LEFT 4
#define DIR_RIGHT 8
#define DIRS_VERTICAL 3
#define DIRS_HORIZONTAL 0xC
#define SOUND_MOVE 4              /* FUN_00aa6b3c's cue of a cursor move, */
#define SOUND_CHOSEN 0x9A         /* FUN_0030013c's of a card chosen (FUN_009db11c) */
#define JOIN_SLOTS 4              /* the bottom row's columns the card may take (caravan_hall.py JOIN_SLOTS): its
                                     slot 1 + the column, */
#define JOIN_CORNER (JOIN_SLOTS + 1)  /* the board's top right corner, */
#define JOIN_NONE 0               /* or none: not shown (the variable's zero) */
#define JOIN_KEYS 9               /* the longest key table (hub 0's 8) and the card's */
#define NULL_SCALE_X 4            /* a null's data, in words: its scale, turn (a u16 angle as a float) and brightness */
#define NULL_SCALE_Y 5
#define NULL_TURN 7
#define NULL_BRIGHT 8
#define BOX_LEFT 8                /* a boundary's data, in words: its rectangle (FUN_00d03988) */
#define BOX_BOTTOM 9
#define BOX_RIGHT 10
#define BOX_TOP 11
#define RGB 0x00FFFFFFu           /* a colour word: R, G, B, A from its low byte */
#define NULL_X 0                  /* a null's data, in words: its position (layout units: x to the left, y up) */
#define NULL_Y 1

struct caravan_hall_data {        /* the block caravan_hall_data (caravan_hall.py hall_data) */
    u8 option;                    /* mod_options.py OPTION_IDS caravan_quests, NO_OPTION: no row, ABSENT: no Caravan */
    u8 seamless;                  /* mod_options.py OPTION_IDS seamless_coop, NO_OPTION: no row; at On the row is On */
    u8 expeditions;               /* 1: the build posts expeditions (gameplay/expedition_post/): the Hall's list takes
                                     their three quests (caravan_hall_expeditions) while its row is on */
    u8 expedition_option;         /* mod_options.py OPTION_IDS seamless_coop, NO_OPTION: no row */
    u32 holder_table;             /* the quest holder's field of the id table its list was loaded from (+ 0xE604;
                                     MH4G's own: the rebase writes it), the list of quest files (rQuestData *, 0:
                                     none) the next word */
};
_Static_assert(sizeof(struct caravan_hall_data) == 8, "blocks.py caravan_hall_data size");

struct caravan_hall_marks {       /* the block caravan_hall_marks (caravan_hall.py marks_data) */
    u32 cards_group;              /* name hashes: ui409_ticket, */
    u32 panel[PANELS];            /* the panels' nulls (the Caravan's name, the Hall's, R alone in ui409_help), */
    u32 lines[VIEWS][LINES];      /* their lines' text panes, */
    u32 ticket_copy[TICKETS][2];  /* the copies of ui411_gNN_0 and _1, */
    u32 board_group;              /* ui413_questboad, */
    u32 sheet_copy[SHEETS];       /* the copies of ui413_qbN_kami4 */
    u32 orange;                   /* the marks' colour (R, G, B, A) */
    u16 max_quest;                /* curated/difficulty.json caravan_hall: the Caravan's quests, */
    u8 kind_count;                /* the Hall's town kinds (game control + 0x2F8A), */
    u8 layouts;                   /* 1: the run's layouts have the panes (a run with the game's files) */
    u8 kinds[KINDS];
    float panel_x;                /* the panels' null (their right edge, their middle) in the cards' group, in layout */
    float panel_y;                /* units: the board's bottom right corner at the game's 5:3 picture; */
    float panel_way;              /* single-screen mode: how far the board grows to the right on the installed ratio's
                                     picture (aspect_side_way's units), the most the panel follows the picture's side;
                                     below 0: the touch screen, which keeps its place */
    u16 text[LANGUAGES][VIEWS][LINES][LINE_CHARS];   /* the lines, 0-ended unless full */
};
_Static_assert(sizeof(struct caravan_hall_marks) == 1268, "caravan_hall.py MARKS_SIZE");

struct caravan_hall_card {        /* the block caravan_hall_card (caravan_hall.py card_data) */
    u32 null;                     /* name hashes: ui409_join (the join card's null, and its touch key), */
    u32 line[CARD_LINES];         /* its lines' text panes, */
    float place[JOIN_SLOTS + 1][3];   /* curated/caravan_hall.json join_card: each slot's place (layout units, without
                                     the heading's shift) and turn (the null's: a u16 angle as a float), the corner's
                                     last, */
    float corner_scale;           /* the corner's scale, */
    float cursor_scale;           /* the cursor's (FUN_00a6e094: 1.15), */
    float bright[2];              /* the brightness of the card under the cursor and of the others, */
    float heading;                /* how far the bottom row goes down while the Caravan's heading shows, */
    float hit[2];                 /* the touch box's width and height, */
    u8 tab_column;                /* the bottom row's column under the Low / High tab */
    u8 pad[3];
    u16 text[LANGUAGES][CARD_LINES][LINE_CHARS];   /* the lines (the game's Lobby message 244 of each language, in two
                                     lines), 0-ended unless full */
};
_Static_assert(sizeof(struct caravan_hall_card) == 488, "blocks.py caravan_hall_card size");

struct caravan_hall_state {       /* the variable caravan_hall_state */
    void *archive;                /* quest00.arc while the combined list loads */
    u8 combining;                 /* during that load the table store takes caravan_hall_list (1), or the village's
                                     table (COMBINE_VILLAGE) */
    u8 view;                      /* VIEW_HALL or VIEW_CARAVAN: the quests the categories hold */
    u8 real_hub;                  /* the counter's own hub while it presents the Caravan's (0: it does not) */
    u8 real_look;                 /* and its own look */
    u8 panel;                     /* PANEL_NONE or the panel shown */
    u8 village;                   /* 1: this village's list is the combined one (the feature on at its load) */
    u8 card;                      /* 1: the join card is shown */
    u8 board;                     /* 1: the Quest Board opens when the counter is left (the card was chosen) */
};
_Static_assert(sizeof(struct caravan_hall_state) == 12, "blocks.py caravan_hall_state size");

struct caravan_hall_join {        /* the variable caravan_hall_join: the join card at the cards */
    u8 slot;                      /* JOIN_NONE, 1 + a bottom column or JOIN_CORNER */
    u8 frame;                     /* 1 during the game's frame of the cards (the touch hook's) */
    u8 taken;                     /* 1: this frame's move was the card's (the horizontal test reads no direction) */
    u8 chosen;                    /* 1: A chose the card this frame */
    u8 look;                      /* the look written last (0: none) */
    u8 from_card;                 /* 1: the Quest Board open is the one the card opened */
    u8 back;                      /* 1: the girl's counter opens again after that board, at its cards */
    u8 pad;
    u32 keys[JOIN_KEYS];          /* the touch keys: the game's, then the card's */
    u32 node[3];                  /* the card's touch box, as a pane's node: hash, name, data */
    float box[12];                /* its data: the rectangle at BOX_LEFT */
    u8 *hunter;                   /* the counter's hunter and girl when the card opened the board (FUN_009b3864's */
    u8 *npc;                      /* arguments), for the way back */
};
_Static_assert(sizeof(struct caravan_hall_join) == 112, "blocks.py caravan_hall_join size");

struct caravan_hall_village {     /* the block caravan_hall_village (caravan_hall.py village_data) */
    u8 kind_count;                /* the villages' town kinds (curated/difficulty.json caravan_hall village_kinds) */
    u8 kinds[VILLAGE_KINDS];
};
_Static_assert(sizeof(struct caravan_hall_village) == 8, "blocks.py caravan_hall_village size");

struct ticket_record {            /* 0x1083824 + 12 i: a player's ticket (FUN_00b88d20 binds, FUN_00b8d614 draws) */
    u8 has[2];
    u8 shown;                     /* 1: over the hunter's head this frame */
    u8 was;
    struct ref *pane[2];          /* the binding's refs of ui411_gNN_0 and _1 */
};

extern const struct caravan_hall_data caravan_hall_data;
extern const struct caravan_hall_marks caravan_hall_marks;
extern const struct caravan_hall_village caravan_hall_village;
extern const struct caravan_hall_card caravan_hall_card;
extern const u16 caravan_hall_list[];
extern const u16 caravan_hall_expeditions[];
extern const u16 caravan_hall_village_list[];   /* the count of the Caravan's own, then the village's table, 0-ended */
extern struct caravan_hall_state caravan_hall_state;
extern struct caravan_hall_join caravan_hall_join;
extern const u8 counter_rows[];                  /* 0xED8B74: each hub's cards in its top and bottom rows */

typedef void *(*get_resource_fn)(void *manager, void *dti, const char *path, u32 mode);

/* The game's (blocks.py GAME_SYMBOLS) */
extern u8 *quest_manager_4u;                     /* the variable holding the quest holder */
extern u8 *resource_manager;                     /* the variable holding sResource */
extern void *sound_control;                      /* the variable holding sSoundControl */
extern u8 *game_control;                         /* the variable holding the game control */
extern u8 *lobby_scene;                          /* the variable holding the lobby */
extern u8 *player_hunter;                        /* the variable holding the player's hunter */
extern u32 session_control;                      /* the variable holding the session S */
extern struct ticket_record ticket_records[];    /* 0x1083824 */
extern u8 archive_dti[];                         /* rArchive's DTI */
extern const char quest00_path[];                /* "loc\data\quest00" */
extern const char quest01_path[];                /* "loc\data\quest01" */
extern void quest_set_load(u8 *holder, int set);                         /* FUN_0069af48 */
extern void quest_list_load(u8 *holder, int kind);                       /* FUN_0069b250 */
extern void quest_category_add(u8 *holder, u32 id, u32 stars, void *file);   /* FUN_0069caa8 */
extern int counter_cards(u8 *lobby, u8 *counter);                        /* FUN_009df900 */
extern void counter_cards_open(u8 *lobby, u8 *counter, u32 refresh);     /* FUN_00a19484 */
extern void counter_cards_look(u8 *lobby);                               /* FUN_00a59974 */
extern void counter_sign(u8 *lobby, u32 mode, u32 text);                 /* FUN_00a1eabc */
extern void counter_leave(u8 *lobby);                                    /* FUN_009bafbc */
extern void board_hunter_free(u8 *hunter);                               /* FUN_002c9054: the hunter's pose cleared */
extern void board_open(u8 *lobby, u8 *hunter);                           /* FUN_009bce50: the Quest Board's state 0x13 */
extern void board_close(u8 *lobby);                                      /* FUN_009bcdac: the board closed, state 0 */
extern void counter_open(u8 *lobby, u8 *hunter, u8 *npc);                /* FUN_009b3864: a counter opened (greeting) */
extern void counter_phrase(u8 *lobby, u32 phrase, u32 answer);           /* FUN_009bcb90: an NPC's fixed line */
extern void village_send_off(u8 *lobby);          /* FUN_00a65078: a village's accept, the quest girl's send-off */
extern u32 message_wait(u8 *lobby);                                      /* FUN_009af568: 1 A, 2 B, 0 still shown */
extern u32 talk_mode(u8 *lobby);                                         /* FUN_009d6aa4: 2 networked, 1 accepted, 0 */
extern int facility_pressed(u8 *lobby, u32 bits);                        /* FUN_009ac3a4 */
extern u32 facility_dirs(u8 *lobby);                                      /* FUN_009b3830: pressed or repeating */
extern void lobby_sound(u8 *lobby, u32 cue);                              /* FUN_00aa6b3c */
extern void corner_prompt(u8 *lobby, u32 slot, u32 a, u32 b, u32 c, u32 message);   /* FUN_00a67aa4 */
extern void standby_exit(u8 *lobby, u8 *hunter);                          /* FUN_009ca764: the town's mode 0x14 */
extern u32 button_machine(u8 *machine, const u32 *keys, u32 count);      /* FUN_00d8e494 */
extern void lobby_click(void *control, u32 sound);                       /* FUN_0030013c */
extern void resource_release(void *resource);                            /* FUN_00be2768 */
extern u32 lobby_stage(const u8 *game);                                  /* FUN_002b5ad8: game control + 0x2F8A */
extern u32 game_online(const u8 *game);                                  /* FUN_002b5ac8: networked */
extern u32 lobby_index(u32 session, u32 slot);                           /* FUN_0024339c */
extern u8 *board_slot(u32 session, u32 sheet);                           /* FUN_002460fc */
extern u32 board_quest(u32 session, u32 sheet);                          /* FUN_0024350c */
extern void ticket_draw(u8 *hunter, u32 player);                         /* FUN_00b8d614 */
extern void sheet_draw(u8 *lobby, u32 sheet);                            /* FUN_00a48da0 */
extern void gui_null(u32 object, u32 group, u32 pane, u32 visible);      /* FUN_00a39138 */
extern void group_null_ref(struct ref *ref, u32 group, const u32 *key);  /* FUN_00ae5ae4: a null of a group */
extern int lobby_flag(u8 *lobby, u32 flag);                              /* FUN_009e05c0: a story flag */
extern float aspect_side_way;    /* .bss, cheats/aspect_ratio.c: 200 (w - 1) on a wider picture; 0 without it */
extern void text_slot(u32 slot, const u16 *text, u32 length);            /* FUN_005a99a8 */
extern void text_common(struct ref *ref, u32 file, u32 message);         /* FUN_005a9164 */
/* interface/mod_settings/mod_options.c: only with a row (option != NO_OPTION), whose build has them */
extern int mod_option_value(int id);
extern int mod_option_count(int id);

/* Seamless Co-op's row is at On: the Caravan's quests are there whatever its own row says */
static int seamless_on(void)
{
    u32 id = caravan_hall_data.seamless;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}

/* The feature is on: Seamless Co-op's row at On, or the Caravan's row (if the build has one) at On, the character's
   choice or the installed default */
static int feature_on(void)
{
    u32 id = caravan_hall_data.option;

    if (id == ABSENT)
        return 0;
    if (seamless_on())
        return 1;
    return id == NO_OPTION || mod_option_count((int)id) == 0 || mod_option_value((int)id) != 0;
}

/* The Hall's list takes the posted expeditions' quests: the build posts them and its row is on */
static int expeditions_on(void)
{
    u32 id = caravan_hall_data.expedition_option;

    if (!caravan_hall_data.expeditions)
        return 0;
    return id == NO_OPTION || mod_option_count((int)id) == 0 || mod_option_value((int)id) != 0;
}

static int expedition_quest(u32 id)
{
    return id - EXPEDITION_FIRST < EXPEDITION_RANKS;
}

/* The marks and the panel have their panes (a run with the game's files) */
static int marks_on(void)
{
    return caravan_hall_marks.layouts && gui_control;
}

/* The holder's id table and list of quest files */
static const u16 **holder_table(u8 *holder)
{
    return (const u16 **)(holder + caravan_hall_data.holder_table);
}

static void **holder_list(u8 *holder)
{
    return (void **)(holder + caravan_hall_data.holder_table + 4);
}

/* The village's table: the Caravan's own (caravan_hall_village_list[0] of them, as the game's table has them), then
   the Hall's quests it lacks */
static const u16 *village_table(void)
{
    return caravan_hall_village_list + 1;
}

/* The holder's list was loaded from the combined table (the Hall's or a village's) */
static int combined(u8 *holder)
{
    return holder != 0 && (*holder_table(holder) == caravan_hall_list ||
                           *holder_table(holder) == caravan_hall_expeditions ||
                           *holder_table(holder) == village_table());
}

/* `id` is one of the Caravan's own quests of the village's table */
static int village_own(u32 id)
{
    const u16 *own = village_table();
    u32 i;

    for (i = 0; i < caravan_hall_village_list[0]; i++)
        if (own[i] == id)
            return 1;
    return 0;
}

/* The counter holds a Caravan hub (0 or 1: the one R presented, or the other one the game's own X or tab switched to)
   while it keeps a Hall counter's real hub */
static int presenting(const u8 *counter)
{
    const struct caravan_hall_state *s = &caravan_hall_state;

    return s->real_hub != 0 && counter[COUNTER_HUB] < HUB_HALL_LOW;
}

/* The categories hold `view`'s quests */
static void set_view(u8 *holder, u32 view)
{
    if (caravan_hall_state.view == view)
        return;
    caravan_hall_state.view = (u8)view;
    if (combined(holder))
        quest_list_load(holder, KIND_CATEGORIES);
}

/* The town is one of the Hall's */
static int hall_town(void)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    u32 kind, i;

    if (!game_control)
        return 0;
    kind = lobby_stage(game_control) & 0xFF;
    for (i = 0; i < m->kind_count && i < KINDS; i++)
        if (m->kinds[i] == kind)
            return 1;
    return 0;
}

static int caravan_quest(u32 id)
{
    return id != 0 && id <= caravan_hall_marks.max_quest;
}

/* ----- the panel ------------------------------------------------------------------------------------------------- */

static u32 language(void)
{
    u32 lang = game_control ? game_control[GAME_LANGUAGE] : LANGUAGE_ENGLISH;

    return lang < LANGUAGES ? lang : LANGUAGE_ENGLISH;
}

/* The panel `view`'s lines, through the string slot: the static strings of a layout are not drawn */
static void panel_texts(u32 group, u32 view)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    u32 k;

    for (k = 0; k < LINES; k++) {
        const u16 *line = m->text[language()][view][k];
        struct ref r;
        u32 length = 0, *text;

        while (length < LINE_CHARS && line[length])
            length++;
        if (length == 0 || (text = kit_text(&r, group, m->lines[view][k])) == 0)
            continue;
        text_slot(TEXT_SLOT, line, length);
        text_common(&r, MENU_FILE, SLOT_ALONE);
        text_show((u32)text, 1);
        kit_text_changed(&r);
    }
}

/* The panel `view`'s null at the board's bottom right corner: in single-screen mode the board grew to the installed
   ratio's picture (panel_way), so the panel follows the picture's right side as far as the board goes */
static void panel_place(u32 group, u32 view)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    u32 key[2] = {m->panel[view], 0};
    struct ref r;
    float *null, way = 0.0f;

    r.node = 0;
    group_null_ref(&r, group, key);
    if (r.node == 0 || (null = *(float **)(r.node + NODE_DATA)) == 0)
        return;
    if (m->panel_way > 0.0f && aspect_side_way > 0.0f)
        way = aspect_side_way < m->panel_way ? aspect_side_way : m->panel_way;
    null[NULL_X] = m->panel_x - way;            /* a layout's x grows to the left */
    null[NULL_Y] = m->panel_y;
    kit_sprite_changed(&r);
}

/* The Caravan's heading, X hint and Low / High tab show, by the test the cards' look makes (FUN_00a496b0 at 0xA49774:
   the hub 0 or 1, then FUN_009e05c0(lobby, 0x2E)) */
static int heading_shown(u8 *lobby, const u8 *counter)
{
    return counter[COUNTER_HUB] < HUB_HALL_LOW && lobby_flag(lobby, FLAG_CARAVAN_HIGH) != 0;
}

/* ... and the tab is in the board's bottom right corner: on the touch screen (single-screen mode hides the tab) */
static int tab_shown(u8 *lobby, const u8 *counter)
{
    return caravan_hall_marks.panel_way < 0.0f && heading_shown(lobby, counter);
}

/* The panel of the view `view`: its name's, or R alone while the counter shows the Caravan's Low / High tab in the
   board's corner */
static u32 view_panel(u8 *lobby, const u8 *counter, u32 view)
{
    return tab_shown(lobby, counter) ? PANEL_KEY : 1 + view;
}

/* Shows the panel `which` (PANEL_NONE: none) */
static void panel_show(u32 which)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    struct caravan_hall_state *s = &caravan_hall_state;
    u32 group, k;

    if (s->panel == which || !marks_on() || (group = kit_group(m->cards_group)) == 0)
        return;
    if (which != PANEL_NONE && which != PANEL_KEY)
        panel_place(group, which - 1);
    for (k = 0; k < PANELS; k++)
        gui_null(0, m->cards_group, m->panel[k], which == k + 1);
    if (which != PANEL_NONE && which != PANEL_KEY)
        panel_texts(group, which - 1);
    s->panel = (u8)which;
}

/* ----- the join card --------------------------------------------------------------------------------------------- */

static int village_group(void);

/* The card's lines, through the string slot as the panel's */
static void card_texts(u32 group)
{
    const struct caravan_hall_card *c = &caravan_hall_card;
    u32 k;

    for (k = 0; k < CARD_LINES; k++) {
        const u16 *line = c->text[language()][k];
        struct ref r;
        u32 length = 0, *text;

        while (length < LINE_CHARS && line[length])
            length++;
        if (length == 0 || (text = kit_text(&r, group, c->line[k])) == 0)
            continue;
        text_slot(TEXT_SLOT, line, length);
        text_common(&r, MENU_FILE, SLOT_ALONE);
        text_show((u32)text, 1);
        kit_text_changed(&r);
    }
}

/* The cards of the counter's hub in its top (0) and bottom (1) rows (the game's table) */
static u32 row_cards(const u8 *counter, u32 row)
{
    return counter_rows[counter[COUNTER_HUB] * 2 + row];
}

/* The cards open (the count FUN_009df900 asks two of before it reads the pad) */
static u32 open_cards(const u8 *counter)
{
    u32 k, n = 0;

    for (k = 0; k < CARDS_MAX; k++)
        n += counter[COUNTER_OPEN + k] != 0;
    return n;
}

/* The card's slot: the bottom row's first column after the cards open there, or the corner when that column lies under
   the Low / High tab */
static u32 join_slot(u8 *lobby, const u8 *counter)
{
    u32 top = row_cards(counter, 0), bottom = row_cards(counter, 1), slot = 0, k;

    for (k = 0; k < bottom; k++)
        if (counter[COUNTER_OPEN + top + k])
            slot = k + 1;
    if (slot >= JOIN_SLOTS)
        return JOIN_NONE;
    return slot == caravan_hall_card.tab_column && tab_shown(lobby, counter) ? JOIN_CORNER : slot + 1;
}

/* The game's cursor column standing for the card (the bottom row's: no card of the game is there) */
static u32 join_column(void)
{
    u32 slot = caravan_hall_join.slot;

    return slot == JOIN_CORNER ? caravan_hall_card.tab_column : slot - 1;
}

/* The cursor is on the card */
static int on_join(const u8 *counter)
{
    return caravan_hall_join.slot != JOIN_NONE && counter[COUNTER_ROW] == 1 && counter[COUNTER_COLUMN] == join_column();
}

/* The board as the cursor sees it with the card: the game's two rows, the card in the bottom one (its row as long as
   the card needs), or a row of its own above the top one at its right end (the corner) */
struct grid {
    u32 rows, corner, join_row, join_column;
    u32 count[3];
};

static void grid_of(struct grid *g, const u8 *counter)
{
    u32 top = row_cards(counter, 0), bottom = row_cards(counter, 1), slot = caravan_hall_join.slot;

    g->corner = slot == JOIN_CORNER;
    if (g->corner) {
        g->rows = 3;
        g->count[0] = g->count[1] = top;
        g->count[2] = bottom;
        g->join_row = 0;
        g->join_column = top - 1;
    } else {
        g->rows = 2;
        g->count[0] = top;
        g->count[1] = bottom >= slot ? bottom : slot;
        g->join_row = 1;
        g->join_column = slot - 1;
    }
}

static int grid_open(const struct grid *g, const u8 *counter, u32 row, u32 column)
{
    if (row == g->join_row && column == g->join_column)
        return 1;
    if (g->corner) {
        if (row == 0)
            return 0;
        row--;
    }
    if (column >= row_cards(counter, row))
        return 0;
    return counter[COUNTER_OPEN + (row ? row_cards(counter, 0) : 0) + column] != 0;
}

/* FUN_005e91ac: a value one back (`back` pressed) or on (`on`), wrapping */
static u32 step(u32 value, u32 count, u32 dirs, u32 back, u32 on)
{
    if (count <= 1)
        return value;
    if (dirs & back)
        return value == 0 ? count - 1 : value - 1;
    if (dirs & on)
        return value + 1 >= count ? 0 : value + 1;
    return value;
}

/* The cursor at the grid's (row, column), as the game moves it: the move cue when it changes, then its card and mark */
static void cursor_set(u8 *lobby, u8 *counter, const struct grid *g, u32 row, u32 column)
{
    if (row == g->join_row && column == g->join_column) {
        row = 1;
        column = join_column();
    } else {
        row -= g->corner;
    }
    if (row != counter[COUNTER_ROW] || column != counter[COUNTER_COLUMN])
        lobby_sound(lobby, SOUND_MOVE);
    counter[COUNTER_ROW] = (u8)row;
    counter[COUNTER_COLUMN] = (u8)column;
    counter[COUNTER_CARD] = (u8)((row ? row_cards(counter, 0) : 0) + column);
    counter[COUNTER_MOVED] = 1;
}

/* A move of the pad by FUN_009df900's rules (0x9DFEE8 on: vertical first, the column kept or the row's last, then the
   nearest open card on its left, wrapping; horizontal: the next open card, wrapping) on the grid with the card. It is
   the card's when it leaves or reaches it, or `all` (the game reads no pad with fewer than two cards): then it is made
   here (1); else the game makes it (0) */
static int join_move(u8 *lobby, u8 *counter, u32 dirs, int all)
{
    struct grid g;
    u32 row, column, to_row, to_column, start, k;
    int from;

    grid_of(&g, counter);
    from = on_join(counter);
    row = from ? g.join_row : counter[COUNTER_ROW] + g.corner;
    column = from ? g.join_column : counter[COUNTER_COLUMN];
    if (dirs & DIRS_VERTICAL) {
        to_row = step(row, g.rows, dirs, DIR_UP, DIR_DOWN);
        to_column = column < g.count[to_row] ? column : g.count[to_row] - 1;
        start = to_column;
        while (!grid_open(&g, counter, to_row, to_column)) {
            to_column = to_column == 0 ? g.count[to_row] - 1 : to_column - 1;
            if (to_column == start)
                return from || all;         /* no card there: no move */
        }
    } else if (dirs & DIRS_HORIZONTAL) {
        to_row = row;
        to_column = column;
        for (k = 0; k < g.count[row]; k++) {
            to_column = step(to_column, g.count[row], dirs, DIR_LEFT, DIR_RIGHT);
            if (grid_open(&g, counter, row, to_column))
                break;
        }
    } else {
        return 0;
    }
    if (!from && !all && !(to_row == g.join_row && to_column == g.join_column))
        return 0;
    cursor_set(lobby, counter, &g, to_row, to_column);
    return 1;
}

/* The cursor back on the game's first open card (the card it was on is gone) */
static void cursor_home(u8 *counter)
{
    u32 top = row_cards(counter, 0), k;

    for (k = 0; k < CARDS_MAX && !counter[COUNTER_OPEN + k]; k++)
        ;
    if (k == CARDS_MAX)
        k = 0;
    counter[COUNTER_ROW] = k >= top;
    counter[COUNTER_COLUMN] = (u8)(k >= top ? k - top : k);
    counter[COUNTER_CARD] = (u8)k;
    counter[COUNTER_MOVED] = 1;
}

/* The card's slot for this frame (`show`: it shows); the cursor left on it goes back to the game's cards when it hides
   or moves */
static void join_place(u8 *lobby, u8 *counter, int show)
{
    struct caravan_hall_join *j = &caravan_hall_join;
    int was = on_join(counter);
    u32 column = join_column();

    j->slot = (u8)(show ? join_slot(lobby, counter) : JOIN_NONE);
    if (was && (j->slot == JOIN_NONE || join_column() != column))
        cursor_home(counter);
}

/* The card's touch key: the index after the hub's table (the cards and the tab), plus 1 (COUNTER_PRESSED's) */
static u32 join_key(const u8 *counter)
{
    return row_cards(counter, 0) + row_cards(counter, 1) + 2;
}

/* The card's place, turn, scale and brightness, as the game writes its cards' (FUN_00a496b0, FUN_00a6e094) */
static void join_look(u8 *lobby, const u8 *counter, u32 group)
{
    const struct caravan_hall_card *c = &caravan_hall_card;
    struct caravan_hall_join *j = &caravan_hall_join;
    u32 key[2] = {c->null, 0}, on = on_join(counter), heading = heading_shown(lobby, counter);
    u32 look = 1 + j->slot * 4 + heading * 2 + on;
    const float *place = c->place[j->slot - 1];
    float *null, scale = j->slot == JOIN_CORNER ? c->corner_scale : 1.0f;
    struct ref r;

    if (j->look == look)
        return;
    r.node = 0;
    group_null_ref(&r, group, key);
    if (r.node == 0 || (null = *(float **)(r.node + NODE_DATA)) == 0)
        return;
    if (on)
        scale *= c->cursor_scale;
    null[NULL_X] = place[0];
    null[NULL_Y] = place[1] - (heading && j->slot != JOIN_CORNER ? c->heading : 0.0f);
    null[NULL_SCALE_X] = null[NULL_SCALE_Y] = scale;
    null[NULL_TURN] = place[2];
    null[NULL_BRIGHT] = c->bright[on ? 0 : 1];
    kit_sprite_changed(&r);
    j->look = (u8)look;
}

/* Shows the card or hides it (`on`), the lobby's layouts being new at each list's load (caravan_hall_card's state), and
   its look for the cursor */
static void card_show(u8 *lobby, const u8 *counter, int on)
{
    struct caravan_hall_state *s = &caravan_hall_state;
    u32 group;

    if (!marks_on() || (group = kit_group(caravan_hall_marks.cards_group)) == 0)
        return;
    if (s->card != on) {
        gui_null(0, caravan_hall_marks.cards_group, caravan_hall_card.null, on);
        if (on)
            card_texts(group);
        s->card = (u8)on;
        caravan_hall_join.look = 0;
    }
    if (on)
        join_look(lobby, counter, group);
}

/* The card chosen: the game's cue of a card chosen, the cards left as with B, then the board */
static int join_choose(void)
{
    lobby_click(sound_control, SOUND_CHOSEN);
    caravan_hall_state.board = 1;
    return RESULT_LEAVE;
}

/* After the game's frame of the cards (0 returned, the card shown, `hub` the hub before it): the card's tap (pressed:
   the cursor on it, released: chosen) and the moves of the pad the game skipped with fewer than two cards */
static int join_frame(u8 *lobby, u8 *counter, u32 hub)
{
    u32 key = join_key(counter);

    if (counter[COUNTER_HUB] != hub)            /* X switched the rank: the game set the cursor */
        return 0;
    if (*(u32 *)(counter + COUNTER_RELEASED) == key)
        return join_choose();
    if (*(u32 *)(counter + COUNTER_PRESSED) == key) {
        struct grid g;

        grid_of(&g, counter);
        cursor_set(lobby, counter, &g, g.join_row, g.join_column);
    } else if ((*(u32 *)(counter + COUNTER_TOUCH) & TOUCH_NONE) && open_cards(counter) < 2) {
        join_move(lobby, counter, facility_dirs(lobby), 1);
    }
    return 0;
}

/* The Quest Board opens at the counter's leaving: the Hall's own opening (FUN_002c1ad8's board case: the hunter's pose
   cleared, then state 0x13 of the lobby). It is the card's board: B at its list goes back to the girl's counter, whose
   hunter and girl are kept for that */
static void board_now(u8 *lobby)
{
    struct caravan_hall_join *j = &caravan_hall_join;
    u8 *hunter = *(u8 **)(lobby + COUNTER_HUNTER);

    if (hunter == 0)
        return;
    j->from_card = 1;
    j->hunter = hunter;
    j->npc = *(u8 **)(lobby + COUNTER_NPC);
    board_hunter_free(hunter);
    board_open(lobby, hunter);
}

/* 0x9B3DD8: the cards left (FUN_009df900's RESULT_LEAVE) say the girl's goodbye (FUN_009bcb90(lobby, 1, 0): "Drop by
   any time!"), and state 0xB waits for it (0x9B4318, FUN_009af568) before the counter is left. Left for the join card
   the girl is not done with: no goodbye, and nothing to wait for */
void caravan_hall_leave_phrase(u8 *lobby, u32 phrase, u32 answer)
{
    if (!caravan_hall_state.board)
        counter_phrase(lobby, phrase, answer);
}

u32 caravan_hall_leave_wait(u8 *lobby)
{
    return caravan_hall_state.board ? MESSAGE_DONE : message_wait(lobby);
}

/* 0xAA73A4: the board's close (FUN_009bcdac) of its sub-state 8, after B at its list (case 1 set it the frame before),
   also taken at the session's end in any sub-state. After B the card's board goes back to the girl's counter, one step
   back as B is at the game's screens: the counter opens again (FUN_009b3864, as her talk opens it) at its cards */
void caravan_hall_board_back(u8 *lobby)
{
    struct caravan_hall_join *j = &caravan_hall_join;
    int back = j->from_card && j->hunter != 0 && j->npc != 0 && lobby[BOARD_SUBSTATE] == SUBSTATE_B;

    j->from_card = 0;
    board_close(lobby);
    if (back) {
        j->back = 1;
        counter_open(lobby, j->hunter, j->npc);
    }
}

/* 0xAA6DA0, 0xAA7484: the board's other closes (the session checks', after FUN_00a199ac; a quest joined): the game's,
   the card's board done */
void caravan_hall_board_done(u8 *lobby)
{
    caravan_hall_join.from_card = 0;
    board_close(lobby);
}

/* 0x9B3990: a counter's opening says its greeting (FUN_009bcb90(lobby, 0, 0): "Okay, here come the Quests."), and its
   state 0 waits for it (0x9B3AA0) before the cards. Back from the card's board the cards come at once */
void caravan_hall_greeting(u8 *lobby, u32 phrase, u32 answer)
{
    if (!caravan_hall_join.back)
        counter_phrase(lobby, phrase, answer);
}

u32 caravan_hall_greeting_wait(u8 *lobby)
{
    if (!caravan_hall_join.back)
        return message_wait(lobby);
    caravan_hall_join.back = 0;
    return MESSAGE_DONE;
}

/* ----- the Caravan's counter ------------------------------------------------------------------------------------- */

/* The counter presents the Caravan's hub of its rank (`caravan`) or its own again (from either Caravan hub): the
   categories, the cards (as the game's own hub switch, 0x9DF9F4) and the sign */
static void present(u8 *lobby, u8 *counter, u8 *holder, int caravan)
{
    struct caravan_hall_state *s = &caravan_hall_state;

    if (caravan) {
        s->real_hub = counter[COUNTER_HUB];
        s->real_look = counter[COUNTER_LOOK];
        counter[COUNTER_HUB] = (u8)(s->real_hub - HUB_SHIFT);
        counter[COUNTER_LOOK] = LOOK_CARAVAN;
    } else {
        counter[COUNTER_HUB] = s->real_hub;
        counter[COUNTER_LOOK] = s->real_look;
        s->real_hub = 0;
    }
    set_view(holder, caravan ? VIEW_CARAVAN : VIEW_HALL);
    counter_cards_open(lobby, counter, CARDS_REFRESH);
    counter_cards_look(lobby);
    counter_sign(lobby, caravan ? SIGN_CARAVAN : SIGN_HALL, SIGN_TEXT);
}

/* A Caravan's view whose counter no longer presents it (the counter's start set its bytes again): the Hall's */
static void forget_stale(u8 *counter, u8 *holder)
{
    struct caravan_hall_state *s = &caravan_hall_state;

    if (s->village)         /* a village's list is the Caravan's view for good */
        return;
    if (s->view != VIEW_HALL && !presenting(counter)) {
        s->real_hub = 0;
        set_view(holder, VIEW_HALL);
    }
}

/* 0x69B26C: the Hall's set. On, with no list yet: quest00.arc is read (the Caravan's quest files come with it), the
   set loads from the combined table, and the archive is let go (the list holds the files it took). A new list starts
   in the Hall's view, with no panel (the lobby's layouts are new). */
void caravan_hall_load(u8 *holder, int set)
{
    struct caravan_hall_state *s = &caravan_hall_state;
    u8 *manager = resource_manager;

    s->view = VIEW_HALL;
    s->real_hub = 0;
    s->panel = PANEL_NONE;
    s->village = 0;
    s->card = 0;
    caravan_hall_join.slot = JOIN_NONE;
    s->board = 0;
    if (set != SET_HALL || *holder_list(holder) != 0 || *holder_table(holder) != 0 || manager == 0 ||
        !(feature_on() || expeditions_on())) {
        quest_set_load(holder, set);
        return;
    }
    s->archive = (*(get_resource_fn *)(*(u8 **)manager + GET_RESOURCE))(manager, archive_dti, quest00_path, LOAD_NOW);
    s->combining = 1;
    quest_set_load(holder, set);
    s->combining = 0;
    if (s->archive != 0)
        resource_release(s->archive);
    s->archive = 0;
}

/* 0x69B1BC: the table FUN_0069af48 chose, or the combined one during caravan_hall_load's load (the village's during
   caravan_hall_village_load's) */
const u16 *caravan_hall_table(const u16 *table)
{
    if (caravan_hall_state.combining == COMBINE_VILLAGE)
        return village_table();
    if (!caravan_hall_state.combining)
        return table;
    return feature_on() ? caravan_hall_list : caravan_hall_expeditions;
}

/* 0x69B360: a quest of the combined list goes into its category only in its view (the Caravan's in its own stars':
   hub 0 reads categories 1-6, hub 1 7-10); a village's list holds the Caravan's own quests in its categories, the
   game's village counter's (the Hall's are only in its list, for the posts) */
void caravan_hall_category(u8 *holder, u32 id, u32 stars, void *file)
{
    if (holder != 0 && *holder_table(holder) == village_table()) {
        if (!village_own(id))
            return;
    } else if (combined(holder) &&
               (expedition_quest(id) || (id <= CARAVAN_LAST) != (caravan_hall_state.view == VIEW_CARAVAN))) {
        return;
    }
    quest_category_add(holder, id, stars, file);
}

/* 0x9B3C00: the rank cards of a counter (state 1). At the Hall's Low and High Rank counters R switches the view (the
   Caravan's counter of that rank or the Hall's own); off, a Caravan's view goes back to the Hall's. A switch takes the
   frame (0, as the game's own switch); else the game's frame of the cards. The panel shows while the cards stay. */
int caravan_hall_cards(u8 *lobby, u8 *counter)
{
    struct caravan_hall_state *s = &caravan_hall_state;
    struct caravan_hall_join *j = &caravan_hall_join;
    u8 *holder = quest_manager_4u;
    u32 real, hub;
    int on, here, result, join;

    forget_stale(counter, holder);
    real = s->real_hub ? s->real_hub : counter[COUNTER_HUB];
    on = feature_on();
    here = combined(holder) && (real == HUB_HALL_LOW || real == HUB_HALL_HIGH);
    if (here && (on ? facility_pressed(lobby, PAD_R) != 0 : s->real_hub != 0)) {
        present(lobby, counter, holder, on && s->real_hub == 0);
        if (on)
            lobby_click(sound_control, SOUND_PAGE);
        panel_show(on ? view_panel(lobby, counter, s->view) : PANEL_NONE);
        return 0;
    }
    join = on && village_group() && marks_on();
    join_place(lobby, counter, join);
    hub = counter[COUNTER_HUB];
    j->frame = 1;
    result = counter_cards(lobby, counter);
    j->frame = 0;
    panel_show(result == 0 && here && on ? view_panel(lobby, counter, s->view) : PANEL_NONE);
    if (j->chosen)                              /* A on the card */
        result = join_choose();
    else if (result == 0 && j->slot != JOIN_NONE)
        result = join_frame(lobby, counter, hub);
    j->chosen = 0;
    join = join && result == 0;
    join_place(lobby, counter, join);
    card_show(lobby, counter, join);
    return result;
}

/* 0x9DF954: FUN_009df900's A (`FUN_009ac3a4(lobby, 0x10)`, read only when nothing is touched). On the card it is the
   card's: the game sees no A (its FUN_009db11c would take the cursor's column for one of its cards) */
int caravan_hall_pad_a(u8 *lobby, u32 bits)
{
    int pressed = facility_pressed(lobby, bits);

    if (pressed && on_join(lobby + LOBBY_COUNTER)) {
        caravan_hall_join.chosen = 1;
        return 0;
    }
    return pressed;
}

/* 0x9DFEE4: FUN_009df900's pad before its vertical test (`tst r0, #3`). A move that leaves or reaches the card is made
   here and the game reads no direction; else the game's own (0x9DFEF4 reads the pad again) */
u32 caravan_hall_dirs(u8 *lobby)
{
    struct caravan_hall_join *j = &caravan_hall_join;
    u32 dirs = facility_dirs(lobby);

    j->taken = 0;
    if (j->slot == JOIN_NONE)
        return dirs;
    if (j->chosen || join_move(lobby, lobby + LOBBY_COUNTER, dirs, 0)) {
        j->taken = 1;
        return 0;
    }
    return dirs;
}

/* 0x9DFFDC: the pad before the horizontal test (`tst r0, #0xC`), reached only past the vertical one */
u32 caravan_hall_dirs_gate(u8 *lobby)
{
    u32 dirs = facility_dirs(lobby);

    return caravan_hall_join.taken ? 0 : dirs;
}

/* 0xA69DF4: FUN_00a69c10's call of the button machine (FUN_00d8e494(counter + 0x250, keys, count)). In the cards'
   frame with the card shown, the card's box goes first among the machine's boxes (the tab's lies under its fourth
   column, where the card stands only while the tab is hidden) and its key after the hub's table, whose last key (the
   tab's) the card's stands for when the game leaves the tab out; so a tap on it is the key's index + 1 at
   COUNTER_PRESSED, then COUNTER_RELEASED. Else the box is taken out and the call is the game's. */
u32 caravan_hall_touch(u8 *machine, const u32 *keys, u32 count)
{
    const struct caravan_hall_card *c = &caravan_hall_card;
    struct caravan_hall_join *j = &caravan_hall_join;
    u32 *boxes = (u32 *)machine, n = boxes[MACHINE_COUNT], mine = n, k, length, slot = j->slot;
    u8 *counter = machine - COUNTER_MACHINE;
    float half_w, half_h, scale;
    const float *place;

    for (k = 0; k < n; k++)
        if (boxes[2 * k + 1] == (u32)j->node)
            mine = k;
    if (!j->frame || slot == JOIN_NONE) {
        if (mine < n) {
            for (k = mine; k + 1 < n; k++) {
                boxes[2 * k] = boxes[2 * k + 2];
                boxes[2 * k + 1] = boxes[2 * k + 3];
            }
            boxes[MACHINE_COUNT] = n - 1;
        }
        return button_machine(machine, keys, count);
    }
    length = row_cards(counter, 0) + row_cards(counter, 1) + 1;
    if (mine == n) {
        if (n == 0 || n >= MACHINE_BOXES || length >= JOIN_KEYS)
            return button_machine(machine, keys, count);
        for (k = n; k > 0; k--) {
            boxes[2 * k] = boxes[2 * k - 2];
            boxes[2 * k + 1] = boxes[2 * k - 1];
        }
        boxes[1] = (u32)j->node;                /* the cards' group, as the others' */
        boxes[MACHINE_COUNT] = n + 1;
    }
    scale = slot == JOIN_CORNER ? c->corner_scale : 1.0f;
    place = c->place[slot - 1];
    half_w = c->hit[0] * scale * 0.5f;
    half_h = c->hit[1] * scale * 0.5f;
    j->node[0] = c->null;
    j->node[2] = (u32)j->box;
    j->box[BOX_LEFT] = place[0] - half_w;
    j->box[BOX_RIGHT] = place[0] + half_w;
    j->box[BOX_BOTTOM] = place[1] - half_h;
    j->box[BOX_TOP] = place[1] + half_h;
    for (k = 0; k < length; k++)
        j->keys[k] = k < count ? keys[k] : c->null;
    j->keys[length] = c->null;
    return button_machine(machine, j->keys, length + 1);
}

/* 0x9B419C and 0x9BCFE4 (the stubs below): the counter's own hub, for the online post and the accept */
u32 caravan_hall_hub(const u8 *counter)
{
    u32 hub = presenting(counter) ? caravan_hall_state.real_hub : counter[COUNTER_HUB];

    return village_group() && hub < HUB_HALL_LOW ? hub + HUB_SHIFT : hub;     /* a village's hubs 0, 1 post as 2, 3 */
}

/* 0x9B4604: the counter is left (its states 6 and 11): its own bytes again, the Hall's categories, no panel */
void caravan_hall_leave(u8 *lobby)
{
    struct caravan_hall_state *s = &caravan_hall_state;
    u8 *counter = lobby + LOBBY_COUNTER;

    if (presenting(counter)) {
        counter[COUNTER_HUB] = s->real_hub;
        counter[COUNTER_LOOK] = s->real_look;
    }
    s->real_hub = 0;
    if (!s->village)
        set_view(quest_manager_4u, VIEW_HALL);
    panel_show(PANEL_NONE);
    join_place(lobby, counter, 0);
    card_show(lobby, counter, 0);
    counter_leave(lobby);
    if (s->board) {
        s->board = 0;
        board_now(lobby);
    }
}

/* ----- the villages --------------------------------------------------------------------------------------------- */

/* The kind `kind` is one of the villages' (a quest girl's counter) */
static int village_kind(u32 kind)
{
    const struct caravan_hall_village *v = &caravan_hall_village;
    u32 i;

    for (i = 0; i < v->kind_count && i < VILLAGE_KINDS; i++)
        if (v->kinds[i] == kind)
            return 1;
    return 0;
}

/* The player is in a village whose list is the combined one, with a room up: the counters there are the Hall's */
static int village_group(void)
{
    return caravan_hall_state.village && game_control != 0 && game_online(game_control) != 0 &&
           village_kind(lobby_stage(game_control) & 0xFF);
}

/* 0x69B27C: a village's set 0 (FUN_0069b250, kind 0, with no list yet). On, in a village (online or not: a session
   may come up after the place's load, and the list is built only then): quest01.arc (the Hall's quest files) is read
   meanwhile and the set loads from the village's table (the Caravan's own, then the Hall's quests), as the Hall does
   it with quest00.arc; the categories hold the Caravan's own quests, the game's (caravan_hall_category), and the view
   is the Caravan's for good (forget_stale). */
void caravan_hall_village_load(u8 *holder, int set)
{
    struct caravan_hall_state *s = &caravan_hall_state;
    u8 *manager = resource_manager;

    s->view = VIEW_HALL;
    s->real_hub = 0;
    s->panel = PANEL_NONE;
    s->village = 0;
    s->card = 0;
    caravan_hall_join.slot = JOIN_NONE;
    s->board = 0;
    if (set != 0 || *holder_list(holder) != 0 || *holder_table(holder) != 0 || manager == 0 || game_control == 0 ||
        !village_kind(lobby_stage(game_control) & 0xFF) || !feature_on()) {
        quest_set_load(holder, set);
        return;
    }
    s->archive = (*(get_resource_fn *)(*(u8 **)manager + GET_RESOURCE))(manager, archive_dti, quest01_path, LOAD_NOW);
    s->combining = COMBINE_VILLAGE;
    s->view = VIEW_CARAVAN;
    s->village = 1;
    quest_set_load(holder, set);
    s->combining = 0;
    if (s->archive != 0)
        resource_release(s->archive);
    s->archive = 0;
}

/* 0x9EBBBC, 0x9EC534, 0x9EC56C: the quest girl's tests of the networked game (her talk's end, and its start, which
   marks the talk for the end), which keep her from opening the counter: a village with its combined list lets her
   open it */
u32 caravan_hall_net(u8 *game)
{
    return caravan_hall_state.village ? 0 : game_online(game);
}

/* The NPC `npc` is the quest girl (NPC 2, Val Habar's, or 0x47, her copy in the other villages) in a village with the
   feature on, where her counter opens with a session up: the session does not choose her lines. Not the village flag:
   her lines are picked as she appears, before the village's list loads */
static int girl_open(u8 *game, u32 npc)
{
    return (npc == NPC_QUEST_GIRL || npc == NPC_QUEST_GIRL_COPY) && feature_on() && game != 0 &&
           village_kind(lobby_stage(game) & 0xFF);
}

/* 0xA144B0: FUN_00a1445c fills an NPC's record (r4) with its lines (+ 0xF8: the line its talk says, FUN_009e29d8, and
   its bubble's) by the town's talk mode (FUN_009d6aa4): networked it takes the lines of stage 0x54, where the quest
   girl says her counter is closed until the group's hunts are done, before its idle picker (0xA40BEC) is reached; a
   quest accepted (lobby + 0x97C6), stage 0x55's. The girl's mode where her counter opens is the game's offline one */
u32 caravan_hall_talk_mode(u8 *lobby, u8 *record)
{
    u32 mode = talk_mode(lobby);

    if (mode == TALK_NETWORKED && girl_open(game_control, record[RECORD_NPC]))
        return lobby[LOBBY_ACCEPTED] ? TALK_ACCEPTED : TALK_NONE;
    return mode;
}

/* A town kind that is one of the halls (the Gathering Hall's 1 and 0xC, Dundorma's Assembly and the Elder Hall):
   seamless_coop.c is_hall's, where the town's story stays the game's online */
static int hall_kind(u32 kind)
{
    return kind == KIND_HALL || kind == KIND_HALL_ROOM || kind == KIND_HALL_BIG || kind == KIND_HALL_G;
}

/* 0xA40BEC: the idle line picker's test of the networked game (FUN_00a40b94, the NPC's id in fp, at the end of
   FUN_00a1445c): outside the Hall's kinds a networked game takes the lines of stage 0x54 too. The girl where her counter
   opens keeps her own lines (elsewhere her counter refuses a session: the game's "counter closed"); with Seamless
   Co-op's row on, where the town's story runs as offline (every town place but the halls: seamless_coop.c
   seamless_town_story B476), so does every other NPC; else the game's */
u32 caravan_hall_idle_net(u8 *game, u32 npc)
{
    if (npc == NPC_QUEST_GIRL || npc == NPC_QUEST_GIRL_COPY)
        return girl_open(game, npc) ? 0 : game_online(game);
    if (seamless_on() && game != 0 && !hall_kind(lobby_stage(game) & 0xFF))
        return 0;
    return game_online(game);
}

/* 0x2CFA28, 0x9ACDA4, 0x9AD3CC: outside the halls' kinds 1, 0xC and 0xF a networked game keeps the Open-air Kitchen
   closed (the town's state 0xD): the bench sat (the hunter's FUN_002cf934) closes it at once, the opener (FUN_009acd44)
   too, and that state tests it again for the Street Cook's line: "I'll open for business soon" networked, "no seconds"
   offline (phrase 3, a meal already eaten). With
   Seamless Co-op's row on a village's kitchen is the game's offline one, as the town's story there;
   else, and in the halls, the game's */
u32 caravan_hall_kitchen_net(u8 *game)
{
    if (seamless_on() && game != 0 && !hall_kind(lobby_stage(game) & 0xFF))
        return 0;
    return game_online(game);
}

/* 0x9DF8C8: the Quest Gate (FUN_009df264, the town's mode 9), in its state 6, draws a member's "(A) Exit Standby"
   (FUN_00a67aa4(lobby, 0, 0, 1, 0, 0x49), after the state's own tests: the session not departing, the Menu closed)
   and reads no button: the halls end the standby with their gate's second action point (kind 3, which the point
   search takes only while lobby + 0x97C6 is 6, a member standing by), whose A runs FUN_009ca764 (the town's mode 0x14:
   the room told, the standby cleared). The villages' gates have no such point (the game has no session there), so a
   member standing by at one stayed there until the holder departed or cancelled. Outside the
   halls A at the prompt does what the halls' point does; in the halls the game's own point. */
void caravan_hall_standby(u8 *lobby, u32 slot, u32 a, u32 b, u32 c, u32 message)
{
    corner_prompt(lobby, slot, a, b, c, message);
    if (lobby[LOBBY_ACCEPTED] == STANDING_BY && game_control != 0 && !hall_kind(lobby_stage(game_control) & 0xFF) &&
            facility_pressed(lobby, PAD_A))
        standby_exit(lobby, *(u8 **)(lobby + LOBBY_GATE_HUNTER));
}

/* 0x9B4008, 0x9B4280, 0x9B42F4: a Hall's counter ends an accept (offline, or after the online post) in state 0xB
   with phrase 4 (FUN_009bcb90(lobby, 4, 0)), the Guildmarm's send-off; a village's counter with a room up takes that
   way, and the quest girl's phrase 4 is the unused "dummy". At a village's counter she says the
   send-off of her own accept (FUN_00a65078, by the quest taken) */
void caravan_hall_send_off(u8 *lobby, u32 phrase, u32 answer)
{
    if (caravan_hall_state.village)
        village_send_off(lobby);
    else
        counter_phrase(lobby, phrase, answer);
}

/* 0x9B3EF4, 0x9B3F10, 0x9B3F24: the counter's accept tests the town's kind for the Hall's (a room to post to, state 6),
   else starts at once: the village with its room is the Hall's */
u32 caravan_hall_stage(u8 *game)
{
    return village_group() ? KIND_HALL : lobby_stage(game);
}

/* 0xA15B80, 0xA15B98: FUN_00a15b60(lobby, quest, ...), a quest's unlock test, picks its rules by the town's kind (the
   Hall's numbers in kinds 1 and 0xC, else the Caravan's, 0xF's own), and a number its rules do not name is open. While
   a Hall counter presents the Caravan's, a Caravan quest is tested by the Caravan's rules, as at the Caravan's counter:
   the cards and the lists hold what the village's hold */
u32 caravan_hall_unlock_kind(u8 *game, u32 quest)
{
    const struct caravan_hall_state *s = &caravan_hall_state;
    u32 kind = lobby_stage(game);

    /* (a counter presents only at a Hall's, so its kind is a Hall's) */
    return s->real_hub != 0 && s->view == VIEW_CARAVAN && quest <= CARAVAN_LAST ? KIND_CARAVAN_TOWN : kind;
}

/* The kind the Hall's sheet of hub `hub` asks (hubs 2, 3, 5: the Hall's, 4: G Rank's, 6: the big board's) */
static u32 hub_kind(u32 hub)
{
    return hub == HUB_G ? KIND_HALL_G : hub == HUB_BIG ? KIND_HALL_BIG : KIND_HALL;
}

/* 0xA48F54 (a Quest Board sheet's kind test, hub in r5) and 0xA36FC0 (the join test, hub in fp): in a village with a
   room the board's quests are the Hall's, each sheet of its hub's kind */
u32 caravan_hall_board_kind(u8 *game, u32 hub)
{
    return village_group() ? hub_kind(hub) : lobby_stage(game);
}

/* ----- the marks ------------------------------------------------------------------------------------------------- */

/* The quest of the player `player` (index of the lobby's hunters): the own one's as taken, another's by the Quest Board
   slot whose members hold him */
static u32 hunter_quest(const u8 *hunter, u32 player)
{
    u8 *lobby = lobby_scene;
    u32 session = session_control, sheet, k;
    int sheets;

    if (lobby == 0)
        return 0;
    if (hunter == player_hunter)
        return *(const u16 *)(lobby + LOBBY_QUEST);
    if (session == 0)
        return 0;
    sheets = *(const short *)(lobby + LOBBY_SHEETS);
    for (sheet = 0; (int)sheet < sheets && sheet < SHEETS; sheet++) {
        const u8 *slot = board_slot(session, sheet);
        u32 members;

        if (slot == 0)
            continue;
        members = *(const u32 *)(slot + SLOT_MEMBERS);
        for (k = 0; k < members && k < MEMBERS_MAX; k++)
            if (lobby_index(session, slot[SLOT_MEMBER + MEMBER_SIZE * k]) == player)
                return board_quest(session, sheet);
    }
    return 0;
}

/* 0x660B78: a hunter's ticket, drawn by the game; then the orange copy of its lower half over the shape shown, where it
   is, with its alpha (the ticket's group shows and hides both) */
void caravan_hall_ticket(u8 *hunter, u32 player)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    const struct ticket_record *t;
    int mark;
    u32 k, w;

    ticket_draw(hunter, player);
    if (player >= TICKETS || !marks_on())
        return;
    t = &ticket_records[player];
    if (t->pane[0] == 0 || t->pane[1] == 0)
        return;
    mark = t->shown && hall_town() && caravan_quest(hunter_quest(hunter, player));
    for (k = 0; k < 2; k++) {
        const struct ref *own = t->pane[k];
        const u32 *shape = own->node ? *(const u32 **)(own->node + NODE_DATA) : 0;
        struct ref r;
        u32 *copy = shape ? kit_sprite(&r, own->group, m->ticket_copy[player][k]) : 0;

        if (copy == 0)
            continue;
        if (mark && (shape[SP_FLAGS] & SP_SHOWN)) {
            for (w = 0; w < 4; w++) {
                copy[SP_X + w] = shape[SP_X + w];
                copy[SP_COLOURS + w] = (m->orange & RGB) | (shape[SP_COLOURS + w] & ~RGB);
            }
            copy[SP_FLAGS] |= SP_SHOWN;
        } else if (copy[SP_FLAGS] & SP_SHOWN) {
            copy[SP_FLAGS] &= ~SP_SHOWN;
        } else {
            continue;
        }
        kit_sprite_changed(&r);
    }
}

/* 0x9CA648: a Quest Board sheet, drawn by the game; then the orange lower half of its numbered tab for a Caravan
   quest in a Hall town */
void caravan_hall_sheet(u8 *lobby, u32 sheet)
{
    const struct caravan_hall_marks *m = &caravan_hall_marks;
    u32 session = session_control, group;
    struct ref r;
    u32 *copy;
    int mark;

    sheet_draw(lobby, sheet);
    if (sheet >= SHEETS || !marks_on() || !hall_town() || (group = kit_group(m->board_group)) == 0
            || (copy = kit_sprite(&r, group, m->sheet_copy[sheet])) == 0)
        return;
    mark = session != 0 && board_slot(session, sheet) != 0 && caravan_quest(board_quest(session, sheet));
    if (!mark == !(copy[SP_FLAGS] & SP_SHOWN))
        return;
    copy[SP_FLAGS] ^= SP_SHOWN;
    kit_sprite_changed(&r);
}

/* ----- the hook stubs ------------------------------------------------------------------------------------------ */

__asm__(
    "   .section .text.caravan_hall_hooks, \"ax\", %progbits\n"
    "   .arm\n"
    "   .global caravan_hall_table_hook\n"
    "   .global caravan_hall_post_hub\n"
    "   .global caravan_hall_accept_hub\n"
    "   .global caravan_hall_net_shim\n"
    "   .global caravan_hall_stage_shim\n"
    "   .global caravan_hall_sheet_kind_shim\n"
    "   .global caravan_hall_join_kind_shim\n"
    "   .global caravan_hall_unlock_kind_shim\n"
    "   .global caravan_hall_idle_net_shim\n"
    "   .global caravan_hall_kitchen_net_shim\n"
    "   .global caravan_hall_talk_mode_shim\n"
    /* FUN_0069af48 at 0x69B1BC: r0 the set's table, sb holder + 0xE604; r1-r3 and r12 are not read before they are set
       again (0x69AFA4 on), so the C call may change them; the store is the replaced instruction */
    "caravan_hall_table_hook:\n"
    "   push    {r4, lr}\n"
    "   bl      caravan_hall_table\n"
    "   str     r0, [sb]\n"
    "   pop     {r4, pc}\n"
    /* FUN_009b3a2c at 0x9B419C, `ldrb r3, [r4, #0x1B3]` (r4 the counter): r1 is live (the post's argument), r0 and r2
       are set after it, the flags too (the call at 0x9B41AC) */
    "caravan_hall_post_hub:\n"
    "   push    {r0, r1, r2, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r0, r4\n"
    "   bl      caravan_hall_hub\n"
    "   mov     r3, r0\n"
    "   add     sp, sp, #4\n"
    "   pop     {r0, r1, r2, r12, pc}\n"
    /* FUN_009bcfa0 at 0x9BCFE4, `ldrb r0, [r8, #0x1B3]` (r8 the counter), stored at once into game control + 0xD7D;
       the flags are set again before they are read (0x9BD014) */
    "caravan_hall_accept_hub:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r0, r8\n"
    "   bl      caravan_hall_hub\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the replaced `bl` of a leaf (FUN_002b5ac8, FUN_002b5ad8: r0 only): its caller may hold r1-r3 and r12 */
    "caravan_hall_net_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   bl      caravan_hall_net\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the kitchen's three `bl FUN_002b5ac8` (the bench's at 0x2CFA28, FUN_009acd44's at 0x9ACDA4, the town's state
       0xD's at 0x9AD3CC) */
    "caravan_hall_kitchen_net_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   bl      caravan_hall_kitchen_net\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    "caravan_hall_stage_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   bl      caravan_hall_stage\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the board's sheet test (FUN_00a48da0 at 0xA48F54, the sheet's hub in r5) and join test (FUN_00a36d34 at
       0xA36FC0, the hub in fp) */
    "caravan_hall_sheet_kind_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r1, r5\n"
    "   bl      caravan_hall_board_kind\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    "caravan_hall_join_kind_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r1, fp\n"
    "   bl      caravan_hall_board_kind\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the unlock test's two kind tests (FUN_00a15b60 at 0xA15B80 and 0xA15B98, the quest in r5) */
    "caravan_hall_unlock_kind_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r1, r5\n"
    "   bl      caravan_hall_unlock_kind\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the idle line picker's networked test (FUN_00a40b94 at 0xA40BEC, the NPC's id in fp) */
    "caravan_hall_idle_net_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r1, fp\n"
    "   bl      caravan_hall_idle_net\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    /* the lines' talk mode (FUN_00a1445c at 0xA144B0, the NPC's record in r4) */
    "caravan_hall_talk_mode_shim:\n"
    "   push    {r1, r2, r3, r12, lr}\n"
    "   sub     sp, sp, #4\n"
    "   mov     r1, r4\n"
    "   bl      caravan_hall_talk_mode\n"
    "   add     sp, sp, #4\n"
    "   pop     {r1, r2, r3, r12, pc}\n"
    "   .text\n");
