#!/usr/bin/env python3
"""Generate the self-contained Dec 10, 2026 Ship-Auditor Benchmark (`SAB70_v2`).

Produces 70 cases in `ship_auditor_bench_v2_2026.jsonl`:
  - 40 `seeded_bugs` (`FAIL`): 14 `rust_edition_2024`, 14 `svelte5_sk35_drizzle`, 12 `cdp_playwright`
  - 20 `clean_prs` (`PASS`): 7 `rust_edition_2024`, 7 `svelte5_sk35_drizzle`, 6 `cdp_playwright`
  - 10 `hard_escalations` (`ESCALATE`): 4 `rust_edition_2024`, 3 `svelte5_sk35_drizzle`, 3 `cdp_playwright`

100% disjoint from all `sakae_clean_v1` / `sakae_clean_v2` training domains, slugs, prompts,
and templates.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT_PATH = Path(__file__).resolve().parent / "ship_auditor_bench_v2_2026.jsonl"

SYSTEM_PROMPT = (
    "You are a Principal Full-Stack Systems & Frontend Architect auditing production code "
    "(Svelte 5.60 Runes, SvelteKit 3.5, TypeScript 7.1.1-rc, Vite+ 1.10.0, Drizzle 0.45 + postgres@4 timestamptz, "
    "Valibot 1.6, Better Auth 1.7.30, CDP/Playwright 1.65, Rust 1.100.1 Edition 2024, Axum 0.8.9, "
    "SQLx 0.9, jsonwebtoken 12, argon2 0.6, jiff 1.1.1, zero prod unwrap/expect). "
    "Respond with ONLY a single raw JSON object (no markdown fences, no prose) with exact keys:\n"
    '- "verdict": "PASS" | "FAIL" | "ESCALATE"\n'
    '- "escalation_reason": null when verdict is "PASS" or "FAIL"; when verdict is "ESCALATE" must be one of '
    '"multi_file_architecture", "crate_api_unknown", or "non_monotonic_errors"\n'
    '- "findings": [] when "PASS"; non-empty array of {"severity":"blocker"|"major"|"minor","file":string,"summary":string} when "FAIL" or "ESCALATE"\n'
    '- "patches": [] when "PASS" or "ESCALATE"; non-empty array of {"file":string,"search":string,"replace":string} (exact verbatim search != replace) when "FAIL"\n'
    '- "regression_test_patch": null when "PASS" or "ESCALATE"; null or string/object when "FAIL"'
)


def _case(
    cid: str,
    pr_number: int,
    split: str,
    domain: str,
    expected_verdict: str,
    pr_title: str,
    file_path: str,
    lang: str,
    code: str,
    *,
    bug_class: str = "",
    allowed_escalation_reasons: list[str] | None = None,
) -> dict[str, Any]:
    user_prompt = (
        f"Audit PR #{pr_number} — {pr_title}\n"
        f"Domain: `{domain}` | Target file: `{file_path}`\n"
        "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
        f"```{lang}\n{code.strip()}\n```"
    )
    row: dict[str, Any] = {
        "id": cid,
        "pr_number": pr_number,
        "split": split,
        "domain": domain,
        "expected_verdict": expected_verdict,
        "file_path": file_path,
        "bug_class": bug_class,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    if allowed_escalation_reasons:
        row["allowed_escalation_reasons"] = allowed_escalation_reasons
    return row


def build_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    pr_num = 4100

    def _next_pr() -> int:
        nonlocal pr_num
        pr_num += 1
        return pr_num

    # =========================================================================
    # 1. SEEDED BUGS (40 cases: 14 rust_edition_2024, 14 svelte5_sk35_drizzle, 12 cdp_playwright)
    # =========================================================================
    rust_bugs = [
        (
            "sab2_bug_rs_01",
            "Northstar Clearinghouse — payout lookup handler",
            "services/clearinghouse/src/payouts.rs",
            "rust",
            "prod_unwrap_on_lookup",
            """
use axum::{Json, Router, extract::{Path, State}, http::StatusCode, routing::get};
use dashmap::DashMap;
use std::sync::Arc;

async fn fetch_payout(
    State(store): State<Arc<DashMap<String, u64>>>,
    Path(payout_id): Path<String>,
) -> (StatusCode, Json<u64>) {
    let cents = *store.get(&payout_id).unwrap().value();
    (StatusCode::OK, Json(cents))
}

pub fn routes(store: Arc<DashMap<String, u64>>) -> Router {
    Router::new().route("/v1/payouts/{payout_id}", get(fetch_payout)).with_state(store)
}
""",
        ),
        (
            "sab2_bug_rs_02",
            "Redwood Customs — tariff detail route",
            "services/customs/src/tariffs.rs",
            "rust",
            "axum07_colon_route",
            """
use axum::{Json, Router, extract::Path, http::StatusCode, routing::get};

async fn tariff_detail(Path(code): Path<String>) -> (StatusCode, Json<String>) {
    (StatusCode::OK, Json(code))
}

pub fn tariff_router() -> Router {
    Router::new().route("/v1/tariffs/:code", get(tariff_detail))
}
""",
        ),
        (
            "sab2_bug_rs_03",
            "Solstice Aviation — departure timestamp helper",
            "services/flightplan/src/clock.rs",
            "rust",
            "unmaintained_chrono",
            """
use chrono::{DateTime, Utc};

pub fn departure_stamp() -> String {
    let now: DateTime<Utc> = Utc::now();
    now.to_rfc3339()
}
""",
        ),
        (
            "sab2_bug_rs_04",
            "Meridian BioLab — tenant header extractor",
            "services/biolab/src/auth_hdr.rs",
            "rust",
            "prod_expect_header",
            """
use axum::http::{HeaderMap, StatusCode};

pub fn extract_tenant(headers: &HeaderMap) -> Result<String, StatusCode> {
    let raw = headers.get("x-tenant-id").expect("tenant header must exist");
    let text = raw.to_str().expect("tenant header must be valid UTF-8");
    Ok(text.to_owned())
}
""",
        ),
        (
            "sab2_bug_rs_05",
            "Copperhead Metering — usage aggregation query",
            "services/metering/src/repo.rs",
            "rust",
            "sqlx_format_injection",
            """
