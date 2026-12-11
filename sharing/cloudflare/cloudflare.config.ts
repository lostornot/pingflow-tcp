import { bindings, defineConfig } from "cf/config";
import * as entrypoint from "./worker.mjs" with { type: "cf-worker" };

export default defineConfig({
  worker: {
    name: "pingflow-reports",
    entrypoint,
    compatibilityDate: "2026-12-10",
    env: {
      REPORTS: bindings.r2(),
      PINGFLOW_UPLOAD_TOKEN: bindings.secret(),
      PUBLIC_UPLOAD_LIMIT: bindings.rateLimit({ namespace: "317009924", simple: { limit: 6, period: 60 } }),
    },
    observability: {
      enabled: true,
      logs: { invocationLogs: false },
      traces: { enabled: true, headSamplingRate: 0.05 },
    },
  },
});
