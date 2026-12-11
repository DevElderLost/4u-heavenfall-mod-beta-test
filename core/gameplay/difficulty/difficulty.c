/* The Difficulty overhaul (gameplay/difficulty/difficulty.py): a large monster's health, its attack and its parts'
stagger and special health, by the quest's
 * rank and the hunters who departed. Every number is in the block difficulty_data (data.py pack_data, from
 * curated/difficulty.json and generated/difficulty_floor.json); this file holds the layout and none of them.
 *
 *   difficulty_quest_start: the quest scene's setup (FUN_0069b384, after it set the quest's player count gm+0x2D),
 *     through difficulty_stub.s quest_hook: the quest's snapshot, taken once per quest (its id, whether the rules act,
 *     the rank, the hunters, the map). A hunter who leaves later changes nothing. Should a monster or an attack come
 *     before it (never seen), the first of them takes it.
 *   difficulty_health: after FUN_00934060 set a large monster's maximum health em+0x3EC (the mode-1 call of
 *     FUN_00947bf0), through difficulty_health.s health_hook (MH4G: after its FUN_00924588 stored the maximum itself,
 *     difficulty_health_g.s health_hook_g): the maximum x f x health[rank][n - 1], f the floor table's factor for
 *     (quest, species), else the exception for (species, map), else k[rank]. FUN_0091b7f8 sets the current health from it.
 *   difficulty_attack: FUN_00922d1c's exit (gameplay/monster_phases/rage_exit.s, slot DIFFICULTY): the attack
 *     multiplier em+0x3FC, which that function rebuilds from scratch on every call, x damage[rank][n - 1].
 *   difficulty_part_health: the products that make a region's stagger or special health (etd value x the stat
 *     record's parts: the six `vmul.f32 s0, s0, s16` of the spawn and the refills), the scripted part damage's
 *     amount x parts (FUN_00920104) and the all-parts health (FUN_0093cfd4), through the parts hooks (difficulty_stub.s):
 *     the product x f x parts[rank][n - 1], up to 32767 (the s16 they are kept in), f the health's one-hunter factor of
 *     that monster. Only a monster whose health difficulty_health scaled (its mark) takes it; the others keep the
 *     game's product bit for bit.
 *   difficulty_anger: FUN_00920104's damage pass, after it sums the region damage it took this frame (the game's
 *     `sxth r6, r9` before its calls of FUN_00933b30 and FUN_0093674c, the anger and the second rage's points): the damage
 *     divided by the monster's health factor f x M(n), so it enrages at the game's own shares of its health.
 *
 *   A Caravan quest played from a Gathering Hall (rule 9: the quest's id up to 9999 and the game control's town kind
 *     at the departure one of the Hall's four, which every console of the room reads alike): the snapshot marks it
 *     (state->caravan), takes its rank from the Caravan's own split of stars (low up to caravan.low_max_stars, else
 *     high) and gives every large monster the data's caravan factor f (Heavenfall 1, Heavenfall Beta 2) in place of
 *     k and the floor; the attack stays the game's. Heavenfall counts the hunters, Beta's n is 1 (the double for
 *     any number of hunters), and Beta's row and room are not asked.
 *
 * The rules act when the data's mode says so: MODE_HUNTERS (Heavenfall) with n the hunters at departure, MODE_SOLO_CHEAT
 * (Heavenfall Beta's Solo HP (beta)) with n = 1 while the row of Mod Settings is on and the player is in no
 * room, local or online. MODE_NONE, a quest in a left-out range, stars no rank names, or no quest: the game's values,
 * bit for bit (a factor of 1 is never multiplied in).
 *
 * The game's functions and variables are named in blocks.py GAME_SYMBOLS; the quest manager's two fields this file
 * reads are the words difficulty_qm_fields, a version's own written by the rebase (MH4G keeps them elsewhere).
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with difficulty.ld).
 */

typedef unsigned int u32;
typedef signed int s32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef signed char s8;

#define MAGIC 0x4F444648            /* data.py MAGIC, "HFDO" */
#define MODE_HUNTERS 1              /* data.py MODE_*: MODE_NONE (0) and anything else leave the game's values */
#define MODE_SOLO_CHEAT 2
#define NO_OPTION 0xFF              /* data.py NO_OPTION: no row of Mod Settings */
#define NO_RANK 0xFF                /* data.py NO_RANK: stars the rules leave to the game */
#define RANKS 3                     /* data.py RANKS: 0 low, 1 high, 2 G */
#define HUNTERS 4                   /* data.py HUNTERS */
#define STARS 12                    /* data.py STARS */
#define OFF_RANGES 4                /* data.py OFF_RANGES */
#define EXCEPTIONS_MAX 4            /* data.py EXCEPTIONS_MAX */
#define EXCEPTION_SPECIES 2         /* data.py EXCEPTION_SPECIES */
#define CARAVAN_KINDS 4             /* data.py CARAVAN_KINDS_MAX */
#define NO_SPECIES 0xFFFF           /* data.py NO_SPECIES: an unused species of an entry */

