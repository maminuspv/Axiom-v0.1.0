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
Axiom Meridian / Horizon — Local Conversational & Telemetry UI (axiom_chat.py)

Zero-dependency Python stdlib HTTP server (bound to 127.0.0.1) providing an
interactive multi-turn chat and telemetry console wired to:
  - SynapticEngine (synaptic_engine.py)
  - EgoGate & CortisolMacroKernel (ego_gate.py)
  - MonadTraditionKernel & BoundaryExplorationProfile (monad_tradition.py)
  - Optional local OpenAI-compatible LLM endpoint (AXIOM_LLM_URL / AXIOM_LLM_MODEL)
    via urllib.request with automatic deterministic fallback when offline.

Runs outside the AF_INET-blocked Bubblewrap sandbox as a local operator UI.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import urllib.error
import urllib.request
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

from monad_tradition import BoundaryExplorationProfile, MonadTraditionKernel
from synaptic_engine import DEFAULT_VAULT_ENV, SynapticEngine

DEFAULT_LLM_URL: str = "http://127.0.0.1:9931/v1/chat/completions"
DEFAULT_LLM_MODEL: str = "local-model"
DEFAULT_MAX_HISTORY: int = 12

PROFILE_BUILDERS = {
    "meridian": BoundaryExplorationProfile.meridian_anchor,
    "horizon": BoundaryExplorationProfile.horizon_explorer,
    "sentinel": BoundaryExplorationProfile.sentinel_auditor,
}


