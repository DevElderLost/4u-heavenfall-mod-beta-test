@ The hooks of the options a player changes during play (interface/mod_settings/mod_options.py; docs/interface/
@ mod_settings.md, "Options the page holds"). mod_options.c reads every option once a frame into
@ mod_options_state; each label here stands in for one instruction or one call of the game and reads its option there.
@
@ mod_frame_stub: FUN_00af52a0, the application's update, calls `bl FUN_00644320` (the engine's timing update) first of all,
@   once a frame in every scene. That call comes here: mod_frame runs, then FUN_00644320 with r0-r3 and lr as they came.
@
@ mod_bloom: FUN_002bc258(filter, pass), the bloom and depth of field pass, starts with `push {r4-r11, lr}`. With the option on
@   it returns at once (the function returns nothing and no flag is live at its entry); else it runs that instruction and
@   goes on.
@
@ mod_fov_reset, mod_fov_other: FUN_00bff28c, the camera's reset, loads its field of view with `vldrne s0, [pc, ...]` (50.0)
@   and `vldreq s0, [pc, ...]` (58.0), and FUN_00c06a14 loads 50.0 into s3. Each load takes the mod's value instead (the game's
@   own literal until mod_frame has run), and the flags the loads depend on are kept.
@
@ mod_net_waits, mod_net_polls_a, mod_net_polls_b: the multiplayer node's waits: `cmp r2, #120` (FUN_00533e6c) and
@   `mov r0, #10` (FUN_005348a8, FUN_00535480). Each takes the number from mod_options_state; the compare leaves its flags.
@
@ mod_raw_a, mod_raw_b: FUN_0026e33c and FUN_0027335c load the weapon classes' table (`ldr r0, [pc, ...]`, `ldr r2, [pc,
@   ...]`): the base address comes from mod_options_state, the game's table or one of 100s; no flag changes.
@
@ mod_camera_cap: FUN_00bfd028, the camera's turn by the buttons, adds the frame's time to how long a turn has been held
@   and caps it with `vldr s0, [pc, ...]` (10.0); the turn's speed grows with that time, so the cap is its top speed. The
@   load takes the mod's value instead (the game's own literal until mod_frame has run), and the flags are kept.
@
@ mod_camera_rest, mod_camera_event, mod_camera_state: the camera's distance from the hunter (camera + 0xEB8).
@   FUN_00bfff70 loads its resting distance with `vldr s2, [pc, ...]` (490.0), FUN_00c056d4 an event's zoom-out with
@   `vldr s1, [pc, ...]` (630.0) and FUN_00c009ac the distance of a state of the hunter with `vldr s0, [pc, ...]` (300.0).
@   Each load takes the mod's value instead (the game's own literal while it is 0: before mod_frame has run, at the
@   game's 1x, or in a mod without the row), and the flags are kept.
@
@ mod_box_kind: FUN_009ec82c(scene, box) stores `box` (r6: 0 the house's box, 1 the Gathering Hall's) in its menu with
@   `strb r6, [r4, #0x2]`, then reads r6 and that byte again: box 0 gets seven lines and the house's set-ups, and only
@   for box 0 does the menu draw the lines past four and the submenus they open. The game's box is kept in
@   mod_options_state for mod_box_lines. With the option on r6 becomes 0 first, so every box is the house's; off, or
@   before mod_frame has run, the game's. The store becomes `bl mod_box_kind`, which returns to the next instruction: lr
@   is free there (the function pushed it on entry), and only the flags change (the function compares again before it
@   uses them).
@
@ mod_box_lines: FUN_009ec82c(scene, box) then stores the menu's count of lines, 7 for box 0 and 4 for box 1, with
@   `strb r1, [r4, #0xa]`. The count stored is mod_box_count's (mod_options.c): at a box away from home with the option
@   on, the house's 7 where Change Appearance's screen is loaded, else the option's count without it; off, at home, or
@   before mod_frame has run, the
@   game's. Every register but r1 and the flags is kept (the function compares again before it uses them).
@
@ mod_honing_glow: a Honed weapon's glow. FUN_00b0b0ac, which loads the
@   glow's material animation into the weapon's models, and FUN_00b0a658, which puts it on them, read the weapon's
@   honing from its reference's halfword +0x12 with `lsr r0, r0, #14` and `lsrs r0, r0, #14` (0 none, 1 Attack,
@   2 Defense, 3 Life). Each becomes `bl mod_honing_glow`: the game's shift, but 0 while the option is No, so the
@   functions take the way of a weapon that is not Honed. The flags are those of the `lsrs` (FUN_00b0a658 branches on
@   Z; FUN_00b0b0ac compares again). lr is free at both sites (the functions pushed it on entry); r12 is kept. The
@   reference keeps its honing, and with it the weapon's bonus.
@
@ mod_supply_wait: the camp's Supply Box (gameplay/supply_box/supply_box.py). After a take
@   the game holds the panel's input while the quest manager's float +0xE014 counts down (the taken icon's flight to
@   the pouch). FUN_0069f2f8 (the panel's input: a take this console makes alone) and the quest manager's packet handler
@   at 0x6AD47C (the host's answer granting this console's take) load that wait with `vldr s0, [pc, ...]` (30.0). Each
@   becomes `bl mod_supply_wait`: 0.0 while the option is on (no wait), else the game's 30.0. lr is free at both sites
@   (the functions pushed it on entry), no flag is live there, and every core register is kept.
@
@ mod_item_bar_mode: FUN_00ba24f8, which says whether the quest HUD's item selector (ui205) is hidden, starts with
@   FUN_00ba0ea0(6, &mode, &flag), which gives in `mode` where the touch screen's panels put the item bar (0: not on the
@   touch screen; 1 to 3: on it), and reads it with `ldr r0, [sp, #0]` (0xBA251C). With the touch screen's bar the
@   function hides the selector while the weapon is sheathed and the bar closed (HUD + 0x1AB, 0 until L opens it), as the
@   game's own touch bar is the one then used. The
@   read becomes `bl mod_item_bar_mode`: the game's load, but 1 while the option is on, whatever the panels. lr is free
@   (the function pushed it on entry), r12 is kept and only the flags change (the next instruction compares).
@
@ keyboard_poll_game: FUN_002b58e8, the poll of the game's keyboard, from its second instruction on: the game's poll
@   for the gate and for the system keyboard's block, whose hook replaced the first (`push {r4, r5, r6, lr}`).
@
@ gate_*: a call of the game that another block took (hold A, fast text, fast gathering, the lock-on's D-pad filter, the
@   death camera skip's call of FUN_00c03d70 in the camera manager's frame, the modern camera's calls of FUN_00bfd028
@   and its question in FUN_00b3cc64, its aim's two instructions and calls of FUN_00b1ea04 in FUN_00b2041c, the intro
@   skip's call of FUN_00292ea4 in the touch bar's input, the Smithy's branch to the forge's entry once a weapon class
@   is chosen: the tree's entry or the game's list, Upgrade's call of FUN_00a02048 on a box weapon, and for Remove
@   Traps the hunter's update's call of FUN_00b0d784, the transition list's walk, FUN_00b6c56c's call of FUN_00b32f18,
@   the balloon's choice, and the HUD's call of FUN_00b897f0, the balloon's request) goes here
@   first: with the option off it makes the game's own call, else it goes on to the block's entry. Only the flags
@   change (r12 is kept), so the callee gets its registers and stack arguments as they came. Remove Traps' balloon
@   choice, off, goes to its block's trap_remove_cue_off: the game's call, and a removal cut short forgotten.
@
@ gate_urgent_coop: FUN_00accd24's (the quest's result) `beq` past the quest's clear while the room's first hunter is
@   not this console (an urgent quest joined; gameplay/urgent_coop/urgent_coop.py) branches here on the same condition:
@   with Urgent Co-op Clear on it goes on after the branch (urgent_clear_continue: the event quests' test, then the
@   clear), off it takes the game's branch (urgent_clear_skip). No flag is live at either place (both load and call
@   before they compare again) and every register is kept.
@
@ modern_stick_game: FUN_00b3cc64's `blx r2` (the hunter's vtable + 0x98, r0 the hunter, r1 1: "is the C-stick
@   tilted") for gate_modern_stick: the game's call, lr the hook's.
@
@ aim_commands_game, aim_scope_game: FUN_00b2041c's (the hunter's aim) `ldr r0, [r2, #0x3e4]` (its commands over the
@   shoulder and the Bow's) and `tst r0, #0x3c` (the scope's C-stick bits) for gate_aim_commands and gate_aim_scope,
@   the modern camera's aim hooks: the game's instruction, then back.
@
@ smithy_upgrade_game: FUN_009bdb58's `bl FUN_00a02048` (Upgrade's A on a box weapon: its upgrades listed) for
@   gate_smithy_upgrade: the game's call, then back after it (lr is free there: the function saved its own).
@
@ smithy_tail_game: FUN_009ad59c's `ldr r0, [r7]` at 0x9AE280 (the end of the Smithy's state switch, every frame) for
@   gate_smithy_preload: the game's instruction, then back (List: no preload B229).
@
@ Build: tools/build/build_code_space.py (devkitARM), which places and links it.

    .arch armv6k
    .fpu vfp
    .arm
    .global _start
    .global mod_frame_stub, mod_bloom, mod_fov_reset, mod_fov_other, mod_net_waits, mod_net_polls_a, mod_net_polls_b
    .global mod_raw_a, mod_raw_b, mod_camera_cap, mod_box_kind, mod_box_lines
    .global mod_supply_wait, mod_item_bar_mode
    .global mod_camera_rest, mod_camera_event, mod_camera_state, mod_honing_glow
    .global gate_hold_a_field, gate_hold_a_rewards, gate_hold_a_claim, gate_fast_text, gate_fast_motion
    .global gate_fast_timer, gate_lock, gate_system_keyboard, keyboard_poll_game, gate_death_camera, gate_intro_skip
    .global gate_intro_music, gate_intro_end, gate_smithy_view, gate_smithy_upgrade, smithy_upgrade_game
    .global gate_smithy_preload, smithy_tail_game
    .global gate_modern_turn, gate_modern_stick, modern_stick_game
    .global gate_aim_commands, gate_aim_scope, gate_aim_view, aim_commands_game, aim_scope_game
    .global gate_autotarget_turn, gate_autotarget_hunter
    .global gate_trap_remove, gate_trap_remove_cue, gate_trap_remove_fill, gate_urgent_coop

    @ struct mod_options_state (mod_options.c checks the offsets)
    @ NET_WAITS and NET_POLLS are halfwords
    .equ NET_WAITS, 52
    .equ NET_POLLS, 54
    .equ FOV_ONE, 56
    .equ FOV_OTHER, 60
    .equ RAW_BASE, 64
    .equ CAMERA_CAP, 80
    .equ BOX_LINES, 88
    .equ BOX_AWAY, 89
    .equ CAMERA_REST, 92
    .equ CAMERA_EVENT, 96
    .equ CAMERA_STATE, 100
    @ the options' places in mod_options_state.values (mod_options.py OPTION_IDS)
    .equ OPT_BLOOM, 1
    .equ OPT_LOCK, 6
    .equ OPT_HOLD_A, 7
    .equ OPT_FAST_TEXT, 8
    .equ OPT_FAST_GATHERING, 28
    .equ OPT_BOX, 11
    .equ OPT_KEYBOARD, 12
    .equ OPT_DEATH_CAMERA, 13
    .equ OPT_MODERN_CAMERA, 19
    .equ OPT_INTRO_SKIP, 21
    .equ OPT_SMITHY_VIEW, 26
    .equ OPT_HONING_GLOW, 39
    .equ OPT_TRAP_REMOVE, 45
    .equ OPT_AUTOTARGET, 46
    .equ OPT_SUPPLY_NO_DELAY, 47
    .equ OPT_ITEM_BAR_HIDE, 48
    .equ OPT_URGENT_COOP, 110           @ option 55, of the card zone: card_values (mod_options.py value_offset)
    .equ GAME_FOV_ONE, 0x42480000       @ 50.0, the game's literal of the reset case "not equal" and of FUN_00c06a14
    .equ GAME_FOV_OTHER, 0x42680000     @ 58.0, the reset case "equal"
    .equ GAME_CAMERA_CAP, 0x41200000    @ 10.0, FUN_00bfd028's cap
    .equ GAME_CAMERA_REST, 0x43F50000   @ 490.0, FUN_00bfff70's resting distance
    .equ GAME_CAMERA_EVENT, 0x441D8000  @ 630.0, FUN_00c056d4's zoom-out
    .equ GAME_CAMERA_STATE, 0x43960000  @ 300.0, FUN_00c009ac's distance in a state of the hunter
    .equ GAME_SUPPLY_WAIT, 0x41F00000   @ 30.0, the Supply Box's wait after a take (FUN_0069f2f8, 0x6AD47C)