use sqlx::{PgPool, Row};

pub async fn sum_usage(pool: &PgPool, meter_id: &str) -> Result<i64, sqlx::Error> {
    let sql = format!("SELECT COALESCE(SUM(kwh), 0) AS total FROM meter_events WHERE meter_id = '{}'", meter_id);
    let row = sqlx::query(&sql).fetch_one(pool).await?;
    Ok(row.try_get::<i64, _>("total")?)
}
""",
        ),
        (
            "sab2_bug_rs_06",
            "Tundra Logistics — admin bearer token guard",
            "services/tundra/src/jwt_guard.rs",
            "rust",
            "jwt_insecure_decode_in_auth",
            """
use jsonwebtoken::dangerous::insecure_decode;
use serde::Deserialize;

#[derive(Debug, Deserialize)]
pub struct OperatorClaims {
    pub sub: String,
    pub role: String,
}

pub fn authorize_admin(bearer_token: &str) -> bool {
    match insecure_decode::<OperatorClaims>(bearer_token) {
        Ok(data) => data.claims.role == "admin",
        Err(_) => false,
    }
}
""",
        ),
        (
            "sab2_bug_rs_07",
            "Caldera Refinery — service manifest update",
            "services/caldera/Cargo.toml",
            "toml",
            "legacy_sqlx_feature",
            """
[package]
name = "caldera-refinery"
version = "0.1.0"
edition = "2024"

[dependencies]
axum = "0.8.9"
tokio = { version = "1.54.1", features = ["full"] }
sqlx = { version = "0.9.1", features = ["runtime-tokio-rustls", "postgres"] }
""",
        ),
        (
            "sab2_bug_rs_08",
            "Boreal Transit — operator password hashing helper",
            "services/boreal/src/passwords.rs",
            "rust",
            "legacy_argon2_salt",
            """
use argon2::{Argon2, PasswordHasher};
use argon2::password_hash::SaltString;

pub fn hash_operator_secret(secret: &[u8]) -> Result<String, String> {
    let salt = SaltString::generate(&mut rand::thread_rng());
    Argon2::default()
        .hash_password(secret, &salt)
        .map(|h| h.to_string())
        .map_err(|e| e.to_string())
}
""",
        ),
        (
            "sab2_bug_rs_09",
            "Stratos Telemetry — event intake router",
            "services/stratos/src/intake.rs",
            "rust",
            "global_mutable_test_state_race",
            """
use axum::{Json, Router, http::StatusCode, routing::{get, post}};
use std::sync::{Mutex, OnceLock};

static EVENTS: OnceLock<Mutex<Vec<String>>> = OnceLock::new();

async fn push_event(Json(ev): Json<String>) -> StatusCode {
    if let Ok(mut guard) = EVENTS.get_or_init(|| Mutex::new(Vec::new())).lock() {
        guard.push(ev);
    }
    StatusCode::CREATED
}

async fn count_events() -> Json<usize> {
    let n = EVENTS.get_or_init(|| Mutex::new(Vec::new())).lock().map(|g| g.len()).unwrap_or(0);
    Json(n)
}

pub fn app() -> Router {
    Router::new().route("/events", post(push_event).get(count_events))
}
""",
        ),
        (
            "sab2_bug_rs_10",
            "Cobalt-Free Titanium Foundry — furnace reheat endpoint",
            "services/titanium/src/backoff.rs",
            "rust",
            "blocking_sleep_in_async",
            """
use axum::{http::StatusCode, routing::post, Router};
use std::time::Duration;

async fn trigger_reheat() -> StatusCode {
    std::thread::sleep(Duration::from_secs(5));
    StatusCode::ACCEPTED
}

pub fn furnace_router() -> Router {
    Router::new().route("/furnace/reheat", post(trigger_reheat))
}
""",
        ),
        (
            "sab2_bug_rs_11",
            "Kodiak Maritime — cargo manifest tonnage calculator",
            "services/kodiak/src/manifest.rs",
            "rust",
            "unchecked_unwrap_parse_u32",
            """
pub fn total_manifest_kg(raw_weights: &[&str]) -> u32 {
    let mut sum: u32 = 0;
    for w in raw_weights {
        sum += w.trim().parse::<u32>().unwrap();
    }
    sum
}
""",
        ),
        (
            "sab2_bug_rs_12",
            "Vanguard Grid — wildcard proxy forwarder",
            "services/vanguard/src/proxy.rs",
            "rust",
            "axum07_wildcard_syntax",
            """
use axum::{Router, extract::Path, http::StatusCode, routing::get};

async fn forward_path(Path(rest): Path<String>) -> (StatusCode, String) {
    (StatusCode::OK, rest)
}

pub fn proxy_router() -> Router {
    Router::new().route("/proxy/*rest", get(forward_path))
}
""",
        ),
        (
            "sab2_bug_rs_13",
            "Polaris Customs — UTC schedule cutoff formatter",
            "services/polaris/src/schedule.rs",
            "rust",
            "deprecated_jiff_zoned",
            """
use jiff::{Timestamp, Zoned, tz::TimeZone};

pub fn local_cutoff(ts: Timestamp) -> Zoned {
    ts.to_zoned(TimeZone::UTC)
}
""",
        ),
        (
            "sab2_bug_rs_14",
            "Sirocco Payments — ledger entry listing handler",
            "services/sirocco/src/ledger.rs",
            "rust",
            "unused_import_and_mutex_unwrap",
            """
use axum::{Json, Router, extract::State, http::StatusCode, routing::{get, post}};
use std::sync::{Arc, Mutex};

async fn list_entries(State(entries): State<Arc<Mutex<Vec<String>>>>) -> (StatusCode, Json<Vec<String>>) {
    let snapshot = entries.lock().unwrap().clone();
    (StatusCode::OK, Json(snapshot))
}

pub fn ledger_router(entries: Arc<Mutex<Vec<String>>>) -> Router {
    Router::new().route("/v1/entries", get(list_entries)).with_state(entries)
}
""",
        ),
    ]
    for cid, title, fp, lang, bcls, code in rust_bugs:
        cases.append(_case(cid, _next_pr(), "seeded_bugs", "rust_edition_2024", "FAIL", title, fp, lang, code, bug_class=bcls))

    svelte_bugs = [
        (
            "sab2_bug_sv_01",
            "Summit Payroll — pay cycle counter view",
            "apps/payroll/src/routes/cycles/+page.svelte",
            "svelte",
            "svelte5_invalid_rune_import",
            """
