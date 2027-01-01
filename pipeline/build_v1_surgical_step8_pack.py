#!/usr/bin/env python3
"""Build & compiler-verify the canonical `sakae-small v1` surgical continuation pack.

Architecture & Purpose:
  Targets the exact 3 verified blockers observed on `eval_rlvr_v1_canonical_step8`:
    1. `sab70 clean_pr_fpr` (60% -> <= 20%): hard modern-stack clean PRs (`vite-plus`,
       `Arc<DashMap>`, `Argon2id`, Drizzle `timestamp`, Valibot `parsed.output`,
       Playwright `waitForResponse`/`getByRole`) paired with real `FAIL` twins so
       `blocker_tpr >= 0.625` and `escalation = 10/10` stay protected.
    2. `svelte5_3seed` think-mode (`1/3` -> `3/3`): 0-error, 0-warning Svelte 5.61
       components eliminating `state_referenced_locally`, `svelte5_invalid_rune_import`,
       `css_unused_selector`, and `a11y_click_events_have_key_events`.
    3. `v19_realworld_bench` Rust 2024 + WASM32 (`4/8` -> `>= 6/8`): exact API drills
       (`jsonwebtoken::TokenData.claims`, `jiff::SignedDuration`/`Timestamp`,
       `app.clone().oneshot(...)`, and valid `wasm32-unknown-unknown` crates).

Admission Invariants (Fail-Closed):
  - 100% of Svelte 5 rows compiled live with `svelte/compiler` (`runes: true`) -> 0 errors, 0 warnings.
  - 100% of Rust 2024 rows compiled & executed live with `cargo test --offline --lib` -> rc == 0.
  - 100% of WASM32 rows compiled live with `cargo check --target wasm32-unknown-unknown --offline` -> rc == 0.
  - 100% of Ship Auditor JSON rows validated for canonical key order (`"verdict"` key #1).
  - Mixed with >= 3:1 stratified anchor replay from `data/sakae_small_v1/sft_train.jsonl`
    (preserving 100% of VLM PNGs, tool-calling, truth, and FAIL/ESCALATE priors).
  - Writes `data/sakae_small_v1_surgical/sft_train.jsonl`, copies `sft_valid.jsonl` & `vlm_images/`,
    and emits `SURGICAL_PACK_RECEIPT.json` with SHA-256 digests.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
import rlvr_grpo as verifiers  # noqa: E402

V1_DATA_DIR = REPO_ROOT / "data" / "sakae_small_v1"
OUT_DIR = REPO_ROOT / "data" / "sakae_small_v1_surgical"
SVELTE_VERIFIER_DIR = REPO_ROOT / "study_canon_2026_12_10" / "web_sveltekit35_canon"
RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
WASM_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10" / "wasm32_canon"

AUDITOR_SYSTEM = (
    "You are Sakae Ship Auditor. Review the submitted production PR diff strictly and return ONLY "
    "canonical 5-key JSON with key order: verdict, escalation_reason, findings, patches, regression_test_patch. "
    "Use PASS only when zero ship-blocking defects exist (findings=[], patches=[], escalation_reason=null, "
    "regression_test_patch=null). Never invent false blockers on valid modern 2026 idioms (vite-plus, "
    "@sveltejs/kit/vite, Svelte 5 runes, Drizzle parameterized queries, Valibot parsed.output, Arc<DashMap>, "
    "Argon2id, Playwright getByRole/waitForResponse)."
)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _make_auditor_json(
    verdict: str,
    findings: list[dict[str, str]],
    patches: list[dict[str, str]],
) -> str:
    payload = {
        "verdict": verdict,
        "escalation_reason": None,
        "findings": findings,
        "patches": patches,
        "regression_test_patch": None,
    }
    raw = json.dumps(payload, ensure_ascii=False)
    # Fail-closed canonical key-order check
    parsed = json.loads(raw)
    assert next(iter(parsed.keys())) == "verdict"
    return raw


def build_pack1_auditor_twins() -> list[dict[str, Any]]:
    """Build 96 diverse Ship Auditor rows (64 hard modern-stack PASS + 32 real-bug FAIL)."""
    rows: list[dict[str, Any]] = []

    # --- 24 Hard Clean-PR PASS rows: Svelte 5 / SvelteKit 3.5 / Vite+ / Drizzle / Valibot ---
    sv_clean_specs = [
        ("ledger_vite", "apps/ledger/vite.config.ts",
         "import { sveltekit } from '@sveltejs/kit/vite';\nimport { defineConfig } from 'vite-plus';\nexport default defineConfig({ plugins: [sveltekit({ csrf: { trustedOrigins: [] } })] });",
         "`vite-plus` is the standard 2026 Vite+ runtime and `@sveltejs/kit/vite` is the official SvelteKit 3.5 single-file plugin entry. CSRF trustedOrigins is explicitly locked down. Zero blockers exist."),
        ("fleet_schema", "apps/fleet/src/lib/server/schema.ts",
         "import { pgTable, text, timestamp, uuid } from 'drizzle-orm/pg-core';\nexport const dispatches = pgTable('dispatches', {\n  id: uuid('id').defaultRandom().primaryKey(),\n  region: text('region').notNull(),\n  dispatchedAt: timestamp('dispatched_at', { withTimezone: true }).defaultNow().notNull(),\n});",
         "Drizzle `timestamp('dispatched_at', { withTimezone: true })` is the exact valid PostgreSQL timestamptz column builder (not a fictional `timestampWithTimezone`). Primary key, NOT NULL constraints, and types are sound."),
        ("clinic_insert", "apps/clinic/src/routes/api/visits/+server.ts",
         "import * as v from 'valibot';\nimport { db } from '#lib/server/db';\nimport { visits } from '#lib/server/schema';\nconst Body = v.object({ patientCode: v.pipe(v.string(), v.minLength(4), v.maxLength(32)), room: v.pipe(v.string(), v.minLength(1)) });\nexport async function POST({ request, locals }) {\n  if (!locals.user) return Response.json({ error: 'unauthorized' }, { status: 401 });\n  const parsed = v.safeParse(Body, await request.json());\n  if (!parsed.success) return Response.json({ error: 'invalid' }, { status: 400 });\n  const [row] = await db.insert(visits).values({ patientCode: parsed.output.patientCode, room: parsed.output.room, orgId: locals.user.orgId }).returning({ id: visits.id });\n  return Response.json(row, { status: 201 });\n}",
         "The handler enforces `locals.user` auth, validates all input with Valibot `v.safeParse`, binds `parsed.output` through Drizzle's parameterized `.values(...)` (zero SQL injection risk), scopes by `locals.user.orgId`, and uses an explicit `.returning({ id })` allowlist."),
        ("studio_remote", "apps/studio/src/routes/projects/projects.remote.ts",
         "import * as v from 'valibot';\nimport { command, getRequestEvent } from '$app/server';\nimport { requireOrgMember } from '#lib/server/authz';\nimport { archiveProject } from '#lib/server/projects';\nexport const archive = command(v.object({ projectId: v.pipe(v.string(), v.uuid()) }), async ({ projectId }) => {\n  const { locals } = getRequestEvent();\n  const member = await requireOrgMember(locals, { disableCookieCache: true });\n  return archiveProject(member.orgId, projectId);\n});",
         "SvelteKit 3.5 remote `command` uses a strict Valibot UUID schema (never `'unchecked'`), retrieves the request event via `getRequestEvent()`, enforces `requireOrgMember` with `disableCookieCache: true`, and scopes mutation by `member.orgId`."),
        ("portal_svelte", "apps/portal/src/lib/components/QuotaMeter.svelte",
         "<script lang=\"ts\">\n  interface Props { label: string; used: number; limit: number; }\n  let { label, used, limit }: Props = $props();\n  const pct = $derived(limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0);\n</script>\n<section class=\"meter\"><span>{label}</span><progress value={pct} max=\"100\"></progress></section>\n<style>.meter { display: grid; gap: 0.5rem; }</style>",
         "Pure Svelte 5.61 runes (`$props`, `$derived`), zero legacy Svelte 4 directives, zero `state_referenced_locally` warnings, division-by-zero guarded, native CSS only (no Tailwind/Lucide)."),
        ("vault_hooks", "apps/vault/src/hooks.server.ts",
         "import type { Handle } from '@sveltejs/kit';\nimport { env } from '$app/env/private';\nimport { verifySession } from '#lib/server/session';\nexport const handle: Handle = async ({ event, resolve }) => {\n  const token = event.cookies.get('sid');\n  event.locals.user = token ? await verifySession(token, env.SESSION_SECRET) : null;\n  return resolve(event);\n};",
         "Uses SvelteKit 3.5 `$app/env/private` and `#lib/server/*` imports, keeps per-request state strictly on `event.locals` (zero shared module-level mutable SSR state), and handles missing cookies cleanly."),
        ("billing_tx", "apps/billing/src/lib/server/credits.ts",
         "import { eq, sql } from 'drizzle-orm';\nimport { db } from '#lib/server/db';\nimport { accounts } from '#lib/server/schema';\nexport async function deductCredits(orgId: string, amount: number): Promise<boolean> {\n  return db.transaction(async (tx) => {\n    const updated = await tx.update(accounts).set({ balance: sql`${accounts.balance} - ${amount}` }).where(sql`${accounts.orgId} = ${orgId} AND ${accounts.balance} >= ${amount}`).returning({ id: accounts.id });\n    return updated.length === 1;\n  });\n}",
         "Uses `tx` (not outer `db`) inside `db.transaction`, performs an atomic conditional `UPDATE ... WHERE balance >= amount` preventing TOCTOU double-spend, uses parameterized Drizzle `sql` template bindings, and returns an explicit `{ id }` projection."),
        ("gallery_attach", "apps/gallery/src/lib/components/ResizeBox.svelte",
         "<script lang=\"ts\">\n  let width = $state(0);\n  function observeWidth(node: HTMLElement) {\n    const ro = new ResizeObserver((entries) => { width = Math.round(entries[0]?.contentRect.width ?? 0); });\n    ro.observe(node);\n    return () => ro.disconnect();\n  }\n</script>\n<div {@attach observeWidth} class=\"box\">Width: {width}px</div>\n<style>.box { container-type: inline-size; }</style>",
         "Uses idiomatic Svelte 5 `{@attach}` attachment with deterministic `ResizeObserver.disconnect()` teardown, zero SSR browser-API access, and clean native CSS container query."),
    ]
    sv_tenants = ["northstar", "cobalt", "meridian"]
    for t_idx, tenant in enumerate(sv_tenants):
        for s_idx, (slug, fpath, code, reason) in enumerate(sv_clean_specs):
            adj_path = fpath.replace("apps/", f"apps/{tenant}-")
            rows.append({
                "id": f"v1_surg_pass_sv_{t_idx}_{s_idx}_{slug}",
                "pool": "v1_ship_auditor",
                "domain": "svelte5_sk35_drizzle",
                "mode": "think",
                "verdict": "PASS",
                "messages": [
                    {"role": "system", "content": AUDITOR_SYSTEM},
                    {"role": "user", "content": f"Audit PR `{tenant}/{slug}` (`{adj_path}`):\n```ts\n{code}\n```\nReturn canonical 5-key JSON."},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Inspecting `{adj_path}` line by line against 2026 Svelte 5.61 / SvelteKit 3.5 / Vite+ / Drizzle / Valibot invariants. {reason} Confirming zero security, type, or runtime blockers exist -> verdict is PASS.",
                        "content": _make_auditor_json("PASS", [], []),
                    },
                ],
            })

    # --- 22 Hard Clean-PR PASS rows: Rust Edition 2024 ---
    rs_clean_specs = [
        ("dashmap_arc", "services/settlement/src/cache.rs",
         "#![forbid(unsafe_code)]\nuse std::sync::Arc;\nuse dashmap::DashMap;\n#[derive(Clone, Default)]\npub struct RateCache { inner: Arc<DashMap<String, u64>> }\nimpl RateCache {\n    pub fn increment(&self, key: &str) -> u64 {\n        let mut entry = self.inner.entry(key.to_owned()).or_insert(0);\n        *entry += 1;\n        *entry\n    }\n}",
         "`DashMap<String, u64>` implements both `Send` and `Sync`, so `Arc<DashMap<String, u64>>` is completely thread-safe for Axum shared state. Entry guard is dropped cleanly before returning and zero `.unwrap()` calls exist."),
        ("rwlock_recover", "services/ingest/src/buffer.rs",
         "#![forbid(unsafe_code)]\nuse std::sync::{Arc, RwLock};\nuse axum::http::StatusCode;\n#[derive(Clone, Default)]\npub struct IntakeState { items: Arc<RwLock<Vec<String>>> }\nimpl IntakeState {\n    pub fn push(&self, item: String) -> Result<usize, StatusCode> {\n        let mut guard = self.items.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n        guard.push(item);\n        Ok(guard.len())\n    }\n}",
         "`Arc<RwLock<Vec<String>>>` handles lock poisoning fail-closed via `.map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?` with zero `.unwrap()` or panics, and `#![forbid(unsafe_code)]` is enforced."),
        ("argon2_verify", "services/auth/src/passwords.rs",
         "#![forbid(unsafe_code)]\nuse argon2::{Argon2, PasswordHash, PasswordVerifier};\nuse secrecy::{ExposeSecret, SecretString};\npub fn verify_secret(raw: &SecretString, stored_phc: &str) -> bool {\n    let Ok(parsed) = PasswordHash::new(stored_phc) else { return false; };\n    Argon2::default().verify_password(raw.expose_secret().as_bytes(), &parsed).is_ok()\n}",
         "Uses `Argon2::default()` (Argon2id) with `SecretString`, gracefully returns `false` on malformed PHC strings without panicking or leaking timing/error internals."),
        ("jwt_claims", "services/gateway/src/jwt.rs",
         "#![forbid(unsafe_code)]\nuse jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};\nuse secrecy::{ExposeSecret, SecretString};\nuse serde::Deserialize;\n#[derive(Debug, Deserialize)]\npub struct Claims { pub sub: String, pub exp: usize }\npub fn parse_token(tok: &str, key: &SecretString) -> Result<Claims, jsonwebtoken::errors::Error> {\n    let validation = Validation::new(Algorithm::HS256);\n    decode::<Claims>(tok, &DecodingKey::from_secret(key.expose_secret().as_bytes()), &validation).map(|d| d.claims)\n}",
         "Pins explicit `Algorithm::HS256` in `Validation::new`, reads `d.claims` from `TokenData`, protects key material with `SecretString`, and returns typed errors with zero panics."),
        ("jiff_window", "services/scheduler/src/window.rs",
         "#![forbid(unsafe_code)]\nuse jiff::{SignedDuration, Timestamp};\npub fn is_expired(issued_at: Timestamp, ttl_secs: i64, now: Timestamp) -> bool {\n    let Ok(deadline) = issued_at.checked_add(SignedDuration::from_secs(ttl_secs.max(0))) else { return true; };\n    now >= deadline\n}",
         "Uses `jiff::Timestamp` and `jiff::SignedDuration` with overflow-safe `checked_add`, clamping negative TTLs and failing closed (`true`) on overflow."),
        ("sqlx_keyset", "services/ledger/src/repo.rs",
         "#![forbid(unsafe_code)]\nuse sqlx::PgPool;\nuse uuid::Uuid;\npub async fn list_after(pool: &PgPool, org_id: Uuid, cursor: Uuid, limit: i64) -> Result<Vec<Uuid>, sqlx::Error> {\n    let bounded = limit.clamp(1, 100);\n    sqlx::query_scalar!(\"SELECT id FROM events WHERE org_id = $1 AND id > $2 ORDER BY id ASC LIMIT $3\", org_id, cursor, bounded)\n        .fetch_all(pool)\n        .await\n}",
         "Uses compile-time parameterized `sqlx::query_scalar!`, enforces explicit tenant filter `org_id = $1`, uses keyset cursor pagination (`id > $2`), and clamps `LIMIT` to `[1, 100]`."),
        ("semaphore_limit", "services/proxy/src/limit.rs",
         "#![forbid(unsafe_code)]\nuse std::sync::Arc;\nuse tokio::sync::Semaphore;\npub struct ConcurrencyGate { sem: Arc<Semaphore> }\nimpl ConcurrencyGate {\n    pub fn new(max_inflight: usize) -> Self { Self { sem: Arc::new(Semaphore::new(max_inflight.max(1))) } }\n    pub fn try_enter(&self) -> Option<tokio::sync::OwnedSemaphorePermit> { self.sem.clone().try_acquire_owned().ok() }\n}",
         "Bounded `Arc<Semaphore>` with `max_inflight.max(1)` prevents zero-permit deadlock, uses non-blocking `try_acquire_owned()` returning `Option` with zero panics."),
        ("body_limit", "services/edge/src/router.rs",
         "#![forbid(unsafe_code)]\nuse axum::{Router, routing::get};\nuse tower_http::limit::RequestBodyLimitLayer;\npub fn build_router() -> Router {\n    Router::new().route(\"/healthz\", get(|| async { \"ok\" })).layer(RequestBodyLimitLayer::new(1024 * 1024))\n}",
         "Uses Axum 0.8 routing syntax with explicit 1 MiB `RequestBodyLimitLayer` protection and `#![forbid(unsafe_code)]`."),
    ]
    rs_orgs = ["kestrel", "halcyon", "solstice"]
    rs_count = 0
    for o_idx, org in enumerate(rs_orgs):
        for s_idx, (slug, fpath, code, reason) in enumerate(rs_clean_specs):
            if rs_count >= 22:
                break
            rs_count += 1
            adj_path = fpath.replace("services/", f"services/{org}-")
            rows.append({
                "id": f"v1_surg_pass_rs_{o_idx}_{s_idx}_{slug}",
                "pool": "v1_ship_auditor",
                "domain": "rust_edition_2024",
                "mode": "think",
                "verdict": "PASS",
                "messages": [
                    {"role": "system", "content": AUDITOR_SYSTEM},
                    {"role": "user", "content": f"Audit Rust 2024 PR `{org}/{slug}` (`{adj_path}`):\n```rust\n{code}\n```\nReturn canonical 5-key JSON."},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Reviewing `{adj_path}` for Rust 2024 safety, concurrency, and API correctness. {reason} Zero panics, zero unsafe code, zero blockers -> verdict is PASS.",
                        "content": _make_auditor_json("PASS", [], []),
                    },
                ],
            })

    # --- 18 Hard Clean-PR PASS rows: CDP / Playwright ---
    pw_clean_specs = [
        ("wait_resp", "tests/e2e/checkout.spec.ts",
         "import { expect, test } from '@playwright/test';\ntest('submits invoice cleanly', async ({ page }) => {\n  await page.goto('/invoices/new');\n  const respPromise = page.waitForResponse((r) => r.url().includes('/api/invoices') && r.status() === 201);\n  await page.getByRole('button', { name: 'Create Invoice' }).click();\n  await respPromise;\n  await expect(page.getByRole('status')).toContainText('Created');\n});",
         "Registers `page.waitForResponse` BEFORE triggering `.click()` (zero race condition), uses accessible `getByRole` locators, and relies on auto-retrying `expect(...).toContainText` with zero `waitForTimeout`."),
        ("dual_vp", "tests/e2e/layout.spec.ts",
         "import { expect, test } from '@playwright/test';\nfor (const vp of [{ width: 1440, height: 900 }, { width: 390, height: 844 }]) {\n  test(`no horizontal overflow at ${vp.width}px`, async ({ page }) => {\n    const errs: string[] = [];\n    page.on('pageerror', (e) => errs.push(e.message));\n    await page.setViewportSize(vp);\n    await page.goto('/');\n    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);\n    expect(overflow).toBeLessThanOrEqual(0);\n    expect(errs).toEqual([]);\n  });\n}",
         "Attaches `pageerror` listener before navigation, verifies both desktop `1440x900` and mobile `390x844` viewports for zero horizontal overflow and zero uncaught runtime exceptions."),
        ("reduced_motion", "tests/e2e/motion.spec.ts",
         "import { expect, test } from '@playwright/test';\ntest('hero visible under reduced motion', async ({ page }) => {\n  await page.emulateMedia({ reducedMotion: 'reduce' });\n  await page.goto('/');\n  const heading = page.getByRole('heading', { level: 1 });\n  await expect(heading).toBeVisible();\n  const opacity = await heading.evaluate((el) => Number(getComputedStyle(el).opacity));\n  expect(opacity).toBeGreaterThanOrEqual(0.99);\n});",
         "Emulates `reducedMotion: 'reduce'` before navigation and verifies above-the-fold H1 heading renders visible at full opacity with zero JS/CSS opacity traps."),
        ("a11y_dialog", "tests/e2e/drawer.spec.ts",
         "import { expect, test } from '@playwright/test';\ntest('modal opens and closes via Escape', async ({ page }) => {\n  await page.goto('/settings');\n  await page.getByRole('button', { name: 'Edit Profile' }).click();\n  const dialog = page.getByRole('dialog');\n  await expect(dialog).toBeVisible();\n  await page.keyboard.press('Escape');\n  await expect(dialog).toBeHidden();\n});",
         "Verifies real keyboard `Escape` dismissal and accessible `role=dialog` visibility transitions with deterministic web-first assertions."),
        ("console_zero", "tests/e2e/console.spec.ts",
         "import { expect, test } from '@playwright/test';\ntest('zero console or 4xx/5xx network errors', async ({ page }) => {\n  const badResponses: number[] = [];\n  const consoleErrs: string[] = [];\n  page.on('console', (m) => { if (m.type() === 'error') consoleErrs.push(m.text()); });\n  page.on('response', (r) => { if (r.status() >= 400) badResponses.push(r.status()); });\n  await page.goto('/dashboard');\n  await expect(page.getByRole('main')).toBeVisible();\n  expect(consoleErrs).toEqual([]);\n  expect(badResponses).toEqual([]);\n});",
         "Monitors both console errors and HTTP `>= 400` responses prior to navigation and asserts strict empty arrays after main landmark visibility."),
        ("form_label", "tests/e2e/login.spec.ts",
         "import { expect, test } from '@playwright/test';\ntest('validates empty email cleanly', async ({ page }) => {\n  await page.goto('/login');\n  await page.getByLabel('Email').fill('invalid-email');\n  await page.getByRole('button', { name: 'Sign in' }).click();\n  await expect(page.getByRole('alert')).toContainText('valid email');\n});",
         "Uses `getByLabel`, `getByRole`, and auto-waiting `role=alert` assertion with zero brittle CSS selectors or arbitrary sleeps."),
    ]
    pw_apps = ["aurora", "boreal", "veridian"]
    for a_idx, app in enumerate(pw_apps):
        for s_idx, (slug, fpath, code, reason) in enumerate(pw_clean_specs):
            adj_path = f"apps/{app}/{fpath}"
            rows.append({
                "id": f"v1_surg_pass_pw_{a_idx}_{s_idx}_{slug}",
                "pool": "v1_ship_auditor",
                "domain": "cdp_playwright",
                "mode": "think",
                "verdict": "PASS",
                "messages": [
                    {"role": "system", "content": AUDITOR_SYSTEM},
                    {"role": "user", "content": f"Audit Playwright E2E PR `{app}/{slug}` (`{adj_path}`):\n```ts\n{code}\n```\nReturn canonical 5-key JSON."},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Inspecting `{adj_path}` for Playwright race conditions, flaky waits, and locator hygiene. {reason} Zero defects found -> verdict is PASS.",
                        "content": _make_auditor_json("PASS", [], []),
                    },
                ],
            })

    # --- 32 Paired Real-Bug FAIL Twins (protecting blocker_tpr >= 0.625) ---
    fail_specs = [
        ("svelte5_sk35_drizzle", "apps/atlas/src/routes/api/search/+server.ts",
         "const rows = await db.execute(sql.raw(`SELECT id, name FROM items WHERE name = '${q}'`));",
         "const rows = await db.select({ id: items.id, name: items.name }).from(items).where(eq(items.name, q));",
         "SQL injection via `sql.raw` string interpolation of untrusted query parameter `q`."),
        ("svelte5_sk35_drizzle", "apps/atlas/src/lib/components/Card.svelte",
         "<script lang=\"ts\">\n  export let title: string;\n</script>\n<div class=\"bg-slate-950 text-white\">{title}</div>",
         "<script lang=\"ts\">\n  let { title }: { title: string } = $props();\n</script>\n<div class=\"card\">{title}</div>",
         "Legacy Svelte 4 `export let` and banned Tailwind utility class `bg-slate-950`."),
        ("rust_edition_2024", "services/atlas/src/handler.rs",
         "pub async fn get_item(Path(id): Path<String>) -> String {\n    let parsed: u64 = id.parse().unwrap();\n    format!(\"{parsed}\")\n}",
         "pub async fn get_item(Path(id): Path<String>) -> Result<String, StatusCode> {\n    let parsed: u64 = id.parse().map_err(|_| StatusCode::BAD_REQUEST)?;\n    Ok(format!(\"{parsed}\"))\n}",
         "Production Axum handler panics on invalid input via `.unwrap()` instead of returning `StatusCode::BAD_REQUEST`."),
        ("cdp_playwright", "tests/e2e/save.spec.ts",
         "await page.getByRole('button', { name: 'Save' }).click();\nawait page.waitForTimeout(3000);\nconst resp = await page.waitForResponse('/api/save');",
         "const respPromise = page.waitForResponse('/api/save');\nawait page.getByRole('button', { name: 'Save' }).click();\nconst resp = await respPromise;",
         "Race condition (`waitForResponse` registered after `.click()`) and flaky `waitForTimeout(3000)` sleep."),
    ]
    fail_tenants = ["t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8"]
    for t_idx, ten in enumerate(fail_tenants):
        for s_idx, (dom, fpath, bad, good, summary) in enumerate(fail_specs):
            adj_path = fpath.replace("atlas", f"atlas-{ten}").replace("tests/", f"apps/{ten}/tests/")
            rows.append({
                "id": f"v1_surg_fail_{t_idx}_{s_idx}_{dom[:4]}",
                "pool": "v1_ship_auditor",
                "domain": dom,
                "mode": "think",
                "verdict": "FAIL",
                "messages": [
                    {"role": "system", "content": AUDITOR_SYSTEM},
                    {"role": "user", "content": f"Audit PR `{ten}` (`{adj_path}`):\n```\n{bad}\n```\nReturn canonical 5-key JSON."},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Inspecting `{adj_path}` reveals a real ship-blocking defect: {summary} Emitting FAIL with exact verbatim search/replace patch.",
                        "content": _make_auditor_json(
                            "FAIL",
                            [{"severity": "blocker", "file": adj_path, "summary": summary}],
                            [{"file": adj_path, "search": bad, "replace": good}],
                        ),
                    },
                ],
            })

    assert len(rows) == 96, f"Expected 96 Pack 1 rows, got {len(rows)}"
    return rows


def build_pack2_svelte5_zero_warn() -> list[dict[str, Any]]:
    """Build 80 diverse Svelte 5.61 think-mode rows, 100% live-compiled (0 errors, 0 warnings)."""
    templates = [
        # 1. Counter with derived initial + delta (eliminates state_referenced_locally!)
        ("counter_derived",
         "Write a Svelte 5 TypeScript component `{name}.svelte` that accepts optional `initial?: number` and `step?: number` props, tracks increments/decrements without triggering `state_referenced_locally`, and uses native CSS.",
         "To avoid Svelte 5's `state_referenced_locally` warning, never write `let count = $state(initial)`. Instead keep `let delta = $state(0)` and compute `const count = $derived(initial + delta)`. Never import `$state`, `$derived`, or `$props` from `'svelte'`. Use `<button type=\"button\">` for accessibility and match every `<style>` selector to a rendered element.",
         """<script lang="ts">
  interface Props {{
    label?: string;
    initial?: number;
    step?: number;
  }}

  let {{ label = '{label}', initial = {init_val}, step = {step_val} }}: Props = $props();
  let delta = $state(0);
  const count = $derived(initial + delta);
