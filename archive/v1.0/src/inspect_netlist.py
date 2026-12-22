"""Show what is inside a .npz netlist without executing anything in it.

Usage:
    python inspect_netlist.py blank_cyber_defense_soc_netlist.npz

Reads arrays with allow_pickle=False, so no pickled Python objects
are loaded. Prints each array's name, shape, and dtype, plus the
file's SHA-256 so a reader can verify they have the same file.
"""
import hashlib
import sys
from pathlib import Path

import numpy as np


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    path = Path(sys.argv[1])
    data = path.read_bytes()
    print(f"file: {path.name} ({len(data):,} bytes)")
    print(f"sha256: {hashlib.sha256(data).hexdigest()}")
    print()
    with np.load(path, allow_pickle=False) as z:
        for name in z.files:
            arr = z[name]
            print(f"{name}: shape={arr.shape} dtype={arr.dtype}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
