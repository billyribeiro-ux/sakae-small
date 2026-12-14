import { AUTH_SECRET } from "$app/env/private";
import { getRequestEvent } from "$app/server";
import { betterAuth } from "better-auth";
import { sveltekitCookies } from "better-auth/svelte-kit";

/** Better Auth 1.7.30: `sveltekitCookies(getRequestEvent)` MUST be the last plugin in `plugins`. */
export const auth = betterAuth({
  secret: AUTH_SECRET,
  emailAndPassword: {
    enabled: true,
  },
  plugins: [sveltekitCookies(getRequestEvent)],
});
