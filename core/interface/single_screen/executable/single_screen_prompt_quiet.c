/* Single-screen mode: the yes / no questions that leave ui006 groups on the touch screen
 * (interface/single_screen/executable/single_screen.py, `patch_prompt_screen`; emulator only).
 *
 * With a prompt open the prompt block (single_screen_prompt.s) puts every ui006 group on the top screen at the layout's
 * place, the key hint ui006_key_assign too. A question that sorts the box or resets its order (the curated
 * `prompt_quiet`: "Sort your items?", "Sort your equipment?", "Reorder equipment?", "Reset the order?") has the key
 * hint's "START Camera", which has nothing to do with it: there the curated groups stay on the touch screen, which
 * single-screen mode does not show.
 *
 * The question is the help line ui006 shows while the prompt is open, and every such line is written by
 * FUN_00298560(kind, file, message) (the facilities' help line: kind 0 a common file, 1 a scene file of the lobby's
 * table). Its first instruction (`push {r4, r5}`, 0x298560) becomes a `b` to `prompt_quiet_hook`, which notes the three
 * arguments in the variable `help_written` (kind << 24 | file << 16 | message) and goes on with the function as the
 * game has it: the replaced push, then a branch to its second instruction. FUN_00298560 is changed only in that.
 *
 * `prompt_quiet()`, which the prompt block calls in its prompt mode, answers the ui006 table's groups (bit n: the binder
 * table's entry n) to leave on the touch screen: the curated groups when the last help line written is one of the
 * curated questions, none otherwise. Its data is the prompt block's (the patcher's): quiet_mask, quiet_count and
 * quiet_messages (in the same form as help_written).
 *
 * Live at the hook: r0-r3 the arguments, lr the caller's return; the stub keeps r0-r3, ip and lr (six words: sp stays
 * 8-aligned) and the flags mean nothing at a function's entry.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with single_screen_prompt_quiet.ld where it places the
 * block).
 */

typedef unsigned int u32;

#define QUIET_MAX 16                /* single_screen_prompt.s quiet_messages' room (single_screen.py QUIET_MESSAGES) */

extern u32 help_written;            /* .bss: the last help line FUN_00298560 was asked to write */
extern const u32 quiet_mask;        /* single_screen_prompt.s, the patcher's */
extern const u32 quiet_count;
extern const u32 quiet_messages[QUIET_MAX];
void facility_help_body(void);      /* FUN_00298560 + 4: its second instruction */

/* 0x298560: note the help line, then FUN_00298560 as the game has it. */
__attribute__((naked, section(".text.entry"))) void prompt_quiet_hook(void)
{
    __asm__ volatile(
        "push   {r0-r3, ip, lr}\n\t"
        "bl     prompt_quiet_note\n\t"
        "pop    {r0-r3, ip, lr}\n\t"
        "push   {r4, r5}\n\t"
        "b      facility_help_body\n\t");
}

__attribute__((used)) void prompt_quiet_note(u32 kind, u32 file, u32 message)
{
    help_written = (kind & 0xFF) << 24 | (file & 0xFF) << 16 | (message & 0xFFFF);
}

/* The ui006 groups the open prompt leaves on the touch screen (bit n: table entry n). */
u32 prompt_quiet(void)
{
    u32 count = quiet_count < QUIET_MAX ? quiet_count : QUIET_MAX;
    for (u32 i = 0; i < count; i++)
        if (quiet_messages[i] == help_written)
            return quiet_mask;
    return 0;
}
