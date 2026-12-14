import { describe, expect, it } from "vite-plus/test";
import { parseIncidentInput } from "./validation.ts";

describe.concurrent("IncidentFormSchema (Valibot 1.6.0 + Vitest 5.1.2)", () => {
  it.concurrent("accepts valid trimmed input and defaults checkbox to false", () => {
    const res = parseIncidentInput({
      title: "Edge cache spike",
      service: "edge-router",
      severity: "sev1",
    });
    expect(res.success).toBe(true);
    if (res.success) {
      expect(res.output.notifyOnCall).toBe(false);
    }
  });

  it.concurrent("rejects leading/trailing whitespace via trimmed() and invalid severity", () => {
    const untrimmed = parseIncidentInput({
      title: "  untidy title  ",
      service: "billing",
      severity: "sev2",
    });
    expect(untrimmed.success).toBe(false);

    const badSeverity = parseIncidentInput({
      title: "Valid title",
      service: "billing",
      severity: "sev9",
    });
    expect(badSeverity.success).toBe(false);
  });

  it.concurrent("preserves password whitespace semantics via nonTrimmed()", () => {
    const res = parseIncidentInput({
      title: "Credential rotation",
      service: "auth-api",
      severity: "sev3",
      notifyOnCall: true,
      _password: " leading-space-pass ",
    });
    expect(res.success).toBe(true);
    if (res.success) {
      expect(res.output._password).toBe(" leading-space-pass ");
    }
  });
});
