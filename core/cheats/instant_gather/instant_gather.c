/* The cheat Instant Gather (cheats/instant_gather/instant_gather.py): one
 * gather at a gathering point (herbs, mushrooms, honey, bugs, bones, ore...) or one carve gives everything the point had
 * left, each item through the game's own steps, instead of A again for each with its animation. Heavenfall for
 * Android's "Gather everything in one press" (mh4n/port/src/gather.cpp, `gather_all`) hooked inside the game's action
 * instead of watching its frame; turned on and off during play by its own row of the START menu's Mod Settings
 * (interface/mod_settings/mod_options.c), with the row off the game's own calls.
 *
 * The game. The points are cPop (0x94 bytes), 128 of them inside sPop, the map's in use in a list from sPop + 0x4A1C
 * (+ 0x08 the next): + 0x1A the rare flag, + 0x28 its item table ({u8 weight, u8 count, u16 item}..., weight 0xFF ends
 * it), + 0x30 gathers left (u16, 0xFFFF endless), + 0x32 sure gathers left (u16). A carve is a point of kind 3 made by
 * the corpse's script. The hunter's gather and carve actions are one function, FUN_00b56708(hunter, type), whose types
 * 0 to 7 are the gather, carve, pickaxe and bug net actions (type 9, a quest's object, takes another path). At the
 * animation's moment, for every hunter (hunter + 0xE30 his state: + 9 his area of the map, + 0x10 his place, + 7 one
 * while he holds the item up, + 0x236 the pouch, 40 slots of {u16 item, u16 count}; hunter + 0xA29C his item work: +
 * 0x5A4 the point's item table, + 0x586 the tool in use):
 *   FUN_005b95d8(sPop, area, &place, table, &rare): the hunter's point (the first of the list in the area, with that
 *     table, gathers left and the hunter in its reach), counted as the game counts it: a sure gather first, else the
 *     chance that the point ends here (the local hunter's gathering skills against a roll of 32), else one less; 1 a
 *     gather, 2 the last one, 0 none, 3 a spent point; an endless point gives 1 and stays;
 *   FUN_005b9ba0(sPop, table): the item rolled, its table entry;
 *   for this console's hunter (FUN_00d04fbc): the save's gather count (FUN_00c234cc, and FUN_00c26140 for a rare one) and
 *     the first quests' steps (the quest manager's quests 0x64, 0x65, 0x66 and 0x4E3: a note, FUN_00be28e8, and the
 *     step at + 0xAD20 one on, for their item);
 *   FUN_00b109f4(hunter, type, item, count): with a tool (types 2, 3 and 8, a pickaxe or a bug net), the tool's use and
 *     chance to break, which takes it from the pouch with the game's message; the skills' extra one for honey and
 *     some others; then the item into the pouch with its message: taken, none (it can't carry more of it), or the
 *     pouch full: the game's window to choose (swap_dialog + 4 set). A few items set the state's + 7: the hunter holds
 *     them up.
 *
 * The hooks, in FUN_00b56708 (the two calls of Fast Gathering's neighbours; nothing else of the action changes):
 *   instant_gather_count, the call of FUN_005b95d8 (COUNT_CALL): with the row on it notes the counts of the map's
 *     points, makes the game's call with its five arguments (the fifth is on the stack: this function takes it where the
 *     game's call put it) and remembers the point whose counts changed (the one the game counted; an endless point's
 *     don't change: none). The row off: the game's call, nothing else.
 *   instant_gather_give, the call of FUN_00b109f4 (GIVE_CALL): it makes the game's call first, then, with a point
 *     remembered, the row on and this console's hunter, repeats the game's steps for the same point (the count, the
 *     roll, the save's counts, the first quests' steps, the give), up to `limit` more gathers, until:
 *       - the game's own gather did not go into the pouch, the pouch's window is up (the pouch full: that item is in the
 *         window and the point keeps the rest), the hunter holds the item up, or the point is not the hunter's (its
 *         table is not the one his item work holds): nothing more;
 *       - the point is spent (no gathers left);
 *       - a tool is used and the pouch holds none of the tool in use (the last one broke);
 *       - the count gives nothing (0 or 3), or the roll gives no entry, or the entry has no item: nothing more (the
 *         roll's, with that gather given back);
 *       - the pouch's window is up after a give: the pouch is full, the point keeps the rest;
 *       - the item did not go into the pouch and no window is up: it can't carry more of it. That gather is given back
 *         to the point: its counts, the save's gather counts and the first quests' step as they were before it, so
 *         nothing is lost or spent.
 *     Only this console's hunter: the points and the pouch are each player's own; what the game sends for a gather it
 *     sends as it would for each press (the give's own messages and sounds, one for each item).
 *
 * The row off, another console's hunter, a point that is endless or one the count did not find: the game's own call.
 * The game's calls are made from here with the same registers' meaning as from the action: this block follows the
 * hooks' call sites' conventions (the arguments in r0-r3 and the stack) and nothing but the callee-saved registers
 * survive a call, as in the game's own calls.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with instant_gather.ld);
 * the game's functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define NO_OPTION      0xFF     /* instant_gather.py NO_OPTION: the cheat is not hooked */

