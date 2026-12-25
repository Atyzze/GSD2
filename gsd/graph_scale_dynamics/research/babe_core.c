#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SLOTS 8
#define TWO_MOST 48
#define NEAR_MOST 448
#define SQUARES_MOST 36
#define SQUARES_KEPT 6
#define NOT_HELD 8
#define INDUCED (-6)
#define NEVER 8192

typedef int32_t spot;
typedef struct { spot y[TWO_MOST]; int16_t vs[TWO_MOST]; uint8_t cn[TWO_MOST], mask[TWO_MOST]; } Two;
typedef struct { int32_t on[3]; } Square;
typedef struct { int32_t at[SLOTS]; } __attribute__((aligned(32))) Eight;
typedef struct { spot a; int count, listed; spot c[NEAR_MOST + 2]; int32_t p[NEAR_MOST + 2], f[NEAR_MOST + 2]; Eight r[NEAR_MOST + 2], g[NEAR_MOST + 2]; } Ego;
typedef struct { int32_t *cv, *walk, *more; } Side;

typedef struct {
    int n, m, triangles;
    uint8_t *used, *two_count, *square_count, (*s)[SLOTS], (*t)[SLOTS];
    int8_t (*corner)[SLOTS][SLOTS];
    int16_t (*price)[SLOTS];
    spot (*nb)[SLOTS];
    int32_t (*rev)[SLOTS];
    Two *two;
    Square (*square)[SQUARES_KEPT];
    Side side[2];
    int32_t *at, *own, *deep, *in;
    Eight *x, *r, *g, *around;
} World;

#define SINK (TWO_MOST - 1)
#define SOME(k, w, a) for (int k = 0, k##_end = (w)->used[a] & 0xf0 ? SLOTS : 4; k < k##_end; k++)
#define EACH(k, mask) for (unsigned k##_left = (mask), k; k##_left && (k = (unsigned)__builtin_ctz(k##_left), 1); k##_left &= k##_left - 1)

static inline int two(int x) { return x * (x - 1) / 2; }
static inline __m256i nbs(const World *w, spot a) { return _mm256_load_si256((const __m256i *)w->nb[a]); }
static inline unsigned slots_with(const World *w, spot a, spot b) { return _mm256_cmpeq_epi32_mask(nbs(w, a), _mm256_set1_epi32(b)); }
static inline int slot_of(const World *w, spot a, spot b) { unsigned found = slots_with(w, a, b); return found ? __builtin_ctz(found) : -1; }
static inline int degree_of(const World *w, spot a) { return __builtin_popcount(w->used[a]); }

static void *cleared(size_t bytes) {
    void *found = aligned_alloc(64, (bytes + 127) / 64 * 64);
    memset(found, 0, (bytes + 127) / 64 * 64);
    return found;
}

static World *world_new(int n) {
    World *w = cleared(sizeof *w);
    size_t N = (size_t)n + 1;
    w->n = n;
    w->used = cleared(N); w->two_count = cleared(N); w->square_count = cleared(N * SLOTS); w->s = cleared(N * SLOTS); w->t = cleared(N * SLOTS); w->corner = cleared(N * 64);
    w->price = cleared(N * 16); w->nb = cleared(N * 32); w->rev = cleared(N * 32); w->two = cleared(N * sizeof *w->two); w->square = cleared(N * SLOTS * sizeof *w->square);
    for (int i = 0; i < 2; i++) w->side[i] = (Side){cleared(4 * N), cleared(4 * N), cleared(4 * N)};
    w->x = cleared(32 * N); w->r = cleared(32 * N); w->g = cleared(32 * N); w->around = cleared(32 * N); w->at = cleared(4 * N); w->own = cleared(4 * N); w->deep = cleared(4 * N); w->in = cleared(4 * N);
    memset(w->at, 0xff, 4 * N);
    w->at[n] = 0;
    for (int i = 0; i < TWO_MOST; i++) w->two[n].y[i] = n;
    for (size_t a = 0; a < N; a++) for (int k = 0; k < SLOTS; k++) { w->nb[a][k] = n; w->rev[a][k] = n * SLOTS; }
    for (size_t e = 0; e < N * SLOTS; e++) for (int i = 0; i < SQUARES_KEPT; i++) w->square[e][i] = (Square){{n * SLOTS, n * SLOTS, n * SLOTS}};
    return w;
}

static void world_free(World *w) {
    free(w->used); free(w->two_count); free(w->square_count); free(w->s); free(w->t); free(w->corner); free(w->price); free(w->nb); free(w->rev); free(w->two); free(w->square);
    for (int i = 0; i < 2; i++) { free(w->side[i].cv); free(w->side[i].walk); free(w->side[i].more); }
    free(w->x); free(w->r); free(w->g); free(w->around); free(w->at); free(w->own); free(w->deep); free(w->in); free(w);
}

