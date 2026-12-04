/* Autotarget: the camera keeps following the monster the Target Cam has chosen, and the shots of the bowguns and the
 * Bow turn to it (option autotarget; interface/autotarget/autotarget.py).
 *
 * The way of Heavenfall for Android's lock-on (its port's hooks.cpp: LockOnStep, LockShotStep, BowAimStep), with the
 * game's own frame times instead of a clock and only the Target Cam's monster (the game's: sMhCamera + 0xED5, chosen
 * with L, the touch screen's Target Cam or the Lock-On row's L + Up):
 *
 *   autotarget_turn(camera, input, flags)   instead of FUN_00c009ac's call of FUN_00bfd028 (sMhCamera::turnByInput,
 *       the quest camera's; through the START menu's gate gate_autotarget_turn). It makes the call the quest camera
 *       made before the patch (autotarget_data.chain: Better Camera's gate or entry, or FUN_00bfd028 itself), so the
 *       D-pad, the C-stick and Better Camera turn the camera as before; their turn (the input's angles changed by the
 *       call) is a turn by hand, after which the camera stays where the player turned it for `after_turn`. Then, with
 *       a monster to follow, it turns the input's yaw and pitch a part of the way toward it each frame: the part
 *       1 - e^(-frame / ease), less of it right under the monster (from `near_start` to `near_end` away), the pitch
 *       aimed from `eye` above the hunter to `aim` above the monster, upward toward `up_soft` and never past it. The
 *       quest camera's rig turns by as much, so the turn shows in the same frame instead of being eased in again.
 *       With the row at Horizontal only (autotarget_data.option's value) only the yaw follows: the pitch is the
 *       player's, and a tilt by hand pauses nothing.
 *   autotarget_hunter(hunter)   instead of the hunter loop's call of FUN_00b17260 (the hunter's update, before its
 *       input step FUN_00b1cdf0; through gate_autotarget_hunter). For the hunter this console plays while the camera
 *       follows a monster:
 *       - a bowgun drawn: its shot (A) turns the hunter to the monster from the press until `shot_after` after the
 *         button is let go, so the shell leaves toward it. The player's own aim (R held), a crouching fire (X), a dodge
 *         (B), a sheathe (Y) or a turn by hand within `after_turn` leave it alone; with the circle pad pushed the
 *         hunter turns at the press, then only through `shot_leave` after the button is let go.
 *       - the Bow: as the draw's button (X, or R with the game's Bow Controls at R) is let go and through the shot's
 *         first `bow_shot`, the hunter faces the monster (within `range`; after the press, the frames until the shot
 *         only with the circle pad let be). With the camera turned by hand since `hand_before` before the draw (the
 *         player's own aim), only a monster within `aim_cone` of the camera's look; otherwise the hunter faces the
 *         camera's look. Never during the draw itself nor in the aiming mode (the Bow raised other than by a draw or a
 *         shot).
 *       Then it makes the game's call. The facing written is the one the game turns the hunter by (hunter + 0xA350,
 *       the weapon work's + 0xB0) and its two copies; the game's own messages carry it to the other consoles.
 *
 * The monster followed: the Target Cam's (FUN_00bfeadc), not dead or captured (FUN_0094d7a8) and in the hunter's area.
 * With none chosen, or that one away, nothing follows and nothing turns. State in autotarget_state (the extension's
 * variables); tuning in autotarget_data (curated autotarget.json).
 *
 * Build: tools/build/build_code_space.py (arm-none-eabi-gcc, linked with autotarget.ld where it places the block); the
 * game functions and variables are named in blocks.py GAME_SYMBOLS.
 */

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef short s16;

/* The hunter */
#define HUNTER_TIME       0x14      /* float: the hunter's frame time, 1.0 for 1/60 s */
#define HUNTER_ACTION     0x244     /* u16: the hunter's action (the Bow's below) */
#define HUNTER_WORK       0xE30     /* the hunter's work: + 0x10 its position (x, y, z) */
#define WORK_POINT        0x10
#define HUNTER_FACING     0xA350    /* u16: the facing the game turns the hunter by (the weapon work's + 0xB0) */
#define HUNTER_FACING_ONE 0xD24     /* u16: its copies, which the game makes from it every frame */
#define HUNTER_FACING_TWO 0xE5C

/* A monster */
#define MONSTER_POINT     0xD00     /* floats: its position (x, y, z) */
#define MONSTER_INFO      0xE28     /* its info: + 0x14C its area */
#define INFO_AREA         0x14C

