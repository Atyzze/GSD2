#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum { EDGES, TRIANGLES, TRIANGLE_OVERLAP, SQUARES, SQUARE_OVERLAP, INDUCED_SQUARES, NEIGHBOUR_GRADIENT, TERMS };
enum { TOGGLE, SWAP };
enum { ENDED_AT_TARGET, ENDED_BY_EVENTS, ENDED_BY_CAP, ENDED_BY_SECONDS, ENDED_AT_REST, ENDED_BY_STOP };
enum { ADDED, DELETED, SWAPPED, ADDED_NEAR, DELETED_NEAR, KINDS };

#define ROUNDING 1e-12
#define FAR 3
#define LEAST 1e-13
#define KEPT 256
#define BUCKETS 256
#define ONE 0x1p70
#define POLL 0.25
#define KEPT_BYTES (96l << 20)
#define PLACE 6
#define PLACES (1 << 16)
#define PLACE_WAYS 4
#define PLACE_BYTES (64l << 20)

typedef uint16_t node;
typedef unsigned __int128 whole;
typedef struct { double add, del, swap, near, up, down; } Shares;
typedef struct { int a, b, c, d; double change, near, taken, chance; uint64_t name; int kind; } Move;
typedef struct { node at[4]; } Touched;
typedef struct { node c, d; double change, taken; } Beside;
typedef struct { uint64_t key[2]; long used; int count; Beside *moves; } Place;

typedef struct {
    int n, m, words, reach, cold, uses_squares, uses_triangles;
    double coupling[TERMS], beta, locality, add, del, swap, *degree_change, *degree_size;
    uint64_t *row, key;
    node *list;
    int *degree, (*edge)[2], *slot, *mark, stamp, *queue;
    double (*loss)[TERMS];
    uint8_t *close;
    double *drop;
    int32_t *paths;
    Move *moves;
    Touched *touched;
    uint8_t *bucket_in;
    long count, room;
    whole bucket[BUCKETS];
    int summed_at;
    Shares now;
    int *alike, likenesses, likened, *like_at, like_room, like_mask;
    double (*loss_like)[TERMS];
    Move *far_like;
    int *far_stamp, far_now;
    uint64_t *joined;
    Place *places;
    long place_used, place_bytes, place_asked, place_found, place_rest;
    Beside *found;
    int found_room, plain;
    uint8_t *hit;
    int bounded;
    uint64_t name;
    struct Seen *seen;
    int kept;
    long used, weighed;
    double least;
} Graph;

typedef struct Seen { uint64_t name; int m, summed_at, likened, *alike; long count, used; Move *moves; Touched *touched; uint8_t *bucket_in; whole bucket[BUCKETS]; int (*edge)[2]; double (*loss)[TERMS], *drop, least; } Seen;


static int has(const Graph *g, int a, int b) { return (int)(g->row[(size_t)a * g->words + (b >> 6)] >> (b & 63) & 1); }
static node *near_of(const Graph *g, int a) { return g->list + (size_t)a * g->n; }
static double pairs(double x) { return x * (x - 1) / 2; }

static void leave(Graph *g, int a, int b) {
    node *l = near_of(g, a);
    int i = 0;
    while (l[i] != b) i++;
    l[i] = l[--g->degree[a]];
}

static void flip(Graph *g, int a, int b) {
    if (has(g, a, b)) {
        leave(g, a, b);
        leave(g, b, a);
    } else {
        near_of(g, a)[g->degree[a]++] = (node)b;
        near_of(g, b)[g->degree[b]++] = (node)a;
    }
    g->row[(size_t)a * g->words + (b >> 6)] ^= 1ull << (b & 63);
    g->row[(size_t)b * g->words + (a >> 6)] ^= 1ull << (a & 63);
}

static int common(const Graph *g, int a, int b) {
    if (g->degree[a] > g->degree[b]) { int t = a; a = b; b = t; }
    const node *l = near_of(g, a);
    const uint64_t *r = g->row + (size_t)b * g->words;
    int found = 0;
    for (int i = 0; i < g->degree[a]; i++) found += (int)(r[l[i] >> 6] >> (l[i] & 63) & 1);
    return found;
}

static int squares_on(const Graph *g, int a, int b) {
    const node *l = near_of(g, a);
    int found = 0, linked = has(g, a, b);
    for (int i = 0; i < g->degree[a]; i++) if (l[i] != b) found += common(g, l[i], b) - linked;
    return found;
}

static double triangle_overlap(const Graph *g, int a, int b, int triangles) {
    double change = pairs(triangles);
    const node *l = near_of(g, a);
    for (int i = 0; i < g->degree[a]; i++) if (has(g, l[i], b)) change += common(g, a, l[i]) + common(g, b, l[i]);
    return change;
}

static double square_overlap(const Graph *g, int a, int b, int squares) {
    double change = pairs(squares);
    for (int side = 0; side < 2; side++) {
        int close = side ? b : a, far = side ? a : b;
        const node *l = near_of(g, close);
        for (int i = 0; i < g->degree[close]; i++) {
            int gained = common(g, l[i], far);
            if (gained) {
                int before = squares_on(g, close, l[i]);
                change += pairs(before + gained) - pairs(before);
            }
        }
    }
    const node *l = near_of(g, a);
    for (int i = 0; i < g->degree[a]; i++) {
        int x = l[i];
        const node *k = near_of(g, x);
        for (int j = 0; j < g->degree[x]; j++) {
            int y = k[j];
            if (!has(g, y, b)) continue;
            int gained = 1 + (has(g, a, y) && has(g, b, x));
            if (gained == 1 || x < y) {
                int before = squares_on(g, x, y);
                change += pairs(before + gained) - pairs(before);
            }
        }
    }
    return change;
}

static double induced_squares(const Graph *g, int a, int b, int triangles) {
    double made = 0, broken = 0;
    const node *l = near_of(g, a);
    for (int i = 0; i < g->degree[a]; i++) {
        int x = l[i];
        const node *k = near_of(g, x);
        if (!has(g, b, x)) {
            for (int j = 0; j < g->degree[x]; j++) made += has(g, k[j], b) && !has(g, k[j], a);
        } else {
            int joined = 0;
            for (int j = 0; j < g->degree[x]; j++) joined += has(g, k[j], a) && has(g, k[j], b);
            broken += triangles - 1 - joined;
        }
    }
    return made - broken / 2;
}

