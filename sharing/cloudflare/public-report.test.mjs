import assert from "node:assert/strict";
import {test} from "node:test";

globalThis.HTMLRewriter ??= class {
  on() { return this; }
  transform(response) { return response; }
};
const {default: worker} = await import("./worker.mjs");

const origin = "https://reports.example.test";
const fixture = {
  series: [
    {target: "Demo · 203.0.*.*", family: "IPv4", payload_bytes: 32, completed: 1, duration: 2,
      samples: [{ended_s: 1, rtt_ms: 15}], color: '"><script>unsafe()</script>'},
    {target: "2001:db8::10", family: "IPv6", payload_bytes: 32, completed: 1, duration: 2,
      samples: [{ended_s: 1, rtt_ms: 18, tcp: {client: {retransmissions: 1}}}]},
  ],
  bandwidth: [],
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
    assert.match(image.headers.get("content-type"), /image\/svg\+xml/);
    assert.match(await image.text(), /^<svg.*<path /);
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
