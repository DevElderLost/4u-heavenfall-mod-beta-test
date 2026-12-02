@ The Difficulty overhaul's health hook of Monster Hunter 4G 1.2 (Rev 1) (gameplay/difficulty/difficulty.py). MH4G has
@ no FUN_00934060: its FUN_00924588 (the update's
@ FUN_00947bf0) works a large monster's maximum out itself in mode 1, int(the stat table's hp x the base) with no Caravan
@ factor, stores it at em+0x3EC and leaves with `pop {r4, r5, r6, pc}` at 0x924608, its frame still on the stack and
@ r4 the monster. That pop is the version's own hook (curated/version_hooks.json):
@
@ health_hook_g difficulty_health(monster), which scales the stored maximum, then the replaced pop; r0 and r1 as the
@               game had them (the stack stays on 8 bytes for the C). FUN_008f82c0 sets the current health from that
@               maximum right after, as the update's FUN_0091b7f8 does.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .syntax unified
    .arch armv6k
    .arm
    .global _start, health_hook_g

_start:
health_hook_g:
    push    {r0, r1}
    mov     r0, r4
    bl      difficulty_health
    pop     {r0, r1}
    pop     {r4, r5, r6, pc}            @ FUN_00924588's own return, replaced