static double leaning(const Graph *g, int a) {
    const node *l = near_of(g, a);
    double found = 0;
    for (int i = 0; i < g->degree[a]; i++) found += 2 * (g->degree[a] - g->degree[l[i]]) + 1;
    return found;
}

static double gap(double a, double b) { return (a - b) * (a - b); }

static void gained(const Graph *g, int a, int b, double sign, double *part) {
    const double *c = g->coupling;
    int t = g->uses_triangles || g->uses_squares ? common(g, a, b) : 0, s = g->uses_squares ? squares_on(g, a, b) : 0;
    part[EDGES] += sign;
    part[TRIANGLES] += sign * t;
    part[SQUARES] += sign * s;
    if (c[TRIANGLE_OVERLAP] && t) part[TRIANGLE_OVERLAP] += sign * triangle_overlap(g, a, b, t);
    if (c[SQUARE_OVERLAP] && s) part[SQUARE_OVERLAP] += sign * square_overlap(g, a, b, s);
    if (c[INDUCED_SQUARES] && (s || t)) part[INDUCED_SQUARES] += sign * induced_squares(g, a, b, t);
    if (c[NEIGHBOUR_GRADIENT]) part[NEIGHBOUR_GRADIENT] += sign * (gap(g->degree[a], g->degree[b]) + leaning(g, a) + leaning(g, b));
}

static double weighed(const Graph *g, const double *part, double energy, double size) {
    for (int i = 0; i < TERMS; i++) {
        energy += g->coupling[i] * part[i];
        size += fabs(g->coupling[i] * part[i]);
    }
    return fabs(energy) <= ROUNDING * size ? 0 : energy;
}

static double toggled(Graph *g, int a, int b) {
    double part[TERMS] = {0};
    int linked = has(g, a, b);
    double sign = linked ? -1 : 1;
    if (linked) flip(g, a, b);
    gained(g, a, b, sign, part);
    int da = g->degree[a], db = g->degree[b];
    double change = weighed(g, part, sign * (g->degree_change[da] + g->degree_change[db]), g->degree_size[da] + g->degree_size[db]);
    if (linked) flip(g, a, b);
    return change;
}

static double lost(const Graph *g, double change) { return g->cold ? (change <= 0 ? 1 : 0) : exp(-g->beta * change); }

static double highest(const Graph *g, double least) { return g->cold ? 0 : -log(least) / g->beta; }

static Shares shares(const Graph *g) {
    double all = pairs(g->n), m = g->m, away = 1 - g->locality;
    return (Shares){m < all ? away * g->add / (all - m) : 0, m > 0 ? away * g->del / m : 0, m > 1 ? away * g->swap / (m * (m - 1)) : 0, g->locality / g->n,
                    g->add > 0 ? g->del * (all - m) / (g->add * (m + 1)) : 0, g->del > 0 ? g->add * m / (g->del * (all - m + 1)) : 0};
}

static double chance(const Graph *g, const Shares *s, const Move *move, double *near) {
    double x = move->taken, plain = x < 1 ? x : 1;
    *near = 0;
    if (move->kind == SWAP) return x < LEAST ? 0 : s->swap * plain;
    int linked = has(g, move->a, move->b);
    double r = g->cold ? x : (linked ? s->down : s->up) * x;
    if (r < LEAST && x < LEAST) return 0;
    *near = s->near * move->near * plain;
    return (linked ? s->del : s->add) * (r < 1 ? r : 1) + *near;
}

static uint64_t name_of(const Move *m) {
    if (m->kind == TOGGLE) return (uint64_t)(m->a < m->b ? m->a : m->b) << 16 | (uint64_t)(m->a < m->b ? m->b : m->a);
    int v[4] = {m->a, m->b, m->c, m->d}, at = 0;
    for (int i = 1; i < 4; i++) if (v[i] < v[at]) at = i;
    static const int off[4] = {1, 0, 3, 2}, on[4] = {2, 3, 0, 1}, far[4] = {3, 2, 1, 0};
    return 1ull << 63 | (uint64_t)v[at] << 48 | (uint64_t)v[off[at]] << 32 | (uint64_t)v[on[at]] << 16 | (uint64_t)v[far[at]];
}

static unsigned bucket_of(uint64_t name) { return (unsigned)(name * 0x9E3779B97F4A7C15ull >> 56) & (BUCKETS - 1); }

static void hold(Graph *g, const Move *move) {
    if (g->count == g->room) {
        g->room = 2 * g->room + 1024;
        g->moves = realloc(g->moves, sizeof *g->moves * (size_t)g->room);
        g->touched = realloc(g->touched, sizeof *g->touched * (size_t)g->room);
        g->bucket_in = realloc(g->bucket_in, (size_t)g->room);
    }
    long at = g->count++;
    unsigned in = bucket_of(move->name);
    g->moves[at] = *move;
    g->touched[at] = move->kind == SWAP ? (Touched){{(node)move->a, (node)move->b, (node)move->c, (node)move->d}} : (Touched){{(node)move->a, (node)move->b, (node)move->a, (node)move->b}};
    g->bucket_in[at] = (uint8_t)in;
    if (g->summed_at == g->m && move->chance > 0) g->bucket[in] += (whole)(move->chance * ONE);
}

static void keep(Graph *g, Move move) {
    double near;
    move.taken = lost(g, move.change);
    move.name = name_of(&move);
    move.chance = chance(g, &g->now, &move, &near);
    hold(g, &move);
}

static void drop_move(Graph *g, long at) {
    if (g->summed_at == g->m && g->moves[at].chance > 0) g->bucket[g->bucket_in[at]] -= (whole)(g->moves[at].chance * ONE);
    long last = --g->count;
    g->moves[at] = g->moves[last];
    g->touched[at] = g->touched[last];
    g->bucket_in[at] = g->bucket_in[last];
}

