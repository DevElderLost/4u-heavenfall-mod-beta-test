@ Layered Sets and Combined Sets: their save's two call sites' stubs (core/equipment/layered/layered_sets_save.py,
@ layered_sets_save.c).
@
@ layered_sets_store_stub  bl from FUN_002ae94c (the card's save step, state 0xC) at 0x2AE9FC, which replaces its
@                          `bl FUN_002adedc` (the card's builder; r0 = r6 = the task): the builder called, then
@                          layered_sets_store(task), before the step posts the card's write (FUN_002ae168). r4-r11 kept;
@                          the step reads no r0-r3 nor the flags after the site.
@ layered_sets_load_stub   bl from FUN_002ae018 (the card's read step) at 0x2AE060, which replaces its `cmp r0, #0`
@                          after the reader's call (r0 its answer, r6 the task): when the reader took the card (1: its
@                          sum and hunter checked, its sets copied into the save), layered_sets_load(task); then the
@                          `cmp r0, #0` on the answer, every register as it was.
@
@ Each function pushes an even number of registers, so sp is 8-aligned at the site (the C's calls need it).
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start, layered_sets_store_stub, layered_sets_load_stub

_start:
layered_sets_store_stub:
    push    {r4, lr}
    mov     r4, r0
    bl      card_build
    mov     r0, r4
    bl      layered_sets_store
    pop     {r4, pc}

layered_sets_load_stub:
    push    {r0-r3, r12, lr}
    cmp     r0, #1
    moveq   r0, r6
    bleq    layered_sets_load
    pop     {r0-r3, r12, lr}
    cmp     r0, #0
    bx      lr
