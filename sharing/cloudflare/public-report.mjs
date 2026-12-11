import template from "./report-template.mjs";

const families = ["IPv4", "IPv6"];
const colors = ["#006c66", "#3d51aa", "#8f3974", "#78520e", "#3f742c", "#62409d"];
const transportRows = [
  ["TCP single stream", "tcp", "TCP 单流（1 路）"],
  ["TCP 8 streams", "tcp", "TCP 多流（8 路）"],
  ["UDP", "udp", "UDP"],
];
const percentiles = ["median", "p95", "p99"];
const directions = ["upload", "download"];
const targetPattern = /^(?:[\p{L}\p{N} _-]{1,50} · )?(?:(?:\d{1,3}\.){2}\*\.\*|(?:[\da-f]{1,4}:){2}\*(?::\*){5}|Target \d{1,3})(?: \(\d{1,3}\))?$/u;

function numeric(value, signed = false) {
  return typeof value === "number" && Math.abs(value) < 1e20 && (signed || value >= 0) ? value : null;
}

function numbers(record, keys, signed = false) {
  return Object.fromEntries(keys.map(key => [key, numeric(record?.[key], signed)]));
}

function tcp(record) {
  return record == null ? null : Object.fromEntries(["client", "server"].map(side => [side, numbers(record[side],
    ["retransmissions", "retransmission_percent", "srtt_ms", "cwnd_bytes", "observed_samples"])]));
}

function identity(item) {
  if (!families.includes(item?.family)) throw new Error("invalid family");
  const {family, target} = item;
  return [family, typeof target === "string" && targetPattern.test(target) ? target : "Target"];
}

function samples(items) {
  if (!Array.isArray(items) || items.length > 900) throw new Error("invalid sample count");
  let previous = 0;
  return items.map(item => {
    const point = numbers(item, ["rtt_ms", "connection", "started_s", "ended_s", "server_observed_from_s", "server_observed_to_s"]);
    if (point.ended_s === null || point.ended_s < previous) throw new Error("invalid sample time");
    previous = point.ended_s;
    return {...point, tcp: tcp(item?.tcp), reconnect: item?.reconnect === true,
      telemetry_error: item?.telemetry_error === true,
      outcome: ["success", "timeout", "error"].includes(item?.outcome) ? item.outcome : "error"};
  });
}

function stage(record) {
  const load = record?.load_rtt;
  const loadRtt = numbers(load, ["attempted_samples", "completed_samples"]);
  for (const key of ["rtt_ms", "baseline_rtt_ms", "increase_ms", "increase_percent"]) {
    if (load?.[key] != null) loadRtt[key] = numbers(load[key], percentiles, key.startsWith("increase_"));
  }
  return {
    ...numbers(record, ["target_rate_bps", "receiver_bps", "sender_retransmissions", "loss_percent", "jitter_ms"]),
    status: ["ok", "error", "skipped"].includes(record?.status) ? record.status : null,
    load_rtt: loadRtt,
  };
}

export function publicReport(input) {
  if (!Array.isArray(input?.series) || input.series.length > 80 ||
      !Array.isArray(input?.bandwidth) || input.bandwidth.length > 40) throw new Error("invalid report");
  const series = input.series.map((item, index) => {
    const [family, target] = identity(item);
    const size = numeric(item.payload_bytes);
    const completed = numeric(item.completed);
    if (size === null || !Number.isInteger(size) || size < 1 || size > 1048576) throw new Error("invalid payload size");
    const entry = {
      ...numbers(item, ["p99", "median", "connect", "reconnects", "attempted", "duration"]),
      label: `${target} / ${family} / ${size} B`,
      legend: `${size} B ${family} ${target}`,
      description: `${completed ?? 0} samples`,
      family, completed, samples: samples(item.samples), tcp: tcp(item.tcp),
      decimated: item.decimated === true, color: colors[index % colors.length],
    };
    if (item.measurement_type === "http_keepalive") {
      entry.measurement_type = "http_keepalive";
    }
    return entry;
  });
  const bandwidth = input.bandwidth.map(item => {
    const [family, target] = identity(item);
    const groups = transportRows.map(([label, transport], index) => {
      const row = Array.isArray(item.groups) ? item.groups[index] : null;
      return {label, transport, upload: stage(row?.upload), download: stage(row?.download)};
    });
    return {label: `${target} / ${family}`, family, groups};
  });
  if (!series.some(item => item.completed > 0) &&
      !bandwidth.some(item => item.groups.some(row => directions.some(key => row[key].status === "ok")))) {
    throw new Error("no measurements");
  }
  const failures = Array.isArray(input.failures) && input.failures.length ? ["Some tests did not complete."] : [];
  const report = {series, bandwidth, failures};
  if (input.measurement_type === "http_keepalive") {
    report.measurement_type = "http_keepalive";
  }
  return report;
}

function hasFamily(report, family) {
  return report.series.some(item => item.family === family) || report.bandwidth.some(item => item.family === family);
}

export function publicHtml(report) {
  const markers = families.filter(family => hasFamily(report, family))
    .map(family => `<span id="preview-${family.toLowerCase()}" hidden></span>`).join("");
  const data = JSON.stringify(report).replaceAll("<", "\\u003c");
  return template.replace("<!-- data -->", () => data).replace("<!-- previews -->", () => markers)
    .replace('id="nodeseek-share"', 'id="nodeseek-share" data-hosted="true"');
}

const xml = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const metric = (value, suffix = "") => value == null ? "无数据" : Number(value.toPrecision(4)).toString() + suffix;
const targetInChinese = label => label.replace(/(^| · )Target(?= (?:\d+ \/|\/))/, "$1目标");

