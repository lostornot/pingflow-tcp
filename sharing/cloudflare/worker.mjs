import {publicChart, publicHtml, publicReport} from "./public-report.mjs";

const maxReportBytes = 8 * 1024 * 1024;
const maxPublicBytes = 4 * 1024 * 1024;
const reportPath = /^\/reports\/([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})(?:\/(ipv4|ipv6)\.svg)?$/;
const publicPath = /^\/r\/([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})(?:\/(ipv4|ipv6)\.svg)?$/;
const reportHeaders = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "private, no-store",
  "Content-Security-Policy": "sandbox allow-scripts allow-downloads; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Robots-Tag": "noindex, nofollow",
};
const imageHeaders = {
  ...reportHeaders,
  "Content-Type": "image/svg+xml; charset=utf-8",
  "Content-Security-Policy": "sandbox; default-src 'none'; frame-ancestors 'none'",
};
const launcherHeaders = {
  "Content-Type": "text/x-shellscript; charset=utf-8",
  "Cache-Control": "public, max-age=300",
  "X-Content-Type-Options": "nosniff",
};
const chartElement = "svg|title|rect|text|line|path|circle";
const chartAttribute = "d|fill|stroke|stroke-width|stroke-linecap|viewBox|width|height|xmlns|x|y|x1|y1|x2|y2|cx|cy|r|font-family|font-size|font-weight|text-anchor";
const chartTag = new RegExp(`<(?:/(?:${chartElement})|(?:${chartElement})(?: (?:${chartAttribute})="[^"<]*")* ?/?)>`, "g");
const hostedReport = new HTMLRewriter().on("#nodeseek-share", {
  element(element) {
    element.setAttribute("data-hosted", "true");
  },
});
const legacyV2Language = 'const language = prefs.get("lang") || ((navigator.language || "").toLowerCase().startsWith("zh") ? "zh" : "en");';

function launcherScript(origin) {
  return `#!/bin/sh
set -eu
export PINGFLOW_LAUNCHER_URL="${origin}"
TMP_ENTRY="$(mktemp)"
trap 'rm -f "$TMP_ENTRY"' EXIT HUP INT TERM
if command -v curl >/dev/null 2>&1; then
  curl -fsSL "https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i" -o "$TMP_ENTRY"
elif command -v wget >/dev/null 2>&1; then
  wget -qO "$TMP_ENTRY" "https://raw.githubusercontent.com/lostornot/pingflow-tcp/main/i"
else
  echo "pingflow launcher: curl or wget is required" >&2
  exit 1
fi
exec sh "$TMP_ENTRY" "$@"
`;
}

async function authorized(request, token) {
  const encoder = new TextEncoder();
  const [received, expected] = await Promise.all([
    crypto.subtle.digest("SHA-256", encoder.encode(request.headers.get("Authorization") ?? "")),
    crypto.subtle.digest("SHA-256", encoder.encode(`Bearer ${token}`)),
  ]);
  return crypto.subtle.timingSafeEqual(received, expected);
}

function error(status, message, headers = {}) {
  return Response.json({ error: message }, { status, headers: { "Cache-Control": "no-store", ...headers } });
}

