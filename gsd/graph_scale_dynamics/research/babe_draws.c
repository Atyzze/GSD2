#include <immintrin.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define SLOTS 8
#define LARGE_PAGE (1ul << 21)
#define MOST_LINKS 8
#define LOWEST (-64)
#define CLASSES 160
#define TURNS 256
#define LEAST_TURN (-176)
#define DELETES_END 32
#define SQUARES_MOST 64
#define NOTES 1536
#define LEAST 1e-13
#define POLL 0.25
#define INDUCED (-6)
#define AT_ONCE 16
#define NO_LINK 30000
#define UNSURE (1u << 31)
#define WATCHED 256
#define CLOSE_FROM 14
#define CLOSE_TO 7
#define SUMS 64
#define PATHS 162

enum { ENDED_AT_TARGET, ENDED_BY_EVENTS, ENDED_BY_CAP, ENDED_BY_SECONDS, ENDED_AT_REST, ENDED_BY_STOP, ENDED_FOR_ROOM, ENDED_WRONG = -2 };
enum { APART, BESIDE, ONE_TRY };
enum { ADDED, DELETED, SWAPPED, ADDED_NEAR, DELETED_NEAR, KINDS };
enum { BY_PATHS, FAR_PAIRS, BY_BARE, BY_SQUARES, BY_CROWDS, BY_WALKS, FAR_ADDS, DELETES, SINGLE_TRIES, BY_LIST, WAYS };

typedef int32_t spot;
typedef unsigned __int128 wide;
static inline int two(int x) { return x * (x - 1) / 2; }
typedef struct { int32_t to[SLOTS]; int16_t price[SLOTS]; uint8_t s[SLOTS]; uint8_t many, fresh, ring; uint32_t corners; } __attribute__((aligned(64))) Node;
typedef struct { int32_t e; int s; } Note;
typedef struct { int32_t e; int price; } Item;
typedef struct { int32_t on[3]; uint8_t i, h; } Square;
typedef struct { uint64_t *bits; int32_t *block, *large; int count; } Marked;
typedef struct { spot a, b, c, d; int k, j, l, o, price, kind; } Move;
typedef struct { int s[2], notes[3]; } Was;

typedef struct {
    int n, m, full, cold, last_swap, highest, bounded_for;
    Node *at;
    int32_t *order, *pos;
    int start[CLASSES + 1];
    double beta, mix[3], step_given[SLOTS + 1], edge_given;
    int step[SLOTS + 1], edge;
    double lost[TURNS], swap[TURNS], add[TURNS], gone[TURNS], given_to[SUMS][SLOTS], share_swap, each_add, each_delete, walk_rate;
    int64_t with_links[SLOTS + 1], deletes[TURNS];
    spot turned[2];
    Marked with[SLOTS + 1];
    Note note[NOTES];
    int notes;
    double way[WAYS], total, group_until[4], group_before[4], group_links[4], links_weighed;
    int group_first[4], group_count[4], close, singly, lowest, deletes_changed;
    float most_given[SUMS * SLOTS] __attribute__((aligned(64)));
    int32_t *given;
    int given_m;
    int64_t tried[WAYS], taken[WAYS];
} World;

static const double from_link[4] = {0.75, 7.0 / 12, 5.0 / 12, 0.25};
static const int group_from[5] = {0, 3 - LOWEST, 4 - LOWEST, 6 - LOWEST, CLASSES};
static const double bare_share[4] = {1, 2.0 / 3, 1.0 / 3, 0};

static inline int class_at(int price) { const int c = price - LOWEST; return c < 0 ? 0 : c < CLASSES - 1 ? c : CLASSES - 1; }
static inline int turn(int p) { return p < LEAST_TURN ? 0 : p - LEAST_TURN < TURNS ? p - LEAST_TURN : TURNS - 1; }
static inline double rate_from(int price) { return from_link[(price > 2) + (price > 3) + (price > 5)]; }
static inline Node *node(const World *w, spot x) { return w->at + x; }
static inline spot next_to(const World *w, spot x, int k) { return w->at[x].to[k] >> 3; }
static inline int back_of(const World *w, spot x, int k) { return w->at[x].to[k] & 7; }
static inline int32_t other_side(const World *w, int32_t e) { return w->at[e >> 3].to[e & 7]; }
static inline int32_t canonical(const World *w, int32_t e) { int32_t f = other_side(w, e); return e < f ? e : f; }
static inline __m256i row_of(const World *w, spot x) { return _mm256_srai_epi32(_mm256_load_si256((const __m256i *)w->at[x].to), 3); }
static inline int slot_of(const World *w, spot x, spot y) { unsigned found = _mm256_cmpeq_epi32_mask(row_of(w, x), _mm256_set1_epi32(y)); return found ? __builtin_ctz(found) : -1; }
static inline int linked(const World *w, spot x, spot y) { return _mm256_cmpeq_epi32_mask(row_of(w, x), _mm256_set1_epi32(y)) != 0; }

static void *cleared(size_t bytes) {
    const size_t edge = bytes < LARGE_PAGE ? 64 : LARGE_PAGE, whole = (bytes + edge - 1) / edge * edge + 64 / edge * 64;
    void *found = aligned_alloc(edge, whole);
#ifdef MADV_HUGEPAGE
    if (edge == LARGE_PAGE) madvise(found, whole, MADV_HUGEPAGE);
#endif
    memset(found, 0, whole);
    return found;
}

static inline __m512i four_rows(const World *w, const Node *a) {
    __m512i rows = _mm512_castsi128_si512(_mm_load_si128((const __m128i *)w->at[a->to[0] >> 3].to));
    rows = _mm512_inserti32x4(rows, _mm_load_si128((const __m128i *)w->at[a->to[1] >> 3].to), 1);
    rows = _mm512_inserti32x4(rows, _mm_load_si128((const __m128i *)w->at[a->to[2] >> 3].to), 2);
    rows = _mm512_inserti32x4(rows, _mm_load_si128((const __m128i *)w->at[a->to[3] >> 3].to), 3);
    return _mm512_srai_epi32(rows, 3);
}

static inline int crowded(const World *w, const Node *a) { return a->many > 4 || w->at[a->to[0] >> 3].many > 4 || w->at[a->to[1] >> 3].many > 4 || w->at[a->to[2] >> 3].many > 4 || w->at[a->to[3] >> 3].many > 4; }

static int walks(const World *w, spot a, int k, spot c, int l) {
    const Node *from = node(w, a), *to = node(w, c);
    int count = 0;
    if (__builtin_expect(!crowded(w, from), 1)) {
        const __m512i rows = four_rows(w, from);
        const __mmask16 kept = k < 0 ? 0xffff : (__mmask16)~(0xfu << 4 * k);
        for (int h = 0; h < to->many; h++) if (h != l) count += __builtin_popcount(_mm512_mask_cmpeq_epi32_mask(kept, rows, _mm512_set1_epi32(to->to[h] >> 3)));
        return count;
    }
    for (int i = 0; i < from->many; i++) if (i != k) {
        const __m256i row = row_of(w, from->to[i] >> 3);
        for (int h = 0; h < to->many; h++) if (h != l) count += _mm256_cmpeq_epi32_mask(row, _mm256_set1_epi32(to->to[h] >> 3)) != 0;
    }
    return count;
}

static int squares_on(const World *w, spot a, int k, spot b, int j, Square *out, unsigned *shared) {
    const Node *from = node(w, a), *to = node(w, b);
    const __m256i mine = row_of(w, a);
    int count = 0;
    unsigned both = 0;
    if (__builtin_expect(!crowded(w, from), 1)) {
        const __m512i rows = four_rows(w, from);
        const __mmask16 kept = (__mmask16)~(0xfu << 4 * k);
        for (int h = 0; h < to->many; h++) {
            const spot v = to->to[h] >> 3;
            if (h == j || v >= w->n) continue;
            both |= _mm256_cmpeq_epi32_mask(mine, _mm256_set1_epi32(v));
            for (unsigned hit = _mm512_mask_cmpeq_epi32_mask(kept, rows, _mm512_set1_epi32(v)); hit; hit &= hit - 1) {
                int at = __builtin_ctz(hit), i = at >> 2;
                out[count++] = (Square){{a * SLOTS + i, (from->to[i] & ~7) | (at & 3), b * SLOTS + h}, (uint8_t)i, (uint8_t)h};
            }
        }
        *shared = both;
        return count;
    }
    for (int h = 0; h < to->many; h++) {
        const spot v = to->to[h] >> 3;
        if (h == j || v >= w->n) continue;
        both |= _mm256_cmpeq_epi32_mask(mine, _mm256_set1_epi32(v));
        for (int i = 0; i < from->many; i++) if (i != k) {
            int q = slot_of(w, from->to[i] >> 3, v);
            if (q >= 0) out[count++] = (Square){{a * SLOTS + i, (from->to[i] & ~7) | q, b * SLOTS + h}, (uint8_t)i, (uint8_t)h};
        }
    }
    *shared = both;
    return count;
}

static inline int squares_through(const World *w, int32_t e) { return w->at[e >> 3].s[e & 7]; }

static inline void noted(World *w, int32_t e, int now) {
    int32_t f = other_side(w, e);
    w->note[w->notes++] = (Note){e < f ? e : f, w->at[e >> 3].s[e & 7]};
    w->at[e >> 3].s[e & 7] = w->at[f >> 3].s[f & 7] = (uint8_t)now;
}

static int by_triangles(World *w, spot a, int k, spot b, const Square *q, int count, unsigned shared, int noting) {
    spot in[SLOTS];
    int t = 0, inner = 0, chorded = 0;
    for (; shared; shared &= shared - 1) if (__builtin_ctz(shared) != k) in[t++] = next_to(w, a, __builtin_ctz(shared));
    for (int i = 0; i < t; i++) {
        if (noting) {
            int32_t one = a * SLOTS + slot_of(w, a, in[i]), other = b * SLOTS + slot_of(w, b, in[i]);
            noted(w, one, squares_through(w, one));
            noted(w, other, squares_through(w, other));
        }
        for (int h = 0; h < i; h++) {
            int slot = slot_of(w, in[i], in[h]);
            if (slot < 0) continue;
            inner++;
            if (noting) noted(w, in[i] * SLOTS + slot, squares_through(w, in[i] * SLOTS + slot));
        }
    }
    for (int i = 0; i < count; i++) {
        spot u = next_to(w, a, q[i].i), v = next_to(w, b, q[i].h);
        int cross = 0;
        for (int h = 0; h < t; h++) cross |= in[h] == u || in[h] == v;
        chorded += cross;
    }
    return INDUCED * (chorded + two(t) - inner);
}

static int taken_off(World *w, spot a, int k, spot b, int j) {
    Square q[SQUARES_MOST];
    unsigned shared;
    int count = squares_on(w, a, k, b, j, q, &shared), change = -INDUCED * count - two(count);
    if (shared) change += by_triangles(w, a, k, b, q, count, shared, 1);
    for (int i = 0; i < count; i++) for (int o = 0; o < 3; o++) { int s = squares_through(w, q[i].on[o]); change -= s - 1; noted(w, q[i].on[o], s - 1); }
    return change;
}