static int link_on(World *w, spot a, spot b) {
    if (degree_of(w, a) >= SLOTS - 1 || degree_of(w, b) >= SLOTS - 1) return 0;
    int i = __builtin_ctz(~(unsigned)w->used[a]), j = __builtin_ctz(~(unsigned)w->used[b]);
    w->used[a] |= (uint8_t)(1 << i); w->used[b] |= (uint8_t)(1 << j);
    w->nb[a][i] = b; w->nb[b][j] = a;
    w->rev[a][i] = b * SLOTS + j; w->rev[b][j] = a * SLOTS + i;
    w->m++;
    return 1;
}

static void link_off(World *w, spot a, spot b) {
    int i = slot_of(w, a, b), j = w->rev[a][i] & (SLOTS - 1);
    w->used[a] &= (uint8_t)~(1 << i); w->used[b] &= (uint8_t)~(1 << j);
    w->nb[a][i] = w->n; w->nb[b][j] = w->n;
    w->rev[a][i] = w->n * SLOTS; w->rev[b][j] = w->n * SLOTS;
    w->s[a][i] = w->s[b][j] = w->t[a][i] = w->t[b][j] = 0;
    w->price[a][i] = w->price[b][j] = 0;
    w->square_count[a * SLOTS + i] = w->square_count[b * SLOTS + j] = 0;
    w->m--;
}

static inline int cornered(const World *w, spot x) { uint64_t t; memcpy(&t, w->t[x], 8); return t != 0; }
static inline int common_of(const World *w, spot a, spot b) { int found = 0; EACH(k, w->used[a]) found += slots_with(w, b, w->nb[a][k]) != 0; return found; }

static void corners_plainly(World *w, spot x) {
    int8_t (*c)[SLOTS] = w->corner[x];
    _mm512_store_si512(c, _mm512_setzero_si512());
    EACH(k, w->used[x]) EACH(l, w->used[x] & ((1u << k) - 1)) c[k][l] = c[l][k] = (int8_t)(common_of(w, w->nb[x][k], w->nb[x][l]) - 1);
    EACH(k, w->used[x]) w->t[x][k] = (uint8_t)common_of(w, x, w->nb[x][k]);
    __m512i sums = _mm512_sad_epu8(_mm512_load_si512(c), _mm512_setzero_si512());
    _mm_storel_epi64((__m128i *)w->s[x], _mm512_cvtepi64_epi8(sums));
}

static inline uint32_t met(__m512i x, __m512i y) {
    return (uint32_t)_mm512_cmpeq_epi32_mask(x, y) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x39)) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x4e)) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x93));
}

static inline uint32_t in_fours(uint32_t x) {
    x -= x >> 1 & 0x5555;
    return (x & 0x3333) + (x >> 2 & 0x3333);
}

static void corners(World *w, spot x) {
    const spot *y = w->nb[x];
    if (__builtin_expect((w->used[x] | w->used[y[0]] | w->used[y[1]] | w->used[y[2]] | w->used[y[3]]) & 0xf0, 0)) { corners_plainly(w, x); return; }
    __m512i all = _mm512_inserti32x4(_mm512_inserti32x4(_mm512_inserti32x4(_mm512_castsi128_si512(_mm_load_si128((const __m128i *)w->nb[y[0]])), _mm_load_si128((const __m128i *)w->nb[y[1]]), 1), _mm_load_si128((const __m128i *)w->nb[y[2]]), 2), _mm_load_si128((const __m128i *)w->nb[y[3]]), 3);
    uint32_t there = (uint32_t)_mm512_cmpneq_epi32_mask(all, _mm512_set1_epi32(w->n));
    uint32_t next = in_fours(met(all, _mm512_shuffle_i32x4(all, all, 0x39)) & there), over = in_fours(met(all, _mm512_shuffle_i32x4(all, all, 0x4e)) & there), own = in_fours(met(all, _mm512_broadcast_i32x4(_mm_load_si128((const __m128i *)y))) & there);
    int n01 = next & 15, n12 = next >> 4 & 15, n23 = next >> 8 & 15, n30 = next >> 12 & 15, n02 = over & 15, n13 = over >> 4 & 15;
    int on = w->used[x], a = on & 1, b = on >> 1 & 1, c = on >> 2 & 1, d = on >> 3 & 1;
    n01 -= a & b; n12 -= b & c; n23 -= c & d; n30 -= a & d; n02 -= a & c; n13 -= b & d;
    _mm512_store_si512(w->corner[x], _mm512_set_epi64(0, 0, 0, 0, (long long)(n30 | n13 << 8 | n23 << 16), (long long)(n02 | n12 << 8 | (long long)n23 << 24), (long long)(n01 | n12 << 16 | (long long)n13 << 24), (long long)(n01 << 8 | n02 << 16 | (long long)n30 << 24)));
    uint32_t s = (uint32_t)(n01 + n02 + n30) | (uint32_t)(n01 + n12 + n13) << 8 | (uint32_t)(n02 + n12 + n23) << 16 | (uint32_t)(n30 + n13 + n23) << 24, t = (own & 15) | (own >> 4 & 15) << 8 | (own >> 8 & 15) << 16 | (own >> 12 & 15) << 24;
    uint64_t s8 = s, t8 = t;
    memcpy(w->s[x], &s8, 8);
    memcpy(w->t[x], &t8, 8);
}