/* sMhCamera */
#define CAMERA_HUNTER     0xE18     /* the hunter it follows */
#define CAMERA_FRAME      0xE2C     /* float: the frame's time, 1.0 for 1/60 s */
#define CAMERA_TARGET     0xED5     /* u8: the Target Cam's monster, the n-th large one (0 none) */
#define CAMERA_RIG        0xE40     /* the quest camera's rig */
#define CAMERA_MAIN       0xE80     /* the quest camera's input (FUN_00c009ac) */
#define CAMERA_FORCED     0xF44     /* u8: the quest camera's rig follows other angles and its input is overwritten */

/* An input of FUN_00bfd028 and the rig's angles */
#define INPUT_PITCH       0x08      /* u32: a u16 angle, within +-PITCH_LIMIT */
#define INPUT_YAW         0x0C      /* u32: a u16 angle: the camera's place round the hunter (its look + 0x8000) */
#define RIG_PITCH         0x80
#define RIG_YAW           0x84
#define RIG_PITCH_COPY    0x88
#define RIG_YAW_COPY      0x8C
#define PITCH_LIMIT       0x3F00    /* FUN_00bfd028's limit, both ways */
#define HALF_TURN         0x8000

/* sGameControl */
#define CONTROL_AREA      0xC90     /* u32: the hunter's area */
#define BOW_CONTROLS      0x78      /* u8: the game's Bow Controls (settings byte 0x14): 1 when R draws */
#define BOW_R             1

/* The pad (*pad_control): the raw buttons held */
#define PAD_HELD          0x8C
#define BUTTON_R          0x200
#define BUTTON_X          0x1000
#define BUTTON_A          0x2000
#define BUTTON_B          0x4000
#define BUTTON_Y          0x8000
#define CIRCLE_PAD        0xFF0000  /* the circle pad's directions */
#define FIRE              BUTTON_A
#define OTHERS            (BUTTON_X | BUTTON_B | BUTTON_Y | BUTTON_R)

/* The Bow's actions (HUNTER_ACTION) */
#define BOW_AIMING        0x565     /* the Bow raised: the aiming mode, and a moment after each shot */
#define BOW_DRAW          0x569     /* charging */
#define BOW_DRAW_WALK     0x505     /* charging with the circle pad pushed */
#define BOW_SHOT          0x573     /* the shot that ends a draw */
#define BOW_SHOT_CHARGED  0x56C     /* a charged one */
#define BOW_SHOT_NEXT     0x576     /* the next one of a chain */

#define GUNNER_BOWGUN     0         /* FUN_00d04dd4's kinds: the bowguns, the Bow */
#define GUNNER_BOW        2
#define LONGEST_WAIT      1.0e7f    /* the ticks counted at most (a turn by hand long ago) */
#define LONGEST_DRAW      1.0e6f    /* a draw's ticks counted at most: below LONGEST_WAIT */

struct autotarget_data {            /* autotarget.py data_block */
    float ease;                     /* the camera's time constant toward the monster, in ticks (1/60 s) */
    float longest_frame;            /* the frame's time taken at most, in ticks */
    float up_soft;                  /* the pitch upward reaches toward this angle (units), never past it */
    float eye;                      /* the pitch's line: from this high above the hunter's feet */
    float aim;                      /* to this high above the monster's */
    float near_start;               /* the camera holds still under the monster up to this distance, */
    float near_end;                 /* and turns all its part from this one */
    float after_turn;               /* ticks after a turn by hand the camera stays where the player turned it */
    float range;                    /* the Bow turns to a monster nearer than this */
    float shot_after;               /* ticks after a bowgun's fire button is let go the hunter still faces it */
    float shot_leave;               /* of those, the ticks it faces it with the circle pad pushed */
    float bow_shot;                 /* the ticks of a Bow's shot the hunter faces it */
    float hand_before;              /* ticks before a draw a turn by hand counts as the player's aim */
    float aim_cone;                 /* the player's aim: a monster within this angle (units) of the camera's look */
    u32 chain;                      /* the call FUN_00c009ac made before the patch (enum chain) */
    u32 option;                     /* the row's number in Mod Settings (NO_OPTION: none, both ways) */
};

#define NO_OPTION         0xFF      /* autotarget.py NO_OPTION */
#define HORIZONTAL_ONLY   2         /* the row's value (autotarget.py HORIZONTAL_ONLY): the pitch stays the player's */