static int put_on(World *w, spot a, int k, spot b, int j) {
    Square q[SQUARES_MOST];
    unsigned shared;
    int count = squares_on(w, a, k, b, j, q, &shared), change = INDUCED * count + two(count);
    if (shared) change -= by_triangles(w, a, k, b, q, count, shared, 1);
    for (int i = 0; i < count; i++) for (int o = 0; o < 3; o++) { int s = squares_through(w, q[i].on[o]); change += s; noted(w, q[i].on[o], s + 1); }
    node(w, a)->to[k] = b * SLOTS + j;
    node(w, b)->to[j] = a * SLOTS + k;
    node(w, a)->s[k] = node(w, b)->s[j] = (uint8_t)count;
    return change;
}

static inline void hole(World *w, spot x, int k) { w->at[x].to[k] = w->n * SLOTS + 7; }

static void notes_undone(World *w, int from) {
    for (int i = w->notes - 1; i >= from; i--) { int32_t e = w->note[i].e, f = other_side(w, e); w->at[e >> 3].s[e & 7] = w->at[f >> 3].s[f & 7] = (uint8_t)w->note[i].s; }
    w->notes = from;
}

static int exchanged(World *w, const Move *v, Was *was) {
    was->s[0] = node(w, v->a)->s[v->k];
    w->notes = 0;
    int change = taken_off(w, v->a, v->k, v->b, v->j);
    hole(w, v->a, v->k);
    hole(w, v->b, v->j);
    was->notes[0] = w->notes;
    was->s[1] = node(w, v->c)->s[v->l];
    change += taken_off(w, v->c, v->l, v->d, v->o);
    hole(w, v->c, v->l);
    hole(w, v->d, v->o);
    was->notes[1] = w->notes;
    change += put_on(w, v->a, v->k, v->c, v->l);
    was->notes[2] = w->notes;
    return change + put_on(w, v->b, v->j, v->d, v->o);
}

static void linked_again(World *w, spot a, int k, spot b, int j, int s) {
    node(w, a)->to[k] = b * SLOTS + j;
    node(w, b)->to[j] = a * SLOTS + k;
    node(w, a)->s[k] = node(w, b)->s[j] = (uint8_t)s;
}

static void exchange_undone(World *w, const Move *v, const Was *was) {
    notes_undone(w, was->notes[2]);
    notes_undone(w, was->notes[1]);
    hole(w, v->a, v->k);
    hole(w, v->b, v->j);
    linked_again(w, v->c, v->l, v->d, v->o, was->s[1]);
    notes_undone(w, was->notes[0]);
    linked_again(w, v->a, v->k, v->b, v->j, was->s[0]);
    notes_undone(w, 0);
}

static int price_of_removal(World *w, int32_t e) {
    spot a = e >> 3, b = other_side(w, e) >> 3;
    int k = e & 7, j = other_side(w, e) & 7;
    Square q[SQUARES_MOST];
    unsigned shared;
    int count = squares_on(w, a, k, b, j, q, &shared), change = -INDUCED * count - two(count);
    if (shared) {
        int from = w->notes;
        change += by_triangles(w, a, k, b, q, count, shared, 0);
        for (int i = 0; i < count; i++) for (int o = 0; o < 3; o++) { int s = squares_through(w, q[i].on[o]); change -= s - 1; noted(w, q[i].on[o], s - 1); }
        notes_undone(w, from);
        return change;
    }
    uint8_t mine[SLOTS] = {0}, theirs[SLOTS] = {0};
    for (int i = 0; i < count; i++) {
        change -= squares_through(w, q[i].on[0]) - 1 - mine[q[i].i]++;
        change -= squares_through(w, q[i].on[1]) - 1;
        change -= squares_through(w, q[i].on[2]) - 1 - theirs[q[i].h]++;
    }
    return change;
}

static inline void placed(World *w, int at, int32_t e) { w->order[at] = e; w->pos[e] = at; }

static void class_moved(World *w, int32_t e, int from, int to) {
    if (to < w->lowest) w->lowest = to;
    int at = w->pos[e];
    while (from < to) {
        int last = w->start[from + 1] - 1;
        if (last != at) { placed(w, at, w->order[last]); placed(w, last, e); at = last; }
        w->start[++from]--;
    }
    while (from > to) {
        int first = w->start[from];
        if (first != at) { placed(w, at, w->order[first]); placed(w, first, e); at = first; }
        w->start[from--]++;
    }
}

static inline void delete_counted(World *w, spot a, spot b, int price, int sign) {
    int p = price - w->edge - w->step[w->at[a].many - 1] - w->step[w->at[b].many - 1];
    if (p >= DELETES_END) return;
    w->deletes[turn(p)] += sign;
    w->deletes_changed |= w->gone[turn(p)] > 0;
}

static inline int aside(const World *w, spot a, spot b) { return a == w->turned[0] || a == w->turned[1] || b == w->turned[0] || b == w->turned[1]; }

static inline void price_set(World *w, int32_t e, int price) {
    int32_t f = other_side(w, e);
    w->at[e >> 3].price[e & 7] = w->at[f >> 3].price[f & 7] = (int16_t)price;
}

static inline void repriced(World *w, int32_t e, int was, int now) {
    if (now < -30000 || now > NO_LINK) { w->full = 1; return; }
    if (was == now) return;
    price_set(w, e, now);
    const spot a = e >> 3, b = other_side(w, e) >> 3;
    if (!aside(w, a, b)) {
        delete_counted(w, a, b, was, -1);
        delete_counted(w, a, b, now, 1);
    }
    int from = class_at(was), to = class_at(now);
    if (from != to) class_moved(w, e, from, to);
}

static inline void slot_put(World *w, spot x, int k, int32_t to, int price, int s, int at) {
    Node *a = node(w, x);
    a->to[k] = to;
    a->price[k] = (int16_t)price;
    a->s[k] = (uint8_t)s;
    const spot y = to >> 3;
    if (y >= w->n) return;
    w->at[y].to[to & 7] = x * SLOTS + k;
    if (x < y) placed(w, at, x * SLOTS + k);
}

static void slot_sorted_down(World *w, spot x, int k) {
    Node *a = node(w, x);
    const int32_t to = a->to[k];
    const int price = a->price[k], s = a->s[k], at = w->pos[x * SLOTS + k];
    int here = k;
    while (here > 0 && a->to[here - 1] > to) { slot_put(w, x, here, a->to[here - 1], a->price[here - 1], a->s[here - 1], w->pos[x * SLOTS + here - 1]); here--; }
    if (here != k) slot_put(w, x, here, to, price, s, at);
}

static void slot_sorted(World *w, spot x, int k) {
    Node *a = node(w, x);
    const int32_t to = a->to[k];
    const int price = a->price[k], s = a->s[k], at = w->pos[x * SLOTS + k];
    int here = k;
    while (here > 0 && a->to[here - 1] > to) { slot_put(w, x, here, a->to[here - 1], a->price[here - 1], a->s[here - 1], w->pos[x * SLOTS + here - 1]); here--; }
    while (here < SLOTS - 1 && a->to[here + 1] < to) { slot_put(w, x, here, a->to[here + 1], a->price[here + 1], a->s[here + 1], w->pos[x * SLOTS + here + 1]); here++; }
    if (here != k) slot_put(w, x, here, to, price, s, at);
}

static void slots_sorted(World *w, spot x) { for (int k = 1; k < w->at[x].many; k++) slot_sorted_down(w, x, k); }

static void settled(World *w, const int32_t *new_link, const int *held_price, int news) {
    Item fresh[NOTES], ring[NOTES];
    int first[NOTES], many = 0, rings = 0;
    for (int i = 0; i < news; i++) w->at[new_link[i] >> 3].fresh |= (uint8_t)(1 << (new_link[i] & 7));
    for (int i = 0; i < w->notes; i++) {
        int32_t e = canonical(w, w->note[i].e);
        Node *x = w->at + (e >> 3);
        if (x->fresh >> (e & 7) & 1) continue;
        x->fresh |= (uint8_t)(1 << (e & 7));
        first[many] = w->note[i].s;
        fresh[many++] = (Item){e, x->price[e & 7]};
    }
    w->notes = 0;
    for (int i = 0; i < many; i++) {
        int32_t e = fresh[i].e;
        int more = squares_through(w, e) - first[i];
        if (!more) continue;
        Square q[SQUARES_MOST];
        unsigned shared;
        int32_t back = other_side(w, e);
        int count = squares_on(w, e >> 3, e & 7, back >> 3, back & 7, q, &shared);
        for (int s = 0; s < count; s++) for (int o = 0; o < 3; o++) {
            int32_t g = canonical(w, q[s].on[o]);
            Node *x = w->at + (g >> 3);
            unsigned bit = 1u << (g & 7);
            if (x->fresh & bit) continue;
            if (!(x->ring & bit)) { x->ring |= (uint8_t)bit; ring[rings++] = (Item){g, x->price[g & 7]}; }
            x->price[g & 7] = (int16_t)(x->price[g & 7] - more);
        }
    }
    for (int i = 0; i < many; i++) repriced(w, fresh[i].e, fresh[i].price, price_of_removal(w, fresh[i].e));
    for (int i = 0; i < news; i++) repriced(w, new_link[i], held_price[i], price_of_removal(w, new_link[i]));
    for (int i = 0; i < rings; i++) repriced(w, ring[i].e, ring[i].price, w->at[ring[i].e >> 3].price[ring[i].e & 7]);
    for (int i = 0; i < many; i++) w->at[fresh[i].e >> 3].fresh = 0;
    for (int i = 0; i < news; i++) w->at[new_link[i] >> 3].fresh = 0;
    for (int i = 0; i < rings; i++) w->at[ring[i].e >> 3].ring = 0;
}

static inline uint32_t met(__m512i x, __m512i y) {
    return (uint32_t)_mm512_cmpeq_epi32_mask(x, y) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x39)) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x4e)) | (uint32_t)_mm512_cmpeq_epi32_mask(x, _mm512_shuffle_epi32(y, 0x93));
}

static inline uint32_t in_fours(uint32_t x) {
    x -= x >> 1 & 0x5555;
    return (x & 0x3333) + (x >> 2 & 0x3333);
}

static uint32_t corners_of(const World *w, spot x) {
    const Node *a = node(w, x);
    if (a->many > 5) return UNSURE;
    if (__builtin_expect(crowded(w, a) || a->many < 4, 0)) {
        uint32_t told = 0;
        for (int j = 1; j < a->many; j++) for (int i = 0; i < j; i++) {
            const Node *y = node(w, a->to[i] >> 3);
            int count = -1;
            if (linked(w, a->to[i] >> 3, a->to[j] >> 3)) return UNSURE;
            for (int h = 0; h < y->many; h++) count += linked(w, a->to[j] >> 3, y->to[h] >> 3);
            if (count > 7) return UNSURE;
            told |= (uint32_t)count << 3 * (two(j) + i);
        }
        return told;
    }
    const __m512i rows = four_rows(w, a);
    if (met(rows, _mm512_broadcast_i32x4(_mm_srai_epi32(_mm_load_si128((const __m128i *)a->to), 3)))) return UNSURE;
    const uint32_t next = in_fours(met(rows, _mm512_shuffle_i32x4(rows, rows, 0x39))), over = in_fours(met(rows, _mm512_shuffle_i32x4(rows, rows, 0x4e)));
    return ((next & 15) - 1) | ((over & 15) - 1) << 3 | ((next >> 4 & 15) - 1) << 6 | ((next >> 12 & 15) - 1) << 9 | ((over >> 4 & 15) - 1) << 12 | ((next >> 8 & 15) - 1) << 15;
}