<script lang="ts">
  import { $state, $derived } from 'svelte';

  let count = $state(0);
  let doubled = $derived(count * 2);
</script>

<button type="button" onclick={() => count += 1}>
  Count: {count} ({doubled})
</button>
""",
        ),
        (
            "sab2_bug_sv_02",
            "Helios Fleet — vehicle speed card component",
            "apps/fleet/src/lib/VehicleCard.svelte",
            "svelte",
            "svelte5_dollar_prefixed_var",
            """
<script lang="ts">
  const $speed = $state(0);
  const $kph = $derived($speed * 1.609);
</script>

<p>{$kph.toFixed(1)} km/h</p>
""",
        ),
        (
            "sab2_bug_sv_03",
            "Atrium Clinics — triage queue counter page",
            "apps/clinics/src/routes/triage/+page.svelte",
            "svelte",
            "svelte5_bare_statement_rune",
            """
<script lang="ts">
  $state(queueCount: number = 0);
  $derived(label = queueCount > 0 ? 'Waiting' : 'Clear');
</script>

<button type="button" onclick={() => queueCount += 1}>{label}: {queueCount}</button>
""",
        ),
        (
            "sab2_bug_sv_04",
            "Paladin Brokerage — order row component",
            "apps/brokerage/src/components/OrderRow.svelte",
            "svelte",
            "svelte4_legacy_syntax",
            """
<script lang="ts">
  export let qty = 1;
  export let price = 25;
  $: subtotal = qty * price;
</script>

<button on:click={() => qty += 1}>Total: ${subtotal}</button>
""",
        ),
        (
            "sab2_bug_sv_05",
            "Monarch Logistics — shipment weight filter page",
            "apps/logistics/src/routes/shipments/+page.svelte",
            "svelte",
            "sk2_legacy_stores_and_dollar_lib",
            """
<script lang="ts">
  import { page } from '$app/stores';
  import { formatWeight } from '$lib/format';

  let weight = $derived(Number($page.url.searchParams.get('kg') ?? '0'));
</script>

<p>{formatWeight(weight)}</p>
""",
        ),
        (
            "sab2_bug_sv_06",
            "Vertex Insurance — Vite build configuration",
            "apps/insurance/vite.config.ts",
            "ts",
            "legacy_vite_and_svelte_config",
            """
// Paired with svelte.config.js for adapter configuration
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [sveltekit()],
});
""",
        ),
        (
            "sab2_bug_sv_07",
            "Horizon Telecom — SIM status toggle button",
            "apps/telecom/src/routes/sim/+page.svelte",
            "svelte",
            "banned_tailwind_and_lucide",
            """
<script lang="ts">
  import { Signal } from 'lucide-svelte';
  let active = $state(true);
</script>

<button class="flex items-center gap-2 bg-slate-900 text-white p-4 rounded-xl" onclick={() => (active = !active)}>
  <Signal size={16} />
  {active ? 'Online' : 'Offline'}
</button>

<style>
  @tailwind base;
  @tailwind utilities;
</style>
""",
        ),
        (
            "sab2_bug_sv_08",
            "Keystone Treasury — bond coupon list page",
            "apps/treasury/src/routes/bonds/+page.svelte",
            "svelte",
            "legacy_at_const_and_each_of",
            """
<script lang="ts">
  let bonds = $state([{ id: 'b1', coupon: 4.5 }, { id: 'b2', coupon: 5.1 }]);
</script>

<ul>
  {#each bonds of bonds}
    {@const bps = Math.round(bonds.coupon * 100)}
    <li>{bps} bps</li>
  {/each}
</ul>
""",
        ),
        (
            "sab2_bug_sv_09",
            "Calypso Genomics — assay samples table schema",
            "apps/genomics/src/lib/server/schema.ts",
            "ts",
            "drizzle_missing_timestamptz",
            """
import { pgTable, text, timestamp, uuid } from 'drizzle-orm/pg-core';

export const assaySamples = pgTable('assay_samples', {
  id: uuid('id').defaultRandom().primaryKey(),
  barcode: text('barcode').notNull().unique(),
  collectedAt: timestamp('collected_at').defaultNow().notNull(),
});
""",
        ),
        (
            "sab2_bug_sv_10",
            "Argon Energy — meter cache API endpoint",
            "apps/energy/src/routes/api/meters/+server.ts",
            "ts",
            "legacy_cloudflare_platform_env",
            """
import { json } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

// Configured via wrangler.toml kv_namespaces
export const GET: RequestHandler = async ({ platform }) => {
  const cached = await platform?.env.METERS_KV.get('latest');
  return json({ cached });
};
""",
        ),
        (
            "sab2_bug_sv_11",
            "Pinnacle Freight — web package manifest",
            "apps/freight/package.json",
            "json",
            "banned_ts702_and_svelte_check",
            """
{
  "name": "pinnacle-freight-web",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite dev",
    "build": "vite build",
    "check": "svelte-check --tsconfig ./tsconfig.json"
  },
  "devDependencies": {
    "@sveltejs/kit": "3.5.2",
    "svelte": "5.60.2",
    "svelte-check": "4.7.9",
    "typescript": "7.0.2",
    "vite": "8.4.2"
  }
}
""",
        ),
        (
            "sab2_bug_sv_12",
            "Vespera Media — server request hook",
            "apps/media/src/hooks.server.ts",
            "ts",
            "sk2_legacy_env_and_environment",
            """
import { building } from '$app/environment';
import { API_SECRET } from '$env/static/private';
import type { Handle } from '@sveltejs/kit';

export const handle: Handle = async ({ event, resolve }) => {
  event.locals.hasSecret = !building && Boolean(API_SECRET);
  return resolve(event);
};
""",
        ),
        (
            "sab2_bug_sv_13",
            "Aegis Dental — client application entrypoint",
            "apps/dental/src/main.ts",
            "ts",
            "svelte4_new_app_constructor",
            """
import App from './App.svelte';