static void two_away(World *w, spot x) {
    Two *l = w->two + x;
    int count = 0;
    int32_t *at = w->at;
    const __m512i nowhere = _mm512_set1_epi32(w->n), zero = _mm512_setzero_si512();
    _mm512_storeu_si512(l->y, nowhere); _mm512_storeu_si512(l->y + 16, nowhere); _mm512_storeu_si512(l->y + 32, nowhere);
    _mm512_storeu_si512(l->vs, zero); _mm512_storeu_si512(l->vs + 16, zero); _mm512_storeu_si512(l->cn, zero); _mm512_storeu_si512(l->cn + 32, zero);
    at[x] = SINK;
    at[w->n] = SINK;
    SOME(k, w, x) {
        spot z = w->nb[x][k];
        int here = w->s[x][k];
        SOME(q, w, z) {
            spot y = w->nb[z][q];
            int i = at[y], fresh = i < 0;
            i = fresh ? count : i;
            at[y] = i;
            count += fresh;
            l->y[i] = y;
            l->cn[i]++;
            l->mask[i] |= (uint8_t)(1 << (w->rev[z][q] & (SLOTS - 1)));
            l->vs[i] = (int16_t)(l->vs[i] + here + w->s[z][q]);
        }
    }
    l->y[SINK] = w->n; l->cn[SINK] = 0; l->mask[SINK] = 0; l->vs[SINK] = 0;
    at[x] = -1;
    at[w->n] = 0;
    for (int i = 0; i < count; i += 4) for (int q = 0; q < 4; q++) at[l->y[i + q]] = -1;
    at[w->n] = 0;
    w->two_count[x] = (uint8_t)count;
}

static int squares_of(const World *w, spot a, int k, Square *out) {
    int count = 0, j = w->rev[a][k] & (SLOTS - 1);
    spot b = w->nb[a][k];
    if (!w->s[a][k]) return 0;
    EACH(i, w->used[a]) {
        if (!w->corner[a][k][i]) continue;
        spot u = w->nb[a][i];
        EACH(h, w->used[b]) {
            if (!w->corner[b][j][h]) continue;
            int f = slot_of(w, u, w->nb[b][h]);
            if (f >= 0) out[count++] = (Square){{a * SLOTS + (int)i, u * SLOTS + f, w->rev[b][h]}};
        }
    }
    return count;
}

static void squares_kept(World *w, spot a, int k) {
    Square q[SQUARES_MOST + 16];
    int e = a * SLOTS + k, count = 0, j = w->rev[a][k] & (SLOTS - 1);
    spot b = w->nb[a][k];
    if ((w->used[a] | w->used[b]) & 0xf0) count = squares_of(w, a, k, q);
    else for (int i = 1; i < 4; i++) {
        spot u = w->nb[a][k ^ i];
        __m256i row = nbs(w, u);
        for (int h = 1; h < 4; h++) {
            spot v = w->nb[b][j ^ h];
            unsigned found = _mm256_cmpeq_epi32_mask(row, _mm256_set1_epi32(v));
            q[count] = (Square){{a * SLOTS + (k ^ i), u * SLOTS + (int)_tzcnt_u32(found | 128), w->rev[b][j ^ h]}};
            count += found != 0 && v != w->n;
        }
    }
    q[count] = q[count + 1] = (Square){{w->n * SLOTS, w->n * SLOTS, w->n * SLOTS}};
    w->square_count[e] = (uint8_t)count;
    if (count <= SQUARES_KEPT) memcpy(w->square[e], q, sizeof *q * (size_t)(count < 2 ? 2 : count));
}

static inline const Square *squares_at(const World *w, int32_t e, int *count, Square *room) {
    *count = w->square_count[e];
    if (__builtin_expect(*count <= SQUARES_KEPT, 1)) return w->square[e];
    squares_of(w, e / SLOTS, e % SLOTS, room);
    return room;
}

static int inner_links(const World *w, spot x, spot y) {
    int found = 0, count = 0;
    spot both[SLOTS];
    EACH(k, w->used[x]) if (slots_with(w, y, w->nb[x][k])) both[count++] = w->nb[x][k];
    for (int i = 0; i < count; i++) for (int j = 0; j < i; j++) found += slots_with(w, both[i], both[j]) != 0;
    return found;
}