static void corners_told(World *w, const spot *changed, int count) {
    if (!w->close) return;
    for (int i = 0; i < count; i++) {
        const Node *a = node(w, changed[i]);
        node(w, changed[i])->corners = corners_of(w, changed[i]);
        for (int k = 0; k < a->many; k++) node(w, a->to[k] >> 3)->corners = corners_of(w, a->to[k] >> 3);
    }
}

static void exchange_kept(World *w, const Move *v, int one, int other, int at_one, int at_other) {
    const int32_t ac = v->a < v->c ? v->a * SLOTS + v->k : v->c * SLOTS + v->l, bd = v->b < v->d ? v->b * SLOTS + v->j : v->d * SLOTS + v->o;
    delete_counted(w, v->a, v->b, one, -1);
    delete_counted(w, v->c, v->d, other, -1);
    placed(w, at_one, ac);
    placed(w, at_other, bd);
    price_set(w, ac, one);
    price_set(w, bd, other);
    delete_counted(w, v->a, v->c, one, 1);
    delete_counted(w, v->b, v->d, other, 1);
    settled(w, (const int32_t[2]){ac, bd}, (const int[2]){one, other}, 2);
    slot_sorted(w, v->a, v->k);
    slot_sorted(w, v->b, back_of(w, v->d, v->o));
    slot_sorted(w, v->c, slot_of(w, v->c, v->a));
    slot_sorted(w, v->d, slot_of(w, v->d, v->b));
    corners_told(w, (const spot[4]){v->a, v->b, v->c, v->d}, 4);
}

static inline double weight_of(const World *w, int p) { return w->swap[turn(p)]; }

static void given(World *w, Move *v) {
    v->b = next_to(w, v->a, v->k);
    v->j = back_of(w, v->a, v->k);
    v->d = next_to(w, v->c, v->l);
    v->o = back_of(w, v->c, v->l);
    v->kind = SWAPPED;
}

static inline int barred(const World *w, const Move *v) { return v->a == v->c || v->a == v->d || v->b == v->c || v->b == v->d || linked(w, v->a, v->c) || linked(w, v->b, v->d); }

static double exchange_made(World *w, Move *v, double alone, double rate, double u, int keep, int near) {
    const int one = node(w, v->a)->price[v->k], other = node(w, v->c)->price[v->l];
    const int at_one = w->pos[v->a < v->b ? v->a * SLOTS + v->k : v->b * SLOTS + v->j], at_other = w->pos[v->c < v->d ? v->c * SLOTS + v->l : v->d * SLOTS + v->o];
    Was was;
    v->price = exchanged(w, v, &was);
    const double held = weight_of(w, v->price), chance = (near ? held - alone : held < alone ? held : alone) / rate;
    if (!keep || chance <= u) {
        exchange_undone(w, v, &was);
        return chance > u ? chance : 0;
    }
    exchange_kept(w, v, one, other, at_one, at_other);
    return chance;
}

static void corners_beside(const World *w, spot a, int k, int *many) {
    const Node *from = node(w, a);
    const spot b = from->to[k] >> 3;
    for (int i = 0; i < from->many; i++) many[i] = 0;
    const Node *to = node(w, b);
    if (__builtin_expect(!crowded(w, from), 1)) {
        const __m512i rows = four_rows(w, from);
        for (int h = 0; h < to->many; h++) {
            const spot v = to->to[h] >> 3;
            if (v == a) continue;
            unsigned hit = _mm512_cmpeq_epi32_mask(rows, _mm512_set1_epi32(v)) & ~(0xfu << 4 * k);
            for (; hit; hit &= hit - 1) many[__builtin_ctz(hit) >> 2]++;
        }
        return;
    }
    for (int i = 0; i < from->many; i++) if (i != k) for (int h = 0; h < to->many; h++) if (to->to[h] >> 3 != a) many[i] += linked(w, from->to[i] >> 3, to->to[h] >> 3);
}

typedef struct { int crossing, many[2][SLOTS], ad, bc; } Beside;

static int gain_of(const World *w, const Move *v, const Beside *f, int i, int q, int h) {
    const spot y = next_to(w, v->a, i), x = next_to(w, v->c, h);
    if (x == v->b || y == v->d) return 6;
    const int first = node(w, v->a)->s[i] - f->many[0][i] - (f->ad && linked(w, y, v->c)), last = node(w, v->c)->s[h] - f->many[1][h] - (f->bc && linked(w, x, v->a));
    const int middle = node(w, y)->s[q] - linked(w, v->b, x) - linked(w, v->d, y) - (linked(w, v->a, x) && linked(w, v->b, y)) - (linked(w, v->c, y) && linked(w, v->d, x));
    return 6 - first - middle - last;
}

static inline double given_to(const World *w, int sum, int gain) { return sum >= SUMS ? 0 : w->given_to[sum][gain < 0 ? 0 : gain]; }

static int walks_weighed(const World *w, const Move *v, const Beside *f, int sum, double *rate, int *gains) {
    const Node *a = node(w, v->a), *c = node(w, v->c);
    int count = 0;
    for (int i = 0; i < a->many; i++) if (i != v->k) for (int h = 0; h < c->many; h++) if (h != v->l) {
        const int q = slot_of(w, a->to[i] >> 3, c->to[h] >> 3);
        if (q < 0) continue;
        const int gain = gain_of(w, v, f, i, q, h);
        *rate += given_to(w, sum, gain);
        *gains += gain;
        count++;
    }
    return count;
}

static double exchange_near(World *w, Move *v, int sum, double alone, double u, int keep) {
    const int found = walks(w, v->a, v->k, v->c, v->l), others = walks(w, v->b, v->j, v->d, v->o);
    Beside f = {.ad = linked(w, v->a, v->d), .bc = linked(w, v->b, v->c)};
    f.crossing = f.ad && f.bc;
    double rate = f.crossing;
    int gains = 0;
    if (found) {
        corners_beside(w, v->a, v->k, f.many[0]);
        corners_beside(w, v->c, v->l, f.many[1]);
        walks_weighed(w, v, &f, sum, &rate, &gains);
    }
    if (others) {
        const Move back = {.a = v->b, .b = v->a, .c = v->d, .d = v->c, .k = v->j, .j = v->k, .l = v->o, .o = v->l};
        Beside g = {.ad = f.bc, .bc = f.ad};
        corners_beside(w, v->b, v->j, g.many[0]);
        corners_beside(w, v->d, v->o, g.many[1]);
        walks_weighed(w, &back, &g, sum, &rate, &gains);
    }
    const double most = f.crossing ? 1 : weight_of(w, sum + two(found) + two(others) - gains);
    if (most - alone <= u * rate) return 0;
    return exchange_made(w, v, alone, rate, u, keep, BESIDE);
}

static double exchange_by_path(World *w, Move *v, int i, int q, int h, double u, int keep) {
    given(w, v);
    const int one = node(w, v->a)->price[v->k], other = node(w, v->c)->price[v->l], sum = one + other;
    const double alone = weight_of(w, sum), whole_u = u * (rate_from(one) + rate_from(other)), whole = rate_from(one) + rate_from(other);
    if (alone >= 1 || barred(w, v)) return 0;
    Beside f = {.ad = linked(w, v->a, v->d), .bc = linked(w, v->b, v->c)};
    corners_beside(w, v->a, v->k, f.many[0]);
    corners_beside(w, v->c, v->l, f.many[1]);
    const double rate = given_to(w, sum, gain_of(w, v, &f, i, q, h));
    if (rate <= whole_u) return 0;
    return exchange_near(w, v, sum, alone, whole_u / rate, keep) * (keep ? 1 : rate / whole);
}

static double exchange_by_square(World *w, Move *v, double u, int keep) {
    given(w, v);
    const int sum = node(w, v->a)->price[v->k] + node(w, v->c)->price[v->l];
    const double alone = weight_of(w, sum);
    return alone >= 1 || barred(w, v) ? 0 : exchange_near(w, v, sum, alone, u, keep);
}

static double exchange_far(World *w, Move *v, double bound, double u, int keep) {
    given(w, v);
    return barred(w, v) ? 0 : exchange_made(w, v, weight_of(w, node(w, v->a)->price[v->k] + node(w, v->c)->price[v->l]), bound, u, keep, APART);
}

static void marked_changed(World *w, spot x, int d, int sign) {
    Marked *l = w->with + d;
    w->with_links[d] += sign;
    l->count += sign;
    l->bits[x >> 6] ^= 1ull << (x & 63);
    l->block[x >> 9] += sign;
    l->large[x >> 15] += sign;
}

static spot marked_at(const Marked *l, int which) {
    int at = 0, word;
    while (which >= l->large[at]) which -= l->large[at++];
    at <<= 6;
    while (which >= l->block[at]) which -= l->block[at++];
    for (word = at << 3;; word++) {
        const int here = __builtin_popcountll(l->bits[word]);
        if (which < here) break;
        which -= here;
    }
    return word * 64 + (int)_tzcnt_u64(_pdep_u64(1ull << which, l->bits[word]));
}

static void deletes_around(World *w, spot a, spot b, int sign) {
    for (int k = 0; k < node(w, a)->many; k++) delete_counted(w, a, next_to(w, a, k), node(w, a)->price[k], sign);
    for (int k = 0; k < node(w, b)->many; k++) if (next_to(w, b, k) != a) delete_counted(w, b, next_to(w, b, k), node(w, b)->price[k], sign);
}

static void links_now(World *w, spot x, int many) {
    marked_changed(w, x, node(w, x)->many, -1);
    node(w, x)->many = (uint8_t)many;
    marked_changed(w, x, many, 1);
}

static double link_told(World *w, Move *v, double u, int keep, int near) {
    const spot a = v->a, b = v->b;
    v->kind = ADDED;
    if (a == b || linked(w, a, b)) return 0;
    v->k = node(w, a)->many;
    v->j = node(w, b)->many;
    const int base = w->edge + w->step[v->k] + w->step[v->j];
    const double alone = near == ONE_TRY ? 0 : w->add[turn(base)];
    double rate = near == ONE_TRY ? w->each_add : alone;
    if (near == BESIDE) {
        const Node *from = node(w, a), *to = node(w, b);
        int found = 0, gains = 0;
        rate = 0;
        for (int i = 0; i < from->many; i++) for (int h = 0; h < to->many; h++) {
            const int q = slot_of(w, from->to[i] >> 3, to->to[h] >> 3);
            if (q < 0) continue;
            const int squares = from->s[i] + to->s[h] + node(w, from->to[i] >> 3)->s[q];
            rate += w->walk_rate + (squares < 3 ? w->each_add * bare_share[squares] : 0);
            gains += 6 - squares;
            found++;
        }
        if (w->add[turn(base + two(found) - gains)] - alone <= u * rate) return 0;
    }
    if (v->k == SLOTS || v->j == SLOTS) {
        const int found = walks(w, a, -1, b, -1), least = base + INDUCED * found + two(found);
        if (w->add[turn(least)] - alone > u * rate) w->full = 1;
        return 0;
    }
    w->notes = 0;
    v->price = base + put_on(w, a, v->k, b, v->j);
    const double held = w->add[turn(v->price)], chance = near ? (held - alone) / rate : held < alone ? held / alone : 1;
    if (!keep || chance <= u) {
        notes_undone(w, 0);
        hole(w, a, v->k);
        hole(w, b, v->j);
        return chance > u ? chance : 0;
    }
    const int32_t e = a < b ? a * SLOTS + v->k : b * SLOTS + v->j;
    const int top = LOWEST + CLASSES - 1;
    deletes_around(w, a, b, -1);
    links_now(w, a, v->k + 1);
    links_now(w, b, v->j + 1);
    placed(w, w->m++, e);
    w->start[CLASSES] = w->m;
    price_set(w, e, top);
    w->turned[0] = a;
    w->turned[1] = b;
    settled(w, &e, &top, 1);
    w->turned[0] = w->turned[1] = -1;
    slot_sorted(w, a, v->k);
    slot_sorted(w, b, slot_of(w, b, a));
    deletes_around(w, a, b, 1);
    corners_told(w, (const spot[2]){a, b}, 2);
    return chance;
}

