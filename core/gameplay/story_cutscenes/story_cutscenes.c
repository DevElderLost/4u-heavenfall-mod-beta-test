/* Village story cutscenes played together online: the game's glue around the state machine (story_machine.c) and the
message 0x4E
 * (story_message.c).
 *
 * In a Caravan quest of a session whose every member announced the bit CARAVAN_NET_STORY (caravan_net.h), every
 * console queues the quest's story cutscenes at the load, tells the others whether its save has seen each (SEEN), keeps
 * a cutscene's monster hidden until a member who has not seen it reaches its area, then moves every member there (once
 * the game would let his hunter leave the area), holds the loaded cutscene until every member is ready and plays it on
 * every console at once. Otherwise the game's own behaviour (the notices tell the members when a member's game lacks
 * the feature). Alone or in a group, a story cutscene can be skipped while the START row skip_monster_intro is on (it
 * reads on while Seamless Co-op is on: mod_options.c); a member who watches it apart from the others skips it alone.
 *
 * The quest's end while a story cutscene of the group's is loaded or shows here: the hold lets it go, the event ends at
 * once (the game's skip flag at state 5) under a black picture, and its seen record is made only if it had begun to show.
 * Quest 1002's type 0x3E cutscene: once it played or was dropped here, the script's bit 1 is cleared whenever the
 * script sets it again (its state 0x12 waits for the clear that cutscene's end makes).
 *
 * The game functions it changes (story_cutscenes.py; canonical addresses, the version maps carry them):
 *   0x19D2E4  FUN_0019d208's `bl FUN_001a0740` (the Hall's intros; 0: the quest's own switch runs) -> story_queue_begin
 *   0x1A0274  FUN_001a01b8's tail `b FUN_00c1c278` (the Caravan's seen test)        -> story_seen_tail
 *   0x6AA304  FUN_006aa2d0's `bl FUN_0019d208` (the quest's cutscenes queued, load state 2) -> story_queue_end
 *   0x68B2B8  FUN_0068b29c's `blne FUN_0068aa90` (the staging, the load's)            -> story_stage
 *   0x68F9E4  FUN_0068f8xx's `blne FUN_0068aa90` (the staging, sEnemy's frame)        -> story_stage
 *   0x1A0318  FUN_001a02f4's `bl FUN_001a2a5c` (a queued slot's start test)           -> story_gate
 *   0x19E404  FUN_0019dfb8's `bl FUN_00af9ab0` (a hunter actor, state 2)               -> story_actor_hook
 *   0x1A1BB4  FUN_001a1b04's `bl FUN_00af9ab0` (hunter 0's weapon)                     -> story_actor_hook
 *   0x19E9D0  FUN_0019dfb8's `bl FUN_0030978c` (state 3: the sounds loaded)            -> story_hold_hook
 *   0x19EB78  FUN_0019dfb8's `bl FUN_001a0354` (a cutscene's end)                      -> story_end
 *   0x65C1DC, 0x65CE9C  aQuest's `bl FUN_0019dfb8` (the event player's frame)         -> story_frame
 *   0x94D2D0  FUN_0094d26c's `bl FUN_001a1ff8` (a monster keeps still while an event plays) -> story_still_hook
 *   0x2B33D4  FUN_002b3304's `bl FUN_006c276c` (the entry a hunter arrives at)         -> story_entry
 *   0xB3C920  FUN_00b3c8e4's `bl FUN_00b08230` (a hunter drawn: his area watched)     -> story_draw_hook
 *   0x2497F0  FUN_002497d4's branch for the types 0x18 and up (caravan_net's hook)    -> story_receive_hook
 * The block is resident: the receiver is on the network's path, the rest runs in a quest.
 *
 * Fix mode: nothing is saved and no id changes (the seen record is the game's), so a repaired game has nothing of this
 * to repair.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with story_cutscenes.ld, with the units
 * story_machine.c, story_message.c and story_cutscenes_stub.s).
 */

#include "story_cutscenes.h"
#include "story_machine.h"
#include "story_message.h"
#include "../caravan_hall/caravan_net.h"
#include "../../game/executable/save_layout.h"

#define GAME __attribute__((long_call))

typedef short s16;

#define NO_OPTION 0xFF              /* story_cutscenes_data.skip_option: the build has no START row */
#define INBOX 16                    /* notes heard, taken at the next frame (a power of two) */
#define GROUP_NONE 0                /* group_state: offline, a Gallery replay, or not 2 to 4 quest players */
#define GROUP_READY 1               /* every other member announced CARAVAN_NET_STORY */
#define GROUP_LACKING 2             /* a member's game did not: each console plays the cutscenes as the game does */

/* sGameControl gm (game_control) */
#define GM_MODE 0x2B
#define MODE_QUEST 1
#define GM_COUNT 0x2D               /* quest players */
#define GM_HOST 0x2E                /* the host's quest player */
#define GM_OWN 0x2F                 /* ours */
#define GM_CARD 0xA4                /* which own Guild Card is the hunter's */
#define CARD_SIZE 0x1200
#define GM_AREA 0xC90               /* u32: the current area */
#define GM_PREVIOUS 0xC98           /* u32: the previous area */
#define GM_DOOR 0xC9C               /* u8: the door (exit) of the last change */
#define GM_CHANGE 0xCC0             /* u32: an area change's bits */
#define CHANGE_REQUEST 0x1u
#define CHANGE_ELSEWHERE 0x6u       /* to the camp, to the start points */
#define GM_REPLAY 0xD72             /* the Gallery's replay */
#define GM_PLAYERS 0x2E10           /* + p * 0xC: quest player p's session slot (u32) */
#define PLAYER_STRIDE 0xC
/* gm + story_cutscenes_data.applying (the update's 0x2F7C, MH4G's 0x2ED8): an area change is being applied */

