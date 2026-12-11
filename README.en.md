# PingFlow TCP

**Measure your experience, not just the network.**

PingFlow TCP is a lightweight end-to-end network diagnostic tool for the real connection between your device and your VPS.

[简体中文](README.md) · [Usage guide](docs/USAGE.en.md) · [Releases](https://github.com/lostornot/pingflow-tcp/releases)

## Why PingFlow TCP?

- **Fast benchmark nodes do not guarantee a fast connection to you.** Measure the actual path from your own device and ISP to your VPS, rather than relying on probes from another location.
- **Low ping does not guarantee responsive TCP flows.** Compare connection setup with persistent request-response RTT using 32 B and 1300 B application payloads by default. Tail latency (P95/P99), timelines, endpoint retransmissions and reconnects reveal intermittent stalls.
- **High throughput does not guarantee smooth interaction.** Optionally test bidirectional TCP single-stream, eight-stream and UDP throughput, inspect retransmissions, UDP loss and jitter, and compare idle versus loaded latency (bufferbloat).

Complementary to ping, TCPing, NodeQuality, TcpQuality and iperf3: combine connection quality, bandwidth and shareable visual reports for **your own path**. The basic test uses only the Python standard library and requires no installation.

## Quick start

Use Bash or Zsh on Linux or macOS with Python 3.8+ and curl. The GitHub Raw launcher downloads both programs from the same release revision and verifies their SHA-256 checksums.

```bash
# VPS
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -s

# Client
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -c VPS_HOST
```

Replace `VPS_HOST` with the address or hostname of your VPS. A hostname uses the first resolved address in each available family. Allow only trusted test clients on TCP 39001 and press Ctrl+C to stop the server when finished.

Omit arguments to open the quick menu: probe TCP connection latency and success rates to regional China Telecom, Unicom and Mobile nodes, or start a temporary remote server over SSH. [Quick mode usage](docs/USAGE.en.md#quick-mode)

At the pre-test `[Y/n]` prompt, press Enter or `y` to publish one masked report after testing. Choose `n` for a local run. Online sharing requires no account and offers a NodeSeek-ready share block.

## Report V3 example

[Open the dual-stack report](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb) · Local loopback `--full` measurements. Select **EN** for English.

### Latency and retransmissions

[![IPv4 and IPv6 connection quality and RTT over time](docs/assets/report-v3-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb)

### Bandwidth tests

[![Bidirectional TCP and UDP bandwidth with load RTT for IPv4 and IPv6](docs/assets/report-v3-bandwidth-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb)

## Common options

| Goal | Flags |
| --- | --- |
| Compare several targets | Client `-c IP1,IP2,IP3` |
| Test latency and bandwidth | Add `--full` on both ends |
| Test bandwidth | Client `--speed` with server `-s --full` for load RTT |
| Select one family | Add `-4` or `-6` for a hostname |
| Keep the run local | Client `--no-upload` |

Bandwidth modes require iperf3 on both ends. [More examples and metrics](docs/USAGE.en.md) · [MIT license](LICENSE)
