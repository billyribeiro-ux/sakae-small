import { defineEnvVars } from "@sveltejs/kit/env";
import * as v from "valibot";

export const variables = defineEnvVars({
  DATABASE_URL: {
    schema: v.optional(v.string(), "postgres://localhost:5432/sakae"),
  },
  AUTH_SECRET: {
    schema: v.optional(v.string(), "dev-secret-change-in-production-32bytes"),
  },
  PUBLIC_APP_NAME: {
    schema: v.optional(v.string(), "Sakae Telemetry"),
    public: true,
  },
});
