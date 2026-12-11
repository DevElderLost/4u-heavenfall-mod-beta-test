/* Key quest marks in the quest list (interface/key_quests/executable/key_quests.py).
 *
 * Called by the hook's stub (key_quests.s) after FUN_00a774f8 has drawn a row of the quest list (layout ui409): the
 * row's quest is looked up in the block key_quest_ids ({quest, kind} pairs, a 0 quest ends them). A listed quest not
 * yet cleared (FUN_00c21fe0) shows the row's star of its kind, a red one (KIND_KEY: the rank's urgent quest needs it)
 * or a green one (KIND_UNLOCK: its clearing opens other quests); every other row hides both. The stars are the nulls
 * ui409_list_<n>_key and ui409_list_<n>_unlock (interface/key_quests/layout/key_quests.py), found by the name hashes
 * of the block key_mark_hashes: the eight rows' red ones, then their green ones. It only draws; no game state changes.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM; key_quests.ld).
 */

typedef unsigned int u32;
typedef unsigned short u16;

#define ROWS 8                  /* the quest list's rows */
#define QUEST_IDS 0x22          /* the list's controller: u16 quest id per row */

enum { KIND_NONE, KIND_KEY, KIND_UNLOCK };      /* key_quests.py KINDS */

struct key_entry {              /* the block key_quest_ids (key_quests.py id_table) */
    u16 quest;
    u16 kind;
};

_Static_assert(sizeof(struct key_entry) == 4, "key_quests.py ENTRY_SIZE");

extern const struct key_entry key_quest_ids[];
extern const u32 key_mark_hashes[2 * ROWS];
extern u32 save_control;                                /* the variable holding the save object */
u32 quest_cleared(u32 save, u32 quest);                 /* FUN_00c21fe0 */
void gui_null(u32 layout, u32 group, u32 hash, u32 visible);   /* FUN_00a39138 */

static u32 kind_of(u32 quest)
{
    const struct key_entry *entry;
    for (entry = key_quest_ids; entry->quest; entry++)
        if (entry->quest == quest)
            return entry->kind;
    return KIND_NONE;
}

__attribute__((used, section(".text.entry"))) void key_marks_row(u32 row, const u16 *controller, u32 layout,
                                                                   u32 group)
{
    u32 quest = controller[QUEST_IDS / 2 + row];
    u32 kind = kind_of(quest);
    if (kind != KIND_NONE && quest_cleared(save_control, quest))
        kind = KIND_NONE;
    gui_null(layout, group, key_mark_hashes[row], kind == KIND_KEY);
    gui_null(layout, group, key_mark_hashes[ROWS + row], kind == KIND_UNLOCK);
}
