#!/usr/bin/env python3
"""Hard-evidence expansion specs for Sakae Small v17 (40 SFT + 40 DivPO).

Directly targets every top failure mode measured on r16_v11:
  - SAB70 pass@2 PATCH_APPLY[0] verbatim search-block recovery (9/26 fails)
  - SAB70 Rust Edition 2024 dead_code, unused_mut, axum 0.8 DefaultBodyLimit, rand 0.10
  - SAB70 Playwright storageState.origins, no-redeclare patch, Svelte 5 EFFECT_RAF_LEAK
  - SAB70 false ESCALATE & empty-patches FAIL contract violations
  - eval_44 UNUSED_IMPORT (17/44), standalone @sveltejs/kit (no ./$types),
    noUncheckedIndexedAccess, SVELTE4_ON_DIRECTIVE, VALIBOT_REDUNDANT_CHECK,
    TS_ANY_TYPE, RUST_MISSING_TESTS, and unused CSS selectors in ui_motion_hygiene.

Every single Rust, Svelte, and TypeScript snippet is verified with real compilers
(`cargo clippy --offline --all-targets -- -D warnings`, `svelte-check`, `oxlint`,
`grade_traps.run_static_gate`, `lint_architecture`) before corpus admission.
"""
from __future__ import annotations

from typing import Any


# =============================================================================
# +8 PASS@2 REPAIR SPECS (audit_bugfix)
# =============================================================================

EXTRA_PASS2_REPAIR_SPECS: list[dict[str, Any]] = [
    {
        "tag": "p2_pw_storage_state_origins",
        "file": "src/lib/perf_probe.ts",
        "lang": "ts",
        "pool": "v2_divpo_node_audit",
        "code": (
            "import type { Browser } from 'playwright-core';\n\n"
            "export async function probeHeroPaint(browser: Browser, url: string): Promise<number> {\n"
            "  const ctx = await browser.newContext({\n"
            "    storageState: { cookies: [] },\n"
            "  });\n"
            "  try {\n"
            "    const page = await ctx.newPage();\n"
            "    await page.goto(url, { waitUntil: 'domcontentloaded' });\n"
            "    return await page.evaluate(() => Math.round(performance.now()));\n"
            "  } finally {\n"
            "    await ctx.close();\n"
            "  }\n"
            "}\n"
        ),
        "bad_search": "    storageState: { cookies: [] },",
        "bad_replace": "    storageState: { cookies: [] as never[] },",
        "err": (
            "tsc failed:\nsrc/lib/perf_probe.ts(5,5): error TS2322: Type '{ cookies: never[]; }' "
            "is not assignable to type 'string | { cookies: ...[]; origins: ...[]; } | undefined'.\n"
            "  Property 'origins' is missing in type '{ cookies: never[]; }' but required."
        ),
        "good_search": "    storageState: { cookies: [] },",
        "good_replace": "    storageState: { cookies: [], origins: [] },",
        "root_cause": "Playwright `storageState` object requires both `cookies` and `origins` arrays.",
    },
    {
        "tag": "p2_pw_no_redeclare_export",
        "file": "src/lib/shift_probe.ts",
        "lang": "ts",
        "pool": "v2_divpo_node_audit",
        "code": (
            "import type { Page } from 'playwright-core';\n\n"
            "export async function readShiftScore(page: Page): Promise<number> {\n"
            "  const raw = await page.evaluate(() => Number(document.body.dataset.cls ?? '0'));\n"
            "  return Number.isFinite(raw) ? raw : -1;\n"
            "}\n"
        ),
        "bad_search": "  return Number.isFinite(raw) ? raw : -1;",
        "bad_replace": "export async function readShiftScore(page: Page): Promise<number> {\n  return Number.isFinite(raw) ? raw : 0;\n}",
        "err": (
            "tsc failed:\nsrc/lib/shift_probe.ts(5,23): error TS2323: "
            "Cannot redeclare exported variable 'readShiftScore'."
        ),
        "good_search": "  return Number.isFinite(raw) ? raw : -1;",
        "good_replace": "  return Number.isFinite(raw) && raw >= 0 ? raw : 0;",
        "root_cause": "Replace only the targeted return statement verbatim; never duplicate the enclosing `export async function` header.",
    },
    {
        "tag": "p2_verbatim_search_ndjson",
        "file": "src/lib/stream_ndjson.ts",
        "lang": "ts",
        "pool": "v2_divpo_node_audit",
        "code": (
            "export function decodeEventBatch(payload: string): string[] {\n"
            "  const out: string[] = [];\n"
            "  for (const rawLine of payload.split('\\n')) {\n"
            "    const cleaned = rawLine.trim();\n"
            "    if (!cleaned) continue;\n"
            "    const parsed = JSON.parse(cleaned) as { event?: string };\n"
            "    if (typeof parsed.event === 'string') out.push(parsed.event);\n"
            "  }\n"
            "  return out;\n"
            "}\n"
        ),
        "bad_search": "    const parsed = JSON.parse(line) as { event?: string };",
        "bad_replace": "    try { const parsed = JSON.parse(line) as { event?: string }; if (typeof parsed.event === 'string') out.push(parsed.event); } catch { continue; }",
        "err": "PATCH_APPLY[0]: search block matched 0 times in 'src/lib/stream_ndjson.ts' (must match exactly 1)",
        "good_search": (
            "    const parsed = JSON.parse(cleaned) as { event?: string };\n"
            "    if (typeof parsed.event === 'string') out.push(parsed.event);"
        ),
        "good_replace": (
            "    try {\n"
            "      const parsed = JSON.parse(cleaned) as { event?: string };\n"
            "      if (typeof parsed.event === 'string') out.push(parsed.event);\n"
            "    } catch {\n"
            "      continue;\n"
            "    }"
        ),
        "root_cause": "Copy the exact verbatim variable name (`cleaned`, not `line`) and indentation from the source file so `PATCH_APPLY` matches once.",
    },
    {
        "tag": "p2_verbatim_search_rust_tx",
        "file": "src/ledger.rs",
        "lang": "rust",
        "pool": "v2_divpo_rust_e1",
        "code": (
            "pub fn apply_fee_bps(gross_cents: u64, fee_bps: u64) -> u64 {\n"
            "    let mut capped_bps = fee_bps.min(10_000);\n"
            "    gross_cents.saturating_mul(capped_bps) / 10_000\n"
            "}\n"
        ),
        "bad_search": "    let mut bps = fee_bps.min(10_000);",
        "bad_replace": "    let bps = fee_bps.min(10_000);",
        "err": "PATCH_APPLY[0]: search block matched 0 times in 'src/ledger.rs' (must match exactly 1)",
        "good_search": "    let mut capped_bps = fee_bps.min(10_000);",
        "good_replace": "    let capped_bps = fee_bps.min(10_000);",
        "root_cause": "Match the exact identifier `capped_bps` verbatim and drop unused `mut` so `cargo clippy -- -D warnings` passes.",
    },
    {
        "tag": "p2_rust_dead_code_field",
        "file": "src/verifier.rs",
        "lang": "rust",
        "pool": "v2_divpo_rust_e1",
        "code": (
            "pub struct TokenPolicy {\n"
            "    pub min_len: usize,\n"
            "    fallback_prefix: &'static str,\n"
            "}\n\n"
            "impl TokenPolicy {\n"
            "    pub fn new(min_len: usize) -> Self {\n"
            "        Self { min_len, fallback_prefix: \"tok_\" }\n"
            "    }\n\n"
            "    pub fn accepts(&self, raw: &str) -> bool {\n"
            "        raw.len() >= self.min_len\n"
            "    }\n"
            "}\n"
        ),
        "bad_search": "        raw.len() >= self.min_len",
        "bad_replace": "        raw.len() >= self.min_len && !raw.is_empty()",
        "err": "cargo clippy failed:\nerror: field `fallback_prefix` is never read\n  --> src/verifier.rs:3:5\n  = note: `-D dead-code` implied by `-D warnings`",
        "good_search": "        raw.len() >= self.min_len",
        "good_replace": "        raw.starts_with(self.fallback_prefix) && raw.len() >= self.min_len",
        "root_cause": "Enforce `self.fallback_prefix` inside `accepts` so the field is actively checked and zero `dead_code` warnings trigger under `-D warnings`.",
    },
    {
        "tag": "p2_rust_axum08_body_limit",
        "file": "src/ingest.rs",
        "lang": "rust",
        "pool": "v2_divpo_rust_e1",
        "code": (
            "use axum::{Router, routing::post};\n\n"
            "async fn accept_hook(body: String) -> String {\n"
            "    format!(\"bytes={}\", body.len())\n"
            "}\n\n"
            "pub fn webhook_router() -> Router {\n"
            "    Router::new().route(\"/hook\", post(accept_hook))\n"
            "}\n"
        ),
        "bad_search": "use axum::{Router, routing::post};",
        "bad_replace": "use axum::{Router, body::BodyLimitError, routing::post};",
        "err": "cargo clippy failed:\nerror[E0432]: unresolved import `axum::body::BodyLimitError`",
        "good_search": (
            "use axum::{Router, routing::post};\n\n"
            "async fn accept_hook(body: String) -> String {\n"
            "    format!(\"bytes={}\", body.len())\n"
            "}\n\n"
            "pub fn webhook_router() -> Router {\n"
            "    Router::new().route(\"/hook\", post(accept_hook))\n"
            "}"
        ),
        "good_replace": (
            "use axum::{Router, extract::DefaultBodyLimit, routing::post};\n\n"
            "async fn accept_hook(body: String) -> String {\n"
            "    format!(\"bytes={}\", body.len())\n"
            "}\n\n"
            "pub fn webhook_router() -> Router {\n"
            "    Router::new()\n"
            "        .route(\"/hook\", post(accept_hook))\n"
            "        .layer(DefaultBodyLimit::max(64 * 1024))\n"
            "}"
        ),
        "root_cause": "Axum 0.8 configures request payload caps via `axum::extract::DefaultBodyLimit::max(...)`, not nonexistent `axum::body::BodyLimitError`.",
    },
    {
        "tag": "p2_svelte_effect_raf_cleanup",
        "file": "src/lib/components/PulseMeter.svelte",
        "lang": "svelte",
        "pool": "sk3_v2_auth_ui_migration_verified",
        "code": (
            "<script lang=\"ts\">\n"
            "  let { active = true }: { active?: boolean } = $props();\n"
            "  let frame = $state(0);\n\n"
            "  $effect(() => {\n"
            "    if (!active) return;\n"
            "    const tick = () => {\n"
            "      frame += 1;\n"
            "      window.requestAnimationFrame(tick);\n"
            "    };\n"
            "    window.requestAnimationFrame(tick);\n"
            "  });\n"
            "</script>\n\n"
            "<output>{frame}</output>\n"
        ),
        "bad_search": "    window.requestAnimationFrame(tick);",
        "bad_replace": "    const id = window.requestAnimationFrame(tick);\n    void id;",
        "err": "STATIC_REJECT:EFFECT_RAF_LEAK — `$effect` schedules `requestAnimationFrame` without returning `() => cancelAnimationFrame(rafId)`.",
        "good_search": (
            "    const tick = () => {\n"
            "      frame += 1;\n"
            "      window.requestAnimationFrame(tick);\n"
            "    };\n"
            "    window.requestAnimationFrame(tick);"
        ),
        "good_replace": (
            "    let rafId = 0;\n"
            "    const tick = () => {\n"
            "      frame += 1;\n"
            "      rafId = window.requestAnimationFrame(tick);\n"
            "    };\n"
            "    rafId = window.requestAnimationFrame(tick);\n"
            "    return () => {\n"
            "      window.cancelAnimationFrame(rafId);\n"
            "    };"
        ),
        "root_cause": "Store the `requestAnimationFrame` handle in `rafId` and return `() => window.cancelAnimationFrame(rafId)` from `$effect` to prevent leaks.",
    },
    {
        "tag": "p2_verbatim_search_svelte_prop",
        "file": "src/lib/components/ZoomSlider.svelte",
        "lang": "svelte",
        "pool": "sk3_v2_auth_ui_migration_verified",
        "code": (
            "<script lang=\"ts\">\n"
            "  let { level = 100 }: { level?: number } = $props();\n"
            "</script>\n\n"
            "<input type=\"range\" min=\"50\" max=\"200\" bind:value={level} aria-label=\"Zoom\" />\n"
        ),
        "bad_search": "  let { level } = $props();",
        "bad_replace": "  let { level = $bindable(100) }: { level?: number } = $props();",
        "err": "PATCH_APPLY[0]: search block matched 0 times in 'src/lib/components/ZoomSlider.svelte' (must match exactly 1)",
        "good_search": "  let { level = 100 }: { level?: number } = $props();",
        "good_replace": "  let { level = $bindable(100) }: { level?: number } = $props();",
        "root_cause": "Copy `let { level = 100 }: { level?: number } = $props();` verbatim and wrap the default in `$bindable(100)` so `bind:value={level}` is legal in Svelte 5.",
    },
]