static void link_dropped(World *w, Move *v) {
    const spot a = v->a, b = v->b = next_to(w, v->a, v->k);
    const int32_t e = canonical(w, a * SLOTS + v->k);
    const int price = node(w, a)->price[v->k];
    v->j = back_of(w, a, v->k);
    v->kind = DELETED;
    v->price = price - w->edge - w->step[node(w, a)->many - 1] - w->step[node(w, b)->many - 1];
    deletes_around(w, a, b, -1);
    class_moved(w, e, class_at(price), CLASSES - 1);
    placed(w, w->pos[e], w->order[--w->m]);
    w->start[CLASSES] = w->m;
    w->notes = 0;
    taken_off(w, a, v->k, b, v->j);
    hole(w, a, v->k);
    hole(w, b, v->j);
    w->turned[0] = a;
    w->turned[1] = b;
    settled(w, 0, 0, 0);
    w->turned[0] = w->turned[1] = -1;
    node(w, a)->price[v->k] = node(w, b)->price[v->j] = NO_LINK;
    slot_sorted(w, a, v->k);
    slot_sorted(w, b, v->j);
    links_now(w, a, node(w, a)->many - 1);
    links_now(w, b, node(w, b)->many - 1);
    deletes_around(w, a, b, 1);
    corners_told(w, (const spot[2]){a, b}, 2);
}

static double lost(const World *w, double change) { return w->cold ? (change <= 0 ? 1 : 0) : exp(-w->beta * change); }

static inline double pair_bound(const World *w, int i, int j) { return i == 0 ? 1 : weight_of(w, i + j + 2 * LOWEST); }

static double far_pairs(const World *w, double pick, int *one, int *other) {
    double sum = 0;
    for (int i = w->lowest; 2 * (i + LOWEST) <= w->last_swap; i++) {
        const double here = w->start[i + 1] - w->start[i];
        if (here == 0) continue;
        for (int j = i; j < CLASSES && (i == 0 || i + j + 2 * LOWEST <= w->last_swap); j++) {
            const double there = w->start[j + 1] - w->start[j], more = pair_bound(w, i, j) * (i == j ? here * (here - 1) : 2 * here * there);
            if (more > 0 && pick >= 0) { *one = i; *other = j; if (pick < sum + more) return sum; }
            sum += more;
        }
    }
    return sum;
}

static double far_adds(const World *w, double pick, int *one, int *other) {
    double sum = 0;
    for (int d = 0; d <= MOST_LINKS; d++) for (int e = d; e <= MOST_LINKS && w->with_links[d]; e++) {
        const double here = (double)w->with_links[d], there = (double)w->with_links[e], more = w->add[turn(w->edge + w->step[d] + w->step[e])] * (d == e ? here * (here - 1) / 2 : here * there);
        if (more > 0 && pick >= 0) { *one = d; *other = e; if (pick < sum + more) return sum; }
        sum += more;
    }
    return sum;
}

static void bounds(World *w) {
    if (w->bounded_for != w->m + 1) {
        const double all = (double)w->n * (w->n - 1) / 2, m = w->m, add = w->mix[0], del = w->mix[1], swap = w->mix[2];
        const double each_add = m < all ? add / (all - m) : 0, each_delete = m > 0 ? del / m : 0, up = add > 0 ? del * (all - m) / (add * (m + 1)) : 0, down = del > 0 ? add * m / (del * (all - m + 1)) : 0;
        w->bounded_for = w->m + 1;
        w->deletes_changed = 1;
        w->share_swap = m > 1 ? swap / (m * (m - 1)) : 0;
        for (int i = 0; i < TURNS; i++) {
            const double x = w->lost[i], rise = w->cold ? x : up * x, fall = w->cold ? x : down * x;
            w->add[i] = rise < LEAST && x < LEAST ? 0 : each_add * (rise < 1 ? rise : 1);
            w->gone[i] = fall < LEAST && x < LEAST ? 0 : each_delete * (fall < 1 ? fall : 1);
        }
        w->highest = 0;
        for (int d = 0; d <= MOST_LINKS; d++) if (w->with_links[d]) w->highest = d;
        w->each_add = each_add;
        w->each_delete = each_delete;
        w->walk_rate = 0;
        for (int d = 0; d <= MOST_LINKS; d++) for (int e = 0; e <= d; e++) if (w->with_links[d] && w->with_links[e]) for (int many = 1; many <= 3; many++) for (int short_by = 0; short_by < 3; short_by++) {
            const int base = w->edge + w->step[d] + w->step[e];
            const double more = (w->add[turn(base - 3 * many + two(many) - short_by)] - w->add[turn(base)] - each_add * short_by / 3) / many;
            if (more > w->walk_rate) w->walk_rate = more;
        }
    }
    while (w->lowest < CLASSES - 1 && w->start[w->lowest + 1] == 0) w->lowest++;
    const double on = w->highest - 1, squared = on * on;
    double links = 0;
    int last = 0;
    for (int g = 0; g < 4; g++) {
        w->group_first[g] = w->start[group_from[g]];
        w->group_count[g] = w->start[group_from[g + 1]] - w->group_first[g];
        w->group_links[g] = from_link[g] * w->group_count[g];
        w->group_before[g] = links;
        w->group_until[g] = links += w->group_links[g];
        if (w->group_count[g]) last = g;
    }
    for (int g = last; g < 4; g++) w->group_until[g] = INFINITY;
    w->links_weighed = links;
    double crowds = 0;
    for (int d = 5; d <= MOST_LINKS; d++) crowds += (double)w->with_links[d] * d * (d - 4);
    w->way[BY_PATHS] = w->share_swap * PATHS * links;
    w->way[BY_CROWDS] = w->share_swap * from_link[0] * 4 * on * on * on * crowds;
    w->way[BY_WALKS] = w->walk_rate * squared * w->m;
    w->way[BY_BARE] = w->each_add * 3 * squared * w->start[1 - LOWEST];
    w->way[FAR_PAIRS] = w->share_swap * far_pairs(w, -1, 0, 0);
    w->way[BY_SQUARES] = w->share_swap * squared * w->m / 2;
    w->way[FAR_ADDS] = far_adds(w, -1, 0, 0);
    if (w->deletes_changed) {
        w->way[DELETES] = 0;
        for (int i = 0; i < DELETES_END - LEAST_TURN; i++) w->way[DELETES] += (double)w->deletes[i] * w->gone[i];
        w->deletes_changed = 0;
    }
    w->total = 0;
    for (int i = 0; i < SINGLE_TRIES; i++) w->total += w->way[i];
    w->singly = w->total >= 1;
    if (w->singly) w->total = 1;
}

static inline int drawn(uint64_t *r, int q) {
    const wide p = (wide)*r * (uint64_t)q;
    *r = (uint64_t)p;
    return (int)(p >> 64);
}

static inline uint64_t stirred(uint64_t r) {
    r += 0x9E3779B97F4A7C15ull;
    r = (r ^ r >> 30) * 0xBF58476D1CE4E5B9ull;
    r = (r ^ r >> 27) * 0x94D049BB133111EBull;
    return r ^ r >> 31;
}

static inline double in_one(uint64_t r) { return (double)(r >> 11) * 0x1p-53; }

static inline int onward(const World *w, spot x, int from, int t) { return t >= w->at[x].many - 1 ? -1 : t + (t >= from); }

static double by_path(World *w, Move *v, int32_t start, const int *t, double u, int keep) {
    v->a = start >> 3;
    v->k = start & 7;
    const int i = onward(w, v->a, v->k, t[0]);
    if (i < 0) return 0;
    const int32_t second = w->at[v->a].to[i];
    const int q = onward(w, second >> 3, second & 7, t[1]);
    if (q < 0) return 0;
    const int32_t third = w->at[second >> 3].to[q];
    const int p = onward(w, third >> 3, third & 7, t[2]);
    if (p < 0) return 0;
    const int32_t fourth = w->at[third >> 3].to[p];
    v->c = fourth >> 3;
    v->l = onward(w, v->c, fourth & 7, t[3]);
    return v->l < 0 ? 0 : exchange_by_path(w, v, i, q, fourth & 7, u, keep);
}

static double by_crowd(World *w, Move *v, spot h, int at, int in, int rank, const int *t, double u, int keep) {
    int32_t into[5], out[5];
    int ranks[4], many = 0;
    into[at] = h * SLOTS + in;
    out[at] = h * SLOTS + rank + (rank >= in);
    for (int i = at; i > 0; i--) {
        out[i - 1] = other_side(w, into[i]);
        const int slot = onward(w, out[i - 1] >> 3, out[i - 1] & 7, t[i - 1]);
        if (slot < 0) return 0;
        into[i - 1] = (out[i - 1] & ~7) | slot;
    }
    for (int i = at; i < 3; i++) {
        into[i + 1] = other_side(w, out[i]);
        const int slot = onward(w, into[i + 1] >> 3, into[i + 1] & 7, t[i]);
        if (slot < 0) return 0;
        out[i + 1] = (into[i + 1] & ~7) | slot;
    }
    for (int i = 0; i < 4; i++) { ranks[i] = (out[i] & 7) - ((out[i] & 7) > (into[i] & 7)); many += ranks[i] > 2; }
    v->a = into[0] >> 3;
    v->k = into[0] & 7;
    v->c = out[3] >> 3;
    v->l = out[3] & 7;
    const double share = rate_from(w->at[v->a].price[v->k]) / (from_link[0] * many);
    if (u >= share) return 0;
    return exchange_by_path(w, v, out[0] & 7, out[1] & 7, into[3] & 7, u / share, keep) * (keep ? 1 : share);
}

