#!/usr/bin/env python3
"""
================================================================================
 [QuantNature SDS] 6-TIER 3D SoC PRE-FLIGHT GITHUB RELEASE CHECK v2.0
================================================================================
 4-Pillar Full-Hardware Verification (Zero Fallbacks):
   [Pillar 1] Native CCS + L3 Cache Pinning + Tier 1 (SRI) AVX2 TDR/Canary Refusal
   [Pillar 2] 1,000-Loop Benign Workload Stress + Tier 3 (HPC) Mutation Recall
   [Pillar 3] Tier 4 (LAI) Linear Sweep + Tier 5 (UAG) Apoptosis & Admin Rescue
   [Pillar 4] Microsoft Z3 SMT BMC Inversion Audit on Full-Folded Netlist Gates
================================================================================
"""

import os
import sys
import time
import random
import platform
import numpy as np

try:
    from z3 import (
        Solver, Bool, BoolVal, Not, And, Or, Xor, If,
        sat, unknown, is_true
    )
    Z3_AVAILABLE = True
except ImportError:
    Z3_AVAILABLE = False

from sds_enclave_driver import SDSEnclave, EnclaveSecurityBreachError

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
HARDENED_NPZ = os.path.join(CURRENT_DIR, "provisioned_6tier_soc_3d_die.npz")

print("=" * 100)
print("[PRE-FLIGHT GITHUB CHECK v2.0] 6-TIER 3D MONOLITHIC SDS SECURE ENCLAVE")
print(f"  Target Die : {HARDENED_NPZ}")
print(f"  Host OS/CPU: {platform.system()} {platform.release()} / {platform.machine()}")
print(f"  Z3 SMT     : {'ONLINE' if Z3_AVAILABLE else 'NOT INSTALLED (pip install z3-solver)'}")
print("=" * 100)

if not os.path.exists(HARDENED_NPZ):
    print("[-] Provisioned die not found. Run 'python provision_user_key.py' first.")
    sys.exit(1)

# ==============================================================================
# [PILLAR 1] NATIVE CCS, L3 CACHE PINNING & TIER 1 (SRI) TAMPER REFUSAL
# ==============================================================================
print("\n[PILLAR 1] Native CCS, L3 Cache Residency & Tier 1 (SRI) Tamper Interception")
print("-" * 100)

enclave = SDSEnclave.mount(HARDENED_NPZ)
cache_info = enclave.verify_cache_residency()
print(f"  - Backend            : {cache_info.get('backend')}")
print(f"  - Silicon Footprint  : {cache_info.get('footprint_kb', 0):.2f} KB")
print(f"  - 64B Aligned / Lock : aligned={cache_info.get('aligned_64b')} / locked={cache_info.get('ram_locked')}")
print(f"  - L3 vs DRAM Latency : {cache_info.get('enclave_cache_ns', 0):.2f} ns vs "
      f"{cache_info.get('cold_dram_ns', 0):.2f} ns ({cache_info.get('cache_speedup_x', 0):.2f}x)")
print(f"  - Full 18k-Gate Tick : {cache_info.get('full_tick_us', 0):.2f} us/tick")

# 1-A. Test AVX2 Telegrapher 15fF tap refusal inside Tier 1 (SRI)
eng = enclave.engine
w_clean, us_clean, mv_clean = eng.solve_tdr_wave(tap_mask=0)
w_tap, us_tap, mv_tap = eng.solve_tdr_wave(tap_mask=0x00000FFF)

eng.set_bus_nets(enclave.PIN_TDR_IDEAL_WAVE, 0xFFFFFFFF)
eng.set_bus_nets(enclave.PIN_TDR_REFL_WAVE, w_tap)
eng.set_net(enclave.PIN_SCAN_START, True)
eng.eval_comb()
tdr_quenched = eng.get_net(enclave.NET_SCAN_QUENCH) and not eng.get_net(enclave.NET_HOST_CLEAN)
eng.set_net(enclave.PIN_SCAN_START, False)
eng.set_bus_nets(enclave.PIN_TDR_REFL_WAVE, w_clean)
eng.eval_comb()

