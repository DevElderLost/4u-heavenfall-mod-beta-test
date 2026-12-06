/* The launcher's files read by the game (core/save/launcher_files.py; core/save/files.py CHEATS_FLAG,
LAUNCHER_OPTIONS).
 *
 * The 3DS app writes `hfcheat` (the Cheats group allowed or not) and Heavenfall for Android writes `hfoption` (the
 * options it turns off and on) into the extdata the game mounts for the session: the edition's own extdata when the
 * game plays on its own save (core/save/own_extdata.py), MH4U's otherwise. mod_options.c asks every few frames until it
 * has a final answer (cheats_frame, launcher_frame).
 *
 * Each read is one request made at once on the calling thread (an inline request: the manager's + 0x155 = 0, as the
 * game's own flush FUN_002af3fc does), only while the file thread is idle and the extdata mounted, the manager's status
 * saved and restored around it, so a read never waits and never mounts anything.
 *
 * PC port: plain C, no assembly.
 */

#include <stdint.h>

#pragma GCC optimize("no-tree-loop-distribute-patterns", "no-jump-tables", "no-tree-switch-conversion")

typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;

/* The file task (*file_task) */
#define T_FLAGS        0x28     /* bit 1: the extdata is off */
#define FLAG_NO_EXTDATA 2u

/* The file manager (*file_manager) */
#define M_EXTDATA      0x20     /* the extdata id the archive 1 requests mount; -1: none yet (FUN_00c1a798) */
#define M_THREAD       0x138    /* the file thread (+ 0x78: the handler it runs, 0 when idle) */
#define M_STATUS       0x13C    /* u8: 0 done, 1 busy, 2 cancelled */
#define M_RESULT       0x140    /* the last request's result */
#define M_ARCHIVE      0x144    /* u8 */
#define M_CANCEL       0x154    /* u8 */
#define M_POSTED       0x155    /* u8: 1 the requests go to the file thread, 0 they run on the caller's */
#define M_CHECK_FREE   0x156    /* u8 */
#define M_COMMIT       0x157    /* u8 */
#define ARCHIVE_EXTDATA 1       /* "extdata:" */
#define THREAD_HANDLER 0x78     /* the file thread: the handler it runs, 0 when idle */
#define STATUS_BUSY    1

#define U32(p, off) (*(volatile u32 *)((p) + (off)))

struct entry {                  /* a request's file (FUN_00c19e14) */
    u8 name[0x100];
    u8 *buffer;
    u32 size;
    u8 flags, pad[3];
};

extern u8 *const file_manager;  /* the variables holding the manager and the file task */
extern u8 *const file_task;

/* the game's functions, ARM code: called through a register from this Thumb block */
#define GAME __attribute__((long_call))
/* the two entries, ARM code, as mod_options.c calls them (the rest of the block is Thumb) */
#define ARM __attribute__((target("arm"), noinline))
GAME struct entry *file_request_entry(struct entry *entry, const char *name, u8 *buffer, u32 size, u32 flags);
GAME void file_read_sync(u8 *manager, struct entry *entries, u32 count, u32 archive);
GAME int file_exists_sync(u8 *manager, const char *name, u32 archive, u8 *found);

struct launcher_files_state {   /* launcher_files.py STATE_SIZE */
    struct entry entry;         /* the request */
    s32 cheats_io, options_io;  /* the last reads' results, for a save state's reader */
    u32 cheats_reads, options_reads;
};

_Static_assert(sizeof(struct launcher_files_state) == 0x11C, "launcher_files.py STATE_SIZE (blocks.py)");

extern struct launcher_files_state launcher_files_state;   /* the variable (blocks.py) */
#define S (&launcher_files_state)

/* ---- the files (files.py CHEATS_FLAG and LAUNCHER_OPTIONS: the magic, the version, a value word, a last word: 0 in
 * the flag, the on-bits in the options) ---------------------------------------------------------------------------- */

#define CHEATS_FLAG_NAME    "hfcheat"
#define CHEATS_FLAG_SIZE    16u
#define CHEATS_FLAG_MAGIC   0x48434648u     /* "HFCH" */
#define CHEATS_FLAG_VERSION 1u
#define OPTIONS_NAME        "hfoption"
#define OPTIONS_SIZE        16u
#define OPTIONS_MAGIC       0x504F4648u     /* "HFOP" */
#define OPTIONS_VERSION     1u
#define OPTIONS_READ        0xFFu           /* files.py LAUNCHER_OFF_READ: the bits kept (launcher_options.h, a byte) */
#define OPTIONS_ON_READ     0xFFu           /* files.py LAUNCHER_ON_READ: the last word's bits kept; the rest must be 0 */
#define FILE_SIZE           16u             /* both files */
#if CHEATS_FLAG_SIZE != FILE_SIZE || OPTIONS_SIZE != FILE_SIZE
#error "the launcher's files are 16 bytes each (files.py)"
#endif
#define SENTINEL            16u             /* bytes more than the file a read may fill: a longer file is seen */
#define SENTINEL_BYTE       0xA5

static u32 rd32(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8 | (u32)p[2] << 16 | (u32)p[3] << 24; }

/* ---- the request ------------------------------------------------------------------------------------------------ */

struct saved {
    u32 result;
    u8 status, archive, cancel, posted, check_free, commit;
};

