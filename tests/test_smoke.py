"""Smoke and isolation tests for Axiom v0.1.0 release package."""

import importlib
import pathlib
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestAxiomReleaseSmoke(unittest.TestCase):
    def test_core_modules_importable(self):
        for mod_name in (
            "ego_gate",
            "monad_tradition",
            "synaptic_engine",
            "peer_conductance_bridge",
            "bridge_broker",
            "axiom_chat",
        ):
            with self.subTest(module=mod_name):
                mod = importlib.import_module(mod_name)
                self.assertIsNotNone(mod)

    def test_chat_session_smoke(self):
        from axiom_chat import AxiomChatSession

        with tempfile.TemporaryDirectory(prefix="axiom_chat_smoke_") as tmpdir:
            session = AxiomChatSession(vault_root=tmpdir, llm_url="")
            turn = session.process_turn(message="Baseline sovereignty check", stress_override=0.0)
            self.assertTrue(turn["episode"]["pre_gate"]["gate_open"])
            self.assertTrue(turn["status"]["ledger"]["valid"])

    def test_seccomp_source_present(self):
        seccomp_c = REPO_ROOT / "generate_seccomp.c"
        self.assertTrue(seccomp_c.is_file(), "Missing generate_seccomp.c")
        self.assertNotIn("\r\n", seccomp_c.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()