export function publicChart(report, family) {
  if (!hasFamily(report, family)) return null;
  const series = report.series.filter(item => item.family === family);
  const bandwidth = report.bandwidth.filter(item => item.family === family);
  const parts = [];
  const text = (value, x, y, size = 15) => parts.push(`<text x="${x}" y="${y}" font-size="${size}">${xml(value)}</text>`);
  const isKeepAlive = report.measurement_type === "http_keepalive" ||
    (series.length > 0 && series.every(item => item.measurement_type === "http_keepalive"));
  const title = isKeepAlive
    ? `PingFlow TCP 网络质量报告（HTTP Keep-Alive 探测） · ${family}`
    : `PingFlow TCP 网络质量报告 · ${family}`;
  text(title, 42, 45, 29);
  let row = 79;
  for (const item of series) {
    const retrans = side => `${metric(item.tcp?.[side]?.retransmissions)} (${metric(item.tcp?.[side]?.retransmission_percent, "%")})`;
    parts.push(`<rect x="42" y="${row - 12}" width="8" height="13" fill="${item.color}"/>`);
    text(`${targetInChinese(item.label)} · 中位延迟 ${metric(item.median, " ms")} · P99 ${metric(item.p99, " ms")}`, 59, row);
    text(`重传 · 客户端 ${retrans("client")} / 服务端 ${retrans("server")}`, 59, row + 19, 13);
    row += 45;
  }
  if (series.length) {
    const graph = {left: 66, right: 946, top: row + 16, bottom: row + 208};
    let maxRtt = 0, end = 0;
    for (const {samples: points} of series) {
      for (const point of points) {
        maxRtt = Math.max(maxRtt, point.rtt_ms ?? 0);
        end = Math.max(end, point.ended_s);
      }
    }
    maxRtt ||= 1;
    end ||= 1;
    text(isKeepAlive ? "HTTP Keep-Alive 请求—响应延迟（ms）" : "请求—响应延迟（ms）", graph.left, graph.top - 6, 13);
    for (let i = 0; i <= 4; i++) {
      const y = graph.bottom - (graph.bottom - graph.top) * i / 4;
      parts.push(`<line x1="${graph.left}" x2="${graph.right}" y1="${y}" y2="${y}" stroke="#c4d2cd"/>`);
      text(metric(maxRtt * i / 4), 12, y + 4, 11);
    }
    for (const item of series) {
      let path = "", move = true, connection, markers = "";
      for (const sample of item.samples) {
        if (sample.rtt_ms == null) {
          move = true;
          continue;
        }
        const x = graph.left + (graph.right - graph.left) * sample.ended_s / end;
        const y = graph.bottom - (graph.bottom - graph.top) * sample.rtt_ms / maxRtt;
        const start = move || connection !== sample.connection;
        path += `${start ? "M" : "L"}${x.toFixed(2)},${y.toFixed(2)}${start ? "h.01" : ""}`;
        if ((sample.tcp?.client?.retransmissions || 0) + (sample.tcp?.server?.retransmissions || 0) > 0) {
          markers += `<circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="3" fill="none" stroke="#b03023"/>`;
        }
        connection = sample.connection;
        move = false;
      }
      parts.push(`<path d="${path}" fill="none" stroke="${item.color}" stroke-width="1.6"/>`, markers);
    }
    text(`0–${metric(end, " 秒")} · 红圈表示观测到的重传`, graph.left, graph.bottom + 19, 13);
    row = graph.bottom + 58;
  }
  for (const item of bandwidth) {
    text(`${targetInChinese(item.label)} · 带宽测试（接收端吞吐量）`, 42, row, 18);
    for (const [groupIndex, group] of item.groups.entries()) {
      row += 30;
      text(transportRows[groupIndex][2], 42, row);
      for (const [index, direction] of directions.entries()) {
        const reading = group[direction], x = 237 + index * 370;
        const bps = reading.receiver_bps;
        text(`${direction === "upload" ? "上传" : "下载"} ${metric(bps == null ? null : bps / 1e6, " Mbps")}`, x, row);
        const quality = group.transport === "udp"
          ? `丢包 ${metric(reading.loss_percent, "%")} · 抖动 ${metric(reading.jitter_ms, " ms")}`
          : `发送端重传 ${metric(reading.sender_retransmissions)}`;
        text(quality, x, row + 18, 12);
        const rate = group.transport === "udp" ? reading.target_rate_bps : null;
        if (rate != null) text(`目标速率 ${metric(rate / 1e6, " Mbps")}`, x, row + 35, 12);
        const loadRow = row + (rate == null ? 35 : 52);
        const stats = percentiles.map(key => metric(reading.load_rtt.rtt_ms?.[key]));
        if (reading.load_rtt.rtt_ms) {
          const changes = percentiles.map(key => {
            const value = reading.load_rtt.increase_percent?.[key];
            return (value > 0 ? "+" : "") + metric(value, "%");
          });
          text(`负载 RTT（P50/P95/P99）${stats.join(" / ")} ms`, x, loadRow, 12);
          text(`较空载 ${changes.join(" / ")}`, x, loadRow + 17, 12);
        } else {
          text("负载 RTT 无数据", x, loadRow, 12);
        }
      }
      row += group.transport === "udp" ? 74 : 57;
    }
    row += 40;
  }
  const height = row + 12;
  return `<svg xmlns="http://www.w3.org/2000/svg" xml:lang="zh-CN" width="980" height="${height}" viewBox="0 0 980 ${height}"><title>${title}</title><rect width="980" height="${height}" fill="#f8fbfa"/><g font-family="system-ui,'PingFang SC','Microsoft YaHei','Noto Sans CJK SC',sans-serif" fill="#172525">${parts.join("")}</g></svg>`;
}
