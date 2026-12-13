/* Layered Sets and Combined Sets: their save (core/equipment/layered/layered_sets_save.py; docs/equipment/
 * layered_equipment.md, "Layered Sets and Combined Sets", "Saving"; the format core/save/c/layered_sets_file.h).
 *
 * The loaded hunter's sets are one image in memory (the variable layered_sets_image), the file's own format. Each hunter
 * slot has two files in the extdata the game plays on, hfsetNa and hfsetNb (core/save/files.py); the game's card save
 * writes the image into the one not loaded, the card's load reads the pair:
 *
 * * layered_sets_store(task), from FUN_002ae94c (the card's save step, state 0xC) right after its call of the card's
 *   builder FUN_002adedc and before it posts the card's write (FUN_002ae168): the image stamped with the hunter's
 *   identity and slot (what the builder put at the card's + 0x10), the next generation and the tag (the CRC32 of the
 *   40 equipment sets FUN_00c1b028 gives, the ones the card just took), sealed with its CRC and written over the file
 *   the image did not come from. A file of another size (a write's -0xC) is deleted and written again.
 * * layered_sets_load(task), from FUN_002ae018 (the card's read step) when the reader FUN_002adc98 took the card (its
 *   sum and hunter checked, its sets copied into the save): the two headers read, the files of this hunter and slot
 *   tried in hfls_order (the one whose tag is the sets just loaded, else the newer), the first whose CRC holds read
 *   into the image; none: the image empty (all zero).
 * * layered_sets_now(), for the screens (the town block calls it): the image, or 0 while it cannot be used.
 *
 * Rules:
 * * A read that fails other than "not found" leaves the image unread: layered_sets_now answers 0, and every store
 *   tries the read again first and never writes while it stays unread, so a session that could not read the files
 *   never writes empty sets over them.
 * * The owner rule (the Jukebox's): the image remembers its hunter (identity and slot); layered_sets_now and the store
 *   empty an image of another hunter first. A load whose card was missing, had a bad sum or another hunter's id never
 *   reaches the load. Not knowing what is on disk then, the store first reads the two headers (never writing over this
 *   hunter's newest file).
 * * Nothing runs in a transfer of hunters (MH4G: save_layout.transfer), with the extdata off for the session, or with
 *   no extdata mounted; a store with no card buffer (the builder wrote nothing) writes nothing.
 * * The files are read and written at once on the calling thread (an inline request: the manager's + 0x155 = 0, as
 *   core/save/beta_sidecar.c does), once the file thread is idle, the manager's words saved and restored around it.
 *
 * layered_sets_data's word is 1 only in a build where both hooks are placed (layered_sets_save.py): without them (a
 * version whose map has a site in a hole) layered_sets_now answers 0, so no set is made that no file would keep.
 *
 * PC port: plain C; the two stubs in layered_sets_save.s are the only assembly.
 */

#include <stdint.h>

/* no memset / memcpy calls out of the byte loops (no libc here) */
#pragma GCC optimize("no-tree-loop-distribute-patterns", "no-jump-tables", "no-tree-switch-conversion")

#include "layered_sets.h"
#include "../../save/c/layered_sets_core.h"
#include "../../game/executable/save_layout.h"     /* the save object's places and the version's own differences */

typedef uint8_t u8;
typedef uint32_t u32;
typedef int32_t s32;

/* ---- the game ---------------------------------------------------------------------------------------------------- */

/* The file task (the stubs pass it; *file_task) */
#define T_FLAGS        0x28     /* + 2: the extdata is off for the session */
#define T_BUFFER       0x138    /* the file's buffer (FUN_002adb70) */
#define T_SLOT         0x264    /* s8: the slot whose card it is (FUN_002af340, FUN_002af210) */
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
#define E_OTHER_SIZE   (-0xC)   /* a write's answer for a file of another size (the write handler's size check) */