static double beside(const Graph *g, int a, int b) {
    const node *l = near_of(g, a);
    uint64_t found = 0;
    for (int i = 0; i < g->degree[a]; i++) if (has(g, l[i], b)) found += (uint64_t)(0x1p56 * 2.0 / ((double)g->degree[l[i]] * (g->degree[l[i]] - 1)));
    return (double)found / 0x1p56;
}

static int around(Graph *g, int a, int b, int steps) {
    int head = 0, tail = 0;
    g->stamp++;
    g->mark[a] = g->stamp;
    g->queue[tail++] = a;
    if (g->mark[b] != g->stamp) {
        g->mark[b] = g->stamp;
        g->queue[tail++] = b;
    }
    for (int step = 0; step < steps; step++) {
        int end = tail;
        for (; head < end; head++) {
            const node *l = near_of(g, g->queue[head]);
            for (int i = 0; i < g->degree[g->queue[head]]; i++) if (g->mark[l[i]] != g->stamp) {
                g->mark[l[i]] = g->stamp;
                g->queue[tail++] = l[i];
            }
        }
    }
    return tail;
}

static double most_kept(const Graph *g) {
    double all = pairs(g->n), hastings = 1;
    if (!g->cold && g->add > 0 && g->del > 0) {
        double up = g->del * (all - g->m) / (g->add * (g->m + 1)), down = g->add * g->m / (g->del * (all - g->m + 1));
        hastings = fmax(1, fmax(up, down));
    }
    return LEAST / hastings;
}

static void weigh_toggle(Graph *g, int a, int b, int close, double least, double limit) {
    double change;
    int linked = has(g, a, b);
    if (!close && !linked && !g->coupling[NEIGHBOUR_GRADIENT]
        && g->coupling[EDGES] + g->degree_change[g->degree[a]] + g->degree_change[g->degree[b]] > limit + 1e-9 * (g->degree_size[g->degree[a]] + g->degree_size[g->degree[b]] + 1)) return;
    if (close || linked) change = toggled(g, a, b);
    else {
        double part[TERMS] = {0};
        part[EDGES] = 1;
        if (g->coupling[NEIGHBOUR_GRADIENT]) part[NEIGHBOUR_GRADIENT] = gap(g->degree[a], g->degree[b]) + leaning(g, a) + leaning(g, b);
        change = weighed(g, part, g->degree_change[g->degree[a]] + g->degree_change[g->degree[b]], g->degree_size[g->degree[a]] + g->degree_size[g->degree[b]]);
    }
    if (lost(g, change) <= least) return;
    keep(g, (Move){a, b, 0, 0, change, g->locality > 0 && close ? beside(g, a, b) : 0, 0, 0, 0, TOGGLE});
}

static void reached(const Graph *g, int a, int32_t *two, int32_t *three) {
    memset(two, 0, sizeof *two * g->n);
    memset(three, 0, sizeof *three * g->n);
    const node *l = near_of(g, a);
    for (int i = 0; i < g->degree[a]; i++) {
        const node *k = near_of(g, l[i]);
        for (int j = 0; j < g->degree[l[i]]; j++) {
            if (k[j] == a) continue;
            two[k[j]]++;
            const node *q = near_of(g, k[j]);
            for (int f = 0; f < g->degree[k[j]]; f++) if (q[f] != l[i] && q[f] != a) three[q[f]]++;
        }
    }
}

static double least_gain(const Graph *g, int t, int s) {
    const double *c = g->coupling;
    double found = 0;
    if (c[TRIANGLES] < 0) found += c[TRIANGLES] * t;
    if (c[SQUARES] < 0) found += c[SQUARES] * s;
    if (c[INDUCED_SQUARES] < 0) found += c[INDUCED_SQUARES] * s;
    if (c[INDUCED_SQUARES] > 0) found -= c[INDUCED_SQUARES] * pairs(t);
    return found;
}

static double rewired(Graph *g, int a, int b, int c, int d, const double *base) {
    double part[TERMS];
    memcpy(part, base, sizeof part);
    gained(g, a, c, 1, part);
    flip(g, a, c);
    gained(g, b, d, 1, part);
    flip(g, a, c);
    return weighed(g, part, 0, 0);
}

static uint64_t pair_of(int a, int b) { return (uint64_t)(a < b ? a : b) << 32 | (uint64_t)(a < b ? b : a); }

static uint64_t mixed(uint64_t x) {
    x += 0x9E3779B97F4A7C15ull;
    x = (x ^ x >> 30) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ x >> 27) * 0x94D049BB133111EBull;
    return x ^ x >> 31;
}

static uint64_t named(int a, int b) { return mixed(pair_of(a, b)); }

static void commit(Graph *g, int a, int b) {
    uint64_t name = named(a, b);
    flip(g, a, b);
    g->name ^= name;
    g->joined[a] ^= name;
    g->joined[b] ^= name;
}

static void place_of(Graph *g, int a, int b, uint64_t key[2]) {
    int found = around(g, a, b, PLACE);
    key[0] = named(a, b);
    key[1] = ~key[0];
    for (int i = 0; i < found; i++) {
        uint64_t x = mixed(g->joined[g->queue[i]] ^ (uint64_t)g->queue[i] << 1);
        key[0] += x;
        key[1] += (x ^ x >> 23) * 0x2127599BF4325C37ull;
    }
}

static void forget_places(Graph *g) {
    for (int i = 0; i < PLACES; i++) free(g->places[i].moves);
    memset(g->places, 0, sizeof *g->places * PLACES);
    g->place_bytes = 0;
}

static const Place *place_known(Graph *g, const uint64_t key[2]) {
    Place *from = g->places + (key[0] & (PLACES - 1) & ~(uint64_t)(PLACE_WAYS - 1));
    for (int i = 0; i < PLACE_WAYS; i++) if (from[i].used && from[i].key[0] == key[0] && from[i].key[1] == key[1]) {
        from[i].used = ++g->place_used;
        return from + i;
    }
    return 0;
}

