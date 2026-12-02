@ The stubs of the hooks of XX's gimmick motions (xx_gimmick.c; core/equipment/mhgen/tables.py, patch_executable).
@
@ xx_gimmick_load_stub     FUN_002d6d80(sub-model, ref)'s `cpy r1, r0` (0x2D6DAC; gimmick_donor.s says the state
@                          there) becomes a `bl` here, in place of gimmick_donor's: r0 the model, r4 the sub-model,
@                          r5 the equipment reference. xx_gimmick_load(gimmick, type, model), then gimmick_donor_lookup,
@                          which does the `cpy` with the donor's model and returns. r4-r6 kept.
@ xx_gimmick_release_stub  the sub-model's destructors' `bl FUN_00356c84(gimmick)` (FUN_002d7940, FUN_002d7980) become
@                          a `bl` here: xx_gimmick_release(gimmick), then FUN_00356c84, which returns the gimmick.
@ xx_gimmick_frame_stub    FUN_00355c18's tail call `b FUN_0034c728` (a `b` here) and FUN_00b082f8's first evaluation
@                          `bl FUN_0034c728` (a `bl`): FUN_0034c728(gimmick), then xx_gimmick_frame(gimmick); returns
@                          what FUN_0034c728 returned.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start, xx_gimmick_load_stub, xx_gimmick_release_stub, xx_gimmick_frame_stub

    .equ MODEL_GIMMICK, 0xE30         @ a sub-model's gimmick

_start:
xx_gimmick_load_stub:
    push    {r0, lr}                  @ two words: the stack stays 8-aligned
    add     r0, r4, #MODEL_GIMMICK
    ldrb    r1, [r5]                  @ the equipment type
    ldr     r2, [sp]                  @ the model
    bl      xx_gimmick_load
    pop     {r0, lr}
    b       gimmick_donor_lookup

xx_gimmick_release_stub:
    push    {r0, lr}
    bl      xx_gimmick_release
    pop     {r0, lr}
    b       gimmick_dtor

xx_gimmick_frame_stub:
    push    {r4, r5, r6, lr}          @ four words: the stack stays 8-aligned
    mov     r4, r0
    bl      gimmick_update
    mov     r5, r0
    mov     r0, r4
    bl      xx_gimmick_frame
    mov     r0, r5
    pop     {r4, r5, r6, pc}