static int triangles_beside(const World *w, spot x, spot y) {
    int found = 0;
    EACH(k, w->used[x]) { int j = slot_of(w, y, w->nb[x][k]); if (j >= 0) found += w->t[x][k] + w->t[y][j]; }
    return found;
}

static int shared_by(const World *w, spot x, spot y, spot z) {
    int found = 0;
    EACH(k, w->used[x]) found += slots_with(w, y, w->nb[x][k]) && slots_with(w, z, w->nb[x][k]);
    return found;
}

static int price_of_removal(const World *w, spot a, int k) {
    spot b = w->nb[a][k];
    int j = w->rev[a][k] & (SLOTS - 1), s = w->s[a][k], t = w->t[a][k], all = 0, squared = s;
    Square room[SQUARES_MOST];
    const uint8_t *flat = (const uint8_t *)w->s;
    int count;
    const Square *q = squares_at(w, a * SLOTS + k, &count, room);
    for (int i = 0; i < count; i++) all += flat[q[i].on[0]] + flat[q[i].on[1]] + flat[q[i].on[2]];
    EACH(i, w->used[a]) squared += w->corner[a][k][i] * w->corner[a][k][i];
    EACH(i, w->used[b]) squared += w->corner[b][j][i] * w->corner[b][j][i];
    int loss = INDUCED * s;
    if (t) {
        int k4 = inner_links(w, a, b);
        squared += 2 * k4;
        loss += 3 * INDUCED * k4 - INDUCED * (two(t) + triangles_beside(w, a, b) - 2 * t);
    }
    return -(loss + all - (squared + 3 * s) / 2 + two(s));
}

static inline __m512i in_halves(__m512i x) {
    x = _mm512_add_epi32(x, _mm512_shuffle_epi32(x, 0x4e));
    x = _mm512_add_epi32(x, _mm512_shuffle_epi32(x, 0xb1));
    return _mm512_add_epi32(x, _mm512_shuffle_i64x2(x, x, 0xb1));
}

static inline __m512i both_of(const void *x, const void *y) { return _mm512_inserti64x4(_mm512_castsi256_si512(_mm256_load_si256(x)), _mm256_load_si256(y), 1); }
static inline __m512i each_of(int x, int y) { return _mm512_inserti64x4(_mm512_castsi256_si512(_mm256_set1_epi32(x)), _mm256_set1_epi32(y), 1); }
static inline __m128i bytes_of(const void *x, const void *y) { return _mm_unpacklo_epi64(_mm_loadl_epi64(x), _mm_loadl_epi64(y)); }

static void ego_triangles(const World *w, Ego *e, const int32_t *cv) {
    spot a = e->a;
    int own = cornered(w, a);
    for (int i = 0; i < e->count; i++) {
        spot c = e->c[i];
        if (!own && !cornered(w, c)) continue;
        int here = cv[c] & 0xffff, more = here ? (3 * INDUCED + 1) * inner_links(w, a, c) - INDUCED * triangles_beside(w, a, c) : 0;
        e->f[i] += more;
        EACH(k, w->used[c]) {
            spot d = w->nb[c][k];
            int one = more, t = w->t[c][k], ad = slot_of(w, d, a), linked = ad >= 0, three = t && here ? shared_by(w, c, d, a) : 0;
            if (linked) one += INDUCED * (t + w->t[d][ad]) - 3 * INDUCED * three;
            one += INDUCED * three;
            if (t) EACH(x, w->used[c]) {
                spot y = w->nb[c][x];
                if (!slots_with(w, d, y)) continue;
                EACH(u, w->used[c]) if (w->nb[c][u] != d && slots_with(w, y, w->nb[c][u])) one -= (slots_with(w, a, w->nb[c][u]) != 0) + linked;
            }
            if (linked) {
                int many = 0;
                EACH(u, w->used[c]) if (w->nb[c][u] != d && slots_with(w, a, w->nb[c][u])) many += w->t[c][u];
                one -= many + (here - 1) * t;
            }
            e->r[i].at[k] += one;
        }
    }
}

static inline __m256i corner_sum(const World *w, spot c, __m256i g) {
    __m512i round = _mm512_madd_epi16(_mm512_maddubs_epi16(_mm512_broadcastq_epi64(_mm256_cvtepi32_epi8(g)), _mm512_load_si512(w->corner[c])), _mm512_set1_epi16(1));
    return _mm512_cvtepi64_epi32(_mm512_add_epi32(round, _mm512_srli_epi64(round, 32)));
}