#define EM 0xE28                    /* uEnemy: its em */
#define EM_SPECIES 0x1C0            /* em: the species, u8 (the quest files' monster id) */
#define EM_MAX_HEALTH 0x3EC         /* em: the maximum health, s32 */
#define EM_ATTACK 0x3FC             /* em: the attack multiplier, float */
#define QM_QUEST 0xAD50             /* the quest manager: the loaded quest's id, u32 (difficulty_qm_fields) */
#define QM_GUILD_LEVEL 0xE1F2       /* the quest manager: a Guild Quest's level, u8 (FUN_0069b504) */
#define HEADER_STARS 0x22           /* the quest's header: its stars (the game reads the low byte, signed) */
#define HEADER_MAP 0x24             /* the quest's header: its map, u8 */
#define GAME_PLAYERS 0x2D           /* the game control: the quest's player count, s8 (FUN_002b4e50) */
/* the game control's town kind (+0x2F8A) is read through the game's own lobby_stage (FUN_002b5ad8) */
#define ONLINE_LOCAL 1              /* online_mode(): a local room */
#define ONLINE_INTERNET 2           /* online_mode(): an online room */
#define PART_HEALTH_MAX 32767.0f    /* a region's stagger and special health are s16 */
#define ANGER_MAX 32767             /* the damage pass hands the anger an s16 */
struct difficulty_floor {           /* data.py: one entry of the floor table */
    u16 quest;
    u16 species;
    float factor;
};

struct difficulty_exception {       /* data.py: one entry of curated/difficulty.json's species_k */
    u16 species[EXCEPTION_SPECIES]; /* the quest files' ids (a monster's head and tail share one entry), NO_SPECIES: unused */
    u8 map;
    u8 unused[3];
    float k;                        /* the one-hunter health factor of those species on `map`, any rank */
};

struct difficulty_caravan {         /* data.py CARAVAN_FORMAT: the Caravan quests played from a Gathering Hall (rule 9) */
    u16 max_quest;                  /* a quest id from 1 to it is the Caravan's */
    u8 low_max_stars;               /* the Caravan's own split: stars up to it play as low rank, above as high */
    u8 kind_count;
    u8 kinds[CARAVAN_KINDS];        /* the game control's town kinds of the Gathering Hall */
    float factor;                   /* f of its large monsters: Heavenfall 1, Heavenfall Beta 2 */
};

struct difficulty_data {            /* the block difficulty_data (data.py pack_data) */
    u32 magic;
    u8 mode;                        /* MODE_* */
    u8 option;                      /* mod_options.py OPTION_IDS of the solo cheat's row, NO_OPTION: none */
    u8 exception_count;
    u8 floor_count;
    u8 guild_low_max;               /* a Guild Quest's level up to it: low rank; up to guild_high_max: high; above: G */
    u8 guild_high_max;
    u16 village_kinds;              /* bit k: town kind k is a village (a Caravan quest from it with two hunters or more is rule 9's) */
    u8 star_rank[STARS];            /* a quest's stars -> rank, NO_RANK: the game's values */
    u16 off_ranges[OFF_RANGES][2];  /* quest ids first..last that keep the game's values (first > last: unused) */
    float k[RANKS];                 /* one hunter's health factor of each rank */
    struct difficulty_exception exceptions[EXCEPTIONS_MAX];     /* exception_count of them */
    float health[RANKS][HUNTERS];   /* M(n) */
    float parts[RANKS][HUNTERS];    /* 1 + share x (M(n) - 1) */
    float damage[RANKS][HUNTERS];
    struct difficulty_caravan caravan;
    struct difficulty_floor floor[FLOOR_MAX];   /* sorted by quest and species, floor_count of them */
};

