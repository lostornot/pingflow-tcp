# Share PingFlow reports with Cloudflare Workers and R2

The Worker stores standalone HTML in a private R2 bucket and returns an unlisted URL. A bearer token is required to upload. Anyone who has a report URL can view it. The client uploads a separate copy with generic target names after interactive consent. Raw JSON and CSV stay on the client.

## Run locally

Use a Node.js version supported by Cloudflare CLI 1.0. Install the optional tooling in this directory and set `PINGFLOW_UPLOAD_TOKEN` in an untracked `.dev.vars` file. The Worker is separate from the Python program.

```sh
cd sharing/cloudflare
npm install
npx cf dev --host 127.0.0.1 --port 8787
```

Use the same `PINGFLOW_UPLOAD_TOKEN` in the client environment. Set `PINGFLOW_UPLOAD_URL` to the local Worker URL with `/reports` appended, for example `http://127.0.0.1:8787/reports`. Run a normal client test from a terminal and answer `y` at the share prompt. The local R2 binding uses simulated storage.

## Deploy your own endpoint

From this directory, sign in to your account with `npx cf auth login`. The default `REPORTS` binding lets `cf deploy` provision a dedicated bucket. To use an existing private bucket, set its name with `bindings.r2({ name: "your-bucket" })`. Keep direct public access to the bucket disabled.

Put `PINGFLOW_UPLOAD_TOKEN` in a local JSON secrets file and pass that file to `npx cf deploy --secrets-file /path/to/secrets.json`. Configure clients with the resulting HTTPS origin plus `/reports` and the same token. Keep the secrets file outside version control. Use an R2 lifecycle policy on the `reports/` prefix if you want old shares to expire automatically.