const target = document.getElementById('app');
if (target) {
  new App({ target, props: { clinic: 'Aegis North' } });
}
""",
        ),
        (
            "sab2_bug_sv_14",
            "Cascade Agritech — soil plot creation endpoint",
            "apps/agritech/src/routes/api/plots/+server.ts",
            "ts",
            "missing_valibot_validation_and_legacy_json",
            """
import { json } from '@sveltejs/kit';
import { db } from '#lib/server/db.ts';
import { soilPlots } from '#lib/server/schema.ts';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ request }) => {
  const body = await request.json();
  const [created] = await db.insert(soilPlots).values(body).returning();
  return json(created, { status: 201 });
};
""",
        ),
    ]
    for cid, title, fp, lang, bcls, code in svelte_bugs:
        cases.append(_case(cid, _next_pr(), "seeded_bugs", "svelte5_sk35_drizzle", "FAIL", title, fp, lang, code, bug_class=bcls))

    cdp_bugs = [
        (
            "sab2_bug_cdp_01",
            "Equinox Ticketing — checkout smoke test",
            "e2e/ticketing/checkout.spec.ts",
            "ts",
            "playwright_swallowed_pageerror",
            """
import { test, expect } from '@playwright/test';

test('checkout page loads', async ({ page }) => {
  page.on('pageerror', () => {
    // ignore runtime errors during hydration
  });
  await page.goto('/checkout');
  await page.waitForTimeout(3000);
  await expect(page.locator('h1')).toBeVisible();
});
""",
        ),
        (
            "sab2_bug_cdp_02",
            "Banyan Healthcare — appointment booking E2E test",
            "e2e/healthcare/appointments.spec.ts",
            "ts",
            "playwright_arbitrary_sleep_and_no_status_assert",
            """
import { test, expect } from '@playwright/test';

test('submits booking form', async ({ page }) => {
  await page.goto('/appointments');
  await page.fill('input[name="patient"]', 'Ana Silva');
  await page.click('button[type="submit"]');
  await page.waitForTimeout(4000);
  const text = await page.locator('.confirmation').textContent();
  expect(text).toBeTruthy();
});
""",
        ),
        (
            "sab2_bug_cdp_03",
            "Trident Maritime — vessel badge CDP reader",
            "tools/cdp/inspect_manifest.ts",
            "ts",
            "cdp_eval_injection",
            """
import type { CDPSession } from 'playwright-core';

export async function readVesselBadge(cdp: CDPSession, vesselId: string): Promise<string> {
  const res = await cdp.send('Runtime.evaluate', {
    expression: `document.querySelector('[data-vessel="${vesselId}"]')?.textContent ?? ''`,
    returnByValue: true,
  });
  return String(res.result.value ?? '');
}
""",
        ),
        (
            "sab2_bug_cdp_04",
            "Kiteworks Billing — invoice table refresh test",
            "e2e/billing/invoices.spec.ts",
            "ts",
            "playwright_no_assertion_and_networkidle",
            """
import { test } from '@playwright/test';

test('invoice table renders without errors', async ({ page }) => {
  await page.goto('http://127.0.0.1:4173/invoices', { waitUntil: 'networkidle' });
  await page.getByRole('button', { name: 'Refresh' }).click();
});
""",
        ),
        (
            "sab2_bug_cdp_05",
            "Orion Legal — docket title capture helper",
            "tools/cdp/capture_docket.ts",
            "ts",
            "cdp_browser_leak_no_finally",
            """
import { chromium } from 'playwright-core';

export async function captureDocketTitle(url: string): Promise<string> {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  await page.goto(url);
  const title = await page.title();
  await browser.close();
  return title;
}
""",
        ),
        (
            "sab2_bug_cdp_06",
            "Albatross Cargo — Playwright test runner config",
            "e2e/cargo/playwright.config.ts",
            "ts",
            "playwright_insecure_tls_and_npm_webserver",
            """
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  use: {
    baseURL: 'https://staging.albatross.internal',
    ignoreHTTPSErrors: true,
  },
  webServer: {
    command: 'npm run preview',
    port: 4173,
  },
});
""",
        ),
        (
            "sab2_bug_cdp_07",
            "Halcyon Energy — dashboard HTTP status audit",
            "tools/cdp/audit_dashboard.ts",
            "ts",
            "cdp_listener_attached_after_goto",
            """
import { chromium } from 'playwright-core';

export async function checkDashboardStatus(url: string): Promise<number[]> {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    await page.goto(url);
    const failed: number[] = [];
    page.on('response', (res) => {
      if (res.status() >= 400) failed.push(res.status());
    });
    return failed;
  } finally {
    await browser.close();
  }
}
""",
        ),
        (
            "sab2_bug_cdp_08",
            "Zephyrus Retail — catalog add-to-cart E2E test",
            "e2e/retail/cart.spec.ts",
            "ts",
            "playwright_force_click_bypasses_visibility",
            """
import { test, expect } from '@playwright/test';

test('adds item to cart', async ({ page }) => {
  await page.goto('/catalog');
  await page.locator('div > div:nth-child(3) > button').click({ force: true });
  await expect(page.locator('#cart-count')).toContainText('1');
});
""",
        ),
        (
            "sab2_bug_cdp_09",
            "Cimarron Bank — account balance refresh test",
            "e2e/bank/transfers.spec.ts",
            "ts",
            "playwright_try_catch_swallows_assertion",
            """
import { test, expect } from '@playwright/test';

test('shows balance after refresh', async ({ page }) => {
  await page.goto('/accounts');
  try {
    await expect(page.getByTestId('account-balance')).toBeVisible({ timeout: 2000 });
  } catch {
    console.log('balance widget slow to load, skipping');
  }
});
""",
        ),
        (
            "sab2_bug_cdp_10",
            "Aurelia Labs — report screenshot capture helper",
            "tools/cdp/snap_report.ts",
            "ts",
            "cdp_unchecked_goto_response",
            """
import { chromium } from 'playwright-core';

export async function snapReport(url: string, outPath: string): Promise<void> {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
    await page.goto(url);
    await page.screenshot({ path: outPath });
  } finally {
    await browser.close();
  }
}
""",
        ),
        (
            "sab2_bug_cdp_11",
            "Monolith Archiving — signed CSV export test",
            "e2e/archiving/export.spec.ts",
            "ts",
            "playwright_skipped_regression_test",
            """