#define H_STATE        0xE30    /* the hunter's state */
#define H_WORK         0xA29C   /* the hunter's item work */
#define W_TOOL         0x586    /* u16: the tool in use */
#define W_TABLE        0x5A4    /* the point's item table */
#define S_HOLDS        0x07     /* u8: one while the hunter holds the item up */
#define S_AREA         0x09     /* u8: his area of the map */
#define S_PLACE        0x10     /* his place (x, y, z) */
#define S_POUCH        0x236    /* the pouch: POUCH_SLOTS of {u16 item, u16 count} */
#define POUCH_SLOTS    40
#define POP_LIST       0x4A1C   /* sPop: the points in use */
#define PT_NEXT        0x08
#define PT_RARE        0x1A     /* u8: the rare flag */
#define PT_TABLE       0x28
#define PT_LEFT        0x30     /* u16: gathers left, 0xFFFF endless */
#define PT_SURE        0x32     /* u16: sure gathers left */
#define HOLDER_STEP    0xAD20   /* u8: the first quests' step */
#define DIALOG_UP      0x04     /* swap_dialog: u8 set while the pouch-full window is open */
#define COUNT_GATHER   1        /* FUN_005b95d8's results: a gather, and the point's last one */
#define COUNT_LAST     2
#define NOTE_TIME      60.0f    /* the game's own argument of FUN_00be28e8 in the gather action (its literal 0x42700000) */
#define TOOL_SMALL     2        /* the gather types that use a tool: a pickaxe, a bug net, and 8 */
#define TOOL_NET       3
#define TOOL_OTHER     8
#define QUEST_FIRST    0x30F    /* the first quests' items and notes */
#define NOTE_FIRST     0x28
#define ITEM_SECOND    0x2C
#define NOTE_SECOND    0x39
#define STEP_SECOND    0x0A
#define ITEM_THIRD_A   0xB1
#define NOTE_THIRD_A   0x41
#define STEP_THIRD_A   2
#define ITEM_THIRD_B   0xBD
#define NOTE_THIRD_B   0x48
#define STEP_THIRD_B   4
#define ITEM_THIRD_C   0xB0
#define NOTE_THIRD_C   0x45
#define STEP_THIRD_C   6
#define QUEST_LAST     0x4E3
#define ITEM_LAST      0x2FB
#define NOTE_LAST      0x6A
#define STEP_LAST      4

#define U8(base, at)  (*(volatile u8 *)((u8 *)(base) + (at)))
#define U16(base, at) (*(volatile u16 *)((u8 *)(base) + (at)))
#define U32(base, at) (*(volatile u32 *)((u8 *)(base) + (at)))

struct instant_gather_data {    /* the block instant_gather_data (instant_gather.py instant_gather_data) */
    u8 option;                  /* mod_options.py OPTION_IDS of the cheat's row, NO_OPTION: none */
    u8 unused;
    u16 limit;                  /* the most gathers a press adds to the game's own (curated tuning.json) */
    u32 save_gathers;          /* the save's gather count (u8; the rare ones' next): + 0xF236, MH4G + 0xF232 */
    u32 quest_number;           /* the quest manager's quest number (u32): + 0xAD50, MH4G's + 0xAD4C */
    u32 quest_notes;            /* ... its notes (FUN_00be28e8's first argument): + 0xE220, MH4G's + 0xDA18 */
};

