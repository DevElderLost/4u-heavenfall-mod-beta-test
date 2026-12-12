@ Expeditions posted as quests: the stubs of expedition_post_net.c's gates. Each stands for one instruction of the game,
@ a test of the quest word's bit 0x40000000 in r0, and sets the
@ flags that test sets, over the word with the bit cleared while expedition_networked says the room plays the quest.
@ Every other register is kept (lr is the site's own: each site's function saved it and never uses it as a value).

    .section .text.expedition_post_net_stubs, "ax", %progbits
    .arm

@ `tst r0, #0x40000000` (expedition_post.py NET_TESTS, TST_R0): the flags only
    .global expedition_net_tst
expedition_net_tst:
    push    {r0-r3, r12, lr}
    bl      expedition_networked
    cmp     r0, #0
    ldr     r0, [sp]
    bicne   r0, r0, #0x40000000
    tst     r0, #0x40000000
    pop     {r0-r3, r12, pc}

@ `ands r0, r0, #0x40000000` (FUN_006b1c48, ANDS_R0): the flags and r0
    .global expedition_net_ands
expedition_net_ands:
    push    {r0-r3, r12, lr}
    bl      expedition_networked
    cmp     r0, #0
    ldr     r0, [sp]
    bicne   r0, r0, #0x40000000
    ands    r0, r0, #0x40000000
    add     sp, sp, #4
    pop     {r1-r3, r12, pc}
