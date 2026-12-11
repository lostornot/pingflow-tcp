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

## 为什么需要 PingFlow？

### 1. 测自己的路径，而不是别人的测速成绩

VPS 到预设运营商节点很快，不代表它与你所在地区、运营商和设备之间的连接也快。不同端点可能经过不同路由，遇到不同拥塞。PingFlow 把使用者放进测试链路：在自己的设备运行客户端，在 VPS 运行服务端。

### 2. 测持续交互，而不是单次探测

有时候，小包、大包的独立探测结果都很好，但真正建立 TCP 连接后，第一次、第二次应用数据交互，甚至后续某一次交互仍可能卡顿。问题不只是包的大小，还可能与连接内交互的时序有关。

![大小包独立探测与同一条 TCP 长连接内连续交互对比；早期和间歇性卡顿为示意](docs/assets/continuous-flow.svg)

PingFlow 借鉴 iPerf3 的客户端—服务端持续测试方式。它每次只发送一个请求，等待完整回显，再继续下一次交互。默认每种负载连续测试 20 秒，每秒展示平均和最大 RTT，结束时统计 P95/P99 等长尾指标。

如果怀疑连接初期存在卡顿，可以这样测试：

```sh
pingflow -c VPS_IP --warmup 0 --sizes 32,1300 -v
```

关闭默认的三次预热，将协议协商后的第一次回显纳入测量，并显示逐次交互结果。这里测量的是完整应用层请求—响应，并非逐个 TCP 包，不能单独定位字面意义上的第一、第二个 TCP 段或协议协商耗时；需要逐包归因时，应结合抓包。

![TCP 握手与持久连接内请求响应延迟对比；示例数据，非实测](docs/assets/latency-comparison.svg)

### 适用场景

- **VPS 选型与验收：** 从自己真正会使用的设备和网络出发测试。
- **排查偶发卡顿：** 不只看握手和中位数，关注连续交互与长尾。
- **IPv4 / IPv6 对比：** 采用一致的应用负载和测试参数。

它不是 ICMP Ping，也不测带宽；它与 iPerf3 互补，而不是替代 iPerf3。