static void ego_of(World *w, spot a, Ego *e) {
    const Two *l = w->two + a;
    int many = w->two_count[a], count = 0, linked[NEAR_MOST];
    int32_t *at = w->at, *cv = w->own, *deep = w->deep;
    Eight *around = w->around;
    static const uint8_t pairs_in[8] = {0, 0, 1, 3, 6, 10, 15, 21};
    e->a = a;
    at[a] = 0;
    SOME(k, w, a) at[w->nb[a][k]] = 0;
    for (int i = 0; i < many; i++) {
        spot y = l->y[i];
        cv[y] = (int32_t)((uint32_t)l->vs[i] << 16 | l->cn[i]);
        __m128i rows = _mm_setzero_si128();
        const int8_t (*corner)[SLOTS] = (const int8_t (*)[SLOTS])w->corner[y];
        EACH(q, l->mask[i]) rows = _mm_add_epi8(rows, _mm_loadl_epi64((const __m128i *)corner[q]));
        _mm256_store_si256((__m256i *)(around + y), _mm256_cvtepi8_epi32(rows));
        e->c[count] = y;
        linked[count] = l->mask[i];
        count += at[y] < 0;
        at[y] = 0;
    }
    int first = count;
    for (int i = 0; i < many; i++) SOME(k, w, l->y[i]) { spot c = w->nb[l->y[i]][k]; e->c[count] = c; count += at[c] < 0; at[c] = 0; }
    e->count = count;
    SOME(k, w, a) {
        const Two *q = w->two + w->nb[a][k];
        for (int i = 0; i < w->two_count[w->nb[a][k]]; i += 4) for (int f = 0; f < 4; f++) deep[q->y[i + f]] += pairs_in[q->cn[i + f]];
    }
    e->c[count] = e->c[count + 1] = w->n;
    const __m512i low = _mm512_set1_epi32(0xffff), one = _mm512_set1_epi32(1), induced = _mm512_set1_epi32(INDUCED);
    for (int i = 0; i < count; i += 2) {
        spot c = e->c[i], d = e->c[i + 1];
        int hc = cv[c] & 0xffff, hd = cv[d] & 0xffff;
        __m512i both = _mm512_i32gather_epi32(both_of(w->nb[c], w->nb[d]), cv, 4), g = _mm512_and_si512(both, low), v = _mm512_srai_epi32(both, 16), s = _mm512_cvtepu8_epi32(bytes_of(w->s[c], w->s[d]));
        __m512i beside = _mm512_i32gather_epi32(both_of(w->rev[c], w->rev[d]), around, 4);
        __m512i halves = _mm512_srli_epi32(_mm512_sub_epi32(_mm512_madd_epi16(g, g), g), 1), p = in_halves(g), sum = in_halves(_mm512_add_epi32(_mm512_add_epi32(v, _mm512_madd_epi16(s, g)), halves));
        __m512i f = _mm512_add_epi32(_mm512_add_epi32(sum, each_of(deep[c] - INDUCED * pairs_in[hc & 7], deep[d] - INDUCED * pairs_in[hd & 7])), _mm512_srai_epi32(_mm512_madd_epi16(p, _mm512_add_epi32(p, _mm512_set1_epi32(2 * INDUCED - 1))), 1));
        __m512i corner = _mm512_inserti64x4(_mm512_castsi256_si512(corner_sum(w, c, _mm512_castsi512_si256(g))), corner_sum(w, d, _mm512_extracti64x4_epi64(g, 1)), 1);
        __m512i r = _mm512_sub_epi32(_mm512_sub_epi32(f, v), _mm512_mullo_epi32(g, _mm512_add_epi32(_mm512_add_epi32(s, p), _mm512_sub_epi32(induced, one))));
        r = _mm512_sub_epi32(r, _mm512_add_epi32(corner, beside));
        if (i < first) r = _mm512_mask_add_epi32(r, (__mmask16)(linked[i] | (i + 1 < first ? linked[i + 1] : 0) << 8), r, each_of(INDUCED * (hc - 1), INDUCED * (hd - 1)));
        _mm512_storeu_si512(e->r + i, r);
        _mm512_storeu_si512(e->g + i, g);
        __m512i told = _mm512_unpacklo_epi32(p, f);
        _mm512_storeu_si512(e->r + i, r);
        e->p[i] = _mm512_cvtsi512_si32(told);
        e->f[i] = _mm_extract_epi32(_mm512_castsi512_si128(told), 1);
        __m128i second = _mm512_extracti32x4_epi32(told, 2);
        e->p[i + 1] = _mm_cvtsi128_si32(second);
        e->f[i + 1] = _mm_extract_epi32(second, 1);
    }
    if (w->triangles) ego_triangles(w, e, cv);
    SOME(k, w, a) {
        const Two *q = w->two + w->nb[a][k];
        for (int i = 0; i < w->two_count[w->nb[a][k]]; i += 4) for (int f = 0; f < 4; f++) deep[q->y[i + f]] = 0;
    }
    int listed = count;
    e->c[listed++] = a;
    EACH(k, w->used[a]) e->c[listed++] = w->nb[a][k];
    for (int i = count; i < listed; i++) { _mm256_store_si256((__m256i *)(e->r + i), _mm256_set1_epi32(NEVER)); _mm256_store_si256((__m256i *)(e->g + i), _mm256_setzero_si256()); e->p[i] = 0; e->f[i] = 0; }
    e->c[listed] = w->n;
    e->p[listed] = 0;
    _mm256_store_si256((__m256i *)(e->r + listed), _mm256_setzero_si256());
    e->listed = listed;
    for (int i = 0; i < listed; i++) at[e->c[i]] = -1;
    at[w->n] = 0;
    for (int i = 0; i < many; i++) { cv[l->y[i]] = 0; _mm256_store_si256((__m256i *)(around + l->y[i]), _mm256_setzero_si256()); }
}

