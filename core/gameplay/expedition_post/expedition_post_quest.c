/* Expeditions posted as quests: the quest's part. A posted expedition plays the
 * poster's record, and the rare bit of the poster's rank, on every console; the quest asks the game for that bit
 * through the call below, which the town's block (expedition_post.c) answered with the poster's.
 *
 * The game functions it changes (expedition_post.py; canonical addresses, the version maps carry them):
 *   0x25A77C  FUN_0025a698's `bl FUN_00c22b5c` (the forest's first quest mark)   -> expedition_rare
 *   0x25A7D4  FUN_0025a698's `bl FUN_00c22b5c` (the second)                       -> expedition_rare
 *   0x25A834  FUN_0025a698's `bl FUN_00c22b5c` (the third)                        -> expedition_rare
 *   0x6AB62C  FUN_006ab4bc's `bl FUN_00c22b5c` (the result's)                     -> expedition_rare
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with expedition_post_quest.ld).
 */

#include "expedition_post.h"

extern struct expedition_post_state expedition_post_state;
extern int expedition_rare_of(u8 *save, u32 rank);          /* FUN_00c22b5c(save, rank): the rank's rare bit */

/* The rank's rare bit: the poster's while this quest is a posted expedition of that rank, else the save's */
int expedition_rare(u8 *save, u32 rank)
{
    const struct expedition_post_state *s = &expedition_post_state;

    if (s->valid && rank == s->rank)
        return s->rare;
    return expedition_rare_of(save, rank);
}