static void place_kept(Graph *g, const uint64_t key[2], const Beside *moves, int count) {
    long bytes = (long)sizeof(Beside) * (count > 0 ? count : 0);
    if (g->place_bytes + bytes > PLACE_BYTES) forget_places(g);
    Place *from = g->places + (key[0] & (PLACES - 1) & ~(uint64_t)(PLACE_WAYS - 1)), *at = from;
    for (int i = 1; i < PLACE_WAYS; i++) if (from[i].used < at->used) at = from + i;
    for (int i = 0; i < PLACE_WAYS; i++) if (from[i].used && from[i].key[0] == key[0] && from[i].key[1] == key[1]) at = from + i;
    g->place_bytes += bytes - (long)sizeof(Beside) * (at->count > 0 ? at->count : 0);
    free(at->moves);
    *at = (Place){{key[0], key[1]}, ++g->place_used, count, count > 0 ? malloc((size_t)bytes) : 0};
    if (count > 0) memcpy(at->moves, moves, (size_t)bytes);
}

static void found_beside(Graph *g, int *count, int c, int d, double change) {
    double taken = lost(g, change);
    if (taken <= LEAST) return;
    if (*count == g->found_room) g->found = realloc(g->found, sizeof *g->found * (size_t)(g->found_room = 2 * g->found_room + 64));
    g->found[(*count)++] = (Beside){(node)c, (node)d, change, taken};
}

static int beside_swaps(Graph *g, int i, const uint8_t *fresh, const double *alone, double here, double limit) {
    int a = g->edge[i][0], b = g->edge[i][1], count = 0;
    around(g, a, b, g->reach);
    int touching = g->stamp;
    for (int q = 0; q < g->n; q++) g->close[q] = (uint8_t)(g->mark[q] == touching);
    around(g, a, b, FAR);
    int stamp = g->stamp;
    flip(g, a, b);
    int32_t *two[2] = {g->paths, g->paths + g->n}, *three[2] = {g->paths + 2 * g->n, g->paths + 3 * g->n};
    if (g->bounded) {
        reached(g, a, two[0], three[0]);
        reached(g, b, two[1], three[1]);
    }
    for (int j = 0; j < g->m; j++) {
        int c = g->edge[j][0], d = g->edge[j][1];
        if (j == i || (g->mark[c] != stamp && g->mark[d] != stamp) || a == c || a == d || b == c || b == d || (fresh && fresh[j] && pair_of(c, d) < pair_of(a, b))) continue;
        int open_[2] = {!has(g, a, c) && !has(g, b, d), !has(g, a, d) && !has(g, b, c)};
        int apart = !g->close[c] && !g->close[d];
        if (g->bounded && apart) for (int f = 0; f < 2; f++) {
            int p = f ? d : c, q = f ? c : d;
            double bound = here + g->drop[j] + least_gain(g, two[0][p], three[0][p]) + least_gain(g, two[1][q], three[1][q] + 1);
            if (bound > limit) open_[f] = 0;
        }
        if (!open_[0] && !open_[1]) continue;
        double base[TERMS], removed = 0;
        memcpy(base, alone, sizeof base);
        flip(g, c, d);
        if (g->close[c] || g->close[d] || g->coupling[NEIGHBOUR_GRADIENT]) gained(g, c, d, -1, base);
        else for (int t = 0; t < TERMS; t++) base[t] -= g->loss[j][t];
        if (g->bounded) for (int t = 0; t < TERMS; t++) if (t != EDGES) removed += g->coupling[t] * base[t];
        for (int f = 0; f < 2; f++) if (open_[f]) {
            int p = f ? d : c, q = f ? c : d;
            if (g->bounded) {
                int t1 = two[0][p], t2 = two[1][q], s1 = three[0][p], s2 = three[1][q] + (has(g, b, p) && has(g, a, q));
                double bound = removed + least_gain(g, t1, s1) + least_gain(g, t2, s2);
                if (bound > limit) continue;
                if (!t1 && !t2 && !s1 && !s2) {
                    double part[TERMS];
                    memcpy(part, base, sizeof part);
                    part[EDGES] = 0;
                    found_beside(g, &count, p, q, weighed(g, part, 0, 0));
                    continue;
                }
            }
            found_beside(g, &count, p, q, rewired(g, a, b, p, q, base));
        }
        flip(g, c, d);
    }
    flip(g, a, b);
    return count;
}

static void weigh_swaps(Graph *g, int i, const uint8_t *fresh, const uint8_t *close) {
    if (g->edge[i][0] > g->edge[i][1]) {
        int other = g->edge[i][0];
        g->edge[i][0] = g->edge[i][1];
        g->edge[i][1] = other;
    }
    int a = g->edge[i][0], b = g->edge[i][1], leaning_on = g->coupling[NEIGHBOUR_GRADIENT] != 0;
    double alone[TERMS], here = 0, limit = highest(g, LEAST), near;
    if (leaning_on) {
        flip(g, a, b);
        memset(alone, 0, sizeof alone);
        gained(g, a, b, -1, alone);
        flip(g, a, b);
    } else for (int t = 0; t < TERMS; t++) alone[t] = -g->loss[i][t];
    for (int t = 0; t < TERMS; t++) if (t != EDGES) here += g->coupling[t] * alone[t];
    limit += 1e-9 * (1 + fabs(limit) + fabs(here));
    const Beside *moves;
    int count, placed = !leaning_on && !g->plain && g->place_rest-- <= 0;
    const Place *known = 0;
    uint64_t key[2] = {0, 0};
    if (placed) {
        place_of(g, a, b, key);
        known = place_known(g, key);
        g->place_found += known && known->count >= 0;
        if (++g->place_asked == 8192) {
            if (g->place_found < 8192 / 16) g->place_rest = 8 * 8192;
            g->place_asked = g->place_found = 0;
        }
    }
    if (known && known->count >= 0) {
        moves = known->moves;
        count = known->count;
    } else {
        count = beside_swaps(g, i, known ? 0 : fresh, alone, here, limit);
        moves = g->found;
        if (placed) place_kept(g, key, moves, known ? count : -1);
    }
    uint64_t mine = pair_of(a, b);
    for (int k = 0; k < count; k++) {
        const Beside *one = moves + k;
        if ((close[one->c] || close[one->d]) && pair_of(one->c, one->d) < mine) continue;
        Move move = {a, b, one->c, one->d, one->change, 0, one->taken, 0, 0, SWAP};
        move.name = name_of(&move);
        move.chance = chance(g, &g->now, &move, &near);
        hold(g, &move);
    }
    around(g, a, b, FAR);
    int stamp = g->stamp;
    g->far_now++;
    for (int j = 0; j < g->m; j++) {
        int c = g->edge[j][0], d = g->edge[j][1];
        if (g->mark[c] == stamp || g->mark[d] == stamp || (fresh[j] && pair_of(c, d) < mine)) continue;
        if (!leaning_on) {
            int k = g->alike[j];
            Move *like = g->far_like + k;
            if (g->far_stamp[k] != g->far_now) {
                g->far_stamp[k] = g->far_now;
                double part[TERMS];
                for (int t = 0; t < TERMS; t++) part[t] = alone[t] - g->loss_like[k][t];
                part[EDGES] = 0;
                *like = (Move){a, b, 0, 0, weighed(g, part, 0, 0), 0, 0, 0, 0, SWAP};
                like->taken = lost(g, like->change);
                like->chance = like->taken > LEAST ? chance(g, &g->now, like, &near) : 0;
            }
            if (like->taken > LEAST) for (int f = 0; f < 2; f++) {
                Move move = *like;
                move.c = f ? d : c;
                move.d = f ? c : d;
                move.name = name_of(&move);
                hold(g, &move);
            }
            continue;
        }
        double part[TERMS];
        for (int t = 0; t < TERMS; t++) part[t] = alone[t] - g->loss[j][t];
        for (int f = 0; f < 2; f++) {
            double da = g->degree[a], db = g->degree[b], dc = g->degree[f ? d : c], dd = g->degree[f ? c : d];
            part[NEIGHBOUR_GRADIENT] = gap(da, dc) + gap(db, dd) - gap(da, db) - gap(dc, dd);
            part[EDGES] = 0;
            double change = weighed(g, part, 0, 0);
            if (lost(g, change) > LEAST) keep(g, (Move){a, b, f ? d : c, f ? c : d, change, 0, 0, 0, 0, SWAP});
        }
    }
}

