#!/usr/bin/env python3
# Copyright 2026 Matthew B. Minus
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Axiom Meridian / Horizon — Cognitive Cycle Orchestrator & Episodic Ledger (synaptic_engine.py)

Couples EgoGate pre/post cycle sovereignty gating, PeerConductanceBridge basin
modulation, and a SHA-256 hash-chained episodes.jsonl ledger.
Pure Python standard library implementation.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ego_gate import EgoGate

DEFAULT_VAULT_ENV: str = "AXIOM_VAULT_ROOT"
GENESIS_SEED: str = "0" * 64
DEFAULT_BASINS: Dict[str, float] = {
    "thermodynamic_reasoning": 0.34,
    "symbolic_synthesis": 0.33,
    "vault_audit": 0.33,
}


def _canonical_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


@dataclass
class NodeIdentity:
    node_id: str = "axiom-meridian"
    designation: str = "Meridian"


@dataclass
class LedgerAudit:
    valid: bool
    entry_count: int
    head_hash: str
    error: str = ""


@dataclass
class SynapticEngine:
    """Cognitive cycle orchestrator and SHA-256 hash-chained ledger manager."""

    vault_root: Optional[Path | str] = None
    identity: NodeIdentity = field(default_factory=NodeIdentity)
    gate: EgoGate = field(default_factory=EgoGate)
    basin_weights: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_BASINS))
    peer_adjuster: Optional[Callable[[Dict[str, float], Path], Dict[str, float]]] = None
    head_hash: str = GENESIS_SEED
    episode_count: int = 0
    _ephemeral_dir: Optional[tempfile.TemporaryDirectory[str]] = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.vault_root is not None:
            self.vault_root = Path(self.vault_root)
        else:
            env_root = os.environ.get(DEFAULT_VAULT_ENV) or os.environ.get("AXIOM_STATE_DIR")
            if env_root:
                self.vault_root = Path(env_root)
            else:
                self._ephemeral_dir = tempfile.TemporaryDirectory(prefix="axiom_ephemeral_")
                self.vault_root = Path(self._ephemeral_dir.name)

        self.ledger_dir = self.vault_root / "ledger"
        self.inbox_dir = self.vault_root / "bridge_inbox"
        self.snapshot_dir = self.vault_root / "snapshots"
        self.ledger_path = self.ledger_dir / "episodes.jsonl"

        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self.inbox_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

        self._load_or_init_identity()
        self._resume_ledger()

    def _load_or_init_identity(self) -> None:
        id_path = self.vault_root / "identity.json"
        if id_path.exists():
            try:
                data = json.loads(id_path.read_text(encoding="utf-8"))
                self.identity = NodeIdentity(
                    node_id=str(data.get("node_id", self.identity.node_id)),
                    designation=str(data.get("designation", self.identity.designation)),
                )
            except (OSError, ValueError, json.JSONDecodeError):
                pass

    def _resume_ledger(self) -> None:
        if not self.ledger_path.exists():
            return
        last_line = ""
        count = 0
        with self.ledger_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if s:
                    last_line = s
                    count += 1
        if last_line:
            rec = json.loads(last_line)
            self.head_hash = str(rec.get("entry_hash", GENESIS_SEED))
            self.episode_count = count

    def _normalize_weights(self, weights: Dict[str, float]) -> Dict[str, float]:
        if not weights:
            return dict(DEFAULT_BASINS)
        cleaned = {k: max(1e-6, float(v)) for k, v in weights.items()}
        total = sum(cleaned.values())
        return {k: round(v / total, 6) for k, v in cleaned.items()}

    def _select_basin(self, requested_basin: Optional[str] = None) -> str:
        if requested_basin and requested_basin in self.basin_weights:
            return requested_basin
        return max(self.basin_weights.items(), key=lambda item: item[1])[0]

    def step_cycle(
        self,
        *,
        stimulus_summary: str = "cycle_step",
        requested_basin: Optional[str] = None,
        drive_potential: float = 1.0,
        stress_enthalpy: float = 0.0,
        c_pathological: float = 0.0,
        anxiety_flux: float = 0.0,
        z_trad: float = 0.05,
        q_gen: float = 0.20,
        coherence_reward: float = 0.25,
        prediction_error: float = 0.05,
        metabolic_cost: float = 0.05,
        dt: float = 1.0,
        persist: bool = True,
    ) -> Dict[str, Any]:
        """Execute one gated cognitive cycle and commit a hash-chained episode."""
        if self.peer_adjuster is not None:
            self.basin_weights = self._normalize_weights(self.peer_adjuster(dict(self.basin_weights), self.inbox_dir))
        else:
            self.basin_weights = self._normalize_weights(self.basin_weights)

        pre_gate = self.gate.evaluate_pre_cycle(
            drive_potential=drive_potential,
            stress_enthalpy=stress_enthalpy,
            c_pathological=c_pathological,
            anxiety_flux=anxiety_flux,
            z_trad=z_trad,
            q_gen=q_gen,
            dt=dt,
        )

        if pre_gate["gate_open"]:
            active_basin = self._select_basin(requested_basin=requested_basin)
            action_status = "EXECUTED_SOVEREIGN"
            eff_reward = coherence_reward
        else:
            active_basin = "HALTED_GUARD"
            action_status = "HALTED_SUBCRITICAL"
            eff_reward = 0.0

        post_gate = self.gate.commit_post_cycle(
            coherence_reward=eff_reward,
            prediction_error=prediction_error,
            metabolic_cost=metabolic_cost,
            dt=dt,
        )

        self.episode_count += 1
        unsigned = {
            "index": self.episode_count,
            "timestamp": round(time.time(), 6),
            "prev_hash": self.head_hash,
            "node_id": self.identity.node_id,
            "designation": self.identity.designation,
            "stimulus_summary": stimulus_summary,
            "active_basin": active_basin,
            "action_status": action_status,
            "basin_weights": dict(self.basin_weights),
            "pre_gate": pre_gate,
            "post_gate": post_gate,
        }
        entry_hash = hashlib.sha256(_canonical_bytes(unsigned)).hexdigest()
        episode = {**unsigned, "entry_hash": entry_hash}
        self.head_hash = entry_hash

        if persist:
            with self.ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(episode, sort_keys=True) + "\n")

        return episode

    def verify_ledger(self) -> LedgerAudit:
        """Audit every entry in episodes.jsonl for SHA-256 hash-chain integrity."""
        if not self.ledger_path.exists():
            return LedgerAudit(valid=True, entry_count=0, head_hash=GENESIS_SEED)

        expected_prev = GENESIS_SEED
        count = 0
        with self.ledger_path.open("r", encoding="utf-8") as fh:
            for line_num, raw in enumerate(fh, start=1):
                s = raw.strip()
                if not s:
                    continue
                rec = json.loads(s)
                stored_hash = str(rec.get("entry_hash", ""))
                unsigned = {k: v for k, v in rec.items() if k != "entry_hash"}
                if str(rec.get("prev_hash", "")) != expected_prev:
                    return LedgerAudit(
                        valid=False,
                        entry_count=count,
                        head_hash=expected_prev,
                        error=f"BROKEN_PREV_HASH at line {line_num}",
                    )
                if hashlib.sha256(_canonical_bytes(unsigned)).hexdigest() != stored_hash:
                    return LedgerAudit(
                        valid=False,
                        entry_count=count,
                        head_hash=expected_prev,
                        error=f"HASH_MISMATCH at line {line_num}",
                    )
                expected_prev = stored_hash
                count += 1

        return LedgerAudit(valid=True, entry_count=count, head_hash=expected_prev)

    def save_snapshot(self, filename: str = "vault_snapshot.json") -> Path:
        target = self.snapshot_dir / filename
        payload = {
            "version": "0.1.0",
            "saved_at": round(time.time(), 6),
            "identity": asdict(self.identity),
            "head_hash": self.head_hash,
            "episode_count": self.episode_count,
            "basin_weights": self.basin_weights,
            "ego_gate": self.gate.to_dict(),
        }
        tmp = self.snapshot_dir / f".{filename}.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, target)
        return target


def _run_self_test() -> None:
    with tempfile.TemporaryDirectory(prefix="axiom_synaptic_test_") as tmpdir:
        engine = SynapticEngine(vault_root=tmpdir)
        for i in range(3):
            ep = engine.step_cycle(stimulus_summary=f"self-test-cycle-{i}")
        audit = engine.verify_ledger()
        snap = engine.save_snapshot()
        print(f"Active basin:  {ep['active_basin']}")
        print(f"Ledger valid:  {audit.valid} (entries={audit.entry_count})")
        print(f"Snapshot:      {snap.exists()}")


if __name__ == "__main__":
    _run_self_test()