struct instant_gather_state {   /* blocks.py INSTANT_GATHER_STATE_SIZE */
    u8 *point;                  /* the point the game's last count changed, or 0 */
    u32 counts[POINTS];         /* the map's points' counts (left | sure << 16) before that count, in the list's order */
};

_Static_assert(sizeof(struct instant_gather_data) == 16, "blocks.py INSTANT_GATHER_DATA_SIZE");
_Static_assert(sizeof(struct instant_gather_state) <= STATE_SIZE, "blocks.py INSTANT_GATHER_STATE_SIZE");

extern const struct instant_gather_data instant_gather_data;
extern struct instant_gather_state instant_gather_state;
extern u8 *pop_control;                 /* the variable holding sPop */
extern u8 *save_control;                /* ... the save object */
extern u8 *quest_manager_4u;            /* ... the quest manager */
extern u8 swap_dialog[];                /* the pouch-full window (its object) */
extern int mod_option_value(int id);    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);
extern int hunter_is_local(void *hunter);
extern u32 gather_point_count(void *pop, u32 area, void *place, void *table, u8 *rare);
extern const u8 *gather_point_roll(void *pop, void *table);
extern void gather_give(void *hunter, u32 type, u32 item, u32 count);
extern void save_count_gather(void *save);
extern void save_count_rare(void *save);
extern int quest_is_first(void *quest);
extern int quest_is_second(void *quest);
extern int quest_is_third(void *quest);
extern void quest_note(void *notes, u32 note, u32 flag, float time) __attribute__((pcs("aapcs-vfp")));

static int option_on(void)
{
    u32 id = instant_gather_data.option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}

static int uses_tool(u32 type)
{
    return type == TOOL_SMALL || type == TOOL_NET || type == TOOL_OTHER;
}

static int window_up(void)
{
    return swap_dialog[DIALOG_UP] != 0;
}

static u32 pouch_total(const u8 *state, u32 item)
{
    u32 total = 0, i;

    for (i = 0; i < POUCH_SLOTS; i++)
        if (U16(state, S_POUCH + 4 * i) == item)
            total += U16(state, S_POUCH + 4 * i + 2);
    return total;
}

static u32 point_counts(const u8 *point)
{
    return U16(point, PT_LEFT) | (u32)U16(point, PT_SURE) << 16;
}

static u8 *first_point(void)
{
    u8 *pop = pop_control;

    return pop != 0 ? (u8 *)U32(pop, POP_LIST) : 0;
}

/* The hunter's point counted: the game's call, its fifth argument on the stack as the game's call has it (this entry
 * takes the place of its `bl` in FUN_00b56708). With the row on, the point whose counts the call changed is kept. */
__attribute__((used, section(".text.entry"))) u32 instant_gather_count(void *pop, u32 area, void *place, void *table,
                                                                        u8 *rare)
{
    struct instant_gather_state *state = &instant_gather_state;
    u32 result, n = 0;
    u8 *point;

    state->point = 0;
    if (!option_on())
        return gather_point_count(pop, area, place, table, rare);
    for (point = first_point(); point != 0 && n < POINTS; point = (u8 *)U32(point, PT_NEXT))
        state->counts[n++] = point_counts(point);
    result = gather_point_count(pop, area, place, table, rare);
    n = 0;
    for (point = first_point(); point != 0 && n < POINTS; point = (u8 *)U32(point, PT_NEXT))
        if (state->counts[n++] != point_counts(point))
            state->point = point;
    return result;
}