| 工具 | 主要测量对象 | 典型测量视角 |
| --- | --- | --- |
| ICMP Ping | ICMP 往返延迟 | 可达性与路径延迟 |
| TCP Ping | TCP 建连耗时 | 连接建立阶段 |
| iPerf3 | 持续吞吐量及带宽 | 两个指定端点的传输能力 |
| [TcpQuality（TQ）](https://github.com/ibsgss/TcpQuality) | 全国三网多节点 TCP 探测、回程识别及可选测速/重传测试 | VPS 与运营商测速节点的线路视角 |
| **PingFlow TCP** | **TCP 建连 + 长连接内连续请求响应 RTT、P95/P99 和长尾** | **自己的设备与 VPS 之间的交互延迟** |

**TQ 与 PingFlow 的区别：** TQ 更适合快速了解 VPS 到各地区、各运营商的线路质量，标准探测使用 SYN，支持指定 IP 包长；PingFlow 则更适合在自己的客户端与 VPS 之间，直接测量已建立 TCP 长连接内的应用数据回显延迟，并统计 P50、P95、P99 和慢样本比例。TQ 还提供可选测速及国际互联重传测试。PingFlow 可以同时记录被测连接的双端重传计数和回显延迟。两者互补，IP 包长与应用负载大小、SYN 探测延迟与请求响应 RTT 不能直接等同。

> **安全提示：** 服务端没有身份认证或加密。仅在测试期间允许可信客户端访问 TCP 39001；测试结束后停止服务并撤销临时防火墙规则。不要长期暴露公网。

## 功能

- 分别报告 TCP 建连 RTT 与已建立连接内的 request-response RTT
- 同时支持 IPv4 与 IPv6
- 一个服务端进程可同时监听 `0.0.0.0` 和 `[::]`
- 默认测试 32 B 和 1300 B，也支持自定义负载大小
- 默认每种负载测试 20 秒，每秒显示一次区间结果和 RTT 峰值曲线
- 报告 min、median、p95、p99、max、长尾率和失败率
- 默认启用 `TCP_NODELAY`
- 支持双端 TCP 指标、终端曲线、原始 JSON/CSV 和可导出 SVG 的离线 HTML 报告
- 单文件实现，仅依赖 Python 3 标准库

## 快速开始：一行下载并运行

无需预先安装，也无需 `sudo`。下面的短入口通过 jsDelivr 下载固定版本的 PingFlow 并
校验 SHA-256（入口脚本本身来自 main，执行前可先查看 [源码](i)），用户侧下载过程不需要连接 GitHub。

在 VPS 上一行下载并启动服务端：

```bash
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -s
```

在本地一行下载、校验并运行客户端（将 `VPS_IP` 替换为 VPS 的 IPv4、
IPv6 或域名）：

```bash
curl -fsSL https://cdn.jsdelivr.net/gh/lostornot/pingflow-tcp@main/i | sh -s -- -c VPS_IP
```

两条命令都会使用临时目录，运行结束后自动清理，不会把 `pingflow` 安装
到系统中。VPS 服务端在前台运行，按 `Ctrl+C` 停止。

## 一键安装

Linux 和 macOS：

```bash
curl -fsSL https://github.com/lostornot/pingflow-tcp/releases/latest/download/install.sh | sudo sh
```

安装脚本会校验 Release 中 `pingflow` 文件的 SHA-256。若希望先检查安装
脚本，可以先下载再执行：

```bash
curl -fsSL https://github.com/lostornot/pingflow-tcp/releases/latest/download/install.sh -o install-pingflow.sh
less install-pingflow.sh
sudo sh install-pingflow.sh
```

要求：Python 3.8 或更高版本，以及 `curl` 或 `wget`。

## 使用

### VPS 服务端

默认同时监听 IPv4 和 IPv6 的 TCP 39001 端口：

```bash
pingflow -s
```

只监听 IPv4 或 IPv6：

```bash
pingflow -s -4
pingflow -s -6
```

如果服务器启用了防火墙，需要临时允许测试端口，例如：

```bash
sudo ufw allow 39001/tcp
```

服务端默认在前台运行，按 `Ctrl+C` 停止。关闭启动它的 SSH 会话时，
服务端也会响应 `SIGHUP` 停止并释放监听端口。如果使用上面的“一行下载
并运行”命令，停止后临时文件也会自动删除。

如果提示 `TCP port 39001 is already in use`，说明已有 PingFlow 或其他
程序占用了该端口，可先在 VPS 上确认占用进程：

```bash
sudo ss -ltnp 'sport = :39001'
```

### 客户端

直接传入 IPv4 或 IPv6 地址时，PingFlow 会自动识别地址族，不需要
`-4` 或 `-6`：

```bash
pingflow -c 203.0.113.10
pingflow -c 2001:db8::10
```

不指定 `-S/--size` 或 `--sizes` 时，按顺序测试 **32 B 和 1300 B**。
指定单一负载大小：

```bash
pingflow -c 203.0.113.10 -S 32
pingflow -c 203.0.113.10 --size 1300
```

这里的负载大小是每次测量时客户端发送、服务端原样回显的应用数据字节数。
例如 `-S 1300` 表示发送 1300 B 并接收 1300 B 回显。它不是 TCP 段或
IP 包的固定大小；TCP 仍可根据路径和系统状态拆分、合并或重传这些数据。
原有的 `-l/--length` 继续作为兼容别名。

IPv6 命令行地址不需要方括号。

可用 `--sizes` 指定其他负载组合，例如：

```bash
pingflow -c 203.0.113.10 --sizes 64,512,1300
```

每个目标地址默认先进行 10 次 TCP 建连探测。随后为每种负载各建立一条 TCP 连接，连续测试
20 秒。每次都必须完整收到服务端回显后才发送下一次请求，不并发发送，
请求之间默认不额外等待。测试过程中每秒显示该秒内实际完成的样本数、
平均 RTT 和最大 RTT：

```text
[Request/Response RTT]   0.00-  1.00 sec    18/18   samples  avg 48.20 ms  max 55.31 ms
[Request/Response RTT]   1.00-  2.00 sec    19/19   samples  avg 47.85 ms  max 52.62 ms
```

p95 和 p99 只在测试结束时计算。最终摘要分别列出建连、回显和 TCP 指标。以下为建连与回显的模拟输出：

```text
[TCP Connect] 10/10  median/p95=47.20/50.10 ms  errors=0
[Request/Response RTT] 372/375  median/p95/p99/max=48.10/53.20/61.40/68.30 ms  timeouts=3  errors=0
```

修改测试时间：

```bash
pingflow -c 203.0.113.10 -t 10
```

需要固定样本数时使用 `-n/--count`，它与 `-t/--time` 互斥：

```bash
pingflow -c 203.0.113.10 -n 100
```

`-v` 会显示每一条原始 request-response RTT。若需要主动降低采样频率，
可用 `-i/--interval` 在每次完成后增加等待时间；默认值为 `0`。

传入域名时，默认使用系统解析器返回的首选地址。只有需要强制地址族或
同时比较两种地址族时才使用 `-4`、`-6` 或 `--both`：

```bash
pingflow -c example.com -4
pingflow -c example.com -6
pingflow -c example.com --both --sizes 32,1300
```

复现较长测试：

```bash
pingflow -c 203.0.113.10 \
  --time 60 \
  --connect-count 20 \
  --timeout 1.5 \
  --sizes 32,1300
```

JSON 输出：

```bash
pingflow -c 203.0.113.10 -n 100 -J
```

查看全部参数：

```bash
pingflow --help
```

### 一键测评与对比报告

在每台 VPS 上运行 `pingflow -s`，客户端只需传入目标地址：

```bash
pingflow -c 203.0.113.10
pingflow -c 203.0.113.10,203.0.113.20,2001:db8::10
```

最多同时测 8 个目标，每个目标内部串行测 32 B 和 1300 B。所有线路使用同一个计时起点。终端显示最近 40 个区间的 RTT 峰值和双端重传增量。结束时会在 `pingflow-reports/` 下新建一个时间戳目录，保存 `report.html`、`chart.svg`、`samples.json` 和 `samples.csv`。个别目标失败时，报告仍会保存其他目标的结果。

Linux 使用 `TCP_INFO`，macOS 使用 `TCP_CONNECTION_INFO`。`-i 1` 会在每次采样及遥测结束后再等待一秒。

| 指标 | 口径 |
| --- | --- |
| TCP Retransmissions | 各端重传次数，以及重传次数占相同窗口内发出 TCP 段数的百分比。发送段数包含 ACK。 |
| SRTT | 各端内核平滑 RTT，单位 ms，可与应用回显 RTT 并列查看。 |
| CWND | 各端发送拥塞窗口，单位 B。Linux 使用 `snd_cwnd × snd_mss`。 |
| Reconnects | 首次成功握手之后，重新建立持久连接的次数。 |

客户端完成回显后，在同一连接上查询服务端快照。查询的耗时在应用 RTT 计时
结束后发生，每次多一次串行往返，因此会降低持续采样频率。客户端重传增量来自
回显开始前和结束后的快照。服务端增量来自前后两次服务端快照，可能包含两次
回显之间的控制流量，且超时或断开时可能缺失。`n/a`、JSON 的 `null` 和 CSV
空值表示不可用或未观测到该计数。分母缺失或为零时，重传率显示为 `n/a`。连接旧服务端时，客户端可回退到 v2 获取服务端重传次数，或回退到 v1 并采集本机指标。

原始数据中的 `server_observed_from_s` 和 `server_observed_to_s` 是客户端
收到对应快照时的相对时间，可用于核对重传归属的采样窗口。

用浏览器直接打开 `report.html` 即可离线查看。勾选线路控制显示，使用
**Zoom** 和 **Position** 缩放或移动时间窗口。红圈和下方事件带标记观测到重传
增量的样本。悬停、点按或使用方向键查看对应 RTT、双端重传、SRTT 和 CWND。
**Download SVG** 导出当前可见的线路及时间范围。高密度序列在图中保留代表点，完整记录可在原始文件中查看。

`--no-tcp-info`、`--no-chart`、`--no-report` 可分别关闭对应默认功能。`--output-dir` 指定报告根目录。`--html`、`--svg`、`--json-file`、`--csv` 可指定各文件路径。`-J` 保留机器可读输出，只有指定存档目录或具体文件时才写盘。`-J --raw` 在标准输出中附带原始样本。仍可用 `pingflow --report a.json b.json --html comparison.html --svg comparison.svg` 合并历史测试。

### 长连接与带宽一起测

带宽模式使用独立安装的 [iperf3](https://software.es.net/iperf/)，客户端和 VPS 均需安装。基础模式仍只需要 Python。VPS 上运行 `pingflow -s --full` 同时启动回显和 iperf3，或运行 `pingflow -s --speed` 只启动 iperf3。已有 iperf3 服务端也可以直接使用。默认回显使用 TCP 39001，iperf3 使用 TCP 和 UDP 5201。测试时只向可信客户端开放所需端口，完成后停止服务并撤销临时防火墙规则。

| 客户端命令 | 测试内容 | 单地址默认用时 |
| --- | --- | --- |
| `pingflow -c VPS_IP` | TCP 建连、32 B 和 1300 B 长连接 | 约 40 秒，加上建连和预热 |
| `pingflow -c VPS_IP --full` | 先测连接质量，再测带宽 | 约 100 秒，加上建连和预热 |
| `pingflow -c VPS_IP --speed` | 测带宽，有回显时同时测负载 RTT | 约 60 秒，加上建连和短空载采样 |

使用上面的一行启动命令时，可在服务端和客户端命令末尾添加 `--full` 或 `--speed`。带宽阶段按 TCP 单流、TCP 八流、UDP 单流的顺序进行。每项分别测上传和下载，默认每个方向 10 秒。`--full` 先完成所有目标的空载基线，再逐台、逐方向跑带宽。

跑带宽时，PingFlow 另开一条回显连接，每次回显后等待 100 ms。每个阶段只统计完整落在估算流量窗口内的回显，展示中位数、P95、P99，以及各自相对空载的变化。`--full` 优先使用相同目标的 32 B 空载结果，`--speed` 会尝试先采集约两秒的空载基线。VPS 用 `-s --full` 提供回显。只有 iperf3 时仍能测速，负载 RTT 显示为 `n/a`。

UDP 每个方向默认按对应方向 TCP 八流接收吞吐的 80% 发包。八流结果不可用时采用单流结果，两者都不可用时跳过该方向的 UDP。`--udp-rate 150M` 可为双向指定速率，`--speed-time 5` 可把每个带宽阶段缩短到 5 秒。仅测带宽时也可用 `-t` 设置阶段时长。`--iperf-port` 可修改端口。

所有模式均自动生成报告。带宽图使用接收端吞吐，TCP 重传使用发送端计数，UDP 使用接收端的丢包与抖动。iperf3 的发送端摘要缺少 TCP 发送段数，带宽阶段的重传率显示为 `n/a`。原始 JSON 保留 iperf3 输出和负载回显样本。

### 分享在线报告

HTML 和 SVG 在客户端遮住目标地址的后半部分，例如 `203.0.*.*` 和 `2001:db8:*:*:*:*:*:*`。手动标签使用文字、数字、空格、下划线和连字符时，可显示在掩码地址旁。原始 JSON 和 CSV 仍保留完整目标地址。

配置 `PINGFLOW_UPLOAD_URL` 或传入 `--upload-url URL` 后，交互式客户端会在测试结束时询问是否上传，直接回车选择 No。确认后上传脱敏的单文件 HTML。任何取得分享链接的人都可查看。`--no-upload` 可关闭询问。[Cloudflare Workers＋R2 后端配置](sharing/cloudflare/README.md)

打开在线报告，点击 **复制为 NodeSeek 格式**，把 Markdown 粘贴进 NodeSeek 发帖编辑器。每个已测的 IP 协议栈占一个图片标签页，正文末尾附完整报告链接。用双栈域名加 `--both`，或在同一个 `-c` 中列出 IPv4 和 IPv6 地址，就能生成一份双栈报告。

## 如何解读

正常情况（示例）：

```text
[TCP Connect] median:           50 ms
[Request/Response RTT] median:  51 ms
```

握手与连接内交互延迟基本一致。

疑似握手包与普通数据包处理不同：

```text
[TCP Connect] median:           50 ms
[Request/Response RTT] median: 170 ms
```

如果中位数正常，但 p99 或 max 偶尔跳到数百毫秒，则代表存在真实长尾。
这可能来自丢包重传、链路排队、Wi-Fi、本机调度或代理处理。

重传标记与 RTT 尖峰重叠，表示该样本附近的观测窗口内发生了重传。可结合重传
方向、SRTT 和 CWND 缩小排查范围。若要确定个别报文的丢失或重传时刻，可以
结合两端抓包。应用层 RTT 和重传计数不能直接换算为原始丢包率。

## 协议说明

客户端建立 TCP 连接后：

1. 协商协议版本与固定 payload 长度；
2. 完成若干次不计入结果的预热交互；
3. 每次只发送一个请求；
4. 等待服务端完整回显后再发送下一次请求；
5. 默认不增加额外等待，连续串行采样 20 秒；
6. 使用单调高精度时钟测量每次完整 request-response RTT。

回显服务端只接受 PingFlow 协议，payload 上限为 1 MiB，且响应大小与请求
大小相同。UDP 测试使用单独的 iperf3 监听服务。

服务端保留 v1 回显协议。客户端默认优先协商 v2，`--no-tcp-info` 可强制使用 v1。v2 保留同样
的回显负载格式，在握手时附带首份快照，并在每次回显收完后接受一个字节的查询，
返回定长快照。服务端在协商完成后使用同一条连接提供回显和快照。

## 安全提示

PingFlow 服务端没有身份认证或加密。建议仅在测试期间开放端口，完成后
停止服务并删除临时防火墙规则：

```bash
sudo ufw delete allow 39001/tcp
```

## 与 iPerf3 的区别

iPerf3 主要测量最大可达带宽、吞吐和相关网络性能；PingFlow 专注于
一条已建立 TCP 连接中的小型 request-response 延迟。两者互补，
PingFlow 与 ESnet iPerf 项目无关。

## 开发

运行测试：

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
