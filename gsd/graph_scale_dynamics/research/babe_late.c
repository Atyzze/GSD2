#define gsd_draws_run gsd_draws_run_before
#define gsd_draws_told gsd_draws_told_before
#define gsd_draws_let_go gsd_draws_let_go_before
#include "babe_draws.c"
#include <stddef.h>
#undef gsd_draws_run
#undef gsd_draws_told
#undef gsd_draws_let_go

#define SIDES 16
#define ONES 255
#define FAN 16
#define LEVELS 8
#define WILD 6
#define TO_PRICE 7
#define BALL 512
#define IN_ALL 0x0001000100010001ull
#define LEAST_BETA 1
#define IN_TRIANGLE 0x08080808
#define NEAR_A_CROWD 0x10
#define QUIET_FROM 25
#define KEPT_FOR 256
#define UNTOLD (-1000)
#define HUBS 256
#define SELDOM __attribute__((noinline, cold))
#define TOGETHER 8

typedef struct { uint8_t code[SIDES], mask[SIDES]; int32_t next[4]; int8_t price[4]; uint8_t s[4]; int8_t mid[4]; uint8_t back[4]; } __attribute__((aligned(64))) Seen;

typedef struct { spot a[MOST_LINKS * MOST_LINKS]; uint8_t k[MOST_LINKS * MOST_LINKS], code[MOST_LINKS * MOST_LINKS]; int count; } Half;
typedef struct { int middle; uint32_t held, rows[MOST_LINKS * MOST_LINKS]; const uint8_t *table; Half left, right; } Hub;

typedef struct {
    World *w;
    Hub *hubs;
    Seen *at;
    uint16_t *ring;
    uint8_t *rings;
    uint32_t *sums;
    uint64_t *upper[LEVELS];
    int levels, size[LEVELS], known, late, idle, crowds;
    uint32_t *stamp, *marked, turn;
    uint8_t apart[WILD + 1][128] __attribute__((aligned(64))), beside[WILD + 1][128] __attribute__((aligned(64))), others[256], crossed[32];
    uint64_t whole;
    double way_near;
} Late;

static const uint8_t thirds_for[15] = {3, 3, 3, 3, 3, 3, 0, 6, 6, 6, 7, 7, 8, 8, 9};

static void tables_told(Late *t) {
    const World *w = t->w;
    for (int m = 0; m <= WILD; m++) for (int c = 0; c < 128; c++) for (int beside = 0; beside < 2; beside++) {
        const int sum = c >> 3 < 15 ? c >> 3 : 14, gain = m == WILD ? 6 : 2 - m + (c & 7);
        double held = 0;
        if (sum > 0 && gain > 0) {
            const double each = sum == 6 ? 1.5 : thirds_for[sum] / 3.0;
            double most = 0;
            for (int f = 1; f < 6; f++) most = fmax(most, f * each - two(f));
            const int under = sum - 2 * (int)round(most);
            const double by = beside ? each : most, share = under <= 0 ? 1 : (gain - by) / under;
            const double least = under <= 0 ? 1 : lost(w, under + (gain < by ? (int)ceil(by - gain - 1e-9) : 0));
            held = fmin(1, fmax(share, least));
        }
        (beside ? t->beside : t->apart)[m][c] = (uint8_t)ceil(held * ONES - 1e-9);
    }
    for (int price = 0; price < 32; price++) t->crossed[price] = (uint8_t)ceil(weight_of(w, price) * ONES);
    for (int v = 0; v < 256; v++) for (int l = 0; l < 8; l++) if ((l < 4 ? v & 15 : v & 240) & ~(1 << l)) t->others[v] |= (uint8_t)(1 << l);
}

static inline uint32_t plain(uint32_t x) {
    __asm__("" : "+r"(x));
    return x;
}

static inline uint32_t same_fours(__m128i x, __m128i y) { return (uint32_t)_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpeq_epi32(x, y))); }
static inline uint32_t more_fours(__m128i x, __m128i y) { return (uint32_t)_mm_movemask_ps(_mm_castsi128_ps(_mm_cmpgt_epi32(x, y))); }
static inline uint32_t same_words(__m512i x, __m512i y) { return plain(_mm512_cmpeq_epi32_mask(x, y)); }
static inline uint32_t hits_in(__m512i x, __m512i y) { return plain(met(x, y)); }

static inline uint32_t in_nibbles(uint32_t x) {
    x |= x >> 1 | x >> 2 | x >> 3;
    return _pext_u32(x, 0x1111);
}

static inline uint32_t to_nibbles(uint32_t x) { return _pdep_u32(x, 0x1111) * 15; }
static inline int32_t four_at(const void *from) { int32_t found; memcpy(&found, from, 4); return found; }
static inline __m128i next_in(const Late *t, spot x) { return _mm_load_si128((const __m128i *)t->at[x].next); }
static inline __m128i masks_in(const Seen *a) { return _mm_load_si128((const __m128i *)a->mask); }
static inline __m128i codes_in(const Seen *a) { return _mm_load_si128((const __m128i *)a->code); }
static inline uint32_t slot_in(const Late *t, spot x, spot y) { return same_fours(next_in(t, x), _mm_set1_epi32(y)); }
static inline int linked_in(const Late *t, spot x, spot y) { return slot_in(t, x, y) != 0; }
static inline uint32_t within_mask(const Seen *a, int bit) { return (uint32_t)_mm_movemask_epi8(_mm_sll_epi16(masks_in(a), _mm_cvtsi32_si128(7 - bit))); }
static inline uint32_t kept_in(const Seen *a) { return ~(uint32_t)_mm_movemask_epi8(masks_in(a)) & 0xffff; }
static inline int is_wild(const Seen *a) { return (four_at(a->back) & (IN_TRIANGLE | NEAR_A_CROWD)) != 0; }
static inline int by_a_crowd(const Seen *a) { return a->back[0] & NEAR_A_CROWD; }
static inline int is_crowded(const World *w, spot x) { return w->at[x].many > 4; }

static inline __m512i rows_in(const Late *t, const Seen *a) {
    __m512i rows = _mm512_castsi128_si512(next_in(t, a->next[0]));
    rows = _mm512_inserti32x4(rows, next_in(t, a->next[1]), 1);
    rows = _mm512_inserti32x4(rows, next_in(t, a->next[2]), 2);
    return _mm512_inserti32x4(rows, next_in(t, a->next[3]), 3);
}

static inline __m512i turned_to(__m512i rows, int j) {
    return j == 0 ? _mm512_shuffle_i32x4(rows, rows, 0x00) : j == 1 ? _mm512_shuffle_i32x4(rows, rows, 0x55) : j == 2 ? _mm512_shuffle_i32x4(rows, rows, 0xaa) : _mm512_shuffle_i32x4(rows, rows, 0xff);
}

static int tail_told(Late *t, spot x) {
    const World *w = t->w;
    const Node *a = node(w, x);
    Seen *f = t->at + x;
    const __m128i to = _mm_load_si128((const __m128i *)a->to);
    __m128i next = _mm_srai_epi32(to, 3);
    int32_t price = _mm_cvtsi128_si32(_mm_packs_epi16(_mm_loadl_epi64((const __m128i *)a->price), _mm_setzero_si128())), s = four_at(a->s), back = _mm_cvtsi128_si32(_mm_cvtepi32_epi8(_mm_and_si128(to, _mm_set1_epi32(7))));
    if (__builtin_expect(t->crowds, 0)) {
        if (a->many > 4) {
            const int moved = memcmp(f->code, a->price, sizeof a->price) != 0 || memcmp(f->mask, a->s, sizeof a->s) != 0 || !(f->back[0] & NEAR_A_CROWD);
            memset(f, 0, sizeof *f);
            memcpy(f->code, a->price, sizeof a->price);
            memcpy(f->mask, a->s, sizeof a->s);
            for (int k = 0; k < 4; k++) f->next[k] = w->n;
            f->back[0] = NEAR_A_CROWD;
            return moved;
        }
        for (int k = 0; k < a->many; k++) if (is_crowded(w, a->to[k] >> 3)) back |= NEAR_A_CROWD;
    }
    const int changed = ((same_fours(next, next_in(t, x)) ^ 15) | (price != four_at(f->price)) | (s != four_at(f->s)) | ((back ^ f->back[0]) & NEAR_A_CROWD)) != 0;
    back |= four_at(f->back) & IN_TRIANGLE;
    _mm_store_si128((__m128i *)f->next, next);
    memcpy(f->price, &price, 4);
    memcpy(f->s, &s, 4);
    memcpy(f->back, &back, 4);
    return changed;
}

static inline __m128i fours_of(const Late *t, const Seen *a, int offset) {
    return _mm_setr_epi32(four_at((const char *)(t->at + a->next[0]) + offset), four_at((const char *)(t->at + a->next[1]) + offset), four_at((const char *)(t->at + a->next[2]) + offset), four_at((const char *)(t->at + a->next[3]) + offset));
}