static void alone_lost(Graph *g, int j) {
    int c = g->edge[j][0], d = g->edge[j][1];
    memset(g->loss[j], 0, sizeof g->loss[j]);
    flip(g, c, d);
    gained(g, c, d, 1, g->loss[j]);
    flip(g, c, d);
    g->drop[j] = 0;
    for (int t = 0; t < TERMS; t++) if (t != EDGES) g->drop[j] -= g->coupling[t] * g->loss[j][t];
}

static int likeness(Graph *g, const double *loss) {
    uint64_t word[TERMS], h = 0;
    memcpy(word, loss, sizeof word);
    for (int t = 0; t < TERMS; t++) h = (h ^ word[t]) * 0x9E3779B97F4A7C15ull, h ^= h >> 29;
    int at = (int)(h & (uint64_t)g->like_mask);
    for (; g->like_at[at]; at = (at + 1) & g->like_mask) if (!memcmp(g->loss_like[g->like_at[at] - 1], loss, sizeof word)) return g->like_at[at] - 1;
    if (g->likenesses == g->like_room) return -1;
    memcpy(g->loss_like[g->likenesses], loss, sizeof word);
    g->like_at[at] = ++g->likenesses;
    return g->likenesses - 1;
}

static void liken(Graph *g, const uint8_t *fresh) {
    int full = 0;
    for (int j = 0; j < g->m && !full; j++) if (!fresh || fresh[j]) full = (g->alike[j] = likeness(g, g->loss[j])) < 0;
    if (!full) return;
    g->likenesses = 0;
    g->likened++;
    memset(g->like_at, 0, sizeof *g->like_at * ((size_t)g->like_mask + 1));
    for (int j = 0; j < g->m; j++) g->alike[j] = likeness(g, g->loss[j]);
}

static void philox(uint64_t key, uint64_t count, double out[2]) {
    uint32_t c[4] = {(uint32_t)count, (uint32_t)(count >> 32), 0x51u, 0}, k[2] = {(uint32_t)key, (uint32_t)(key >> 32)};
    for (int r = 0; r < 10; r++) {
        uint64_t p = 0xD2511F53ull * c[0], q = 0xCD9E8D57ull * c[2];
        uint32_t next[4] = {(uint32_t)(q >> 32) ^ c[1] ^ k[0], (uint32_t)q, (uint32_t)(p >> 32) ^ c[3] ^ k[1], (uint32_t)p};
        memcpy(c, next, sizeof c);
        k[0] += 0x9E3779B9u;
        k[1] += 0xBB67AE85u;
    }
    out[0] = ((((uint64_t)c[0] << 32 | c[1]) >> 11) + 0.5) * 0x1p-53;
    out[1] = ((((uint64_t)c[2] << 32 | c[3]) >> 11) + 0.5) * 0x1p-53;
}

static void settle(Graph *g) {
    double near;
    if (g->summed_at == g->m) return;
    g->now = shares(g);
    memset(g->bucket, 0, sizeof g->bucket);
    for (long i = 0; i < g->count; i++) {
        double w = g->moves[i].chance = chance(g, &g->now, g->moves + i, &near);
        if (w > 0) g->bucket[g->bucket_in[i]] += (whole)(w * ONE);
    }
    g->summed_at = g->m;
}

static double summed(Graph *g, whole *sum) {
    settle(g);
    *sum = 0;
    for (int i = 0; i < BUCKETS; i++) *sum += g->bucket[i];
    return (double)*sum / ONE;
}

typedef struct { uint64_t name; long at; } Named;

static int by_name(const void *a, const void *b) {
    uint64_t x = ((const Named *)a)->name, y = ((const Named *)b)->name;
    return (x > y) - (x < y);
}

