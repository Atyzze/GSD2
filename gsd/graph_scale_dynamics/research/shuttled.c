#include "quiet_moves.c"

typedef Graph Engine;

#include "way_out.c"

typedef struct { Seen seen; uint64_t *name; } Kept;

static void graph_here(const Engine *g, const uint64_t **row, uint64_t *name, int *m) {
    *row = g->row;
    *name = g->name;
    *m = g->m;
}

static whole total_here(Engine *g) {
    whole total;
    summed(g, &total);
    return total;
}

static void *held_here(Engine *g, long *weight) {
    size_t moves = (size_t)g->count + 1, edges = (size_t)g->m + 1;
    Kept *kept = malloc(sizeof *kept);
    kept->seen = (Seen){.name = g->name, .m = g->m, .summed_at = g->summed_at, .likened = g->likened, .count = g->count, .least = g->least, .moves = malloc(sizeof(Move) * moves), .touched = malloc(sizeof(Touched) * moves),
                        .bucket_in = malloc(moves), .edge = malloc(sizeof(int[2]) * edges), .loss = malloc(sizeof(double[TERMS]) * edges), .drop = malloc(sizeof(double) * edges), .alike = malloc(sizeof(int) * edges)};
    Seen *held = &kept->seen;
    memcpy(held->moves, g->moves, sizeof(Move) * (size_t)g->count);
    memcpy(held->touched, g->touched, sizeof(Touched) * (size_t)g->count);
    memcpy(held->bucket_in, g->bucket_in, (size_t)g->count);
    memcpy(held->bucket, g->bucket, sizeof g->bucket);
    memcpy(held->alike, g->alike, sizeof(int) * (size_t)g->m);
    memcpy(held->edge, g->edge, sizeof(int[2]) * (size_t)g->m);
    memcpy(held->loss, g->loss, sizeof(double[TERMS]) * (size_t)g->m);
    memcpy(held->drop, g->drop, sizeof(double) * (size_t)g->m);
    kept->name = malloc(8 * moves);
    *weight = 0;
    for (long k = 0; k < g->count; k++) {
        kept->name[k] = g->moves[k].name;
        *weight += g->moves[k].chance > 0 ? EACH_MOVE : 0;
    }
    return kept;
}

static void held_let_go(void *held) {
    Kept *kept = held;
    Seen *s = &kept->seen;
    free(s->moves); free(s->touched); free(s->bucket_in); free(s->alike); free(s->edge); free(s->loss); free(s->drop);
    free(kept->name);
    free(kept);
}

static whole share_of(Engine *g, const Stand *s, const Move *move) {
    (void)g;
    const Kept *kept = s->held;
    for (long k = 0; k < kept->seen.count; k++) if (kept->name[k] == move->name) {
        double w = kept->seen.moves[k].chance;
        return w > 0 ? (whole)(w * ONE) : 0;
    }
    return 0;
}

static Move picked_beside(Engine *g, const Stand *s, whole pick) {
    (void)g;
    const Kept *kept = s->held;
    const Seen *held = &kept->seen;
    unsigned in = 0;
    for (whole here; in < BUCKETS - 1; in++, pick -= here) {
        here = held->bucket[in];
        for (int k = 0; k < s->links; k++) if (s->link[k].share && bucket_of(s->link[k].name) == in) here -= s->link[k].share;
        if (pick < here) break;
    }
    long count = 0, room = 0, i = 0;
    Named *those = 0;
    for (const uint8_t *from = held->bucket_in, *end = from + held->count, *found; from < end && (found = memchr(from, (int)in, (size_t)(end - from))); from = found + 1) {
        long j = found - held->bucket_in;
        if (held->moves[j].chance <= 0 || linked_by(s, kept->name[j])) continue;
        if (count == room) those = realloc(those, sizeof *those * (size_t)(room = 2 * room + 256));
        those[count++] = (Named){kept->name[j], j};
    }
    qsort(those, (size_t)count, sizeof *those, by_name);
    for (; i < count - 1; i++) {
        whole w = (whole)(held->moves[those[i].at].chance * ONE);
        if (pick < w) break;
        pick -= w;
    }
    Move found = held->moves[those[i].at];
    free(those);
    return found;
}

