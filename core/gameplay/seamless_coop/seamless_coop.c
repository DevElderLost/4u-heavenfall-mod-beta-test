/* Seamless co-op: the members of a session see each other in every town place, not only in the Gathering Hall.
 *
 * The game already makes every member's hunter in every town place but Sunsnug Isle, and already sends its position
 * everywhere (kind 2 and the resync kind 0xE carry its place, st + 9): it hides the hunter outside the halls because
 * its motion changes (kinds 1 and 6) go out only in hall kinds (FUN_002c1134), and its visible byte st + 1 comes only
 * with kind 6. This block:
 *   * marks the position message (kind 2) of a console with the row on: its free word +0x10 carries a mark, a version
 *     and the sender's own visibility. A game without the mod never reads that word;
 *   * notes, by session slot, which members send the mark (and their visibility) as their kind 2 arrives;
 *   * outside the halls (rooms excepted), sends the motion changes the game would keep to itself to each marked member
 *     only (FUN_0024a2a8, one member: a game without the mod never hears them, so it never shows us elsewhere);
 *   * draws a remote member's hunter in town only while it stands in our place, neither of us in a room; outside the
 *     halls a marked member's visibility is its mark's (inside, the game's own st + 1), also in the st + 1 the lobby
 *     hunter's update would clear there (it is copied to the draw byte: cleared, the member would flicker);
 *   * makes other members' Felynes in every place but the rooms, beside an owner drawn in our place, and keeps them
 *     alive there while the owner stays (the Felyne's update kills one whose owner is in no hall);
 *   * draws the hunters' name tags in every place but the rooms as in the Hall (the game draws a session's only
 *     there);
 *   * keeps the session on the way to Sunsnug Isle and Dundorma's first visit (the game asks to leave it there) and
 *     makes the members' hunters on Sunsnug Isle too;
 *   * runs the town's story in a session as offline in every town place but the halls: the place's story step on
 *     load, the NPCs' story talks (not their group lines), the talks NPCs start on arrival and the story scenes (the
 *     game runs them only offline, so a story played in a session never advanced).
 *
 * The game functions it changes (seamless_coop.py; canonical addresses, the version maps carry them):
 *   0x2C7050  FUN_002c6f48's `bl FUN_00244b10` (kind 2 sent)                -> seamless_position_send
 *   0xAF67A0  FUN_00af66fc's `bl FUN_0024339c` (types 1-4 received in town) -> seamless_receive_hook
 *   0x2C63CC  FUN_002c62b0's `bl FUN_002c1134` (a motion change's gate)     -> seamless_motion_gate
 *   0x2C1554  FUN_002c12c8's `bl FUN_002c1134` (the area entry's kind 1)    -> seamless_entry_gate
 *   0x2C6F34  FUN_002c6df4's `bl FUN_002466f8` (kind 1 to every member)     -> seamless_motion_send
 *   0x2C7188  FUN_002c7060's `bl FUN_002466f8` (kind 6 to every member)     -> seamless_motion_send
 *   0x2CA888  FUN_002ca828's `ldrb r4, [r0, #1]` (st + 1 for the draw byte) -> seamless_draw_hook
 *   0x2CEFCC  FUN_002cef18's `ldrb r4, [r0, #1]` (the same, per frame)      -> seamless_draw_hook
 *   0x2C43D0  FUN_002c4128's `strb r7, [r0, #1]` (st + 1 cleared outside)   -> seamless_refresh_hook
 *   0xA00654  FUN_00a0050c's `b 0xA0075C` (no Felyne outside the halls)     -> seamless_cat_hook
 *   0xC3AB6C  FUN_00c3ab04's `bne 0xC3AC3C` (a Felyne killed outside them)  -> seamless_cat_keep_hook
 *   0xA76DF0  FUN_00a7660c's `bl FUN_002b5ac8` (Sunsnug Isle's prompt)      -> seamless_leave_online
 *   0xA76E3C  FUN_00a7660c's `bl FUN_002b5ac8` (Dundorma's first visit)     -> seamless_leave_online
 *   0xB7C63C  FUN_00b7c4dc's `bl FUN_002b5ac8` (the place change's, both)   -> seamless_leave_online
 *   0x9F2AE4  FUN_009f21b0's `bl FUN_002b5ac8` (Sunsnug Isle's hint)        -> seamless_leave_online
 *   0x9F2B50  FUN_009f21b0's `bl FUN_002b5ac8` (Dundorma's first visit's)   -> seamless_leave_online
 *   0xA76BB4  FUN_00a7660c's `bl FUN_002b5ac8` (the list's hint)             -> seamless_leave_online
 *   0x9E0748  FUN_009e06d0's `bl FUN_002b5ac8` (a place's scenes, offline)   -> seamless_town_story
 *   0xA0821C  FUN_00a081d8's `bl FUN_002b5ac8` (an arrival's talk, offline)  -> seamless_town_story
 *   0x9BE930  FUN_009be920's `bl FUN_002b5ac8` (that talk pending)           -> seamless_town_story
 *   0x9D6AC8  FUN_009d6aa4's `bl FUN_002b5ac8` (the talks' mode)             -> seamless_town_story
 *   0xA56C38  FUN_00a56934's `bl FUN_002b5ac8` (a place's story step, load)  -> seamless_town_story
 *   0x9E03F0  FUN_009e03dc's `bl FUN_002b5ac8` (flags of cleared quests)     -> seamless_town_story
 *   0xA088FC  FUN_00a08898's `bl FUN_002b5ac8` (a place's scene due)         -> seamless_town_story
 *   0xA09A44  FUN_00a099dc's `bl FUN_002b5ac8` (the scenes after a quest)    -> seamless_town_story
 *   0xA12F80  FUN_00a12f20's `bl FUN_002b5ac8` (Harth's step on a reload)    -> seamless_town_story
 *   0xA5AC5C  FUN_00a5ac48's `bl FUN_002b5ac8` (an NPC's story talk due)     -> seamless_town_story
 *   0xA00620  FUN_00a0050c's `beq 0xA0075C` (no member on Sunsnug Isle)     -> seamless_sunsnug_hook
 *   0xB9211C  FUN_00b91b64's `bl FUN_002b5ad8` (name tags only in halls)    -> seamless_tag_stage
 * The block is resident: the receiver runs on the network's path, the rest in the lobby hunters' methods.
 * A build with the Caravan's network part (gameplay/caravan_hall/caravan_net.c) has its hooks at 0x2C6F34 and 0x2C7050
 * in front of these: it calls seamless_motion_send / seamless_position_send, or, to send a quest ticket member by
 * member, seamless_motion_members and seamless_position_mark.
 *
 * Off (the row of Mod Settings at Off): no mark is sent and every gate and draw is the game's, as a build without it.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with seamless_coop.ld).
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define GAME __attribute__((long_call))

#define NO_OPTION 0xFF            /* seamless_coop.py NO_OPTION: the build has no row */