/* The event player ev (event_control) */
#define EV_STATE 0x11               /* 0-6; 3 the hold, 4-5 playing */
#define STATE_HOLD 3
#define STATE_SHOWN 4
#define STATE_LAST 5
#define EV_SKIP_ALLOWED 0x16
#define EV_SKIPPING 0x17            /* the skip runs: at state 5 the event ends at the next frame (state 4 clears it) */
#define EV_SKIP_PRESSED 0x18
#define EV_PLAYING 0x20
#define EV_SLOT 0x22                /* the slot playing (0xFF none) */
#define EV_SLOTS 0x24               /* 4 x {u8 queued, u8, pad, descriptor} */
#define SLOT_SIZE 8
#define SLOT_DESCRIPTOR 4
#define EV_SCRIPT 0xA6              /* the quest script's gate bits */
#define DESC_AREA 0                 /* a descriptor: {u8 area, u8 type, u16 event, actors} */
#define DESC_TYPE 1
#define DESC_EVENT 2
#define DESC_ACTORS 4
#define ACTOR_SIZE 8                /* {s16 kind, s16 id, u32 resource}; kind 0 ends the list */
#define ACTOR_HUNTER 1
#define ACTORS_ROOM 8               /* ev + 0xAC holds 8 */
#define TYPE_SCRIPT_A 0x3B          /* its start needs the script's bit 0 */
#define TYPE_SCRIPT_B 0x3E          /* ... bit 1, which its end clears (quest 1002's script waits for that) */
#define SCRIPT_B 2
#define CONDITION_CUTSCENE 5        /* FUN_006ac148's kind: a cutscene type met (the small monsters' switch) */

/* The session S (session_control) */
#define S_OWN_SLOT 0x87B8           /* u32 */
#define S_MEMBER 0x208              /* a member's record, from slot 0: */
#define S_INFO 0x87F0               /* its info, */
#define INFO_ID 0x187               /* whose hunter id (8 bytes) is here, */
#define S_PRESENT 0x89F2            /* present, */
#define S_VALID 0x89F3              /* its info valid */
/* S + story_cutscenes_data.votes (the update's 0xAFA1, MH4G's 0xAA21) + kind * 4 + quest player: the type 0x13 flags */
#define VOTE_SKIP 2

/* sEnemy (monster_data_manager) */
#define SE_STAGED 0x137A            /* the staging ran (counted up after its call) */
#define SE_STAGE_ENTRY 0x137C       /* the event slot entry the staging stages */
#define UNITS 32
#define UNIT_EM 0xE28
#define EM_DRIVEN 0x1D9             /* this console drives it */
#define EM_STANDBY 0x1DD            /* not hittable, no icon, no lock-on, no driver takeover */
#define EM_HOLD 0x79B8              /* held by the event (frozen, drawn only as an actor) */
#define EM_HOLD_SLOT 0x79B9         /* 0xFF released */
#define UNIT_SCALE 0x60             /* the unit's scale triple (x, y, z): FUN_0091160c's mEmScale x mEmChgScale, written */
#define UNIT_SCALE_SIZE 12          /* by every normal frame of the monster (FUN_0094cee0); the event's actor positions */
#define FLOAT_ONE 0x3F800000        /* are authored for the creation's 1.0 */
#define FULL_STATE 2                /* FUN_00917e84(unit, 2, 1): the driver's full state, reliable */

/* Hunters (player_manager's) */
#define HUNTERS 4
#define HUNTER_STATUS 0xE30
#define STATUS_PLAYER 0x33          /* its quest player */
#define STATUS_HP 0x34C             /* s16 */
#define STATUS_GROUP 0x371          /* the action group: 8 fainted (the cart) */
#define GROUP_CART 8
#define HUNTER_DRAW 0xD2C           /* drawn this frame */
#define EXIT_RESET 1                /* FUN_00af7ef8(sPlayer, 1): what an area exit does first */
#define EXIT_ACTION 8               /* FUN_00b6d478(hunter, 8) */

/* The main object (game_main) */
#define MAIN_FRAME_TIME 0x5C        /* the frame's time: a float in 60ths of a second (2.0 at 30 frames a second, 1.0 at
                                       60; the frame-rate row of Mod Settings changes it) */
#define FRAME_TIME_30 2.0f          /* without the main object: a frame at 30 a second */
#define FRAME_TIME_MOST 255.0f      /* one frame counts at most this much (a u8 of the inputs) */

struct story_data {                 /* the block story_cutscenes_data (story_cutscenes.py DATA_SIZE) */
    u8 skip_option;                 /* the START row's number (skip_monster_intro); NO_OPTION: none */
    u8 pad;
    u16 stage_limit;                /* 60ths of a second the staging waits for every member's SEEN */
    u16 safety_limit;               /* 60ths of a second the gathering waits for a member's READY */
    u16 pad2;
    u32 applying;                   /* gm's byte: an area change is being applied (the version's own offset) */
    u32 votes;                      /* S's type 0x13 flags (the version's own offset) */
};
_Static_assert(sizeof(struct story_data) == 16, "story_cutscenes.py DATA_SIZE");

struct story_state {                /* the variable story_cutscenes_state */
    struct story_view view;         /* first: the notices read it (story_cutscenes.h) */
    u8 queueing;                    /* the load's queue runs: the seen test answers "not seen" */
    u8 pending;                     /* the quest's own switch runs (FUN_001a0740 queued no Hall intro) */
    u8 mask;                        /* the slots the switch queued at this quest's load: the story cutscenes */
    u8 before;                      /* the slots queued before the switch (the map's intros) */
    u8 moving;                      /* our area request toward E is made: its entry is the finder's */
    u8 hidden_slot;                 /* the slot whose staged monsters are hidden (STORY_NONE: none) */
    u8 actors;                      /* a bit per sPlayer hunter: an actor of the cutscene playing */
    u8 held;                        /* the slot + 1 whose hold cleared the skip vote */
    u8 in_head, in_tail;            /* the inbox's ring */
    u8 cut;                         /* the slot + 1 of a story cutscene the quest's end cuts short */
    u8 watched;                     /* that cutscene had begun to show: its end records it as the game does */
    u8 script;                      /* SCRIPT_B: the type 0x3E cutscene played or was dropped here */
    u8 group;                       /* GROUP_*: the session at this quest's load */
    u8 apart;                       /* the view's apart of the last load that set it (1 to 255, then 1 again) */
    u8 carry;                       /* the game's time not yet counted, in 256ths of a 60th of a second */
    u32 quest;                    /* the quest of `mask` */
    u32 hidden;                     /* a bit per sEnemy unit: hidden here (standby set) */
    u32 before_desc[STORY_SLOTS];   /* the descriptors of `before` */
    struct story_note inbox[INBOX];
    struct story_machine machine;
};
_Static_assert(sizeof(struct story_state) == 796, "blocks.py STORY_CUTSCENES_STATE_SIZE");
_Static_assert(__builtin_offsetof(struct story_state, pending) == 25 && __builtin_offsetof(struct story_state, mask) == 26,
               "core/diagnostics/story_unseen.c STATE_PENDING, STATE_MASK");

