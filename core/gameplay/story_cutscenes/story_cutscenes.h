/* Village story cutscenes played together online (gameplay/story_cutscenes/story_cutscenes.c; docs/gameplay/
 * quest_cutscenes_online.md, "As built"): what other blocks may read. The block is resident.
 *
 * PC port: plain C.
 */
#ifndef STORY_CUTSCENES_H
#define STORY_CUTSCENES_H

#include "story_machine.h"

/* The notices' view: the start of the variable story_cutscenes_state, written once a frame in a quest by the block and
   only read elsewhere. Every per-player field is by quest player (0 to count - 1, `own` ours). */
struct story_view {
    u8 phase;                       /* STORY_OFF .. STORY_PLAY (story_machine.h) */
    u8 number;                      /* the cutscene's number in this quest (its event player slot); STORY_NONE: none */
    u8 area;                        /* its area, E */
    u8 finder;                      /* the quest player who found it (from GATHER on); STORY_NONE: none yet */
    u8 count, own;                  /* quest players; ours */
    u8 seen;                        /* a bit per quest player whose save has seen this cutscene */
    u8 known;                       /* a bit per quest player whose answer (SEEN) arrived */
    u8 ready;                       /* a bit per quest player whose cutscene is loaded and held (READY) */
    u8 connected;                   /* a bit per quest player still in the session */
    u8 votes, needed;               /* the skip vote among the members who watch it with us: their votes, their number
                                       (a member it started without, or one who left, is no part of either) */
    u8 status[STORY_PLAYERS];       /* per quest player: STORY_TRAVELLING .. STORY_THERE; 0 not known */
    u8 held;                        /* 1: this console holds the loaded cutscene (the event player's state 3) until
                                       START: the screen is to be black */
    u8 travelling;                  /* 1: our hunter is on its way to E (moved there, in the cart, loading an area) */
    u8 showing;                     /* 1: the current cutscene shows here (the event player's states 4 and 5) */
    u8 can_skip;                    /* 1: START skips a story cutscene here (the START row on) */
    u8 alone;                       /* STORY_ALONE_*: this console plays the current cutscene apart from the others */
    u8 without;                     /* a bit per quest player the current cutscene started without (START's value) */
    u8 apart;                       /* not 0: a story cutscene is queued and a member's game lacks the feature: each
                                       console plays them as the game does (set at the load, a number of its own
                                       for each such load, so the notices tell each once whatever view they saw) */
    u8 cover;                       /* 1: the quest ended while a story cutscene was loaded here: the screen is to be
                                       black until the event player lets it go */
};
_Static_assert(sizeof(struct story_view) == 24, "the notices read 24 bytes");

/* A reader declares the variable as its view: `extern const struct story_view story_cutscenes_state;` (the block's own
   struct story_state starts with it) */

#endif