static double by_bare(World *w, Move *v, int32_t start, int way, const int *t, double u, int keep) {
    if (way == 2) start = other_side(w, start);
    if (squares_through(w, start)) return 0;
    int32_t middle = start;
    int first = 0;
    const int32_t from = way ? other_side(w, start) : start;
    const int slot = onward(w, from >> 3, from & 7, t[0]);
    if (slot < 0) return 0;
    if (way) {
        v->a = start >> 3;
        middle = (from & ~7) | slot;
    } else {
        v->a = next_to(w, start >> 3, slot);
        first = node(w, start >> 3)->s[slot];
    }
    const int32_t beyond = other_side(w, middle);
    const int last = onward(w, beyond >> 3, beyond & 7, t[1]);
    if (last < 0) return 0;
    v->b = next_to(w, beyond >> 3, last);
    const int second = squares_through(w, middle), third = node(w, beyond >> 3)->s[last], squares = first + second + third;
    if (squares > 2) return 0;
    const double share = bare_share[squares] / (!first + !second + !third);
    return u >= share ? 0 : link_told(w, v, u / share, keep, BESIDE) * (keep ? 1 : share);
}

static double by_walk(World *w, Move *v, int32_t start, const int *t, double u, int keep) {
    const int32_t back = other_side(w, start);
    const int one = onward(w, start >> 3, start & 7, t[0]), other = onward(w, back >> 3, back & 7, t[1]);
    if (one < 0 || other < 0) return 0;
    v->a = next_to(w, start >> 3, one);
    v->b = next_to(w, back >> 3, other);
    return link_told(w, v, u, keep, BESIDE);
}

static double by_square(World *w, Move *v, int32_t start, const int *t, double u, int keep) {
    const int32_t back = other_side(w, start);
    v->a = start >> 3;
    v->k = start & 7;
    const int one = onward(w, v->a, v->k, t[0]), other = onward(w, back >> 3, back & 7, t[1]);
    if (one < 0 || other < 0) return 0;
    v->c = next_to(w, back >> 3, other);
    v->l = slot_of(w, v->c, next_to(w, v->a, one));
    return v->l < 0 ? 0 : exchange_by_square(w, v, u, keep);
}

static double by_pair(World *w, Move *v, int32_t one, int32_t other, int turned, double bound, double u, int keep) {
    if (turned) other = other_side(w, other);
    v->a = one >> 3;
    v->k = one & 7;
    v->c = other >> 3;
    v->l = other & 7;
    return exchange_far(w, v, bound, u, keep);
}

static spot node_with(const World *w, int d, uint64_t *r) {
    for (;;) {
        *r = stirred(*r);
        uint64_t part = *r;
        if (w->with[d].count < w->n >> 3) return marked_at(w->with + d, drawn(&part, w->with[d].count));
        const spot x = drawn(&part, w->n);
        if (w->at[x].many == d) return x;
    }
}

static int price_of_delete(const World *w, int32_t e) { return w->at[e >> 3].price[e & 7] - w->edge - w->step[w->at[e >> 3].many - 1] - w->step[w->at[other_side(w, e) >> 3].many - 1]; }

static int32_t delete_drawn(const World *w, uint64_t r) {
    double most = 0;
    int64_t left = 0, beside = w->n - w->with[4].count;
    for (int i = 0; i < TURNS - 1; i++) if (w->deletes[i] && w->gone[i] > most) most = w->gone[i];
    if (w->way[DELETES] * (double)(beside + 1000) >= most * w->m) for (;;) {
        r = stirred(r);
        uint64_t part = r;
        const int32_t e = w->order[drawn(&part, w->m)];
        if (in_one(part) * most < w->gone[turn(price_of_delete(w, e))]) return e;
    }
    double pick = in_one(stirred(r)) * w->way[DELETES];
    int32_t last = -1;
    for (int d = 1; d <= MOST_LINKS; d++) if (d != 4) for (int word = 0; word <= w->n >> 6; word++) for (uint64_t bits = w->with[d].bits[word]; bits; bits &= bits - 1) {
        const spot x = word * 64 + (int)_tzcnt_u64(bits);
        for (int k = 0; k < d; k++) {
            const spot y = next_to(w, x, k);
            if (w->at[y].many != 4 && y < x) continue;
            const double here = w->gone[turn(price_of_delete(w, x * SLOTS + k))];
            if (here <= 0) continue;
            last = x * SLOTS + k;
            if (pick < here) return last;
            pick -= here;
        }
    }
    const int light = class_at(LEAST_TURN + TURNS + w->edge + 2 * w->step[3]);
    for (; left < w->start[light]; left++) {
        const int32_t e = w->order[left];
        if (w->at[e >> 3].many != 4 || w->at[other_side(w, e) >> 3].many != 4) continue;
        const double here = w->gone[turn(price_of_delete(w, e))];
        if (here <= 0) continue;
        last = e;
        if (pick < here) return last;
        pick -= here;
    }
    return last;
}

typedef struct { double wait[AT_ONCE]; uint64_t bits[2][AT_ONCE]; __m512i kept; uint64_t key, count, block; int odd; } __attribute__((aligned(64))) Draws;

static void philox(const Draws *d, uint64_t block, __m512i *one, __m512i *other) {
    const __m512i low = _mm512_set1_epi64(0xffffffff), first = _mm512_set1_epi64(0xD2511F53), second = _mm512_set1_epi64(0xCD9E8D57);
    __m512i c0 = _mm512_set1_epi64((long long)(d->count & 0xffffffff)), c1 = _mm512_set1_epi64((long long)(d->count >> 32)), c2 = _mm512_set1_epi64((long long)(0xBABE ^ (block >> 29 << 16 & 0xffff0000))), c3 = _mm512_add_epi64(_mm512_set1_epi64((long long)(block << 3 & 0xffffffff)), _mm512_set_epi64(7, 6, 5, 4, 3, 2, 1, 0));
    uint32_t k0 = (uint32_t)d->key, k1 = (uint32_t)(d->key >> 32);
    for (int r = 0; r < 10; r++) {
        const __m512i p = _mm512_mul_epu32(first, c0), q = _mm512_mul_epu32(second, c2);
        c0 = _mm512_xor_si512(_mm512_xor_si512(_mm512_srli_epi64(q, 32), c1), _mm512_set1_epi64(k0));
        c1 = _mm512_and_si512(q, low);
        c2 = _mm512_xor_si512(_mm512_xor_si512(_mm512_srli_epi64(p, 32), c3), _mm512_set1_epi64(k1));
        c3 = _mm512_and_si512(p, low);
        k0 += 0x9E3779B9u;
        k1 += 0xBB67AE85u;
    }
    *one = _mm512_or_si512(_mm512_slli_epi64(c0, 32), c1);
    *other = _mm512_or_si512(_mm512_slli_epi64(c2, 32), c3);
}

static inline __m512d in_unit(__m512i bits) { return _mm512_mul_pd(_mm512_add_pd(_mm512_cvtepu64_pd(_mm512_srli_epi64(bits, 12)), _mm512_set1_pd(0.5)), _mm512_set1_pd(0x1p-52)); }

static __m512d minus_log(__m512d x) {
    const __m512d m = _mm512_getmant_pd(x, _MM_MANT_NORM_p75_1p5, _MM_MANT_SIGN_src), one = _mm512_set1_pd(1);
    const __m512d e = _mm512_mask_add_pd(_mm512_getexp_pd(x), _mm512_cmp_pd_mask(m, one, _CMP_LT_OQ), _mm512_getexp_pd(x), one);
    const __m512d s = _mm512_div_pd(_mm512_sub_pd(m, one), _mm512_add_pd(m, one)), z = _mm512_mul_pd(s, s);
    __m512d sum = _mm512_set1_pd(1.0 / 25);
    for (int k = 23; k >= 1; k -= 2) sum = _mm512_fmadd_pd(sum, z, _mm512_set1_pd(1.0 / k));
    return _mm512_fnmsub_pd(e, _mm512_set1_pd(0.69314718055994530942), _mm512_mul_pd(_mm512_add_pd(s, s), sum));
}

static void half_ahead(Draws *d, int at) {
    __m512i wait, bits[2], again;
    if (d->odd) {
        wait = d->kept;
        philox(d, d->block + 2, bits, bits + 1);
        d->block += 3;
    } else {
        philox(d, d->block, &wait, bits);
        philox(d, d->block + 1, bits + 1, &again);
        d->kept = again;
    }
    d->odd = !d->odd;
    _mm512_store_pd(d->wait + at, minus_log(in_unit(wait)));
    for (int i = 0; i < 2; i++) _mm512_store_si512(d->bits[i] + at, bits[i]);
}

static inline double below_one(double u) { return u < 1 ? u : 0x1.fffffffffffffp-1; }

static double one_try(World *w, Move *v, double pick, uint64_t r) {
    if (pick < w->mix[0]) {
        const double u = below_one(pick / w->mix[0]);
        if (w->each_add <= 0) return 0;
        do {
            r = stirred(r);
            uint64_t part = r;
            v->a = drawn(&part, w->n);
            v->b = drawn(&part, w->n);
        } while (v->a == v->b || linked(w, v->a, v->b));
        return link_told(w, v, u, 1, ONE_TRY);
    }
    pick -= w->mix[0];
    if (pick < w->mix[1]) {
        if (w->m < 1) return 0;
        const int32_t e = w->order[drawn(&r, w->m)];
        v->a = e >> 3;
        v->k = e & 7;
        if (below_one(pick / w->mix[1]) * w->each_delete >= w->gone[turn(price_of_delete(w, e))]) return 0;
        v->c = v->d = 0;
        link_dropped(w, v);
        return 1;
    }
    if (w->m < 2) return 0;
    const int i = drawn(&r, w->m), j = drawn(&r, w->m - 1);
    int32_t one = w->order[i], other = w->order[j + (j >= i)];
    if (drawn(&r, 2)) other = other_side(w, other);
    v->a = one >> 3;
    v->k = one & 7;
    v->c = other >> 3;
    v->l = other & 7;
    given(w, v);
    return barred(w, v) ? 0 : exchange_made(w, v, 0, 1, below_one((pick - w->mix[1]) / w->mix[2]), 1, BESIDE);
}