extern const struct story_data story_cutscenes_data;
extern struct story_state story_cutscenes_state;

/* The game's (blocks.py GAME_SYMBOLS) */
extern u8 *game_control;
extern u8 *event_control;
extern u8 *session_control;
extern u8 *quest_manager_4u;
extern u8 *player_manager;
extern u8 *monster_data_manager;
extern u8 *game_main;               /* the main object: + MAIN_FRAME_TIME the frame's time */
extern u32 save_control;
GAME u32 story_flag(u32 save, u32 flag);                                             /* FUN_00c1c278 */
GAME u32 event_seen(u8 *ev, u32 event);                                              /* FUN_001a01b8 */
GAME u32 event_intro_queue(u8 *ev, u32 quest);                                       /* FUN_001a0740 */
GAME void event_queue(u8 *ev);                                                       /* FUN_0019d208 */
GAME int event_start_test(u8 *ev, u8 *entry);                                        /* FUN_001a2a5c */
GAME void event_start(u8 *ev);                                                       /* FUN_001a02f4 */
GAME void event_frame(u8 *ev);                                                       /* FUN_0019dfb8 */
GAME void event_end(u8 *ev);                                                         /* FUN_001a0354 */
GAME u32 event_playing(u8 *ev);                                                      /* FUN_001a1ff8 */
GAME u32 event_active(u8 *ev);                                                       /* FUN_0019fbf0 */
GAME u32 sound_event_ready(u8 *sound);                                               /* FUN_0030978c */
GAME void enemy_stage(u8 *enemies);                                                  /* FUN_0068aa90 */
GAME u8 *enemy_get(u8 *enemies, u32 index);                                          /* FUN_0068fbd0 */
GAME u32 enemy_is_live(u8 *unit);                                                    /* FUN_009124f0 */
GAME void enemy_net_send(u8 *unit, u32 kind, u32 reliable);                          /* FUN_00917e84 */
GAME void quest_condition(u8 *quest, u32 kind, u32 zero, u32 value);                 /* FUN_006ac148 */
GAME u32 quest_result_is(u8 *quest, u32 kind);                                       /* FUN_006b4014 */
GAME u32 game_online(u8 *game);                                                      /* FUN_002b5ac8 */
GAME u32 player_connected(u8 *session, u32 player);                                  /* FUN_00240834 */
GAME u8 *player_get(u8 *players, u32 index);                                         /* FUN_00af9ab0 */
GAME u8 *local_hunter(u8 *players);                                                  /* FUN_00af79a4 */
GAME u32 hunter_alive(u8 *hunter);                                                   /* FUN_00b3b344 */
GAME u32 use_ready(u8 *hunter);                                                      /* FUN_00b08f94 */
GAME u32 hunter_area_watched(u8 *hunter);                                         /* FUN_00b08230 */
GAME void hunter_exit_reset(u8 *players, u32 how);                                   /* FUN_00af7ef8 */
GAME void hunter_exit_stop(u8 *hunter);                                              /* FUN_00b6d468 */
GAME void hunter_exit_clear(u8 *hunter);                                             /* FUN_00b24204 */
GAME void hunter_exit_action(u8 *hunter, u32 action);                                /* FUN_00b6d478 */
GAME u32 load_held(u8 *game);                                                        /* FUN_002af7ec */
GAME void area_request(u8 *game, u32 area, u32 door);                                /* FUN_002b16ac */
GAME u32 area_entry(void *stage, u32 area, u32 zero, u32 from, void *position, void *angle, u32 door);
                                                                                     /* FUN_006c276c */
GAME void session_send_all(u8 *session, const u8 *buffer, u32 size);                 /* FUN_00248a30 */
/* interface/mod_settings/mod_options.c: only with the row, whose build has it */
extern int mod_option_value(int id);
extern int mod_option_count(int id);

static u32 bit(u32 n)
{
    return n < 32 ? 1u << n : 0;
}

static struct story_machine *machine(void)
{
    return &story_cutscenes_state.machine;
}

static int in_quest(const u8 *gm)
{
    return gm != 0 && gm[GM_MODE] == MODE_QUEST;
}

/* The machine runs (in a quest) */
static int on(void)
{
    return machine()->phase != STORY_OFF && in_quest(game_control);
}

static u8 *entry_of(u8 *ev, u32 k)
{
    return ev + EV_SLOTS + k * SLOT_SIZE;
}

static u8 *descriptor(u8 *ev, u32 k)
{
    return *(u8 **)(entry_of(ev, k) + SLOT_DESCRIPTOR);
}

static u32 slot_of(u8 *ev, const u8 *entry)
{
    for (u32 k = 0; ev != 0 && k < STORY_SLOTS; k++)
        if (entry == entry_of(ev, k))
            return k;
    return STORY_NONE;
}

static u32 queued(u8 *ev)
{
    u32 bits = 0;

    for (u32 k = 0; k < STORY_SLOTS; k++)
        if (entry_of(ev, k)[0] && descriptor(ev, k) != 0)
            bits |= bit(k);
    return bits;
}

/* A story slot of this quest whose cutscene the machine handles */
static int story_slot(u32 k)
{
    return k < STORY_SLOTS && (story_cutscenes_state.mask & bit(k));
}

/* START skips a story cutscene: the START row on (mod_options.c reads it on while Seamless Co-op is on, which takes
   the row off the page) */
