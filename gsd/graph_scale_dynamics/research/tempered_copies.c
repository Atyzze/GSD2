#include "turned_links.c"

int gsd_tempered_run(int n, int m, const int *edges, const double *coupling, const double *degree_change, int copies, const double *betas, const double *mix, double turns, int fault, uint64_t key, int64_t tries_between, int64_t rounds,
                     double goal, double seconds, const char *stop_file, double *tally, int *edges_out, int *m_out, double *energy_out, int64_t *rounds_out, int64_t *counts, int64_t *asked, int64_t *traded, double *mean_energy) {
    Law *w = malloc(sizeof *w * (size_t)copies);
    Sheet *held = malloc(sizeof *held * (size_t)copies), **at = malloc(sizeof *at * (size_t)copies);
    int graphs = 1 << (n <= 6 ? n * (n - 1) / 2 : 0), ended = -1;
    Dice dice;
    uint64_t seed = key;
    seeded(&dice, mixed(&seed));
    for (int i = 0; i < copies; i++) {
        law_of(w + i, n, coupling, degree_change, betas[i], mix, turns, fault == 3 ? 0 : fault);
        sheet_of(held + i, m, edges, 0, mixed(&seed));
        at[i] = held + i;
        asked[i] = traded[i] = 0;
        mean_energy[i] = 0;
    }
    double began = clocked(), polled = began;
    int64_t done = 0;
    while (ended < 0) {
        if (at[0]->energy <= goal) { ended = ENDED_AT_GOAL; break; }
        if (done >= rounds) { ended = ENDED_AT_TARGET; break; }
        double now = clocked();
        if (now - began > seconds) { ended = ENDED_BY_SECONDS; break; }
        if (stop_file && now - polled > POLL) {
            polled = now;
            if (access(stop_file, F_OK) == 0) { ended = ENDED_BY_STOP; break; }
        }
        for (int i = 0; i < copies; i++) {
            went(w + i, at[i], tries_between, i ? -INFINITY : goal, tally ? tally + (size_t)i * (size_t)graphs : 0);
            if (!i && at[0]->energy <= goal) break;
            mean_energy[i] += at[i]->energy;
        }
        if (at[0]->energy <= goal) continue;
        for (int i = (int)(done & 1); i + 1 < copies; i += 2) {
            asked[i]++;
            double rise = (betas[i] - betas[i + 1]) * (at[i + 1]->energy - at[i]->energy);
            if (fault == 3) rise = betas[i + 1] * (at[i + 1]->energy - at[i]->energy);
            if (rise > 0 && log(uniform(&dice)) > -rise) continue;
            Sheet *other = at[i];
            at[i] = at[i + 1];
            at[i + 1] = other;
            Dice own = at[i]->dice;
            at[i]->dice = at[i + 1]->dice;
            at[i + 1]->dice = own;
            traded[i]++;
        }
        done++;
    }
    memset(counts, 0, sizeof(int64_t) * 2 * KINDS);
    for (int i = copies - 1; i >= 0; i--) told_of(at[i], edges_out, m_out, energy_out, counts);
    for (int i = 0; i < copies; i++) mean_energy[i] /= done ? (double)done : 1;
    *rounds_out = done;
    free(w);
    free(held);
    free(at);
    return ended;
}
