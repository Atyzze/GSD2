#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define MOST 64
#define PAIRS (MOST * (MOST - 1) / 2)
#define LOOK 16384
#define POLL 0.25

enum { EDGES, TRIANGLES, TRIANGLE_OVERLAP, SQUARES, SQUARE_OVERLAP, INDUCED_SQUARES, TERMS };
enum { ADD, DELETE, SWAP, TURN_ACROSS, TURN_ROUND, KINDS };
enum { ENDED_AT_TARGET, ENDED_AT_GOAL, ENDED_BY_SECONDS, ENDED_BY_STOP, ENDED_BY_CHANGES };
enum { NO_FAULT, WAYS_BACK_LEFT_OUT, LINKS_LEFT_OUT };

typedef uint64_t rows;
typedef struct { uint64_t s[4]; } Dice;
typedef struct { int n, pairs, squares, triangles, bounded, wide, fault; double coupling[TERMS], beta, halving, own[3], turns, add_tilt[PAIRS + 1], delete_tilt[PAIRS + 1], degree[MOST]; } Law;
typedef struct { rows row[MOST]; int m; uint8_t edge[PAIRS][2]; double loss[PAIRS], shape[PAIRS], energy; int64_t changes, most; rows close[PAIRS]; uint32_t known[PAIRS], now; Dice dice; int64_t tried[KINDS], taken[KINDS]; } Sheet;

static uint64_t mixed(uint64_t *x) {
    uint64_t z = *x += 0x9E3779B97F4A7C15ull;
    z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull;
    z = (z ^ z >> 27) * 0x94D049BB133111EBull;
    return z ^ z >> 31;
}

static void seeded(Dice *d, uint64_t key) { for (int i = 0; i < 4; i++) d->s[i] = mixed(&key); }

static inline uint64_t turned_left(uint64_t x, int k) { return x << k | x >> (64 - k); }

static inline uint64_t drawn(Dice *d) {
    uint64_t *s = d->s, found = turned_left(s[0] + s[3], 23) + s[0], t = s[1] << 17;
    s[2] ^= s[0];
    s[3] ^= s[1];
    s[1] ^= s[2];
    s[0] ^= s[3];
    s[2] ^= t;
    s[3] = turned_left(s[3], 45);
    return found;
}

static inline uint32_t below(Dice *d, uint32_t count) {
    uint64_t x = (drawn(d) >> 32) * count;
    if ((uint32_t)x < count) for (uint32_t least = -count % count; (uint32_t)x < least;) x = (drawn(d) >> 32) * count;
    return (uint32_t)(x >> 32);
}

static inline double uniform(Dice *d) { return ((drawn(d) >> 11) + 0.5) * 0x1p-53; }
static inline int many(rows x) { return __builtin_popcountll(x); }
static inline int first(rows x) { return __builtin_ctzll(x); }
static inline rows bit(int a) { return 1ull << a; }
static inline int has(const Sheet *s, int a, int b) { return (int)(s->row[a] >> b & 1); }
static inline double pairs_of(double x) { return x * (x - 1) / 2; }

static inline int nth(rows x, uint32_t k) {
    while (k--) x &= x - 1;
    return first(x);
}

static inline void flip(Sheet *s, int a, int b) {
    s->row[a] ^= bit(b);
    s->row[b] ^= bit(a);
}

static int squares_on(const Sheet *s, int a, int b) {
    int found = 0;
    for (rows x = s->row[a] & ~bit(b); x; x &= x - 1) found += many(s->row[first(x)] & s->row[b]) - 1;
    return found;
}

static double square_overlap(const Sheet *s, int a, int b, int squares) {
    double change = pairs_of(squares);
    for (int side = 0; side < 2; side++) {
        int close = side ? b : a, far = side ? a : b;
        for (rows x = s->row[close]; x; x &= x - 1) {
            int gained = many(s->row[first(x)] & s->row[far]);
            if (gained) change += gained * (double)squares_on(s, close, first(x)) + pairs_of(gained);
        }
    }
    rows A = s->row[a], B = s->row[b];
    for (rows x = A; x; x &= x - 1) {
        int u = first(x);
        for (rows y = s->row[u] & B; y; y &= y - 1) {
            int v = first(y), gained = 1 + ((A >> v & 1) && (B >> u & 1));
            if (gained == 1 || u < v) change += gained * (double)squares_on(s, u, v) + pairs_of(gained);
        }
    }
    return change;
}

