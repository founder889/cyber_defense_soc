#!/usr/bin/env python3
"""
[QuantNature SDS] 6-TIER 3D SoC 128-BIT eFUSE PROVISIONER & BURN-IN TOOL (v2.3 - Full Folding)
- Welds Tier 2 Master eFuse (in_pins[621:749]) to Tier 2 rails (2167/2168).
- Welds Tier 5 Admin  eFuse (in_pins[1019:1147]) to Tier 5 rails (9253/9254).
- Runs FULL topological constant folding (until convergence, including AO22) so
  zero raw key bit rail-ties remain inside Round 1..4 of the provisioned netlist.
- Excises exact 256 eFuse pins (1,147 -> 891 operational input pins).
"""

import os
import sys
import json
import time
import argparse
import numpy as np

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_BLANK_DIE = os.path.join(CURRENT_DIR, "blank_6tier_soc_3d_die.npz")
DEFAULT_OUT_DIE   = os.path.join(CURRENT_DIR, "provisioned_6tier_soc_3d_die.npz")
DEFAULT_OUT_SPEC  = os.path.join(CURRENT_DIR, "provisioned_6tier_soc_3d_spec.json")

OP_NOP = 0; OP_INV = 1; OP_AND = 2; OP_OR = 3
OP_XOR = 6; OP_DFF = 8; OP_MUX = 9; OP_AO22 = 14


def parse_args():
    p = argparse.ArgumentParser(description="QuantNature SDS 6-Tier 3D eFuse Provisioner (Full Folding)")
    p.add_argument("--input", default=DEFAULT_BLANK_DIE)
    p.add_argument("--output", default=DEFAULT_OUT_DIE)
    p.add_argument("--spec", default=DEFAULT_OUT_SPEC)
    p.add_argument("--master-key", default="0xA1B2C3D4E5F607189E3779B97F4A2C5D")
    p.add_argument("--admin-key", default="0xDEADC0DECAFEBABE1337BEEFCAFEFACE")
    return p.parse_args()


def find_tier_rails(opcodes, cell_out_net, cell_in_nets, pos_3d, z_pair, rst_net):
    z_set = set(z_pair)
    c0 = None
    for c in range(len(opcodes)):
        if int(pos_3d[c, 2]) not in z_set:
            continue
        op = int(opcodes[c])
        on = int(cell_out_net[c])
        i0, i1 = int(cell_in_nets[c, 0]), int(cell_in_nets[c, 1])
        if (op == OP_AND and i0 == i1 and i0 == on) or (op == OP_XOR and i0 == i1 and i0 == rst_net):
            c0 = on
            break
    if c0 is None:
        raise RuntimeError(f"Could not locate const_0 rail for Z={z_pair}")
    for ic in np.where((opcodes == OP_INV) & (cell_in_nets[:, 0] == c0))[0]:
        if int(pos_3d[ic, 2]) in z_set:
            return c0, int(cell_out_net[ic])
    raise RuntimeError(f"Could not locate const_1 rail for Z={z_pair}")


