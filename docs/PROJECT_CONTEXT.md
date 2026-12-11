# PingFlow TCP project context

## Why this project exists

Common network tools may report a low ICMP or TCP-handshake RTT while small
request-response exchanges inside an established TCP connection feel much
slower. PingFlow TCP provides a reproducible way to compare those two phases
without requiring a third-party runtime dependency.

The project is motivated by two practical gaps: predefined carrier benchmark nodes may not reflect the user's own device-to-VPS path, and healthy small/large standalone probes may miss early or intermittent stalls within a sustained TCP flow. The positioning is **Measure your experience, not just the network.** The client/server duration-based workflow is analogous to iPerf3, but measures sequential echo latency instead of throughput. For early-echo diagnosis, `--warmup 0 -v` includes the first measured echo after protocol negotiation; it does not isolate individual TCP segments or negotiation latency.

The core question is:

> After a TCP connection is established, how long does one small request and
> its immediate response actually take?

PingFlow does not claim to measure raw packet loss. TCP hides loss from the
application by retransmitting, so an application-level long tail must be
correlated with TCP information or packet captures before attributing it to
loss.

## Product decisions

### Name and scope

- Public name: **PingFlow TCP**
- Repository: `lostornot/pingflow-tcp`
- Installed command: `pingflow`
- It is a latency and interaction diagnostic, not an ICMP ping replacement or
  bandwidth benchmark.
- It is complementary to iPerf3 and is not affiliated with the ESnet iPerf
  project.

### Address-family behavior

- IPv4 and IPv6 literals are detected automatically.
- Users do not need `-4` or `-6` for literal addresses.
- With a hostname, use the first address per available family by default.
- `-4` and `-6` force hostname resolution to one family.
- `--both` remains compatible with existing commands.

### Server behavior

- `pingflow -s` starts explicit listeners on `0.0.0.0:39001` and `[::]:39001`.
- The IPv6 socket is IPv6-only, avoiding platform-dependent dual-stack socket
  behavior and allowing both listeners to coexist.
- The server remains in the foreground and is designed for temporary
  diagnostic use.
- The foreground server handles `SIGHUP` explicitly so closing its SSH session
  stops the server and releases the listening port.
- Server startup uses an iPerf3-like ruled `Server listening` banner.

### Measurement model

- TCP connection RTT is sampled using repeated new connections.
- Established-flow RTT uses one persistent connection.
- Each measured exchange sends one fixed-size payload and waits for the full
  echo before sending the next.
- Each resolved address starts with 10 TCP connect probes. Each payload runs
  sequential request/response exchanges for 20 seconds with no added pacing delay.
- `-t/--time` controls wall-clock measurement duration. `-n/--count` remains
  available as a mutually exclusive fixed-sample mode.
- Default terminal output reports one-second windows with completed samples,
  average and maximum RTT, the recent peak curve, and telemetry where available.
  Percentiles appear in the final summary.
- `-v` prints every raw request/response RTT sample, while JSON output remains
  free of progress text.
- `-S/--size` is the primary single-payload option. `-l/--length` remains a
  compatibility alias, while `--sizes` runs multiple payload sizes.
- A payload size is the number of application bytes sent and echoed per
  exchange, not a guaranteed TCP segment or IP packet size.
- The client tests both 32 bytes and 1300 bytes by default.
- Warm-up exchanges are excluded from reported statistics.
- The default enables `TCP_NODELAY`.
- Reports include min, median, p95, p99, max, slow-sample rate, failures, and
  the established-versus-connect median gap and ratio.

### Packaging and release

- The executable is a single Python file compatible with Python 3.8+.
- The installer downloads immutable GitHub Release assets and validates the
  program SHA-256 before installation.
- Passing `--run` to the installer downloads, validates, and runs PingFlow from
  a temporary directory without requiring installation or root privileges.
- The short `i` entrypoint uses GitHub Raw. Pin `pingflow` and `pingflow-quick`
  to one immutable source revision and update both SHA-256 checksums when
  preparing a release. The README commands point to the current `i` on `main`.
- A `v*` tag runs tests and publishes `pingflow`, `pingflow-quick`, `install.sh`,
  and `SHA256SUMS`.
- Continuous integration covers Linux and macOS with Python 3.8 and 3.12.

## Stable baseline

Version `v0.2.0` includes:

- IPv4 and IPv6 literal auto-detection;
- simultaneous IPv4 and IPv6 listeners;
- Linux/macOS test matrix;
- latest-Release download URLs;
- SHA-256 validation;
- installation into a temporary directory and `pingflow --version`;
- VPS server and local client can each be downloaded, checksum-validated, and
  run with one command through `install.sh --run`;
- a default client payload of 1300 bytes instead of 32 bytes;
- an explicit `-S/--size` option for one application payload size while
  retaining `-l/--length` compatibility;
- Server mode exits cleanly on SSH hangup, reports occupied ports clearly, and
  prints an iPerf3-like listening banner;
- the default client is time-driven for 20 seconds instead of count-driven for
  300 samples with a 0.2-second post-sample delay;
- requests run continuously but strictly one at a time; `-i/--interval` remains
  available for explicit pacing;
- interactive output uses one-second request/response windows and a compact
  two-line final summary with unambiguous measurement names.

## Version v0.3.0

- Added a minimal jsDelivr-backed `i` entrypoint for shorter VPS and local
  download-and-run commands that do not require user-side GitHub access.