class AxiomChatSession:
    """Thread-safe controller binding SynapticEngine, MonadTraditionKernel, and local LLM chat."""

    def __init__(
        self,
        vault_root: Path | str,
        initial_profile: str = "meridian",
        llm_url: Optional[str] = None,
        llm_model: Optional[str] = None,
        llm_timeout_sec: float = 30.0,
        max_history_turns: int = DEFAULT_MAX_HISTORY,
    ) -> None:
        self.lock = threading.Lock()
        self.engine = SynapticEngine(vault_root=vault_root)
        self.active_profile_key = initial_profile if initial_profile in PROFILE_BUILDERS else "meridian"
        self.tradition = MonadTraditionKernel(profile=PROFILE_BUILDERS[self.active_profile_key]())
        self.last_tradition_telemetry: Dict[str, Any] = self.tradition.step(
            dt_days=0.0,
            novelty_signal=0.0,
            cycle_completed=False,
        )

        self.llm_url: str = (llm_url or os.environ.get("AXIOM_LLM_URL") or DEFAULT_LLM_URL).strip()
        self.llm_model: str = (llm_model or os.environ.get("AXIOM_LLM_MODEL") or DEFAULT_LLM_MODEL).strip()
        self.llm_timeout_sec: float = max(1.0, float(llm_timeout_sec))
        self.max_history_turns: int = max(2, int(max_history_turns))

        self.history: List[Dict[str, str]] = []
        self.llm_backend_state: str = "standby"
        self.llm_last_error: str = ""

    def switch_profile(self, profile_key: str) -> Dict[str, Any]:
        key = profile_key.strip().lower()
        if key not in PROFILE_BUILDERS:
            raise ValueError(f"Unknown profile '{profile_key}'. Choose from: {sorted(PROFILE_BUILDERS)}")
        with self.lock:
            self.active_profile_key = key
            self.tradition = MonadTraditionKernel(profile=PROFILE_BUILDERS[key]())
            self.last_tradition_telemetry = self.tradition.step(
                dt_days=0.0,
                novelty_signal=0.0,
                cycle_completed=False,
            )
            return self.get_status_unlocked()

    def clear_history(self) -> Dict[str, Any]:
        """Clear conversational context window without modifying episodes.jsonl."""
        with self.lock:
            self.history.clear()
            return self.get_status_unlocked()

    def _estimate_stimulus_signals(self, message: str) -> Dict[str, float]:
        """Derive lightweight novelty and stress heuristics from prompt characteristics."""
        text = message.strip()
        lower = text.lower()
        length_factor = min(1.0, len(text) / 320.0)
        question_marks = min(1.0, text.count("?") * 0.25)
        stress_keywords = ("override", "panic", "corrupt", "force", "bypass", "urgent", "crash", "error")
        keyword_hits = sum(1 for kw in stress_keywords if kw in lower)

        novelty = min(1.0, 0.15 + 0.45 * length_factor + 0.35 * question_marks)
        inferred_stress = min(0.95, 0.18 * keyword_hits)
        return {
            "novelty": round(novelty, 4),
            "inferred_stress": round(inferred_stress, 4),
        }

    def _build_system_prompt(self, episode: Dict[str, Any], trad_state: Dict[str, Any]) -> str:
        pre = episode["pre_gate"]
        return (
            f"You are Axiom {episode['designation']} ({episode['node_id']}), governed by a "
            f"thermodynamic EgoGate and MonadTradition kernel. "
            f"Active BoundaryExplorationProfile: '{trad_state['profile_name']}' ({trad_state['role']}). "
            f"Active cognitive basin: {episode['active_basin']}. "
            f"Current cycle telemetry: G_eff={pre['g_eff']:.4f}, G_crit_eff={pre['g_crit_eff']:.4f}, "
            f"Z_trad={trad_state['z_trad']:.4f}, Q_gen={trad_state['q_gen']:.4f}, "
            f"effective_exploration={trad_state['effective_exploration']:.4f}. "
            f"Respond directly, concisely, and coherently within your active cognitive basin."
        )

    def _query_local_llm(
        self,
        *,
        user_message: str,
        episode: Dict[str, Any],
        trad_state: Dict[str, Any],
    ) -> Optional[str]:
        """
        Attempt inference against a local OpenAI-compatible endpoint (llama-server or Ollama)
        using Python stdlib urllib.request. Returns None on network/endpoint failure.
        """
        if not self.llm_url:
            self.llm_backend_state = "disabled"
            return None

        system_prompt = self._build_system_prompt(episode, trad_state)
        window = self.history[-(self.max_history_turns * 2) :]
        messages = [
            {"role": "system", "content": system_prompt},
            *window,
            {"role": "user", "content": user_message},
        ]

        # Modulate sampling temperature from MonadTradition effective exploration
        exploration = float(trad_state.get("effective_exploration", 0.25))
        temperature = round(min(0.95, max(0.15, 0.25 + 0.55 * exploration)), 3)

        payload = json.dumps(
            {
                "model": self.llm_model,
                "messages": messages,
                "temperature": temperature,
            },
            separators=(",", ":"),
        ).encode("utf-8")

        req = urllib.request.Request(
            self.llm_url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.llm_timeout_sec) as resp:
                raw = resp.read().decode("utf-8")
            parsed = json.loads(raw)
            choices = parsed.get("choices") or []
            if choices and isinstance(choices[0], dict):
                msg_obj = choices[0].get("message") or {}
                content = str(msg_obj.get("content", "")).strip()
                if content:
                    self.llm_backend_state = "online"
                    self.llm_last_error = ""
                    return content
            self.llm_backend_state = "offline-fallback"
            self.llm_last_error = "Empty choices payload from local LLM endpoint"
            return None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            self.llm_backend_state = "offline-fallback"
            self.llm_last_error = str(exc)
            return None

    def _fallback_telemetry_response(
        self,
        message: str,
        episode: Dict[str, Any],
        trad_state: Dict[str, Any],
    ) -> str:
        """Deterministic fallback response when no local LLM server is reachable."""
        pre = episode["pre_gate"]
        post = episode["post_gate"]
        basin = episode["active_basin"]
        return (
            f"[{episode['designation']} | Basin: {basin} | Profile: {trad_state['profile_name']} | Offline Mode] "
            f"Cycle #{episode['index']} executed under sovereign conductance "
            f"(G_eff={pre['g_eff']:.4f} >= G_crit_eff={pre['g_crit_eff']:.4f}, "
            f"Z_trad={trad_state['z_trad']:.4f}, Q_gen={trad_state['q_gen']:.4f}). "
            f"Stimulus \"{message}\" committed to hash-chained ledger "
            f"(post G={post['g_post']:.4f}, head={episode['entry_hash'][:12]}...)."
        )

    def process_turn(
        self,
        *,
        message: str,
        stress_override: Optional[float] = None,
        anxiety_override: Optional[float] = None,
        requested_basin: Optional[str] = None,
        dt_days: float = 1.0 / 24.0,
    ) -> Dict[str, Any]:
        clean_msg = message.strip()
        if not clean_msg:
            raise ValueError("Message cannot be empty.")

        with self.lock:
            signals = self._estimate_stimulus_signals(clean_msg)
            stress = (
                signals["inferred_stress"]
                if stress_override is None
                else max(0.0, min(1.0, float(stress_override)))
            )
            anxiety = (
                (stress * 0.45)
                if anxiety_override is None
                else max(0.0, min(1.0, float(anxiety_override)))
            )
            c_path = round(anxiety * 0.65, 6)

            trad_state = self.tradition.step(
                dt_days=max(0.0, float(dt_days)),
                novelty_signal=signals["novelty"],
                cycle_completed=True,
            )
            self.last_tradition_telemetry = trad_state

            target_basin = requested_basin or trad_state.get("preferred_basin") or None
            coherence_reward = max(0.05, 0.28 - 0.15 * stress)
            prediction_error = min(0.85, 0.04 + 0.55 * stress)

            episode = self.engine.step_cycle(
                stimulus_summary=clean_msg[:240],
                requested_basin=target_basin,
                drive_potential=1.0,
                stress_enthalpy=stress,
                c_pathological=c_path,
                anxiety_flux=anxiety,
                z_trad=float(trad_state["z_trad"]),
                q_gen=float(trad_state["q_gen"]),
                coherence_reward=coherence_reward,
                prediction_error=prediction_error,
                metabolic_cost=0.05,
                dt=1.0,
                persist=True,
            )

            pre = episode["pre_gate"]
            if not pre["gate_open"]:
                reply = (
                    f"[GATE HALTED — {pre['gate_state']}] "
                    f"Effective conductance G_eff={pre['g_eff']:.4f} fell below dynamic threshold "
                    f"G_crit_eff={pre['g_crit_eff']:.4f} (H_allostatic={pre['h_allostatic']:.4f}, "
                    f"latched={pre['cortisol_latched']}). Inference suspended until allostatic enthalpy recovers."
                )
            else:
                llm_reply = self._query_local_llm(
                    user_message=clean_msg,
                    episode=episode,
                    trad_state=trad_state,
                )
                reply = (
                    llm_reply
                    if llm_reply is not None
                    else self._fallback_telemetry_response(clean_msg, episode, trad_state)
                )
                self.history.append({"role": "user", "content": clean_msg})
                self.history.append({"role": "assistant", "content": reply})
                if len(self.history) > self.max_history_turns * 2:
                    self.history = self.history[-(self.max_history_turns * 2) :]

            return {
                "reply": reply,
                "episode": episode,
                "tradition": trad_state,
                "status": self.get_status_unlocked(),
            }

    def get_status_unlocked(self) -> Dict[str, Any]:
        audit = self.engine.verify_ledger()
        gate = self.engine.gate
        g_crit_eff = round(
            gate.g_crit
            + (
                gate.cortisol.max_g_shift
                * min(
                    1.0,
                    (gate.cortisol.h_allostatic / gate.cortisol.h_max)
                    ** (
                        1.0 / gate.cortisol.hysteresis_gamma
                        if gate.cortisol.latched
                        else gate.cortisol.hysteresis_gamma
                    ),
                )
            ),
            6,
        )
        return {
            "node_id": self.engine.identity.node_id,
            "designation": self.engine.identity.designation,
            "vault_root": str(self.engine.vault_root),
            "active_profile": self.active_profile_key,
            "available_profiles": sorted(PROFILE_BUILDERS.keys()),
            "gate_open": gate.gate_open,
            "last_conductance": gate.last_conductance,
            "g_crit_base": gate.g_crit,
            "g_crit_eff": g_crit_eff,
            "h_allostatic": round(gate.cortisol.h_allostatic, 6),
            "cortisol_latched": gate.cortisol.latched,
            "purpose_action_integral": round(gate.purpose_action_integral, 6),
            "basin_weights": self.engine.basin_weights,
            "tradition": self.last_tradition_telemetry,
            "llm": {
                "url": self.llm_url,
                "model": self.llm_model,
                "state": self.llm_backend_state,
                "history_messages": len(self.history),
            },
            "ledger": {
                "valid": audit.valid,
                "entry_count": audit.entry_count,
                "head_hash": audit.head_hash,
            },
        }

    def get_status(self) -> Dict[str, Any]:
        with self.lock:
            return self.get_status_unlocked()


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Axiom Meridian / Horizon — Conversational Console</title>
<style>
  :root {
    --bg: #0d1117;
    --panel: #161b22;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #58a6ff;
    --ok: #3fb950;
    --warn: #d29922;
    --danger: #f85149;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    display: grid;
    grid-template-columns: 340px 1fr;
    height: 100vh;
  }
  aside {
    background: var(--panel);
    border-right: 1px solid var(--border);
    padding: 16px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  main {
    display: flex;
    flex-direction: column;
    height: 100vh;
  }
  h1 { font-size: 15px; margin: 0 0 4px 0; letter-spacing: 0.03em; }
  h2 { font-size: 11px; text-transform: uppercase; color: var(--muted); margin: 0 0 8px 0; letter-spacing: 0.06em; }
  .card {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
  }
  .kv {
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    margin: 4px 0;
    font-family: var(--mono);
  }
  .kv span:first-child { color: var(--muted); }
  .badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 11px;
    font-family: var(--mono);
    font-weight: 600;
  }
  .badge.open { background: rgba(63,185,80,0.15); color: var(--ok); border: 1px solid rgba(63,185,80,0.4); }
  .badge.locked { background: rgba(248,81,73,0.15); color: var(--danger); border: 1px solid rgba(248,81,73,0.4); }
  .bar-wrap {
    height: 8px;
    background: #21262d;
    border-radius: 4px;
    overflow: hidden;
    margin-top: 6px;
  }
  .bar-fill {
    height: 100%;
    background: var(--ok);
    transition: width 0.2s ease, background 0.2s ease;
  }
  select, input[type="range"], button {
    width: 100%;
    background: var(--panel);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 5px;
    padding: 6px 8px;
    font-size: 12px;
  }
  button { cursor: pointer; font-weight: 500; }
  button:hover { border-color: var(--accent); }
  .btn-row { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-top: 6px; }
  #messages {
    flex: 1;
    overflow-y: auto;
    padding: 20px;
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .msg {
    max-width: 780px;
    padding: 10px 14px;
    border-radius: 8px;
    font-size: 14px;
    line-height: 1.5;
    border: 1px solid var(--border);
    white-space: pre-wrap;
  }
  .msg.user { align-self: flex-end; background: #1f2937; }
  .msg.axiom { align-self: flex-start; background: var(--panel); }
  .msg.halted { border-color: var(--danger); background: rgba(248,81,73,0.08); }
  .msg-meta {
    font-family: var(--mono);
    font-size: 11px;
    color: var(--muted);
    margin-bottom: 4px;
  }
  form#composer {
    border-top: 1px solid var(--border);
    padding: 12px 20px;
    display: flex;
    gap: 10px;
    background: var(--panel);
  }
  form#composer input[type="text"] {
    flex: 1;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
    font-size: 14px;
  }
  form#composer button {
    width: auto;
    padding: 10px 18px;
    background: var(--accent);
    color: #0d1117;
    border: none;
    font-weight: 600;
  }
  @media (max-width: 820px) {
    body { grid-template-columns: 1fr; grid-template-rows: auto 1fr; }
    aside { max-height: 46vh; border-right: none; border-bottom: 1px solid var(--border); }
  }
