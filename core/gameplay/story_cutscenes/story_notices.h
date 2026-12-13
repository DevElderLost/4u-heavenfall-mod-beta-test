/* What players are told while a village story cutscene is played together online (gameplay/story_cutscenes/notices.py):
the data and the state the two blocks share, story_notices.c
 * (the banner, in a quest) and story_notices_fill.c (the message box's lines, resident).
 *
 * PC port: plain C.
 */
#ifndef STORY_NOTICES_H
#define STORY_NOTICES_H

#include "story_cutscenes.h"

#define NOTICE_LANGUAGES 6          /* notices.py LANGUAGES: by game control + 0x11 (0 jpn, 1 eng, 2 fre, 3 spa, 4 ger,
                                       5 ita) */
#define NOTICE_TEXTS 20             /* notices.py TEXTS, in their order: */
enum {
    T_MEMBER, T_MEMBER_TRAVELLING, T_MEMBER_CART, T_MEMBER_LOADING, T_WAIT_ONE, T_WAIT_MANY, T_VOTE, T_FOUND_1,
    T_FOUND_OWN_1, T_FOUND_2, T_LEFT, T_MONSTER_1, T_MONSTER_2, T_HUNTER, T_WITHOUT, T_LATE_1, T_LATE_2, T_ALONE,
    T_APART_1, T_APART_2
};
#define NOTICE_POOL 2560            /* notices.py POOL: the texts' characters, each text NUL-ended */
#define MARK_NAME 1                 /* notices.py MARKS: in a text, a member's name, */
#define MARK_MEMBER 2               /* a member text (the name and the member's state), */
#define MARK_COUNT 3                /* two numbers, a/b, */
#define MARK_AREA 4                 /* the scene's area */
#define NOTICE_LINES 6              /* notices.py LINES: the banner's lines */
#define LINE_CHARS 64               /* a line's room, its NUL included */
#define NAME_CHARS 12               /* a hunter name's room, its NUL included */
#define NAME_LETTERS 10             /* notices.py NAME_ROOM: the game's limit, the characters a name keeps */
#define LINE_TIME_UNIT 16           /* a line's time: in 16ths of a 60th of a second, the unit of the game's frame time
                                       (two bytes hold a minute; notices.py TIME_PER_SECOND) */
#define BOX_LINES 8                 /* the message box's lines kept for its filler, by the entry's argument */
#define NOTICE_MESSAGE 0xF5A0       /* notices.py MESSAGE: the message id of the box's entries of ours (Dialog holds 34) */

struct notices_data {               /* the block story_notices_data (notices.py data_block) */
    u32 group_hash;                 /* ~crc32 of the group's name, */
    u32 black_hash;                 /* of the black's null, */
    u32 lines_hash;                 /* of the lines' null */
    u32 group_index;                /* the group's slot in the GUI manager */
    u32 layer, priority;
    float centre_width;             /* a line's middle piece as the layout has it: scaled to the text's width */
    u16 line_time;                  /* how long a banner line shows, in LINE_TIME_UNITs (notices.py TIME_PER_SECOND), */
    u16 box_time;                   /* how long the message box holds one of our entries, */
    u16 vote_time;                  /* how long the skip vote's line stays each time it appears or its count changes */
    u16 unused;
    u16 text[NOTICE_LANGUAGES][NOTICE_TEXTS];   /* each text's start in pool */
    u16 pool[NOTICE_POOL];
};

struct notices_state {              /* the variable story_notices_state */
    u32 group;                      /* the group found last, 0: none */
    u32 black;                      /* the black's null, 0: not the layout's panes */
    u32 line[NOTICE_LINES];         /* each line's null, */
    u32 left[NOTICE_LINES];         /* its left cap's null, */
    u32 right[NOTICE_LINES];        /* its right cap's, */
    u32 centre[NOTICE_LINES];       /* its middle piece's, */
    u32 text[NOTICE_LINES];         /* its text */
    struct story_view stale;        /* the view when the group was found: the block's, maybe a quest earlier */
    struct story_view last;         /* the view the last frame drew */
    u32 shown[NOTICE_LINES];        /* a hash of the text each line holds (valid once its bit of `laid` is set) */
    u16 next[NOTICE_LINES][LINE_CHARS];     /* what each line is to hold this frame */
    u16 name[STORY_PLAYERS][NAME_CHARS];    /* each quest player's name, kept while the hunter is gone */
    u16 extra[2][LINE_CHARS];       /* the lines of the gathering and of the scene's start */
    u16 extra_time;                 /* how long they still show (LINE_TIME_UNITs), counted while the banner shows
                                       them and no area loads here */
    u8 armed;                       /* the view is this quest's */
    u8 shown_group;                 /* the group is shown */
    u8 there;                       /* our hunter waits in the area of a scene the monster waits for */
    u8 box_next;                    /* the next of box */
    u8 laid;                        /* a bit per line whose text was laid out since the group was found */
    u8 told;                        /* the view's `apart` the box said last (story cutscenes play apart) */
    u16 box[BOX_LINES][LINE_CHARS]; /* the message box's lines of ours, by its entry's argument */
    u32 entry;                      /* the game's message box entry we queued last (0: none), to hold it while it shows */
    u16 box_left;                   /* how long that entry is still held (LINE_TIME_UNITs), counted once it shows */
    u16 vote_left;                  /* how long the vote line still shows (LINE_TIME_UNITs) */
    u8 box_held;                    /* the entry has shown, its time is counting */
    u8 vote_done;                   /* the vote line has shown in this cutscene: it never shows again in it */
    u8 unused[2];
};

_Static_assert(sizeof(struct notices_data) == 5396, "blocks.py STORY_NOTICES_DATA_SIZE, notices.py data_block");
_Static_assert(sizeof(struct notices_state) == 2364, "blocks.py STORY_NOTICES_STATE_SIZE");
_Static_assert((BOX_LINES & (BOX_LINES - 1)) == 0, "box_line wraps by a mask: the build has no division helper");

extern const struct notices_data story_notices_data;
extern struct notices_state story_notices_state;

#endif
