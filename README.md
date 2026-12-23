![Cyber Defense SoC](assets/hero.png)

# Cyber Defense SoC — Software-Defined Silicon (SDS) Secure Enclave

A Python security enclave that keeps secrets out of RAM in plaintext, checks how memory is accessed, and closes its output when access looks wrong.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25526702.svg)](https://doi.org/10.5281/zenodo.25526702) [![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/) [![License](https://img.shields.io/badge/License-Apache%202.0-orange.svg)](LICENSE)

**Chip V2.0** · **White paper V2.1** · [Quick start](#quick-start) · [Terminal](#terminal) · [Architecture](#architecture) · [Support](#support) · [Evaluation](#evaluation) · [Citation](#citation)

## Quick start

Requires Python 3.10+ and NumPy. A C/C++ compiler (`MSVC cl.exe`, `gcc`, or `clang`) enables the native Compiled-Code Silicon (CCS) build; without one, the runtime uses its Python path.

```bash
git clone https://github.com/founder889/cyber_defense_soc.git
cd cyber_defense_soc
pip install -r requirements.txt

# Set the 128-bit Master and Admin keys and prepare a personalized die
python src/provision_user_key.py

# Open the interactive terminal
python terminal.py
```

In the terminal, run `help`, then `mount`, `status`, and `dismantle`. To run the five worked scenarios instead:

```bash
python src/example_usage.py
```

Custom keys can be supplied at provisioning time:

```bash
python src/provision_user_key.py --master-key 0x<128-bit-hex> --admin-key 0x<128-bit-hex>
```

## Terminal

![Terminal detection counters](assets/terminal-detection.png)

**Chip explanation**

![Terminal chip explanation](assets/terminal-demo.gif)

[Watch the chip explanation (MP4)](assets/terminal-demo.mp4)

**Terminal usage**

![Terminal usage](assets/terminal-usage.gif)

[Watch the terminal usage walkthrough (MP4)](assets/terminal-usage.mp4)

| Command | What it does |
|---|---|
| `help` | Show available commands |
| `provision` | Set 128-bit eFuse keys and cut 256 pins (1,147 → 891) |
| `mount` | Compile/load CCS, pin cache lines, run Tier 0–1 checks, activate |
| `write <addr> <value>` | Store a 64-bit value as ciphertext in RAM |
| `read <addr>` | Restore a 64-bit value from its RAM slot |
| `remember <sig32>` | Store a 32-bit threat signature in Tier 3 |
| `recall <sig32> [thresh]` | Check Tier 3 for a close signature match |
| `tdr [tap_mask]` | Run the Tier 1 AVX2 Telegrapher wave check |
| `cache` | Measure cache-pinned vs DRAM latency |
| `rescue <admin_key>` | Clear the locked state with the 128-bit Admin Key |
| `status` | Show backend, slots, and clamp/lock flags |
| `inspect` | Inspect `.npz` arrays and SHA-256 values |
| `dismantle` | Discharge to 0.00 V, unlock RAM, and clear slots |
| `quit` / `exit` | Dismantle and exit |

## What it does

- **Secrets stay encrypted in RAM.** Stored values are scrambled before they reach DRAM and restored only through the enclave.
- **Access is checked before and during use.** Tier 1 checks the bus path at start-up; Tier 4 watches for linear sweeps and bursts.
- **Known threats can be recognized with small changes.** Tier 3 stores signatures and matches close variants.
- **Wrong access closes the output.** The 64-bit output is clamped to 0.00 V, and repeated attempts lock the enclave until the Admin Key is presented.

This matters for API keys, access tokens, and signing keys used by AI agents and other software: an attacker who can read host memory should find ciphertext, not usable keys.

## Architecture

![Simple 6-tier architecture](assets/architecture-simple.png)

The design is an 18,206-gate, 14-layer BEOL 3D standard-cell netlist (1,129 DFFs), compiled by CCS and pinned in host CPU L2/L3 cache lines.

| Tier | Module | Role |
|---|---|---|
| 0 | Injector (ABI) | Start-up sequencing and 64-byte cache-line framing |
| 1 | Scanner (SRI) | AVX2 Telegrapher TDR bus check and Poison Canary |
| 2 | Sentry (SSC) | 128-bit eFuse logic locking and Galois stream scrambling |
| 3 | Hippocampus (HPC) | 4-slot signature memory with parallel match |
| 4 | Leukocyte (LAI) | Address-sweep and burst detection |
| 5 | Undertaker (UAG) | 0.00 V output clamp, discharge, and Admin Key rescue |

Provisioning ties the Master and Admin eFuse pads to internal rails, folds constants through the netlist (5,573 gates folded; 12,633 active cells remain), and removes all 256 programming pins (1,147 inputs → 891 operational inputs, 142 outputs). On first use, `src/ccs_runtime.py` levelizes the netlist, compiles it for the host, aligns state to 64-byte cache lines, locks the pages, and runs the Tier 1 wave check before activation.

<details>
<summary>Detailed 6-tier blueprint</summary>

<p align="center">
  <img src="assets/6tier_soc_architecture.png" alt="Detailed 6-tier UCD-SoC architecture blueprint" width="900">
</p>

</details>

## Support

Only the entry points in this repository are listed.

| Surface | Entry point | Use |
|---|---|---|
| Python terminal | `python terminal.py` | Interactive provisioning, mount, read/write, checks, and status |
| Python SDK | `src/sds_enclave_driver.py` (`SDSEnclave`) | Mount, secure write/read, remember/recall, and rescue from Python |
| Example | `python src/example_usage.py` | Five end-to-end scenarios |
| Preflight | `python src/run_preflight_github_check.py` | Hardware, cache, stress, and Z3 checks (needs `z3-solver`) |
| Inspect | `python src/inspect_netlist.py src/blank_6tier_soc_3d_die.npz` | Read-only netlist inspection |

### Python SDK

```python
import sys
sys.path.insert(0, "src")

from sds_enclave_driver import SDSEnclave

with SDSEnclave.mount("src/provisioned_6tier_soc_3d_die.npz") as enclave:
    addr = 0x20000040
    ram_ciphertext = enclave.secure_write(addr, 0xCAFEBABE12345678)
    plaintext = enclave.secure_read(addr, ram_ciphertext)
    assert plaintext == 0xCAFEBABE12345678

    enclave.remember(0x51880E2B)
    is_hit, slot_id = enclave.recall(0x51880E2F, threshold=10)
    print(is_hit, slot_id)  # True, 0
# Leaving the block discharges the output to 0.00 V and unlocks memory.
```

## Evaluation

Measured on Windows 11, AMD Ryzen 5 3600, MSVC AVX2 build. These are results from that setup, not guarantees for other hosts.

| Metric | Measured value |
|---|---|
| Standard cells | 18,206 total / 12,633 active after folding |
| Sequential elements (DFF) | 1,129 |
| Nets / routed wire | 19,352 nets / 1.2774 m, TOF = 0 |
| Package interface | 891 inputs / 142 outputs after pin removal |
| Native CCS footprint | 302.62 KB, 64-byte aligned, pages locked |
| L3 cache vs cold DRAM latency | 7.22 ns vs 108.59 ns |
| Netlist evaluation | 208.74 µs per tick |
| AVX2 Telegrapher FDTD (120 steps) | 57.00 µs |
| 1,000 benign transactions | 1.469 s, 0 false alarms, 0 errors |

Formal checks with Microsoft Z3 are in the preflight suite: the correct Admin Key reaches the unlocked state (`SAT`), while a blind search recovered 0 of 128 key bits before its time limit. See the white paper (V2.1) for the full method and results.

Run them with:

```bash
pip install z3-solver
python src/run_preflight_github_check.py
```

## Scope and limits

**In scope:** kernel memory scraping, PCIe DMA reads of physical memory, linear memory dumps, small mutations of stored threat signatures, and offline analysis of the published netlist.

**Out of scope:** input captured before it reaches software (for example, hardware keyloggers) and bulk data encryption, where dedicated extensions such as AES-NI fit better.

In this repository the circuit runs in host CPU cache lines under process isolation. Protection against out-of-band PCIe DMA and a compromised kernel or hypervisor also needs hardware-pinned cache/TEE integration or a physical silicon build.

## Repository structure

```text
.
├── terminal.py                    # Interactive terminal (start here)
├── src/
│   ├── blank_6tier_soc_3d_die.npz  # Blank 6-tier die, 18,206 gates, no secrets
│   ├── provision_user_key.py       # Key provisioning, folding, pin removal
│   ├── ccs_runtime.py              # CCS compiler, cache pinning, TDR solver
│   ├── sds_enclave_driver.py       # Python SDK driver
│   ├── example_usage.py            # Five end-to-end scenarios
│   ├── run_preflight_github_check.py # Preflight and Z3 checks
│   └── inspect_netlist.py          # Read-only .npz inspector
├── assets/                        # Images and terminal videos
├── docs/                          # White paper and datasheet
├── archive/v1.0/                  # Previous V1.0 release
├── requirements.txt
├── LICENSE                        # Apache License 2.0
└── README.md
```

## Citation

Chip V2.0 is described in white paper V2.1. If you use this work, please cite it:

> Steven K (2026). *Software-Defined Silicon (SDS) Secure Enclave: Autonomous In-Memory Biological Cyber Defense Architecture via 128-bit eFuse Logic Locking and 0.00V Active Transconductance Clamping.* QuantNature White Paper Series (QN-CDS-2026-V2.1). Zenodo. https://doi.org/10.5281/zenodo.25526702

```bibtex
@techreport{quantnature2026sds_v2_1,
  author      = {Steven K},
  title       = {Software-Defined Silicon (SDS) Secure Enclave: Autonomous In-Memory Biological Cyber Defense Architecture via 128-bit eFuse Logic Locking and 0.00V Active Transconductance Clamping},
  institution = {QuantNature Global},
  number      = {QN-CDS-2026-V2.1},
  year        = {2026},
  month       = {December},
  publisher   = {Zenodo},
  doi         = {10.5281/zenodo.25526702},
  url         = {https://doi.org/10.5281/zenodo.25526702}
}
```

## License

The software drivers, CCS runtime, provisioning scripts, verification harnesses, and blank 3D routed die in this repository are licensed under the [Apache License 2.0](LICENSE). The architectural concepts in Claims 1–8 of the white paper are published as defensive prior art. The proprietary Virtual Foundry synthesis compiler, placement heuristics, and GPU continuum router are not included in this repository and remain proprietary to QuantNature Global.

Copyright 2026 QuantNature Global.
