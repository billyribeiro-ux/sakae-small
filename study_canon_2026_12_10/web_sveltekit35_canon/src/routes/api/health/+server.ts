import { PUBLIC_APP_NAME } from "$app/env/public";
import type { RequestHandler } from "./$types.js";

/** SvelteKit 3.5.2: use standard `Response.json(...)` (never deprecated `json()` from `@sveltejs/kit`). */
export const GET: RequestHandler = () => {
  return Response.json(
    {
      status: "ok",
      app: PUBLIC_APP_NAME,
      checkedAt: new Date().toISOString(),
    },
    {
      headers: {
        "cache-control": "no-store",
      },
    },
  );
};