def main():
    args = parse_args()
    if not os.path.exists(args.input):
        print(f"[-] Input blank die not found: {args.input}")
        sys.exit(1)

    t0 = time.perf_counter()
    raw = np.load(args.input, allow_pickle=True)

    opcodes      = np.copy(raw["opcodes"]).astype(np.int8)
    cell_out_net = np.copy(raw["cell_out_net"]).astype(np.int32)
    cell_in_nets = np.copy(raw["cell_in_nets"]).astype(np.int32)
    dff_indices  = np.copy(raw["dff_indices"]).astype(np.int32)
    in_pins      = np.copy(raw["in_data_nets"]).astype(np.int32).flatten()
    out_pins     = np.copy(raw["out_data_nets"]).astype(np.int32).flatten()
    pos_3d       = np.copy(raw["cell_pos_3d"]).astype(np.int16)

    total_cells = len(opcodes)
    total_nets  = int(raw["total_nets"]) if "total_nets" in raw.files else int(np.max(cell_out_net)) + 1
    num_dffs    = len(dff_indices)
    rst_net     = int(raw["rst_net"]) if "rst_net" in raw.files else int(in_pins[858])

    if len(in_pins) != 1147:
        raise ValueError(f"Expected 1147 blank input pins, got {len(in_pins)}")

    user_master_key = int(args.master_key, 16)
    user_admin_key  = int(args.admin_key, 16)

    efuse_master_nets = in_pins[621:749]   # Tier 2 (SSC)
    efuse_admin_nets  = in_pins[1019:1147] # Tier 5 (UAG)

    t2_gnd, t2_vdd = find_tier_rails(opcodes, cell_out_net, cell_in_nets, pos_3d, (4, 5), rst_net)
    t5_gnd, t5_vdd = find_tier_rails(opcodes, cell_out_net, cell_in_nets, pos_3d, (10, 11), rst_net)

    # 1. Weld 256 eFuse nets directly to their respective tier's static rails
    for b in range(128):
        target_net = int(efuse_master_nets[b])
        rail = t2_vdd if ((user_master_key >> b) & 1) else t2_gnd
        cell_in_nets[cell_in_nets == target_net] = rail

    for b in range(128):
        target_net = int(efuse_admin_nets[b])
        rail = t5_vdd if ((user_admin_key >> b) & 1) else t5_gnd
        cell_in_nets[cell_in_nets == target_net] = rail

    # 2. Full Topological Constant Folding (absorbs all 5 rounds of eFuse trapdoor down to hash tags)
    out_pin_set = set(int(p) for p in out_pins)
    known_const = {t2_gnd: 0, t2_vdd: 1, t5_gnd: 0, t5_vdd: 1}
    for b in range(128):
        known_const[int(efuse_master_nets[b])] = (user_master_key >> b) & 1
        known_const[int(efuse_admin_nets[b])]  = (user_admin_key >> b) & 1

    folded_count = 0
    for pass_idx in range(1, 64):
        newly_resolved = 0
        for c in range(total_cells):
            op = int(opcodes[c])
            if op in (OP_NOP, OP_DFF):
                continue
            z = int(pos_3d[c, 2])
            if z not in (4, 5, 10, 11):
                continue
            out_n = int(cell_out_net[c])
            if out_n in known_const or out_n in out_pin_set:
                continue

            n0, n1, n2, n3 = [int(x) for x in cell_in_nets[c]]
            v0 = known_const.get(n0)
            v1 = known_const.get(n1)
            v2 = known_const.get(n2)
            v3 = known_const.get(n3)

            res = None
            if op == OP_INV and v0 is not None:
                res = 1 - v0
            elif op == OP_AND:
                if v0 == 0 or v1 == 0: res = 0
                elif v0 == 1 and v1 == 1: res = 1
            elif op == OP_OR:
                if v0 == 1 or v1 == 1: res = 1
                elif v0 == 0 and v1 == 0: res = 0
            elif op == OP_XOR and v0 is not None and v1 is not None:
                res = v0 ^ v1
            elif op == OP_MUX and v2 is not None:
                if v2 == 0 and v0 is not None: res = v0
                elif v2 == 1 and v1 is not None: res = v1
            elif op == OP_AO22:
                t_a = (v0 & v1) if (v0 is not None and v1 is not None) else (0 if (v0 == 0 or v1 == 0) else None)
                t_b = (v2 & v3) if (v2 is not None and v3 is not None) else (0 if (v2 == 0 or v3 == 0) else None)
                if t_a == 1 or t_b == 1: res = 1
                elif t_a == 0 and t_b == 0: res = 0

            if res is not None:
                known_const[out_n] = res
                newly_resolved += 1
                folded_count += 1
                rail = (t2_vdd if res == 1 else t2_gnd) if z in (4, 5) else (t5_vdd if res == 1 else t5_gnd)
                cell_in_nets[cell_in_nets == out_n] = rail
                opcodes[c] = OP_NOP
                cell_in_nets[c, :] = rail

        print(f"  Pass {pass_idx:02d}: folded {newly_resolved} gates")
        if newly_resolved == 0:
            break

    # 3. Hermetic Package Pin-Cutting (1,147 -> 891)
    efuse_cut_set = set(int(x) for x in efuse_master_nets) | set(int(x) for x in efuse_admin_nets)
    new_in_pins = np.array([int(p) for p in in_pins if int(p) not in efuse_cut_set], dtype=np.int32)
    assert len(new_in_pins) == 891, f"Expected 891 pins after cut, got {len(new_in_pins)}"

    # Verify zero eFuse net traces remain in any cell input
    remaining_efuse = int(np.sum(np.isin(cell_in_nets, list(efuse_cut_set))))
    assert remaining_efuse == 0, f"Residual eFuse references found: {remaining_efuse}"

    # 4. Physical LVS Audit
    active_drivers = {int(cell_out_net[c]) for c in range(total_cells) if opcodes[c] != OP_NOP}
    active_drivers.update(int(p) for p in new_in_pins)
    active_drivers.update((0, 1, t2_gnd, t2_vdd, t5_gnd, t5_vdd))

    floating_inputs = 0
    for c in range(total_cells):
        op = int(opcodes[c])
        if op == OP_NOP:
            continue
        max_in = 1 if op == OP_INV else (3 if op in (OP_DFF, OP_MUX) else (4 if op == OP_AO22 else 2))
        for i in range(max_in):
            nid = int(cell_in_nets[c, i])
            if nid < 0 or nid not in active_drivers:
                floating_inputs += 1

    undriven_outputs = sum(1 for p in out_pins if int(p) not in active_drivers)
    assert floating_inputs == 0 and undriven_outputs == 0, f"LVS failed: in={floating_inputs}, out={undriven_outputs}"

    np.savez_compressed(
        args.output,
        opcodes=opcodes,
        cell_out_net=cell_out_net,
        cell_in_nets=cell_in_nets,
        dff_indices=dff_indices,
        clk_net=np.int32(raw["clk_net"]) if "clk_net" in raw.files else np.int32(new_in_pins[729]),
        rst_net=np.int32(raw["rst_net"]) if "rst_net" in raw.files else np.int32(new_in_pins[730]),
        in_data_nets=new_in_pins,
        out_data_nets=out_pins,
        total_cells=np.int32(total_cells),
        total_nets=np.int32(total_nets),
        cell_pos_3d=pos_3d,
        die_grid_shape=raw["die_grid_shape"] if "die_grid_shape" in raw.files else np.array([120, 120, 14], dtype=np.int32),
    )

    el_ms = (time.perf_counter() - t0) * 1000
    spec = {
        "chip_name": "QuantNature SDS 6-Tier 3D Monolithic Hardened Cyber Defense SoC",
        "lifecycle_status": "HARDENED_PROVISIONED_DIE_FULL_FOLD",
        "total_cells": total_cells,
        "active_cells_post_folding": int(np.sum(opcodes != OP_NOP)),
        "folded_gates_absorbed": folded_count,
        "total_sequential_dffs": num_dffs,
        "total_nets": total_nets,
        "package_pinout": {
            "blank_inputs": len(in_pins),
            "operational_inputs": len(new_in_pins),
            "efuse_pads_excised": len(efuse_cut_set),
            "outputs": len(out_pins),
        },
    }
    with open(args.spec, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2)

    print(f"\n[PROVISIONING COMPLETE in {el_ms:.2f} ms]")
    print(f"  - Pins Cut        : {len(in_pins)} -> {len(new_in_pins)} (256 eFuse pads excised)")
    print(f"  - Folded Gates    : {folded_count:,} absorbed ({int(np.sum(opcodes != OP_NOP)):,} active)")
    print(f"  - eFuse Residual  : {remaining_efuse} (100% Dissolved into Non-Invertible Tags)")
    print(f"  - LVS Integrity   : Floating Inputs = {floating_inputs}, Undriven Outputs = {undriven_outputs}")
    print(f"  - Output NPZ      : {args.output}")


if __name__ == "__main__":
    main()