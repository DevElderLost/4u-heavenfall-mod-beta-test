@ The Difficulty overhaul's hooks of every version (gameplay/difficulty/difficulty.py). Each hands the game's values to
@ difficulty.c and puts its answer where
@ the game's function goes on with it. The large monster's health has a hook of each version's own (difficulty_health.s,
@ difficulty_health_g.s).
@
@ quest_hook    FUN_0069b384(qm) (the quest scene's setup), its call of FUN_006a92d0(qm) at 0x69B468 (MH4G: FUN_00677a6c,
@               0x677B50), after it has set the quest's player count (gm+0x2D, FUN_002b4e50): the call, then
@               difficulty_quest_start(qm), the quest's snapshot.
@ parts_hook_rN the `vmul.f32 s0, s0, s16` that make a region's stagger or special health (s0 the etd value, s16 the stat
@               record's parts), rN the register that holds the monster there: at spawn FUN_0093705c (0x9370D4, 0x937120:
@               r6), on a refill FUN_00920104 (0x9207D8, 0x921190, 0x9216AC: r4) and FUN_0093e74c (0x93E79C: r5):
@               s0 = difficulty_part_health(s0, s16, monster), every other register and the flags kept.
@ parts_hook_s1_r4  the `vmul.f32 s0, s1, s0` of FUN_00920104's scripted part damage (0x9210F4: s1 the stat record's
@               parts, s0 the damage) and of FUN_0093cfd4's all-parts health (0x93D00C: s1 the etd's value, s0 the
@               parts), the monster in r4: s0 = difficulty_part_health(s1, s0, monster), the rest kept.
@ anger_hook    FUN_00920104's `sxth r6, r9` (0x921CE0; MH4G 0x8FE7AC): the damage the monster took this frame, which
@               the next instructions hand to FUN_00933b30 (the anger) and, when enraged, to FUN_0093674c (the second
@               rage's points): r6 = difficulty_anger(monster (r4), (short)r9); r0-r3, r12 and lr as the game had them.
@
@ The stack stays on 8 bytes for the C at every hook. lr is dead at all of them (the function saved it and a call
@ comes before and after), so the hook's `bl` may take it; the flags and FPSCR's are not read before the next call at
@ the parts sites either, the flags are kept anyway.
@
@ The game's function it calls is named in blocks.py GAME_SYMBOLS (quest_scene_copy).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .syntax unified
    .arch armv6k
    .fpu vfpv2
    .arm
    .global _start, quest_hook, parts_hook_r4, parts_hook_r5, parts_hook_r6, parts_hook_s1_r4, anger_hook

_start:
quest_hook:
    push    {r4, lr}
    mov     r4, r0
    bl      quest_scene_copy            @ FUN_006a92d0(qm), the replaced call
    push    {r0, r1}                    @ its answer, as the game had it
    mov     r0, r4
    bl      difficulty_quest_start
    pop     {r0, r1}
    pop     {r4, pc}

@ parts_stub name, monster register, the register of the value and of the parts
    .macro  parts_stub name, monster, value, parts
\name:
    push    {r0-r3, r12, lr}
    mrs     r12, APSR
    push    {r12}
    vpush   {s1-s15}
    vmov    r0, \value
    vmov    r1, \parts
    mov     r2, \monster
    bl      difficulty_part_health      @ softfp: the floats in r0, r1, the monster in r2, the answer in r0
    vmov    s0, r0
    vpop    {s1-s15}
    pop     {r12}
    msr     APSR_nzcvq, r12
    pop     {r0-r3, r12, pc}
    .endm

    parts_stub parts_hook_r4, r4, s0, s16
    parts_stub parts_hook_r5, r5, s0, s16
    parts_stub parts_hook_r6, r6, s0, s16
    parts_stub parts_hook_s1_r4, r4, s1, s0

anger_hook:                             @ the flags are dead here (the next reader comes after a call)
    push    {r0-r3, r12, lr}
    vpush   {s0-s15}
    mov     r0, r4
    sxth    r1, r9                      @ the replaced instruction's value
    bl      difficulty_anger
    mov     r6, r0                      @ what the replaced instruction left in r6
    vpop    {s0-s15}
    pop     {r0-r3, r12, pc}
