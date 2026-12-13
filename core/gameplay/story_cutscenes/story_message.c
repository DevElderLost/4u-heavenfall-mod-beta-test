/* Village story cutscenes played together online: the message 0x4E (story_message.h; docs/gameplay/
 * quest_cutscenes_online.md, "The message"). Plain C, no game call.
 *
 * A received value never indexes an array: the sender's slot and quest player are found by comparing with this
 * console's own numbers in a loop, and the loop's own counter is what is used.
 *
 * The sender: byte 1 names its session slot and bytes 4-11 its hunter id, which every member knows; the station the
 * network delivered the message from must be that slot (station and session slot are the same number: measured in a
 * two-member session), so no member speaks in another's name.
 */

#include "story_message.h"

/* The message's bytes */
#define AT_ZERO 0
#define AT_SLOT 1                   /* the sender's session slot (the send ORs 0x80 in) */
#define AT_TYPE 2
#define AT_VERSION 3
#define AT_ID 4                     /* 8 bytes */
#define AT_KIND 12
#define AT_ABOUT 13
#define AT_EVENT 14                 /* u16 */
#define AT_QUEST 16                 /* u32 */
#define AT_AREA 20
#define AT_FROM 21
#define AT_DOOR 22
#define AT_VALUE 23
#define AT_NUMBER 24
#define AT_CHECK 31                 /* bytes AT_TYPE to AT_CHECK add up to 0 */
#define SLOT_MASK 0x7F

void story_encode(u8 *out, const struct story_note *n, u32 own_slot, const u8 *own_id)
{
    u32 sum = 0;

    for (u32 i = 0; i < STORY_MSG_SIZE; i++)
        out[i] = 0;
    out[AT_SLOT] = (u8)own_slot;
    out[AT_TYPE] = STORY_MSG_TYPE;
    out[AT_VERSION] = STORY_MSG_VERSION;
    for (u32 i = 0; i < STORY_ID_SIZE; i++)
        out[AT_ID + i] = own_id[i];
    out[AT_KIND] = n->kind;
    out[AT_ABOUT] = n->about;
    out[AT_EVENT] = (u8)n->event;
    out[AT_EVENT + 1] = (u8)(n->event >> 8);
    for (u32 i = 0; i < 4; i++)
        out[AT_QUEST + i] = (u8)(n->quest >> (8 * i));
    out[AT_AREA] = n->area;
    out[AT_FROM] = n->from;
    out[AT_DOOR] = n->door;
    out[AT_VALUE] = n->value;
    out[AT_NUMBER] = n->number;
    for (u32 i = AT_TYPE; i < AT_CHECK; i++)
        sum += out[i];
    out[AT_CHECK] = (u8)(0 - sum);
}

u32 story_decode(struct story_note *n, const u8 *msg, u32 size, const struct story_session *s)
{
    u32 sum = 0, sent = msg[AT_SLOT] & SLOT_MASK, slot = STORY_NONE, player = STORY_NONE;

    if (size < STORY_MSG_SIZE || msg[AT_TYPE] != STORY_MSG_TYPE || msg[AT_VERSION] != STORY_MSG_VERSION)
        return 0;
    for (u32 i = AT_TYPE; i < STORY_MSG_SIZE; i++)
        sum += msg[i];
    if ((sum & 0xFF) != 0 || msg[AT_KIND] < STORY_SEEN || msg[AT_KIND] > STORY_KINDS)
        return 0;
    for (u32 k = 0; k < STORY_MEMBERS; k++)    /* the slot it claims is the station it came from */
        if (k == sent && k == s->station && k != s->own_slot && s->here[k])
            slot = k;
    if (slot == STORY_NONE)
        return 0;
    for (u32 i = 0; i < STORY_ID_SIZE; i++)
        if (msg[AT_ID + i] != s->id[slot][i])
            return 0;
    for (u32 p = 0; p < s->count && p < STORY_PLAYERS; p++)
        if (s->player_slot[p] == slot)
            player = p;
    if (player == STORY_NONE)
        return 0;
    n->kind = msg[AT_KIND];
    n->about = msg[AT_ABOUT];
    n->number = msg[AT_NUMBER];
    n->value = msg[AT_VALUE];
    n->from = msg[AT_FROM];
    n->door = msg[AT_DOOR];
    n->area = msg[AT_AREA];
    n->player = (u8)player;
    n->event = (u16)(msg[AT_EVENT] | msg[AT_EVENT + 1] << 8);
    n->pad = 0;
    n->quest = (u32)msg[AT_QUEST] | (u32)msg[AT_QUEST + 1] << 8 | (u32)msg[AT_QUEST + 2] << 16 |
               (u32)msg[AT_QUEST + 3] << 24;
    return 1;
}