static uint32_t side_told(Late *t, spot y) {
    if (__builtin_expect(t->crowds, 0) && is_crowded(t->w, y)) return 0;
    Seen *a = t->at + y;
    const __m512i rows = rows_in(t, a);
    const __mmask16 real = _mm512_cmplt_epu32_mask(rows, _mm512_set1_epi32(t->w->n)), kept = _mm512_mask_cmpneq_epi32_mask(real, rows, _mm512_set1_epi32(y));
    __m512i held = _mm512_maskz_mov_epi32((__mmask16)hits_in(rows, turned_to(rows, 0)), _mm512_set1_epi32(1));
    held = _mm512_mask_or_epi32(held, (__mmask16)hits_in(rows, turned_to(rows, 1)), held, _mm512_set1_epi32(2));
    held = _mm512_mask_or_epi32(held, (__mmask16)hits_in(rows, turned_to(rows, 2)), held, _mm512_set1_epi32(4));
    held = _mm512_mask_or_epi32(held, (__mmask16)hits_in(rows, turned_to(rows, 3)), held, _mm512_set1_epi32(8));
    held = _mm512_maskz_mov_epi32(real, held);
    const __m128i alone = _mm512_cvtepi32_epi8(held), none = _mm_setzero_si128(), most = _mm_set1_epi8(TO_PRICE);
    const __m128i ones = _mm_sub_epi8(_mm_shuffle_epi8(_mm_setr_epi8(0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4), alone), _mm_set1_epi8(1));
    const __m128i cost = _mm_slli_epi16(_mm_max_epi8(_mm_min_epi8(fours_of(t, a, offsetof(Seen, price)), most), none), 3);
    const __m128i squares = _mm_shuffle_epi8(_mm_cvtsi32_si128(four_at(a->s)), _mm_setr_epi8(0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3)), two = _mm_set1_epi8(2);
    const __m128i second = _mm_slli_epi16(_mm_min_epu8(fours_of(t, a, offsetof(Seen, s)), most), 4), mask = _mm_or_si128(_mm_or_si128(alone, second), _mm_maskz_set1_epi8((__mmask16)~kept, (char)128)), code = _mm_or_si128(cost, _mm_subs_epu8(two, _mm_subs_epu8(squares, ones)));
    const uint32_t wild = in_nibbles(hits_in(rows, _mm512_broadcast_i32x4(next_in(t, y))) & kept), was = (uint32_t)_pext_u32((uint32_t)four_at(a->back), IN_TRIANGLE);
    const uint32_t changed = ((uint32_t)_mm_movemask_epi8(_mm_and_si128(_mm_cmpeq_epi8(mask, masks_in(a)), _mm_cmpeq_epi8(code, codes_in(a)))) ^ 0xffff) | (uint32_t)(wild != was) << 16;
    const int32_t back = (four_at(a->back) & ~IN_TRIANGLE) | (int32_t)_pdep_u32(wild, IN_TRIANGLE), mid = _mm_cvtsi128_si32(_mm_mask_mov_epi8(_mm_cvtsi32_si128(four_at(a->s)), (__mmask16)wild, _mm_set1_epi8(-WILD)));
    _mm_store_si128((__m128i *)a->mask, mask);
    _mm_store_si128((__m128i *)a->code, code);
    memcpy(a->back, &back, 4);
    memcpy(a->mid, &mid, 4);
    return changed;
}

static inline uint64_t hits_from(const Late *t, const Seen *a, int k, const Seen *c, int l) {
    const __m512i rows = rows_in(t, a);
    const uint64_t all = (uint64_t)same_words(rows, _mm512_set1_epi32(c->next[0])) | (uint64_t)same_words(rows, _mm512_set1_epi32(c->next[1])) << 16 | (uint64_t)same_words(rows, _mm512_set1_epi32(c->next[2])) << 32 | (uint64_t)same_words(rows, _mm512_set1_epi32(c->next[3])) << 48;
    return all & (kept_in(a) & ~(0xfu << 4 * k)) * IN_ALL & ~(0xffffull << 16 * l);
}

static inline uint32_t table_of(const Seen *a, const Seen *b) {
    return same_words(_mm512_permutexvar_epi32(_mm512_setr_epi32(0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3), _mm512_castsi128_si512(_mm_load_si128((const __m128i *)a->next))), _mm512_broadcast_i32x4(_mm_load_si128((const __m128i *)b->next)));
}

static inline uint32_t over_rows(uint32_t x) {
    x |= x >> 4 | x >> 8 | x >> 12;
    return x & 15;
}

static inline int beyond(int x) { return x > 0 ? x : 0; }

static inline uint32_t reached(__m512i rows, const Seen *from, int k, const Seen *to, int l) {
    const __m512i sought = _mm512_mask_mov_epi32(_mm512_broadcast_i32x4(_mm_load_si128((const __m128i *)to->next)), (__mmask16)(0x1111 << l), _mm512_set1_epi32(-2));
    return hits_in(rows, sought) & kept_in(from) & ~(0xfu << 4 * k);
}

static inline int cross_held(const Late *t, const Seen *A, int k, int slot, __m512i rows, __m512i beyond_rows) {
    const int at_d = slot >> 2, q = slot & 3;
    const Seen *B = t->at + A->next[k], *D = t->at + A->next[at_d], *C = t->at + D->next[q];
    const int at_b = A->back[k] & 7, at_c = D->back[q] & 7, bc = __builtin_ctz(same_fours(_mm_load_si128((const __m128i *)B->next), _mm_set1_epi32(D->next[q])) | 8);
    const uint32_t paths = reached(rows, A, k, C, at_c) | reached(beyond_rows, B, at_b, D, q);
    const int more = __builtin_popcount(A->mask[slot] & 15) - 2, and = __builtin_popcount(B->mask[4 * bc + at_c] & 15) - 2, one = A->price[k], other = D->price[q], second = D->s[q];
    const int sum = (one < TO_PRICE ? one : TO_PRICE) + (other < TO_PRICE ? other : TO_PRICE);
    const int price = sum - 16 + A->s[k] + (second < 7 ? second : 7) + A->s[at_d] + B->s[bc] + beyond(A->s[at_d] - 1 - more - and) + beyond(B->s[bc] - 1 - more - and) + more * (1 + and) + and * (1 + more);
    return paths || (is_wild(A) | is_wild(B) | is_wild(C) | is_wild(D)) ? ONES : t->crossed[price < 0 ? 0 : price > 31 ? 31 : price];
}

typedef struct { spot a, b, c, d; int k, l, j, o, value, crossed; } Pick;

static double cross_rate(const Late *t, const Pick *f) {
    const spot low = f->a < f->b ? f->a : f->b, least = f->c < f->d ? f->c : f->d, y = low < least ? low : least;
    const spot x = y == f->a ? f->b : y == f->b ? f->a : y == f->c ? f->d : f->c, far = y == f->a ? f->d : y == f->d ? f->a : y == f->b ? f->c : f->b;
    const int at = y == f->a ? f->k : y == f->b ? f->j : y == f->c ? f->l : f->o, on = y == f->a ? f->o : y == f->b ? f->l : y == f->c ? f->j : f->k;
    const Seen *A = t->at + y;
    if (by_a_crowd(A) || by_a_crowd(t->at + x)) return 1;
    return (double)cross_held(t, A, at, 4 * __builtin_ctz(slot_in(t, y, far) | 8) + on, rows_in(t, A), rows_in(t, t->at + x)) / ONES;
}

static inline int crossing_from(const World *w, spot y, spot x, spot d, spot c) { return (y < x ? y : x) < (d < c ? d : c) && linked(w, d, c); }

static inline int shared_by(const World *w, spot a, spot b) {
    const __m256i mine = _mm256_and_si256(_mm256_load_si256((const __m256i *)w->at[a].to), _mm256_set1_epi32(~7));
    int count = 0;
    for (int k = 0; k < w->at[b].many; k++) count += _mm256_movemask_epi8(_mm256_cmpeq_epi32(mine, _mm256_set1_epi32(w->at[b].to[k] & ~7))) != 0;
    return count;
}

static inline int half_code(const World *w, spot y, spot x, spot a, int k, int squares) {
    const spot b = next_to(w, a, k);
    const int price = w->at[a].price[k], left = squares - shared_by(w, y, b) + 1;
    return (price < 0 ? 0 : price < TO_PRICE ? price : TO_PRICE) << 3 | (left < 0 ? 2 : left < 2 ? 2 - left : 0) + linked(w, x, b);
}

static void half_told(const World *w, spot y, spot x, Half *f) {
    f->count = 0;
    for (int i = 0; i < w->at[y].many; i++) {
        const spot a = next_to(w, y, i);
        if (a == x) continue;
        for (int k = 0; k < w->at[a].many; k++) if (next_to(w, a, k) != y) {
            f->a[f->count] = a;
            f->k[f->count] = (uint8_t)k;
            f->code[f->count++] = (uint8_t)half_code(w, y, x, a, k, w->at[y].s[i]);
        }
    }
}

static inline const uint8_t *table_by_a_crowd(const Late *t, spot y, int k) {
    const int s = t->w->at[y].s[k];
    return t->beside[shared_by(t->w, y, next_to(t->w, y, k)) ? WILD : s > 5 ? 5 : s];
}

static SELDOM Hub *hub_of(const Late *t, spot y, int k, int afresh) {
    const World *w = t->w;
    const spot x = next_to(w, y, k);
    Hub *f = t->hubs + (((uint32_t)(y * 4 + k) * 0x9E3779B1u) >> 24);
    if (!afresh && f->middle == y * 4 + k + 1) return f;
    f->middle = y * 4 + k + 1;
    f->table = table_by_a_crowd(t, y, k);
    f->held = 0;
    half_told(w, y, x, &f->left);
    half_told(w, x, y, &f->right);
    for (int l = 0; l < f->left.count; l++) {
        uint32_t here = 0;
        for (int r = 0; r < f->right.count; r++) here += f->table[f->left.code[l] + f->right.code[r]];
        f->held += f->rows[l] = here;
    }
    return f;
}