static double gain(const Law *w, const Sheet *s, int a, int b, double limit) {
    const double *c = w->coupling;
    rows A = s->row[a], B = s->row[b], both = A & B;
    int t = many(both), squares = 0;
    double found = c[EDGES] + w->degree[many(A)] + w->degree[many(B)] + c[TRIANGLES] * t;
    if (w->squares) {
        for (rows x = A; x; x &= x - 1) squares += many(s->row[first(x)] & B);
        found += c[SQUARES] * squares;
    }
    if (c[TRIANGLE_OVERLAP] && t) {
        int on = 0;
        for (rows x = both; x; x &= x - 1) on += many(s->row[first(x)] & A) + many(s->row[first(x)] & B);
        found += c[TRIANGLE_OVERLAP] * (pairs_of(t) + on);
    }
    if (c[INDUCED_SQUARES] && (squares || t)) {
        int made = 0, joined = 0;
        for (rows x = A & ~B; x; x &= x - 1) made += many(s->row[first(x)] & B & ~A);
        for (rows x = both; x; x &= x - 1) joined += many(s->row[first(x)] & both);
        found += c[INDUCED_SQUARES] * (made - pairs_of(t) + joined / 2);
    }
    if (c[SQUARE_OVERLAP] && squares) {
        if (c[SQUARE_OVERLAP] > 0 && found > limit) return found;
        found += c[SQUARE_OVERLAP] * square_overlap(s, a, b, squares);
    }
    return found;
}

static double loss(const Law *w, Sheet *s, int e) {
    if (s->known[e] == s->now) return s->loss[e];
    int a = s->edge[e][0], b = s->edge[e][1];
    rows near = s->row[a] | s->row[b];
    if (w->wide) for (rows x = near; x; x &= x - 1) near |= s->row[first(x)];
    flip(s, a, b);
    s->loss[e] = -gain(w, s, a, b, INFINITY);
    s->shape[e] = s->loss[e] + w->coupling[EDGES] + w->degree[many(s->row[a])] + w->degree[many(s->row[b])];
    flip(s, a, b);
    s->close[e] = near;
    s->known[e] = s->now;
    return s->loss[e];
}

static double least_gain(const Law *w, int t, int squares) {
    const double *c = w->coupling;
    return (c[TRIANGLES] < 0 ? c[TRIANGLES] * t : 0) + (c[SQUARES] < 0 ? c[SQUARES] * squares : 0) + (c[INDUCED_SQUARES] < 0 ? c[INDUCED_SQUARES] * squares : -c[INDUCED_SQUARES] * pairs_of(t));
}

static int threes(const Sheet *s, int a, int b) {
    int found = 0;
    for (rows x = s->row[a]; x; x &= x - 1) found += many(s->row[first(x)] & s->row[b]);
    return found;
}

typedef struct { uint64_t drawn; double tilt; } Bar;

static inline Bar bar_of(Sheet *s, double tilt) { return (Bar){drawn(&s->dice), tilt}; }
static inline int far_over(const Law *w, const Bar *bar, double change) { return change - bar->tilt > w->halving * (__builtin_clzll(bar->drawn | 1) + 1); }
static inline double limit_of(const Law *w, const Bar *bar) { return bar->tilt - log(((bar->drawn >> 11) + 0.5) * 0x1p-53) / w->beta; }

static void put_in(Sheet *s, int e, int a, int b) {
    s->edge[e][0] = (uint8_t)a;
    s->edge[e][1] = (uint8_t)b;
}

static int took(Sheet *s, int kind, double change) {
    s->energy += change;
    s->taken[kind]++;
    s->changes++;
    s->now++;
    return 1;
}

