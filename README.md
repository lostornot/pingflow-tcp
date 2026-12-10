<h1 align="center">PingFlow TCP</h1>

<h3 align="center">测你的真实体验，而不只是线路指标。</h3>
<h3 align="center">Measure your experience, not just the network.</h3>

<p align="center">
  测速节点再快，也不代表你的连接快；大小包探测正常，也不代表后续交互稳定。
</p>

<p align="center">
  Fast benchmark nodes do not guarantee a fast connection to you.<br>
  Healthy small and large probes do not guarantee a responsive TCP flow.
</p>

<p align="center">
  PingFlow TCP 是一款轻量级、零第三方 Python 依赖的网络诊断工具。<br>
  在自己的设备与 VPS 之间持续进行 TCP 请求—响应测试，对比建连和连接内交互延迟，帮助发现早期及间歇性卡顿。
</p>

<p align="center">
  PingFlow TCP is a lightweight, dependency-free Python diagnostic tool.<br>
  Run a continuous TCP request-response test between your own device and VPS, compare handshake and established-flow latency, and uncover early or intermittent stalls.
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="https://github.com/lostornot/pingflow-tcp/releases">Releases</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8%2B-3776AB" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/Platform-Linux%20%7C%20macOS-536174" alt="Linux and macOS">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green" alt="MIT"></a>
  <a href="https://github.com/lostornot/pingflow-tcp/actions/workflows/test.yml"><img src="https://github.com/lostornot/pingflow-tcp/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
</p>

<p align="center">
  <img src="docs/assets/your-path.svg" alt="Traditional carrier-node benchmarks versus the actual device-to-VPS path; illustrative data">
</p>

## Why PingFlow?

### 1. Your path, not someone else's benchmark

A good result to a predefined carrier node does not guarantee a good result from your own ISP, location or device. Routing and congestion can differ between endpoints. PingFlow puts you in the test: run the client on your actual device and the server on your VPS.

### 2. Test the flow, not just a snapshot

Small and large standalone probes may both look healthy, yet the first few application-data exchanges or a later exchange inside an established connection can stall. Packet size alone does not tell the whole story: the order and timing of exchanges matter too.

![Standalone probes versus sequential request-response exchanges, including illustrative early and intermittent stalls](docs/assets/continuous-flow.svg)

Like iPerf3, PingFlow uses a client/server test over a sustained period, but instead of saturating the link to measure throughput, it sends one request at a time and waits for the full echo. The default 20-second test shows per-second average/max RTT, and the final report exposes tail latency with P95/P99.

For suspected startup delays, run:

```sh
pingflow -c VPS_IP --warmup 0 --sizes 32,1300 -v
```

This includes the first measured echo after protocol negotiation and prints individual samples. The default three warm-up exchanges are excluded from RTT statistics. PingFlow measures complete application exchanges, not individual TCP packets; it cannot isolate the literal first or second TCP segment or separately time protocol negotiation. Use packet captures when packet-level attribution is needed.

![TCP handshake versus persistent TCP request-response latency; illustrative data, not a benchmark](docs/assets/latency-comparison.svg)

Use PingFlow to:

- **Choose or evaluate a VPS:** test from the device and network you will actually use.
- **Diagnose stalls:** compare handshake timing with sequential exchange latency and look beyond the median.
- **Compare IPv4 and IPv6:** use identical application payloads and test settings.

## Quick start

Requires Python 3.8+ on Linux or macOS. No third-party Python packages or permanent installation are needed.

> **Security:** The test server has no authentication or encryption. Restrict TCP port 39001 to trusted test clients, stop the server after testing, and remove any temporary firewall rule. Do not leave it exposed publicly.

**1. On your VPS (server):**

```sh
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -s
```

**2. On your local machine (client):**

```sh
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -c VPS_IP
```

Replace `VPS_IP` with your VPS address or hostname. The foreground server listens on TCP 39001 by default; press Ctrl+C when finished. The runner downloads a tagged program, verifies its SHA-256 and runs it without installing it. The bootstrap script is fetched from the main branch; review [its source](i) before running it if desired. No sudo is needed for the runner itself.

## What the results look like

Illustrative terminal output (not a measured benchmark):

```text
[Request/Response RTT]   0.00-  1.00 sec    18/18   samples  avg 48.20 ms  max 55.31 ms
[Request/Response RTT]   1.00-  2.00 sec    19/19   samples  avg 47.85 ms  max 52.62 ms

[TCP Connect] 10/10  median/p95=47.20/50.10 ms  errors=0
[Request/Response RTT] 372/375  median/p95/p99/max=48.10/53.20/61.40/68.30 ms  timeouts=3  errors=0
```

If the connect median is 50 ms but the established-flow median is 170 ms, the two phases are behaving differently. If the median is low but P95 or P99 is high, investigate intermittent delays rather than relying on a single typical value.

## How it compares