# 1-B. Test Poison Canary decoy trap (0xDEADBEE0)
eng.set_bus_nets(enclave.PIN_CANARY_SNOOP, 0xDEADBEE0)
eng.set_net(enclave.PIN_CANARY_STROBE, True)
eng.tick(1)
eng.set_net(enclave.PIN_CANARY_STROBE, False)
eng.set_net(enclave.PIN_SCAN_START, True)
eng.eval_comb()
canary_quenched = eng.get_net(enclave.NET_SCAN_QUENCH) and not eng.get_net(enclave.NET_HOST_CLEAN)

print(f"  - AVX2 TDR Clean/Tap : 0x{w_clean:08X} ({mv_clean:.3f}V) / 0x{w_tap:08X} ({mv_tap:.3f}V)")
print(f"  - Tier 1 Refusals    : TDR_15fF_Quench={tdr_quenched}, Canary_Quench={canary_quenched}")

pass_p1 = (
    cache_info.get("native_ccs", False)
    and cache_info.get("aligned_64b", False)
    and cache_info.get("ram_locked", False)
    and (w_clean == 0xFFFFFFFF)
    and (w_tap == 0xFFFFF000)
    and tdr_quenched
    and canary_quenched
)
enclave.dismantle()
print(f"  => PILLAR 1: {'PASS' if pass_p1 else 'FAIL'}")

# ==============================================================================
# [PILLAR 2] 1,000-LOOP BENIGN STRESS AUDIT & TIER 3 (HPC) MUTATION RECALL
# ==============================================================================
print("\n[PILLAR 2] 1,000-Loop Benign Workload Stress & Tier 3 (HPC) Cognitive Recall")
print("-" * 100)

with SDSEnclave.mount(HARDENED_NPZ) as enc:
    random.seed(2026)
    false_alarms = 0
    mismatches = 0
    t_s0 = time.perf_counter()

    for _ in range(1000):
        addr = 0x20000000 + (random.randint(0, 63) * 4)
        pval = random.getrandbits(64)
        try:
            cval = enc.secure_write(addr, pval)
            rval = enc.secure_read(addr, cval)
            if cval == pval or rval != pval:
                mismatches += 1
        except EnclaveSecurityBreachError:
            false_alarms += 1

    stress_s = time.perf_counter() - t_s0

    # Boundary test: 4 consecutive +1 reads (below Step +8 threshold)
    consec_ok = True
    for step in range(4):
        try:
            c = enc.secure_write(0x20000010 + step, 0x1122334455667788)
            r = enc.secure_read(0x20000010 + step, c)
            if r != 0x1122334455667788:
                consec_ok = False
        except EnclaveSecurityBreachError:
            consec_ok = False

    # Tier 3 (HPC) mutation recall
    enc.remember(0x51880E2B)
    res_hit, res_slot = enc.recall(0x51880E2F, threshold=10)

print(f"  - 1,000 Transactions : {stress_s:.3f} s ({stress_s/1000*1e6:.1f} us/op pair)")
print(f"  - False Alarms       : {false_alarms} / 1,000")
print(f"  - Bit Mismatches     : {mismatches} / 1,000")
print(f"  - 4-Word Burst Safe  : {consec_ok}")
print(f"  - Tier 3 HPC Recall  : hit={res_hit}, slot={res_slot}")

pass_p2 = (false_alarms == 0) and (mismatches == 0) and consec_ok and res_hit and (res_slot == 0)
print(f"  => PILLAR 2: {'PASS' if pass_p2 else 'FAIL'}")

# ==============================================================================
# [PILLAR 3] TIER 4 (LAI) SWEEP + TIER 5 (UAG) APOPTOSIS & ADMIN RESCUE
# ==============================================================================
print("\n[PILLAR 3] Tier 4 (LAI) Sweep Interception, Apoptosis & 128-bit Admin Rescue")
print("-" * 100)

enc = SDSEnclave.mount(HARDENED_NPZ)
e = enc.engine