static void ego_open(World *w, const Ego *e, int which) {
    int32_t *cv = w->side[which].cv;
    const Two *l = w->two + e->a;
    for (int i = 0; i < w->two_count[e->a]; i++) cv[l->y[i]] = (int32_t)((uint32_t)l->vs[i] << 16 | l->cn[i]);
    if (!which) for (int i = 0; i < e->listed; i++) { spot c = e->c[i]; _mm256_store_si256((__m256i *)(w->g + c), _mm256_load_si256((const __m256i *)(e->g + i))); w->in[c] = 1; }
}

static void ego_done(World *w, const Ego *e, int which) {
    int32_t *cv = w->side[which].cv;
    const Two *l = w->two + e->a;
    for (int i = 0; i < w->two_count[e->a]; i++) cv[l->y[i]] = 0;
    if (!which) for (int i = 0; i < e->listed; i++) { spot c = e->c[i]; _mm256_store_si256((__m256i *)(w->g + c), _mm256_setzero_si256()); w->in[c] = 0; }
}

static void joined_by_triangles(const World *w, spot a, int k, int32_t *u, int back) {
    spot b = w->nb[a][k];
    int j = w->rev[a][k] & (SLOTS - 1), t = w->t[a][k];
    if (back) {
        EACH(q, w->used[b]) u[w->nb[b][q]] = 0;
        if (t) EACH(x, w->used[a]) {
            spot y = w->nb[a][x];
            EACH(z, w->used[y]) u[w->nb[y][z]] = 0;
        }
        return;
    }
    EACH(q, w->used[b] & ~(1u << j)) {
        spot v = w->nb[b][q];
        int three = t ? shared_by(w, a, b, v) : 0, many = 0;
        u[v] += INDUCED * (t + w->t[b][q]) - 3 * INDUCED * three;
        EACH(x, w->used[a]) if ((int)x != k && slots_with(w, v, w->nb[a][x])) many += w->t[a][x];
        u[v] -= many + w->corner[b][j][q] * t;
    }
    if (t) EACH(x, w->used[a]) {
        spot y = w->nb[a][x];
        if (!slots_with(w, b, y)) continue;
        EACH(z, w->used[y]) u[w->nb[y][z]] += INDUCED;
        EACH(q, w->used[a]) if ((int)q != k && slots_with(w, y, w->nb[a][q])) {
            spot v = w->nb[a][q];
            EACH(z, w->used[v]) u[w->nb[v][z]]--;
            EACH(z, w->used[b]) u[w->nb[b][z]]--;
        }
    }
}

static inline void walked(const World *w, spot a, int k, int32_t *walk, int32_t *cv, int sign) {
    spot b = w->nb[a][k];
    int j = w->rev[a][k] & (SLOTS - 1);
    SOME(q, w, b) {
        spot v = w->nb[b][q];
        int g = w->corner[b][j][q];
        walk[v] += sign * (1 - g);
        cv[v] += sign * (int32_t)((uint32_t)(-INDUCED * g) << 16);
    }
    SOME(q, w, a) {
        spot u = w->nb[a][q];
        int g = sign * w->corner[a][k][q];
        SOME(x, w, u) walk[w->nb[u][x]] -= g;
    }
}

static inline int walks_to(const World *w, spot c, const int32_t *cv) { int p = 0; EACH(k, w->used[c]) p += cv[w->nb[c][k]] & 0xffff; return p; }