enum chain { CHAIN_GAME, CHAIN_GATE, CHAIN_ENTRY };    /* autotarget.py CHAINS */

struct autotarget_state {
    float calm;                     /* the ticks since the camera was last turned by hand */
    u32 was;                        /* the pad's buttons held at the last step */
    float fired;                    /* the ticks since a bowgun's fire button was last held */
    u8 armed;                       /* a bowgun's shot turns the hunter to the monster */
    u8 aiming;                      /* the Bow's aiming mode is up */
    u8 let_go;                      /* the draw's button was let go: the shot comes */
    u8 chosen;                      /* the shot's way was chosen */
    u8 target;                      /* the shot faces the monster followed, */
    u8 has_aim;                     /* else the camera's look, `aim` */
    u16 last;                       /* the hunter's action at the last step */
    u16 aim;
    u16 spare;
    float draw;                     /* the ticks since the draw began */
    float shot;                     /* the ticks of the shot left to face */
};

_Static_assert(sizeof(struct autotarget_data) == DATA_SIZE, "blocks.py AUTOTARGET_DATA_SIZE");
_Static_assert(sizeof(struct autotarget_state) <= STATE_SIZE, "blocks.py AUTOTARGET_STATE_SIZE");

extern const struct autotarget_data autotarget_data;
extern struct autotarget_state autotarget_state;
extern u8 *const game_control;                      /* the variable holding sGameControl */
extern u8 *const camera_control;                    /* the variable holding sCamera */
extern u8 *const pad_control;                       /* the variable holding the pad object */
extern const volatile u8 mod_options_state[];       /* interface/mod_settings/mod_options.c: values[] first */

/* Game functions */
u8 *target_monster(u8 *camera);                     /* FUN_00bfeadc: the Target Cam's monster (0 none) */
u32 enemy_out_of_action(u8 *monster);               /* FUN_0094d7a8: 1 when it is dead or captured */
__attribute__((pcs("aapcs-vfp"))) u32 angle_of(float x, float z);   /* FUN_00568c8c: the u16 angle of (x, z) */
u32 is_gunner(u8 *hunter, u32 kind);                /* FUN_00d04dd4: a bowgun (kind 0), the Bow (2) */
u32 hunter_is_local(u8 *hunter);                    /* FUN_00d04fbc: the hunter this console plays */
u32 weapon_drawn(u8 *hunter);                       /* FUN_00b08520: 1 while the weapon is drawn */
void hunter_update(u8 *hunter, u32 one, u32 two, u32 three);    /* FUN_00b17260: the hunter's update */
u32 camera_turn_by_input(u8 *camera, u8 *input, u32 flags);    /* FUN_00bfd028 (sMhCamera::turnByInput) */
/* Better Camera's: its gate (interface/mod_settings/mod_options_stub.s) and its entry (gameplay/modern_camera) */
u32 gate_modern_turn(u8 *camera, u8 *input, u32 flags);
u32 modern_camera_turn(u8 *camera, u8 *input, u32 flags);

#define U32(p, off) (*(volatile u32 *)((p) + (off)))
#define U16(p, off) (*(volatile u16 *)((p) + (off)))
#define U8(p, off)  (*(volatile u8 *)((p) + (off)))
#define F32(p, off) (*(volatile float *)((p) + (off)))

static int finite(float x)
{
    return x - x == 0.0f;           /* false for an infinity and a NaN */
}

static float root(float x)
{
    float r;

    __asm__("vsqrt.f32 %0, %1" : "=t"(r) : "t"(x));
    return r;
}

/* The nearest whole number, halves away from zero */
static int round_int(float x)
{
    return (int)(x >= 0.0f ? x + 0.5f : x - 0.5f);
}

/* e^-x for x not below 0: the series of a part of it, squared back */
static float exp_neg(float x)
{
    float sum = 1.0f, term = 1.0f;
    int halvings = 0, n;

    if (!(x > 0.0f))
        return 1.0f;
    if (x > 80.0f)
        return 0.0f;
    while (x > 0.25f) {
        x *= 0.5f;
        ++halvings;
    }
    for (n = 1; n <= 6; ++n) {
        term *= -x / (float)n;
        sum += term;
    }
    while (halvings-- > 0)
        sum *= sum;
    return sum;
}

/* tanh(x) for x not below 0 */
static float tanh_up(float x)
{
    float e = exp_neg(2.0f * x);

    return (1.0f - e) / (1.0f + e);
}