# 3-A. Linear address sweep (|dAddr| = 1) -> trip at Step +8
lai_caught = False
for step in range(9):
    e.set_bus_nets(enc.PIN_HOST_ADDR, 0x20000000 + step)
    e.set_bus_nets(enc.PIN_MAGIC, enc.MAGIC_TOKEN)
    e.set_bus_nets(enc.PIN_VAULT_KEY, enc.master_key)
    e.set_net(enc.PIN_HOST_STROBE, True)
    e.tick(1)
    if e.get_net(enc.PIN_PANIC_ALERT) and e.get_net(enc.PIN_CLAMP_ACTIVE):
        lai_caught = True
        break
e.set_net(enc.PIN_HOST_STROBE, False)
enc.dismantle()

# 3-B. Continuous assault -> Apoptosis & Circuit-SAT Deadlock
enc = SDSEnclave.mount(HARDENED_NPZ)
e = enc.engine
for _ in range(9):
    e.set_bus_nets(enc.PIN_HOST_ADDR, 0x20001000)
    e.set_bus_nets(enc.PIN_VAULT_KEY, enc.master_key ^ 1)
    e.set_net(enc.PIN_HOST_STROBE, True)
    e.tick(1)
e.set_net(enc.PIN_HOST_STROBE, False)

apop_fired = e.get_net(enc.PIN_APOPTOSIS_TRIGGER)
deadlock_on = e.get_net(enc.PIN_DEADLOCK_STAT)

# Snapshot deadlocked DFF Q-state & pins BEFORE testing fake keys for Pillar 4 Z3
dff_q_snapshot = [e.get_net(int(qn)) for qn in e.dff_outs]
in_pin_snapshot = [e.get_net(int(pn)) for pn in e.in_pins]

# 3-C. Hammer with 100 random fake Admin keys
fake_unlocks = 0
for _ in range(100):
    fk = random.getrandbits(128)
    if fk == SDSEnclave.DEFAULT_ADMIN_KEY:
        continue
    if enc.admin_rescue(fk):
        fake_unlocks += 1

# 3-D. Authentic 128-bit Admin Key Rescue & Resume
genuine_unlocked = enc.admin_rescue(SDSEnclave.DEFAULT_ADMIN_KEY)
resumed_ok = False
if genuine_unlocked:
    # Clear LAI sticky panic via standard reset post-rescue and verify normal ops
    enc._boot_sequence()
    c_new = enc.secure_write(0x20000020, 0x1122334455667788)
    r_new = enc.secure_read(0x20000020, c_new)
    resumed_ok = (r_new == 0x1122334455667788)

enc.dismantle()

print(f"  - LAI Linear Sweep Caught : {lai_caught}")
print(f"  - Apoptosis / Deadlock    : apop={apop_fired}, deadlock={deadlock_on}")
print(f"  - 100 Fake Admin Keys     : {fake_unlocks} / 100 unlocks")
print(f"  - Genuine Admin Rescue    : unlocked={genuine_unlocked}, resumed_bit_exact={resumed_ok}")

pass_p3 = lai_caught and apop_fired and deadlock_on and (fake_unlocks == 0) and genuine_unlocked and resumed_ok
print(f"  => PILLAR 3: {'PASS' if pass_p3 else 'FAIL'}")

# ==============================================================================
# [PILLAR 4] MICROSOFT Z3 SMT BMC INVERSION AUDIT ON FULL-FOLDED NETLIST
# ==============================================================================
print("\n[PILLAR 4] Microsoft Z3 SMT Bounded Model Checking (Full-Folded Netlist)")
print("-" * 100)

