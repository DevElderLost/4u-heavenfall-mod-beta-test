/* The skills of a set of equipment, kept (interface/weapon_tree/skill_memo.py).
 *
 * FUN_002f304c(manager, pieces, ids, points, kinds) sums the skill points of seven pieces (0x1C bytes each: the
 * equipment reference with its decorations) in every skill tree and writes the active skills, sorted: 20 skill ids
 * (u16), their trees' points (s8) and their trees (u8). It reads only the pieces and the executable's own tables (the
 * armor records through FUN_002f5874, the decorations', the skill trees'), whatever the manager, and writes only those
 * three lists, every entry of them: the same pieces always give the same lists. A call runs about 110,000
 * instructions. FUN_00282d38, the status of a set, calls it last (0x282EFC); the Smithy's List and weapon tree call
 * FUN_00282d38 twice every frame (the worn set and the set with the weapon under the cursor).
 *
 * skill_memo_call takes that call. The lists of the last SLOTS sets are kept with their manager and pieces; a set seen
 * again gets its lists copied, any other the game's call, whose lists then take the slot used least recently. Lists
 * that overlap each other or the pieces, or pieces off a word boundary, always get the game's call, and are not kept.
 *
 * Threads: a slot's `seq` is odd while it is written and even once it is whole (0: never written). A reader copies a
 * slot whose `seq` is even and the same after the copy (the game's call otherwise, which writes every entry again); a
 * writer holds `lock` (taken with ldrex / strex: a writer that finds it held keeps nothing). So a call that another
 * thread interrupts, on either side, never gets another set's lists.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with skill_memo.ld);
 * the game's function is named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define SLOTS 4                     /* blocks.py SKILL_MEMO_SLOTS */
#define PIECES 0xC4                 /* seven pieces of 0x1C bytes */
#define PIECE_WORDS (PIECES / 4)
#define IDS 0x28                    /* 20 skill ids (u16) */
#define POINTS 0x14                 /* 20 points (s8) */
#define KINDS 0x14                  /* 20 trees (u8) */

struct slot {
    u32 seq;                        /* even: whole (0: never written); odd: being written */
    u32 used;                       /* the clock at its last use */
    u32 manager;
    u32 pieces[PIECE_WORDS];
    u8 ids[IDS];
    u8 points[POINTS];
    u8 kinds[KINDS];
};

struct skill_memo_state {           /* the variable skill_memo_state (blocks.py) */
    u32 lock;                       /* 1 while a writer fills a slot */
    u32 clock;                      /* one more at each use */
    struct slot slots[SLOTS];
};

_Static_assert(sizeof(struct slot) == 288, "skill_memo.py SLOT_SIZE");
_Static_assert(sizeof(struct skill_memo_state) == 8 + SLOTS * 288, "blocks.py SKILL_MEMO_STATE_SIZE");

extern struct skill_memo_state skill_memo_state;
extern void set_skills(u32 manager, const u32 *pieces, u16 *ids, char *points, u8 *kinds);  /* FUN_002f304c */

static int apart(u32 a, u32 a_size, u32 b, u32 b_size)
{
    return a + a_size <= b || b + b_size <= a;
}

/* volatile: no memcpy call (no library is linked) */
static void copy(volatile u8 *to, const volatile u8 *from, u32 size)
{
    while (size--)
        *to++ = *from++;
}

/* The last pieces first: the weapon's, where the Smithy's sets differ. */
static int same(const volatile u32 *kept, const u32 *pieces)
{
    for (int i = PIECE_WORDS - 1; i >= 0; i--)
        if (kept[i] != pieces[i])
            return 0;
    return 1;
}

static void keep(struct skill_memo_state *m, u32 manager, const u32 *pieces, const u16 *ids, const char *points,
                 const u8 *kinds)
{
    u32 free = 0;
    if (!__atomic_compare_exchange_n(&m->lock, &free, 1, 0, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
        return;
    struct slot *e = &m->slots[0];
    for (u32 s = 1; s < SLOTS; s++)
        if (m->slots[s].used < e->used)
            e = &m->slots[s];
    __atomic_store_n(&e->seq, e->seq + 1, __ATOMIC_RELAXED);
    __atomic_thread_fence(__ATOMIC_RELEASE);        /* odd before any byte changes */
    e->manager = manager;
    copy((volatile u8 *)e->pieces, (const u8 *)pieces, PIECES);
    copy(e->ids, (const u8 *)ids, IDS);
    copy(e->points, (const u8 *)points, POINTS);
    copy(e->kinds, kinds, KINDS);
    __atomic_store_n(&e->seq, e->seq + 1, __ATOMIC_RELEASE);   /* even after every byte */
    e->used = ++m->clock;
    __atomic_store_n(&m->lock, 0, __ATOMIC_RELEASE);
}

__attribute__((section(".text.entry")))
void skill_memo_call(u32 manager, const u32 *pieces, u16 *ids, char *points, u8 *kinds)
{
    struct skill_memo_state *m = &skill_memo_state;
    u32 p = (u32)pieces, i = (u32)ids, t = (u32)points, k = (u32)kinds;
    if ((p & 3) || !apart(p, PIECES, i, IDS) || !apart(p, PIECES, t, POINTS) || !apart(p, PIECES, k, KINDS) ||
            !apart(i, IDS, t, POINTS) || !apart(i, IDS, k, KINDS) || !apart(t, POINTS, k, KINDS)) {
        set_skills(manager, pieces, ids, points, kinds);
        return;
    }
    for (u32 s = 0; s < SLOTS; s++) {
        struct slot *e = &m->slots[s];
        u32 seq = __atomic_load_n(&e->seq, __ATOMIC_ACQUIRE);
        if (seq == 0 || (seq & 1) || e->manager != manager || !same(e->pieces, pieces))
            continue;
        copy((volatile u8 *)ids, e->ids, IDS);
        copy((volatile u8 *)points, e->points, POINTS);
        copy(kinds, e->kinds, KINDS);
        __atomic_thread_fence(__ATOMIC_ACQUIRE);    /* the copy before the second look */
        if (__atomic_load_n(&e->seq, __ATOMIC_RELAXED) != seq)
            break;                                  /* written meanwhile: the game's call */
        e->used = ++m->clock;
        return;
    }
    set_skills(manager, pieces, ids, points, kinds);
    keep(m, manager, pieces, ids, points, kinds);
}
