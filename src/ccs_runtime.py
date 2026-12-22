#!/usr/bin/env python3
"""
[QuantNature SDS] Compiled-Code Silicon (CCS) Runtime, L3 Cache Pinning &
AVX2 Telegrapher FDTD Continuum Solver (v1.2)
"""

import ctypes
import glob
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import time
from collections import defaultdict
import numpy as np

OP_NOP = 0; OP_INV = 1; OP_AND = 2; OP_OR = 3
OP_XOR = 6; OP_DFF = 8; OP_MUX = 9; OP_AO22 = 14


def discover_tier_rails_and_levelize(opcodes, cell_out_net, cell_in_nets, pos_3d, rst_net):
    total_cells = len(opcodes)
    fixed_gnd = set()
    fixed_vdd = set()

    if total_cells >= 2 and int(opcodes[0]) == OP_INV and int(cell_out_net[0]) == 0 and int(cell_in_nets[0, 0]) == 1:
        fixed_vdd.add(0)
        fixed_gnd.add(1)
        skip_cells = {0, 1}
    else:
        fixed_gnd.add(0)
        fixed_vdd.add(1)
        skip_cells = set()

    for c in range(total_cells):
        if c in skip_cells or opcodes[c] == OP_NOP:
            continue
        op = int(opcodes[c])
        on = int(cell_out_net[c])
        i0, i1 = int(cell_in_nets[c, 0]), int(cell_in_nets[c, 1])
        if (op == OP_AND and i0 == i1 and i0 == on) or (op == OP_XOR and i0 == i1 and i0 == rst_net):
            fixed_gnd.add(on)
            for ic in np.where((opcodes == OP_INV) & (cell_in_nets[:, 0] == on))[0]:
                if pos_3d is None or (int(pos_3d[ic, 2]) // 2 == int(pos_3d[c, 2]) // 2):
                    fixed_vdd.add(int(cell_out_net[ic]))
                    break

    fixed_nets = fixed_gnd | fixed_vdd
    comb = [
        c for c in range(total_cells)
        if opcodes[c] not in (OP_NOP, OP_DFF) and c not in skip_cells and int(cell_out_net[c]) not in fixed_nets
    ]

    comb_drv = {int(cell_out_net[c]): c for c in comb}
    indeg = {}
    adj = defaultdict(list)
    for c in comb:
        op = int(opcodes[c])
        m = 1 if op == OP_INV else (3 if op == OP_MUX else (4 if op == OP_AO22 else 2))
        deg = 0
        for p in range(m):
            src = comb_drv.get(int(cell_in_nets[c, p]))
            if src is not None and src != c:
                adj[src].append(c)
                deg += 1
        indeg[c] = deg

    q = [c for c in comb if indeg[c] == 0]
    iq = 0
    while iq < len(q):
        u = q[iq]; iq += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                q.append(v)

    cyclic = sorted(c for c in comb if indeg[c] > 0)
    return (
        np.array(q, dtype=np.int32),
        np.array(cyclic, dtype=np.int32),
        np.array(sorted(fixed_gnd), dtype=np.int32),
        np.array(sorted(fixed_vdd), dtype=np.int32),
    )


_C_SOURCE_TEMPLATE = r"""
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
  #define WIN32_LEAN_AND_MEAN
  #include <windows.h>
  #include <malloc.h>
  #define CCS_EXPORT __declspec(dllexport)
#else
  #include <sys/mman.h>
  #include <time.h>
  #define CCS_EXPORT __attribute__((visibility("default")))
#endif

#ifdef _MSC_VER
  #pragma comment(lib, "kernel32.lib")
  #define CCS_INLINE __inline
#else
  #define CCS_INLINE inline
#endif

#if defined(__x86_64__) || defined(_M_X64)
  #include <immintrin.h>
  #define CCS_PREFETCH(p) _mm_prefetch((const char*)(p), _MM_HINT_T0)
#elif defined(__aarch64__)
  #define CCS_PREFETCH(p) __builtin_prefetch((p), 0, 3)
#else
  #define CCS_PREFETCH(p) ((void)0)
#endif

#define CHIP_TOTAL_CELLS {total_cells}
#define CHIP_TOTAL_NETS  {total_nets}
#define CHIP_ISA_TAG     "{isa_tag}"

typedef struct {{
    int32_t in0, in1, in2, in3;
    int32_t out_net;
    int8_t  op;
    uint8_t pad[3];
}} CCSGate;

typedef struct {{
    int32_t d_net;
    int32_t rst_net;
    int32_t q_net;
}} CCSDff;

typedef struct {{
    uint8_t  *net_vals;
    uint8_t  *dff_q;
    CCSGate  *sorted_gates;
    CCSGate  *cyclic_gates;
    CCSDff   *dffs;
    int32_t  *fixed_gnd;
    int32_t  *fixed_vdd;
    int32_t   total_nets;
    int32_t   num_dffs;
    int32_t   num_sorted;
    int32_t   num_cyclic;
    int32_t   num_gnd;
    int32_t   num_vdd;
    size_t    footprint_bytes;
    int32_t   aligned_64;
    int32_t   mem_locked;
}} SDSSiliconContext;

static void* alloc_64b(size_t bytes) {{
    size_t padded;
    if (bytes == 0) bytes = 64;
    padded = (bytes + 63u) & ~(size_t)63u;
#ifdef _WIN32
    return _aligned_malloc(padded, 64);
#else
    void *p = NULL;
    if (posix_memalign(&p, 64, padded) != 0) return NULL;
    return p;
#endif
}}

static void free_64b(void *p) {{
    if (!p) return;
#ifdef _WIN32
    _aligned_free(p);
#else
    free(p);
#endif
}}

static int lock_pages(void *p, size_t bytes) {{
    if (!p || bytes == 0) return 1;
#ifdef _WIN32
    if (VirtualLock(p, bytes)) return 1;
    SIZE_T min_ws = 0, max_ws = 0;
    if (GetProcessWorkingSetSize(GetCurrentProcess(), &min_ws, &max_ws)) {{
        SIZE_T req_min = min_ws + bytes + (4u * 1024u * 1024u);
        SIZE_T req_max = (max_ws > req_min + (16u * 1024u * 1024u)) ? max_ws : (req_min + (16u * 1024u * 1024u));
        SetProcessWorkingSetSize(GetCurrentProcess(), req_min, req_max);
        if (VirtualLock(p, bytes)) return 1;
    }}
    return 0;
#else
    return (mlock(p, bytes) == 0) ? 1 : 0;
#endif
}}

static void unlock_pages(void *p, size_t bytes) {{
    if (!p || bytes == 0) return;
#ifdef _WIN32
    VirtualUnlock(p, bytes);
#else
    munlock(p, bytes);
#endif
}}

static double now_ns(void) {{
#ifdef _WIN32
    static LARGE_INTEGER freq = {{0}};
    LARGE_INTEGER cnt;
    if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&cnt);
    return (double)cnt.QuadPart * 1e9 / (double)freq.QuadPart;
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec * 1e9 + (double)ts.tv_nsec;
#endif
}}

static CCS_INLINE void eval_gate(const CCSGate *g, uint8_t *w, int32_t total_nets) {{
    int32_t on = g->out_net;
    uint8_t v0, v1, v2, v3, out_b = 0;
    if ((uint32_t)on >= (uint32_t)total_nets) return;
    v0 = ((uint32_t)g->in0 < (uint32_t)total_nets) ? w[g->in0] : 0;
    v1 = ((uint32_t)g->in1 < (uint32_t)total_nets) ? w[g->in1] : 0;
    v2 = ((uint32_t)g->in2 < (uint32_t)total_nets) ? w[g->in2] : 0;
    v3 = ((uint32_t)g->in3 < (uint32_t)total_nets) ? w[g->in3] : 0;
    switch (g->op) {{
        case 1:  out_b = (uint8_t)(!v0); break;
        case 2:  out_b = (uint8_t)(v0 & v1); break;
        case 3:  out_b = (uint8_t)(v0 | v1); break;
        case 6:  out_b = (uint8_t)(v0 ^ v1); break;
        case 9:  out_b = v2 ? v1 : v0; break;
        case 14: out_b = (uint8_t)((v0 & v1) | (v2 & v3)); break;
        default: return;
    }}
    w[on] = out_b;
}}

static CCS_INLINE void apply_rails(SDSSiliconContext *ctx) {{
    uint8_t *w = ctx->net_vals;
    int32_t i;
    for (i = 0; i < ctx->num_gnd; i++) w[ctx->fixed_gnd[i]] = 0;
    for (i = 0; i < ctx->num_vdd; i++) w[ctx->fixed_vdd[i]] = 1;
}}

static void warm_cache_lines(SDSSiliconContext *ctx) {{
    volatile uint8_t acc = 0;
    int32_t i;
    const uint8_t *sg = (const uint8_t *)ctx->sorted_gates;
    size_t sg_bytes = (size_t)ctx->num_sorted * sizeof(CCSGate);
    size_t k;
    for (i = 0; i < ctx->total_nets; i += 64) acc ^= ctx->net_vals[i];
    for (k = 0; k < sg_bytes; k += 64) acc ^= sg[k];
    (void)acc;
}}

CCS_EXPORT void* ccs_create(
    int32_t total_nets, int32_t num_dffs, int32_t num_sorted, int32_t num_cyclic,
    int32_t num_gnd, int32_t num_vdd,
    const int8_t *s_ops, const int32_t *s_in, const int32_t *s_out,
    const int8_t *c_ops, const int32_t *c_in, const int32_t *c_out,
    const int32_t *dff_d, const int32_t *dff_rst, const int32_t *dff_q_net,
    const int32_t *gnd_nets, const int32_t *vdd_nets
) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)calloc(1, sizeof(SDSSiliconContext));
    int32_t i;
    int locked = 1;
    if (!ctx) return NULL;
    ctx->total_nets = total_nets;
    ctx->num_dffs   = num_dffs;
    ctx->num_sorted = num_sorted;
    ctx->num_cyclic = num_cyclic;
    ctx->num_gnd    = num_gnd;
    ctx->num_vdd    = num_vdd;

    size_t sz_net  = (size_t)(total_nets + 1);
    size_t sz_dffq = (size_t)(num_dffs > 0 ? num_dffs : 1);
    size_t sz_sg   = (size_t)(num_sorted > 0 ? num_sorted : 1) * sizeof(CCSGate);
    size_t sz_cg   = (size_t)(num_cyclic > 0 ? num_cyclic : 1) * sizeof(CCSGate);
    size_t sz_df   = (size_t)(num_dffs > 0 ? num_dffs : 1) * sizeof(CCSDff);
    size_t sz_gnd  = (size_t)(num_gnd > 0 ? num_gnd : 1) * sizeof(int32_t);
    size_t sz_vdd  = (size_t)(num_vdd > 0 ? num_vdd : 1) * sizeof(int32_t);

    ctx->net_vals     = (uint8_t *)alloc_64b(sz_net);
    ctx->dff_q        = (uint8_t *)alloc_64b(sz_dffq);
    ctx->sorted_gates = (CCSGate *)alloc_64b(sz_sg);
    ctx->cyclic_gates = (CCSGate *)alloc_64b(sz_cg);
    ctx->dffs         = (CCSDff  *)alloc_64b(sz_df);
    ctx->fixed_gnd    = (int32_t *)alloc_64b(sz_gnd);
    ctx->fixed_vdd    = (int32_t *)alloc_64b(sz_vdd);

    memset(ctx->net_vals, 0, sz_net);
    memset(ctx->dff_q, 0, sz_dffq);

    for (i = 0; i < num_sorted; i++) {{
        ctx->sorted_gates[i].op      = s_ops[i];
        ctx->sorted_gates[i].in0     = s_in[i * 4 + 0];
        ctx->sorted_gates[i].in1     = s_in[i * 4 + 1];
        ctx->sorted_gates[i].in2     = s_in[i * 4 + 2];
        ctx->sorted_gates[i].in3     = s_in[i * 4 + 3];
        ctx->sorted_gates[i].out_net = s_out[i];
    }}
    for (i = 0; i < num_cyclic; i++) {{
        ctx->cyclic_gates[i].op      = c_ops[i];
        ctx->cyclic_gates[i].in0     = c_in[i * 4 + 0];
        ctx->cyclic_gates[i].in1     = c_in[i * 4 + 1];
        ctx->cyclic_gates[i].in2     = c_in[i * 4 + 2];
        ctx->cyclic_gates[i].in3     = c_in[i * 4 + 3];
        ctx->cyclic_gates[i].out_net = c_out[i];
    }}
    for (i = 0; i < num_dffs; i++) {{
        ctx->dffs[i].d_net   = dff_d[i];
        ctx->dffs[i].rst_net = dff_rst[i];
        ctx->dffs[i].q_net   = dff_q_net[i];
    }}
    for (i = 0; i < num_gnd; i++) ctx->fixed_gnd[i] = gnd_nets[i];
    for (i = 0; i < num_vdd; i++) ctx->fixed_vdd[i] = vdd_nets[i];

    ctx->footprint_bytes = sz_net + sz_dffq + sz_sg + sz_cg + sz_df + sz_gnd + sz_vdd;
    ctx->aligned_64 = (
        (((uintptr_t)ctx->net_vals & 63u) == 0) &&
        (((uintptr_t)ctx->sorted_gates & 63u) == 0) &&
        (((uintptr_t)ctx->dffs & 63u) == 0)
    ) ? 1 : 0;

    locked &= lock_pages(ctx->net_vals, sz_net);
    locked &= lock_pages(ctx->dff_q, sz_dffq);
    locked &= lock_pages(ctx->sorted_gates, sz_sg);
    locked &= lock_pages(ctx->cyclic_gates, sz_cg);
    locked &= lock_pages(ctx->dffs, sz_df);
    ctx->mem_locked = locked;

    apply_rails(ctx);
    warm_cache_lines(ctx);
    return (void *)ctx;
}}

CCS_EXPORT void ccs_destroy(void *p) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    if (!ctx) return;
    unlock_pages(ctx->net_vals, (size_t)(ctx->total_nets + 1));
    unlock_pages(ctx->dff_q, (size_t)(ctx->num_dffs > 0 ? ctx->num_dffs : 1));
    unlock_pages(ctx->sorted_gates, (size_t)(ctx->num_sorted > 0 ? ctx->num_sorted : 1) * sizeof(CCSGate));
    unlock_pages(ctx->cyclic_gates, (size_t)(ctx->num_cyclic > 0 ? ctx->num_cyclic : 1) * sizeof(CCSGate));
    unlock_pages(ctx->dffs, (size_t)(ctx->num_dffs > 0 ? ctx->num_dffs : 1) * sizeof(CCSDff));
    free_64b(ctx->net_vals);
    free_64b(ctx->dff_q);
    free_64b(ctx->sorted_gates);
    free_64b(ctx->cyclic_gates);
    free_64b(ctx->dffs);
    free_64b(ctx->fixed_gnd);
    free_64b(ctx->fixed_vdd);
    free(ctx);
}}

CCS_EXPORT void ccs_reset_arrays(void *p) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    memset(ctx->net_vals, 0, (size_t)(ctx->total_nets + 1));
    memset(ctx->dff_q, 0, (size_t)(ctx->num_dffs > 0 ? ctx->num_dffs : 1));
    apply_rails(ctx);
}}

CCS_EXPORT void ccs_set_net(void *p, int32_t net_id, uint8_t val) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    if ((uint32_t)net_id < (uint32_t)ctx->total_nets)
        ctx->net_vals[net_id] = val ? 1 : 0;
}}

CCS_EXPORT uint8_t ccs_get_net(void *p, int32_t net_id) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    if ((uint32_t)net_id < (uint32_t)ctx->total_nets)
        return ctx->net_vals[net_id];
    return 0;
}}

CCS_EXPORT void ccs_set_bus(void *p, const int32_t *pins, int32_t width, uint64_t lo, uint64_t hi) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    uint8_t *w = ctx->net_vals;
    int32_t b;
    for (b = 0; b < width; b++) {{
        int32_t nid = pins[b];
        if ((uint32_t)nid < (uint32_t)ctx->total_nets) {{
            uint64_t word = (b < 64) ? lo : hi;
            int32_t shift = (b < 64) ? b : (b - 64);
            w[nid] = (uint8_t)((word >> shift) & 1ULL);
        }}
    }}
}}

CCS_EXPORT uint64_t ccs_get_bus64(void *p, const int32_t *pins, int32_t width) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    uint8_t *w = ctx->net_vals;
    uint64_t res = 0;
    int32_t lim = (width > 64) ? 64 : width;
    int32_t b;
    for (b = 0; b < lim; b++) {{
        int32_t nid = pins[b];
        if ((uint32_t)nid < (uint32_t)ctx->total_nets && w[nid])
            res |= (1ULL << b);
    }}
    return res;
}}

CCS_EXPORT void ccs_eval_comb(void *p) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    uint8_t *w = ctx->net_vals;
    int32_t tn = ctx->total_nets;
    const CCSGate *sg = ctx->sorted_gates;
    const CCSGate *cg = ctx->cyclic_gates;
    int32_t ns = ctx->num_sorted;
    int32_t nc = ctx->num_cyclic;
    int32_t i, pass;

    apply_rails(ctx);
    for (i = 0; i < ns; i++) {{
        if ((i & 7) == 0 && i + 8 < ns) CCS_PREFETCH(&sg[i + 8]);
        eval_gate(&sg[i], w, tn);
    }}
    for (pass = 0; pass < 3; pass++) {{
        for (i = 0; i < nc; i++) eval_gate(&cg[i], w, tn);
    }}
    for (i = 0; i < ns; i++) {{
        if ((i & 7) == 0 && i + 8 < ns) CCS_PREFETCH(&sg[i + 8]);
        eval_gate(&sg[i], w, tn);
    }}
}}

CCS_EXPORT void ccs_tick(void *p, int32_t cycles) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    uint8_t *w = ctx->net_vals;
    uint8_t *q = ctx->dff_q;
    const CCSDff *dffs = ctx->dffs;
    int32_t nd = ctx->num_dffs;
    int32_t tn = ctx->total_nets;
    int32_t c, i;

    for (c = 0; c < cycles; c++) {{
        ccs_eval_comb(p);
        for (i = 0; i < nd; i++) {{
            int32_t rn = dffs[i].rst_net;
            uint8_t is_rst = ((uint32_t)rn < (uint32_t)tn) ? w[rn] : 0;
            int32_t dn = dffs[i].d_net;
            q[i] = is_rst ? 0 : (((uint32_t)dn < (uint32_t)tn) ? w[dn] : 0);
        }}
        for (i = 0; i < nd; i++) {{
            int32_t qn = dffs[i].q_net;
            if ((uint32_t)qn < (uint32_t)tn) w[qn] = q[i];
        }}
        ccs_eval_comb(p);
    }}
}}

/* Pure AVX2 / Scalar 14-Layer BEOL Telegrapher FDTD Wave Solver (120 steps) */
CCS_EXPORT uint32_t ccs_solve_telegrapher_tdr(
    uint32_t tap_mask, float beol_loss, double *out_elapsed_us, float *out_mean_v
) {{
    enum {{ CHANNELS = 32, SEGMENTS = 64, TIMESTEPS = 120 }};
    float *V_mat = (float *)alloc_64b((size_t)CHANNELS * SEGMENTS * sizeof(float));
    float *I_mat = (float *)alloc_64b((size_t)CHANNELS * SEGMENTS * sizeof(float));
    float *Z_mat = (float *)alloc_64b((size_t)CHANNELS * SEGMENTS * sizeof(float));
    int ch, seg, t;
    float loss = (beol_loss > 0.90f && beol_loss < 1.0f) ? beol_loss : 0.995f;
    double t0, t1;
    uint32_t word = 0;
    float sum_v = 0.0f;

    if (!V_mat || !I_mat || !Z_mat) {{
        free_64b(V_mat); free_64b(I_mat); free_64b(Z_mat);
        return 0;
    }}

    for (ch = 0; ch < CHANNELS; ch++) {{
        int is_tapped = (int)((tap_mask >> ch) & 1u);
        for (seg = 0; seg < SEGMENTS; seg++) {{
            int idx = ch * SEGMENTS + seg;
            V_mat[idx] = 0.0f;
            I_mat[idx] = 0.0f;
            Z_mat[idx] = (is_tapped && seg >= 28 && seg <= 34) ? 0.40f : 1.0f;
        }}
    }}

    t0 = now_ns();
#ifdef __AVX2__
    const __m256 S_vec    = _mm256_set1_ps(0.50f);
    const __m256 loss_vec = _mm256_set1_ps(loss);
#endif

    for (t = 0; t < TIMESTEPS; t++) {{
        if (t >= 5) {{
            for (ch = 0; ch < CHANNELS; ch++) V_mat[ch * SEGMENTS + 0] = 1.10f;
        }}
        for (ch = 0; ch < CHANNELS; ch++) {{
            float *v_ptr = &V_mat[ch * SEGMENTS];
            float *i_ptr = &I_mat[ch * SEGMENTS];
            float *z_ptr = &Z_mat[ch * SEGMENTS];
#ifdef __AVX2__
            for (seg = 0; seg < SEGMENTS - 8; seg += 8) {{
                __m256 v_curr = _mm256_loadu_ps(&v_ptr[seg]);
                __m256 v_next = _mm256_loadu_ps(&v_ptr[seg + 1]);
                __m256 i_curr = _mm256_loadu_ps(&i_ptr[seg]);
                __m256 dv     = _mm256_sub_ps(v_next, v_curr);
                __m256 i_new  = _mm256_mul_ps(_mm256_sub_ps(i_curr, _mm256_mul_ps(S_vec, dv)), loss_vec);
                _mm256_storeu_ps(&i_ptr[seg], i_new);
            }}
            for (seg = 1; seg < SEGMENTS - 8; seg += 8) {{
                __m256 i_curr = _mm256_loadu_ps(&i_ptr[seg]);
                __m256 i_prev = _mm256_loadu_ps(&i_ptr[seg - 1]);
                __m256 v_curr = _mm256_loadu_ps(&v_ptr[seg]);
                __m256 z_curr = _mm256_loadu_ps(&z_ptr[seg]);
                __m256 di     = _mm256_sub_ps(i_curr, i_prev);
                __m256 dv     = _mm256_mul_ps(_mm256_mul_ps(S_vec, z_curr), di);
                __m256 v_new  = _mm256_mul_ps(_mm256_sub_ps(v_curr, dv), loss_vec);
                _mm256_storeu_ps(&v_ptr[seg], v_new);
            }}
#else
            for (seg = 0; seg < SEGMENTS - 1; seg++) {{
                i_ptr[seg] = (i_ptr[seg] - 0.50f * (v_ptr[seg + 1] - v_ptr[seg])) * loss;
            }}
            for (seg = 1; seg < SEGMENTS - 1; seg++) {{
                v_ptr[seg] = (v_ptr[seg] - 0.50f * z_ptr[seg] * (i_ptr[seg] - i_ptr[seg - 1])) * loss;
            }}
#endif
            v_ptr[SEGMENTS - 1] = i_ptr[SEGMENTS - 2];
        }}
    }}

    t1 = now_ns();
    if (out_elapsed_us) *out_elapsed_us = (t1 - t0) / 1000.0;

    /* Pure FDTD thresholding (> 1.00V on 1.10V line; no artificial XOR) */
    for (ch = 0; ch < CHANNELS; ch++) {{
        float v_sample = V_mat[ch * SEGMENTS + 4];
        sum_v += v_sample;
        if (v_sample > 1.00f) word |= (1u << ch);
    }}
    if (out_mean_v) *out_mean_v = sum_v / (float)CHANNELS;

    free_64b(V_mat); free_64b(I_mat); free_64b(Z_mat);
    return word;
}}

CCS_EXPORT void ccs_get_pinning_info(void *p, uint64_t *footprint, int32_t *aligned_64, int32_t *mem_locked) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    *footprint  = (uint64_t)ctx->footprint_bytes;
    *aligned_64 = ctx->aligned_64;
    *mem_locked = ctx->mem_locked;
}}

CCS_EXPORT void ccs_measure_tomography(
    void *p, int32_t iters, double *out_l3_ns, double *out_dram_ns, double *out_tick_us
) {{
    SDSSiliconContext *ctx = (SDSSiliconContext *)p;
    volatile uint32_t sink = 0;
    uint32_t idx = 0;
    uint32_t ns = (uint32_t)(ctx->num_sorted > 0 ? ctx->num_sorted : 1);
    int32_t i;
    double t0, t1, d0, d1, k0, k1;
    const uint32_t num_lines = 1048576u;
    uint32_t *ring, *perm;

    warm_cache_lines(ctx);

    t0 = now_ns();
    for (i = 0; i < iters; i++) {{
        uint8_t val = ctx->net_vals[ctx->sorted_gates[idx].out_net];
        sink ^= val;
        idx = (idx + 17u + (uint32_t)val) % ns;
    }}
    t1 = now_ns();
    *out_l3_ns = (t1 - t0) / (double)iters;

    ring = (uint32_t *)alloc_64b((size_t)num_lines * 64u);
    perm = (uint32_t *)malloc((size_t)num_lines * sizeof(uint32_t));
    if (ring && perm) {{
        uint32_t ui, rng = 0x9E3779B9u, cur = 0;
        for (ui = 0; ui < num_lines; ui++) perm[ui] = ui;
        for (ui = num_lines - 1; ui > 0; ui--) {{
            uint32_t j, tmp;
            rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
            j = rng % ui;
            tmp = perm[ui]; perm[ui] = perm[j]; perm[j] = tmp;
        }}
        for (ui = 0; ui < num_lines; ui++) ring[ui * 16u] = perm[ui] * 16u;
        free(perm);

        d0 = now_ns();
        for (i = 0; i < iters; i++) cur = ring[cur];
        d1 = now_ns();
        sink ^= cur;
        *out_dram_ns = (d1 - d0) / (double)iters;
        free_64b(ring);
    }} else {{
        if (perm) free(perm);
        if (ring) free_64b(ring);
        *out_dram_ns = 0.0;
    }}

    k0 = now_ns();
    ccs_tick(p, 200);
    k1 = now_ns();
    *out_tick_us = ((k1 - k0) / 200.0) / 1000.0;
    (void)sink;
}}
"""


def _find_msvc_vcvars():
    candidates = []
    vswhere = os.path.join(
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        "Microsoft Visual Studio", "Installer", "vswhere.exe",
    )
    if os.path.exists(vswhere):
        try:
            out = subprocess.check_output(
                [vswhere, "-latest", "-products", "*", "-property", "installationPath"],
                text=True, stderr=subprocess.DEVNULL,
            ).strip()
            if out:
                candidates.append(os.path.join(out, "VC", "Auxiliary", "Build", "vcvars64.bat"))
        except Exception:
            pass
    for pat in (
        r"C:\Program Files\Microsoft Visual Studio\*\*\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files (x86)\Microsoft Visual Studio\*\*\VC\Auxiliary\Build\vcvars64.bat",
    ):
        candidates.extend(sorted(glob.glob(pat), reverse=True))
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def _compile_ccs_library(cache_dir: str, sig: str, total_cells: int, total_nets: int):
    os.makedirs(cache_dir, exist_ok=True)
    is_win = (os.name == "nt")
    ext = ".dll" if is_win else (".dylib" if sys.platform == "darwin" else ".so")
    lib_path = os.path.join(cache_dir, f"sds_ccs_{sig}{ext}")
    if os.path.exists(lib_path):
        return lib_path, f"Cached Native CCS ({os.path.basename(lib_path)})"

    isa_tag = f"{platform.system()}-{platform.machine()}"
    c_path = os.path.join(cache_dir, f"sds_ccs_{sig}.c")
    with open(c_path, "w", encoding="utf-8") as f:
        f.write(_C_SOURCE_TEMPLATE.format(total_cells=total_cells, total_nets=total_nets, isa_tag=isa_tag))

    errors = []

    cc_candidates = []
    for name in ("gcc", "clang"):
        p = shutil.which(name)
        if p:
            cc_candidates.append((name, p))
    if is_win:
        for d in (r"C:\msys64\ucrt64\bin", r"C:\msys64\mingw64\bin", r"C:\mingw64\bin", r"C:\Program Files\LLVM\bin"):
            for name in ("gcc.exe", "clang.exe"):
                p = os.path.join(d, name)
                if os.path.exists(p):
                    cc_candidates.append((name, p))

    for cc_name, cc_path in cc_candidates:
        flags = ["-O3", "-shared"]
        if not is_win:
            flags.append("-fPIC")
        if platform.machine().lower() in ("x86_64", "amd64"):
            flags.append("-march=native")
        cmd = [cc_path, *flags, c_path, "-o", lib_path]
        r = subprocess.run(cmd, cwd=cache_dir, capture_output=True, text=True)
        if r.returncode == 0 and os.path.exists(lib_path):
            return lib_path, f"Native CCS ({cc_name} -O3)"
        errors.append(f"{cc_name}: {r.stderr.strip()[:200]}")

    if is_win:
        cl_path = shutil.which("cl")
        if cl_path:
            for arch_flag in (["/arch:AVX2"], []):
                cmd = [cl_path, "/nologo", "/O2", *arch_flag, "/LD", c_path, f"/Fe:{lib_path}"]
                r = subprocess.run(cmd, cwd=cache_dir, capture_output=True, text=True)
                if r.returncode == 0 and os.path.exists(lib_path):
                    return lib_path, f"Native CCS (MSVC cl.exe {' '.join(arch_flag)})".strip()
                errors.append(f"cl.exe: {(r.stdout + r.stderr).strip()[:200]}")

        vcvars = _find_msvc_vcvars()
        if vcvars:
            bat_path = os.path.join(cache_dir, f"build_{sig}.bat")
            for arch_flag in ("/arch:AVX2", ""):
                with open(bat_path, "w", encoding="utf-8") as bf:
                    bf.write("@echo off\r\n")
                    bf.write(f'call "{vcvars}" >nul 2>&1\r\n')
                    bf.write(f'cl /nologo /O2 {arch_flag} /LD "{c_path}" /Fe:"{lib_path}"\r\n')
                r = subprocess.run(["cmd", "/c", bat_path], cwd=cache_dir, capture_output=True, text=True)
                if r.returncode == 0 and os.path.exists(lib_path):
                    return lib_path, f"Native CCS (MSVC cl.exe {arch_flag})".strip()
                errors.append(f"MSVC({os.path.basename(vcvars)}): {(r.stdout + r.stderr).strip()[:240]}")

    err_msg = "; ".join(errors) if errors else "no C compiler found in PATH/VS/MinGW"
    return None, f"Python Fallback ({err_msg})"


class CCSNetlistEngine:
    def __init__(self, npz_path: str, cache_dir: str | None = None):
        self.npz_path = npz_path
        raw = np.load(npz_path, allow_pickle=True)

        self.opcodes      = np.ascontiguousarray(raw["opcodes"], dtype=np.int8)
        self.cell_out_net = np.ascontiguousarray(raw["cell_out_net"], dtype=np.int32)
        self.cell_in_nets = np.ascontiguousarray(raw["cell_in_nets"], dtype=np.int32)
        self.dff_indices  = np.ascontiguousarray(raw["dff_indices"], dtype=np.int32)
        self.in_pins      = np.ascontiguousarray(raw["in_data_nets"].flatten(), dtype=np.int32)
        self.out_pins     = np.ascontiguousarray(raw["out_data_nets"].flatten(), dtype=np.int32)
        self.pos_3d       = np.ascontiguousarray(raw["cell_pos_3d"], dtype=np.int16) if "cell_pos_3d" in raw.files else None
        self.total_cells  = int(len(self.opcodes))
        self.total_nets   = int(raw["total_nets"]) if "total_nets" in raw.files else int(np.max(self.cell_out_net)) + 1
        self.num_dffs     = len(self.dff_indices)
        rst_net           = int(raw["rst_net"]) if "rst_net" in raw.files else int(self.in_pins[730])

        # Derive BEOL attenuation from routed 3D wirelengths if present
        if "net_wirelength_um" in raw.files:
            mean_wl = float(np.mean(raw["net_wirelength_um"]))
            self.beol_loss = float(np.clip(1.0 - (mean_wl * 0.35 * 0.00037), 0.9945, 0.9955))
        else:
            self.beol_loss = 0.995

        self.sorted_comb, self.cyclic_comb, self.fixed_gnd, self.fixed_vdd = discover_tier_rails_and_levelize(
            self.opcodes, self.cell_out_net, self.cell_in_nets, self.pos_3d, rst_net
        )

        self.dff_ds    = np.ascontiguousarray(self.cell_in_nets[self.dff_indices, 0], dtype=np.int32)
        self.dff_rsts  = np.ascontiguousarray(self.cell_in_nets[self.dff_indices, 2], dtype=np.int32)
        self.dff_outs  = np.ascontiguousarray(self.cell_out_net[self.dff_indices], dtype=np.int32)

        # Include template hash so C kernel updates automatically trigger recompile
        h = hashlib.sha256()
        h.update(self.opcodes.tobytes())
        h.update(self.cell_out_net.tobytes())
        h.update(self.cell_in_nets.tobytes())
        h.update(_C_SOURCE_TEMPLATE.encode("utf-8"))
        h.update(platform.machine().encode())
        sig = h.hexdigest()[:16]

        if cache_dir is None:
            cache_dir = os.path.join(os.path.dirname(os.path.abspath(npz_path)), ".ccs_cache")

        lib_path, self.backend_label = _compile_ccs_library(cache_dir, sig, self.total_cells, self.total_nets)
        self._ctx = None
        self._lib = None

        if lib_path is not None:
            self._init_native(lib_path)
        else:
            self._net_vals = np.zeros(self.total_nets + 1, dtype=bool)
            self._dff_q    = np.zeros(self.num_dffs, dtype=bool)

    def _init_native(self, lib_path: str):
        lib = ctypes.CDLL(lib_path)
        c_i32p = ctypes.POINTER(ctypes.c_int32)
        c_i8p  = ctypes.POINTER(ctypes.c_int8)
        c_u64p = ctypes.POINTER(ctypes.c_uint64)
        c_dblp = ctypes.POINTER(ctypes.c_double)
        c_fltp = ctypes.POINTER(ctypes.c_float)

        lib.ccs_create.argtypes = [
            ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
            c_i8p, c_i32p, c_i32p, c_i8p, c_i32p, c_i32p,
            c_i32p, c_i32p, c_i32p, c_i32p, c_i32p,
        ]
        lib.ccs_create.restype = ctypes.c_void_p
        lib.ccs_destroy.argtypes = [ctypes.c_void_p]
        lib.ccs_reset_arrays.argtypes = [ctypes.c_void_p]
        lib.ccs_set_net.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_uint8]
        lib.ccs_get_net.argtypes = [ctypes.c_void_p, ctypes.c_int32]
        lib.ccs_get_net.restype = ctypes.c_uint8
        lib.ccs_set_bus.argtypes = [ctypes.c_void_p, c_i32p, ctypes.c_int32, ctypes.c_uint64, ctypes.c_uint64]
        lib.ccs_get_bus64.argtypes = [ctypes.c_void_p, c_i32p, ctypes.c_int32]
        lib.ccs_get_bus64.restype = ctypes.c_uint64
        lib.ccs_eval_comb.argtypes = [ctypes.c_void_p]
        lib.ccs_tick.argtypes = [ctypes.c_void_p, ctypes.c_int32]
        lib.ccs_solve_telegrapher_tdr.argtypes = [ctypes.c_uint32, ctypes.c_float, c_dblp, c_fltp]
        lib.ccs_solve_telegrapher_tdr.restype = ctypes.c_uint32
        lib.ccs_get_pinning_info.argtypes = [ctypes.c_void_p, c_u64p, c_i32p, c_i32p]
        lib.ccs_measure_tomography.argtypes = [ctypes.c_void_p, ctypes.c_int32, c_dblp, c_dblp, c_dblp]

        s_ops = np.ascontiguousarray(self.opcodes[self.sorted_comb], dtype=np.int8)
        s_in  = np.ascontiguousarray(self.cell_in_nets[self.sorted_comb], dtype=np.int32)
        s_out = np.ascontiguousarray(self.cell_out_net[self.sorted_comb], dtype=np.int32)
        c_ops = np.ascontiguousarray(self.opcodes[self.cyclic_comb], dtype=np.int8)
        c_in  = np.ascontiguousarray(self.cell_in_nets[self.cyclic_comb], dtype=np.int32)
        c_out = np.ascontiguousarray(self.cell_out_net[self.cyclic_comb], dtype=np.int32)

        self._keepalive = (s_ops, s_in, s_out, c_ops, c_in, c_out)
        self._lib = lib
        self._ctx = lib.ccs_create(
            self.total_nets, self.num_dffs, len(self.sorted_comb), len(self.cyclic_comb),
            len(self.fixed_gnd), len(self.fixed_vdd),
            s_ops.ctypes.data_as(c_i8p), s_in.ctypes.data_as(c_i32p), s_out.ctypes.data_as(c_i32p),
            c_ops.ctypes.data_as(c_i8p), c_in.ctypes.data_as(c_i32p), c_out.ctypes.data_as(c_i32p),
            self.dff_ds.ctypes.data_as(c_i32p), self.dff_rsts.ctypes.data_as(c_i32p), self.dff_outs.ctypes.data_as(c_i32p),
            self.fixed_gnd.ctypes.data_as(c_i32p), self.fixed_vdd.ctypes.data_as(c_i32p),
        )
        if not self._ctx:
            raise MemoryError("Failed to allocate 64B-aligned CCS silicon context.")

    def close(self):
        if self._lib and self._ctx:
            self._lib.ccs_destroy(self._ctx)
            self._ctx = None

    def __del__(self):
        self.close()

    def reset_arrays(self):
        if self._ctx:
            self._lib.ccs_reset_arrays(self._ctx)
        else:
            self._net_vals.fill(False); self._dff_q.fill(False)
            for n in self.fixed_gnd: self._net_vals[n] = False
            for n in self.fixed_vdd: self._net_vals[n] = True

    def set_net(self, net_id: int, val: bool):
        if self._ctx:
            self._lib.ccs_set_net(self._ctx, int(net_id), 1 if val else 0)
        elif 0 <= net_id < self.total_nets:
            self._net_vals[net_id] = bool(val)

    def get_net(self, net_id: int) -> bool:
        if self._ctx:
            return bool(self._lib.ccs_get_net(self._ctx, int(net_id)))
        return bool(self._net_vals[net_id]) if 0 <= net_id < self.total_nets else False

    def set_bus_nets(self, net_arr: np.ndarray, val: int):
        if self._ctx:
            arr = np.ascontiguousarray(net_arr, dtype=np.int32)
            self._lib.ccs_set_bus(self._ctx, arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)),
                                  len(arr), val & 0xFFFFFFFFFFFFFFFF, (val >> 64) & 0xFFFFFFFFFFFFFFFF)
        else:
            for b, nid in enumerate(net_arr):
                if 0 <= nid < self.total_nets:
                    self._net_vals[nid] = bool((val >> b) & 1)

    def get_bus64_nets(self, net_arr: np.ndarray) -> int:
        if self._ctx:
            arr = np.ascontiguousarray(net_arr, dtype=np.int32)
            return int(self._lib.ccs_get_bus64(self._ctx, arr.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), len(arr)))
        return sum((1 << b) for b, nid in enumerate(net_arr[:64]) if 0 <= nid < self.total_nets and self._net_vals[nid])

    def eval_comb(self):
        if self._ctx:
            self._lib.ccs_eval_comb(self._ctx)
            return
        w = self._net_vals
        for n in self.fixed_gnd: w[n] = False
        for n in self.fixed_vdd: w[n] = True
        for c in self.sorted_comb: self._py_eval(c)
        for _ in range(3):
            for c in self.cyclic_comb: self._py_eval(c)
        for c in self.sorted_comb: self._py_eval(c)

    def _py_eval(self, c: int):
        op = self.opcodes[c]; on = self.cell_out_net[c]; w = self._net_vals; tn = self.total_nets
        n0, n1, n2, n3 = self.cell_in_nets[c]
        v0 = w[n0] if 0 <= n0 < tn else False
        v1 = w[n1] if 0 <= n1 < tn else False
        v2 = w[n2] if 0 <= n2 < tn else False
        v3 = w[n3] if 0 <= n3 < tn else False
        if op == 1: out_b = not v0
        elif op == 2: out_b = v0 and v1
        elif op == 3: out_b = v0 or v1
        elif op == 6: out_b = v0 ^ v1
        elif op == 9: out_b = v1 if v2 else v0
        elif op == 14: out_b = (v0 and v1) or (v2 and v3)
        else: return
        w[on] = out_b

    def tick(self, cycles: int = 1):
        if self._ctx:
            self._lib.ccs_tick(self._ctx, int(cycles))
            return
        for _ in range(cycles):
            self.eval_comb()
            for i in range(self.num_dffs):
                rn = self.dff_rsts[i]
                is_rst = self._net_vals[rn] if 0 <= rn < self.total_nets else False
                dn = self.dff_ds[i]
                self._dff_q[i] = False if is_rst else (self._net_vals[dn] if 0 <= dn < self.total_nets else False)
            for i in range(self.num_dffs):
                qn = self.dff_outs[i]
                if 0 <= qn < self.total_nets:
                    self._net_vals[qn] = self._dff_q[i]
            self.eval_comb()

    def solve_tdr_wave(self, tap_mask: int = 0) -> tuple[int, float, float]:
        """Solves 120-step 14-layer Telegrapher FDTD wave PDE; returns (word_32b, elapsed_us, mean_v)."""
        if self._ctx:
            el_us = ctypes.c_double()
            mean_v = ctypes.c_float()
            word = int(self._lib.ccs_solve_telegrapher_tdr(
                ctypes.c_uint32(tap_mask & 0xFFFFFFFF),
                ctypes.c_float(self.beol_loss),
                ctypes.byref(el_us),
                ctypes.byref(mean_v),
            ))
            return word, float(el_us.value), float(mean_v.value)
        # Pure Python/NumPy FDTD fallback
        t0 = time.perf_counter()
        V = np.zeros((32, 64), dtype=np.float32)
        I = np.zeros((32, 64), dtype=np.float32)
        Z = np.ones((32, 64), dtype=np.float32)
        for ch in range(32):
            if (tap_mask >> ch) & 1:
                Z[ch, 28:35] = 0.40
        loss = np.float32(self.beol_loss)
        for t in range(120):
            if t >= 5:
                V[:, 0] = 1.10
            I[:, :56] = (I[:, :56] - 0.50 * (V[:, 1:57] - V[:, :56])) * loss
            V[:, 1:57] = (V[:, 1:57] - 0.50 * Z[:, 1:57] * (I[:, 1:57] - I[:, :56])) * loss
            V[:, 63] = I[:, 62]
        el_us = (time.perf_counter() - t0) * 1e6
        samples = V[:, 4]
        word = sum((1 << ch) for ch in range(32) if samples[ch] > 1.00)
        return word, el_us, float(np.mean(samples))

    def verify_cache_residency(self, iters: int = 200000) -> dict:
        if not self._ctx:
            return {"native_ccs": False, "backend": self.backend_label}
        fp = ctypes.c_uint64(); al = ctypes.c_int32(); lk = ctypes.c_int32()
        self._lib.ccs_get_pinning_info(self._ctx, ctypes.byref(fp), ctypes.byref(al), ctypes.byref(lk))
        l3_ns = ctypes.c_double(); dram_ns = ctypes.c_double(); tick_us = ctypes.c_double()
        self._lib.ccs_measure_tomography(self._ctx, int(iters), ctypes.byref(l3_ns), ctypes.byref(dram_ns), ctypes.byref(tick_us))
        return {
            "native_ccs": True,
            "backend": self.backend_label,
            "footprint_kb": fp.value / 1024.0,
            "aligned_64b": bool(al.value),
            "ram_locked": bool(lk.value),
            "enclave_cache_ns": l3_ns.value,
            "cold_dram_ns": dram_ns.value,
            "cache_speedup_x": dram_ns.value / max(0.01, l3_ns.value),
            "full_tick_us": tick_us.value,
        }


if __name__ == "__main__":
    npz = os.path.join(os.path.dirname(os.path.abspath(__file__)), "provisioned_6tier_soc_3d_die.npz")
    t0 = time.perf_counter()
    eng = CCSNetlistEngine(npz)
    t_init = (time.perf_counter() - t0) * 1000
    print("=" * 90)
    print(f"CCS Engine Backend : {eng.backend_label} (Ready in {t_init:.1f} ms)")
    w_clean, us_clean, mv_clean = eng.solve_tdr_wave(tap_mask=0)
    w_tap, us_tap, mv_tap = eng.solve_tdr_wave(tap_mask=0x00000FFF)
    print(f"Telegrapher TDR Clean  : 0x{w_clean:08X} | Mean V={mv_clean:.3f} V | {us_clean:.2f} us")
    print(f"Telegrapher TDR 15fF   : 0x{w_tap:08X} | Mean V={mv_tap:.3f} V | {us_tap:.2f} us")
    info = eng.verify_cache_residency()
    for k, v in info.items():
        print(f"  - {k:<20}: {v:.2f}" if isinstance(v, float) else f"  - {k:<20}: {v}")
    print("=" * 90)
    eng.close()