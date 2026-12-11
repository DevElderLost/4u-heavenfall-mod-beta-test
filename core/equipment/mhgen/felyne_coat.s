@ The stubs of a cutscene cat's coat (felyne_coat.c; core/equipment/mhgen/felyne_pack.py, patch_coats).
@
@ felyne_coat_scene_helm   FUN_001a0ab8's `mov r3, r5` before its helm's FUN_006997c4 (0x1A113C; MH4G's own place:
@                          curated/version_hooks.json), r6 the helm's model and r5 the cat's record, becomes a `bl`
@                          here: felyne_coat_record(helm, record), then that move. r0-r3 and ip are kept; the
@                          flags are not read before the call that follows.
@ felyne_coat_scene_body   The same before its body's FUN_006997c4 (0x1A15E8), the body's model in r1.
@
@ Six words pushed: the stack stays 8-aligned (the function's frame is).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start, felyne_coat_scene_helm, felyne_coat_scene_body

_start:
felyne_coat_scene_helm:
    push    {r0-r3, ip, lr}
    mov     r0, r6                      @ the helm
    mov     r1, r5                      @ the record
    bl      felyne_coat_record
    pop     {r0-r3, ip, lr}
    mov     r3, r5                      @ the instruction the hook took the place of
    bx      lr

felyne_coat_scene_body:
    push    {r0-r3, ip, lr}
    mov     r0, r1                      @ the body
    mov     r1, r5                      @ the record
    bl      felyne_coat_record
    pop     {r0-r3, ip, lr}
    mov     r3, r5                      @ the instruction the hook took the place of
    bx      lr
