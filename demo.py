#!/usr/bin/env python3
"""One-command first run for the QuantNature SDS Secure Enclave.

Usage:
    pip install -r requirements.txt
    python demo.py

This runs the same sequence the interactive terminal asks for by hand:
provision (if needed) -> mount -> write -> read -> status -> dismantle.
It prints PASS when the value read back matches the value written.
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "src")
sys.path.insert(0, SRC)

PROVISIONED = os.path.join(SRC, "provisioned_cyber_defense_soc_netlist.npz")
ADDRESS = 0x20000040
VALUE = 0xCAFEBABE12345678


def main() -> int:
    print("QuantNature Software-Defined Silicon (SDS) Enclave - one-command demo")
    print("In-Cache Virtual Die: 13,194 standard cells, 14-layer BEOL routing")

    if not os.path.exists(PROVISIONED):
        print("\n[1/5] Provisioning the virtual die (first run only)...", flush=True)
        subprocess.run(
            [sys.executable, os.path.join(SRC, "provision_user_key.py")],
            check=True,
        )
    else:
        print("\n[1/5] Provisioned virtual die found.")

    from sds_enclave import SDSEnclave, DEFAULT_MASTER_KEY, DEFAULT_ADMIN_KEY

    print("[2/5] Mounting Sentry + Leukocyte + Undertaker...")
    enclave = SDSEnclave(
        netlist_path=PROVISIONED,
        master_key=DEFAULT_MASTER_KEY,
        admin_key=DEFAULT_ADMIN_KEY,
    )

    print(f"[3/5] Writing 0x{VALUE:016X} to slot 0x{ADDRESS:X}...")
    scrambled = enclave.raw_secure_write(ADDRESS, VALUE)
    print(f"      RAM holds: 0x{scrambled:016X}")

    print("[4/5] Reading the slot back...")
    restored = enclave.raw_secure_read(ADDRESS, scrambled)
    print(f"      Restored:  0x{restored:016X}")
    print(f"      Status: clamped={enclave.is_clamped}, deadlocked={enclave.is_deadlocked}")

    print("[5/5] Dismantling the enclave...")
    enclave.reset()

    if restored == VALUE:
        print("\nPASS: written value and restored value match.")
        print("Next: python terminal.py  (interactive terminal)")
        print("      python src/example_usage.py  (full scenario demo)")
        return 0

    print("\nFAIL: restored value does not match the written value.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
