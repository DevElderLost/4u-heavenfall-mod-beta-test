/* The save object's layout in the game version this executable is (core/game/executable/save_base.py; docs/save/
 * mh4g_save.md). The C of a block that reads or writes the save object names an offset as the update's (the numbers
 * every block knows) plus the version's shift from this block; the update, MH4U's base games and the zero words of an
 * unrebased image all shift by 0.
 *
 *   SAVE_OBJ(n)       a place in the save object's header or data, `n` the update's offset from the object (the data
 *                     starts SAVE_DATA in; the zenny at 0x90 is the data's 0x34)
 *   SAVE_AFTER(n)     a place in what follows the data (the sets block, the Guild Card book, the own cards, the Quest
 *                     Pool), `n` the update's offset from the object
 *   SAVE_CARD_AT(n)   a place in a Guild Card past its middle (its hunter id, the update's +0x18C), `n` the update's
 *                     offset from the card
 *   SAVE_COPY_SIZE    the size of the save data a slot's buffer holds (the update's 0x15204)
 * Resident: the packs' blocks read it too. */
#ifndef HEAVENFALL_SAVE_LAYOUT_H
#define HEAVENFALL_SAVE_LAYOUT_H

struct save_layout {
    int data;                   /* the shift of the data's start and of the header's fields after it */
    int after;                  /* the shift of what follows the data, from the object's start */
    int slot;                   /* the shift of SAVE_COPY_SIZE */
    int card;                   /* the shift of a Guild Card's fields past its middle */
    unsigned transfer;          /* the file task's byte that says a transfer of hunters is on (0: the version has none) */
    unsigned no_heav;           /* 1: no file of this version holds anything of Heavenfall's own saves */
};
extern const struct save_layout save_layout;

#define SAVE_OBJ(n)       ((n) + save_layout.data)
#define SAVE_AFTER(n)     ((n) + save_layout.after)
#define SAVE_CARD_AT(n)   ((n) + save_layout.card)
#define SAVE_DATA         SAVE_OBJ(0x5C)
#define SAVE_COPY_SIZE    ((unsigned)(0x15204 + save_layout.slot))

#define SAVE_BOOK         SAVE_AFTER(0x15260)       /* the Guild Card book: card n at + n * 0x1200 */
#define SAVE_OWN_CARDS    SAVE_AFTER(0x85A60)       /* the own Guild Cards, one for each hunter slot, 0x1200 apart */
#define SAVE_GUILD_QUEST_POOL SAVE_AFTER(0xCA2E8)   /* the Quest Pool: 50 Guild Quests of 0x130 */
#define CARD_ID           SAVE_CARD_AT(0x18C)       /* in a Guild Card: the hunter's id, 8 bytes */
#define SAVE_OWN_IDS      (SAVE_OWN_CARDS + CARD_ID)    /* the first own card's hunter id */

#endif
