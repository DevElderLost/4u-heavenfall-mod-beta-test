/* Village story cutscenes played together online: the state machine. Plain C: no game call, no game address. The game
glue (story_cutscenes.c) feeds it what the
 * game shows and does what it asks; the tests compile it on the PC (tests/gameplay/story_cutscenes/).
 *
 * One machine per console. The quest's host (gm + 0x2E, read every frame) makes every decision and tells it: which
 * cutscenes are kept and who counts (DECIDE), who found the current one (GATHER) and when it starts (START). The other
 * consoles take those notes from the host only and follow them; each tells the others its own state (SEEN, READY,
 * STATUS), when it takes no part in a cutscene (OUT) and when its quest ends (ABORT, it then counts as gone). A note
 * that did not arrive is recovered by sending again what is idempotent: a console that waits for the decision sends
 * its SEEN again; every console answers the first SEEN it hears from a member with its own SEEN; the host answers a
 * SEEN or a GATHER_REQ heard after its decision with the decision, GATHER and START again, and a console that becomes
 * host sends them again. A console applies what it sends itself as it sends it.
 *
 * The quest players are numbered as the game numbers them (0 to count - 1, gm + 0x2F our own); the cutscenes by the
 * event player's slot they are queued in (0 to 3: "the cutscene's number in this quest").
 *
 * PC port: plain C.
 */
#ifndef STORY_MACHINE_H
#define STORY_MACHINE_H

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define STORY_PLAYERS 4
#define STORY_SLOTS 4
#define STORY_NONE 0xFF
#define STORY_OUTBOX 8
#define STORY_EARLY 16              /* notes for later: SEEN heard before the begin, those of a cutscene to come */

/* The phases */
#define STORY_OFF 0                 /* the game's own behaviour: not begun, every cutscene played or dropped, or apart */
#define STORY_COLLECT 1             /* the members' SEEN are awaited (the host), the host's decision (the others) */
#define STORY_WAIT 2                /* the current cutscene: a member who has not seen it is awaited in its area */
#define STORY_GATHER 3              /* GATHER: every member goes to the area, loads the cutscene and holds it */
#define STORY_PLAY 4                /* START: the cutscene plays on every console */

/* The message's kinds (story_message.h carries them) */
#define STORY_SEEN 1                /* value bit 0: this member's save has seen the cutscene; bit 1 (STORY_SEEN_ANSWER):
                                       sent in answer to a member heard for the first time, not answered again */
#define STORY_GATHER_REQ 2          /* a member who has not seen it is in its area (about: that member, the finder) */
#define STORY_GATHER_KIND 3         /* the host: every member to the area (about: the finder) */
#define STORY_READY 4               /* this member's cutscene is loaded and held */
#define STORY_START 5               /* the host: play (about: the finder; value: the members it starts without) */
#define STORY_ABORT 6               /* its sender's quest ends: it leaves every cutscene of the quest (gone) */
#define STORY_STATUS 7              /* value: where this member is (STORY_TRAVELLING to STORY_THERE) */
#define STORY_DECIDE 8              /* the host's decision for a cutscene: value its members who have not seen it (bits
                                       0-3) and the members who count (bits 4-7); 0: dropped (or done on the host) */
#define STORY_OUT 9                 /* this member takes no part in the cutscene (it had dropped it): not awaited */
#define STORY_KINDS 9
#define STORY_SEEN_ANSWER 2         /* SEEN's value bit: an answer */

/* A member's status during the gathering */
#define STORY_TRAVELLING 1          /* not in the area yet (walking, or waiting for a safe moment to be moved) */
#define STORY_CART 2                /* fainted, in the cart */
#define STORY_LOADING 3             /* an area change is being made */
#define STORY_THERE 4               /* in the cutscene's area */

/* story_machine.apart */
#define STORY_APART_NO_DECISION 1   /* no decision came from the host: the quest's cutscenes are the game's own here */
#define STORY_APART_ENDED 2         /* our quest ended: every cutscene left dropped */

