/* MH4G 1.2 (Rev 1)'s quest layouts: quest_layouts.c with the loader that
 * asks the resource manager for each layout by its path, as MH4G's FUN_00be8e94 does (it has no file loader and no
 * handle). Its functions are quest_frame_g, quest_unload_g and quest_load_g.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM; quest_layouts_g.ld).
 */
#define DIRECT_LOAD
#include "quest_layouts.c"