static void taken_up(Engine *g, const Stand *s) {
    const Seen *held = &((const Kept *)s->held)->seen;
    if (g->name == s->graph) return;
    for (int u = 0; u < g->n; u++) for (int w = 0; w < g->words; w++) for (uint64_t apart = g->row[(size_t)u * g->words + w] ^ s->row[(size_t)u * g->words + w]; apart; apart &= apart - 1) {
        int v = 64 * w + __builtin_ctzll(apart);
        if (u < v) commit(g, u, v);
    }
    Seen *own = g->seen;
    int kept = g->kept;
    Seen lent = *held;
    g->seen = &lent;
    g->kept = 1;
    g->m = held->m;
    recalled(g);
    g->seen = own;
    g->kept = kept;
}

static int went_on(Engine *g, const Stand *from, const Move *v, Heed *heed) {
    taken_up(g, from);
    memset(g->hit, 0, g->n);
    if (v->kind == TOGGLE) {
        int linked = has(g, v->a, v->b);
        touch(g, v->a, v->b);
        commit(g, v->a, v->b);
        touch(g, v->a, v->b);
        if (linked) {
            int j = find(g, v->a, v->b), last = g->m - 1;
            g->edge[j][0] = g->edge[last][0];
            g->edge[j][1] = g->edge[last][1];
            memcpy(g->loss[j], g->loss[last], sizeof g->loss[j]);
            g->drop[j] = g->drop[last];
            g->alike[j] = g->alike[last];
            g->m--;
        } else {
            g->edge[g->m][0] = v->a;
            g->edge[g->m++][1] = v->b;
        }
    } else {
        touch(g, v->a, v->b);
        touch(g, v->c, v->d);
        int j = find(g, v->a, v->b), k = find(g, v->c, v->d);
        commit(g, v->a, v->b);
        commit(g, v->c, v->d);
        commit(g, v->a, v->c);
        commit(g, v->b, v->d);
        g->edge[j][0] = v->a; g->edge[j][1] = v->c;
        g->edge[k][0] = v->b; g->edge[k][1] = v->d;
        touch(g, v->a, v->c);
        touch(g, v->b, v->d);
    }
    return !rebuild(g, most_kept(g) < g->least, heed);
}

int gsd_shuttled_run(int n, int m, const int *edges, const double *coupling, const double *degree_change, const double *degree_size, double beta, int cold, const double *mix, double locality, uint64_t key, int remembered,
                     int64_t bytes, double target, double goal, int64_t most, int most_edges, double seconds, const char *stop_file, double *tally, int *edges_out, int *m_out, double *last, double *energy_out, int64_t *exits,
                     double *gone, int64_t *told, int *ended) {
    double began = (double)clock() / CLOCKS_PER_SEC;
    Heed heed = {0, 0, began, stop_file, 0};
    Graph *g = opened(n, m, edges, coupling, degree_change, degree_size, beta, cold, mix, locality, key);
    Trap *t = trap_made(g, n, g->words, remembered, bytes, key);
    *ended = rebuild(g, 1, &heed) ? ENDED_BY_STOP : -1;
    shuttled(t, &(Asked){target, goal, seconds, last, energy_out, gone, tally, most, exits, told, most_edges, edges_out, m_out, ended, &heed, began});
    trap_unmade(t);
    closed(g);
    return 0;
}

void gsd_shuttled_draws(uint64_t key, int kind, double one, double two, double three, long count, double *out) {
    Dice d = {mixed(key), 0, 0, 0};
    for (long i = 0; i < count; i++) out[i] = kind == 0 ? binomial(&d, one, two) : kind == 1 ? poisson(&d, one) : misses(&d, one, two, three);
}