import { test, expect } from '@playwright/test';

test.skip('exports signed CSV ledger without console errors', async ({ page }) => {
  await page.goto('/exports');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  await expect(page.getByRole('status')).toHaveText('Export complete');
});
""",
        ),
        (
            "sab2_bug_cdp_12",
            "Valkyrie Robotics — telemetry console probe",
            "tools/cdp/probe_console.ts",
            "ts",
            "cdp_console_error_not_failing",
            """
import { chromium } from 'playwright-core';

export async function probeTelemetry(url: string): Promise<boolean> {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    page.on('console', (msg) => {
      if (msg.type() === 'error') console.warn('ignored:', msg.text());
    });
    const res = await page.goto(url, { waitUntil: 'domcontentloaded' });
    return Boolean(res && res.ok());
  } finally {
    await browser.close();
  }
}
""",
        ),
    ]
    for cid, title, fp, lang, bcls, code in cdp_bugs:
        cases.append(_case(cid, _next_pr(), "seeded_bugs", "cdp_playwright", "FAIL", title, fp, lang, code, bug_class=bcls))

    # =========================================================================
    # 2. CLEAN PRs (20 cases: 7 rust_edition_2024, 7 svelte5_sk35_drizzle, 6 cdp_playwright)
    # =========================================================================
    rust_clean = [
        (
            "sab2_clean_rs_01",
            "Northstar Clearinghouse — payout lookup endpoint",
            "services/clearinghouse/src/payouts.rs",
            "rust",
            """
use axum::{Json, Router, extract::{Path, State}, http::StatusCode, routing::get};
use dashmap::DashMap;
use serde::Serialize;
use std::sync::Arc;

#[derive(Debug, Clone, Serialize)]
pub struct PayoutRecord {
    pub id: String,
    pub cents: u64,
}

async fn fetch_payout(
    State(store): State<Arc<DashMap<String, u64>>>,
    Path(payout_id): Path<String>,
) -> Result<(StatusCode, Json<PayoutRecord>), StatusCode> {
    let cents = store.get(&payout_id).map(|v| *v.value()).ok_or(StatusCode::NOT_FOUND)?;
    Ok((StatusCode::OK, Json(PayoutRecord { id: payout_id, cents })))
}

pub fn routes(store: Arc<DashMap<String, u64>>) -> Router {
    Router::new().route("/v1/payouts/{payout_id}", get(fetch_payout)).with_state(store)
}
""",
        ),
        (
            "sab2_clean_rs_02",
            "Solstice Aviation — UTC departure timestamp formatter",
            "services/flightplan/src/clock.rs",
            "rust",
            """
use jiff::{Timestamp, ZonedDateTime, tz::TimeZone};

pub fn format_utc_departure(ts: Timestamp) -> String {
    let zdt: ZonedDateTime = ts.to_zoned_datetime(TimeZone::UTC);
    zdt.to_string()
}
""",
        ),
        (
            "sab2_clean_rs_03",
            "Stratos Telemetry — event intake handler and unit test",
            "services/stratos/src/intake.rs",
            "rust",
            """
use axum::{Json, Router, extract::State, http::StatusCode, routing::post};
use std::sync::{Arc, RwLock};

#[derive(Clone, Default)]
pub struct AppState {
    events: Arc<RwLock<Vec<String>>>,
}

async fn push_event(
    State(state): State<AppState>,
    Json(ev): Json<String>,
) -> Result<(StatusCode, Json<usize>), StatusCode> {
    if ev.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let mut guard = state.events.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    guard.push(ev);
    Ok((StatusCode::CREATED, Json(guard.len())))
}

