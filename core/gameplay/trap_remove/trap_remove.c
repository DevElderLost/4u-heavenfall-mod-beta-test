/* Remove Traps (gameplay/trap_remove/trap_remove.py): a hunter beside his own set trap,
 * weapon sheathed, removes it with A, as in MH XX. While he can, the balloon over him shows the trap's icon crossed out;
 * A crouches him with the game's own trap-setting action and the trap ends at the frame that action would set one. The
 * trap is lost: nothing goes back to the pouch.
 *
 * Four calls of the game come here:
 *
 * trap_remove_update (FUN_00b1471c, the hunter's update): it calls FUN_00b0d784(hunter) at 0xB1496C (`bleq`, when
 * FUN_00b18618 started nothing), the walk of the current action's transition list, which returns 1 when one of its
 * records started an action. The game's call is made first, so everything A already does (gathering, carving, picking
 * up, talking, helping a hunter up) keeps its place, as MH XX lists the removal after them; then, only when that call
 * started nothing and the action is the same:
 *   - the hunter this console plays (FUN_00d04fbc), in a quest (*game_control + 0x2B == 1);
 *   - weapon sheathed (pw + 0xE8 bit 0 clear) and his current list holds the gathering record (0x80, 0xFD;
 *     FUN_00b2adfc): standing, walking or running, the states where MH XX lists its removal;
 *   - command 2 (p + 0x3D4 bit 2: FUN_00b169bc raises it for a press of A while the item bar is closed, the command
 *     the gathering record reads) and A newly pressed on the pad (its game layout's pressed word, + 0x310: Hold A's
 *     repeat only sets the hunter's copies, so holding A at an emptied gathering point removes nothing);
 *   - the balloon offers nothing else (pw + 0x981 zero or the trap's: what it shows is what A does);
 *   - a trap of his (the shell manager's registry, *0xEF3CF0 + 0x98: kind 2, its shell's owner this hunter as a
 *     hunter, not his Felyne), armed (shell + 0xF3 == 3), nothing caught or on its way (registry state 1, no monster
 *     latched at + 0x27B), not ending (+ 0x2C8 zero), in his area and within reach (trap_remove_data: MH XX's 150
 *     across and 50 up or down).
 * Then the removal starts as the game's own records start an action: the hunter faces the trap (pw + 0xB0 and its copy
 * p + 0x24, angle_of of the way to it), the item in use is the trap's (pw + 0x586: 0x49 the pitfall, 0x4A the shock
 * trap) and FUN_00b23c98(hunter, 0, 0x4F, 0xC) starts action 0x4F, the game's trap setting (FUN_00b5732c: motion 0x20A
 * from its first frame, the skills' speed). Its start (FUN_00b1c6f0) sends the action, the facing and the item to the
 * other consoles in the game's own message, and each plays the action on its copy of the hunter. The trap and the
 * hunter are kept in trap_remove_state.
 *
 * trap_remove_frame (FUN_00b5732c, action 0x4F): at its motion's frame 190, on the hunter's own console only, it ends
 * with `b FUN_00b23c98(hunter, 0, 0x50, 0xC)` at 0xB57474, action 0x50, which sets the trap (FUN_00b32744). For the
 * removal it ends the trap instead, FUN_006638d8(manager, trap, 4), the call the trap makes when its time is over
 * (offline it raises the registry's state at once; online it sends the game's message, type 0x11, kind 0xD, to the
 * quest's party, this console included, and each console's trap ends when the state reaches it: FUN_00c564ec, the
 * pitfall's break, the shock trap's stop, sound 0xC4), and goes on to the action's last step as another console's
 * hunter does at that frame (p + 5 one up: the motion to its end, then the neutral action, FUN_00b1d7b4). A trap that
 * caught a monster meanwhile stays. Any other frame 190 is the game's call. Not gated: with the row turned off during a
 * removal its end is still the removal's, never a trap set from nothing.
 *
 * trap_remove_cue (FUN_00b6c56c): it calls FUN_00b32f18(hunter) at 0xB6C8C0 for the hunter this console plays, the
 * balloon's choice (pw + 0x981 what is offered this frame, pw + 0x980 what shows, mPickDispType; the game's kinds are
 * 1-0x1F). After the game's choice, when it offers nothing and A would start the removal (all the conditions above but
 * the press), the balloon is CUE_KIND, offered and shown at once as the game's kinds without a delay are. Each frame,
 * the row on or off (trap_remove_cue_off is the gate's call while it is off), a removal whose hunter is no longer in
 * action 0x4F (a hit, the quest's end) is forgotten, so a later trap set of his is the game's.
 *
 * trap_remove_fill (FUN_00b826bc, the HUD): it calls FUN_00b897f0(hunter, request) at 0xB82768, which fills the
 * balloon's request from pw + 0x980 (+ 0x10 the colour, + 0x15 the icon, + 0x16 the cross, + 0x17 the button, + 0x19
 * the count) and leaves an unknown kind with the defaults. For CUE_KIND it gets MH XX's balloon of the trap (its kind
 * 0x23: the table at 0xC5C744 {icon 0x18, colour 0, no A button}, and the cross FUN_00243954 adds): the trap's icon in
 * the item colour 0 (FUN_005e64b0), the cross and, unlike MH XX, the A button (bit 0 of + 0x17, as the game sets it for
 * its own kinds), no count. FUN_00b96920 draws it with the game's own
 * balloon (lyt ui001, group ui001_pop). The filler's jump table covers the kinds below 0x20 (0xB89994), so CUE_KIND
 * takes its default (the request's defaults), and every other reader of pw + 0x980 and 0x981 asks only for zero, 4 or 7.
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with trap_remove.ld);
 * the game's functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define ENTRY __attribute__((used, section(".text.entry")))

#define H_PLAYER    0xE30       /* the hunter's player record p */
#define H_WORK      0xA29C      /* the hunter's work pw */
#define P_PHASE     0x05        /* u8: the action's step */
#define P_AREA      0x09        /* u8: the area */
#define P_POSITION  0x10        /* 3 floats */
#define P_FACING    0x24        /* u32: the facing's copy */
#define P_GROUP     0x371       /* u8: act_st */
#define P_ACTION    0x372       /* u16: act_no */
#define P_COMMANDS  0x3D4       /* the commands' first word */
#define CMD_ACTION  0x4         /* command 2: A pressed, the item bar closed */
#define W_FACING    0xB0        /* u32: the facing the game turns the hunter by (a u16 angle) */
#define W_DRAWN     0xE8        /* bit 0: the weapon drawn */
#define W_ITEM      0x586       /* u16: the item in use */
#define W_PICK      0x980       /* u8: the balloon shown */
#define W_PICK_CAN  0x981       /* u8: the balloon offered this frame */
#define GC_SCENE    0x2B        /* sGameControl: 1 in a quest */
#define SCENE_QUEST 1
#define PAD_PRESSED 0x310       /* the pad's game layout, pressed this frame (u16) */
#define PAD_A       0x20
#define LIST_GROUP  0x80        /* the gathering record of the transition lists */
#define LIST_ACTION 0xFD
#define ACT_SET_TRAP 0x4F       /* act_st 0: the trap setting (FUN_00b5732c) */
#define ACT_FLAGS   0xC         /* FUN_00b1c6f0's flags, as the game's own starts of 0x4F's and 0x50 */