static int skip_on(void)
{
    u32 id = story_cutscenes_data.skip_option;

    return id != NO_OPTION && mod_option_count((int)id) != 0 && mod_option_value((int)id) != 0;
}

static void clear_votes(void)
{
    u8 *session = session_control;

    for (u32 i = 0; session != 0 && i < STORY_PLAYERS; i++)
        session[story_cutscenes_data.votes + VOTE_SKIP * 4 + i] = 0;
}

/* ----- the session --------------------------------------------------------------------------------------------- */

static u32 player_slot(const u8 *gm, u32 p)
{
    return *(const u32 *)(gm + GM_PLAYERS + p * PLAYER_STRIDE);
}

/* Online, no Gallery replay, 2 to 4 quest players: GROUP_READY when each other's console announced CARAVAN_NET_STORY,
   else GROUP_LACKING; GROUP_NONE otherwise */
static u32 group_state(void)
{
    u8 *gm = game_control;
    u32 count, own;

    if (gm == 0 || session_control == 0 || !game_online(gm) || gm[GM_REPLAY])
        return GROUP_NONE;
    count = gm[GM_COUNT];
    own = gm[GM_OWN];
    if (count < 2 || count > STORY_PLAYERS || own >= count)
        return GROUP_NONE;
    for (u32 p = 0; p < count; p++)
        if (p != own && !caravan_net_has(player_slot(gm, p), CARAVAN_NET_STORY))
            return GROUP_LACKING;
    return GROUP_READY;
}

static void read_session(struct story_session *s, const u8 *gm, const u8 *session)
{
    s->own_slot = *(const u32 *)(session + S_OWN_SLOT);
    s->count = gm[GM_COUNT];
    for (u32 p = 0; p < STORY_PLAYERS; p++)
        s->player_slot[p] = p < s->count ? player_slot(gm, p) : STORY_NONE;
    for (u32 k = 0; k < STORY_MEMBERS; k++) {
        const u8 *member = session + k * S_MEMBER;

        s->here[k] = member[S_PRESENT] && member[S_VALID];
        for (u32 i = 0; i < STORY_ID_SIZE; i++)
            s->id[k][i] = member[S_INFO + INFO_ID + i];
    }
}

/* 0x2497F0 (through story_receive_hook): a message 0x4E from `station` (the session slot it came from), checked and
   kept for the next frame; only in a quest, from a member of it */
void story_receive(u8 *session, const u8 *buffer, u32 size, u32 station)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_session s;
    struct story_note n;
    const u8 *gm = game_control;
    u32 next;

    if (!in_quest(gm) || session == 0)
        return;
    read_session(&s, gm, session);
    s.station = station;
    if (!story_decode(&n, buffer, size, &s))
        return;
    next = (st->in_head + 1u) & (INBOX - 1);
    if (next == st->in_tail)        /* full (more than INBOX in one frame, or a load's): the oldest makes room */
        st->in_tail = (u8)((st->in_tail + 1u) & (INBOX - 1));
    st->inbox[st->in_head & (INBOX - 1)] = n;
    st->in_head = (u8)next;
}

/* Our notes out to every member */
static void flush(void)
{
    struct story_machine *m = machine();
    u8 *gm = game_control, *session = session_control;
    u32 message[STORY_MSG_SIZE / 4];
    const u8 *id;

    if (m->outs == 0)
        return;
    if (gm != 0 && session != 0 && save_control != 0) {
        id = (const u8 *)(save_control + gm[GM_CARD] * CARD_SIZE + SAVE_OWN_IDS);
        for (u32 i = 0; i < m->outs && i < STORY_OUTBOX; i++) {
            story_encode((u8 *)message, &m->out[i], *(const u32 *)(session + S_OWN_SLOT), id);
            session_send_all(session, (const u8 *)message, STORY_MSG_SIZE);
        }
    }
    m->outs = 0;
}

/* ----- the monsters ------------------------------------------------------------------------------------------- */

static u8 *em_of(u8 *enemies, u32 i)
{
    u8 *unit = enemies ? enemy_get(enemies, i) : 0;

    return unit != 0 && enemy_is_live(unit) ? *(u8 **)(unit + UNIT_EM) : 0;
}

static u32 held_units(u8 *enemies)
{
    u32 bits = 0;
    u8 *em;

    for (u32 i = 0; i < UNITS; i++)
        if ((em = em_of(enemies, i)) != 0 && em[EM_HOLD] == 1)
            bits |= bit(i);
    return bits;
}

/* The game stages at sEnemy's first frame, before any normal frame of a monster, so its unit's scale is still the
   creation's 1.0 and the event's actor positions land in the camera. Our staging waits for the host's decision, so a
   console's monster may already have had a normal frame (the Seltas: mEmScale 0.4 puts it at 0.4 of every position,
   out of the picture). Put the triple back to 1.0 as the held monster is staged; the normal frame sets it again at
   the release. */
static void unit_scale_one(u8 *unit)
{
    for (u32 o = 0; o < UNIT_SCALE_SIZE; o += 4)
        *(u32 *)(unit + UNIT_SCALE + o) = FLOAT_ONE;
}

/* The game's staging of slot `k`; the monsters it holds also get the standby, hidden until START */
static void stage_hidden(u8 *enemies, u32 k)
{
    struct story_state *st = &story_cutscenes_state;
    u32 before = held_units(enemies), now;
    u8 *em;

    enemy_stage(enemies);
    now = held_units(enemies) & ~before;
    for (u32 i = 0; i < UNITS; i++)
        if ((now & bit(i)) && (em = em_of(enemies, i)) != 0) {
            em[EM_STANDBY] = 1;
            unit_scale_one(enemy_get(enemies, i));
        }
    st->hidden |= now;
    st->hidden_slot = (u8)k;
}

/* The full state of each hidden monster this console drives, to every member */
static void send_hidden(void)
{
    u8 *enemies = monster_data_manager, *unit;

    for (u32 i = 0; enemies != 0 && i < UNITS; i++)
        if ((story_cutscenes_state.hidden & bit(i)) && (unit = enemy_get(enemies, i)) != 0 && enemy_is_live(unit) &&
                (*(u8 **)(unit + UNIT_EM))[EM_DRIVEN])
            enemy_net_send(unit, FULL_STATE, 1);
}