/* The first quests' steps for a gathered item, as the gather action takes them before it gives the item */
static void quest_steps(u8 *holder, u32 item)
{
    u8 *step = holder + HOLDER_STEP;

    if (holder == 0)
        return;
    if (quest_is_first(holder)) {
        if (item == QUEST_FIRST)
            quest_note(holder + instant_gather_data.quest_notes, NOTE_FIRST, 1, NOTE_TIME);
        return;
    }
    if (quest_is_second(holder) && *step == STEP_SECOND) {
        if (item == ITEM_SECOND) {
            quest_note(holder + instant_gather_data.quest_notes, NOTE_SECOND, 1, NOTE_TIME);
            ++*step;
        }
        return;
    }
    if (quest_is_third(holder)) {
        u32 note = 0;

        if (*step == STEP_THIRD_A && item == ITEM_THIRD_A)
            note = NOTE_THIRD_A;
        else if (*step == STEP_THIRD_B && item == ITEM_THIRD_B)
            note = NOTE_THIRD_B;
        else if (*step == STEP_THIRD_C && item == ITEM_THIRD_C)
            note = NOTE_THIRD_C;
        if (note != 0) {
            quest_note(holder + instant_gather_data.quest_notes, note, 1, NOTE_TIME);
            ++*step;
        }
        return;
    }
    if (U32(holder, instant_gather_data.quest_number) == QUEST_LAST && *step == STEP_LAST && item == ITEM_LAST) {
        quest_note(holder + instant_gather_data.quest_notes, NOTE_LAST, 1, NOTE_TIME);
        ++*step;
    }
}

/* The game's steps for one more gather of `point`; 0 stops the press (the reason is in the head comment) */
static int gather_again(void *hunter, u32 type, u8 *point, u8 *state, u8 *work, u8 *pop, u8 *save)
{
    void *table = (void *)U32(work, W_TABLE);
    u8 *holder = quest_manager_4u;
    u16 left = U16(point, PT_LEFT), sure = U16(point, PT_SURE);
    u8 gathers = U8(save, instant_gather_data.save_gathers), rares = U8(save, instant_gather_data.save_gathers + 1);
    u8 step = holder != 0 ? U8(holder, HOLDER_STEP) : 0;
    u8 rare = 0;
    const u8 *entry;
    u32 counted, item, count, had, has;

    if (left == 0 || (uses_tool(type) && pouch_total(state, U16(work, W_TOOL)) == 0) || window_up())
        return 0;
    counted = gather_point_count(pop, U8(state, S_AREA), state + S_PLACE, table, &rare) & 0xFFFF;
    if (counted != COUNT_GATHER && counted != COUNT_LAST)
        return 0;
    entry = gather_point_roll(pop, table);
    if (entry != 0) {
        item = U16(entry, 2);
        count = U8(entry, 1);
        save_count_gather(save);
        if (rare == 1)
            save_count_rare(save);
        quest_steps(holder, item);
        had = item != 0 ? pouch_total(state, item) : 0;
        gather_give(hunter, type, item, count);
        has = item != 0 ? pouch_total(state, item) : 0;
        if (item == 0 || window_up())
            return 0;                       /* a gather of nothing; or the pouch is full: the window has the item */
        if (has > had)
            return U8(state, S_HOLDS) == 0; /* taken: the hunter holding the item up ends the press */
    }
    /* nothing rolled, or it can't carry more of the item: that gather is given back (nothing lost, nothing spent) */
    U16(point, PT_LEFT) = left;
    U16(point, PT_SURE) = sure;
    U8(save, instant_gather_data.save_gathers) = gathers;
    U8(save, instant_gather_data.save_gathers + 1) = rares;
    if (holder != 0)
        U8(holder, HOLDER_STEP) = step;
    return 0;
}

/* The item's give: the game's call, then the rest of the point */
__attribute__((used, section(".text.entry"))) void instant_gather_give(void *hunter, u32 type, u32 item, u32 count)
{
    struct instant_gather_state *kept = &instant_gather_state;
    u8 *point = kept->point;
    u8 *state, *work, *pop, *save;
    u32 had, limit, i;

    kept->point = 0;
    if (point == 0 || !option_on() || !hunter_is_local(hunter)) {
        gather_give(hunter, type, item, count);
        return;
    }
    state = (u8 *)U32(hunter, H_STATE);
    work = (u8 *)U32(hunter, H_WORK);
    pop = pop_control;
    save = save_control;
    had = pouch_total(state, item);
    gather_give(hunter, type, item, count);
    /* the game's own gather must have gone into the pouch, with no window and no item held up, and be the point's */
    if (item == 0 || pouch_total(state, item) <= had || window_up() || U8(state, S_HOLDS) != 0 || pop == 0 ||
        save == 0 || U32(point, PT_TABLE) != U32(work, W_TABLE))
        return;
    limit = instant_gather_data.limit;
    for (i = 0; i < limit && gather_again(hunter, type, point, state, work, pop, save); i++)
        ;
}