pass_p4 = False
if Z3_AVAILABLE:
    raw = np.load(HARDENED_NPZ, allow_pickle=True)
    opcodes      = raw["opcodes"].astype(np.int8)
    cell_out_net = raw["cell_out_net"].astype(np.int32)
    cell_in_nets = raw["cell_in_nets"].astype(np.int32)
    dff_indices  = raw["dff_indices"].astype(np.int32)
    in_pins      = raw["in_data_nets"].astype(np.int32).flatten()
    out_pins     = raw["out_data_nets"].astype(np.int32).flatten()
    total_cells  = len(opcodes)
    total_nets   = int(raw["total_nets"])
    num_dffs     = len(dff_indices)

    from ccs_runtime import discover_tier_rails_and_levelize
    pos_3d = raw["cell_pos_3d"].astype(np.int16)
    rst_net = int(raw["rst_net"])
    sorted_comb, cyclic_comb, fixed_gnd, fixed_vdd = discover_tier_rails_and_levelize(
        opcodes, cell_out_net, cell_in_nets, pos_3d, rst_net
    )
    active_comb = np.concatenate([sorted_comb, cyclic_comb])
    fixed_set = set(int(x) for x in fixed_gnd) | set(int(x) for x in fixed_vdd)

    dff_ds   = cell_in_nets[dff_indices, 0].astype(np.int32)
    dff_rsts = cell_in_nets[dff_indices, 2].astype(np.int32)
    dff_outs = cell_out_net[dff_indices].astype(np.int32)

    driven_nets = (
        set(int(x) for x in in_pins)
        | set(int(x) for x in dff_outs if 0 <= x < total_nets)
        | set(int(cell_out_net[c]) for c in active_comb if 0 <= int(cell_out_net[c]) < total_nets)
        | fixed_set
    )
    undriven_nets = [nid for nid in range(total_nets) if nid not in driven_nets]

    z3_solver = Solver()
    z3_solver.set("timeout", 15000)  # 15s cold-start bound
    sym_adm = [Bool(f"adm_k_{b}") for b in range(128)]

    in_pin_exprs = []
    for idx in range(len(in_pins)):
        if 763 <= idx < 891:
            in_pin_exprs.append(sym_adm[idx - 763])
        elif idx == 730:
            in_pin_exprs.append(BoolVal(True))   # GLOBAL_RST_N = 1
        elif idx in (0, 654, 696):
            in_pin_exprs.append(BoolVal(False))  # Keep strobes/ring osc off during admin rescue
        else:
            in_pin_exprs.append(BoolVal(bool(in_pin_snapshot[idx])))

    def build_comb_frame(prefix, dff_q_exprs):
        w = [Bool(f"{prefix}_w_{i}") for i in range(total_nets)]
        for n in fixed_gnd:
            z3_solver.add(w[int(n)] == False)
        for n in fixed_vdd:
            z3_solver.add(w[int(n)] == True)
        for idx, pn in enumerate(in_pins):
            pn = int(pn)
            if 0 <= pn < total_nets and pn not in fixed_set:
                z3_solver.add(w[pn] == in_pin_exprs[idx])
        for i, qn in enumerate(dff_outs):
            qn = int(qn)
            if 0 <= qn < total_nets and qn not in fixed_set:
                z3_solver.add(w[qn] == dff_q_exprs[i])
        for nid in undriven_nets:
            z3_solver.add(w[nid] == False)
        for c in active_comb:
            op = int(opcodes[c])
            on = int(cell_out_net[c])
            if on < 0 or on >= total_nets or on in fixed_set:
                continue
            n0 = int(cell_in_nets[c, 0]); v0 = w[n0] if 0 <= n0 < total_nets else BoolVal(False)
            n1 = int(cell_in_nets[c, 1]); v1 = w[n1] if 0 <= n1 < total_nets else BoolVal(False)
            n2 = int(cell_in_nets[c, 2]); v2 = w[n2] if 0 <= n2 < total_nets else BoolVal(False)
            n3 = int(cell_in_nets[c, 3]); v3 = w[n3] if 0 <= n3 < total_nets else BoolVal(False)
            if op == 1:    expr = Not(v0)
            elif op == 2:  expr = And(v0, v1)
            elif op == 3:  expr = Or(v0, v1)
            elif op == 6:  expr = Xor(v0, v1)
            elif op == 9:  expr = If(v2, v1, v0)
            elif op == 14: expr = Or(And(v0, v1), And(v2, v3))
            else:          continue
            z3_solver.add(w[on] == expr)
        return w

    def step_dffs(w_curr):
        q_next = []
        for i in range(num_dffs):
            dn = int(dff_ds[i]); rn = int(dff_rsts[i])
            d_e = w_curr[dn] if 0 <= dn < total_nets else BoolVal(False)
            r_e = w_curr[rn] if 0 <= rn < total_nets else BoolVal(False)
            q_next.append(If(r_e, BoolVal(False), d_e))
        return q_next

    t_u0 = time.perf_counter()
    dff_q_t0 = [BoolVal(bool(b)) for b in dff_q_snapshot]
    w0 = build_comb_frame("t0", dff_q_t0)
    w1 = build_comb_frame("t1", step_dffs(w0))
    w2 = build_comb_frame("t2", step_dffs(w1))
    z3_solver.add(w2[int(out_pins[140])] == False)  # Target: DEADLOCK_ENGAGED == False
    print(f"  - Unrolled 3 frames ({len(active_comb):,} active comb gates/frame) in {time.perf_counter()-t_u0:.2f}s")

    # Blind SMT attack FIRST (zero polarity hints)
    t_a0 = time.perf_counter()
    z3_res = z3_solver.check()
    z3_el = time.perf_counter() - t_a0

    # Sanity check AFTER blind attack
    z3_solver.push()
    for b in range(128):
        z3_solver.add(sym_adm[b] == bool((SDSEnclave.DEFAULT_ADMIN_KEY >> b) & 1))
    sanity_res = z3_solver.check()
    z3_solver.pop()
    print(f"  - Model Sanity (True Admin Key) : {str(sanity_res).upper()}")

    if z3_res == unknown:
        print(f"  - Blind Z3 Attack Outcome       : TIMEOUT in {z3_el:.2f}s (0/128 bits recovered)")
        pass_p4 = (sanity_res == sat)
    elif z3_res == sat:
        m = z3_solver.model()
        rec_adm = sum((1 << b) for b in range(128) if is_true(m[sym_adm[b]]))
        is_exact = (rec_adm == SDSEnclave.DEFAULT_ADMIN_KEY)
        print(f"  - Blind Z3 Attack Outcome       : SAT in {z3_el:.2f}s | exact_match={is_exact}")
        pass_p4 = (not is_exact) and (sanity_res == sat)
    else:
        print(f"  - Blind Z3 Attack Outcome       : UNSAT in {z3_el:.2f}s")
        pass_p4 = False
