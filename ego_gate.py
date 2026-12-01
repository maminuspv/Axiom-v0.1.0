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
Axiom Meridian — Thermodynamic Sovereign Ego Gate (ego_gate.py)

Couples:
  1. RC conductance & pathological capacitance / anxiety impedance formalism
  2. CortisolMacroKernel (enthalpy-driven allostatic load & recovery hysteresis)
  3. MonadTradition impedance coupling (Z_trad, generational questioning Q_gen)
  4. Schmitt-trigger sovereignty gating (G_CRIT = 0.6500 -> Peak G_crit_eff ~ 0.8084)

Pure Python standard library implementation for Bubblewrap (bwrap) sandboxes.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional

# Core thermodynamic sovereignty constants
G_CRIT_BASELINE: float = 0.6500
G_HYSTERESIS_BAND: float = 0.0350
MAX_CORTISOL_G_SHIFT: float = 0.1584  # Calibrated: 0.6500 + 0.1584 = 0.8084 peak G_crit_eff
EPSILON: float = 1e-9


@dataclass
class CortisolMacroKernel:
    """
    Enthalpy-driven allostatic load and recovery hysteresis kernel.

    Accumulates allostatic enthalpy H_allostatic during high prediction error or
    adversarial stress, raising the effective conductance threshold (g_crit_shift)
    with asymmetric slow recovery to prevent premature gate reopening.
    """

    h_allostatic: float = 0.0
    h_max: float = 1.0
    alpha_load: float = 0.28       # Fast allostatic uptake rate under stress
    beta_recovery: float = 0.065   # Slow asymmetric recovery rate during calm cycles
    hysteresis_gamma: float = 1.35 # Nonlinear latching exponent near saturation
    max_g_shift: float = MAX_CORTISOL_G_SHIFT
    latched: bool = False

    def step(self, stress_enthalpy: float, dt: float = 1.0) -> Dict[str, float | bool]:
        """Advance allostatic load by dt and compute dynamic G_crit shift."""
        stress = max(0.0, float(stress_enthalpy))
        dt_clamped = max(0.0, float(dt))

        if stress > 0.15:
            # Endothermic stress uptake drives allostatic accumulation
            dh = self.alpha_load * stress * (1.0 - (self.h_allostatic / self.h_max)) * dt_clamped
            self.h_allostatic = min(self.h_max, self.h_allostatic + dh)
        else:
            # Exothermic recovery is throttled when latched in high-cortisol state
            recovery_scale = 0.45 if self.latched else 1.0
            dh = self.beta_recovery * recovery_scale * (1.0 - stress) * self.h_allostatic * dt_clamped
            self.h_allostatic = max(0.0, self.h_allostatic - dh)

        norm_h = min(1.0, max(0.0, self.h_allostatic / self.h_max))

        # Hysteresis latch engagement / release thresholds
        if norm_h >= 0.72:
            self.latched = True
        elif norm_h <= 0.30:
            self.latched = False

        # Nonlinear shift curve peaking at max_g_shift (0.1584 -> G_crit_eff = 0.8084)
        effective_ratio = norm_h ** (1.0 / self.hysteresis_gamma) if self.latched else (norm_h ** self.hysteresis_gamma)
        g_crit_shift = self.max_g_shift * min(1.0, effective_ratio)

        return {
            "h_allostatic": round(self.h_allostatic, 6),
            "norm_h": round(norm_h, 6),
            "cortisol_latched": self.latched,
            "g_crit_shift": round(g_crit_shift, 6),
        }


@dataclass
class GateTelemetry:
    """Structured pre/post cycle telemetry record for episodic ledger serialization."""

    cycle_id: int
    gate_open: bool
    gate_state: str
    g_base: float
    g_eff: float
    g_crit_base: float
    g_crit_eff: float
    g_crit_shift: float
    r_eff: float
    c_pathological: float
    x_anxiety: float
    z_trad: float
    q_gen: float
    z_total: float
    h_allostatic: float
    cortisol_latched: bool
    purpose_action_integral: float


