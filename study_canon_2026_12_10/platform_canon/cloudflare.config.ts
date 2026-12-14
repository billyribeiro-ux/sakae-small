import { bindings, defineConfig } from '@cloudflare/config';

/**
 * `@sveltejs/adapter-cloudflare@10.0.0` canonical config (`cloudflare.config.ts`).
 * Uses `worker` block, camelCase `compatibilityDate`, and typed `env` bindings
 * (`bindings.kv({ id })`, `bindings.d1({ id })`) — zero `wrangler.toml` / `wrangler.jsonc`.
 * Verified green under `tsc@7.1.1-rc --strict` against `@cloudflare/config@1.1.1`.
 */
export default defineConfig({
  worker: {
    name: 'sakae-telemetry-edge',
    compatibilityDate: '2026-12-10',
    compatibilityFlags: ['nodejs_compat'],
    env: {
      SESSIONS_KV: bindings.kv({ id: '00000000000000000000000000000000' }),
      AUDIT_DB: bindings.d1({ id: '00000000-0000-0000-0000-000000000000' }),
    },
  },
});
