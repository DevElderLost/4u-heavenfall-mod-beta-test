@ face_loader.s for MH4G 1.2 (Rev 1): loads a second instance of the target camera panel (ui601) on the top screen.
@
@ MH4G's quest layouts loader (FUN_00be8e94) has no file loader and no handle: it asks the resource manager for each
@ layout by the path of its list, `[manager + 0x38](manager, layout type, path, 1)`. So this routine does that for ui601
@ and goes on as face_loader.s does: it releases a leftover copy, creates the groups on screen 0 at COPY_INDEX and
@ releases its own reference.
@
@ The `ldr r8, =extra layouts` at 0xBE90D8 (the update's `ldr r7, =0xEFE1E8` at 0xC10430), where every stage map path
@ joins, becomes a `bl` to this routine (a version word, interface/hud/code_patch.py: the instruction differs from
@ the update's, so the loader's function is a hole of MH4G's map).
@
@ Caller state: r6 gui. r0-r3 and r12 are free; r4 is set by the caller right after; r8 receives the replaced literal.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start

    .equ CREATE_GROUPS, create_groups @ FUN_00c0f474(gui, screen, first index, layout) -> groups
    .equ RELEASE, resource_release    @ FUN_00be2768(layout)
    .equ COPY_INDEX, 0x5C0            @ code_patch.COPY_INDEX

_start:
    push    {r4, r6, r7, lr}
    mov     r0, r6
    bl      face_free
    ldr     r0, resources
    ldr     r2, ui601_path
    mov     r3, #1                    @ the load that reads before it returns
    ldr     r0, [r0]
    ldr     r2, [r2]                  @ the quest list's own ui601 path
    ldr     r1, [r0]
    ldr     r12, [r1, #0x38]
    ldr     r1, layout_type
    blx     r12                       @ the layout resource
    movs    r4, r0
    beq     loaded
    mov     r3, r0
    mov     r2, #COPY_INDEX
    mov     r1, #0                    @ top screen
    mov     r0, r6
    bl      CREATE_GROUPS
    mov     r0, r4
    bl      RELEASE
loaded:
    pop     {r4, r6, r7, lr}
    ldr     r8, extra_layouts         @ the replaced instruction
    bx      lr

resources:
    .word resource_manager
layout_type:
    .word layout_dti
ui601_path:
    .word ui_paths + 12 * 4
extra_layouts:
    .word extra_layout_paths
