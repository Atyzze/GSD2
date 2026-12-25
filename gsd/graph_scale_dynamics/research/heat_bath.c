#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

enum { EDGES, TRIANGLES, TRIANGLE_OVERLAP, SQUARES, SQUARE_OVERLAP, INDUCED_SQUARES, NEIGHBOUR_GRADIENT, TERMS };
enum { ENDED_BY_SPAN, ENDED_BY_EVENTS, ENDED_BY_CAP, ENDED_BY_SECONDS, ENDED_AT_REST };
enum { TIME, KEPT_EDGES, KEPT_DEGREE_SQUARES, KEPT_TRIANGLES, KEPT_SQUARES, KEPT_ENERGY, KEPT };

#define LARGEST 1024
#define WORDS (LARGEST / 64)
#define BLOCK 32
#define BLOCKS (LARGEST / BLOCK)
#define NOTHING_LEFT 1e-300
#define ROUNDING 1e-12

typedef struct {
    int n, words, reach, zero_temperature;
    double coupling[TERMS], beta, degree_change[LARGEST], degree_size[LARGEST];
    uint64_t row[LARGEST][WORDS], random[2];
    int degree[LARGEST];
} Graph;

#define EACH(x, bits, words)                                                                  \
    for (int w_##x = 0; w_##x < (words); w_##x++)                                             \
        for (uint64_t m_##x = (bits)[w_##x]; m_##x; m_##x &= m_##x - 1)                       \
            for (int x = w_##x * 64 + __builtin_ctzll(m_##x), once_##x = 1; once_##x; once_##x = 0)

static int has(const Graph *g, int a, int b) { return (int)(g->row[a][b >> 6] >> (b & 63) & 1); }
static double pairs(double x) { return x * (x - 1) / 2; }

static double uniform(Graph *g) {
    uint64_t a = g->random[0], b = g->random[1];
    g->random[0] = b;
    a ^= a << 23;
    g->random[1] = a ^ b ^ (a >> 17) ^ (b >> 26);
    return (double)((g->random[1] + b) >> 11) * 0x1p-53;
}

static void flip(Graph *g, int a, int b) {
    int step = has(g, a, b) ? -1 : 1;
    g->row[a][b >> 6] ^= 1ull << (b & 63);
    g->row[b][a >> 6] ^= 1ull << (a & 63);
    g->degree[a] += step;
    g->degree[b] += step;
}

static int common(const Graph *g, int a, int b) {
    int found = 0;
    for (int w = 0; w < g->words; w++) found += __builtin_popcountll(g->row[a][w] & g->row[b][w]);
    return found;
}

static int squares_on(const Graph *g, int a, int b) {
    int found = 0;
    EACH(x, g->row[a], g->words) {
        if (x != b) found += common(g, x, b) - has(g, a, b);
    }
    return found;
}

static double triangle_overlap(const Graph *g, int a, int b, int triangles) {
    double change = pairs(triangles);
    uint64_t both[WORDS];
    for (int w = 0; w < g->words; w++) both[w] = g->row[a][w] & g->row[b][w];
    EACH(x, both, g->words) change += common(g, a, x) + common(g, b, x);
    return change;
}

static double square_overlap(const Graph *g, int a, int b, int squares) {
    double change = pairs(squares);
    for (int side = 0; side < 2; side++) {
        int near = side ? b : a, far = side ? a : b;
        EACH(x, g->row[near], g->words) {
            int gained = common(g, x, far);
            if (gained) {
                int before = squares_on(g, near, x);
                change += pairs(before + gained) - pairs(before);
            }
        }
    }
    EACH(x, g->row[a], g->words) {
        uint64_t across[WORDS];
        for (int w = 0; w < g->words; w++) across[w] = g->row[x][w] & g->row[b][w];
        EACH(y, across, g->words) {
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
    uint64_t both[WORDS];
    for (int w = 0; w < g->words; w++) both[w] = g->row[a][w] & g->row[b][w];
    EACH(x, g->row[a], g->words) {
        if (!has(g, b, x))
            for (int w = 0; w < g->words; w++)
                made += __builtin_popcountll(g->row[x][w] & g->row[b][w] & ~g->row[a][w]);
    }
    EACH(x, both, g->words) {
        int joined = 0;
        for (int w = 0; w < g->words; w++) joined += __builtin_popcountll(both[w] & g->row[x][w]);
        broken += triangles - 1 - joined;
    }
    return made - broken / 2;
}

static double neighbour_gradient(const Graph *g, int a, int b) {
    double da = g->degree[a], db = g->degree[b], change = (da - db) * (da - db);
    EACH(x, g->row[a], g->words) change += 2 * (da - g->degree[x]) + 1;
    EACH(y, g->row[b], g->words) change += 2 * (db - g->degree[y]) + 1;
    return change;
}

static double with_less_without(Graph *g, int a, int b, int *triangles, int *squares) {
    int present = has(g, a, b);
    if (present) flip(g, a, b);
    const double *c = g->coupling;
    int da = g->degree[a], db = g->degree[b], t = 0, s = 0;
    double part[TERMS] = {0}, energy = g->degree_change[da] + g->degree_change[db], size = g->degree_size[da] + g->degree_size[db];
    if (triangles || c[TRIANGLES] || c[TRIANGLE_OVERLAP] || c[INDUCED_SQUARES]) t = common(g, a, b);
    if (squares || c[SQUARES] || c[SQUARE_OVERLAP]) EACH(x, g->row[a], g->words) s += common(g, x, b);
    part[EDGES] = 1;
    part[TRIANGLES] = t;
    part[SQUARES] = s;
    if (c[TRIANGLE_OVERLAP]) part[TRIANGLE_OVERLAP] = triangle_overlap(g, a, b, t);
    if (c[SQUARE_OVERLAP]) part[SQUARE_OVERLAP] = square_overlap(g, a, b, s);
    if (c[INDUCED_SQUARES]) part[INDUCED_SQUARES] = induced_squares(g, a, b, t);
    if (c[NEIGHBOUR_GRADIENT]) part[NEIGHBOUR_GRADIENT] = neighbour_gradient(g, a, b);
    if (present) flip(g, a, b);
    for (int i = 0; i < TERMS; i++) {
        energy += c[i] * part[i];
        size += fabs(c[i] * part[i]);
    }
    if (triangles) *triangles = t;
    if (squares) *squares = s;
    return fabs(energy) <= ROUNDING * size ? 0 : energy;
}

static double rate(Graph *g, int a, int b) {
    double change = with_less_without(g, a, b, 0, 0);
    if (has(g, a, b)) change = -change;
    if (g->zero_temperature) return change < 0 ? 1 : change == 0 ? 0.5 : 0;
    return 1 / (1 + exp(g->beta * change));
}

static double sum(const double *values, int count) {
    double total = 0;
    for (int i = 0; i < count; i++) total += values[i];
    return total;
}

static int reach_of(const double *c) {
    if (c[SQUARE_OVERLAP]) return 2;
    return c[SQUARES] || c[INDUCED_SQUARES] || c[TRIANGLE_OVERLAP] || c[NEIGHBOUR_GRADIENT];
}

static Graph *opened(int n, int m, const int *edges, const double *coupling, const double *degree_change,
                     const double *degree_size, double beta, int zero_temperature, uint64_t seed) {
    Graph *g = calloc(1, sizeof *g);
    if (!g) return 0;
    g->n = n;
    g->words = (n + 63) / 64;
    g->reach = reach_of(coupling);
    g->beta = beta;
    g->zero_temperature = zero_temperature;
    memcpy(g->coupling, coupling, sizeof g->coupling);
    memcpy(g->degree_change, degree_change, n * sizeof *degree_change);
    memcpy(g->degree_size, degree_size, n * sizeof *degree_size);
    g->random[0] = seed * 0x9E3779B97F4A7C15ull + 1;
    g->random[1] = seed ^ 0xD1B54A32D192ED03ull;
    for (int i = 0; i < 20; i++) uniform(g);
    for (int i = 0; i < m; i++) flip(g, edges[2 * i], edges[2 * i + 1]);
    return g;
}

typedef struct {
    int n, blocks;
    double *of_pair, *of_block, *of_row;
    uint32_t *stale;
} Rates;

static void closed(Graph *g, Rates *r) {
    free(g);
    free(r->of_pair);
    free(r->of_block);
    free(r->of_row);
    free(r->stale);
}

static void set(Rates *r, int low, int high, double value) {
    r->of_pair[(size_t)low * r->n + high] = value;
    r->stale[low] |= 1u << (high / BLOCK);
}

static double added_up(Rates *r) {
    for (int a = 0; a < r->n; a++) {
        if (!r->stale[a]) continue;
        double *blocks = r->of_block + (size_t)a * r->blocks;
        for (uint32_t left = r->stale[a]; left; left &= left - 1) {
            int block = __builtin_ctz(left), from = block * BLOCK, to = from + BLOCK < r->n ? from + BLOCK : r->n;
            blocks[block] = sum(r->of_pair + (size_t)a * r->n + from, to - from);
        }
        r->of_row[a] = sum(blocks, r->blocks);
        r->stale[a] = 0;
    }
    return sum(r->of_row, r->n);
}

static int drawn(const Rates *r, double pick, int *a_out, int *b_out) {
    int a = 0, block = 0, b;
    while (a < r->n - 2 && pick >= r->of_row[a]) pick -= r->of_row[a++];
    const double *blocks = r->of_block + (size_t)a * r->blocks, *row = r->of_pair + (size_t)a * r->n;
    while (block < r->blocks - 1 && pick >= blocks[block]) pick -= blocks[block++];
    int last = (block + 1) * BLOCK < r->n ? (block + 1) * BLOCK - 1 : r->n - 1;
    for (b = block * BLOCK; b < last && pick >= row[b]; b++) pick -= row[b];
    *a_out = a;
    *b_out = b;
    return row[b] > 0;
}

int gsd_heat_bath_changes(int n, int m, const int *edges, const double *coupling, const double *degree_change,
                          const double *degree_size, double *out) {
    Graph *g = opened(n, m, edges, coupling, degree_change, degree_size, 1, 0, 1);
    if (!g) return -1;
    for (int a = 0, i = 0; a < n; a++)
        for (int b = a + 1; b < n; b++) out[i++] = with_less_without(g, a, b, 0, 0);
    free(g);
    return 0;
}

static void keep(double *out, int batches, double span, double from, double to, const double *now) {
    if (to > span) to = span;
    if (from < 0) from = 0;
    while (from < to) {
        int batch = (int)(from / span * batches);
        if (batch >= batches) return;
        double until = (batch + 1) * span / batches;
        if (until > to) until = to;
        if (until <= from) until = nextafter(from, INFINITY);
        double *row = out + KEPT * batch;
        row[TIME] += until - from;
        for (int k = 1; k < KEPT; k++) row[k] += (until - from) * now[k];
        from = until;
    }
}

static void refresh_near(Graph *g, Rates *r, int a, int b) {
    uint64_t near[WORDS] = {0};
    near[a >> 6] |= 1ull << (a & 63);
    near[b >> 6] |= 1ull << (b & 63);
    for (int step = 0; step < g->reach; step++) {
        uint64_t wider[WORDS];
        memcpy(wider, near, sizeof wider);
        EACH(x, near, g->words) for (int w = 0; w < g->words; w++) wider[w] |= g->row[x][w];
        memcpy(near, wider, sizeof near);
    }
    EACH(u, near, g->words) for (int v = 0; v < g->n; v++) {
        if (v == u || (v < u && (near[v >> 6] >> (v & 63) & 1))) continue;
        int low = u < v ? u : v, high = u < v ? v : u;
        set(r, low, high, rate(g, low, high));
    }
}

int gsd_heat_bath_run(int n, int m, const int *edges, const double *coupling, const double *degree_change,
                      const double *degree_size, double beta, int zero_temperature, uint64_t seed, double burn, double span,
                      int batches, int64_t most, int most_edges, double seconds, double *out, int *edges_out, int *m_out,
                      int64_t *events, int64_t *last_fall, double *rate_left, int *ended) {
    Graph *g = opened(n, m, edges, coupling, degree_change, degree_size, beta, zero_temperature, seed);
    Rates r = {.n = n, .blocks = (n + BLOCK - 1) / BLOCK};
    r.of_pair = calloc((size_t)n * n, sizeof *r.of_pair);
    r.of_block = calloc((size_t)n * r.blocks, sizeof *r.of_block);
    r.of_row = calloc(n, sizeof *r.of_row);
    r.stale = calloc(n, sizeof *r.stale);
    if (!g || !r.of_pair || !r.of_block || !r.of_row || !r.stale) {
        closed(g, &r);
        return -1;
    }
    double now[KEPT] = {0}, at = -burn, total = 0, stop = (double)clock() / CLOCKS_PER_SEC + seconds;
    now[KEPT_EDGES] = m;
    for (int a = 0; a < n; a++) {
        now[KEPT_DEGREE_SQUARES] += (double)g->degree[a] * g->degree[a];
        EACH(b, g->row[a], g->words) if (a < b) {
            now[KEPT_TRIANGLES] += common(g, a, b);
            now[KEPT_SQUARES] += squares_on(g, a, b);
        }
        for (int b = a + 1; b < n; b++) set(&r, a, b, rate(g, a, b));
    }
    now[KEPT_TRIANGLES] /= 3;
    now[KEPT_SQUARES] /= 4;
    memset(out, 0, sizeof(double) * KEPT * batches);
    *events = *last_fall = 0;
    for (;;) {
        total = added_up(&r);
        double until = total > NOTHING_LEFT ? at + 1 / total : INFINITY;
        keep(out, batches, span, at, until, now);
        at = until;
        *ended = total <= NOTHING_LEFT ? ENDED_AT_REST : at >= span ? ENDED_BY_SPAN : *events >= most ? ENDED_BY_EVENTS
                 : now[KEPT_EDGES] > most_edges ? ENDED_BY_CAP : (double)clock() / CLOCKS_PER_SEC > stop ? ENDED_BY_SECONDS : -1;
        if (*ended >= 0) break;
        int a, b, triangles, squares;
        if (!drawn(&r, uniform(g) * total, &a, &b)) continue;
        double da = g->degree[a], db = g->degree[b], sign = has(g, a, b) ? -1 : 1;
        double change = sign * with_less_without(g, a, b, &triangles, &squares);
        flip(g, a, b);
        now[KEPT_EDGES] += sign;
        now[KEPT_DEGREE_SQUARES] += sign * 2 * (da + db) + 2;
        now[KEPT_TRIANGLES] += sign * triangles;
        now[KEPT_SQUARES] += sign * squares;
        now[KEPT_ENERGY] += change;
        *events += 1;
        if (change < 0) *last_fall = *events;
        refresh_near(g, &r, a, b);
    }
    *rate_left = total;
    *m_out = 0;
    for (int u = 0; u < n; u++)
        EACH(v, g->row[u], g->words) if (u < v) {
            edges_out[2 * *m_out] = u;
            edges_out[2 * *m_out + 1] = v;
            *m_out += 1;
        }
    closed(g, &r);
    return 0;
}