#define MGR_ENTRIES 0x98        /* the shell manager's registry */
#define ENTRY_COUNT 30
#define KIND_TRAP   2
#define REGISTERED  1           /* a registry entry's state: armed, nothing caught */
#define STATE_END   4           /* ... the trap's end (its time over) */
#define T_STATE     0xF3        /* u8: the trap's step */
#define T_ARMED     3
#define T_TYPE      0xFD        /* u8: 0 the pitfall, 1 the shock trap */
#define TYPE_SHOCK  1
#define T_POSITION  0x100       /* 3 floats */
#define T_AREA      0x130       /* u8 */
#define T_OWNER     0x134       /* the owner's object */
#define T_OWNER_IS  0x138       /* u8: 0 a hunter, 2 a Felyne */
#define OWNER_HUNTER 0
#define T_CAUGHT    0x27B       /* u8: a monster latched */
#define T_ENDING    0x2C8       /* the end's latch (and the caught steps' timer) */
#define ITEM_PITFALL 0x49       /* Pitfall Trap */
#define ITEM_SHOCK  0x4A        /* Shock Trap */

#define CUE_KIND    0x20        /* the trap's balloon: the first kind after the game's */
#define REQ_COLOR   0x10        /* the balloon's request: u32, the icon's colour */
#define REQ_ICON    0x15        /* u8: the item icon */
#define REQ_CROSS   0x16        /* u8: the cross over it */
#define REQ_BUTTON  0x17        /* u8: the buttons, bits (FUN_00b897f0: bit 0 the A button, its orr at 0xB89B20) */
#define BUTTON_A    1
#define REQ_COUNT   0x19        /* u8: the count (0 none) */
#define CUE_ICON    0x18        /* the traps' icon */
#define CUE_COLOR   0

