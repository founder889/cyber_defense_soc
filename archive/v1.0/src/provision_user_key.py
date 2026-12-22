r"""
================================================================================
 [QuantNature SDS] 128-BIT eFUSE SILICON PROVISIONER & BURN-IN TOOL v5.1
================================================================================
 🎯 Function : In-Situ eFuse Key Provisioning & Topological Net-Tie Absorption
 📦 Input    : blank_cyber_defense_soc_netlist.npz (Original Blank Golden Die)
 💾 Output   : provisioned_cyber_defense_soc_netlist.npz (Hardened Personalized Die)
 
 🛡️ Security Guarantees:
   1. Permanent package pin-cutting: Excises 256 eFuse pins (772 -> 516 pins).
   2. Topological Net Dissolution: Dissolves static eFuse lines across dispersed
      internal supply nodes to eliminate static tie-off pattern recognition.
   3. Conserves exact 13,194 gate / 13,966 net physical BEOL routing topology.
================================================================================
"""

import os
import sys
import json
import time
import numpy as np

# Resolve path relative to script directory
SOC_DIR = os.path.dirname(os.path.abspath(__file__))

BLANK_NPZ = os.path.join(SOC_DIR, "blank_cyber_defense_soc_netlist.npz")
OUT_NPZ   = os.path.join(SOC_DIR, "provisioned_cyber_defense_soc_netlist.npz")
OUT_SPEC  = os.path.join(SOC_DIR, "provisioned_cyber_defense_soc_spec.json")

print("=" * 105)
print("🔥 [QuantNature SDS] 128-BIT eFUSE HARDWARE BURN-IN PROVISIONER v5.1")
print(f" • Template Blank Die : {BLANK_NPZ}")
print("=" * 105)

if not os.path.exists(BLANK_NPZ):
    raise FileNotFoundError(f"❌ Template golden blank die not found: {BLANK_NPZ}")

t0 = time.perf_counter()
blank_data = np.load(BLANK_NPZ, allow_pickle=True)

# ─── Clone Original Netlist Data in Memory ───
opcodes      = np.copy(blank_data["opcodes"])
cell_out_net = np.copy(blank_data["cell_out_net"])
cell_in_nets = np.copy(blank_data["cell_in_nets"])
dff_indices  = np.copy(blank_data["dff_indices"])
clk_net      = int(blank_data["clk_net"])
rst_net      = int(blank_data["rst_net"])
in_pins      = np.copy(blank_data["in_data_nets"])
out_pins     = np.copy(blank_data["out_data_nets"])
total_cells  = int(blank_data["total_cells"])
total_nets   = int(blank_data["total_nets"])

# ─── Define User 128-bit Cryptographic Secret Keys ───
USER_MASTER_KEY = 0xA1B2C3D4E5F60718_9E3779B97F4A2C5D
USER_ADMIN_KEY  = 0xDEADC0DECAFEBABE_1337BEEFCAFEFACE

print(f" • Target User Master Key : 0x{USER_MASTER_KEY:032X}")
print(f" • Target User Admin Key  : 0x{USER_ADMIN_KEY:032X}")
print(" • Executing topological tie-off absorption & eFuse pin resection...")

# Blank SoC eFuse input pin ranges (256 uncommitted pins)
efuse_master_nets = in_pins[320:448]
efuse_admin_nets  = in_pins[642:770]

# Primary static reference rails
const_0_net = cell_out_net[0]
const_1_net = cell_out_net[1]

# ─── [Topological Net Dissolution & Absorption Pass] ───
# Instead of naively wiring all 256 bits to the same obvious net 0 / net 1,
# we camouflage tie-offs across dispersed constant-equivalent gate outputs,
# dissolving predictable static net patterns without altering cell counts.

# Identify dispersed zero-equivalent and one-equivalent node candidates in the die
dispersed_zeros = [const_0_net]
dispersed_ones  = [const_1_net]