_Static_assert(sizeof(struct difficulty_data) == DATA_SIZE, "data.py DATA_SIZE");
_Static_assert(sizeof(struct difficulty_exception) == 12, "data.py EXCEPTION_FORMAT");
_Static_assert(__builtin_offsetof(struct difficulty_data, exception_count) == 6, "data.py OFF_EXCEPTION_COUNT");
_Static_assert(__builtin_offsetof(struct difficulty_data, guild_low_max) == 8, "data.py OFF_GUILD_LOW_MAX");
_Static_assert(__builtin_offsetof(struct difficulty_data, star_rank) == 12, "data.py OFF_STAR_RANK");
_Static_assert(__builtin_offsetof(struct difficulty_data, off_ranges) == 24, "data.py OFF_OFF_RANGES");
_Static_assert(__builtin_offsetof(struct difficulty_data, k) == 40, "data.py OFF_K");
_Static_assert(__builtin_offsetof(struct difficulty_data, exceptions) == 52, "data.py OFF_EXCEPTIONS");
_Static_assert(__builtin_offsetof(struct difficulty_data, health) == 100, "data.py OFF_HEALTH");
_Static_assert(__builtin_offsetof(struct difficulty_data, parts) == 148, "data.py OFF_PARTS");
_Static_assert(__builtin_offsetof(struct difficulty_data, damage) == 196, "data.py OFF_DAMAGE");
_Static_assert(__builtin_offsetof(struct difficulty_data, caravan) == 244, "data.py OFF_CARAVAN");
_Static_assert(sizeof(struct difficulty_caravan) == 12, "data.py CARAVAN_FORMAT");
_Static_assert(__builtin_offsetof(struct difficulty_data, floor) == 256, "data.py OFF_FLOOR");

struct difficulty_mark {            /* a monster whose health difficulty_health scaled */
    u32 em;                         /* its em, 0: the slot is free */
    u32 species;                    /* its species: the em of a monster that left may be reused by another */
    float factor;                   /* f, its one-hunter health factor */
};

struct difficulty_state {           /* the variable difficulty_state: the quest's snapshot */
    u32 quest;                      /* the quest id it was taken for */
    u8 taken;
    u8 active;                      /* the rules act in this quest */
    u8 rank;
    u8 hunters;                     /* n, 1..HUNTERS */
    u8 map;
    u8 next;                        /* the slot of the next new mark */
    u8 caravan;                     /* a Caravan quest played from a Gathering Hall (rule 9) */
    u8 unused;
    struct difficulty_mark marks[MARKS];
};

_Static_assert(sizeof(struct difficulty_state) == STATE_SIZE, "blocks.py DIFFICULTY_STATE_SIZE");

/* Where the quest manager keeps the quest's id and a Guild Quest's level: the update's offsets, which the patch notes
 * for a version that keeps them elsewhere (difficulty.py QM_FIELDS; MH4G: +0xAD4C and +0xD9EA) and the rebase writes */
enum { FIELD_QUEST, FIELD_GUILD_LEVEL, QM_FIELDS };
const volatile u32 difficulty_qm_fields[QM_FIELDS] = {QM_QUEST, QM_GUILD_LEVEL};

extern const struct difficulty_data difficulty_data;
extern struct difficulty_state difficulty_state;
extern u8 *game_control;                                /* the game control (its variable) */
extern u8 *quest_manager_4u;                            /* the quest manager (its variable) */
extern const u8 *quest_header(const u8 *qm);            /* FUN_0069dcc4: the loaded quest's header, 0 for none */
extern int quest_is_guild(const u8 *qm, u32 quest);     /* FUN_006a2664 */
extern int game_online(const u8 *game);                 /* FUN_002b5ac8: game + 0x5D */
extern u32 lobby_stage(const u8 *game);                 /* FUN_002b5ad8: the town's kind, game + 0x2F8A */
extern int online_mode(void);                           /* FUN_002b1040: 0 none, 1 a local room, 2 online */
extern int mod_option_value(int id);                    /* interface/mod_settings/mod_options.c */
extern int mod_option_count(int id);

/* The quest id loaded in `qm` */
static u32 quest_id(const u8 *qm)
{
    return *(const volatile u32 *)(qm + difficulty_qm_fields[FIELD_QUEST]);
}

/* The player is in a multiplayer room, local or online */
static int in_room(void)
{
    int mode;

    if (!game_control || !game_online(game_control))
        return 0;
    mode = online_mode();
    return mode == ONLINE_LOCAL || mode == ONLINE_INTERNET;
}

/* The solo cheat's row is on */
static int cheat_on(void)
{
    int id = difficulty_data.option;

    return id != NO_OPTION && mod_option_count(id) != 0 && mod_option_value(id) != 0;
}

/* The hunters of the quest: its player count while networked (1..HUNTERS), else one */
static u32 hunters(void)
{
    s32 n;

    if (!game_control || !game_online(game_control))
        return 1;
    n = *(volatile s8 *)(game_control + GAME_PLAYERS);
    return n < 1 ? 1 : n > HUNTERS ? HUNTERS : (u32)n;
}