/* sGameControl (the variable game_control holds) */
#define GAME_MODE 0x2B            /* 2: a town scene */
#define MODE_TOWN 2
#define GAME_PLAYER 0x2F          /* this console's player index (a hunter's status + 0x33 says whose it is) */
#define GAME_PLACE 0xC90          /* u32: the place we stand in (a remote hunter's st + 9 is the same number) */

/* The session S (the variable session_control holds) */
#define SESSION_MEMBER 0x208      /* a member's record, from slot 0 */
#define MEMBER_PRESENT 0x89F2     /* S + slot * SESSION_MEMBER + this: present, and its info valid */
#define MEMBER_VALID 0x89F3
#define SESSION_SLOT 0x87B8       /* u32: this console's slot (FUN_0024005c), -1 none */
#define LOBBY_TABLE 0x9010        /* S + this + lobby index: the session slot of that lobby hunter (0xFF none) */
#define SLOTS 4

/* The lobby (lobby_hunter_loader): its hunters, by lobby index (0 ours, 1-3 the other members) */
#define LOBBY_HUNTERS 0x123C
#define HUNTER_STATUS 0xE30       /* a hunter: its status */
#define HUNTER_HEARD 0xA2A5       /* non-zero once a member's hunter has had its first message (the game's Felyne test) */
#define STATUS_SHOWN 1            /* the status: shown (the game's visible byte) */
#define STATUS_PLACE 9            /* the place it stands in */
#define STATUS_KIND 0x30          /* 1 a member's hunter, 3 a visitor */
#define STATUS_PLAYER 0x33        /* whose: the player index */
#define STATUS_BANK 0x371         /* the motion's bank and id (u16 at + 0x372) */
#define STATUS_MOTION 0x372
#define KIND_MEMBER 1