/* The words the game's task polls kept while our request runs (FUN_00c17f58 resets them; the file thread is idle, so
 * they are final), and the request made inline */
static void io_begin(struct saved *s)
{
    u8 *m = file_manager;
    s->result = U32(m, M_RESULT);
    s->status = m[M_STATUS];
    s->archive = m[M_ARCHIVE];
    s->cancel = m[M_CANCEL];
    s->posted = m[M_POSTED];
    s->check_free = m[M_CHECK_FREE];
    s->commit = m[M_COMMIT];
    m[M_POSTED] = 0;
}

static void io_end(const struct saved *s)
{
    u8 *m = file_manager;
    U32(m, M_RESULT) = s->result;
    m[M_STATUS] = s->status;
    m[M_ARCHIVE] = s->archive;
    m[M_CANCEL] = s->cancel;
    m[M_POSTED] = s->posted;
    m[M_CHECK_FREE] = s->check_free;
    m[M_COMMIT] = s->commit;
}

/* The game has mounted the session's extdata (the boot's extdata steps, FUN_002ad088) and the file thread is idle, so
 * a request now neither mounts anything nor waits */
static int ready(void)
{
    u8 *m = file_manager, *task = file_task, *thread;
    if (m == 0 || task == 0 || (U32(task, T_FLAGS) & FLAG_NO_EXTDATA) || U32(m, M_EXTDATA) == 0xFFFFFFFFu)
        return 0;
    thread = *(u8 **)(m + M_THREAD);
    return thread != 0 && U32(thread, THREAD_HANDLER) == 0 && m[M_STATUS] != STATUS_BUSY;
}

/* One of the launcher's files read into `file` (FILE_SIZE + SENTINEL bytes): 1 read; 0 no such file, final; -1 not
 * now: the extdata not mounted yet (or off for the session), the file thread busy, or the file there but unreadable
 * now. `io`: the read's result. The buffer is filled first, so a shorter file keeps the fill in its last word, which
 * is never a launcher's (ours). Bytes of a longer file past the 16 are not looked at. */
static int read_file(const char *name, u8 *file, s32 *io)
{
    struct saved saved;
    u8 found;
    u32 i;
    s32 result;

    *io = 0;
    if (!ready())
        return -1;
    for (i = 0; i < FILE_SIZE + SENTINEL; i++)
        file[i] = SENTINEL_BYTE;
    io_begin(&saved);
    file_request_entry(&S->entry, name, file, FILE_SIZE + SENTINEL, 0);
    file_read_sync(file_manager, &S->entry, 1, ARCHIVE_EXTDATA);
    result = (s32)U32(file_manager, M_RESULT);
    if (result == 0 && file_manager[M_STATUS] != 0)
        result = -1;                                        /* cancelled */
    io_end(&saved);
    *io = result;
    if (result == 0)
        return 1;
    found = 1;
    io_begin(&saved);
    result = file_exists_sync(file_manager, name, ARCHIVE_EXTDATA, &found);
    io_end(&saved);
    return result == 0 && !found ? 0 : -1;                  /* there but unreadable now: read again later */
}

/* The file read is the launcher's: its magic and version, and a last word of 0 */
static int ours(const u8 *file, u32 magic, u32 version)
{
    return rd32(file) == magic && rd32(file + 4) == version && rd32(file + 12) == 0;
}

/* mod_options.c's question for a 3DS title's Cheats group (cheats_frame): whether the launcher's flag file allows the
 * cheats. 1 yes; 0 no, final: the file missing, or not a flag that allows them (shorter than the flag, another magic
 * or version, `allowed` other than 1, a last word other than 0); -1 not now (read_file). */
ARM int launcher_cheats_flag(s32 *io)
{
    u32 words[(FILE_SIZE + SENTINEL) / 4];
    u8 *flag = (u8 *)words;
    int read = read_file(CHEATS_FLAG_NAME, flag, io);

    S->cheats_io = *io;
    S->cheats_reads++;
    if (read <= 0)
        return read;
    return ours(flag, CHEATS_FLAG_MAGIC, CHEATS_FLAG_VERSION) && rd32(flag + 8) == 1;
}

/* mod_options.c's question for an Android build's launcher options (launcher_frame), 0 or more, final: the options
 * the app's file turns off (files.py LAUNCHER_OFF_*, its bits OPTIONS_READ) with those it turns on above them
 * (LAUNCHER_ON_*, OPTIONS_ON_READ, << 8); 0 for the file missing or not the launcher's (shorter, another magic or
 * version, a last word past its low byte: a short file leaves the fill there), every option at its default, as a
 * build without the file; -1 not now (read_file). */
ARM int launcher_options_read(s32 *io)
{
    u32 words[(FILE_SIZE + SENTINEL) / 4];
    u8 *file = (u8 *)words;
    int read = read_file(OPTIONS_NAME, file, io);

    S->options_io = *io;
    S->options_reads++;
    if (read <= 0)
        return read;
    if (rd32(file) != OPTIONS_MAGIC || rd32(file + 4) != OPTIONS_VERSION || (rd32(file + 12) & ~OPTIONS_ON_READ) != 0)
        return 0;
    return (int)((rd32(file + 8) & OPTIONS_READ) | (rd32(file + 12) & OPTIONS_ON_READ) << 8);
}