/* The quest `quest` is a Caravan quest and the hunter departs from a Gathering Hall (rule 9) */
static int caravan_from_hall(u32 quest)
{
    const struct difficulty_caravan *rule = &difficulty_data.caravan;
    u32 kind, i;

    if (quest == 0 || quest > rule->max_quest || !game_control)
        return 0;
    kind = lobby_stage(game_control) & 0xFF;
    for (i = 0; i < rule->kind_count && i < CARAVAN_KINDS; i++)
        if (rule->kinds[i] == kind)
            return 1;
    /* a village's counter posts a Caravan quest to the room (caravan_hall.c): played as a group (the quest's player
       count above one, as M(n) counts) it is the Hall's; with the room up a hunter alone keeps the game's values */
    return kind < 16 && (difficulty_data.village_kinds >> kind & 1) && hunters() > 1;
}

/* The rank of the quest `quest` of `qm` (NO_RANK: the game's values); `map` gets its map */
static u32 quest_rank(const u8 *qm, u32 quest, u32 *map)
{
    const struct difficulty_data *data = &difficulty_data;
    const u8 *header = quest_header(qm);
    u32 i, level;
    s32 stars;

    *map = header ? header[HEADER_MAP] : 0xFF;
    for (i = 0; i < OFF_RANGES; i++)
        if (data->off_ranges[i][0] <= quest && quest <= data->off_ranges[i][1])
            return NO_RANK;
    if (quest_is_guild(qm, quest)) {
        level = qm[difficulty_qm_fields[FIELD_GUILD_LEVEL]];
        return level <= data->guild_low_max ? 0 : level <= data->guild_high_max ? 1 : 2;
    }
    if (!header)
        return NO_RANK;
    stars = *(const s8 *)(header + HEADER_STARS);
    return stars < 0 || stars >= STARS ? NO_RANK : data->star_rank[stars];
}

/* The snapshot of the quest loaded in `qm` */
static void take(const u8 *qm)
{
    const struct difficulty_data *data = &difficulty_data;
    struct difficulty_state *state = &difficulty_state;
    u32 rank = NO_RANK, map = 0xFF, n = 1, active = 0, caravan = 0, i;
    const u8 *header;

    state->quest = qm ? quest_id(qm) : 0;
    if (qm && data->magic == MAGIC && (data->mode == MODE_HUNTERS || data->mode == MODE_SOLO_CHEAT)) {
        header = quest_header(qm);
        if (header && caravan_from_hall(state->quest)) {
            /* rule 9: whatever the row and the room, the Caravan's own rank split, Heavenfall's n, Beta's 1 */
            rank = *(const s8 *)(header + HEADER_STARS) <= (s32)data->caravan.low_max_stars ? 0 : 1;
            map = header[HEADER_MAP];
            n = data->mode == MODE_HUNTERS ? hunters() : 1;
            active = caravan = 1;
        } else
            rank = quest_rank(qm, state->quest, &map);
        if (!caravan && rank < RANKS) {
            if (data->mode == MODE_HUNTERS) {
                n = hunters();
                active = 1;
            } else
                active = cheat_on() && !in_room();
        }
    }
    state->active = (u8)active;
    state->rank = (u8)(rank < RANKS ? rank : 0);
    state->hunters = (u8)n;
    state->caravan = (u8)caravan;
    state->map = (u8)map;
    state->next = 0;
    for (i = 0; i < MARKS; i++)
        state->marks[i].em = 0;
    state->taken = 1;
}

/* The snapshot of the quest in play (taken now if its setup did not take it) */
static const struct difficulty_state *current(void)
{
    const u8 *qm = quest_manager_4u;

    if (qm && (!difficulty_state.taken || difficulty_state.quest != quest_id(qm)))
        take(qm);
    return &difficulty_state;
}

/* quest_hook: the quest scene's setup of `qm`, after the quest's player count is set */
void difficulty_quest_start(const u8 *qm)
{
    take(qm);
}

/* The one-hunter health factor f of a monster of `species` in the quest `state` holds: the floor table's for (quest,
 * species), else the exception listing the species for the quest's map (Gogmazios; Dalamadur's head and tail, which
 * share one health pool, are one entry), else k of the rank */
