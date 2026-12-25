enum { ENDED_AT_GOAL = ENDED_BY_STOP + 1, EACH_MOVE = 96 };

#if defined(__x86_64__) && defined(__GLIBC__)
#define ON_ANY_PROCESSOR __attribute__((target_clones("avx512f", "avx2", "default")))
#else
#define ON_ANY_PROCESSOR
#endif

typedef double lane __attribute__((vector_size(64)));
typedef struct { uint64_t key, count; double held; int holds; } Dice;
typedef struct { int to; whole share, back; uint64_t name; } Link;
typedef struct { uint64_t *row, graph; int m, links, room; Link *link; whole total, out; double energy; long used, weight; void *held; } Stand;
typedef struct { Engine *g; Stand *stand; int n, wide, held, most, words; long bytes, room, used, drawn_again, thinned; double *low, *up, *keep, *turn, *leave, *part, *tree, *visits, *arrive, *depart, *leaving, *share; uint64_t *arrived, *departed; Dice dice; } Trap;

static void graph_here(const Engine *g, const uint64_t **row, uint64_t *name, int *m);
static whole total_here(Engine *g);
static void *held_here(Engine *g, long *weight);
static void held_let_go(void *held);
static whole share_of(Engine *g, const Stand *s, const Move *move);
static Move picked_beside(Engine *g, const Stand *s, whole pick);
static int went_on(Engine *g, const Stand *from, const Move *move, Heed *heed);

static double uniform(Dice *d) {
    if (d->holds) { d->holds = 0; return d->held; }
    double u[2];
    philox(d->key, d->count++, u);
    d->held = u[1];
    d->holds = 1;
    return u[0];
}

static double normal(Dice *d) {
    double r = sqrt(-2 * log(uniform(d))), angle = 6.283185307179586477 * uniform(d);
    return r * cos(angle);
}

static double stirling_error(double n) {
    if (n <= 15) return lgamma(n + 1) - (n + 0.5) * log(n) + n - 0.918938533204672741780329736406;
    double q = n * n;
    return (1.0 / 12 - (1.0 / 360 - (1.0 / 1260 - (1.0 / 1680 - 1.0 / 1188 / q) / q) / q) / q) / n;
}

static double deviance(double x, double mean) {
    if (fabs(x - mean) < 0.1 * (x + mean)) {
        double v = (x - mean) / (x + mean), s = (x - mean) * v, e = 2 * x * v;
        v *= v;
        for (int j = 1; j < 1000; j++) {
            e *= v;
            double next = s + e / (2 * j + 1);
            if (next == s) return next;
            s = next;
        }
    }
    return x * log(x / mean) + mean - x;
}

static double log_poisson(double k, double mean) {
    if (k == 0) return -mean;
    return -stirling_error(k) - deviance(k, mean) - 0.5 * log(6.283185307179586477 * k);
}

static double log_binomial(double k, double n, double p) {
    if (k == 0) return n * log1p(-p);
    if (k == n) return n * log(p);
    return stirling_error(n) - stirling_error(k) - stirling_error(n - k) - deviance(k, n * p) - deviance(n - k, n * (1 - p)) + 0.5 * log(n / (6.283185307179586477 * k * (n - k)));
}

static double poisson(Dice *d, double mean) {
    if (mean <= 0) return 0;
    if (mean < 10) {
        for (;;) {
            double u = uniform(d), p = exp(-mean), k = 0;
            while (u > p && k < 200) { u -= p; p *= mean / ++k; }
            if (k < 200) return k;
        }
    }
    double root = sqrt(mean), b = 0.931 + 2.53 * root, a = -0.059 + 0.02483 * b, over = 1.1239 + 1.1328 / (b - 3.4), quick = 0.9277 - 3.6224 / (b - 2);
    for (;;) {
        double u = uniform(d) - 0.5, v = uniform(d), us = 0.5 - fabs(u), k = floor((2 * a / us + b) * u + mean + 0.43);
        if (us >= 0.07 && v <= quick) return k;
        if (k < 0 || (us < 0.013 && v > us)) continue;
        if (log(v * over / (a / (us * us) + b)) <= log_poisson(k, mean)) return k;
    }
}

