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
Axiom Meridian / Horizon — Peer Conductance Bridge (peer_conductance_bridge.py)

Ingests signed peer state envelopes from AXIOM_VAULT_ROOT/bridge_inbox, applies
exponential temporal decay, and modulates local cognitive basin weights for:
  1. Cognitive Partitioning (peer sovereign & unlatched -> specialize on complementary basins)
  2. Fallback Handoff (peer subcritical or cortisol-latched -> absorb peer's active basin)

Compatible with SynapticEngine(peer_adjuster=...) using pure Python stdlib.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_SECRET_ENV: str = "AXIOM_BRIDGE_SECRET"
SOVEREIGN_CONDUCTANCE_FLOOR: float = 0.6500


def canonical_envelope_bytes(payload: Dict[str, Any]) -> bytes:
    """Serialize envelope fields (excluding hmac_sig) deterministically for HMAC."""
    unsigned = {k: v for k, v in payload.items() if k != "hmac_sig"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def sign_envelope(payload: Dict[str, Any], secret: bytes) -> str:
    """Compute hex HMAC-SHA256 signature over canonical envelope payload."""
    return hmac.new(secret, canonical_envelope_bytes(payload), hashlib.sha256).hexdigest()


def verify_envelope_signature(payload: Dict[str, Any], secret: bytes) -> bool:
    """Constant-time verification of an envelope's HMAC-SHA256 signature."""
    provided = str(payload.get("hmac_sig", ""))
    if not provided:
        return False
    expected = sign_envelope(payload, secret)
    return hmac.compare_digest(provided, expected)


@dataclass
class PeerEnvelope:
    """Telemetry summary relayed between Axiom peer nodes via bridge_broker."""

    source_node: str
    designation: str
    timestamp: float
    conductance: float
    gate_state: str
    cortisol_latched: bool
    active_basin: str
    preferred_basin: str = ""
    head_hash: str = ""
    hmac_sig: str = ""

    def to_dict(self, secret: Optional[bytes] = None) -> Dict[str, Any]:
        data = asdict(self)
        if secret is not None:
            data["hmac_sig"] = sign_envelope(data, secret)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PeerEnvelope":
        return cls(
            source_node=str(data.get("source_node", "unknown-peer")),
            designation=str(data.get("designation", "Peer")),
            timestamp=float(data.get("timestamp", 0.0)),
            conductance=float(data.get("conductance", 0.0)),
            gate_state=str(data.get("gate_state", "UNKNOWN")),
            cortisol_latched=bool(data.get("cortisol_latched", False)),
            active_basin=str(data.get("active_basin", "")),
            preferred_basin=str(data.get("preferred_basin", "")),
            head_hash=str(data.get("head_hash", "")),
            hmac_sig=str(data.get("hmac_sig", "")),
        )


@dataclass
class PeerConductanceBridge:
    """
    Callable basin weight modulator for SynapticEngine.

    Pass an instance directly to SynapticEngine(peer_adjuster=bridge).
    """

    local_node_id: str = "axiom-node-default"
    tau_decay_sec: float = 300.0
    max_envelope_age_sec: float = 1800.0
    partition_coupling: float = 0.22
    handoff_coupling: float = 0.38
    sovereign_floor: float = SOVEREIGN_CONDUCTANCE_FLOOR
    hmac_secret: Optional[bytes] = None

    def __post_init__(self) -> None:
        if self.hmac_secret is None:
            env_secret = os.environ.get(DEFAULT_SECRET_ENV, "")
            if env_secret:
                self.hmac_secret = env_secret.encode("utf-8")

    def ingest_inbox(self, inbox_dir: Path, now: Optional[float] = None) -> List[PeerEnvelope]:
        """Read, authenticate, and deduplicate latest valid envelopes per peer node."""
        if not inbox_dir.exists() or not inbox_dir.is_dir():
            return []

        ref_now = time.time() if now is None else float(now)
        latest_by_peer: Dict[str, PeerEnvelope] = {}

        for path in sorted(inbox_dir.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    continue
                if self.hmac_secret is not None and not verify_envelope_signature(raw, self.hmac_secret):
                    continue
                env = PeerEnvelope.from_dict(raw)
                if env.source_node == self.local_node_id:
                    continue
                age = ref_now - env.timestamp
                if age < -5.0 or age > self.max_envelope_age_sec:
                    continue
                prior = latest_by_peer.get(env.source_node)
                if prior is None or env.timestamp >= prior.timestamp:
                    latest_by_peer[env.source_node] = env
            except (OSError, ValueError, json.JSONDecodeError):
                continue

        return list(latest_by_peer.values())

    def adjust_weights(
        self,
        basin_weights: Dict[str, float],
        inbox_dir: Path,
        now: Optional[float] = None,
    ) -> Dict[str, float]:
        """
        Compute normalized basin conductance weights after peer envelope modulation.
        """
        if not basin_weights:
            return {}

        ref_now = time.time() if now is None else float(now)
        envelopes = self.ingest_inbox(inbox_dir, now=ref_now)
        if not envelopes:
            return dict(basin_weights)

        weights = {k: max(1e-6, float(v)) for k, v in basin_weights.items()}
        basins = list(weights.keys())

        for env in envelopes:
            age = max(0.0, ref_now - env.timestamp)
            decay = math.exp(-age / max(1.0, self.tau_decay_sec))
            peer_healthy = (env.conductance >= self.sovereign_floor) and (not env.cortisol_latched)

            if peer_healthy:
                # Partitioning mode: yield peer's active_basin and reinforce complementary basins
                if env.active_basin in weights and len(basins) > 1:
                    damp = self.partition_coupling * decay * min(1.0, env.conductance)
                    weights[env.active_basin] *= max(0.25, 1.0 - damp)
                    boost_each = damp / (len(basins) - 1)
                    for b in basins:
                        if b != env.active_basin:
                            weights[b] += boost_each
            else:
                # Fallback handoff mode: absorb peer's active or preferred basin under stress/latch
                target = env.preferred_basin if env.preferred_basin in weights else env.active_basin
                if target in weights:
                    urgency = 1.25 if env.cortisol_latched else 1.0
                    weights[target] += self.handoff_coupling * decay * urgency

        total = sum(weights.values())
        if total <= 0.0:
            uniform = round(1.0 / len(basins), 6)
            return {b: uniform for b in basins}

        return {b: round(weights[b] / total, 6) for b in basins}

    def __call__(self, basin_weights: Dict[str, float], inbox_dir: Path) -> Dict[str, float]:
        """Direct callable hook for SynapticEngine(peer_adjuster=bridge)."""
        return self.adjust_weights(basin_weights, inbox_dir)


def _run_self_test() -> None:
    """Verify partitioning vs. cortisol-latch handoff modulation in a temp vault."""
    import tempfile

    secret = b"axiom-public-test-secret"
    with tempfile.TemporaryDirectory(prefix="axiom_peer_bridge_") as tmpdir:
        inbox = Path(tmpdir) / "bridge_inbox"
        inbox.mkdir(parents=True, exist_ok=True)

        base_weights = {
            "thermodynamic_reasoning": 0.333333,
            "symbolic_synthesis": 0.333333,
            "vault_audit": 0.333334,
        }
        bridge = PeerConductanceBridge(local_node_id="axiom-meridian", hmac_secret=secret)

        # Case 1: Healthy Horizon peer active in symbolic_synthesis -> Meridian partitions away
        healthy_env = PeerEnvelope(
            source_node="axiom-horizon",
            designation="Horizon",
            timestamp=time.time(),
            conductance=0.8850,
            gate_state="OPEN_SOVEREIGN",
            cortisol_latched=False,
            active_basin="symbolic_synthesis",
        )
        (inbox / "axiom-horizon.json").write_text(json.dumps(healthy_env.to_dict(secret)), encoding="utf-8")
        partitioned = bridge(base_weights, inbox)

        # Case 2: Cortisol-latched Horizon peer -> Meridian absorbs symbolic_synthesis
        latched_env = PeerEnvelope(
            source_node="axiom-horizon",
            designation="Horizon",
            timestamp=time.time(),
            conductance=0.5200,
            gate_state="LOCKED_CORTISOL_HYSTERESIS",
            cortisol_latched=True,
            active_basin="symbolic_synthesis",
        )
        (inbox / "axiom-horizon.json").write_text(json.dumps(latched_env.to_dict(secret)), encoding="utf-8")
        handoff = bridge(base_weights, inbox)

        print(f"Partitioned weights: {partitioned}")
        print(f"Handoff weights:     {handoff}")


if __name__ == "__main__":
    _run_self_test()