static Move picked(const Graph *g, whole sum, double u, double *near, double *left) {
    whole pick = sum * (whole)(u * 0x1p53) >> 53;
    unsigned in = 0;
    while (in < BUCKETS - 1 && pick >= g->bucket[in]) pick -= g->bucket[in++];
    long count = 0, i = 0, room = 0;
    Named *those = 0;
    for (const uint8_t *from = g->bucket_in, *end = from + g->count, *at; from < end && (at = memchr(from, (int)in, (size_t)(end - from))); from = at + 1) {
        long j = at - g->bucket_in;
        if (g->moves[j].chance <= 0) continue;
        if (count == room) those = realloc(those, sizeof *those * (size_t)(room = 2 * room + 256));
        those[count++] = (Named){g->moves[j].name, j};
    }
    qsort(those, (size_t)count, sizeof *those, by_name);
    for (;; i++) {
        whole w = (whole)(g->moves[those[i].at].chance * ONE);
        if (pick < w || i == count - 1) break;
        pick -= w;
    }
    Move found = g->moves[those[i].at];
    uint64_t name = those[i].name;
    free(those);
    chance(g, &g->now, &found, near);
    *left = (double)pick / ONE;
    if (found.kind == SWAP) { found.a = name >> 48 & 0x7fff; found.b = name >> 32 & 0xffff; found.c = name >> 16 & 0xffff; found.d = name & 0xffff; }
    else { found.a = (int)(name >> 16); found.b = name & 0xffff; }
    return found;
}

static int plenty(const Graph *g, long from, whole *sum, double enough) {
    for (long i = from; i < g->count; i++) if (g->moves[i].chance > 0) *sum += (whole)(g->moves[i].chance * ONE);
    return (double)*sum / ONE * enough >= 1 + 1e-9;
}

typedef struct { double enough, told, polled; const char *stop_file; int stopped; } Heed;

static int heeded(Heed *h, const Graph *g, long from, whole *sum) {
    if (!h) return 0;
    if (h->enough > 0 && plenty(g, from, sum, h->enough)) return 1;
    if (h->stop_file) {
        double now = (double)clock() / CLOCKS_PER_SEC;
        if (now - h->polled > POLL) {
            h->polled = now;
            h->stopped = access(h->stop_file, F_OK) == 0;
        }
    }
    return h->stopped;
}

static int rebuild(Graph *g, int all, Heed *heed) {
    int cut = 0;
    whole sum = 0;
    uint8_t *close = calloc(g->n, 1), *fresh = calloc(g->m + 1, 1);
    int *near = malloc(sizeof(int) * g->n), count = 0;
    for (int u = 0; u < g->n; u++) if (all || g->hit[u]) { close[u] = 1; near[count++] = u; }
    if (all) g->least = most_kept(g) / 4;
    double least = g->least, limit = highest(g, least);
    g->now = shares(g);
    if (all) {
        g->count = 0;
        g->summed_at = g->m;
        memset(g->bucket, 0, sizeof g->bucket);
    } else for (long i = 0; i < g->count;) {
        const node *at = g->touched[i].at;
        if (close[at[0]] | close[at[1]] | close[at[2]] | close[at[3]]) drop_move(g, i);
        else i++;
    }
    for (int i = 0; i < count && !cut; i++) {
        int u = near[i];
        long from = g->count;
        around(g, u, u, FAR);
        int stamp = g->stamp;
        for (int v = 0; v < g->n; v++) if (v != u && !(close[v] && v < u)) weigh_toggle(g, u, v, g->mark[v] == stamp, least, limit);
        cut = heeded(heed, g, from, &sum);
    }
    if (g->swap > 0 && !cut) {
        for (int j = 0; j < g->m; j++) if ((fresh[j] = close[g->edge[j][0]] || close[g->edge[j][1]])) alone_lost(g, j);
        if (!g->coupling[NEIGHBOUR_GRADIENT]) liken(g, fresh);
        for (int j = 0; j < g->m && !cut; j++) if (fresh[j]) {
            long from = g->count;
            weigh_swaps(g, j, fresh, close);
            cut = heeded(heed, g, from, &sum);
        }
    }
    free(close);
    free(fresh);
    free(near);
    if (cut) heed->told = (double)sum / ONE;
    else settle(g);
    return cut;
}

static void forget(Graph *g) {
    for (int i = 0; i < g->kept; i++) { free(g->seen[i].moves); free(g->seen[i].touched); free(g->seen[i].bucket_in); free(g->seen[i].alike); free(g->seen[i].edge); free(g->seen[i].loss); free(g->seen[i].drop); }
    g->kept = 0;
}

static void remember(Graph *g) {
    long bytes = (long)(sizeof(Move) + sizeof(Touched) + 1) * g->count + (long)(sizeof(int[2]) + sizeof(int) + sizeof(double[TERMS]) + sizeof(double)) * g->m, room = KEPT_BYTES / (bytes + 1);
    int most = room < 2 ? 0 : room < KEPT ? (int)room : KEPT, at = 0;
    if (!most) return;
    if (g->kept < most) at = g->kept++;
    else for (int i = 1; i < g->kept; i++) if (g->seen[i].used < g->seen[at].used) at = i;
    Seen *held = g->seen + at;
    if (at < g->kept - 1 || held->moves) { free(held->moves); free(held->touched); free(held->bucket_in); free(held->alike); free(held->edge); free(held->loss); free(held->drop); }
    size_t moves = (size_t)g->count + 1, edges = (size_t)g->m + 1;
    *held = (Seen){.name = g->name, .m = g->m, .summed_at = g->summed_at, .likened = g->likened, .count = g->count, .used = ++g->used, .least = g->least, .moves = malloc(sizeof(Move) * moves),
                   .touched = malloc(sizeof(Touched) * moves), .bucket_in = malloc(moves), .edge = malloc(sizeof(int[2]) * edges), .loss = malloc(sizeof(double[TERMS]) * edges), .drop = malloc(sizeof(double) * edges),
                   .alike = malloc(sizeof(int) * edges)};
    memcpy(held->moves, g->moves, sizeof(Move) * (size_t)g->count);
    memcpy(held->touched, g->touched, sizeof(Touched) * (size_t)g->count);
    memcpy(held->bucket_in, g->bucket_in, (size_t)g->count);
    memcpy(held->bucket, g->bucket, sizeof g->bucket);
    memcpy(held->alike, g->alike, sizeof(int) * (size_t)g->m);
    memcpy(held->edge, g->edge, sizeof(int[2]) * (size_t)g->m);
    memcpy(held->loss, g->loss, sizeof(double[TERMS]) * (size_t)g->m);
    memcpy(held->drop, g->drop, sizeof(double) * (size_t)g->m);
}