/* The game control (*game_control): the slot loaded (FUN_005dd674 writes it after the card's read) */
#define LOADED_SLOT    0xA4     /* s8, 0-2 */
#define SLOTS          3
#define SLOT_STRIDE    0x1200   /* the own Guild Cards, one per slot (SAVE_OWN_IDS) */

#define U32(p, off) (*(volatile u32 *)((p) + (off)))

struct entry {                  /* a request's file (FUN_00c19e14) */
    u8 name[0x100];
    u8 *buffer;
    u32 size;
    u8 flags, pad[3];
};

extern u8 *const file_manager;  /* the variables holding the manager, the save object and the game control */
extern u8 *const save_control;
extern u8 *const game_control;

/* the game's functions, ARM code: called through a register from this Thumb block */
#define GAME __attribute__((long_call))
/* the entries, ARM code: the stubs reach them with an ARM `bl`, the town block by its address */
#define ARM __attribute__((target("arm"), noinline))
GAME struct entry *file_request_entry(struct entry *entry, const char *name, u8 *buffer, u32 size, u32 flags);
GAME void file_read_sync(u8 *manager, struct entry *entries, u32 count, u32 archive);
GAME void file_write_sync(u8 *manager, struct entry *entries, u32 count, u32 archive, u32 check_free, u32 commit);
GAME void file_delete_sync(u8 *manager, struct entry *entries, u32 count, u32 archive, u32 commit);
GAME int file_exists_sync(u8 *manager, const char *name, u32 archive, u8 *found);
GAME void file_thread_wait(u8 *thread);
GAME u8 *equipment_set(u8 *save, u8 *data, u32 index);     /* FUN_00c1b028: set `index`'s record (0x56), 0 past 39 */

/* ---- the state --------------------------------------------------------------------------------------------------- */

#define STATE_MAGIC    0x53534C48u  /* "HLSS" */
#define NONE           0        /* status: no owner yet */
#define READY          1        /* the image is the owner's */
#define UNREAD         2        /* the owner's files could not be read: no use, no write */
#define NO_FILE        2        /* kept: no file of the owner's to keep */

/* what the last load and store did (layered_sets_save.py LOADS, STORES) */
#define LOAD_READ      1        /* a file read into the image */
#define LOAD_EMPTY     2        /* no file of this hunter whose CRC holds: the image empty */
#define LOAD_UNREAD    3        /* a read failed: the image unread */
#define LOAD_SKIPPED   4        /* the extdata off or not mounted, or a transfer */
#define STORE_WRITTEN  1        /* the image written */
#define STORE_RETRIED  2        /* written after deleting a file of another size */
#define STORE_FAILED   3        /* the write failed: the file loaded is still there */
#define STORE_UNREAD   4        /* the files could not be read: nothing written */
#define STORE_SKIPPED  5        /* the extdata off or not mounted, a transfer, or no card buffer */

struct state {                  /* layered_sets_save.py STATE_SIZE */
    u32 magic;
    u8 status, slot, kept, known;   /* the owner's slot (0-2); the file (0 a, 1 b) the image came from or was last
                                     * written into, NO_FILE; known: the files' generations are known */
    u8 owner[HFLS_IDENTITY_SIZE];
    u32 newest;                 /* the newest generation among the owner's files, 0 none */
    u32 loads, stores, writes;  /* counters: loads that read, stores, files written */
    s32 io;                     /* the last request's error, 0 none */
    u8 load_what, store_what, pad[2];
};

_Static_assert(sizeof(struct state) == 0x28, "layered_sets_save.py STATE_SIZE (blocks.py LAYERED_SETS_STATE_SIZE)");

extern struct state layered_sets_state;                 /* the variables (blocks.py) */
extern struct hfls_image layered_sets_image;
extern const volatile u32 layered_sets_data[1];         /* 1: both hooks are placed */
#define S (&layered_sets_state)
#define IMAGE ((u8 *)&layered_sets_image)

/* ---- bytes -------------------------------------------------------------------------------------------------------- */

static void zero(u8 *p, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++)
        p[i] = 0;
}

static void copy(u8 *dst, const u8 *src, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++)
        dst[i] = src[i];
}

