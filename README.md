# PingFlow TCP

**测你的真实体验，而不只是线路指标。**

PingFlow TCP 是一款轻量级端到端网络质量测评工具，面向自己的设备与 VPS 之间的真实连接。

[English](README.en.md) · [使用手册](docs/USAGE.zh-CN.md) · [版本下载](https://github.com/lostornot/pingflow-tcp/releases)

## 为什么需要 PingFlow TCP？

- **测速节点很快，不代表你用起来很快。** 直接测试自己的设备、运营商和 VPS 之间的实际路径，避免用其他地区的测速结果代替自己的体验。
- **Ping 很低，不代表长连接不卡。** 对比 TCP 建连与持续请求—响应延迟，默认测 32 B 和 1300 B 两种应用负载，通过 P95/P99、延迟曲线、双端重传和重连记录发现偶发卡顿。
- **带宽跑得满，不代表交互体验好。** 可选测 TCP 单流、8 流和 UDP 的双向吞吐量，观察重传、UDP 丢包与抖动，并对比空载和负载下的延迟（Bufferbloat）。

与 Ping、TCPing、NodeQuality、TcpQuality 和 iperf3 互补：从**自己的实际连接**出发，把连接质量、带宽与可分享的可视化报告放在一起。基础测试仅需 Python 标准库，无需安装。

## 一键运行

Linux 或 macOS，使用 Bash 或 Zsh，需要 Python 3.8+ 和 curl。GitHub Raw 启动器下载同一版本的程序并校验 SHA-256。

```bash
# 在 VPS 上运行
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -s

# 在自己的设备上运行
bash <(curl -fsSL https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i) -c VPS_HOST
```

把 `VPS_HOST` 换成 VPS 的域名或 IP。域名默认测试解析到的 IPv4 和 IPv6，各取一个地址。TCP 39001 仅向可信测试客户端开放，测完按 Ctrl+C 停止服务。

省略参数可打开快速菜单。单机模式默认探测国内七个代表地区的电信、联通、移动节点（IPv4/IPv6 建连 RTT 和成功率），也可通过已有 SSH 登录临时启动远端服务端。[快速模式用法](docs/USAGE.zh-CN.md#快速模式)

开测前的 `[Y/n]` 提示默认选择上传。回车或输入 `y`，测完会生成一份脱敏在线报告。输入 `n` 则仅在本机测试。报告默认中文，网页可切换 EN。在线分享无需账号，可一键复制为 NodeSeek 格式，IPv4 和 IPv6 各有一张中文图。

## V3 示例报告

[打开双栈在线报告](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb) · 本机回环 `--full` 实测

NodeSeek 分享图 · [IPv4](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb/ipv4.svg) · [IPv6](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb/ipv6.svg)

### 延迟与重传

[![IPv4 与 IPv6 的连接质量、重传和 RTT 曲线](docs/assets/report-v3-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb)

### 带宽测试

[![IPv4 与 IPv6 的 TCP 单流、多流和 UDP 双向测速及负载 RTT](docs/assets/report-v3-bandwidth-zh.png)](https://pingflow-reports.applehelpinca-asr.workers.dev/r/78759215-7913-47e8-aa2f-44d1b94b31bb)

## 常用选项

| 场景 | 参数 |
| --- | --- |
| 多个目标同屏对比 | 客户端使用 `-c IP1,IP2,IP3` |
| 测连接质量和双向带宽 | 服务端与客户端都加 `--full` |
| 仅测带宽 | 客户端加 `--speed`，服务端使用 `-s --full` 可同时测负载 RTT |
| 限定地址族 | 域名测试加 `-4` 或 `-6` |
| 仅在本机测试 | 客户端加 `--no-upload` |

带宽测试需要两端都安装 iperf3。[参数示例与报告说明](docs/USAGE.zh-CN.md) · [MIT 许可证](LICENSE)