static double binomial(Dice *d, double n, double p) {
    if (n <= 0 || p <= 0) return 0;
    if (p >= 1) return n;
    if (p > 0.5) return n - binomial(d, n, 1 - p);
    if (n * p < 10) {
        double ratio = p / (1 - p), top = (n + 1) * ratio, none = exp(n * log1p(-p));
        for (;;) {
            double u = uniform(d), q = none, k = 0;
            while (u > q && k < 200 && k <= n) { u -= q; k++; q *= top / k - ratio; }
            if (k < 200 && k <= n) return k;
        }
    }
    double spread = sqrt(n * p * (1 - p)), b = 1.15 + 2.53 * spread, a = -0.0873 + 0.0248 * b + 0.01 * p, middle = n * p + 0.5, quick = 0.92 - 4.2 / b, over = (2.83 + 5.1 / b) * spread;
    double top = log_binomial(floor((n + 1) * p), n, p);
    for (;;) {
        double u = uniform(d) - 0.5, v = uniform(d), us = 0.5 - fabs(u), k = floor((2 * a / us + b) * u + middle);
        if (us >= 0.07 && v <= quick) return k;
        if (k < 0 || k > n) continue;
        if (log(v * over / (a / (us * us) + b)) <= log_binomial(k, n, p) - top) return k;
    }
}

static double gamma_of(Dice *d, double shape) {
    double w = shape - 1.0 / 3, c = 1 / sqrt(9 * w);
    for (;;) {
        double x = normal(d), t = 1 + c * x;
        if (t <= 0) continue;
        t = t * t * t;
        if (log(uniform(d)) < 0.5 * x * x - deviance(w, w * t)) return w * t;
    }
}

static double misses(Dice *d, double hits, double hit, double miss) {
    if (hits <= 0 || miss <= 0) return 0;
    if (hits <= 6) {
        double found = 0, each = miss < 0.5 ? log(miss) : log1p(-hit);
        for (int i = 0; i < (int)hits; i++) found += floor(log(uniform(d)) / each);
        return found;
    }
    return poisson(d, gamma_of(d, hits) * miss / hit);
}

ON_ANY_PROCESSOR static double dot(const double *a, const double *b, int n) {
    lane sum[2] = {{0}, {0}}, x, y;
    int i = 0;
    for (; i + 16 <= n; i += 16) for (int k = 0; k < 2; k++) {
        memcpy(&x, a + i + 8 * k, sizeof x);
        memcpy(&y, b + i + 8 * k, sizeof y);
        sum[k] += x * y;
    }
    sum[0] += sum[1];
    double found = 0;
    for (int k = 0; k < 8; k++) found += sum[0][k];
    for (; i < n; i++) found += a[i] * b[i];
    return found;
}

ON_ANY_PROCESSOR static void times(double *to, const double *a, const double *b, int n) { for (int i = 0; i < n; i++) to[i] = a[i] * b[i]; }

static double *low_of(const Trap *t, int i) { return t->low + (size_t)i * t->most; }
static double *up_of(const Trap *t, int j) { return t->up + (size_t)j * t->most; }

static void count_in(Trap *t, int arrives, int m, int other, double count) {
    double *table = arrives ? t->arrive : t->depart;
    uint64_t *marks = arrives ? t->arrived : t->departed;
    table[(size_t)m * t->most + other] += count;
    marks[(size_t)m * t->words + (other >> 6)] |= 1ull << (other & 63);
}

static void via(Trap *t, int m, int from, int to, double count) {
    count_in(t, 1, m, from, count);
    if (to < 0) t->leaving[m] += count;
    else count_in(t, 0, m, to, count);
}

static void among(Trap *t, double count, int lo, int hi, int at, int from, int to) {
    while (count > 0 && lo < hi) {
        int middle = (lo + hi) / 2;
        double left = t->tree[2 * at], right = t->tree[2 * at + 1], here = right <= 0 ? count : left <= 0 ? 0 : binomial(&t->dice, count, left / (left + right));
        among(t, here, lo, middle, 2 * at, from, to);
        count -= here;
        lo = middle + 1;
        at = 2 * at + 1;
    }
    if (count > 0) via(t, lo, from, to, count);
}

static double summed_up(Trap *t, int lo, int hi, int at) {
    if (lo == hi) return t->tree[at] = t->part[lo];
    int middle = (lo + hi) / 2;
    double left = summed_up(t, lo, middle, 2 * at), right = summed_up(t, middle + 1, hi, 2 * at + 1);
    return t->tree[at] = left + right;
}