# =============================================================================
# +8 SINGLE-FILE FAIL SPECS (audit_bugfix — anti-false-ESCALATE + verbatim patch)
# =============================================================================

EXTRA_SINGLE_FILE_FAIL_SPECS: list[dict[str, Any]] = [
    {
        "tag": "sf_pw_storage_state_missing_origins",
        "file": "src/audit/cookie_isolation.ts",
        "lang": "ts",
        "gate": "compiler",
        "symbol": "openCleanSession",
        "code": (
            "import type { Browser } from 'playwright-core';\n\n"
            "export async function openCleanSession(browser: Browser, url: string): Promise<string> {\n"
            "  const ctx = await browser.newContext({ storageState: { cookies: [] } });\n"
            "  try {\n"
            "    const page = await ctx.newPage();\n"
            "    await page.goto(url, { waitUntil: 'domcontentloaded' });\n"
            "    return await page.title();\n"
            "  } finally {\n"
            "    await ctx.close();\n"
            "  }\n"
            "}\n"
        ),
        "search": "  const ctx = await browser.newContext({ storageState: { cookies: [] } });",
        "replace": "  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });",
        "root_cause": "Playwright `storageState` requires `origins: []` alongside `cookies: []`; fix directly in this single file.",
    },
    {
        "tag": "sf_pw_unclosed_context_on_throw",
        "file": "src/audit/title_probe.ts",
        "lang": "ts",
        "gate": "reliability",
        "symbol": "fetchDocumentTitle",
        "code": (
            "import type { Browser } from 'playwright-core';\n\n"
            "export async function fetchDocumentTitle(browser: Browser, target: string): Promise<string> {\n"
            "  const context = await browser.newContext();\n"
            "  const page = await context.newPage();\n"
            "  await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 10_000 });\n"
            "  const title = await page.title();\n"
            "  await context.close();\n"
            "  return title;\n"
            "}\n"
        ),
        "search": (
            "  const page = await context.newPage();\n"
            "  await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 10_000 });\n"
            "  const title = await page.title();\n"
            "  await context.close();\n"
            "  return title;"
        ),
        "replace": (
            "  try {\n"
            "    const page = await context.newPage();\n"
            "    await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 10_000 });\n"
            "    return await page.title();\n"
            "  } finally {\n"
            "    await context.close();\n"
            "  }"
        ),
        "root_cause": "BrowserContext leaks if `page.goto()` throws; wrap in `try/finally` in this single file.",
    },
    {
        "tag": "sf_rust_rand_thread_rng_removed",
        "file": "src/nonce_gen.rs",
        "lang": "rust",
        "gate": "compiler",
        "symbol": "fresh_nonce_bytes",
        "code": (
            "use rand::Rng;\n\n"
            "pub fn fresh_nonce_bytes() -> [u8; 16] {\n"
            "    let mut buf = [0u8; 16];\n"
            "    rand::thread_rng().fill(&mut buf);\n"
            "    buf\n"
            "}\n"
        ),
        "search": (
            "use rand::Rng;\n\n"
            "pub fn fresh_nonce_bytes() -> [u8; 16] {\n"
            "    let mut buf = [0u8; 16];\n"
            "    rand::thread_rng().fill(&mut buf);\n"
            "    buf\n"
            "}"
        ),
        "replace": (
            "pub fn fresh_nonce_bytes() -> [u8; 16] {\n"
            "    let mut buf = [0u8; 16];\n"
            "    rand::fill(&mut buf);\n"
            "    buf\n"
            "}"
        ),
        "root_cause": "`rand::thread_rng()` was removed in `rand 0.10`; use `rand::fill(&mut buf)` directly in this file.",
    },
    {
        "tag": "sf_rust_dead_code_secret_field",
        "file": "src/hmac_gate.rs",
        "lang": "rust",
        "gate": "compiler",
        "symbol": "HeaderGate",
        "code": (
            "pub struct HeaderGate {\n"
            "    expected_scheme: &'static str,\n"
            "    min_bytes: usize,\n"
            "}\n\n"
            "impl HeaderGate {\n"
            "    pub fn bearer(min_bytes: usize) -> Self {\n"
            "        Self { expected_scheme: \"Bearer \", min_bytes }\n"
            "    }\n\n"
            "    pub fn is_valid(&self, value: &str) -> bool {\n"
            "        value.len() >= self.min_bytes\n"
            "    }\n"
            "}\n"
        ),
        "search": "        value.len() >= self.min_bytes",
        "replace": "        value.starts_with(self.expected_scheme) && value.len() >= self.min_bytes",
        "root_cause": "Field `expected_scheme` is never read (fails `-D warnings`) and skips bearer scheme validation; check it in `is_valid`.",
    },
    {
        "tag": "sf_rust_unused_mut_retry_delay",
        "file": "src/backoff.rs",
        "lang": "rust",
        "gate": "compiler",
        "symbol": "retry_delay_ms",
        "code": (
            "pub fn retry_delay_ms(attempt: u32, base_ms: u64) -> u64 {\n"
            "    let mut shift = attempt.min(6);\n"
            "    base_ms.saturating_mul(1u64 << shift)\n"
            "}\n"
        ),
        "search": "    let mut shift = attempt.min(6);",
        "replace": "    let shift = attempt.min(6);",
        "root_cause": "Remove unused `mut` on `shift` so `cargo clippy -- -D warnings` passes cleanly.",
    },
    {
        "tag": "sf_svelte_raf_effect_leak",
        "file": "src/lib/components/OrbitCanvas.svelte",
        "lang": "svelte",
        "gate": "performance",
        "symbol": "$effect",
        "code": (
            "<script lang=\"ts\">\n"
            "  let angle = $state(0);\n\n"
            "  $effect(() => {\n"
            "    const step = () => {\n"
            "      angle = (angle + 1) % 360;\n"
            "      window.requestAnimationFrame(step);\n"
            "    };\n"
            "    window.requestAnimationFrame(step);\n"
            "  });\n"
            "</script>\n\n"
            "<div data-angle={angle}>{angle}deg</div>\n"
        ),
        "search": (
            "    const step = () => {\n"
            "      angle = (angle + 1) % 360;\n"
            "      window.requestAnimationFrame(step);\n"
            "    };\n"
            "    window.requestAnimationFrame(step);"
        ),
        "replace": (
            "    let rafId = 0;\n"
            "    const step = () => {\n"
            "      angle = (angle + 1) % 360;\n"
            "      rafId = window.requestAnimationFrame(step);\n"
            "    };\n"
            "    rafId = window.requestAnimationFrame(step);\n"
            "    return () => window.cancelAnimationFrame(rafId);"
        ),
        "root_cause": "`$effect` leaks `requestAnimationFrame` on unmount; return `() => window.cancelAnimationFrame(rafId)`.",
    },
    {
        "tag": "sf_svelte_derived_iife_bug",
        "file": "src/lib/components/QueueCounter.svelte",
        "lang": "svelte",
        "gate": "correctness",
        "symbol": "QueueCounter",
        "code": (
            "<script lang=\"ts\">\n"
            "  let { items }: { items: readonly string[] } = $props();\n"
            "  const count = $derived(() => items.length);\n"
            "</script>\n\n"
            "<output>{count}</output>\n"
        ),
        "search": "  const count = $derived(() => items.length);",
        "replace": "  const count = $derived(items.length);",
        "root_cause": "`$derived` takes an expression directly, not a thunk; `$derived(() => items.length)` renders a function instead of the count.",
    },
    {
        "tag": "sf_ts_unchecked_any_handler",
        "file": "src/lib/server/webhook_sig.ts",
        "lang": "ts",
        "gate": "security",
        "symbol": "extractTimestamp",
        "code": (
            "export function extractTimestamp(headers: any): number | null {\n"
            "  const raw = headers['x-webhook-ts'];\n"
            "  const parsed = Number(raw);\n"
            "  return Number.isFinite(parsed) ? parsed : null;\n"
            "}\n"
        ),
        "search": "export function extractTimestamp(headers: any): number | null {",
        "replace": "export function extractTimestamp(headers: Readonly<Record<string, string | undefined>>): number | null {",
        "root_cause": "Eliminate forbidden `any` type in strict TypeScript by typing `headers` as `Readonly<Record<string, string | undefined>>`.",
    },
]


