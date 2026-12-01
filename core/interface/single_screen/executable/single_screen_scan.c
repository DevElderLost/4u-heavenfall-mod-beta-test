/* Single-screen mode: the passes over the GUI manager's group list that the pad update's blocks make every frame
 * (interface/single_screen/executable/single_screen.py, which places this block with the prompt block, the first of
 * the pad update's chain).
 *
 * The list is *(*(gui + 0x100) + 0x154), 0x600 pointers (0: a free slot); a group's name hash is its word +0, its flags
 * the word +0x44 (bit 0x400: shown). Each pass reads the list once and tests a group's name against a filter of the
 * names it looks for (single_screen_filter.h) before it compares them, so the list's other groups cost a load each:
 *  - gui_first_named(hashes, count, list, found): for each of the `count` hashes (0: unused), the first group whose
 *    name hash is it, else 0, in found[]: the guild card's block (single_screen_card_info.s) and the town minimap's
 *    (single_screen_minimap.s);
 *  - gui_shown_bits(table, list): the bits of the shown groups' names in `table` ((hash, bits) pairs, a 0 hash after the
 *    last; the first pair of a name), or'd: the prompt block's modes after the first (single_screen_prompt.s).
 * Plain AAPCS functions with no floating point: they keep r4-r11 and every VFP register.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with single_screen_scan.ld where it places the
 * block).
 */

typedef unsigned int u32;
typedef unsigned char u8;

#include "single_screen_filter.h"

#define SLOTS 0x600                 /* the GUI manager's group list */
#define SHOWN 0x400u                /* group + 0x44: the group is shown */

#define W(p, off) (*(volatile u32 *)((p) + (off)))
#define P(p, off) (*(u8 *volatile *)((p) + (off)))

void gui_first_named(const u32 *hashes, u32 count, u8 *list, u8 **found);
u32 gui_shown_bits(const u32 *table, u8 *list);

__attribute__((section(".text.entry"))) void gui_first_named(const u32 *hashes, u32 count, u8 *list, u8 **found)
{
    struct filter f;
    filter_clear(&f);
    for (u32 k = 0; k < count; k++) {
        found[k] = 0;
        if (hashes[k])
            filter_add(&f, hashes[k]);
    }
    for (u32 i = 0; i < SLOTS; i++) {
        u8 *group = P(list, 4 * i);
        if (!group)
            continue;
        u32 hash = W(group, 0);
        if (!hash || !filter_may(&f, hash))
            continue;
        for (u32 k = 0; k < count; k++)
            if (hashes[k] == hash && !found[k])
                found[k] = group;
    }
}

u32 gui_shown_bits(const u32 *table, u8 *list)
{
    struct filter f;
    filter_clear(&f);
    for (const u32 *entry = table; entry[0]; entry += 2)
        filter_add(&f, entry[0]);
    u32 bits = 0;
    for (u32 i = 0; i < SLOTS; i++) {
        u8 *group = P(list, 4 * i);
        if (!group || !(W(group, 0x44) & SHOWN))
            continue;
        u32 hash = W(group, 0);
        if (!filter_may(&f, hash))
            continue;
        for (const u32 *entry = table; entry[0]; entry += 2)
            if (entry[0] == hash) {
                bits |= entry[1];
                break;
            }
    }
    return bits;
}