@dataclass
class EgoGate:
    """
    Thermodynamic Sovereign Ego Gate for Axiom Meridian.

    Regulates cognitive cycle execution by balancing internal drive, RC network
    conductance, pathological anxiety capacitance, allostatic cortisol hysteresis,
    and generational tradition impedance (Z_trad).
    """

    g_crit: float = G_CRIT_BASELINE
    hysteresis_band: float = G_HYSTERESIS_BAND
    r_intrinsic: float = 0.82
    c_baseline: float = 0.12
    purpose_action_integral: float = 0.0
    last_conductance: float = 0.8850
    gate_open: bool = True
    cycle_count: int = 0
    cortisol: CortisolMacroKernel = field(default_factory=CortisolMacroKernel)

    def _compute_rc_and_tradition_impedance(
        self,
        *,
        c_pathological: float,
        anxiety_flux: float,
        z_trad: float,
        q_gen: float,
        omega: float = 1.0,
    ) -> Dict[str, float]:
        """
        Compute effective impedance Z_total combining resistive loss, reactive
        pathological anxiety capacitance, and MonadTradition impedance Z_trad.
        """
        c_eff = max(EPSILON, self.c_baseline + max(0.0, c_pathological))
        # Pathological capacitance lowers capacitive reactance 1/(omega*C), trapping charge;
        # reactive anxiety impedance scales with anxiety_flux and trapped capacitive energy.
        x_cap_trap = (c_eff - self.c_baseline) / max(EPSILON, omega)
        x_anxiety = max(0.0, anxiety_flux) * (1.0 + x_cap_trap)

        # Generational questioning Q_gen dampens rigid tradition impedance Z_trad
        q_damping = 1.0 / (1.0 + max(0.0, q_gen))
        z_trad_eff = max(0.0, z_trad) * q_damping

        r_eff = max(EPSILON, self.r_intrinsic * (1.0 + 0.15 * max(0.0, anxiety_flux)))
        x_total = x_anxiety + z_trad_eff
        z_total = math.sqrt(r_eff ** 2 + x_total ** 2)

        return {
            "r_eff": r_eff,
            "c_pathological": max(0.0, c_pathological),
            "x_anxiety": x_anxiety,
            "z_trad_eff": z_trad_eff,
            "z_total": z_total,
        }

    def evaluate_pre_cycle(
        self,
        *,
        drive_potential: float = 1.0,
        stress_enthalpy: float = 0.0,
        c_pathological: float = 0.0,
        anxiety_flux: float = 0.0,
        z_trad: float = 0.05,
        q_gen: float = 0.20,
        omega: float = 1.0,
        dt: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Evaluate pre-cycle sovereignty gating before cognitive action execution.

        Updates CortisolMacroKernel, shifts G_CRIT -> G_crit_eff, computes RC + Z_trad
        conductance, and applies Schmitt-trigger hysteresis to determine gate_open.
        """
        self.cycle_count += 1

        # 1. Advance allostatic cortisol kernel and compute dynamic threshold shift
        cortisol_state = self.cortisol.step(stress_enthalpy=stress_enthalpy, dt=dt)
        g_crit_shift = float(cortisol_state["g_crit_shift"])
        g_crit_eff = self.g_crit + g_crit_shift

        # 2. Compute coupled RC, pathological capacitance, and tradition impedance
        imp = self._compute_rc_and_tradition_impedance(
            c_pathological=c_pathological,
            anxiety_flux=anxiety_flux,
            z_trad=z_trad,
            q_gen=q_gen,
            omega=omega,
        )

        # 3. Compute baseline and effective network conductance
        g_base = max(0.0, min(1.0, drive_potential / max(EPSILON, self.r_intrinsic + 0.30)))
        raw_conductance = max(0.0, drive_potential) / max(EPSILON, imp["z_total"] + 0.28)
        # First-order RC smoothing against prior conductance state
        tau_rc = max(EPSILON, imp["r_eff"] * (self.c_baseline + imp["c_pathological"]))
        alpha_rc = dt / (tau_rc + dt)
        g_eff = (1.0 - alpha_rc) * self.last_conductance + alpha_rc * min(1.0, raw_conductance)
        g_eff = max(0.0, min(1.0, g_eff))

        # 4. Schmitt-trigger sovereignty decision
        if self.gate_open:
            # Gate stays open until g_eff drops below g_crit_eff
            if g_eff < g_crit_eff:
                self.gate_open = False
        else:
            # Gate requires clearing g_crit_eff + hysteresis_band to reopen
            reopen_threshold = g_crit_eff + self.hysteresis_band
            if g_eff >= reopen_threshold and not bool(cortisol_state["cortisol_latched"]):
                self.gate_open = True

        if self.gate_open:
            gate_state = "OPEN_SOVEREIGN"
        elif bool(cortisol_state["cortisol_latched"]):
            gate_state = "LOCKED_CORTISOL_HYSTERESIS"
        else:
            gate_state = "CLOSED_SUBCRITICAL"

        self.last_conductance = g_eff

        telemetry = GateTelemetry(
            cycle_id=self.cycle_count,
            gate_open=self.gate_open,
            gate_state=gate_state,
            g_base=round(g_base, 6),
            g_eff=round(g_eff, 6),
            g_crit_base=round(self.g_crit, 6),
            g_crit_eff=round(g_crit_eff, 6),
            g_crit_shift=round(g_crit_shift, 6),
            r_eff=round(imp["r_eff"], 6),
            c_pathological=round(imp["c_pathological"], 6),
            x_anxiety=round(imp["x_anxiety"], 6),
            z_trad=round(imp["z_trad_eff"], 6),
            q_gen=round(q_gen, 6),
            z_total=round(imp["z_total"], 6),
            h_allostatic=float(cortisol_state["h_allostatic"]),
            cortisol_latched=bool(cortisol_state["cortisol_latched"]),
            purpose_action_integral=round(self.purpose_action_integral, 6),
        )
        return asdict(telemetry)

    def commit_post_cycle(
        self,
        *,
        coherence_reward: float,
        prediction_error: float,
        metabolic_cost: float = 0.05,
        dt: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Update purpose action integral and post-cycle thermodynamic conductance
        after synaptic_engine executes or halts a cognitive step.
        """
        dt_clamped = max(0.0, float(dt))
        lagrangian_purpose = float(coherence_reward) - float(prediction_error) - float(metabolic_cost)
        self.purpose_action_integral += lagrangian_purpose * dt_clamped

        # Post-cycle conductance relaxation toward equilibrium (~0.885 under nominal coherence)
        equilibrium_target = max(0.0, min(1.0, 0.885 + 0.08 * lagrangian_purpose))
        g_post = 0.65 * self.last_conductance + 0.35 * equilibrium_target
        self.last_conductance = round(max(0.0, min(1.0, g_post)), 6)

        # Apply residual prediction error back into cortisol kernel if elevated
        if prediction_error > 0.25:
            self.cortisol.step(stress_enthalpy=prediction_error * 0.5, dt=dt_clamped)

        return {
            "cycle_id": self.cycle_count,
            "gate_open": self.gate_open,
            "g_post": self.last_conductance,
            "lagrangian_purpose": round(lagrangian_purpose, 6),
            "purpose_action_integral": round(self.purpose_action_integral, 6),
            "h_allostatic": round(self.cortisol.h_allostatic, 6),
            "cortisol_latched": self.cortisol.latched,
        }

    def to_dict(self) -> Dict[str, Any]:
        """Serialize EgoGate and CortisolMacroKernel state for vault snapshots."""
        return {
            "g_crit": self.g_crit,
            "hysteresis_band": self.hysteresis_band,
            "r_intrinsic": self.r_intrinsic,
            "c_baseline": self.c_baseline,
            "purpose_action_integral": self.purpose_action_integral,
            "last_conductance": self.last_conductance,
            "gate_open": self.gate_open,
            "cycle_count": self.cycle_count,
            "cortisol": asdict(self.cortisol),
        }

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "EgoGate":
        """Restore EgoGate from a serialized vault snapshot dictionary."""
        cortisol_data = payload.get("cortisol", {})
        kernel = CortisolMacroKernel(**cortisol_data)
        return cls(
            g_crit=float(payload.get("g_crit", G_CRIT_BASELINE)),
            hysteresis_band=float(payload.get("hysteresis_band", G_HYSTERESIS_BAND)),
            r_intrinsic=float(payload.get("r_intrinsic", 0.82)),
            c_baseline=float(payload.get("c_baseline", 0.12)),
            purpose_action_integral=float(payload.get("purpose_action_integral", 0.0)),
            last_conductance=float(payload.get("last_conductance", 0.8850)),
            gate_open=bool(payload.get("gate_open", True)),
            cycle_count=int(payload.get("cycle_count", 0)),
            cortisol=kernel,
        )


def _run_self_test() -> None:
    """Verify nominal sovereign conductance (~0.885) and cortisol hysteresis peak (~0.8084)."""
    gate = EgoGate()
    nominal_pre = gate.evaluate_pre_cycle(
        drive_potential=1.0,
        stress_enthalpy=0.0,
        c_pathological=0.0,
        anxiety_flux=0.0,
        z_trad=0.05,
        q_gen=0.25,
    )
    nominal_post = gate.commit_post_cycle(coherence_reward=0.25, prediction_error=0.05, metabolic_cost=0.05)

    # Stress burst to verify peak G_crit_eff hysteresis latch
    peak_g_crit_eff = nominal_pre["g_crit_eff"]
    for _ in range(25):
        stressed = gate.evaluate_pre_cycle(
            drive_potential=0.85,
            stress_enthalpy=0.95,
            c_pathological=0.35,
            anxiety_flux=0.45,
            z_trad=0.18,
            q_gen=0.05,
        )
        peak_g_crit_eff = max(peak_g_crit_eff, stressed["g_crit_eff"])

    print(f"Nominal g_post:      {nominal_post['g_post']:.4f}")
    print(f"Peak G_crit_eff:     {peak_g_crit_eff:.4f}")
    print(f"Hysteresis state:    {stressed['gate_state']} (latched={stressed['cortisol_latched']})")


if __name__ == "__main__":
    _run_self_test()