static float frame_of(float time, const struct autotarget_data *data)
{
    if (!(time > 0.0f))
        return 0.0f;
    return time < data->longest_frame ? time : data->longest_frame;
}

static u32 add_pitch(u32 pitch, int step)
{
    int value = (s16)pitch + step;

    if (value > PITCH_LIMIT)
        value = PITCH_LIMIT;
    if (value < -PITCH_LIMIT)
        value = -PITCH_LIMIT;
    return (u32)value & 0xFFFF;
}

static int signed_angle(u32 angle)
{
    return (s16)(angle & 0xFFFF);
}

/* The Target Cam's monster, when the camera can follow it: chosen, not dead or captured, in the hunter's area */
static u8 *followed(u8 *camera)
{
    u8 *monster, *info, *control = game_control;

    if (camera == 0 || U8(camera, CAMERA_TARGET) == 0 || control == 0)
        return 0;
    monster = target_monster(camera);
    if (monster == 0 || enemy_out_of_action(monster))
        return 0;
    info = (u8 *)U32(monster, MONSTER_INFO);
    if (info == 0 || U8(info, INFO_AREA) != U32(control, CONTROL_AREA))
        return 0;
    return monster;
}

/* The row's value is Horizontal only: the camera turns sideways alone, its pitch the player's */
static int horizontal_only(void)
{
    u32 option = autotarget_data.option;

    return option != NO_OPTION && mod_options_state[option] == HORIZONTAL_ONLY;
}

/* The quest camera a part of the way toward the monster (sideways alone with `flat`) */
static void follow(u8 *camera, u8 *input, int by_hand, int flat)
{
    const struct autotarget_data *data = &autotarget_data;
    struct autotarget_state *state = &autotarget_state;
    float frame = frame_of(F32(camera, CAMERA_FRAME), data), hx, hy, hz, mx, my, mz, dx, dz, distance, near, part;
    u8 *hunter, *work, *monster, *rig = camera + CAMERA_RIG;
    int yaw_now, yaw, pitch_now, pitch_to, pitch;

    if (by_hand)
        state->calm = 0.0f;
    else if (state->calm < LONGEST_WAIT)
        state->calm += frame;
    if (frame == 0.0f || U8(camera, CAMERA_FORCED) != 0 || state->calm < data->after_turn)
        return;
    monster = followed(camera);
    hunter = (u8 *)U32(camera, CAMERA_HUNTER);
    work = hunter ? (u8 *)U32(hunter, HUNTER_WORK) : 0;
    if (monster == 0 || work == 0)
        return;
    hx = F32(work, WORK_POINT);
    hy = F32(work, WORK_POINT + 4);
    hz = F32(work, WORK_POINT + 8);
    mx = F32(monster, MONSTER_POINT);
    my = F32(monster, MONSTER_POINT + 4);
    mz = F32(monster, MONSTER_POINT + 8);
    dx = hx - mx;
    dz = hz - mz;
    distance = root(dx * dx + dz * dz);
    if (!finite(distance) || !finite(hy) || !finite(my))
        return;
    near = (distance - data->near_start) / (data->near_end - data->near_start);
    if (near < 0.0f)
        near = 0.0f;
    if (near > 1.0f)
        near = 1.0f;
    part = (1.0f - exp_neg(frame / data->ease)) * near;
    yaw_now = (int)(U32(input, INPUT_YAW) & 0xFFFF);
    yaw = round_int((float)signed_angle(angle_of(dx, dz) - (u32)yaw_now) * part);
    pitch_now = signed_angle(U32(input, INPUT_PITCH));
    pitch_to = signed_angle(angle_of(-(hy + data->eye - (my + data->aim)), distance));
    if (pitch_to > PITCH_LIMIT)
        pitch_to = PITCH_LIMIT;
    if (pitch_to < -PITCH_LIMIT)
        pitch_to = -PITCH_LIMIT;
    if (pitch_to > 0)               /* up: toward the soft limit, never past it */
        pitch_to = round_int(data->up_soft * tanh_up((float)pitch_to / data->up_soft));
    pitch = flat ? 0 : round_int((float)(pitch_to - pitch_now) * part);
    if (yaw == 0 && pitch == 0)
        return;
    U32(input, INPUT_YAW) = (u32)(yaw_now + yaw) & 0xFFFF;
    U32(input, INPUT_PITCH) = add_pitch(U32(input, INPUT_PITCH), pitch);
    U32(rig, RIG_YAW) = (U32(rig, RIG_YAW) + (u32)yaw) & 0xFFFF;
    U32(rig, RIG_YAW_COPY) = (U32(rig, RIG_YAW_COPY) + (u32)yaw) & 0xFFFF;
    U32(rig, RIG_PITCH) = add_pitch(U32(rig, RIG_PITCH), pitch);
    U32(rig, RIG_PITCH_COPY) = add_pitch(U32(rig, RIG_PITCH_COPY), pitch);
}

