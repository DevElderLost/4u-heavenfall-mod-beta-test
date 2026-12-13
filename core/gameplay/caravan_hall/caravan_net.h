/* The Caravan's quests in the Hall online: who may see a post (gameplay/caravan_hall/caravan_net.c; docs/gameplay/
 * caravan_in_hall.md, "Players without the option"). The block is resident: any block, a town pack's too, may call
 * these.
 *
 * PC port: plain C.
 */
#ifndef CARAVAN_NET_H
#define CARAVAN_NET_H

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

/* The bits a member announces in its message 0x4D */
#define CARAVAN_NET_VISIBLE 0x01u     /* the Caravan's quests in the Hall are on (their row, or Multijugador total) and
                                         this console's quest list holds them */
#define CARAVAN_NET_SEAMLESS 0x02u    /* Multijugador total (the row seamless_coop) is on */
#define CARAVAN_NET_STORY 0x04u       /* story cutscenes together, version 1 (gameplay/story_cutscenes/; docs/gameplay/
                                         quest_cutscenes_online.md): the build has them and the Caravan's quests online
                                         are on (their row, or Multijugador total) */

/* Member `member` (a session slot 0-3, the board's member number and the transport's destination) has announced every
   bit of `bits` and is still the hunter it announced them for. Our own slot, an empty slot, a member that announced
   nothing and a slot another hunter took since: 0. */
int caravan_net_has(u32 member, u32 bits);

/* The bits a member needs to see a post of quest `quest` (caravan_net.py QUEST_FILTERS); 0: every member sees it */
u32 caravan_net_quest_bits(u32 quest);

/* This console's own bits, as last worked out (the board's tick) */
u32 caravan_net_local_bits(void);

/* FUN_00bb4a44(net, buffer, size, dest, flags, channel) for a Quest Board message, filtered by this console's own
   board record: when it holds a quest of caravan_net_quest_bits != 0, the members without those bits get nothing (a
   state-0 kind 4 in place of a kind 4 or a kind 8), the others the message. Any other record: the game's send. */
void caravan_net_board_send(void *net, const u8 *buffer, u32 size, u32 dest, u32 flags, u32 channel);

#endif