static int recalled(Graph *g) {
    for (int i = 0; i < g->kept; i++) {
        Seen *held = g->seen + i;
        if (held->name != g->name || held->m != g->m) continue;
        held->used = ++g->used;
        g->count = held->count;
        g->summed_at = held->summed_at;
        g->now = shares(g);
        memcpy(g->bucket, held->bucket, sizeof g->bucket);
        memcpy(g->touched, held->touched, sizeof(Touched) * (size_t)held->count);
        memcpy(g->bucket_in, held->bucket_in, (size_t)held->count);
        g->least = held->least;
        memcpy(g->moves, held->moves, sizeof(Move) * (size_t)held->count);
        memcpy(g->edge, held->edge, sizeof(int[2]) * (size_t)g->m);
        memcpy(g->loss, held->loss, sizeof(double[TERMS]) * (size_t)g->m);
        memcpy(g->drop, held->drop, sizeof(double) * (size_t)g->m);
        if (held->likened == g->likened) memcpy(g->alike, held->alike, sizeof(int) * (size_t)g->m);
        else if (g->swap > 0 && !g->coupling[NEIGHBOUR_GRADIENT]) liken(g, 0);
        return 1;
    }
    return 0;
}

static void touch(Graph *g, int a, int b) {
    int found = around(g, a, b, g->reach);
    for (int i = 0; i < found; i++) g->hit[g->queue[i]] = 1;
}

static int find(const Graph *g, int a, int b) {
    for (int j = 0; j < g->m; j++) if ((g->edge[j][0] == a && g->edge[j][1] == b) || (g->edge[j][0] == b && g->edge[j][1] == a)) return j;
    return -1;
}

static Graph *opened(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold,
                     const double *mix, double locality, uint64_t seed) {
    Graph *g = calloc(1, sizeof *g);
    const double *c = coupling;
    g->n = n;
    g->words = (n + 63) / 64;
    g->uses_squares = c[SQUARES] || c[SQUARE_OVERLAP] || c[INDUCED_SQUARES];
    g->uses_triangles = c[TRIANGLES] || c[TRIANGLE_OVERLAP] || c[INDUCED_SQUARES];
    g->reach = c[SQUARE_OVERLAP] ? 2 : 1;
    g->beta = beta;
    g->cold = cold;
    g->add = mix[0];
    g->del = mix[1];
    g->swap = mix[2];
    g->locality = locality;
    g->key = seed;
    memcpy(g->coupling, coupling, sizeof g->coupling);
    g->degree_change = malloc(sizeof(double) * n);
    g->degree_size = malloc(sizeof(double) * n);
    memcpy(g->degree_change, degree_change, sizeof(double) * n);
    memcpy(g->degree_size, degree_size, sizeof(double) * n);
    g->row = calloc((size_t)n * g->words, 8);
    g->list = malloc((size_t)n * n * sizeof *g->list);
    g->degree = calloc(n, sizeof(int));
    g->mark = calloc(n, sizeof(int));
    g->queue = malloc(sizeof(int) * n);
    g->hit = calloc(n, 1);
    g->seen = calloc(KEPT, sizeof *g->seen);
    g->close = calloc(n, 1);
    g->paths = malloc(sizeof(int32_t) * 4 * (size_t)n);
    g->bounded = !c[NEIGHBOUR_GRADIENT] && c[TRIANGLE_OVERLAP] >= 0 && c[SQUARE_OVERLAP] >= 0;
    size_t most = (size_t)(pairs(n) < 40.0 * n ? pairs(n) : 40.0 * n) + 2;
    g->edge = malloc(sizeof(int[2]) * most);
    g->loss = malloc(sizeof(double[TERMS]) * most);
    g->drop = malloc(sizeof(double) * most);
    g->alike = calloc(most, sizeof(int));
    g->joined = calloc((size_t)n, sizeof *g->joined);
    g->places = calloc(PLACES, sizeof *g->places);
    g->like_room = (int)(2 * most + 256);
    for (g->like_mask = 1; g->like_mask < 2 * g->like_room; g->like_mask *= 2);
    g->like_at = calloc((size_t)g->like_mask--, sizeof(int));
    g->loss_like = malloc(sizeof(double[TERMS]) * (size_t)g->like_room);
    g->far_like = malloc(sizeof(Move) * (size_t)g->like_room);
    g->far_stamp = calloc((size_t)g->like_room, sizeof(int));
    for (int i = 0; i < m; i++) {
        commit(g, edges[2 * i], edges[2 * i + 1]);
        g->edge[i][0] = edges[2 * i];
        g->edge[i][1] = edges[2 * i + 1];
    }
    g->m = m;
    return g;
}

static void closed(Graph *g) {
    forget(g);
    free(g->seen);
    free(g->degree_change); free(g->degree_size); free(g->row); free(g->list); free(g->degree); free(g->mark); free(g->queue); free(g->hit); free(g->close); free(g->paths); free(g->edge); free(g->loss); free(g->drop);
    forget_places(g);
    free(g->places); free(g->joined); free(g->found);
    free(g->alike); free(g->like_at); free(g->loss_like); free(g->far_like); free(g->far_stamp); free(g->touched); free(g->bucket_in);
    free(g->moves); free(g);
}

static __thread Graph *alive;

static Graph *still_held(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix, double locality) {
    Graph *g = alive;
    if (!g || g->n != n || g->m != m || g->beta != beta || g->cold != cold || g->locality != locality || g->add != mix[0] || g->del != mix[1] || g->swap != mix[2]
        || memcmp(g->coupling, coupling, sizeof g->coupling) || memcmp(g->degree_change, degree_change, sizeof(double) * n) || memcmp(g->degree_size, degree_size, sizeof(double) * n)) return 0;
    for (int i = 0; i < m; i++) if (!has(g, edges[2 * i], edges[2 * i + 1])) return 0;
    return g;
}

static Graph *weighed_whole(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix, double locality,
                            Heed *heed) {
    Graph *g = still_held(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality);
    if (g) return g;
    if (alive) closed(alive);
    alive = 0;
    g = opened(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, 1);
    if (rebuild(g, 1, heed)) {
        closed(g);
        return 0;
    }
    remember(g);
    return alive = g;
}

