/* Village story cutscenes played together online: the state machine (story_machine.h; docs/gameplay/
 * quest_cutscenes_online.md, "As built"). Plain C, no game call: the tests run it on the PC.
 *
 * A received value never indexes an array here: a cutscene's number, a player and a finder are compared with this
 * console's own numbers in a loop, and the loop's own counter is what is used.
 *
 * The network keeps each sender's messages in order (a reliable channel per member) and loses them only with a member
 * who leaves. So a member's note of an earlier run of the same quest comes before its SEEN of this run: its notes count
 * only once that SEEN arrived (`heard`).
 */

#include "story_machine.h"

#define ALL_SLOTS ((1u << STORY_SLOTS) - 1)

static u32 bit(u32 n)
{
    return n < 8 ? 1u << n : 0;
}

u32 story_players(const struct story_machine *m)
{
    return m->count >= STORY_PLAYERS ? (1u << STORY_PLAYERS) - 1 : (1u << m->count) - 1;
}

static u32 lowest(u32 bits)
{
    for (u32 n = 0; n < 8; n++)
        if (bits & bit(n))
            return n;
    return STORY_NONE;
}

static u32 room(const struct story_machine *m)
{
    return m->outs < STORY_OUTBOX ? STORY_OUTBOX - m->outs : 0;
}

/* The members slot `s` waits for: those the decision counts, still here, not out of it */
static u32 participants(const struct story_machine *m, u32 s)
{
    return m->known[s] & (u32)~m->absent[s] & (u32)~m->gone & story_players(m);
}

static void clear_cutscene(struct story_machine *m)
{
    m->requests = 0;
    m->first = STORY_NONE;
    m->finder = STORY_NONE;
    m->finder_from = m->finder_door = 0;
    m->gathered = m->ready = m->late = m->started = m->asked = 0;
    m->sent_status = 0;
    m->without = m->alone = 0;
    m->clock = 0;
    for (u32 p = 0; p < STORY_PLAYERS; p++)
        m->status[p] = m->req_from[p] = m->req_door[p] = 0;
}

void story_reset(struct story_machine *m, u32 keep_quest)
{
    struct story_note keep[STORY_EARLY];
    u32 kept = 0;
    u8 *raw = (u8 *)m;

    for (u32 i = 0; i < m->early_count && i < STORY_EARLY; i++)
        if (keep_quest != 0 && m->early[i].quest == keep_quest)
            keep[kept++] = m->early[i];
    for (u32 i = 0; i < sizeof(*m); i++)
        raw[i] = 0;
    m->current = m->first = m->finder = m->stage_slot = STORY_NONE;
    for (u32 i = 0; i < kept; i++)
        m->early[i] = keep[i];
    m->early_count = (u8)kept;
}

/* What every console does with a note, its own included: `s` the slot, `p` the sender (both this console's own
   numbers), the note's `about` already one of ours */
static void apply(struct story_machine *m, const struct story_note *n, u32 s, u32 p);

static void push(struct story_machine *m, u32 kind, u32 about, u32 s, u32 value, u32 from, u32 door)
{
    struct story_note n;

    n.kind = (u8)kind;
    n.about = (u8)about;
    n.number = (u8)s;
    n.value = (u8)value;
    n.from = (u8)from;
    n.door = (u8)door;
    n.area = s < STORY_SLOTS ? m->slot[s].area : 0;
    n.player = m->own;
    n.event = s < STORY_SLOTS ? m->slot[s].event : 0;
    n.pad = 0;
    n.quest = m->quest;
    if (m->outs < STORY_OUTBOX)
        m->out[m->outs++] = n;
    if (s < STORY_SLOTS)
        apply(m, &n, s, m->own);
}

/* ----- the notes for later ------------------------------------------------------------------------------------- */

static void forget(struct story_machine *m, u32 i)
{
    for (u32 k = i + 1; k < m->early_count && k < STORY_EARLY; k++)
        m->early[k - 1] = m->early[k];
    if (m->early_count > 0)
        m->early_count--;
}

/* A note kept for later: one place per sender, quest, cutscene and kind (the newer replaces the older, at the end, so
   the order stays the order heard); a sender's SEEN drops its other notes of the quest held before it (an earlier
   run's). Full: the oldest note of another quest than the one kept makes room (the quest run, else the new note's),
   else the oldest that is no SEEN, else the oldest; another quest's note never takes the place of the quest run's. */