/* START: the hidden monsters shown (the event's hold stays: the cutscene's end releases it) */
static void release_hidden(void)
{
    u8 *enemies = monster_data_manager, *em;

    for (u32 i = 0; i < UNITS; i++)
        if ((story_cutscenes_state.hidden & bit(i)) && (em = em_of(enemies, i)) != 0)
            em[EM_STANDBY] = 0;
}

/* Once a frame, before the view: as the gathering starts and as the cutscene starts (the view still holds the last
   frame's phase), the full state of each hidden monster this console drives, so every member's copy stands in E when
   it shows. FUN_00912d80 keeps an event's actor drawn only while its area em + 0x14C is the console's (B478: a member's
   copy left in another area was missing from his cutscene) */
static void share_hidden(void)
{
    u32 phase = machine()->phase;

    if ((phase == STORY_GATHER || phase == STORY_PLAY) && story_cutscenes_state.view.phase != phase)
        send_hidden();
}

/* A cutscene dropped once its monsters were staged: shown and let go */
static void free_hidden(void)
{
    struct story_state *st = &story_cutscenes_state;
    u8 *enemies = monster_data_manager, *em;

    for (u32 i = 0; i < UNITS; i++)
        if ((st->hidden & bit(i)) && (em = em_of(enemies, i)) != 0) {
            em[EM_STANDBY] = 0;
            em[EM_HOLD] = 0;
            em[EM_HOLD_SLOT] = 0xFF;
        }
    send_hidden();
    st->hidden = 0;
    st->hidden_slot = STORY_NONE;
}

/* What the machine asks for, then our notes out */
static void service(void)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_machine *m = machine();
    u8 *ev = event_control, *enemies = monster_data_manager;

    for (u32 k = 0; k < STORY_SLOTS; k++) {
        if ((m->do_drop & bit(k)) && ev != 0) {
            entry_of(ev, k)[0] = 0;
            entry_of(ev, k)[1] = 0;
            if (m->slot[k].type == TYPE_SCRIPT_B)
                st->script |= SCRIPT_B;
        }
        if ((m->do_advance & bit(k)) && quest_manager_4u != 0)
            quest_condition(quest_manager_4u, CONDITION_CUTSCENE, 0, m->slot[k].type);
    }
    if (st->hidden_slot < STORY_SLOTS && (m->do_free & bit(st->hidden_slot)))
        free_hidden();
    if (m->do_release) {
        release_hidden();
        clear_votes();
    }
    if (m->do_stage && enemies != 0)
        enemies[SE_STAGED] = 0;     /* sEnemy's frame stages it again, through story_stage */
    m->do_drop = m->do_advance = m->do_free = m->do_release = m->do_stage = 0;
    flush();
}

/* The notes heard since the last frame */
static void drain(void)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_note n;

    while (st->in_tail != st->in_head) {
        n = st->inbox[st->in_tail & (INBOX - 1)];
        st->in_tail = (u8)((st->in_tail + 1u) & (INBOX - 1));
        story_hear(machine(), &n);
    }
    service();
}

/* ----- the load ------------------------------------------------------------------------------------------------ */

/* 0x19D2E4: the Hall's intros queued (FUN_001a0740); when none, the quest's own switch runs next */
u32 story_queue_begin(u8 *ev, u32 quest)
{
    struct story_state *st = &story_cutscenes_state;
    u32 queued_intro = event_intro_queue(ev, quest);

    story_reset(machine(), quest);     /* the SEEN of members who began first stay */
    st->before = (u8)queued(ev);
    for (u32 k = 0; k < STORY_SLOTS; k++)
        st->before_desc[k] = (u32)descriptor(ev, k);
    st->quest = quest;
    st->pending = queued_intro == 0;
    st->group = (u8)group_state();
    st->queueing = queued_intro == 0 && st->group == GROUP_READY;
    st->cut = st->watched = st->script = 0;
    st->view.apart = st->view.cover = 0;
    return queued_intro;
}

/* 0x6AA304: the quest's cutscenes queued (FUN_0019d208); its story slots noted, the machine begun */
void story_queue_end(u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_slot slot[STORY_SLOTS];
    u8 *gm = game_control, *desc;
    u32 together, seen = 0, mask = 0, now;

    st->pending = st->queueing = 0;
    event_queue(ev);
    together = st->queueing;
    now = queued(ev);
    if (st->pending)
        for (u32 k = 0; k < STORY_SLOTS; k++)
            if ((now & bit(k)) && (!(st->before & bit(k)) || st->before_desc[k] != (u32)descriptor(ev, k)))
                mask |= bit(k);
    st->mask = (u8)mask;
    st->pending = st->queueing = 0;
    st->hidden = 0;
    st->hidden_slot = STORY_NONE;
    st->moving = st->actors = st->held = 0;
    st->cut = st->watched = st->script = 0;
    st->view.cover = st->view.apart = 0;
    if (mask != 0 && st->group == GROUP_LACKING) {
        if (++st->apart == 0)
            st->apart = 1;
        st->view.apart = st->apart;
    }
    story_reset(machine(), st->quest);
    if (!together || mask == 0 || gm == 0)
        return;
    drain();                        /* the members' SEEN heard during the load, kept for story_begin */
    for (u32 k = 0; k < STORY_SLOTS; k++) {
        slot[k].event = slot[k].area = slot[k].type = 0;
        if (!(mask & bit(k)))
            continue;
        desc = descriptor(ev, k);
        slot[k].event = *(u16 *)(desc + DESC_EVENT);
        slot[k].area = desc[DESC_AREA];
        slot[k].type = desc[DESC_TYPE];
        if (event_seen(ev, slot[k].event))
            seen |= bit(k);
    }
    story_begin(machine(), st->quest, gm[GM_COUNT], gm[GM_OWN], gm[GM_HOST], slot, mask, seen,
                story_cutscenes_data.stage_limit, story_cutscenes_data.safety_limit);
    service();
}

