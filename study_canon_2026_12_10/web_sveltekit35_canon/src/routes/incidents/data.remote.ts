import { command, form, query, requested } from "$app/server";
import { invalid } from "@sveltejs/kit";
import * as v from "valibot";
import { IncidentFormSchema } from "#lib/validation.ts";

export interface IncidentSummary {
  id: string;
  title: string;
  service: string;
  severity: "sev1" | "sev2" | "sev3";
  notifyOnCall: boolean;
}

const incidentsStore: IncidentSummary[] = [
  {
    id: "inc-01",
    title: "Primary edge cache latency elevated",
    service: "edge-router",
    severity: "sev2",
    notifyOnCall: true,
  },
];

export const listIncidents = query(async (): Promise<IncidentSummary[]> => {
  return [...incidentsStore];
});

export const getIncidentById = query.batch(v.string(), async (ids) => {
  const wanted = new Set(ids);
  const map = new Map(
    incidentsStore.filter((item) => wanted.has(item.id)).map((item) => [item.id, item]),
  );
  return (id) => map.get(id) ?? null;
});

/** SvelteKit 3.5.2: `query.live` streams incremental updates via an async generator. */
export const streamIncidentCount = query.live(async function* () {
  yield incidentsStore.length;
});

export const createIncidentForm = form(IncidentFormSchema, async (data, issue) => {
  if (data.title.toLowerCase().includes("placeholder")) {
    invalid(issue.title("Use a descriptive incident title."));
  }
  const created: IncidentSummary = {
    id: `inc-${String(incidentsStore.length + 1).padStart(2, "0")}`,
    title: data.title,
    service: data.service,
    severity: data.severity,
    notifyOnCall: data.notifyOnCall,
  };
  incidentsStore.unshift(created);
  await requested(listIncidents, 4).refreshAll();
  return created;
});

export const acknowledgeIncident = command(v.string(), async (id) => {
  const found = incidentsStore.find((item) => item.id === id);
  if (!found) {
    return { acknowledged: false, id };
  }
  await requested(listIncidents, 4).refreshAll();
  return { acknowledged: true, id: found.id };
});