_start:
mod_frame_stub:
    push    {r0-r3, r4, lr}
    bl      mod_frame
    pop     {r0-r3, r4, lr}
    b       frame_update

mod_bloom:
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #OPT_BLOOM]
    cmp     r12, #0
    bxne    lr
    push    {r4-r11, lr}
    b       bloom_body

@ s0 from the value of the case the flags tell, or the game's own literal while the value is zero (mod_frame has not run)
mod_fov_reset:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldrne   r12, [r12, #FOV_ONE]
    ldreq   r12, [r12, #FOV_OTHER]
    cmp     r12, #0
    bne     1f
    msr     cpsr_f, r11
    ldrne   r12, =GAME_FOV_ONE
    ldreq   r12, =GAME_FOV_OTHER
1:  vmov    s0, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       fov_reset_return

mod_fov_other:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldr     r12, [r12, #FOV_ONE]
    cmp     r12, #0
    ldreq   r12, =GAME_FOV_ONE
    vmov    s3, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       fov_other_return

mod_net_waits:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrh    r12, [r12, #NET_WAITS]
    cmp     r2, r12
    pop     {r12}
    b       net_waits_return

mod_net_polls_a:
    ldr     r0, =mod_options_state
    ldrh    r0, [r0, #NET_POLLS]
    b       net_polls_a_return

mod_net_polls_b:
    ldr     r0, =mod_options_state
    ldrh    r0, [r0, #NET_POLLS]
    b       net_polls_b_return

mod_raw_a:
    ldr     r0, =mod_options_state
    ldr     r0, [r0, #RAW_BASE]
    b       raw_a_return

mod_raw_b:
    ldr     r2, =mod_options_state
    ldr     r2, [r2, #RAW_BASE]
    b       raw_b_return

mod_camera_cap:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldr     r12, [r12, #CAMERA_CAP]
    cmp     r12, #0
    ldreq   r12, =GAME_CAMERA_CAP
    vmov    s0, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       camera_cap_return

mod_camera_rest:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldr     r12, [r12, #CAMERA_REST]
    cmp     r12, #0
    ldreq   r12, =GAME_CAMERA_REST
    vmov    s2, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       camera_rest_return

mod_camera_event:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldr     r12, [r12, #CAMERA_EVENT]
    cmp     r12, #0
    ldreq   r12, =GAME_CAMERA_EVENT
    vmov    s1, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       camera_event_return

mod_camera_state:
    push    {r11, r12}
    mrs     r11, cpsr
    ldr     r12, =mod_options_state
    ldr     r12, [r12, #CAMERA_STATE]
    cmp     r12, #0
    ldreq   r12, =GAME_CAMERA_STATE
    vmov    s0, r12
    msr     cpsr_f, r11
    pop     {r11, r12}
    b       camera_state_return

mod_box_kind:
    push    {r12}
    ldr     r12, =mod_options_state
    strb    r6, [r12, #BOX_AWAY]
    ldrb    r12, [r12, #OPT_BOX]
    cmp     r12, #0
    movne   r6, #0
    strb    r6, [r4, #0x2]
    pop     {r12}
    bx      lr

mod_box_lines:
    push    {r0, r2, r3, r4, r12, lr}
    mov     r0, r1
    bl      mod_box_count
    mov     r1, r0
    pop     {r0, r2, r3, r4, r12, lr}
    strb    r1, [r4, #0xa]
    b       box_lines_return

mod_honing_glow:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #OPT_HONING_GLOW]
    cmp     r12, #0
    pop     {r12}
    moveq   r0, #0                  @ No: the weapon is not Honed for its glow
    lsrs    r0, r0, #14
    bx      lr

mod_supply_wait:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #OPT_SUPPLY_NO_DELAY]
    cmp     r12, #0
    ldreq   r12, =GAME_SUPPLY_WAIT      @ No (or before mod_frame has run): the game's wait
    movne   r12, #0                     @ Yes: 0.0, no wait
    vmov    s0, r12
    pop     {r12}
    bx      lr

mod_item_bar_mode:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #OPT_ITEM_BAR_HIDE]
    cmp     r12, #0
    pop     {r12}
    ldr     r0, [sp]                @ the game's load: `mode`, the caller's local at its sp (unchanged by the push and pop)
    movne   r0, #1                  @ Yes: the item bar is on the touch screen, as far as the selector's test goes
    bx      lr

    .macro gate name, option, entry, original
\name:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #\option]
    cmp     r12, #0
    pop     {r12}
    bne     \entry
    b       \original
    .endm

    gate    gate_hold_a_field, OPT_HOLD_A, hold_a_field, hunter_item_mode
    gate    gate_hold_a_rewards, OPT_HOLD_A, hold_a_rewards, result_scene
    gate    gate_hold_a_claim, OPT_HOLD_A, hold_a_claim, claim_scene
    gate    gate_fast_text, OPT_FAST_TEXT, fast_text_entry, message_update
    gate    gate_fast_motion, OPT_FAST_GATHERING, fast_gathering_motion, motion_speed
    gate    gate_fast_timer, OPT_FAST_GATHERING, fast_gathering_timer, has_skill
    gate    gate_urgent_coop, OPT_URGENT_COOP, urgent_clear_continue, urgent_clear_skip

@ gate_lock: Lock-On's D-pad filter is Yes's only (value 1): No and Icon Only (2, the top-screen face without L + D-pad
@ up) make the game's call. As a gate, but `beq` for the one value.
gate_lock:
    push    {r12}
    ldr     r12, =mod_options_state
    ldrb    r12, [r12, #OPT_LOCK]
    cmp     r12, #1
    pop     {r12}
    beq     dpad_filter_entry
    b       dpad_actions
    gate    gate_system_keyboard, OPT_KEYBOARD, system_keyboard_poll, keyboard_poll_game
    gate    gate_death_camera, OPT_DEATH_CAMERA, death_camera_step, camera_play
    gate    gate_modern_turn, OPT_MODERN_CAMERA, modern_camera_turn, camera_turn_by_input
    gate    gate_modern_stick, OPT_MODERN_CAMERA, modern_camera_stick, modern_stick_game
    gate    gate_aim_commands, OPT_MODERN_CAMERA, aim_commands_hook, aim_commands_game
    gate    gate_aim_scope, OPT_MODERN_CAMERA, aim_scope_hook, aim_scope_game
    gate    gate_aim_view, OPT_MODERN_CAMERA, modern_aim_view, aim_pitch_view
    gate    gate_autotarget_turn, OPT_AUTOTARGET, autotarget_turn, autotarget_game_turn
    gate    gate_autotarget_hunter, OPT_AUTOTARGET, autotarget_hunter, hunter_update
    gate    gate_smithy_view, OPT_SMITHY_VIEW, weapon_tree_entry, forge_join
    gate    gate_smithy_upgrade, OPT_SMITHY_VIEW, weapon_tree_upgrade, smithy_upgrade_game
    gate    gate_smithy_preload, OPT_SMITHY_VIEW, weapon_tree_smithy_frame, smithy_tail_game
    gate    gate_intro_skip, OPT_INTRO_SKIP, intro_skip_button, touch_bar_button
    gate    gate_intro_music, OPT_INTRO_SKIP, intro_skip_music, cutscene_sound_stop
    gate    gate_intro_end, OPT_INTRO_SKIP, intro_skip_end, event_sound_end
    gate    gate_trap_remove, OPT_TRAP_REMOVE, trap_remove_update, hunter_update_check_more
    gate    gate_trap_remove_cue, OPT_TRAP_REMOVE, trap_remove_cue, trap_remove_cue_off
    gate    gate_trap_remove_fill, OPT_TRAP_REMOVE, trap_remove_fill, balloon_fill

    @ modern_stick_game is one word: it goes before keyboard_poll_game, never right before the literal pool, so that a
    @ two-word branch put over it (a debugger's, an emulator's) cannot overwrite the gates' literal
modern_stick_game:
    bx      r2

aim_commands_game:
    ldr     r0, [r2, #0x3e4]
    bx      lr

aim_scope_game:
    tst     r0, #0x3c
    bx      lr

smithy_tail_game:
    ldr     r0, [r7]
    bx      lr

smithy_upgrade_game:
    bl      upgrade_list
    b       upgrade_listed

keyboard_poll_game:
    push    {r4, r5, r6, lr}
    b       keyboard_poll_body

    .ltorg
