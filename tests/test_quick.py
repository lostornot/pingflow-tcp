import http.server
import os
import runpy
import socketserver
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUICK = str(ROOT / "pingflow-quick")


class KeepAliveHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_HEAD(self):
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

    def log_message(self, format, *args):
        pass


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class QuickModeTests(unittest.TestCase):
    def setUp(self):
        self.mod = runpy.run_path(QUICK, run_name="pingflow_quick_test")

    def test_ip_masking_and_ssh_helpers(self):
        self.assertEqual(self.mod["mask_ip"]("203.0.113.42"), "203.0.*.*")
        self.assertEqual(self.mod["mask_ip"]("2001:db8::10"), "2001:db8:*:*:*:*:*:*")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("root@vps.example.com"), "vps.example.com")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("ubuntu@[2001:db8::1]"), "2001:db8::1")
        remote = self.mod["build_ssh_remote_command"]("https://pf.example.test", 39001, True)
        self.assertIn("--full", remote)
        self.assertIn("https://pf.example.test/i", remote)

    def test_keepalive_probe_against_local_http_server(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), KeepAliveHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            item = self.mod["probe_keepalive_target"](
                label="Local",
                host="127.0.0.1",
                port=port,
                path="/ping",
                use_tls=False,
                family="IPv4",
                ip="127.0.0.1",
                duration=0.4,
                timeout=2.0,
            )
        finally:
            server.shutdown()
            server.server_close()

        self.assertEqual(item["target"], "Local · 127.0.*.*")
        self.assertEqual(item["family"], "IPv4")
        self.assertGreater(item["completed"], 0)
        self.assertIsNotNone(item["median"])
        self.assertIsNotNone(item["p99"])
        self.assertIsNotNone(item["connect"])
        self.assertEqual(item["reconnects"], 0)
        self.assertGreater(len(item["samples"]), 0)
        prev = 0.0
        for sample in item["samples"]:
            self.assertGreaterEqual(sample["ended_s"], prev)
            prev = sample["ended_s"]


if __name__ == "__main__":
    unittest.main()