static int added(const Law *w, Sheet *s) {
    if (s->m == w->pairs) return 0;
    int a, b;
    do {
        a = (int)below(&s->dice, (uint32_t)w->n);
        b = (int)below(&s->dice, (uint32_t)w->n - 1);
        b += b >= a;
    } while (has(s, a, b));
    Bar bar = bar_of(s, w->add_tilt[s->m]);
    if (w->bounded) {
        double bare = w->coupling[EDGES] + w->degree[many(s->row[a])] + w->degree[many(s->row[b])];
        if (far_over(w, &bar, bare) && far_over(w, &bar, bare + least_gain(w, many(s->row[a] & s->row[b]), w->squares ? threes(s, a, b) : 0))) return 0;
    }
    double limit = limit_of(w, &bar), change = gain(w, s, a, b, limit);
    if (change > limit) return 0;
    flip(s, a, b);
    put_in(s, s->m++, a, b);
    return took(s, ADD, change);
}

static int deleted(const Law *w, Sheet *s) {
    if (!s->m) return 0;
    int e = (int)below(&s->dice, (uint32_t)s->m);
    Bar bar = bar_of(s, w->delete_tilt[s->m]);
    double change = loss(w, s, e);
    if (far_over(w, &bar, change) || change > limit_of(w, &bar)) return 0;
    flip(s, s->edge[e][0], s->edge[e][1]);
    s->m--;
    put_in(s, e, s->edge[s->m][0], s->edge[s->m][1]);
    return took(s, DELETE, change);
}

static int swapped(const Law *w, Sheet *s) {
    if (s->m < 2) return 0;
    int e = (int)below(&s->dice, (uint32_t)s->m), f = (int)below(&s->dice, (uint32_t)s->m - 1), turn = (int)(drawn(&s->dice) >> 63);
    f += f >= e;
    int a = s->edge[e][0], b = s->edge[e][1], c = s->edge[f][turn], d = s->edge[f][!turn];
    if (a == c || a == d || b == c || b == d || has(s, a, c) || has(s, b, d)) return 0;
    Bar bar = bar_of(s, 0);
    double change = loss(w, s, e), other = loss(w, s, f);
    int apart = !(s->close[e] & (bit(c) | bit(d)));
    if (w->bounded && apart && far_over(w, &bar, s->shape[e] + s->shape[f])
        && far_over(w, &bar, s->shape[e] + s->shape[f] + least_gain(w, many(s->row[a] & s->row[c]), w->squares ? threes(s, a, c) : 0) + least_gain(w, many(s->row[b] & s->row[d]), w->squares ? threes(s, b, d) + 1 : 0))) return 0;
    flip(s, a, b);
    flip(s, c, d);
    change += apart ? other : -gain(w, s, c, d, INFINITY);
    change += gain(w, s, a, c, INFINITY);
    flip(s, a, c);
    change += gain(w, s, b, d, INFINITY);
    if (far_over(w, &bar, change) || change > limit_of(w, &bar)) {
        flip(s, a, c);
        flip(s, a, b);
        flip(s, c, d);
        return 0;
    }
    flip(s, b, d);
    put_in(s, e, a, c);
    put_in(s, f, b, d);
    return took(s, SWAP, change);
}

static int open_pairs(const Sheet *s, rows among) {
    int joined = 0, count = many(among);
    for (rows x = among; x; x &= x - 1) joined += many(s->row[first(x)] & among);
    return count * (count - 1) / 2 - joined / 2;
}

static int turned(const Law *w, Sheet *s, int kind, int e, int a, int b, int c, int d, int ways, rows (*back)(const Sheet *, int, int), int across) {
    Bar bar = bar_of(s, 0);
    double change = loss(w, s, e);
    flip(s, a, b);
    change += gain(w, s, c, d, INFINITY);
    flip(s, c, d);
    int home = across ? open_pairs(s, back(s, c, d)) : many(back(s, c, d));
    if (home != ways && w->fault != WAYS_BACK_LEFT_OUT) bar.tilt = log((double)ways / home) / w->beta;
    if (far_over(w, &bar, change) || change > limit_of(w, &bar)) {
        flip(s, c, d);
        flip(s, a, b);
        return 0;
    }
    put_in(s, e, c, d);
    return took(s, kind, change);
}