function chartFromReport(html, family) {
  const marker = `<template id="preview-${family}">`;
  const start = html.indexOf(marker);
  if (start === -1) return null;
  const end = html.indexOf("</template>", start + marker.length);
  if (end === -1) return null;
  const svg = html.slice(start + marker.length, end).trim();
  if (!svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg"') || !svg.endsWith("</svg>")) return null;
  // Share uploads contain HTML. Expose only the static chart markup as an image.
  if (svg.replace(chartTag, "").includes("<") || /(?:fill|stroke)="(?!#[0-9a-f]{6}"|none")/i.test(svg)) return null;
  const measurements = html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/);
  if (measurements) {
    try {
      const report = publicReport(JSON.parse(measurements[1]));
      return publicChart(report, family === "ipv4" ? "IPv4" : "IPv6") ?? svg;
    } catch {
      // Older uploads may contain a chart without V2 measurement data.
    }
  }
  return svg;
}

async function publishMeasurements(request, env, url) {
  if (request.method !== "POST") return error(405, "Use POST", { Allow: "POST" });
  if (!env.PUBLIC_UPLOAD_LIMIT) return error(503, "Public sharing is disabled");
  const contentType = request.headers.get("Content-Type")?.split(";", 1)[0].trim().toLowerCase();
  if (contentType !== "application/json") return error(415, "Expected PingFlow measurement JSON");
  const length = request.headers.get("Content-Length");
  if (!length || !/^[1-9]\d*$/.test(length) || !request.body) return error(411, "Expected a report with a known size");
  if (Number(length) > maxPublicBytes) return error(413, "Report is too large");
  const source = request.headers.get("CF-Connecting-IP") ?? "local";
  if (!(await env.PUBLIC_UPLOAD_LIMIT.limit({ key: source })).success) {
    return error(429, "Too many reports", { "Retry-After": "60" });
  }
  let report;
  try {
    report = publicReport(await request.json());
  } catch {
    return error(400, "Invalid PingFlow measurement data");
  }
  const id = crypto.randomUUID();
  await env.REPORTS.put(`public/${id}`, JSON.stringify(report));
  return Response.json({ url: new URL(`/r/${id}`, url.origin).href },
    { status: 201, headers: { "Cache-Control": "no-store" } });
}

async function readPublicReport(request, bucket, [, id, family]) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return error(405, "Use GET or HEAD", { Allow: "GET, HEAD" });
  }
  const object = await bucket.get(`public/${id}`);
  if (!object) return error(404, "Report not found");
  const report = await object.json();
  if (family) {
    const svg = publicChart(report, family === "ipv4" ? "IPv4" : "IPv6");
    if (!svg) return error(404, "Chart not found");
    return new Response(request.method === "HEAD" ? null : svg, { headers: imageHeaders });
  }
  return new Response(request.method === "HEAD" ? null : publicHtml(report), { headers: reportHeaders });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/" || url.pathname === "/i") {
      if (request.method !== "GET" && request.method !== "HEAD") {
        return error(405, "Use GET or HEAD", { Allow: "GET, HEAD" });
      }
      return new Response(request.method === "HEAD" ? null : launcherScript(url.origin), { headers: launcherHeaders });
    }
    if (url.pathname === "/public-reports") return publishMeasurements(request, env, url);
    const publicMatch = publicPath.exec(url.pathname);
    if (publicMatch) return readPublicReport(request, env.REPORTS, publicMatch);
    if (url.pathname === "/reports") {
      if (request.method !== "POST") return error(405, "Use POST", { Allow: "POST" });
      if (!env.PINGFLOW_UPLOAD_TOKEN) return error(503, "Uploads are disabled");
      if (!(await authorized(request, env.PINGFLOW_UPLOAD_TOKEN))) return error(401, "Invalid upload token");
      const contentType = request.headers.get("Content-Type")?.split(";", 1)[0].trim().toLowerCase();
      if (contentType !== "text/html") return error(415, "Expected an HTML report");
      const length = request.headers.get("Content-Length");
      if (!length || !/^[1-9]\d*$/.test(length) || !request.body) return error(411, "Expected a report with a known size");
      if (Number(length) > maxReportBytes) return error(413, "Report is too large");

      const id = crypto.randomUUID();
      await env.REPORTS.put(`reports/${id}`, request.body);
      const link = new URL(`/reports/${id}`, url.origin).href;
      return Response.json({ url: link }, { status: 201, headers: { "Cache-Control": "no-store" } });
    }

    const match = reportPath.exec(url.pathname);
    if (!match) return error(404, "Report not found");
    const [, id, family] = match;
    const key = `reports/${id}`;
    if (request.method !== "GET" && request.method !== "HEAD") {
      return error(405, "Use GET or HEAD", { Allow: "GET, HEAD" });
    }
    if (family) {
      const report = await env.REPORTS.get(key);
      if (!report || report.size > maxReportBytes) return error(404, "Chart not found");
      const chart = chartFromReport(await report.text(), family);
      if (!chart) return error(404, "Chart not found");
      return new Response(request.method === "HEAD" ? null : chart, { headers: imageHeaders });
    }
    if (request.method === "HEAD") {
      const report = await env.REPORTS.head(key);
      return report ? new Response(null, { headers: reportHeaders }) : new Response(null, { status: 404 });
    }
    const report = await env.REPORTS.get(key);
    if (!report) return error(404, "Report not found");
    // Authenticated V2 reports store HTML snapshots rather than measurement JSON.
    const html = (await report.text()).replace(legacyV2Language,
      'const language = prefs.get("lang") === "en" ? "en" : "zh";');
    return hostedReport.transform(new Response(html, { headers: reportHeaders }));
  },
};