/* 0x1A0274 (through story_seen_tail): the Caravan's seen test. While the load queues, "not seen" (every console queues
   every story slot); in the quest, "not seen" for a cutscene still to play here (FUN_001a2a5c's re-check) */
u32 story_seen(u32 save, u32 event)
{
    if (story_cutscenes_state.queueing)
        return 0;
    if (on() && story_hides_seen(machine(), event))
        return 0;
    return story_flag(save, event);
}

/* 0x68B2B8, 0x68F9E4: the staging (FUN_0068aa90) of the slot sEnemy + 0x137C names. A story slot's waits for the
   decision; one dropped is not staged; the others' monsters are hidden (apart from the group: the game's staging) */
void story_stage(u8 *enemies)
{
    struct story_machine *m = machine();
    u32 k = slot_of(event_control, *(u8 **)(enemies + SE_STAGE_ENTRY));

    if (m->quest == 0 || !story_slot(k)) {
        enemy_stage(enemies);
        return;
    }
    if (!story_stage_now(m, k))
        return;
    if (m->phase != STORY_OFF)
        stage_hidden(enemies, k);
    else
        enemy_stage(enemies);
}

/* 0x1A0318: the start test of a queued slot (FUN_001a2a5c). A story slot not gathered yet answers "not now"; the
   gathered one sets the script's bit its type needs, so that every console makes the finder's start */
int story_gate(u8 *ev, u8 *entry)
{
    u32 k = slot_of(ev, entry), type;

    if (on() && story_slot(k)) {
        if (story_gate_closed(machine(), k))
            return 0;
        type = descriptor(ev, k)[DESC_TYPE];
        if (type == TYPE_SCRIPT_A)
            ev[EV_SCRIPT] |= 1;
        else if (type == TYPE_SCRIPT_B)
            ev[EV_SCRIPT] |= 2;
    }
    return event_start_test(ev, entry);
}

/* The cutscene's descriptor names one hunter (the Caravan's story cutscenes; the four-hunter ones stay the game's) */
static int one_hunter(u8 *ev, u32 k)
{
    const u8 *actor = *(u8 *const *)(descriptor(ev, k) + DESC_ACTORS);
    u32 hunters = 0;

    for (u32 i = 0; actor != 0 && i < ACTORS_ROOM; i++, actor += ACTOR_SIZE) {
        s16 kind = *(const s16 *)actor;

        if (kind == 0)
            break;
        hunters += kind == ACTOR_HUNTER;
    }
    return hunters == 1;
}

/* sPlayer's hunter of quest player `p` (FUN_00af9ab0's index), or STORY_NONE */
static u32 hunter_of(u8 *players, u32 p)
{
    u8 *h, *status;

    for (u32 n = 0; n < HUNTERS; n++)
        if ((h = player_get(players, n)) != 0 && (status = *(u8 **)(h + HUNTER_STATUS)) != 0 &&
                status[STATUS_PLAYER] == p)
            return n;
    return STORY_NONE;
}

/* 0x19E404 (a hunter actor) and 0x1A1BB4 (hunter 0's weapon), through story_actor_hook: FUN_00af9ab0(sPlayer, id).
   Hunter 0 of a story cutscene is the finder's hunter where our save has seen it */
u8 *story_actor(u8 *players, u32 id)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_machine *m = machine();
    u8 *ev = event_control, *h;
    u32 k = ev ? ev[EV_SLOT] : STORY_NONE, p, n;

    if (id == 0 && on() && story_slot(k) && one_hunter(ev, k)) {
        p = story_actor_player(m, k);
        if (p != m->own && (n = hunter_of(players, p)) != STORY_NONE)
            id = n;
    }
    h = player_get(players, id);
    if (h != 0 && on() && story_slot(k) && id < HUNTERS)
        st->actors |= (u8)bit(id);
    return h;
}

/* 0x19E9D0 (through story_hold_hook): state 3's wait for the event's sounds (FUN_0030978c). A story cutscene may be
   skipped with the START row on (the game's vote in a group, cleared for each); online it is held here, READY sent,
   until START. One the quest's end cuts short goes (story_frame ends it at state 5) */
u32 story_hold(u8 *sound, u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    u32 ready = sound_event_ready(sound), k = ev[EV_SLOT];

    if (!story_slot(k) || !in_quest(game_control))
        return ready;
    if (st->cut == k + 1)
        return ready;
    if (skip_on()) {
        ev[EV_SKIP_ALLOWED] = 1;
        if (st->held != k + 1)
            clear_votes();
    }
    st->held = (u8)(k + 1);
    if (!ready || !on())
        return ready;
    ready = !story_at_hold(machine(), k);
    service();
    return ready;
}

/* 0x19EB78: a cutscene's end (FUN_001a0354: the seen record, the Gallery, the holds released, the small monsters'
   switch); then a story cutscene's hidden monsters' full state from their drivers, and the next cutscene. One the
   quest's end cut short before it showed is not recorded: FUN_001a0354 skips the record and the Gallery while gm +
   0xD72 is set (its one read, 0x1A0370), set around the call */
void story_end(u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_machine *m = machine();
    u8 *gm = game_control;
    u32 k = ev[EV_SLOT], cut = st->cut == k + 1, unwatched = cut && !st->watched && gm != 0, replay = gm ? gm[GM_REPLAY] : 0;

    if (unwatched)
        gm[GM_REPLAY] = 1;
    event_end(ev);
    if (unwatched)
        gm[GM_REPLAY] = (u8)replay;
    if (cut)                    /* the skip flag set to end it: the event ended from state 5, never through state 4 that clears it */
        ev[EV_SKIPPING] = 0;
    st->held = st->cut = st->watched = 0;
    if (!story_slot(k) || !on())
        return;
    if (m->slot[k].type == TYPE_SCRIPT_B)
        st->script |= SCRIPT_B;
    if (st->hidden_slot == k) {
        send_hidden();
        st->hidden = 0;
        st->hidden_slot = STORY_NONE;
    }
    st->actors = 0;
    story_ended(machine(), k);
    service();
}

/* 0x94D2D0 (through story_still_hook): FUN_001a1ff8, a monster this console drives keeps still while an event plays;
   also while every member gathers for a story cutscene */
