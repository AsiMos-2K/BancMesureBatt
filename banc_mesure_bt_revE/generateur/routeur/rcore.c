// Grid router core: exact clearance stamping and A* on two copper layers.
// Build: gcc -O2 -shared -fPIC -o librcore.so rcore.c -lm
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

// obstacle parameters, 8 doubles each
//  type 0 (rounded rect): cx cy hx hy cos sin rr -
//  type 1 (segment/capsule): x1 y1 x2 y2 hw - - -
static inline double d_rrect(double px, double py, const double *p) {
    double dx = px - p[0], dy = py - p[1];
    double lx = dx * p[4] + dy * p[5];
    double ly = -dx * p[5] + dy * p[4];
    double ax = fabs(lx) - (p[2] - p[6]);
    double ay = fabs(ly) - (p[3] - p[6]);
    double ox = ax > 0 ? ax : 0, oy = ay > 0 ? ay : 0;
    double outside = sqrt(ox * ox + oy * oy);
    double inside = ax > ay ? ax : ay;
    if (inside > 0) inside = 0;
    return outside + inside - p[6];
}

static inline double d_seg(double px, double py, const double *p) {
    double vx = p[2] - p[0], vy = p[3] - p[1], wx = px - p[0], wy = py - p[1];
    double L = vx * vx + vy * vy;
    double t = L > 0 ? (wx * vx + wy * vy) / L : 0;
    if (t < 0) t = 0;
    if (t > 1) t = 1;
    double dx = px - (p[0] + t * vx), dy = py - (p[1] + t * vy);
    return sqrt(dx * dx + dy * dy) - p[4];
}

static inline void bbox_of(int type, const double *p, double *x0, double *y0, double *x1, double *y1) {
    if (type == 0) {
        double ex = fabs(p[2] * p[4]) + fabs(p[3] * p[5]);
        double ey = fabs(p[2] * p[5]) + fabs(p[3] * p[4]);
        *x0 = p[0] - ex; *x1 = p[0] + ex; *y0 = p[1] - ey; *y1 = p[1] + ey;
    } else {
        *x0 = fmin(p[0], p[2]) - p[4]; *x1 = fmax(p[0], p[2]) + p[4];
        *y0 = fmin(p[1], p[3]) - p[4]; *y1 = fmax(p[1], p[3]) + p[4];
    }
}

// For every obstacle with r[i] >= 0, set out[layer] cells whose centre is closer than r[i]
// to the obstacle copper (value `val`). Layers: bit0 = F (out0), bit1 = B (out1).
void stamp(int W, int H, double ox, double oy, double g, int n, const int *type, const double *p,
           const int *lm, const double *r, uint8_t *out0, uint8_t *out1, uint8_t val) {
    for (int i = 0; i < n; i++) {
        if (isnan(r[i])) continue;
        double x0, y0, x1, y1;
        bbox_of(type[i], p + 8 * i, &x0, &y0, &x1, &y1);
        x0 -= r[i]; y0 -= r[i]; x1 += r[i]; y1 += r[i];
        int i0 = (int)floor((x0 - ox) / g), i1 = (int)ceil((x1 - ox) / g);
        int j0 = (int)floor((y0 - oy) / g), j1 = (int)ceil((y1 - oy) / g);
        if (i1 < 0 || j1 < 0 || i0 >= W || j0 >= H) continue;
        if (i0 < 0) i0 = 0;
        if (j0 < 0) j0 = 0;
        if (i1 >= W) i1 = W - 1;
        if (j1 >= H) j1 = H - 1;
        for (int j = j0; j <= j1; j++) {
            double py = oy + j * g;
            for (int k = i0; k <= i1; k++) {
                double px = ox + k * g;
                double d = type[i] == 0 ? d_rrect(px, py, p + 8 * i) : d_seg(px, py, p + 8 * i);
                if (d < r[i]) {
                    if ((lm[i] & 1) && out0) out0[j * W + k] = val;
                    if ((lm[i] & 2) && out1) out1[j * W + k] = val;
                }
            }
        }
    }
}