static SELDOM uint32_t crowded_weight(const Late *t, spot y, int k) {
    const World *w = t->w;
    const spot x = next_to(w, y, k);
    uint32_t held = hub_of(t, y, k, 1)->held;
    for (int h = 0; h < w->at[x].many; h++) if (next_to(w, x, h) != y) for (int i = 0; i < w->at[y].many; i++) if (i != k) held += ONES * (uint32_t)crossing_from(w, y, x, next_to(w, y, i), next_to(w, x, h));
    return 2 * held;
}

static SELDOM void picked_by_a_crowd(const Late *t, spot y, int k, uint32_t pick, Pick *f) {
    const World *w = t->w;
    const spot x = next_to(w, y, k);
    const Hub *hub = hub_of(t, y, k, 0);
    pick /= 2;
    f->crossed = pick >= hub->held;
    if (!f->crossed) {
        int l = 0, r = 0;
        while (pick >= hub->rows[l]) pick -= hub->rows[l++];
        for (uint32_t held; pick >= (held = hub->table[hub->left.code[l] + hub->right.code[r]]); r++) pick -= held;
        f->a = hub->left.a[l];
        f->k = hub->left.k[l];
        f->c = hub->right.a[r];
        f->l = hub->right.k[r];
        f->value = hub->table[hub->left.code[l] + hub->right.code[r]];
        goto told;
    }
    pick -= hub->held;
    f->value = ONES;
    f->a = y;
    f->k = k;
    for (int h = 0; h < w->at[x].many; h++) if (next_to(w, x, h) != y) for (int i = 0; i < w->at[y].many; i++) if (i != k && crossing_from(w, y, x, next_to(w, y, i), next_to(w, x, h))) {
        f->c = next_to(w, x, h);
        f->l = slot_of(w, f->c, next_to(w, y, i));
        if (pick < ONES) goto told;
        pick -= ONES;
    }
told:
    f->b = next_to(w, f->a, f->k);
    f->j = back_of(w, f->a, f->k);
    f->d = next_to(w, f->c, f->l);
    f->o = back_of(w, f->c, f->l);
}

static SELDOM uint32_t near_a_crowd(const Late *t, const Seen *a) {
    uint32_t found = 0;
    for (int k = 0; k < 4; k++) found |= (uint32_t)(by_a_crowd(t->at + a->next[k]) != 0) << k;
    return to_nibbles(found);
}

typedef struct { __m512i left, right, rows, apart[2], beside[2]; uint32_t mine, theirs, cross, many, those, ring; const int32_t *ends; int j; } Middle;
typedef struct { __m512i lane, sums; uint32_t cross; } Quarter;

static inline void middle_told(const Late *t, spot y, int k, __m512i rows, Middle *m) {
    const Seen *a = t->at + y, *b = t->at + a->next[k];
    const int j = a->back[k] & 7, row = a->back[k] & 8 ? WILD : a->s[k] > 5 ? 5 : a->s[k];
    const __m128i one = _mm_set1_epi8(1), over = _mm_srl_epi16(masks_in(a), _mm_cvtsi32_si128(k)), under = _mm_srl_epi16(masks_in(b), _mm_cvtsi32_si128(j));
    m->left = _mm512_broadcast_i32x4(_mm_add_epi8(codes_in(a), _mm_and_si128(over, one)));
    m->right = _mm512_broadcast_i32x4(_mm_add_epi8(codes_in(b), _mm_and_si128(under, one)));
    m->rows = rows;
    m->mine = kept_in(a) & ~(0xfu << 4 * k);
    m->theirs = kept_in(b) & ~(0xfu << 4 * j);
    const uint32_t here = (uint32_t)_mm_movemask_epi8(_mm_slli_epi16(over, 7)) & m->mine;
    m->cross = here & plain(_mm512_cmpgt_epi32_mask(rows, _mm512_set1_epi32(y))) & to_nibbles(more_fours(_mm_load_si128((const __m128i *)a->next), _mm_set1_epi32(y)));
    const uint32_t beyond = (uint32_t)_mm_movemask_epi8(_mm_slli_epi16(under, 7)) & m->theirs;
    m->many = t->others[here & 255] | (uint32_t)t->others[here >> 8] << 8;
    m->those = t->others[beyond & 255] | (uint32_t)t->others[beyond >> 8] << 8;
    m->ring = t->ring[y * 4 + k];
    if (__builtin_expect(t->crowds, 0)) {
        m->many |= near_a_crowd(t, a);
        m->those |= near_a_crowd(t, b);
    }
    m->ends = b->next;
    m->j = j;
    for (int i = 0; i < 2; i++) { m->apart[i] = _mm512_load_si512(t->apart[row] + 64 * i); m->beside[i] = _mm512_load_si512(t->beside[row] + 64 * i); }
}

static inline void quarter_told(const Middle *m, int c, Quarter *out) {
    const uint32_t same = same_words(m->rows, _mm512_set1_epi32(m->ends[c]));
    const uint64_t lane = m->mine & ~to_nibbles(in_nibbles(same)), kept = lane * _pdep_u64(m->theirs >> 4 * c & 15, IN_ALL);
    const uint64_t beside = (m->many | to_nibbles(m->ring >> 4 * c & 15)) * IN_ALL | _pdep_u64(m->those >> 4 * c & 15, IN_ALL) * 0xffffull;
    const __m512i pick = _mm512_add_epi8(_mm512_set1_epi8((char)(4 * c)), _mm512_set_epi64(0x0303030303030303, 0x0303030303030303, 0x0202020202020202, 0x0202020202020202, 0x0101010101010101, 0x0101010101010101, 0, 0));
    const __m512i code = _mm512_add_epi8(m->left, _mm512_shuffle_epi8(m->right, pick));
    out->lane = _mm512_maskz_mov_epi8(kept, _mm512_mask_mov_epi8(_mm512_permutex2var_epi8(m->apart[0], code, m->apart[1]), beside, _mm512_permutex2var_epi8(m->beside[0], code, m->beside[1])));
    out->sums = _mm512_sad_epu8(out->lane, _mm512_setzero_si512());
    out->cross = m->cross & same;
}

static inline __m128i weights_told(const Late *t, spot y, int k, __m512i rows) {
    Middle m;
    Quarter q;
    uint32_t held[4] __attribute__((aligned(16))) = {0};
    if (__builtin_expect(by_a_crowd(t->at + y) | by_a_crowd(t->at + t->at[y].next[k]), 0)) return _mm_cvtsi32_si128((int)crowded_weight(t, y, k));
    middle_told(t, y, k, rows, &m);
    for (int c = 0; c < 4; c++) if (c != m.j) {
        quarter_told(&m, c, &q);
        held[c] = 2 * (uint32_t)_mm512_reduce_add_epi64(q.sums);
        if (!q.cross) continue;
        const __m512i beyond_rows = rows_in(t, t->at + t->at[y].next[k]);
        for (uint32_t cross = q.cross; cross; cross &= cross - 1) held[c] += 2 * (uint32_t)cross_held(t, t->at + y, k, __builtin_ctz(cross), rows, beyond_rows);
    }
    return _mm_load_si128((const __m128i *)held);
}

static inline __m512i summed(__m512i held) {
    const __m512i none = _mm512_setzero_si512();
    held = _mm512_add_epi32(held, _mm512_alignr_epi32(held, none, 15));
    held = _mm512_add_epi32(held, _mm512_alignr_epi32(held, none, 14));
    held = _mm512_add_epi32(held, _mm512_alignr_epi32(held, none, 12));
    return _mm512_add_epi32(held, _mm512_alignr_epi32(held, none, 8));
}

static inline void weights_set(Late *t, spot y, __m512i now) {
    const __m512i sums = summed(now);
    const int64_t more = (int64_t)(uint32_t)_mm_extract_epi32(_mm512_extracti32x4_epi32(sums, 3), 3) - t->sums[16 * y + 15];
    _mm512_store_si512(t->sums + 16 * y, sums);
    if (!more) return;
    const __m512i by = _mm512_set1_epi64(more);
    for (int l = 1, at = y; l < t->levels; l++, at /= FAN) {
        const uint32_t after = 0xffffu << (at & 15);
        uint64_t *held = t->upper[l] + (at & ~15);
        _mm512_store_si512(held, _mm512_mask_add_epi64(_mm512_load_si512(held), (__mmask8)after, _mm512_load_si512(held), by));
        _mm512_store_si512(held + 8, _mm512_mask_add_epi64(_mm512_load_si512(held + 8), (__mmask8)(after >> 8), _mm512_load_si512(held + 8), by));
    }
    t->whole += (uint64_t)more;
}

static inline int is_owner(const Late *t, spot y, spot x) { return x < t->w->n && (x > y || (t->crowds && is_crowded(t->w, x))); }

static __m512i node_weights(const Late *t, spot y) {
    const Seen *a = t->at + y;
    uint32_t held[16] __attribute__((aligned(64))) = {0};
    const __m512i rows = rows_in(t, a);
    for (int k = 0; k < 4; k++) if (is_owner(t, y, a->next[k])) _mm_store_si128((__m128i *)(held + 4 * k), weights_told(t, y, k, rows));
    return _mm512_load_si512(held);
}

