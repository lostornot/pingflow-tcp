import assert from "node:assert/strict";
import {test} from "node:test";

globalThis.HTMLRewriter ??= class {
  on() { return this; }
  transform(response) { return response; }
};
const {default: worker} = await import("./worker.mjs");

const origin = "https://reports.example.test";
const reading = (receiver_bps, extra) => ({status: "ok", receiver_bps, ...extra,
  load_rtt: {rtt_ms: {median: 10, p95: 14, p99: 20}, increase_percent: {median: -2.5, p95: 5, p99: 17}}});
const fixture = {
  series: [
    {target: "Demo · 203.0.*.*", family: "IPv4", payload_bytes: 32, completed: 1, duration: 2,
      samples: [{ended_s: 1, rtt_ms: 15}], color: '"><script>unsafe()</script>'},
    {target: "2001:db8::10", family: "IPv6", payload_bytes: 32, completed: 1, duration: 2,
      samples: [{ended_s: 1, rtt_ms: 18, tcp: {client: {retransmissions: 1}}}]},
  ],
  bandwidth: ["IPv4", "IPv6"].map((family, index) => ({family, target: "Target 1", groups: [
    {upload: reading(100e6 + index * 10e6, {sender_retransmissions: 3}), download: reading(120e6)},
    {upload: reading(150e6), download: reading(160e6)},
    {upload: reading(80e6, {loss_percent: 0.2, jitter_ms: 0.8, target_rate_bps: 90e6}), download: reading(70e6)},
  ]})),
  failures: ["private.example 198.51.100.1"],
};

function resource(success = true) {
  const records = new Map();
  return {
    records,
    PUBLIC_UPLOAD_LIMIT: {limit: async () => ({success})},
    REPORTS: {
      put: async (key, value) => { records.set(key, value); },
      get: async key => records.has(key)
        ? {json: async () => JSON.parse(records.get(key)), text: async () => records.get(key)}
        : null,
    },
  };
}

function upload(value, env, contentType = "application/json") {
  const body = typeof value === "string" ? value : JSON.stringify(value);
  const headers = {"Content-Type": contentType, "Content-Length": Buffer.byteLength(body)};
  return worker.fetch(new Request(origin + "/public-reports", {method: "POST", headers, body}), env);
}