/* The town (the variable lobby_scene holds) */
#define TOWN_ARRIVAL 0x978B       /* the place entered (FUN_009e06d0's index into its lists), then the place stood in */
#define TOWN_DESTINATION 0x978C   /* the place a move goes to; after it, the place stood in */
#define TOWN_BUSY 0x9874          /* non-zero while the town is moving the hunters (the game's Felyne test) */
#define HALL_KIND 1               /* the Gathering Hall's stage kind (is_hall's first) */

/* The hunters' messages (types 1-4: the sender's slot + 1); [3] the kind */
#define MSG_KIND 3
#define KIND_POSITION 2           /* every 4th frame, every place: its free word + 0x10 carries the mark */
#define MARK_AT 0x10
#define MARK_SIZE 0x14            /* a message at least this long holds the mark's word */
#define MARK 0xC5
#define MARK_VERSION 1
#define MARK_ON 1                 /* flags: the row is on (the sender takes motions outside the halls) */
#define MARK_SHOWN 2              /* flags: the sender's own hunter is shown (its st + 1) */

#define SEND_ALL 0                /* seamless_coop_state.mode: the next kind 1 or 6 goes to every member, as the game's */
#define SEND_MARKED 1             /* ... to each marked member only */
#define SEAMLESS_EVERY 0x80000000u   /* seamless_motion_members: every member (caravan_net.c's copy) */

struct seamless_coop_data {       /* the block seamless_coop_data (seamless_coop.py coop_data) */
    u8 option;                    /* mod_options.py OPTION_IDS seamless_coop, NO_OPTION: no row */
    u8 pad[3];
};
_Static_assert(sizeof(struct seamless_coop_data) == 4, "blocks.py seamless_coop_data size");

struct seamless_peer {            /* what the last kind 2 of a session slot said */
    u8 marked;                    /* 1: it carried the mark with MARK_ON */
    u8 shown;                     /* its MARK_SHOWN */
    u8 pad[2];
};

struct seamless_coop_state {      /* the variable seamless_coop_state */
    u8 mode;                      /* SEND_ALL or SEND_MARKED: set by the gate, read by the send that follows it */
    u8 pad[3];
    struct seamless_peer peer[SLOTS];
};
_Static_assert(sizeof(struct seamless_coop_state) == 20, "blocks.py seamless_coop_state size");

extern const struct seamless_coop_data seamless_coop_data;
extern struct seamless_coop_state seamless_coop_state;

/* The game's (blocks.py GAME_SYMBOLS) */
extern u8 *game_control;                                                          /* sGameControl's variable */
extern u8 *session_control;                                                       /* the session S's variable */
extern u8 *lobby_scene;                                                           /* the town's variable */
extern u8 lobby_hunter_loader[];                                                  /* the lobby */
GAME void lobby_send(u8 *session, u8 *buffer, u32 size);                          /* FUN_00244b10: kind 2 */
GAME void session_send_town(u8 *session, u8 *buffer, u32 size);                   /* FUN_002466f8: to every member */
GAME void session_send_to(u8 *session, u32 member, const u8 *buffer, u32 size);   /* FUN_0024a2a8: to one member */
GAME u32 lobby_index(u8 *session, u32 slot);                                      /* FUN_0024339c */
GAME u32 game_online(u8 *game);                                                   /* FUN_002b5ac8 */
GAME u32 lobby_stage(u8 *game);       /* FUN_002b5ad8: the stage's kind (game + 0x2F8A; MH4G's + 0x2EE6) */
GAME int hall_motion_gate(u8 *hunter);                                            /* FUN_002c1134 */
GAME int hunter_drawn(u8 *hunter);                                                /* FUN_00b0a414 */
/* interface/mod_settings/mod_options.c: only with a row (option != NO_OPTION), whose build has them */
extern int mod_option_value(int id);
extern int mod_option_count(int id);

/* ----- state ------------------------------------------------------------------------------------------------------ */

/* The row is on (the character's choice, or the installed default); a build without the row is always on */
static int row_on(void)
{
    u32 id = seamless_coop_data.option;

    return id == NO_OPTION || mod_option_count((int)id) == 0 || mod_option_value((int)id) != 0;
}

/* A networked town scene with the row on */
static int active(void)
{
    u8 *game = game_control;

    return game != 0 && session_control != 0 && game[GAME_MODE] == MODE_TOWN && game_online(game) && row_on();
}