static void keep_for_later(struct story_machine *m, const struct story_note *n)
{
    u32 victim = STORY_NONE, running = m->quest != 0 && m->apart != STORY_APART_ENDED;
    u32 keep = running ? m->quest : n->quest;

    for (u32 i = m->early_count; i-- > 0;) {
        const struct story_note *e = &m->early[i];

        if (i >= STORY_EARLY || e->player != n->player || e->quest != n->quest)
            continue;
        if ((e->kind == n->kind && e->number == n->number) || (n->kind == STORY_SEEN && e->kind != STORY_SEEN))
            forget(m, i);
    }
    if (m->early_count >= STORY_EARLY) {
        for (u32 i = 0; i < STORY_EARLY && victim == STORY_NONE; i++)
            if (m->early[i].quest != keep)
                victim = i;
        if (victim == STORY_NONE && n->quest != keep)
            return;
        for (u32 i = 0; i < STORY_EARLY && victim == STORY_NONE; i++)
            if (m->early[i].kind != STORY_SEEN)
                victim = i;
        forget(m, victim == STORY_NONE ? 0 : victim);
    }
    m->early[m->early_count++] = *n;
}

static void take(struct story_machine *m, const struct story_note *n);

/* This quest's notes for later, tried again in the order heard (those still for later are kept again); a new cutscene
   reached meanwhile tries them once more */
static void replay(struct story_machine *m)
{
    struct story_note again[STORY_EARLY];
    u32 count, kept;

    if (m->replaying) {
        m->again = 1;
        return;
    }
    m->replaying = 1;
    do {
        m->again = 0;
        count = kept = 0;
        for (u32 i = 0; i < m->early_count && i < STORY_EARLY; i++) {
            if (m->early[i].quest == m->quest)
                again[count++] = m->early[i];
            else
                m->early[kept++] = m->early[i];
        }
        m->early_count = (u8)kept;
        for (u32 i = 0; i < count; i++)
            take(m, &again[i]);
    } while (m->again);
    m->replaying = 0;
}

/* ----- the cutscenes ------------------------------------------------------------------------------------------- */

static void next_cutscene(struct story_machine *m)
{
    clear_cutscene(m);
    m->current = (u8)lowest(m->left & ALL_SLOTS);
    m->phase = m->current == STORY_NONE ? STORY_OFF : STORY_WAIT;
    if (m->phase != STORY_OFF)
        replay(m);
}

/* Slot `s` dropped: its queue byte cleared, its hidden monsters shown, the small monsters' switch made as the game
   makes it offline */
static void drop(struct story_machine *m, u32 s)
{
    m->left &= (u8)~bit(s);
    m->do_drop |= (u8)bit(s);
    m->do_free |= (u8)bit(s);
    m->do_advance |= (u8)bit(s);
}

static void gather(struct story_machine *m, u32 finder, u32 from, u32 door)
{
    m->gathered = 1;
    m->finder = (u8)finder;
    m->finder_from = (u8)from;
    m->finder_door = (u8)door;
    m->phase = STORY_GATHER;
    m->clock = 0;
    m->late = 0;
}

/* Every slot decided: the staging that waited goes on, the first cutscene left is awaited */
static void collected(struct story_machine *m)
{
    if (m->stage_slot != STORY_NONE) {
        if (m->left & bit(m->stage_slot))
            m->do_stage = 1;
        else
            m->stage_slot = STORY_NONE;
    }
    next_cutscene(m);
}

/* The host's decision for slot `s`, as DECIDE carries it */
static u32 decision(const struct story_machine *m, u32 s)
{
    u32 parts = participants(m, s);

    if (!(m->left & bit(s)))
        return 0;                   /* dropped or played on the host: dropped */
    return (parts & (u32)~m->seen[s]) | parts << 4;
}

/* DECIDE: the host's decision taken. A slot gathered or played here stays as it is; a slot kept that this console
   had dropped meanwhile: OUT (not awaited); a slot kept without us (our SEEN reached the host after its decision):
   our SEEN once more, for the host to count us */