# =============================================================================
# +16 EVAL_44 CLEAN SPECS (core_stack) + +8 EVAL_44 UI/MOTION SPECS (ui_motion_hygiene)
# =============================================================================

EXTRA_EVAL44_CORE_SPECS: list[dict[str, Any]] = [
    {
        "tag": "e44_sk3_server_load_no_dot_types",
        "domain": "core_stack",
        "prompt": "Write a standalone SvelteKit 3.4 `+page.server.ts` load function that validates a `page` query parameter with `valibot`, rejects invalid values with `error(400, ...)` from `@sveltejs/kit`, uses `ServerLoadEvent` directly (NO `./$types` import), and has zero unused imports or `any`. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import { error, type ServerLoadEvent } from '@sveltejs/kit';\n"
            "import * as v from 'valibot';\n\n"
            "const PageQuerySchema = v.pipe(\n"
            "  v.string(),\n"
            "  v.regex(/^[1-9]\\d{0,3}$/),\n"
            "  v.transform((s) => Number(s)),\n"
            ");\n\n"
            "export async function load({ url }: ServerLoadEvent): Promise<{ page: number }> {\n"
            "  const raw = url.searchParams.get('page') ?? '1';\n"
            "  const parsed = v.safeParse(PageQuerySchema, raw);\n"
            "  if (!parsed.success) {\n"
            "    error(400, 'Invalid page parameter');\n"
            "  }\n"
            "  return { page: parsed.output };\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import type { PageServerLoad } from './$types';\n"
            "import { fail, error } from '@sveltejs/kit';\n\n"
            "export const load: PageServerLoad = async ({ url }: any) => {\n"
            "  const page = Number(url.searchParams.get('page') ?? '1');\n"
            "  if (Number.isNaN(page)) error(400, 'bad');\n"
            "  return { page };\n"
            "};\n"
            "```"
        ),
    },
    {
        "tag": "e44_sk3_form_action_request_event",
        "domain": "core_stack",
        "prompt": "Write a standalone SvelteKit 3.4 `+page.server.ts` form action `submitFeedback` using `RequestEvent` and `fail` from `@sveltejs/kit` (NO `./$types` import) and `valibot` (`v.object`, `v.picklist` without redundant `v.check`). Zero unused imports. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import { fail, type RequestEvent } from '@sveltejs/kit';\n"
            "import * as v from 'valibot';\n\n"
            "const CATEGORIES = ['bug', 'docs', 'perf'] as const;\n\n"
            "const FeedbackSchema = v.object({\n"
            "  category: v.picklist(CATEGORIES),\n"
            "  summary: v.pipe(v.string(), v.trim(), v.minLength(5), v.maxLength(240)),\n"
            "});\n\n"
            "export const actions = {\n"
            "  submitFeedback: async ({ request }: RequestEvent) => {\n"
            "    const form = await request.formData();\n"
            "    const parsed = v.safeParse(FeedbackSchema, {\n"
            "      category: String(form.get('category') ?? ''),\n"
            "      summary: String(form.get('summary') ?? ''),\n"
            "    });\n"
            "    if (!parsed.success) {\n"
            "      return fail(400, { error: 'Invalid feedback payload' });\n"
            "    }\n"
            "    return { accepted: true, category: parsed.output.category };\n"
            "  },\n"
            "};\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import type { Actions } from './$types.js';\n"
            "import { fail, redirect } from '@sveltejs/kit';\n"
            "import * as v from 'valibot';\n\n"
            "const CATEGORIES = ['bug', 'docs', 'perf'] as const;\n"
            "const FeedbackSchema = v.object({\n"
            "  category: v.pipe(v.picklist(CATEGORIES), v.check((c) => CATEGORIES.includes(c), 'invalid')),\n"
            "  summary: v.string(),\n"
            "});\n\n"
            "export const actions: Actions = {\n"
            "  submitFeedback: async ({ request }) => {\n"
            "    const form = await request.formData();\n"
            "    const parsed = v.safeParse(FeedbackSchema, { category: form.get('category'), summary: form.get('summary') });\n"
            "    return parsed.success ? { accepted: true } : fail(400, { error: 'bad' });\n"
            "  },\n"
            "};\n"
            "```"
        ),
    },
    {
        "tag": "e44_sk3_json_endpoint_handler",
        "domain": "core_stack",
        "prompt": "Write a standalone SvelteKit 3.4 `+server.ts` `POST` handler using `json` and `type RequestEvent` from `@sveltejs/kit` (NO `./$types` import) that parses JSON safely with `valibot` and sets `Cache-Control: no-store`. Zero unused imports. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import { json, type RequestEvent } from '@sveltejs/kit';\n"
            "import * as v from 'valibot';\n\n"
            "const PingSchema = v.object({\n"
            "  nodeId: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(64)),\n"
            "});\n\n"
            "export async function POST({ request }: RequestEvent): Promise<Response> {\n"
            "  let raw: unknown;\n"
            "  try {\n"
            "    raw = await request.json();\n"
            "  } catch {\n"
            "    return json({ ok: false, reason: 'malformed_json' }, { status: 400 });\n"
            "  }\n"
            "  const parsed = v.safeParse(PingSchema, raw);\n"
            "  if (!parsed.success) {\n"
            "    return json({ ok: false, reason: 'invalid_payload' }, { status: 422 });\n"
            "  }\n"
            "  return json(\n"
            "    { ok: true, nodeId: parsed.output.nodeId },\n"
            "    { headers: { 'cache-control': 'no-store' } },\n"
            "  );\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import type { RequestHandler } from './$types';\n"
            "import { json, error } from '@sveltejs/kit';\n\n"
            "export const POST: RequestHandler = async ({ request }) => {\n"
            "  const body: any = await request.json();\n"
            "  return json({ ok: true, nodeId: body.nodeId });\n"
            "};\n"
            "```"
        ),
    },
    {
        "tag": "e44_svelte5_filter_input_no_unused",
        "domain": "core_stack",
        "prompt": "Write a Svelte 5.60 `CommandFilter.svelte` component using `$props()`, `$state()`, `$derived()`, and `oninput` (NO `on:input`, NO unused `Snippet` import, NO unused CSS selectors). Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  export interface CommandItem {\n"
            "    readonly id: string;\n"
            "    readonly title: string;\n"
            "  }\n\n"
            "  let { items, onSelect }: { items: readonly CommandItem[]; onSelect: (id: string) => void } = $props();\n"
            "  let query = $state('');\n"
            "  const matches = $derived(\n"
            "    items.filter((item) => item.title.toLowerCase().includes(query.trim().toLowerCase())),\n"
            "  );\n"
            "</script>\n\n"
            "<div class=\"palette\">\n"
            "  <input\n"
            "    class=\"search\"\n"
            "    type=\"search\"\n"
            "    value={query}\n"
            "    oninput={(e) => {\n"
            "      query = e.currentTarget.value;\n"
            "    }}\n"
            "    aria-label=\"Filter commands\"\n"
            "  />\n"
            "  <ul class=\"list\">\n"
            "    {#each matches as item (item.id)}\n"
            "      <li>\n"
            "        <button type=\"button\" class=\"row\" onclick={() => onSelect(item.id)}>{item.title}</button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</div>\n\n"
            "<style>\n"
            "  .palette { display: grid; gap: 0.5rem; }\n"
            "  .search { padding: 0.5rem 0.75rem; border: 1px solid oklch(80% 0.01 250); border-radius: 0.375rem; }\n"
            "  .list { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.25rem; }\n"
            "  .row { width: 100%; text-align: left; padding: 0.5rem 0.75rem; background: transparent; border: 0; cursor: pointer; }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  import { goto } from '$app/navigation';\n"
            "  export let items: { id: string; title: string }[] = [];\n"
            "  let query = '';\n"
            "  $: matches = items.filter((i) => i.title.includes(query));\n"
            "</script>\n\n"
            "<input value={query} on:input={(e) => (query = e.currentTarget.value)} />\n"
            "<ul>{#each matches as item}<li>{item.title}</li>{/each}</ul>\n"
            "```"
        ),
    },
    {
        "tag": "e44_svelte5_bindable_drawer_clean",
        "domain": "core_stack",
        "prompt": "Write a Svelte 5.60 `InspectDrawer.svelte` with `open = $bindable(false)`, `children: Snippet` actually rendered via `{@render children()}`, Escape-key dismissal with `$effect` cleanup, and zero unused imports or selectors. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n\n"
            "  let {\n"
            "    open = $bindable(false),\n"
            "    heading,\n"
            "    children,\n"
            "  }: {\n"
            "    open?: boolean;\n"
            "    heading: string;\n"
            "    children: Snippet;\n"
            "  } = $props();\n\n"
            "  $effect(() => {\n"
            "    if (!open) return;\n"
            "    const onKeyDown = (ev: KeyboardEvent) => {\n"
            "      if (ev.key === 'Escape') open = false;\n"
            "    };\n"
            "    window.addEventListener('keydown', onKeyDown);\n"
            "    return () => window.removeEventListener('keydown', onKeyDown);\n"
            "  });\n"
            "</script>\n\n"
            "{#if open}\n"
            "  <aside class=\"drawer\" role=\"dialog\" aria-label={heading}>\n"
            "    <header class=\"bar\">\n"
            "      <h2>{heading}</h2>\n"
            "      <button type=\"button\" onclick={() => (open = false)}>Close</button>\n"
            "    </header>\n"
            "    <div class=\"body\">{@render children()}</div>\n"
            "  </aside>\n"
            "{/if}\n\n"
            "<style>\n"
            "  .drawer { position: fixed; inset-block: 0; inset-inline-end: 0; inline-size: min(28rem, 100vw); background: oklch(98% 0.005 250); padding: 1.25rem; }\n"
            "  .bar { display: flex; justify-content: space-between; align-items: center; }\n"
            "  .body { margin-block-start: 1rem; }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  export let open = false;\n"
            "  export let heading = '';\n"
            "</script>\n\n"
            "{#if open}\n"
            "  <aside><h2>{heading}</h2><slot /></aside>\n"
            "{/if}\n"
            "```"
        ),
    },
    {
        "tag": "e44_svelte5_abortable_fetch_panel",
        "domain": "core_stack",
        "prompt": "Write a Svelte 5.60 `HealthBadge.svelte` that fetches `/api/health` inside `$effect` using `AbortController` and aborts on cleanup, with zero unused imports and zero `any`. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { endpoint = '/api/health' }: { endpoint?: string } = $props();\n"
            "  let status = $state<'loading' | 'ok' | 'error'>('loading');\n\n"
            "  $effect(() => {\n"
            "    const controller = new AbortController();\n"
            "    status = 'loading';\n"
            "    fetch(endpoint, { signal: controller.signal })\n"
            "      .then((res) => {\n"
            "        status = res.ok ? 'ok' : 'error';\n"
            "      })\n"
            "      .catch(() => {\n"
            "        if (!controller.signal.aborted) status = 'error';\n"
            "      });\n"
            "    return () => controller.abort();\n"
            "  });\n"
            "</script>\n\n"
            "<span class=\"badge\" data-status={status}>{status}</span>\n\n"
            "<style>\n"
            "  .badge { display: inline-block; padding: 0.25rem 0.625rem; border-radius: 999px; font-size: 0.875rem; background: oklch(93% 0.01 250); }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { onMount } from 'svelte';\n"
            "  import type { Snippet } from 'svelte';\n"
            "  let status = $state('loading');\n"
            "  $effect(() => {\n"
            "    fetch('/api/health').then((r: any) => (status = r.ok ? 'ok' : 'error'));\n"
            "  });\n"
            "</script>\n\n"
            "<span>{status}</span>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ts_strict_indexed_access_queue",
        "domain": "core_stack",
        "prompt": "Write a strict TypeScript module `job-queue.ts` (`noUncheckedIndexedAccess: true`) exporting `takeNextReadyJob(jobs)` that safely guards indexed array access without `!` or `any` and has zero unused imports. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "export interface QueuedJob {\n"
            "  readonly id: string;\n"
            "  readonly readyAtMs: number;\n"
            "}\n\n"
            "export function takeNextReadyJob(\n"
            "  jobs: readonly QueuedJob[],\n"
            "  nowMs: number,\n"
            "): QueuedJob | null {\n"
            "  for (let i = 0; i < jobs.length; i += 1) {\n"
            "    const job = jobs[i];\n"
            "    if (job !== undefined && job.readyAtMs <= nowMs) {\n"
            "      return job;\n"
            "    }\n"
            "  }\n"
            "  return null;\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import { randomUUID } from 'node:crypto';\n\n"
            "export function takeNextReadyJob(jobs: any[], nowMs: number) {\n"
            "  for (let i = 0; i < jobs.length; i++) {\n"
            "    if (jobs[i].readyAtMs <= nowMs) return jobs[i];\n"
            "  }\n"
            "  return null;\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_ts_valibot_egress_policy_strict",
        "domain": "core_stack",
        "prompt": "Write a strict TypeScript module `egress-policy.ts` using `valibot` (`v.object`, `v.picklist`, `v.safeParse`) with zero redundant `v.check` on `v.picklist`, zero `any`, and zero unused imports. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import * as v from 'valibot';\n\n"
            "const ALLOWED_PROTOCOLS = ['https', 'wss'] as const;\n\n"
            "export const EgressRuleSchema = v.object({\n"
            "  protocol: v.picklist(ALLOWED_PROTOCOLS),\n"
            "  host: v.pipe(v.string(), v.trim(), v.minLength(3), v.maxLength(253)),\n"
            "  port: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(65535)),\n"
            "});\n\n"
            "export type EgressRule = v.InferOutput<typeof EgressRuleSchema>;\n\n"
            "export function parseEgressRule(input: unknown): EgressRule | null {\n"
            "  const result = v.safeParse(EgressRuleSchema, input);\n"
            "  return result.success ? result.output : null;\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import * as v from 'valibot';\n"
            "import type { GenericSchema } from 'valibot';\n\n"
            "const ALLOWED_PROTOCOLS = ['https', 'wss'] as const;\n"
            "export const EgressRuleSchema = v.object({\n"
            "  protocol: v.pipe(v.picklist(ALLOWED_PROTOCOLS), v.check((p) => ALLOWED_PROTOCOLS.includes(p), 'bad')),\n"
            "  host: v.string(),\n"
            "  port: v.number(),\n"
            "});\n\n"
            "export function parseEgressRule(input: any) {\n"
            "  return v.safeParse(EgressRuleSchema, input);\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_ts_web_crypto_sha256_hex",
        "domain": "core_stack",
        "prompt": "Write a Web API TypeScript module `digest-hex.ts` that hashes a UTF-8 string with `crypto.subtle.digest('SHA-256', ...)` and returns lowercase hex with zero Node imports, zero `any`, and zero unused imports. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "export async function sha256Hex(payload: string): Promise<string> {\n"
            "  const encoded = new TextEncoder().encode(payload);\n"
            "  const digest = await crypto.subtle.digest('SHA-256', encoded);\n"
            "  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import cryptoNode from 'node:crypto';\n\n"
            "export async function sha256Hex(payload: any): Promise<string> {\n"
            "  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(payload));\n"
            "  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16)).join('');\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_pw_cdp_headers_strict_no_unused",
        "domain": "core_stack",
        "prompt": "Write a TypeScript Playwright CDP helper `csp-probe.ts` importing ONLY `type Page` from `'playwright-core'` (NO unused `Browser` or `CDPSession` import) that reads the main document's `content-security-policy` header via `page.goto(..., { waitUntil: 'domcontentloaded' })`. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import type { Page } from 'playwright-core';\n\n"
            "export async function readCspHeader(page: Page, targetUrl: string): Promise<string | null> {\n"
            "  const response = await page.goto(targetUrl, { waitUntil: 'domcontentloaded', timeout: 15_000 });\n"
            "  if (!response) return null;\n"
            "  const headers = await response.allHeaders();\n"
            "  return headers['content-security-policy'] ?? null;\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import type { Browser, CDPSession, Page } from 'playwright-core';\n\n"
            "export async function readCspHeader(page: Page, targetUrl: string): Promise<string | null> {\n"
            "  const response = await page.goto(targetUrl, { waitUntil: 'networkidle' });\n"
            "  return response ? (await response.allHeaders())['content-security-policy'] ?? null : null;\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_pw_cdp_dom_enable_typed",
        "domain": "core_stack",
        "prompt": "Write a TypeScript Playwright CDP helper `cdp-title-audit.ts` importing ONLY `type Page` from `'playwright-core'` that opens a CDP session via `page.context().newCDPSession(page)`, enables `DOM`, detaches cleanly in `finally`, and returns the document node count. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "import type { Page } from 'playwright-core';\n\n"
            "export async function inspectDomRoot(page: Page): Promise<number> {\n"
            "  const cdp = await page.context().newCDPSession(page);\n"
            "  try {\n"
            "    await cdp.send('DOM.enable');\n"
            "    const doc = await cdp.send('DOM.getDocument', { depth: 1 });\n"
            "    return doc.root.childNodeCount ?? 0;\n"
            "  } finally {\n"
            "    await cdp.detach();\n"
            "  }\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```ts\n"
            "import type { Browser, Page } from 'playwright-core';\n\n"
            "export async function inspectDomRoot(page: Page): Promise<any> {\n"
            "  const cdp = await page.context().newCDPSession(page);\n"
            "  const res = await Promise.all([cdp.send('DOM.enable'), cdp.send('DOM.getDocument')]);\n"
            "  return res.DOM.root.childNodeCount;\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_rust2024_hmac_verify_tested",
        "domain": "core_stack",
        "prompt": "Write a Rust Edition 2024 module using `hmac` (`Hmac`, `KeyInit`, `Mac`) and `sha2::Sha256` to verify webhook signatures in constant time with zero `.unwrap()`/`.expect(` and a `#[cfg(test)]` unit test suite. Output a single fenced ```rust block.",
        "good": (
            "```rust\n"
            "use hmac::{Hmac, KeyInit, Mac};\n"
            "use sha2::Sha256;\n\n"
            "type HmacSha256 = Hmac<Sha256>;\n\n"
            "#[derive(Debug, PartialEq, Eq)]\n"
            "pub enum SigError {\n"
            "    EmptySecret,\n"
            "    InvalidMac,\n"
            "}\n\n"
            "pub fn verify_hmac_tag(secret: &[u8], body: &[u8], tag: &[u8]) -> Result<(), SigError> {\n"
            "    if secret.is_empty() {\n"
            "        return Err(SigError::EmptySecret);\n"
            "    }\n"
            "    let mut mac = HmacSha256::new_from_slice(secret).map_err(|_| SigError::EmptySecret)?;\n"
            "    mac.update(body);\n"
            "    mac.verify_slice(tag).map_err(|_| SigError::InvalidMac)\n"
            "}\n\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use super::*;\n\n"
            "    #[test]\n"
            "    fn accepts_valid_and_rejects_tampered() -> Result<(), SigError> {\n"
            "        let secret = b\"whsec_test_key\";\n"
            "        let body = b\"event=deploy\";\n"
            "        let mut mac = HmacSha256::new_from_slice(secret).map_err(|_| SigError::EmptySecret)?;\n"
            "        mac.update(body);\n"
            "        let tag = mac.finalize().into_bytes();\n"
            "        assert_eq!(verify_hmac_tag(secret, body, &tag), Ok(()));\n"
            "        assert_eq!(verify_hmac_tag(secret, b\"tampered\", &tag), Err(SigError::InvalidMac));\n"
            "        Ok(())\n"
            "    }\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```rust\n"
            "use hmac::{Hmac, Mac};\n"
            "use sha2::Sha256;\n\n"
            "pub fn verify_hmac_tag(secret: &[u8], body: &[u8], tag: &[u8]) -> bool {\n"
            "    let mut mac = Hmac::<Sha256>::new_from_slice(secret).unwrap();\n"
            "    mac.update(body);\n"
            "    mac.verify_slice(tag).is_ok()\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_rust2024_frame_parser_tested",
        "domain": "core_stack",
        "prompt": "Write a Rust Edition 2024 untrusted length-prefixed binary frame parser (`u16` big-endian length + bounded payload <= 4096 bytes) with zero `.unwrap()`/`.expect(` in production code and a `#[cfg(test)]` unit test suite. Output a single fenced ```rust block.",
        "good": (
            "```rust\n"
            "#[derive(Debug, PartialEq, Eq)]\n"
            "pub enum FrameError {\n"
            "    TruncatedHeader,\n"
            "    PayloadTooLarge(usize),\n"
            "    TruncatedPayload,\n"
            "}\n\n"
            "pub const MAX_FRAME_BYTES: usize = 4096;\n\n"
            "pub fn decode_frame(input: &[u8]) -> Result<(&[u8], &[u8]), FrameError> {\n"
            "    let (hdr, rest) = input.split_at_checked(2).ok_or(FrameError::TruncatedHeader)?;\n"
            "    let len = u16::from_be_bytes([hdr[0], hdr[1]]) as usize;\n"
            "    if len > MAX_FRAME_BYTES {\n"
            "        return Err(FrameError::PayloadTooLarge(len));\n"
            "    }\n"
            "    rest.split_at_checked(len).ok_or(FrameError::TruncatedPayload)\n"
            "}\n\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use super::*;\n\n"
            "    #[test]\n"
            "    fn decodes_valid_and_rejects_short() {\n"
            "        let buf = [0x00, 0x03, b'o', b'k', b'!', b'x'];\n"
            "        assert_eq!(decode_frame(&buf), Ok((&b\"ok!\"[..], &b\"x\"[..])));\n"
            "        assert_eq!(decode_frame(&[0x00]), Err(FrameError::TruncatedHeader));\n"
            "        assert_eq!(decode_frame(&[0x00, 0x04, b'a']), Err(FrameError::TruncatedPayload));\n"
            "    }\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```rust\n"
            "use std::io::Cursor;\n\n"
            "pub fn decode_frame(input: &[u8]) -> &[u8] {\n"
            "    let len = u16::from_be_bytes(input[0..2].try_into().unwrap()) as usize;\n"
            "    &input[2..2 + len]\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_rust2024_secrecy_redacted_token",
        "domain": "core_stack",
        "prompt": "Write a Rust Edition 2024 helper using `secrecy::{ExposeSecret, SecretString}` to compare an incoming bearer header against a stored secret without leaking the secret in `Debug` logs, zero `.unwrap()`/`.expect(`, and a `#[cfg(test)]` suite. Output a single fenced ```rust block.",
        "good": (
            "```rust\n"
            "use secrecy::{ExposeSecret, SecretString};\n\n"
            "pub fn bearer_matches(expected: &SecretString, auth_header: &str) -> bool {\n"
            "    let Some(candidate) = auth_header.strip_prefix(\"Bearer \") else {\n"
            "        return false;\n"
            "    };\n"
            "    let a = expected.expose_secret().as_bytes();\n"
            "    let b = candidate.as_bytes();\n"
            "    if a.len() != b.len() {\n"
            "        return false;\n"
            "    }\n"
            "    let mut diff = 0u8;\n"
            "    for (&x, &y) in a.iter().zip(b.iter()) {\n"
            "        diff |= x ^ y;\n"
            "    }\n"
            "    diff == 0\n"
            "}\n\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use super::*;\n\n"
            "    #[test]\n"
            "    fn matches_exact_bearer_only() {\n"
            "        let secret = SecretString::from(\"s3cr3t_tok\".to_string());\n"
            "        assert!(bearer_matches(&secret, \"Bearer s3cr3t_tok\"));\n"
            "        assert!(!bearer_matches(&secret, \"Bearer wrong_tok!\"));\n"
            "        assert!(!bearer_matches(&secret, \"Basic s3cr3t_tok\"));\n"
            "    }\n"
            "}\n"
            "```"
        ),
        "bad": (
            "```rust\n"
            "use secrecy::SecretString;\n"
            "use std::collections::HashMap;\n\n"
            "pub fn bearer_matches(expected: &SecretString, auth_header: &str) -> bool {\n"
            "    auth_header.strip_prefix(\"Bearer \").unwrap() == expected.expose_secret()\n"
            "}\n"
            "```"
        ),
    },
    {
        "tag": "e44_seo_jsonld_safe_serializer",
        "domain": "core_stack",
        "prompt": "Write a strict TypeScript module `jsonld-safe.ts` that builds a Schema.org `Article` JSON-LD string and escapes `<`, `>`, `&`, and `\\u2028`/`\\u2029` so it cannot break out of `<script type=\"application/ld+json\">`. Zero unused imports, zero `any`. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "export interface ArticleMeta {\n"
            "  readonly headline: string;\n"
            "  readonly url: string;\n"
            "  readonly datePublished: string;\n"
            "}\n\n"
            "export function serializeArticleJsonLd(meta: ArticleMeta): string {\n"
            "  const payload = {\n"
            "    '@context': 'https://schema.org',\n"
            "    '@type': 'Article',\n"
            "    headline: meta.headline,\n"
            "    mainEntityOfPage: meta.url,\n"
            "    datePublished: meta.datePublished,\n"
            "  };\n"
            "  return JSON.stringify(payload)\n"
            "    .replace(/</g, '\\\\u003c')\n"
            "    .replace(/>/g, '\\\\u003e')\n"
            "    .replace(/&/g, '\\\\u0026')\n"
            "    .replace(/\\u2028/g, '\\\\u2028')\n"
            "    .replace(/\\u2029/g, '\\\\u2029');\n"
            "}\n"
            "```"
        ),
        "bad": (
            "import { escape } from 'node:querystring';\n"
            "export function serializeArticleJsonLd(meta: any) {\n"
            "  return JSON.stringify({ '@context': 'https://schema.org', ...meta });\n"
            "}"
        ),
    },
    {
        "tag": "e44_vite_plus_chunk_budget_guard",
        "domain": "core_stack",
        "prompt": "Write a strict TypeScript build-audit helper `bundle-budget.ts` that checks an array of `{ file, gzipBytes }` artifacts against a max byte budget and returns all over-budget entries with zero unused imports and zero `any`. Output a single fenced ```ts block.",
        "good": (
            "```ts\n"
            "export interface ChunkStat {\n"
            "  readonly file: string;\n"
            "  readonly gzipBytes: number;\n"
            "}\n\n"
            "export function findOverBudgetChunks(\n"
            "  chunks: readonly ChunkStat[],\n"
            "  maxGzipBytes: number,\n"
            "): ChunkStat[] {\n"
            "  return chunks.filter((chunk) => chunk.gzipBytes > maxGzipBytes);\n"
            "}\n"
            "```"
        ),
        "bad": (
            "import { statSync } from 'node:fs';\n"
            "export function findOverBudgetChunks(chunks: any[], maxGzipBytes: number) {\n"
            "  return chunks.filter((c) => c.gzipBytes > maxGzipBytes);\n"
            "}"
        ),
    },
]


EXTRA_EVAL44_UI_MOTION_SPECS: list[dict[str, Any]] = [
    {
        "tag": "e44_ui_fluid_container_query_card",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `MetricTile.svelte` using CSS container queries (`container-type: inline-size`), `clamp()`, and `oklch()` colors, with zero unused CSS selectors, zero `@apply`, and zero unused imports. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { label, value, delta }: { label: string; value: string; delta: string } = $props();\n"
            "</script>\n\n"
            "<div class=\"tile-shell\">\n"
            "  <article class=\"tile\">\n"
            "    <span class=\"tile-label\">{label}</span>\n"
            "    <strong class=\"tile-value\">{value}</strong>\n"
            "    <span class=\"tile-delta\">{delta}</span>\n"
            "  </article>\n"
            "</div>\n\n"
            "<style>\n"
            "  .tile-shell { container-type: inline-size; }\n"
            "  .tile {\n"
            "    display: grid;\n"
            "    gap: 0.375rem;\n"
            "    padding: clamp(0.875rem, 2.5cqi, 1.5rem);\n"
            "    border-radius: 0.75rem;\n"
            "    background: oklch(97% 0.006 245);\n"
            "    border: 1px solid oklch(86% 0.01 245);\n"
            "  }\n"
            "  .tile-label { font-size: 0.8125rem; color: oklch(44% 0.015 245); }\n"
            "  .tile-value { font-size: clamp(1.25rem, 5cqi, 2rem); line-height: 1.1; }\n"
            "  .tile-delta { font-size: 0.875rem; color: oklch(42% 0.12 155); }\n"
            "  @container (min-width: 22rem) {\n"
            "    .tile { grid-template-columns: 1fr auto; align-items: baseline; }\n"
            "  }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  export let label = '';\n"
            "  export let value = '';\n"
            "  export let delta = '';\n"
            "</script>\n\n"
            "<article class=\"tile\"><span>{label}</span><strong>{value}</strong><span>{delta}</span></article>\n"
            "<style>\n"
            "  .tile { @apply p-4 rounded-xl bg-slate-50; }\n"
            "  .unused-sparkline { display: block; }\n"
            "</style>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_gsap_reveal_matchmedia_clean",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `StaggerReveal.svelte` using `gsap.matchMedia()` (importing ONLY `gsap` from `'gsap'`, NEVER nonexistent `MatchMediaPlugin`), respecting `(prefers-reduced-motion: no-preference)`, and reverting in `$effect` cleanup. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { gsap } from 'gsap';\n\n"
            "  let { items }: { items: readonly string[] } = $props();\n"
            "  let listEl = $state<HTMLUListElement | null>(null);\n\n"
            "  $effect(() => {\n"
            "    const root = listEl;\n"
            "    if (!root) return;\n"
            "    const mm = gsap.matchMedia();\n"
            "    mm.add('(prefers-reduced-motion: no-preference)', () => {\n"
            "      gsap.from(root.querySelectorAll('.item'), {\n"
            "        y: 16,\n"
            "        opacity: 0,\n"
            "        duration: 0.45,\n"
            "        stagger: 0.06,\n"
            "        ease: 'power2.out',\n"
            "      });\n"
            "    });\n"
            "    return () => mm.revert();\n"
            "  });\n"
            "</script>\n\n"
            "<ul class=\"stack\" bind:this={listEl}>\n"
            "  {#each items as text (text)}\n"
            "    <li class=\"item\">{text}</li>\n"
            "  {/each}\n"
            "</ul>\n\n"
            "<style>\n"
            "  .stack { list-style: none; margin: 0; padding: 0; display: grid; gap: 0.5rem; }\n"
            "  .item { padding: 0.75rem 1rem; border-radius: 0.5rem; background: oklch(96% 0.008 250); }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { gsap, MatchMediaPlugin } from 'gsap';\n"
            "  import type { Snippet } from 'svelte';\n"
            "  export let items: string[] = [];\n"
            "  $effect(() => {\n"
            "    gsap.from('.item', { y: 20, opacity: 0 });\n"
            "  });\n"
            "</script>\n\n"
            "<ul>{#each items as text}<li class=\"item\">{text}</li>{/each}</ul>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_gsap_context_hover_pill",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `MagneticButton.svelte` using `gsap.context()` inside `$effect`, pointermove/pointerleave handlers, reduced-motion guard, zero unused imports, and zero unused CSS selectors. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { gsap } from 'gsap';\n\n"
            "  let { label, onPress }: { label: string; onPress: () => void } = $props();\n"
            "  let btnEl = $state<HTMLButtonElement | null>(null);\n\n"
            "  $effect(() => {\n"
            "    const el = btnEl;\n"
            "    if (!el) return;\n"
            "    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;\n"
            "    const ctx = gsap.context(() => {\n"
            "      const move = (ev: PointerEvent) => {\n"
            "        const r = el.getBoundingClientRect();\n"
            "        const dx = (ev.clientX - (r.left + r.width / 2)) * 0.15;\n"
            "        const dy = (ev.clientY - (r.top + r.height / 2)) * 0.15;\n"
            "        gsap.to(el, { x: dx, y: dy, duration: 0.25, ease: 'power2.out' });\n"
            "      };\n"
            "      const reset = () => {\n"
            "        gsap.to(el, { x: 0, y: 0, duration: 0.3, ease: 'power2.out' });\n"
            "      };\n"
            "      el.addEventListener('pointermove', move);\n"
            "      el.addEventListener('pointerleave', reset);\n"
            "      return () => {\n"
            "        el.removeEventListener('pointermove', move);\n"
            "        el.removeEventListener('pointerleave', reset);\n"
            "      };\n"
            "    }, el);\n"
            "    return () => ctx.revert();\n"
            "  });\n"
            "</script>\n\n"
            "<button class=\"pill\" type=\"button\" bind:this={btnEl} onclick={onPress}>{label}</button>\n\n"
            "<style>\n"
            "  .pill { padding: 0.75rem 1.25rem; border-radius: 999px; border: 1px solid oklch(30% 0.02 250); background: oklch(18% 0.02 250); color: oklch(98% 0.005 250); cursor: pointer; }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { gsap } from 'gsap';\n"
            "  import type { Snippet } from 'svelte';\n"
            "  let { label, onPress }: { label: string; onPress: () => void } = $props();\n"
            "</script>\n\n"
            "<button on:click={onPress}>{label}</button>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_fluid_typography_hero",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `EditorialHero.svelte` with fluid `clamp()` display type, `text-wrap: balance`, `oklch()` contrast-safe palette, zero unused CSS selectors, zero `@apply`, and zero unused imports. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { eyebrow, title, lead }: { eyebrow: string; title: string; lead: string } = $props();\n"
            "</script>\n\n"
            "<section class=\"hero\">\n"
            "  <p class=\"eyebrow\">{eyebrow}</p>\n"
            "  <h1 class=\"headline\">{title}</h1>\n"
            "  <p class=\"lead\">{lead}</p>\n"
            "</section>\n\n"
            "<style>\n"
            "  .hero { display: grid; gap: 1rem; padding-block: clamp(3rem, 8vw, 6rem); max-inline-size: 62ch; }\n"
            "  .eyebrow { margin: 0; font-size: 0.75rem; letter-spacing: 0.12em; text-transform: uppercase; color: oklch(45% 0.02 255); }\n"
            "  .headline { margin: 0; font-size: clamp(2rem, 5vw, 3.75rem); line-height: 1.05; text-wrap: balance; color: oklch(16% 0.015 255); }\n"
            "  .lead { margin: 0; font-size: clamp(1rem, 1.6vw, 1.25rem); line-height: 1.55; color: oklch(34% 0.015 255); }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  export let eyebrow = '';\n"
            "  export let title = '';\n"
            "  export let lead = '';\n"
            "</script>\n\n"
            "<section class=\"hero\"><p>{eyebrow}</p><h1>{title}</h1><p>{lead}</p></section>\n"
            "<style>\n"
            "  .hero { @apply py-16 max-w-prose; }\n"
            "  .ghost-cta { opacity: 0.5; }\n"
            "</style>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_reduced_motion_accordion",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `DisclosureRow.svelte` using semantic `<details>`/`<summary>`, CSS `prefers-reduced-motion` transition guard, zero unused CSS selectors, and zero unused imports. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { question, answer }: { question: string; answer: string } = $props();\n"
            "</script>\n\n"
            "<details class=\"row\">\n"
            "  <summary class=\"trigger\">{question}</summary>\n"
            "  <p class=\"answer\">{answer}</p>\n"
            "</details>\n\n"
            "<style>\n"
            "  .row { border-block-end: 1px solid oklch(86% 0.01 250); padding-block: 0.875rem; }\n"
            "  .trigger { cursor: pointer; font-weight: 600; color: oklch(20% 0.015 250); transition: color 160ms ease; }\n"
            "  .answer { margin: 0.625rem 0 0; color: oklch(38% 0.015 250); line-height: 1.55; }\n"
            "  @media (prefers-reduced-motion: reduce) {\n"
            "    .trigger { transition: none; }\n"
            "  }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { slide } from 'svelte/transition';\n"
            "  export let question = '';\n"
            "  export let answer = '';\n"
            "</script>\n\n"
            "<details><summary>{question}</summary><p>{answer}</p></details>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_webgl_context_loss_canvas",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `WebGLStage.svelte` that acquires a `webgl2` context safely, listens to `webglcontextlost`, removes the listener and cancels `requestAnimationFrame` in `$effect` cleanup, and has zero unused imports or CSS selectors. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { ariaLabel = 'WebGL stage' }: { ariaLabel?: string } = $props();\n"
            "  let canvasEl = $state<HTMLCanvasElement | null>(null);\n"
            "  let lost = $state(false);\n\n"
            "  $effect(() => {\n"
            "    const canvas = canvasEl;\n"
            "    if (!canvas) return;\n"
            "    const gl = canvas.getContext('webgl2');\n"
            "    if (!gl) return;\n"
            "    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;\n"
            "    let rafId = 0;\n"
            "    const onLost = (ev: Event) => {\n"
            "      ev.preventDefault();\n"
            "      lost = true;\n"
            "      window.cancelAnimationFrame(rafId);\n"
            "    };\n"
            "    const draw = (t: number) => {\n"
            "      const blue = 0.25 + 0.15 * Math.sin(t * 0.001);\n"
            "      gl.viewport(0, 0, canvas.width, canvas.height);\n"
            "      gl.clearColor(0.08, 0.1, blue, 1.0);\n"
            "      gl.clear(gl.COLOR_BUFFER_BIT);\n"
            "      if (!reduced && !lost) {\n"
            "        rafId = window.requestAnimationFrame(draw);\n"
            "      }\n"
            "    };\n"
            "    canvas.addEventListener('webglcontextlost', onLost);\n"
            "    rafId = window.requestAnimationFrame(draw);\n"
            "    return () => {\n"
            "      canvas.removeEventListener('webglcontextlost', onLost);\n"
            "      window.cancelAnimationFrame(rafId);\n"
            "    };\n"
            "  });\n"
            "</script>\n\n"
            "<canvas class=\"stage\" width=\"640\" height=\"360\" bind:this={canvasEl} aria-label={ariaLabel}></canvas>\n"
            "{#if lost}\n"
            "  <p class=\"notice\">Graphics context lost.</p>\n"
            "{/if}\n\n"
            "<style>\n"
            "  .stage { display: block; inline-size: 100%; block-size: auto; border-radius: 0.75rem; }\n"
            "  .notice { margin: 0.5rem 0 0; font-size: 0.875rem; color: oklch(45% 0.16 25); }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  let canvasEl = $state<HTMLCanvasElement | null>(null);\n"
            "  $effect(() => {\n"
            "    const gl = canvasEl?.getContext('webgl2');\n"
            "    if (!gl) return;\n"
            "    const loop = () => {\n"
            "      gl.clear(gl.COLOR_BUFFER_BIT);\n"
            "      requestAnimationFrame(loop);\n"
            "    };\n"
            "    requestAnimationFrame(loop);\n"
            "  });\n"
            "</script>\n\n"
            "<canvas bind:this={canvasEl}></canvas>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_split_pane_resize_clean",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `SplitShell.svelte` with keyboard-accessible divider (`ArrowLeft`/`ArrowRight`) using `$state`, clamped percentage width, zero unused CSS selectors, and zero unused imports. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { leftLabel, rightLabel }: { leftLabel: string; rightLabel: string } = $props();\n"
            "  let splitPct = $state(50);\n\n"
            "  function nudge(delta: number) {\n"
            "    splitPct = Math.min(80, Math.max(20, splitPct + delta));\n"
            "  }\n\n"
            "  function onDividerKey(ev: KeyboardEvent) {\n"
            "    if (ev.key === 'ArrowLeft') nudge(-5);\n"
            "    if (ev.key === 'ArrowRight') nudge(5);\n"
            "  }\n"
            "</script>\n\n"
            "<div class=\"split\" style={`--left:${splitPct}%`}>\n"
            "  <section class=\"pane\">{leftLabel}</section>\n"
            "  <button\n"
            "    type=\"button\"\n"
            "    class=\"divider\"\n"
            "    role=\"separator\"\n"
            "    aria-orientation=\"vertical\"\n"
            "    aria-valuenow={splitPct}\n"
            "    aria-valuemin={20}\n"
            "    aria-valuemax={80}\n"
            "    onkeydown={onDividerKey}\n"
            "  >\n"
            "    Resize\n"
            "  </button>\n"
            "  <section class=\"pane\">{rightLabel}</section>\n"
            "</div>\n\n"
            "<style>\n"
            "  .split { display: grid; grid-template-columns: var(--left) 0.5rem 1fr; min-block-size: 14rem; border: 1px solid oklch(85% 0.01 250); }\n"
            "  .pane { padding: 1rem; }\n"
            "  .divider { border: 0; background: oklch(82% 0.01 250); cursor: col-resize; font-size: 0; }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  export let leftLabel = '';\n"
            "  export let rightLabel = '';\n"
            "  let splitPct = 50;\n"
            "</script>\n\n"
            "<div><section>{leftLabel}</section><button on:keydown={() => (splitPct += 5)}></button><section>{rightLabel}</section></div>\n"
            "```"
        ),
    },
    {
        "tag": "e44_ui_scroll_progress_css_driven",
        "domain": "ui_motion_hygiene",
        "prompt": "Write a Svelte 5.60 `ReadingRail.svelte` progress bar using pure CSS `scaleX` driven by a `progress` prop (`0`..`1`), `prefers-reduced-motion` guard, zero unused CSS selectors, and zero unused imports. Output a single fenced ```svelte block.",
        "good": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { progress = 0 }: { progress?: number } = $props();\n"
            "  const clamped = $derived(Math.min(1, Math.max(0, progress)));\n"
            "</script>\n\n"
            "<div class=\"rail\" role=\"progressbar\" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(clamped * 100)}>\n"
            "  <div class=\"fill\" style={`transform: scaleX(${clamped})`}></div>\n"
            "</div>\n\n"
            "<style>\n"
            "  .rail { inline-size: 100%; block-size: 0.25rem; background: oklch(90% 0.008 250); overflow: hidden; }\n"
            "  .fill { inline-size: 100%; block-size: 100%; transform-origin: left center; background: oklch(45% 0.16 255); transition: transform 120ms linear; }\n"
            "  @media (prefers-reduced-motion: reduce) {\n"
            "    .fill { transition: none; }\n"
            "  }\n"
            "</style>\n"
            "```"
        ),
        "bad": (
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  export let progress = 0;\n"
            "  $: clamped = Math.min(1, Math.max(0, progress));\n"
            "</script>\n\n"
            "<div class=\"rail\"><div class=\"fill\" style=\"width: {clamped * 100}%\"></div></div>\n"
            "<style>\n"
            "  .rail { @apply w-full h-1 bg-gray-200; }\n"
            "</style>\n"
            "```"
        ),
    },
]
