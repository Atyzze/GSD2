#include <math.h>
#include <stdint.h>
#include <string.h>

#define SIDE 64
#define LINKS 4
#define CAP (LINKS - 2)
#define TOUCHED 128

typedef struct {
    int32_t half, edges;
    uint64_t left[SIDE], right[SIDE];
    int16_t squares[SIDE][SIDE];
    int16_t from[SIDE * LINKS], to[SIDE * LINKS];
    int64_t action;
    uint64_t random[4];
} State;

typedef struct {
    int16_t a, b;
    int16_t change;
} Touch;

static uint64_t turned(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }

static uint64_t drawn(uint64_t *s) {
    uint64_t out = turned(s[1] * 5, 7) * 9, t = s[1] << 17;
    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = turned(s[3], 45);
    return out;
}

static uint32_t below(uint64_t *s, uint32_t n) { return (uint32_t)(((drawn(s) >> 32) * (uint64_t)n) >> 32); }

static double share(uint64_t *s) { return (double)(drawn(s) >> 11) * 0x1.0p-53; }

static int64_t cost(int squares) { return squares >= CAP ? 0 : 4 * (CAP - squares); }

static int shared(uint64_t x, uint64_t y) { return __builtin_popcountll(x & y); }

static int squares_on(const State *g, int a, int b) {
    int out = 0;
    for (uint64_t xs = g->right[b] & ~(1ULL << a); xs; xs &= xs - 1)
        out += __builtin_popcountll(g->left[a] & g->left[__builtin_ctzll(xs)] & ~(1ULL << b));
    return out;
}

static void touch(Touch *all, int *n, int a, int b, int by) {
    for (int i = 0; i < *n; i++)
        if (all[i].a == a && all[i].b == b) {
            all[i].change = (int16_t)(all[i].change + by);
            return;
        }
    all[*n].a = (int16_t)a;
    all[*n].b = (int16_t)b;
    all[*n].change = (int16_t)by;
    (*n)++;
}

static void squares_of(const State *g, int a, int b, int by, Touch *all, int *n) {
    for (uint64_t xs = g->right[b] & ~(1ULL << a); xs; xs &= xs - 1) {
        int x = __builtin_ctzll(xs);
        for (uint64_t ys = g->left[a] & g->left[x] & ~(1ULL << b); ys; ys &= ys - 1) {
            int y = __builtin_ctzll(ys);
            touch(all, n, a, b, by);
            touch(all, n, x, b, by);
            touch(all, n, x, y, by);
            touch(all, n, a, y, by);
        }
    }
}

static void moved(State *g, int a, int b, int c, int d) {
    g->left[a] = (g->left[a] & ~(1ULL << b)) | (1ULL << d);
    g->left[c] = (g->left[c] & ~(1ULL << d)) | (1ULL << b);
    g->right[b] = (g->right[b] & ~(1ULL << a)) | (1ULL << c);
    g->right[d] = (g->right[d] & ~(1ULL << c)) | (1ULL << a);
}

static int crowded(const State *g, int a, int b) {
    for (uint64_t ws = g->right[b] & ~(1ULL << a); ws; ws &= ws - 1)
        if (shared(g->left[a], g->left[__builtin_ctzll(ws)]) > 2) return 1;
    for (uint64_t ws = g->left[a] & ~(1ULL << b); ws; ws &= ws - 1)
        if (shared(g->right[b], g->right[__builtin_ctzll(ws)]) > 2) return 1;
    return 0;
}

