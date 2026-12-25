#include <math.h>
#include <stdint.h>
#include <string.h>

#include "../engine_c/accounting.h"
#ifdef WATCH_VECTOR
#include "../engine_vector/graph.h"
#else
#include "../engine_c/graph.h"
#endif

#define WATCH_TERMS 16
#define WATCH_HELD 8
#define WATCH_ROOM 1e-9

typedef struct {
    double ledger[LEDGERS];
    int64_t du, dv;
    int adding;
} Asked;

static Asked asked[WATCH_HELD];
static uint64_t asked_n;
static size_t watch_n;
static double watch_at[WATCH_TERMS], watch_low[WATCH_TERMS], watch_high[WATCH_TERMS];
static int watch_on, watch_spoilt;

static void watch_decided(const void *model, int kind, int took);

static int watch_op_deltas(Graph *g, uint32_t u, uint32_t v, int adding, Deltas *out) {
    int failed = graph_op_deltas(g, u, v, adding, out);
    if (watch_on && !failed) {
        Asked *a = &asked[asked_n++ % WATCH_HELD];
        memcpy(a->ledger, out->ledger, sizeof a->ledger);
        a->du = (int64_t)graph_degree(g, u) - (adding ? 0 : 1);
        a->dv = (int64_t)graph_degree(g, v) - (adding ? 0 : 1);
        a->adding = adding;
    }
    return failed;
}

#define graph_op_deltas watch_op_deltas
#define accounting_tally(acc, mv, kind, scope, dh, took) \
    (watch_decided(r->model, (kind), (took)), accounting_tally((acc), (mv), (kind), (scope), (dh), (took)))

#ifdef WATCH_VECTOR
#include "../engine_vector/engine.c"
#else
#include "../engine_c/engine.c"
#endif

static void watch_bound(size_t i, double count, double rest, double magnitude, int took) {
    double at = -rest / count, room = WATCH_ROOM * magnitude / fabs(count);
    if ((count > 0.0) == (took != 0)) {
        if (at - room < watch_high[i]) watch_high[i] = at - room;
    } else if (at + room > watch_low[i]) {
        watch_low[i] = at + room;
    }
}

static void watch_decided(const void *model, int kind, int took) {
    const Model *m = model;
    if (!watch_on) return;
    if (m->n > WATCH_TERMS) { watch_spoilt = 1; return; }
    double counts[WATCH_TERMS], ledger[LEDGERS] = {0};
    int swap = kind == KIND_SWAP;
    const Asked *last = &asked[(asked_n - 1) % WATCH_HELD];
    if (swap) {
        for (int k = 0; k < 4; k++)
            for (int l = 0; l < LEDGERS; l++) ledger[l] += asked[(asked_n - (took ? 4 : 8) + k) % WATCH_HELD].ledger[l];
    } else {
        memcpy(ledger, last->ledger, sizeof ledger);
    }
    double change = 0.0, magnitude = 0.0;
    for (size_t i = 0; i < m->n; i++) {
        const Term *t = &m->terms[i];
        if (t->op == OP_OLLIVIER_CURVATURE) watch_spoilt = 1;
        if (!op_is_node(t->op)) {
            counts[i] = ledger[op_ledger(t->op)];
        } else if (swap) {
            counts[i] = 0.0;
        } else {
            counts[i] = (last->adding ? 1.0 : -1.0) * (double)(node_functional(t->op, last->du + 1, t->k) - node_functional(t->op, last->du, t->k)
                + node_functional(t->op, last->dv + 1, t->k) - node_functional(t->op, last->dv, t->k));
        }
        change += t->coeff * counts[i];
        magnitude += fabs(t->coeff * counts[i]);
    }
    watch_n = m->n;
    for (size_t i = 0; i < m->n; i++) {
        watch_at[i] = m->terms[i].coeff;
        if (counts[i] != 0.0) watch_bound(i, counts[i], change - m->terms[i].coeff * counts[i], magnitude, took);
    }
}

void gsd_watch_begin(void) {
    watch_on = 1;
    watch_spoilt = 0;
    asked_n = 0;
    watch_n = 0;
    for (int i = 0; i < WATCH_TERMS; i++) {
        watch_at[i] = NAN;
        watch_low[i] = -INFINITY;
        watch_high[i] = INFINITY;
    }
}

int gsd_watch_end(double *at, double *low, double *high) {
    watch_on = 0;
    if (watch_spoilt) return -1;
    memcpy(at, watch_at, sizeof watch_at);
    memcpy(low, watch_low, sizeof watch_low);
    memcpy(high, watch_high, sizeof watch_high);
    return (int)watch_n;
}
