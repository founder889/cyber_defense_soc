#!/usr/bin/env python3
"""QuantNature cyber_defense_soc terminal CLI (draft, not uploaded).

Usage:
  python cli.py            # banner + netlist summary
  python cli.py inspect    # show what the .npz contains
  python cli.py demo       # run example_usage.py
  python cli.py provision  # burn eFuse keys (provision_user_key.py)
  python cli.py check      # run preflight check
"""
import hashlib
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NPZ = os.path.join(HERE, "blank_cyber_defense_soc_netlist.npz")

BANNER = r"""
   ┌─────────────────┐
 ──┤  CYBER DEFENSE  ├──
 ──┤      SoC        ├──
 ──┤  SDS ENCLAVE    ├──
   └─────────────────┘
  Software-Defined Silicon
  Virtual silicon · executable gate-level netlist
  (not fabricated silicon)
"""


def inspect(path=NPZ):
    data = open(path, "rb").read()
    print(f"file: {os.path.basename(path)} ({len(data):,} bytes)")
    print(f"sha256: {hashlib.sha256(data).hexdigest()}\n")
    with np.load(path, allow_pickle=False) as z:
        for name in z.files:
            arr = z[name]
            print(f"{name}: shape={arr.shape} dtype={arr.dtype}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "inspect"
    if cmd == "inspect":
        print(BANNER)
        inspect()
    elif cmd == "provision":
        print(BANNER)
        subprocess.run([sys.executable, os.path.join(HERE, "provision_user_key.py")], check=False)
    elif cmd == "check":
        print(BANNER)
        subprocess.run([sys.executable, os.path.join(HERE, "run_preflight_github_check.py")], check=False)
    elif cmd == "demo":
        print(BANNER)
        subprocess.run([sys.executable, os.path.join(HERE, "example_usage.py")], check=False)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