static void middle_set(Late *t, spot y, int k) {
    const __m512i sums = _mm512_load_si512(t->sums + 16 * y), was = _mm512_sub_epi32(sums, _mm512_alignr_epi32(sums, _mm512_setzero_si512(), 15));
    weights_set(t, y, _mm512_mask_broadcast_i32x4(was, (__mmask16)(15 << 4 * k), weights_told(t, y, k, rows_in(t, t->at + y))));
}

static inline int once(Late *t, spot x) { if (t->stamp[x] == t->turn) return 0; t->stamp[x] = t->turn; return 1; }

typedef struct { int at[BALL], count, over; } Marks;

static inline void hexagon(Late *t, Marks *f, const spot *p, int sign, int alone) {
    int ahead[6], behind[6];
    for (int i = 0; i < 6; i++) {
        ahead[i] = __builtin_ctz(slot_in(t, p[i], p[i < 5 ? i + 1 : 0]) | 8);
        behind[i] = __builtin_ctz(slot_in(t, p[i], p[i ? i - 1 : 5]) | 8);
    }
    for (int i = 0; i < (alone ? 1 : 6); i++) {
        const int o = i < 5 ? i + 1 : 0, low = p[i] < p[o];
        const int middle = low ? p[i] * 4 + ahead[i] : p[o] * 4 + behind[o], slot = low ? 4 * ahead[o] + behind[i] : 4 * behind[i] + ahead[o];
        t->rings[16 * middle + slot] = (uint8_t)(t->rings[16 * middle + slot] + sign);
        if (!f || t->marked[middle] == t->turn) continue;
        t->marked[middle] = t->turn;
        if (f->count < BALL) f->at[f->count++] = middle;
        else f->over = 1;
    }
}

static inline int open_inside(const Late *t, spot a, spot b, spot c, spot d, spot e, spot g) {
    return !((same_fours(next_in(t, a), _mm_set1_epi32(d)) | same_fours(next_in(t, b), _mm_set1_epi32(e)) | same_fours(next_in(t, c), _mm_set1_epi32(g))) != 0 || a == d || b == e || c == g || a == c || b == d || c == e || d == g || e == a || g == b);
}

static void rings_through(Late *t, Marks *f, spot u, spot v, int sign, int alone) {
    const spot n = t->w->n;
    const Seen *mine = t->at + u, *theirs = t->at + v;
    const __m512i rows = rows_in(t, mine);
    const uint32_t kept = plain(_mm512_cmplt_epu32_mask(rows, _mm512_set1_epi32(n)) & _mm512_cmpneq_epi32_mask(rows, _mm512_set1_epi32(u))) & ~to_nibbles(slot_in(t, u, v));
    for (int h = 0; h < 4; h++) {
        const spot q = theirs->next[h];
        if (q == u || q >= n) continue;
        for (int o = 0; o < 4; o++) {
            const spot s = t->at[q].next[o];
            if (s == v || s >= n) continue;
            for (uint32_t hit = hits_in(rows, _mm512_broadcast_i32x4(next_in(t, s))) & kept; hit; hit &= hit - 1) {
                const int at = __builtin_ctz(hit);
                const spot p = mine->next[at >> 2], r = t->at[p].next[at & 3];
                if (!is_crowded(t->w, r) && open_inside(t, u, v, q, s, r, p)) hexagon(t, f, (const spot[6]){u, v, q, s, r, p}, sign, alone);
            }
        }
    }
}

static void rings_across(Late *t, Marks *f, spot u, spot v, int sign) {
    spot one[16], other[16];
    int count = 0;
    const Seen *mine = t->at + u;
    const __m512i rows = rows_in(t, mine);
    for (uint32_t hit = hits_in(rows, _mm512_broadcast_i32x4(next_in(t, v))) & plain(_mm512_cmplt_epu32_mask(rows, _mm512_set1_epi32(t->w->n))); hit; hit &= hit - 1) {
        const int at = __builtin_ctz(hit);
        const spot p = mine->next[at >> 2], q = t->at[p].next[at & 3];
        if (p != v && q != u && !is_crowded(t->w, q)) { one[count] = p; other[count++] = q; }
    }
    for (int i = 0; i < count; i++) for (int h = 0; h < i; h++) if (one[i] != one[h] && other[i] != other[h] && open_inside(t, u, one[i], other[i], v, other[h], one[h])) hexagon(t, f, (const spot[6]){u, one[i], other[i], v, other[h], one[h]}, sign, 0);
}

static inline int in_a_ring(const Late *t, spot x, spot y) {
    const int middle = x < y ? x * 4 + __builtin_ctz(slot_in(t, x, y) | 8) : y * 4 + __builtin_ctz(slot_in(t, y, x) | 8);
    const __m128i held = _mm_load_si128((const __m128i *)(t->rings + 16 * middle));
    return !_mm_testz_si128(held, held);
}

static void link_off(Late *t, Marks *f, spot a, spot b) {
    const uint32_t k = slot_in(t, a, b), j = slot_in(t, b, a);
    const int whole = k && j, across = whole && t->at[a].s[__builtin_ctz(k)] > 1;
    if (whole && in_a_ring(t, a, b)) rings_through(t, f, a, b, -1, 0);
    if (k) t->at[a].next[__builtin_ctz(k)] = t->w->n;
    if (j) t->at[b].next[__builtin_ctz(j)] = t->w->n;
    if (across) rings_across(t, f, a, b, 1);
}

static void link_on(Late *t, Marks *f, spot a, spot b) {
    const int k = is_crowded(t->w, a) ? -1 : __builtin_ctz(slot_in(t, a, t->w->n)), j = is_crowded(t->w, b) ? -1 : __builtin_ctz(slot_in(t, b, t->w->n)), whole = k >= 0 && j >= 0;
    if (whole) rings_across(t, f, a, b, -1);
    if (k >= 0) t->at[a].next[k] = b;
    if (j >= 0) t->at[b].next[j] = a;
    if (whole) rings_through(t, f, a, b, 1, 0);
}

static inline uint16_t ring_in(const Late *t, int middle) {
    const __m128i held = _mm_load_si128((const __m128i *)(t->rings + 16 * middle));
    return (uint16_t)_mm_test_epi8_mask(held, held);
}

static int slots_from(const Late *t, spot z, const int32_t *was, uint8_t *from) {
    const __m128i before = _mm_loadu_si128((const __m128i *)was);
    for (int k = 0; k < 4; k++) from[k] = (uint8_t)(__builtin_ctz(same_fours(before, _mm_set1_epi32(t->at[z].next[k])) | 8) & 3);
    return four_at(from) != 0x03020100;
}

static void own_moved(Late *t, spot z, const uint8_t *from) {
    uint8_t held[64] __attribute__((aligned(64))), own[16] __attribute__((aligned(16)));
    memcpy(held, t->rings + 64 * z, 64);
    for (int i = 0; i < 16; i++) own[i] = (uint8_t)((i & 12) + from[i & 3]);
    for (int k = 0; k < 4; k++) _mm_store_si128((__m128i *)(t->rings + 64 * z + 16 * k), _mm_shuffle_epi8(_mm_load_si128((const __m128i *)(held + 16 * from[k])), _mm_load_si128((const __m128i *)own)));
}

static void others_moved(Late *t, spot z, const uint8_t *from) {
    const Seen *a = t->at + z;
    const __m128i fours = _mm_setr_epi32(0x03020100 + 0x04040404 * from[0], 0x03020100 + 0x04040404 * from[1], 0x03020100 + 0x04040404 * from[2], 0x03020100 + 0x04040404 * from[3]);
    for (int k = 0; k < 4; k++) if (a->next[k] < z && !is_crowded(t->w, a->next[k])) {
        __m128i *there = (__m128i *)(t->rings + 64 * a->next[k] + 16 * (a->back[k] & 7));
        _mm_store_si128(there, _mm_shuffle_epi8(_mm_load_si128(there), fours));
        t->ring[a->next[k] * 4 + (a->back[k] & 7)] = ring_in(t, a->next[k] * 4 + (a->back[k] & 7));
    }
}

static int fits(const World *w) { return w->start[-LOWEST] == 0 && (w->cold || w->beta >= LEAST_BETA); }

static int crowded_pair(const World *w) {
    for (int d = 5; d <= w->highest; d++) for (int i = 0; i < w->with_links[d]; i++) {
        const spot z = marked_at(w->with + d, i);
        for (int k = 0; k < w->at[z].many; k++) if (is_crowded(w, next_to(w, z, k))) return 1;
    }
    return 0;
}

static int64_t crowds_in(const World *w) {
    int64_t many = 0;
    for (int d = 5; d <= MOST_LINKS; d++) many += w->with_links[d];
    return many;
}

static SELDOM void known_afresh(Late *t) {
    const spot n = t->w->n;
    t->crowds = t->w->highest > 4;
    for (spot x = 0; x < n; x++) tail_told(t, x);
    for (int i = 0; i < 4; i++) t->at[n].next[i] = -1;
    for (spot x = 0; x < n; x++) side_told(t, x);
    memset(t->rings, 0, 64 * (size_t)n);
    for (spot x = 0; x < n; x++) for (int k = 0; k < 4; k++) if (t->at[x].next[k] > x && t->at[x].next[k] < n) rings_through(t, 0, x, t->at[x].next[k], 1, 1);
    for (int at = 0; at < 4 * n; at++) t->ring[at] = ring_in(t, at);
    for (int l = 1; l < t->levels; l++) memset(t->upper[l], 0, sizeof(uint64_t) * (size_t)(t->size[l] + FAN - 1) / FAN * FAN);
    memset(t->sums, 0, 64 * (size_t)n);
    t->whole = 0;
    for (spot x = 0; x < n; x++) weights_set(t, x, node_weights(t, x));
    t->known = 1;
}

