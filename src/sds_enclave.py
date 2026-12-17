"""
================================================================================
 [QuantNature SDS] SOFTWARE-DEFINED SILICON (SDS) ENCLAVE DRIVER (v1.0)
================================================================================
 Hardware Die : provisioned_cyber_defense_soc_netlist.npz (13,194 Gates)
 Target Architecture : 3-Tier Multi-Chiplet Cyber Defense SoC
 Function : High-level Python Driver for In-Memory Zero-Plaintext Security
================================================================================
"""

import os
import time
import hashlib
import numpy as np
from typing import Union, Tuple, Optional

# Standard session magic token and default authorization keys
DEFAULT_MAGIC_TOKEN = 0x53544C48  # 'STLH'
DEFAULT_MASTER_KEY  = 0xA1B2C3D4E5F60718_9E3779B97F4A2C5D
DEFAULT_ADMIN_KEY   = 0xDEADC0DECAFEBABE_1337BEEFCAFEFACE

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_NETLIST_PATH = os.path.join(CURRENT_DIR, "provisioned_cyber_defense_soc_netlist.npz")


class SDSEnclaveError(Exception):
    """Base exception class for SDS secure enclave operations."""
    pass


class HardwareClampedError(SDSEnclaveError):
    """Raised when 0.00V active transconductance ground clamping is engaged."""
    pass


class CircuitDeadlockError(SDSEnclaveError):
    """Raised when the enclave is frozen in irreversible Circuit-SAT deadlock."""
    pass


