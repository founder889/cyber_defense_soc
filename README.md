![Cyber Defense SoC](assets/hero.png)

# Cyber Defense SoC

A Python software model of a software-defined silicon (SDS) design. It keeps secrets out of plaintext RAM, checks how memory is accessed, and closes its output when access looks wrong.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25526702.svg)](https://doi.org/10.5281/zenodo.25526702) [![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/) [![License](https://img.shields.io/badge/License-Apache%202.0-orange.svg)](LICENSE)

[Quick start](#quick-start) · [Deployment / Use](#deployment--use) · [Operations](#operations) · [Screenshots](#screenshots) · [Architecture](#architecture) · [Evaluation](#evaluation) · [Security and privacy scope](#security-and-privacy-scope) · [Contributing and license](#contributing-and-license)

## Quick start

You need Python 3.10 or newer and the packages in `requirements.txt`.

```bash
git clone https://github.com/founder889/cyber_defense_soc.git
cd cyber_defense_soc
pip install -r requirements.txt
python terminal.py
```

In the terminal, run `provision`, then `mount`, then `status`.

To run the small Python example instead:

```bash
python src/example_usage.py
```

## Deployment / Use

Run the project from a local checkout. The entry points in this repository are:

| Entry point | Use |
| --- | --- |
| `terminal.py` | Interactive terminal |
| `src/example_usage.py` | Short Python example |
| `src/provision_user_key.py` | Key provisioning helper |
| `src/run_preflight_github_check.py` | Local preflight checks |
| `src/inspect_netlist.py` | Netlist inspection |

Keep real key material out of the repository. Use the provisioning helper for local setup, and do not commit generated secrets.

## Operations

The terminal is the operating surface. Useful commands:

| Command | What it does |
| --- | --- |
| `provision` | Provision the local key |
| `mount` | Mount the model |
| `write <addr> <value>` | Write a value to an address |
| `read <addr>` | Read an address back |
| `status` | Show the current state and counters |
| `inspect` | Inspect the current state |
| `dismantle` | Dismantle the mounted model |
| `quit` | Exit the terminal |

The status view reports four counters: `writes`, `readbacks`, `clamps`, and `matches`. The top line also shows the current state, the slot count, and the clamp value. After a write and a read, run `status` again to see what changed. Run `dismantle` before you exit if the session held test secrets.

## Screenshots

Terminal detection check:

![Terminal detection check](assets/terminal-detection.png)

Recordings: [terminal demo](assets/terminal-demo.mp4) · [terminal use](assets/terminal-usage.mp4)

## Architecture

![Architecture](assets/architecture-simple.png)

In short:

1. Secrets are stored in protected slots instead of plaintext RAM.
2. Each read is checked before data is released.
3. If access looks wrong, output is clamped and the slot state is cleared.

The Python model lives in `src/`, the terminal in `terminal.py`, and the design documents in `docs/`.

## Evaluation

Run the local checks from the repository root:

```bash
python src/run_preflight_github_check.py
python src/inspect_netlist.py
```

Then run `python terminal.py`, use `provision` and `mount`, write and read a test value, and check the counters with `status`. These are local checks of the model and the netlist. They are not a hardware test report or a security certification.

## Security and privacy scope

- This is a software model and a design description. It is not fabricated silicon.
- The entry points above run locally from your checkout. No account is needed to run them.
- Do not use real production secrets while testing, and do not commit key material.
- Treat the results as design evaluation, not as proof that a deployed system is safe.

If you find a security issue, please open an issue with a short description and the steps to reproduce it. Leave real secrets out of the report.

## Contributing and license

Issues and pull requests are welcome. Keep changes small, explain what changed and why, and run the preflight check before you submit.

Licensed under the Apache License 2.0. See [LICENSE](LICENSE). Citation details are in [CITATION.cff](CITATION.cff).