#define U8(base, at)  (*(volatile u8 *)((u8 *)(base) + (at)))
#define U16(base, at) (*(volatile u16 *)((u8 *)(base) + (at)))
#define U32(base, at) (*(volatile u32 *)((u8 *)(base) + (at)))
#define F32(base, at) (*(volatile float *)((u8 *)(base) + (at)))

struct trap_remove_data {       /* trap_remove.py trap_remove_data */
    float reach;                /* across (x, z) */
    float height;               /* up or down (y) */
};

struct trap_remove_state {      /* blocks.py TRAP_REMOVE_STATE_SIZE */
    void *hunter;               /* the hunter whose removal is in flight, or 0 */
    void *trap;                 /* ... and its trap */
};
_Static_assert(sizeof(struct trap_remove_state) <= STATE_SIZE, "blocks.py TRAP_REMOVE_STATE_SIZE");

struct shell_entry {            /* the shell manager's registry (FUN_0066462c) */
    void *shell;
    u8 kind, owner, serial, state;
    u16 monster, pad;
};

extern const struct trap_remove_data trap_remove_data;
extern struct trap_remove_state trap_remove_state;
extern u8 *const game_control;
extern u8 *const pad_control;
extern u8 *const shell_manager_4u;
extern void *const item_control;
extern int hunter_is_local(void *hunter);
extern int hunter_update_check_more(void *hunter);
extern int list_has(void *hunter, u32 group, u32 action);
extern int shell_raise_state_4u(void *manager, void *shell, u32 state);
extern int hunter_act_start(void *hunter, u32 group, u32 action, u32 flags);
extern void balloon_decide(void *hunter);
extern void balloon_fill(void *hunter, u8 *request);
extern u32 item_color(void *control, u32 color);
__attribute__((pcs("aapcs-vfp"))) u32 angle_of(float x, float z);    /* FUN_00568c8c: the u16 angle of (x, z) */

static int within_reach(const u8 *p, const u8 *trap)
{
    float dx = F32(trap, T_POSITION) - F32(p, P_POSITION);
    float dy = F32(trap, T_POSITION + 4) - F32(p, P_POSITION + 4);
    float dz = F32(trap, T_POSITION + 8) - F32(p, P_POSITION + 8);
    float reach = trap_remove_data.reach, height = trap_remove_data.height;

    return dx * dx + dz * dz <= reach * reach && dy <= height && -dy <= height;
}

/* the registry entry's shell when it is the hunter's armed trap with nothing caught, nothing on its way and no end
 * begun, or 0 */
static u8 *armed_own(void *hunter, const struct shell_entry *entry)
{
    u8 *trap = (u8 *)entry->shell;

    if (entry->state != REGISTERED || entry->kind != KIND_TRAP || trap == 0)
        return 0;
    if ((void *)U32(trap, T_OWNER) != hunter || U8(trap, T_OWNER_IS) != OWNER_HUNTER)
        return 0;
    if (U8(trap, T_STATE) != T_ARMED || U8(trap, T_CAUGHT) != 0 || U32(trap, T_ENDING) != 0)
        return 0;
    return trap;
}

/* the hunter's armed trap within reach, or 0 */
static u8 *own_trap(void *hunter, const u8 *p, u8 *manager)
{
    const struct shell_entry *entry = (const struct shell_entry *)(manager + MGR_ENTRIES);
    int i;

    for (i = 0; i < ENTRY_COUNT; i++, entry++) {
        u8 *trap = armed_own(hunter, entry);
        if (trap != 0 && U8(trap, T_AREA) == U8(p, P_AREA) && within_reach(p, trap))
            return trap;
    }
    return 0;
}

/* `trap` is still the hunter's armed trap with nothing caught */
static int still_armed(void *hunter, const u8 *trap, u8 *manager)
{
    const struct shell_entry *entry = (const struct shell_entry *)(manager + MGR_ENTRIES);
    int i;

    for (i = 0; i < ENTRY_COUNT; i++, entry++)
        if (entry->shell == trap)
            return armed_own(hunter, entry) != 0;
    return 0;
}

/* the trap A would remove now (all but the press), or 0 */
static u8 *removable(void *hunter, const u8 *p, const u8 *pw, u8 *manager)
{
    if (manager == 0 || game_control == 0)
        return 0;
    if (U8(game_control, GC_SCENE) != SCENE_QUEST || (U32(pw, W_DRAWN) & 1))
        return 0;
    if (!hunter_is_local(hunter) || !list_has(hunter, LIST_GROUP, LIST_ACTION))
        return 0;
    return own_trap(hunter, p, manager);
}

