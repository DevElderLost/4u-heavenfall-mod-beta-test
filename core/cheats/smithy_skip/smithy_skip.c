/* The cheat Skip Smithy Forging Animation (cheats/smithy_skip/smithy_skip.py): the smith's scene that plays after a
purchase in the Smithy ends at once. From Zarios' codes
 * "Skip Smithy forging animation" (EUR 1.1 and USA 1.1), which write `mov r1, #0` over the four `mov r1, #kind` that
 * start the scene (FUN_009d61e4); here the four calls are sent to smithy_skip_stub.s, which asks smithy_skip_on() each
 * time the game reaches one and passes kind 0 while the row of Mod Settings is on.
 *
 * smithy_skip_on() is non-zero when the option of Mod Settings has a value other than its first (mod_option_value;
 * smithy_skip_data holds its id, NO_OPTION for none).
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with smithy_skip.ld).
 */

typedef unsigned int u32;
typedef unsigned char u8;

#define NO_OPTION      0xFF     /* smithy_skip.py NO_OPTION: the cheat is not hooked */

struct smithy_skip_data {       /* the block smithy_skip_data (smithy_skip.py smithy_skip_data) */
    u8 option;                  /* mod_options.py OPTION_IDS of the cheat's row, NO_OPTION: none */
    u8 unused[3];
};

_Static_assert(sizeof(struct smithy_skip_data) == 4, "blocks.py SMITHY_SKIP_DATA_SIZE");

extern const struct smithy_skip_data smithy_skip_data;
extern int mod_option_value(int id);    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);

/* 1 while the row is on: the stub then asks the scene for kind 0, as Zarios' `mov r1, #0` does */
__attribute__((used, section(".text.entry"))) int smithy_skip_on(void)
{
    u32 id = smithy_skip_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}
