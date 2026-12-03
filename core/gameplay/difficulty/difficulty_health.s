@ The Difficulty overhaul's health hook of the update and the base games (gameplay/difficulty/difficulty.py); MH4G has
@ its own (difficulty_health_g.s).
@
@ health_hook   FUN_00947bf0(monster, mode), its tail call of FUN_00934060(monster, base) at 0x947C40 (mode 1: a large
@               monster's setup, FUN_0091b7f8 through FUN_00936068; it returns to FUN_00947bf0's caller): the call,
@               then difficulty_health(monster), which scales the maximum em+0x3EC; FUN_0091b7f8 sets the current
@               health from that maximum right after.
@
@ The game's function it calls is named in blocks.py GAME_SYMBOLS (enemy_max_health).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .syntax unified
    .arch armv6k
    .arm
    .global _start, health_hook

_start:
health_hook:
    push    {r4, lr}                    @ lr: FUN_00947bf0's return, as its tail call left it
    mov     r4, r0
    bl      enemy_max_health            @ FUN_00934060(monster, base), the replaced branch
    push    {r0, r1}
    mov     r0, r4
    bl      difficulty_health
    pop     {r0, r1}
    pop     {r4, pc}