static void adopt(struct story_machine *m, u32 s, u32 value)
{
    u32 players = story_players(m), parts = (value >> 4) & players, unseen = value & parts;

    if ((m->played & bit(s)) || (s == m->current && m->phase >= STORY_GATHER))
        return;
    m->known[s] = (u8)parts;
    m->seen[s] = (u8)(parts & ~unseen);
    m->decided |= (u8)bit(s);
    if (unseen != 0) {
        if (!(m->left & bit(s)) && (parts & bit(m->own)) && !(m->out_sent & bit(s)))
            m->out_due |= (u8)bit(s);
        if ((m->left & bit(s)) && !(parts & bit(m->own)) && !(m->seen_again & bit(s)) && room(m) > 0) {
            m->seen_again |= (u8)bit(s);
            push(m, STORY_SEEN, m->own, s, (m->saw & bit(s)) != 0, 0, 0);
        }
    } else if (m->left & bit(s)) {
        drop(m, s);
    }
    if (m->phase == STORY_COLLECT) {
        if ((m->decided & m->all) == m->all)
            collected(m);
    } else if (m->phase != STORY_OFF && !(m->left & bit(m->current))) {
        next_cutscene(m);
    }
}

static void apply(struct story_machine *m, const struct story_note *n, u32 s, u32 p)
{
    u32 b = bit(p);

    switch (n->kind) {
    case STORY_SEEN:
        if (p != m->own && !(m->heard & b) && !(n->value & STORY_SEEN_ANSWER))
            m->resend |= STORY_RESEND_SEEN;     /* heard for the first time: it may have missed ours */
        m->heard |= (u8)b;
        if (m->phase == STORY_COLLECT) {
            if (m->decided & bit(s))
                return;             /* the host's decision holds */
            m->known[s] |= (u8)b;
            if (n->value & 1)
                m->seen[s] |= (u8)b;
            else
                m->seen[s] &= (u8)~b;
            return;
        }
        if (p == m->own || m->own != m->host)
            return;
        /* the host, past its decision: a member who began late counts for a cutscene kept and not gathered yet; he
           gets the decision (and the gathering under way) again */
        if ((m->left & bit(s)) && !(s == m->current && m->gathered)) {
            m->known[s] |= (u8)b;
            if (n->value & 1)
                m->seen[s] |= (u8)b;
            else
                m->seen[s] &= (u8)~b;
        }
        m->resend |= STORY_RESEND_DECISION | STORY_RESEND_GATHER;
        return;
    case STORY_DECIDE:
        adopt(m, s, n->value);
        return;
    case STORY_OUT:
        m->absent[s] |= (u8)b;
        return;
    case STORY_GATHER_REQ:
        if (s == m->current && m->phase == STORY_WAIT) {
            if (m->requests & b)
                return;
            m->requests |= (u8)b;
            m->req_from[p] = n->from;
            m->req_door[p] = n->door;
            if (m->first == STORY_NONE)
                m->first = (u8)p;
            return;
        }
        /* the host answers a request it cannot take: the gathering under way, or the decision (dropped, played) */
        if (m->own == m->host && p != m->own) {
            if (s == m->current && m->gathered)
                m->resend |= STORY_RESEND_GATHER;
            else if (!(m->left & bit(s)))
                m->resend |= STORY_RESEND_DECISION;
        }
        return;
    case STORY_GATHER_KIND:
        if (s == m->current && m->phase == STORY_WAIT)
            gather(m, n->about, n->from, n->door);
        return;
    case STORY_READY:
        if (s == m->current && m->phase >= STORY_WAIT)
            m->ready |= (u8)b;
        return;
    case STORY_START:
        if (s != m->current || (m->phase != STORY_WAIT && m->phase != STORY_GATHER))
            return;
        if (m->phase == STORY_WAIT)
            gather(m, n->about, n->from, n->door);
        m->started = 1;
        m->phase = STORY_PLAY;
        m->do_release = 1;
        m->without = (u8)(n->value & story_players(m));
        if (!(m->ready & bit(m->own)) || (m->without & bit(m->own)))
            m->alone = STORY_ALONE_LATE;
        return;
    case STORY_ABORT:               /* its sender's quest ended: it leaves the count */
        if (p != m->own)
            m->gone |= (u8)b;
        return;
    case STORY_STATUS:
        if (s != m->current || m->phase < STORY_WAIT || n->value < STORY_TRAVELLING || n->value > STORY_THERE)
            return;
        m->status[p] = n->value;
        return;
    }
}

/* The kinds about the current cutscene, kept for later while their cutscene is still to come */
static int for_later(u32 kind)
{
    return kind == STORY_GATHER_REQ || kind == STORY_GATHER_KIND || kind == STORY_READY || kind == STORY_START ||
           kind == STORY_STATUS;
}

static int host_kind(u32 kind)
{
    return kind == STORY_DECIDE || kind == STORY_GATHER_KIND || kind == STORY_START;
}

/* A note of this quest: its cutscene and players matched against ours, then applied, kept for later (a cutscene still
   to come, the decision not had yet, a host's note from a member who is not the host: a host change takes it again)
   or dropped */