static int weighed(State *g, int i, int j, int64_t *delta, Touch *all, int *n) {
    if (i == j) return 0;
    int a = g->from[i], b = g->to[i], c = g->from[j], d = g->to[j];
    if (a == c || b == d || (g->left[a] >> d & 1) || (g->left[c] >> b & 1)) return 0;
    *n = 0;
    squares_of(g, a, b, -1, all, n);
    squares_of(g, c, d, -1, all, n);
    moved(g, a, b, c, d);
    if (crowded(g, a, d) || crowded(g, c, b)) {
        moved(g, a, d, c, b);
        return 0;
    }
    squares_of(g, a, d, 1, all, n);
    squares_of(g, c, b, 1, all, n);
    int64_t out = -cost(g->squares[a][b]) - cost(g->squares[c][d]);
    int first = 0, second = 0;
    for (int k = 0; k < *n; k++) {
        int x = all[k].a, y = all[k].b;
        if ((x == a && y == b) || (x == c && y == d)) continue;
        int one = x == a && y == d, two = x == c && y == b, fresh = one || two;
        int before = fresh ? 0 : g->squares[x][y], after = before + all[k].change;
        first |= one;
        second |= two;
        if (after > CAP) {
            moved(g, a, d, c, b);
            return 0;
        }
        out += cost(after) - (fresh ? 0 : cost(before));
    }
    out += (first ? 0 : cost(0)) + (second ? 0 : cost(0));
    *delta = out;
    return 1;
}

static void kept(State *g, int i, int j, int64_t delta, const Touch *all, int n) {
    int a = g->from[i], b = g->to[i], c = g->from[j], d = g->to[j];
    g->squares[a][b] = g->squares[c][d] = 0;
    g->squares[a][d] = g->squares[c][b] = 0;
    for (int k = 0; k < n; k++) {
        int x = all[k].a, y = all[k].b;
        if ((x == a && y == b) || (x == c && y == d)) continue;
        g->squares[x][y] = (int16_t)(g->squares[x][y] + all[k].change);
    }
    g->to[i] = (int16_t)d;
    g->to[j] = (int16_t)b;
    g->action += delta;
}

int64_t gsd_state_bytes(void) { return (int64_t)sizeof(State); }

int gsd_open(State *g, int32_t n, const int32_t *edges, const uint64_t *seed) {
    memset(g, 0, sizeof *g);
    if (n % 2 || n > 2 * SIDE) return 1;
    g->half = n / 2;
    g->edges = g->half * LINKS;
    for (int i = 0; i < g->edges; i++) {
        int a = edges[2 * i], b = edges[2 * i + 1] - g->half;
        if (a < 0 || a >= g->half || b < 0 || b >= g->half || (g->left[a] >> b & 1)) return 2;
        g->from[i] = (int16_t)a;
        g->to[i] = (int16_t)b;
        g->left[a] |= 1ULL << b;
        g->right[b] |= 1ULL << a;
    }
    for (int i = 0; i < g->edges; i++) {
        int s = squares_on(g, g->from[i], g->to[i]);
        g->squares[g->from[i]][g->to[i]] = (int16_t)s;
        g->action += cost(s);
    }
    memcpy(g->random, seed, sizeof g->random);
    return 0;
}

int gsd_weigh(State *g, int32_t i, int32_t j, int64_t *delta) {
    Touch all[TOUCHED];
    int n = 0;
    if (!weighed(g, i, j, delta, all, &n)) return 0;
    moved(g, g->from[i], g->to[j], g->from[j], g->to[i]);
    return 1;
}

static inline int stepped(State *g, double beta, uint32_t m, Touch *all) {
    int i = (int)below(g->random, m), j = (int)below(g->random, m), n = 0;
    int64_t delta = 0;
    if (!weighed(g, i, j, &delta, all, &n)) return 0;
    if (delta > 0 && share(g->random) >= exp(-beta * (double)delta)) {
        moved(g, g->from[i], g->to[j], g->from[j], g->to[i]);
        return 0;
    }
    kept(g, i, j, delta, all, n);
    return 1;
}

int64_t gsd_run(State *g, double beta, int64_t proposals) {
    Touch all[TOUCHED];
    int64_t taken = 0;
    for (int64_t p = 0; p < proposals; p++) taken += stepped(g, beta, (uint32_t)g->edges, all);
    return taken;
}

int64_t gsd_reach(State *g, double beta, int64_t most) {
    Touch all[TOUCHED];
    int64_t used = 0;
    while (g->action > 0 && used < most) {
        stepped(g, beta, (uint32_t)g->edges, all);
        used++;
    }
    return used;
}

int64_t gsd_action(const State *g) { return g->action; }

void gsd_edges(const State *g, int32_t *out) {
    for (int i = 0; i < g->edges; i++) {
        out[2 * i] = g->from[i];
        out[2 * i + 1] = g->to[i] + g->half;
    }
}