static u32 stage(void)
{
    return lobby_stage(game_control);
}

static u32 place(void)
{
    return *(const u32 *)(game_control + GAME_PLACE);
}

/* A player's room (each village's house: one kind for every player's own) */
static int is_room(u32 kind)
{
    return kind == 3 || kind == 5 || kind == 7 || kind == 10 || kind == 16;
}

/* The kinds FUN_002c1134 sends motions in: the Gathering Hall (1, 12), Dundorma's Assembly (14) and Elder Hall (15) */
static int is_hall(u32 kind)
{
    return kind == 1 || kind == 12 || kind == 14 || kind == 15;
}

static u8 *status_of(u8 *hunter)
{
    return *(u8 **)(hunter + HUNTER_STATUS);
}

static u8 *lobby_hunter(u32 index)
{
    return *(u8 **)(lobby_hunter_loader + LOBBY_HUNTERS + 4 * index);
}

static int present(u32 slot)
{
    const u8 *member = session_control + slot * SESSION_MEMBER;

    return slot < SLOTS && member[MEMBER_PRESENT] && member[MEMBER_VALID];
}

/* A member whose last kind 2 carried the mark with the row on (forgotten once its slot is empty) */
static int marked(u32 slot)
{
    if (slot >= SLOTS)
        return 0;
    if (!present(slot)) {
        seamless_coop_state.peer[slot].marked = 0;
        return 0;
    }
    return seamless_coop_state.peer[slot].marked;
}

static u32 own_slot(u8 *session)
{
    return *(const u32 *)(session + SESSION_SLOT);
}

static int any_marked(void)
{
    u32 own = own_slot(session_control);
    int found = 0;

    for (u32 slot = 0; slot < SLOTS; slot++)
        if (slot != own && marked(slot))
            found = 1;
    return found;
}

/* ----- the mark --------------------------------------------------------------------------------------------------- */

/* Our kind 2 marked when the row is on in a town (the Caravan's ticket sends, gameplay/caravan_hall/caravan_net.c,
   mark it here too before they send it member by member) */
void seamless_position_mark(u8 *buffer, u32 size)
{
    u8 *own;

    if (size >= MARK_SIZE && active() && (own = lobby_hunter(0)) != 0) {
        u8 flags = MARK_ON | (status_of(own)[STATUS_SHOWN] ? MARK_SHOWN : 0);
        buffer[MARK_AT] = MARK;
        buffer[MARK_AT + 1] = MARK_VERSION;
        buffer[MARK_AT + 2] = flags;
        buffer[MARK_AT + 3] = (u8)(0 - (MARK + MARK_VERSION + flags));   /* the four bytes add up to 0 */
    }
}

/* 0x2C7050: our kind 2, marked when the row is on in a town, then sent as the game does */
void seamless_position_send(u8 *session, u8 *buffer, u32 size)
{
    seamless_position_mark(buffer, size);
    lobby_send(session, buffer, size);
}

/* 0xAF67A0 (through seamless_receive_hook): a hunter message from session slot `slot`; a kind 2 says whether its
   sender has the row on. Then the game's own call. */
u32 seamless_receive(u8 *session, u32 slot, const u8 *buffer)
{
    if (slot < SLOTS && buffer[MSG_KIND] == KIND_POSITION) {
        const u8 *mark = buffer + MARK_AT;
        struct seamless_peer *peer = &seamless_coop_state.peer[slot];
        int valid = mark[0] == MARK && mark[1] == MARK_VERSION && (u8)(mark[0] + mark[1] + mark[2] + mark[3]) == 0;

        peer->marked = valid && (mark[2] & MARK_ON) ? 1 : 0;
        peer->shown = valid && (mark[2] & MARK_SHOWN) ? 1 : 0;
    }
    return lobby_index(session, slot);
}

/* ----- motions outside the halls ---------------------------------------------------------------------------------- */

/* The bank-0 motions FUN_002c62b0 sends in every place itself (to every member) */
static int sent_anyway(const u8 *status)
{
    u32 motion = *(const u16 *)(status + STATUS_MOTION);

    return status[STATUS_BANK] == 0 && (motion == 0x27 || motion == 0x28 || (motion >= 0x31 && motion <= 0x39) ||
                                        (motion >= 0x3B && motion <= 0x47));
}

