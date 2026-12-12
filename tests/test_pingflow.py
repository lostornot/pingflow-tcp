import csv
import hashlib
import io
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
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock, patch
from xml.etree import ElementTree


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
                "--no-tcp-info",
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
            self.run_client("localhost", port, expected_results=4)
            self.run_client("localhost", port, "--both", expected_results=4)
            self.run_client("localhost", port, "-4")
            self.run_client("localhost", port, "-6")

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
                "--no-report", "--json-file", raw, "--csv", csv_path, "--html", html,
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
            self.assertEqual(flow["tcp"]["server_protocol"], 3)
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
                        self.assertGreaterEqual(sample["tcp"][side]["segments_sent"], 1)
                        self.assertEqual(sample["tcp"][side]["retransmission_percent"], 0)
            with open(csv_path, encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual([row["phase"] for row in rows], ["connect"] + ["flow"] * 4)
            self.assertEqual(rows[1]["rtt_ms"], str(flow["samples"][0]["rtt_ms"]))
            with open(html, encoding="utf-8") as file:
                report = file.read()
            self.assertNotIn(label, report)
            self.assertNotIn("127.0.0.1", report)
            self.assertIn("127.0.*.* / IPv4 / 32 B", report)
            self.assertIn("下载 SVG", report)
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
        self.assertIsNone(flow["tcp"]["server"]["retransmission_percent"])
        self.assertEqual(flow["tcp"]["server"]["observed_samples"], 3)
        rows = flow["samples"]
        self.assertEqual([row["tcp"]["server"]["retransmissions"] for row in rows], [2, None, 2, 2])
        self.assertEqual([row["reconnect"] for row in rows], [False, False, True, False])

    def test_telemetry_client_falls_back_to_v1_echo(self):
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
        self.assertEqual(completed.stdout.strip(), "PingFlow 0.7.0")

    def test_default_client_enables_both_payloads_and_reports(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        args = parser.parse_args(["-c", "127.0.0.1"])
        module["validate_args"](parser, args)
        self.assertEqual(args.sizes, [32, 1300])
        self.assertTrue(args.tcp_info)
        self.assertTrue(args.chart)
        self.assertTrue(args.auto_report)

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

    @unittest.skipUnless(socket.has_ipv6, "IPv6 is unavailable")
    def test_one_command_parallel_bundle_aligns_targets_and_keeps_raw_data(self):
        try:
            port = unused_port(socket.AF_INET6, "::1")
        except OSError:
            self.skipTest("IPv6 loopback is unavailable")
        with tempfile.TemporaryDirectory() as directory, ServerProcess("--both", "localhost", port):
            command = [sys.executable, PINGFLOW, "-c", "127.0.0.1,::1", "-p", str(port),
                       "-n", "5", "-i", "0.075", "--connect-count", "1", "--warmup", "0", "--no-upload"]
            completed = subprocess.run(command, capture_output=True, text=True, cwd=directory, timeout=10)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertIn("may contain full IP addresses", completed.stderr)
            self.assertIn("2 target(s), up to 2 in parallel", completed.stdout)
            self.assertIn("PingFlow TCP - Test Complete", completed.stdout)
            self.assertIn("peak scale", completed.stdout)
            bundle_root = os.path.join(directory, "pingflow-reports")
            names = os.listdir(bundle_root)
            self.assertEqual(len(names), 1)
            bundle = os.path.join(bundle_root, names[0])
            self.assertEqual(set(os.listdir(bundle)), {"report.html", "chart.svg", "samples.json", "samples.csv"})
            with open(os.path.join(bundle, "samples.json"), encoding="utf-8") as file:
                document = json.load(file)
            results = document["results"]
            self.assertEqual([(result["requested_host"], result["payload_bytes"]) for result in results],
                             [("127.0.0.1", 32), ("127.0.0.1", 1300), ("::1", 32), ("::1", 1300)])
            self.assertEqual([result["connect"]["reused"] for result in results], [False, True, False, True])
            for result in results:
                self.assertEqual(result["completed_samples"], 5)
                self.assertEqual(result["flow"]["tcp"]["server_protocol"], 3)
            starts = [result["timeline_offset_s"] for result in results[::2]]
            ends = [result["timeline_offset_s"] + result["elapsed_seconds"] for result in results[::2]]
            self.assertLess(max(starts), min(ends), "the 32 B runs must overlap")
            for small, large in zip(results[::2], results[1::2]):
                self.assertGreaterEqual(large["timeline_offset_s"], small["timeline_offset_s"] + small["elapsed_seconds"])
            with open(os.path.join(bundle, "report.html"), encoding="utf-8") as file:
                report = json.loads(file.read().split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0])
            for item, result in zip(report["series"], results):
                expected = result["timeline_offset_s"] + result["flow"]["samples"][0]["ended_s"]
                self.assertAlmostEqual(item["samples"][0]["ended_s"], expected)
            with open(os.path.join(bundle, "chart.svg"), encoding="utf-8") as file:
                svg = file.read()
            self.assertNotIn("127.0.0.1", svg)
            self.assertIn("127.0.*.*", svg)
            self.assertIn("请求—响应延迟（ms）", svg)
            chart = ElementTree.fromstring(svg)
            self.assertEqual(len(chart.findall("{http://www.w3.org/2000/svg}path")), 4)
            with open(os.path.join(bundle, "samples.csv"), encoding="utf-8", newline="") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 22)
            for address in (f"127.0.0.1:{port}", f"[::1]:{port}"):
                self.assertIn(address, {row["target"] for row in rows})
                self.assertIn(address, {result["target"] for result in results})
                self.assertNotIn(address, json.dumps(report))
                self.assertNotIn(address, svg)

            module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
            results[0]["label"] = "private-host.example"
            results[1]["label"] = "AS906 DMIT / 127.0.0.1"
            document["failures"] = ["cannot reach private-host.example at 127.0.0.1"]
            share = module["render_html"](module["build_report_data"]([document], compact=True), share=True)
            for private in ("private-host.example", "127.0.0.1", "[::1]", str(port) + " / IPv4"):
                self.assertNotIn(private, share)
            self.assertIn("127.0.*.* / IPv4 / 32 B", share)
            self.assertIn("AS906 DMIT", share)
            self.assertIn("0:0:*:*:*:*:*:* / IPv6 / 1300 B", share)
            for family, masked in (("ipv4", "127.0.*.*"), ("ipv6", "0:0:*:*:*:*:*:*")):
                preview = share.split('<template id="preview-{}">'.format(family), 1)[1].split("</template>", 1)[0]
                ElementTree.fromstring(preview)
                self.assertIn(masked, preview)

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
                    "-S", "1300", "--no-report",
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
                    "-S", "1300", "--no-report",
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


