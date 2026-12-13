/* Village story cutscenes played together online: the message 0x4E. Plain C, no game call: the glue (story_cutscenes.c)
reads the session into a struct story_session; the
 * tests compile it on the PC.
 *
 * PC port: plain C.
 */
#ifndef STORY_MESSAGE_H
#define STORY_MESSAGE_H

#include "story_machine.h"

#define STORY_MSG_TYPE 0x4E
#define STORY_MSG_VERSION 1
#define STORY_MSG_SIZE 32
#define STORY_ID_SIZE 8
#define STORY_MEMBERS 4             /* session slots */

struct story_session {              /* what the receiver checks a message against (the glue reads it from the game) */
    u32 own_slot;                   /* this console's session slot (S + 0x87B8) */
    u32 station;                    /* the station the network delivered the message from (r1 at 0x2497F0): the
                                       sender's session slot */
    u32 count;                      /* quest players (gm + 0x2D) */
    u32 player_slot[STORY_PLAYERS]; /* quest player p's session slot (gm + 0x2E10 + p * 0xC) */
    u8 here[STORY_MEMBERS];         /* per session slot: its member present and its info valid */
    u8 id[STORY_MEMBERS][STORY_ID_SIZE];    /* per session slot: the hunter id its info holds (+ 0x187) */
};

/* The 32 bytes of note `n`, sent from session slot `own_slot` by the hunter `own_id` (8 bytes) */
void story_encode(u8 *out, const struct story_note *n, u32 own_slot, const u8 *own_id);

/* The note of the message `msg` (`size` bytes) from another member, with `player` its sender's quest player: 1; 0 for
   one dropped (too short, another type or version, a wrong checksum, a slot that is not the station it came from,
   from our own slot or a slot of no quest player,
   from a slot whose info holds another hunter id, an unknown kind). Its quest, cutscene and E are the machine's to
   check (story_hear). */
u32 story_decode(struct story_note *n, const u8 *msg, u32 size, const struct story_session *s);

#endif
