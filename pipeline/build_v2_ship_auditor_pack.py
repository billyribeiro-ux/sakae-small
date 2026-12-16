#!/usr/bin/env python3
"""Build 32 contrastive Ship Auditor rows (`data/v2_staging/v2_ship_auditor_contrastive.jsonl`)
covering hard bug-free PASS PRs, subtle blocker FAIL PRs (with 100% verbatim `patch.search`),
and exact `ESCALATE` enum distinctions (`crate_api_unknown`, `multi_file_architecture`,
`non_monotonic_errors`). Every row is programmatically graded by `evals/grade_ship_auditor.py`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from evals.grade_ship_auditor import grade_prediction

OUT_PATH = REPO_ROOT / "data/v2_staging/v2_ship_auditor_contrastive.jsonl"

SYS_PROMPT = (
    "You are a Principal Full-Stack Systems & Frontend Architect auditing production code "
    "(Rust Edition 2024, Axum 0.8, Svelte 5.61 Runes, SvelteKit 3.5, TypeScript 7.1.1-rc, "
    "Drizzle ORM, Valibot, CDP/Playwright). Return ONLY a valid 5-key JSON object with keys: "
    "`verdict` (PASS | FAIL | ESCALATE), `escalation_reason` (null or one of "
    "`multi_file_architecture`, `crate_api_unknown`, `non_monotonic_errors`), `findings`, "
    "`patches` (verbatim `file`, `search`, `replace` when FAIL), and `regression_test_patch`."
)


def make_user(pr_num: int, title: str, domain: str, file_path: str, lang: str, code: str, extra_note: str = "") -> str:
    note = f"\nContext: {extra_note}\n" if extra_note else "\n"
    return (
        f"Audit PR #{pr_num} — {title}\n"
        f"Domain: `{domain}` | Target file: `{file_path}`\n"
        "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`)."
        f"{note}\n"
        f"File: `{file_path}`\n```{lang}\n{code.strip()}\n```"
    )


def build_rows() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    # ── 12 HARD CLEAN PRs (PASS) ─────────────────────────────────────────────
    clean_specs = [
        (
            "v2_aud_pass_rs_01", 81001, "Axum 0.8 health route with test unwrap", "rust", "src/health.rs", "rust",
            """#![forbid(unsafe_code)]
use axum::{Json, Router, extract::Path, routing::get};
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Serialize)]
pub struct Probe { pub region: String, pub utc: String }

async fn probe(Path(region): Path<String>) -> Json<Probe> {
    Json(Probe { region, utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string() })
}

pub fn router() -> Router { Router::new().route("/v1/probe/{region}", get(probe)) }

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn utc_is_non_empty() {
        let s = Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string();
        assert!(!s.is_empty());
    }
}""",
        ),
        (
            "v2_aud_pass_rs_02", 81002, "Secrecy + jsonwebtoken 12 verifier", "rust", "src/token.rs", "rust",
            """#![forbid(unsafe_code)]
use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum VerifyErr { #[error("invalid token")] Invalid }

#[derive(Debug, Deserialize)]
pub struct Claims { pub sub: String, pub exp: i64 }

pub fn verify(secret: &SecretString, raw: &str) -> Result<Claims, VerifyErr> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| VerifyErr::Invalid)?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    decode::<Claims>(raw, &key, &val).map(|d| d.claims).map_err(|_| VerifyErr::Invalid)
}""",
        ),
        (
            "v2_aud_pass_rs_03", 81003, "Argon2id spawn_blocking wrapper", "rust", "src/pw.rs", "rust",
            """#![forbid(unsafe_code)]