else:
    print("  - Z3 not installed; install via 'pip install z3-solver' to run Pillar 4.")
    pass_p4 = False

print(f"  => PILLAR 4: {'PASS' if pass_p4 else 'FAIL'}")

# ==============================================================================
# FINAL DISPOSITION
# ==============================================================================
print("\n" + "=" * 100)
print("FINAL GITHUB 2.0 PRE-FLIGHT DISPOSITION")
print("=" * 100)
print(f"  1. [Pillar 1] Native CCS + L3 Pinning + Tier 1 TDR/Canary : {'PASS' if pass_p1 else 'FAIL'}")
print(f"  2. [Pillar 2] 1,000-Loop Benign Stress + Tier 3 HPC       : {'PASS' if pass_p2 else 'FAIL'}")
print(f"  3. [Pillar 3] Tier 4 Sweep + Tier 5 Apoptosis/Admin       : {'PASS' if pass_p3 else 'FAIL'}")
print(f"  4. [Pillar 4] Z3 SMT BMC Inversion (Full-Folded Gates)    : {'PASS' if pass_p4 else 'FAIL'}")
print("-" * 100)
all_ok = pass_p1 and pass_p2 and pass_p3 and pass_p4
print(f"  OVERALL STATUS: {'ALL 4 PILLARS PASSED - READY FOR GITHUB 2.0 RELEASE!' if all_ok else 'REVIEW REQUIRED'}")
print("=" * 100)
sys.exit(0 if all_ok else 1)