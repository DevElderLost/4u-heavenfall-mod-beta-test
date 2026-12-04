@ The hook of the cheat Send All to Box (cheats/send_all_box/send_all_box.py).
@ FUN_0065c5b8 calls the quest result scene, FUN_00accd24(scene, ?, ?), once a frame, from two places. Each call is
@ replaced by a call to one of these stubs, which makes the call it stood for (every argument as it came) and, when that
@ returns, hands the scene to send_all_rewards (send_all_box.c) and returns what the call returned.
@
@ send_all_after_game   the call stood for the game's own: FUN_00accd24
@ send_all_after_gate   the call went to Hold A's gate (mod_options_stub.s gate_hold_a_rewards), which makes the game's
@                       call or Hold A's, whichever the START menu's option says
@
@ The call's registers: r0-r3 are the call's own arguments and r4-r6 are kept; r6 is only saved to keep the stack's
@ eight-byte alignment for the C. The result (in r0) is the call's.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .fpu vfp
    .arm
    .global _start
    .global send_all_after_game, send_all_after_gate

_start:
send_all_after_game:
    push    {r4, r5, r6, lr}
    mov     r4, r0                    @ the scene
    bl      result_scene              @ the game's call
    b       send_all_after

send_all_after_gate:
    push    {r4, r5, r6, lr}
    mov     r4, r0
    bl      gate_hold_a_rewards       @ the game's call or Hold A's
send_all_after:
    mov     r5, r0                    @ what the call returned
    mov     r0, r4
    bl      send_all_rewards
    mov     r0, r5
    pop     {r4, r5, r6, pc}