// ------------------------------------------------------------------ A*
typedef struct { float f; int idx; } HE;
static HE *heap; static int hn, hcap;
static void hpush(float f, int idx) {
    if (hn >= hcap) { hcap = hcap ? hcap * 2 : 1 << 16; heap = realloc(heap, hcap * sizeof(HE)); }
    int i = hn++;
    while (i > 0) { int p = (i - 1) / 2; if (heap[p].f <= f) break; heap[i] = heap[p]; i = p; }
    heap[i].f = f; heap[i].idx = idx;
}
static HE hpop(void) {
    HE top = heap[0]; HE last = heap[--hn]; int i = 0;
    for (;;) { int c = 2 * i + 1; if (c >= hn) break; if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++;
               if (heap[c].f >= last.f) break; heap[i] = heap[c]; i = c; }
    heap[i] = last; return top;
}

// blk: 2*W*H (layer 0 then 1), 1 = blocked. viablk: W*H. src/dst: 2*W*H masks.
// cost: optional 2*W*H extra cost per cell (uint8, added in units of 0.1 cell) or NULL.
// Returns path length (states, goal first) written to path (idx = l*W*H + y*W + x); 0 if none.
int astar(int W, int H, const uint8_t *blk, const uint8_t *viablk, const uint8_t *src, const uint8_t *dst,
          const uint8_t *cost, double via_cost, double turn_cost, int max_exp, int *path, int max_path) {
    int N = 2 * W * H;
    float *gs = malloc(N * sizeof(float));
    int *par = malloc(N * sizeof(int));
    uint8_t *closed = calloc(N, 1);
    for (int i = 0; i < N; i++) { gs[i] = 1e30f; par[i] = -1; }
    int bx0 = W, by0 = H, bx1 = -1, by1 = -1;
    for (int i = 0; i < N; i++) if (dst[i]) {
        int x = (i % (W * H)) % W, y = (i % (W * H)) / W;
        if (x < bx0) bx0 = x; if (x > bx1) bx1 = x; if (y < by0) by0 = y; if (y > by1) by1 = y;
    }
    int result = 0;
    if (bx1 < 0) goto done;
    hn = 0;
    for (int i = 0; i < N; i++) if (src[i] && !blk[i]) { gs[i] = 0; hpush(0, i); }
    static const int DX[8] = {1, -1, 0, 0, 1, 1, -1, -1};
    static const int DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    int exp = 0, goal = -1;
    while (hn) {
        HE e = hpop();
        int cur = e.idx;
        if (closed[cur]) continue;
        closed[cur] = 1;
        if (dst[cur]) { goal = cur; break; }
        if (++exp > max_exp) break;
        int l = cur / (W * H), rem = cur % (W * H), x = rem % W, y = rem / W;
        int pdx = 0, pdy = 0;
        if (par[cur] >= 0 && par[cur] / (W * H) == l) {
            int pr = par[cur] % (W * H);
            pdx = x - pr % W; pdy = y - pr / W;
        }
        float gc = gs[cur];
        for (int k = 0; k < 8; k++) {
            int nx = x + DX[k], ny = y + DY[k];
            if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
            int ni = l * W * H + ny * W + nx;
            if (blk[ni] || closed[ni]) continue;
            if (k >= 4) {  // diagonal: no corner cutting
                if (blk[l * W * H + y * W + nx] || blk[l * W * H + ny * W + x]) continue;
            }
            float c = (k >= 4) ? 1.41421356f : 1.0f;
            if ((pdx || pdy) && (DX[k] != pdx || DY[k] != pdy)) c += (float)turn_cost;
            if (cost) c += cost[ni] * 0.1f;
            float ng = gc + c;
            if (ng < gs[ni]) {
                gs[ni] = ng; par[ni] = cur;
                int dx = nx < bx0 ? bx0 - nx : (nx > bx1 ? nx - bx1 : 0);
                int dy = ny < by0 ? by0 - ny : (ny > by1 ? ny - by1 : 0);
                int mn = dx < dy ? dx : dy, mx = dx < dy ? dy : dx;
                float h = mx + 0.41421356f * mn;
                hpush(ng + h * 1.001f, ni);
            }
        }
        // via
        if (!viablk[rem]) {
            int ni = (1 - l) * W * H + rem;
            if (!blk[ni] && !closed[ni]) {
                float ng = gc + (float)via_cost;
                if (ng < gs[ni]) {
                    gs[ni] = ng; par[ni] = cur;
                    int dx = x < bx0 ? bx0 - x : (x > bx1 ? x - bx1 : 0);
                    int dy = y < by0 ? by0 - y : (y > by1 ? y - by1 : 0);
                    int mn = dx < dy ? dx : dy, mx = dx < dy ? dy : dx;
                    hpush(ng + (mx + 0.41421356f * mn) * 1.001f, ni);
                }
            }
        }
    }
    if (goal >= 0) {
        int n = 0, c = goal;
        while (c >= 0 && n < max_path) { path[n++] = c; c = par[c]; }
        result = n;
    }
done:
    free(gs); free(par); free(closed);
    return result;
}