static double split(Trap *t, double count, int r, const double *a, const double *b, double direct, int from, int to) {
    if (count <= 0) return 0;
    if (r == 0) return count;
    times(t->part, a, b, r);
    if (count <= 4) {
        double all = direct, straight = 0;
        for (int m = 0; m < r; m++) all += t->part[m];
        for (int k = 0; k < (int)count; k++) {
            double u = uniform(&t->dice) * all - direct;
            int found = -1;
            if (u >= 0 || direct <= 0) for (int m = r - 1; m >= 0; m--) if (t->part[m] > 0) {
                found = m;
                if ((u -= t->part[m]) < 0) break;
            }
            if (found < 0) straight++;
            else via(t, found, from, to, 1);
        }
        return straight;
    }
    double through = summed_up(t, 0, r - 1, 1), straight = through <= 0 ? count : direct <= 0 ? 0 : binomial(&t->dice, count, direct / (direct + through));
    among(t, count - straight, 0, r - 1, 1, from, to);
    return straight;
}

static double part_of(whole share, whole total) { return (double)share / (double)total; }

static int joined_last(Trap *t, int r) {
    double *mine = low_of(t, r), *to_me = up_of(t, r);
    memset(mine, 0, sizeof(double) * (size_t)t->most);
    memset(to_me, 0, sizeof(double) * (size_t)t->most);
    Stand *s = t->stand + r;
    whole out = s->out;
    int nearest = r;
    for (int k = 0; k < s->links; k++) {
        const Link *w = s->link + k;
        if (w->to < r) {
            mine[w->to] = part_of(w->share, s->total);
            to_me[w->to] = part_of(w->back, t->stand[w->to].total);
            if (w->to < nearest) nearest = w->to;
        } else if (w->to > r) out += w->share;
    }
    for (int m = nearest; m < r; m++) mine[m] += dot(mine + nearest, up_of(t, m) + nearest, m - nearest);
    for (int m = nearest; m < r; m++) to_me[m] = (to_me[m] + dot(low_of(t, m) + nearest, to_me + nearest, m - nearest)) / t->keep[m];
    t->turn[r] = dot(mine, to_me, r);
    for (int m = nearest; m < r; m++) {
        const Stand *one = t->stand + m;
        whole left = one->out;
        for (int k = 0; k < one->links; k++) if (one->link[k].to > r) left += one->link[k].share;
        t->leave[m] = (part_of(left, one->total) + dot(low_of(t, m), t->leave, m)) / t->keep[m];
    }
    t->keep[r] = part_of(out, s->total) + dot(mine, t->leave, r);
    t->leave[r] = 1;
    return t->keep[r] > 0;
}

static uint32_t code_of(const Stand *s, int n) {
    uint32_t code = 0;
    for (int a = 0, place = 0; a < n; a++) for (int b = a + 1; b < n; b++, place++) code |= (uint32_t)(s->row[a] >> b & 1) << place;
    return code;
}

ON_ANY_PROCESSOR static int rows_apart(const uint64_t *x, const uint64_t *y, int n, int wide) {
    int apart = 0;
    if (wide == 1) for (int u = 0; u < n; u++) apart += x[u] != y[u];
    else for (int u = 0; u < n; u++) {
        uint64_t found = 0;
        for (int w = 0; w < wide; w++) found |= x[u * wide + w] ^ y[u * wide + w];
        apart += found != 0;
    }
    return apart;
}