static void take(struct story_machine *m, const struct story_note *n)
{
    u32 s = STORY_NONE, p = STORY_NONE, about = STORY_NONE;
    struct story_note ours;

    for (u32 k = 0; k < STORY_SLOTS; k++)
        if (k == n->number && (m->all & bit(k)))
            s = k;
    if (s == STORY_NONE || n->event != m->slot[s].event || n->area != m->slot[s].area)
        return;
    for (u32 q = 0; q < m->count && q < STORY_PLAYERS; q++) {
        if (q == n->player)
            p = q;
        if (q == n->about)
            about = q;
    }
    if (p == STORY_NONE || p == m->own || about == STORY_NONE || n->kind < STORY_SEEN || n->kind > STORY_KINDS)
        return;
    if (n->kind == STORY_SEEN ? about != p : !(m->heard & bit(p)))
        return;                     /* a SEEN about another member; a note of an earlier run */
    if (n->kind != STORY_GATHER_KIND && n->kind != STORY_START && about != p)
        return;                     /* only GATHER and START are about another member (the finder) */
    ours = *n;
    ours.about = (u8)about;
    ours.player = (u8)p;
    ours.number = (u8)s;
    if ((host_kind(n->kind) && p != m->host) ||
            (for_later(n->kind) && (m->left & bit(s)) && (m->phase == STORY_COLLECT || s != m->current))) {
        keep_for_later(m, &ours);
        return;
    }
    apply(m, &ours, s, p);
}

void story_hear(struct story_machine *m, const struct story_note *n)
{
    if (n->kind < STORY_SEEN || n->kind > STORY_KINDS)
        return;
    if (m->quest != 0 && n->quest == m->quest && m->apart != STORY_APART_ENDED) {
        if (m->apart == 0)
            take(m, n);
        return;                     /* apart: the others count us as gone */
    }
    keep_for_later(m, n);           /* another quest, or this one's next run: for its begin */
}

void story_begin(struct story_machine *m, u32 quest, u32 count, u32 own, u32 host, const struct story_slot *slot,
                 u32 all, u32 own_seen, u32 stage_limit, u32 safety_limit)
{
    story_reset(m, quest);
    all &= ALL_SLOTS;
    if (quest == 0 || count < 2 || count > STORY_PLAYERS || own >= count || all == 0)
        return;
    m->quest = quest;
    m->count = (u8)count;
    m->own = (u8)own;
    m->host = (u8)host;
    for (u32 s = 0; s < STORY_SLOTS; s++)
        if (all & bit(s))
            m->slot[s] = slot[s];
    m->all = m->left = (u8)all;
    m->saw = (u8)(own_seen & all);
    m->stage_limit = (u16)stage_limit;
    m->safety_limit = (u16)safety_limit;
    m->retry = (u16)stage_limit;
    m->phase = STORY_COLLECT;
    for (u32 s = 0; s < STORY_SLOTS; s++)
        if (all & bit(s))
            push(m, STORY_SEEN, own, s, (m->saw & bit(s)) != 0, 0, 0);
    replay(m);
    m->resend &= (u8)~STORY_RESEND_SEEN;    /* the members heard early hear the SEEN just sent */
}

/* ----- the frame ----------------------------------------------------------------------------------------------- */

/* The host: the decision for every slot (each console, the host too, takes it through DECIDE) */
static void decide(struct story_machine *m)
{
    for (u32 s = 0; s < STORY_SLOTS; s++)
        if (m->all & bit(s))
            push(m, STORY_DECIDE, m->own, s, decision(m, s), 0, 0);
}

/* No decision came by the stage limit and the safety limit: no host runs this quest's cutscenes with us. The game's
   own behaviour here (the cutscenes our save has seen dropped, as the game never queues them), and the others told
   we left the count */
static void go_apart(struct story_machine *m)
{
    for (u32 s = 0; s < STORY_SLOTS; s++)
        if ((m->left & bit(s)) && (m->saw & bit(s)))
            drop(m, s);
    if (m->stage_slot != STORY_NONE && (m->left & bit(m->stage_slot)))
        m->do_stage = 1;
    push(m, STORY_ABORT, m->own, lowest(m->all), 0, 0, 0);
    clear_cutscene(m);
    m->current = STORY_NONE;
    m->phase = STORY_OFF;
    m->apart = STORY_APART_NO_DECISION;
}