- Added opt-in TCP telemetry over a v2 protocol. The v1 echo protocol remains
  the default, and a v2 client can fall back to v1 with local metrics. Linux and
  macOS counters are read at each endpoint and normalized to ms and bytes.
- A v2 client reads its kernel counters before and after the echo. It polls the
  server after completing the echo, outside the request-response RTT timer.
  Server deltas span adjacent snapshots, so they can include control traffic.
  A missing snapshot yields an unknown delta, even when the echo succeeded.
  Reconnects establish a fresh baseline on the replacement socket.
- Raw JSON and CSV include per-attempt samples. A terminal peak chart and
  self-contained HTML report highlight RTT alongside observed retransmissions.
  Reports compare runs on an elapsed-time axis and export the current chart as SVG.

## Version v0.4.0

- `-c` accepts comma-separated targets. Up to eight targets run concurrently,
  while each target runs its address-family and payload cases in order. Raw
  flow samples keep their case-relative times and record the case's offset
  from the shared run clock. Offline reports also read the earlier JSON schema.
- Normal client runs use v2 telemetry and write HTML, SVG, JSON and CSV together
  in a unique folder. The old advanced flags continue to work. JSON stdout and
  offline report generation keep their explicit output controls.
- An optional share endpoint receives only an anonymized HTML copy after
  terminal consent. The launcher reads program source from stdin, so the prompt
  uses the controlling terminal. The self-hosted Worker authorizes uploads and
  keeps reports in a private R2 bucket behind unlisted URLs.
- `--full` adds an iperf3 bandwidth phase after all echo measurements. `--speed`
  runs only bandwidth. Both test TCP single stream, TCP eight streams and UDP
  one direction at a time over the same resolved target addresses.
- Bandwidth reports use receiver throughput and UDP loss and jitter. Sender
  TCP retransmits remain missing when iperf3 omits the field. Automatic UDP
  pacing is 80% of the same-direction multi-stream TCP result, falling back to
  single stream. The optional iperf3 listener is managed alongside the echo
  listener on a separate port.

## Version v0.5.0

- Telemetry v3 adds the endpoint's outgoing TCP segment count. For each side,
  divide its retransmission delta by the sent-segment delta over the same
  observed windows. The segment count includes ACKs. Keep v2 for older peers,
  and leave the rate unavailable if either count is missing or the denominator
  is zero. The iperf3 sender summary provides a count only.
- Measure load RTT on a separate, paced echo connection in each bandwidth
  stage. Report median, P95 and P99 and compare each to the corresponding
  idle value. Keep only echoes fully within the estimated transfer window.
  `--full` uses its matching quality baseline, and `--speed` tries a short
  idle baseline against the echo port first.
- Shareable HTML and SVG keep the first two IPv4 octets or IPv6 hextets and
  can retain a safe custom label. Build both from allowlisted report fields.
  Raw files retain the original endpoints for analysis. Keep upload opt-in.
- The hosted report copies NodeSeek tab Markdown with one linked static SVG
  per measured family and a link to the single interactive report. The
  Worker serves these charts from the same uploaded HTML in private R2.

## Version v0.5.1

- Default hostname tests include IPv4 and IPv6 in one report when both resolve.
  Single-stack hosts and explicit address literals keep their existing workflow.
- Read the optional saved report endpoint and its token from the user's
  PingFlow config directory. The same report can be shared after the existing
  terminal confirmation without sourcing shell configuration on each run.

## Version v0.6.0

- The public sharing endpoint accepts structured masked measurements without a
  token. The Worker validates fields and renders the interactive report and
  NodeSeek charts. Existing authenticated HTML uploads remain compatible.
- Interactive clients choose sharing before testing, with Yes as the default.
  Automation without a terminal stays local. `--no-upload` skips the prompt.

## Version v0.6.1

- The report template has a responsive, bilingual dashboard and light/dark
  themes. The theme toggle preserves the chart view and selected series.
- Hosted links fall back to selectable text if clipboard access is blocked.
  The project link opens in the current tab under the existing report sandbox.
- Hosted V2 reports default to Chinese. EN switches the current view, and
  both share buttons copy the report URL without display preferences.

## Version v0.6.2

- Online HTML, offline HTML and static SVG reports default to Chinese. The
  interactive HTML reports retain the EN language toggle.
- NodeSeek uses one Chinese image tab per available IP family. Each chart
  includes available upload and download throughput, UDP quality, and loaded
  RTT percentiles with the percentage change from idle.

## Hosted Report V3

- Public `/r/` reports use the V3 template in `sharing/cloudflare/report-v3.html`.
  The Python program generates the standalone HTML used offline and for
  authenticated uploads.
- V3 adds IP-family chart filters, log scaling, P99 guides, and directional
  throughput and loaded RTT cards. The NodeSeek share drawer links to the
  same family-specific Chinese SVGs and canonical report URL.

## Version v0.7.0

- The optional quick program provides a terminal menu, single-host HTTP
  Keep-Alive probes, and SSH orchestration for temporary PingFlow servers.
  SSH cleanup covers startup, the test, and interruptions.
- Public V3 reports identify HTTP Keep-Alive probes and mark remote TCP
  counters as unobservable. The Worker `/i` endpoint bootstraps the GitHub
  Raw launcher used in the READMEs.

## Possible next steps

- Consider a system service installer only if persistent server operation
  becomes a real use case.
- Consider tighter isolation of server-side echo retransmissions if an
  application-level observation window proves too coarse in practice.

These are roadmap ideas, not commitments. Preserve the small, dependency-free
diagnostic core.
