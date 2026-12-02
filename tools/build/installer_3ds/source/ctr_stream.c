/* See ctr_stream.h. */
#include "ctr_stream.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#define READER_STACK (256 * 1024)   /* the reader also runs the patch set's applier: inflate, its ops buffer */
/* The hasher enters through the same stage_thread, whose worst path (the reader's: 31 KB) plus the libraries' frames
 * passes 32 KB; tests/install/title/test_app_stacks.py sizes every thread. */
#define HASHER_STACK (64 * 1024)
#define WATCH_STACK (64 * 1024)     /* its line, and the log's call, which formats on the stack (about 31 KB) */
#define WATCH_STEP_MS 100           /* how often the watch looks (and the most a run waits for it at its end) */
#define WATCH_STALL_LINES 30        /* lines while no buffer moves, at most: a console left so for a day stays readable */
#define NAME_LEN 40
#define LINE_LEN 400

/* libctru's CondVar_Wait counts itself as waiting, unlocks, and only then sleeps while the count is below zero: a
 * wake-up in between zeroes the count, and if another thread starts waiting before the sleep, the count is below zero
 * again and the first thread sleeps through the wake-up it was owed. The install's three threads could all sleep so
 * (the hasher held on core 2 by the drawing thread while the reader filled the free buffers and waited and the writer
 * caught up and waited: the bar stood still, and B, which the writer's progress call reads, did nothing). Every wait
 * ends after WAIT_NS at most and the stream looks again (a spurious wake-up is fine for it, stream.h): a lost wake-up
 * costs that long. */
#define WAIT_NS (10LL * 1000 * 1000)

/* ---- what each thread is doing: written by the thread itself, read by the watch ---- */

typedef struct {
    volatile uint32_t doing, since, at_kb;   /* CtrDoing; the low 32 bits of osGetTime when it began; KB */
    volatile char name[NAME_LEN];
} Activity;

enum { WHO_READER, WHO_HASHER, WHO_WRITER, WHOS };
static const char *const WHO[WHOS] = {"reader", "hasher", "writer"};
static Activity acts[WHOS];          /* one stream runs at a time */
static __thread Activity *mine;      /* the calling thread's, while a stream runs */

static uint32_t now32(void) { return (uint32_t)osGetTime(); }

void ctr_doing(CtrDoing what, const char *name, uint64_t at) {
    Activity *a = mine;
    size_t n = 0, i;
    if (!a) return;
    if (what == CTR_DOING_WAIT && a->doing == CTR_DOING_WAIT) return;   /* a wait that goes on keeps its start */
    if (name) {
        n = strlen(name);
        if (n >= NAME_LEN) {         /* the end of a long name: the file's own */
            name += n - (NAME_LEN - 1);
            n = NAME_LEN - 1;
        }
        for (i = 0; i < n; i++) a->name[i] = name[i];
    }
    a->name[n] = 0;
    a->at_kb = (uint32_t)(at >> 10);
    a->since = now32();
    a->doing = (uint32_t)what;
}

/* ---- the StreamSync ---- */

static void sync_lock(void *ctx) { LightLock_Lock(&((CtrSync *)ctx)->lock); }
static void sync_unlock(void *ctx) {
    LightLock_Unlock(&((CtrSync *)ctx)->lock);
    if (mine && mine->doing == CTR_DOING_WAIT) ctr_doing(CTR_DOING_WORK, NULL, 0);   /* out of its waits: it works */
}
static void sync_wait(void *ctx) {
    ctr_doing(CTR_DOING_WAIT, NULL, 0);
    CondVar_WaitTimeout(&((CtrSync *)ctx)->cond, &((CtrSync *)ctx)->lock, WAIT_NS);
}
static void sync_wake(void *ctx) { CondVar_Broadcast(&((CtrSync *)ctx)->cond); }

void ctr_sync_init(CtrSync *c, StreamSync *s) {
    LightLock_Init(&c->lock);
    CondVar_Init(&c->cond);
    s->lock = sync_lock;
    s->unlock = sync_unlock;
    s->wait = sync_wait;
    s->wake = sync_wake;
    s->ctx = c;
}

/* ---- the watch ---- */

typedef struct {
    Stream *s;
    const CtrWatch *w;
    int present[WHOS];               /* the threads this run has */
    volatile int stop;
} Watch;

static void add(char *line, size_t *n, const char *fmt, ...) {
    va_list ap;
    int k;
    if (*n >= LINE_LEN - 1) return;
    va_start(ap, fmt);
    k = vsnprintf(line + *n, LINE_LEN - *n, fmt, ap);
    va_end(ap);
    if (k > 0) *n = *n + (size_t)k < LINE_LEN - 1 ? *n + (size_t)k : LINE_LEN - 1;
}

