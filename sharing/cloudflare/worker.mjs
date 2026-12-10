const maxReportBytes = 8 * 1024 * 1024;
const reportId = /^\/reports\/([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/;
const reportHeaders = {
  "Content-Type": "text/html; charset=utf-8",
  "Cache-Control": "private, no-store",
  "Content-Security-Policy": "sandbox allow-scripts allow-downloads; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Robots-Tag": "noindex, nofollow",
};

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

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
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

    const match = reportId.exec(url.pathname);
    if (!match) return error(404, "Report not found");
    const key = `reports/${match[1]}`;
    if (request.method === "HEAD") {
      const report = await env.REPORTS.head(key);
      return report ? new Response(null, { headers: reportHeaders }) : new Response(null, { status: 404 });
    }
    if (request.method !== "GET") return error(405, "Use GET or HEAD", { Allow: "GET, HEAD" });
    const report = await env.REPORTS.get(key);
    return report ? new Response(report.body, { headers: reportHeaders }) : error(404, "Report not found");
  },
};