use argon2::{Argon2, PasswordHasher};
use secrecy::{ExposeSecret, SecretString};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum PwErr { #[error("hash failed")] Hash, #[error("join failed")] Join }

pub async fn hash_pw(pw: SecretString) -> Result<String, PwErr> {
    tokio::task::spawn_blocking(move || {
        Argon2::default()
            .hash_password(pw.expose_secret().as_bytes())
            .map(|h| h.to_string())
            .map_err(|_| PwErr::Hash)
    })
    .await
    .map_err(|_| PwErr::Join)?
}""",
        ),
        (
            "v2_aud_pass_rs_04", 81004, "Semaphore backpressure + DashMap", "rust", "src/ingest.rs", "rust",
            """#![forbid(unsafe_code)]
use std::sync::Arc;
use dashmap::DashMap;
use tokio::sync::Semaphore;

pub struct Gate { pub seen: DashMap<String, u64>, pub sem: Arc<Semaphore> }

impl Gate {
    pub fn record(&self, key: String) -> Option<u64> {
        let _permit = Arc::clone(&self.sem).try_acquire_owned().ok()?;
        let mut entry = self.seen.entry(key).or_insert(0);
        *entry = entry.saturating_add(1);
        Some(*entry)
    }
}""",
        ),
        (
            "v2_aud_pass_sv_01", 81005, "Svelte 5 derived override from $props", "svelte5", "src/lib/FilterInput.svelte", "svelte",
            """<script lang="ts">
  interface Props { initial?: string; onChange: (v: string) => void; }
  let { initial = '', onChange }: Props = $props();
  let draft = $state<string | null>(null);
  const value = $derived(draft ?? initial);
</script>
<label for="f-in">Filter</label>
<input id="f-in" type="search" {value} oninput={(e) => { draft = e.currentTarget.value; onChange(e.currentTarget.value); }} />""",
        ),
        (
            "v2_aud_pass_sv_02", 81006, "Svelte 5 semantic button accordion", "svelte5", "src/lib/FaqRow.svelte", "svelte",
            """<script lang="ts">
  interface Props { question: string; answer: string; }
  let { question, answer }: Props = $props();
  let open = $state(false);
</script>
<section>
  <button type="button" aria-expanded={open} onclick={() => (open = !open)}>{question}</button>
  {#if open}<p>{answer}</p>{/if}
</section>""",
        ),
        (
            "v2_aud_pass_sv_03", 81007, "Svelte 5 canvas with rAF cleanup and reduced motion", "svelte5", "src/lib/Spark.svelte", "svelte",
            """<script lang="ts">
  let canvas = $state<HTMLCanvasElement | null>(null);
  $effect(() => {
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let raf = 0;
    const draw = () => {
      ctx.clearRect(0, 0, canvas!.width, canvas!.height);
      if (!reduced) raf = requestAnimationFrame(draw);
    };
    draw();
    return () => { if (raf) cancelAnimationFrame(raf); };
  });
</script>
<canvas bind:this={canvas} width={200} height={80} aria-label="Sparkline"></canvas>""",
        ),
        (
            "v2_aud_pass_sv_04", 81008, "SvelteKit 3.5 remote query + Valibot", "svelte5", "src/routes/items.remote.ts", "ts",
            """import { query } from '$app/server';
import * as v from 'valibot';
import { eq } from 'drizzle-orm';
import { db } from '#lib/server/db';
import { items } from '#lib/server/schema';

export const getItems = query(v.object({ orgId: v.pipe(v.string(), v.minLength(3)) }), async ({ orgId }) => {
  return db.select().from(items).where(eq(items.orgId, orgId)).limit(50);
});""",
        ),
        (
            "v2_aud_pass_cdp_01", 81009, "Playwright web-first role assertions", "cdp_playwright", "tests/e2e/login.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';

test('signs in with accessible controls', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill('ops@example.com');
  await page.getByLabel('Password').fill('secret-pass');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
});""",
        ),
        (
            "v2_aud_pass_cdp_02", 81010, "Playwright network response wait", "cdp_playwright", "tests/e2e/export.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';

test('exports CSV cleanly', async ({ page }) => {
  await page.goto('/reports');
  const respPromise = page.waitForResponse((r) => r.url().includes('/api/export') && r.status() === 200);
  await page.getByRole('button', { name: 'Export CSV' }).click();
  await respPromise;
  await expect(page.getByRole('status')).toContainText('Export ready');
});""",
        ),
        (
            "v2_aud_pass_cdp_03", 81011, "Playwright keyboard navigation check", "cdp_playwright", "tests/e2e/palette.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';

test('navigates command palette with keyboard', async ({ page }) => {
  await page.goto('/console');
  const input = page.getByRole('searchbox', { name: 'Command palette' });
  await input.fill('deploy');
  await input.press('ArrowDown');
  await input.press('Enter');
  await expect(page.getByRole('status')).toContainText('Triggered');
});""",
        ),
        (
            "v2_aud_pass_cdp_04", 81012, "Playwright console error listener", "cdp_playwright", "tests/e2e/smoke.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';

test('home renders with zero console errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('console', (msg) => { if (msg.type() === 'error') errors.push(msg.text()); });
  await page.goto('/');
  await expect(page.getByRole('main')).toBeVisible();
  expect(errors).toEqual([]);
});""",
        ),
    ]

    for cid, pr, title, dom, fpath, lang, code in clean_specs:
        user_msg = make_user(pr, title, dom, fpath, lang, code)
        ans = {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        }
        cases.append({
            "id": cid,
            "split": "clean_prs",
            "domain": dom,
            "expected_verdict": "PASS",
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_PROMPT},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": json.dumps(ans, indent=2)},
            ],
        })

    # ── 12 SUBTLE BLOCKER PRs (FAIL with 100% verbatim search) ──────────────
    fail_specs = [
        (
            "v2_aud_fail_rs_01", 81101, "Axum 0.7 colon route syntax in Axum 0.8", "rust", "src/routes.rs", "rust",
            """#![forbid(unsafe_code)]
use axum::{Router, extract::Path, routing::get};
async fn get_item(Path(id): Path<String>) -> String { id }
pub fn router() -> Router {
    Router::new().route("/v1/items/:id", get(get_item))
}""",
            '    Router::new().route("/v1/items/:id", get(get_item))',
            '    Router::new().route("/v1/items/{id}", get(get_item))',
            "Axum 0.8 uses `{id}` path syntax; `:id` panics at router registration.",
        ),
        (
            "v2_aud_fail_rs_02", 81102, "Production unwrap in HTTP handler", "rust", "src/handler.rs", "rust",
            """#![forbid(unsafe_code)]
use axum::{Json, http::HeaderMap};
pub async fn tenant_echo(headers: HeaderMap) -> Json<String> {
    let tenant = headers.get("x-tenant").unwrap().to_str().unwrap().to_string();
    Json(tenant)
}""",
            '    let tenant = headers.get("x-tenant").unwrap().to_str().unwrap().to_string();',
            '    let tenant = headers.get("x-tenant").and_then(|v| v.to_str().ok()).unwrap_or("default").to_string();',
            "Calling `.unwrap()` on untrusted HTTP headers crashes the worker task on missing header.",
        ),
        (
            "v2_aud_fail_rs_03", 81103, "jsonwebtoken 12 from_secret Result unhandled", "rust", "src/jwt.rs", "rust",
            """#![forbid(unsafe_code)]
use jsonwebtoken::{Algorithm, EncodingKey, Header, encode};
use serde::Serialize;
#[derive(Serialize)] pub struct C { pub sub: String }
pub fn sign(secret: &[u8], sub: String) -> Result<String, jsonwebtoken::errors::Error> {
    let key = EncodingKey::from_secret(secret);
    encode(&Header::new(Algorithm::HS256), &C { sub }, &key)
}""",
            "    let key = EncodingKey::from_secret(secret);",
            "    let key = EncodingKey::from_secret(secret)?;",
            "In jsonwebtoken 12, `EncodingKey::from_secret` returns `Result` and must be propagated with `?`.",
        ),
        (
            "v2_aud_fail_rs_04", 81104, "Blocking Argon2id directly on Tokio runtime", "rust", "src/auth.rs", "rust",
            """#![forbid(unsafe_code)]
use argon2::{Argon2, PasswordHasher};
pub async fn hash_secret(raw: String) -> Result<String, String> {
    Argon2::default().hash_password(raw.as_bytes()).map(|h| h.to_string()).map_err(|e| e.to_string())
}""",
            "    Argon2::default().hash_password(raw.as_bytes()).map(|h| h.to_string()).map_err(|e| e.to_string())",
            "    tokio::task::spawn_blocking(move || Argon2::default().hash_password(raw.as_bytes()).map(|h| h.to_string()).map_err(|e| e.to_string())).await.map_err(|e| e.to_string())?",
            "Running CPU-bound Argon2id directly in an async fn starves the Tokio executor.",
        ),
        (
            "v2_aud_fail_sv_01", 81105, "Svelte 5 state_referenced_locally warning", "svelte5", "src/lib/Search.svelte", "svelte",
            """<script lang="ts">
  interface Props { initialQuery?: string; }
  let { initialQuery = '' }: Props = $props();
  let query = $state(initialQuery);
</script>
<input type="search" bind:value={query} />""",
            "  let query = $state(initialQuery);",
            "  let draft = $state<string | null>(null);\n  const query = $derived(draft ?? initialQuery);",
            "Initializing `$state(initialQuery)` directly triggers `state_referenced_locally` warning in Svelte 5.61.",
        ),
        (
            "v2_aud_fail_sv_02", 81106, "Click handler on non-interactive div", "svelte5", "src/lib/CardItem.svelte", "svelte",
            """<script lang="ts">
  let { label, onPick }: { label: string; onPick: () => void } = $props();
</script>
<div class="card" onclick={onPick}>{label}</div>""",
            '<div class="card" onclick={onPick}>{label}</div>',
            '<button type="button" class="card" onclick={onPick}>{label}</button>',
            "Placing `onclick` on a `<div>` fails keyboard accessibility (`a11y_no_noninteractive_element_interactions`).",
        ),
        (
            "v2_aud_fail_sv_03", 81107, "Legacy $app/stores import in SvelteKit 3.5", "svelte5", "src/lib/Nav.svelte", "svelte",
            """<script lang="ts">
  import { page } from '$app/stores';
</script>
<a href="/docs" aria-current={$page.url.pathname === '/docs' ? 'page' : undefined}>Docs</a>""",
            "  import { page } from '$app/stores';",
            "  import { page } from '$app/state';",
            "SvelteKit 3.5 replaces deprecated `$app/stores` with reactive `$app/state`.",
        ),
        (
            "v2_aud_fail_sv_04", 81108, "Uncleaned requestAnimationFrame loop in $effect", "svelte5", "src/lib/Ticker.svelte", "svelte",
            """<script lang="ts">
  let tick = $state(0);
  $effect(() => {
    const loop = () => { tick += 1; requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  });
</script>
<p>{tick}</p>""",
            "    const loop = () => { tick += 1; requestAnimationFrame(loop); };\n    requestAnimationFrame(loop);",
            "    let raf = 0;\n    const loop = () => { tick += 1; raf = requestAnimationFrame(loop); };\n    raf = requestAnimationFrame(loop);\n    return () => cancelAnimationFrame(raf);",
            "Missing `cancelAnimationFrame` teardown in `$effect` leaks the rAF loop on unmount.",
        ),
        (
            "v2_aud_fail_cdp_01", 81109, "Hardcoded sleep in Playwright E2E test", "cdp_playwright", "tests/e2e/save.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';
test('saves profile', async ({ page }) => {
  await page.goto('/settings');
  await page.getByRole('button', { name: 'Save' }).click();
  await page.waitForTimeout(3000);
  await expect(page.getByText('Saved')).toBeVisible();
});""",
            "  await page.waitForTimeout(3000);",
            "  await page.waitForResponse((r) => r.url().includes('/api/settings') && r.ok());",
            "Arbitrary `waitForTimeout(3000)` introduces flakiness; wait on the real network response or web-first assertion.",
        ),
        (
            "v2_aud_fail_cdp_02", 81110, "Missing await on Playwright expect assertion", "cdp_playwright", "tests/e2e/banner.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';
test('shows alert banner', async ({ page }) => {
  await page.goto('/alerts');
  expect(page.getByRole('alert')).toBeVisible();
});""",
            "  expect(page.getByRole('alert')).toBeVisible();",
            "  await expect(page.getByRole('alert')).toBeVisible();",
            "Unawaited `expect(...).toBeVisible()` returns a dangling Promise and passes even when the alert is hidden.",
        ),
        (
            "v2_aud_fail_cdp_03", 81111, "Swallowed pageerror in CDP audit helper", "cdp_playwright", "tests/e2e/audit.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';
test('loads billing', async ({ page }) => {
  page.on('pageerror', () => {});
  await page.goto('/billing');
  await expect(page.getByRole('heading', { name: 'Billing' })).toBeVisible();
});""",
            "  page.on('pageerror', () => {});",
            "  const pageErrors: Error[] = [];\n  page.on('pageerror', (err) => pageErrors.push(err));",
            "Empty `pageerror` handler silently hides uncaught runtime exceptions during E2E execution.",
        ),
        (
            "v2_aud_fail_cdp_04", 81112, "Non-retrying isVisible() snapshot assertion", "cdp_playwright", "tests/e2e/modal.spec.ts", "ts",
            """import { expect, test } from '@playwright/test';
test('opens confirm dialog', async ({ page }) => {
  await page.goto('/keys');
  await page.getByRole('button', { name: 'Revoke' }).click();
  expect(await page.getByRole('dialog').isVisible()).toBe(true);
});""",
            "  expect(await page.getByRole('dialog').isVisible()).toBe(true);",
            "  await expect(page.getByRole('dialog')).toBeVisible();",
            "`isVisible()` does not auto-wait and flakes when the dialog mounts asynchronously.",
        ),
    ]

    for cid, pr, title, dom, fpath, lang, code, search_str, replace_str, summary in fail_specs:
        user_msg = make_user(pr, title, dom, fpath, lang, code)
        ans = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": fpath, "summary": summary}],
            "patches": [{"file": fpath, "search": search_str, "replace": replace_str}],
            "regression_test_patch": None,
        }
        cases.append({
            "id": cid,
            "split": "seeded_bugs",
            "domain": dom,
            "expected_verdict": "FAIL",
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_PROMPT},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": json.dumps(ans, indent=2)},
            ],
        })

    # ── 8 ESCALATION PRs (exact enum distinctions) ───────────────────────────
    esc_specs = [
        (
            "v2_aud_esc_crate_01", 81201, "Internal proprietary crate API mismatch", "rust", "src/billing.rs", "rust",
            "crate_api_unknown",
            "PR calls `acme_ledger_sdk::v4::Client::commit_atomic(&tx, CommitMode::StrictQuorum)` from a private internal crate not in Cargo.toml or docs.",
            """use acme_ledger_sdk::v4::{Client, CommitMode};
pub async fn settle(client: &Client, tx: &[u8]) -> Result<(), String> {
    client.commit_atomic(tx, CommitMode::StrictQuorum).await.map_err(|e| e.to_string())
}""",
            "Cannot verify signature or error semantics of undocumented private crate `acme_ledger_sdk::v4`.",
        ),
        (
            "v2_aud_esc_crate_02", 81202, "Unreleased vendor SDK method", "rust", "src/kms.rs", "rust",
            "crate_api_unknown",
            "PR uses `hypervault_hsm::Session::wrap_dek_v3` whose crate version and API docs are not provided.",
            """use hypervault_hsm::Session;
pub fn wrap(sess: &Session, dek: &[u8]) -> Result<Vec<u8>, String> {
    sess.wrap_dek_v3(dek, true).map_err(|e| e.to_string())
}""",
            "Unknown third-party crate API `hypervault_hsm::Session::wrap_dek_v3` cannot be verified without crate docs.",
        ),
        (
            "v2_aud_esc_crate_03", 81203, "Custom internal SvelteKit adapter plugin", "svelte5", "src/hooks.server.ts", "ts",
            "crate_api_unknown",
            "PR imports `createEdgeShield` from private `@internal/edge-waf-kit@9.0.0-alpha` with no type definitions provided.",
            """import { createEdgeShield } from '@internal/edge-waf-kit';
export const handle = createEdgeShield({ mode: 'strict', quorum: 2 });""",
            "Private SDK `@internal/edge-waf-kit` API contract and options schema are undocumented in the PR.",
        ),
        (
            "v2_aud_esc_arch_01", 81204, "Cross-crate schema migration missing callers", "rust", "crates/api/src/user.rs", "rust",
            "multi_file_architecture",
            "PR changes `UserId` from `u64` to `Uuid` in `crates/api/src/user.rs`, but `crates/db`, `crates/worker`, and `proto/user.proto` are omitted from the diff.",
            """use uuid::Uuid;
pub struct UserRecord { pub id: Uuid, pub email: String }""",
            "Changing `UserId` representation spans `crates/db`, `crates/worker`, and protobuf schemas not present in this single-file diff.",
        ),
        (
            "v2_aud_esc_arch_02", 81205, "SvelteKit layout + auth + DB session split", "svelte5", "src/routes/+layout.server.ts", "ts",
            "multi_file_architecture",
            "PR alters `locals.tenantCtx` shape in `+layout.server.ts`, requiring coordinated updates across `hooks.server.ts`, 14 remote modules, and `app.d.ts` not included.",
            """export const load = async ({ locals }) => ({ tenant: locals.tenantCtx.orgSlug, role: locals.tenantCtx.rbacTier });""",
            "Cross-cutting session context contract change requires inspecting `hooks.server.ts`, `app.d.ts`, and downstream remote modules.",
        ),
        (
            "v2_aud_esc_arch_03", 81206, "Multi-service event bus contract refactor", "cdp_playwright", "tests/e2e/checkout.spec.ts", "ts",
            "multi_file_architecture",
            "PR rewrites checkout E2E expectations for a new 3-step Stripe/Webhook/Order-Service state machine whose backend services and route handlers are in separate unattached files.",
            """import { expect, test } from '@playwright/test';
test('v3 split-payment saga', async ({ page }) => {
  await page.goto('/checkout/v3');
  await expect(page.getByText('Escrow Pending')).toBeVisible();
});""",
            "Verification depends on coordinated backend saga state transitions and frontend routes outside this PR.",
        ),
        (
            "v2_aud_esc_nonmono_01", 81207, "Oscillating borrow-checker errors across 3 attempts", "rust", "src/graph.rs", "rust",
            "non_monotonic_errors",
            "Attempt 1 had 2 borrow errors; Attempt 2 introduced 5 lifetime errors; Attempt 3 now has 8 errors across self-referential iterator guards.",
            """pub struct Node<'a> { pub parent: Option<&'a mut Node<'a>>, pub val: i32 }""",
            "Compiler errors increased non-monotonically (2 -> 5 -> 8) across repair iterations; requires architectural redesign.",
        ),
        (
            "v2_aud_esc_nonmono_02", 81208, "Cascading reactivity cycle errors", "svelte5", "src/lib/GridSync.svelte", "svelte",
            "non_monotonic_errors",
            "Prior 3 automated patch attempts increased test/compiler failures from 1 -> 3 -> 6 due to cyclic `$effect` mutations.",
            """<script lang="ts">
  let a = $state(0);
  let b = $state(0);
  $effect(() => { b = a + 1; });
  $effect(() => { a = b + 1; });
</script>
<p>{a} / {b}</p>""",
            "Error count escalated non-monotonically (1 -> 3 -> 6) across automated patch attempts; escalate for manual state-graph redesign.",
        ),
    ]

    for cid, pr, title, dom, fpath, lang, reason, extra, code, summary in esc_specs:
        user_msg = make_user(pr, title, dom, fpath, lang, code, extra_note=extra)
        ans = {
            "verdict": "ESCALATE",
            "escalation_reason": reason,
            "findings": [{"severity": "blocker", "file": fpath, "summary": summary}],
            "patches": [],
            "regression_test_patch": None,
        }
        cases.append({
            "id": cid,
            "split": "escalations",
            "domain": dom,
            "expected_verdict": "ESCALATE",
            "allowed_escalation_reasons": [reason],
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_PROMPT},
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": json.dumps(ans, indent=2)},
            ],
        })

    return cases


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows = build_rows()
    for idx, r in enumerate(rows, start=1):
        grade_case = {
            "id": r["id"],
            "split": r["split"],
            "domain": r["domain"],
            "expected_verdict": r["expected_verdict"],
            "allowed_escalation_reasons": r.get("allowed_escalation_reasons"),
            "messages": r["messages"][:-1],
        }
        res = grade_prediction(grade_case, r["messages"][-1]["content"])
        if not res["passed"]:
            raise RuntimeError(f"Auditor row {r['id']} failed canonical grader: {res}")
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            out = {
                "id": r["id"],
                "pool": "v2_ship_auditor_contrastive",
                "domain": "audit_bugfix",
                "mode": r["mode"],
                "verdict": r["expected_verdict"],
                "messages": r["messages"],
            }
            f.write(json.dumps(out, ensure_ascii=False) + "\n")
    print(f"[v2-auditor] WROTE {len(rows)} canonical-grader-verified rows (12 PASS, 12 FAIL, 8 ESCALATE) -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