static void say_thread(char *line, size_t *n, int who, uint32_t now) {
    const Activity *a = &acts[who];
    uint32_t doing = a->doing, at = a->at_kb;
    unsigned long ms = (unsigned long)(now - a->since);
    char name[NAME_LEN];
    size_t i;
    for (i = 0; i < NAME_LEN; i++) name[i] = a->name[i];   /* a copy: a name torn by a new read is only misspelt */
    name[NAME_LEN - 1] = 0;
    if (doing == CTR_DOING_SD_READ)
        add(line, n, "; %s: reading %s at %lu KB for %lu ms", WHO[who], name, (unsigned long)at, ms);
    else if (doing == CTR_DOING_AM_WRITE)
        add(line, n, "; %s: writing into AM at %lu KB for %lu ms", WHO[who], (unsigned long)at, ms);
    else if (doing == CTR_DOING_PROGRESS)
        add(line, n, "; %s: in the progress call for %lu ms", WHO[who], ms);
    else if (doing == CTR_DOING_WAIT)
        add(line, n, "; %s: waiting for another stage for %lu ms", WHO[who], ms);
    else
        add(line, n, "; %s: working for %lu ms", WHO[who], ms);
}

static void watch_line(Watch *w, uint32_t now, uint32_t still_ms, int last) {
    char line[LINE_LEN];
    uint64_t at[3], total = stream_positions(w->s, at);
    size_t n = 0;
    int who;
    if (still_ms)
        add(line, &n, "install: no buffer moved for %lu.%lu s; ", (unsigned long)(still_ms / 1000),
            (unsigned long)(still_ms % 1000 / 100));
    else add(line, &n, "install: ");
    add(line, &n, "buffers read %llu, hashed %llu, written %llu of %llu", (unsigned long long)at[0],
        (unsigned long long)at[1], (unsigned long long)at[2], (unsigned long long)total);
    for (who = 0; who < WHOS; who++)
        if (w->present[who]) say_thread(line, &n, who, now);
    if (last) add(line, &n, " (the last such line until a buffer moves)");
    w->w->log(w->w->ctx, line);
}

static void install_watch(void *arg) {
    Watch *w = (Watch *)arg;
    uint64_t at[3], seen[3];
    uint32_t t = now32(), moved = t, said = t, stall_lines = 0;
    stream_positions(w->s, seen);
    while (!w->stop) {
        svcSleepThread((s64)WATCH_STEP_MS * 1000000LL);
        if (w->stop) break;
        stream_positions(w->s, at);
        t = now32();
        if (memcmp(at, seen, sizeof at)) {
            memcpy(seen, at, sizeof seen);
            moved = t;
            stall_lines = 0;
        }
        if (t - moved >= w->w->stall_ms) {
            if (stall_lines < WATCH_STALL_LINES && (!stall_lines || t - said >= w->w->line_ms)) {
                stall_lines++;
                watch_line(w, t, t - moved, stall_lines == WATCH_STALL_LINES);
                said = t;
            }
        } else if (t - said >= w->w->line_ms) {
            watch_line(w, t, 0, 0);
            said = t;
        }
    }
}

/* ---- the run ---- */

typedef struct {
    Stream *s;
    unsigned stages;
    Activity *act;
} StageWork;

static void stage_thread(void *arg) {
    StageWork *w = (StageWork *)arg;
    mine = w->act;
    stream_work(w->s, w->stages);
    mine = NULL;
}

int ctr_stream_run(Stream *s, const CtrWatch *watch) {
    StageWork reader = {s, STREAM_READ, &acts[WHO_READER]}, hasher = {s, STREAM_HASH, &acts[WHO_HASHER]};
    Watch wt;
    Thread tr, th, tw = NULL;
    s32 prio = 0x30;
    bool n3ds = false;
    unsigned mine_stages = STREAM_WRITE;
    uint32_t t = now32();
    int rc, who;
    memset(&wt, 0, sizeof wt);
    wt.s = s;
    wt.w = watch;
    for (who = 0; who < WHOS; who++) {
        memset((void *)&acts[who], 0, sizeof acts[who]);
        acts[who].since = t;
    }
    mine = &acts[WHO_WRITER];
    svcGetThreadPriority(&prio, CUR_THREAD_HANDLE);
    APT_CheckNew3DS(&n3ds);
    /* The reader waits on the SD card most of the time: above the UI's priority. The hasher only computes: below it,
     * or on core 2 of a New 3DS. Which core of an old 3DS suits it best is probe P0's question. */
    tr = threadCreate(stage_thread, &reader, READER_STACK, prio - 1, -2, false);
    th = threadCreate(stage_thread, &hasher, HASHER_STACK, n3ds ? prio : prio + 1, n3ds ? 2 : -2, false);
    if (!tr) mine_stages |= STREAM_READ;
    if (!th) mine_stages |= STREAM_HASH;
    wt.present[WHO_READER] = tr != NULL;
    wt.present[WHO_HASHER] = th != NULL;
    wt.present[WHO_WRITER] = 1;
    /* the watch above the reader, so a thread that never sleeps on the app's core cannot keep it from its lines */
    if (watch && watch->log) tw = threadCreate(install_watch, &wt, WATCH_STACK, prio - 2, -2, false);
    rc = stream_work(s, mine_stages);
    if (tr) { threadJoin(tr, U64_MAX); threadFree(tr); }
    if (th) { threadJoin(th, U64_MAX); threadFree(th); }
    if (tw) {
        wt.stop = 1;
        threadJoin(tw, U64_MAX);
        threadFree(tw);
    }
    mine = NULL;
    return rc ? rc : stream_result(s);
}
