@ The hook of the cheat Skip Smithy Forging Animation (cheats/smithy_skip/smithy_skip.py).
@
@ It stands in for each of the four calls `bl FUN_009d61e4(scene, kind)` that start the smith's scene in the Smithy
@ (the recipe purchase's kind 0x10 at 0x9BD9C8, the forge's kinds 2, 3 and 1 at 0x9CB3A0, 0x9CB3B8 and 0x9CB3D0): r0 is the
@ scene's object and r1 the kind the game just loaded. With the row on (smithy_skip.c smithy_skip_on) the kind becomes 0,
@ which is what Zarios' `mov r1, #0` writes (the scene is then over at once: FUN_009bf778 answers 1 for kind 0); off,
@ every register is the game's. Either way it goes on to the game's function with lr as the game's call set it, so the
@ function returns to the call's caller. The registers pushed are restored before r1 changes, and `pop` of registers
@ other than pc leaves the flags the compare of r0 made.
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .arm
    .global _start
    .global smithy_skip_hook

_start:
smithy_skip_hook:
    push    {r0-r3, r12, lr}
    bl      smithy_skip_on
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    movne   r1, #0                    @ on: kind 0, the scene ends at once
    b       hammer_scene              @ FUN_009d61e4, the game's own
