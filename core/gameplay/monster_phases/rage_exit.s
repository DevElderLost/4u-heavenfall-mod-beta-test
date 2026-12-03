@ FUN_00922d1c's exit, shared (gameplay/monster_phases/rage_exit.py): FUN_00922d1c(monster) rebuilds the
@ monster's attack, defence and rage speed multipliers (em+0x3FC, +0x400, +0x404) from scratch for its four callers,
@ so a factor applied at its exit never compounds. Several features act there, each with a slot of rage_exit_calls
@ (the word: its function, 0 for none): slot 0 the monster phases' speed (monster_phases.s _start), slot 1 the
@ Difficulty overhaul's attack (difficulty.c difficulty_attack). Each slot's function is called as f(monster), in slot
@ order; the first feature patched places this block and the hook, the others only fill their slot.
@
@ Entry:
@   _start   b from FUN_00922d1c's only exit (0x922F0C, `pop {r4, r5, r6, pc}`), r4 = the monster. r5 and r6, which
@            the replaced pop restores, carry the table and the slot across the calls (callee-saved).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .syntax unified
    .arch armv6k
    .arm
    .global _start

    .equ SLOTS, 2                     @ blocks.py RAGE_EXIT_SLOTS

_start:
    ldr     r5, =rage_exit_calls
    mov     r6, #0
next:
    ldr     r12, [r5, r6, lsl #2]
    cmp     r12, #0
    movne   r0, r4
    blxne   r12
    add     r6, r6, #1
    cmp     r6, #SLOTS
    blo     next
    pop     {r4, r5, r6, pc}          @ the replaced instruction: back to FUN_00922d1c's caller

    .pool
