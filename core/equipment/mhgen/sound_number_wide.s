@ Sound numbers with a pack weapon at id 255 (option mhgen_models):
@ sound_number.s, and the weapon at 255 plays the sounds of number 0x100 (equipment_pack.WIDE_SOUND).
@
@ A version whose own Sword and Shield models leave no id below 255 for every pack one (MH4G 1.2 (Rev 1): its files
@ fill ids 1-133 but 108 and 109) puts the last at 255, which the tables read as "no sound". FUN_0030c5b0 takes the
@ number as a halfword and writes it with %03d, so 0x100 names the folder and files "256", which the pack writes
@ (equipment_pack.sound_number). Placed instead of sound_number only in such a run (tables.patch_executable).
@ * _start (0x30D324) and sf (0x30D3D8): as in sound_number.s; a model past 255 still skips, and r3 = 0x100 for 255.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start
    .global sf

    .equ NO_SOUND, 0xFF
    .equ WIDE_SOUND, 0x100
    .equ SKIP, sound_skip       @ the `bhi` target: no sound path
    .equ BANK_LOOKED_UP, sound_bank_looked_up
    .equ SF_LOOKED_UP, sound_sf_looked_up

_start:
    cmp     r1, #NO_SOUND
    ldrhi   pc, =SKIP
    mov     r3, #1
    stmia   sp, {r3, r6}
    mov     r3, r1
    moveq   r3, #WIDE_SOUND     @ the flags of the cmp: model 255
    ldr     pc, =BANK_LOOKED_UP

sf:
    cmp     r1, #NO_SOUND
    ldrhi   pc, =SKIP
    mov     r0, #2
    stmia   sp, {r0, r6}
    ldr     r0, [r6, #0xe30]
    ldrb    r2, [r0, #0x31]
    mov     r3, r1
    moveq   r3, #WIDE_SOUND
    ldr     pc, =SF_LOOKED_UP