/* story_machine.alone: this console plays the current cutscene apart from the others */
#define STORY_ALONE_LATE 1          /* START came while we were not ready: we see it on arrival */
#define STORY_ALONE_NO_START 2      /* no START came (the host left with it unsent): played here alone */

/* story_machine.resend: the host's notes to send again */
#define STORY_RESEND_DECISION 1     /* DECIDE for every cutscene */
#define STORY_RESEND_GATHER 2       /* GATHER of the current cutscene, and START once it started */
#define STORY_RESEND_SEEN 4         /* any console: our SEEN for every cutscene, as an answer (a member heard for the
                                       first time may have missed ours: a full inbox during its load) */

struct story_slot {                 /* a queued cutscene: its descriptor's event, area and type */
    u16 event;
    u8 area, type;
};

struct story_note {                 /* what a message says, past its checks (story_message.c) */
    u8 kind, about, number, value;
    u8 from, door;                  /* the finder's previous area and door (GATHER_REQ, GATHER, START) */
    u8 area;                        /* the cutscene's area, E */
    u8 player;                      /* the quest player who sent it */
    u16 event, pad;
    u32 quest;
};

struct story_inputs {               /* what the game shows this frame (story_tick) */
    u8 host;                        /* the quest's host: gm + 0x2E */
    u8 connected;                   /* a bit per quest player still in the session (ours always) */
    u8 status;                      /* ours: STORY_TRAVELLING to STORY_THERE */
    u8 trigger;                     /* ours: in the current cutscene's area, where the game would start it now */
    u8 from, door;                  /* ours: the previous area and the door we came in by (gm + 0xC98, gm + 0xC9C) */
    u8 ending;                      /* the quest ends (FUN_006b4014(quest, 0)) */
    u8 elapsed;                     /* the game's time since the last tick, in 60ths of a second (the limits' unit) */
};

struct story_machine {
    u32 quest;                      /* the quest begun (0: none) */
    struct story_slot slot[STORY_SLOTS];
    u8 all;                         /* the story slots queued at the load: a bit per slot */
    u8 left;                        /* those still to play */
    u8 phase, current;              /* STORY_*; the slot of the cutscene handled now */
    u8 count, own, host, gone;      /* quest players, ours, the host, those who left (a bit each) */
    u8 known[STORY_SLOTS];          /* per slot: a bit per quest player whose SEEN counts (the decision's members) */
    u8 seen[STORY_SLOTS];           /* per slot: a bit per quest player whose save has seen it */
    u8 requests, first;             /* the current cutscene's GATHER_REQ (a bit each), the first one the host had */
    u8 req_from[STORY_PLAYERS], req_door[STORY_PLAYERS];
    u8 finder, finder_from, finder_door, gathered;
    u8 ready, late, started, asked; /* READY bits; those past the safety limit; START had; our GATHER_REQ sent */
    u8 status[STORY_PLAYERS];
    u8 sent_status, stage_slot;     /* our status last sent; the slot whose staging waits for the decision */
    u16 clock;                      /* the game's time in this phase (since the begin, then since GATHER), in 60ths of
                                       a second: the inputs' `elapsed` added up, so as long at 30 or 60 frames a second */
    u16 stage_limit, safety_limit;  /* 60ths of a second (curated story_cutscenes.json) */
    u16 retry;                      /* COLLECT, not the host: the clock at which our SEEN goes out again */
    /* The decision */
    u8 heard;                       /* a bit per quest player whose SEEN of this run arrived: only then its other
                                       notes count (a note of an earlier run comes before its new SEEN) */
    u8 saw;                         /* the slots our save has seen (a bit each) */
    u8 decided;                     /* a bit per slot whose decision is had */
    u8 played;                      /* a bit per slot whose cutscene ended here */
    u8 absent[STORY_SLOTS];         /* per slot: a bit per quest player who takes no part in it (OUT) */
    u8 out_due, out_sent;           /* slots whose OUT is to go out; those whose OUT went out */
    u8 resend;                      /* STORY_RESEND_*: the notes to send again */
    u8 without;                     /* the members the current cutscene started without (START's value) */
    u8 alone;                       /* STORY_ALONE_*: this console plays the current cutscene apart; 0 with the others */
    u8 apart;                       /* STORY_APART_*: this console takes no more part in the quest's cutscenes */
    u8 replaying, again;            /* the notes for later are being taken again; a new cutscene came meanwhile */
    /* What the glue does (it clears each after doing it) */
    u8 do_stage;                    /* stage the slot stage_slot now (the staging waited for the decision) */
    u8 do_drop;                     /* slots whose queue byte to clear (a bit each) */
    u8 do_advance;                  /* slots whose small-monster switch to make now (every member had seen them) */
    u8 do_release;                  /* START: show the hidden monsters, clear the skip vote, let the cutscene go */
    u8 do_free;                     /* slots whose hidden monsters to show and let go (abandoned, aborted) */
    u8 outs;                        /* messages to send: out[0 .. outs) */
    u8 early_count;
    u8 seen_again;                  /* slots whose SEEN went out again: a decision kept them without us */
    struct story_note out[STORY_OUTBOX];
    struct story_note early[STORY_EARLY];
};