static double candidate(World *w, Move *v, double pick, uint64_t r, int *way) {
    if (w->singly) {
        *way = SINGLE_TRIES;
        w->tried[SINGLE_TRIES]++;
        return one_try(w, v, pick, r);
    }
    int by = 0;
    while (by < DELETES && pick >= w->way[by]) pick -= w->way[by++];
    while (by > 0 && w->way[by] <= 0) by--;
    *way = by;
    w->tried[by]++;
    const int on = w->highest - 1;
    int t[4], one = 0, other = 0;
    double u = below_one(pick / w->way[by]);
    if (by == BY_PATHS) {
        const double links = u * w->links_weighed;
        const int g = (links >= w->group_until[0]) + (links >= w->group_until[1]) + (links >= w->group_until[2]);
        const double x = (double)(r >> 12) * 0x1p-52 * w->group_count[g], which = floor(x);
        int32_t start = w->order[w->group_first[g] + (int)which];
        int way_on = (int)((x - which) * PATHS);
        if (way_on & 1) start = other_side(w, start);
        way_on >>= 1;
        for (int i = 0; i < 4; i++) { t[i] = way_on % 3; way_on /= 3; }
        return by_path(w, v, start, t, below_one((links - w->group_before[g]) / w->group_links[g]), 1);
    }
    if (by == FAR_PAIRS) {
        const double at = pick / w->share_swap, before = far_pairs(w, at, &one, &other);
        const int from = w->start[one], here = w->start[one + 1] - from, there = w->start[other + 1] - w->start[other];
        const double all = pair_bound(w, one, other) * (one == other ? (double)here * (here - 1) : 2.0 * here * there);
        const int i = drawn(&r, here), j = drawn(&r, one == other ? there - 1 : there);
        u = at > before ? below_one((at - before) / all) : 0;
        return by_pair(w, v, w->order[from + i], w->order[w->start[other] + j + (one == other && j >= i)], drawn(&r, 2), pair_bound(w, one, other), u, 1);
    }
    if (by == BY_BARE || by == BY_WALKS || by == BY_SQUARES) {
        const int32_t start = w->order[drawn(&r, by == BY_BARE ? w->start[1 - LOWEST] : w->m)];
        t[0] = drawn(&r, on);
        t[1] = drawn(&r, on);
        return by == BY_BARE ? by_bare(w, v, start, drawn(&r, 3), t, u, 1) : by == BY_WALKS ? by_walk(w, v, start, t, u, 1) : by_square(w, v, start, t, u, 1);
    }
    if (by == BY_CROWDS) {
        double crowds = 0;
        for (int d = 5; d <= MOST_LINKS; d++) crowds += (double)w->with_links[d] * d * (d - 4);
        crowds *= u;
        int d = 5;
        double here;
        while (crowds >= (here = (double)w->with_links[d] * d * (d - 4)) && d < MOST_LINKS) { crowds -= here; d++; }
        while (w->with_links[d] == 0) d--;
        here = (double)w->with_links[d] * d * (d - 4);
        const spot h = marked_at(w->with + d, drawn(&r, w->with[d].count));
        const int at = drawn(&r, 4), in = drawn(&r, d), rank = 3 + drawn(&r, d - 4);
        for (int i = 0; i < 3; i++) t[i] = drawn(&r, on);
        return by_crowd(w, v, h, at, in, rank, t, below_one(crowds / here), 1);
    }
    if (by == FAR_ADDS) {
        const double before = far_adds(w, pick, &one, &other), here = (double)w->with_links[one], there = (double)w->with_links[other];
        const double all = w->add[turn(w->edge + w->step[one] + w->step[other])] * (one == other ? here * (here - 1) / 2 : here * there);
        v->a = node_with(w, one, &r);
        do v->b = node_with(w, other, &r); while (v->b == v->a);
        return link_told(w, v, pick > before ? below_one((pick - before) / all) : 0, 1, APART);
    }
    const int32_t e = delete_drawn(w, r);
    v->a = e >> 3;
    v->k = e & 7;
    v->c = v->d = 0;
    link_dropped(w, v);
    return 1;
}

static inline __m512i bytes_at(const World *w, __m512i place, int offset) { return _mm512_i32gather_epi32(place, (const char *)w->at + offset, 1); }

static inline __m512i held_corner(__m512i corners, __m512i i, __m512i j) {
    const __m512i high = _mm512_max_epi32(i, j), low = _mm512_min_epi32(i, j), one = _mm512_set1_epi32(1);
    const __m512i pair = _mm512_add_epi32(_mm512_srli_epi32(_mm512_madd_epi16(high, _mm512_sub_epi32(high, one)), 1), low);
    return _mm512_and_si512(_mm512_srlv_epi32(corners, _mm512_add_epi32(pair, _mm512_add_epi32(pair, pair))), _mm512_set1_epi32(7));
}

typedef struct { int32_t start[AT_ONCE], end[AT_ONCE], second[AT_ONCE], third[AT_ONCE], gain[AT_ONCE], sum[AT_ONCE], other[AT_ONCE]; uint32_t sure; } __attribute__((aligned(64))) Look;

static inline int corner_in(uint32_t corners, int i, int j) { return corners >> 3 * (i < j ? two(j) + i : two(i) + j) & 7; }

static inline int each_gain(const World *w, const Node *A, int k, const Node *C, int l, __m256i row_b, __m256i row_d, __m256i row_c, int sum, double *rate, int *count) {
    const __m512i rows = four_rows(w, A), others = _mm512_castsi256_si512(row_c);
    const __mmask16 kept = (__mmask16)~(0xfu << 4 * k);
    int gains = 0;
    for (int step = 1; step < 4; step++) {
        const int h = l ^ step;
        const __m512i x = _mm512_permutexvar_epi32(_mm512_set1_epi32(h), others);
        for (unsigned hit = _mm512_mask_cmpeq_epi32_mask(kept, rows, x); hit; hit &= hit - 1) {
            const int at = __builtin_ctz(hit), i = at >> 2;
            const spot y = A->to[i] >> 3;
            const int middle = node(w, y)->s[at & 3] - (_mm256_cmpeq_epi32_mask(row_b, _mm512_castsi512_si256(x)) != 0) - (_mm256_cmpeq_epi32_mask(row_d, _mm256_set1_epi32(y)) != 0);
            const int gain = 6 - middle - (A->s[i] - corner_in(A->corners, k, i)) - (C->s[h] - corner_in(C->corners, l, h));
            *rate += w->given_to[sum][gain < 0 ? 0 : gain];
            gains += gain;
            ++*count;
        }
    }
    return gains;
}

static int quickly(World *w, const Look *p, int i, Move *v, double whole_u) {
    const int32_t start = p->start[i], end = p->end[i];
    const spot a = start >> 3, c = end >> 3, y = p->second[i], x = p->third[i];
    const Node *A = node(w, a), *C = node(w, c);
    const int k = start & 7, l = end & 7, sum = p->sum[i];
    const spot b = A->to[k] >> 3, d = C->to[l] >> 3;
    const Node *B = node(w, b), *D = node(w, d);
    const __m256i row_b = row_of(w, b), row_c = row_of(w, c), row_d = row_of(w, d), row_a = row_of(w, a);
    const int barred = ((_mm256_cmpeq_epi32_mask(row_a, _mm256_set1_epi32(c)) | _mm256_cmpeq_epi32_mask(row_b, _mm256_set1_epi32(d))) != 0) | (a == d) | (b == c) | (b == d) | (a == c);
    if (barred) return -1;
    const int gain = p->gain[i] - 2 + (_mm256_cmpeq_epi32_mask(row_b, _mm256_set1_epi32(x)) != 0) + (_mm256_cmpeq_epi32_mask(row_d, _mm256_set1_epi32(y)) != 0);
    const double held = w->given_to[sum][gain < 0 ? 0 : gain];
    if (held <= whole_u) return -1;
    const int crossing = _mm256_cmpeq_epi32_mask(row_a, _mm256_set1_epi32(d)) != 0 && _mm256_cmpeq_epi32_mask(row_b, _mm256_set1_epi32(c)) != 0;
    if ((A->many | B->many | C->many | D->many) > 4 || k > 3 || l > 3 || crossing || (B->corners | D->corners) >> 31 || crowded(w, A) || crowded(w, B)) return 0;
    double rate = 0;
    int found = 0, others = 0;
    const int gains = each_gain(w, A, k, C, l, row_b, row_d, row_c, sum, &rate, &found) + each_gain(w, B, A->to[k] & 7, D, C->to[l] & 7, row_a, row_c, row_d, sum, &rate, &others);
    const double alone = weight_of(w, sum), u = whole_u / held;
    if (weight_of(w, sum + two(found) + two(others) - gains) - alone <= u * rate) return -1;
    v->a = a;
    v->k = k;
    v->c = c;
    v->l = l;
    given(w, v);
    return exchange_made(w, v, alone, rate, u, 1, BESIDE) > 0 ? 1 : -1;
}