static inline void ball_grown(Late *t, spot x, spot *ball, int *count, spot *changed, int *news) {
    const World *w = t->w;
    for (int k = 0; k < w->at[x].many; k++) {
        const spot y = next_to(w, x, k);
        if (!once(t, y)) continue;
        ball[(*count)++] = y;
        if (tail_told(t, y)) changed[(*news)++] = y;
    }
}

static void known_after(Late *t, const Move *v) {
    const World *w = t->w;
    const spot n = w->n;
    spot ball[BALL], changed[BALL], near[BALL];
    int count = 0, news = 0, many = 0;
    Marks marks = {.count = 0, .over = 0};
    const int ends = v->kind == SWAPPED ? 4 : 2, before = v->kind == ADDED ? -1 : v->kind == DELETED ? 1 : 0;
    const spot from[4] = {v->a, v->b, v->c, v->d};
    int32_t was[4][4];
    uint8_t slots[4][4];
    int moved[4];
    if (before) for (int i = 0; i < 2; i++) if (w->at[from[i]].many > 4 || w->at[from[i]].many + before > 4) { t->known = 0; return; }
    if (t->crowds && v->kind == SWAPPED && ((is_crowded(w, v->a) && is_crowded(w, v->c)) || (is_crowded(w, v->b) && is_crowded(w, v->d)))) { t->known = 0; return; }
    t->turn++;
    if (v->kind == SWAPPED) {
        link_off(t, &marks, v->a, v->b);
        link_off(t, &marks, v->c, v->d);
        link_on(t, &marks, v->a, v->c);
        link_on(t, &marks, v->b, v->d);
    } else if (v->kind == DELETED) link_off(t, &marks, v->a, v->b);
    else link_on(t, &marks, v->a, v->b);
    for (int i = 0; i < ends; i++) memcpy(was[i], t->at[from[i]].next, 16);
    for (int i = 0; i < ends; i++) if (once(t, from[i])) { tail_told(t, from[i]); ball[count++] = changed[news++] = from[i]; }
    for (int i = 0; i < ends; i++) if ((moved[i] = !is_crowded(w, from[i]) && slots_from(t, from[i], was[i], slots[i]))) own_moved(t, from[i], slots[i]);
    for (int at = 0; at < ends; at++) ball_grown(t, ball[at], ball, &count, changed, &news);
    for (int i = 0; i < ends; i++) if (moved[i]) others_moved(t, from[i], slots[i]);
    const int first = count;
    for (int at = ends; at < first; at++) ball_grown(t, ball[at], ball, &count, changed, &news);
    t->turn++;
    for (int i = 0; i < first; i++) {
        near[many++] = ball[i];
        t->stamp[ball[i]] = t->turn;
    }
    for (int i = 0; i < first; i++) if (side_told(t, ball[i]) >> 16) for (int k = 0; k < 4; k++) { const spot y = t->at[ball[i]].next[k]; if (y < n && once(t, y)) near[many++] = y; }
    for (int i = first; i < many; i++) side_told(t, near[i]);
    for (int i = ends; i < news; i++) for (int k = -1; k < 4; k++) {
        const spot y = k < 0 ? changed[i] : t->at[changed[i]].next[k];
        if (y >= n || t->stamp[y] == t->turn) continue;
        if (side_told(t, y) || k < 0) { t->stamp[y] = t->turn; near[many++] = y; }
    }
    if (t->crowds) for (int i = 0, until = many; i < until + news; i++) {
        const spot x = i < until ? near[i] : changed[i - until];
        for (int k = -1; k < w->at[x].many; k++) {
            const spot z = k < 0 ? x : next_to(w, x, k);
            if (is_crowded(w, z)) for (int h = 0; h < w->at[z].many; h++) if (once(t, next_to(w, z, h))) near[many++] = next_to(w, z, h);
        }
    }
    if (marks.over || many > BALL / 2) { known_afresh(t); return; }
    for (int i = 0; i < ends; i++) for (int k = 0; k < 4; k++) t->ring[from[i] * 4 + k] = ring_in(t, from[i] * 4 + k);
    int again[BALL], agains = 0;
    for (int i = 0; i < marks.count; i++) {
        const int at = marks.at[i];
        const uint16_t now = ring_in(t, at);
        if (now == t->ring[at]) continue;
        t->ring[at] = now;
        if (t->stamp[at / 4] != t->turn && t->stamp[t->at[at / 4].next[at & 3]] != t->turn) again[agains++] = at;
    }
    for (int i = 0; i < many; i++) {
        const spot y = near[i];
        const Seen *a = t->at + y;
        weights_set(t, y, node_weights(t, y));
        for (int k = 0; k < 4; k++) if (a->next[k] < y && t->stamp[a->next[k]] != t->turn && !is_crowded(w, a->next[k])) middle_set(t, a->next[k], a->back[k] & 7);
    }
    for (int i = 0; i < agains; i++) middle_set(t, again[i] / 4, again[i] & 3);
}

static inline int leaf_at(const Late *t, uint64_t *pick) {
    int at = 0;
    for (int l = t->levels - 1; l > 0; l--) {
        const uint64_t *held = t->upper[l] + at;
        const __m512i sought = _mm512_set1_epi64((long long)*pick);
        const int here = __builtin_ctz(plain(_mm512_cmpgt_epu64_mask(_mm512_load_si512(held), sought)) | plain(_mm512_cmpgt_epu64_mask(_mm512_load_si512(held + 8), sought)) << 8 | 1u << 15);
        *pick -= here ? held[here - 1] : 0;
        at = (at + here) * FAN;
    }
    const uint32_t *held = t->sums + at;
    const int here = __builtin_ctz(plain(_mm512_cmpgt_epu32_mask(_mm512_load_si512(held), _mm512_set1_epi32((int)*pick))) | 1u << 15);
    *pick -= here ? held[here - 1] : 0;
    return at + here;
}

static inline __m512i eights_summed(__m512i sums) {
    const __m512i none = _mm512_setzero_si512();
    sums = _mm512_add_epi64(sums, _mm512_alignr_epi64(sums, none, 7));
    sums = _mm512_add_epi64(sums, _mm512_alignr_epi64(sums, none, 6));
    return _mm512_add_epi64(sums, _mm512_alignr_epi64(sums, none, 4));
}

static inline int byte_at(__m512i lane, __m512i sums, const uint64_t *before, uint32_t pick, int *value) {
    const int eight = __builtin_ctz(plain(_mm512_cmpgt_epu64_mask(sums, _mm512_set1_epi64(pick))) | 1u << 7);
    uint64_t in[8] __attribute__((aligned(64)));
    _mm512_store_si512(in, lane);
    const uint64_t held = in[eight], parts = held * 0x0101010101010101ull, from = pick - before[eight];
    int at;
    if (__builtin_expect((held & 0x8080808080808080ull) == 0 && parts >> 56 < 128 && (uint32_t)(before[eight + 1] - before[eight]) < 128, 1)) at = __builtin_ctzll((((parts | 0x8080808080808080ull) - (from + 1) * 0x0101010101010101ull) & 0x8080808080808080ull) | 1ull << 63) >> 3;
    else { uint64_t sum = 0; for (at = 0; at < 7 && (sum += held >> 8 * at & 255) <= from; at++); }
    *value = (int)(held >> 8 * at & 255);
    return 8 * eight + at;
}

static inline void picked(const Late *t, int leaf, uint32_t pick, Pick *f) {
    const spot y = leaf >> 4;
    const int k = leaf >> 2 & 3, c = leaf & 3;
    const Seen *Y = t->at + y, *X = t->at + Y->next[k];
    Middle m;
    Quarter q;
    if (__builtin_expect(by_a_crowd(Y) | by_a_crowd(X), 0)) { picked_by_a_crowd(t, y, k, pick, f); return; }
    middle_told(t, y, k, rows_in(t, Y), &m);
    quarter_told(&m, c, &q);
    uint64_t before[9] = {0};
    const __m512i sums = eights_summed(q.sums);
    _mm512_storeu_si512(before + 1, sums);
    f->crossed = pick >= 2 * before[8];
    if (__builtin_expect(f->crossed, 0)) {
        uint32_t rest = (pick - 2 * (uint32_t)before[8]) / 2, cross = q.cross;
        const __m512i rows = rows_in(t, Y), beyond_rows = rows_in(t, X);
        for (; f->value = cross_held(t, Y, k, __builtin_ctz(cross), rows, beyond_rows), rest >= (uint32_t)f->value && (cross & (cross - 1)); cross &= cross - 1) rest -= (uint32_t)f->value;
        const int l = __builtin_ctz(cross);
        f->a = y;
        f->k = k;
        f->d = Y->next[l >> 2];
        f->c = X->next[c];
        f->l = t->at[f->d].back[l & 3] & 7;
    } else {
        const int byte = byte_at(q.lane, sums, before, pick >> 1, &f->value), l = byte & 15;
        f->a = Y->next[l >> 2];
        f->k = l & 3;
        f->c = X->next[c];
        f->l = byte >> 4;
        f->d = t->at[f->c].next[f->l];
    }
    f->b = t->at[f->a].next[f->k];
    f->j = t->at[f->a].back[f->k] & 7;
    f->o = t->at[f->c].back[f->l] & 7;
}

