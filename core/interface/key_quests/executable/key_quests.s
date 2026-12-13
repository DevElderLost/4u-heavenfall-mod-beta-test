@ Key quest marks in the quest list: the hook's stub (interface/key_quests/executable/key_quests.py,
@ key_quests.c).
@
@ FUN_00a774f8 refreshes the eight rows of the quest list. In each row it ends with
@ `bl FUN_00a397f4(layout, group, hash of button_<n>, r6 == 3)` (0xA77918), the sprite of the third state. That call is
@ replaced by one to `key_mark`, which makes it and then hands the row to key_marks_row (key_quests.c), which shows or
@ hides the row's two stars.
@
@ Live at the hook: r0-r3 the arguments of the replaced call, r4 the row (0-7), r5 the list's controller (the rows'
@ quest ids are u16 at r5 + 0x22 + 2 * row), r6 the state; the function's frame has the layout at [sp + 0x68] and
@ the group hash at [sp + 4]. r4-r6 are kept (r4 is pushed too, to keep sp 8-aligned for the callees).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start

    .equ LAYOUT, 0x68 + 8             @ [sp + 0x68] of the function, past the 2 words pushed here
    .equ GROUP, 4 + 8

_start:
    .global key_mark
key_mark:
    push    {r4, lr}
    bl      gui_sprite                @ the call the hook replaced
    mov     r0, r4                    @ the row
    mov     r1, r5                    @ the list's controller
    ldr     r2, [sp, #LAYOUT]
    ldr     r3, [sp, #GROUP]
    bl      key_marks_row
    pop     {r4, pc}
