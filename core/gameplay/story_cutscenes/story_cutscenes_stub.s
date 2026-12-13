@ Village story cutscenes played together online: the hook stubs of story_cutscenes.c (docs/gameplay/
@ quest_cutscenes_online.md, "As built"). Each keeps what the game function it stands for keeps: FUN_00af9ab0 changes
@ only r0 and r2, FUN_001a1ff8 and FUN_00b08230 only r0 and r1, FUN_00c1c278 only r0 to r3; the C may change r0 to r3
@ and r12, so r1 to r3 and r12 are kept around it (r4 too, for an 8-byte aligned stack).

    .section .text.story_cutscenes_stubs, "ax", %progbits
    .arm

@ 0x1A0274, a branch (FUN_001a01b8's tail `b FUN_00c1c278`): r0 the save, r1 the event; lr the caller's
    .global story_seen_tail
story_seen_tail:
    push    {r1-r4, r12, lr}
    bl      story_seen
    pop     {r1-r4, r12, pc}

@ 0x19E404 and 0x1A1BB4 (`bl FUN_00af9ab0`): r0 sPlayer, r1 the hunter's index
    .global story_actor_hook
story_actor_hook:
    push    {r1-r4, r12, lr}
    bl      story_actor
    pop     {r1-r4, r12, pc}

@ 0x94D2D0 (`bl FUN_001a1ff8`): r0 the event player
    .global story_still_hook
story_still_hook:
    push    {r1-r4, r12, lr}
    bl      story_still_test
    pop     {r1-r4, r12, pc}

@ 0xB3C920 (`bl FUN_00b08230`): r0 the hunter
    .global story_draw_hook
story_draw_hook:
    push    {r1-r4, r12, lr}
    bl      story_draw
    pop     {r1-r4, r12, pc}

@ 0x19E9D0 (`bl FUN_0030978c`): r0 the sound control, r5 the event player
    .global story_hold_hook
story_hold_hook:
    mov     r1, r5
    b       story_hold

@ 0x2497F0, a branch from FUN_002497d4 for the types 0x18 and up: r5 S, r4 the message, r3 its size, r1 the station
@ (the session slot it came from). Ours (0x4E) is handled here: story_receive(S, message, size, station); the others go
@ on to caravan_net's hook, which reads the same registers
    .global story_receive_hook
story_receive_hook:
    ldrb    r0, [r4, #2]
    cmp     r0, #0x4E
    bne     caravan_net_receive_hook
    mov     r12, r1
    mov     r0, r5
    mov     r1, r4
    mov     r2, r3
    mov     r3, r12
    bl      story_receive
    b       net_receive_done
