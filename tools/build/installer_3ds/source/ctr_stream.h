/* The fast builder's threads on the console: a StreamSync over libctru's LightLock and CondVar, and a Stream run with
 * its reading and hashing stages on threads of their own (the reading one also applies the patch set; the hashing one
 * on core 2 of a New 3DS) and its writing stage, whose progress callback draws, on the calling thread; while it runs, a
 * watch logs how far each stage is and what each thread is doing. Only libctru's locks, condition variable, threads
 * and clock: the PC tests build it over a model of them (tests/install/launcher/fake3ds, test_console_stream.py). */
#ifndef CTR_STREAM_H
#define CTR_STREAM_H

#include <3ds.h>

#include "stream.h"

typedef struct {
    LightLock lock;
    CondVar cond;
} CtrSync;
void ctr_sync_init(CtrSync *c, StreamSync *s);

/* What a stream's thread is doing, for the watch's lines. */
typedef enum {
    CTR_DOING_WORK = 0,     /* its stage's own work: applying the patch set, hashing, the stream's bookkeeping */
    CTR_DOING_WAIT,         /* waiting for another stage (from its first wait until it works again) */
    CTR_DOING_SD_READ,      /* inside a read of a file on the SD card */
    CTR_DOING_AM_WRITE,     /* inside a write into AM */
    CTR_DOING_PROGRESS      /* inside the progress call (the screen, B, HOME, sleep) */
} CtrDoing;

/* The calling thread, when it is one of a running stream's, is now doing `what`: `name` the file read (NULL: none),
 * `at` the offset of the read or the write. Called by any other thread, it does nothing. Back to CTR_DOING_WORK when
 * the call ends. */
void ctr_doing(CtrDoing what, const char *name, uint64_t at);

/* The watch: a line every `line_ms` with each stage's buffers and what each thread is doing and for how long, and one
 * as soon as no buffer has moved for `stall_ms`, again every `line_ms` while that lasts. Lines go to `log` from the
 * watch's own thread. */
typedef struct {
    void (*log)(void *ctx, const char *line);
    void *ctx;
    uint32_t line_ms, stall_ms;
} CtrWatch;

/* Runs the stream's stages to their end and returns its result; `watch` NULL (or its log NULL): no watch. */
int ctr_stream_run(Stream *s, const CtrWatch *watch);

#endif
