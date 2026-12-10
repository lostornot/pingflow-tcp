import csv
import hashlib
import json
import os
import re
import runpy
import shutil
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PINGFLOW = os.path.join(PROJECT_ROOT, "pingflow")
INSTALLER = os.path.join(PROJECT_ROOT, "install.sh")
CDN_RUNNER = os.path.join(PROJECT_ROOT, "i")


def unused_port(family, host):
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        sock.bind((host, 0))
        return sock.getsockname()[1]
    finally:
        sock.close()


def wait_for_port(family, host, port, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.settimeout(0.1)
        try:
            sock.connect((host, port))
            return
        except OSError:
            time.sleep(0.05)
        finally:
            sock.close()
    raise RuntimeError("server did not start")


class ServerProcess:
    def __init__(self, family_flag, host, port):
        self.family_flag = family_flag
        self.host = host
        self.port = port
        self.process = None

    def __enter__(self):
        command = [
            sys.executable,
            PINGFLOW,
            "-s",
            self.family_flag,
            "-p",
            str(self.port),
        ]
        if self.family_flag == "--both":
            command.extend(["--bind4", "127.0.0.1", "--bind6", "::1"])
        else:
            bind_flag = "--bind6" if self.family_flag == "-6" else "--bind4"
            command.extend([bind_flag, self.host])
        self.process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            if self.family_flag == "--both":
                wait_for_port(socket.AF_INET, "127.0.0.1", self.port)
                wait_for_port(socket.AF_INET6, "::1", self.port)
            else:
                family = (
                    socket.AF_INET6 if self.family_flag == "-6" else socket.AF_INET
                )
                wait_for_port(family, self.host, self.port)
        except BaseException:
            self.stop()
            raise
        return self

    def stop(self):
        if self.process is None:
            return
        self.process.terminate()
        try:
            self.process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.communicate(timeout=3)

    def __exit__(self, exc_type, exc, traceback):
        self.stop()


class PingFlowIntegrationTests(unittest.TestCase):
    def run_client(self, host, port, family_flag=None, expected_results=2):
        command = [
            sys.executable,
            PINGFLOW,
            "-c",
            host,
        ]
        if family_flag is not None:
            command.append(family_flag)
        command.extend(
            [
                "-p",
                str(port),
                "-n",
                "8",
                "--connect-count",
                "3",
                "--warmup",
                "1",
                "-i",
                "0",
                "--sizes",
                "32,1300",
                "-J",
            ]
        )
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        document = json.loads(completed.stdout)
        self.assertEqual(document["tool"], "pingflow")
        self.assertEqual(document["failures"], [])
        self.assertEqual(len(document["results"]), expected_results)
        for result in document["results"]:
            self.assertEqual(result["completed_samples"], 8)
            self.assertEqual(result["flow"]["timeouts"], 0)
            self.assertEqual(result["flow"]["errors"], 0)
            self.assertGreaterEqual(result["flow"]["persistent_connections"], 1)
            self.assertGreaterEqual(result["flow"]["rtt_ms"]["median"], 0)

    def test_ipv4_client_server(self):
        port = unused_port(socket.AF_INET, "127.0.0.1")
        with ServerProcess("-4", "127.0.0.1", port):
            self.run_client("127.0.0.1", port)

    @unittest.skipUnless(socket.has_ipv6, "IPv6 is unavailable")
    def test_ipv6_client_server(self):
        try:
            port = unused_port(socket.AF_INET6, "::1")
        except OSError:
            self.skipTest("IPv6 loopback is unavailable")
        with ServerProcess("-6", "::1", port):
            self.run_client("::1", port)

    @unittest.skipUnless(socket.has_ipv6, "IPv6 is unavailable")
    def test_dual_stack_server(self):
        try:
            port = unused_port(socket.AF_INET6, "::1")
        except OSError:
            self.skipTest("IPv6 loopback is unavailable")
        with ServerProcess("--both", "localhost", port):
            self.run_client("localhost", port, "--both", expected_results=4)

    def test_invalid_payload_length(self):
        completed = subprocess.run(
            [sys.executable, PINGFLOW, "-c", "127.0.0.1", "-S", "0"],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertIn("size must be between", completed.stderr)

    def test_tcp_info_and_raw_exports(self):
        port = unused_port(socket.AF_INET, "127.0.0.1")
        with tempfile.TemporaryDirectory() as directory, ServerProcess("-4", "127.0.0.1", port):
            raw = os.path.join(directory, "run.json")
            csv_path = os.path.join(directory, "run.csv")
            html = os.path.join(directory, "report.html")
            label = "</script><script>alert(1)</script>"
            completed = subprocess.run([
                sys.executable, PINGFLOW, "-c", "127.0.0.1", "-p", str(port),
                "-n", "4", "-S", "32", "--connect-count", "1", "--warmup", "1",
                "--tcp-info", "--chart", "--label", label,
                "--json-file", raw, "--csv", csv_path, "--html", html,
            ], capture_output=True, text=True, timeout=10)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("peak scale", completed.stdout)
            self.assertIn("retrans C/S=", completed.stdout)
            self.assertIn("CWND=", completed.stdout)
            with open(raw, encoding="utf-8") as file:
                doc = json.load(file)
            run = doc["results"][0]
            self.assertEqual(run["label"], label)
            flow = run["flow"]
            self.assertEqual(flow["tcp"]["server_protocol"], 2)
            self.assertEqual(flow["reconnects"], 0)
            self.assertEqual(len(flow["samples"]), 4)
            for sample in flow["samples"]:
                self.assertEqual(sample["connection"], 1)
                self.assertLessEqual(sample["started_s"], sample["ended_s"])
                self.assertGreaterEqual(sample["server_observed_to_s"], sample["ended_s"])
                if sys.platform == "darwin" or sys.platform.startswith("linux"):
                    for side in ("client", "server"):
                        self.assertGreaterEqual(sample["tcp"][side]["srtt_ms"], 0)
                        self.assertGreater(sample["tcp"][side]["cwnd_bytes"], 0)
            with open(csv_path, encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual([row["phase"] for row in rows], ["connect"] + ["flow"] * 4)
            self.assertEqual(rows[1]["rtt_ms"], str(flow["samples"][0]["rtt_ms"]))
            with open(html, encoding="utf-8") as file:
                report = file.read()
            self.assertNotIn(label, report)
            self.assertIn("\\u003c/script", report)
            self.assertIn("Download SVG", report)
            compare = os.path.join(directory, "compare.html")
            subprocess.run([sys.executable, PINGFLOW, "--report", raw, raw, "--html", compare], check=True, timeout=10)
            with open(compare, encoding="utf-8") as file:
                block = file.read().split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
            self.assertEqual(len(json.loads(block)["series"]), 2)

    def test_v2_reconnect_resets_server_baseline_and_preserves_echo_on_telemetry_error(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        recv_exact = module["recv_exact"]

        class ScriptedServer(socketserver.BaseRequestHandler):
            def handle(self):
                try:
                    hello = recv_exact(self.request, 13)
                except OSError:
                    return  # The connect-only probe closes without a hello.
                if hello != b"PINGFLOW\x02\x00\x00\x00\x20":
                    return
                self.server.flows += 1
                baseline = 100 * self.server.flows
                self.request.sendall(b"OK\x02" + struct.pack("!QQQ", baseline, 3000, 5000))
                for step in (1, 2):
                    self.request.sendall(recv_exact(self.request, 32))
                    if recv_exact(self.request, 1) != b"\x01":
                        return
                    if self.server.flows == 1 and step == 2:
                        return  # Echo succeeded but its server snapshot was lost.
                    self.request.sendall(struct.pack("!QQQ", baseline + step * 2, 4000, 6000))

        result = self.client_against_handler(ScriptedServer, sample_count=4)
        flow = result["flow"]
        self.assertEqual(result["completed_samples"], 4)
        self.assertEqual(flow["reconnects"], 1)
        self.assertEqual(flow["tcp"]["telemetry_errors"], 1)
        self.assertEqual(flow["tcp"]["server"]["retransmissions"], 6)
        self.assertEqual(flow["tcp"]["server"]["observed_samples"], 3)
        rows = flow["samples"]
        self.assertEqual([row["tcp"]["server"]["retransmissions"] for row in rows], [2, None, 2, 2])
        self.assertEqual([row["reconnect"] for row in rows], [False, False, True, False])

    def test_v2_client_falls_back_to_v1_echo(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        recv_exact = module["recv_exact"]

        class LegacyServer(socketserver.BaseRequestHandler):
            def handle(self):
                try:
                    if recv_exact(self.request, 13) != b"PINGFLOW\x01\x00\x00\x00\x20":
                        return
                    self.request.sendall(b"OK\x01")
                    while True:
                        self.request.sendall(recv_exact(self.request, 32))
                except OSError:
                    return

        result = self.client_against_handler(LegacyServer, sample_count=2)
        self.assertEqual(result["completed_samples"], 2)
        self.assertEqual(result["flow"]["reconnects"], 0)
        tcp = result["flow"]["tcp"]
        self.assertEqual(tcp["server_protocol"], 1)
        self.assertIsNone(tcp["server"]["retransmissions"])
        if sys.platform == "darwin" or sys.platform.startswith("linux"):
            self.assertEqual(tcp["client"]["observed_samples"], 2)

    def client_against_handler(self, handler, sample_count):
        with socketserver.TCPServer(("127.0.0.1", 0), handler) as server:
            server.flows = 0
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                completed = subprocess.run([
                    sys.executable, PINGFLOW, "-c", "127.0.0.1", "-p", str(server.server_address[1]),
                    "-n", str(sample_count), "-S", "32", "--connect-count", "1", "--warmup", "0",
                    "--tcp-info", "--raw", "-J",
                ], capture_output=True, text=True, timeout=10)
            finally:
                server.shutdown()
                thread.join(timeout=3)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        return json.loads(completed.stdout)["results"][0]

    def test_version(self):
        completed = subprocess.run(
            [sys.executable, PINGFLOW, "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.stdout.strip(), "PingFlow 0.3.0")

    def test_default_payload_is_1300_bytes(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        args = parser.parse_args(["-c", "127.0.0.1"])
        module["validate_args"](parser, args)
        self.assertEqual(args.sizes, [1300])

    def test_default_client_uses_twenty_second_continuous_mode(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        args = parser.parse_args(["-c", "127.0.0.1"])
        module["validate_args"](parser, args)
        self.assertEqual(args.duration, 20.0)
        self.assertIsNone(args.count)
        self.assertEqual(args.interval, 0.0)
        self.assertEqual(args.report_interval, 1.0)
        self.assertEqual(args.connect_count, 10)

    def test_single_payload_size_aliases(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        for option in ("-S", "--size", "-l", "--length"):
            with self.subTest(option=option):
                parser = module["build_parser"]()
                args = parser.parse_args(["-c", "127.0.0.1", option, "32"])
                module["validate_args"](parser, args)
                self.assertEqual(args.sizes, [32])

    def test_time_mode_prints_interval_progress_and_compact_summary(self):
        port = unused_port(socket.AF_INET, "127.0.0.1")
        with ServerProcess("-4", "127.0.0.1", port):
            completed = subprocess.run(
                [
                    sys.executable,
                    PINGFLOW,
                    "-c",
                    "127.0.0.1",
                    "-4",
                    "-p",
                    str(port),
                    "-t",
                    "1.1",
                    "--connect-count",
                    "2",
                    "--warmup",
                    "0",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        lines = completed.stdout.splitlines()
        progress_lines = [
            line
            for line in lines
            if line.startswith("[Request/Response RTT]") and " sec " in line
        ]
        self.assertGreaterEqual(len(progress_lines), 1)
        for line in progress_lines:
            self.assertIn("samples", line)
            self.assertIn("avg", line)
            self.assertIn("max", line)
            self.assertNotIn("p95", line)
            self.assertNotIn("p99", line)

        connect_summary = [
            line for line in lines if line.startswith("[TCP Connect]")
        ]
        request_summary = [
            line
            for line in lines
            if line.startswith("[Request/Response RTT]") and "median" in line
        ]
        self.assertEqual(len(connect_summary), 1)
        self.assertEqual(len(request_summary), 1)
        self.assertIn("p95", request_summary[0])
        self.assertIn("p99", request_summary[0])

    def test_verbose_mode_prints_each_raw_sample(self):
        port = unused_port(socket.AF_INET, "127.0.0.1")
        with ServerProcess("-4", "127.0.0.1", port):
            completed = subprocess.run(
                [
                    sys.executable,
                    PINGFLOW,
                    "-c",
                    "127.0.0.1",
                    "-4",
                    "-p",
                    str(port),
                    "-n",
                    "3",
                    "--connect-count",
                    "1",
                    "--warmup",
                    "0",
                    "-v",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        raw_lines = [
            line
            for line in completed.stdout.splitlines()
            if line.startswith(("[0001]", "[0002]", "[0003]"))
        ]
        self.assertEqual(len(raw_lines), 3)
        self.assertFalse(any("samples  avg" in line for line in raw_lines))

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "SIGHUP is unavailable")
    def test_server_stops_and_releases_port_on_hangup(self):
        port = unused_port(socket.AF_INET, "127.0.0.1")
        command = [
            sys.executable,
            PINGFLOW,
            "-s",
            "-4",
            "-p",
            str(port),
            "--bind4",
            "127.0.0.1",
        ]
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_port(socket.AF_INET, "127.0.0.1", port)
            process.send_signal(signal.SIGHUP)
            stdout, stderr = process.communicate(timeout=3)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertIn("-" * 60, stdout)
            self.assertIn("Server listening on TCP port", stdout)

            probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                probe.bind(("127.0.0.1", port))
            finally:
                probe.close()
        finally:
            if process.poll() is None:
                process.terminate()
                process.communicate(timeout=3)


class TCPInfoTests(unittest.TestCase):
    def test_linux_and_darwin_units_and_missing_counter(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        sock = Mock()
        linux = bytearray(104)
        struct.pack_into("=I", linux, 16, 1460)
        struct.pack_into("=I", linux, 68, 1200)
        struct.pack_into("=I", linux, 80, 10)
        struct.pack_into("=I", linux, 100, 3)
        sock.getsockopt.return_value = linux
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(module["read_tcp_info"](sock), (3, 1200, 14600))
        darwin = bytearray(112)
        struct.pack_into("=I", darwin, 24, 14600)
        struct.pack_into("=I", darwin, 44, 2)
        struct.pack_into("=Q", darwin, 104, 3)
        with patch.object(sys, "platform", "darwin"):
            sock.getsockopt.return_value = darwin
            self.assertEqual(module["read_tcp_info"](sock), (3, 2000, 14600))
            sock.getsockopt.return_value = darwin[:104]
            self.assertEqual(module["read_tcp_info"](sock), (None, 2000, 14600))


class InstallerTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("curl"), "curl is unavailable")
    def test_cdn_runner_from_stdin(self):
        with tempfile.TemporaryDirectory() as release_dir:
            released_program = os.path.join(release_dir, "pingflow")
            shutil.copyfile(PINGFLOW, released_program)
            with open(CDN_RUNNER, "r", encoding="utf-8") as runner_file:
                runner = runner_file.read()
            # The production runner points to an immutable release, while this
            # fixture serves the executable from the current source checkout.
            with open(released_program, "rb") as program_file:
                checksum = hashlib.sha256(program_file.read()).hexdigest()
            runner = re.sub(r'^EXPECTED_SHA256="[a-f0-9]{64}"$',
                            'EXPECTED_SHA256="{}"'.format(checksum), runner, flags=re.M)

            environment = os.environ.copy()
            environment["PINGFLOW_CDN_BASE"] = "file://{}".format(release_dir)
            completed = subprocess.run(
                ["sh", "-s", "--", "--version"],
                input=runner,
                check=False,
                capture_output=True,
                text=True,
                env=environment,
                timeout=10,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "PingFlow 0.3.0")

    @unittest.skipUnless(shutil.which("curl"), "curl is unavailable")
    def test_run_mode_from_stdin(self):
        with tempfile.TemporaryDirectory() as release_dir:
            released_program = os.path.join(release_dir, "pingflow")
            shutil.copyfile(PINGFLOW, released_program)
            with open(released_program, "rb") as program_file:
                checksum = hashlib.sha256(program_file.read()).hexdigest()
            with open(
                os.path.join(release_dir, "SHA256SUMS"), "w", encoding="utf-8"
            ) as checksum_file:
                checksum_file.write("{}  pingflow\n".format(checksum))
            with open(INSTALLER, "r", encoding="utf-8") as installer_file:
                installer = installer_file.read()

            environment = os.environ.copy()
            environment["PINGFLOW_DOWNLOAD_BASE"] = "file://{}".format(release_dir)
            completed = subprocess.run(
                ["sh", "-s", "--", "--run", "--version"],
                input=installer,
                check=False,
                capture_output=True,
                text=True,
                env=environment,
                timeout=10,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "PingFlow 0.3.0")


if __name__ == "__main__":
    unittest.main()
