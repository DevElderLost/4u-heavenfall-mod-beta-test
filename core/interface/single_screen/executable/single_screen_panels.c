/* Single-screen mode: the touch-panel layout B in every quest, whatever the save holds
 * (interface/single_screen/executable/single_screen_layout.py; emulator only).
 *
 * The quest HUD's init (FUN_00b892f0, from FUN_00b823d4 when a quest loads) copies the saved touch panels into the
 * runtime object (FUN_001287a4()): it asks FUN_00c1cc9c(save, 0) for the saved record (six halfwords of panel kinds,
 * then a byte) and copies the record's first twelve bytes to the object at +0x7A, reading them only; the panel data
 * after the records (the item shortcuts among them) it copies from the save by its own pointer. The mode needs layout B,
 * which keeps the Map on the top HUD. The new game's choice takes B (single_screen_layout.py), but a save made before,
 * or on a 3DS, holds whatever its player picked or arranged.
 *
 * panels_record(save, index) takes the place of that call (the same arguments and result). For record 0, when its six
 * halfwords are not layout B's, it returns LAYOUT_B_RECORD, layout B as the game's own choice of B writes it
 * (FUN_00c26754(save, 1)), instead of the save's record: the quest's panels are B and the save is never written, so it
 * keeps the player's layout and item shortcuts for a 3DS or a build without the mode. Any other record, a record 0 that
 * is B, or a save that is null, gets FUN_00c1cc9c's result.
 *
 * FUN_00b860cc(kind, priority, 0), from the HUD's panel set-up FUN_00b9a458, places the groups of panel kind 1 or 2 at
 * the slot where the save's record 0 has that kind: it loads the save (`ldr r0, [sb]`, sb = &save) and reads the six
 * halfwords at save + the version's data base + 0xEBD4, which the game keeps equal to the runtime's. panels_search_hook
 * takes the place of that load and gives a "save" whose record 0 is the runtime's six kinds, so the panel is placed in
 * the quest's layout; the offset is FUN_00c1cc9c's own, so every version's data base is right.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with single_screen_panels.ld where it places the
 * block); the game functions are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define RECORD_ZERO 0                 /* the record the runtime panels are copied from */
#define PANELS 6                      /* halfwords of panel kinds in a record */
#define RUNTIME_KINDS 0x7A            /* the runtime panel object's copy of the six panel kinds */

u8 *panel_record(u8 *save, u32 index);          /* FUN_00c1cc9c: the saved record, 16 bytes each from record 0 */
u8 *quest_panels(void);                         /* FUN_001287a4: the quest HUD's runtime panel object */

/* Layout B's record as FUN_00c26754(save, 1) writes it: the six panel kinds and the cursor after them (1, B); word
 * aligned like the save's records. */
static const struct {
    u16 kinds[PANELS];
    u8 cursor[4];
} __attribute__((aligned(4))) LAYOUT_B_RECORD = {{0xD, 0xB, 0x11, 1, 1, 0x11}, {1, 0, 0, 0}};

static int is_layout_b(const u8 *record)
{
    const u16 *kinds = (const u16 *)record;
    for (u32 n = 0; n < PANELS; n++)
        if (kinds[n] != LAYOUT_B_RECORD.kinds[n])
            return 0;
    return 1;
}

__attribute__((section(".text.entry"))) const u8 *panels_record(u8 *save, u32 index)
{
    const u8 *record = panel_record(save, index);
    if (!save || index != RECORD_ZERO || is_layout_b(record))
        return record;
    return (const u8 *)&LAYOUT_B_RECORD;
}

/* The base FUN_00b860cc's search adds record 0's offset to: `save` moved by as much as the runtime's kinds lie from the
 * save's record 0, so the search reads the runtime's. Nothing is read through it here. */
__attribute__((used)) static u8 *panels_search_base(u8 *save)
{
    return save + ((quest_panels() + RUNTIME_KINDS) - panel_record(save, RECORD_ZERO));
}

/* Called in place of `ldr r0, [sb]` (the search's load of the save): the replaced load, then the base. */
__attribute__((naked, noinline)) void panels_search_hook(void)
{
    __asm__ volatile(
        "ldr    r0, [r9]\n\t"
        "b      panels_search_base\n\t");
}
