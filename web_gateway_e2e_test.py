"""End-to-end Harness routing tests with loopback peers, not model sessions."""
import json
from contextlib import ExitStack
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from colab_panel import Runtime
from web_gateway import make_server
from web_gateway_config import configure


class TestConfiguredGateway(unittest.TestCase):
    def test_two_provider_rotation_verifier_rounds_and_no_resend(self):
        seen = []
        secret = "fixture-" + "x" * 32
        peer_tokens = {"GPT": "peer-gpt-fixture", "Gemini": "peer-gemini-fixture"}

        class Peer(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                provider = {"/gpt": "GPT", "/gemini": "Gemini"}.get(self.path)
                if provider != req["provider"] or self.headers.get("Authorization") != (
                    "Bearer " + peer_tokens.get(provider, "")
                ):
                    self.send_error(403)
                    return
                seen.append(req)
                role = req["role"]
                broken = "FAIL RESPONSE ID" in req["prompt"]
                result = (f"FIXTURE {provider} work" if role == "work" else
                          {"pass": True, "checks": {c["id"]: True for c in req["criteria"]},
                           "findings": "FIXTURE review"})
                payload = json.dumps({"requestId": "wrong" if broken else req["requestId"],
                                      "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        peer = ThreadingHTTPServer(("127.0.0.1", 0), Peer)
        gateway = make_server(0, {p: f"http://127.0.0.1:{peer.server_port}/{p.lower()}"
                                  for p in peer_tokens}, secret, peer_tokens)
        for server in (peer, gateway):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with ExitStack() as cleanup:
                root = pathlib.Path(cleanup.enter_context(tempfile.TemporaryDirectory()))
                verifier = root / "verify_fixture.py"
                verifier.write_text(
                    'import os, pathlib\n'
                    'assert "HARNESS_WEB_GATEWAY_TOKEN" not in os.environ\n'
                    'assert "HARNESS_FAKE_SECRET" not in os.environ\n'
                    'p=pathlib.Path("verification-count")\n'
                    'n=int(p.read_text())+1 if p.exists() else 1\n'
                    'p.write_text(str(n))\n'
                    'print("FIXTURE independent verification step",n)\n'
                    'raise SystemExit(3 if n==1 else 0)\n',
                    encoding="utf-8")
                config = configure(f"http://127.0.0.1:{gateway.server_port}/v1/harness/run",
                                   root, [sys.executable, str(verifier)], root / "config.json")
                with patch.dict(os.environ, {"HARNESS_WEB_GATEWAY_TOKEN": secret,
                                             "HARNESS_FAKE_SECRET": "should-not-propagate"}):
                    rt = Runtime(data_dir=root / "state", config=config)
                cleanup.callback(rt.close)
                c = rt.client

                def create(goal, worker, reviewer):
                    return c.request("/new", {"goal": goal, "criteria": ["fixed condition"],
                                              "worker": worker, "reviewer": reviewer,
                                              "maxRounds": 3, "demo": False})

                def finish(job):
                    end = time.monotonic() + 15
                    while time.monotonic() < end:
                        state = next(j for j in c.request("/jobs") if j["id"] == job["id"])
                        if state["status"] in ("done", "blocked"):
                            return state
                        time.sleep(.1)
                    self.fail(f"job did not finish: {job['id']}")

                self.assertEqual(c.request("/health")["providers"], {"GPT": True, "Gemini": True})
                first = create("route A", "GPT", "Gemini")
                state = finish(first)
                self.assertEqual((state["status"], state["round"]), ("done", 2), state)
                self.assertEqual([h["phase"] for h in state["history"]],
                                 ["work", "verify", "review"] * 2)
                self.assertFalse(state["history"][1]["result"]["passed"])
                self.assertTrue(state["history"][4]["result"]["passed"])
                self.assertIn("verification step 2", state["verification"]["evidence"])
                second = create("route B", "Gemini", "GPT")
                state = finish(second)
                self.assertEqual((state["status"], state["round"]), ("done", 1), state)

                self.assertEqual([(r["provider"], r["role"], r["round"]) for r in seen],
                                 [("GPT", "work", 1), ("Gemini", "review", 1),
                                  ("GPT", "work", 2), ("Gemini", "review", 2),
                                  ("Gemini", "work", 1), ("GPT", "review", 1)])
                self.assertEqual([r["sessionId"] for r in seen],
                                 [first["id"] + suffix for suffix in (":work", ":review") * 2]
                                 + [second["id"] + suffix for suffix in (":work", ":review")])
                self.assertEqual(len({r["requestId"] for r in seen}), 6)

                bad = create("FAIL RESPONSE ID", "GPT", "Gemini")
                state = finish(bad)
                self.assertEqual(state["status"], "blocked", state)
                self.assertTrue(state["resumeNeedsAck"])
                self.assertEqual(state["history"], [])
                self.assertEqual(len(seen), 7)
                time.sleep(1.2)  # cross at least one scheduler cycle
                self.assertEqual(len(seen), 7)
                self.assertEqual((root / "verification-count").read_text(), "3")
        finally:
            for server in (gateway, peer):
                server.shutdown()
                server.server_close()


if __name__ == "__main__":
    unittest.main()