static int same(const u8 *a, const u8 *b, u32 n)
{
    u32 i;
    for (i = 0; i < n; i++)
        if (a[i] != b[i])
            return 0;
    return 1;
}

/* MH4G's file task has a byte that says a transfer of hunters is on (save_layout.transfer; 0 in a version without
 * one): the buffers and the hunter's id are then the transfer's */
static int in_transfer(const u8 *task)
{
    return task != 0 && save_layout.transfer != 0 && ((const volatile u8 *)task)[save_layout.transfer] != 0;
}

/* ---- the owner ---------------------------------------------------------------------------------------------------- */

/* The hunter of slot `slot` (0-2): his own Guild Card's id, which the card's writer puts at + 0x10 and its reader
 * checks */
static const u8 *identity_of(u32 slot)
{
    return save_control + SAVE_OWN_IDS + slot * SLOT_STRIDE;
}

/* The image made the hunter's: one of another hunter (or of none) is emptied first, and the files' generations are
 * then not known */
static void own(const u8 *identity, u32 slot)
{
    if (S->magic == STATE_MAGIC && S->status != NONE && S->slot == slot && same(S->owner, identity, HFLS_IDENTITY_SIZE))
        return;
    zero((u8 *)S, sizeof *S);
    S->magic = STATE_MAGIC;
    zero(IMAGE, HFLS_FILE_SIZE);
    copy(S->owner, identity, HFLS_IDENTITY_SIZE);
    S->slot = (u8)slot;
    S->status = READY;
    S->kept = NO_FILE;
}

/* ---- file access: an inline request through the game's manager ------------------------------------------------ */

struct saved {
    u32 result;
    u8 status, archive, cancel, posted, check_free, commit;
};

/* The words the game's task polls kept while our request runs, once the file thread is idle (so they are final), and
 * the request made inline */