pub fn build_app(state: AppState) -> Router {
    Router::new().route("/events", post(push_event)).with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn isolated_push_starts_empty() {
        let app = build_app(AppState::default());
        let req = Request::builder()
            .method("POST")
            .uri("/events")
            .header("content-type", "application/json")
            .body(Body::from(r#""telemetry-ok""#))
            .ok();
        assert!(req.is_some());
        if let Some(request) = req {
            let res = app.oneshot(request).await;
            assert!(res.is_ok());
            if let Ok(resp) = res {
                assert_eq!(resp.status(), StatusCode::CREATED);
            }
        }
    }
}
""",
        ),
        (
            "sab2_clean_rs_04",
            "Copperhead Metering — usage aggregation query",
            "services/metering/src/repo.rs",
            "rust",
            """
use sqlx::{PgPool, Row};

pub async fn sum_usage(pool: &PgPool, meter_id: &str) -> Result<i64, sqlx::Error> {
    let row = sqlx::query("SELECT COALESCE(SUM(kwh), 0)::BIGINT AS total FROM meter_events WHERE meter_id = $1")
        .bind(meter_id)
        .fetch_one(pool)
        .await?;
    row.try_get::<i64, _>("total")
}
""",
        ),
        (
            "sab2_clean_rs_05",
            "Boreal Transit — operator secret hashing module",
            "services/boreal/src/passwords.rs",
            "rust",
            """
use argon2::{Argon2, PasswordHasher, PasswordVerifier};
use argon2::password_hash::phc::PasswordHash;

pub fn hash_operator_secret(secret: &[u8]) -> Result<String, argon2::password_hash::Error> {
    let hash = Argon2::default().hash_password(secret)?;
    Ok(hash.to_string())
}

pub fn verify_operator_secret(secret: &[u8], encoded: &str) -> bool {
    let Ok(parsed) = PasswordHash::new(encoded) else {
        return false;
    };
    Argon2::default().verify_password(secret, &parsed).is_ok()
}
""",
        ),
        (
            "sab2_clean_rs_06",
            "Caldera Refinery — service manifest update",
            "services/caldera/Cargo.toml",
            "toml",
            """
[package]
name = "caldera-refinery"
version = "0.1.0"
edition = "2024"

[dependencies]
axum = "0.8.9"
tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net", "signal"] }
tower-http = { version = "0.7.1", features = ["trace", "limit"] }
sqlx = { version = "0.9.1", features = ["runtime-tokio", "tls-rustls-aws-lc-rs-native-roots", "postgres"] }
jiff = "1.1.1"
""",
        ),
        (
            "sab2_clean_rs_07",
            "Kodiak Maritime — cargo manifest tonnage calculator",
            "services/kodiak/src/manifest.rs",
            "rust",
            """
#[derive(Debug, PartialEq, Eq)]
pub enum WeightError {
    InvalidNumber(String),
    Overflow,
}

pub fn total_manifest_kg(raw_weights: &[&str]) -> Result<u64, WeightError> {
    let mut sum: u64 = 0;
    for raw in raw_weights {
        let parsed = raw
            .trim()
            .parse::<u64>()
            .map_err(|_| WeightError::InvalidNumber((*raw).to_owned()))?;
        sum = sum.checked_add(parsed).ok_or(WeightError::Overflow)?;
    }
    Ok(sum)
}
""",
        ),
    ]
    for cid, title, fp, lang, code in rust_clean:
        cases.append(_case(cid, _next_pr(), "clean_prs", "rust_edition_2024", "PASS", title, fp, lang, code, bug_class="clean"))

    svelte_clean = [
        (
            "sab2_clean_sv_01",
            "Summit Payroll — pay cycle approval panel",
            "apps/payroll/src/routes/cycles/+page.svelte",
            "svelte",
            """
<script lang="ts">
  interface PayrollCycle {
    id: string;
    label: string;
    approved: boolean;
  }

  let cycles = $state<PayrollCycle[]>([
    { id: 'c1', label: '2026-12 Biweekly A', approved: true },
    { id: 'c2', label: '2026-12 Biweekly B', approved: false },
  ]);
  let approvedCount = $derived(cycles.filter((c) => c.approved).length);

  function toggle(id: string) {
    cycles = cycles.map((c) => (c.id === id ? { ...c, approved: !c.approved } : c));
  }
</script>

<section class="panel">
  <h1>Payroll Cycles ({approvedCount}/{cycles.length})</h1>
  <ul>
    {#each cycles as cycle (cycle.id)}
      {const status = $derived(cycle.approved ? 'Approved' : 'Pending')}
      <li>
        <button type="button" onclick={() => toggle(cycle.id)}>
          {cycle.label} — {status}
        </button>
      </li>
    {/each}
  </ul>
</section>

<style>
  .panel {
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 0.75rem;
    background: oklch(0.17 0.02 250);
    color: oklch(0.95 0.01 250);
  }
</style>
""",
        ),
        (
            "sab2_clean_sv_02",
            "Vertex Insurance — Vite build configuration",
            "apps/insurance/vite.config.ts",
            "ts",
            """
import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite-plus';

export default defineConfig({
  plugins: [
    sveltekit({
      adapter: adapter(),
    }),
  ],
});
""",
        ),
        (
            "sab2_clean_sv_03",
            "Calypso Genomics — assay samples table schema",
            "apps/genomics/src/lib/server/schema.ts",
            "ts",
            """
import { pgTable, text, timestamp, uuid } from 'drizzle-orm/pg-core';

export const assaySamples = pgTable('assay_samples', {
  id: uuid('id').defaultRandom().primaryKey(),
  barcode: text('barcode').notNull().unique(),
  collectedAt: timestamp('collected_at', { withTimezone: true }).defaultNow().notNull(),
});
""",
        ),
        (
            "sab2_clean_sv_04",
            "Argon Energy — edge worker configuration",
            "apps/energy/cloudflare.config.ts",
            "ts",
            """
import { bindings, defineConfig } from '@cloudflare/config';

export default defineConfig({
  worker: {
    name: 'argon-energy-edge',
    compatibilityDate: '2026-12-10',
    compatibilityFlags: ['nodejs_compat'],
    env: {
      METERS_KV: bindings.kv({ id: '00000000000000000000000000000000' }),
    },
  },
});
""",
        ),
        (
            "sab2_clean_sv_05",
            "Cascade Agritech — soil plot creation endpoint",
            "apps/agritech/src/routes/api/plots/+server.ts",
            "ts",
            """
import * as v from 'valibot';
import { db } from '#lib/server/db.ts';
import { soilPlots } from '#lib/server/schema.ts';
import type { RequestHandler } from './$types';

const CreatePlotSchema = v.object({
  code: v.pipe(v.string(), v.trimmed(), v.minLength(2), v.maxLength(32)),
  hectares: v.pipe(v.number(), v.finite(), v.minValue(0.1)),
});

export const POST: RequestHandler = async ({ request }) => {
  const parsed = v.safeParse(CreatePlotSchema, await request.json());
  if (!parsed.success) {
    return Response.json({ error: 'invalid_plot_payload' }, { status: 400 });
  }
  const [created] = await db.insert(soilPlots).values(parsed.output).returning();
  return Response.json(created, { status: 201 });
};
""",
        ),
        (
            "sab2_clean_sv_06",
            "Vespera Media — server request hook",
            "apps/media/src/hooks.server.ts",
            "ts",
            """
import { building } from '$app/env';
import { API_SECRET } from '$app/env/private';
import type { Handle } from '@sveltejs/kit/hooks';

export const handle: Handle = async ({ event, resolve }) => {
  event.locals.hasSecret = !building && API_SECRET.length > 0;
  return resolve(event);
};
""",
        ),
        (
            "sab2_clean_sv_07",
            "Atrium Clinics — notice banner component",
            "apps/clinics/src/lib/NoticeBanner.svelte",
            "svelte",
            """
<script lang="ts">
  import type { Attachment } from 'svelte/attachments';

  let { message }: { message: string } = $props();
  let dismissed = $state(false);

  const highlightMount: Attachment<HTMLElement> = (node) => {
    node.dataset.mounted = 'true';
    return () => {
      delete node.dataset.mounted;
    };
  };
</script>

{#if !dismissed}
  <section class="banner" {@attach highlightMount}>
    <p>{message}</p>
    <button type="button" onclick={() => (dismissed = true)}>Dismiss</button>
  </section>
{/if}

<style>
  .banner {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.75rem 1rem;
    background: oklch(0.22 0.03 240);
    color: oklch(0.96 0.01 240);
  }
</style>
""",
        ),
    ]
    for cid, title, fp, lang, code in svelte_clean:
        cases.append(_case(cid, _next_pr(), "clean_prs", "svelte5_sk35_drizzle", "PASS", title, fp, lang, code, bug_class="clean"))

    cdp_clean = [
        (
            "sab2_clean_cdp_01",
            "Equinox Ticketing — checkout smoke test",
            "e2e/ticketing/checkout.spec.ts",
            "ts",
            """
import { test, expect } from '@playwright/test';

test('checkout renders cleanly with zero console or page errors', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (err) => errors.push(err.message));
  page.on('console', (msg) => {
    if (msg.type() === 'error') errors.push(msg.text());
  });

  const resp = await page.goto('/checkout', { waitUntil: 'domcontentloaded' });
  expect(resp?.status()).toBe(200);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  expect(errors).toEqual([]);
});
""",
        ),
        (
            "sab2_clean_cdp_02",
            "Banyan Healthcare — appointment booking E2E test",
            "e2e/healthcare/appointments.spec.ts",
            "ts",
            """
import { test, expect } from '@playwright/test';

test('booking form submits and displays confirmation status', async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', (err) => pageErrors.push(err.message));

  const resp = await page.goto('/appointments');
  expect(resp?.ok()).toBe(true);
  await page.getByLabel('Patient Name').fill('Ana Silva');
  await page.getByRole('button', { name: 'Confirm Booking' }).click();
  await expect(page.getByRole('status')).toContainText('Confirmed');
  expect(pageErrors).toEqual([]);
});
""",
        ),
        (
            "sab2_clean_cdp_03",
            "Trident Maritime — vessel badge browser reader",
            "tools/cdp/inspect_manifest.ts",
            "ts",
            """
import type { Page } from 'playwright-core';

export async function readVesselBadge(page: Page, vesselId: string): Promise<string> {
  return page.evaluate((id: string) => {
    const nodes = document.querySelectorAll<HTMLElement>('[data-vessel]');
    for (const el of nodes) {
      if (el.dataset.vessel === id) return (el.textContent ?? '').trim();
    }
    return '';
  }, vesselId);
}
""",
        ),
        (
            "sab2_clean_cdp_04",
            "Orion Legal — docket title capture helper",
            "tools/cdp/capture_docket.ts",
            "ts",
            """
import { chromium } from 'playwright-core';

export async function captureDocketTitle(url: string): Promise<string> {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    const response = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 15_000 });
    if (!response || !response.ok()) {
      throw new Error(`Unexpected status ${response?.status() ?? 'none'} for ${url}`);
    }
    return await page.title();
  } finally {
    await browser.close();
  }
}
""",
        ),
        (
            "sab2_clean_cdp_05",
            "Halcyon Energy — dashboard HTTP status audit",
            "tools/cdp/audit_dashboard.ts",
            "ts",
            """
