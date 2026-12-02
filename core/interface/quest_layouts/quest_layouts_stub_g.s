@ The quest's layouts' hooks in MH4G 1.2 (Rev 1) (quest_layouts_stub.s's, with the loader MH4G's function has):
@
@ quest_frame_hook_g  sMhMain::frame, as quest_frame_hook.
@ quest_loader_g      FUN_00be8e94 (the quest's layouts), its `mov r4, #0` right after the extra layouts' list
@                     (0xBE90DC: the instruction after the one face_loader_g.s takes): each feature's layout at its
@                     index of the GUI manager on the top screen. In: r6 gui; r0-r3 and r12 free. MH4G's function has no
@                     file loader and no handle: quest_load_g asks the resource manager by the path.
@ quest_free_g        FUN_00be814c (frees the GUI layouts), its `mov r10, r1`, as quest_free.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start
    .global quest_frame_hook_g, quest_loader_g, quest_free_g

_start:
quest_frame_hook_g:
    push    {r12, lr}
    bl      quest_frame_g
    pop     {r12, lr}
    ldr     r0, [r4, #0x2bc]          @ the replaced instruction
    bx      lr

quest_loader_g:
    push    {r4, lr}
    mov     r0, r6                    @ the GUI
    bl      quest_load_g
    pop     {r4, lr}
    mov     r4, #0                    @ the replaced instruction
    bx      lr

@ In: r0 gui, r1 the function's second argument; r2, r3 and r12 kept too.
quest_free_g:
    push    {r0-r3, r12, lr}
    bl      quest_unload_g
    pop     {r0-r3, r12, lr}
    mov     r10, r1                   @ the replaced instruction
    bx      lr