// Same as astar, with float extra costs: cost (2*W*H, per cell entered, may be NULL) and
// vcost (W*H, per via, may be NULL).
int astar2(int W, int H, const uint8_t *blk, const uint8_t *viablk, const uint8_t *src, const uint8_t *dst,
           const float *cost, const float *vcost, double via_cost, double turn_cost, int max_exp, int *path, int max_path) {
    int N = 2 * W * H;
    float *gs = malloc(N * sizeof(float));
    int *par = malloc(N * sizeof(int));
    uint8_t *closed = calloc(N, 1);
    for (int i = 0; i < N; i++) { gs[i] = 1e30f; par[i] = -1; }
    int bx0 = W, by0 = H, bx1 = -1, by1 = -1;
    for (int i = 0; i < N; i++) if (dst[i]) {
        int x = (i % (W * H)) % W, y = (i % (W * H)) / W;
        if (x < bx0) bx0 = x; if (x > bx1) bx1 = x; if (y < by0) by0 = y; if (y > by1) by1 = y;
    }
    int result = 0;
    if (bx1 < 0) goto done;
    hn = 0;
    for (int i = 0; i < N; i++) if (src[i] && !blk[i]) { gs[i] = 0; hpush(0, i); }
    static const int DX[8] = {1, -1, 0, 0, 1, 1, -1, -1};
    static const int DY[8] = {0, 0, 1, -1, 1, -1, 1, -1};
    int exp = 0, goal = -1;
    while (hn) {
        HE e = hpop();
        int cur = e.idx;
        if (closed[cur]) continue;
        closed[cur] = 1;
        if (dst[cur]) { goal = cur; break; }
        if (++exp > max_exp) break;
        int l = cur / (W * H), rem = cur % (W * H), x = rem % W, y = rem / W;
        int pdx = 0, pdy = 0;
        if (par[cur] >= 0 && par[cur] / (W * H) == l) {
            int pr = par[cur] % (W * H);
            pdx = x - pr % W; pdy = y - pr / W;
        }
        float gc = gs[cur];
        for (int k = 0; k < 8; k++) {
            int nx = x + DX[k], ny = y + DY[k];
            if (nx < 0 || ny < 0 || nx >= W || ny >= H) continue;
            int ni = l * W * H + ny * W + nx;
            if (blk[ni] || closed[ni]) continue;
            if (k >= 4) {
                if (blk[l * W * H + y * W + nx] || blk[l * W * H + ny * W + x]) continue;
            }
            float c = (k >= 4) ? 1.41421356f : 1.0f;
            if ((pdx || pdy) && (DX[k] != pdx || DY[k] != pdy)) c += (float)turn_cost;
            if (cost) c += cost[ni] * ((k >= 4) ? 1.41421356f : 1.0f);
            float ng = gc + c;
            if (ng < gs[ni]) {
                gs[ni] = ng; par[ni] = cur;
                int dx = nx < bx0 ? bx0 - nx : (nx > bx1 ? nx - bx1 : 0);
                int dy = ny < by0 ? by0 - ny : (ny > by1 ? ny - by1 : 0);
                int mn = dx < dy ? dx : dy, mx = dx < dy ? dy : dx;
                float h = mx + 0.41421356f * mn;
                hpush(ng + h * 1.001f, ni);
            }
        }
        if (!viablk[rem]) {
            int ni = (1 - l) * W * H + rem;
            if (!blk[ni] && !closed[ni]) {
                float ng = gc + (float)via_cost + (vcost ? vcost[rem] : 0.0f);
                if (ng < gs[ni]) {
                    gs[ni] = ng; par[ni] = cur;
                    int dx = x < bx0 ? bx0 - x : (x > bx1 ? x - bx1 : 0);
                    int dy = y < by0 ? by0 - y : (y > by1 ? y - by1 : 0);
                    int mn = dx < dy ? dx : dy, mx = dx < dy ? dy : dx;
                    hpush(ng + (mx + 0.41421356f * mn) * 1.001f, ni);
                }
            }
        }
    }
    if (goal >= 0) {
        int n = 0, c = goal;
        while (c >= 0 && n < max_path) { path[n++] = c; c = par[c]; }
        result = n;
    }
done:
    free(gs); free(par); free(closed);
    return result;
}