/* Our own hunter, in a town place that is neither a hall nor a room, with a marked member to hear it */
static int send_outside(u8 *hunter)
{
    u32 kind;

    if (!active() || status_of(hunter)[STATUS_PLAYER] != (u8)game_control[GAME_PLAYER])
        return 0;
    kind = stage();
    return !is_hall(kind) && !is_room(kind) && any_marked();
}

/* 0x2C63CC: a motion change of a lobby hunter. The game's answer, or, outside the halls, "send" to the marked members
   only (seamless_motion_send). A motion the game sends anyway keeps the game's way (to everyone). */
int seamless_motion_gate(u8 *hunter)
{
    seamless_coop_state.mode = SEND_ALL;
    if (hall_motion_gate(hunter))
        return 1;
    if (sent_anyway(status_of(hunter)) || !send_outside(hunter))
        return 0;
    seamless_coop_state.mode = SEND_MARKED;
    return 1;
}

/* 0x2C1554: our hunter entered an area: the game's kind 1 (snapped place and position), outside the halls to the
   marked members only */
int seamless_entry_gate(u8 *hunter)
{
    seamless_coop_state.mode = SEND_ALL;
    if (hall_motion_gate(hunter))
        return 1;
    if (!send_outside(hunter))
        return 0;
    seamless_coop_state.mode = SEND_MARKED;
    return 1;
}

/* The members a kind 1 or 6 the gate let through goes to: SEAMLESS_EVERY (every member, the game's own send), or a
   bit per session slot of each marked member; the gate's choice is used up. The Caravan's ticket sends
   (gameplay/caravan_hall/caravan_net.c), which send a kind 1 member by member at 0x2C6F34, ask it too. */
u32 seamless_motion_members(u8 *session)
{
    u32 own, members = 0;

    if (seamless_coop_state.mode != SEND_MARKED)
        return SEAMLESS_EVERY;
    seamless_coop_state.mode = SEND_ALL;
    own = own_slot(session);
    for (u32 slot = 0; slot < SLOTS; slot++)
        if (slot != own && marked(slot))
            members |= 1u << slot;
    return members;
}

/* 0x2C6F34, 0x2C7188: a kind 1 or 6 built; to every member as the game does, or to each marked member */
void seamless_motion_send(u8 *session, u8 *buffer, u32 size)
{
    u32 members = seamless_motion_members(session);

    if (members == SEAMLESS_EVERY) {
        session_send_town(session, buffer, size);
        return;
    }
    for (u32 slot = 0; slot < SLOTS; slot++)
        if (members >> slot & 1)
            session_send_to(session, slot, buffer, size);
}

/* ----- what is drawn ---------------------------------------------------------------------------------------------- */

/* The lobby index (1-3) of another member's hunter, or 0 */
static u32 member_index(u8 *hunter)
{
    for (u32 index = 1; index < SLOTS; index++)
        if (lobby_hunter(index) == hunter)
            return index;
    return 0;
}

/* 0x2CA888, 0x2CEFCC (through seamless_draw_hook): the value the game takes for a lobby hunter's draw byte, its
   st + 1. Another member's hunter is drawn only in our place, neither of us in a room; outside the halls a marked
   member's is its mark's visibility (the game never sends it there). */
u32 seamless_shown(u8 *hunter)
{
    u8 *status = status_of(hunter);
    u32 shown = status[STATUS_SHOWN];
    u32 index, slot, kind;

    if (!active() || status[STATUS_KIND] != KIND_MEMBER || (index = member_index(hunter)) == 0)
        return shown;
    kind = stage();
    if (is_room(kind) || is_room(status[STATUS_PLACE]) || status[STATUS_PLACE] != place())
        return 0;
    slot = session_control[LOBBY_TABLE + index];
    if (!is_hall(kind) && marked(slot))
        return seamless_coop_state.peer[slot].shown;
    return shown;
}

/* 0x2C43D0 (through seamless_refresh_hook): the st + 1 FUN_002c4128 (the lobby hunter's update, several times a
   second) gives another member it does not show (in hall kinds: in our hall and heard from; else 0, which
   FUN_002c15c4 then copies to the draw byte). Outside the halls a marked member that has had its first message and
   stands in our place, neither of us in a room, takes its mark's visibility; every other case keeps the game's 0. */
