/* The cheat Quest Rotation Stabilizer (cheats/quest_rotation/quest_rotation.py): the Advanced Quests the quest counters
list (the Village's, the Gathering Hall's and the Elder Hall's)
 * stop rotating. From JamoMH's codes "Quest Rotation Stabilizer" (EUR 1.1) and "Advanced Quest Stabilizer" (USA 1.1),
 * which write `mov r0, r0` over two branches of the game's list builder (FUN_00a197b8); here the two branches are
 * kept and the row of Mod Settings decides, each time the game reaches them, whether they are taken.
 *
 * quest_rotation_stub.s sends both branches here and asks quest_rotation_on(): non-zero when the option of Mod
 * Settings has a value other than its first (mod_option_value; quest_rotation_data holds its id, NO_OPTION for none).
 * Off, the stub takes the game's branch; on, it goes on as the nop does.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with quest_rotation.ld).
 */

typedef unsigned int u32;
typedef unsigned char u8;

#define NO_OPTION      0xFF     /* quest_rotation.py NO_OPTION: the cheat is not hooked */

struct quest_rotation_data {    /* the block quest_rotation_data (quest_rotation.py quest_rotation_data) */
    u8 option;                  /* mod_options.py OPTION_IDS of the cheat's row, NO_OPTION: none */
    u8 unused[3];
};

_Static_assert(sizeof(struct quest_rotation_data) == 4, "blocks.py QUEST_ROTATION_DATA_SIZE");

extern const struct quest_rotation_data quest_rotation_data;
extern int mod_option_value(int id);    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);

/* 1 while the row is on: the stub then skips the game's branch, as JamoMH's `mov r0, r0` does */
__attribute__((used, section(".text.entry"))) int quest_rotation_on(void)
{
    u32 id = quest_rotation_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}