u32 story_still_test(u8 *ev)
{
    return event_playing(ev) || (on() && story_still(machine()));
}

/* 0x2B33D4: the entry a hunter arrives at (FUN_006c276c). Moved to E for a story cutscene: the finder's */
u32 story_entry(void *stage, u32 area, u32 zero, u32 from, void *position, void *angle, u32 door)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_machine *m = machine();

    if (st->moving && on() && story_wants_move(m) && m->current < STORY_SLOTS && area == m->slot[m->current].area) {
        from = m->finder_from;
        door = m->finder_door;
    }
    st->moving = 0;
    return area_entry(stage, area, zero, from, position, angle, door);
}

/* The current cutscene shows here (the event player's states 4 and 5 of its slot, in PLAY) */
static int showing(const u8 *ev)
{
    struct story_machine *m = machine();

    return m->phase == STORY_PLAY && ev != 0 && ev[EV_PLAYING] && ev[EV_SLOT] == m->current &&
           ev[EV_STATE] >= STATE_SHOWN && ev[EV_STATE] <= STATE_LAST;
}

/* While it shows the hunters that are not its actors are hidden */
static int hiding(void)
{
    return on() && showing(event_control);
}

/* 0xB3C920 (through story_draw_hook): a hunter is drawn when his area is the watched one (FUN_00b08230); not while
   a story cutscene shows and he is no actor of it */
u32 story_draw(u8 *hunter)
{
    u32 drawn = hunter_area_watched(hunter);
    u8 *players = player_manager;

    if (drawn && players != 0 && hiding())
        for (u32 n = 0; n < HUNTERS; n++)
            if (player_get(players, n) == hunter && !(story_cutscenes_state.actors & bit(n)))
                return 0;
    return drawn;
}

/* ----- the frame ----------------------------------------------------------------------------------------------- */

static u32 area_now(const u8 *gm)
{
    return *(const u32 *)(gm + GM_AREA);
}

static int changing(const u8 *gm)
{
    return (*(const u32 *)(gm + GM_CHANGE) & CHANGE_REQUEST) || gm[story_cutscenes_data.applying];
}

/* The script's bit a type's start needs is set here (types 0x3B and 0x3E) */
static int script_ready(const u8 *ev, u32 type)
{
    return type == TYPE_SCRIPT_A ? (ev[EV_SCRIPT] & 1) != 0 : type == TYPE_SCRIPT_B ? (ev[EV_SCRIPT] & 2) != 0 : 1;
}

/* The game's time this frame lasted in whole 60ths of a second (the main object's frame time; 2 at 30 frames a second,
   1 at 60), the parts of a 60th carried to the next frame: the machine's limits are seconds of play at every rate */
static u32 elapsed(void)
{
    struct story_state *st = &story_cutscenes_state;
    float t = game_main != 0 ? *(const float *)(game_main + MAIN_FRAME_TIME) : FRAME_TIME_30;
    u32 total;

    if (!(t >= 0.0f))
        t = 0.0f;
    if (t > FRAME_TIME_MOST)
        t = FRAME_TIME_MOST;
    total = (u32)(t * 256.0f) + st->carry;
    st->carry = (u8)(total & 0xFF);
    return total >> 8 > 0xFF ? 0xFF : total >> 8;
}

static void inputs(struct story_inputs *in, u8 *gm, u8 *ev)
{
    struct story_machine *m = machine();
    u8 *players = player_manager, *quest = quest_manager_4u, *session = session_control;
    u8 *h = players ? local_hunter(players) : 0, *status = h ? *(u8 **)(h + HUNTER_STATUS) : 0;
    u32 e = m->current < STORY_SLOTS ? m->slot[m->current].area : STORY_NONE, moving = changing(gm);

    in->host = gm[GM_HOST];
    in->connected = (u8)bit(m->own);
    for (u32 p = 0; p < m->count && p < STORY_PLAYERS; p++)
        if (p != m->own && session != 0 && player_connected(session, p))
            in->connected |= (u8)bit(p);
    in->ending = quest != 0 && quest_result_is(quest, 0) != 0;
    if (area_now(gm) == e && !moving)
        in->status = STORY_THERE;
    else if (moving)
        in->status = STORY_LOADING;
    else if (status != 0 && (status[STATUS_GROUP] == GROUP_CART || *(s16 *)(status + STATUS_HP) <= 0))
        in->status = STORY_CART;
    else
        in->status = STORY_TRAVELLING;
    in->trigger = e != STORY_NONE && in->status == STORY_THERE && !in->ending && !event_active(ev) &&
                  script_ready(ev, m->slot[m->current].type);
    in->from = (u8)*(const u32 *)(gm + GM_PREVIOUS);
    in->door = gm[GM_DOOR];
    in->elapsed = (u8)elapsed();
}

/* Our hunter to E when it is safe: what an area exit does, then the request (the entry: story_entry) */
static void move(u8 *gm, u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_machine *m = machine();
    u8 *players = player_manager, *quest = quest_manager_4u, *h, *status;
    u32 e;

    if (!changing(gm))
        st->moving = 0;             /* our request done, or another took its place (the cart) */
    if (!story_wants_move(m) || m->current >= STORY_SLOTS || st->moving || players == 0)
        return;
    e = m->slot[m->current].area;
    h = local_hunter(players);
    if (area_now(gm) == e || h == 0 || (status = *(u8 **)(h + HUNTER_STATUS)) == 0)
        return;
    /* as the game lets a hunter leave: alive, no cart, no area change, no event, the quest on, and free (the current
       action list accepts an item: not attacking, grabbed, asleep, in a menu...); until then awaited (his status
       travelling, the safety limit counting) */
    if (!hunter_alive(h) || status[STATUS_GROUP] == GROUP_CART || changing(gm) || load_held(gm) ||
            event_active(ev) || (quest != 0 && quest_result_is(quest, 0)) || !use_ready(h))
        return;
    hunter_exit_reset(players, EXIT_RESET);
    hunter_exit_stop(h);
    hunter_exit_clear(h);
    hunter_exit_action(h, EXIT_ACTION);
    *(u32 *)(gm + GM_CHANGE) &= ~CHANGE_ELSEWHERE;
    area_request(gm, e, m->finder_door);
    st->moving = 1;
}