| Tool | Primary measurement | Typical viewpoint |
| --- | --- | --- |
| ICMP ping | ICMP round-trip time | Reachability and path latency |
| TCP ping | TCP connection timing | Connection establishment |
| iPerf3 | Sustained throughput and bandwidth | Capacity between chosen endpoints |
| [TcpQuality (TQ)](https://github.com/ibsgss/TcpQuality) | Multi-ISP TCP probing, routing and optional throughput/retransmission tests | Carrier-node and VPS route survey |
| **PingFlow TCP** | **Connect RTT + sequential established-flow request-response RTT, P95/P99** | **Interactive latency on your chosen device-to-VPS path** |

**TcpQuality vs. PingFlow:** TQ is useful for surveying a VPS across predefined carrier and regional targets, including SYN probes with configurable IP packet sizes. PingFlow instead lets you test your own client-to-VPS path using repeated application-data echoes inside one established TCP connection, reporting P50/P95/P99 and slow-sample rate. TQ offers optional throughput and international TCP retransmission tests. PingFlow can record endpoint retransmissions alongside echo latency on the connection under test. The tools are complementary, and their packet-size and latency measurements are not directly interchangeable.

PingFlow is complementary to iPerf3 and is not affiliated with the ESnet iPerf project.

## Features

- Separate TCP connect and established-flow request-response measurements.
- Median (P50), P95, P99, minimum, maximum, slow-sample rate and failure statistics; compact terminal summary and JSON output.
- IPv4 and IPv6 support, including dual-stack server operation.
- Configurable payload (1300 bytes by default), duration, count, timeout and pacing.
- One-second average/max progress reports; optional raw sample output.
- Opt-in TCP retransmissions, SRTT, congestion window and reconnect counts.
- Terminal RTT chart, raw JSON/CSV, and standalone HTML comparison with SVG export.
- Single Python executable, standard library only; TCP_NODELAY enabled by default.

## Install (optional)

```sh
curl -fsSL https://github.com/lostornot/pingflow-tcp/releases/latest/download/install.sh -o install-pingflow.sh
less install-pingflow.sh
sudo sh install-pingflow.sh
```

The installer verifies the release program checksum. See [Releases](https://github.com/lostornot/pingflow-tcp/releases) for downloadable assets.

## Usage

Start the installed server with `pingflow -s`. By default it listens on IPv4 and IPv6; use `-4` or `-6` to restrict the listener. Allow access only from trusted test clients.

| Task | Command |
| --- | --- |
| Default test | `pingflow -c 203.0.113.10` |
| IPv6 literal | `pingflow -c 2001:db8::10` |
| Force IPv4 for hostname | `pingflow -c example.com -4` |
| Force IPv6 for hostname | `pingflow -c example.com -6` |
| Compare both families and sizes | `pingflow -c example.com --both --sizes 32,1300` |
| 60-second test | `pingflow -c 203.0.113.10 -t 60` |
| 100 exchanges | `pingflow -c 203.0.113.10 -n 100` |
| Raw sample output | `pingflow -c 203.0.113.10 -v` |
| JSON output | `pingflow -c 203.0.113.10 -n 100 -J` |
| All options | `pingflow --help` |

The addresses above are documentation examples. Replace them with a server you control. An IPv6 literal does not need brackets or an address-family flag. For hostnames, the system resolver's preferred address is used unless a family is explicitly requested.

Use `-S/--size` for a single application payload size, or `--sizes` for multiple sizes. `-l/--length` remains a compatibility alias. `-t/--time` and `-n/--count` are mutually exclusive; `-i/--interval` adds an optional delay between exchanges.

### Compare runs with TCP telemetry

Start a v0.3.0 or newer server with `pingflow -s`, then record each run:

```sh
pingflow -c 203.0.113.10 -S 32 -t 60 -i 1 --tcp-info --chart \
  --label VPS-A --json-file a.json --csv a.csv
pingflow -c 203.0.113.20 -S 32 -t 60 -i 1 --tcp-info --chart \
  --label VPS-B --json-file b.json --csv b.csv
pingflow --report a.json b.json --html comparison.html
```

Open `comparison.html` in a browser. Select runs, zoom into the elapsed-time axis, and inspect the red retransmission markers for each endpoint's SRTT, congestion window and retransmission count. **Download SVG** saves the visible chart. A single run can write HTML directly with `--html PATH`. Use `-J --raw` for per-attempt JSON on standard output.

The server snapshot adds a serial round trip after each echo, outside the measured RTT. Server deltas span adjacent snapshots and may include control traffic between echoes. A missing snapshot is shown as `n/a` or an empty value. A new client can fall back to the v1 echo protocol with client-side metrics. Raw files include endpoint addresses.

## Measurement methodology and limitations

By default, the client measures 10 new TCP connections, establishes a persistent connection, performs unreported warm-up exchanges and runs a 20-second sequential echo test. Each request is sent only after the previous response has been received in full. There is no concurrency or added inter-request delay by default.

RTT is measured with a monotonic high-resolution clock. The payload size refers to application bytes sent and echoed, not the size of a TCP segment or IP packet. Percentiles are calculated at the end of the test; JSON includes additional statistics. The default slow-sample threshold is the larger of 100 ms or twice the median; use `--slow-ms` to choose your own threshold. The chart above uses a fixed illustrative threshold of 500 ms.

This measures a controlled TCP echo exchange, not actual proxy or application performance. Long-tail delay can result from retransmissions, queueing, Wi-Fi, scheduling or other processing delays. TCP hides raw packet loss through retransmission, so PingFlow's timeout and failure rates are **not raw packet-loss rates**. Use packet captures or TCP retransmission counters to establish the cause.

## Security and cleanup

The server is a temporary diagnostic endpoint, not an authenticated or encrypted service. Restrict access with a firewall, stop it when finished, and remove any temporary rules. If you added an unrestricted UFW rule during a controlled test, remove it with:

```sh
sudo ufw delete allow 39001/tcp
```

The server exits on Ctrl+C or SSH hangup. Its protocol caps the payload at 1 MiB and echoes the same number of bytes received; there is no UDP service.

## Development and feedback

```sh
python3 -m unittest discover -s tests -v
```

See [project context](docs/PROJECT_CONTEXT.md) for design decisions. If PingFlow helps you diagnose a slow connection, consider starring the repository or sharing a sanitized reproduction in an [Issue](https://github.com/lostornot/pingflow-tcp/issues). Please avoid posting private IP addresses, credentials or sensitive packet captures.

## License

[MIT](LICENSE)
