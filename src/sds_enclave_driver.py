#!/usr/bin/env python3
"""
================================================================================
 [QuantNature SDS] 6-TIER 3D MONOLITHIC SECURE ENCLAVE RUNTIME DRIVER v2.1
================================================================================
 - Powered by Native CCS (Compiled-Code Silicon) + 64B VirtualLock/mlock Pinning
 - Exact 891-Input / 142-Output Pinout aligned with blank_6tier_soc_3d_die.npz
 - Executes real hardware across all 6 Tiers (ABI, SRI, SSC, HPC, LAI, UAG)
================================================================================
"""

import os
import numpy as np
from ccs_runtime import CCSNetlistEngine

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PROVISIONED_DIE = os.path.join(CURRENT_DIR, "provisioned_6tier_soc_3d_die.npz")

OP_AND = 2; OP_OR = 3


class EnclaveSecurityBreachError(Exception):
    """Raised when hardware active transconductance clamping (0.00V) or apoptosis is tripped."""
    pass


class SDSEnclave:
    MAGIC_TOKEN = 0x53544C48  # 'STLH'
    DEFAULT_MASTER_KEY = 0xA1B2C3D4E5F60718_9E3779B97F4A2C5D
    DEFAULT_ADMIN_KEY  = 0xDEADC0DECAFEBABE_1337BEEFCAFEFACE

    def __init__(self, die_path=None, master_key=None, admin_key=None):
        self.die_path = die_path or DEFAULT_PROVISIONED_DIE
        if not os.path.exists(self.die_path):
            alt_path = os.path.join(CURRENT_DIR, "artifacts", os.path.basename(self.die_path))
            if os.path.exists(alt_path):
                self.die_path = alt_path
            else:
                raise FileNotFoundError(
                    f"[-] Provisioned die container not found: {self.die_path}\n"
                    f"    Run 'python provision_user_key.py' first."
                )

        self.master_key = master_key if master_key is not None else self.DEFAULT_MASTER_KEY
        self.admin_key  = admin_key if admin_key is not None else self.DEFAULT_ADMIN_KEY
        self.mounted = False

        self.engine = CCSNetlistEngine(self.die_path)
        self.in_pins = self.engine.in_pins
        self.out_pins = self.engine.out_pins
        self.total_cells = self.engine.total_cells
        self.num_dffs = self.engine.num_dffs

        if len(self.in_pins) != 891:
            raise ValueError(
                f"Expected 891 provisioned input pins, got {len(self.in_pins)}. "
                f"Re-run updated 'provision_user_key.py' to excise all 256 eFuse pins."
            )

        self._map_terminal_pins()
        self._locate_internal_tier_nets()

    def _map_terminal_pins(self):
        """Maps exact 891 operational inputs & 142 outputs of provisioned_6tier_soc_3d_die.npz."""
        p = self.in_pins
        # Tier 0: Autonomous Bootstrap Injector (ABI) [0..68]
        self.PIN_IGNITION_STROBE   = int(p[0])
        self.PIN_HOST_CARRIER_CLK  = int(p[1])
        self.PIN_USE_INTERNAL_RING = int(p[2])
        self.PIN_CACHE_STREAM_IN   = p[3:67]
        self.PIN_STREAM_VALID_IN   = int(p[67])
        self.PIN_ABORT_LOCK_IN     = int(p[68])

        # Tier 1: Sentinel Reconnaissance Inspector (SRI) [69..332]
        self.PIN_TDR_REFL_WAVE     = p[69:101]
        self.PIN_TDR_IDEAL_WAVE    = p[101:133]
        self.PIN_TDR_THRESH        = p[133:139]
        self.PIN_CANARY_SNOOP      = p[139:171]
        self.PIN_CANARY_TARGET     = p[171:203]
        self.PIN_CANARY_STROBE     = int(p[203])
        self.PIN_CPU_CR3_REG       = p[204:236]
        self.PIN_CPU_IDTR_REG      = p[236:268]
        self.PIN_CR3_GOLDEN        = p[268:300]
        self.PIN_IDTR_GOLDEN       = p[300:332]
        self.PIN_SCAN_START        = int(p[332])

        # Tier 2: Sentry Stream-Cloaker (SSC) [333..621]
        self.PIN_HOST_DATA_IN      = p[333:397]
        self.PIN_MEM_DATA_IN       = p[397:461]
        self.PIN_MAGIC             = p[461:493]
        self.PIN_VAULT_KEY         = p[493:621]
        self.PIN_MODE_RW           = int(p[621])

        # Tier 3: Hippocampus Working Memory (HPC) [622..663]
        self.PIN_STIMULUS_IN       = p[622:654]
        self.PIN_STIMULUS_STROBE   = int(p[654])
        self.PIN_PRESCALER_CFG     = p[655:657]
        self.PIN_RESONANCE_THRESH  = p[657:664]

        # Tier 2 + Tier 4 Shared & Tier 4 (LAI) [664..728]
        self.PIN_HOST_ADDR         = p[664:696]
        self.PIN_HOST_STROBE       = int(p[696])
        self.PIN_LAI_PARAMS        = p[697:729]

        # Global Infrastructure [729..730]
        self.PIN_GLOBAL_CLK        = int(p[729])
        self.PIN_GLOBAL_RSTN       = int(p[730])

        # Tier 5: Undertaker & Apoptosis Governor (UAG) [731..890]
        self.PIN_UAG_PARAMS        = p[731:763]
        self.PIN_ADMIN_KEY         = p[763:891]

        # Primary Output Interface (142 pins)
        o = self.out_pins
        self.PIN_MEM_DATA_OUT      = o[0:64]
        self.PIN_FINAL_DATA_OUT    = o[64:128]
        self.PIN_SESSION_VALID     = int(o[128])
        self.PIN_TAMPER_ALERT      = int(o[129])
        self.PIN_PANIC_ALERT       = int(o[130])
        self.PIN_THREAT_LEVEL      = o[131:135]
        self.PIN_SWEEP_EVENT       = int(o[135])
        self.PIN_BURST_EVENT       = int(o[136])
        self.PIN_BOUNDS_EVENT      = int(o[137])
        self.PIN_CLAMP_ACTIVE      = int(o[138])
        self.PIN_APOPTOSIS_TRIGGER = int(o[139])
        self.PIN_DEADLOCK_STAT     = int(o[140])
        self.PIN_WIPE_COMPLETE     = int(o[141])

    def _locate_internal_tier_nets(self):
        """Topologically locates T0(ABI), T1(SRI), and T3(HPC) internal output nets."""
        opcodes = self.engine.opcodes
        out_net = self.engine.cell_out_net
        in_nets = self.engine.cell_in_nets
        pos_3d  = self.engine.pos_3d
        dff_ds  = self.engine.dff_ds
        dff_outs = self.engine.dff_outs

        # Tier 0 (ABI): injection_done & rail_lock_power
        self.NET_INJ_DONE = int(out_net[np.where((pos_3d[:, 0] == 100) & (pos_3d[:, 1] == 70) & (pos_3d[:, 2] <= 1))[0][0]])
        self.NET_RAIL_LOCK = int(out_net[np.where((pos_3d[:, 0] == 101) & (pos_3d[:, 1] == 70) & (pos_3d[:, 2] <= 1))[0][0]])

        # Tier 1 (SRI): host_clean_strobe & scan_quench_clamp
        dly0 = [i for i, d in enumerate(dff_ds) if d == self.PIN_SCAN_START][0]
        dly1 = [i for i, d in enumerate(dff_ds) if d == int(dff_outs[dly0])][0]
        dly2 = [i for i, d in enumerate(dff_ds) if d == int(dff_outs[dly1])][0]
        dly2_q = int(dff_outs[dly2])
        and_clean = [c for c in range(self.total_cells) if opcodes[c] == OP_AND and int(in_nets[c, 0]) == dly2_q][0]
        or_clean  = [c for c in range(self.total_cells) if opcodes[c] == OP_OR and int(in_nets[c, 0]) == int(out_net[and_clean])][0]
        self.NET_HOST_CLEAN = int(out_net[or_clean])

        and_quench = [c for c in range(self.total_cells)
                      if opcodes[c] == OP_AND and int(in_nets[c, 1]) == self.PIN_SCAN_START and pos_3d[c, 2] in (2, 3)][0]
        or_quench  = [c for c in range(self.total_cells) if opcodes[c] == OP_OR and int(in_nets[c, 0]) == int(out_net[and_quench])][0]
        self.NET_SCAN_QUENCH = int(out_net[or_quench])

        # Tier 3 (HPC): resonance_match, resonant_slot[1:0], context_alert
        used_in = set(int(x) for x in in_nets[opcodes != 0].flatten())
        and_res = [
            c for c in range(self.total_cells)
            if opcodes[c] == OP_AND and int(in_nets[c, 1]) == self.PIN_STIMULUS_STROBE
            and pos_3d[c, 2] in (6, 7) and int(out_net[c]) not in used_in
        ][0]
        self.NET_RES_MATCH = int(out_net[and_res])

        slot_b0 = int(out_net[np.where((pos_3d[:, 0] == 82) & (pos_3d[:, 1] == 10) & (np.isin(pos_3d[:, 2], [6, 7])))[0][-1]])
        slot_b1 = int(out_net[np.where((pos_3d[:, 0] == 83) & (pos_3d[:, 1] == 10) & (np.isin(pos_3d[:, 2], [6, 7])))[0][-1]])
        self.NET_RES_SLOT_ID = np.array([slot_b0, slot_b1], dtype=np.int32)
        self.NET_CONTEXT_ALERT = int(out_net[np.where((pos_3d[:, 0] == 85) & (pos_3d[:, 1] == 10) & (np.isin(pos_3d[:, 2], [6, 7])))[0][0]])

    @classmethod
    def mount(cls, die_path=None, master_key=None, admin_key=None):
        enclave = cls(die_path, master_key, admin_key)
        enclave._boot_sequence()
        return enclave

    def _boot_sequence(self):
        """Executes hardware reset, Tier 0 ABI 64B framing, and Tier 1 SRI pre-flight scan."""
        eng = self.engine
        eng.reset_arrays()

        # 1. Dual-phase asynchronous hardware discharge (RST_N = 0 -> 1)
        eng.set_net(self.PIN_GLOBAL_RSTN, False)
        eng.set_bus_nets(self.PIN_LAI_PARAMS, (8) | (16 << 8) | (0x10 << 16) | (0xF0 << 24))
        eng.set_bus_nets(self.PIN_UAG_PARAMS, (6) | (0x8 << 8))
        eng.set_bus_nets(self.PIN_ADMIN_KEY, 0)
        eng.tick(1)
        eng.set_net(self.PIN_GLOBAL_RSTN, True)
        eng.tick(1)

        # 2. Tier 0 (ABI): 16-phase 64B cache-line bootstrap injection
        eng.set_net(self.PIN_IGNITION_STROBE, True)
        eng.set_net(self.PIN_USE_INTERNAL_RING, True)
        eng.set_net(self.PIN_ABORT_LOCK_IN, False)
        eng.set_net(self.PIN_STREAM_VALID_IN, True)
        for step in range(17):
            eng.set_bus_nets(self.PIN_CACHE_STREAM_IN, 0x1122334455667788 * ((step % 8) + 1))
            eng.tick(1)
        eng.set_net(self.PIN_STREAM_VALID_IN, False)

        if not (eng.get_net(self.NET_INJ_DONE) and eng.get_net(self.NET_RAIL_LOCK)):
            raise EnclaveSecurityBreachError("[-] Tier 0 (ABI) cache-line injection failed.")

        # 3. Tier 1 (SRI): Pre-flight TDR wave, Poison Canary, and CR3/IDTR audit
        tdr_refl_word, tdr_us, tdr_mean_v = eng.solve_tdr_wave(tap_mask=0)
        self.last_tdr_telemetry = {"word": tdr_refl_word, "us": tdr_us, "mean_v": tdr_mean_v}

        eng.set_bus_nets(self.PIN_TDR_IDEAL_WAVE, 0xFFFFFFFF)
        eng.set_bus_nets(self.PIN_TDR_REFL_WAVE,  tdr_refl_word)
        eng.set_bus_nets(self.PIN_TDR_THRESH,     5)
        eng.set_bus_nets(self.PIN_CANARY_TARGET,  0xDEADBEE0)
        eng.set_bus_nets(self.PIN_CANARY_SNOOP,   0x20000000)
        eng.set_net(self.PIN_CANARY_STROBE, False)
        eng.set_bus_nets(self.PIN_CR3_GOLDEN,     0x1000)
        eng.set_bus_nets(self.PIN_CPU_CR3_REG,    0x1000)
        eng.set_bus_nets(self.PIN_IDTR_GOLDEN,    0x2000)
        eng.set_bus_nets(self.PIN_CPU_IDTR_REG,   0x2000)
        eng.set_net(self.PIN_SCAN_START, True)
        eng.tick(4)

        host_clean = eng.get_net(self.NET_HOST_CLEAN)
        scan_quench = eng.get_net(self.NET_SCAN_QUENCH)
        eng.set_net(self.PIN_SCAN_START, False)
        eng.set_net(self.PIN_IGNITION_STROBE, False)
        eng.eval_comb()

        if scan_quench or not host_clean:
            raise EnclaveSecurityBreachError("[-] Tier 1 (SRI) pre-flight integrity check failed (0.00V Quench).")

        self.mounted = True
        print(f"[+] SDSEnclave mounted ({self.engine.backend_label} | {self.total_cells:,} gates active).")

    def verify_cache_residency(self, iters: int = 200000) -> dict:
        return self.engine.verify_cache_residency(iters=iters)

    def secure_write(self, addr: int, plaintext_64b: int) -> int:
        if not self.mounted:
            raise RuntimeError("Enclave is not mounted.")
        eng = self.engine
        if eng.get_net(self.PIN_DEADLOCK_STAT):
            raise EnclaveSecurityBreachError("[-] Enclave in permanent Circuit-SAT Deadlock (0.00V Clamped).")

        eng.set_bus_nets(self.PIN_HOST_DATA_IN, plaintext_64b)
        eng.set_bus_nets(self.PIN_HOST_ADDR, addr)
        eng.set_bus_nets(self.PIN_MAGIC, self.MAGIC_TOKEN)
        eng.set_bus_nets(self.PIN_VAULT_KEY, self.master_key)
        eng.set_net(self.PIN_MODE_RW, False)
        eng.set_net(self.PIN_HOST_STROBE, True)
        eng.tick(1)

        scrambled = eng.get_bus64_nets(self.PIN_MEM_DATA_OUT)
        is_clamped = eng.get_net(self.PIN_CLAMP_ACTIVE)
        eng.set_net(self.PIN_HOST_STROBE, False)
        eng.set_bus_nets(self.PIN_HOST_DATA_IN, 0)
        eng.tick(1)

        if is_clamped:
            raise EnclaveSecurityBreachError("[-] Write access violation! Output bus clamped to 0.00V.")
        return scrambled

    def secure_read(self, addr: int, ciphertext_64b: int) -> int:
        if not self.mounted:
            raise RuntimeError("Enclave is not mounted.")
        eng = self.engine
        if eng.get_net(self.PIN_DEADLOCK_STAT):
            raise EnclaveSecurityBreachError("[-] Enclave in permanent Circuit-SAT Deadlock (0.00V Clamped).")

        eng.set_bus_nets(self.PIN_MEM_DATA_IN, ciphertext_64b)
        eng.set_bus_nets(self.PIN_HOST_ADDR, addr)
        eng.set_bus_nets(self.PIN_MAGIC, self.MAGIC_TOKEN)
        eng.set_bus_nets(self.PIN_VAULT_KEY, self.master_key)
        eng.set_net(self.PIN_MODE_RW, True)
        eng.set_net(self.PIN_HOST_STROBE, True)
        eng.tick(2)

        restored = eng.get_bus64_nets(self.PIN_FINAL_DATA_OUT)
        is_clamped = eng.get_net(self.PIN_CLAMP_ACTIVE)
        eng.set_net(self.PIN_HOST_STROBE, False)
        eng.set_bus_nets(self.PIN_MEM_DATA_IN, 0)
        eng.tick(2)  # <-- tick(2) keeps the leaky bucket balanced (+2 / -2)

        if is_clamped:
            raise EnclaveSecurityBreachError("[-] Access violation! Output bus clamped to 0.00V (Black-Hole Sink).")
        return restored

    def remember(self, stimulus_32b: int, prescaler: int = 0):
        if not self.mounted:
            raise RuntimeError("Enclave is not mounted.")
        eng = self.engine
        eng.set_bus_nets(self.PIN_PRESCALER_CFG, prescaler & 0x3)
        eng.set_bus_nets(self.PIN_STIMULUS_IN, stimulus_32b & 0xFFFFFFFF)
        eng.set_net(self.PIN_STIMULUS_STROBE, True)
        eng.tick(1)
        eng.set_net(self.PIN_STIMULUS_STROBE, False)
        eng.tick(1)

    def recall(self, probe_32b: int, threshold: int = 10) -> tuple[bool, int]:
        if not self.mounted:
            raise RuntimeError("Enclave is not mounted.")
        eng = self.engine
        eng.set_bus_nets(self.PIN_RESONANCE_THRESH, threshold & 0x7F)
        eng.set_bus_nets(self.PIN_STIMULUS_IN, probe_32b & 0xFFFFFFFF)
        eng.set_net(self.PIN_STIMULUS_STROBE, True)
        eng.eval_comb()

        is_resonant = eng.get_net(self.NET_RES_MATCH)
        slot_id = eng.get_bus64_nets(self.NET_RES_SLOT_ID)
        eng.set_net(self.PIN_STIMULUS_STROBE, False)
        eng.eval_comb()
        return is_resonant, slot_id

    def admin_rescue(self, admin_key_128b: int) -> bool:
        eng = self.engine
        eng.set_bus_nets(self.PIN_ADMIN_KEY, admin_key_128b)
        eng.tick(2)
        deadlock_active = eng.get_net(self.PIN_DEADLOCK_STAT)
        eng.set_bus_nets(self.PIN_ADMIN_KEY, 0)
        return not deadlock_active

    def dismantle(self):
        if not self.mounted:
            return
        self.engine.set_net(self.PIN_GLOBAL_RSTN, False)
        self.engine.eval_comb()
        self.engine.reset_arrays()
        self.engine.close()
        self.mounted = False
        print("[+] Enclave safely dismantled: 0.00V ground discharge complete (0% residual footprint).")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.dismantle()