/* a removal whose hunter left action 0x4F (a hit, the quest's end) is over */
static void forget_stale(void *hunter, const u8 *p)
{
    struct trap_remove_state *state = &trap_remove_state;

    if (state->hunter == hunter && (U8(p, P_GROUP) != 0 || U16(p, P_ACTION) != ACT_SET_TRAP)) {
        state->hunter = 0;
        state->trap = 0;
    }
}

static void start_removal(void *hunter, u8 *p, u8 *pw, u8 *trap)
{
    u32 facing = angle_of(F32(trap, T_POSITION) - F32(p, P_POSITION),
                          F32(trap, T_POSITION + 8) - F32(p, P_POSITION + 8)) & 0xFFFF;

    U32(pw, W_FACING) = facing;
    U32(p, P_FACING) = facing;
    U16(pw, W_ITEM) = U8(trap, T_TYPE) == TYPE_SHOCK ? ITEM_SHOCK : ITEM_PITFALL;
    trap_remove_state.hunter = hunter;
    trap_remove_state.trap = trap;
    hunter_act_start(hunter, 0, ACT_SET_TRAP, ACT_FLAGS);
}

static void try_remove(void *hunter)
{
    u8 *p = (u8 *)U32(hunter, H_PLAYER), *pw = (u8 *)U32(hunter, H_WORK);
    u8 *trap;

    if (p == 0 || pw == 0 || pad_control == 0)
        return;
    if (!(U32(p, P_COMMANDS) & CMD_ACTION) || !(U16(pad_control, PAD_PRESSED) & PAD_A))
        return;
    if (U8(pw, W_PICK_CAN) != 0 && U8(pw, W_PICK_CAN) != CUE_KIND)
        return;                 /* the balloon offers something else: A is for that */
    trap = removable(hunter, p, pw, shell_manager_4u);
    if (trap != 0)
        start_removal(hunter, p, pw, trap);
}

ENTRY int trap_remove_update(void *hunter)
{
    u8 *p = (u8 *)U32(hunter, H_PLAYER);
    u32 group = p ? U8(p, P_GROUP) : 0, action = p ? U16(p, P_ACTION) : 0;
    int started;

    started = hunter_update_check_more(hunter);
    if (!started && p != 0 && U8(p, P_GROUP) == group && U16(p, P_ACTION) == action)
        try_remove(hunter);
    return started;
}

int trap_remove_frame(void *hunter, u32 group, u32 action, u32 flags)
{
    struct trap_remove_state *state = &trap_remove_state;
    u8 *p = (u8 *)U32(hunter, H_PLAYER), *manager = shell_manager_4u;
    u8 *trap = (u8 *)state->trap;

    if (state->hunter != hunter || trap == 0 || p == 0)
        return hunter_act_start(hunter, group, action, flags);
    state->hunter = 0;
    state->trap = 0;
    if (manager != 0 && still_armed(hunter, trap, manager))
        shell_raise_state_4u(manager, trap, STATE_END);
    U8(p, P_PHASE) = U8(p, P_PHASE) + 1;
    return 0;
}

void trap_remove_cue(void *hunter)
{
    u8 *p = (u8 *)U32(hunter, H_PLAYER), *pw = (u8 *)U32(hunter, H_WORK);

    balloon_decide(hunter);
    if (p == 0 || pw == 0)
        return;
    forget_stale(hunter, p);
    if (U8(pw, W_PICK_CAN) == 0 && removable(hunter, p, pw, shell_manager_4u) != 0) {
        U8(pw, W_PICK_CAN) = CUE_KIND;
        U8(pw, W_PICK) = CUE_KIND;
    }
}

/* the gate's call while the row is off: the game's balloon, and a removal cut short is forgotten all the same */
void trap_remove_cue_off(void *hunter)
{
    u8 *p = (u8 *)U32(hunter, H_PLAYER);

    balloon_decide(hunter);
    if (p != 0)
        forget_stale(hunter, p);
}

void trap_remove_fill(void *hunter, u8 *request)
{
    u8 *pw;

    balloon_fill(hunter, request);
    if (hunter == 0 || (pw = (u8 *)U32(hunter, H_WORK)) == 0 || U8(pw, W_PICK) != CUE_KIND)
        return;
    U32(request, REQ_COLOR) = item_color(item_control, CUE_COLOR);
    U8(request, REQ_ICON) = CUE_ICON;
    U8(request, REQ_CROSS) = 1;
    U8(request, REQ_BUTTON) |= BUTTON_A;
    U8(request, REQ_COUNT) = 0;
}
