# PingFlow TCP

Measure TCP connection setup and persistent request-response latency from your device to a VPS. One report compares IPv4, IPv6, tail latency, retransmissions, and optional bandwidth.

[简体中文](README.md) · [Usage guide and mirrors](docs/USAGE.en.md) · [Releases](https://github.com/lostornot/pingflow-tcp/releases)

## Quick start

Use Bash or Zsh on Linux or macOS with Python 3.8+ and curl.

```bash
# VPS
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -s

# Client
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -c VPS_HOST
```

Replace `VPS_HOST` with the address or hostname of your VPS. A hostname uses the first resolved address in each available family. Allow only trusted test clients on TCP 39001 and press Ctrl+C to stop the server when finished.

At the pre-test `[Y/n]` prompt, press Enter or `y` to publish one masked report after testing. Choose `n` for a local run. Online sharing requires no account and offers a NodeSeek-ready share block.

## Report V2 example

[Open the dual-stack report](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb#lang=en&theme=light) · Local loopback `--full` measurements

### Latency and retransmissions

[![IPv4 and IPv6 connection quality and RTT over time](docs/assets/report-v2-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb#lang=en&theme=light)

### Bandwidth tests

[![Bidirectional TCP and UDP bandwidth with load RTT for IPv4 and IPv6](docs/assets/report-v2-bandwidth-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb#lang=en&theme=light)

## Common options

| Goal | Flags |
| --- | --- |
| Compare several targets | Client `-c IP1,IP2,IP3` |
| Test latency and bandwidth | Add `--full` on both ends |
| Test bandwidth | Client `--speed` with server `-s --full` for load RTT |
| Select one family | Add `-4` or `-6` for a hostname |
| Keep the run local | Client `--no-upload` |

Bandwidth modes require iperf3 on both ends. [More examples and metrics](docs/USAGE.en.md) · [MIT license](LICENSE)