static float one_hunter_factor(const struct difficulty_state *state, u32 species)
{
    const struct difficulty_data *data = &difficulty_data;
    u32 i, j;

    if (state->caravan)
        return data->caravan.factor;
    for (i = 0; i < data->floor_count && i < FLOOR_MAX; i++)
        if (data->floor[i].quest == state->quest && data->floor[i].species == species)
            return data->floor[i].factor;
    for (i = 0; i < data->exception_count && i < EXCEPTIONS_MAX; i++)
        if (data->exceptions[i].map == state->map)
            for (j = 0; j < EXCEPTION_SPECIES; j++)
                if (data->exceptions[i].species[j] == species && species != NO_SPECIES)
                    return data->exceptions[i].k;
    return data->k[state->rank];
}

/* Remember that the health of the monster `em` was scaled by f (a new mark, or the same monster's again) */
static void mark(struct difficulty_state *state, const u8 *em, float f)
{
    struct difficulty_mark *slot = 0;
    u32 i;

    for (i = 0; i < MARKS && !slot; i++)
        if (state->marks[i].em == (u32)em)
            slot = &state->marks[i];
    if (!slot) {
        slot = &state->marks[state->next % MARKS];
        state->next = (u8)((state->next + 1) % MARKS);
    }
    slot->em = (u32)em;
    slot->species = em[EM_SPECIES];
    slot->factor = f;
}

/* f of `monster`, 0 when its health was not scaled (a small monster, a quest the rules leave out, no health yet) */
static float marked_factor(const struct difficulty_state *state, const u8 *monster)
{
    const u8 *em = monster ? *(const u8 **)(monster + EM) : 0;
    u32 i;

    if (!state->active || !em)
        return 0;
    for (i = 0; i < MARKS; i++)
        if (state->marks[i].em == (u32)em && state->marks[i].species == em[EM_SPECIES])
            return state->marks[i].factor;
    return 0;
}

/* health_hook: FUN_00934060 has set the large monster `monster`'s maximum health */
void difficulty_health(u8 *monster)
{
    struct difficulty_state *state = (struct difficulty_state *)current();
    u8 *em = monster ? *(u8 **)(monster + EM) : 0;
    volatile s32 *health;
    float f, by;

    if (!state->active || !em)
        return;
    health = (volatile s32 *)(em + EM_MAX_HEALTH);
    if (*health <= 0)
        return;
    f = one_hunter_factor(state, em[EM_SPECIES]);
    by = f * difficulty_data.health[state->rank][state->hunters - 1];
    if (by != 1.0f)
        *health = (s32)((float)*health * by);
    mark(state, em, f);
}

/* The shared exit of FUN_00922d1c (rage_exit.s): `monster`'s attack multiplier is rebuilt */
void difficulty_attack(u8 *monster)
{
    const struct difficulty_state *state = current();
    u8 *em = monster ? *(u8 **)(monster + EM) : 0;
    volatile float *attack;
    float by;

    if (!state->active || state->caravan || !em)
        return;
    by = difficulty_data.damage[state->rank][state->hunters - 1];
    if (by == 1.0f)
        return;
    attack = (volatile float *)(em + EM_ATTACK);
    *attack = *attack * by;
}

/* The parts' hooks: `value` x `parts` as the game multiplies them (a region's etd stagger or special health x the stat
 * record's parts; the scripted part damage's amount x parts; the all-parts health x parts), x f x the rank's and
 * hunters' parts factor for `monster` when its health was scaled (see difficulty_health), at most 32767 (the s16 they
 * are kept in); else, and with a factor of exactly 1, the game's own product bit for bit */
float difficulty_part_health(float value, float parts, u8 *monster)
{
    const struct difficulty_state *state = current();
    float f = marked_factor(state, monster), by, health;

    if (f == 0)
        return value * parts;
    by = f * difficulty_data.parts[state->rank][state->hunters - 1];
    if (by == 1.0f)
        return value * parts;
    health = value * parts * by;
    return health > PART_HEALTH_MAX ? PART_HEALTH_MAX : health;
}

/* anger_hook: FUN_00920104 has summed the damage `amount` this frame took off `monster`, and hands it to the anger
 * (FUN_00933b30) and the second rage's points (FUN_0093674c): the amount divided by f x M(n), rounded to the nearest
 * whole number and at most 32767, so that a monster whose health was scaled enrages at the game's own shares of its
 * health. The rest of the anger (the command tables, the reactions, a species' own code) never comes through here. */
s32 difficulty_anger(u8 *monster, s32 amount)
{
    const struct difficulty_state *state = current();
    float f = marked_factor(state, monster), by, points;

    if (f == 0 || amount <= 0)
        return amount;
    by = f * difficulty_data.health[state->rank][state->hunters - 1];
    if (by == 1.0f)
        return amount;
    points = (float)amount / by + 0.5f;
    return points > (float)ANGER_MAX ? ANGER_MAX : (s32)points;
}