/* The quest camera's turn as before the patch (the gate's way while the option is off) */
__attribute__((used)) u32 autotarget_game_turn(u8 *camera, u8 *input, u32 flags)
{
    switch (autotarget_data.chain) {
    case CHAIN_GATE:
        return gate_modern_turn(camera, input, flags);
    case CHAIN_ENTRY:
        return modern_camera_turn(camera, input, flags);
    default:
        return camera_turn_by_input(camera, input, flags);
    }
}

__attribute__((used, section(".text.entry"))) u32 autotarget_turn(u8 *camera, u8 *input, u32 flags)
{
    u32 pitch = U32(input, INPUT_PITCH), yaw = U32(input, INPUT_YAW);
    u32 result = autotarget_game_turn(camera, input, flags);
    int flat = horizontal_only();

    /* a turn by hand pauses the following; with Horizontal only a tilt is the player's own and pauses nothing */
    if (input == camera + CAMERA_MAIN)
        follow(camera, input, (!flat && U32(input, INPUT_PITCH) != pitch) || U32(input, INPUT_YAW) != yaw, flat);
    return result;
}

/* ----- the shots ------------------------------------------------------------------------------------------------ */

static void set_facing(u8 *hunter, u32 facing)
{
    U16(hunter, HUNTER_FACING) = (u16)facing;
    U16(hunter, HUNTER_FACING_ONE) = (u16)facing;
    U16(hunter, HUNTER_FACING_TWO) = (u16)facing;
}

/* The way from the hunter to the monster (dx, dz, its square in `square`); 0 when either is nowhere */
static int way_to(u8 *hunter, u8 *monster, float *dx, float *dz, float *square)
{
    u8 *work = (u8 *)U32(hunter, HUNTER_WORK);

    if (work == 0 || monster == 0)
        return 0;
    *dx = F32(monster, MONSTER_POINT) - F32(work, WORK_POINT);
    *dz = F32(monster, MONSTER_POINT + 8) - F32(work, WORK_POINT + 8);
    *square = *dx * *dx + *dz * *dz;
    return finite(*square);
}

/* The hunter turned to face the monster; 0 when it can't be (nowhere, or right on it) */
static int face_monster(u8 *hunter, u8 *monster)
{
    float dx, dz, square;

    if (!way_to(hunter, monster, &dx, &dz, &square) || square < 1.0f)
        return 0;
    set_facing(hunter, angle_of(dx, dz));
    return 1;
}

static int bow_draw(u32 action)
{
    return action == BOW_DRAW || action == BOW_DRAW_WALK;
}

static int bow_shot(u32 action)
{
    return action == BOW_SHOT || action == BOW_SHOT_CHARGED || action == BOW_SHOT_NEXT;
}

static void bow_forget(struct autotarget_state *state)
{
    state->let_go = 0;
    state->chosen = 0;
    state->target = 0;
    state->has_aim = 0;
}

/* The way of the shot, chosen as the draw is let go (or at the shot): the monster followed, within `range` and, when
   the player aimed with the camera, within `aim_cone` of its look; else, when aimed, the camera's look */
static void bow_choose(u8 *hunter, u8 *camera, u8 *monster, const struct autotarget_data *data,
                       struct autotarget_state *state)
{
    u32 look = (U32(camera, CAMERA_RIG + RIG_YAW_COPY) + HALF_TURN) & 0xFFFF;
    int aimed = state->calm <= state->draw + data->hand_before, off;
    float dx, dz, square;

    state->chosen = 1;
    state->target = 0;
    state->has_aim = 0;
    if (monster == 0)
        return;                     /* nothing followed: the game's own shot */
    if (way_to(hunter, monster, &dx, &dz, &square) && square >= 1.0f && square < data->range * data->range) {
        off = signed_angle(angle_of(dx, dz) - look);
        if (off < 0)
            off = -off;
        if (!aimed || (float)off <= data->aim_cone) {
            state->target = 1;
            face_monster(hunter, monster);
            return;
        }
    }
    if (aimed) {                    /* the player aimed elsewhere: the arrow goes where the camera looks */
        state->has_aim = 1;
        state->aim = (u16)look;
        set_facing(hunter, look);
    }
}

