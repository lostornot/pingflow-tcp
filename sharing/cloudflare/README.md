# Share PingFlow reports with Cloudflare Workers and R2

The public `/public-reports` endpoint accepts PingFlow measurement JSON without a bearer token. It validates fields, stores the masked measurements under `public/` in private R2, and renders Report V3 HTML and family-specific SVG under `/r/<id>`. `PUBLIC_UPLOAD_LIMIT` enables and rate-limits the public endpoint per source within each Cloudflare location.

The separate `/reports` endpoint still accepts standalone HTML with an upload token. Previously shared URLs keep working. For either endpoint, the interactive client asks before running and uploads only if sharing was selected. Raw files stay on the client.

In Report V3, open **NodeSeek 分享** and choose **复制为 NodeSeek 格式**. It copies Markdown with one tab per measured IP family, a Chinese SVG in each tab, and the full report link. The charts include available bandwidth and loaded RTT. For authenticated V2 reports, `/reports/<id>/ipv4.svg` and `/reports/<id>/ipv6.svg` render the Chinese chart from stored measurements. Older uploads can still serve the embedded chart when it is available.

## Run locally

Use a Node.js version supported by Cloudflare CLI 1.0. Install the optional tooling in this directory and set `PINGFLOW_UPLOAD_TOKEN` in an untracked `.dev.vars` file. The Worker is separate from the Python program.

```sh
cd sharing/cloudflare
npm install
npm run build:template
npx cf dev --host 127.0.0.1 --port 8787
```

Run the client with `--upload-url http://127.0.0.1:8787/public-reports` and choose Yes at the test prompt. The local R2 binding uses simulated storage. To test the authenticated endpoint, use `/reports` and the matching `PINGFLOW_UPLOAD_TOKEN`.

## Deploy your own endpoint

From this directory, sign in to your account with `npx cf auth login`. The default `REPORTS` binding lets `cf deploy` provision a dedicated bucket. To use an existing private bucket, set its name with `bindings.r2({ name: "your-bucket" })`. Keep direct public access to the bucket disabled.

Generate the report template with `npm run build:template` before deploying. Put `PINGFLOW_UPLOAD_TOKEN` in a local JSON secrets file and pass it to `npx cf deploy --secrets-file /path/to/secrets.json`. Keep the secrets file outside version control. Use the resulting HTTPS origin plus `/public-reports` for token-free sharing, or `/reports` with the matching token for authenticated sharing.

## Save sharing settings on a client

Create `~/.config/pingflow/share.json` with permissions `600` and replace both example values. When `XDG_CONFIG_HOME` is set, use the `pingflow/share.json` file under that directory.

```json
{
  "url": "https://your-worker.example/reports",
  "token": "YOUR_UPLOAD_TOKEN"
}
```

Run the client normally. Select Yes before the test to upload the combined results. Use `--no-upload` to skip the prompt. An authenticated endpoint passed on the command line or in the environment uses `PINGFLOW_UPLOAD_TOKEN` from the environment.