void gsd_quiet_let_go(void) {
    if (alive) closed(alive);
    alive = 0;
}

long gsd_quiet_moves(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix,
                     double locality, long room, int *who, double *what) {
    Graph *g = opened(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, 1);
    rebuild(g, 1, 0);
    Shares s = shares(g);
    long count = g->count;
    long shown = 0;
    for (long i = 0; i < count; i++) {
        const Move *w = g->moves + i;
        int given[5] = {w->kind, w->a, w->b, w->c, w->d};
        double near, found = chance(g, &s, w, &near);
        if (found <= 0) continue;
        if (shown < room) {
            memcpy(who + 5 * shown, given, sizeof given);
            what[2 * shown] = w->change;
            what[2 * shown + 1] = found;
        }
        shown++;
    }
    closed(g);
    return shown;
}

double gsd_quiet_chance(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix, double locality, double enough, const char *stop_file) {
    Heed heed = {enough, 0, (double)clock() / CLOCKS_PER_SEC, stop_file, 0};
    Graph *g = weighed_whole(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, &heed);
    if (!g) return heed.stopped ? NAN : heed.told;
    whole sum;
    return summed(g, &sum);
}

int gsd_quiet_run(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix,
                  double locality, uint64_t key, int check, double target, int64_t most, int most_edges, double seconds, const char *stop_file, int marks, const double *mark, double *seen,
                  int *log_who, double *log_what, int *edges_out, int *m_out, double *at_out, double *energy_out, int64_t *events, double *chance_left, int64_t *kinds, int *ended) {
    Heed heed = {0, 0, (double)clock() / CLOCKS_PER_SEC, stop_file, 0};
    Graph *g = weighed_whole(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, &heed);
    if (!g) {
        *ended = ENDED_BY_STOP;
        *m_out = m;
        memcpy(edges_out, edges, sizeof(int[2]) * (size_t)m);
        return 0;
    }
    g->key = key;
    double last = *at_out, energy = 0, began = (double)clock() / CLOCKS_PER_SEC, polled = began, total = 0, near, left;
    int next = 0;
    int64_t done = 0;
    long weighed_before = g->weighed;
    whole sum;
    while (next < marks && mark[next] < last) next++;
    for (;;) {
        total = summed(g, &sum);
        double u[2];
        philox(g->key, (uint64_t)last, u);
        double wait = total > 0 ? floor(log(u[0]) / log1p(-(total < 1 ? total : 1 - 1e-16))) + 1 : INFINITY, to = last + wait;
        while (next < marks && mark[next] < to && mark[next] <= target) { seen[2 * next] = g->m; seen[2 * next + 1] = energy; next++; }
        *ended = g->m > most_edges ? ENDED_BY_CAP : total <= 0 ? ENDED_AT_REST : to > target ? ENDED_AT_TARGET : done >= most ? ENDED_BY_EVENTS : -1;
        if (*ended < 0 && (done & 15) == 0) {
            double now = (double)clock() / CLOCKS_PER_SEC;
            if (now - began > seconds) *ended = ENDED_BY_SECONDS;
            else if (stop_file && now - polled > POLL) {
                polled = now;
                if (access(stop_file, F_OK) == 0) *ended = ENDED_BY_STOP;
            }
        }
        if (*ended >= 0) break;
        last = to;
        Move v = picked(g, sum, u[1], &near, &left);
        energy += v.change;
        memset(g->hit, 0, g->n);
        int kind = SWAPPED;
        if (v.kind == TOGGLE) {
            int linked = has(g, v.a, v.b), close = left < near;
            kind = linked ? (close ? DELETED_NEAR : DELETED) : (close ? ADDED_NEAR : ADDED);
            touch(g, v.a, v.b);
            commit(g, v.a, v.b);
            touch(g, v.a, v.b);
            if (linked) {
                int j = find(g, v.a, v.b);
                g->edge[j][0] = g->edge[g->m - 1][0];
                g->edge[j][1] = g->edge[g->m - 1][1];
                memcpy(g->loss[j], g->loss[g->m - 1], sizeof g->loss[j]);
                g->drop[j] = g->drop[g->m - 1];
                g->alike[j] = g->alike[g->m - 1];
                g->m--;
            } else {
                g->edge[g->m][0] = v.a;
                g->edge[g->m++][1] = v.b;
            }
        } else {
            touch(g, v.a, v.b);
            touch(g, v.c, v.d);
            int j = find(g, v.a, v.b), k = find(g, v.c, v.d);
            commit(g, v.a, v.b);
            commit(g, v.c, v.d);
            commit(g, v.a, v.c);
            commit(g, v.b, v.d);
            g->edge[j][0] = v.a; g->edge[j][1] = v.c;
            g->edge[k][0] = v.b; g->edge[k][1] = v.d;
            touch(g, v.a, v.c);
            touch(g, v.b, v.d);
        }
        kinds[kind]++;
        if (log_who) {
            int given[5] = {kind, v.a, v.b, v.c, v.d};
            memcpy(log_who + 5 * done, given, sizeof given);
            log_what[2 * done] = last;
            log_what[2 * done + 1] = v.change;
        }
        done++;
        if (!recalled(g)) {
            if (rebuild(g, most_kept(g) < g->least, &heed)) { *ended = ENDED_BY_STOP; break; }
            remember(g);
            g->weighed++;
        }
        if (check) {
            whole held, fresh, was[BUCKETS];
            summed(g, &held);
            memcpy(was, g->bucket, sizeof was);
            g->plain = 1;
            rebuild(g, 1, 0);
            g->plain = 0;
            summed(g, &fresh);
            if (held != fresh || memcmp(was, g->bucket, sizeof was)) { *ended = -2; break; }
        }
    }
    *events = done;
    kinds[KINDS] = g->weighed - weighed_before;
    *chance_left = total;
    *at_out = last;
    *energy_out = energy;
    *m_out = g->m;
    for (int i = 0; i < g->m; i++) { edges_out[2 * i] = g->edge[i][0]; edges_out[2 * i + 1] = g->edge[i][1]; }
    if (*ended == -2 || heed.stopped) gsd_quiet_let_go();
    return 0;
}
