/* Whether a row of the Wyporium's "Trade Materials" table is open. The game asks FUN_00c21fe0(save, quest) at three
places, once per row (the list builder FUN_00a53160,
 * the hub build's obtained bits FUN_009dd4c8, the menu's bright line at 0x9B6F40): each `bl` goes to trade_row_open.
 * A game row keeps its quest, cleared or not. A row the mod adds carries the marker TRADE_RANK_QUEST + its rank
 * (trades.py): it opens when its rank does, as Layered Gear's looks of the rank do.
 *
 * In an Android build (trade_rows_launcher), the launcher's options can turn Layered Gear off, and the trades of XX's
 * materials with it (a build without Layered Gear has none): every added row is then closed, so the three readers skip
 * it as they skip a game row whose quest is not cleared, and the list, its pages, the menu's bright line and the
 * obtained bits are the game's. Its "by rank" off
 * (LAUNCHER_OFF_BY_RANK) opens every rank from the start, as a build without layered_by_rank (its lists UNLOCK_OPEN). */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define GAME __attribute__((long_call))
#define ARM __attribute__((target("arm"), noinline))

#include "rank_unlock.h"
#include "../../interface/mod_settings/launcher_options.h"

#define TRADE_RANK_QUEST 0xFFF0          /* trades.py MARKER_QUEST */

extern const u16 wyporium_trade_rows_data[RANKS - 1][UNLOCK_ROOM];

/* 1 in an Android build, whose title reads the launcher's options (trades.py LAUNCHER_LABEL); 0 otherwise. */
__attribute__((used, section(".rodata.trade_rows_launcher"))) const volatile u8 trade_rows_launcher = 0;

/* The highest rank open: every one while the launcher has "by rank" off */
static u32 trade_rank(void)
{
    if (trade_rows_launcher && launcher_turned_off(LAUNCHER_OFF_BY_RANK))
        return RANKS - 1;
    return rank_unlocked(wyporium_trade_rows_data);
}

ARM u32 trade_row_open(u32 save, u32 quest)
{
    if (quest - TRADE_RANK_QUEST < RANKS)
        return !(trade_rows_launcher && launcher_turned_off(LAUNCHER_OFF_LAYERED)) &&
               quest - TRADE_RANK_QUEST <= trade_rank();
    return quest_cleared(save, quest);
}