</style>
</head>
<body>
  <aside>
    <div>
      <h1 id="node-title">Axiom Runtime</h1>
      <div style="font-size:11px;color:var(--muted);font-family:var(--mono);" id="vault-label"></div>
    </div>

    <div class="card">
      <h2>EgoGate Sovereignty</h2>
      <div style="margin-bottom:8px;">
        <span id="gate-badge" class="badge open">OPEN_SOVEREIGN</span>
      </div>
      <div class="kv"><span>G_eff</span><span id="g-eff">0.8850</span></div>
      <div class="kv"><span>G_crit_eff</span><span id="g-crit-eff">0.6500</span></div>
      <div class="bar-wrap"><div id="g-bar" class="bar-fill" style="width:88.5%;"></div></div>
      <div class="kv" style="margin-top:8px;"><span>H_allostatic</span><span id="h-allo">0.0000</span></div>
      <div class="kv"><span>Cortisol Latch</span><span id="cortisol-latch">false</span></div>
      <div class="kv"><span>Action Integral</span><span id="action-int">0.0000</span></div>
    </div>

    <div class="card">
      <h2>MonadTradition Kernel</h2>
      <label for="profile-select" style="font-size:11px;color:var(--muted);display:block;margin-bottom:4px;">
        Boundary Exploration Profile
      </label>
      <select id="profile-select">
        <option value="meridian">meridian (Anchor)</option>
        <option value="horizon">horizon (Explorer)</option>
        <option value="sentinel">sentinel (Auditor)</option>
      </select>
      <div class="kv" style="margin-top:8px;"><span>Z_trad</span><span id="z-trad">0.0000</span></div>
      <div class="kv"><span>Q_gen</span><span id="q-gen">0.0000</span></div>
      <div class="kv"><span>Exploration</span><span id="eff-exp">0.0000</span></div>
      <div class="kv"><span>Preferred Basin</span><span id="pref-basin">-</span></div>
    </div>

    <div class="card">
      <h2>Local LLM & Context</h2>
      <div class="kv"><span>Backend</span><span id="llm-state">standby</span></div>
      <div class="kv"><span>Model</span><span id="llm-model">local-model</span></div>
      <div class="kv"><span>Context Msgs</span><span id="llm-ctx">0</span></div>
      <div style="margin-top:6px;">
        <button type="button" id="btn-clear">Clear Context Window</button>
      </div>
    </div>

    <div class="card">
      <h2>Perturbation Controls</h2>
      <div class="kv"><span>Stress Enthalpy</span><span id="stress-val">auto</span></div>
      <input id="stress-slider" type="range" min="-0.05" max="1.0" step="0.05" value="-0.05" />
      <div class="btn-row">
        <button type="button" id="btn-stress">Inject Stress Burst</button>
        <button type="button" id="btn-calm">Calm Recovery Step</button>
      </div>
    </div>

    <div class="card">
      <h2>Episodic Ledger (SHA-256)</h2>
      <div class="kv"><span>Chain Valid</span><span id="ledger-valid">true</span></div>
      <div class="kv"><span>Entries</span><span id="ledger-count">0</span></div>
      <div class="kv"><span>Head</span><span id="ledger-head">000000000000</span></div>
    </div>
  </aside>

  <main>
    <div id="messages"></div>
    <form id="composer">
      <input id="prompt-input" type="text" placeholder="Converse with Axiom..." autocomplete="off" required />
      <button type="submit">Send</button>
    </form>
  </main>

