@ HUD Layout's card file hooks (interface/hud_elements/hud_elements.py), a unit of the block mod_settings_code. They sit
@ on instructions of their own, beside the jukebox's
@ (music/jukebox/jukebox_save_stub.s) and Heavenfall Beta's sidecar's (save/beta_sidecar.py), so each works without the
@ others and in either order: the block is in the plain file before the sidecar's split (0x2ADFE0) takes the tail out,
@ and read after its join (0x2ADDE8) has put it back.
@
@ hud_store_stub  bl from FUN_002adedc (the card file's writer) at 0x2ADFD8, which replaces its call of
@                 FUN_00c1ac78 (card_sets_out, the game's last copy into the plain file: r0-r2 its arguments): the call
@                 as the game made it, then hud_card_store(r4, the plain file). r4-r11 kept; the writer sets r0-r3
@                 again after it.
@ hud_load_stub   bl from FUN_002adc98 (the card file's reader) at 0x2ADDEC, which replaces its `mov r0, #1` after its
@                 last copy (the file's sum and hunter id accepted): r4 the plain file. hud_card_load(r4), then
@                 `mov r0, #1`; r4-r11 kept (the reader returns right after).
@
@ Build: tools/build/build_code_space.py (devkitARM), linked into mod_settings_code.

    .syntax unified
    .arch armv6k
    .arm
    .global hud_store_stub
    .global hud_load_stub

    .section .text.hud_store_stub, "ax", %progbits
hud_store_stub:
    push    {r4, lr}
    bl      card_sets_out
    mov     r0, r4
    bl      hud_card_store
    pop     {r4, pc}

    .section .text.hud_load_stub, "ax", %progbits
hud_load_stub:
    push    {r4, lr}
    mov     r0, r4
    bl      hud_card_load
    mov     r0, #1
    pop     {r4, pc}