/* In E with the event player idle and the slot still queued: started here (FUN_001a02f4, through story_gate) */
static void start(u8 *gm, u8 *ev)
{
    struct story_machine *m = machine();

    if ((m->phase == STORY_GATHER || m->phase == STORY_PLAY) && m->current < STORY_SLOTS &&
            area_now(gm) == m->slot[m->current].area && !changing(gm) && !event_active(ev) &&
            entry_of(ev, m->current)[0])
        event_start(ev);
}

static void hide(void)
{
    u8 *players = player_manager, *h;

    if (players == 0 || !hiding())
        return;
    for (u32 n = 0; n < HUNTERS; n++)
        if ((h = player_get(players, n)) != 0 && !(story_cutscenes_state.actors & bit(n)))
            h[HUNTER_DRAW] = 0;
}

/* The members who do not watch the current cutscene with us (it started without them, or we watch it alone) count as
   voted, as the game counts a member who left: START skips it among those who watch it */
static void votes_of_absent(const u8 *ev)
{
    struct story_machine *m = machine();
    u8 *session = session_control;
    u32 apart = m->alone ? story_players(m) : m->without;

    if (session == 0 || apart == 0 || !showing(ev) || !skip_on())
        return;
    for (u32 p = 0; p < m->count && p < STORY_PLAYERS; p++)
        if (p != m->own && (apart & bit(p)))
            session[story_cutscenes_data.votes + VOTE_SKIP * 4 + p] = 1;
}

/* The view's own fields: written every frame in a quest, the machine running or not */
static void view_own(const u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    struct story_view *v = &st->view;

    v->can_skip = (u8)skip_on();
    v->cover = st->cut != 0 && ev[EV_PLAYING] && ev[EV_STATE] >= STATE_HOLD && ev[EV_STATE] <= STATE_LAST;
}

static void view(const struct story_inputs *in, const u8 *ev)
{
    struct story_view *v = &story_cutscenes_state.view;
    struct story_machine *m = machine();
    u8 *session = session_control;
    u32 k = m->current < STORY_SLOTS ? m->current : STORY_NONE, watching;

    v->phase = m->phase;
    v->number = (u8)k;
    v->area = k != STORY_NONE ? m->slot[k].area : 0;
    v->finder = m->gathered ? m->finder : STORY_NONE;
    v->count = m->count;
    v->own = m->own;
    v->seen = k != STORY_NONE ? m->seen[k] : 0;
    v->known = k != STORY_NONE ? m->known[k] : 0;
    v->ready = m->ready;
    v->connected = in->connected;
    v->alone = m->alone;
    v->without = m->without;
    watching = m->alone ? bit(m->own) : (in->connected & (u32)~m->without) | bit(m->own);
    v->needed = v->votes = 0;
    for (u32 p = 0; p < m->count && p < STORY_PLAYERS; p++) {
        if (watching & bit(p)) {
            v->needed++;
            v->votes += p == m->own ? ev[EV_SKIP_PRESSED] != 0 :
                        session != 0 && session[story_cutscenes_data.votes + VOTE_SKIP * 4 + p] == 1;
        }
        v->status[p] = p == m->own ? in->status : m->status[p];
    }
    /* the event player's state as its last frame left it (this frame's runs after the view) */
    v->held = m->phase == STORY_GATHER && k != STORY_NONE && ev[EV_PLAYING] && ev[EV_SLOT] == k &&
              ev[EV_STATE] == STATE_HOLD;
    v->travelling = story_wants_move(m) && in->status != STORY_THERE;
    v->showing = (u8)showing(ev);
}

/* The view while the machine has not begun this quest (or is apart from it): nothing of a cutscene */
static void view_none(void)
{
    struct story_view *v = &story_cutscenes_state.view;

    v->phase = STORY_OFF;
    v->held = v->travelling = v->showing = v->alone = v->without = 0;
}

/* The quest ends while a story cutscene of the group's is loaded or shows here: cut short (the hold lets it go, the skip
   flag ends it at state 5); whether it had begun to show decides its record (story_end) */
static void cut(u8 *ev)
{
    struct story_state *st = &story_cutscenes_state;
    u32 k = ev[EV_SLOT];

    if (st->cut == 0 && machine()->quest != 0 && story_slot(k) && ev[EV_PLAYING] && quest_manager_4u != 0 &&
            quest_result_is(quest_manager_4u, 0)) {
        st->cut = (u8)(k + 1);
        st->watched = ev[EV_STATE] >= STATE_SHOWN;
    }
    if (st->cut != 0 && ev[EV_STATE] == STATE_LAST)
        ev[EV_SKIPPING] = 1;
}

/* Quest 1002's type 0x3E cutscene played or dropped here: the bit 1 its script sets for it again is cleared (the
   script's next state waits for that cutscene's end to clear it) */
static void script(u8 *ev)
{
    if ((story_cutscenes_state.script & SCRIPT_B) && (ev[EV_SCRIPT] & SCRIPT_B) && !event_active(ev))
        ev[EV_SCRIPT] &= (u8)~SCRIPT_B;
}

/* 0x65C1DC, 0x65CE9C: aQuest's call of the event player's frame (FUN_0019dfb8); first the machine's frame */
void story_frame(u8 *ev)
{
    struct story_machine *m = machine();
    struct story_inputs in;
    u8 *gm = game_control;

    if (in_quest(gm) && ev != 0) {
        drain();
        cut(ev);
        script(ev);
        if (m->quest != 0) {        /* from the begin on, every cutscene done too: the host answers a member behind */
            inputs(&in, gm, ev);
            story_tick(m, &in);
            service();
            share_hidden();
            if (m->phase != STORY_OFF) {
                move(gm, ev);
                start(gm, ev);
                hide();
                votes_of_absent(ev);
            }
            view(&in, ev);
        } else {
            view_none();
        }
        view_own(ev);
    }
    event_frame(ev);
}
