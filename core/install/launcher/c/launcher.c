/* The launcher app's portable logic; see launcher.h. */
#include "launcher.h"

#include <ctype.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#include "json.h"
#include "release.h"

/* ---- version ---- */

int hf_preferred_dump_region(int installed_region, int cfg_region) {
    if (installed_region == 0 || installed_region == 1) return installed_region;
    if (cfg_region == 1) return 1;
    if (cfg_region == 2 || cfg_region == 3) return 0;
    return -1;
}

int hf_tmd_version(const char *text, uint16_t *out) {
    uint32_t parts[HF_VERSION_PARTS];
    int count, i;
    uint32_t major, minor = 0, micro = 0;
    if (!text || hf_version_parse(text, parts, &count) || count < 1 || count > 3) return -1;
    major = parts[0];
    if (count > 1) minor = parts[1];
    if (count > 2) micro = parts[2];
    for (i = 0; i < count; i++)
        if (parts[i] > 63) return -1;
    if (major > 63 || minor > 63 || micro > 15 || (!major && !minor && !micro)) return -1;
    if (out) *out = (uint16_t)(major << 10 | minor << 4 | micro);
    return 0;
}

void hf_tmd_version_text(uint16_t tmd, char *out, size_t cap) {
    snprintf(out, cap, "%u.%u.%u", (unsigned)(tmd >> 10), (unsigned)(tmd >> 4 & 63), (unsigned)(tmd & 15));
}

/* ---- installed record ---- */

/* "" or 64 lowercase hex digits. */
static int hf_game_hash_ok(const char *s) {
    size_t i;
    if (!*s) return 1;
    for (i = 0; i < 64; i++)
        if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'a' && s[i] <= 'f'))) return 0;
    return s[64] == 0;
}

int hf_installed_format(const HfInstalled *in, const char *region, char *out, size_t cap) {
    int n;
    if (strchr(in->version, '"') || strchr(in->version, '\\') || strlen(in->version) >= sizeof in->version ||
        !hf_game_hash_ok(in->game) || !hf_game_hash_ok(in->xx_dump) ||
        (in->save_restore[0] && !hf_save_folder_ok(in->save_restore)))
        return -1;
    n = snprintf(out, cap,
                 "{\"version\": \"%s\", \"tmd\": %u, \"region\": \"%s\", \"xx\": %s, \"xx_no_room\": %s, "
                 "\"save_pending\": %s, \"layout\": %d, \"game\": \"%s\", \"game_complete\": %s, "
                 "\"xx_dump\": \"%s\", \"save_restore\": \"%s\", \"cheats\": %s, \"complete\": %s}\n",
                 in->version, in->tmd, region, in->xx ? "true" : "false", in->xx_no_room ? "true" : "false",
                 in->save_pending ? "true" : "false", in->layout ? in->layout : 2, in->game,
                 in->game_complete ? "true" : "false", in->xx_dump, in->save_restore, in->cheats ? "true" : "false",
                 in->complete ? "true" : "false");
    return n < 0 || (size_t)n >= cap ? -1 : n;
}

/* A JSON true or false into *out; -1 for anything else. */
static int json_bool(const char *json, const JsonTok *t, int *out) {
    if (t->type != JT_PRIM) return -1;
    if (t->end - t->start == 4 && !strncmp(json + t->start, "true", 4)) *out = 1;
    else if (t->end - t->start == 5 && !strncmp(json + t->start, "false", 5)) *out = 0;
    else return -1;
    return 0;
}

int hf_installed_parse(const char *json, size_t len, HfInstalled *out) {
    JsonTok toks[48];
    uint64_t tmd;
    int n = json_parse(json, len, toks, 48), v, t, c, x, r, s, ly, g, gc, xd, sr, ch;
    uint64_t layout;
    char game[80], xx_dump[80], restore[64];      /* json_string wants room past the text */
    memset(out, 0, sizeof *out);
    if (n < 1 || toks[0].type != JT_OBJECT) return -1;
    v = json_find(json, toks, 0, "version");
    t = json_find(json, toks, 0, "tmd");
    c = json_find(json, toks, 0, "complete");
    x = json_find(json, toks, 0, "xx");
    r = json_find(json, toks, 0, "xx_no_room");
    s = json_find(json, toks, 0, "save_pending");
    ly = json_find(json, toks, 0, "layout");
    g = json_find(json, toks, 0, "game");
    gc = json_find(json, toks, 0, "game_complete");
    xd = json_find(json, toks, 0, "xx_dump");
    sr = json_find(json, toks, 0, "save_restore");
    ch = json_find(json, toks, 0, "cheats");
    if (sr >= 0 && (json_string(json, &toks[sr], restore, sizeof restore) || (restore[0] && !hf_save_folder_ok(restore))))
        return -1;
    if (v < 0 || t < 0 || c < 0 || json_string(json, &toks[v], out->version, sizeof out->version) ||
        json_uint(json, &toks[t], &tmd) || tmd > 0xFFFF || json_bool(json, &toks[c], &out->complete) ||
        (x >= 0 && json_bool(json, &toks[x], &out->xx)) ||
        (r >= 0 && json_bool(json, &toks[r], &out->xx_no_room)) ||
        (s >= 0 && json_bool(json, &toks[s], &out->save_pending)) ||
        (ly >= 0 && (json_uint(json, &toks[ly], &layout) || layout < 1 || layout > 2)) ||
        (g >= 0 && (json_string(json, &toks[g], game, sizeof game) || !hf_game_hash_ok(game))) ||
        (gc >= 0 && json_bool(json, &toks[gc], &out->game_complete)) ||
        (ch >= 0 && json_bool(json, &toks[ch], &out->cheats)) ||
        (xd >= 0 && (json_string(json, &toks[xd], xx_dump, sizeof xx_dump) || !hf_game_hash_ok(xx_dump))))
        return -1;
    out->tmd = (unsigned)tmd;
    if (g >= 0) memcpy(out->game, game, sizeof out->game);
    if (xd >= 0) memcpy(out->xx_dump, xx_dump, sizeof out->xx_dump);
    if (sr >= 0) snprintf(out->save_restore, sizeof out->save_restore, "%.*s", (int)sizeof out->save_restore - 1, restore);
    out->layout = ly >= 0 ? (int)layout : 1;     /* no field: the old single title, no game data */
    return 0;
}

void hf_hex(const uint8_t hash[32], char out[65]) {
    static const char digits[] = "0123456789abcdef";
    int i;
    for (i = 0; i < 32; i++) {
        out[2 * i] = digits[hash[i] >> 4];
        out[2 * i + 1] = digits[hash[i] & 15];
    }
    out[64] = 0;
}

int hf_save_pending_after(int title_installed, const HfInstalled *prev) {
    return prev ? prev->save_pending != 0 : !title_installed;
}

void hf_cheat_flag_encode(int on, uint8_t out[HF_CHEAT_FLAG_SIZE]) {
    memset(out, 0, HF_CHEAT_FLAG_SIZE);
    memcpy(out, "HFCH", 4);
    out[4] = 1;                  /* the version, u32 little endian */
    out[8] = on ? 1 : 0;         /* allowed */
}

int hf_cheat_flag_parse(const uint8_t *buf, size_t len) {
    static const uint8_t zero4[4] = {0, 0, 0, 0};
    if (!buf || len < HF_CHEAT_FLAG_SIZE || memcmp(buf, "HFCH", 4) != 0) return 0;
    if (buf[4] != 1 || memcmp(buf + 5, zero4, 3) != 0) return 0;
    return buf[8] == 1 && memcmp(buf + 9, zero4, 3) == 0 && memcmp(buf + 12, zero4, 4) == 0;
}

int hf_extdata_file_ok(uint64_t id, const char *name) {
    if (hf_extdata_ours(id)) return name != NULL && name[0] != 0;
    return (id == 0x1261u || id == 0x1263u) && name != NULL && strcmp(name, HF_CHEAT_FLAG_NAME) == 0;
}

int hf_cheat_flag_migrates(const HfInstalled *rec, int file_exists) {
    return rec != NULL && rec->cheats && !file_exists;
}

int hf_title_ours(uint64_t id) {
    uint32_t high = (uint32_t)(id >> 32), low = (uint32_t)id, unique = low >> 8;
    if (high != 0x00040000u && high != 0x0004008Cu && high != 0x0004000Eu) return 0;
    return (low & 0xFFu) == 0 && unique > 0x69690u && unique <= 0x6969Fu;
}

int hf_extdata_ours(uint64_t id) { return id > 0x69690u && id <= 0x6969Fu; }

int hf_title_original(uint64_t id, int usa) { return id == (usa ? 0x0004000000126300ull : 0x0004000000126100ull); }

static uint64_t align64(uint64_t n) { return (n + 63) / 64 * 64; }

static uint32_t le32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static uint64_t be64(const uint8_t *p) {
    uint64_t v = 0;
    int i;
    for (i = 0; i < 8; i++) v = v << 8 | p[i];
    return v;
}

/* Where a signed block's body starts (its signature type, the signature, padding to 64), 0 when unknown or cut. */
static uint64_t signed_body(const uint8_t *head, size_t len, uint64_t at) {
    uint32_t kind, size;
    if (at + 4 > len) return 0;
    kind = (uint32_t)head[at] << 24 | (uint32_t)head[at + 1] << 16 | (uint32_t)head[at + 2] << 8 | head[at + 3];
    switch (kind) {
    case 0x10000: case 0x10003: size = 0x200; break;    /* RSA-4096 */
    case 0x10001: case 0x10004: size = 0x100; break;    /* RSA-2048 */
    case 0x10002: case 0x10005: size = 0x3C; break;     /* ECDSA */
    default: return 0;
    }
    return at + align64(4 + size);
}

int hf_cia_is_launcher(const uint8_t *head, size_t len) {
    uint64_t ticket_at, tmd_at, ticket_body, tmd_body;
    if (!head || len < 0x20) return 0;
    ticket_at = align64(le32(head)) + align64(le32(head + 8));
    tmd_at = ticket_at + align64(le32(head + 12));
    ticket_body = signed_body(head, len, ticket_at);
    tmd_body = signed_body(head, len, tmd_at);
    if (!ticket_body || !tmd_body || ticket_body + 0x9C + 8 > len || tmd_body + 0x4C + 8 > len) return 0;
    return be64(head + ticket_body + 0x9C) == HF_LAUNCHER_TITLE && be64(head + tmd_body + 0x4C) == HF_LAUNCHER_TITLE;
}