test("token-free measurements yield one report and two static image tabs", async () => {
  const env = resource();
  const response = await upload(fixture, env);
  assert.equal(response.status, 201);
  const {url} = await response.json();
  assert.match(url, /\/r\/[\da-f-]{36}$/);
  assert.equal(env.records.size, 1);
  assert.match([...env.records.keys()][0], /^public\//);
  const report = await worker.fetch(new Request(url), env);
  const html = await report.text();
  assert.match(html, /data-hosted="true"/);
  assert.match(html, /id="preview-ipv4"/);
  assert.match(html, /id="preview-ipv6"/);
  assert.doesNotMatch(html, /unsafe\(\)|private\.example|2001:db8::10/);
  for (const family of ["ipv4", "ipv6"]) {
    const image = await worker.fetch(new Request(`${url}/${family}.svg`), env);
    assert.equal(image.status, 200);
    assert.match(image.headers.get("content-type"), /image\/svg\+xml/);
    const svg = await image.text();
    assert.match(svg, /^<svg.*xml:lang="zh-CN".*<path /);
    assert.match(svg, new RegExp(`网络质量报告 · ${family.replace("ipv", "IPv")}`));
    assert.doesNotMatch(svg, new RegExp(family === "ipv4" ? "IPv6" : "IPv4"));
    assert.match(svg, /目标 1.*带宽测试（接收端吞吐量）/);
    assert.match(svg, /TCP 单流（1 路）.*TCP 多流（8 路）.*UDP/);
    assert.match(svg, family === "ipv4" ? /上传 100 Mbps/ : /上传 110 Mbps/);
    assert.match(svg, /下载 120 Mbps/);
    assert.match(svg, /丢包 0\.2% · 抖动 0\.8 ms/);
    assert.match(svg, /目标速率 90 Mbps/);
    assert.equal(svg.match(/负载 RTT（P50\/P95\/P99）10 \/ 14 \/ 20 ms/g)?.length, 6);
    assert.equal(svg.match(/较空载 -2\.5% \/ \+5% \/ \+17%/g)?.length, 6);
  }
});

test("existing authenticated V2 reports get a Chinese default when served", async () => {
  const env = resource();
  const id = "e2d25437-be14-43f1-b91c-6d248047b502";
  const saved = '<script>const language = prefs.get("lang") || ((navigator.language || "").toLowerCase().startsWith("zh") ? "zh" : "en");</script>';
  env.records.set(`reports/${id}`, saved);
  const response = await worker.fetch(new Request(origin + `/reports/${id}`), env);
  assert.equal(response.status, 200);
  assert.match(await response.text(), /prefs\.get\("lang"\) === "en" \? "en" : "zh"/);
  assert.equal(env.records.get(`reports/${id}`), saved);
});

test("saved authenticated V2 images also render from measurements in Chinese", async () => {
  const env = resource();
  const id = "e2d25437-be14-43f1-b91c-6d248047b502";
  const snapshot = '<template id="preview-ipv4"><svg xmlns="http://www.w3.org/2000/svg"><title>Old chart</title></svg></template>';
  const data = JSON.stringify(fixture).replaceAll("<", "\\u003c");
  env.records.set(`reports/${id}`, `${snapshot}<script id="data" type="application/json">${data}</script>`);
  const route = `${origin}/reports/${id}`;
  const image = await worker.fetch(new Request(`${route}/ipv4.svg`), env);
  assert.equal(image.status, 200);
  assert.match(await image.text(), /网络质量报告 · IPv4.*带宽测试.*负载 RTT/);
  assert.equal((await worker.fetch(new Request(`${route}/ipv6.svg`), env)).status, 404);
});

test("public route rejects HTML and invalid reports and enforces the limiter", async () => {
  const env = resource();
  assert.equal((await upload("<script></script>", env, "text/html")).status, 415);
  assert.equal((await upload({series: [], bandwidth: []}, env)).status, 400);
  const oversized = new Request(origin + "/public-reports", {method: "POST", body: "{}",
    headers: {"Content-Type": "application/json", "Content-Length": "4194305"}});
  assert.equal((await worker.fetch(oversized, env)).status, 413);
  assert.equal((await upload(fixture, resource(false))).status, 429);
  assert.equal(env.records.size, 0);
});

test("root and /i routes serve the short-URL launcher script", async () => {
  const env = resource();
  for (const path of ["/", "/i"]) {
    const res = await worker.fetch(new Request(origin + path), env);
    assert.equal(res.status, 200);
    assert.match(res.headers.get("content-type"), /shellscript/);
    const body = await res.text();
    assert.match(body, new RegExp(`PINGFLOW_LAUNCHER_URL="${origin}"`));
    assert.match(body, /https:\/\/raw\.githubusercontent\.com\/lostornot\/pingflow-tcp\/main\/i/);
    assert.match(body, /\nsh "\$TMP_ENTRY" "\$@"\n$/);
  }
});

test("http_keepalive reports are clearly distinguished in SVG charts", async () => {
  const env = resource();
  const keepAliveFixture = {
    measurement_type: "http_keepalive",
    series: [
      {
        measurement_type: "http_keepalive",
        target: "HTTP Keep-Alive Cloudflare · 1.1.*.*",
        family: "IPv4",
        payload_bytes: 96,
        completed: 1,
        duration: 2,
        samples: [{ended_s: 1, rtt_ms: 12}],
      },
    ],
    bandwidth: [],
    failures: [],
  };
  const response = await upload(keepAliveFixture, env);
  assert.equal(response.status, 201);
  const {url} = await response.json();
  const image = await worker.fetch(new Request(`${url}/ipv4.svg`), env);
  assert.equal(image.status, 200);
  const svg = await image.text();
  assert.match(svg, /PingFlow TCP 网络质量报告（HTTP Keep-Alive 探测） · IPv4/);
  assert.match(svg, /HTTP Keep-Alive Cloudflare · 1\.1\.\*\.\*/);
  assert.match(svg, /HTTP Keep-Alive 请求—响应延迟（ms）/);
});


test("domestic TCP connect reports keep failed nodes, recalculate percentiles and render carrier matrix", async () => {
  const env = resource();
  const node = (carrier, values) => ({
    measurement_type: "tcp_connect", region: "北京", carrier, family: "IPv4",
    target: `北京 ${carrier} · 203.0.*.*`, attempted: values.length,
    completed: values.filter(v => v !== null).length, median: 999,
    samples: values.map((v,i)=>({started_s:i,ended_s:i+.1,rtt_ms:v,connection:i+1,outcome:v===null?"timeout":"success"}))
  });
  const input = {measurement_type:"tcp_connect",series:[node("联通",[20,40,null]),node("电信",[null,null])],bandwidth:[],failures:[]};
  const response = await upload(input, env);
  assert.equal(response.status, 201);
  const {url} = await response.json();
  const report = [...env.records.values()].map(JSON.parse)[0];
  assert.equal(report.measurement_type, "tcp_connect");
  assert.equal(report.series[0].median, 30);
  assert.equal(report.series[1].completed, 0);
  const html = await (await worker.fetch(new Request(url), env)).text();
  assert.match(html,/国内三网 · TCP 建连探测/);
  assert.doesNotMatch(html,/TcpQuality|getNodes/);
  const svg = await (await worker.fetch(new Request(url+"/ipv4.svg"),env)).text();
  assert.match(svg,/国内三网 TCP 建连探测/);
  assert.match(svg,/30 \/ 39 \/ 39.8/);
  assert.match(svg,/不可达/);
  assert.match(svg,/统计摘要：/);
  assert.match(svg,/正常: 0/);
  assert.match(svg,/一般: 1/);
  assert.match(svg,/异常: 1/);
  assert.doesNotMatch(svg,/双端重传|TcpQuality|getNodes/);
  const duplicate = {...input,series:[input.series[0],input.series[0]]};
  assert.equal((await upload(duplicate,env)).status,400);
});
