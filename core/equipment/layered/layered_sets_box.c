/* Layered Sets and Combined Sets: their resident
 * part, a unit of the block layered_selector. The game clears an equipment set outside the box's screens (a piece of
 * it sold: FUN_00c24270; a slot's load finding an empty box entry in it: FUN_005dd7bc): the combined sets that use it
 * go with it, at once when the sets are at hand, else when the town block next opens a list (layered_sets.c
 * combined_upkeep reads layered_sets_ui.cleared).
 *
 * Hooks (layered_equipment.py SETS_RESIDENT):
 *   sets_sale_hook  0xC24370  "bl FUN_00c1b7c8" in FUN_00c24270, the set's default name written as it is cleared (r5 the set)
 *   sets_load_hook  0x5DD9E0  "bl FUN_00c1cb34" in FUN_005dd7bc, the load's clear (r2 the set) */

#include "layered.h"
#include "layered_sets.h"

ARM void layered_sets_cleared(u32 index)
{
    struct hfls_image *im = layered_sets_now();
    if (index >= HFLS_SETS)
        return;
    if (!im) {
        layered_sets_ui.cleared[index >> 5] |= 1u << (index & 31);
        return;
    }
    for (u32 i = 0; i < HFLS_SETS; i++) {
        struct hfls_combined *c = &im->combined[i];
        if (c->flags & HFLS_REGISTERED && c->equipment == index)
            layered_clear(c, sizeof *c);     /* its name comes back as the default when a list shows it */
    }
}

__asm__(
    "   .section .text.layered_sets_box, \"ax\", %progbits\n"
    "   .arm\n"
    "   .global sets_sale_hook, sets_load_hook\n"
    "sets_sale_hook:\n"
    "   push    {r0-r3, r12, lr}\n"
    "   mov     r0, r5\n"
    "   bl      layered_sets_cleared\n"
    "   pop     {r0-r3, r12, lr}\n"
    "   ldr     pc, =sets_default_name\n"
    "sets_load_hook:\n"
    "   push    {r0-r3, r12, lr}\n"
    "   mov     r0, r2\n"
    "   bl      layered_sets_cleared\n"
    "   pop     {r0-r3, r12, lr}\n"
    "   ldr     pc, =sets_clear_game\n"
    "   .ltorg\n"
);
