import { env, waitUntil } from 'cloudflare:workers';
import type { RequestHandler } from '@sveltejs/kit';

/**
 * `@sveltejs/adapter-cloudflare@10.0.0`:
 * Import `env` and `waitUntil` directly from `cloudflare:workers` (zero `platform.env` or `platformProxy`).
 */
export const POST: RequestHandler = async ({ request }) => {
  const payload = await request.json();
  const key = `event:${crypto.randomUUID()}`;
  const kv = (env as Record<string, { put: (k: string, v: string) => Promise<void> }>).SESSIONS_KV;
  if (kv) {
    waitUntil(kv.put(key, JSON.stringify(payload)));
  }
  return Response.json({ accepted: true, key }, { status: 202 });
};