static int beside_one(const Trap *t, const Stand *one, const Stand *other, Move *go, Move *back) {
    int off[2][2], on[2][2], offs = 0, ons = 0;
    if (one->m - other->m > 1 || other->m - one->m > 1) return 0;
    const uint64_t *x = one->row, *y = other->row;
    if (rows_apart(x, y, t->n, t->wide) > 4) return 0;
    for (int u = 0; u < t->n; u++) for (int w = 0; w < t->wide; w++) {
        uint64_t apart = x[(size_t)u * t->wide + w] ^ y[(size_t)u * t->wide + w];
        for (; apart; apart &= apart - 1) {
            int v = 64 * w + __builtin_ctzll(apart);
            if (v < u) continue;
            int was = (int)(x[(size_t)u * t->wide + w] >> (v & 63) & 1);
            if ((was ? offs : ons) == 2) return 0;
            int *pair = was ? off[offs++] : on[ons++];
            pair[0] = u;
            pair[1] = v;
        }
    }
    if (offs + ons == 1) {
        int *pair = offs ? off[0] : on[0];
        *go = *back = (Move){.a = pair[0], .b = pair[1], .kind = TOGGLE};
        go->name = back->name = name_of(go);
        return 1;
    }
    if (offs != 2 || ons != 2) return 0;
    int a = off[0][0], b = off[0][1], c = off[1][0], d = off[1][1];
    for (int f = 0; f < 2; f++, c = off[1][1], d = off[1][0]) {
        uint64_t first = pair_of(a, c), second = pair_of(b, d), p = pair_of(on[0][0], on[0][1]), q = pair_of(on[1][0], on[1][1]);
        if ((first == p && second == q) || (first == q && second == p)) {
            *go = (Move){.a = a, .b = b, .c = c, .d = d, .kind = SWAP};
            *back = (Move){.a = a, .b = c, .c = b, .d = d, .kind = SWAP};
            go->name = name_of(go);
            back->name = name_of(back);
            return 1;
        }
    }
    return 0;
}

static void link_to(Trap *t, int i, int to, uint64_t name, whole share, whole back) {
    Stand *s = t->stand + i;
    if (s->links == s->room) s->link = realloc(s->link, sizeof *s->link * (size_t)(s->room = 2 * s->room + 8));
    s->link[s->links++] = (Link){to, share, back, name};
    s->out -= share;
}

static int linked_by(const Stand *s, uint64_t name) {
    for (int k = 0; k < s->links; k++) if (s->link[k].share && s->link[k].name == name) return 1;
    return 0;
}

static void hold_graph(Trap *t, double energy, whole total) {
    int here = t->held++;
    Stand *s = t->stand + here;
    const uint64_t *row;
    size_t rows = 8 * (size_t)t->n * (size_t)t->wide;
    *s = (Stand){.total = total, .out = total, .energy = energy, .used = ++t->used};
    graph_here(t->g, &row, &s->graph, &s->m);
    s->row = malloc(rows);
    memcpy(s->row, row, rows);
    s->held = held_here(t->g, &s->weight);
    t->bytes += s->weight;
    Move go, back;
    for (int i = 0; i < here; i++) if (beside_one(t, t->stand + i, s, &go, &back)) {
        whole there = share_of(t->g, t->stand + i, &go), home = share_of(t->g, s, &back);
        if (!there && !home) continue;
        link_to(t, i, here, go.name, there, home);
        link_to(t, here, i, back.name, home, there);
    }
}

static void let_go_of(Stand *s) {
    held_let_go(s->held);
    free(s->row);
    free(s->link);
}

static int later_used(const void *a, const void *b) {
    long x = (*(Stand *const *)a)->used, y = (*(Stand *const *)b)->used;
    return (x < y) - (x > y);
}

static int thinned(Trap *t, int most, long room) {
    Stand **order = malloc(sizeof *order * (size_t)t->held);
    int *place = malloc(sizeof(int) * (size_t)t->held), left = 0, fits = 1;
    long bytes = 0;
    t->thinned++;
    for (int i = 0; i < t->held; i++) { order[i] = t->stand + i; place[i] = -1; }
    qsort(order, (size_t)t->held, sizeof *order, later_used);
    for (int k = 0; k < t->held && k < most && bytes + order[k]->weight <= room; k++) {
        bytes += order[k]->weight;
        place[order[k] - t->stand] = 0;
    }
    for (int i = 0; i < t->held; i++) if (!place[i]) place[i] = left++;
    for (int i = 0; i < t->held; i++) {
        Stand *s = t->stand + i;
        if (place[i] < 0) { let_go_of(s); continue; }
        int links = 0;
        for (int k = 0; k < s->links; k++) {
            Link w = s->link[k];
            if (place[w.to] < 0) { s->out += w.share; continue; }
            w.to = place[w.to];
            s->link[links++] = w;
        }
        s->links = links;
        if (place[i] != i) t->stand[place[i]] = *s;
    }
    t->held = left;
    t->bytes = bytes;
    free(order);
    free(place);
    for (int r = 0; r < left && fits; r++) fits = joined_last(t, r);
    return fits;
}