int hf_cia_launcher_version(const uint8_t *head, size_t len, char *out, size_t cap) {
    uint64_t tmd_at, tmd_body;
    if (out && cap) out[0] = 0;
    if (!out || !cap || !hf_cia_is_launcher(head, len)) return 0;
    tmd_at = align64(le32(head)) + align64(le32(head + 8)) + align64(le32(head + 12));
    tmd_body = signed_body(head, len, tmd_at);
    if (!tmd_body || tmd_body + 0x9C + 2 > len) return 0;
    hf_tmd_version_text((uint16_t)(head[tmd_body + 0x9C] << 8 | head[tmd_body + 0x9D]), out, cap);
    return 1;
}

static int starts_nocase(const char *text, const char *prefix) {
    for (; *prefix; text++, prefix++)
        if (tolower((unsigned char)*text) != tolower((unsigned char)*prefix)) return 0;
    return 1;
}

int hf_own_3dsx_ok(const char *path) {
    size_t n = path ? strlen(path) : 0;
    const char *name;
    if (n < 6 || n > 250 || !starts_nocase(path, "sdmc:/") || strstr(path, "..")) return 0;
    if (starts_nocase(path + 6, "Nintendo 3DS/") || starts_nocase(path + 6, "luma/")) return 0;
    name = strrchr(path, '/') + 1;
    return strlen(name) > 5 && starts_nocase(path + n - 5, ".3dsx");
}

int hf_game_stale(int present, const HfInstalled *rec, const char *dump_hash) {
    if (!present || !rec || !rec->game_complete || !rec->game[0]) return 1;
    return dump_hash && *dump_hash && strcmp(rec->game, dump_hash) != 0;
}

int hf_romfs_level3_at(const uint8_t *ivfc, size_t n, uint64_t *at) {
    uint32_t master;
    if (hf_romfs_level3_ok(ivfc, n)) {   /* level 3 from the start: how FS serves archive 0x2345678A (and SelfNCCH) */
        if (at) *at = 0;
        return 0;
    }
    if (!ivfc || n < 12 || memcmp(ivfc, "IVFC", 4)) return -1;
    if (((uint32_t)ivfc[4] | (uint32_t)ivfc[5] << 8 | (uint32_t)ivfc[6] << 16 | (uint32_t)ivfc[7] << 24) != 0x10000u)
        return -1;
    master = (uint32_t)ivfc[8] | (uint32_t)ivfc[9] << 8 | (uint32_t)ivfc[10] << 16 | (uint32_t)ivfc[11] << 24;
    if (master > 0x100000u) return -1;
    if (at) *at = ((uint64_t)0x60 + master + 0xFFF) & ~(uint64_t)0xFFF;
    return 0;
}

int hf_romfs_level3_ok(const uint8_t *h, size_t n) {
    return h && n >= 4 && h[0] == 0x28 && !h[1] && !h[2] && !h[3];
}

/* ---- log ---- */

unsigned hf_rate_x10(uint64_t bytes, uint64_t ms) {
    if (!ms) return 0;
    return (unsigned)(bytes * 10000 / 1048576 / ms);
}

static void emit(const HfLog *log, uint64_t now_ms, const char *text) {
    char line[640];
    uint64_t t = now_ms >= log->start_ms ? now_ms - log->start_ms : 0;
    snprintf(line, sizeof line, "[%5u.%03u] %s", (unsigned)(t / 1000), (unsigned)(t % 1000), text);
    if (log->sink) log->sink(log->ctx, line);
}

void hf_log(const HfLog *log, uint64_t now_ms, const char *fmt, ...) {
    char text[560];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(text, sizeof text, fmt, ap);
    va_end(ap);
    emit(log, now_ms, text);
}

void hf_log_phase(const HfLog *log, uint64_t now_ms, const char *phase, uint64_t began_ms, uint64_t bytes) {
    char text[300];
    uint64_t ms = now_ms >= began_ms ? now_ms - began_ms : 0;
    unsigned rate = hf_rate_x10(bytes, ms);
    /* the name cut so the time and rate always fit: snprintf's count is the next write's offset */
    int n = snprintf(text, sizeof text, "%.200s: %lu ms", phase, (unsigned long)ms);
    if (n > 0 && (size_t)n < sizeof text && bytes && rate)
        snprintf(text + n, sizeof text - (size_t)n, ", %lu MB, %u.%u MB/s", (unsigned long)(bytes / 1048576), rate / 10,
                 rate % 10);
    emit(log, now_ms, text);
}

/* ---- paths ---- */

#define ROOT "sdmc:/3ds/heavenfall"

/* A refused slug or a path cut by `cap` leaves `out` empty: a caller that logs it never prints unset memory, and a cut
 * path is never used. */
static int refuse(char *out, size_t cap) {
    if (out && cap) out[0] = 0;
    return -1;
}

static int bad_slug(const char *slug) { return !slug || !*slug || strchr(slug, '/') || strstr(slug, ".."); }

static int path(char *out, size_t cap, const char *fmt, const char *slug, const char *tail) {
    int n;
    if (bad_slug(slug)) return refuse(out, cap);
    n = snprintf(out, cap, fmt, slug, tail);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_dir(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s%s", slug, ""); }
int hf_path_installed(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "installed.json"); }
int hf_path_log(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "launcher.log"); }
int hf_path_test_release(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "test_release"); }
int hf_path_friends_dump(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "friends_dump"); }
int hf_path_resume(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "resume.json"); }
int hf_path_timings(const char *slug, char *out, size_t cap) { return path(out, cap, ROOT "/%s/%s", slug, "timings.json"); }

int hf_save_stamp(int year, int month, int day, int hour, int minute, int second, char out[18]) {
    if (year < 2000 || year > 9999 || month < 1 || month > 12 || day < 1 || day > 31 || hour < 0 || hour > 23 ||
        minute < 0 || minute > 59 || second < 0 || second > 60) {
        out[0] = 0;
        return -1;
    }
    snprintf(out, 18, "%04d-%02d-%02d_%02d%02d%02d", year, month, day, hour, minute, second);
    return 0;
}

int hf_save_stamp_ok(const char *s) {
    static const char form[] = "0000-00-00_000000";
    size_t i;
    if (!s) return 0;
    for (i = 0; form[i]; i++)
        if (form[i] == '0' ? !(s[i] >= '0' && s[i] <= '9') : s[i] != form[i]) return 0;
    return s[i] == 0;
}

static int tag_char(char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '-'; }

int hf_save_folder_ok(const char *s) {
    size_t i, n;
    if (!s || strlen(s) < 17) return 0;
    for (i = 0; i < 17; i++)
        if (s[i] == '_' ? i != 10 : (s[i] == '-' ? i != 4 && i != 7 : (s[i] < '0' || s[i] > '9'))) return 0;
    if (!s[17]) return 1;
    if (s[17] != '_' || s[18] != 'v') return 0;
    n = strlen(s + 19);
    if (n < 1 || n > HF_UPDATE_TAG_MAX) return 0;
    for (i = 19; s[i]; i++)
        if (!tag_char(s[i])) return 0;
    return 1;
}

void hf_update_tag(const char *version, char out[HF_UPDATE_TAG_MAX + 1]) {
    size_t i = 0;
    for (; version && version[i] && i < HF_UPDATE_TAG_MAX; i++) out[i] = tag_char(version[i]) ? version[i] : '-';
    out[i] = 0;
    if (!i) snprintf(out, HF_UPDATE_TAG_MAX + 1, "unknown");
}

int hf_save_folder_update(const char *stamp, const char *version, char out[HF_SAVE_FOLDER_MAX]) {
    char tag[HF_UPDATE_TAG_MAX + 1];
    if (!hf_save_stamp_ok(stamp)) return refuse(out, HF_SAVE_FOLDER_MAX);
    hf_update_tag(version, tag);
    snprintf(out, HF_SAVE_FOLDER_MAX, "%s_v%s", stamp, tag);
    return 0;
}

int hf_update_name_ok(const char *name) {
    size_t i, n = name ? strlen(name) : 0;
    if (n < 1 || n > 15) return 0;
    for (i = 0; i < n; i++)
        if (!tag_char(name[i]) && name[i] != '_') return 0;
    return 1;
}

int hf_update_folder_ok(const char *folder) { return hf_save_folder_ok(folder) && strlen(folder) > 17; }

