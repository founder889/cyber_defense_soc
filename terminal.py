#!/usr/bin/env python3
"""Interactive SDS Enclave terminal (draft, not uploaded)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BANNER = r"""
 ___                  _   _   _       _
 / _ \ _   _  __ _ _ _| |_| \ | | __ _| |_ _   _ _ __ ___
| | | | | | |/ _` | '_| __|  \| |/ _` | __| | | | '__/ _ \
| |_| | |_| | (_| | | | |_| |\  | (_| | |_| |_| | | |  __/
 \__\_\\__,_|\__,_|_|  \__|_| \_|\__,_|\__|\__,_|_|  \___|
       SOFTWARE-DEFINED SILICON (SDS) ENCLAVE
       Reference netlist + simulator (not fabricated silicon)
"""

def main():
    print(BANNER)
    prov = os.path.join(HERE, "provisioned_cyber_defense_soc_netlist.npz")
    blank = os.path.join(HERE, "blank_cyber_defense_soc_netlist.npz")
    print(f" [INF] Loaded Die: {os.path.basename(prov if os.path.exists(prov) else blank)}")
    print(" [INF] System ready. Type 'help' for commands.\n")
    enclave = None
    slots = {}
    while True:
        try:
            line = input("sds-enclave> ").strip()
        except EOFError:
            print(); break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        if cmd in ("quit", "exit"):
            break
        elif cmd == "help":
            print(" mount | write <addr> <value> | read <addr> | status | dismantle | inspect | quit")
        elif cmd == "mount":
            from sds_enclave import SDSEnclave, DEFAULT_MASTER_KEY, DEFAULT_ADMIN_KEY
            if not os.path.exists(prov):
                print(" [ERR] No provisioned die. Run provision first."); continue
            enclave = SDSEnclave(netlist_path=prov, master_key=DEFAULT_MASTER_KEY, admin_key=DEFAULT_ADMIN_KEY)
            print(" [OK] Enclave mounted. Sentry + Leukocyte + Undertaker live.")
        elif cmd == "write" and len(parts) == 3:
            if enclave is None:
                print(" [ERR] Not mounted. Type 'mount' first."); continue
            addr, val = int(parts[1], 0), int(parts[2], 0)
            scrambled = enclave.raw_secure_write(addr, val)
            slots[addr] = scrambled
            print(f" [OK] Scrambled -> Committed to RAM: 0x{scrambled:016X}")
        elif cmd == "read" and len(parts) == 2:
            if enclave is None:
                print(" [ERR] Not mounted. Type 'mount' first."); continue
            addr = int(parts[1], 0)
            if addr not in slots:
                print(" [ERR] Empty slot."); continue
            plain = enclave.raw_secure_read(addr, slots[addr])
            print(f" [OK] Plaintext restored: 0x{plain:016X}")
        elif cmd == "status":
            state = "LIVE" if enclave else "UNMOUNTED"
            print(f" [HUD] State: {state} | Active Slots: {len(slots)} | Clamp: {'ACTIVE' if enclave and enclave.is_clamped else 'INACTIVE'}")
        elif cmd == "dismantle":
            if enclave is None:
                print(" [ERR] Not mounted."); continue
            enclave.reset()
            enclave = None
            slots.clear()
            print(" [OK] Enclave dismantled. State cleared, slots wiped.")
        elif cmd == "inspect":
            import subprocess
            subprocess.run([sys.executable, os.path.join(HERE, "cli.py"), "inspect"])
        else:
            print(" [?] Unknown command. Type 'help'.")

if __name__ == "__main__":
    main()
