#ifndef GSD_MT_H
#define GSD_MT_H

#include <stddef.h>
#include <stdint.h>

#define MT_N 624
#define MT_M 397

typedef struct {
    uint32_t mt[MT_N];
    size_t mti;
    uint32_t gap[14];
    uint32_t out[MT_N + 16];
} __attribute__((aligned(64))) Mt;

typedef struct {
    uint64_t value, used;
} Peek;

void gsd_v_refill(Mt *r);
void gsd_v_temper(Mt *r);
double gsd_v_random(Mt *r);
uint64_t gsd_v_below(Mt *r, uint64_t n);
int gsd_v_accept(Mt *r, double beta, double delta_h, double log_ratio);
Peek gsd_v_peek(const uint32_t *words, uint32_t n);

static inline uint32_t mt_word(Mt *r) {
    if (r->mti >= MT_N) gsd_v_refill(r);
    return r->out[r->mti++];
}
static inline double mt_random(Mt *r) { return gsd_v_random(r); }
static inline uint64_t mt_below(Mt *r, uint64_t n) {
    if (n == 0) return 0;
    if (n <= UINT32_MAX) return gsd_v_below(r, n);
    unsigned k = 64 - (unsigned)__builtin_clzll(n);
    uint64_t x;
    do {
        x = mt_word(r);
        x |= (uint64_t)(mt_word(r) >> (64 - k)) << 32;
    } while (x >= n);
    return x;
}

static inline size_t mt_range(Mt *r, size_t n) { return (size_t)mt_below(r, (uint64_t)n); }

#endif