static void together(World *w, const Ego *ea, spot a, int k) {
    const int32_t *ca = w->side[0].cv, *cb = w->side[1].cv, *rev = (const int32_t *)w->rev;
    int32_t *x = (int32_t *)w->x;
    const uint8_t *s = (const uint8_t *)w->s, *t = (const uint8_t *)w->t;
    spot b = w->nb[a][k];
    int mine = w->s[a][k], count;
    const Two *l = w->two + b;
    for (int i = 0; i < w->two_count[b]; i++) _mm256_store_si256((__m256i *)(w->x + l->y[i]), _mm256_madd_epi16(_mm256_set1_epi32(2 * l->cn[i]), _mm256_load_si256((const __m256i *)(w->g + l->y[i]))));
    if (!mine) goto cornered_ones;
    Square room[SQUARES_MOST], more_room[SQUARES_MOST];
    const Square *q = squares_at(w, a * SLOTS + k, &count, room);
    for (int i = 0; i < count; i++) {
        for (int o = 0; o < 3; o++) {
            int more;
            const Square *f = squares_at(w, q[i].on[o], &more, more_room);
            if (more < 2) more = 2;
            for (int z = 0; z < more; z++) for (int y = 0; y < 3; y++) { int e = f[z].on[y]; x[e]++; x[rev[e]] += 1 + (o == 1 && y == 1); }
        }
        int middle = q[i].on[1];
        spot u = middle / SLOTS, v = w->nb[u][middle % SLOTS];
        x[rev[middle]] += mine + s[middle] + walks_to(w, v, ca) + walks_to(w, u, cb) + 2 * (s[q[i].on[2]] + s[q[i].on[0]]) + 4 * (w->t[a][k] + t[middle] - (ca[v] & 0xffff) - (cb[u] & 0xffff) + 2);
    }
cornered_ones:
    if (!w->triangles) return;
    int own = w->t[a][k];
    for (int i = 0; i < ea->count; i++) {
        spot c = ea->c[i];
        if (!own && !cornered(w, c)) continue;
        int bc = slots_with(w, b, c) != 0;
        EACH(z, w->used[c]) {
            spot d = w->nb[c][z];
            int ad = slots_with(w, a, d) != 0, o = w->t[c][z], more = 0;
            if (!own && !o) continue;
            more += (ad + bc) * own * o;
            if (own && (ad || bc)) EACH(f, w->used[a]) { spot y = w->nb[a][f]; if (slots_with(w, b, y)) more += ad * common_of(w, y, c) + bc * common_of(w, y, d); }
            if (o && (ad || bc)) EACH(f, w->used[c]) { spot y = w->nb[c][f]; if (slots_with(w, d, y)) more += ad * common_of(w, y, b) + bc * common_of(w, y, a); }
            if (own && o) EACH(f, w->used[a]) { spot y = w->nb[a][f]; if (slots_with(w, b, y)) more += shared_by(w, y, c, d); }
            w->x[c].at[z] += more;
        }
    }
}

static inline __m512i held_as(__m512i p, __m512i most) { return _mm512_mask_mov_epi32(_mm512_max_epi32(p, _mm512_setzero_si512()), _mm512_cmpgt_epi32_mask(p, most), _mm512_set1_epi32(NOT_HELD)); }

static inline int told_apart(__m512i p, __m512i sum, __m512i most, __m512i ids, uint32_t used, uint32_t *out, int count) {
    __m512i held = held_as(p, most), far_ = held_as(sum, most);
    __mmask16 apart = _mm512_mask_cmpneq_epi32_mask((__mmask16)used, held, far_);
    _mm512_storeu_si512(out + count, _mm512_maskz_compress_epi32(apart, _mm512_or_si512(_mm512_slli_epi32(ids, 8), _mm512_or_si512(held, _mm512_slli_epi32(far_, 4)))));
    return count + __builtin_popcount(apart);
}

static void asked_for(__m512i p, __m512i ids, uint32_t used, int32_t wanted, int32_t *price_at) {
    int32_t told[16];
    uint32_t which = _mm512_mask_cmpeq_epi32_mask((__mmask16)used, ids, _mm512_set1_epi32(wanted));
    _mm512_storeu_si512(told, p);
    if (which) *price_at = told[__builtin_ctz(which)];
}

static inline int leant(int cv, int s, int p) { return -(cv >> 16) - (cv & 0xffff) * (s + p); }