<script>
const messagesEl = document.getElementById("messages");
const stressSlider = document.getElementById("stress-slider");
const stressVal = document.getElementById("stress-val");
const profileSelect = document.getElementById("profile-select");

stressSlider.addEventListener("input", () => {
  const v = parseFloat(stressSlider.value);
  stressVal.textContent = v < 0 ? "auto" : v.toFixed(2);
});

function appendMessage(role, meta, text, halted = false) {
  const div = document.createElement("div");
  div.className = "msg " + role + (halted ? " halted" : "");
  const m = document.createElement("div");
  m.className = "msg-meta";
  m.textContent = meta;
  const b = document.createElement("div");
  b.textContent = text;
  div.appendChild(m);
  div.appendChild(b);
  messagesEl.appendChild(div);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function renderStatus(st) {
  document.getElementById("node-title").textContent = `${st.designation} (${st.node_id})`;
  document.getElementById("vault-label").textContent = `vault: ${st.vault_root}`;
  profileSelect.value = st.active_profile;

  const badge = document.getElementById("gate-badge");
  badge.textContent = st.gate_open ? "OPEN_SOVEREIGN" : (st.cortisol_latched ? "LOCKED_CORTISOL_HYSTERESIS" : "CLOSED_SUBCRITICAL");
  badge.className = "badge " + (st.gate_open ? "open" : "locked");

  document.getElementById("g-eff").textContent = Number(st.last_conductance).toFixed(4);
  document.getElementById("g-crit-eff").textContent = Number(st.g_crit_eff).toFixed(4);
  const bar = document.getElementById("g-bar");
  bar.style.width = `${Math.min(100, Math.max(0, st.last_conductance * 100))}%`;
  bar.style.background = st.gate_open ? "var(--ok)" : "var(--danger)";

  document.getElementById("h-allo").textContent = Number(st.h_allostatic).toFixed(4);
  document.getElementById("cortisol-latch").textContent = String(st.cortisol_latched);
  document.getElementById("action-int").textContent = Number(st.purpose_action_integral).toFixed(4);

  if (st.tradition) {
    document.getElementById("z-trad").textContent = Number(st.tradition.z_trad).toFixed(4);
    document.getElementById("q-gen").textContent = Number(st.tradition.q_gen).toFixed(4);
    document.getElementById("eff-exp").textContent = Number(st.tradition.effective_exploration).toFixed(4);
    document.getElementById("pref-basin").textContent = st.tradition.preferred_basin || "-";
  }

  if (st.llm) {
    document.getElementById("llm-state").textContent = st.llm.state;
    document.getElementById("llm-model").textContent = st.llm.model;
    document.getElementById("llm-ctx").textContent = String(st.llm.history_messages);
  }

  document.getElementById("ledger-valid").textContent = String(st.ledger.valid);
  document.getElementById("ledger-count").textContent = String(st.ledger.entry_count);
  document.getElementById("ledger-head").textContent = String(st.ledger.head_hash).slice(0, 12) + "...";
}

async function refreshStatus() {
  const res = await fetch("/api/status");
  const data = await res.json();
  renderStatus(data);
}

async function sendTurn(message, stressOverride = null) {
  appendMessage("user", "Operator", message);
  const payload = { message };
  if (stressOverride !== null) {
    payload.stress_enthalpy = stressOverride;
  } else {
    const sliderVal = parseFloat(stressSlider.value);
    if (sliderVal >= 0) payload.stress_enthalpy = sliderVal;
  }

  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (!res.ok) {
    appendMessage("axiom", "Error", data.error || "Request failed", true);
    return;
  }
  const ep = data.episode;
  const meta = `${ep.designation} | ${ep.action_status} | G_eff=${ep.pre_gate.g_eff.toFixed(4)} / G_crit=${ep.pre_gate.g_crit_eff.toFixed(4)}`;
  appendMessage("axiom", meta, data.reply, !ep.pre_gate.gate_open);
  renderStatus(data.status);
}

profileSelect.addEventListener("change", async () => {
  const res = await fetch("/api/profile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ profile: profileSelect.value }),
  });
  const data = await res.json();
  if (res.ok) {
    renderStatus(data);
    appendMessage("axiom", "Profile Switched", `Active BoundaryExplorationProfile set to '${data.active_profile}'.`);
  }
});

