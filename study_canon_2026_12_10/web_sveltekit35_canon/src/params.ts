import { defineParams } from "@sveltejs/kit/params";
import * as v from "valibot";

/** SvelteKit 3.5.2: `defineParams` accepts Standard Schemas (Valibot) or matcher functions returning parsed value | undefined. */
export const params = defineParams({
  slug: v.pipe(v.string(), v.regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/)),
  incidentId: (value: string) => (/^inc-\d{2,}$/.test(value) ? value : undefined),
});