static int row_of(World *w, spot a, int k, const Ego *ea, const Ego *eb, int last, uint32_t *out, int32_t *price_at, int32_t wanted) {
    spot b = w->nb[a][k];
    int j = w->rev[a][k] & (SLOTS - 1), count = 0, s = w->s[a][k] + INDUCED, by_triangles = w->triangles && (cornered(w, a) || cornered(w, b));
    int32_t *ca = w->side[0].cv, *cb = w->side[1].cv, *wa = w->side[0].walk, *wb = w->side[1].walk, *ma = w->side[0].more, *mb = w->side[1].more;
    together(w, ea, a, k);
    walked(w, a, k, wa, cb, 1);
    walked(w, b, j, wb, ca, 1);
    wa[w->n] = wb[w->n] = ca[w->n] = cb[w->n] = 0;
    if (by_triangles) { joined_by_triangles(w, a, k, ma, 0); joined_by_triangles(w, b, j, mb, 0); }
    const __m512i price = _mm512_set1_epi32(w->price[a][k]), most = _mm512_set1_epi32(last), lanes = _mm512_set_epi32(7, 6, 5, 4, 3, 2, 1, 0, 7, 6, 5, 4, 3, 2, 1, 0);
    w->used[a] ^= (uint8_t)(1 << k), w->used[b] ^= (uint8_t)(1 << j);
    for (int i = 0; i < eb->listed; i += 2) {
        spot c = eb->c[i], d = eb->c[i + 1];
        __m512i there = both_of(w->nb[c], w->nb[d]);
        uint32_t used = (w->used[c] | (uint32_t)w->used[d] << 8) & _mm512_testn_epi32_mask(_mm512_i32gather_epi32(there, w->in, 4), _mm512_set1_epi32(-1));
        __m512i sum = _mm512_add_epi32(price, _mm512_cvtepi16_epi32(_mm256_loadu2_m128i((const __m128i *)w->price[d], (const __m128i *)w->price[c])));
        __m512i r = _mm512_add_epi32(_mm512_add_epi32(_mm512_loadu_si512(eb->r + i), in_halves(_mm512_i32gather_epi32(there, wb, 4))), each_of(leant(ca[c], s, eb->p[i]) + mb[c], leant(ca[d], s, eb->p[i + 1]) + mb[d]));
        _mm256_store_si256((__m256i *)(w->r + c), _mm512_castsi512_si256(r));
        _mm256_store_si256((__m256i *)(w->r + d), _mm512_extracti64x4_epi64(r, 1));
        __m512i p = _mm512_add_epi32(sum, r), ids = both_of(w->rev[c], w->rev[d]);
        if (price_at) asked_for(p, ids, used, wanted, price_at);
        count = told_apart(p, sum, most, ids, used, out, count);
    }
    _mm256_store_si256((__m256i *)(w->r + w->n), _mm256_setzero_si256());
    for (int i = 0; i < ea->listed; i += 2) {
        spot c = ea->c[i], d = ea->c[i + 1];
        uint32_t used = w->used[c] | (uint32_t)w->used[d] << 8;
        __m512i sum = _mm512_add_epi32(price, _mm512_cvtepi16_epi32(_mm256_loadu2_m128i((const __m128i *)w->price[d], (const __m128i *)w->price[c])));
        __m512i r = _mm512_add_epi32(_mm512_add_epi32(_mm512_loadu_si512(ea->r + i), in_halves(_mm512_i32gather_epi32(both_of(w->nb[c], w->nb[d]), wa, 4))), each_of(leant(cb[c], s, ea->p[i]) + ma[c], leant(cb[d], s, ea->p[i + 1]) + ma[d]));
        __m512i p = _mm512_add_epi32(_mm512_add_epi32(sum, r), _mm512_add_epi32(both_of(w->x + c, w->x + d), _mm512_i32gather_epi32(both_of(w->rev[c], w->rev[d]), w->r, 4)));
        __m512i ids = _mm512_add_epi32(each_of(c * SLOTS, d * SLOTS), lanes);
        _mm256_store_si256((__m256i *)(w->x + c), _mm256_setzero_si256());
        _mm256_store_si256((__m256i *)(w->x + d), _mm256_setzero_si256());
        if (price_at) asked_for(p, ids, used, wanted, price_at);
        count = told_apart(p, sum, most, ids, used, out, count);
    }
    w->used[a] ^= (uint8_t)(1 << k), w->used[b] ^= (uint8_t)(1 << j);
    _mm256_store_si256((__m256i *)(w->x + w->n), _mm256_setzero_si256());
    for (int i = 0; i < eb->listed; i++) _mm256_store_si256((__m256i *)(w->r + eb->c[i]), _mm256_setzero_si256());
    walked(w, a, k, wa, cb, -1);
    walked(w, b, j, wb, ca, -1);
    wa[w->n] = wb[w->n] = ca[w->n] = cb[w->n] = 0;
    if (by_triangles) { joined_by_triangles(w, a, k, ma, 1); joined_by_triangles(w, b, j, mb, 1); }
    return count;
}

static void settle_all(World *w) {
    w->triangles = 0;
    for (spot x = 0; x < w->n; x++) corners(w, x);
    for (spot x = 0; x < w->n; x++) { two_away(w, x); EACH(k, w->used[x]) w->triangles += w->t[x][k]; }
    w->triangles /= 6;
    for (spot x = 0; x < w->n; x++) EACH(k, w->used[x]) squares_kept(w, x, (int)k);
    for (spot x = 0; x < w->n; x++) EACH(k, w->used[x]) w->price[x][k] = (int16_t)price_of_removal(w, x, (int)k);
}
