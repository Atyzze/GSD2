#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { LINKS, CHANGES, SQUARES, INDUCED, OVERLAP, TRIANGLES, BESIDE, PIECES, LARGEST_PIECE, TOLD };
enum { WHOLE = 2, FEW = 16, FOLLOWED_TO = 8 };

typedef struct { int n, wide; int32_t *to, *many; int64_t links; } Graph;
typedef struct { int32_t *shared, *met, *stack; } Room;

static int wider(Graph *g) {
    const int wide = 2 * g->wide;
    int32_t *to = malloc(sizeof(int32_t) * (size_t)g->n * wide);
    if (!to) return 0;
    for (int x = 0; x < g->n; x++) memcpy(to + (size_t)x * wide, g->to + (size_t)x * g->wide, sizeof(int32_t) * g->many[x]);
    free(g->to);
    g->to = to;
    g->wide = wide;
    return 1;
}

static inline int32_t *row(const Graph *g, int x) { return g->to + (size_t)x * g->wide; }

static int linked(const Graph *g, int x, int y) {
    const int32_t *r = row(g, x);
    for (int k = 0; k < g->many[x]; k++) if (r[k] == y) return 1;
    return 0;
}

static int put(Graph *g, int x, int y) {
    if (g->many[x] == g->wide && !wider(g)) return 0;
    row(g, x)[g->many[x]++] = y;
    return 1;
}

static int off(Graph *g, int x, int y) {
    int32_t *r = row(g, x);
    for (int k = 0; k < g->many[x]; k++) if (r[k] == y) { r[k] = r[--g->many[x]]; return 1; }
    return 0;
}

static int added(Graph *g, int a, int b) { g->links++; return put(g, a, b) && put(g, b, a); }
static int dropped(Graph *g, int a, int b) { g->links--; return off(g, a, b) && off(g, b, a); }

static void squares_told(const Graph *g, const Room *room, int64_t *told) {
    int64_t twice = 0, induced = 0, on_links = 0, over = 0, triangles = 0, beside = 0;
    for (int v = 0; v < g->n; v++) {
        const int32_t *near = row(g, v);
        int count = 0;
        for (int k = 0; k < g->many[v]; k++) {
            const int32_t *far = row(g, near[k]);
            for (int l = 0; l < g->many[near[k]]; l++) if (far[l] != v && !room->shared[far[l]]++) room->met[count++] = far[l];
        }
        for (int k = 0; k < g->many[v]; k++) {
            const int u = near[k];
            if (u < v) continue;
            const int32_t *far = row(g, u);
            int64_t on = 0;
            for (int l = 0; l < g->many[u]; l++) if (far[l] != v) on += room->shared[far[l]] - 1;
            on_links += on;
            over += on * (on - 1) / 2;
            triangles += room->shared[u];
            beside += (int64_t)(g->many[u] - 1) * (g->many[v] - 1);
        }
        for (int i = 0; i < count; i++) {
            const int x = room->met[i], held = room->shared[x];
            if (x > v && held > 1) {
                twice += (int64_t)held * (held - 1) / 2;
                if (!linked(g, v, x))
                    for (int k = 0; k < g->many[v]; k++) if (linked(g, near[k], x))
                        for (int l = k + 1; l < g->many[v]; l++) induced += linked(g, near[l], x) && !linked(g, near[k], near[l]);
            }
        }
        for (int i = 0; i < count; i++) room->shared[room->met[i]] = 0;
    }
    told[SQUARES] = twice / 2;
    told[INDUCED] = induced / 2;
    told[OVERLAP] = over;
    told[TRIANGLES] = triangles / 3;
    told[BESIDE] = beside;
    if (on_links != 2 * twice) told[SQUARES] = -1;
}

static void pieces_told(const Graph *g, const Room *room, int64_t *told) {
    int64_t pieces = 0, largest = 0;
    for (int from = 0; from < g->n; from++) {
        if (room->shared[from]) continue;
        int64_t size = 0;
        int depth = 0;
        room->stack[depth++] = from;
        room->shared[from] = 1;
        while (depth) {
            const int x = room->stack[--depth];
            const int32_t *near = row(g, x);
            size++;
            for (int k = 0; k < g->many[x]; k++) if (!room->shared[near[k]]) { room->shared[near[k]] = 1; room->stack[depth++] = near[k]; }
        }
        pieces++;
        if (size > largest) largest = size;
    }
    memset(room->shared, 0, sizeof(int32_t) * (size_t)g->n);
    told[PIECES] = pieces;
    told[LARGEST_PIECE] = largest;
}

typedef struct { int32_t a, b; int64_t in; } Touched;

static int64_t squares_on(const Graph *g, int a, int b) {
    const int32_t *near = row(g, a), *far = row(g, b);
    int64_t on = 0;
    for (int k = 0; k < g->many[a]; k++) if (near[k] != b)
        for (int l = 0; l < g->many[b]; l++) if (far[l] != a && far[l] != near[k]) on += linked(g, near[k], far[l]);
    return on;
}

static int touched(Touched *held, int count, int a, int b) {
    for (int i = 0; i < count; i++) if ((held[i].a == a && held[i].b == b) || (held[i].a == b && held[i].b == a)) { held[i].in++; return count; }
    held[count] = (Touched){a, b, 1};
    return count + 1;
}

static int64_t paired(int64_t x) { return x * (x - 1) / 2; }

