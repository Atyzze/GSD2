#include "sheet_moves.c"

typedef Sheet Engine;

#include "way_out.c"

static void graph_here(const Engine *e, const uint64_t **row, uint64_t *name, int *m) {
    *row = e->row[0];
    *name = e->name;
    *m = e->m;
}

static whole total_here(Engine *e) {
    whole total;
    sheet_summed(e, &total);
    return total;
}

static void *copied(const void *from, size_t bytes, size_t beyond) {
    if (!from) return 0;
    char *to = malloc(bytes + beyond);
    memcpy(to, from, bytes);
    memset(to + bytes, 0, beyond);
    return to;
}

static void *held_here(Engine *e, long *weight) {
    const Held *h = e->on;
    Held *kept = malloc(sizeof *kept);
    size_t count = (size_t)h->count;
    *kept = *h;
    kept->who = h->narrow ? 0 : copied(h->who, 4 * count, 64);
    kept->what = h->narrow ? 0 : copied(h->what, 4 * count, 64);
    kept->code = h->narrow ? copied(h->code, 2 * count, 64) : 0;
    kept->price = h->narrow ? copied(h->price, 2 * count, 64) : 0;
    kept->in = copied(h->in, count, 64);
    kept->segment = h->narrow ? copied(h->segment, 4 * (size_t)(e->m + 1), 8) : 0;
    kept->ends = h->narrow ? copied(h->ends, 2 * (size_t)e->m, 8) : 0;
    *weight = EACH_MOVE * h->count;
    return kept;
}

static void held_let_go(void *held) {
    Held *h = held;
    free(h->who); free(h->what); free(h->code); free(h->price); free(h->in); free(h->segment); free(h->ends);
    free(h);
}

static void with_links(Engine *e, int m) {
    if (e->now_at == m + 1) return;
    e->law.m = m;
    e->now = shares(&e->law);
    e->now_at = m + 1;
}

static whole share_told(Engine *e, const Stand *s, const Told *t) {
    int way = t->swap ? SWAPS : s->row[(size_t)t->a * (NODES / 64) + (t->b >> 6)] >> (t->b & 63) & 1 ? DELETES : ADDS;
    return joined_up(weight_of(e, way, t->id));
}

static uint64_t name_told(const Told *t) {
    return t->swap ? 1ull << 63 | (uint64_t)t->a << 48 | (uint64_t)t->b << 32 | (uint64_t)t->c << 16 | (uint64_t)t->d : (uint64_t)t->a << 16 | (uint64_t)t->b;
}

typedef struct { uint64_t name; Told told; } Choice;

static int by_choice(const void *a, const void *b) {
    uint64_t x = ((const Choice *)a)->name, y = ((const Choice *)b)->name;
    return (x > y) - (x < y);
}

static long in_bucket(const Held *h, unsigned in, Choice **those, long *room) {
    long count = 0;
    int j = 0;
    __m512i wanted = _mm512_set1_epi8((char)in);
    for (long from = 0; from < h->count; from += 64) for (uint64_t found = _mm512_cmpeq_epi8_mask(wanted, _mm512_loadu_si512(h->in + from)); found; found &= found - 1) {
        long i = from + __builtin_ctzll(found);
        if (i >= h->count) break;
        j = segment_of(h, i, j);
        if (count == *room) *those = realloc(*those, sizeof **those * (size_t)(*room = 2 * *room + 256));
        Told t = told_of(h, i, j);
        (*those)[count++] = (Choice){name_told(&t), t};
    }
    return count;
}

static Choice *choices;
static long choice_room;

static whole share_of(Engine *e, const Stand *s, const Move *move) {
    long count = in_bucket(s->held, bucket_of(move->name), &choices, &choice_room);
    for (long i = 0; i < count; i++) if (choices[i].name == move->name) {
        with_links(e, s->m);
        return share_told(e, s, &choices[i].told);
    }
    return 0;
}

static Move picked_beside(Engine *e, const Stand *s, whole pick) {
    const Held *h = s->held;
    unsigned in = 0;
    for (whole here; in < BUCKETS - 1; in++, pick -= here) {
        here = h->bucket[in];
        for (int k = 0; k < s->links; k++) if (s->link[k].share && bucket_of(s->link[k].name) == in) here -= s->link[k].share;
        if (pick < here) break;
    }
    long count = in_bucket(h, in, &choices, &choice_room), left = 0, i = 0;
    for (long k = 0; k < count; k++) if (!linked_by(s, choices[k].name)) choices[left++] = choices[k];
    qsort(choices, (size_t)left, sizeof *choices, by_choice);
    with_links(e, s->m);
    for (; i < left - 1; i++) {
        whole w = share_told(e, s, &choices[i].told);
        if (pick < w) break;
        pick -= w;
    }
    Told t = choices[i].told;
    return (Move){.kind = t.swap ? SWAP : TOGGLE, .a = t.a, .b = t.b, .c = t.c, .d = t.d, .change = value_of(e, t.id)};
}

static int went_on(Engine *e, const Stand *from, const Move *v, Heed *heed) {
    memcpy(e->row, from->row, 8 * (size_t)e->n * (NODES / 64));
    e->name = from->graph;
    e->m = from->m;
    if (v->kind == TOGGLE) {
        int linked = joined(e, v->a, v->b);
        change_link(e, v->a, v->b);
        e->m += linked ? -1 : 1;
    } else {
        change_link(e, v->a, v->b);
        change_link(e, v->c, v->d);
        change_link(e, v->a, v->c);
        change_link(e, v->b, v->d);
    }
    int ids = e->ids;
    e->now_at = e->kept = 0;
    if (!arrived(e, heed)) return 0;
    return e->ids < ids ? 2 : 1;
}

int gsd_shuttled_run(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix, double locality, uint64_t key, int remembered,
                     int64_t bytes, double target, double goal, int64_t most, int most_edges, double seconds, const char *stop_file, double *tally, int *edges_out, int *m_out, double *last, double *energy_out, int64_t *exits,
                     double *gone, int64_t *told, int *ended) {
    double began = (double)clock() / CLOCKS_PER_SEC;
    Heed heed = {0, 0, began, stop_file, 0};
    Sheet *e = set_up(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, &heed);
    if (!e) {
        *ended = ENDED_BY_STOP;
        *m_out = m;
        memcpy(edges_out, edges, sizeof(int[2]) * (size_t)m);
        return 0;
    }
    Trap *t = trap_made(e, n, NODES / 64, remembered, bytes, key);
    *ended = -1;
    shuttled(t, &(Asked){target, goal, seconds, last, energy_out, gone, tally, most, exits, told, most_edges, edges_out, m_out, ended, &heed, began});
    trap_unmade(t);
    gsd_sheet_let_go();
    return 0;
}
