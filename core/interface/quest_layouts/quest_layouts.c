/* The quest's layouts of our own (interface/quest_layouts/quest_layouts.py): the table quest_layouts_data names, per
feature, its frame function, the index of its group in the GUI
 * manager and its layout's path in core_quest.arc; quest_layouts_stub.s calls these three from the game's sites.
 *
 *   - quest_frame: sMhMain::frame, after every system's move and before the render: each feature's frame;
 *   - quest_load: FUN_00c1017c, with the quest's other layouts: each feature's layout, its groups created at its index
 *     on the top screen (as the target face's copy is loaded: face_loader.s);
 *   - quest_unload: FUN_00c0f110, leaving a quest or a menu: each feature's index freed (FUN_00b044f4 skips an empty
 *     slot).
 * An entry with no frame function is empty: the features a mod does not carry leave theirs so. An entry with no path is
 * a frame only (the World-style sharpness gauge, which changes the game's own panes): nothing is loaded or freed for it.
 * An entry with a map loads its layout only in a quest on that map (the quest manager's map byte, which the loader reads
 * to pick the stage map and sGameControl +0xC8C takes later): a quest on another map loads none of it and creates none
 * of its groups, so its panes take nothing of the GUI's pools.
 *
 * MH4G 1.2 (Rev 1) has no file loader or handle in its quest loader:
 * quest_layouts_g.c includes this file with DIRECT_LOAD, which gives each function a _g name (a block of its own: it
 * never names a function the version lacks) and loads each layout by its path as the game does.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, ARM; quest_layouts.ld).
 */

#ifdef DIRECT_LOAD
#define quest_frame quest_frame_g
#define quest_unload quest_unload_g
#define quest_load quest_load_g
#endif

typedef unsigned int u32;

#define ENTRIES 12              /* quest_layouts.py ENTRIES */
#define PATH 24                 /* quest_layouts.py PATH: the path, NUL ended */
#define GUI_LAYOUTS 0x100       /* the GUI object -> its layout manager */
#define TOP_SCREEN 0
#define RESOURCE_GET 0x38       /* sResource's vtable: the load of a resource by its type and name */
#define HANDLE_NAME 8           /* a file handle: its name */
#define LOAD_SYNC 1             /* sResource's load mode that reads before it returns (2: queued; B127) */
#define QUEST_MAP 0xAD1A        /* the quest manager: the quest's map (a byte) */

struct quest_layout {
    u32 frame;                  /* void (*)(void), 0: an empty entry */
    u32 index;                  /* bits 0-15, its group's slot in the GUI manager; bits 16-23, its frame's pack's slot
                                 * + 1 (0: resident): the entry is skipped while that pack is out (its state byte,
                                 * game/executable/pack_table.h); bits 24-31, a map + 1 (0: every map): its layout is
                                 * loaded only in a quest on that map */
    char path[PATH];            /* its layout in core_quest.arc, without the language */
};

#define INDEX(entry) ((entry)->index & 0xFFFF)
#define MAP(entry) ((entry)->index >> 24)

extern unsigned char pack_state[];  /* the packs' state bytes (blocks.py VARIABLES): bit 0 set while in */

/* the entry's frame can run: resident, or its pack is in */
static int present(const struct quest_layout *entry)
{
    u32 pack = entry->index >> 16 & 0xFF;

    return entry->frame != 0 && (pack == 0 || pack_state[pack - 1] & 1);
}

struct quest_layouts {          /* the block quest_layouts_data (quest_layouts.py data_block) */
    struct quest_layout entry[ENTRIES];
};

_Static_assert(sizeof(struct quest_layouts) == 384, "blocks.py QUEST_LAYOUTS_DATA_SIZE");

extern const struct quest_layouts quest_layouts_data;
extern u32 resource_manager;    /* the variable holding sResource */
extern const char empty_name[];  /* the name a resource without one is asked by */
extern const u32 layout_dti[];   /* the layout resource's type */

void load_file(u32 loader, u32 *handle, const char *path, u32 language, u32 zero);     /* FUN_002b51c0 */
void create_groups(u32 gui, u32 screen, u32 index, u32 layout);                         /* FUN_00c0f474 */
void resource_release(u32 resource);                                                    /* FUN_00be2768 */
void free_group(u32 manager, u32 index);                                                /* FUN_00b044f4 */

typedef void (*frame_function)(void);
typedef u32 (*resource_get)(u32 manager, const u32 *type, const char *name, u32 flags);

#define W(p, off) (*(volatile u32 *)((p) + (off)))
#define B(p, off) (*(volatile unsigned char *)((p) + (off)))

#ifdef DIRECT_LOAD
/* MH4G's quest manager is not read: an entry with a map loads nothing there */
static int on_its_map(const struct quest_layout *entry)
{
    return MAP(entry) == 0;
}
#else
extern u32 quest_manager_4u;    /* the variable holding the quest manager */

/* the entry's layout belongs in this quest: it has no map, or the quest is on its map */
static int on_its_map(const struct quest_layout *entry)
{
    u32 quest = quest_manager_4u;

    return MAP(entry) == 0 || (quest != 0 && B(quest, QUEST_MAP) + 1u == MAP(entry));
}
#endif

void quest_frame(void)
{
    int i;

    for (i = 0; i < ENTRIES; i++)
        if (present(&quest_layouts_data.entry[i]))
            ((frame_function)quest_layouts_data.entry[i].frame)();
}

void quest_unload(u32 gui)
{
    u32 manager = gui != 0 ? W(gui, GUI_LAYOUTS) : 0;
    int i;

    if (manager == 0)
        return;
    for (i = 0; i < ENTRIES; i++)
        if (quest_layouts_data.entry[i].frame != 0 && quest_layouts_data.entry[i].path[0] != 0)
            free_group(manager, INDEX(&quest_layouts_data.entry[i]));
}

#ifdef DIRECT_LOAD
void quest_load(u32 gui)
#else
/* `loader` the file loader, `handle` the variable of FUN_00c1017c's frame its loads go through, `language` its own */
void quest_load(u32 gui, u32 loader, u32 *handle, u32 language)
#endif
{
    int i;

    quest_unload(gui);
    for (i = 0; i < ENTRIES; i++) {
        const struct quest_layout *entry = &quest_layouts_data.entry[i];
        u32 manager, layout;
        const char *name;

        if (!present(entry) || entry->path[0] == 0 || !on_its_map(entry))
            continue;
#ifdef DIRECT_LOAD
        manager = resource_manager;
        name = entry->path;     /* MH4G's arcs have no language in their entries' names */
#else
        load_file(loader, handle, entry->path, language, 0);
        manager = resource_manager;
        name = *handle != 0 ? (const char *)(*handle + HANDLE_NAME) : empty_name;
#endif
        layout = ((resource_get)W(W(manager, 0), RESOURCE_GET))(manager, layout_dti, name, LOAD_SYNC);
        if (layout == 0)
            continue;
        create_groups(gui, TOP_SCREEN, INDEX(entry), layout);
        resource_release(layout);
    }
}