static int let_out(Trap *t, double *tries, double *gone) {
    int last = t->held - 1, from = -1;
    size_t most = (size_t)t->most;
    memset(t->leaving, 0, sizeof(double) * most);
    t->leaving[last] = 1;
    t->used++;
    for (int r = last; r >= 0; r--) {
        double *arrive = t->arrive + (size_t)r * most, *depart = t->depart + (size_t)r * most, came = r == last;
        uint64_t *arrived = t->arrived + (size_t)r * t->words, *departed = t->departed + (size_t)r * t->words;
        t->visits[r] = 0;
        for (int w = 0; w < t->words; w++) for (uint64_t left = arrived[w]; left; left &= left - 1) came += arrive[64 * w + __builtin_ctzll(left)];
        if (came <= 0) continue;
        const Stand *s = t->stand + r;
        double again = misses(&t->dice, came, t->keep[r], t->turn[r]);
        t->visits[r] = came + again;
        t->stand[r].used = t->used;
        for (int k = 0; k < s->links; k++) t->share[s->link[k].to] = k + 1;
        split(t, again, r, low_of(t, r), up_of(t, r), 0, r, r);
        for (int w = 0; w < t->words; w++) for (uint64_t left = arrived[w]; left; left &= left - 1) {
            int i = 64 * w + __builtin_ctzll(left), k = (int)t->share[i] - 1;
            split(t, arrive[i], r, low_of(t, i), up_of(t, r), k < 0 ? 0 : part_of(s->link[k].back, t->stand[i].total), i, r);
            arrive[i] = 0;
        }
        for (int w = 0; w < t->words; w++) for (uint64_t left = departed[w]; left; left &= left - 1) {
            int j = 64 * w + __builtin_ctzll(left), k = (int)t->share[j] - 1;
            split(t, depart[j], r, low_of(t, r), up_of(t, j), k < 0 ? 0 : part_of(s->link[k].share, s->total), r, j);
            depart[j] = 0;
        }
        if (t->leaving[r] > 0 && split(t, 1, r, low_of(t, r), t->leave, part_of(s->out, s->total), r, -1) > 0) from = r;
        memset(arrived, 0, 8 * (size_t)t->words);
        memset(departed, 0, 8 * (size_t)t->words);
        for (int k = 0; k < s->links; k++) t->share[s->link[k].to] = 0;
        double hit = (double)s->total / ONE;
        if (hit >= 1) hit = 1 - 1e-16;
        *tries += t->visits[r] + misses(&t->dice, t->visits[r], hit, 1 - hit);
        *gone += t->visits[r];
    }
    return from;
}

static int one_step(Trap *t, int at, double *tries) {
    const Stand *s = t->stand + at;
    double hit = (double)s->total / ONE;
    *tries += 1 + misses(&t->dice, 1, hit >= 1 ? 1 - 1e-16 : hit, 1 - hit);
    whole pick = s->total * (whole)(uniform(&t->dice) * 0x1p53) >> 53;
    for (int k = 0; k < s->links; k++) {
        if (pick < s->link[k].share) return s->link[k].to;
        pick -= s->link[k].share;
    }
    return -1;
}

static int stood_at(Trap *t, double last, double target, double *gone) {
    for (;; t->drawn_again++) {
        int at = t->held - 1;
        double tries = last, passed = 0;
        for (;;) {
            int to = one_step(t, at, &tries);
            if (tries > target) { *gone += passed; return at; }
            if (to < 0) break;
            at = to;
            passed++;
        }
    }
}

static Trap *trap_made(Engine *g, int n, int wide, int most, long room, uint64_t key) {
    Trap *t = calloc(1, sizeof *t);
    size_t k = (size_t)most;
    *t = (Trap){.g = g, .n = n, .wide = wide, .most = most, .room = room, .words = (most + 63) / 64, .dice = {mixed(key), 0, 0, 0}};
    t->stand = calloc(k, sizeof *t->stand);
    double **square[] = {&t->low, &t->up, &t->arrive, &t->depart}, **line[] = {&t->keep, &t->turn, &t->leave, &t->part, &t->visits, &t->leaving, &t->share};
    for (int i = 0; i < 4; i++) *square[i] = calloc(k * k, 8);
    for (int i = 0; i < 7; i++) *line[i] = calloc(k, 8);
    t->tree = calloc(4 * k, 8);
    t->arrived = calloc(k * (size_t)t->words, 8);
    t->departed = calloc(k * (size_t)t->words, 8);
    return t;
}

