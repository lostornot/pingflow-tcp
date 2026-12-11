# PingFlow TCP

Measure TCP connection setup and persistent request-response latency between your device and a VPS. Compare tail latency, retransmissions and optional throughput in one report.

[English](README.md) · [简体中文](README.zh-CN.md) · [Releases](https://github.com/lostornot/pingflow-tcp/releases)

![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-3776AB)
![Linux and macOS](https://img.shields.io/badge/Platform-Linux%20%7C%20macOS-536174)
[![CI](https://github.com/lostornot/pingflow-tcp/actions/workflows/test.yml/badge.svg)](https://github.com/lostornot/pingflow-tcp/actions/workflows/test.yml)

## Quick start

Use Bash or Zsh on Linux or macOS with Python 3.8+ and curl. The [launcher](i) downloads a pinned release, verifies its SHA-256 and starts PingFlow without installing it or requiring sudo.

**1. Start the server on your VPS**

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -s
```

**2. Run the client from your own connection**

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -c VPS_IP
```

Replace `VPS_IP` with your VPS IP address or hostname. The server listens on IPv4 and IPv6 on TCP 39001. Allow access from trusted test clients only, press Ctrl+C when finished and remove temporary firewall rules.

<details>
<summary>jsDelivr mirror and fish shell</summary>

When GitHub Raw is slow or unavailable, use jsDelivr.

```bash
# VPS
bash <(curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i) -s

# Client
bash <(curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i) -c VPS_IP
```

In fish or POSIX sh, pipe the launcher to sh.

```sh
# VPS
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -s

# Client
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -c VPS_IP
```

</details>

## Pick a test

| Goal | VPS flags | Client flags |
| --- | --- | --- |
| Connection quality | `-s` | `-c VPS_IP` |
| Compare IPv4 and IPv6 in one report | `-s` | `-c VPS_HOST --both` |
| Compare multiple VPS addresses | `-s` on each VPS | `-c IP1,IP2,IP3` |
| Connection quality, bandwidth and load RTT | `-s --full` | `-c VPS_IP --full` |
| Bandwidth and load RTT | `-s --full` | `-c VPS_IP --speed` |

Use these flags after the launcher. You can combine `--both` with `--full`, or pass both literal addresses as `-c IPV4,IPV6`. An IPv6 literal needs no brackets. Bandwidth modes require iperf3 on both ends.

The default test takes about 40 seconds per address and saves a report bundle under `pingflow-reports/`. Open the [dual-stack online example](https://pingflow-reports.applehelpinca-asr.workers.dev/reports/33051528-ba90-4198-aa00-0f92a7f0e6c5) to see the charts and the NodeSeek copy button. Upload requires a configured endpoint and confirmation at the end of the test.

## What PingFlow measures

PingFlow measures TCP connect time and repeated application echoes on the same established connection. Use it to see whether an apparently fast handshake is followed by slow exchanges or a long tail.

![Sequential echoes reveal early and intermittent stalls in the same TCP connection](docs/assets/continuous-flow.svg)

If you are diagnosing the first exchange, use `--warmup 0 -v` to record it. The default run excludes three warm-up exchanges. For packet-level diagnosis, use packet captures.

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

TcpQuality surveys routes from a VPS to predefined targets. PingFlow measures the path between the device and VPS you choose. PingFlow uses iPerf3 for its optional bandwidth phases and is an independent project.

## Features

- Separate TCP connect and established-flow request-response measurements.
- Median (P50), P95, P99, minimum, maximum, slow-sample rate and failure statistics; compact terminal summary and JSON output.
- IPv4 and IPv6 support, including dual-stack server operation.
- Configurable payload, duration, count, timeout and pacing. The client defaults to 32 B and 1300 B.
- One-second average/max progress reports; optional raw sample output.
- TCP retransmission counts and rates, SRTT, congestion window and reconnect counts.
- Terminal RTT chart, raw JSON/CSV, and standalone HTML comparison with SVG export.
- Optional TCP and UDP bandwidth measurements using a locally installed `iperf3`.
- Single Python executable, standard library only; TCP_NODELAY enabled by default.

## Install (optional)

```sh
curl -fsSL https://github.com/lostornot/pingflow-tcp/releases/latest/download/install.sh -o install-pingflow.sh
less install-pingflow.sh
sudo sh install-pingflow.sh
```

Once installed, use `pingflow` directly with the same options shown below. The installer verifies the release program checksum. See [Releases](https://github.com/lostornot/pingflow-tcp/releases) for downloadable assets.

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

### One-command tests and reports

Start the server on each VPS with `pingflow -s`, then run one command on your client:

```sh
pingflow -c 203.0.113.10
pingflow -c 203.0.113.10,203.0.113.20,2001:db8::10
```

Targets run concurrently, up to eight at a time. Each address uses a single set of TCP connect probes, then tests 32 B and 1300 B sequentially with 20 seconds per payload. The terminal shows live peak RTT and retransmissions. The client saves `report.html`, `chart.svg`, `samples.json`, and `samples.csv` in a timestamped folder under `pingflow-reports/`. Failed targets are shown alongside results from reachable targets. All series use the same elapsed-time origin. The HTML supports zoom, selection, sample inspection and SVG download. Dense series retain representative points for display and the raw exports keep every recorded attempt.

The server snapshot adds a serial round trip after each echo, outside the measured RTT. Server deltas span adjacent snapshots and may include control traffic between echoes. For each endpoint, the retransmission rate is the kernel retransmission count divided by all outgoing TCP segments observed in the same windows, including ACKs. A missing counter or zero denominator leaves the rate unavailable. A new client falls back to v2 for server retransmission counts or to v1 for client-side metrics. Raw files include endpoint addresses.

Use `-S` or `--sizes` to select payloads. Use `--no-tcp-info`, `--no-chart` or `--no-report` to turn off individual defaults. `--output-dir` sets the root folder. `-J` keeps stdout machine-readable and writes no default files unless `--output-dir` is set. `-J --raw` includes samples in stdout. Use `--html`, `--svg`, `--json-file` or `--csv` to choose exact paths. To compare saved runs, use `pingflow --report a.json b.json --html comparison.html --svg comparison.svg`.

### Add bandwidth tests

Install [iperf3](https://software.es.net/iperf/) on both endpoints for the bandwidth modes. Start `pingflow -s --full` on the VPS to run the echo and iperf3 listeners together. Use `pingflow -s --speed` for the managed iperf3 listener alone, or point the bandwidth client at an existing iperf3 server. The echo listener uses TCP 39001 and iperf3 uses TCP and UDP 5201 by default. Restrict both ports to trusted test clients and remove temporary firewall rules after testing.

| Client command | What it does | Default elapsed time for one address |
| --- | --- | --- |
| `pingflow -c VPS_IP` | TCP connect and persistent 32 B / 1300 B echoes | About 40 s plus setup |
| `pingflow -c VPS_IP --full` | Connection quality followed by bandwidth | About 100 s plus setup |
| `pingflow -c VPS_IP --speed` | Bandwidth with optional load RTT | About 60 s plus setup and a short idle check |

Bandwidth runs TCP with one stream, TCP with eight streams, and UDP with one stream. Upload and download are separate 10-second stages. All baseline tests finish before the bandwidth phase. Bandwidth stages run one target and direction at a time so the tests do not compete for the client's link. Each stage also measures echo RTT on a separate connection with a 100 ms pause between requests. Only probes wholly within the estimated traffic window count toward its median, P95 and P99. Each percentile shows its change from the corresponding idle baseline. `--full` uses the matching quality run and prefers 32 B. `--speed` tries a two-second paced idle baseline. Start the server with `-s --full` to provide echo and bandwidth listeners. A standalone iperf3 server still returns bandwidth results, with load RTT unavailable.

The default UDP target in each direction is 80% of its measured eight-stream TCP receive rate, with single-stream TCP as a fallback. If neither TCP rate is available, UDP in that direction is skipped unless you set a rate explicitly.

You can append `--full` or `--speed` to the server and client one-line commands above. Use `--udp-rate 150M` for a manual rate in both directions, `--speed-time 5` for 5-second bandwidth stages, and `--iperf-port` to override 5201. In speed-only mode `-t` also sets each bandwidth stage's duration. The reports show receiver throughput, TCP sender retransmission counts when available, and UDP jitter and loss from the receiver. The iperf3 sender summary lacks the TCP segment count needed to calculate a retransmission rate. Older iperf3 UDP summaries may provide loss and jitter without a separate receiver throughput value. Raw JSON includes iperf3 output and the individual load echo samples.

### Share an online report

HTML and SVG reports mask addresses on the client, for example `203.0.*.*` or `2001:db8:*:*:*:*:*:*`. A custom label using letters, digits, spaces, underscores or hyphens can appear next to the masked address. Full endpoint addresses and failure details can remain in local raw files.

Set `PINGFLOW_UPLOAD_TOKEN` for your report service and configure `PINGFLOW_UPLOAD_URL` or pass `--upload-url URL`. An interactive client asks `Upload shareable report? [y/N]` after saving its outputs. Only an explicit yes sends a standalone HTML copy with the same masking. Anyone with the link can open it. `--no-upload` disables the prompt. A self-hosted [Cloudflare Worker and R2 configuration](sharing/cloudflare/README.md) is included.

On the hosted report, choose **复制为 NodeSeek 格式** and paste into the NodeSeek post editor. The Markdown embeds a chart in a tab for each available IP family and links to the full report. For a combined report, use a hostname with IPv4 and IPv6 and add `--both`, or supply both addresses in one `-c` run.

## Measurement methodology and limitations

For each resolved address, the client measures 10 new TCP connections. It then establishes a persistent connection for each payload, performs unreported warm-up exchanges and runs a 20-second sequential echo test. Each request is sent after the previous response and any telemetry query have completed. There is no added pacing delay by default.

RTT is measured with a monotonic high-resolution clock. The payload size refers to application bytes sent and echoed, not the size of a TCP segment or IP packet. Percentiles are calculated at the end of the test; JSON includes additional statistics. The default slow-sample threshold is the larger of 100 ms or twice the median; use `--slow-ms` to choose your own threshold. The chart above uses a fixed illustrative threshold of 500 ms.

This measures a controlled TCP echo exchange, not actual proxy or application performance. Long-tail delay can result from retransmissions, queueing, Wi-Fi, scheduling or other processing delays. TCP hides raw packet loss through retransmission, so PingFlow's timeout and failure rates are **not raw packet-loss rates**. Use packet captures or TCP retransmission counters to establish the cause.

## Security and cleanup

The temporary test server has no authentication or encryption. For UFW, replace `CLIENT_IP` with your test client's public IP. Remove the rule when the test finishes.

```sh
sudo ufw allow from CLIENT_IP to any port 39001 proto tcp
sudo ufw delete allow from CLIENT_IP to any port 39001 proto tcp
```

The server exits on Ctrl+C or SSH hangup. The echo protocol caps the payload at 1 MiB and echoes the same number of bytes received. UDP measurements use the separate iperf3 listener.

## Development and feedback

```sh
python3 -m unittest discover -s tests -v
```

See [project context](docs/PROJECT_CONTEXT.md) for design decisions. If PingFlow helps you diagnose a slow connection, consider starring the repository or sharing a sanitized reproduction in an [Issue](https://github.com/lostornot/pingflow-tcp/issues). Please avoid posting private IP addresses, credentials or sensitive packet captures.

## License

[MIT](LICENSE)