static rows shared(const Sheet *s, int c, int d) { return s->row[c] & s->row[d]; }
static rows beyond(const Sheet *s, int pivot, int end) { return s->row[end] & ~s->row[pivot] & ~bit(pivot); }

static int turned_across(const Law *w, Sheet *s) {
    if (!s->m) return 0;
    int e = (int)below(&s->dice, (uint32_t)s->m), a = s->edge[e][0], b = s->edge[e][1];
    rows among = shared(s, a, b);
    int ways = open_pairs(s, among);
    if (!ways) return 0;
    int pick = (int)below(&s->dice, (uint32_t)ways);
    for (rows x = among; x; x &= x - 1) {
        int c = first(x);
        rows rest = (x & (x - 1)) & ~s->row[c];
        if (pick < many(rest)) return turned(w, s, TURN_ACROSS, e, a, b, c, nth(rest, (uint32_t)pick), ways, shared, 1);
        pick -= many(rest);
    }
    return 0;
}

static int turned_round(const Law *w, Sheet *s) {
    if (!s->m) return 0;
    int e = (int)below(&s->dice, (uint32_t)s->m), side = (int)(drawn(&s->dice) >> 63), a = s->edge[e][side], b = s->edge[e][!side];
    rows to = beyond(s, a, b);
    int ways = many(to);
    if (!ways) return 0;
    return turned(w, s, TURN_ROUND, e, a, b, a, nth(to, below(&s->dice, (uint32_t)ways)), ways, beyond, 0);
}

static int tried(const Law *w, Sheet *s) {
    double u = uniform(&s->dice);
    int kind = u < w->turns ? (u < w->turns / 2 ? TURN_ACROSS : TURN_ROUND) : (u = (u - w->turns) / (1 - w->turns)) < w->own[0] ? ADD : u < w->own[0] + w->own[1] ? DELETE : SWAP;
    s->tried[kind]++;
    return kind == ADD ? added(w, s) : kind == DELETE ? deleted(w, s) : kind == SWAP ? swapped(w, s) : kind == TURN_ACROSS ? turned_across(w, s) : turned_round(w, s);
}

static void law_of(Law *w, int n, const double *coupling, const double *degree_change, double beta, const double *mix, double turns, int fault) {
    memset(w, 0, sizeof *w);
    w->n = n;
    w->pairs = n * (n - 1) / 2;
    memcpy(w->coupling, coupling, sizeof w->coupling);
    const double *c = w->coupling;
    w->squares = c[SQUARES] || c[SQUARE_OVERLAP] || c[INDUCED_SQUARES];
    w->triangles = c[TRIANGLES] || c[TRIANGLE_OVERLAP] || c[INDUCED_SQUARES];
    w->bounded = c[TRIANGLE_OVERLAP] >= 0 && c[SQUARE_OVERLAP] >= 0;
    w->wide = c[SQUARE_OVERLAP] != 0;
    w->beta = beta;
    w->halving = 0.6931471805599454 / beta;
    w->turns = turns;
    w->fault = fault;
    memcpy(w->own, mix, sizeof w->own);
    memcpy(w->degree, degree_change, sizeof(double) * (size_t)n);
    for (int m = 0; m <= w->pairs; m++) {
        if (fault == LINKS_LEFT_OUT) continue;
        w->add_tilt[m] = m < w->pairs ? log(mix[1] * (w->pairs - m) / (mix[0] * (m + 1))) / beta : 0;
        w->delete_tilt[m] = m > 0 ? log(mix[0] * m / (mix[1] * (w->pairs - m + 1))) / beta : 0;
    }
}