static void trap_unmade(Trap *t) {
    for (int i = 0; i < t->held; i++) let_go_of(t->stand + i);
    free(t->stand); free(t->low); free(t->up); free(t->arrive); free(t->depart); free(t->arrived); free(t->departed); free(t->keep); free(t->turn); free(t->leave); free(t->part); free(t->tree); free(t->visits);
    free(t->leaving); free(t->share); free(t);
}

typedef struct { double target, goal, seconds, *last, *energy, *gone, *tally; int64_t most, *exits, *told; int most_edges, *edges, *m, *ended; Heed *heed; double began; } Asked;

static void shuttled(Trap *t, const Asked *q) {
    double energy = 0, polled = q->began;
    const uint64_t *row;
    uint64_t name;
    int m, stands = -1;
    while (*q->ended < 0) {
        whole total = total_here(t->g);
        graph_here(t->g, &row, &name, &m);
        *q->ended = m > q->most_edges ? ENDED_BY_CAP : energy <= q->goal ? ENDED_AT_GOAL : total <= 0 ? ENDED_AT_REST : *q->exits >= q->most ? ENDED_BY_EVENTS : -1;
        double now = (double)clock() / CLOCKS_PER_SEC;
        if (*q->ended < 0 && now - q->began > q->seconds) *q->ended = ENDED_BY_SECONDS;
        else if (*q->ended < 0 && q->heed->stop_file && now - polled > POLL) {
            polled = now;
            if (access(q->heed->stop_file, F_OK) == 0) *q->ended = ENDED_BY_STOP;
        }
        if (*q->ended >= 0) break;
        if ((t->held == t->most || (t->held && t->bytes > t->room)) && !thinned(t, t->most / 2, t->room / 2)) { *q->ended = -3; break; }
        hold_graph(t, energy, total);
        if (!joined_last(t, t->held - 1)) { *q->ended = ENDED_AT_REST; break; }
        double tries = *q->last, passed = 0;
        int from = let_out(t, &tries, &passed);
        if (from < 0) { *q->ended = -3; break; }
        if (tries > q->target) {
            stands = stood_at(t, *q->last, q->target, q->gone);
            energy = t->stand[stands].energy;
            *q->last = q->target;
            *q->ended = ENDED_AT_TARGET;
            break;
        }
        if (q->tally) for (int i = 0; i < t->held; i++) if (t->visits[i] > 0) {
            uint32_t code = code_of(t->stand + i, t->n);
            q->tally[2 * code] += t->visits[i];
            q->tally[2 * code + 1] += t->visits[i] / ((double)t->stand[i].total / ONE);
        }
        *q->last = tries;
        *q->gone += passed;
        (*q->exits)++;
        const Stand *s = t->stand + from;
        Move v = picked_beside(t->g, s, s->out * (whole)(uniform(&t->dice) * 0x1p53) >> 53);
        energy = s->energy + v.change;
        int went = went_on(t->g, s, &v, q->heed);
        q->told[0]++;
        graph_here(t->g, &row, &name, &m);
        for (int i = 0; i < t->held; i++) if (t->stand[i].graph == name) *q->ended = -2;
        if (!went) *q->ended = ENDED_BY_STOP;
        if (went == 2) { for (int i = 0; i < t->held; i++) let_go_of(t->stand + i); t->held = 0; t->bytes = 0; }
    }
    q->told[1] = t->thinned;
    q->told[2] = t->drawn_again;
    *q->energy = energy;
    graph_here(t->g, &row, &name, &m);
    if (stands >= 0) row = t->stand[stands].row;
    int count = 0;
    for (int a = 0; a < t->n; a++) for (int b = a + 1; b < t->n; b++) if (row[(size_t)a * t->wide + (b >> 6)] >> (b & 63) & 1) { q->edges[2 * count] = a; q->edges[2 * count++ + 1] = b; }
    *q->m = count;
}