class SDSEnclave:
    """
    Official driver for the Software-Defined Silicon (SDS) Secure Enclave.
    Manages in-cache netlist simulation, line-rate stream cloaking, and active defense.
    """
    def __init__(
        self,
        netlist_path: str = DEFAULT_NETLIST_PATH,
        master_key: int = DEFAULT_MASTER_KEY,
        admin_key: int = DEFAULT_ADMIN_KEY,
        magic_token: int = DEFAULT_MAGIC_TOKEN
    ):
        self.netlist_path = netlist_path
        self.master_key = master_key
        self.admin_key = admin_key
        self.magic_token = magic_token
        
        # Virtual DRAM buffer (stores strictly 100% scrambled high-entropy noise)
        self.virtual_ram = {}
        
        # Load netlist container and initialize simulation state
        self._load_netlist()
        self.reset()

    def _load_netlist(self):
        target_path = self.netlist_path
        if not os.path.exists(target_path):
            alt_path = os.path.join(CURRENT_DIR, self.netlist_path)
            if os.path.exists(alt_path):
                target_path = alt_path
            else:
                raise FileNotFoundError(
                    f"❌ Hardened netlist container not found: {self.netlist_path}\n"
                    f"   Run 'python provision_user_key.py' to burn eFuses and personalize the die first."
                )
        self.netlist_path = target_path

        data = np.load(self.netlist_path, allow_pickle=True)
        self.opcodes      = data["opcodes"].astype(np.int8)
        self.cell_out_net = data["cell_out_net"].astype(np.int32)
        self.cell_in_nets = data["cell_in_nets"].astype(np.int32)
        self.dff_indices  = data["dff_indices"].astype(np.int32)
        self.in_pins      = data["in_data_nets"].astype(np.int32)
        self.out_pins     = data["out_data_nets"].astype(np.int32)
        self.total_cells  = int(data["total_cells"])
        self.total_nets   = int(data["total_nets"])
        self.num_dffs     = len(self.dff_indices)

        self.comb_gates = np.where(self.opcodes != 8)[0].astype(np.int32)
        self.dff_ds     = self.cell_in_nets[self.dff_indices, 0].astype(np.int32)
        self.dff_rsts   = self.cell_in_nets[self.dff_indices, 2].astype(np.int32)
        self.dff_outs   = self.cell_out_net[self.dff_indices].astype(np.int32)

        self.net_vals = np.zeros(self.total_nets + 1, dtype=bool)
        self.dff_q    = np.zeros(self.num_dffs, dtype=bool)

    # ─── Combinational Gate Evaluation & Clock Engine ───
    def _eval_comb(self):
        for _ in range(2):
            for c in self.comb_gates:
                op = self.opcodes[c]
                n0 = self.cell_in_nets[c, 0]; v0 = self.net_vals[n0] if 0 <= n0 < self.total_nets else False
                n1 = self.cell_in_nets[c, 1]; v1 = self.net_vals[n1] if 0 <= n1 < self.total_nets else False
                n2 = self.cell_in_nets[c, 2]; v2 = self.net_vals[n2] if 0 <= n2 < self.total_nets else False
                n3 = self.cell_in_nets[c, 3]; v3 = self.net_vals[n3] if 0 <= n3 < self.total_nets else False

                out_b = False
                if op == 1:    out_b = not v0
                elif op == 2:  out_b = v0 and v1
                elif op == 3:  out_b = v0 or v1
                elif op == 6:  out_b = v0 ^ v1
                elif op == 9:  out_b = v1 if v2 else v0
                elif op == 14: out_b = (v0 and v1) or (v2 and v3)

                on = self.cell_out_net[c]
                if 0 <= on < self.total_nets:
                    self.net_vals[on] = out_b

    def tick(self, n: int = 1):
        """Applies n master clock cycle transitions across the synchronous netlist."""
        for _ in range(n):
            self._eval_comb()
            for i in range(self.num_dffs):
                dn = self.dff_ds[i]; rn = self.dff_rsts[i]
                is_rst = self.net_vals[rn] if (0 <= rn < self.total_nets) else False
                self.dff_q[i] = False if is_rst else (self.net_vals[dn] if 0 <= dn < self.total_nets else False)

            for i in range(self.num_dffs):
                qn = self.dff_outs[i]
                if 0 <= qn < self.total_nets:
                    self.net_vals[qn] = self.dff_q[i]
            self._eval_comb()

    # ─── Bus I/O Primitives ───
    def _set_bus(self, start_idx: int, width: int, val: int):
        for b in range(width):
            self.net_vals[self.in_pins[start_idx + b]] = bool((val >> b) & 1)

    def _read_bus(self, start_idx: int, width: int) -> int:
        v = 0
        for b in range(width):
            if self.net_vals[self.out_pins[start_idx + b]]:
                v |= (1 << b)
        return v

    def _set_pin(self, idx: int, val: bool):
        self.net_vals[self.in_pins[idx]] = bool(val)

    def _read_pin(self, idx: int) -> bool:
        return bool(self.net_vals[self.out_pins[idx]])

    def reset(self):
        """Executes a dual-phase power-on reset sequence."""
        self.net_vals.fill(False)
        self.dff_q.fill(False)
        self._set_pin(515, False)  # GLOBAL_RST_N = 0 (Assert Reset)
        # LAI parameters: Sweep Limit = 8, Burst Limit = 16, Page Min = 0x10, Page Max = 0xF0
        self._set_bus(322, 32, (8) | (16 << 8) | (0x10 << 16) | (0xF0 << 24))
        # UAG parameters: Apoptosis Limit = 6 cycles, Lethal Severity Threshold = 0x8
        self._set_bus(354, 32, (6) | (0x8 << 8))
        self._set_bus(386, 128, 0)  # ADMIN_KEY_IN = 0
        self.tick(1)
        self._set_pin(515, True)   # GLOBAL_RST_N = 1 (De-assert Reset)
        self.tick(1)

    # ─── Hardware Telemetry Properties ───
    @property
    def is_clamped(self) -> bool:
        """Returns True if the 64-bit output bus is clamped to 0.00V (Vss)."""
        return self._read_pin(138)

    @property
    def is_deadlocked(self) -> bool:
        """Returns True if the circuit is latched into permanent Circuit-SAT brain death."""
        return self._read_pin(140)

    @property
    def is_tampered(self) -> bool:
        """Returns True if a key tampering or preamble violation has occurred."""
        return self._read_pin(129)

    # ─── Low-Level Hardware Interface ───
    def raw_secure_write(self, addr: int, ptext_64b: int, key: Optional[int] = None) -> int:
        """
        Feeds 64-bit plaintext into the Sentry engine and returns the 15ps scrambled RAM word.
        """
        if self.is_deadlocked:
            raise CircuitDeadlockError("Enclave is in permanent Circuit-SAT deadlock. Admin rescue required.")

        use_key = self.master_key if key is None else key
        self._set_bus(0, 64, ptext_64b)
        self._set_bus(128, 32, addr)
        self._set_bus(160, 32, self.magic_token)
        self._set_bus(192, 128, use_key)
        self._set_pin(320, False)  # MODE_RW = 0 (Write)
        self._set_pin(321, True)   # HOST_STROBE = 1
        self.tick(2)
        scrambled_ram = self._read_bus(0, 64)
        self._set_pin(321, False)  # HOST_STROBE = 0
        self.tick(2)

        if self.is_clamped:
            raise HardwareClampedError("Key tampering detected: Output bus clamped to 0.00V.")
        return scrambled_ram

    def raw_secure_read(self, addr: int, scrambled_64b: int, key: Optional[int] = None) -> int:
        """
        Feeds scrambled RAM noise into the Sentry engine and retrieves restored 64-bit plaintext.
        """
        if self.is_deadlocked:
            raise CircuitDeadlockError("Enclave is in permanent Circuit-SAT deadlock. Admin rescue required.")

        use_key = self.master_key if key is None else key
        self._set_bus(64, 64, scrambled_64b)
        self._set_bus(128, 32, addr)
        self._set_bus(160, 32, self.magic_token)
        self._set_bus(192, 128, use_key)
        self._set_pin(320, True)   # MODE_RW = 1 (Read)
        self._set_pin(321, True)   # HOST_STROBE = 1
        self.tick(2)
        recovered_ptext = self._read_bus(64, 64)
        is_clamp = self.is_clamped
        self._set_pin(321, False)  # HOST_STROBE = 0
        self.tick(2)

        if is_clamp:
            raise HardwareClampedError("Unauthorized intrusion detected: Output bus clamped to 0.00V (Ground Saturation).")
        return recovered_ptext

    # ─── High-Level Key-Value Secret Vault API ───
    def _key_to_safe_addr(self, key_name: str) -> int:
        h = int(hashlib.md5(key_name.encode("utf-8")).hexdigest(), 16) % 65536
        return 0x20000000 + (h * 0x40)

    def set_secret(self, key_name: str, secret_64b: int):
        """
        Securely encrypts and stores a 64-bit secret.
        Physical memory holds strictly 100% Shannon-entropy white noise.
        """
        addr = self._key_to_safe_addr(key_name)
        scrambled_noise = self.raw_secure_write(addr, secret_64b)
        self.virtual_ram[key_name] = (addr, scrambled_noise)

    def get_secret(self, key_name: str) -> int:
        """
        Decrypts and returns the original plaintext secret.
        """
        if key_name not in self.virtual_ram:
            raise KeyError(f"Secret '{key_name}' does not exist in the enclave vault.")
        addr, scrambled_noise = self.virtual_ram[key_name]
        return self.raw_secure_read(addr, scrambled_noise)

    def rescue_with_admin_key(self, admin_key: int) -> bool:
        """
        Attempts to discharge the permanent brain-death deadlock using the 128-bit Admin Rescue Key.
        """
        self._set_bus(386, 128, admin_key)
        self.tick(2)
        unlocked = not self.is_deadlocked
        self._set_bus(386, 128, 0)  # Clear admin bus
        if unlocked:
            self.reset()
        return unlocked