u32 seamless_refreshed(u8 *hunter)
{
    u8 *status = status_of(hunter);
    u32 index, slot, kind;

    if (!active() || status[STATUS_KIND] != KIND_MEMBER || (index = member_index(hunter)) == 0 ||
        hunter[HUNTER_HEARD] == 0)
        return 0;
    kind = stage();
    if (is_hall(kind) || is_room(kind) || is_room(status[STATUS_PLACE]) || status[STATUS_PLACE] != place())
        return 0;
    slot = session_control[LOBBY_TABLE + index];
    return marked(slot) ? seamless_coop_state.peer[slot].shown : 0;
}

/* 0xA00654 (through seamless_cat_hook): an owner's Felyne outside the halls, where the game makes none. The game's
   tests of the halls' path, with "the owner drawn in our place" for "the owner in a hall", then its own way on
   (FUN_009e0534: no cat yet; the compact's Felyne bit; FUN_00a88e80 makes it, FUN_00a4792c puts it at the owner) */
int seamless_cat_gate(u8 *town, u8 *owner)
{
    u32 kind;

    if (!active())
        return 0;
    kind = stage();
    if (is_room(kind) || town[TOWN_DESTINATION] != kind || town[TOWN_BUSY] != 0 || owner[HUNTER_HEARD] == 0)
        return 0;
    return hunter_drawn(owner) == 1 && status_of(owner)[STATUS_PLACE] == place();
}

/* 0xB9211C: in place of FUN_002b5ad8 (the stage's kind) in FUN_00b91b64, the town's name tags, which draws a
   networked session's tags (each hunter drawn, loaded and in our place, FUN_00b08230; ours too) only in hall kinds.
   With the row on, in a town place that is no room, the answer is the Gathering Hall's kind, so the members shown
   there have their names over them as in the Hall; the hunters' own tests stand. Elsewhere, the stage's kind. */
u32 seamless_tag_stage(u8 *game)
{
    u32 kind = lobby_stage(game);

    if (game[GAME_MODE] == MODE_TOWN && !is_hall(kind) && !is_room(kind) && row_on())
        return HALL_KIND;
    return kind;
}

/* ----- Sunsnug Isle and Dundorma's first visit --------------------------------------------------------------------- */

/* 0xA76DF0, 0xA76E3C (FUN_00a7660c, the destination menu) and 0xB7C63C (FUN_00b7c4dc, the place change): in place of
   FUN_002b5ac8 (networked) in the tests that, before Sunsnug Isle and Dundorma's first visit, ask the player to leave
   the session; 0x9F2AE4, 0x9F2B50 (FUN_009f21b0) and 0xA76BB4 (FUN_00a7660c) are the same test before the menu's
   hint that the session will end. With the row on in town the answer is "not networked": no hint, the move goes on
   and the session stays. */
u32 seamless_leave_online(u8 *game)
{
    if (game[GAME_MODE] == MODE_TOWN && row_on())
        return 0;
    return game_online(game);
}

/* 0x9E0748, 0xA0821C, 0x9BE930, 0x9D6AC8, 0xA56C38, 0x9E03F0, 0xA088FC, 0xA09A44, 0xA12F80, 0xA5AC5C: a town's
   story runs only when not networked (FUN_002b5ac8): FUN_009e06d0 queues a place's scenes on arrival, FUN_00a081d8
   finds the talk an NPC starts on arrival, FUN_009be920 says such a talk is pending (the hunter's per-frame code starts
   it), FUN_009d6aa4 gives the talks' mode (networked: the NPCs' group lines, not their story), FUN_00a56934, the
   place's story on load, stops before the story stage's own step (stage 1's move to stage 2 once Caravan quest 201,
   202 or 203 is cleared, among others), FUN_009e03dc sets the story flags cleared quests give (and names the scene
   that follows), FUN_00a08898 says whether a place's scene is due, FUN_00a099dc queues the scenes that follow a quest,
   FUN_00a12f20 (a place reloaded) takes Harth's story step and FUN_00a5ac48 says whether an NPC has a story talk due
   (its marker). The game's
   villages were played alone, so a story played in a session never advanced. With the row on in
   a town place that is no hall (Dundorma's first visit included) the answer is "not networked", so the game runs the
   story as offline; in the halls (whose story is the Gathering Hall's, online by design) and with the row off, the
   game's answer. */
