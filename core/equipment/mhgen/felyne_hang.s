@ The hooks of how a Felyne carries MH XX's weapons (felyne_hang.c; core/equipment/mhgen/felyne_pack.py,
@ patch_weapon_hang).
@
@ felyne_hang_stub   FUN_00696120's `ldr r1, =positions` (0x696368; MH4G's own place: curated/version_hooks.json),
@                    where r3 is the record the game picked and r4 the cat's pieces, becomes a `b` here:
@                    felyne_weapon_hang(pieces, record) writes the weapon's place, then the function's own end: the
@                    weapon's +0x15c = r9 (0 on this path), `vpop {d8}`, `pop {r4-r9, sl, pc}`. The stack is on
@                    8 bytes there (eight words and d8 pushed), as the C call needs.
@ felyne_quest_stub  FUN_0097a938's `ldr r0, [r5, #0xe28]` (0x97ACF8), where r5 is the quest cat and r4 the weapon's
@                    drawn byte the function chose, becomes a `b` here: felyne_quest_carry(cat, drawn) writes it (and
@                    the weapon's place), then the function's own end: `add sp, sp, #16`, `pop {r4-r9, sl, pc}`. The
@                    stack is on 8 bytes there (eight words and 16 bytes).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .syntax unified
    .arch armv6k
    .fpu vfpv2
    .arm
    .global _start, felyne_hang_stub, felyne_quest_stub

_start:
felyne_hang_stub:
    mov     r0, r4                      @ the pieces
    mov     r1, r3                      @ the game's record
    bl      felyne_weapon_hang
    ldr     r0, [r4, #0xF0]             @ the weapon's model (the game: [r4 + 8 + 0xE8])
    str     r9, [r0, #0x15C]
    vpop    {d8}
    pop     {r4-r9, sl, pc}

felyne_quest_stub:
    mov     r0, r5                      @ the cat
    mov     r1, r4                      @ drawn: 1, or 0 hidden
    bl      felyne_quest_carry
    add     sp, sp, #16
    pop     {r4-r9, sl, pc}
