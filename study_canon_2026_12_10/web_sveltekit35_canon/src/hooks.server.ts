import { building } from "$app/env";
import type { Handle, HandleServerError } from "@sveltejs/kit/hooks";
import { svelteKitHandler } from "better-auth/svelte-kit";
import { auth } from "#lib/server/auth.ts";

/** SvelteKit 3.5.2: hook types live in `@sveltejs/kit/hooks`; `building` comes from `$app/env`. */
export const handle: Handle = async ({ event, resolve }) => {
  return svelteKitHandler({ auth, event, resolve, building });
};

/** SvelteKit 3.5.2: `handleError` receives a discriminated union on `kind: 'app' | 'framework' | 'validation' | 'unknown'`. */
export const handleError: HandleServerError = (input) => {
  const errorId = crypto.randomUUID();
  if (input.kind === "validation") {
    return {
      message: `Input validation failed (${input.issues.length} issue(s), ref=${errorId}).`,
    };
  }
  if (input.kind === "framework") {
    return {
      message: `Request failed (${input.error.status}, ref=${errorId}).`,
    };
  }
  return {
    message: `Unexpected server error (kind=${input.kind}, ref=${errorId}).`,
  };
};
