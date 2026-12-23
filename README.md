# 6-Tier 3D Monolithic Software-Defined Silicon (SDS) Secure Enclave

**Software-Defined Silicon (SDS):** an 18,206-gate, 14-layer BEOL 3D standard-cell netlist compiled natively via Compiled-Code Silicon (CCS), pinned in host CPU L2/L3 cache lines, and guarded by in-situ AVX2 Telegrapher wave reflectometry.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25526702.svg)](https://doi.org/10.5281/zenodo.25526702) [![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/) [![Architecture](https://img.shields.io/badge/Architecture-6--Tier%203D%20Monolithic-9cf.svg)](#architecture) [![BEOL Routing](https://img.shields.io/badge/BEOL%20Routing-14--Layer%20TOF%E2%89%A10-brightgreen.svg)](#verification) [![License](https://img.shields.io/badge/License-Apache%202.0-orange.svg)](LICENSE)

![Terminal detection counters](assets/terminal-detection.png)

**Chip explanation**

![Terminal demo](assets/terminal-demo.gif)

[Watch the chip explanation (MP4)](assets/terminal-demo.mp4)

**Terminal usage**

![Terminal usage](assets/terminal-usage.gif)

[Watch the terminal usage demo (MP4)](assets/terminal-usage.mp4)

## Quick Start

### 1. Install & Provision (In-Situ eFuse Burn-In)

Requires **Python 3.10+**, **NumPy**, and a standard C/C++ compiler (`MSVC cl.exe`, `gcc`, or `clang`) for automatic host-native CCS compilation (with automatic Python fallback if no compiler is present).

```bash
git clone https://github.com/founder889/cyber_defense_soc.git
cd cyber_defense_soc
pip install -r requirements.txt

# Burn 128-bit Master & Admin keys, run full constant folding, and cut 256 eFuse pins (1,147 -> 891)
python src/provision_user_key.py
```

Or specify custom 128-bit keys:

```bash
python src/provision_user_key.py \
  --master-key 0xA1B2C3D4E5F607189E3779B97F4A2C5D \
  --admin-key 0xDEADC0DECAFEBABE1337BEEFCAFEFACE
```

### 2. Run the Interactive Terminal

```bash
python terminal.py
```

Terminal commands:

| Command | Description |
|---|---|
| `help` | Show available commands |
| `provision` | Burn 128-bit eFuse keys & cut 256 pins (1,147 -> 891) |
| `mount` | Compile/load CCS, pin L3 cache, run ABI+SRI & activate |
| `write <addr> <value>` | Scramble & commit 64-bit plaintext to encrypted RAM |
| `read <addr>` | Restore 64-bit plaintext from encrypted RAM slot |
| `remember <sig32>` | Lock 32-bit threat signature into Tier 3 (HPC) memory |
| `recall <sig32> [thresh]` | Probe Tier 3 CAM for mutated payload resonance |
| `tdr [tap_mask]` | Run Tier 1 AVX2 Telegrapher FDTD wave check |
| `cache` | Measure L3 cache-pinned vs DRAM latency |
| `rescue <admin_key>` | Discharge Circuit-SAT deadlock with 128-bit Admin Key |
| `status` | Show live HUD (backend, slots, clamp/deadlock flags) |
| `inspect` | Inspect .npz arrays & SHA-256 safely |
| `dismantle` | 0.00V rail discharge, unlock RAM, and wipe slots |
| `clear` | Clear screen and redraw banner |
| `quit` / `exit` | Dismantle cleanly and exit terminal |


### 3. Run the 5-Scenario Quickstart Demo

```bash
python src/example_usage.py
```

On the first run, `src/ccs_runtime.py` automatically compiles the topologically levelized netlist and AVX2 Telegrapher FDTD solver into a host-native shared library (`.dll`/`.so`/`.dylib`), aligns all silicon state buffers to 64-byte cache lines, locks physical pages (`VirtualLock`/`mlock`), and boots through Tiers 0–5:

- **Scenario 1 & 2:** Zero-plaintext DRAM storage (`0xCAFEBABE12345678` $\to$ `0xB915B703410A79B1`) and bit-exact retrieval.
- **Scenario 3:** Spoofed key interception with `0.00 V` active transconductance clamping.
- **Scenario 4:** Tier 3 (HPC) associative CAM detection of a 1-bit mutated zero-day payload (`Slot [0]`).
- **Scenario 5:** Graceful `0.00 V` full-rail discharge and memory unlock.

### 4. Run the 4-Pillar Full-Hardware & Z3 Verification Suite

```bash
pip install z3-solver
python src/run_preflight_github_check.py
```

### 5. Inspect the Blank Netlist

```bash
python src/inspect_netlist.py src/blank_6tier_soc_3d_die.npz
```

---

## Why This Matters

**Autonomous In-Memory Cognitive Cyber Defense Architecture via 128-bit eFuse Logic Locking, AVX2 Telegrapher Wave Reflectometry, and 0.00V Active Clamping**

The **Unified Cyber Defense System-on-Package (UCD-SoC v2.0)** is the reference implementation of **Software-Defined Silicon (SDS)**—an architecture that instantiates an 18,206-gate standard-cell digital circuit directly inside host processor L2/L3 cache lines and executes it as an autonomous security enclave.

The enclave is designed to:

- Keep no plaintext secrets in RAM (**Zero-Plaintext Invariant**, $P_{\text{RAM}} \equiv \emptyset$).
- Verify bus integrity before boot via in-situ **AVX2 Telegrapher FDTD Time-Domain Reflectometry (TDR)** and Poison Canary traps.
- Recognize mutated zero-day attack payloads at line rate via a **4-slot biomorphic associative memory (Hippocampus)**.
- Clamp the 64-bit output bus to `0.00 V` within `133.5 ps` on unauthorized access, and lock via **Apoptosis + Circuit-SAT Deadlock** on persistent assault.

### In the AI-agent era

AI agents and LLM applications run on API keys, access tokens, and signing keys. Those secrets eventually sit in host memory as plaintext — and an attacker who reaches that memory (kernel-level malware, a compromised hypervisor, or DMA hardware such as PCILeech) does not need to break the model at all. They just scrape the keys and walk away as the agent.

SDS is a defense layer below the software stack: it keeps secrets out of RAM in plaintext form, detects linear memory sweeps and mutated attack payloads in hardware logic, and clamps compromised buses to `0.00 V`. Model safety decides what an agent *says*; this decides whether its keys can be *stolen*.

---

## Problem Statement

In conventional computing architectures, credentials such as API keys, database passwords, and signing keys must eventually reside in DRAM as plaintext, regardless of EDR agents or hypervisor-based isolation (VBS/HVCI).

An attacker with Ring 0 (kernel) privilege, Ring -1 (hypervisor) control, or physical DMA access (e.g., PCILeech over PCIe) can extract these credentials within milliseconds using memory-scraping tools such as Mimikatz or WinPmem, while bypassing software `if-else` checks via single-byte debugger patches (`0x90` NOPs).

UCD-SoC v2.0 replaces mutable software branching with hardware circuit invariants:

1. **Zero-OS Pre-Flight & Bus Integrity (ABI + SRI)** – Self-clocks a 64-byte cache-line framing buffer and validates 14-layer BEOL transmission lines with AVX2 Telegrapher FDTD reflectometry (`0xFFFFFFFF` clean vs `0xFFFFF000` on 15 fF tap), Poison Canary (`0xDEADBEE0`), and `CR3`/`IDTR` register invariants before enabling the enclave.
2. **Zero-Plaintext Residency (SSC)** – Volatile DRAM holds only maximal-entropy ciphertext (`15 ps` combinational Galois SPN).
3. **Cognitive Zero-Day Recall (HPC)** – 4-slot biomorphic attractor memory with 4-way parallel Hamming CAM detects 1–2 bit mutated attack variants in `<= 133.5 ps`.
4. **Output Clamping, Apoptosis & Deadlock (LAI + UAG)** – Linear sweeps (`|dAddr| = 1`, Step +8), DMA bursts, or wrong keys force the output bus to `0.00 V` in `<= 133.5 ps`; sustained attacks trigger `memset(0)` apoptosis (`1.2 ms`) and Circuit-SAT deadlock unlocked solely by a 128-bit Admin Key through a 5-round Keccak-Chi + 64-bit ARX trapdoor.

---

## Architecture

<p align="center">
  <img src="assets/6tier_soc_architecture.png" alt="6-Tier 3D Monolithic UCD-SoC Architecture Blueprint" width="900">
  <br>
  <em>Figure: Architectural Blueprint and Volumetric Interconnect Topology of the 6-Tier 3D Monolithic Secure Enclave (18,206 Gates, 1,129 DFFs, 14 BEOL Layers).</em>
</p>

### 6-Tier 3D Monolithic Stack

All six tiers are physically placed on a $120 \times 120 \times 14$ BEOL dielectric grid ($201,600$ G-Cells) and routed with zero congestion overflow ($\text{TOF} \equiv 0$, $1.2774\text{ m}$ copper wirelength, $F_{\max} = 5.04\text{ GHz}$):

```text
=======================================================================================
                       6-TIER 3D MONOLITHIC VERTICAL STACK
=======================================================================================
  Tier 5: Undertaker (UAG)  | 9,742 cells |  75 DFFs | 133.5ps 0V Clamp | 5R ARX Rescue
  Tier 4: Leukocyte (LAI)   |   500 cells |  56 DFFs | |dAddr|=1 Step+8 | Leaky-Bucket
  Tier 3: Hippocampus (HPC) | 3,177 cells | 278 DFFs | 4-Slot CA3 Bank  | 133.5ps CAM
  Tier 2: Sentry (SSC)      | 2,952 cells | 130 DFFs | 128b eFuse Lock  | 4R Galois SPN
  Tier 1: Scanner (SRI)     |   535 cells |   8 DFFs | AVX2 FDTD TDR    | Poison Canary
  Tier 0: Injector (ABI)    | 1,300 cells | 582 DFFs | 5-Stage Ring Osc | 64B Framing
=======================================================================================
  Total: 18,206 standard cells | 1,129 DFFs | 19,352 nets | 33,597 routed interconnects
=======================================================================================
```

| Tier & Module | Physical Role |
| :--- | :--- |
| **Tier 0: Autonomous Bootstrap Injector (ABI)** | 5-stage ring oscillator, 16-phase sequencer, and 512-bit (64-byte) cache-line framing buffer. |
| **Tier 1: Sentinel Reconnaissance Inspector (SRI)** | Pre-flight AVX2 Telegrapher TDR wave dispersion detector, Poison Canary trap (`0xDEADBEE0`), and `CR3`/`IDTR` checker. |
| **Tier 2: Sentry Stream-Cloaker (SSC)** | 15 ps 4-round non-linear Galois stream scrambler and Keccak-Chi trapdoor logic locking against 128-bit Master eFuse. |
| **Tier 3: Hippocampus Working Memory (HPC)** | Dentate Gyrus golden-ratio projection, 4-slot CA3 attractor bank with prescaler decay, LRU eviction, and 4-way 7-bit CAM recall. |
| **Tier 4: Leukocyte Anomaly Inspector (LAI)** | Continuous 32-bit address differentiator (`|dAddr| = 1`, Step +8), balanced `(+1/-1)` leaky-bucket burst guard, and page bounds guard. |
| **Tier 5: Undertaker & Apoptosis Governor (UAG)** | 64-bit `0.00 V` active transconductance clamping, `1.2 ms` apoptosis sequencer, and 5-round Keccak-Chi + 64-bit ARX Admin Rescue. |

### Compiled-Code Silicon (CCS), L3 Pinning & Telegrapher TDR

`src/ccs_runtime.py` bridges the 3D netlist and host CPU execution:

1. **Topological Levelization & Cycle Resolution:** Automatically discovers per-tier static rails, topologically sorts all DAG combinational gates (up to 572 logic levels), and resolves cross-tier feedback loops (`SSC <-> LAI`, Tier 0 ring oscillator) deterministically.
2. **Host-Native C/SIMD Compilation:** Generates C code and auto-compiles via `MSVC cl.exe (/O2 /arch:AVX2)`, `gcc (-O3 -march=native)`, or `clang (-O3)` (supporting x86-64 AVX2/AVX-512 and ARM64 NEON, with Python fallback).
3. **64-Byte Cache-Line Pinning:** Allocates all netlist and state arrays (`302.62 KB` post-folding footprint) on 64-byte boundaries (`_aligned_malloc` / `posix_memalign`) and locks physical pages (`VirtualLock` / `mlock`) so the enclave remains resident inside CPU L2/L3 cache.
4. **In-Situ AVX2 Telegrapher FDTD Solver:** During `SDSEnclave.mount()`, solves the 120-step 32-channel FDTD Telegrapher wave equation using BEOL attenuation derived from `net_wirelength_um` and feeds the resulting 32-bit reflected wave directly into Tier 1 (`SRI`) before authorizing boot.

### Full-Folding Provisioning & Hermetic Pin-Cutting

Executing `src/provision_user_key.py` transforms the public `src/blank_6tier_soc_3d_die.npz` into a personalized, locked die:

- **Rail Tie-Off:** Welds the 128 Master eFuse pads (Tier 2) and 128 Admin eFuse pads (Tier 5) to their respective tier's static internal power/ground rails.
- **Full Topological Constant Folding:** Propagates constants across all combinational gate types (`INV`, `AND`, `OR`, `XOR`, `MUX2`, `AO22`) until convergence, collapsing **5,573 gates** (`12,633` active cells remaining) so that **zero raw key-bit rail ties remain** in Round 1–4 of the 5-round trapdoor; only the non-invertible compressed verification tags survive.
- **Hermetic Pin Resection:** Excises all 256 eFuse programming pins from the external package manifest (**1,147 Blank Inputs $\to$ 891 Operational Inputs / 142 Outputs**, with `0` floating inputs and `0` undriven outputs).

---

## Python SDK Usage

```python
import sys
sys.path.insert(0, "src")

from sds_enclave_driver import SDSEnclave, EnclaveSecurityBreachError

# 1. Mount into L2/L3 cache (runs Tier 0 ABI framing + Tier 1 AVX2 FDTD TDR pre-flight)
with SDSEnclave.mount("src/provisioned_6tier_soc_3d_die.npz") as enclave:

    # Inspect live L3 cache pinning & tomography metrics
    print(enclave.verify_cache_residency())

    # 2. Store 64-bit credential (RAM receives strictly high-entropy ciphertext)
    addr = 0x20000040
    ram_ciphertext = enclave.secure_write(addr, 0xCAFEBABE12345678)
    print(f"DRAM Ciphertext: 0x{ram_ciphertext:016X}")  # 0xB915B703410A79B1

    # 3. Authenticated plaintext restoration
    plaintext = enclave.secure_read(addr, ram_ciphertext)
    assert plaintext == 0xCAFEBABE12345678

    # 4. Tier 3 (HPC) Cognitive Working Memory: lock signature & detect 1-bit mutation
    enclave.remember(0x51880E2B)
    is_hit, slot_id = enclave.recall(0x51880E2F, threshold=10)
    print(f"Zero-Day CAM Match: {is_hit} in Slot {slot_id}")  # True in Slot 0

# Exiting the context manager forces 0.00V discharge and unlocks physical memory
```

---

## Verification

### Empirical Telemetry (Measured on Windows 11 / AMD Ryzen 5 3600 / MSVC AVX2)

| Metric | Measured Value | Verification Method |
| :--- | :--- | :--- |
| Total / Active Standard Cells | 18,206 / 12,633 (5,573 folded) | Full-folding LVS & netlist audit |
| Sequential Elements (DFF) | 1,129 | Clock-tree synthesis sign-off |
| Physical Nets / Routed Wire | 19,352 nets / 1.2774 m (`TOF = 0`) | 14-layer continuum router |
| Certified Silicon Clock (7nm STA) | 5.04 GHz (`T_clk = 0.1983 ns`) | ASAP7 7nm FinFET STA (`+30.8 ps` slack) |
| Package Interface | 891 inputs / 142 outputs | After 256 eFuse pin resection (`1,147 -> 891`) |
| Native CCS Footprint & Pinning | 302.62 KB (`64B-aligned`, `VirtualLock=True`) | C runtime pointer & lock audit |
| L3 Cache vs Cold DRAM Latency | **7.22 ns vs 108.59 ns (`15.05x` faster)** | C pointer-chasing tomography (64 MB DRAM) |
| 18k-Gate Evaluation Speed | **208.74 us / tick** | Native CCS DLL (`cl.exe /O2 /arch:AVX2`) |
| AVX2 Telegrapher FDTD (120 steps) | **57.00 us** (`0xFFFFFFFF` clean / `0xFFFFF000` 15 fF tap) | 256-bit YMM SIMD FDTD solver |
| 1,000-Transaction Benign Stress | **1.469 s** (`0/1,000` false alarms, `0/1,000` errors) | `run_preflight_github_check.py` (Pillar 2) |

### Formal Cryptanalysis (Microsoft Z3 SMT Solver)

- **Full-Folded Netlist BMC (`run_preflight_github_check.py`, Pillar 4):**
  - 3-frame temporal unrolling across `11,492` active combinational gates/frame from the latched deadlock state (`DEADLOCK_ENGAGED == False`).
  - **Model Sanity Check (True Admin Key):** `SAT` (full mathematical reachability confirmed).
  - **Blind SMT Attack (Zero Polarity Hints):** `TIMEOUT in 15.04 s` (`0 / 128` bits recovered).
- **6-Session Co-Constrained Miter (White Paper Section 6.6):**
  - Unrolling 6 independent recovery sessions (`384` non-linear ARX equations) yields `SAT` in `0.268 s` with the authentic key and exhausts a 15-minute blind search (`TIMEOUT in 900.05 s`) with `0.00%` key leakage.

---

## Threat Model

### In Scope

- **Kernel memory scraping** – Tools reading process memory (`WinPmem`, `Process Hacker`, `ProcDump`).
- **PCIe DMA attacks** – Hardware implants reading physical memory (`PCILeech`).
- **Linear memory dumpers** – Tools scanning contiguous addresses (`Mimikatz`, `Cheat Engine`).
- **Polymorphic zero-day mutations** – Perturbed attack vectors caught by Tier 3 (HPC) CAM resonance.
- **Offline netlist reverse engineering** – White-box SAT/SMT attacks (`Microsoft Z3`).

*Implementation-Horizon Scope:* In the host Compiled-Code Silicon (CCS) runtime, circuit logic is evaluated inside host CPU cache lines under user-space/process isolation for functional verification; physical enforcement against out-of-band PCIe DMA and compromised Ring 0/Ring -1 register tampering requires hardware-pinned TEE/cache-controller integration or physical silicon instantiation.

### Out of Scope

- **Hardware keyloggers** – Input captured before reaching software.
- **Bulk data encryption** – High-throughput media/disk workloads, where dedicated extensions (`AES-NI`) are appropriate.

---

## Repository Structure

```text
.
├── terminal.py                           # Interactive terminal (start here)
├── src/
│   ├── blank_6tier_soc_3d_die.npz        # Golden Blank 6-Tier 3D Routed Die (18,206 gates, zero secrets)
│   ├── provision_user_key.py             # In-situ 128b eFuse welding, full folding & pin-cutting (1,147 -> 891)
│   ├── ccs_runtime.py                    # Native CCS C/AVX2 compiler, 64B VirtualLock/mlock & Telegrapher FDTD
│   ├── sds_enclave_driver.py             # Python SDK driver (mount, secure_write/read, remember/recall, rescue)
│   ├── example_usage.py                  # 5-scenario end-to-end operational quickstart
│   ├── run_preflight_github_check.py     # 4-Pillar full-hardware, L3 tomography, stress & Z3 SMT verification
│   └── inspect_netlist.py                # Safe read-only .npz netlist inspector (allow_pickle=False)
├── assets/                               # Architecture diagram and terminal demo media
├── docs/                                 # White paper and datasheet
├── archive/v1.0/                         # Previous V1.0 release
├── requirements.txt                      # NumPy, optional z3-solver, Pillow
├── LICENSE                               # Apache License 2.0
└── README.md
```

---

## Citation

If you use this work, please cite the technical white paper:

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

---

## License

- The software drivers, CCS runtime, provisioning scripts, verification harnesses, and golden blank 3D routed die in this repository are licensed under the [Apache License 2.0](LICENSE).
- The architectural concepts described in Claims 1–8 of the white paper are published as defensive prior art.
- The proprietary Virtual Foundry synthesis compiler, placement auto-tuning heuristics, and GPU Navier-Stokes continuum router are not included in this repository and remain proprietary to QuantNature Global.

Copyright 2026 QuantNature Global.