/* Our quest ends: every cutscene left dropped and its monsters shown; the others told we left the count */
static void end_here(struct story_machine *m)
{
    m->do_drop |= m->left;
    m->do_free |= m->left;
    m->left = 0;
    push(m, STORY_ABORT, m->own, m->current != STORY_NONE ? m->current : lowest(m->all), 0, 0, 0);
    clear_cutscene(m);
    m->current = STORY_NONE;
    m->phase = STORY_OFF;
    m->apart = STORY_APART_ENDED;
}

/* The host's notes sent again (a member began late, asked what was settled, or this console became host) */
static void send_again(struct story_machine *m)
{
    if ((m->resend & STORY_RESEND_DECISION) && m->phase != STORY_COLLECT && room(m) >= STORY_SLOTS) {
        m->resend &= (u8)~STORY_RESEND_DECISION;
        decide(m);
    }
    if ((m->resend & STORY_RESEND_GATHER) && room(m) >= 2) {
        m->resend &= (u8)~STORY_RESEND_GATHER;
        if (m->gathered && m->current < STORY_SLOTS && m->phase >= STORY_GATHER) {
            push(m, STORY_GATHER_KIND, m->finder, m->current, 0, m->finder_from, m->finder_door);
            if (m->started)
                push(m, STORY_START, m->finder, m->current, m->without, m->finder_from, m->finder_door);
        }
    }
}

static void host_step(struct story_machine *m)
{
    u32 s = m->current, parts, asking, f;

    if (m->own != m->host || s >= STORY_SLOTS)
        return;
    parts = participants(m, s);
    asking = m->requests & parts & (u32)~m->seen[s];
    if (m->phase == STORY_WAIT && asking && !m->gathered) {
        f = m->first != STORY_NONE && (asking & bit(m->first)) ? m->first : lowest(asking);
        push(m, STORY_GATHER_KIND, f, s, 0, m->req_from[f], m->req_door[f]);
    } else if (m->phase == STORY_GATHER && !m->started && (parts & (u32)~m->ready & (u32)~m->late) == 0) {
        push(m, STORY_START, m->finder, s, parts & (u32)~m->ready, m->finder_from, m->finder_door);
    }
}

static void own_status(struct story_machine *m, u32 status)
{
    if (status < STORY_TRAVELLING || status > STORY_THERE || status == m->sent_status)
        return;
    m->sent_status = (u8)status;
    push(m, STORY_STATUS, m->own, m->current, status, 0, 0);
}

static int all_heard(const struct story_machine *m)
{
    u32 players = story_players(m);

    for (u32 s = 0; s < STORY_SLOTS; s++)
        if ((m->all & bit(s)) && ((m->known[s] | m->gone) & players) != players)
            return 0;
    return 1;
}

