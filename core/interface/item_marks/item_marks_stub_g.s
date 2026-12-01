@ Item marks' hook stub for MH4G 1.2 (Rev 1)'s quest pouch: the site
@ item_marks_stub.s calls im_site_69f854 (FUN_0069f61c, the update's 0x69F854), where MH4G's function (FUN_0067be2c, its
@ call at 0x67C090) keeps the item in r9 (`add r1, sb, sb, lsl #2`) where the update has r8. The same stub with that
@ register; the call goes to the game's function through icon_draw as the other sites' do.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start
    .global im_site_69f854_g

_start:
im_site_69f854_g:
    push    {r1, r4, r5, lr}
    mov     r4, r9
    bl      icon_draw
    ldr     r0, [sp]
    mov     r1, r4
    bl      item_marks_icon
    pop     {r1, r4, r5, pc}