u32 seamless_town_story(u8 *game)
{
    u8 *town = lobby_scene;

    if (game[GAME_MODE] == MODE_TOWN && town != 0 && !is_hall(town[TOWN_ARRIVAL]) && row_on())
        return 0;
    return game_online(game);
}

/* 0xA00620 (through seamless_sunsnug_hook): the spawner makes no member's hunter while we stand on Sunsnug Isle; with
   the row on it goes on as in every other place */
int seamless_sunsnug_spawn(void)
{
    return active();
}

/* 0xC3AB6C (through seamless_cat_keep_hook): FUN_00c3ab04 (a Felyne's update) kills another member's Felyne whose
   owner is not in a hall kind. Outside the halls it lives on while the row is on and its marked owner stands in our
   place, neither a room (the update's own tests follow: the owner drawn, its Felyne's data); else it dies as the
   game's, which is what takes it away when its owner leaves. */
int seamless_cat_keep(u8 *owner)
{
    u8 *status = status_of(owner);
    u32 index;

    if (!active() || is_room(stage()) || status[STATUS_KIND] != KIND_MEMBER || (index = member_index(owner)) == 0)
        return 0;
    if (is_room(status[STATUS_PLACE]) || status[STATUS_PLACE] != place())
        return 0;
    return marked(session_control[LOBBY_TABLE + index]);
}

__asm__(
    "   .section .text.seamless_hooks, \"ax\", %progbits\n"
    "   .arm\n"
    /* 0xAF67A0: r0 S, r1 the sender's slot, r4 the message; returns FUN_0024339c's answer */
    "   .global seamless_receive_hook\n"
    "seamless_receive_hook:\n"
    "   mov     r2, r4\n"
    "   b       seamless_receive\n"
    /* 0x2CA888, 0x2CEFCC: in place of `ldrb r4, [r0, #1]` (r0 the status, r5 the hunter); r0-r3 and ip kept (the next
       instruction at 0x2CEFD0 reads r0 and r1) */
    "   .global seamless_draw_hook\n"
    "seamless_draw_hook:\n"
    "   push    {r0, r1, r2, r3, ip, lr}\n"
    "   mov     r0, r5\n"
    "   bl      seamless_shown\n"
    "   mov     r4, r0\n"
    "   pop     {r0, r1, r2, r3, ip, pc}\n"
    /* 0x2C43D0: in place of `strb r7, [r0, #1]` (r0 the status, r4 the hunter, r7 0); every register kept */
    "   .global seamless_refresh_hook\n"
    "seamless_refresh_hook:\n"
    "   push    {r0, r1, r2, r3, ip, lr}\n"
    "   mov     r0, r4\n"
    "   bl      seamless_refreshed\n"
    "   ldr     r1, [sp]\n"
    "   strb    r0, [r1, #1]\n"
    "   pop     {r0, r1, r2, r3, ip, pc}\n"
    /* 0xA00654, a branch: r7 the town, r5 the owner's hunter, r4 its lobby index, r6 its slot (kept: callee-saved) */
    "   .global seamless_cat_hook\n"
    "seamless_cat_hook:\n"
    "   mov     r0, r7\n"
    "   mov     r1, r5\n"
    "   bl      seamless_cat_gate\n"
    "   cmp     r0, #0\n"
    "   bne     seamless_cat_spawn\n"
    "   b       seamless_cat_none\n"
    /* 0xA00620, a `beq` (our stage kind 8, Sunsnug Isle): r0-r3 and lr are free (the next test reloads them; the
       spawner saved lr) */
    "   .global seamless_sunsnug_hook\n"
    "seamless_sunsnug_hook:\n"
    "   bl      seamless_sunsnug_spawn\n"
    "   cmp     r0, #0\n"
    "   bne     seamless_spawn_on\n"
    "   b       seamless_cat_none\n"
    /* 0xC3AB6C, a `bne` (the owner's st + 9 no hall kind): r6 the owner's hunter, r4 the Felyne; r0-r3 and lr are
       free (the next test reloads r0-r2; the function saved lr) */
    "   .global seamless_cat_keep_hook\n"
    "seamless_cat_keep_hook:\n"
    "   mov     r0, r6\n"
    "   bl      seamless_cat_keep\n"
    "   cmp     r0, #0\n"
    "   bne     seamless_cat_keep_on\n"
    "   b       seamless_cat_kill\n"
    "   .text\n");
