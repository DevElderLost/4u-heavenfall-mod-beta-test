/* Expeditions posted as quests: what the town block and the quest block share. */

#ifndef EXPEDITION_POST_H
#define EXPEDITION_POST_H

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef signed char s8;

#ifndef GAME
#define GAME __attribute__((long_call))
#endif

#define EXPEDITION_FIRST 45000    /* the Everwood expeditions' quests: 45000 + rank */
#define EXPEDITION_RANKS 3        /* its three ranks */
#define RECORD_SIZE 0x108         /* an expedition's record (save + 0x5C + 0xE8A8 + 0x108 * rank) */
#define RARE_BIT 1                /* the post's header byte: the poster's rare bit of that rank */
#define POST_MARK 0xA0            /* ... with this in its high bits (a version of the payload) */
#define POST_MARK_MASK 0xFE

/* The variable expedition_post_state (resident: the town writes it as a quest starts, the quest and its result read
   it): the record and the rare bit of the expedition this console plays, while it plays another hunter's. */
struct expedition_post_state {
    u8 valid;                     /* 1: this quest is a posted expedition: its record came from the board */
    u8 rank;                      /* its rank, 0-2 */
    u8 rare;                      /* the poster's rare bit of that rank (0 or 1) */
    u8 pad;
    u8 record[RECORD_SIZE];       /* the poster's record */
    u8 cursor;                    /* the window's cursor: 0 Depart, 1 the new button (the pad's D-pad moves it) */
    u8 confirm;                   /* 1: the Yes / No window of a post is open */
    u8 touching;                  /* a finger was down on the last frame, */
    u8 began;                     /* and it came down on the new button */
    u32 frame;                    /* the frame this block last ran (the window was closed in between: a gap) */
};

#endif