static void io_begin(struct saved *s)
{
    u8 *m = file_manager;
    file_thread_wait(*(u8 **)(m + M_THREAD));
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

#define OP_READ   0
#define OP_WRITE  1
#define OP_DELETE 2

/* One file of the extdata read, written or deleted at once: 0, or the request's error */
static s32 request(u32 op, const char *name, u8 *buffer, u32 size)
{
    u8 *m = file_manager;
    struct entry entry;
    struct saved saved;
    s32 result;
    io_begin(&saved);
    file_request_entry(&entry, name, buffer, size, 0);
    if (op == OP_READ)
        file_read_sync(m, &entry, 1, ARCHIVE_EXTDATA);
    else if (op == OP_WRITE)
        file_write_sync(m, &entry, 1, ARCHIVE_EXTDATA, 1, 1);    /* as the game's own extdata writes pass them */
    else
        file_delete_sync(m, &entry, 1, ARCHIVE_EXTDATA, 1);
    result = (s32)U32(m, M_RESULT);
    if (result == 0 && m[M_STATUS] != 0)
        result = -1;                                            /* cancelled */
    io_end(&saved);
    if (result != 0)
        S->io = result;
    return result;
}

#define PRESENT    1
#define MISSING    0
#define UNREADABLE (-1)

/* `size` bytes of the file into `buffer` (cleared first: a short file leaves zeros): PRESENT, MISSING (it does not
 * exist) or UNREADABLE */
static int read_file(const char *name, u8 *buffer, u32 size)
{
    struct saved saved;
    u8 found = 1;
    s32 asked;
    zero(buffer, size);
    if (request(OP_READ, name, buffer, size) == 0)
        return PRESENT;
    zero(buffer, size);
    io_begin(&saved);
    asked = file_exists_sync(file_manager, name, ARCHIVE_EXTDATA, &found);
    io_end(&saved);
    return asked == 0 && !found ? MISSING : UNREADABLE;
}

/* The file's name (core/save/files.py layered_sets): slot 0-2, which 0 (a) or 1 (b) */
static void name_of(char out[8], u32 slot, u32 which)
{
    out[0] = 'h';
    out[1] = 'f';
    out[2] = 's';
    out[3] = 'e';
    out[4] = 't';
    out[5] = (char)('1' + slot);
    out[6] = (char)('a' + which);
    out[7] = 0;
}

/* Whether the session's extdata can be used now: the task not in its no-extdata mode nor a transfer, and the manager
 * holding the extdata's id (the card was just read or found through it) */
static int usable(const u8 *task)
{
    u8 *m = file_manager;
    return task != 0 && m != 0 && save_control != 0 && !(U32(task, T_FLAGS) & FLAG_NO_EXTDATA) && !in_transfer(task) &&
           U32(m, M_EXTDATA) != 0xFFFFFFFFu;
}

/* ---- the pair --------------------------------------------------------------------------------------------------- */

/* The two headers of the owner's slot: 1, `heads` holding each (zeros for a missing file), *newest the newest
 * generation of the owner's; 0 when one could not be read */
static int read_heads(u8 heads[2][HFLS_HEADER_SIZE], u32 *newest)
{
    char name[8];
    u32 k;
    *newest = 0;
    for (k = 0; k < 2; k++) {
        name_of(name, S->slot, k);
        if (read_file(name, heads[k], HFLS_HEADER_SIZE) == UNREADABLE)
            return 0;
        if (hfls_owned(heads[k], S->owner, S->slot + 1u) && hfls_rd32(heads[k] + HFLS_GENERATION_AT) > *newest)
            *newest = hfls_rd32(heads[k] + HFLS_GENERATION_AT);
    }
    return 1;
}

/* The tag of the equipment sets in memory: the CRC32 of the 40 records (FUN_00c1b028's, 0x56 bytes each) */
static u32 sets_tag(void)
{
    u8 *save = save_control, *data = save + SAVE_DATA, *record;
    u32 crc = 0, i;
    for (i = 0; i < HFLS_SETS; i++) {
        record = equipment_set(save, data, i);
        if (record == 0)
            break;
        crc = hfls_crc32(crc, record, 0x56);
    }
    return crc;
}

/* The owner's sets read into the image (hfls_order, the first file whose CRC holds; none: the image empty) and the
 * files' generations known: LOAD_READ, LOAD_EMPTY, or LOAD_UNREAD (the state is then UNREAD) */
static u32 read_pair(void)
{
    u8 heads[2][HFLS_HEADER_SIZE];
    char name[8];
    int order[2], n, k;
    u32 newest;
    S->status = UNREAD;
    S->known = 0;
    if (!read_heads(heads, &newest)) {
        zero(IMAGE, HFLS_FILE_SIZE);
        return LOAD_UNREAD;
    }
    n = hfls_order(heads[0], heads[1], S->owner, S->slot + 1u, sets_tag(), order);
    for (k = 0; k < n; k++) {
        name_of(name, S->slot, (u32)order[k]);
        int got = read_file(name, IMAGE, HFLS_FILE_SIZE);
        if (got == UNREADABLE) {
            zero(IMAGE, HFLS_FILE_SIZE);
            return LOAD_UNREAD;
        }
        if (got == PRESENT && hfls_valid(IMAGE) && hfls_owned(IMAGE, S->owner, S->slot + 1u)) {
            S->kept = (u8)order[k];
            break;
        }
    }
    if (k == n) {
        zero(IMAGE, HFLS_FILE_SIZE);
        S->kept = NO_FILE;
    }
    S->newest = newest;
    S->known = 1;
    S->status = READY;
    return k == n ? LOAD_EMPTY : LOAD_READ;
}

/* ---- the entries ------------------------------------------------------------------------------------------------ */

/* The card's read step took the card of the task's slot: the hunter's sets read into the image */
ARM void layered_sets_load(u8 *task)
{
    u32 slot;
    if (task == 0 || !layered_sets_data[0])
        return;
    slot = (u32)(int)(signed char)task[T_SLOT];
    if (slot >= SLOTS || save_control == 0)
        return;
    own(identity_of(slot), slot);
    S->status = UNREAD;                     /* whatever the image held: this load's files are not read yet */
    S->known = 0;
    zero(IMAGE, HFLS_FILE_SIZE);
    if (!usable(task)) {
        S->load_what = LOAD_SKIPPED;
        return;
    }
    S->load_what = (u8)read_pair();
    if (S->load_what != LOAD_UNREAD)
        S->loads++;
}

/* The card's save step built the card of the task's slot: the image written into the file it did not come from */
ARM void layered_sets_store(u8 *task)
{
    u8 heads[2][HFLS_HEADER_SIZE];
    char name[8];
    u32 slot, target, generation, newest;
    s32 io;
    if (task == 0 || !layered_sets_data[0])
        return;
    slot = (u32)(int)(signed char)task[T_SLOT];
    if (slot >= SLOTS || save_control == 0)
        return;
    own(identity_of(slot), slot);
    S->stores++;
    if (!usable(task) || *(u8 *const *)(task + T_BUFFER) == 0) {
        S->store_what = STORE_SKIPPED;
        return;
    }
    if (S->status == UNREAD && read_pair() == LOAD_UNREAD) {
        S->store_what = STORE_UNREAD;
        return;
    }
    if (!S->known) {                        /* the image was emptied (another hunter's), or never read: never over this
                                             * hunter's newest file */
        if (!read_heads(heads, &newest)) {
            S->store_what = STORE_UNREAD;
            return;
        }
        S->newest = newest;
        S->kept = NO_FILE;
        for (target = 0; target < 2; target++)
            if (newest != 0 && hfls_owned(heads[target], S->owner, slot + 1u) &&
                hfls_rd32(heads[target] + HFLS_GENERATION_AT) == newest)
                S->kept = (u8)target;
        S->known = 1;
    }
    generation = S->newest + 1;
    {
        struct hfls_header *h = &layered_sets_image.header;
        zero((u8 *)h, HFLS_HEADER_SIZE);
        h->magic = HFLS_MAGIC;
        h->version = HFLS_VERSION;
        h->header_size = HFLS_HEADER_SIZE;
        h->generation = generation;
        copy(h->identity, S->owner, HFLS_IDENTITY_SIZE);
        h->slot = (u8)(slot + 1);
        h->layered_count = HFLS_SETS;
        h->combined_count = HFLS_SETS;
        h->layered_size = HFLS_LAYERED_SIZE;
        h->combined_size = HFLS_COMBINED_SIZE;
        h->tag = sets_tag();
        h->layered_at = HFLS_LAYERED_AT;
        h->combined_at = HFLS_COMBINED_AT;
        h->crc = hfls_body_crc(IMAGE);
    }
    target = S->kept == 0 ? 1 : 0;
    name_of(name, slot, target);
    io = request(OP_WRITE, name, IMAGE, HFLS_FILE_SIZE);
    S->store_what = STORE_WRITTEN;
    if (io == E_OTHER_SIZE) {               /* an extdata file keeps the size it was made with */
        request(OP_DELETE, name, IMAGE, HFLS_FILE_SIZE);
        io = request(OP_WRITE, name, IMAGE, HFLS_FILE_SIZE);
        S->store_what = STORE_RETRIED;
    }
    if (io != 0) {
        S->store_what = STORE_FAILED;       /* the file the image came from is untouched */
        return;
    }
    S->kept = (u8)target;
    S->newest = generation;
    S->writes++;
}

/* The loaded hunter's sets for the screens: 0 with no hunter loaded, in a build without the hooks, or while his files
 * could not be read */
ARM struct hfls_image *layered_sets_now(void)
{
    u32 slot;
    if (!layered_sets_data[0] || save_control == 0 || game_control == 0)
        return 0;
    slot = (u32)(int)(signed char)game_control[LOADED_SLOT];
    if (slot >= SLOTS)
        return 0;
    own(identity_of(slot), slot);
    return S->status == READY ? &layered_sets_image : 0;
}