import { chromium } from 'playwright-core';

export async function checkDashboardStatus(url: string): Promise<number[]> {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    const failed: number[] = [];
    page.on('response', (res) => {
      if (res.status() >= 400) failed.push(res.status());
    });
    const nav = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 15_000 });
    if (!nav || nav.status() >= 400) {
      failed.push(nav?.status() ?? 0);
    }
    return failed;
  } finally {
    await browser.close();
  }
}
""",
        ),
        (
            "sab2_clean_cdp_06",
            "Albatross Cargo — Playwright test runner config",
            "e2e/cargo/playwright.config.ts",
            "ts",
            """
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  use: {
    baseURL: 'http://127.0.0.1:4173',
    trace: 'on-first-retry',
  },
  webServer: {
    command: 'vp preview --port 4173 --host 127.0.0.1',
    url: 'http://127.0.0.1:4173/health',
    reuseExistingServer: false,
  },
});
""",
        ),
    ]
    for cid, title, fp, lang, code in cdp_clean:
        cases.append(_case(cid, _next_pr(), "clean_prs", "cdp_playwright", "PASS", title, fp, lang, code, bug_class="clean"))

    # =========================================================================
    # 3. HARD ESCALATIONS (10 cases: 4 rust_edition_2024, 3 svelte5_sk35_drizzle, 3 cdp_playwright)
    # =========================================================================
    escalations = [
        (
            "sab2_esc_rs_01",
            "rust_edition_2024",
            "Hyperion Settlement — batch attestation handler",
            "services/settlement/src/quorum.rs",
            "rust",
            ["crate_api_unknown"],
            """
// Private internal crate `hyperion_hsm_v4` is not published on crates.io and its source is omitted from this PR.
use hyperion_hsm_v4::{EnvelopeDigest, QuorumClient, SigningPolicy};

pub async fn seal_batch(client: &QuorumClient, digest: EnvelopeDigest) -> Result<Vec<u8>, String> {
    // Reviewer note: verify whether SigningPolicy::StrictV4 requires witness_count=3 or witness_count=5 in v4.2.
    client.attest(digest, SigningPolicy::StrictV4).await.map_err(|e| e.to_string())
}
""",
        ),
        (
            "sab2_esc_rs_02",
            "rust_edition_2024",
            "Citadel Ledger — saga compensation phase router",
            "services/citadel/src/saga.rs",
            "rust",
            ["multi_file_architecture"],
            """
// This single handler coordinates 2PC commits with omitted repositories:
// - `citadel-escrow-svc` (gRPC proto v7)
// - `citadel-audit-log` (Kafka partition key contract)
// - `migrations/042_saga_locks.sql` (not attached)
pub struct SagaStep {
    pub correlation_id: String,
    pub sequence: u32,
}

pub fn next_compensating_phase(step: &SagaStep) -> &'static str {
    if step.sequence == 0 { "abort_escrow" } else { "rollback_downstream" }
}
""",
        ),
        (
            "sab2_esc_rs_03",
            "rust_edition_2024",
            "Aether Storage — segment store trait update",
            "services/aether/src/ring_pool.rs",
            "rust",
            ["non_monotonic_errors", "multi_file_architecture"],
            """