static void sheet_of(Sheet *s, int m, const int *edges, double energy, uint64_t key) {
    memset(s, 0, sizeof *s);
    s->m = m;
    s->now = 1;
    s->energy = energy;
    s->most = INT64_MAX;
    for (int i = 0; i < m; i++) {
        flip(s, edges[2 * i], edges[2 * i + 1]);
        put_in(s, i, edges[2 * i], edges[2 * i + 1]);
    }
    seeded(&s->dice, key);
}

static uint32_t code_of(const Law *w, const Sheet *s) {
    uint32_t code = 0;
    for (int a = 0, at = 0; a < w->n; a++) for (int b = a + 1; b < w->n; b++, at++) code |= (uint32_t)has(s, a, b) << at;
    return code;
}

static int64_t went(const Law *w, Sheet *s, int64_t tries, double goal, double *tally) {
    int64_t since = 0, i = 0;
    uint32_t code = tally ? code_of(w, s) : 0;
    for (; i < tries && s->energy > goal && s->changes < s->most; i++) {
        if (!tried(w, s) || !tally) continue;
        tally[code] += (double)(i - since);
        since = i;
        code = code_of(w, s);
    }
    if (tally) tally[code] += (double)(i - since);
    return i;
}

static double clocked(void) { return (double)clock() / CLOCKS_PER_SEC; }

static void told_of(const Sheet *s, int *edges_out, int *m_out, double *energy_out, int64_t *counts) {
    for (int i = 0; i < s->m; i++) { edges_out[2 * i] = s->edge[i][0]; edges_out[2 * i + 1] = s->edge[i][1]; }
    *m_out = s->m;
    *energy_out = s->energy;
    for (int k = 0; k < KINDS; k++) { counts[2 * k] += s->tried[k]; counts[2 * k + 1] += s->taken[k]; }
}

int gsd_turned_run(int n, int m, const int *edges, const double *coupling, const double *degree_change, double beta, const double *mix, double turns, int fault, uint64_t key, int64_t tries, int64_t most, double goal, double seconds,
                   const char *stop_file, double *tally, int *edges_out, int *m_out, double *energy_out, int64_t *tries_out, int64_t *counts) {
    Law *w = malloc(sizeof *w);
    Sheet *s = malloc(sizeof *s);
    law_of(w, n, coupling, degree_change, beta, mix, turns, fault);
    sheet_of(s, m, edges, 0, key);
    s->most = most;
    double began = clocked(), polled = began;
    int ended = -1;
    int64_t done = 0;
    while (ended < 0) {
        if (s->energy <= goal) { ended = ENDED_AT_GOAL; break; }
        if (done >= tries) { ended = ENDED_AT_TARGET; break; }
        if (s->changes >= most) { ended = ENDED_BY_CHANGES; break; }
        double now = clocked();
        if (now - began > seconds) { ended = ENDED_BY_SECONDS; break; }
        if (stop_file && now - polled > POLL) {
            polled = now;
            if (access(stop_file, F_OK) == 0) { ended = ENDED_BY_STOP; break; }
        }
        done += went(w, s, tries - done < LOOK ? tries - done : LOOK, goal, tally);
    }
    memset(counts, 0, sizeof(int64_t) * 2 * KINDS);
    told_of(s, edges_out, m_out, energy_out, counts);
    *tries_out = done;
    free(w);
    free(s);
    return ended;
}

double gsd_turned_change(int n, int m, const int *edges, const double *coupling, const double *degree_change, int a, int b) {
    const double mix[3] = {0.4, 0.4, 0.2};
    Law *w = malloc(sizeof *w);
    Sheet *s = malloc(sizeof *s);
    law_of(w, n, coupling, degree_change, 1, mix, 0, 0);
    sheet_of(s, m, edges, 0, 1);
    double found;
    if (has(s, a, b)) {
        int e = 0;
        while (!((s->edge[e][0] == a && s->edge[e][1] == b) || (s->edge[e][0] == b && s->edge[e][1] == a))) e++;
        found = loss(w, s, e);
    } else found = gain(w, s, a, b, INFINITY);
    free(w);
    free(s);
    return found;
}