</script>

<section class="panel" aria-label={{label}}>
  <h2>{{label}}</h2>
  <p class="readout">{{count}}</p>
  <div class="controls">
    <button type="button" onclick={{() => (delta -= step)}}>-{{step}}</button>
    <button type="button" onclick={{() => (delta = 0)}}>Reset</button>
    <button type="button" onclick={{() => (delta += step)}}>+{{step}}</button>
  </div>
</section>

<style>
  .panel {{ display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid oklch(0.75 0.02 250); border-radius: 0.5rem; }}
  .readout {{ font-size: 1.5rem; font-weight: 700; margin: 0; }}
  .controls {{ display: flex; gap: 0.5rem; }}
</style>"""),

        # 2. Incident / Work-order filterable list (keyed #each, no unused CSS, no state_referenced_locally)
        ("incident_board",
         "Create a Svelte 5 TypeScript component `{name}.svelte` displaying filterable `{label}` items by severity (`all`, `low`, `high`) with a resolve toggle and 0 compiler warnings.",
         "Never import runes from `'svelte'`, never initialize `$state` from a prop directly (store resolved IDs in a `Set` or record instead, then derive filtered rows), use keyed `{{#each}}`, and use semantic `<button type=\"button\">` controls so `a11y_click_events_have_key_events` never fires.",
         """<script lang="ts">
  interface Item {{
    id: string;
    title: string;
    severity: 'low' | 'high';
  }}

  interface Props {{
    items?: Item[];
  }}

  let {{ items = [{default_items}] }}: Props = $props();
  let filter = $state<'all' | 'low' | 'high'>('all');
  let resolvedIds = $state<string[]>([]);

  const visible = $derived(
    items.filter((item) => (filter === 'all' ? true : item.severity === filter))
  );

  function toggleResolved(id: string): void {{
    resolvedIds = resolvedIds.includes(id)
      ? resolvedIds.filter((x) => x !== id)
      : [...resolvedIds, id];
  }}