static inline int side_least(const Late *t, const Seen *a, int k, const Seen *c, int l, uint32_t near_d, uint32_t near_b) {
    const uint64_t hits = hits_from(t, a, k, c, l);
    const uint32_t any = (uint32_t)((hits | hits >> 16 | hits >> 32 | hits >> 48) & 0xffff);
    const int found = __builtin_popcountll(hits);
    const __m128i bits = _mm_setr_epi8(0, 1, 1, 2, 1, 2, 2, 3, 1, 2, 2, 3, 2, 3, 3, 4);
    const uint64_t shared = (uint64_t)within_mask(a, k) | (uint64_t)within_mask(c, l) << 16;
    const __m128i ones = _mm_shuffle_epi8(bits, _mm_cvtsi64_si128((long long)_pdep_u64(shared, 0x0f0f0f0f0f0f0f0full)));
    const __m128i rowed = _mm_shuffle_epi8(bits, _mm_cvtsi32_si128((int)_pdep_u32(any, 0x0f0f0f0f)));
    const __m128i mouthed = _mm_cvtsi32_si128((int)((uint32_t)__builtin_popcountll(hits & 0xffff) | (uint32_t)__builtin_popcountll(hits & 0xffff0000ull) << 8 | (uint32_t)__builtin_popcountll(hits & 0xffff00000000ull) << 16 | (uint32_t)__builtin_popcountll(hits >> 48) << 24));
    const __m128i counts = _mm_unpacklo_epi32(rowed, mouthed);
    const __m128i squares = _mm_unpacklo_epi32(_mm_cvtsi32_si128(four_at(a->s)), _mm_cvtsi32_si128(four_at(c->s)));
    const __m128i by = _mm_cvtsi64_si128((long long)(_pdep_u64(near_d, 0x01010101ull) | _pdep_u64(near_b, 0x01010101ull) << 32));
    const __m128i worth = _mm_add_epi8(_mm_sub_epi8(_mm_add_epi8(ones, by), squares), _mm_add_epi8(_mm_set1_epi8(-1), _mm_cvtsi64_si128(0x0000000006060606ll)));
    const __m128i mids = _mm_maskz_mov_epi8((__mmask16)any, fours_of(t, a, offsetof(Seen, mid)));
    const __m128i one = _mm_set1_epi16(1);
    const __m128i gains = _mm_madd_epi16(_mm_maddubs_epi16(counts, worth), one), pairs = _mm_madd_epi16(_mm_maddubs_epi16(counts, counts), one), held = _mm_madd_epi16(_mm_maddubs_epi16(_mm_set1_epi8(1), mids), one);
    const int gain = _mm_extract_epi32(gains, 0) + _mm_extract_epi32(gains, 1) - _mm_cvtsi128_si32(_mm_hadd_epi32(_mm_hadd_epi32(held, held), held));
    const int twice = _mm_extract_epi32(pairs, 0) + _mm_extract_epi32(pairs, 1) + found * (found - 3);
    return twice / 2 - gain;
}

static inline int least_of(const Late *t, const Pick *f) {
    const Seen *A = t->at + f->a, *B = t->at + f->b, *C = t->at + f->c, *D = t->at + f->d;
    if (__builtin_expect(is_wild(A) | is_wild(B) | is_wild(C) | is_wild(D), 0)) return UNTOLD;
    if (__builtin_expect(slot_in(t, f->a, f->d) && slot_in(t, f->b, f->c), 0)) return UNTOLD;
    const uint32_t ad = table_of(A, D), bc = table_of(B, C);
    return A->price[f->k] + C->price[f->l] + side_least(t, A, f->k, C, f->l, in_nibbles(ad), over_rows(bc)) + side_least(t, B, f->j, D, f->o, in_nibbles(bc), over_rows(ad));
}

static inline int banned(const Late *t, const Pick *f) {
    const __m128i a = _mm_set1_epi32(f->a), b = _mm_set1_epi32(f->b);
    return (f->a == f->c) | (f->a == f->d) | (f->b == f->c) | (f->b == f->d) | ((same_fours(next_in(t, f->c), a) | same_fours(next_in(t, f->d), b)) != 0);
}

static inline uint32_t held_by(const Late *t, spot a, int k, int i, int q, spot c, int l, int h, int with) {
    const World *w = t->w;
    const spot y = next_to(w, a, i), x = next_to(w, c, h);
    const Seen *Y = t->at + y, *X = t->at + x;
    if (__builtin_expect(by_a_crowd(Y) | by_a_crowd(X), 0)) return table_by_a_crowd(t, y, q)[half_code(w, y, x, a, k, w->at[a].s[i]) + half_code(w, x, y, c, l, w->at[c].s[h])];
    const int at_y = back_of(w, a, i), at_x = back_of(w, c, h), back = back_of(w, y, q), one = 4 * at_y + k, other = 4 * at_x + l;
    const uint32_t ring = y < x ? t->ring[y * 4 + q] >> (4 * at_x + at_y) & 1 : t->ring[x * 4 + back] >> (4 * at_y + at_x) & 1;
    const int code = Y->code[one] + (Y->mask[one] >> q & 1) + X->code[other] + (X->mask[other] >> back & 1), wild = Y->back[q] >> 3 & 1, s = Y->s[q];
    return (with || ring ? t->beside : t->apart)[wild ? WILD : s > 5 ? 5 : s][code];
}

static double held_on(const Late *t, spot a, int k, spot c, int l) {
    const uint64_t hits = hits_from(t, t->at + a, k, t->at + c, l);
    uint32_t rowed = 0, twice = 0, held = 0;
    for (int h = 0; h < 4; h++) { const uint32_t in = in_nibbles((uint32_t)(hits >> 16 * h) & 0xffff); twice |= rowed & in; rowed |= in; }
    for (uint64_t rest = hits; rest; rest &= rest - 1) {
        const int bit = __builtin_ctzll(rest), h = bit >> 4, i = bit >> 2 & 3, q = bit & 3;
        const uint32_t here = (uint32_t)(hits >> 16 * h) & 0xffff;
        held += held_by(t, a, k, i, q, c, l, h, (here & (here - 1)) != 0 || (twice >> i & 1));
    }
    return held;
}

typedef struct { int at[64][3], count; } Walks;

static void walks_told(const World *w, spot a, int k, spot c, int l, Walks *f) {
    f->count = 0;
    for (int i = 0; i < w->at[a].many; i++) if (i != k) for (int h = 0; h < w->at[c].many; h++) if (h != l) {
        const int q = slot_of(w, next_to(w, a, i), next_to(w, c, h));
        if (q >= 0) { f->at[f->count][0] = i; f->at[f->count][1] = q; f->at[f->count++][2] = h; }
    }
}

static SELDOM double held_by_a_crowd(const Late *t, spot a, int k, spot c, int l) {
    Walks f;
    uint32_t held = 0;
    walks_told(t->w, a, k, c, l, &f);
    for (int p = 0; p < f.count; p++) {
        int with = by_a_crowd(t->at + a) || by_a_crowd(t->at + c);
        for (int o = 0; o < f.count; o++) with |= o != p && (f.at[o][0] == f.at[p][0] || f.at[o][2] == f.at[p][2]);
        held += held_by(t, a, k, f.at[p][0], f.at[p][1], c, l, f.at[p][2], with);
    }
    return held;
}

static int least_by_a_crowd(const World *w, spot a, int k, spot c, int l) {
    Walks f;
    walks_told(w, a, k, c, l, &f);
    int least = two(f.count);
    const spot b = next_to(w, a, k), d = next_to(w, c, l);
    for (int p = 0; p < f.count; p++) {
        const spot y = next_to(w, a, f.at[p][0]), x = next_to(w, y, f.at[p][1]);
        const int wild = shared_by(w, y, x) + shared_by(w, a, y) + shared_by(w, c, x) > 0;
        least -= wild ? 20 : 6 - (w->at[a].s[f.at[p][0]] - shared_by(w, b, y) + 1) - (w->at[y].s[f.at[p][1]] - linked(w, b, x) - linked(w, d, y)) - (w->at[c].s[f.at[p][2]] - shared_by(w, d, x) + 1);
    }
    return least;
}

static SELDOM int least_near_a_crowd(const Late *t, const Pick *f) {
    const World *w = t->w;
    if (linked(w, f->a, f->d) && linked(w, f->b, f->c)) return UNTOLD;
    return w->at[f->a].price[f->k] + w->at[f->c].price[f->l] + least_by_a_crowd(w, f->a, f->k, f->c, f->l) + least_by_a_crowd(w, f->b, f->j, f->d, f->o);
}