static void bow_step(u8 *hunter, u8 *camera, u32 held, float frame)
{
    const struct autotarget_data *data = &autotarget_data;
    struct autotarget_state *state = &autotarget_state;
    u32 action = U16(hunter, HUNTER_ACTION), last = state->last, button;
    u8 *control = game_control, *monster;
    int letting_go, facing;

    if (state->draw < LONGEST_DRAW)
        state->draw += frame;
    if (action != last) {
        if (action == BOW_AIMING && !bow_draw(last) && !bow_shot(last))
            state->aiming = 1;
        else if (action != BOW_AIMING && !bow_draw(action) && !bow_shot(action))
            state->aiming = 0;
        if (bow_draw(action) && !bow_draw(last)) {
            state->draw = 0.0f;
            bow_forget(state);
        }
        state->shot = bow_shot(action) && !state->aiming ? data->bow_shot : 0.0f;
        if (!bow_shot(action) && !bow_draw(action))
            bow_forget(state);
        state->last = (u16)action;
    }
    if (state->aiming)
        return;
    button = control != 0 && U8(control, BOW_CONTROLS) == BOW_R ? BUTTON_R : BUTTON_X;
    letting_go = bow_draw(action) && !state->let_go && !(held & button);
    if (letting_go)
        state->let_go = 1;
    facing = state->shot > 0.0f || (bow_draw(action) && state->let_go && (letting_go || !(held & CIRCLE_PAD)));
    if (state->shot > 0.0f)
        state->shot -= frame;
    if (!facing)
        return;
    monster = followed(camera);
    if (!state->chosen) {
        bow_choose(hunter, camera, monster, data, state);
        return;
    }
    if (state->target)
        face_monster(hunter, monster);
    else if (state->has_aim)
        set_facing(hunter, state->aim);
}

static void bowgun_step(u8 *hunter, u8 *camera, u32 held, u32 pressed, float frame)
{
    const struct autotarget_data *data = &autotarget_data;
    struct autotarget_state *state = &autotarget_state;
    u8 *monster;
    int by_hand;

    if (!is_gunner(hunter, GUNNER_BOWGUN) || weapon_drawn(hunter) != 1 || (monster = followed(camera)) == 0) {
        state->armed = 0;
        return;
    }
    by_hand = state->calm < data->after_turn;
    if (pressed & FIRE)
        state->armed = !(held & OTHERS) && !by_hand;
    if (held & FIRE)
        state->fired = 0.0f;
    else if (state->fired < LONGEST_WAIT)
        state->fired += frame;
    if ((pressed & OTHERS) || by_hand)
        state->armed = 0;           /* the player's own: an aim, a coating, a dodge, a turn by hand */
    if (state->armed && !(held & FIRE) && state->fired >= data->shot_after)
        state->armed = 0;           /* the shot is over */
    if (!state->armed)
        return;
    /* drawn and walking: the circle pad's way; the press itself and the shot after it are toward the monster */
    if ((held & CIRCLE_PAD) && ((held & FIRE) ? !(pressed & FIRE) : state->fired >= data->shot_leave))
        return;
    face_monster(hunter, monster);
}

__attribute__((used)) void autotarget_hunter(u8 *hunter, u32 one, u32 two, u32 three)
{
    struct autotarget_state *state = &autotarget_state;
    u8 *camera = camera_control, *pad = pad_control;

    if (hunter != 0 && hunter_is_local(hunter) && pad != 0) {
        u32 held = U32(pad, PAD_HELD), pressed = held & ~state->was;
        float frame = frame_of(F32(hunter, HUNTER_TIME), &autotarget_data);

        state->was = held;
        if (camera == 0 || (u8 *)U32(camera, CAMERA_HUNTER) != hunter) {
            state->armed = 0;
            state->last = 0;
            state->aiming = 0;
            state->shot = 0.0f;
            bow_forget(state);
        } else {
            if (is_gunner(hunter, GUNNER_BOW)) {
                bow_step(hunter, camera, held, frame);
            } else {
                state->last = 0;
                state->aiming = 0;
                state->shot = 0.0f;
                bow_forget(state);
            }
            bowgun_step(hunter, camera, held, pressed, frame);
        }
    }
    hunter_update(hunter, one, two, three);
}
