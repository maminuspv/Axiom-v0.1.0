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
Axiom Meridian / Horizon — Scale-Space Tradition Kernel (monad_tradition.py)

Models generational questioning (Q_gen) and tradition impedance (Z_trad) with
annealing boundary exploration profiles across multi-node ensembles.
Pure Python standard library implementation.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict


@dataclass
class BoundaryExplorationProfile:
    """Annealing boundary exploration profile for specialized Axiom nodes."""

    profile_name: str = "meridian"
    role: str = "Anchor"
    preferred_basin: str = "thermodynamic_reasoning"
    z_trad_base: float = 0.08
    z_trad_max: float = 0.42
    q_gen_base: float = 0.24
    consolidation_rate: float = 0.035
    questioning_sensitivity: float = 0.30
    exploration_initial: float = 0.42
    exploration_floor: float = 0.05
    anneal_tau_episodes: float = 35.0
    novelty_gain: float = 0.16
    verified_episodes: int = 0

    @classmethod
    def meridian_anchor(cls) -> "BoundaryExplorationProfile":
        return cls(
            profile_name="meridian",
            role="Anchor",
            preferred_basin="thermodynamic_reasoning",
            z_trad_base=0.08,
            z_trad_max=0.42,
            q_gen_base=0.24,
            consolidation_rate=0.035,
            questioning_sensitivity=0.30,
            exploration_initial=0.42,
            exploration_floor=0.05,
            anneal_tau_episodes=35.0,
            novelty_gain=0.16,
        )

    @classmethod
    def horizon_explorer(cls) -> "BoundaryExplorationProfile":
        return cls(
            profile_name="horizon",
            role="Explorer",
            preferred_basin="symbolic_synthesis",
            z_trad_base=0.05,
            z_trad_max=0.32,
            q_gen_base=0.38,
            consolidation_rate=0.022,
            questioning_sensitivity=0.42,
            exploration_initial=0.65,
            exploration_floor=0.10,
            anneal_tau_episodes=55.0,
            novelty_gain=0.24,
        )

    @classmethod
    def sentinel_auditor(cls) -> "BoundaryExplorationProfile":
        return cls(
            profile_name="sentinel",
            role="Auditor",
            preferred_basin="vault_audit",
            z_trad_base=0.14,
            z_trad_max=0.55,
            q_gen_base=0.14,
            consolidation_rate=0.050,
            questioning_sensitivity=0.18,
            exploration_initial=0.25,
            exploration_floor=0.03,
            anneal_tau_episodes=25.0,
            novelty_gain=0.10,
        )

    def effective_exploration(self, novelty_signal: float = 0.0) -> float:
        tau = max(1.0, float(self.anneal_tau_episodes))
        span = max(0.0, self.exploration_initial - self.exploration_floor)
        annealed = self.exploration_floor + span * math.exp(-max(0, self.verified_episodes) / tau)
        surge = self.novelty_gain * max(0.0, min(1.0, float(novelty_signal)))
        return round(min(1.0, max(self.exploration_floor, annealed + surge)), 6)


@dataclass
class MonadTraditionKernel:
    """Scale-space tradition impedance and generational questioning kernel."""

    profile: BoundaryExplorationProfile = field(default_factory=BoundaryExplorationProfile.meridian_anchor)
    z_trad: float = 0.08
    q_gen: float = 0.24
    elapsed_days: float = 0.0

    def __post_init__(self) -> None:
        self.z_trad = float(self.profile.z_trad_base)
        self.q_gen = float(self.profile.q_gen_base)

    def step(
        self,
        *,
        dt_days: float = 1.0 / 24.0,
        novelty_signal: float = 0.0,
        cycle_completed: bool = True,
    ) -> Dict[str, Any]:
        dt = max(0.0, float(dt_days))
        novelty = max(0.0, min(1.0, float(novelty_signal)))
        self.elapsed_days += dt

        eff_exp = self.profile.effective_exploration(novelty_signal=novelty)

        if cycle_completed:
            dz = (
                self.profile.consolidation_rate * (1.0 - 0.5 * novelty) * (self.profile.z_trad_max - self.z_trad)
                - 0.08 * novelty * (self.z_trad - self.profile.z_trad_base)
            ) * max(0.25, dt * 24.0)
            self.z_trad = round(
                min(self.profile.z_trad_max, max(self.profile.z_trad_base * 0.5, self.z_trad + dz)),
                6,
            )
            self.profile.verified_episodes += 1

        target_q = self.profile.q_gen_base * (0.5 + eff_exp) + self.profile.questioning_sensitivity * novelty
        self.q_gen = round(max(0.01, 0.70 * self.q_gen + 0.30 * target_q), 6)

        return {
            "profile_name": self.profile.profile_name,
            "role": self.profile.role,
            "preferred_basin": self.profile.preferred_basin,
            "z_trad": self.z_trad,
            "q_gen": self.q_gen,
            "effective_exploration": self.profile.effective_exploration(novelty_signal=0.0),
            "verified_episodes": self.profile.verified_episodes,
            "elapsed_days": round(self.elapsed_days, 6),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "profile": asdict(self.profile),
            "z_trad": self.z_trad,
            "q_gen": self.q_gen,
            "elapsed_days": self.elapsed_days,
        }


def _run_self_test() -> None:
    meridian = MonadTraditionKernel(profile=BoundaryExplorationProfile.meridian_anchor())
    horizon = MonadTraditionKernel(profile=BoundaryExplorationProfile.horizon_explorer())
    init_exp = horizon.profile.effective_exploration()
    for _ in range(25):
        m_state = meridian.step(dt_days=0.1, novelty_signal=0.15, cycle_completed=True)
        h_state = horizon.step(dt_days=0.1, novelty_signal=0.25, cycle_completed=True)
    print(f"Meridian: z_trad={m_state['z_trad']:.4f}, q_gen={m_state['q_gen']:.4f}")
    print(f"Horizon:  exp {init_exp:.4f} -> {h_state['effective_exploration']:.4f}")


if __name__ == "__main__":
    _run_self_test()