static double through(Late *t, Move *v, const Pick *f, double u, int keep, int *least_told) {
    World *w = t->w;
    v->a = f->a;
    v->k = f->k;
    v->c = f->c;
    v->l = f->l;
    given(w, v);
    if (barred(w, v)) return 0;
    const Seen *A = t->at + f->a, *B = t->at + f->b, *C = t->at + f->c, *D = t->at + f->d;
    const double alone = weight_of(w, node(w, v->a)->price[v->k] + node(w, v->c)->price[v->l]);
    if (alone >= 1) return 0;
    const int crowded = by_a_crowd(A) | by_a_crowd(B) | by_a_crowd(C) | by_a_crowd(D), crossing = linked(w, f->a, f->d) && linked(w, f->b, f->c);
    const double held = crowded ? held_by_a_crowd(t, f->a, f->k, f->c, f->l) + held_by_a_crowd(t, f->b, f->j, f->d, f->o) : held_on(t, f->a, f->k, f->c, f->l) + held_on(t, f->b, f->j, f->d, f->o);
    const double rate = held / ONES + (crossing ? cross_rate(t, f) : 0);
    const int least = crowded ? least_near_a_crowd(t, f) : least_of(t, f);
    if (least_told) *least_told = least;
    if (weight_of(w, least) - alone <= u * rate) return 0;
    return exchange_made(w, v, alone, rate, u, keep, BESIDE);
}

static SELDOM int hopeless_near_a_crowd(const Late *t, const Pick *f, double u) {
    if (!(by_a_crowd(t->at + f->a) | by_a_crowd(t->at + f->b) | by_a_crowd(t->at + f->c) | by_a_crowd(t->at + f->d))) return 0;
    const int least = least_near_a_crowd(t, f);
    return least != UNTOLD && weight_of(t->w, least) - weight_of(t->w, node(t->w, f->a)->price[f->k] + node(t->w, f->c)->price[f->l]) <= u * f->value * (1.0 / ONES);
}

static inline int hopeless(const Late *t, const Pick *f, double u) {
    const int least = least_of(t, f);
    if (__builtin_expect(least == UNTOLD, 0)) return hopeless_near_a_crowd(t, f, u);
    const int sum = t->at[f->a].price[f->k] + t->at[f->c].price[f->l];
    return banned(t, f) | (weight_of(t->w, least) - weight_of(t->w, sum) <= u * f->value * (1.0 / ONES));
}

static __thread Late *open_late;
static __thread int said_late;

int gsd_draws_late(void) { return said_late; }

static void late_closed(Late *t) {
    if (!t) return;
    for (int l = 0; l < t->levels; l++) free(t->upper[l]);
    free(t->sums);
    free(t->ring);
    free(t->rings);
    free(t->hubs);
    free(t->marked);
    free(t->at);
    free(t->stamp);
    free(t);
}

static Late *late_opened(World *w) {
    Late *t = cleared(sizeof *t);
    t->w = w;
    t->at = cleared(((size_t)w->n + 1) * sizeof(Seen));
    t->hubs = cleared(HUBS * sizeof(Hub));
    t->rings = cleared(((size_t)w->n + 1) * 64);
    t->stamp = cleared(((size_t)w->n + 1) * 4);
    t->marked = cleared(((size_t)w->n + 1) * 16);
    t->ring = cleared(((size_t)w->n + 1) * 8);
    for (int size = 16 * w->n; ; size = (size + FAN - 1) / FAN) {
        const int l = t->levels++;
        t->size[l] = size;
        if (l == 0) t->sums = cleared(sizeof(uint32_t) * ((size_t)size + FAN));
        else t->upper[l] = cleared(sizeof(uint64_t) * ((size_t)size + FAN));
        if (size <= FAN) break;
    }
    tables_told(t);
    return t;
}

void gsd_draws_let_go(void) {
    late_closed(open_late);
    open_late = 0;
    gsd_draws_let_go_before();
}

static int holds(const World *w) { return fits(w) && !w->singly && (w->highest <= 4 || !crowded_pair(w)); }

static void late_ways(Late *t) {
    World *w = t->w;
    t->late = 1;
    t->idle = 0;
    w->close = 0;
    if (!t->known) known_afresh(t);
    t->way_near = w->share_swap * (double)t->whole / (2.0 * ONES);
    w->way[BY_PATHS] = w->way[BY_SQUARES] = w->way[BY_CROWDS] = 0;
    w->total = 0;
    for (int i = 0; i < SINGLE_TRIES; i++) w->total += w->way[i];
}

static void ways_told(Late *t) {
    World *w = t->w;
    bounds(w);
    if (w->full) { t->known = t->late = 0; return; }
    if (w->start[3 - LOWEST] + 2 * crowds_in(w) <= w->m / QUIET_FROM && holds(w)) { late_ways(t); return; }
    t->late = 0;
    if (!fits(w) || t->idle++ > KEPT_FOR) t->known = 0;
}

static int known_same(const Late *t) {
    Late *f = late_opened(t->w);
    known_afresh(f);
    int same = f->whole == t->whole && !memcmp(f->sums, t->sums, sizeof(uint32_t) * 16 * (size_t)t->w->n) && !memcmp(f->at, t->at, sizeof(Seen) * (size_t)t->w->n) && !memcmp(f->rings, t->rings, 64 * (size_t)t->w->n) && !memcmp(f->ring, t->ring, sizeof(uint16_t) * 4 * (size_t)t->w->n);
    for (int l = 1; same && l < t->levels; l++) same = !memcmp(f->upper[l], t->upper[l], sizeof(uint64_t) * (size_t)t->size[l]);
    late_closed(f);
    return same;
}

static int drawn_late(Late *t, Draws *d, Move *v, double *at, double target, const char *stop_file, double total, double near, double slower, int *way) {
    World *w = t->w;
    const double each = near > 0 ? total / near * (double)t->whole : 0;
    const int64_t patience = 1000 * (int64_t)w->m + 5 * (int64_t)w->m * w->m + 1000;
    for (int64_t refused = 0;; refused += TOGETHER) {
        if (refused > patience) { *way = BY_LIST; w->tried[BY_LIST]++; return by_list(w, d, v, at, target); }
        if (stop_file && refused % (1 << 20) + TOGETHER >= 1 << 20 && access(stop_file, F_OK) == 0) return ENDED_BY_STOP;
        double wait[TOGETHER] __attribute__((aligned(64)));
        for (int i = 0; i < TOGETHER; i += 8) {
            half_ahead(d, i);
            _mm512_store_pd(wait + i, _mm512_add_pd(_mm512_floor_pd(_mm512_mul_pd(_mm512_load_pd(d->wait + i), _mm512_set1_pd(slower))), _mm512_set1_pd(1)));
        }
        int leaf[TOGETHER];
        uint64_t rest[TOGETHER];
        uint32_t close = 0, look = 0;
        Pick f[TOGETHER];
        if (t->whole) for (int i = 0; i < TOGETHER; i++) {
            rest[i] = (uint64_t)((double)(d->bits[0][i] >> 11) * 0x1p-53 * each);
            const int in = rest[i] < t->whole;
            close |= (uint32_t)in << i;
            rest[i] = in ? rest[i] : 0;
            leaf[i] = leaf_at(t, rest + i);
        }
        for (uint32_t left = close; left; left &= left - 1) {
            const int i = __builtin_ctz(left);
            picked(t, leaf[i], (uint32_t)rest[i], f + i);
            look |= (uint32_t)!hopeless(t, f + i, in_one(d->bits[1][i])) << i;
        }
        double to = *at;
        int found = 0, i = 0;
        for (; i < TOGETHER && !found; i++) {
            if (to + wait[i] > target) return ENDED_AT_TARGET;
            to += wait[i];
            if (close >> i & 1) {
                w->tried[BY_PATHS]++;
                if (!(look >> i & 1)) continue;
                *way = BY_PATHS;
                found = through(t, v, f + i, in_one(d->bits[1][i]), 1, 0) > 0;
            } else {
                double pick = (double)(d->bits[0][i] >> 11) * 0x1p-53 * total;
                pick = pick > near ? pick - near : 0;
                found = candidate(w, v, pick < w->total ? pick : w->total * 0x1.fffffffffffffp-1, d->bits[1][i], way) > 0;
            }
            if (w->full) return ENDED_FOR_ROOM;
        }
        *at = to;
        if (found) return -1;
    }
}

static int drawn_before(World *w, Draws *d, Move *v, double *at, double target, const char *stop_file, double slower, int *way) {
    const double total = w->total;
    const int64_t patience = 1000 * (int64_t)w->m + 5 * (int64_t)w->m * w->m + 1000;
    for (int64_t refused = 0;;) {
        if (refused > patience) { *way = BY_LIST; w->tried[BY_LIST]++; return by_list(w, d, v, at, target); }
        if (stop_file && refused % (1 << 20) + AT_ONCE >= 1 << 20 && access(stop_file, F_OK) == 0) return ENDED_BY_STOP;
        const int filtered = w->close && !w->singly, lanes = filtered ? AT_ONCE : AT_ONCE / 2;
        double wait[AT_ONCE] __attribute__((aligned(64)));
        for (int i = 0; 8 * i < lanes; i++) {
            half_ahead(d, 8 * i);
            _mm512_store_pd(wait + 8 * i, _mm512_add_pd(_mm512_floor_pd(_mm512_mul_pd(_mm512_load_pd(d->wait + 8 * i), _mm512_set1_pd(slower))), _mm512_set1_pd(1)));
        }
        double to = *at;
        int until = 0;
        double after[AT_ONCE];
        while (until < lanes && to + wait[until] <= target) { to += wait[until]; after[until++] = to; }
        Look near;
        near.sure = 0;
        uint32_t look = (filtered ? worth_a_look(w, d, &near) : 0xffff) & ((1u << until) - 1);
        int seen_to = 0, found = 0;
        for (; look && !found && !w->full; look &= look - 1) {
            const int i = __builtin_ctz(look);
            if (!w->singly) w->tried[BY_PATHS] += i - seen_to;
            seen_to = i + 1;
            const double pick = (double)(d->bits[0][i] >> 11) * 0x1p-53 * total;
            int told = 0;
            if (near.sure >> i & 1) {
                const double links = below_one(pick / w->way[BY_PATHS]) * w->links_weighed;
                const int g = (links >= w->group_until[0]) + (links >= w->group_until[1]) + (links >= w->group_until[2]);
                told = quickly(w, &near, i, v, below_one((links - w->group_before[g]) / w->group_links[g]) * (from_link[g] + rate_from(near.other[i])));
                if (told) { *way = BY_PATHS; w->tried[BY_PATHS]++; }
            }
            found = told ? told > 0 : candidate(w, v, pick, d->bits[1][i], way) > 0;
        }
        if (found) { *at = after[seen_to - 1]; return -1; }
        if (w->full) return ENDED_FOR_ROOM;
        if (!w->singly) w->tried[BY_PATHS] += until - seen_to;
        if (until < lanes) return ENDED_AT_TARGET;
        *at = to;
        refused += lanes;
    }
}