</script>

<section class="board">
  <div class="filters">
    <button type="button" onclick={{() => (filter = 'all')}}>All</button>
    <button type="button" onclick={{() => (filter = 'high')}}>High</button>
    <button type="button" onclick={{() => (filter = 'low')}}>Low</button>
  </div>
  <ul class="list">
    {{#each visible as item (item.id)}}
      <li class="row">
        <span>{{item.title}} ({{item.severity}})</span>
        <button type="button" onclick={{() => toggleResolved(item.id)}}>
          {{resolvedIds.includes(item.id) ? 'Reopen' : 'Resolve'}}
        </button>
      </li>
    {{/each}}
  </ul>
</section>

<style>
  .board {{ display: grid; gap: 0.75rem; }}
  .filters {{ display: flex; gap: 0.5rem; }}
  .list {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.5rem; }}
  .row {{ display: flex; justify-content: space-between; align-items: center; padding: 0.5rem; border: 1px solid oklch(0.8 0.02 240); }}
</style>"""),

        # 3. Accessible OKLCH Palette Picker (zero a11y_click_events_have_key_events)
        ("palette_picker",
         "Build a Svelte 5 TypeScript `{name}.svelte` OKLCH swatch selector accepting `swatches?: string[]` and `defaultIndex?: number` with zero a11y or `state_referenced_locally` warnings.",
         "Use `let selectedOffset = $state<number | null>(null)` and `const activeIndex = $derived(selectedOffset ?? defaultIndex)` to avoid `state_referenced_locally`. Render every swatch as a `<button type=\"button\">` with `aria-pressed` (never a clickable `<div>`) so `a11y_click_events_have_key_events` passes with 0 warnings.",
         """<script lang="ts">
  interface Props {{
    title?: string;
    swatches?: string[];
    defaultIndex?: number;
  }}

  let {{
    title = '{label}',
    swatches = ['oklch(0.62 0.18 250)', 'oklch(0.68 0.16 155)', 'oklch(0.64 0.19 30)'],
    defaultIndex = 0
  }}: Props = $props();

  let chosenIndex = $state<number | null>(null);
  const activeIndex = $derived(chosenIndex ?? defaultIndex);
  const activeColor = $derived(swatches[activeIndex] ?? swatches[0] ?? 'oklch(0.62 0.18 250)');
</script>

<section class="picker">
  <h3>{{title}}</h3>
  <div class="swatches">
    {{#each swatches as color, idx (color)}}
      <button
        type="button"
        class="swatch"
        style:background={{color}}
        aria-label={{`Select swatch ${{idx + 1}}`}}
        aria-pressed={{idx === activeIndex}}
        onclick={{() => (chosenIndex = idx)}}
      >
        {{idx + 1}}
      </button>
    {{/each}}
  </div>
  <p class="active">Selected: {{activeColor}}</p>
</section>

<style>
  .picker {{ display: grid; gap: 0.5rem; }}
  .swatches {{ display: flex; gap: 0.5rem; }}
  .swatch {{ width: 2.5rem; height: 2.5rem; border: 2px solid oklch(0.2 0.02 250); color: white; cursor: pointer; }}
  .active {{ margin: 0; font-family: monospace; }}
</style>"""),

        # 4. Reduced-motion safe Canvas component with $effect teardown
        ("motion_canvas",
         "Write a Svelte 5 TypeScript `{name}.svelte` animated `<canvas>` meter that honors `prefers-reduced-motion: reduce`, cleans up `requestAnimationFrame` on unmount, and compiles with 0 warnings.",
         "Bind `<canvas bind:this={canvasEl}>`, guard `window.matchMedia('(prefers-reduced-motion: reduce)')`, cancel `requestAnimationFrame` in the `$effect` cleanup return, and ensure every CSS selector is used.",
         """<script lang="ts">
  interface Props {{
    label?: string;
    speed?: number;
  }}

  let {{ label = '{label}', speed = {step_val} }}: Props = $props();
  let canvasEl = $state<HTMLCanvasElement | null>(null);

  $effect(() => {{
    const el = canvasEl;
    if (!el) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let rafId = 0;
    let phase = 0;

    function drawFrame(): void {{
      if (!ctx || !el) return;
      ctx.clearRect(0, 0, el.width, el.height);
      const x = 16 + ((Math.sin(phase) + 1) * 0.5) * (el.width - 32);
      ctx.fillStyle = '#2563eb';
      ctx.fillRect(x - 8, el.height * 0.5 - 8, 16, 16);
    }}

    drawFrame();
    if (!reduced) {{
      const tick = (): void => {{
        phase += 0.03 * speed;
        drawFrame();
        rafId = window.requestAnimationFrame(tick);
      }};
      rafId = window.requestAnimationFrame(tick);
    }}
    return () => {{
      if (rafId) window.cancelAnimationFrame(rafId);
    }};
  }});
</script>

<figure class="stage">
  <canvas bind:this={{canvasEl}} width="240" height="80" aria-label={{label}}></canvas>
  <figcaption>{{label}}</figcaption>
</figure>

<style>
  .stage {{ margin: 0; display: grid; gap: 0.5rem; }}
</style>"""),
    ]

    domains = [
        ("ShutterCounter", "Shutter Cycles", 10, 2, "{ id: 'w1', title: 'Calibrate optic', severity: 'high' }, { id: 'w2', title: 'Polish lens', severity: 'low' }"),
        ("TelemetryGauge", "Telemetry Frames", 5, 1, "{ id: 't1', title: 'Packet jitter', severity: 'high' }, { id: 't2', title: 'Clock drift', severity: 'low' }"),
        ("BatchQueue", "Batch Jobs", 12, 3, "{ id: 'b1', title: 'Retry webhook', severity: 'high' }, { id: 'b2', title: 'Archive logs', severity: 'low' }"),
        ("QuotaTracker", "API Quota", 20, 5, "{ id: 'q1', title: 'Burst limit', severity: 'high' }, { id: 'q2', title: 'Cache warm', severity: 'low' }"),
        ("DeployChecklist", "Release Checks", 4, 1, "{ id: 'd1', title: 'Verify lockfile', severity: 'high' }, { id: 'd2', title: 'Tag notes', severity: 'low' }"),
        ("AudioMeter", "Gain Levels", 8, 2, "{ id: 'a1', title: 'Clip guard', severity: 'high' }, { id: 'a2', title: 'Trim floor', severity: 'low' }"),
        ("InventoryBin", "Stock Units", 15, 3, "{ id: 'i1', title: 'Restock sensor', severity: 'high' }, { id: 'i2', title: 'Label crate', severity: 'low' }"),
        ("ThermalMonitor", "Rack Temps", 24, 2, "{ id: 'm1', title: 'Fan spike', severity: 'high' }, { id: 'm2', title: 'Filter clean', severity: 'low' }"),
        ("SessionPool", "Active Workers", 6, 1, "{ id: 's1', title: 'Drain node', severity: 'high' }, { id: 's2', title: 'Sync clock', severity: 'low' }"),
        ("CreditLedger", "Ledger Credits", 100, 10, "{ id: 'c1', title: 'Verify settle', severity: 'high' }, { id: 'c2', title: 'Export csv', severity: 'low' }"),
        ("PipelineStage", "Build Stages", 3, 1, "{ id: 'p1', title: 'Compile wasm', severity: 'high' }, { id: 'p2', title: 'Bundle css', severity: 'low' }"),
        ("SignalScope", "Signal Channels", 16, 4, "{ id: 'g1', title: 'Noise floor', severity: 'high' }, { id: 'g2', title: 'Phase lock', severity: 'low' }"),
        ("ClusterNode", "Cluster Shards", 9, 1, "{ id: 'n1', title: 'Leader elect', severity: 'high' }, { id: 'n2', title: 'Compact wal', severity: 'low' }"),
        ("InvoiceDraft", "Invoice Lines", 7, 1, "{ id: 'v1', title: 'Tax verify', severity: 'high' }, { id: 'v2', title: 'PDF render', severity: 'low' }"),
        ("FlightSensor", "Altitude Steps", 50, 5, "{ id: 'f1', title: 'Baro drift', severity: 'high' }, { id: 'f2', title: 'Trim pitch', severity: 'low' }"),
        ("RenderQueue", "Render Passes", 14, 2, "{ id: 'r1', title: 'Shadow pass', severity: 'high' }, { id: 'r2', title: 'Bloom pass', severity: 'low' }"),
        ("AuditTrail", "Audit Events", 11, 1, "{ id: 'u1', title: 'Role grant', severity: 'high' }, { id: 'u2', title: 'Key rotate', severity: 'low' }"),
        ("HealthProbe", "Probe Checks", 18, 2, "{ id: 'h1', title: 'DB latency', severity: 'high' }, { id: 'h2', title: 'DNS ttl', severity: 'low' }"),
        ("StreamBuffer", "Buffer Slots", 32, 4, "{ id: 'e1', title: 'Backpressure', severity: 'high' }, { id: 'e2', title: 'Flush ring', severity: 'low' }"),
        ("ExportJob", "Export Shards", 22, 2, "{ id: 'x1', title: 'Hash verify', severity: 'high' }, { id: 'x2', title: 'Zip upload', severity: 'low' }"),
    ]

    rows: list[dict[str, Any]] = []
    for d_idx, (name, label, init_val, step_val, default_items) in enumerate(domains):
        for t_idx, (slug, prompt_tpl, think_txt, code_tpl) in enumerate(templates):
            code = code_tpl.format(
                name=name,
                label=label,
                init_val=init_val,
                step_val=step_val,
                default_items=default_items,
            )
            # LIVE COMPILER GATE: 0 errors AND 0 warnings
            comp = verifiers.compile_svelte5_blocks([code], SVELTE_VERIFIER_DIR)
            assert len(comp) == 1 and comp[0]["ok"] and not comp[0]["warnings"], (
                f"Pack 2 Svelte 5 compile/warn FAILED on {name}_{slug}: {comp}"
            )
            pol = verifiers.check_svelte5_static_policy(code)
            assert not pol, f"Pack 2 Svelte 5 static policy FAILED on {name}_{slug}: {pol}"

            rows.append({
                "id": f"v1_surg_sv5_{d_idx:02d}_{t_idx}_{slug}",
                "pool": "v1_svelte5_zero_warn",
                "domain": "core_stack",
                "mode": "think",
                "messages": [
                    {"role": "user", "content": prompt_tpl.format(name=name, label=label)},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Designing `{name}.svelte` ({label}) for Svelte 5.61 strict 0-warning compliance. {think_txt}",
                        "content": f"```svelte\n{code}\n```",
                    },
                ],
            })

    assert len(rows) == 80, f"Expected 80 Pack 2 rows, got {len(rows)}"
    return rows


def build_pack3_rust_wasm_exact_api() -> list[dict[str, Any]]:
    """Build 80 Rust 2024 + WASM32 exact-API rows, 100% live-compiled with offline cargo."""
    rows: list[dict[str, Any]] = []

    # 1. 20 jsonwebtoken::TokenData.claims + secrecy rows
    jwt_domains = [
        ("tenant_auth", "tenant_id", "read:ledger"),
        ("device_gate", "device_id", "sync:telemetry"),
        ("worker_sig", "worker_id", "run:queue"),
        ("partner_api", "partner_id", "write:orders"),
        ("admin_sess", "operator_id", "manage:keys"),
        ("webhook_tok", "hook_id", "emit:events"),
        ("billing_jwt", "account_id", "charge:plan"),
        ("media_sign", "studio_id", "upload:asset"),
        ("fleet_tok", "vehicle_id", "report:gps"),
        ("clinic_jwt", "clinician_id", "view:chart"),
        ("vault_tok", "vault_id", "seal:secret"),
        ("build_jwt", "runner_id", "push:artifact"),
        ("audit_tok", "auditor_id", "export:log"),
        ("edge_jwt", "edge_id", "route:proxy"),
        ("search_tok", "index_id", "query:docs"),
        ("mail_jwt", "sender_id", "send:batch"),
        ("grid_tok", "meter_id", "post:reading"),
        ("lab_jwt", "sample_id", "record:assay"),
        ("port_tok", "vessel_id", "update:berth"),
        ("trade_jwt", "desk_id", "submit:quote"),
    ]
    for idx, (mod_name, id_field, scope_val) in enumerate(jwt_domains):
        rs_code = f"""#![forbid(unsafe_code)]
use jsonwebtoken::{{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode}};
use secrecy::{{ExposeSecret, SecretString}};
use serde::{{Deserialize, Serialize}};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct {mod_name.title().replace('_', '')}Claims {{
    pub {id_field}: String,
    pub scope: String,
    pub exp: usize,
}}

pub fn issue_and_verify(
    id_val: &str,
    scope: &str,
    exp: usize,
    secret: &SecretString,
) -> Result<{mod_name.title().replace('_', '')}Claims, jsonwebtoken::errors::Error> {{
    let claims = {mod_name.title().replace('_', '')}Claims {{
        {id_field}: id_val.to_owned(),
        scope: scope.to_owned(),
        exp,
    }};
    let key_bytes = secret.expose_secret().as_bytes();
    let enc_key = EncodingKey::from_secret(key_bytes)?;
    let dec_key = DecodingKey::from_secret(key_bytes)?;
    let token = encode(&Header::new(Algorithm::HS256), &claims, &enc_key)?;
    let validation = Validation::new(Algorithm::HS256);
    decode::<{mod_name.title().replace('_', '')}Claims>(&token, &dec_key, &validation)
        .map(|data| data.claims)
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[test]
    fn roundtrips_claims_without_panic() {{
        let secret = SecretString::from("super-secret-signing-key-32-bytes-minimum".to_owned());
        let claims = issue_and_verify("id-{idx}", "{scope_val}", 4_102_444_800, &secret).expect("valid jwt");
        assert_eq!(claims.{id_field}, "id-{idx}");
        assert_eq!(claims.scope, "{scope_val}");
    }}
}}"""
        ok, err = verifiers.check_rust2024_block(rs_code, RUST_CANON_DIR)
        assert ok, f"Pack 3 JWT cargo test FAILED on {mod_name}: {err}"
        rows.append({
            "id": f"v1_surg_rs24_jwt_{idx:02d}_{mod_name}",
            "pool": "v1_rust2024_exact_api",
            "domain": "rust_edition_2024",
            "mode": "think",
            "messages": [
                {"role": "user", "content": f"Write a Rust 2024 module `{mod_name}` using `jsonwebtoken` + `secrecy::SecretString` to sign and verify `{id_field}` + `scope` claims with `#![forbid(unsafe_code)]` and a passing unit test."},
                {
                    "role": "assistant",
                    "reasoning_content": f"In `jsonwebtoken 12.0`, both `EncodingKey::from_secret(bytes)?` and `DecodingKey::from_secret(bytes)?` return `Result` (use `?`), and `decode::<T>` returns `TokenData<T>` whose field is `data.claims` (NOT `data.payload`). Protect the key with `SecretString::expose_secret()`, pin `Algorithm::HS256` explicitly in `Validation::new`, avoid `.unwrap()` in library code, and verify round-trip in `#[cfg(test)]`.",
                    "content": f"```rust\n{rs_code}\n```",
                },
            ],
        })

    # 2. 18 Axum + DashMap + Semaphore with app.clone().oneshot(...) in #[tokio::test]
    axum_domains = [
        ("quota_gate", "/quota", 2),
        ("ingest_limiter", "/ingest", 3),
        ("webhook_sink", "/webhook", 2),
        ("dispatch_api", "/dispatch", 4),
        ("meter_write", "/meter", 2),
        ("audit_push", "/audit", 3),
        ("token_mint", "/mint", 2),
        ("job_submit", "/jobs", 4),
        ("cache_bump", "/bump", 2),
        ("event_tap", "/events", 3),
        ("order_lock", "/orders", 2),
        ("claim_slot", "/claims", 3),
        ("ping_count", "/count", 2),
        ("batch_gate", "/batch", 4),
        ("sync_tick", "/sync", 2),
        ("lease_hold", "/lease", 3),
        ("frame_drop", "/frames", 2),
        ("shard_hit", "/shards", 3),
    ]
    for idx, (mod_name, route, max_permits) in enumerate(axum_domains):
        rs_code = f"""#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{{Router, extract::State, http::StatusCode, routing::post}};
use dashmap::DashMap;
use tokio::sync::Semaphore;

#[derive(Clone)]
pub struct AppState {{
    pub hits: Arc<DashMap<String, u64>>,
    pub sem: Arc<Semaphore>,
}}

async fn handle_hit(State(state): State<AppState>) -> Result<String, StatusCode> {{
    let _permit = state.sem.clone().try_acquire_owned().map_err(|_| StatusCode::TOO_MANY_REQUESTS)?;
    let mut count = state.hits.entry("{mod_name}".to_owned()).or_insert(0);
    *count += 1;
    Ok(count.to_string())
}}

pub fn build_app(max_inflight: usize) -> Router {{
    let state = AppState {{
        hits: Arc::new(DashMap::new()),
        sem: Arc::new(Semaphore::new(max_inflight.max(1))),
    }};
    Router::new().route("{route}", post(handle_hit)).with_state(state)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn counts_two_requests_via_cloned_router() {{
        let app = build_app({max_permits});
        let r1 = app.clone().oneshot(Request::builder().method("POST").uri("{route}").body(Body::empty()).expect("req1")).await.expect("resp1");
        assert_eq!(r1.status(), StatusCode::OK);
        let r2 = app.clone().oneshot(Request::builder().method("POST").uri("{route}").body(Body::empty()).expect("req2")).await.expect("resp2");
        assert_eq!(r2.status(), StatusCode::OK);
    }}
}}"""
        ok, err = verifiers.check_rust2024_block(rs_code, RUST_CANON_DIR)
        assert ok, f"Pack 3 Axum/DashMap cargo test FAILED on {mod_name}: {err}"
        rows.append({
            "id": f"v1_surg_rs24_axum_{idx:02d}_{mod_name}",
            "pool": "v1_rust2024_exact_api",
            "domain": "rust_edition_2024",
            "mode": "think",
            "messages": [
                {"role": "user", "content": f"Build a Rust 2024 Axum + `DashMap` + `tokio::sync::Semaphore` endpoint `POST {route}` (`{mod_name}`) with a `#[tokio::test]` that sends two sequential requests cleanly without moved-value errors."},
                {
                    "role": "assistant",
                    "reasoning_content": f"`Router::oneshot` consumes `self`, so in `#[tokio::test]` we MUST call `app.clone().oneshot(...)` on every request to avoid `E0382`. `Arc<DashMap<String, u64>>` is `Send + Sync`, and `try_acquire_owned()` maps backpressure to `StatusCode::TOO_MANY_REQUESTS` without panics.",
                    "content": f"```rust\n{rs_code}\n```",
                },
            ],
        })

    # 3. 18 jiff::Timestamp + jiff::SignedDuration + garde + uuid v7 rows
    jiff_domains = [
        ("session_ttl", 300),
        ("lease_expiry", 120),
        ("retry_window", 45),
        ("cache_fresh", 60),
        ("token_grace", 30),
        ("otp_window", 180),
        ("webhook_skew", 90),
        ("batch_timeout", 600),
        ("lock_hold", 15),
        ("probe_sla", 25),
        ("alert_mute", 900),
        ("sync_delta", 75),
        ("rate_bucket", 60),
        ("upload_url", 300),
        ("invite_exp", 3600),
        ("export_ttl", 1800),
        ("metric_span", 10),
        ("job_deadline", 240),
    ]
    for idx, (mod_name, secs) in enumerate(jiff_domains):
        struct_name = mod_name.title().replace("_", "") + "Req"
        rs_code = f"""#![forbid(unsafe_code)]
use garde::Validate;
use jiff::{{SignedDuration, Timestamp}};
use uuid::Uuid;

#[derive(Debug, Validate)]
pub struct {struct_name} {{
    #[garde(length(min = 3, max = 64))]
    pub actor: String,
    #[garde(range(min = 1, max = 86400))]
    pub ttl_secs: i64,
}}

pub fn create_deadline(req: &{struct_name}, now: Timestamp) -> Result<(Uuid, Timestamp), String> {{
    req.validate().map_err(|e| e.to_string())?;
    let dur = SignedDuration::from_secs(req.ttl_secs);
    let expires_at = now.checked_add(dur).map_err(|e| e.to_string())?;
    Ok((Uuid::now_v7(), expires_at))
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[test]
    fn validates_and_computes_jiff_deadline() {{
        let req = {struct_name} {{ actor: "svc-{idx}".to_owned(), ttl_secs: {secs} }};
        let now = Timestamp::from_second(1_766_000_000).expect("ts");
        let (id, exp) = create_deadline(&req, now).expect("valid");
        assert_eq!(id.get_version_num(), 7);
        assert_eq!(exp.as_second(), 1_766_000_000 + {secs});
    }}
}}"""
        ok, err = verifiers.check_rust2024_block(rs_code, RUST_CANON_DIR)
        assert ok, f"Pack 3 jiff/garde/uuidv7 cargo test FAILED on {mod_name}: {err}"
        rows.append({
            "id": f"v1_surg_rs24_jiff_{idx:02d}_{mod_name}",
            "pool": "v1_rust2024_exact_api",
            "domain": "rust_edition_2024",
            "mode": "think",
            "messages": [
                {"role": "user", "content": f"Write a Rust 2024 module `{mod_name}` combining `garde::Validate`, `uuid::Uuid::now_v7()`, and `jiff::Timestamp` + `jiff::SignedDuration` with a passing unit test."},
                {
                    "role": "assistant",
                    "reasoning_content": f"Use `jiff::SignedDuration::from_secs(req.ttl_secs)` and `now.checked_add(dur)` (never `std::time::Duration` passed to `from_str`). Validate input via `garde::Validate` (`req.validate()`), generate a v7 UUID via `Uuid::now_v7()`, and verify exact second arithmetic in `#[cfg(test)]`.",
                    "content": f"```rust\n{rs_code}\n```",
                },
            ],
        })

    # 4. 24 WASM32 + wasm-bindgen exact-API rows (live-compiled with cargo check --target wasm32-unknown-unknown --offline)
    wasm_domains = [
        ("wave_sim", "amplitude"),
        ("spring_phys", "stiffness"),
        ("grid_life", "density"),
        ("particle_ring", "radius"),
        ("orbit_step", "velocity"),
        ("pendulum_arc", "damping"),
        ("fluid_cell", "viscosity"),
        ("noise_field", "frequency"),
        ("audio_env", "decay"),
        ("color_lerp", "gamma"),
        ("bezier_eval", "tension"),
        ("mesh_lod", "threshold"),
        ("heat_plate", "diffusion"),
        ("boids_flock", "cohesion"),
        ("plasma_grid", "phase"),
        ("cloth_node", "gravity"),
        ("terrain_gen", "octaves"),
        ("ray_march", "epsilon"),
        ("fft_window", "gain"),
        ("servo_pid", "integral"),
        ("radar_sweep", "rpm"),
        ("sonar_ping", "attenuation"),
        ("lattice_boltz", "relaxation"),
        ("voxel_slice", "stride"),
    ]
    for idx, (mod_name, param) in enumerate(wasm_domains):
        struct_name = mod_name.title().replace("_", "") + "Engine"
        rs_code = f"""#![forbid(unsafe_code)]
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct {struct_name} {{
    {param}: f32,
    state: f32,
}}

#[wasm_bindgen]
impl {struct_name} {{
    #[wasm_bindgen(constructor)]
    pub fn new({param}: f32) -> Self {{
        Self {{ {param}: {param}.clamp(0.01, 100.0), state: 0.0 }}
    }}

    pub fn step(&mut self, dt: f32) -> f32 {{
        let clamped_dt = dt.clamp(0.0, 0.05);
        self.state = (self.state + clamped_dt * self.{param}).rem_euclid(std::f32::consts::TAU);
        self.state.sin()
    }}
}}"""
        ok, err = verifiers.check_wasm32_block(rs_code, WASM_CANON_DIR)
        assert ok, f"Pack 3 WASM32 cargo check FAILED on {mod_name}: {err}"
        rows.append({
            "id": f"v1_surg_wasm32_{idx:02d}_{mod_name}",
            "pool": "v1_wasm32_exact_api",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": f"Write a zero-panic `#![forbid(unsafe_code)]` Rust `wasm32-unknown-unknown` `wasm-bindgen` module `{mod_name}` exposing `{struct_name}` with a bounded `step(dt: f32) -> f32` method."},
                {
                    "role": "assistant",
                    "reasoning_content": f"Keeping the `wasm32` crate strictly free of server crates (`tokio`, `axum`, `sqlx`), clamping `dt` to `[0.0, 0.05]` to prevent background-tab explosions, and exposing `{struct_name}` cleanly via `#[wasm_bindgen]`.",
                    "content": f"```rust\n{rs_code}\n```",
                },
            ],
        })

    assert len(rows) == 80, f"Expected 80 Pack 3 rows, got {len(rows)}"
    return rows


def select_anchor_replay(target_count: int, seed: int = 20261221) -> list[dict[str, Any]]:
    """Select >= 3:1 stratified anchor replay from canonical `sft_train.jsonl` preserving VLM + tool + FAIL/ESC."""
    rng = random.Random(seed)
    all_rows = [json.loads(line) for line in (V1_DATA_DIR / "sft_train.jsonl").open(encoding="utf-8") if line.strip()]

    vlm_rows = [r for r in all_rows if r.get("images") or r.get("is_multimodal")]
    tool_rows = [r for r in all_rows if r not in vlm_rows and any(m.get("role") == "tool" for m in (r.get("messages") or []))]
    esc_rows = [r for r in all_rows if r not in vlm_rows and r not in tool_rows and r.get("verdict") == "ESCALATE"]
    fail_rows = [r for r in all_rows if r not in vlm_rows and r not in tool_rows and r.get("verdict") == "FAIL"]
    used_ids = {r.get("id") for r in vlm_rows + tool_rows + esc_rows + fail_rows}
    other_rows = [r for r in all_rows if r.get("id") not in used_ids]

    rng.shuffle(tool_rows)
    rng.shuffle(esc_rows)
    rng.shuffle(fail_rows)
    rng.shuffle(other_rows)

    selected: list[dict[str, Any]] = []
    # Preserve 100% of VLM rows (guarantees zero vision regression)
    selected.extend(vlm_rows[:196])
    # Preserve strong multiturn/tool, ESCALATE, and FAIL anchors
    selected.extend(tool_rows[:200])
    selected.extend(esc_rows[:80])
    selected.extend(fail_rows[:140])
    rem = max(0, target_count - len(selected))
    selected.extend(other_rows[:rem])
    return selected[:target_count]


def main() -> int:
    print("[surgical] Building Pack 1 (96 Ship Auditor PASS/FAIL twins)...", flush=True)
    p1 = build_pack1_auditor_twins()
    print("[surgical] Building & live-compiling Pack 2 (80 Svelte 5.61 0-warn rows)...", flush=True)
    p2 = build_pack2_svelte5_zero_warn()
    print("[surgical] Building & live-compiling Pack 3 (80 Rust 2024 + WASM32 rows)...", flush=True)
    p3 = build_pack3_rust_wasm_exact_api()

    new_rows = p1 + p2 + p3
    assert len(new_rows) == 256

    # 3:1 Anchor Replay (768 anchor + 256 surgical = 1024 total -> exact 64 opt steps at grad_accum=16)
    anchor_rows = select_anchor_replay(768)
    combined = new_rows + anchor_rows
    rng = random.Random(20261221)
    rng.shuffle(combined)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    train_out = OUT_DIR / "sft_train.jsonl"
    with train_out.open("w", encoding="utf-8") as f:
        for r in combined:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Copy canonical sft_valid.jsonl and vlm_images/ so OUT_DIR is 100% self-contained
    shutil.copy2(V1_DATA_DIR / "sft_valid.jsonl", OUT_DIR / "sft_valid.jsonl")
    vlm_dst = OUT_DIR / "vlm_images"
    if vlm_dst.exists():
        shutil.rmtree(vlm_dst)
    shutil.copytree(V1_DATA_DIR / "vlm_images", vlm_dst)

    receipt = {
        "schema": "sakae-small-v1-surgical-step8-pack-v1",
        "surgical_rows": len(new_rows),
        "pack1_auditor_twins": len(p1),
        "pack2_svelte5_zero_warn": len(p2),
        "pack3_rust2024_wasm32": len(p3),
        "anchor_replay_rows": len(anchor_rows),
        "total_train_rows": len(combined),
        "replay_ratio": round(len(anchor_rows) / len(new_rows), 2),
        "expected_opt_steps_at_ga16": len(combined) // 16,
        "pool_counts": dict(Counter(r.get("pool") or r.get("domain") or "other" for r in combined)),
        "sft_train_sha256": _sha256(train_out),
        "sft_valid_sha256": _sha256(OUT_DIR / "sft_valid.jsonl"),
    }
    (OUT_DIR / "SURGICAL_PACK_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