static uint32_t worth_a_look(const World *w, const Draws *d, Look *p) {
    __m256i index[2], way[2];
    __m256 u[2], first_rate[2];
    uint32_t others = 0;
    const __m512d unit = _mm512_set1_pd(0x1p-53 * w->total), ways = _mm512_set1_pd(w->way[BY_PATHS]), part = _mm512_set1_pd(w->links_weighed / w->way[BY_PATHS]);
    const __m512d before = _mm512_broadcast_f64x4(_mm256_loadu_pd(w->group_before)), count = _mm512_broadcast_f64x4(_mm256_cvtepi32_pd(_mm_loadu_si128((const __m128i *)w->group_count)));
    const __m512d held = _mm512_broadcast_f64x4(_mm256_loadu_pd(w->group_links)), rates = _mm512_broadcast_f64x4(_mm256_loadu_pd(from_link));
    const __m512i first = _mm512_castsi128_si512(_mm_loadu_si128((const __m128i *)w->group_first));
    for (int i = 0; i < 2; i++) {
        const __m512d pick = _mm512_mul_pd(_mm512_cvtepu64_pd(_mm512_srli_epi64(_mm512_load_si512(d->bits[0] + 8 * i), 11)), unit);
        const __mmask8 ours = _mm512_cmp_pd_mask(pick, ways, _CMP_LT_OQ);
        others |= (uint32_t)(uint8_t)~ours << 8 * i;
        const __m512d links = _mm512_mul_pd(pick, part);
        __m512i g = _mm512_setzero_si512();
        for (int q = 0; q < 3; q++) g = _mm512_mask_add_epi64(g, _mm512_cmp_pd_mask(links, _mm512_set1_pd(w->group_until[q]), _CMP_GE_OQ), g, _mm512_set1_epi64(1));
        const __m512d x = _mm512_mul_pd(_mm512_mul_pd(_mm512_cvtepu64_pd(_mm512_srli_epi64(_mm512_load_si512(d->bits[1] + 8 * i), 12)), _mm512_set1_pd(0x1p-52)), _mm512_permutexvar_pd(g, count));
        const __m512d which = _mm512_floor_pd(x);
        const __m256i base = _mm512_castsi512_si256(_mm512_permutexvar_epi32(_mm512_castsi256_si512(_mm512_cvtepi64_epi32(g)), first));
        index[i] = _mm256_maskz_add_epi32(ours, base, _mm512_cvttpd_epi32(which));
        way[i] = _mm512_cvttpd_epi32(_mm512_mul_pd(_mm512_sub_pd(x, which), _mm512_set1_pd(PATHS)));
        u[i] = _mm512_cvtpd_ps(_mm512_div_pd(_mm512_sub_pd(links, _mm512_permutexvar_pd(g, before)), _mm512_permutexvar_pd(g, held)));
        first_rate[i] = _mm512_cvtpd_ps(_mm512_permutexvar_pd(g, rates));
    }
    const __m512i seven = _mm512_set1_epi32(7), one = _mm512_set1_epi32(1), byte = _mm512_set1_epi32(255), three = _mm512_set1_epi32(3), third = _mm512_set1_epi32(171), sixty_four = _mm512_set1_epi32(-8);
    __m512i on = _mm512_inserti64x4(_mm512_castsi256_si512(way[0]), way[1], 1);
    __m512i start = _mm512_i32gather_epi32(_mm512_inserti64x4(_mm512_castsi256_si512(index[0]), index[1], 1), w->order, 4);
    const __m512i across = _mm512_i32gather_epi32(_mm512_add_epi32(_mm512_slli_epi32(_mm512_and_si512(start, sixty_four), 1), _mm512_and_si512(start, seven)), w->at, 4);
    start = _mm512_mask_mov_epi32(start, _mm512_test_epi32_mask(on, one), across);
    on = _mm512_srli_epi32(on, 1);
    __m512i t[4];
    for (int i = 0; i < 4; i++) {
        const __m512i next = _mm512_srli_epi32(_mm512_madd_epi16(on, third), 9);
        t[i] = _mm512_sub_epi32(on, _mm512_madd_epi16(next, three));
        on = next;
    }
    __m512i place = _mm512_slli_epi32(_mm512_and_si512(start, sixty_four), 3), from = _mm512_and_si512(start, seven), squares[3], into[3], out[4], at_node[4];
    for (int i = 0; i < 4; i++) {
        const __m512i slot = _mm512_mask_add_epi32(t[i], _mm512_cmpge_epi32_mask(t[i], from), t[i], one);
        at_node[i] = place;
        out[i] = slot;
        if (i == 3) break;
        const __m512i link = bytes_at(w, _mm512_add_epi32(place, _mm512_slli_epi32(slot, 2)), 0);
        squares[i] = _mm512_and_si512(bytes_at(w, _mm512_add_epi32(place, slot), 48), byte);
        place = _mm512_slli_epi32(_mm512_and_si512(link, sixty_four), 3);
        from = into[i] = _mm512_and_si512(link, seven);
    }
    const __m512i first_slot = _mm512_and_si512(start, seven);
    const __m512i one_price = _mm512_srai_epi32(_mm512_slli_epi32(bytes_at(w, _mm512_add_epi32(at_node[0], _mm512_slli_epi32(first_slot, 1)), 32), 16), 16), other_price = _mm512_srai_epi32(_mm512_slli_epi32(bytes_at(w, _mm512_add_epi32(at_node[3], _mm512_slli_epi32(out[3], 1)), 32), 16), 16);
    const __m512i near_one = bytes_at(w, at_node[0], 60), near_other = bytes_at(w, at_node[3], 60);
    const __m512i one_corner = held_corner(near_one, first_slot, out[0]), other_corner = held_corner(near_other, out[3], into[2]);
    const __m512i middle = _mm512_max_epi32(_mm512_setzero_si512(), _mm512_sub_epi32(squares[1], _mm512_add_epi32(_mm512_min_epi32(one_corner, one), _mm512_min_epi32(other_corner, one))));
    __m512i gain = _mm512_sub_epi32(_mm512_sub_epi32(_mm512_set1_epi32(6), middle), _mm512_add_epi32(_mm512_sub_epi32(squares[0], one_corner), _mm512_sub_epi32(squares[2], other_corner)));
    gain = _mm512_max_epi32(gain, _mm512_setzero_si512());
    gain = _mm512_mask_mov_epi32(gain, _mm512_movepi32_mask(_mm512_or_si512(near_one, near_other)), _mm512_set1_epi32(6));
    const __m512i sum = _mm512_add_epi32(one_price, other_price);
    const __mmask16 possible = _mm512_cmplt_epu32_mask(_mm512_sub_epi32(sum, one), _mm512_set1_epi32(SUMS - 1));
    const __m512 most = _mm512_mask_i32gather_ps(_mm512_setzero_ps(), possible, _mm512_add_epi32(_mm512_slli_epi32(sum, 3), gain), w->most_given, 4);
    __m512 rate = _mm512_set1_ps((float)from_link[0]);
    for (int q = 1; q < 4; q++) rate = _mm512_mask_mov_ps(rate, _mm512_cmpgt_epi32_mask(other_price, _mm512_set1_epi32(q == 1 ? 2 : q == 2 ? 3 : 5)), _mm512_set1_ps((float)from_link[q]));
    rate = _mm512_add_ps(rate, _mm512_insertf32x8(_mm512_castps256_ps512(first_rate[0]), first_rate[1], 1));
    const __m512 aim = _mm512_mul_ps(rate, _mm512_insertf32x8(_mm512_castps256_ps512(u[0]), u[1], 1));
    const __m512i nodes = _mm512_set1_epi32(-64);
    _mm512_store_si512(p->start, start);
    _mm512_store_si512(p->end, _mm512_or_si512(_mm512_srli_epi32(at_node[3], 3), out[3]));
    _mm512_store_si512(p->second, _mm512_srli_epi32(_mm512_and_si512(at_node[1], nodes), 6));
    _mm512_store_si512(p->third, _mm512_srli_epi32(_mm512_and_si512(at_node[2], nodes), 6));
    _mm512_store_si512(p->sum, sum);
    _mm512_store_si512(p->gain, _mm512_sub_epi32(_mm512_sub_epi32(_mm512_set1_epi32(8), squares[1]), _mm512_add_epi32(_mm512_sub_epi32(squares[0], one_corner), _mm512_sub_epi32(squares[2], other_corner))));
    _mm512_store_si512(p->other, other_price);
    p->sure = _mm512_movepi32_mask(_mm512_or_si512(near_one, near_other)) ^ 0xffff;
    p->sure &= ~others;
    return others | _mm512_cmp_ps_mask(most, aim, _CMP_GT_OQ);
}

static void listed_afresh(World *w, const int32_t *given) {
    int count[CLASSES] = {0};
    for (int i = 0; i < w->m; i++) count[class_at(w->at[given[i] >> 3].price[given[i] & 7])]++;
    w->start[0] = w->lowest = 0;
    w->deletes_changed = 1;
    for (int c = 0; c < CLASSES; c++) w->start[c + 1] = w->start[c] + count[c];
    int next[CLASSES];
    memcpy(next, w->start, sizeof next);
    for (int i = 0; i < w->m; i++) placed(w, next[class_at(w->at[given[i] >> 3].price[given[i] & 7])]++, given[i]);
    memset(w->deletes, 0, sizeof w->deletes);
    memset(w->with_links, 0, sizeof w->with_links);
    for (int i = 0; i < w->m; i++) delete_counted(w, given[i] >> 3, other_side(w, given[i]) >> 3, w->at[given[i] >> 3].price[given[i] & 7], 1);
    for (spot x = 0; x < w->n; x++) marked_changed(w, x, w->at[x].many, 1);
}

static void world_closed(World *w) {
    if (!w) return;
    for (int d = 0; d <= SLOTS; d++) { free(w->with[d].bits); free(w->with[d].block); free(w->with[d].large); }
    free(w->at);
    free(w->order);
    free(w->pos);
    free(w->given);
    free(w);
}

static World *world_opened(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix) {
    World *w = cleared(sizeof *w);
    const size_t N = (size_t)n + 1;
    w->n = n;
    w->m = m;
    w->beta = beta;
    w->cold = cold;
    w->edge_given = edge;
    w->edge = (int)edge;
    w->turned[0] = w->turned[1] = -1;
    memcpy(w->mix, mix, sizeof w->mix);
    memcpy(w->step_given, step, sizeof w->step_given);
    for (int d = 0; d <= SLOTS; d++) w->step[d] = (int)step[d];
    for (int i = 0; i < TURNS; i++) {
        const double x = w->lost[i] = i == TURNS - 1 ? 0 : lost(w, i + LEAST_TURN);
        w->swap[i] = x < LEAST ? 0 : x < 1 ? x : 1;
        if (w->swap[i] > 0) w->last_swap = i + LEAST_TURN;
    }
    for (int sum = 1; sum < SUMS; sum++) for (int gain = 0; gain < SLOTS; gain++) {
        const int by = sum < 17 ? 1 : sum < 28 ? 2 : 3, under = sum - (by == 1 ? 2 : by == 2 ? 6 : 12);
        const double least = lost(w, gain ? sum - 2 : sum), share = gain <= by ? (gain && under <= 0) : under <= 0 ? 1 : (double)(gain - by) / under;
        const double held = share > least ? share : least;
        w->given_to[sum][gain] = held > 1 ? 1 : held < LEAST / 8 ? 0 : ceil(held * 0x1p45) * 0x1p-45;
        w->most_given[sum * SLOTS + gain] = (float)w->given_to[sum][gain] * 1.00001f;
    }
    w->at = cleared(N * sizeof(Node));
    for (int d = 0; d <= SLOTS; d++) w->with[d] = (Marked){cleared((N >> 6) * 8 + 128), cleared((N >> 9) * 4 + 64), cleared((N >> 15) * 4 + 64), 0};
    w->order = cleared(4 * ((size_t)n * SLOTS / 2 + 8));
    w->pos = cleared(4 * N * SLOTS);
    for (spot x = 0; x <= n; x++) for (int k = 0; k < SLOTS; k++) { hole(w, x, k); w->at[x].price[k] = NO_LINK; }
    for (int i = 0; i < m; i++) {
        const spot a = edges[2 * i], b = edges[2 * i + 1];
        const int k = w->at[a].many, j = w->at[b].many;
        if (k >= MOST_LINKS || j >= MOST_LINKS) { w->full = 1; return w; }
        w->at[a].many++;
        w->at[b].many++;
        w->at[a].to[k] = b * SLOTS + j;
        w->at[b].to[j] = a * SLOTS + k;
    }
    for (spot x = 0; x < n; x++) slots_sorted(w, x);
    Square q[SQUARES_MOST];
    unsigned shared;
    for (spot x = 0; x < n; x++) for (int k = 0; k < w->at[x].many; k++) w->at[x].s[k] = (uint8_t)squares_on(w, x, k, next_to(w, x, k), back_of(w, x, k), q, &shared);
    for (spot x = 0; x < n; x++) for (int k = 0; k < w->at[x].many; k++) if (next_to(w, x, k) > x) {
        const int price = price_of_removal(w, x * SLOTS + k);
        if (price < -30000 || price > NO_LINK) { w->full = 1; return w; }
        price_set(w, x * SLOTS + k, price);
    }
    int32_t *given = cleared(4 * (size_t)(m + 1));
    for (int i = 0; i < m; i++) {
        const spot a = edges[2 * i] < edges[2 * i + 1] ? edges[2 * i] : edges[2 * i + 1], b = edges[2 * i] + edges[2 * i + 1] - a;
        given[i] = a * SLOTS + slot_of(w, a, b);
    }
    listed_afresh(w, given);
    free(given);
    return w;
}

static __thread World *open_world;
static __thread int one_by_one;

void gsd_draws_one_by_one(int on) { one_by_one = on; }

void gsd_draws_let_go(void) {
    world_closed(open_world);
    open_world = 0;
}

static World *world_for(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix) {
    World *w = open_world;
    if (!w || w->full || w->n != n || w->m != m || w->given_m != m || w->beta != beta || w->cold != cold || w->edge_given != edge || memcmp(w->mix, mix, sizeof w->mix) || memcmp(w->step_given, step, sizeof w->step_given)
        || !w->given || memcmp(w->given, edges, 8 * (size_t)m)) {
        gsd_draws_let_go();
        open_world = w = world_opened(n, m, edges, step, edge, beta, cold, mix);
    }
    return w;
}

static void edges_told(World *w, int32_t *edges) {
    for (int i = 0; i < w->m; i++) {
        edges[2 * i] = w->order[i] >> 3;
        edges[2 * i + 1] = other_side(w, w->order[i]) >> 3;
    }
}

