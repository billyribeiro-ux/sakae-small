import * as v from "valibot";

/** Valibot 1.6.0: `trimmed()` / `nonTrimmed()` + checkbox `v.optional(v.boolean(), false)`. */
export const IncidentFormSchema = v.object({
  title: v.pipe(v.string(), v.trimmed(), v.minLength(3), v.maxLength(120)),
  service: v.pipe(v.string(), v.trimmed(), v.minLength(2), v.maxLength(64)),
  severity: v.picklist(["sev1", "sev2", "sev3"]),
  notifyOnCall: v.optional(v.boolean(), false),
  _password: v.optional(v.pipe(v.string(), v.nonTrimmed())),
});

export type IncidentFormInput = v.InferOutput<typeof IncidentFormSchema>;

export function parseIncidentInput(raw: unknown) {
  return v.safeParse(IncidentFormSchema, raw);
}