int hf_path_update_dir(const char *slug, const char *folder, char *out, size_t cap) {
    int n;
    if (bad_slug(slug) || !hf_update_folder_ok(folder)) return refuse(out, cap);
    n = snprintf(out, cap, ROOT "/%s/saves/%s", slug, folder);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_update_marker(const char *slug, const char *folder, char *out, size_t cap) {
    int n;
    if (bad_slug(slug) || !hf_update_folder_ok(folder)) return refuse(out, cap);
    n = snprintf(out, cap, ROOT "/%s/saves/%s/update_backup.json", slug, folder);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_update_pointer(const char *slug, char *out, size_t cap) {
    return path(out, cap, ROOT "/%s/%s", slug, "update_backup.json");
}

int hf_path_update_file(const char *slug, const char *folder, uint32_t id, const char *name, char *out, size_t cap) {
    int n;
    if (bad_slug(slug) || !hf_update_folder_ok(folder) || !hf_update_name_ok(name)) return refuse(out, cap);
    n = snprintf(out, cap, ROOT "/%s/saves/%s/extdata/%08lx/%s", slug, folder, (unsigned long)id, name);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_save_at(const char *slug, int which, const char *stamp, char *out, size_t cap) {
    int n;
    if (bad_slug(slug) || !hf_save_folder_ok(stamp)) return refuse(out, cap);
    n = snprintf(out, cap, ROOT "/%s/saves/%s/%s", slug, stamp, which == HF_SAVE_ORIGINAL ? "original" : "heavenfall");
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_save_raw(const char *slug, const char *stamp, char *out, size_t cap) {
    int n;
    if (bad_slug(slug) || !hf_save_folder_ok(stamp)) return refuse(out, cap);
    n = snprintf(out, cap, ROOT "/%s/saves/%s/heavenfall.sav", slug, stamp);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

int hf_path_save_backup(const char *slug, int which, int year, int month, int day, int hour, int minute, int second,
                        char *out, size_t cap) {
    char stamp[18];
    if (hf_save_stamp(year, month, day, hour, minute, second, stamp)) return refuse(out, cap);
    return hf_path_save_at(slug, which, stamp, out, cap);
}

/* 1 when `s` starts with `n` hex digits (either case). */
static int hex_run(const char *s, size_t n) {
    size_t i;
    for (i = 0; i < n; i++)
        if (!isxdigit((unsigned char)s[i])) return 0;
    return 1;
}

int hf_save_raw_path(const char *ctr_root, uint64_t title_id, char *out, size_t cap) {
    static const char top[] = "/Nintendo 3DS/";
    const size_t t = sizeof top - 1;
    int n;
    if (!ctr_root || (uint32_t)(title_id >> 32) != 0x00040000u || !hf_title_ours(title_id)) return refuse(out, cap);
    /* "/Nintendo 3DS/" + 32 hex + "/" + 32 hex, nothing more (FS's answer; anything else is not trusted) */
    if (strncmp(ctr_root, top, t) || !hex_run(ctr_root + t, 32) || ctr_root[t + 32] != '/' ||
        !hex_run(ctr_root + t + 33, 32) || ctr_root[t + 65] != 0)
        return refuse(out, cap);
    n = snprintf(out, cap, "%s/title/00040000/%08lx/data/00000001.sav", ctr_root, (unsigned long)(uint32_t)title_id);
    return n < 0 || (size_t)n >= cap ? refuse(out, cap) : 0;
}

/* ---- the backup an update makes (launcher.h) ---- */

int hf_update_wants(int own, const char *name) {
    if (!hf_update_name_ok(name) || !strcmp(name, HF_CHEAT_FLAG_NAME)) return 0;
    return own || (name[0] == 'h' && name[1] == 'f');
}

static int plain(const char *s) {   /* a string JSON takes as it is: no quote, backslash or control letter */
    for (; *s; s++)
        if (*s == '"' || *s == '\\' || (unsigned char)*s < 0x20) return 0;
    return 1;
}

int hf_update_marker_format(const HfUpdateMarker *m, char *out, size_t cap) {
    size_t at;
    int n, i;
    if (m->count < 0 || m->count > HF_UPDATE_MAX_FILES || !hf_update_folder_ok(m->folder) || !plain(m->edition) ||
        !m->edition[0] || strlen(m->edition) >= sizeof m->edition || !plain(m->version) ||
        strlen(m->version) > HF_UPDATE_TAG_MAX)
        return -1;
    n = snprintf(out, cap, "{\"kind\": \"%s\", \"edition\": \"%s\", \"version\": \"%s\", \"folder\": \"%s\", "
                           "\"title_save\": %s, \"extdata\": [",
                 HF_UPDATE_KIND, m->edition, m->version, m->folder, m->title_save ? "true" : "false");
    if (n < 0 || (size_t)n >= cap) return -1;
    at = (size_t)n;
    for (i = 0; i < m->count; i++) {
        if (!hf_update_name_ok(m->files[i].name)) return -1;
        n = snprintf(out + at, cap - at, "%s\"%08lx/%s:%lu\"", i ? ", " : "", (unsigned long)m->files[i].id,
                     m->files[i].name, (unsigned long)m->files[i].size);
        if (n < 0 || (size_t)n >= cap - at) return -1;
        at += (size_t)n;
    }
    n = snprintf(out + at, cap - at, "]}\n");
    if (n < 0 || (size_t)n >= cap - at) return -1;
    return (int)(at + (size_t)n);
}

/* "<id: 8 hex digits>/<name>:<size in digits>" into a file; 0, or -1. */
static int file_parse(const char *s, HfUpdateFile *f) {
    size_t i, len;
    uint32_t id = 0;
    unsigned long long size = 0;
    const char *slash, *colon;
    for (i = 0; i < 8; i++) {
        char c = s[i];
        id = id << 4 | (uint32_t)(c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : 99);
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return -1;
    }
    slash = s + 8;
    if (*slash != '/' || !(colon = strchr(slash, ':'))) return -1;
    len = (size_t)(colon - slash - 1);
    if (len < 1 || len >= HF_UPDATE_NAME_MAX) return -1;
    memset(f, 0, sizeof *f);
    memcpy(f->name, slash + 1, len);
    if (!hf_update_name_ok(f->name) || !colon[1] || strlen(colon + 1) > 10) return -1;
    for (colon++; *colon; colon++) {
        if (*colon < '0' || *colon > '9') return -1;
        size = size * 10 + (unsigned)(*colon - '0');
    }
    if (size > 0xFFFFFFFFull) return -1;
    f->id = id;
    f->size = (uint32_t)size;
    return 0;
}

/* A string token into `out` (`cap` with its terminator): -1 when it is no string or does not fit; json_string wants room
 * past the text, so it reads into a buffer of its own first. */
static int field(const char *json, const JsonTok *tok, char *out, size_t cap) {
    char text[96];
    if (json_string(json, tok, text, sizeof text) || strlen(text) >= cap) return -1;
    memcpy(out, text, strlen(text) + 1);
    return 0;
}

int hf_update_marker_parse(const char *json, size_t len, HfUpdateMarker *out) {
    JsonTok toks[HF_UPDATE_MAX_FILES + 24];
    char kind[64], entry[96];
    int n = json_parse(json, len, toks, (int)(sizeof toks / sizeof toks[0])), k, e, v, f, t, x, i;
    memset(out, 0, sizeof *out);
    if (n < 1 || toks[0].type != JT_OBJECT) return -1;
    k = json_find(json, toks, 0, "kind");
    e = json_find(json, toks, 0, "edition");
    v = json_find(json, toks, 0, "version");
    f = json_find(json, toks, 0, "folder");
    t = json_find(json, toks, 0, "title_save");
    x = json_find(json, toks, 0, "extdata");
    if (k < 0 || e < 0 || v < 0 || f < 0 || t < 0 || x < 0 || toks[x].type != JT_ARRAY ||
        toks[x].size > HF_UPDATE_MAX_FILES || field(json, &toks[k], kind, sizeof kind) || strcmp(kind, HF_UPDATE_KIND) ||
        field(json, &toks[e], out->edition, sizeof out->edition) ||
        field(json, &toks[v], out->version, sizeof out->version) ||
        field(json, &toks[f], out->folder, sizeof out->folder) || !hf_update_folder_ok(out->folder) ||
        toks[t].type != JT_PRIM)
        goto bad;
    if (toks[t].end - toks[t].start == 4 && !strncmp(json + toks[t].start, "true", 4)) out->title_save = 1;
    else if (toks[t].end - toks[t].start != 5 || strncmp(json + toks[t].start, "false", 5)) goto bad;
    for (i = x + 1; i < toks[x].next; i = toks[i].next) {
        if (toks[i].type != JT_STRING || json_string(json, &toks[i], entry, sizeof entry) ||
            file_parse(entry, &out->files[out->count]))
            goto bad;
        out->count++;
    }
    return 0;
bad:
    memset(out, 0, sizeof *out);
    return -1;
}

int hf_update_marker_ours(const HfUpdateMarker *m, const char *slug, const char *folder) {
    return slug && folder && hf_update_folder_ok(folder) && !strcmp(m->edition, slug) && !strcmp(m->folder, folder) &&
           !strcmp(m->version, folder + 19);
}

int hf_update_pointer_format(const char *folder, char *out, size_t cap) {
    int n;
    if (!hf_update_folder_ok(folder)) return -1;
    n = snprintf(out, cap, "{\"folder\": \"%s\"}\n", folder);
    return n < 0 || (size_t)n >= cap ? -1 : n;
}

int hf_update_pointer_parse(const char *json, size_t len, char folder[HF_SAVE_FOLDER_MAX]) {
    JsonTok toks[8];
    char text[HF_SAVE_FOLDER_MAX + 16];   /* json_string wants room for its longest piece past the name */
    int n = json_parse(json, len, toks, 8), f;
    size_t size;
    folder[0] = 0;
    if (n < 1 || toks[0].type != JT_OBJECT || (f = json_find(json, toks, 0, "folder")) < 0 ||
        json_string(json, &toks[f], text, sizeof text) || !hf_update_folder_ok(text))
        return -1;
    /* hf_update_folder_ok allows at most HF_SAVE_FOLDER_MAX - 1 letters; the bound is written out for the compiler,
     * whose -Wformat-truncation does not see it through a "%s" (B392) */
    size = strlen(text) + 1;
    if (size > HF_SAVE_FOLDER_MAX) return -1;
    memcpy(folder, text, size);
    return 0;
}

/* ---- texts ---- */

static const char *const TEXT[HT_COUNT][2] = {
    [HT_TITLE] = {"Heavenfall Launcher", "Heavenfall Launcher"},
    [HT_EDITION] = {"Edition", "Edición"},
    [HT_REGION] = {"Game region", "Región del juego"},
    [HT_INSTALLED] = {"Installed version", "Versión instalada"},
    [HT_LATEST] = {"Latest version", "Versión más reciente"},
    [HT_DUMP] = {"Game dump", "Volcado del juego"},
    [HT_LUMA] = {"Luma3DS", "Luma3DS"},
    [HT_FREE] = {"Free on the SD card", "Libre en la SD"},
    [HT_NONE] = {"none", "ninguna"},
    [HT_YES] = {"yes", "sí"},
    [HT_NO] = {"no", "no"},
    [HT_NOT_FOUND] = {"not found", "no encontrado"},
    [HT_UNKNOWN] = {"unknown", "desconocida"},
    [HT_CHECKING] = {"Checking...", "Comprobando..."},
    [HT_BTN_UPDATE] = {"Update", "Actualizar"},
    [HT_BTN_PLAY] = {"Play", "Jugar a"},
    [HT_BTN_PLAY_ORIGINAL] = {"Play the original MH4U", "Jugar al MH4U original"},
    [HT_BTN_CHECKS] = {"Checks", "Comprobaciones"},
    [HT_BTN_ONLINE] = {"Online play", "Juego en línea"},
    [HT_BTN_EXIT] = {"Exit", "Salir"},
    [HT_CANCEL_HINT] = {"B: cancel. Do not turn the console off.", "B: cancelar. No apagues la consola."},
    [HT_NO_SLEEP] = {"The console will not sleep meanwhile.", "La consola no entrará en reposo mientras tanto."},
    [HT_UPDATED] = {"Done: the mod is up to date.", "Listo: el mod está actualizado."},
    [HT_UP_TO_DATE] = {"Already up to date.", "Ya está actualizado."},
    [HT_CANCELLED] = {"Cancelled. Nothing was installed.", "Cancelado. No se ha instalado nada."},
    [HT_FAILED] = {"Failed", "Ha fallado"},
    [HT_NOTHING_INSTALLED] = {"Nothing was installed: your current title is untouched.",
                              "No se ha instalado nada: tu título actual sigue igual."},
    [HT_NO_DUMP] = {"No decrypted MH4U dump on the SD card. Make one with GodMode9 (it goes in gm9/out).",
                    "No hay ningún volcado descifrado de MH4U en la SD. Créalo con GodMode9 (va en gm9/out)."},
    [HT_NO_SET] = {"This version has no patch for your game's region.",
                   "Esta versión no tiene parche para la región de tu juego."},
    [HT_NEEDS_APP] = {"This version needs a newer launcher.", "Esta versión necesita un launcher más nuevo."},
    [HT_NO_NET] = {"No internet connection.", "No hay conexión a internet."},
    [HT_NO_RELEASE] = {"No version has been published yet.", "Todavía no se ha publicado ninguna versión."},
    [HT_APP_UPDATED] = {"The launcher was updated: open it again.", "El launcher se ha actualizado: vuelve a abrirlo."},
    [HT_NO_ROOM] = {"Not enough free space on the SD card.", "No hay espacio suficiente en la SD."},
    [HT_SAVE_OFFER] = {"Bring your MH4U save? It REPLACES all three hunters of this title and its system files "
                       "with MH4U's. Both saves are backed up first on the SD card, in:",
                       "¿Traer tu partida de MH4U? SUSTITUYE los tres cazadores de este título y sus archivos "
                       "de sistema por los de MH4U. Antes se copian las dos en la SD, en:"},
    [HT_SAVE_NEED_RUN] = {"Start the title once so it makes its save, then copy it.",
                          "Abre el título una vez para que cree su partida y después cópiala."},
    [HT_SAVE_DONE] = {"Save copied. The backups are on the SD card.",
                      "Partida copiada. Las copias de seguridad están en la SD."},
    [HT_SAVE_NONE] = {"No MH4U save found (cartridge or digital).",
                      "No se ha encontrado ninguna partida de MH4U (cartucho o digital)."},
    [HT_ONLINE_NEEDED] = {"Online play needs Nimbus (Pretendo).", "Para jugar en línea hace falta Nimbus (Pretendo)."},
    [HT_ONLINE_INSTALLED] = {"Online patch: installed", "Parche en línea: instalado"},
    [HT_ONLINE_INSTALLABLE] = {"Online patch: ready to install", "Parche en línea: se puede instalar"},
    [HT_ONLINE_UNSUPPORTED] = {"Online patch: not supported on this console",
                               "Parche en línea: no compatible con esta consola"},
    [HT_REBOOT] = {"Restart the console for it to take effect.", "Reinicia la consola para que surta efecto."},
    [HT_NOT_THERE] = {"MH4U not found (cartridge or digital).", "No se encuentra MH4U (cartucho o digital)."},
    [HT_NOT_INSTALLED] = {"Not installed yet: press Update first.", "Todavía no está instalado: pulsa Actualizar."},
    [HT_PROBE] = {"Test build: log in sdmc:/3ds/heavenfall", "Versión de prueba: registro en sdmc:/3ds/heavenfall"},
    [HT_PRESS_A] = {"A: yes", "A: sí"},
    [HT_PRESS_B] = {"B: no", "B: no"},
    [HT_ROUTE_SLOT] = {"The release's data does not match this game: checking it here (slower).",
                       "Los datos de la versión no encajan con este juego: se comprueba aquí (más lento)."},
    [HT_ROUTE_AM] = {"The system refused this way of installing: trying another.",
                     "El sistema ha rechazado este método de instalación: se prueba otro."},
    [HT_ROUTE_RETRY] = {"Trying another way to install. Nothing has been installed yet.",
                        "Se prueba otra forma de instalar. Todavía no se ha instalado nada."},
    [HT_PHASE_RELEASE] = {"Looking for the latest version", "Buscando la versión más reciente"},
    [HT_PHASE_APP_DOWNLOAD] = {"Downloading the new launcher", "Descargando el launcher nuevo"},
    [HT_PHASE_SET_DOWNLOAD] = {"Downloading the patch", "Descargando el parche"},
    [HT_PHASE_PROBE_DOWNLOAD] = {"Test download", "Descarga de prueba"},
    [HT_PHASE_OPEN] = {"Reading the patch and your game", "Leyendo el parche y tu juego"},
    [HT_PHASE_OPEN_SIZING] = {"Reading the patch and your game (sizing)", "Leyendo el parche y tu juego (midiendo)"},
    [HT_PHASE_PREPARE] = {"Preparing the title", "Preparando el título"},
    [HT_PHASE_HASH] = {"Checking the title (1 of 2)", "Comprobando el título (1 de 2)"},
    [HT_PHASE_WRITE] = {"Installing the title", "Instalando el título"},
    [HT_PHASE_WRITE_2] = {"Installing the title (2 of 2)", "Instalando el título (2 de 2)"},
    [HT_PHASE_AM] = {"The system is checking the title", "El sistema está comprobando el título"},
    [HT_WORKING] = {"Working: this can take some minutes.", "Trabajando: puede tardar unos minutos."},
    [HT_WHY_MEMORY] = {"not enough memory", "no hay memoria suficiente"},
    [HT_WHY_DUMP] = {"your game dump does not match the patch", "tu volcado del juego no coincide con el parche"},
    [HT_WHY_SD] = {"the SD card could not be read or written", "no se ha podido leer o escribir en la SD"},
    [HT_WHY_SET] = {"the patch file is damaged", "el archivo del parche está dañado"},
    [HT_WHY_AM] = {"the system refused the installation", "el sistema ha rechazado la instalación"},
    [HT_WHY_NET] = {"the download failed", "la descarga ha fallado"},
    [HT_WHY_OTHER] = {"unexpected error", "error inesperado"},
    [HT_CODE] = {"code", "código"},
    [HT_LANG_SWITCH] = {"SELECT: Español", "SELECT: English"},
    [HT_ENCRYPTED] = {"encrypted (decrypt it)", "cifrado (descífralo)"},
    [HT_OTHER_REGION] = {"another region", "de otra región"},
    [HT_ONLINE_ASK_INSTALL] = {"Install the online patch?", "¿Instalar el parche en línea?"},
    [HT_ONLINE_ASK_REMOVE] = {"Remove the online patch?", "¿Quitar el parche en línea?"},
    [HT_CHECKS_KEYS] = {"X: copy the MH4U save    A: back", "X: copiar la partida de MH4U    A: volver"},
    [HT_XX] = {"MH XX", "MH XX"},
    [HT_FOUND] = {"found", "encontrado"},
    [HT_XX_OTHER_VERSION] = {"another version (not used)", "otra versión (no se usa)"},
    [HT_XX_OTHER_NOTE] = {"Your MH XX dump is another version than this update's: installing without MH XX.",
                          "Tu volcado de MH XX es de otra versión que la de esta actualización: se instala sin MH XX."},
    [HT_XX_NO_SET_NOTE] = {"This version has no MH XX patch for your region: installing without MH XX.",
                           "Esta versión no tiene parche con MH XX para tu región: se instala sin MH XX."},
    [HT_PHASE_SET_DOWNLOAD_XX] = {"Downloading the patch with MH XX", "Descargando el parche con MH XX"},
    [HT_XX_NO_ROOM_NOTE] = {"MH XX does not fit in this console's memory: installing without MH XX.",
                            "MH XX no cabe en la memoria de esta consola: se instala sin MH XX."},
    [HT_HOME_UP_TO_DATE] = {"Up to date", "Al día"},
    [HT_HOME_NEW_VERSION] = {"A new version is out:", "Hay una versión nueva:"},
    [HT_HOME_NOT_INSTALLED] = {"Not installed yet", "Todavía no está instalado"},
    [HT_HOME_REPAIR] = {"The last install did not finish", "La última instalación no terminó"},
    [HT_HOME_CHECKING] = {"Looking for updates...", "Buscando actualizaciones..."},
    [HT_HOME_CHECK_FAILED] = {"Could not look for updates (no internet?)",
                              "No se han podido buscar actualizaciones (¿sin internet?)"},
    [HT_HOME_NEED_DUMP] = {"Your copy of MH4U is needed first", "Primero hace falta tu copia de MH4U"},
    [HT_HOME_DUMP_ENCRYPTED] = {"Your copy of MH4U is encrypted", "Tu copia de MH4U está cifrada"},
    [HT_HOME_DUMP_OTHER_REGION] = {"Your copy of MH4U is from another region", "Tu copia de MH4U es de otra región"},
    [HT_HOME_SETUP_HINT] = {"Set up shows you how, step by step.", "Configurar te lo explica paso a paso."},
    [HT_HOME_DUMP_MH4G] = {"Monster Hunter 4G works on an emulator only", "Monster Hunter 4G solo funciona en emulador"},
    [HT_HOME_MH4G_HINT] = {"On a 3DS this needs your copy of MH4U. For MH4G, use the PC program or the web page.",
                           "En la 3DS hace falta tu copia de MH4U. Para MH4G, usa el programa de PC o la web."},
    [HT_MH4G] = {"MH4G: emulator only", "MH4G: solo emulador"},
    [HT_HOME_INSTALL_HINT] = {"It takes about {}: keep the console charging.", "Tarda unos {}: deja la consola cargando."},
    [HT_HOME_INSTALLED_LABEL] = {"Installed", "Instalada"},
    [HT_HOME_LATEST_LABEL] = {"Latest", "Más reciente"},
    [HT_NOTES_TITLE] = {"What's new in", "Novedades de la"},
    [HT_NOTES_KEYS] = {"Up/Down: scroll", "Arriba/Abajo: desplazar"},
    [HT_BTN_INSTALL] = {"Install", "Instalar"},
    [HT_BTN_UPDATE_TO] = {"Update to", "Actualizar a la"},
    [HT_BTN_SETUP] = {"Set up", "Configurar"},
    [HT_BTN_MORE] = {"More", "Más"},
    [HT_BTN_INFO] = {"Information", "Información"},
    [HT_BTN_SAVE] = {"Bring my MH4U save", "Traer mi partida de MH4U"},
    [HT_BTN_LANGUAGE] = {"Español", "English"},
    [HT_BTN_BACK] = {"Back", "Volver"},
    [HT_BTN_PLAY_NOW] = {"Play now", "Jugar ahora"},
    [HT_BTN_SKIP] = {"Skip", "Saltar"},
    [HT_BTN_CHECK_AGAIN] = {"Check again", "Comprobar de nuevo"},
    [HT_BTN_CONTINUE] = {"Continue", "Continuar"},
    [HT_BTN_NOTES] = {"What's new", "Novedades"},
    [HT_STAGE_DOWNLOAD] = {"Downloading", "Descargando"},
    [HT_STAGE_INSTALL] = {"Installing", "Instalando"},
    [HT_STAGE_FINISH] = {"Finishing", "Terminando"},
    [HT_TASK_ETA] = {"About {} left", "Quedan unos {}"},
    [HT_TASK_ETA_UNKNOWN] = {"Working out the time left...", "Calculando el tiempo que falta..."},
    [HT_CANCEL_AGAIN] = {"Press B again to cancel.", "Pulsa B otra vez para cancelar."},
    [HT_CANNOT_CANCEL] = {"This step cannot be cancelled: it ends soon.",
                          "Este paso no se puede cancelar: termina enseguida."},
    [HT_BTN_KEEP_SCREENS] = {"Keep the screens on", "Mantener pantallas encendidas"},
    [HT_BTN_LET_SCREENS] = {"Let the screens turn off", "Dejar que se apaguen"},
    [HT_SCREENS_STAY_ON] = {"The screens stay on until it ends.", "Las pantallas se quedan encendidas hasta el final."},
    [HT_BTN_CANCEL] = {"Cancel", "Cancelar"},
    [HT_BTN_CANCEL_AGAIN] = {"Tap again to cancel", "Toca otra vez para cancelar"},
    [HT_SCREENS_OFF_HINT] = {"The screens turn off to save battery: press any button to see them.",
                             "Las pantallas se apagan para ahorrar batería: pulsa cualquier botón para verlas."},
    [HT_BATTERY_LOW] = {"The battery is low and this takes about {}: connect the charger. Go on anyway?",
                        "Queda poca batería y esto tarda unos {}: conecta el cargador. ¿Seguir igualmente?"},
    [HT_DONE_READY] = {"Done: {} is ready to play.", "Listo: ya puedes jugar a {}."},
    [HT_FAIL_DUMP] = {"Your copy of MH4U does not match this update.",
                      "Tu copia de MH4U no coincide con esta actualización."},
    [HT_FAIL_MEMORY] = {"There was not enough memory.", "No había memoria suficiente."},
    [HT_FAIL_SD] = {"The SD card could not be read or written.", "No se ha podido leer o escribir en la SD."},
    [HT_FAIL_SET] = {"The downloaded patch is damaged.", "El parche descargado está dañado."},
    [HT_FAIL_AM] = {"The system refused the installation.", "El sistema ha rechazado la instalación."},
    [HT_FAIL_OTHER] = {"Something unexpected went wrong.", "Algo inesperado ha fallado."},
    [HT_TODO_ROOM] = {"Free {} on the SD card and try again.", "Libera {} en la SD y vuelve a intentarlo."},
    [HT_TODO_NET] = {"Connect to the internet in System Settings, then try again.",
                     "Conéctate a internet en la Configuración de la consola y vuelve a intentarlo."},
    [HT_TODO_DUMP] = {"Make a new copy with GodMode9: Set up shows you how.",
                      "Haz una copia nueva con GodMode9: Configurar te lo explica."},
    [HT_TODO_RESTART] = {"Restart the console and try again.", "Reinicia la consola y vuelve a intentarlo."},
    [HT_TODO_RETRY] = {"Try again: it is downloaded anew.", "Vuelve a intentarlo: se descargará de nuevo."},
    [HT_SIMPLE_DISPLAY] = {"Simple display", "Pantalla sencilla"},
    [HT_APP_RESTARTING] = {"The launcher was updated: it opens again by itself.",
                           "El launcher se ha actualizado: se vuelve a abrir solo."},
    [HT_APP_REOPEN] = {"The launcher was updated: open it again and it goes on by itself.",
                       "El launcher se ha actualizado: vuelve a abrirlo y seguirá solo."},
    [HT_RESUMING] = {"Going on with the update...", "Siguiendo con la actualización..."},
    [HT_START_EXIT] = {"START: exit", "START: salir"},
    [HT_PHASE_APP_INSTALL] = {"Installing the new launcher", "Instalando el launcher nuevo"},
    [HT_SIMPLE_FOOTER] = {"R at start: full display. START: exit", "R al iniciar: gráficos. START: salir"},
    [HT_DONE_SAVE_HINT] = {"Play once, then open the launcher again to bring your MH4U save.",
                           "Juega una vez y vuelve a abrir el launcher para traer tu partida de MH4U."},
    [HT_GUIDE_DUMP_TITLE] = {"Copy your MH4U with GodMode9", "Copia tu MH4U con GodMode9"},
    [HT_GUIDE_DUMP_WHY] = {"Heavenfall is made from your own game: a copy of it must be on the SD card.",
                           "Heavenfall se crea a partir de tu propio juego: hace falta una copia en la SD."},
    [HT_GUIDE_GM9_START] = {"1. Turn the console off. Hold START and turn it on: GodMode9 opens.",
                            "1. Apaga la consola. Mantén START y enciéndela: se abre GodMode9."},
    [HT_GUIDE_CART] = {"2. A cartridge: open \"[C:] GAMECART\", press A on \"<TitleID>.trim.3ds\" and choose "
                       "\"Copy to 0:/gm9/out\".",
                       "2. Un cartucho: abre \"[C:] GAMECART\", pulsa A en \"<TitleID>.trim.3ds\" y elige "
                       "\"Copy to 0:/gm9/out\"."},
    [HT_GUIDE_DIGITAL] = {"3. A digital copy: press HOME, then \"Title manager\", \"[A:] SD CARD\", the game, "
                          "\"Manage Title...\" and \"Build CIA (standard)\".",
                          "3. Una copia digital: pulsa HOME y luego \"Title manager\", \"[A:] SD CARD\", el juego, "
                          "\"Manage Title...\" y \"Build CIA (standard)\"."},
    [HT_GUIDE_GM9_END] = {"4. The copy goes to gm9/out. Restart the console, open the launcher and press Check again.",
                          "4. La copia va a gm9/out. Reinicia la consola, abre el launcher y pulsa Comprobar de nuevo."},
    [HT_GUIDE_DECRYPT_TITLE] = {"Decrypt your copy of MH4U", "Descifra tu copia de MH4U"},
    [HT_GUIDE_DECRYPT_OPEN] = {"2. Open \"[0:] SDCARD\", then gm9 and out, and press A on your copy.",
                               "2. Abre \"[0:] SDCARD\", luego gm9 y out, y pulsa A en tu copia."},
    [HT_GUIDE_DECRYPT_CHOOSE] = {"3. Choose \"NCSD image options...\" (a .3ds) or \"CIA image options...\" (a .cia), "
                                 "then \"Decrypt file (...)\".",
                                 "3. Elige \"NCSD image options...\" (un .3ds) o \"CIA image options...\" (un .cia) y "
                                 "luego \"Decrypt file (...)\"."},
    [HT_GUIDE_XX_TITLE] = {"Optional: your MH XX", "Opcional: tu MH XX"},
    [HT_GUIDE_XX_WHY] = {"With a copy of MH XX, Heavenfall adds gear looks and rare materials from MH XX. Copy it the "
                         "same way, or skip this step.",
                         "Con una copia de MH XX, Heavenfall añade aspectos de equipo y materiales raros de MH XX. "
                         "Cópiala igual o sáltate este paso."},
    [HT_GUIDE_XX_ENCRYPTED] = {"Your copy of MH XX is encrypted: decrypt it with these steps.",
                               "Tu copia de MH XX está cifrada: descífrala con estos pasos."},
    [HT_GUIDE_INSTALL_TITLE] = {"Ready to install", "Todo listo para instalar"},
    [HT_GUIDE_INSTALL_STEP] = {"The launcher downloads the patch and makes the game from your copy, which stays as it is.",
                               "El launcher descarga el parche y crea el juego a partir de tu copia, que no cambia."},
    [HT_GUIDE_SAVE_TITLE] = {"Bring your MH4U save", "Trae tu partida de MH4U"},
    [HT_GUIDE_SAVE_RUN] = {"1. Start {} once so it makes its save, then come back here.",
                           "1. Abre {} una vez para que cree su partida y vuelve aquí."},
    [HT_GUIDE_SAVE_COPY] = {"2. Press Bring my MH4U save. Both saves are backed up on the SD card first.",
                            "2. Pulsa Traer mi partida de MH4U. Antes se guarda una copia de las dos en la SD."},
    [HT_GUIDE_DONE_TITLE] = {"All set", "Todo listo"},
    [HT_GUIDE_DONE_STEP] = {"{} is installed: start it here with Play now, or from the HOME Menu.",
                            "{} está instalado: ábrelo aquí con Jugar ahora o desde el menú HOME."},
    [HT_SAVE_BACKING_UP] = {"Backing up both saves to the SD card...",
                            "Haciendo copia de seguridad de las dos partidas en la SD..."},
    [HT_SAVE_COPYING] = {"Copying your MH4U save... Do not turn the console off.",
                         "Copiando tu partida de MH4U... No apagues la consola."},
    [HT_STARTING_GAME] = {"Starting the game...", "Abriendo el juego..."},
    [HT_ONLINE_WORKING] = {"Changing the online patch...", "Cambiando el parche en línea..."},
    [HT_CLOSING] = {"Closing...", "Cerrando..."},
    [HT_LANG_NOW] = {"Language: English", "Idioma: español"},
    [HT_SAVE_BACKUP_FAILED] = {"The saves could not be backed up, so nothing was copied: both are untouched.",
                               "No se han podido copiar las partidas a la SD, así que no se ha copiado nada: "
                               "las dos siguen igual."},
    [HT_SAVE_COPY_FAILED] = {"The save copy failed. Both saves were backed up to the SD card first.",
                             "No se ha podido copiar la partida. Las dos se guardaron antes en la SD."},
    /* the split title: the game data title */
    [HT_HOME_GAME_MISSING] = {"The game data is missing", "Faltan los datos del juego"},
    [HT_HOME_GAME_UPDATE] = {"The game data needs to be installed", "Hay que instalar los datos del juego"},
    [HT_HOME_GAME_HINT] = {"Press Update: it is made from your MH4U copy, once, and takes a while.",
                           "Pulsa Actualizar: se hace con tu copia de MH4U, una sola vez, y tarda un rato."},
    [HT_GAME_DATA] = {"Game data", "Datos del juego"},
    [HT_GAME_VALUE_OK] = {"installed", "instalados"},
    [HT_GAME_VALUE_MISSING] = {"missing", "faltan"},
    [HT_GAME_VALUE_UPDATE] = {"to be installed", "por instalar"},
    [HT_NO_GAME_START] = {"The game data is missing, so the game cannot start. Press Update to install it.",
                          "Faltan los datos del juego, así que no se puede abrir. Pulsa Actualizar para instalarlos."},
    [HT_GAME_NOTE] = {"Installing the game data from your copy: once, until your copy changes.",
                      "Instalando los datos del juego con tu copia: una sola vez, hasta que tu copia cambie."},
    [HT_MOD_NOTE] = {"Installing the mod", "Instalando el mod"},
    [HT_PHASE_GAME_CHECK] = {"Checking the game data", "Comprobando los datos del juego"},
    [HT_PHASE_XX_FILES] = {"Checking your MH XX files", "Comprobando los archivos de tu MH XX"},
    [HT_FAIL_GAME_CHECK] = {"The game data was installed, but the system cannot open it. The game would not start.",
                            "Los datos del juego se instalaron, pero el sistema no puede abrirlos. "
                            "El juego no arrancaría."},
    [HT_XX_FILES_NOTE] = {"Your MH XX is another printing, but its files are the ones needed: it is used.",
                          "Tu MH XX es otra edición, pero sus archivos son los necesarios: se usa."},
    [HT_ONLINE_DAMAGED] = {"Online patch: its file is damaged (Remove fixes it)",
                           "Parche en línea: su archivo está dañado (Quitar lo arregla)"},
    [HT_OLD_REMOVED] = {"The old version was removed to make room for the new one: update again to install it.",
                        "La versión anterior se quitó para dejar sitio a la nueva: actualiza otra vez para instalarla."},
    [HT_FAIL_SAVE_BACKUP] = {"Your save could not be copied to the SD card first, so nothing was changed.",
                             "No se pudo copiar antes tu partida a la SD, así que no se ha cambiado nada."},
    /* the save across an update (launcher.md, "The save across an update") */
    [HT_SAVE_RESTORE_OFFER] = {"Put your Heavenfall save back now? The update had to remove the title, and the system "
                               "took its save with it. What the title holds now is backed up first.",
                               "¿Devolver ahora tu partida de Heavenfall? La actualización tuvo que quitar el título y el "
                               "sistema se llevó su partida. Antes se guarda una copia de lo que tiene ahora."},
    [HT_SAVE_RESTORE_RUN_FIRST] = {"Your save is safe on the SD card. Start the game once, close it, and open the "
                                   "launcher again: it puts your save back.",
                                   "Tu partida está a salvo en la SD. Abre el juego una vez, ciérralo y vuelve a abrir "
                                   "el launcher: él devuelve tu partida."},
    [HT_SAVE_RESTORING] = {"Putting your save back... Do not turn the console off.",
                           "Devolviendo tu partida... No apagues la consola."},
    [HT_SAVE_RESTORED] = {"Your save is back.", "Tu partida ha vuelto."},
    [HT_SAVE_RESTORE_FAILED] = {"Your save could not be put back. It is still safe on the SD card: the launcher offers "
                                "it again each time it opens.",
                                "No se pudo devolver tu partida. Sigue a salvo en la SD: el launcher te lo vuelve a "
                                "ofrecer cada vez que lo abras."},
    [HT_HOME_XX_CAME] = {"MH XX found", "MH XX encontrado"},
    [HT_HOME_XX_HINT] = {"Press Update to add its gear looks and rare materials.",
                         "Pulsa Actualizar para añadir sus aspectos de equipo y materiales raros."},
    [HT_BTN_REINSTALL] = {"Reinstall", "Reinstalar"},
    [HT_REINSTALL_ASK] = {"Install the latest version again? Your save is backed up first and comes back after.",
                          "¿Instalar otra vez la última versión? Tu partida se copia antes y vuelve después."},
    [HT_HOME_APP_NEW] = {"A new launcher is out", "Hay un launcher nuevo"},
    [HT_HOME_APP_HINT] = {"Press Update: it takes a few seconds.", "Pulsa Actualizar: tarda unos segundos."},
    [HT_APP_NOW] = {"The launcher was updated: version {}.", "El launcher se ha actualizado: versión {}."},
    [HT_HOME_LATER] = {"HOME is off while this works: it comes back at the end.",
                       "HOME no funciona mientras esto trabaja: vuelve al terminar."},
    [HT_BTN_CHEATS_OFF] = {"Cheats: off", "Trucos: no"},
    [HT_BTN_CHEATS_ON] = {"Cheats: on", "Trucos: sí"},
    [HT_CHEATS_ASK_ON] = {"Turn cheats on? The game gets a Cheats group in Mod Settings (START menu, third page). "
                          "Never play with others, locally or online, without telling them you use cheats.",
                          "¿Activar los trucos? El juego tendrá un grupo de trucos en Ajustes del mod (menú START, "
                          "tercera página). Nunca juegues con otros, en local u online, sin decirles que usas trucos."},
    [HT_CHEATS_ASK_OFF] = {"Turn cheats off? The Cheats group disappears from Mod Settings.",
                           "¿Desactivar los trucos? El grupo de trucos desaparece de los Ajustes del mod."},
    [HT_CHEATS_DONE_ON] = {"Cheats are on. They show up the next time the game starts.",
                           "Trucos activados. Aparecerán la próxima vez que se inicie el juego."},
    [HT_CHEATS_DONE_OFF] = {"Cheats are off. They go away the next time the game starts.",
                            "Trucos desactivados. Desaparecerán la próxima vez que se inicie el juego."},
    [HT_CHEATS_NO_EXTDATA] = {"Start the game once first, then come back to turn cheats on or off.",
                              "Inicia el juego una vez y vuelve aquí para activar o desactivar los trucos."},
    [HT_CHEATS_FAILED] = {"The cheats switch could not be written: nothing was changed.",
                          "No se pudo escribir el interruptor de los trucos: no se ha cambiado nada."},
    /* Bring (the PC program's Saves page words) */
    [HT_BTN_BRING] = {"Bring from MH4U", "Traer de MH4U"},
    [HT_BRING_STATE] = {"Choose a slot: MH4U's hunter comes into Heavenfall. MH4U's save is never changed.",
                        "Elige una ranura: el cazador de MH4U pasa a Heavenfall. La partida de MH4U nunca cambia."},
    [HT_BRING_SLOT] = {"Slot", "Ranura"},
    [HT_BRING_EMPTY] = {"empty", "vacía"},
    [HT_BRING_DAMAGED] = {"damaged", "dañada"},
    [HT_BRING_COMMON] = {"Event quests, shared data", "Misiones de evento y datos"},
    [HT_BRING_OFFER] = {"Bring a hunter from your MH4U save into Heavenfall now? MH4U's save is never changed.",
                        "¿Traer ahora un cazador de tu partida de MH4U a Heavenfall? La partida de MH4U nunca cambia."},
    [HT_BRING_NO_WORLD] = {"Start Heavenfall once first: it makes its own save. Then open the launcher again.",
                           "Abre Heavenfall una vez primero: así crea su propia partida. Después vuelve a abrir el "
                           "launcher."},
    [HT_BRING_NO_HUNTER] = {"MH4U has no hunter in that slot.", "MH4U no tiene ningún cazador en esa ranura."},
    [HT_BRING_TAKEN] = {"Heavenfall's slot already has a hunter. Bringing replaces it with MH4U's; Heavenfall's is "
                        "backed up to the SD card first. Go on?",
                        "Esa ranura de Heavenfall ya tiene un cazador. Traer lo cambia por el de MH4U; antes se guarda "
                        "una copia del de Heavenfall en la SD. ¿Seguir?"},
    [HT_BRING_WORKING] = {"Bringing your hunter... Do not turn the console off.",
                          "Trayendo tu cazador... No apagues la consola."},
    [HT_BRING_DONE] = {"The hunter is now in Heavenfall. What it replaced is backed up on the SD card.",
                       "El cazador ya está en Heavenfall. Lo que sustituyó está copiado en la SD."},
    [HT_BRING_LEFT_OVER] = {"Some Heavenfall items found no room in the box: they stay in your Heavenfall Beta save.",
                            "Algunos objetos de Heavenfall no cabían en la caja: siguen en tu partida de Heavenfall "
                            "Beta."},
    [HT_BRING_USE_PC] = {"This hunter has Heavenfall Beta data this launcher cannot join: bring it with the PC "
                         "program. Nothing was changed.",
                         "Este cazador tiene datos de Heavenfall Beta que este launcher no puede unir: tráelo con el "
                         "programa del PC. No se ha cambiado nada."},
    [HT_BRING_CORRUPT] = {"MH4U's save of that slot is damaged, so nothing was changed.",
                          "La partida de MH4U de esa ranura está dañada, así que no se ha cambiado nada."},
    [HT_BRING_FAILED] = {"The Bring failed. Heavenfall's files are back as they were, and a copy is on the SD card.",
                         "No se pudo traer. Los archivos de Heavenfall están como antes y hay una copia en la SD."},
    [HT_BRING_FAILED_KEPT] = {"The Bring failed and Heavenfall's files could not all be put back. They are safe on the "
                              "SD card, in the folder shown below.",
                              "No se pudo traer y no todos los archivos de Heavenfall volvieron a su sitio. Están a "
                              "salvo en la SD, en la carpeta de abajo."},
    [HT_BRING_COMMON_ASK] = {"Bring MH4U's event quests and shared data into Heavenfall? They replace Heavenfall's, "
                             "which are backed up first. Hunters are not touched.",
                             "¿Traer las misiones de evento y los datos compartidos de MH4U a Heavenfall? Sustituyen a "
                             "los de Heavenfall, que antes se copian. Los cazadores no cambian."},
    [HT_BRING_COMMON_DONE] = {"Event quests and shared data brought. What they replaced is backed up on the SD card.",
                              "Misiones de evento y datos compartidos traídos. Lo que sustituyeron está copiado en la "
                              "SD."},
    [HT_BRING_NOTHING] = {"MH4U has no event quests or shared data to bring yet.",
                          "MH4U todavía no tiene misiones de evento ni datos compartidos que traer."},
    [HT_BRING_NOT_DONE] = {"The hunter could not be brought, so nothing was changed.",
                           "No se ha podido traer el cazador, así que no se ha cambiado nada."},
    [HT_GUIDE_BRING_COPY] = {"2. Press Bring from MH4U and choose a slot. Heavenfall's files are backed up on the SD "
                             "card first.",
                             "2. Pulsa Traer de MH4U y elige una ranura. Antes se copian los archivos de Heavenfall en "
                             "la SD."},
    [HT_LEGACY_MOVED] = {"Your earlier Heavenfall hunter is now in Heavenfall's own save. The old files stay on the SD "
                         "card.",
                         "Tu cazador anterior de Heavenfall ya está en la partida propia de Heavenfall. Los archivos "
                         "antiguos siguen en la SD."},
    [HT_LEGACY_WAIT] = {"Your earlier Heavenfall hunters will move to Heavenfall's own save: start Heavenfall once, "
                        "then open the launcher again.",
                        "Tus cazadores anteriores de Heavenfall pasarán a la partida propia de Heavenfall: inicia "
                        "Heavenfall una vez y vuelve a abrir el lanzador."},
    [HT_BRING_CUT_BACK] = {"A Bring was cut short last time. The Heavenfall files it had changed were put back from the "
                           "SD card's copy.",
                           "Un Traer se interrumpió la última vez. Los archivos de Heavenfall que había cambiado se "
                           "han devuelto desde la copia de la SD."},
    [HT_BRING_CUT_KEPT] = {"A Bring was cut short last time. Files the game saved since were left as they are; the "
                           "rest were put back from the SD card's copy.",
                           "Un Traer se interrumpió la última vez. Lo que el juego guardó después se ha dejado como "
                           "está; el resto se ha devuelto desde la copia de la SD."},
    /* More > MH4U saves of the edition on its own extdata (Bring, Take to MH4U, Restore) */
    [HT_BTN_SAVES] = {"MH4U saves", "Partidas de MH4U"},
    [HT_SAVES_STATE] = {"Bring a hunter from MH4U, take one back to MH4U, or put MH4U's save back as it was. Every "
                        "change is backed up on the SD card first.",
                        "Trae un cazador de MH4U, lleva uno a MH4U o deja la partida de MH4U como estaba. Antes de "
                        "cada cambio se hace una copia en la SD."},
    [HT_BTN_TO_MH4U] = {"Take my save to MH4U", "Llevar mi partida a MH4U"},
    [HT_BTN_UNDO_TO_MH4U] = {"Restore MH4U's save", "Recuperar la partida de MH4U"},
    [HT_TO_MH4U_STATE] = {"Choose a slot: its hunter goes into MH4U's save, clean; what MH4U lacks waits beside it.",
                          "Elige una ranura: su cazador pasa limpio a la partida de MH4U; lo que MH4U no tiene "
                          "espera al lado."},
    [HT_TO_MH4U_SHARED] = {"Event quests, shared data", "Misiones de evento y datos"},
    [HT_TO_MH4U_OTHER_REGION] = {"The MH4U found is of the other region, so its save cannot take this one. Nothing "
                                 "was changed.",
                                 "El MH4U encontrado es de la otra región, así que su partida no puede recibir esta. "
                                 "No se ha cambiado nada."},
    [HT_TO_MH4U_NO_ARCHIVE] = {"MH4U has no save yet: start MH4U once so it makes it, then come back.",
                               "MH4U todavía no tiene partida: ábrelo una vez para que la cree y vuelve aquí."},
    [HT_TO_MH4U_NOT_CLEAN] = {"MH4U would not know all of this hunter's save, so nothing was changed.",
                              "MH4U no entendería toda la partida de este cazador, así que no se ha cambiado nada."},
    [HT_TO_MH4U_ASK] = {"Take this slot's hunter to MH4U's save? What MH4U's slot holds is backed up on the SD card "
                        "first.",
                        "¿Llevar el cazador de esta ranura a la partida de MH4U? Antes se copia en la SD lo que "
                        "tiene esa ranura de MH4U."},
    [HT_TO_MH4U_SHARED_ASK] = {"Take the event quests and shared data to MH4U? MH4U's are backed up on the SD card "
                               "first.",
                               "¿Llevar las misiones de evento y los datos compartidos a MH4U? Antes se copian los "
                               "de MH4U en la SD."},
    [HT_TO_MH4U_BACK] = {"MH4U's hunter here has more play time than this one: you would go back in time. Go on?",
                         "El cazador de MH4U tiene más tiempo jugado que este: volverías atrás en el tiempo. "
                         "¿Seguir?"},
    [HT_TO_MH4U_WORKING] = {"Moving your save to MH4U... Do not turn the console off.",
                            "Llevando tu partida a MH4U... No apagues la consola."},
    [HT_TO_MH4U_DONE] = {"MH4U now has this save. What it replaced is backed up on the SD card.",
                         "MH4U ya tiene esta partida. Lo que sustituyó está copiado en la SD."},
    [HT_TO_MH4U_FAILED] = {"It failed. MH4U's save is back as it was, and the backups are on the SD card.",
                           "No se pudo. La partida de MH4U está como antes y las copias están en la SD."},
    [HT_TO_MH4U_FAILED_KEPT] = {"It failed and MH4U's save could not be fully put back. The backups are on the SD "
                                "card, in the folder shown below.",
                                "No se pudo y la partida de MH4U no volvió entera a su sitio. Las copias están en "
                                "la SD, en la carpeta de abajo."},
    [HT_TO_MH4U_BAD_FILE] = {"A save file cannot be read, so nothing was changed.",
                             "Un archivo de partida no se puede leer, así que no se ha cambiado nada."},
    [HT_UNDO_NONE] = {"There is no save taken to MH4U to put back, or its backup is gone.",
                      "No hay ninguna partida llevada a MH4U que recuperar, o su copia ya no está."},
    [HT_UNDO_ASK] = {"Put MH4U's save back as it was before the last save went in? What MH4U holds now is backed up "
                     "first.",
                     "¿Dejar la partida de MH4U como estaba antes de llevarle la última? Antes se copia lo que "
                     "tiene ahora."},
    [HT_UNDO_DONE] = {"MH4U's save is back as it was.", "La partida de MH4U está como estaba."},
    [HT_MEDIUM_ASK] = {"MH4U is on the cartridge and on the SD card (digital). Use the cartridge's save? A: the "
                       "cartridge's. B: the digital game's.",
                       "MH4U está en el cartucho y en la SD (digital). ¿Usar la partida del cartucho? A: la del "
                       "cartucho. B: la del juego digital."},
    [HT_MH4U_ON_CARTRIDGE] = {"MH4U's save used: the cartridge's", "Partida de MH4U usada: la del cartucho"},
    [HT_MH4U_ON_DIGITAL] = {"MH4U's save used: the digital game's", "Partida de MH4U usada: la del juego digital"},
    /* Heavenfall Beta's earlier save: the source of a Bring, and the move after an update (saves_move_in) */
    [HT_BRING_EARLIER_STATE] = {"Choose a slot: the hunter of your earlier Heavenfall Beta save comes into its new "
                                "save.",
                                "Elige una ranura: el cazador de tu partida anterior de Heavenfall Beta pasa a su "
                                "partida nueva."},
    [HT_BRING_EARLIER_SIDE] = {"Earlier", "Anterior"},
    [HT_BRING_FROM_MH4U] = {"From MH4U", "Desde MH4U"},
    [HT_BRING_FROM_EARLIER] = {"From the earlier save", "Desde la partida anterior"},
    [HT_MOVE_WAIT] = {"Your hunters move into Heavenfall Beta's new save: start Heavenfall Beta once, to its title "
                      "screen, then open the launcher again.",
                      "Tus cazadores pasan a la partida nueva de Heavenfall Beta: ábrelo una vez, hasta su pantalla "
                      "de título, y vuelve a abrir el lanzador."},
    [HT_MOVE_WORKING] = {"Moving your hunters into the new save... Do not turn the console off.",
                         "Pasando tus cazadores a la partida nueva... No apagues la consola."},
    [HT_MOVE_DONE] = {"Your hunters are now in Heavenfall Beta's own save, and MH4U keeps a clean copy of them. "
                      "Everything is backed up on the SD card.",
                      "Tus cazadores ya están en la partida propia de Heavenfall Beta y MH4U guarda una copia limpia. "
                      "Todo está copiado en la SD."},
    [HT_MOVE_KEPT] = {"MH4U's hunter in this slot is another one or has played longer, so MH4U's save of it was left "
                      "as it is.",
                      "El cazador de MH4U en esta ranura es otro o ha jugado más, así que esa partida de MH4U se ha "
                      "dejado como estaba."},
    [HT_MOVE_NOT_BROUGHT] = {"This slot's earlier hunter could not be read, so it stays in the earlier save.",
                             "El cazador anterior de esta ranura no se pudo leer, así que sigue en la partida "
                             "anterior."},
    [HT_MOVE_TAKEN] = {"Heavenfall Beta's new save already has hunters, so the earlier ones were not moved: bring "
                       "them from More > MH4U saves.",
                       "La partida nueva de Heavenfall Beta ya tiene cazadores, así que los anteriores no se han "
                       "pasado: tráelos desde Más > Partidas de MH4U."},
    [HT_MOVE_FAILED] = {"Your hunters could not be moved now; nothing was lost. The launcher tries again next time.",
                        "No se han podido pasar tus cazadores ahora; no se ha perdido nada. El lanzador lo vuelve a "
                        "intentar la próxima vez."},
    [HT_MOVE_EXPORT_FAILED] = {"Your hunters are in Heavenfall Beta's own save, but MH4U's copy could not be written: "
                               "MH4U's save is as it was.",
                               "Tus cazadores están en la partida propia de Heavenfall Beta, pero no se pudo escribir "
                               "la copia de MH4U: su partida está como estaba."},
    [HT_TO_MH4U_NO_HUNTER] = {"There is no hunter in that slot to take.",
                              "No hay ningún cazador en esa ranura que llevar."},
    [HT_TO_MH4U_NOT_BACK] = {"The hunter would not come back whole from MH4U, so nothing was changed.",
                             "El cazador no volvería entero de MH4U, así que no se ha cambiado nada."},
    [HT_TO_MH4U_FULL] = {"This slot's file for what MH4U lacks is full, so nothing was changed.",
                         "El archivo de esta ranura para lo que MH4U no tiene está lleno, así que no se ha cambiado "
                         "nada."},
    [HT_TO_MH4U_OTHER] = {"MH4U's slot holds another hunter. Replace it? It is backed up on the SD card first.",
                          "La ranura de MH4U tiene otro cazador. ¿Sustituirlo? Antes se copia en la SD."},
    [HT_TO_MH4U_REPLACE] = {"MH4U's slot already holds this hunter. Replace it with this save? It is backed up first.",
                            "La ranura de MH4U ya tiene este cazador. ¿Cambiarlo por esta partida? Antes se copia."},
    /* Heavenfall Beta's More > MH4U saves (its game plays on the title's save) */
    [HT_BETA_SAVES_STATE] = {"Bring replaces all three of this title's hunters and its system files with MH4U's. "
                             "Take moves one slot. Both saves are backed up on the SD card first.",
                             "Traer sustituye los tres cazadores de este título y sus archivos de sistema por los de "
                             "MH4U. Llevar mueve una ranura. Antes se copian las dos en la SD."},
    [HT_BETA_TO_STATE] = {"Choose a slot: Heavenfall Beta's hunter goes into MH4U's save. Play time on each side is "
                          "shown.",
                          "Elige una ranura: el cazador de Heavenfall Beta pasa a la partida de MH4U. Se ve el "
                          "tiempo jugado de cada lado."},
    [HT_BETA_TO_SHARED] = {"System files", "Archivos de sistema"},
    [HT_BETA_TO_NOT_CLEAN] = {"Load and save this hunter once in Heavenfall Beta first, so its save is plain MH4U's. "
                              "Nothing was changed.",
                              "Carga y guarda este cazador una vez en Heavenfall Beta antes, para que su partida sea "
                              "la normal de MH4U. No se ha cambiado nada."},
    [HT_BETA_TO_ASK] = {"Replace MH4U's save of this slot with Heavenfall Beta's? Both saves are backed up on the SD "
                        "card first.",
                        "¿Cambiar la partida de MH4U de esta ranura por la de Heavenfall Beta? Antes se copian las "
                        "dos en la SD."},
    [HT_BETA_TO_SHARED_ASK] = {"Replace MH4U's system files with Heavenfall Beta's? Both saves are backed up on the SD "
                               "card first.",
                               "¿Cambiar los archivos de sistema de MH4U por los de Heavenfall Beta? Antes se copian "
                               "las dos en la SD."},
    [HT_BETA_TO_BACK] = {"MH4U's hunter here has more play time than Heavenfall Beta's: you would go back in time. "
                         "Go on?",
                         "El cazador de MH4U tiene más tiempo jugado que el de Heavenfall Beta: volverías atrás en "
                         "el tiempo. ¿Seguir?"},
    [HT_BETA_TO_DONE] = {"MH4U now has this save. Both saves are backed up on the SD card.",
                         "MH4U ya tiene esta partida. Las dos están copiadas en la SD."},
    [HT_BETA_TO_BAD_FILE] = {"A save file is not the size MH4U's files have, so nothing was changed.",
                             "Un archivo de partida no tiene el tamaño de los de MH4U, así que no se ha cambiado "
                             "nada."},
    [HT_BETA_UNDO_ASK] = {"Put MH4U's save back as it was before Heavenfall Beta's went in? What MH4U holds now is "
                          "backed up first.",
                          "¿Dejar la partida de MH4U como estaba antes de llevarle la de Heavenfall Beta? Antes se "
                          "copia lo que tiene ahora."},
    [HT_TO_MH4U_DIFFER] = {"(!) Different hunters in one slot: both games share that slot's card file, so each "
                           "overwrites the other's item sets, equipment sets and Guild Card book.",
                           "(!) Cazadores distintos en una ranura: los dos juegos comparten su archivo de tarjeta y "
                           "cada uno sobrescribe los sets de objetos y equipo y el libro de Tarjetas del otro."},
    [HT_HOME_ONLINE_HINT] = {"Online play needs the online patch, which is missing: press Online patch, then restart "
                             "the console.",
                             "Para jugar en línea falta el parche en línea: pulsa Parche en línea y reinicia la "
                             "consola."},
    [HT_BTN_ONLINE_PATCH] = {"Online patch", "Parche en línea"},
};

const char *hf_text(HfLang lang, HfText id) {
    const char *t;
    if ((unsigned)id >= HT_COUNT || (unsigned)lang > 1) return "";
    t = TEXT[id][lang];
    return t ? t : "";
}

HfLang hf_lang_from_system(int cfg_language) { return cfg_language == 5 ? HF_LANG_ES : HF_LANG_EN; }

/* The letters past ASCII the texts use, by code point, and their code page 437 byte (the console font's). */
static const struct { uint32_t cp; unsigned char b; } CP437[] = {
    {0xE1, 0xA0}, {0xE9, 0x82}, {0xED, 0xA1}, {0xF3, 0xA2}, {0xFA, 0xA3}, {0xF1, 0xA4}, {0xD1, 0xA5},
    {0xBF, 0xA8}, {0xA1, 0xAD}, {0xC9, 0x90}, {0xFC, 0x81}, {0xDC, 0x9A},
};

size_t hf_cp437(const char *utf8, char *out, size_t cap) {
    const unsigned char *s = (const unsigned char *)utf8;
    size_t n = 0;
    if (!cap) return 0;
    while (s && *s && n + 1 < cap) {
        uint32_t cp = *s++;
        int more = cp >= 0xF0 ? 3 : cp >= 0xE0 ? 2 : cp >= 0xC0 ? 1 : 0;
        unsigned char b = '?';
        size_t k;
        if (more) cp &= 0x3Fu >> more;
        for (; more && (*s & 0xC0) == 0x80; more--) cp = cp << 6 | (*s++ & 0x3Fu);
        if (cp >= 0x20 && cp < 0x7F) b = (unsigned char)cp;
        else if (cp == '\n') b = '\n';
        for (k = 0; k < sizeof CP437 / sizeof CP437[0]; k++)
            if (CP437[k].cp == cp) b = CP437[k].b;
        out[n++] = (char)b;
    }
    out[n] = 0;
    return n;
}

/* ---- the title's SMDH ---- */

#define SMDH_TITLES 0x8u
#define SMDH_LANGUAGES 16u
#define SMDH_TITLE_SIZE 0x200u
#define SMDH_REGION_LOCKOUT 0x2018u
#define SMDH_ICON24 0x2040u
#define SMDH_ICON48 0x24C0u

static int put_name(uint8_t *at, const char *name, size_t size) {   /* UTF-16 LE, a zero unit left */
    size_t n = strlen(name), i;
    if (n * 2 + 2 > size) return -1;
    memset(at, 0, size);
    for (i = 0; i < n; i++) {
        if ((unsigned char)name[i] > 0x7E || (unsigned char)name[i] < 0x20) return -1;
        at[i * 2] = (uint8_t)name[i];
    }
    return 0;
}

int hf_smdh_make(const uint8_t *game_smdh, const char *short_name, const char *long_name, const char *publisher,
                 const uint8_t *icon24, const uint8_t *icon48, uint8_t out[HF_SMDH_SIZE]) {
    unsigned lang;
    if (!game_smdh || memcmp(game_smdh, "SMDH", 4) || !icon24 || !icon48) return -1;
    memcpy(out, game_smdh, HF_SMDH_SIZE);
    for (lang = 0; lang < SMDH_LANGUAGES; lang++) {
        uint8_t *base = out + SMDH_TITLES + lang * SMDH_TITLE_SIZE;
        if (put_name(base, short_name, 0x80) || put_name(base + 0x80, long_name, 0x100) ||
            put_name(base + 0x180, publisher, 0x80))
            return -1;
    }
    out[SMDH_REGION_LOCKOUT] = 0xFF;          /* no region lock: 0x7FFFFFFF, little endian */
    out[SMDH_REGION_LOCKOUT + 1] = 0xFF;
    out[SMDH_REGION_LOCKOUT + 2] = 0xFF;
    out[SMDH_REGION_LOCKOUT + 3] = 0x7F;
    memcpy(out + SMDH_ICON24, icon24, 24 * 24 * 2);
    memcpy(out + SMDH_ICON48, icon48, 48 * 48 * 2);
    return 0;
}
