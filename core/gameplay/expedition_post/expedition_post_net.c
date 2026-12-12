/* Expeditions posted as quests: the
 * quest's network gates. FUN_0069b504 sets the quest word's bit 0x40000000 on every expedition, and the game reads
 * that bit beside the room's test as "this quest is played alone": the console sets the quest up offline, sends the
 * room nothing, waits for no one and never withdraws its board post. A posted expedition set off from the board with
 * a room up is one quest of the room: these gates read it as a networked quest. The bit's other readers (the
 * expedition's own rules: arrivals, gathering, results, the Guild Quests it finds) keep it.
 *
 * The game functions it changes (expedition_post.py NET_TESTS and NET_CALLS; canonical addresses, the version maps
 * carry them): each `tst r0, #0x40000000` there becomes `bl expedition_net_tst` (the `ands` of FUN_006b1c48
 * `bl expedition_net_ands`; expedition_post_net.s) and each `bl FUN_0069aef8` there `bl expedition_local`:
 *   FUN_0069b384 (the quest scene's set-up: FUN_002b50d0 or FUN_002b4e50; the hunters' count), FUN_0069cd98,
 *   FUN_0069f2f8, FUN_006a162c, FUN_006a92d0, FUN_006a9f74, FUN_006a9ff4, FUN_006ab1c8, FUN_006aba40 (the quest over
 *   or failed: told to the room; the board post withdrawn), FUN_006ac148, FUN_006ad61c, FUN_006ad6a0, FUN_006b04e4,
 *   FUN_006b1c48, FUN_006b2830, FUN_006b5f44, FUN_006b7028, FUN_006bc3f0, FUN_006bc764; FUN_002466f8 and
 *   FUN_00244b10 (the quest messages' broadcast), FUN_006832c8, FUN_0068907c, FUN_0068545c (the room's members),
 *   FUN_0097e060, FUN_00661a30, FUN_006638d8, FUN_00696bc0, the quest scene's steps (0x65B9FC, 0x65BFF4; its end
 *   0x65C624: the board post withdrawn) and FUN_00b670c0.
 *
 * No field of the quest manager is read here (MH4G's lie elsewhere): the bit through the game's own FUN_0069aef8.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with expedition_post_net.ld).
 */

#include "expedition_post.h"

extern struct expedition_post_state expedition_post_state;
extern u8 *game_control;                                    /* the variable holding the game control */
extern u32 game_online(const u8 *game);                     /* FUN_002b5ac8: the game is networked (a room is up) */
extern int quest_no_box_rewards(const u8 *manager);        /* FUN_0069aef8: the quest word's bit 0x40000000, 0/1 */

/* 1 while this quest is a posted expedition set off from the board (expedition_start, at every quest's start) and a
   room is up: the room plays it together */
int expedition_networked(void)
{
    return expedition_post_state.valid && game_control != 0 && game_online(game_control) != 0;
}

/* The calls of FUN_0069aef8 at the gates: the bit, unless the quest is a posted expedition the room plays */
int expedition_local(const u8 *manager)
{
    return quest_no_box_rewards(manager) && !expedition_networked();
}
