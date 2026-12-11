import hashlib
import http.server
import os
import re
import runpy
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PINGFLOW = str(ROOT / "pingflow")
QUICK = str(ROOT / "pingflow-quick")
LAUNCHER = ROOT / "i"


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
        self.main_mod = runpy.run_path(PINGFLOW, run_name="pingflow_main_test")

    def test_ip_masking_and_ssh_helpers(self):
        self.assertEqual(self.mod["mask_ip"]("203.0.113.42"), "203.0.*.*")
        self.assertEqual(self.mod["mask_ip"]("2001:db8::10"), "2001:db8:*:*:*:*:*:*")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("root@vps.example.com"), "vps.example.com")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("ubuntu@[2001:db8::1]"), "2001:db8::1")
        remote = self.mod["build_ssh_remote_command"]("https://pf.example.test", 39001, True)
        self.assertIn("--full", remote)
        self.assertIn("https://pf.example.test/i", remote)

    def test_read_tcp_info_matches_main_pingflow_offsets(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        accepted = []

        def accept_one():
            conn, _ = listener.accept()
            accepted.append(conn)
            conn.recv(64)

        t = threading.Thread(target=accept_one, daemon=True)
        t.start()
        client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
        try:
            client.sendall(b"pingflow-tcp-info-check")
            t.join(timeout=2.0)
            quick_info = self.mod["read_tcp_info"](client)
            main_info = self.main_mod["read_tcp_info"](client)
            self.assertEqual(quick_info.retransmissions, main_info.retransmissions)
            self.assertEqual(quick_info.segments_sent, main_info.segments_sent)
            self.assertEqual(quick_info.cwnd_bytes, main_info.cwnd_bytes)
            if quick_info.srtt_us is not None:
                self.assertIsNotNone(main_info.srtt_us)
        finally:
            client.close()
            for conn in accepted:
                conn.close()
            listener.close()

    def test_launcher_verifies_pingflow_quick_sha256(self):
        pf_sha = hashlib.sha256((ROOT / "pingflow").read_bytes()).hexdigest()
        quick_sha = hashlib.sha256((ROOT / "pingflow-quick").read_bytes()).hexdigest()
        launcher_text = LAUNCHER.read_text(encoding="utf-8")
        self.assertIn('EXPECTED_QUICK_SHA256="{}"'.format(quick_sha), launcher_text)
        self.assertNotIn("raw.githubusercontent.com", launcher_text)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cdn_dir = tmp_path / "cdn"
            cdn_dir.mkdir()
            shutil.copy2(ROOT / "pingflow", cdn_dir / "pingflow")
            shutil.copy2(ROOT / "pingflow-quick", cdn_dir / "pingflow-quick")

            patched_launcher = re.sub(
                r'^EXPECTED_SHA256="[a-f0-9]{64}"$',
                'EXPECTED_SHA256="{}"'.format(pf_sha),
                launcher_text,
                count=1,
                flags=re.MULTILINE,
            )
            script = tmp_path / "i"
            script.write_text(patched_launcher, encoding="utf-8")

            env = dict(os.environ, PINGFLOW_CDN_BASE="file://{}".format(cdn_dir))
            ok = subprocess.run(
                ["sh", str(script), "--probe", "--help"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            self.assertIn("pingflow-quick --probe", ok.stdout)

            # Tamper with pingflow-quick and ensure launcher rejects it
            (cdn_dir / "pingflow-quick").write_text("#!/usr/bin/env python3\nprint('tampered')\n", encoding="utf-8")
            bad = subprocess.run(
                ["sh", str(script), "--probe", "--help"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("checksum verification failed", bad.stderr)

    def test_has_active_tcp_connections_detects_live_client(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]
        accepted = []

        def accept_one():
            conn, _ = listener.accept()
            accepted.append(conn)

        try:
            idle_state = self.mod["has_active_tcp_connections"]([port])
            if idle_state is None:
                self.skipTest("socket state inspection unavailable on this platform")
            self.assertFalse(idle_state)

            t = threading.Thread(target=accept_one, daemon=True)
            t.start()
            client = socket.create_connection(("127.0.0.1", port), timeout=2.0)
            t.join(timeout=2.0)
            try:
                self.assertTrue(self.mod["has_active_tcp_connections"]([port]))
            finally:
                client.close()
                for conn in accepted:
                    conn.close()
            self.assertFalse(self.mod["has_active_tcp_connections"]([port]))
        finally:
            listener.close()

    def test_split_ssh_args_preserves_client_flags(self):
        ssh_spec, ssh_port, target_host, port, passthrough = self.mod["split_ssh_args"](
            ["--ssh", "root@vps.example.com", "--ssh-port", "2222", "--no-upload", "-t", "5", "-4", "--full", "-p", "40001"]
        )
        self.assertEqual(ssh_spec, "root@vps.example.com")
        self.assertEqual(ssh_port, 2222)
        self.assertIsNone(target_host)
        self.assertEqual(port, 40001)
        self.assertEqual(passthrough, ["--no-upload", "-t", "5", "-4", "--full", "-p", "40001"])

    def test_decide_probe_upload_respects_privacy_contract(self):
        decide = self.mod["decide_probe_upload"]
        self.assertFalse(decide(no_upload=False, yes=False, is_tty=False))
        self.assertTrue(decide(no_upload=False, yes=True, is_tty=False))
        self.assertFalse(decide(no_upload=True, yes=True, is_tty=True))
        self.assertFalse(decide(no_upload=False, yes=False, is_tty=True, prompt_fn=lambda _: "n"))
        self.assertTrue(decide(no_upload=False, yes=False, is_tty=True, prompt_fn=lambda _: ""))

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

        self.assertEqual(item["measurement_type"], "http_keepalive")
        self.assertEqual(item["target"], "HTTP Keep-Alive Local · 127.0.*.*")
        self.assertEqual(item["family"], "IPv4")
        self.assertGreater(item["completed"], 0)
        self.assertIsNotNone(item["median"])
        self.assertIsNotNone(item["p99"])
        self.assertIsNotNone(item["connect"])
        self.assertEqual(item["reconnects"], 0)
        self.assertGreater(len(item["samples"]), 0)
        # Ensure timestamps are monotonically non-decreasing for publicReport validation
        prev = 0.0
        for sample in item["samples"]:
            self.assertGreaterEqual(sample["ended_s"], prev)
            prev = sample["ended_s"]


if __name__ == "__main__":
    unittest.main()