static int followed(const Graph *g, int a, int b, int sign, int64_t *told) {
    if (g->many[a] > FEW || g->many[b] > FEW) return 0;
    const int32_t *near = row(g, a), *far = row(g, b);
    Touched held[3 * FEW * FEW];
    int32_t common[FEW];
    int count = 0, both = 0;
    int64_t on = 0, induced = 0, over = 0, beside = (int64_t)(g->many[a] - 1) * (g->many[b] - 1);
    for (int k = 0; k < g->many[a]; k++) {
        const int x = near[k];
        if (x == b) continue;
        const int closes = linked(g, x, b);
        if (closes) common[both++] = x;
        beside += g->many[x] - 1;
        for (int l = 0; l < g->many[b]; l++) {
            const int y = far[l];
            if (y == a || y == x || !linked(g, x, y)) continue;
            on++;
            induced += !closes && !linked(g, a, y);
            count = touched(held, count, a, x);
            count = touched(held, count, x, y);
            count = touched(held, count, y, b);
        }
    }
    for (int l = 0; l < g->many[b]; l++) if (far[l] != a) beside += g->many[far[l]] - 1;
    for (int k = 0; k < both; k++) for (int l = k + 1; l < both; l++) induced -= !linked(g, common[k], common[l]);
    over = paired(on);
    for (int i = 0; i < count; i++) {
        const int64_t with = squares_on(g, held[i].a, held[i].b);
        over += paired(with) - paired(with - held[i].in);
    }
    told[SQUARES] += sign * on;
    told[INDUCED] += sign * induced;
    told[OVERLAP] += sign * over;
    told[TRIANGLES] += sign * both;
    told[BESIDE] += sign * beside;
    return 1;
}

typedef struct { int64_t told[TOLD], *degrees; int most, known; } Now;

static void degree_moved(Now *now, const Graph *g, int x, int by) {
    const int d = g->many[x], last = now->most - 1;
    now->degrees[d - by < last ? d - by : last]--;
    now->degrees[d < last ? d : last]++;
}

static int toggled(Graph *g, Now *now, int a, int b, int adds, int follow) {
    if (adds) {
        if (!added(g, a, b)) return 0;
        if (follow) now->known = now->known && followed(g, a, b, 1, now->told);
    } else {
        if (follow) now->known = now->known && followed(g, a, b, -1, now->told);
        if (!dropped(g, a, b)) return 0;
    }
    degree_moved(now, g, a, adds ? 1 : -1);
    degree_moved(now, g, b, adds ? 1 : -1);
    return 1;
}

int gsd_course(int n, int64_t m, const int32_t *edges, int64_t changes, const double *when, const int32_t *who, const int8_t *step, int marks, const double *upto, const uint8_t *asked, int most_links, int whole, int64_t *told, int64_t *degrees) {
    Graph g = {n, 16, malloc(sizeof(int32_t) * (size_t)n * 16), calloc(n, sizeof(int32_t)), 0};
    Now now = {.degrees = calloc(most_links, sizeof(int64_t)), .most = most_links, .known = 0};
    const Room room = {calloc(n, sizeof(int32_t)), malloc(sizeof(int32_t) * (size_t)n), malloc(sizeof(int32_t) * (size_t)n)};
    int fine = g.to && g.many && now.degrees && room.shared && room.met && room.stack;
    for (int64_t i = 0; fine && i < m; i++) fine = added(&g, edges[2 * i], edges[2 * i + 1]);
    if (fine) for (int x = 0; x < n; x++) now.degrees[g.many[x] < most_links ? g.many[x] : most_links - 1]++;
    int64_t at = 0, pieces_at = -1;
    for (int k = 0; fine && k < marks; k++) {
        int64_t *here = told + (size_t)k * TOLD, end = at;
        while (end < changes && when[end] <= upto[k]) end++;
        const int follow = !whole && end - at < n / FOLLOWED_TO;
        if (follow && end > at && !now.known) {
            squares_told(&g, &room, now.told);
            now.known = 1;
        }
        for (; fine && at < end; at++) {
            const int32_t *v = who + 5 * at;
            if (step[v[0]] > 0) fine = toggled(&g, &now, v[1], v[2], 1, follow);
            else if (step[v[0]] < 0) fine = toggled(&g, &now, v[1], v[2], 0, follow);
            else fine = toggled(&g, &now, v[1], v[2], 0, follow) && toggled(&g, &now, v[3], v[4], 0, follow) && toggled(&g, &now, v[1], v[3], 1, follow) && toggled(&g, &now, v[2], v[4], 1, follow);
            if (!follow) now.known = 0;
        }
        if (!fine) break;
        if (!now.known) {
            squares_told(&g, &room, now.told);
            now.known = 1;
        }
        if (now.told[SQUARES] < 0) fine = 0;
        if (asked[k] & WHOLE && pieces_at != at) {
            pieces_told(&g, &room, now.told);
            pieces_at = at;
        }
        now.told[LINKS] = g.links;
        now.told[CHANGES] = at;
        memcpy(here, now.told, sizeof now.told);
        if (!(asked[k] & WHOLE)) here[PIECES] = here[LARGEST_PIECE] = 0;
        memcpy(degrees + (size_t)k * most_links, now.degrees, sizeof(int64_t) * most_links);
    }
    free(now.degrees);
    free(g.to);
    free(g.many);
    free(room.shared);
    free(room.met);
    free(room.stack);
    return fine;
}
