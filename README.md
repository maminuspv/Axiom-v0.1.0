# Axiom Meridian / Horizon (`v0.1.0`)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24712540.svg)](https://doi.org/10.5281/zenodo.24712540)
**Thermodynamic Sovereign Cognitive Runtime & Multi-Node Ensemble Architecture**

Axiom is a zero-dependency, pure-Python standard library cognitive control plane designed for air-gapped execution inside **NixOS Bubblewrap (`bwrap`)** and **seccomp BPF** sandboxes. Rather than treating an LLM as an unconstrained stateless wrapper, Axiom governs cognitive execution through a coupled dynamical system combining RC network conductance, enthalpy-driven cortisol hysteresis, scale-space tradition impedance, and SHA-256 hash-chained episodic memory.

---

## Architecture & Repository Layout

| File | Role |
| :--- | :--- |
| `ego_gate.py` | **Thermodynamic Sovereign Ego Gate & `CortisolMacroKernel`:** Evaluates pre-cycle Schmitt-trigger conductance ($G_{\text{eff}}$ vs. $G_{\text{crit,eff}}$), models pathological anxiety capacitance ($C_{\text{path}}$), and latches under sustained allostatic stress ($G_{\text{crit}} = 0.6500 \rightarrow G_{\text{crit,eff}} \approx 0.8084$) until recovery completes. |
| `monad_tradition.py` | **Scale-Space Tradition Kernel & `BoundaryExplorationProfile`:** Evolves generational questioning ($Q_{\text{gen}}$) and tradition impedance ($Z_{\text{trad}}$), providing presets (`meridian`, `horizon`, `sentinel`) and `EnsemblePopulation` cohorts that anneal boundary exploration over verified episodes. |
| `synaptic_engine.py` | **Cognitive Cycle Orchestrator & Episodic Ledger:** Routes stimuli across cognitive basins, commits post-cycle purpose action integrals ($\mathcal{S}_{\text{purpose}}$), and maintains a tamper-evident SHA-256 hash-chained `episodes.jsonl` ledger with portable vault snapshots. |
| `peer_conductance_bridge.py` | **Multi-Node Basin Modulator:** Authenticates HMAC-SHA256 peer telemetry envelopes with exponential temporal decay ($\tau = 300\text{ s}$) to coordinate **cognitive partitioning** when peers are healthy or **fallback handoff** when a peer enters cortisol hysteresis lock. |
| `bridge_broker.py` | **Air-Gapped `AF_UNIX` IPC Broker:** Multi-threaded UNIX domain socket relay (`ThreadingUnixStreamServer`) connecting sandboxed Axiom nodes without exposing peer storage mounts or network interfaces. |
| `axiom_chat.py` | **Local Conversational & Telemetry Console:** Zero-dependency `127.0.0.1` HTTP operator UI with live `EgoGate` / `MonadTradition` telemetry, perturbation controls, multi-turn history, and optional local OpenAI-compatible LLM inference (`llama-server` / Ollama) via `urllib.request`. |
| `generate_seccomp.c` | **Seccomp BPF Policy Compiler:** Uses `libseccomp` to compile `policy.bpf` with default `SCMP_ACT_ERRNO(EPERM)`, blocking `AF_INET`/`AF_INET6` sockets while allowing `AF_UNIX` local IPC. |
| `default.nix` / `flake.nix` / `flake.lock` | **Reproducible NixOS Packaging:** Builds `generate_seccomp`, compiles `policy.bpf`, runs self-tests across all Python modules, and wraps execution in `axiom-runner` (`bwrap --unshare-all --seccomp`). |

---

## Quickstart

### 1. Run Module Self-Tests (Any Python 3.11+ Environment)

All core modules rely strictly on the Python standard library:

```bash
python3 ego_gate.py
python3 monad_tradition.py
python3 synaptic_engine.py
python3 peer_conductance_bridge.py
python3 bridge_broker.py --self-test