int gsd_draws_run(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix, uint64_t key, int check, double target, int64_t most, int most_edges, double seconds, const char *stop_file,
                 int marks, const double *mark, double *seen, int32_t *log_who, double *log_what, int32_t *edges_out, int *m_out, double *at_out, double *energy_out, int64_t *events, double *most_chance, int64_t *kinds, int64_t *ways, int *ended) {
    World *w = world_for(n, m, edges, step, edge, beta, cold, mix);
    if (!open_late || open_late->w != w || !w->given) { late_closed(open_late); open_late = late_opened(w); }
    Late *t = open_late;
    double last = *at_out, energy = 0, began = (double)clock() / CLOCKS_PER_SEC, polled = began;
    int64_t done = 0, watched = 0;
    int next = 0;
    *events = 0;
    *energy_out = 0;
    *most_chance = 0;
    if (!w->full) ways_told(t);
    if (w->full) {
        *ended = ENDED_FOR_ROOM;
        *m_out = m;
        memcpy(edges_out, edges, 8 * (size_t)m);
        gsd_draws_let_go();
        return 0;
    }
    memset(w->tried, 0, sizeof w->tried);
    memset(w->taken, 0, sizeof w->taken);
    while (next < marks && mark[next] < last) next++;
    *ended = -1;
    while (*ended < 0) {
        const double near = t->late ? t->way_near : 0, total = near + w->total, slower = total > 0 && total < 1 ? -1 / log1p(-total) : 0;
        Draws d = {.key = key, .count = (uint64_t)last};
        Move v = {0};
        double to = last;
        int way = 0;
        if (w->m > most_edges) *ended = ENDED_BY_CAP;
        else if (total <= 0) *ended = ENDED_AT_REST;
        else if (done >= most) *ended = ENDED_BY_EVENTS;
        else if ((done & 63) == 0) {
            const double now = (double)clock() / CLOCKS_PER_SEC;
            if (now - began > seconds) *ended = ENDED_BY_SECONDS;
            else if (stop_file && now - polled > POLL) {
                polled = now;
                if (access(stop_file, F_OK) == 0) *ended = ENDED_BY_STOP;
            }
        }
        if (*ended >= 0) break;
        const int why = t->late ? drawn_late(t, &d, &v, &to, target, stop_file, total, near, slower, &way) : drawn_before(w, &d, &v, &to, target, stop_file, slower, &way);
        if (why >= 0) *ended = why;
        const double reached = *ended >= 0 ? INFINITY : to;
        while (next < marks && mark[next] < reached && mark[next] <= target) { seen[2 * next] = *ended >= 0 || v.kind == SWAPPED ? w->m : v.kind == ADDED ? w->m - 1 : w->m + 1; seen[2 * next + 1] = energy; next++; }
        if (*ended >= 0) break;
        w->taken[way]++;
        last = to;
        energy += v.price;
        kinds[v.kind]++;
        if (log_who) {
            const int32_t given[5] = {v.kind, v.a, v.b, v.kind == SWAPPED ? v.c : 0, v.kind == SWAPPED ? v.d : 0};
            memcpy(log_who + 5 * done, given, sizeof given);
            log_what[2 * done] = last;
            log_what[2 * done + 1] = v.price;
        }
        done++;
        if (done % WATCHED == 0) {
            int64_t tried = 0;
            for (int i = 0; i < SINGLE_TRIES; i++) tried += w->tried[i];
            const int64_t since = tried - watched;
            watched = tried;
            const int close = !one_by_one && !t->late && since > (w->close ? CLOSE_TO : CLOSE_FROM) * WATCHED;
            if (close && !w->close) for (spot x = 0; x < w->n; x++) node(w, x)->corners = corners_of(w, x);
            w->close = close;
        }
        if (!w->full && t->known) known_after(t, &v);
        if (!w->full) ways_told(t);
        if (w->full) *ended = ENDED_FOR_ROOM;
        else if (check && (!same_afresh(w) || (t->known && !known_same(t)))) { *ended = ENDED_WRONG; break; }
    }
    said_late = t->late;
    *events = done;
    *at_out = last;
    *energy_out = energy;
    *most_chance = (t->late ? t->way_near : 0) + w->total;
    *m_out = w->m;
    for (int i = 0; i < WAYS; i++) { ways[i] = w->tried[i]; ways[WAYS + i] = w->taken[i]; }
    edges_told(w, edges_out);
    w->given = realloc(w->given, 8 * (size_t)w->m + 8);
    memcpy(w->given, edges_out, 8 * (size_t)w->m);
    w->given_m = w->m;
    if (*ended < 0 || w->full) gsd_draws_let_go();
    return 0;
}

static int64_t the_rest(World *w, int64_t room, int32_t *who, double *what, int64_t count, int *over) {
    const int on = w->highest - 1;
    for (int i = 0; i < w->m; i++) for (int turned = 0; turned < 2; turned++) {
        const int32_t e = w->order[i];
        if (!turned) for (int t = 0; t < on * on; t++) for (int way = 0; way < 4; way++) {
            Move v = {0};
            if (way < 3 && i >= w->start[1 - LOWEST]) continue;
            const int slots[2] = {t % on, t / on};
            const double chance = way < 3 ? by_bare(w, &v, e, way, slots, 0, 0) : by_walk(w, &v, e, slots, 0, 0);
            count = said(count, room, who, what, &v, (way < 3 ? w->each_add : w->walk_rate) * chance);
            if (chance > 1 + 1e-12) *over = 1;
        }
        for (int j = 0; j < i; j++) {
            Move v = {0};
            const int32_t f = w->order[j];
            const int one = class_at(w->at[e >> 3].price[e & 7]), other = class_at(w->at[f >> 3].price[f & 7]);
            const double bound = pair_bound(w, one < other ? one : other, one < other ? other : one);
            if (bound > 0) count = said(count, room, who, what, &v, w->share_swap * bound * by_pair(w, &v, e, f, turned, bound, 0, 0));
        }
    }
    for (spot a = 0; a < w->n; a++) for (spot b = a + 1; b < w->n; b++) {
        const double alone = w->add[turn(w->edge + w->step[w->at[a].many] + w->step[w->at[b].many])];
        Move v = {.a = a, .b = b};
        if (alone > 0) { const double chance = link_told(w, &v, 0, 0, APART); count = said(count, room, who, what, &v, alone * chance); }
    }
    for (int i = 0; i < w->m; i++) {
        const int32_t e = w->order[i];
        const int p = price_of_delete(w, e);
        const Move v = {.a = e >> 3, .b = other_side(w, e) >> 3, .kind = DELETED, .price = p};
        count = said(count, room, who, what, &v, w->gone[turn(p)]);
    }
    return count;
}

int64_t gsd_draws_told(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix, int64_t room, int32_t *who, double *what, double *most_chance) {
    World *w = world_opened(n, m, edges, step, edge, beta, cold, mix);
    if (!w->full) bounds(w);
    said_late = !w->full && holds(w);
    if (!said_late) { world_closed(w); return gsd_draws_told_before(n, m, edges, step, edge, beta, cold, mix, room, who, what, most_chance); }
    Late *t = late_opened(w);
    int over = 0;
    late_ways(t);
    *most_chance = t->way_near + w->total;
    int64_t count = 0;
    for (int leaf = 0; leaf < 16 * n; leaf++) for (uint32_t pick = 0; pick < t->sums[leaf] - (leaf & 15 ? t->sums[leaf - 1] : 0);) {
        Move v = {0};
        Pick f;
        int least = -1000;
        picked(t, leaf, pick, &f);
        const uint32_t many = 2 * (uint32_t)f.value;
        const double chance = through(t, &v, &f, 0, 0, &least);
        if (chance > 1 + 1e-12 || (chance > 0 && v.price < least)) over = 1;
        if (chance > 1e-13 && hopeless(t, &f, chance * (1 - 1e-9))) over = 1;
        count = said(count, room, who, what, &v, w->share_swap * many / (2.0 * ONES) * chance);
        pick += many;
    }
    count = the_rest(w, room, who, what, count, &over);
    late_closed(t);
    world_closed(w);
    return over ? -2 : count;
}