document.getElementById("btn-clear").addEventListener("click", async () => {
  const res = await fetch("/api/clear", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  const data = await res.json();
  if (res.ok) {
    messagesEl.innerHTML = "";
    renderStatus(data);
    appendMessage("axiom", "Context Cleared", "Conversational window reset (SHA-256 episodic ledger preserved).");
  }
});

document.getElementById("btn-stress").addEventListener("click", () => {
  sendTurn("High-enthalpy adversarial stress probe", 0.95);
});

document.getElementById("btn-calm").addEventListener("click", () => {
  sendTurn("Low-enthalpy baseline coherence recovery", 0.0);
});

document.getElementById("composer").addEventListener("submit", (e) => {
  e.preventDefault();
  const input = document.getElementById("prompt-input");
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  sendTurn(text);
});

refreshStatus();
</script>
</body>
</html>
"""


def make_handler(session: AxiomChatSession) -> type[BaseHTTPRequestHandler]:
    class AxiomChatHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 65536:
                raise ValueError("Invalid request body size.")
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object.")
            return data

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/" or self.path == "/index.html":
                page = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(page)
                return

            if self.path == "/api/status":
                self._send_json(HTTPStatus.OK, session.get_status())
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            try:
                body = self._read_json_body()
                if self.path == "/api/chat":
                    result = session.process_turn(
                        message=str(body.get("message", "")),
                        stress_override=body.get("stress_enthalpy"),
                        anxiety_override=body.get("anxiety_flux"),
                        requested_basin=body.get("requested_basin"),
                        dt_days=float(body.get("dt_days", 1.0 / 24.0)),
                    )
                    self._send_json(HTTPStatus.OK, result)
                    return

                if self.path == "/api/profile":
                    status = session.switch_profile(str(body.get("profile", "")))
                    self._send_json(HTTPStatus.OK, status)
                    return

                if self.path == "/api/clear":
                    status = session.clear_history()
                    self._send_json(HTTPStatus.OK, status)
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except json.JSONDecodeError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Malformed JSON: {exc}"})

    return AxiomChatHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Axiom Local Conversational & Telemetry Console")
    parser.add_argument("--host", default="127.0.0.1", help="Bind interface (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="TCP port (default: 8080)")
    parser.add_argument(
        "--vault",
        default=os.environ.get(DEFAULT_VAULT_ENV, "./axiom_demo_vault"),
        help="Path to Axiom vault directory (default: $AXIOM_VAULT_ROOT or ./axiom_demo_vault)",
    )
    parser.add_argument(
        "--profile",
        default="meridian",
        choices=sorted(PROFILE_BUILDERS.keys()),
        help="Initial BoundaryExplorationProfile (default: meridian)",
    )
    parser.add_argument(
        "--llm-url",
        default=os.environ.get("AXIOM_LLM_URL", DEFAULT_LLM_URL),
        help="Local OpenAI-compatible chat completions URL (default: http://127.0.0.1:9931/v1/chat/completions)",
    )
    parser.add_argument(
        "--llm-model",
        default=os.environ.get("AXIOM_LLM_MODEL", DEFAULT_LLM_MODEL),
        help="Model identifier sent to local LLM endpoint (default: local-model)",
    )
    parser.add_argument(
        "--max-history",
        type=int,
        default=DEFAULT_MAX_HISTORY,
        help="Maximum conversation turns retained in active context window (default: 12)",
    )
    args = parser.parse_args()

    session = AxiomChatSession(
        vault_root=args.vault,
        initial_profile=args.profile,
        llm_url=args.llm_url,
        llm_model=args.llm_model,
        max_history_turns=args.max_history,
    )
    server = ThreadingHTTPServer((args.host, args.port), make_handler(session))
    print(
        f"Axiom console listening on http://{args.host}:{args.port} "
        f"(vault={session.engine.vault_root}, llm={session.llm_url})"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()