class ExportPrivacyTests(unittest.TestCase):
    def test_raw_exports_warn_on_stderr_without_changing_stdout(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        for outputs in (["--json-file", "samples.json"], ["--csv", "samples.csv"],
                        ["--html", "report.html", "--svg", "chart.svg"]):
            with self.subTest(outputs=outputs):
                args = parser.parse_args(["-c", "127.0.0.1", "--json", "--no-report"] + outputs)
                module["validate_args"](parser, args)
                stdout, stderr = io.StringIO(), io.StringIO()
                save = module["save_client_outputs"]
                with patch.dict(save.__globals__, {"write_artifact": lambda *args: None,
                                                    "write_visual_reports": lambda *args: None}), \
                        redirect_stdout(stdout), redirect_stderr(stderr):
                    save(args, {})
                self.assertEqual(stdout.getvalue(), "")
                if outputs[0] in ("--json-file", "--csv"):
                    self.assertIn("may contain full IP addresses", stderr.getvalue())
                    self.assertEqual(stderr.getvalue().count("Privacy:"), 1)
                else:
                    self.assertEqual(stderr.getvalue(), "")


class SharingTests(unittest.TestCase):
    def test_public_upload_is_default_and_requires_a_terminal_answer(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": directory, "PINGFLOW_UPLOAD_TOKEN": "other-token"},
                            clear=True):
                args = parser.parse_args(["-c", "localhost"])
                module["validate_args"](parser, args)
        self.assertEqual(args.upload_url, module["PUBLIC_REPORT_URL"])
        self.assertTrue(args.public_share)
        self.assertIsNone(args.upload_token)
        for answer, expected in [(b"y\n", True), (b"\n", True), (b"n\n", False), (b"", False)]:
            with self.subTest(answer=answer), patch("builtins.open") as terminal:
                terminal.return_value.__enter__.return_value.readline.return_value = answer
                self.assertEqual(module["confirm_upload"](args.upload_url), expected)

    def test_saved_upload_token_stays_with_saved_endpoint(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        base = ["-c", "localhost"]
        saved_url = "https://example.test/reports"
        with tempfile.TemporaryDirectory() as directory:
            config_dir = os.path.join(directory, "pingflow")
            os.mkdir(config_dir)
            with open(os.path.join(config_dir, "share.json"), "w", encoding="utf-8") as file:
                json.dump({"url": saved_url, "token": "example-token_123"}, file)
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": directory}, clear=True):
                for options, expected in (
                    ([], (saved_url, "example-token_123")),
                    (["--upload-url", "https://other.test/reports"], ("https://other.test/reports", None)),
                    (["--no-upload"], (None, None)),
                    (["-J"], (None, None)),
                ):
                    args = parser.parse_args(base + options)
                    module["validate_args"](parser, args)
                    self.assertEqual((args.upload_url, args.upload_token), expected)


class TCPInfoTests(unittest.TestCase):
    def test_linux_and_darwin_units_and_missing_counter(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        sock = Mock()
        linux = bytearray(140)
        struct.pack_into("=I", linux, 16, 1460)
        struct.pack_into("=I", linux, 68, 1200)
        struct.pack_into("=I", linux, 80, 10)
        struct.pack_into("=I", linux, 100, 3)
        struct.pack_into("=I", linux, 136, 80)
        sock.getsockopt.return_value = linux
        with patch.object(sys, "platform", "linux"):
            self.assertEqual(module["read_tcp_info"](sock), (3, 1200, 14600, 80))
            sock.getsockopt.return_value = linux[:104]
            self.assertEqual(module["read_tcp_info"](sock), (3, 1200, 14600, None))
        darwin = bytearray(112)
        struct.pack_into("=I", darwin, 24, 14600)
        struct.pack_into("=I", darwin, 44, 2)
        struct.pack_into("=Q", darwin, 56, 80)
        struct.pack_into("=Q", darwin, 104, 3)
        with patch.object(sys, "platform", "darwin"):
            sock.getsockopt.return_value = darwin
            self.assertEqual(module["read_tcp_info"](sock), (3, 2000, 14600, 80))
            sock.getsockopt.return_value = darwin[:104]
            self.assertEqual(module["read_tcp_info"](sock), (None, 2000, 14600, 80))

        delta = module["sample_tcp_info"]
        info = module["TCPInfo"]
        self.assertEqual(delta(info(4, 1200, 14600, 80), info(7, 1200, 14600, 100))["retransmission_percent"], 15.0)
        self.assertIsNone(delta(info(4), info(7))["retransmission_percent"])


class BandwidthTests(unittest.TestCase):
    def test_load_rtt_uses_completed_echoes_inside_traffic_interval(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        samples = [{"started_s": start, "ended_s": end, "rtt_ms": ms}
                   for start, end, ms in [(0, 1, 50), (1, 2, 8), (2, 3, None), (3, 4, 12), (4, 5, 50)]]
        probes = {"timeline_offset_s": 1, "raw_samples": samples}
        idle = {"payload_bytes": 32, "rtt_ms": {"median": 5, "p95": 10, "p99": 20}}
        load = module["summarize_load_rtt"](probes, (12, 15), idle, 10, raw=True)
        self.assertEqual((load["attempted_samples"], load["completed_samples"]), (3, 2))
        self.assertEqual([point["started_s"] for point in load["samples"]], [2, 3, 4])
        self.assertEqual(load["rtt_ms"]["median"], 10)
        self.assertEqual(load["increase_ms"]["median"], 5)
        self.assertEqual(load["increase_percent"]["median"], 100)
        self.assertLess(load["increase_percent"]["p99"], 0)
        no_window = module["summarize_load_rtt"](probes, (15, 12), idle, 10, raw=False)
        self.assertIsNone(no_window["rtt_ms"])
        self.assertNotIn("samples", no_window)

    def test_iperf_metrics_use_the_receiver_and_keep_missing_retransmits(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        metrics = module["iperf_metrics"]
        tcp = {"end": {"sum_sent": {"bits_per_second": 190000000, "retransmits": 3},
                       "sum_received": {"bits_per_second": 180000000}}}
        self.assertEqual(metrics(tcp, "tcp"), {"sender_bps": 190000000, "receiver_bps": 180000000,
                                               "sender_retransmissions": 3})
        tcp["end"]["sum_sent"].pop("retransmits")
        self.assertIsNone(metrics(tcp, "tcp")["sender_retransmissions"])
        udp = {"end": {"sum": {"bits_per_second": 180000000, "lost_percent": 1, "jitter_ms": 0, "packets": 100},
                       "sum_received": {"bits_per_second": 150000000, "lost_percent": 20, "jitter_ms": 0.8, "packets": 100}}}
        self.assertEqual(metrics(udp, "udp")["receiver_bps"], 150000000)
        self.assertEqual(metrics(udp, "udp")["loss_percent"], 20)
        self.assertEqual(metrics(udp, "udp")["jitter_ms"], 0.8)
        udp["end"]["sum_received"]["packets"] = 0
        self.assertIsNone(metrics(udp, "udp")["loss_percent"])
        udp["end"].pop("sum_received")
        self.assertIsNone(metrics(udp, "udp")["receiver_bps"])
        self.assertEqual(metrics(udp, "udp")["loss_percent"], 1)

    def test_bandwidth_schedule_sets_separate_udp_rates_and_manual_override(self):
        module = runpy.run_path(PINGFLOW, run_name="pingflow_test")
        parser = module["build_parser"]()
        argv = ["-c", "127.0.0.1", "--speed", "-J"]
        speed = module["run_speed"]
        calls = []

        def fake_stage(_exe, _family, _address, _args, stage):
            stage.update(status="ok")
            calls.append(dict(stage))
            if stage["transport"] == "tcp":
                if stage["streams"] == 8 and stage["direction"] == "download":
                    stage.update(status="error", error="synthetic test error")
                else:
                    stage["receiver_bps"] = {("upload", 1): 100_000_000, ("download", 1): 75_000_000,
                                             ("upload", 8): 250_000_000}[stage["direction"], stage["streams"]]

        with patch.dict(speed.__globals__, {"run_iperf_stage": fake_stage}):
            for options, expected in [([], [200_000_000, 60_000_000]), (["--udp-rate", "12.5M"], [12_500_000] * 2)]:
                args = parser.parse_args(argv + options)
                module["validate_args"](parser, args)
                calls.clear()
                result, failures = speed("iperf3", args.client, socket.AF_INET, ("127.0.0.1", 39001),
                                         args, time.perf_counter(), lambda _: None)
                self.assertEqual([(call["transport"], call["streams"], call["direction"]) for call in calls],
                                 [(protocol, streams, direction) for protocol, streams in (("tcp", 1), ("tcp", 8), ("udp", 1))
                                  for direction in ("upload", "download")])
                self.assertEqual([stage["target_rate_bps"] for stage in result["stages"][-2:]], expected)
                self.assertEqual(len(failures), 1)


class InstallerTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("curl"), "curl is unavailable")
    def test_cdn_runner_from_stdin_and_process_substitution(self):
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
            from_stdin = subprocess.run(
                ["sh", "-s", "--", "--version"],
                input=runner,
                check=False,
                capture_output=True,
                text=True,
                env=environment,
                timeout=10,
            )
            self.assertEqual(from_stdin.returncode, 0, from_stdin.stderr)
            self.assertEqual(from_stdin.stdout.strip(), "PingFlow 0.7.0")

            bash = shutil.which("bash")
            if bash:
                entry = os.path.join(release_dir, "i")
                with open(entry, "w", encoding="utf-8") as file:
                    file.write(runner)
                from_bash = subprocess.run(
                    [bash, "-c", 'bash <(curl -fsSL "$1") --version', "pingflow-test", "file://" + entry],
                    check=False,
                    capture_output=True,
                    text=True,
                    env=environment,
                    timeout=10,
                )
                self.assertEqual(from_bash.returncode, 0, from_bash.stderr)
                self.assertEqual(from_bash.stdout.strip(), "PingFlow 0.7.0")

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
        self.assertEqual(completed.stdout.strip(), "PingFlow 0.7.0")


if __name__ == "__main__":
    unittest.main()