static int same_afresh(const World *w) {
    int32_t *edges = cleared(8 * (size_t)w->m + 8);
    edges_told((World *)w, edges);
    World *f = world_opened(w->n, w->m, edges, w->step_given, w->edge_given, w->beta, w->cold, w->mix);
    int same = !f->full && !memcmp(f->start, w->start, sizeof w->start) && !memcmp(f->order, w->order, 4 * (size_t)w->m) && !memcmp(f->deletes, w->deletes, sizeof w->deletes) && !memcmp(f->with_links, w->with_links, sizeof w->with_links);
    for (spot x = 0; same && x < w->n; x++) {
        const Node *a = f->at + x, *b = w->at + x;
        same = a->many == b->many && !memcmp(a->to, b->to, sizeof a->to) && !b->fresh && !b->ring;
        same = same && (!w->close || b->corners == corners_of(w, x));
        for (int k = 0; same && k < a->many; k++) same = a->price[k] == b->price[k] && a->s[k] == b->s[k] && (next_to(w, x, k) < x || w->order[w->pos[x * SLOTS + k]] == x * SLOTS + k);
    }
    for (int d = 0; same && d <= SLOTS; d++) same = f->with[d].count == w->with[d].count && !memcmp(f->with[d].bits, w->with[d].bits, 8 * ((size_t)w->n / 64 + 1)) && !memcmp(f->with[d].block, w->with[d].block, 4 * ((size_t)w->n / 512 + 1));
    world_closed(f);
    free(edges);
    return same;
}

static int64_t said(int64_t count, int64_t room, int32_t *who, double *what, const Move *v, double rate) {
    if (rate <= 0) return count;
    if (count < room) {
        const int32_t given[5] = {v->kind, v->a, v->b, v->kind == SWAPPED ? v->c : 0, v->kind == SWAPPED ? v->d : 0};
        memcpy(who + 5 * count, given, sizeof given);
        what[2 * count] = v->price;
        what[2 * count + 1] = rate;
    }
    return count + 1;
}

static int64_t every_move(World *w, int64_t room, int32_t *who, double *what, int *over) {
    int64_t count = 0;
    const int on = w->highest - 1;
    for (int i = 0; i < w->m; i++) for (int turned = 0; turned < 2; turned++) {
        const int32_t e = w->order[i], start = turned ? other_side(w, e) : e;
        const double each = w->share_swap * rate_from(w->at[e >> 3].price[e & 7]);
        for (int t = 0; t < 81; t++) {
            Move v = {0};
            const double chance = by_path(w, &v, start, (const int[4]){t % 3, t / 3 % 3, t / 9 % 3, t / 27}, 0, 0);
            count = said(count, room, who, what, &v, each * chance);
            if (chance > 1 + 1e-12) *over = 1;
        }
        if (!turned) for (int t = 0; t < on * on; t++) for (int way = 0; way < 5; way++) {
            Move v = {0};
            if (way < 3 && i >= w->start[1 - LOWEST]) continue;
            const int slots[2] = {t % on, t / on};
            const double chance = way < 3 ? by_bare(w, &v, e, way, slots, 0, 0) : way == 3 ? by_square(w, &v, e, slots, 0, 0) : by_walk(w, &v, e, slots, 0, 0);
            count = said(count, room, who, what, &v, (way < 3 ? w->each_add : way == 3 ? w->share_swap / 2 : w->walk_rate) * chance);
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
    for (int d = 5; d <= MOST_LINKS; d++) for (int i = 0; i < w->with[d].count; i++) for (int in = 0; in < d; in++) for (int rank = 3; rank < d - 1; rank++) for (int t = 0; t < 4 * on * on * on; t++) {
        Move v = {0};
        const double chance = by_crowd(w, &v, marked_at(w->with + d, i), t % 4, in, rank, (const int[3]){t / 4 % on, t / 4 / on % on, t / 4 / on / on}, 0, 0);
        count = said(count, room, who, what, &v, w->share_swap * from_link[0] * chance);
        if (chance > 1 + 1e-12) *over = 1;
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

static int by_list(World *w, Draws *d, Move *v, double *to, double target) {
    int64_t room = 1 << 14, count;
    int32_t *who = 0;
    double *what = 0;
    int over = 0;
    for (;; room = count) {
        free(who);
        free(what);
        who = malloc(sizeof(int32_t[5]) * (size_t)room);
        what = malloc(sizeof(double[2]) * (size_t)room);
        count = every_move(w, room, who, what, &over);
        if (count <= room) break;
    }
    double sum = 0;
    for (int64_t i = 0; i < count; i++) sum += what[2 * i + 1];
    int64_t at = count - 1;
    half_ahead(d, 0);
    if (sum > 0) {
        *to += floor(d->wait[0] * (sum < 1 ? -1 / log1p(-sum) : 0)) + 1;
        double pick = in_one(d->bits[0][0]) * sum;
        for (int64_t i = 0; i < count; i++) { if (pick < what[2 * i + 1]) { at = i; break; } pick -= what[2 * i + 1]; }
    }
    int32_t taken[5] = {0};
    if (count) memcpy(taken, who + 5 * at, sizeof taken);
    free(who);
    free(what);
    if (sum <= 0) return ENDED_AT_REST;
    if (*to > target) return ENDED_AT_TARGET;
    *v = (Move){.a = taken[1], .b = taken[2], .c = taken[3], .d = taken[4]};
    if (taken[0] == ADDED) link_told(w, v, 0, 1, ONE_TRY);
    else v->k = slot_of(w, v->a, v->b);
    if (taken[0] == DELETED) link_dropped(w, v);
    if (taken[0] == SWAPPED) {
        v->l = slot_of(w, v->c, v->d);
        given(w, v);
        exchange_made(w, v, 0, 1, 0, 1, BESIDE);
    }
    return -1;
}

int gsd_draws_run(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix, uint64_t key, int check, double target, int64_t most, int most_edges, double seconds, const char *stop_file,
                  int marks, const double *mark, double *seen, int32_t *log_who, double *log_what, int32_t *edges_out, int *m_out, double *at_out, double *energy_out, int64_t *events, double *most_chance, int64_t *kinds, int64_t *ways, int *ended) {
    World *w = world_for(n, m, edges, step, edge, beta, cold, mix);
    double last = *at_out, energy = 0, began = (double)clock() / CLOCKS_PER_SEC, polled = began;
    int64_t done = 0, watched = 0;
    int next = 0;
    *events = 0;
    *energy_out = 0;
    *most_chance = 0;
    if (!w->full) bounds(w);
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
        const double total = w->total, slower = total > 0 && total < 1 ? -1 / log1p(-total) : 0;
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
        const int64_t patience = 1000 * (int64_t)w->m + 5 * (int64_t)w->m * w->m + 1000;
        int64_t refused = 0;
        for (int found = 0; !found && *ended < 0;) {
            if (refused > patience) {
                const int why = by_list(w, &d, &v, &to, target);
                way = BY_LIST;
                w->tried[BY_LIST]++;
                if (why < 0) break;
                *ended = why;
                to = INFINITY;
                break;
            }
            if (stop_file && refused % (1 << 20) + AT_ONCE >= 1 << 20 && access(stop_file, F_OK) == 0) { *ended = ENDED_BY_STOP; to = last; break; }
            const int filtered = w->close && !w->singly, lanes = filtered ? AT_ONCE : AT_ONCE / 2;
            __m512d ahead[2] = {_mm512_setzero_pd(), _mm512_setzero_pd()};
            double wait[AT_ONCE] __attribute__((aligned(64)));
            for (int i = 0; 8 * i < lanes; i++) {
                half_ahead(&d, 8 * i);
                ahead[i] = _mm512_add_pd(_mm512_floor_pd(_mm512_mul_pd(_mm512_load_pd(d.wait + 8 * i), _mm512_set1_pd(slower))), _mm512_set1_pd(1));
                _mm512_store_pd(wait + 8 * i, ahead[i]);
            }
            const double whole = _mm512_reduce_add_pd(_mm512_add_pd(ahead[0], ahead[1]));
            int until = lanes;
            if (to + whole > target) { double sum = to; for (until = 0; until < lanes && sum + wait[until] <= target; until++) sum += wait[until]; }
            Look near;
            near.sure = 0;
            uint32_t look = (filtered ? worth_a_look(w, &d, &near) : 0xffff) & ((1u << until) - 1);
            int seen_to = 0;
            for (; look && !found && !w->full; look &= look - 1) {
                const int i = __builtin_ctz(look);
                if (!w->singly) w->tried[BY_PATHS] += i - seen_to;
                seen_to = i + 1;
                const double pick = (double)(d.bits[0][i] >> 11) * 0x1p-53 * total;
                int told = 0;
                if (near.sure >> i & 1) {
                    const double links = below_one(pick / w->way[BY_PATHS]) * w->links_weighed;
                    const int g = (links >= w->group_until[0]) + (links >= w->group_until[1]) + (links >= w->group_until[2]);
                    told = quickly(w, &near, i, &v, below_one((links - w->group_before[g]) / w->group_links[g]) * (from_link[g] + rate_from(near.other[i])));
                    if (told) { way = BY_PATHS; w->tried[BY_PATHS]++; }
                }
                found = told ? told > 0 : candidate(w, &v, pick, d.bits[1][i], &way) > 0;
            }
            refused += lanes;
            if (!found) {
                if (!w->singly) w->tried[BY_PATHS] += until - seen_to;
                seen_to = until;
            }
            if (seen_to == lanes) to += whole;
            else for (int i = 0; i < seen_to; i++) to += wait[i];
            if (!found && w->full) *ended = ENDED_FOR_ROOM;
            else if (!found && until < lanes) { *ended = ENDED_AT_TARGET; to = INFINITY; }
        }
        while (next < marks && mark[next] < to && mark[next] <= target) { seen[2 * next] = *ended >= 0 || v.kind == SWAPPED ? w->m : v.kind == ADDED ? w->m - 1 : w->m + 1; seen[2 * next + 1] = energy; next++; }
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
            const int close = !one_by_one && since > (w->close ? CLOSE_TO : CLOSE_FROM) * WATCHED;
            if (close && !w->close) for (spot x = 0; x < w->n; x++) node(w, x)->corners = corners_of(w, x);
            w->close = close;
        }
        if (!w->full) bounds(w);
        if (w->full) *ended = ENDED_FOR_ROOM;
        else if (check && !same_afresh(w)) { *ended = ENDED_WRONG; break; }
    }
    *events = done;
    *at_out = last;
    *energy_out = energy;
    *most_chance = w->total;
    *m_out = w->m;
    for (int i = 0; i < WAYS; i++) { ways[i] = w->tried[i]; ways[WAYS + i] = w->taken[i]; }
    edges_told(w, edges_out);
    w->given = realloc(w->given, 8 * (size_t)w->m + 8);
    memcpy(w->given, edges_out, 8 * (size_t)w->m);
    w->given_m = w->m;
    if (*ended < 0 || w->full) gsd_draws_let_go();
    return 0;
}

int64_t gsd_draws_told(int n, int m, const int32_t *edges, const double *step, double edge, double beta, int cold, const double *mix, int64_t room, int32_t *who, double *what, double *most_chance) {
    World *w = world_opened(n, m, edges, step, edge, beta, cold, mix);
    int over = 0;
    if (!w->full) bounds(w);
    *most_chance = w->total;
    if (w->full) { world_closed(w); return -1; }
    const int64_t count = every_move(w, room, who, what, &over);
    world_closed(w);
    return over ? -2 : count;
}