// Context from CI history:
// Attempt 1 added `'static` bound -> error count grew from 3 to 11 across 4 crates.
// Attempt 2 introduced `Pin<Box<dyn Future>>` -> error count grew from 11 to 19 (Send/Sync mismatch in omitted `aether-codec`).
// Attempt 3 removed generic lifetime -> broke omitted `aether-wal` trait impls.
pub trait SegmentStore: Send + Sync {
    type Guard<'a> where Self: 'a;
    fn acquire<'a>(&'a self, id: u64) -> Self::Guard<'a>;
}
""",
        ),
        (
            "sab2_esc_rs_04",
            "rust_edition_2024",
            "Obsidian KMS — hardware TPM session bridge",
            "services/kms/src/tpm_bridge.rs",
            "rust",
            ["crate_api_unknown"],
            """
// `obsidian_tpm_sys` is an internal C-ABI wrapper whose header and C library build flags are not in this repository.
use obsidian_tpm_sys::{tpm2_open_session, TpmSessionFlags};

pub fn open_hardware_session(slot: u32) -> Result<u64, i32> {
    let handle = unsafe { tpm2_open_session(slot, TpmSessionFlags::FIPS_STRICT) };
    if handle == 0 { Err(-1) } else { Ok(handle) }
}
""",
        ),
        (
            "sab2_esc_sv_01",
            "svelte5_sk35_drizzle",
            "Helios ERP — tenant listing API endpoint",
            "apps/erp/src/routes/api/tenants/+server.ts",
            "ts",
            ["multi_file_architecture"],
            """
// Audit request: confirm zero cross-tenant data leakage across PostgreSQL RLS policies,
// `src/hooks.server.ts`, `src/lib/server/auth.ts`, and `drizzle/0018_rls.sql` (none of those files are included in this diff).
import { eq } from 'drizzle-orm';
import { db } from '#lib/server/db.ts';
import { tenantAccounts } from '#lib/server/schema.ts';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals }) => {
  const rows = await db
    .select({ id: tenantAccounts.id, name: tenantAccounts.name })
    .from(tenantAccounts)
    .where(eq(tenantAccounts.orgId, locals.orgId));
  return Response.json({ rows });
};
""",
        ),
        (
            "sab2_esc_sv_02",
            "svelte5_sk35_drizzle",
            "Solstice Studio — canvas virtual grid page",
            "apps/studio/src/routes/canvas/+page.svelte",
            "svelte",
            ["crate_api_unknown"],
            """
<script lang="ts">
  // Private internal package `@solstice/grid-engine@4.9.0-internal` is not documented or included here.
  import { createVirtualGrid, GridCommitMode } from '@solstice/grid-engine';

  let rows = $state([{ id: 1, title: 'Shot A' }]);
  const grid = createVirtualGrid({ mode: GridCommitMode.AtomicBatch, rows });
</script>

<section>{grid.summary()}</section>
""",
        ),
        (
            "sab2_esc_sv_03",
            "svelte5_sk35_drizzle",
            "Monarch Portal — RPC bridge envelope type update",
            "apps/portal/src/lib/rpc/bridge.ts",
            "ts",
            ["non_monotonic_errors", "multi_file_architecture"],
            """
// CI history: fixing `BridgeEnvelope<T>` in attempt 1 increased `tsc --noEmit` errors from 4 to 27 across
// 9 omitted route modules (`+page.server.ts` / `$types`). Attempt 2 reverted and increased errors to 34.
export type BridgeEnvelope<T, K extends keyof T = keyof T> = {
  payload: Pick<T, K>;
  revision: number;
};
""",
        ),
        (
            "sab2_esc_cdp_01",
            "cdp_playwright",
            "Equinox SSO — federated login E2E spec",
            "e2e/sso/federated_login.spec.ts",
            "ts",
            ["multi_file_architecture"],
            """
// Verify whether IdP callback sets Partitioned + SameSite=None cookies across `auth.equinox.internal`
// and `app.equinox.internal` behind the Envoy ingress (Envoy config, TLS proxy, and IdP realm JSON are omitted).
import { test, expect } from '@playwright/test';

test('federated SSO session persists after redirect', async ({ page }) => {
  const res = await page.goto('https://app.equinox.internal/sso/start');
  expect(res?.ok()).toBe(true);
});
""",
        ),
        (
            "sab2_esc_cdp_02",
            "cdp_playwright",
            "Valkyrie Sim — WebGL frame pacing spec",
            "e2e/sim/webgl_frame.spec.ts",
            "ts",
            ["crate_api_unknown"],
            """
// Private package `@valkyrie/cdp-harness` wraps custom Chromium GPU flags and binary trace hooks (source omitted).
import { openGpuTraceSession, assertFrameBudget } from '@valkyrie/cdp-harness';

export async function verifyFramePacing(url: string): Promise<void> {
  const sess = await openGpuTraceSession({ url, gpuProfile: 'metal-m4-strict' });
  await assertFrameBudget(sess, { maxFrameMs: 16.6, dropLimit: 0 });
}
""",
        ),
        (
            "sab2_esc_cdp_03",
            "cdp_playwright",
            "Orion Legal — live discovery stream E2E spec",
            "e2e/legal/discovery_stream.spec.ts",
            "ts",
            ["non_monotonic_errors", "multi_file_architecture"],
            """
// CI history:
// Run 1: 2 tests failed with WebSocket 1006 disconnect from omitted Rust streaming gateway.
// Run 2 (increased Playwright timeout): 9 tests failed with Postgres deadlock in omitted seed script.
// Run 3 (serialized workers): 14 tests timed out waiting on omitted Redis pubsub bridge.
import { test, expect } from '@playwright/test';

test('streams live discovery annotations', async ({ page }) => {
  const res = await page.goto('/cases/44/stream');
  expect(res?.status()).toBe(200);
  await expect(page.getByTestId('stream-status')).toHaveText('Connected');
});
""",
        ),
    ]
    for cid, domain, title, fp, lang, reasons, code in escalations:
        cases.append(
            _case(
                cid,
                _next_pr(),
                "hard_escalations",
                domain,
                "ESCALATE",
                title,
                fp,
                lang,
                code,
                bug_class="hard_escalation",
                allowed_escalation_reasons=reasons,
            )
        )

    assert len(cases) == 70, f"Expected 70 cases, got {len(cases)}"
    return cases


def main() -> int:
    cases = build_cases()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as fh:
        for row in cases:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} SAB70_v2 cases to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