void story_tick(struct story_machine *m, const struct story_inputs *in)
{
    u32 players = story_players(m), s, unseen;

    if (m->quest == 0 || m->apart)
        return;
    m->gone |= (u8)(players & ~in->connected & ~bit(m->own));
    if (in->ending) {
        end_here(m);
        return;
    }
    if (in->host != m->host) {      /* a host change: its notes heard early are taken; a new host sends again */
        m->host = in->host;
        if (m->own == m->host)
            m->resend |= STORY_RESEND_DECISION | STORY_RESEND_GATHER;
        if (m->phase != STORY_OFF)
            replay(m);
    }
    /* the game's time, not the frames: a frame lasts 2 sixtieths at 30 frames a second and 1 at 60 (B478: limits
       counted in frames passed in half their time at 60) */
    m->clock = (u16)((u32)m->clock + in->elapsed < 0xFFFF ? (u32)m->clock + in->elapsed : 0xFFFF);
    if ((m->resend & STORY_RESEND_SEEN) && room(m) >= STORY_SLOTS) {
        m->resend &= (u8)~STORY_RESEND_SEEN;
        for (s = 0; s < STORY_SLOTS; s++)
            if (m->all & bit(s))
                push(m, STORY_SEEN, m->own, s, ((m->saw & bit(s)) != 0) | STORY_SEEN_ANSWER, 0, 0);
    }
    if (m->own == m->host)
        send_again(m);
    for (s = 0; s < STORY_SLOTS && room(m) > 0; s++)
        if (m->out_due & bit(s)) {
            m->out_due &= (u8)~bit(s);
            m->out_sent |= (u8)bit(s);
            push(m, STORY_OUT, m->own, s, 0, 0, 0);
        }
    switch (m->phase) {
    case STORY_COLLECT:
        if (m->own == m->host) {
            if (all_heard(m) || m->clock >= m->stage_limit) {
                m->resend &= (u8)~STORY_RESEND_DECISION;
                decide(m);
            }
        } else if ((u32)m->clock >= (u32)m->stage_limit + m->safety_limit) {
            go_apart(m);
        } else if (m->clock >= m->retry) {
            /* the decision not had yet: our SEEN again (the host answers it with the decision) */
            m->retry = (u16)(m->clock + (m->stage_limit ? m->stage_limit : 1));
            for (s = 0; s < STORY_SLOTS && room(m) > 0; s++)
                if ((m->all & bit(s)) && !(m->decided & bit(s)))
                    push(m, STORY_SEEN, m->own, s, (m->saw & bit(s)) != 0, 0, 0);
        }
        return;
    case STORY_WAIT:
        s = m->current;
        unseen = participants(m, s) & ~m->seen[s];
        if (unseen == 0) {          /* those who had not seen it left: as if every member had seen it */
            drop(m, s);
            next_cutscene(m);
            return;
        }
        /* asked again past the safety limit with no GATHER (a request lost with a host who left) */
        if ((unseen & bit(m->own)) && in->trigger && (!m->asked || m->clock >= m->safety_limit)) {
            m->asked = 1;
            m->clock = 0;
            push(m, STORY_GATHER_REQ, m->own, s, 0, in->from, in->door);
        }
        host_step(m);
        return;
    case STORY_GATHER:
        own_status(m, in->status);
        if (m->clock >= m->safety_limit)
            m->late = (u8)(participants(m, m->current) & ~m->ready);
        host_step(m);
        /* no START twice the safety limit after GATHER (the host left with it unsent to us): played here, alone */
        if (m->phase == STORY_GATHER && m->clock >= (m->safety_limit > 0x7FFF ? 0xFFFFu : 2u * m->safety_limit)) {
            m->started = 1;
            m->phase = STORY_PLAY;
            m->do_release = 1;
            m->alone = STORY_ALONE_NO_START;
        }
        return;
    case STORY_PLAY:
        own_status(m, in->status);
        return;
    }
}

/* ----- the queries --------------------------------------------------------------------------------------------- */

u32 story_stage_now(struct story_machine *m, u32 slot)
{
    if (m->quest == 0 || slot >= STORY_SLOTS || !(m->all & bit(slot)))
        return 1;
    if (m->phase == STORY_COLLECT) {
        m->stage_slot = (u8)slot;
        return 0;
    }
    return (m->left & bit(slot)) != 0;
}

u32 story_gate_closed(const struct story_machine *m, u32 slot)
{
    if (m->phase == STORY_OFF || slot >= STORY_SLOTS || !(m->all & bit(slot)))
        return 0;
    if (!(m->left & bit(slot)) || slot != m->current)
        return 1;
    return m->phase == STORY_COLLECT || m->phase == STORY_WAIT;
}

u32 story_hides_seen(const struct story_machine *m, u32 event)
{
    if (m->phase == STORY_OFF)
        return 0;
    for (u32 s = 0; s < STORY_SLOTS; s++)
        if ((m->left & bit(s)) && m->slot[s].event == event)
            return 1;
    return 0;
}

u32 story_at_hold(struct story_machine *m, u32 slot)
{
    if ((m->phase != STORY_GATHER && m->phase != STORY_PLAY) || slot != m->current)
        return 0;
    if (!(m->ready & bit(m->own)))
        push(m, STORY_READY, m->own, slot, 0, 0, 0);
    return !m->started;
}

u32 story_actor_player(const struct story_machine *m, u32 slot)
{
    if ((m->phase == STORY_GATHER || m->phase == STORY_PLAY) && slot == m->current && slot < STORY_SLOTS &&
            (m->seen[slot] & bit(m->own)) && m->finder < m->count && !(m->gone & bit(m->finder)))
        return m->finder;
    return m->own;
}

u32 story_still(const struct story_machine *m)
{
    return m->phase == STORY_GATHER || m->phase == STORY_PLAY;
}

u32 story_wants_move(const struct story_machine *m)
{
    return m->phase == STORY_GATHER || m->phase == STORY_PLAY;
}

void story_ended(struct story_machine *m, u32 slot)
{
    if ((m->phase != STORY_GATHER && m->phase != STORY_PLAY) || slot != m->current)
        return;
    m->played |= (u8)bit(slot);
    m->left &= (u8)~bit(slot);
    next_cutscene(m);
}
