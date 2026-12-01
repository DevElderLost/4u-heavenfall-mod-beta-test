@ The hooks of the cheat Quest Rotation Stabilizer (cheats/quest_rotation/quest_rotation.py).
@
@ Each replaces a conditional branch of the Advanced Quests' list builder (FUN_00a197b8) by a `b`. The condition's flags
@ are still the game's compare's, and `push` and `pop` of registers other than pc leave them alone, so the stub keeps
@ them through the call: with the row off it takes the game's branch again, with the row on it goes on at the next
@ instruction, which is what JamoMH's `mov r0, r0` does. A condition that already falls through is not asked about.
@
@ quest_rotation_pool_hook  0xA1983C, `beq 0xA19858` after `cmp r0, #0` (FUN_00c21fe0(save, quest) was 0: the quest is not
@                           done, so the game checks its unlock condition and lists it). On: the quest goes to the
@                           pool whatever its bit (0xA19840).
@ quest_rotation_roll_hook  0xA19938, `bge 0xA19964` after `cmp r0, #0x28` (the roll, 0-99, is 40 or more: the pool's
@                           quest is not listed). On: it is listed (0xA1993C).
@
@ They stand inside a function whose frame holds a multiple of eight bytes, and the six words pushed keep the stack
@ 8-byte aligned for the call. r0-r3, r12 and lr come back as they were.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start
    .global quest_rotation_pool_hook
    .global quest_rotation_roll_hook

_start:
quest_rotation_pool_hook:
    bne     pool_add                  @ r0 was not 0: the game falls through
    push    {r0-r3, r12, lr}
    bl      quest_rotation_on
    cmp     r0, #0
    pop     {r0-r3, r12, lr}          @ the flags stay the compare's of r0: Z set, the row is off
    beq     quest_list_unlock_check   @ off: the game's own branch
pool_add:
    b       quest_list_pool_add

quest_rotation_roll_hook:
    blt     roll_add                  @ below 40: the game falls through
    push    {r0-r3, r12, lr}
    bl      quest_rotation_on
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    beq     quest_list_roll_skip      @ off: the game's own branch
roll_add:
    b       quest_list_roll_add
