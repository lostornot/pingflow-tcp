import hashlib
import contextlib
import io
import http.server
import json
import os
import runpy
import shutil
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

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


def reserve_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port_released(port: int, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            time.sleep(0.05)
        finally:
            s.close()
    return False


def make_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


FAKE_SSH_SHIM = """#!{python}
import json, os, subprocess, sys
log_file = os.environ.get("FAKE_SSH_LOG")
if log_file:
    with open(log_file, "w", encoding="utf-8") as f:
        json.dump(sys.argv[1:], f)
# Last argument is the remote shell command
remote_cmd = sys.argv[-1]
os.execv("/bin/sh", ["/bin/sh", "-c", remote_cmd])
"""

FAKE_IPERF3_SHIM = """#!{python}
import json, os, signal, socket, sys, time
args = sys.argv[1:]
port = 5201
for i, tok in enumerate(args):
    if tok in ("-p", "--port") and i + 1 < len(args):
        port = int(args[i + 1])

if "-s" in args:
    log_file = os.environ.get("FAKE_IPERF3_SERVER_LOG")
    if log_file:
        with open(log_file, "w", encoding="utf-8") as f:
            json.dump({{"args": args, "port": port}}, f)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(5)
    srv.settimeout(0.2)
    stop = False
    def handle_sig(signum, frame):
        global stop
        stop = True
    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)
    signal.signal(signal.SIGHUP, handle_sig)
    try:
        while not stop:
            try:
                conn, _ = srv.accept()
                conn.close()
            except socket.timeout:
                continue
    finally:
        srv.close()
    sys.exit(0)

# Client mode: connect to the server port to prove custom --iperf-port matched
host = "127.0.0.1"
for i, tok in enumerate(args):
    if tok == "-c" and i + 1 < len(args):
        host = args[i + 1]
with socket.create_connection((host, port), timeout=2.0):
    pass
is_udp = "-u" in args
if is_udp:
    payload = {{
        "end": {{
            "sum_received": {{
                "bits_per_second": 50000000.0,
                "lost_percent": 0.1,
                "jitter_ms": 0.4,
                "packets": 1000,
                "lost_packets": 1,
            }},
            "sum": {{
                "bits_per_second": 50000000.0,
                "lost_percent": 0.1,
                "jitter_ms": 0.4,
                "packets": 1000,
                "lost_packets": 1,
            }},
        }}
    }}
else:
    payload = {{
        "end": {{
            "sum_sent": {{"bits_per_second": 120000000.0, "retransmits": 0}},
            "sum_received": {{"bits_per_second": 115000000.0}},
        }}
    }}
print(json.dumps(payload))
"""


class QuickModeTests(unittest.TestCase):
    def setUp(self):
        self.mod = runpy.run_path(QUICK, run_name="pingflow_quick_test")
        self.main_mod = runpy.run_path(PINGFLOW, run_name="pingflow_main_test")

    def test_domestic_node_inventory_filters_and_keeps_fixed_addresses(self):
        raw = ("type\tfamily\tprovince\tisp\thost\tip\tport\n"
               "cdn\t4\t北京\t联通\talias.example\t110.249.198.59\t80\n"
               "cdn\t4\t北京\t移动\talias.example\t127.0.0.1\t80\n"
               "cdn\t6\t北京\t联通\talias.example\t2408:871a:4800:40f::b00:99\t80\n"
               "cdn\t4\t上海\t电信\talias.example\t219.148.62.1\t80\n"
               "cdn\t4\t北京\t联通\talias.example\t1.1.1.1\t80\n")
        parse = self.mod["parse_domestic_nodes"]
        self.assertEqual(parse(raw, ["北京"], "both"), [
            ("北京", "联通", "IPv4", "110.249.198.59", 80),
            ("北京", "联通", "IPv6", "2408:871a:4800:40f::b00:99", 80),
        ])
        self.assertEqual(len(parse(raw, ["北京"], "ipv4")), 1)
        self.assertEqual(self.mod["selected_regions"]("bj,上海,bj"), ("北京", "上海"))
        self.assertEqual(len(self.mod["selected_regions"]("all")), 31)
        with self.assertRaises(ValueError):
            self.mod["selected_regions"]("invalid")

    def test_domestic_probe_measures_connect_without_http(self):
        import socket
        import time
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(4)
            port = listener.getsockname()[1]
            report = self.mod["probe_domestic_target"](
                ("北京", "电信", "IPv4", "127.0.0.1", port), 2, 1, time.perf_counter())
        self.assertEqual(report["measurement_type"], "tcp_connect")
        self.assertEqual(report["completed"], 2)
        self.assertEqual(report["attempted"], 2)
        self.assertIsNone(report["tcp"])
        self.assertNotIn("127.0.0.1", str(report))
        self.assertIsNotNone(report["median"])
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            failure = self.mod["probe_domestic_target"](
                ("北京", "移动", "IPv4", "127.0.0.1", closed.getsockname()[1]), 1, 1, time.perf_counter())
        self.assertEqual(failure["completed"], 0)
        self.assertIsNone(failure["median"])

    def test_ip_masking_and_ssh_helpers(self):
        self.assertEqual(self.mod["mask_ip"]("203.0.113.42"), "203.0.*.*")
        self.assertEqual(self.mod["mask_ip"]("2001:db8::10"), "2001:db8:*:*:*:*:*:*")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("root@vps.example.com"), "vps.example.com")
        self.assertEqual(self.mod["extract_host_from_ssh_spec"]("ubuntu@[2001:db8::1]"), "2001:db8::1")
        remote = self.mod["build_ssh_remote_command"]("https://pf.example.test", 39001, True, iperf_port=15201)
        self.assertIn("--full", remote)
        self.assertIn("--iperf-port 15201", remote)
        self.assertIn("https://pf.example.test/i", remote)
        remote_speed = self.mod["build_ssh_remote_command"](
            "https://pf.example.test", 40001, False, iperf_port=15202, speed_mode=True
        )
        self.assertIn("-p 40001", remote_speed)
        self.assertIn("--speed", remote_speed)
        self.assertIn("--iperf-port 15202", remote_speed)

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

    def test_launcher_verifies_pingflow_quick_sha256_and_handles_missing_quick_safely(self):
        pf_sha = hashlib.sha256((ROOT / "pingflow").read_bytes()).hexdigest()
        quick_sha = hashlib.sha256((ROOT / "pingflow-quick").read_bytes()).hexdigest()
        launcher_text = LAUNCHER.read_text(encoding="utf-8")
        self.assertIn('EXPECTED_SHA256="{}"'.format(pf_sha), launcher_text)
        self.assertIn('EXPECTED_QUICK_SHA256="{}"'.format(quick_sha), launcher_text)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cdn_dir = tmp_path / "cdn"
            cdn_dir.mkdir()
            shutil.copy2(ROOT / "pingflow", cdn_dir / "pingflow")
            shutil.copy2(ROOT / "pingflow-quick", cdn_dir / "pingflow-quick")

            script = LAUNCHER

            env = dict(os.environ, PINGFLOW_DOWNLOAD_BASE=cdn_dir.as_uri())
            ok = subprocess.run(
                ["sh", str(script), "--probe", "--help"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            self.assertIn("pingflow-quick --probe", ok.stdout)

            ssh = subprocess.run(["sh", str(script), "--ssh="], env=env,
                                 capture_output=True, text=True, timeout=10)
            self.assertIn("--ssh 需要指定 USER@HOST", ssh.stderr)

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

            # Simulate a missing quick file at the pinned distribution source.
            # -s must safely fall back to verified pingflow, while --probe must error cleanly.
            (cdn_dir / "pingflow-quick").unlink()
            srv_fallback = subprocess.run(
                ["sh", str(script), "-s", "--help"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(srv_fallback.returncode, 0, msg=srv_fallback.stderr)
            probe_missing = subprocess.run(
                ["sh", str(script), "--probe", "--help"],
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(probe_missing.returncode, 0)
            self.assertIn("failed to download pingflow-quick", probe_missing.stderr)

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

    def test_split_ssh_args_preserves_client_flags_and_iperf_port(self):
        ssh_spec, ssh_port, target_host, port, iperf_port, passthrough = self.mod["split_ssh_args"](
            [
                "--ssh", "root@vps.example.com",
                "--ssh-port", "2222",
                "--no-upload", "-t", "5", "-4", "--full",
                "-p", "40001", "--iperf-port", "15201",
            ]
        )
        self.assertEqual(ssh_spec, "root@vps.example.com")
        self.assertEqual(ssh_port, 2222)
        self.assertIsNone(target_host)
        self.assertEqual(port, 40001)
        self.assertEqual(iperf_port, 15201)
        self.assertEqual(
            passthrough,
            ["--no-upload", "-t", "5", "-4", "--full", "-p", "40001", "--iperf-port", "15201"],
        )

    def _run_ssh_integration(self, extra_args, include_fake_iperf=False):
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            ssh_log = Path(tmp) / "ssh_args.json"
            iperf_log = Path(tmp) / "iperf_server.json"

            make_executable(bin_dir / "ssh", FAKE_SSH_SHIM.format(python=sys.executable))
            make_executable(
                bin_dir / "pingflow",
                "#!/bin/sh\nexec {} {} \"$@\"\n".format(sys.executable, PINGFLOW),
            )
            if include_fake_iperf:
                make_executable(bin_dir / "iperf3", FAKE_IPERF3_SHIM.format(python=sys.executable))

            env = dict(
                os.environ,
                PATH="{}:{}".format(bin_dir, os.environ.get("PATH", "")),
                PINGFLOW_BIN=PINGFLOW,
                FAKE_SSH_LOG=str(ssh_log),
                FAKE_IPERF3_SERVER_LOG=str(iperf_log),
            )
            res = subprocess.run(
                [sys.executable, QUICK] + extra_args,
                env=env,
                capture_output=True,
                text=True,
                cwd=tmp,
                timeout=30,
            )
            logged_ssh = json.loads(ssh_log.read_text(encoding="utf-8")) if ssh_log.exists() else None
            logged_iperf = json.loads(iperf_log.read_text(encoding="utf-8")) if iperf_log.exists() else None
            return res, logged_ssh, logged_iperf

    def test_ssh_mode_end_to_end_latency_and_cleanup(self):
        port = reserve_free_port()
        res, logged_ssh, _ = self._run_ssh_integration(
            ["--ssh", "root@127.0.0.1", "--ssh-port", "2222", "-p", str(port), "-t", "0.4", "--no-upload", "-4"]
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
        self.assertIsNotNone(logged_ssh)
        self.assertIn("-p", logged_ssh)
        self.assertIn("2222", logged_ssh)
        self.assertIn("-p {}".format(port), logged_ssh[-1])
        self.assertTrue(wait_port_released(port), "remote pingflow -s port was not released after SSH run")

    def test_ssh_mode_end_to_end_full_custom_iperf_port_and_cleanup(self):
        port = reserve_free_port()
        iperf_port = reserve_free_port()
        res, logged_ssh, logged_iperf = self._run_ssh_integration(
            [
                "--ssh", "root@127.0.0.1",
                "-p", str(port),
                "--full",
                "--iperf-port", str(iperf_port),
                "-t", "0.4",
                "--speed-time", "1",
                "--no-upload",
                "-4",
            ],
            include_fake_iperf=True,
        )
        self.assertEqual(res.returncode, 0, msg=res.stdout + "\n" + res.stderr)
        self.assertIsNotNone(logged_ssh)
        self.assertIn("--full", logged_ssh[-1])
        self.assertIn("--iperf-port {}".format(iperf_port), logged_ssh[-1])
        self.assertIsNotNone(logged_iperf)
        self.assertEqual(logged_iperf["port"], iperf_port)
        self.assertTrue(wait_port_released(port), "remote pingflow -s port was not released")
        self.assertTrue(wait_port_released(iperf_port), "remote iperf3 port was not released")

    def test_ssh_mode_cleans_up_remote_on_client_error(self):
        port = reserve_free_port()
        res, _, _ = self._run_ssh_integration(
            ["--ssh", "root@127.0.0.1", "-p", str(port), "--count", "0", "--no-upload", "-4"]
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertTrue(wait_port_released(port), "remote pingflow -s leaked after client error")

    def test_ssh_interrupt_before_connection_cleans_up(self):
        run_ssh = self.mod["run_ssh_mode"]
        remote, cleanup = Mock(), Mock()
        remote.poll.return_value = None
        with patch.dict(run_ssh.__globals__, {"terminate_remote_process": cleanup}):
            with patch("subprocess.Popen", return_value=remote) as spawn, \
                    patch("socket.create_connection", side_effect=KeyboardInterrupt), \
                    patch("subprocess.call") as run_client:
                self.assertEqual(run_ssh(["--ssh", "root@127.0.0.1"]), 130)
        self.assertTrue(spawn.call_args.kwargs["start_new_session"])
        self.assertEqual(spawn.call_args.kwargs["stdin"], subprocess.DEVNULL)
        cleanup.assert_called_once_with(remote)
        run_client.assert_not_called()

    def test_decide_probe_upload_respects_privacy_contract(self):
        decide = self.mod["decide_probe_upload"]
        unavailable = Mock(side_effect=OSError("No controlling terminal"))
        self.assertFalse(decide(no_upload=False, yes=False, prompt_fn=unavailable))
        self.assertTrue(decide(no_upload=False, yes=True, prompt_fn=unavailable))
        self.assertFalse(decide(no_upload=True, yes=True, prompt_fn=unavailable))
        unavailable.assert_called_once()
        self.assertFalse(decide(no_upload=False, yes=False, prompt_fn=lambda _: "n"))
        self.assertTrue(decide(no_upload=False, yes=False, prompt_fn=lambda _: ""))

    def test_domestic_sharing_prompt_and_link_only_completion(self):
        prompt = Mock(return_value="")
        self.assertTrue(self.mod["decide_probe_upload"](False, False, prompt_fn=prompt))
        self.assertIn("生成在线分享链接需要上传脱敏测试结果", prompt.call_args.args[0])
        run = self.mod["run_domestic_probe"]
        args = self.mod["build_probe_parser"]().parse_args(["--probe", "-4", "-y"])
        item = {"region": "北京", "carrier": "电信", "family": "IPv4",
                "median": 20, "p95": 20, "p99": 20, "completed": 1, "attempted": 1}
        link = "https://example.test/r/report"
        with tempfile.TemporaryDirectory() as directory:
            cwd = os.getcwd()
            try:
                os.chdir(directory)
                with patch.dict(run.__globals__, {
                    "load_domestic_nodes": Mock(return_value=[("北京", "电信", "IPv4", "127.0.0.1", 80)]),
                    "probe_domestic_target": Mock(return_value=item),
                    "upload_public_report": Mock(return_value=link),
                }), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(run(args), 0)
                output = out.getvalue()
                self.assertTrue(output.strip().endswith("报告链接：" + link))
                self.assertEqual(output.count(link), 1)
                self.assertNotIn("TcpQuality", output)
                self.assertNotIn("NodeSeek", output)
                self.assertNotIn("本地脱敏数据：", output)
                self.assertEqual(len(list(Path(directory).glob("pingflow-domestic-*.json"))), 1)
            finally:
                os.chdir(cwd)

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
        prev = 0.0
        for sample in item["samples"]:
            self.assertGreaterEqual(sample["ended_s"], prev)
            prev = sample["ended_s"]


if __name__ == "__main__":
    unittest.main()