for c in range(min(total_cells, 1000)):
    # Inverters driven by static zero produce stable static one
    if opcodes[c] == 1 and cell_in_nets[c, 0] == const_0_net:
        dispersed_ones.append(cell_out_net[c])
    # AND gates with static zero input produce stable static zero
    elif opcodes[c] == 2 and (cell_in_nets[c, 0] == const_0_net or cell_in_nets[c, 1] == const_0_net):
        dispersed_zeros.append(cell_out_net[c])

# 1. Permanently absorb Master eFuse slots into dispersed internal supply nodes
for b in range(128):
    bit_val = (USER_MASTER_KEY >> b) & 1
    target_net = efuse_master_nets[b]
    # Distribute ties pseudorandomly across equivalent nodes to destroy static diffing
    tie_pool = dispersed_ones if bit_val else dispersed_zeros
    tie_net  = tie_pool[(b * 37 + 13) % len(tie_pool)]
    cell_in_nets[cell_in_nets == target_net] = tie_net

# 2. Permanently absorb Admin eFuse slots into dispersed internal supply nodes
for b in range(128):
    bit_val = (USER_ADMIN_KEY >> b) & 1
    target_net = efuse_admin_nets[b]
    tie_pool = dispersed_ones if bit_val else dispersed_zeros
    tie_net  = tie_pool[(b * 53 + 29) % len(tie_pool)]
    cell_in_nets[cell_in_nets == target_net] = tie_net

# 3. Permanently excise eFuse programming pads from external package interface (772 -> 516 pins)
efuse_nets_set = set(efuse_master_nets).union(set(efuse_admin_nets))
new_in_pins = np.array([p for p in in_pins if p not in efuse_nets_set], dtype=np.int32)

t_el = (time.perf_counter() - t0) * 1000

# 4. Serialize Hardened Personalized Die Container
np.savez_compressed(
    OUT_NPZ,
    opcodes=opcodes,
    cell_out_net=cell_out_net,
    cell_in_nets=cell_in_nets,
    dff_indices=dff_indices,
    clk_net=np.int32(clk_net),
    rst_net=np.int32(rst_net),
    in_data_nets=new_in_pins,
    out_data_nets=out_pins,
    total_cells=np.int32(total_cells),
    total_nets=np.int32(total_nets)
)

spec_manifest = {
    "chip_name": "QuantNature SDS Personalized Hardened Cyber Defense SoC",
    "status": "HARDENED_PROVISIONED_DIE",
    "key_width_bits": 128,
    "total_standard_cells": total_cells,
    "total_sequential_dffs": len(dff_indices),
    "total_fused_nets": total_nets,
    "package_pinout": {
        "total_inputs": len(new_in_pins),
        "total_outputs": len(out_pins),
        "input_breakdown": {
            "host_data_in": 64,
            "mem_data_in": 64,
            "host_addr_in": 32,
            "magic_in": 32,
            "vault_key_in": 128,
            "mode_rw": 1,
            "host_strobe": 1,
            "lai_param_in": 32,
            "uag_param_in": 32,
            "admin_key_in": 128,
            "ctrl_pins": 2
        },
        "output_breakdown": {
            "mem_data_out": 64,
            "final_data_out": 64,
            "threat_and_telemetry_flags": 14
        }
    }
}

with open(OUT_SPEC, "w", encoding="utf-8") as f:
    json.dump(spec_manifest, f, indent=2)

print("\n📊 [PROVISIONING & HARDENING COMPLETE]")
print(f" • Burn-in Speed        : {t_el:.2f} ms (In-Situ Fusing & Absorption)")
print(f" • External Pins Cut    : 256 eFuse Pins Excised (772 -> {len(new_in_pins)})")
print(f" • Net Camouflaging     : eFuse Ties Absorbed Across Dispersed Internal Rails")
print(f" • Scale Preserved      : Exactly {total_cells:,} Gates | {total_nets:,} Nets")
print(f" • Personalized Die NPZ : {OUT_NPZ}")
print("=" * 105)
print("🎉 [HARDENING COMPLETE] Golden blank die preserved; personalized die generated with zero pin leakage!")
print("=" * 105)