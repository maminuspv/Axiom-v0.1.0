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
Axiom Meridian / Horizon — UNIX Domain Socket Bridge Broker (bridge_broker.py)

Air-gapped IPC relay daemon connecting isolated Bubblewrap (bwrap) Axiom nodes:
  - Listens on a local AF_UNIX stream socket (default: /run/axiom-bridge/bridge.sock)
  - Authenticates node telemetry via HMAC-SHA256 (AXIOM_BRIDGE_SECRET)
  - Atomically writes verified PeerEnvelope JSON files into peer bridge_inbox directories
  - Prevents sandboxed nodes from directly mounting or traversing peer LUKS2 vaults

Pure Python standard library implementation.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import socketserver
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

from peer_conductance_bridge import (
    DEFAULT_SECRET_ENV,
    PeerEnvelope,
    sign_envelope,
    verify_envelope_signature,
)

DEFAULT_SOCKET_PATH: str = "/run/axiom-bridge/bridge.sock"
MAX_FRAME_BYTES: int = 65536


class BridgeRelayState:
    """Thread-safe registry of peer inbox targets and relay telemetry."""

    def __init__(
        self,
        peer_inboxes: Dict[str, Path],
        hmac_secret: Optional[bytes] = None,
    ) -> None:
        self.peer_inboxes: Dict[str, Path] = {k: Path(v) for k, v in peer_inboxes.items()}
        self.hmac_secret: Optional[bytes] = hmac_secret
        self.lock = threading.Lock()
        self.last_seen: Dict[str, float] = {}
        self.relay_count: int = 0

    def relay_envelope(self, raw_envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Verify HMAC signature and fan out atomic envelope file to all other peers."""
        if self.hmac_secret is not None and not verify_envelope_signature(raw_envelope, self.hmac_secret):
            return {"ok": False, "error": "INVALID_HMAC_SIGNATURE"}

        envelope = PeerEnvelope.from_dict(raw_envelope)
        if not envelope.source_node:
            return {"ok": False, "error": "MISSING_SOURCE_NODE"}

        serialized = json.dumps(raw_envelope, indent=2, sort_keys=True) + "\n"
        delivered_to: list[str] = []

        with self.lock:
            self.last_seen[envelope.source_node] = time.time()
            for node_id, inbox_dir in self.peer_inboxes.items():
                if node_id == envelope.source_node:
                    continue
                inbox_dir.mkdir(parents=True, exist_ok=True)
                target = inbox_dir / f"{envelope.source_node}.json"
                tmp_target = inbox_dir / f".{envelope.source_node}.{os.getpid()}.tmp"
                tmp_target.write_text(serialized, encoding="utf-8")
                os.replace(tmp_target, target)
                delivered_to.append(node_id)
            self.relay_count += 1

        return {
            "ok": True,
            "source_node": envelope.source_node,
            "delivered_to": delivered_to,
            "relay_count": self.relay_count,
        }

    def status(self) -> Dict[str, Any]:
        with self.lock:
            return {
                "ok": True,
                "registered_nodes": sorted(self.peer_inboxes.keys()),
                "last_seen": dict(self.last_seen),
                "relay_count": self.relay_count,
            }


class ThreadingUnixBridgeServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """Multi-threaded UNIX domain socket server for concurrent node telemetry."""

    daemon_threads = True

    def __init__(self, socket_path: Path, handler_cls: type, relay_state: BridgeRelayState) -> None:
        self.socket_path = Path(socket_path)
        self.relay_state = relay_state
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            self.socket_path.unlink()
        super().__init__(str(self.socket_path), handler_cls)
        os.chmod(self.socket_path, 0o660)


class BridgeRequestHandler(socketserver.StreamRequestHandler):
    """Line-delimited JSON protocol handler for PUBLISH and STATUS commands."""

    def handle(self) -> None:
        raw_line = self.rfile.readline(MAX_FRAME_BYTES)
        if not raw_line:
            return
        try:
            request = json.loads(raw_line.decode("utf-8"))
            cmd = str(request.get("cmd", "PUBLISH")).upper()
            server: ThreadingUnixBridgeServer = self.server  # type: ignore[assignment]

            if cmd == "STATUS":
                response = server.relay_state.status()
            elif cmd == "PUBLISH":
                envelope = request.get("envelope", {})
                if not isinstance(envelope, dict):
                    response = {"ok": False, "error": "INVALID_ENVELOPE_PAYLOAD"}
                else:
                    response = server.relay_state.relay_envelope(envelope)
            else:
                response = {"ok": False, "error": f"UNKNOWN_CMD:{cmd}"}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            response = {"ok": False, "error": f"MALFORMED_JSON:{exc}"}

        out = (json.dumps(response, separators=(",", ":")) + "\n").encode("utf-8")
        self.wfile.write(out)
        self.wfile.flush()


def publish_node_state(
    envelope: PeerEnvelope,
    socket_path: Path | str = DEFAULT_SOCKET_PATH,
    hmac_secret: Optional[bytes] = None,
    timeout_sec: float = 2.0,
) -> Dict[str, Any]:
    """Client helper for sandboxed Axiom nodes to publish signed telemetry over AF_UNIX."""
    secret = hmac_secret
    if secret is None:
        env_secret = os.environ.get(DEFAULT_SECRET_ENV, "")
        if env_secret:
            secret = env_secret.encode("utf-8")

    payload_dict = envelope.to_dict(secret=secret)
    if secret is not None and not payload_dict.get("hmac_sig"):
        payload_dict["hmac_sig"] = sign_envelope(payload_dict, secret)

    frame = (json.dumps({"cmd": "PUBLISH", "envelope": payload_dict}, separators=(",", ":")) + "\n").encode("utf-8")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(timeout_sec)
        client.connect(str(socket_path))
        client.sendall(frame)
        reply = client.makefile("rb").readline(MAX_FRAME_BYTES)
    return json.loads(reply.decode("utf-8")) if reply else {"ok": False, "error": "EMPTY_REPLY"}


def parse_peer_mappings(specs: list[str]) -> Dict[str, Path]:
    """Parse CLI arguments of the form 'node_id=/path/to/vault/bridge_inbox'."""
    mapping: Dict[str, Path] = {}
    for item in specs:
        if "=" not in item:
            raise ValueError(f"Expected NODE_ID=/path/to/bridge_inbox, got: {item}")
        node_id, path_str = item.split("=", 1)
        mapping[node_id.strip()] = Path(path_str.strip()).resolve()
    return mapping


def _run_self_test() -> None:
    """Spin up an ephemeral AF_UNIX bridge broker and verify signed Meridian -> Horizon relay."""
    import tempfile

    secret = b"axiom-broker-selftest-key"
    with tempfile.TemporaryDirectory(prefix="axiom_broker_test_") as tmpdir:
        base = Path(tmpdir)
        sock_path = base / "bridge.sock"
        meridian_inbox = base / "meridian" / "bridge_inbox"
        horizon_inbox = base / "horizon" / "bridge_inbox"

        state = BridgeRelayState(
            peer_inboxes={
                "axiom-meridian": meridian_inbox,
                "axiom-horizon": horizon_inbox,
            },
            hmac_secret=secret,
        )
        server = ThreadingUnixBridgeServer(sock_path, BridgeRequestHandler, state)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            env = PeerEnvelope(
                source_node="axiom-meridian",
                designation="Meridian",
                timestamp=time.time(),
                conductance=0.8850,
                gate_state="OPEN_SOVEREIGN",
                cortisol_latched=False,
                active_basin="thermodynamic_reasoning",
                head_hash="a" * 64,
            )
            ack = publish_node_state(env, socket_path=sock_path, hmac_secret=secret)
            delivered_file = horizon_inbox / "axiom-meridian.json"
            print(f"Broker ACK:       {ack}")
            print(f"Delivered exists: {delivered_file.exists()}")
        finally:
            server.shutdown()
            server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Axiom AF_UNIX Peer Bridge Broker")
    parser.add_argument(
        "--socket",
        default=os.environ.get("AXIOM_BRIDGE_SOCKET", DEFAULT_SOCKET_PATH),
        help="Path to AF_UNIX socket (default: /run/axiom-bridge/bridge.sock)",
    )
    parser.add_argument(
        "--peer",
        action="append",
        default=[],
        help="Peer inbox mapping as NODE_ID=/path/to/vault/bridge_inbox (repeatable)",
    )
    parser.add_argument("--self-test", action="store_true", help="Run ephemeral AF_UNIX smoke test")
    args = parser.parse_args()

    if args.self_test:
        _run_self_test()
        return

    secret_env = os.environ.get(DEFAULT_SECRET_ENV, "")
    secret = secret_env.encode("utf-8") if secret_env else None
    peers = parse_peer_mappings(args.peer)
    state = BridgeRelayState(peer_inboxes=peers, hmac_secret=secret)
    server = ThreadingUnixBridgeServer(Path(args.socket), BridgeRequestHandler, state)

    def _shutdown_handler(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown_handler)
    signal.signal(signal.SIGINT, _shutdown_handler)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        if server.socket_path.exists():
            server.socket_path.unlink()


if __name__ == "__main__":
    main()