/* Back to nothing: OFF, no quest. The SEEN heard early for the quest `keep_quest` stay (0: none stays). */
void story_reset(struct story_machine *m, u32 keep_quest);

/* At the quest's load, this console's story cutscenes: `all` the queued slots (a bit each) with their `slot` entries,
   `own_seen` those our save has seen. Sends our SEEN for each and takes those heard early. */
void story_begin(struct story_machine *m, u32 quest, u32 count, u32 own, u32 host, const struct story_slot *slot,
                 u32 all, u32 own_seen, u32 stage_limit, u32 safety_limit);

/* A message from another member, past story_message.c's checks. A note heard before this run's begin, or of another
   quest, is kept for later (story_reset keeps those of the quest begun); the host's notes (DECIDE, GATHER, START) count
   from the host only (from another member they wait for a host change), and a member's other notes only once its SEEN
   of this run arrived. */
void story_hear(struct story_machine *m, const struct story_note *n);

/* Once a frame in the quest, from the begin on (also once every cutscene is done: the host still answers a member
   behind); the limits count the inputs' `elapsed`, the game's time, not the ticks */
void story_tick(struct story_machine *m, const struct story_inputs *in);

/* The game would stage the monsters of slot `slot` now: 1 let it, 0 not (it waits for the decision, or that cutscene is
   dropped). A slot that is no story slot of ours: 1. */
u32 story_stage_now(struct story_machine *m, u32 slot);

/* The game would test whether slot `slot` starts now: 1 answer "not now" (0) without the game's test, 0 let the game
   test it. */
u32 story_gate_closed(const struct story_machine *m, u32 slot);

/* Our save's "seen" for event `event` is to be read "not seen" (a cutscene of ours still to play) */
u32 story_hides_seen(const struct story_machine *m, u32 event);

/* The cutscene of slot `slot` is loaded and held here (the event player's state 3), each frame: 1 hold it, 0 let it go.
   Sends our READY once. */
u32 story_at_hold(struct story_machine *m, u32 slot);

/* The quest player whose hunter plays hunter 0 of slot `slot`'s cutscene on this console: the finder where our save
   has seen it, else ours */
u32 story_actor_player(const struct story_machine *m, u32 slot);

/* The monsters this console drives keep still (the gathering, and the cutscene until it ends here) */
u32 story_still(const struct story_machine *m);

/* Our hunter is to go to the current cutscene's area */
u32 story_wants_move(const struct story_machine *m);

/* Slot `slot`'s cutscene ended on this console */
void story_ended(struct story_machine *m, u32 slot);

/* A bit per quest player: 0 to count - 1 */
u32 story_players(const struct story_machine *m);

#endif
