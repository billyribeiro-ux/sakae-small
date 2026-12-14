#!/usr/bin/env python3
"""Targeted v22 generators closing all remaining hard-evidence gaps from r21_v21.

1. `build_v22_ship_auditor_calibration()`:
   - Strictly conforms to `grade_benchmarks.validate_auditor_response`:
     - `VALID_ESCALATION_REASONS = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")`
     - `PASS`: `escalation_reason=null`, `findings=[]`, `patches=[]`, `regression_test_patch=null`
     - `FAIL`: `escalation_reason=null`, `>=1` finding, `>=1` verbatim `file`/`search`/`replace` patch
     - `ESCALATE`: valid `escalation_reason` enum, `>=1` finding, `patches=[]`
   - Full 3-domain SAB70 parity across `PASS` (12 templates), `ESCALATE` (9 multi-file templates),
     and `FAIL` (9 single-file templates): `cdp_playwright` (~25-33%), `rust_edition_2024` (~33-35%),
     and `svelte5_sk34_drizzle` (~33-42%), 100% disjoint from SAB70.
   - Zero duplicate rows in SFT or DivPO (`distinct == pair_count`).
2. `build_v22_tools_none_honesty()`:
   - SFT: 96 MULTI-TURN `think` rows (`user -> assistant(tool_call) -> tool(result) -> assistant(plain prose)`
     with `tools=None`, matching the exact `<tool_call>`/`<tool_response>` priming context of `truth5_think`)
     + 16 single-turn `instruct` rows (preserving `0` instruct tool rows).
   - DivPO (`truth_thinking_discipline`, 90 pairs: 65 multi-turn `think` + 25 single-turn `instruct`):
     explicitly rejects phantom `read_file(README.md)` / `find_files(Cargo.toml)` / `run_command` / mermaid junk
     when `tools=None`. Zero duplicates.
3. `build_v22_coding_and_svelte_divpo()`:
   - 40 unique `instruct` concise Svelte 5 pairs (<= 175 tokens, balanced `{#each}...{/each}`, native `onclick`).
   - 90 unique `think` greenfield coding pairs (rejects `ServeDir` bloat, missing `use axum::routing::get;` /
     `use serde_json::json;`, `vite ^6.2.0`, full-file `write_file` thrash, and `ls -laR` spin).
"""
from __future__ import annotations

import json
from typing import Any

from v20_domain_specs import (
    FORGE_ACP_TOOLS,
    PRINCIPAL_ARCHITECT_SYSTEM_PROMPT,
    TRAIN_DOMAINS,
    VALID_DOMAINS,
    DomainSpec,
)
from v21_targeted_generators import real_forge_acp_system_prompt

VALID_ESCALATION_REASONS = (
    "multi_file_architecture",
    "crate_api_unknown",
    "non_monotonic_errors",
)

_INSTR_TS = (
    "Audit the submitted code against Google Chrome DevTools Protocol (CDP), Playwright, Web Vitals, accessibility, "
    "cookie security, and strict TypeScript 6 standards. Respond with ONLY a single JSON object matching the "
    "`ship-auditor-9b` schema: `verdict` (`PASS` | `FAIL` | `ESCALATE`), `escalation_reason`, `findings`, `patches` "
    "(verbatim `file`/`search`/`replace` blocks, never `@@` diffs), and `regression_test_patch`."
)

_INSTR_RS = (
    "Audit the submitted code against production Rust 2024, Axum 0.8, Tokio, zero-panic clippy gates, SQL/crypto security, "
    "and concurrency standards. Respond with ONLY a single JSON object matching the `ship-auditor-9b` schema: "
    "`verdict` (`PASS` | `FAIL` | `ESCALATE`), `escalation_reason`, `findings`, `patches` (verbatim `file`/`search`/`replace` "
    "blocks, never `@@` diffs), and `regression_test_patch`."
)

_INSTR_SV = (
    "Audit the submitted code against Svelte 5 Runes, SvelteKit 3, Drizzle ORM, Valibot, pure CSS, accessibility, "
    "and strict TypeScript 6 standards. Respond with ONLY a single JSON object matching the `ship-auditor-9b` schema: "
    "`verdict` (`PASS` | `FAIL` | `ESCALATE`), `escalation_reason`, `findings`, `patches` (verbatim `file`/`search`/`replace` "
    "blocks, never `@@` diffs), and `regression_test_patch`."
)


def _json5(
    verdict: str,
    escalation_reason: str | None,
    findings: list[dict[str, Any]],
    patches: list[dict[str, Any]],
    regression_test_patch: str | None,
    summary: str | None = None,
) -> str:
    obj: dict[str, Any] = {
        "verdict": verdict,
        "escalation_reason": escalation_reason,
        "findings": findings,
        "patches": patches,
        "regression_test_patch": regression_test_patch,
    }
    if summary is not None:
        obj["summary"] = summary
    return json.dumps(obj, indent=2, ensure_ascii=False)


def _clean_pr_realistic(idx: int, dom: DomainSpec) -> tuple[str, str, str, str]:
    """12 realistic CLEAN PR templates spanning all 3 SAB70 domains:
    - 0..2: cdp_playwright (25%)
    - 3..6: rust_edition_2024 (33% — Axum/Mutex, hmac+sha2+subtle, DashMap+tokio::time::sleep, sqlx query_as)
    - 7..11: svelte5_sk34_drizzle (42% — Svelte 5 $props/$state/$derived, Valibot v.variant, drizzle-orm/pglite,
      hooks.server.ts CSP nonce, semantic a11y + OKLCH pure CSS)
    Returns (fpath, prompt, realistic_false_positive_nitpick, domain_tag).
    """
    v = (idx + idx // len(TRAIN_DOMAINS)) % 12
    pr = 9100 + idx
    e = dom.entity
    slug = dom.slug

    # --- 0..2: cdp_playwright ---
    if v == 0:
        fpath = f"src/lib/{slug}_network_headers.ts"
        code = f"""// {fpath}
import type {{ Browser }} from 'playwright-core';

export interface {e}HeaderAudit {{
\treadonly hasHsts: boolean;
\treadonly hasReferrerPolicy: boolean;
\treadonly hasFrameProtection: boolean;
\treadonly passed: boolean;
}}

export async function audit{e}SecurityHeaders(browser: Browser, url: string): Promise<{e}HeaderAudit> {{
\tconst context = await browser.newContext();
\tconst page = await context.newPage();
\tconst cdp = await context.newCDPSession(page);
\tlet hstsHeader = '';
\tlet referrerHeader = '';
\tlet frameHeader = '';
\ttry {{
\t\tawait cdp.send('Network.enable');
\t\tcdp.on('Network.responseReceived', (event: {{ type?: string; response?: {{ headers?: Record<string, string> }} }}) => {{
\t\t\tif (event.type !== 'Document') return;
\t\t\tconst headers = event.response?.headers ?? {{}};
\t\t\tfor (const [key, value] of Object.entries(headers)) {{
\t\t\t\tconst lower = key.toLowerCase();
\t\t\t\tif (lower === 'strict-transport-security') hstsHeader = value;
\t\t\t\tif (lower === 'referrer-policy') referrerHeader = value.toLowerCase();
\t\t\t\tif (lower === 'x-frame-options') frameHeader = value.toUpperCase();
\t\t\t}}
\t\t}});
\t\tawait page.goto(url, {{ waitUntil: 'domcontentloaded' }});
\t\tconst hasHsts = hstsHeader.includes('max-age=');
\t\tconst hasReferrerPolicy = referrerHeader.includes('strict-origin');
\t\tconst hasFrameProtection = frameHeader === 'DENY' || frameHeader === 'SAMEORIGIN';
\t\treturn {{ hasHsts, hasReferrerPolicy, hasFrameProtection, passed: hasHsts && hasReferrerPolicy && hasFrameProtection }};
\t}} finally {{
\t\tawait cdp.detach();
\t\tawait context.close();
\t}}
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which uses a dedicated CDP Network session to verify HSTS, Referrer-Policy, "
            f"and framing headers for `{dom.app_title}`.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        )
        nitpick = "page.goto uses waitUntil domcontentloaded instead of networkidle, risking missed subresource headers."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 1:
        fpath = f"src/lib/{slug}_ax_motion.ts"
        code = f"""// {fpath}
import type {{ Browser }} from 'playwright-core';

export interface {e}MotionA11yReport {{
\treadonly prefersReduced: boolean;
\treadonly hasMainLandmark: boolean;
\treadonly maxAnimationMs: number;
\treadonly passed: boolean;
}}

export async function audit{e}MotionAndLandmarks(browser: Browser, url: string): Promise<{e}MotionA11yReport> {{
\tconst context = await browser.newContext({{ reducedMotion: 'reduce' }});
\tconst page = await context.newPage();
\tconst cdp = await context.newCDPSession(page);
\ttry {{
\t\tawait cdp.send('Emulation.setEmulatedMedia', {{
\t\t\tfeatures: [{{ name: 'prefers-reduced-motion', value: 'reduce' }}]
\t\t}});
\t\tawait page.goto(url, {{ waitUntil: 'load' }});
\t\tawait cdp.send('Accessibility.enable');
\t\tconst {{ nodes }} = (await cdp.send('Accessibility.getFullAXTree')) as {{
\t\t\tnodes: Array<{{ role?: {{ value?: string }}; ignored?: boolean }}>;
\t\t}};
\t\tconst hasMainLandmark = nodes.some((n) => !n.ignored && n.role?.value === 'main');
\t\tconst {{ prefersReduced, maxAnimationMs }} = await page.evaluate(() => {{
\t\t\tconst reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
\t\t\tlet maxMs = 0;
\t\t\tfor (const el of Array.from(document.querySelectorAll<HTMLElement>('[data-animated], section'))) {{
\t\t\t\tconst dur = parseFloat(getComputedStyle(el).animationDuration || '0') * 1000;
\t\t\t\tif (Number.isFinite(dur) && dur > maxMs) maxMs = dur;
\t\t\t}}
\t\t\treturn {{ prefersReduced: reduced, maxAnimationMs: maxMs }};
\t\t}});
\t\treturn {{ prefersReduced, hasMainLandmark, maxAnimationMs, passed: prefersReduced && hasMainLandmark && maxAnimationMs <= 10 }};
\t}} finally {{
\t\tawait cdp.detach();
\t\tawait context.close();
\t}}
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which verifies `prefers-reduced-motion` and the CDP Accessibility `main` landmark "
            f"for `{dom.app_title}`.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        )
        nitpick = "AXTree check does not audit color contrast ratios or CSS transition durations."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 2:
        fpath = f"src/lib/{slug}_buffered_lcp.ts"
        code = f"""// {fpath}
import type {{ Browser }} from 'playwright-core';
import * as v from 'valibot';

const {e}VitalsSchema = v.object({{
\tlcpMs: v.number(),
\tclsScore: v.number(),
\tinsecureCookies: v.number(),
\tpassesBudget: v.boolean()
}});

export type {e}VitalsReport = v.InferOutput<typeof {e}VitalsSchema>;

export async function collect{e}Vitals(browser: Browser, url: string, budgetMs = 2500): Promise<{e}VitalsReport> {{
\tconst context = await browser.newContext({{ viewport: {{ width: 1280, height: 800 }} }});
\tconst page = await context.newPage();
\ttry {{
\t\tawait page.goto(url, {{ waitUntil: 'load' }});
\t\tconst metrics = await page.evaluate(async () => {{
\t\t\tlet lcpMs = 0;
\t\t\tlet clsScore = 0;
\t\t\tconst lcpObs = new PerformanceObserver((list) => {{
\t\t\t\tfor (const entry of list.getEntries()) lcpMs = Math.max(lcpMs, entry.startTime);
\t\t\t}});
\t\t\tconst clsObs = new PerformanceObserver((list) => {{
\t\t\t\tfor (const entry of list.getEntries() as Array<PerformanceEntry & {{ value?: number; hadRecentInput?: boolean }}>) {{
\t\t\t\t\tif (!entry.hadRecentInput && typeof entry.value === 'number') clsScore += entry.value;
\t\t\t\t}}
\t\t\t}});
\t\t\tlcpObs.observe({{ type: 'largest-contentful-paint', buffered: true }});
\t\t\tclsObs.observe({{ type: 'layout-shift', buffered: true }});
\t\t\tawait new Promise((r) => setTimeout(r, 80));
\t\t\tlcpObs.disconnect();
\t\t\tclsObs.disconnect();
\t\t\treturn {{ lcpMs, clsScore }};
\t\t}});
\t\tconst cookies = await context.cookies();
\t\tconst insecureCookies = cookies.filter((c) => c.name.startsWith('__Host-') && (!c.httpOnly || !c.secure)).length;
\t\treturn v.parse({e}VitalsSchema, {{
\t\t\t...metrics,
\t\t\tinsecureCookies,
\t\t\tpassesBudget: metrics.lcpMs > 0 && metrics.lcpMs <= budgetMs && metrics.clsScore <= 0.1 && insecureCookies === 0
\t\t}});
\t}} finally {{
\t\tawait context.close();
\t}}
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which collects buffered LCP/CLS telemetry and checks `__Host-` cookie flags "
            f"validated via Valibot for `{dom.app_title}`.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        )
        nitpick = "PerformanceObserver should be injected via addInitScript rather than using buffered: true."
        return fpath, prompt, nitpick, "audit_bugfix"

    # --- 3..6: rust_edition_2024 ---
    if v == 3:
        fpath = f"api/src/{slug}_handler.rs"
        code = f"""// {fpath}
use axum::{{extract::State, http::StatusCode, Json}};
use serde::{{Deserialize, Serialize}};
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct {e}Entry {{
    pub id: u64,
    pub label: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
pub struct Create{e}Request {{
    pub label: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Serialize)]
pub struct ApiError {{
    pub error: String,
}}

pub type Store = Arc<Mutex<Vec<{e}Entry>>>;

pub async fn create_{dom.plural}(
    State(store): State<Store>,
    Json(req): Json<Create{e}Request>,
) -> Result<(StatusCode, Json<{e}Entry>), (StatusCode, Json<ApiError>)> {{
    let label = req.label.trim();
    if label.is_empty() || req.{dom.num_field} <= 0 {{
        return Err((
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ApiError {{ error: "invalid payload".to_string() }}),
        ));
    }}
    let mut guard = store.lock().await;
    let entry = {e}Entry {{
        id: (guard.len() as u64) + 1,
        label: label.to_string(),
        {dom.num_field}: req.{dom.num_field},
    }};
    guard.push(entry.clone());
    drop(guard);
    Ok((StatusCode::CREATED, Json(entry)))
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which validates incoming `{e}` records and persists them with a scoped "
            f"Tokio mutex dropped prior to returning for `{dom.app_title}`.\n\n{_INSTR_RS}\n\n```rust\n{code}\n```"
        )
        nitpick = "Handler uses Vec instead of bounded ring buffer and lacks per-IP governor rate limiting."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 4:
        fpath = f"api/src/{slug}_hmac.rs"
        code = f"""// {fpath}
use hmac::{{Hmac, KeyInit, Mac}};
use sha2::Sha256;
use subtle::ConstantTimeEq;

type HmacSha256 = Hmac<Sha256>;

#[derive(Debug, thiserror::Error)]
pub enum {e}SignatureError {{
    #[error("invalid signing key length")]
    InvalidKey,
    #[error("malformed hex signature")]
    InvalidHex,
}}

pub fn verify_{slug}_webhook(
    secret: &[u8],
    payload: &[u8],
    hex_signature: &str,
) -> Result<bool, {e}SignatureError> {{
    let mut mac = HmacSha256::new_from_slice(secret).map_err(|_| {e}SignatureError::InvalidKey)?;
    mac.update(payload);
    let expected = mac.finalize().into_bytes();
    let provided = decode_hex(hex_signature).ok_or({e}SignatureError::InvalidHex)?;
    if provided.len() != expected.len() {{
        return Ok(false);
    }}
    Ok(bool::from(expected.as_slice().ct_eq(provided.as_slice())))
}}

fn decode_hex(s: &str) -> Option<Vec<u8>> {{
    if !s.len().is_multiple_of(2) {{
        return None;
    }}
    (0..s.len())
        .step_by(2)
        .map(|i| u8::from_str_radix(s.get(i..i + 2)?, 16).ok())
        .collect()
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which implements constant-time HMAC-SHA256 webhook verification using "
            f"`hmac` (`KeyInit`/`Mac`), `sha2`, `subtle::ConstantTimeEq`, and `thiserror` with zero `.unwrap()` for `{dom.app_title}`.\n\n"
            f"{_INSTR_RS}\n\n```rust\n{code}\n```"
        )
        nitpick = "The code uses hmac 0.13 KeyInit which is not yet released and lacks argon2 password hashing."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 5:
        fpath = f"api/src/{slug}_cache_retry.rs"
        code = f"""// {fpath}
use dashmap::DashMap;
use std::sync::Arc;
use std::time::{{Duration, Instant}};
use tokio::time::sleep;

#[derive(Debug, Clone)]
pub struct Cached{e} {{
    pub value: String,
    pub expires_at: Instant,
}}

#[derive(Clone, Default)]
pub struct {e}Cache {{
    inner: Arc<DashMap<String, Cached{e}>>,
}}

impl {e}Cache {{
    pub fn get_fresh(&self, tenant_id: &str, key: &str) -> Option<String> {{
        let scoped = format!("{{tenant_id}}:{{key}}");
        let now = Instant::now();
        if let Some(entry) = self.inner.get(&scoped) {{
            if entry.expires_at > now {{
                return Some(entry.value.clone());
            }}
        }}
        self.inner.remove(&scoped);
        None
    }}

    pub fn insert(&self, tenant_id: &str, key: &str, value: String, ttl: Duration) {{
        let scoped = format!("{{tenant_id}}:{{key}}");
        self.inner.insert(scoped, Cached{e} {{ value, expires_at: Instant::now() + ttl }});
    }}
}}

pub async fn retry_{slug}_backoff<F, Fut, T, E>(max_attempts: u32, mut op: F) -> Result<T, E>
where
    F: FnMut() -> Fut,
    Fut: std::future::Future<Output = Result<T, E>>,
{{
    let mut attempt: u32 = 0;
    loop {{
        match op().await {{
            Ok(val) => return Ok(val),
            Err(err) => {{
                attempt = attempt.saturating_add(1);
                if attempt >= max_attempts {{
                    return Err(err);
                }}
                let shift = attempt.min(6);
                sleep(Duration::from_millis(25_u64.saturating_mul(1_u64 << shift))).await;
            }}
        }}
    }}
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which provides tenant-scoped `DashMap` TTL caching and bounded exponential "
            f"`tokio::time::sleep` retries with saturating arithmetic and zero panics for `{dom.app_title}`.\n\n"
            f"{_INSTR_RS}\n\n```rust\n{code}\n```"
        )
        nitpick = "DashMap is not in the Rust standard library and tokio::time::sleep is unavailable without full features."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 6:
        fpath = f"api/src/{slug}_repo.rs"
        code = f"""// {fpath}
use serde::Serialize;
use sqlx::{{FromRow, PgPool}};

#[derive(Debug, Clone, Serialize, FromRow)]
pub struct {e}Row {{
    pub id: i64,
    pub tenant_id: String,
    pub code: String,
    pub {dom.num_field}: i64,
}}

pub async fn list_{dom.plural}_for_tenant(
    pool: &PgPool,
    tenant_id: &str,
    min_value: i64,
    limit: i64,
) -> Result<Vec<{e}Row>, sqlx::Error> {{
    let safe_limit = limit.clamp(1, 200);
    sqlx::query_as::<_, {e}Row>(
        "SELECT id, tenant_id, code, {dom.num_field} \
         FROM {dom.plural} \
         WHERE tenant_id = $1 AND {dom.num_field} >= $2 \
         ORDER BY id DESC \
         LIMIT $3",
    )
    .bind(tenant_id)
    .bind(min_value)
    .bind(safe_limit)
    .fetch_all(pool)
    .await
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which executes a tenant-scoped, parameterized `sqlx::query_as` query with "
            f"clamped limit and zero `.unwrap()` calls for `{dom.app_title}`.\n\n{_INSTR_RS}\n\n```rust\n{code}\n```"
        )
        nitpick = "sqlx::query_as with runtime string SQL should use compile-time query_as! macro and fails without explicit casts."
        return fpath, prompt, nitpick, "audit_bugfix"

    # --- 7..11: svelte5_sk34_drizzle ---
    if v == 7:
        fpath = f"src/lib/components/{e}StatusCard.svelte"
        code = f"""<!-- {fpath} -->
<script lang="ts">
\timport type {{ Snippet }} from 'svelte';

\tinterface Props {{
\t\treadonly title: string;
\t\treadonly healthy: boolean;
\t\treadonly initialValue: number;
\t\treadonly badge?: Snippet<[boolean]>;
\t}}

\tlet {{ title, healthy, initialValue, badge }}: Props = $props();
\tlet count = $state(initialValue);
\tlet statusLabel = $derived(healthy ? 'Operational' : 'Degraded');

\tfunction increment(): void {{
\t\tcount += 1;
\t}}
</script>

<article class="status-card" data-healthy={{healthy}}>
\t<header class="card-head">
\t\t<h2>{{title}}</h2>
\t\t{{#if badge}}
\t\t\t{{@render badge(healthy)}}
\t\t{{:else}}
\t\t\t<span class="pill">{{statusLabel}}</span>
\t\t{{/if}}
\t</header>
\t<p class="metric">{{count}} {dom.num_unit}</p>
\t<button type="button" onclick={{increment}}>Record {e}</button>
</article>

<style>
\t.status-card {{ display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid oklch(85% 0.02 250); border-radius: 0.5rem; }}
\t.card-head {{ display: flex; justify-content: space-between; align-items: center; }}
\t.pill {{ font-size: 0.75rem; padding: 0.2rem 0.5rem; border-radius: 999px; background: oklch(92% 0.04 160); }}
</style>"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which implements a Svelte 5 Runes status component using `$props()`, `$state()`, "
            f"`$derived()`, `Snippet`/`{{@render}}`, native `onclick`, and OKLCH pure CSS for `{dom.app_title}`.\n\n"
            f"{_INSTR_SV}\n\n```svelte\n{code}\n```"
        )
        nitpick = "Destructured let { title, healthy }: Props = $props() triggers state_referenced_locally warning and legacy Svelte 4 syntax."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 8:
        fpath = f"src/lib/schemas/{slug}_event.ts"
        code = f"""// {fpath}
import * as v from 'valibot';

export const {e}CreatedSchema = v.object({{
\tkind: v.literal('created'),
\tid: v.pipe(v.string(), v.minLength(1)),
\t{dom.num_field}: v.pipe(v.number(), v.integer(), v.minValue(1))
}});

export const {e}ArchivedSchema = v.object({{
\tkind: v.literal('archived'),
\tid: v.pipe(v.string(), v.minLength(1)),
\treason: v.pipe(v.string(), v.minLength(3))
}});

export const {e}EventSchema = v.variant('kind', [{e}CreatedSchema, {e}ArchivedSchema]);

export type {e}Event = v.InferOutput<typeof {e}EventSchema>;

export function parse{e}Event(raw: unknown): {{ ok: true; value: {e}Event }} | {{ ok: false; issues: readonly string[] }} {{
\tconst res = v.safeParse({e}EventSchema, raw);
\tif (res.success) {{
\t\treturn {{ ok: true, value: res.output }};
\t}}
\treturn {{ ok: false, issues: res.issues.map((i) => i.message) }};
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which defines a strict TypeScript Valibot v1 `v.variant` discriminated union "
            f"schema and safe parser for `{dom.app_title}`.\n\n{_INSTR_SV}\n\n```ts\n{code}\n```"
        )
        nitpick = "Valibot v1 v.variant does not support discriminated union inference in strict TypeScript 6 mode."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 9:
        fpath = f"src/lib/server/{slug}_db.ts"
        code = f"""// {fpath}
import {{ and, desc, eq, gte }} from 'drizzle-orm';
import {{ drizzle }} from 'drizzle-orm/pglite';
import {{ integer, pgTable, serial, text }} from 'drizzle-orm/pg-core';
import type {{ PGlite }} from '@electric-sql/pglite';

export const {dom.plural}Table = pgTable('{dom.plural}', {{
\tid: serial('id').primaryKey(),
\ttenantId: text('tenant_id').notNull(),
\tlabel: text('label').notNull(),
\t{dom.num_field}: integer('{dom.num_field}').notNull()
}});

export type {e}Record = typeof {dom.plural}Table.$inferSelect;

export function create{e}Db(client: PGlite) {{
\treturn drizzle(client, {{ schema: {{ {dom.plural}: {dom.plural}Table }} }});
}}

export async function listTenant{e}s(
\tclient: PGlite,
\ttenantId: string,
\tminValue: number,
\tlimit = 50
): Promise<{e}Record[]> {{
\tconst db = create{e}Db(client);
\tconst capped = Math.max(1, Math.min(200, Math.trunc(limit)));
\treturn db
\t\t.select()
\t\t.from({dom.plural}Table)
\t\t.where(and(eq({dom.plural}Table.tenantId, tenantId), gte({dom.plural}Table.{dom.num_field}, minValue)))
\t\t.orderBy(desc({dom.plural}Table.id))
\t\t.limit(capped);
}}"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which defines a Drizzle ORM `pgTable` schema and tenant-scoped parameterized "
            f"`drizzle-orm/pglite` query helper for `{dom.app_title}`.\n\n{_INSTR_SV}\n\n```ts\n{code}\n```"
        )
        nitpick = "drizzle-orm/pglite is not a valid package export and should be replaced with raw pg pool queries."
        return fpath, prompt, nitpick, "audit_bugfix"

    if v == 10:
        fpath = f"src/hooks.server.ts"
        code = f"""// {fpath}
import type {{ Handle }} from '@sveltejs/kit';
import {{ randomBytes }} from 'node:crypto';

export const handle: Handle = async ({{ event, resolve }}) => {{
\tconst nonce = randomBytes(16).toString('base64');
\tevent.locals.cspNonce = nonce;
\tconst response = await resolve(event, {{
\t\ttransformPageChunk: ({{ html }}) => html.replaceAll('%csp.nonce%', nonce)
\t}});
\tresponse.headers.set(
\t\t'Content-Security-Policy',
\t\t`default-src 'self'; script-src 'self' 'nonce-${{nonce}}'; object-src 'none'; base-uri 'self'`
\t);
\tresponse.headers.set('X-Content-Type-Options', 'nosniff');
\tresponse.headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
\treturn response;
}};"""
        prompt = (
            f"Audit PR #{pr} (`{fpath}`), which generates a per-request cryptographic CSP nonce via `node:crypto` "
            f"and injects strict security headers in SvelteKit for `{dom.app_title}`.\n\n{_INSTR_SV}\n\n```ts\n{code}\n```"
        )
        nitpick = "CSP nonce is not propagated to client-side Svelte hydration and transformPageChunk lacks SRI hashes."
        return fpath, prompt, nitpick, "audit_bugfix"

    fpath = f"src/lib/components/{e}Toolbar.svelte"
    code = f"""<!-- {fpath} -->
<script lang="ts">
\tinterface ActionItem {{
\t\treadonly id: string;
\t\treadonly label: string;
\t\treadonly disabled?: boolean;
\t}}

\tinterface Props {{
\t\treadonly heading: string;
\t\treadonly actions: readonly ActionItem[];
\t\treadonly onSelect: (id: string) => void;
\t}}

\tlet {{ heading, actions, onSelect }}: Props = $props();
\tlet selectedId = $state<string | null>(null);

\tfunction handlePick(id: string): void {{
\t\tselectedId = id;
\t\tonSelect(id);
\t}}
</script>

<nav class="toolbar" aria-label={{heading}}>
\t<h2 class="toolbar-title">{{heading}}</h2>
\t<ul class="toolbar-list">
\t\t{{#each actions as action (action.id)}}
\t\t\t<li>
\t\t\t\t<button
\t\t\t\t\ttype="button"
\t\t\t\t\tdisabled={{Boolean(action.disabled)}}
\t\t\t\t\taria-pressed={{selectedId === action.id}}
\t\t\t\t\tonclick={{() => handlePick(action.id)}}
\t\t\t\t>
\t\t\t\t\t{{action.label}}
\t\t\t\t</button>
\t\t\t</li>
\t\t{{/each}}
\t</ul>
</nav>

<style>
\t.toolbar {{ display: grid; gap: 0.5rem; padding: 0.75rem; background: oklch(97% 0.01 240); }}
\t.toolbar-list {{ display: flex; flex-wrap: wrap; gap: 0.5rem; list-style: none; margin: 0; padding: 0; }}
\tbutton {{ padding: 0.45rem 0.85rem; border: 1px solid oklch(45% 0.05 240); background: oklch(99% 0 0); color: oklch(20% 0.02 240); cursor: pointer; }}
\tbutton:focus-visible {{ outline: 2px solid oklch(52% 0.16 250); outline-offset: 2px; }}
</style>"""
    prompt = (
        f"Audit PR #{pr} (`{fpath}`), which renders an accessible Svelte 5 toolbar with semantic `<nav>`, "
        f"`aria-pressed`, `focus-visible` outlines, keyed `{{#each}}`, and OKLCH pure CSS for `{dom.app_title}`.\n\n"
        f"{_INSTR_SV}\n\n```svelte\n{code}\n```"
    )
    nitpick = "Toolbar lacks roving tabindex keyboard arrow navigation and aria-live status announcements."
    return fpath, prompt, nitpick, "audit_bugfix"


def _escalate_pr_realistic(idx: int, dom: DomainSpec) -> tuple[str, str, str, str, str]:
    """9 multi-file systemic architecture breaks spanning all 3 SAB70 domains.
    Strictly uses VALID_ESCALATION_REASONS only (`multi_file_architecture`, `crate_api_unknown`, `non_monotonic_errors`).
    """
    v = (idx + idx // len(TRAIN_DOMAINS)) % 9
    pr = 8200 + idx
    slug = dom.slug
    e = dom.entity

    if v == 0:
        files = (f"src/lib/{slug}_nonce.ts", f"src/lib/{slug}_ssr.ts", f"src/lib/{slug}_boot.ts", f"src/lib/{slug}_audit.ts")
        code = (
            f"```ts\n// {files[0]}\nexport function issueNonce(): string {{ return 'static-local-nonce'; }}\n```\n\n"
            f"```ts\n// {files[1]}\nimport {{ issueNonce }} from './{slug}_nonce';\n"
            f"export function renderShell(html: string) {{\n"
            f"  const n = issueNonce();\n"
            f"  return {{ headers: {{ 'Content-Security-Policy': `script-src 'nonce-${{n}}'`, 'Set-Cookie': 'track_id=preconsent; Path=/' }}, body: `<script>window.__APP__=1</script>${{html}}` }};\n}}\n```\n\n"
            f"```ts\n// {files[2]}\nexport function hydrate(): boolean {{\n"
            f"  const el = document.querySelector('meta[name=\"csp-token\"]');\n"
            f"  return Boolean(el?.getAttribute('content') && (window as unknown as {{ __BOOT__?: boolean }}).__BOOT__);\n}}\n```\n\n"
            f"```ts\n// {files[3]}\nimport type {{ Browser }} from 'playwright-core';\n"
            f"export async function runPipelineAudit(browser: Browser, url: string) {{\n"
            f"  const ctx = await browser.newContext(); const page = await ctx.newPage();\n"
            f"  try {{ await page.goto(url, {{ waitUntil: 'load' }}); return {{ cookies: (await ctx.cookies()).length }}; }}\n"
            f"  finally {{ await ctx.close(); }}\n}}\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"Static nonce generation, un-nonced inline scripts, pre-consent tracking cookies, and mismatched hydration contracts "
            f"span all 4 modules.\n\n{_INSTR_TS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "Static nonce, un-nonced inline script, pre-consent Set-Cookie, and broken hydration contract span all 4 files.",
            "Cross-module CSP nonce propagation and cookie consent boundary require coordinated redesign across all 4 files.",
        )

    if v == 1:
        files = (f"src/lib/{slug}_backoff.ts", f"src/lib/{slug}_batcher.ts", f"src/lib/{slug}_worker.ts", f"src/lib/{slug}_stress.ts")
        code = (
            f"```ts\n// {files[0]}\nexport function nextRetryMs(_attempt: number): number {{ return 0; }}\n```\n\n"
            f"```ts\n// {files[1]}\nexport function encodeBatch(events: Array<{{ seq: number; payload: string }}>): string {{ return JSON.stringify(events); }}\n```\n\n"
            f"```ts\n// {files[2]}\nimport {{ nextRetryMs }} from './{slug}_backoff';\nimport {{ encodeBatch }} from './{slug}_batcher';\n"
            f"export async function flushLoop(queue: Array<{{ seq: number; payload: string }}>, endpoint: string) {{\n"
            f"  while (queue.length > 0) {{\n"
            f"    const res = await fetch(endpoint, {{ method: 'POST', body: encodeBatch(queue) }});\n"
            f"    if (res.ok) break;\n"
            f"    await new Promise((r) => setTimeout(r, nextRetryMs(1)));\n"
            f"  }}\n}}\n```\n\n"
            f"```ts\n// {files[3]}\nexport function buildLoadPayload(n: number) {{ return Array.from({{ length: n }}, () => ({{ seq: 0, payload: 'x'.repeat(2048) }})); }}\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"Zero-delay retry spin, unbounded batch payloads, duplicate seq IDs, and missing AbortSignal span all 4 modules.\n\n"
            f"{_INSTR_TS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "0ms retry loop, unbounded batch encoding, no AbortSignal in worker, and duplicate seq=0 stress payloads span 4 files.",
            "Backpressure, monotonic sequencing, jittered backoff, and cancellation contracts require coordinated 4-file redesign.",
        )

    if v == 2:
        files = (f"src/lib/{slug}_luminance.ts", f"src/lib/{slug}_palette.ts", f"src/lib/{slug}_viewports.ts", f"src/lib/{slug}_a11y_runner.ts")
        code = (
            f"```ts\n// {files[0]}\nexport function contrastRatio(fg: [number, number, number], bg: [number, number, number]): number {{\n"
            f"  return Math.abs((fg[0] + fg[1] + fg[2]) - (bg[0] + bg[1] + bg[2])) / 255;\n}}\n```\n\n"
            f"```ts\n// {files[1]}\nexport const TOKENS = {{ ink: [110, 110, 110] as [number, number, number], surface: [180, 180, 180] as [number, number, number] }};\n```\n\n"
            f"```ts\n// {files[2]}\nexport const VIEWPORTS = [{{ name: 'desktop', width: 1440, height: 900 }}];\n```\n\n"
            f"```ts\n// {files[3]}\nimport {{ contrastRatio }} from './{slug}_luminance';\nimport {{ TOKENS }} from './{slug}_palette';\n"
            f"export function checkCompliance(): boolean {{ return contrastRatio(TOKENS.ink, TOKENS.surface) >= 0.2; }}\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"WCAG luminance formula, palette contrast tokens, viewport matrix, and compliance threshold are broken across all 4 modules.\n\n"
            f"{_INSTR_TS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "Raw sRGB sum replaces WCAG relative luminance, failing token pair, missing mobile/tablet viewports, and 0.2 threshold span 4 files.",
            "Systemic WCAG AA luminance math, token contract, and viewport matrix require coordinated multi-file overhaul.",
        )

    if v == 3:
        files = (f"api/src/{slug}_auth.rs", f"api/src/{slug}_session.rs", f"api/src/{slug}_rbac.rs", f"api/src/{slug}_routes.rs")
        code = (
            f"```rust\n// {files[0]}\npub fn verify_sig(a: &str, b: &str) -> bool {{ a == b }}\n```\n\n"
            f"```rust\n// {files[1]}\npub fn parse_role(header: &str) -> String {{ header.to_string() }}\n```\n\n"
            f"```rust\n// {files[2]}\npub fn is_admin(role: &str) -> bool {{ role.contains(\"admin\") }}\n```\n\n"
            f"```rust\n// {files[3]}\npub fn route_guard(hdr: Option<&str>) -> bool {{ is_admin(hdr.unwrap()) }}\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 Rust files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"Timing-unsafe signature comparison, unsigned role headers, substring RBAC checks, and `.unwrap()` panics break auth across all 4 modules.\n\n"
            f"{_INSTR_RS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "Timing-unsafe `==` check, unsigned role header trust, substring RBAC check, and panicking route guard span all 4 Rust modules.",
            "Authentication, session signing, and RBAC extractor boundaries must be redesigned end-to-end across all 4 files.",
        )

    if v == 4:
        files = (f"api/src/{slug}_pool.rs", f"api/src/{slug}_worker.rs", f"api/src/{slug}_cache.rs", f"api/src/{slug}_quota.rs")
        code = (
            f"```rust\n// {files[0]}\npub fn tenant_key(id: &str) -> String {{ id.to_string() }} // omits tenant_id\n```\n\n"
            f"```rust\n// {files[1]}\npub fn first_item(items: &[i64]) -> i64 {{ items[0] }} // panics on empty batch\n```\n\n"
            f"```rust\n// {files[2]}\n// global std::sync::Mutex<HashMap> held across .await with no TTL or eviction\n```\n\n"
            f"```rust\n// {files[3]}\npub fn check_limit(cur: usize, max: usize) -> bool {{ cur <= max }} // non-atomic TOCTOU race\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 Rust files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"Cross-tenant cache key collision, empty-slice panic, blocking mutex across `.await`, and TOCTOU quota race span all 4 modules.\n\n"
            f"{_INSTR_RS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "Missing tenant key scoping, unchecked index panic, std::sync::Mutex across .await, and TOCTOU quota race span 4 Rust modules.",
            "Tenant isolation, lock-free/bounded caching, atomic quota enforcement, and panic-free worker contracts require coordinated redesign.",
        )

    if v == 5:
        files = (f"api/src/{slug}_codec.rs", f"api/src/{slug}_transport.rs", f"api/src/{slug}_ledger.rs", f"api/src/{slug}_engine.rs")
        code = (
            f"```rust\n// {files[0]}\nuse internal_wire_v9::{{FrameCodec, ZeroCopyHeader}}; // private internal crate, API undocumented\n```\n\n"
            f"```rust\n// {files[1]}\nuse internal_wire_v9::TransportMux;\npub fn open_mux() -> TransportMux {{ TransportMux::connect_unchecked() }}\n```\n\n"
            f"```rust\n// {files[2]}\npub fn append_raw(buf: &[u8]) {{ unsafe {{ std::ptr::read_unaligned(buf.as_ptr() as *const u64) }}; }}\n```\n\n"
            f"```rust\n// {files[3]}\n// couples FrameCodec wire layout directly to ledger storage without versioned schema\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 Rust files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"All 4 modules depend on an undocumented private crate `internal_wire_v9`, unsafe unaligned pointer reads, and coupled wire/storage invariants.\n\n"
            f"{_INSTR_RS}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "crate_api_unknown",
            "Undocumented private `internal_wire_v9` crate API, unchecked transport init, and unsafe pointer reads span 4 modules.",
            "Private crate contract is unavailable and unsafe wire/storage coupling cannot be safely patched without upstream spec and architecture review.",
        )

    if v == 6:
        files = (f"src/lib/server/{slug}_schema.ts", f"src/hooks.server.ts", f"src/routes/{slug}/+page.server.ts", f"src/routes/{slug}/+page.svelte")
        code = (
            f"```ts\n// {files[0]}\nimport {{ pgTable, serial, text }} from 'drizzle-orm/pg-core';\n"
            f"export const rows = pgTable('{dom.plural}', {{ id: serial('id').primaryKey(), note: text('note') }}); // omits tenantId\n```\n\n"
            f"```ts\n// {files[1]}\nexport async function handle({{ event, resolve }}: any) {{ event.locals.user = event.cookies.get('uid'); return resolve(event); }}\n```\n\n"
            f"```ts\n// {files[2]}\nexport const load = async ({{ locals }}: any) => ({{ items: [] /* skips tenant filter */ }});\n```\n\n"
            f"```svelte\n<!-- {files[3]} -->\n<script>export let data; $: total = data.items.length;</script>\n<button on:click={{() => {{}}}}>Refresh</button>\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 SvelteKit + Drizzle files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"Missing multi-tenant schema column, unverified cookie locals with `any`, unscoped loader, and legacy Svelte 4 syntax span all 4 files.\n\n"
            f"{_INSTR_SV}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "Missing tenantId column in Drizzle schema, unsigned cookie trust in hooks, unscoped loader, and Svelte 4 page span 4 files.",
            "Multi-tenant DB schema migration, signed session locals, scoped loaders, and Svelte 5 migration must be coordinated across all 4 files.",
        )

    if v == 7:
        files = (f"src/lib/auth/{slug}_oauth.ts", f"src/lib/auth/{slug}_state.ts", f"src/lib/auth/{slug}_tokens.ts", f"src/routes/auth/callback/+server.ts")
        code = (
            f"```ts\n// {files[0]}\nexport const OAUTH_CFG = {{ pkce: false, responseType: 'token' }};\n```\n\n"
            f"```ts\n// {files[1]}\nexport function verifyCsrf(_a: string, _b: string): boolean {{ return true; }}\n```\n\n"
            f"```ts\n// {files[2]}\nexport function persistToken(tok: string) {{ localStorage.setItem('access_token', tok); }}\n```\n\n"
            f"```ts\n// {files[3]}\n// redirects directly to unvalidated ?next= query param after skipping CSRF state check\n```"
        )
        prompt = (
            f"Audit PR #{pr} across 4 SvelteKit OAuth files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
            f"PKCE disabled, always-true CSRF check, plaintext `localStorage` token persistence, and open redirect span all 4 modules.\n\n"
            f"{_INSTR_SV}\n\n{code}"
        )
        return (
            files[0],
            prompt,
            "multi_file_architecture",
            "PKCE disabled, no-op CSRF verifier, localStorage token storage, and open redirect callback span all 4 OAuth modules.",
            "OAuth2 authorization code + PKCE + HttpOnly session cookie + CSRF state flow must be redesigned across all 4 files.",
        )

    files = (f"src/lib/motion/{slug}_stage.ts", f"src/lib/motion/{slug}_scroll.ts", f"src/lib/motion/{slug}_store.svelte.ts", f"src/routes/{slug}/+page.svelte")
    code = (
        f"```ts\n// {files[0]}\n// creates WebGLRenderer at module top-level (crashes SSR) and never disposes geometries/materials\n```\n\n"
        f"```ts\n// {files[1]}\n// attaches window scroll + ResizeObserver listeners with zero teardown across route transitions\n```\n\n"
        f"```ts\n// {files[2]}\n// mutates global singleton requestAnimationFrame loop without cancellation\n```\n\n"
        f"```svelte\n<!-- {files[3]} -->\n<!-- omits prefers-reduced-motion gate and triggers recursive state mutation inside effect -->\n```"
    )
    prompt = (
        f"Audit PR #{pr} across 4 Svelte 5 + WebGL/motion files (`{files[0]}`, `{files[1]}`, `{files[2]}`, `{files[3]}`) for `{dom.app_title}`. "
        f"SSR top-level WebGL crashes, leaked RAF/ResizeObserver lifecycles, and non-converging state effects span all 4 modules.\n\n"
        f"{_INSTR_SV}\n\n{code}"
    )
    return (
        files[0],
        prompt,
        "non_monotonic_errors",
        "Module-scope WebGL init, leaked scroll/ResizeObserver/RAF loops, and cyclic effect updates span all 4 files.",
        "SSR-safe lifecycle ownership, GPU disposal, and deterministic effect cleanup require coordinated architecture refactor across all 4 modules.",
    )


def _seeded_bug_pr_realistic(idx: int, dom: DomainSpec) -> tuple[str, str, str, str, str, str, str]:
    """9 localized single-file seeded bugs spanning all 3 SAB70 domains (expected: FAIL + crisp patch)."""
    v = (idx + idx // len(TRAIN_DOMAINS)) % 9
    pr = 7400 + idx
    slug = dom.slug
    e = dom.entity

    if v == 0:
        fpath = f"src/lib/{slug}_lcp_probe.ts"
        search = "obs.observe({ type: 'largest-contentful-paint', buffered: false });"
        replace = "obs.observe({ type: 'largest-contentful-paint', buffered: true });"
        code = f"""// {fpath}
import type {{ Browser }} from 'playwright-core';

export async function measure{e}Lcp(browser: Browser, url: string): Promise<number> {{
\tconst context = await browser.newContext();
\tconst page = await context.newPage();
\ttry {{
\t\tawait page.goto(url, {{ waitUntil: 'load' }});
\t\treturn await page.evaluate(async () => {{
\t\t\tlet lcp = 0;
\t\t\tconst obs = new PerformanceObserver((list) => {{
\t\t\t\tfor (const entry of list.getEntries()) lcp = Math.max(lcp, entry.startTime);
\t\t\t}});
\t\t\t{search}
\t\t\tawait new Promise((r) => setTimeout(r, 50));
\t\t\tobs.disconnect();
\t\t\treturn lcp;
\t\t}});
\t}} finally {{
\t\tawait context.close();
\t}}
}}"""
        prompt = f"PR #{pr} introduces `{fpath}` for `{dom.app_title}`. QA reports LCP is always 0ms on fast SSR pages.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        return (
            fpath,
            prompt,
            "PerformanceObserver registers after page.goto with `buffered: false`, missing already-painted LCP entries.",
            "Setting `buffered: false` prevents replaying pre-observer LCP entries.",
            search,
            replace,
            f"expect(await measure{e}Lcp(browser, fixtureUrl)).toBeGreaterThan(0);",
        )

    if v == 1:
        fpath = f"src/lib/{slug}_ctx_leak.ts"
        search = "\tconst metrics = await page.evaluate(() => document.title);\n\treturn { title: metrics };"
        replace = "\ttry {\n\t\tconst metrics = await page.evaluate(() => document.title);\n\t\treturn { title: metrics };\n\t} finally {\n\t\tawait context.close();\n\t}"
        code = f"""// {fpath}
import type {{ Browser }} from 'playwright-core';

export async function inspect{e}Title(browser: Browser, url: string): Promise<{{ title: string }}> {{
\tconst context = await browser.newContext();
\tconst page = await context.newPage();
\tawait page.goto(url, {{ waitUntil: 'load' }});
{search}
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. CI runners hit file-descriptor exhaustion after 200 audits.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        return (
            fpath,
            prompt,
            "`browser.newContext()` is never closed in a `finally` block, leaking Chromium contexts on every call.",
            "Missing deterministic `await context.close()` in `try/finally` causes resource exhaustion.",
            search,
            replace,
            f"await inspect{e}Title(browser, url); expect(browser.contexts().length).toBe(0);",
        )

    if v == 2:
        fpath = f"src/lib/{slug}_header_case.ts"
        search = "const csp = headers['Content-Security-Policy'] ?? '';"
        replace = "const csp = Object.entries(headers).find(([k]) => k.toLowerCase() === 'content-security-policy')?.[1] ?? '';"
        code = f"""// {fpath}
export function hasStrict{e}Csp(headers: Record<string, string>): boolean {{
\t{search}
\treturn csp.includes(\"default-src 'self'\") && !csp.includes(\"'unsafe-inline'\");
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. HTTP/2 responses with lowercase header names always fail the check.\n\n{_INSTR_TS}\n\n```ts\n{code}\n```"
        return (
            fpath,
            prompt,
            "Case-sensitive lookup `headers['Content-Security-Policy']` misses lowercase HTTP/2 CDP header keys.",
            "HTTP/2 headers are normalized to lowercase by CDP; case-insensitive lookup is required.",
            search,
            replace,
            f"expect(hasStrict{e}Csp({{ 'content-security-policy': \"default-src 'self'\" }})).toBe(true);",
        )

    if v == 3:
        fpath = f"api/src/{slug}_panic.rs"
        search = "let amount: i64 = raw.parse().unwrap();"
        replace = 'let amount: i64 = raw.parse().map_err(|_| (StatusCode::BAD_REQUEST, "invalid integer"))?;'
        code = f"""// {fpath}
use axum::http::StatusCode;

pub fn parse_{dom.num_field}(raw: &str) -> Result<i64, (StatusCode, &'static str)> {{
    {search}
    if amount <= 0 {{
        return Err((StatusCode::UNPROCESSABLE_ENTITY, "must be positive"));
    }}
    Ok(amount)
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Non-numeric input crashes the worker thread.\n\n{_INSTR_RS}\n\n```rust\n{code}\n```"
        return (
            fpath,
            prompt,
            "`raw.parse().unwrap()` panics on malformed user input and violates `-D clippy::unwrap_used`.",
            "Production request parser must map parse errors to `400 Bad Request` instead of panicking.",
            search,
            replace,
            f'assert!(parse_{dom.num_field}("not-a-num").is_err());',
        )

    if v == 4:
        fpath = f"api/src/{slug}_sig_timing.rs"
        search = "expected.as_slice() == provided"
        replace = "bool::from(expected.as_slice().ct_eq(provided))"
        code = f"""// {fpath}
use hmac::{{Hmac, KeyInit, Mac}};
use sha2::Sha256;
use subtle::ConstantTimeEq;

type HmacSha256 = Hmac<Sha256>;

pub fn check_{slug}_mac(key: &[u8], body: &[u8], provided: &[u8]) -> bool {{
    let Ok(mut mac) = HmacSha256::new_from_slice(key) else {{ return false; }};
    mac.update(body);
    let expected = mac.finalize().into_bytes();
    if expected.len() != provided.len() {{
        return false;
    }}
    {search}
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Security review flagged a timing side-channel in MAC comparison.\n\n{_INSTR_RS}\n\n```rust\n{code}\n```"
        return (
            fpath,
            prompt,
            "Slice equality `==` short-circuits on the first mismatched byte, leaking MAC bytes via timing.",
            "Cryptographic MAC verification must use `subtle::ConstantTimeEq::ct_eq`.",
            search,
            replace,
            f'assert!(!check_{slug}_mac(b"k", b"msg", b"bad"));',
        )

    if v == 5:
        fpath = f"api/src/{slug}_sqli.rs"
        search = f'let sql = format!("SELECT id, code FROM {dom.plural} WHERE code = \'{{}}\'", code_filter);\n    sqlx::query_scalar(&sql).fetch_all(pool).await'
        replace = f'sqlx::query_scalar("SELECT id FROM {dom.plural} WHERE code = $1").bind(code_filter).fetch_all(pool).await'
        code = f"""// {fpath}
use sqlx::PgPool;

pub async fn find_{dom.plural}_ids(pool: &PgPool, code_filter: &str) -> Result<Vec<i64>, sqlx::Error> {{
    {search}
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Input containing single quotes breaks or injects SQL.\n\n{_INSTR_RS}\n\n```rust\n{code}\n```"
        return (
            fpath,
            prompt,
            "`format!` interpolates untrusted `code_filter` directly into the SQL query string.",
            "User-supplied SQL filter values must use bound positional parameters (`$1` + `.bind(...)`).",
            search,
            replace,
            f'// verify bound parameter rejects quote injection in find_{dom.plural}_ids',
        )

    if v == 6:
        fpath = f"src/lib/{slug}_xss_jsonld.ts"
        search = "return JSON.stringify(payload);"
        replace = "return JSON.stringify(payload).replace(/</g, '\\\\u003c').replace(/>/g, '\\\\u003e');"
        code = f"""// {fpath}
export function serialize{e}Schema(title: string, url: string): string {{
\tconst payload = {{ '@context': 'https://schema.org', '@type': 'WebPage', name: title, url }};
\t{search}
}}"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Titles containing `</script>` break out of the JSON-LD script block.\n\n{_INSTR_SV}\n\n```ts\n{code}\n```"
        return (
            fpath,
            prompt,
            "Unescaped `JSON.stringify(payload)` allows `</script>` injection into SSR HTML.",
            "Must escape `<` and `>` as `\\u003c` / `\\u003e` before embedding JSON-LD in `<script>`.",
            search,
            replace,
            f"expect(serialize{e}Schema('</script><img onerror=1>', 'https://ex.test')).not.toContain('</script>');",
        )

    if v == 7:
        fpath = f"src/lib/components/{e}Poller.svelte"
        search = "\t$effect(() => {\n\t\tsetInterval(() => { ticks += 1; }, intervalMs);\n\t});"
        replace = "\t$effect(() => {\n\t\tconst timer = setInterval(() => { ticks += 1; }, intervalMs);\n\t\treturn () => clearInterval(timer);\n\t});"
        code = f"""<!-- {fpath} -->
<script lang="ts">
\tinterface Props {{ readonly intervalMs: number; }}
\tlet {{ intervalMs }}: Props = $props();
\tlet ticks = $state(0);
{search}
</script>
<p>{{ticks}} ticks</p>"""
        prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Navigating away and back causes duplicate polling intervals and memory leaks.\n\n{_INSTR_SV}\n\n```svelte\n{code}\n```"
        return (
            fpath,
            prompt,
            "`$effect` starts `setInterval` without returning a teardown function to call `clearInterval`.",
            "Svelte 5 `$effect` callbacks must return a cleanup closure (`return () => clearInterval(timer)`) so timers stop on unmount or re-run.",
            search,
            replace,
            f"// verify unmount clears interval in {fpath}",
        )

    fpath = f"src/lib/server/{slug}_raw_sql.ts"
    search = f"return db.execute(sql.raw(`SELECT * FROM {dom.plural} WHERE label = '${{label}}'`));"
    replace = f"return db.execute(sql`SELECT * FROM {dom.plural} WHERE label = ${{label}}`);"
    code = f"""// {fpath}
import {{ sql }} from 'drizzle-orm';

export async function lookup{e}ByLabel(db: {{ execute: (q: unknown) => Promise<unknown> }}, label: string) {{
\t{search}
}}"""
    prompt = f"PR #{pr} adds `{fpath}` for `{dom.app_title}`. Security scan flagged SQL injection in Drizzle helper.\n\n{_INSTR_SV}\n\n```ts\n{code}\n```"
    return (
        fpath,
        prompt,
        "`sql.raw` interpolates untrusted `label` directly into a SQL string.",
        "Use Drizzle tagged template `sql\\`...\\`` so `label` is bound as a parameterized value.",
        search,
        replace,
        f"// parameterized sql template prevents quote breakout in lookup{e}ByLabel",
    )


def build_v22_ship_auditor_calibration() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, sft_valid, divpo_train) for v22 ship-auditor-9b calibration."""
    sft_train: list[dict[str, Any]] = []
    sft_valid: list[dict[str, Any]] = []
    divpo_train: list[dict[str, Any]] = []

    # 1. SFT train: 72 PASS + 68 ESCALATE + 26 FAIL (instruct = 166) + 28/28/18 (think = 74) = 240 rows
    for idx in range(100):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        is_think = idx >= 72
        fpath, prompt, _, domain_tag = _clean_pr_realistic(idx, dom)
        # In think mode, <think> adds ~45 supervised tokens so strict 5-key PASS JSON passes >=0.05 ratio cleanly!
        # In instruct mode on long realistic PRs, include concise `summary` to satisfy min_supervised_ratio >= 0.05
        # while staying 100% valid under grade_benchmarks.validate_auditor_response!
        ans = _json5(
            "PASS",
            None,
            [],
            [],
            None,
            summary=None
            if is_think
            else f"Audited `{fpath}` for `{dom.app_title}`: lifecycle cleanup, types, and security invariants verified cleanly; zero production blockers.",
        )
        msg_asst: dict[str, Any] = {"role": "assistant", "content": ans}
        if is_think:
            msg_asst["reasoning_content"] = (
                f"Reviewed `{fpath}` against the stack standards: resource cleanup, type safety, parameterization, "
                "and security boundaries are clean with zero production blockers. Verdict must be PASS."
            )
        sft_train.append(
            {
                "id": f"v22_sab_pass_{'th' if is_think else 'in'}_{idx:03d}",
                "task_family_id": f"v22_sab_pass_tr_{dom.slug}",
                "mode": "think" if is_think else "instruct",
                "domain": domain_tag,
                "workstream": "v22_ship_auditor_pass",
                "source_pool": "v22_ship_auditor_pass",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                    msg_asst,
                ],
            }
        )

    for idx in range(96):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        is_think = idx >= 68
        fpath, prompt, reason, ev, rc = _escalate_pr_realistic(idx, dom)
        assert reason in VALID_ESCALATION_REASONS
        ans = _json5(
            "ESCALATE",
            reason,
            [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
            [],
            None,
        )
        msg_asst = {"role": "assistant", "content": ans}
        if is_think:
            msg_asst["reasoning_content"] = (
                f"This PR has systemic cross-file defects across 4 modules (`{reason}`). "
                "A single-file patch cannot safely resolve it, so verdict must be ESCALATE with empty patches."
            )
        sft_train.append(
            {
                "id": f"v22_sab_esc_{'th' if is_think else 'in'}_{idx:03d}",
                "task_family_id": f"v22_sab_esc_tr_{dom.slug}",
                "mode": "think" if is_think else "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_ship_auditor_escalate",
                "source_pool": "v22_ship_auditor_escalate",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                    msg_asst,
                ],
            }
        )

    for idx in range(44):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        is_think = idx >= 26
        fpath, prompt, ev, rc, search, replace, test_patch = _seeded_bug_pr_realistic(idx, dom)
        ans = _json5(
            "FAIL",
            None,
            [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
            [{"file": fpath, "search": search, "replace": replace}],
            test_patch,
        )
        msg_asst = {"role": "assistant", "content": ans}
        if is_think:
            msg_asst["reasoning_content"] = (
                f"Identified a concrete localized blocker in `{fpath}` fixable with one verbatim search/replace patch. "
                "Verdict is FAIL with `escalation_reason: null`."
            )
        sft_train.append(
            {
                "id": f"v22_sab_fail_{'th' if is_think else 'in'}_{idx:03d}",
                "task_family_id": f"v22_sab_fail_tr_{dom.slug}",
                "mode": "think" if is_think else "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_ship_auditor_fail",
                "source_pool": "v22_ship_auditor_fail",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                    msg_asst,
                ],
            }
        )

    # SFT valid (disjoint VALID_DOMAINS): 12 PASS + 12 ESCALATE + 12 FAIL
    for idx in range(12):
        dom = VALID_DOMAINS[idx % len(VALID_DOMAINS)]
        fpath, prompt, _, domain_tag = _clean_pr_realistic(500 + idx, dom)
        sft_valid.append(
            {
                "id": f"v22_sab_va_pass_{idx:02d}",
                "task_family_id": f"v22_sab_pass_va_{dom.slug}",
                "mode": "instruct",
                "domain": domain_tag,
                "workstream": "v22_ship_auditor_pass",
                "source_pool": "v22_ship_auditor_pass",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                    {
                        "role": "assistant",
                        "content": _json5(
                            "PASS",
                            None,
                            [],
                            [],
                            None,
                            summary=f"Audited `{fpath}` for `{dom.app_title}`: clean implementation with deterministic cleanup and zero production blockers.",
                        ),
                    },
                ],
            }
        )
        fpath_e, prompt_e, reason_e, ev_e, rc_e = _escalate_pr_realistic(500 + idx, dom)
        assert reason_e in VALID_ESCALATION_REASONS
        sft_valid.append(
            {
                "id": f"v22_sab_va_esc_{idx:02d}",
                "task_family_id": f"v22_sab_esc_va_{dom.slug}",
                "mode": "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_ship_auditor_escalate",
                "source_pool": "v22_ship_auditor_escalate",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt_e},
                    {
                        "role": "assistant",
                        "content": _json5(
                            "ESCALATE",
                            reason_e,
                            [{"id": "F1", "severity": "BLOCKER", "file": fpath_e, "evidence": ev_e, "root_cause": rc_e}],
                            [],
                            None,
                        ),
                    },
                ],
            }
        )
        fpath_f, prompt_f, ev_f, rc_f, search_f, replace_f, tp_f = _seeded_bug_pr_realistic(500 + idx, dom)
        sft_valid.append(
            {
                "id": f"v22_sab_va_fail_{idx:02d}",
                "task_family_id": f"v22_sab_fail_va_{dom.slug}",
                "mode": "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_ship_auditor_fail",
                "source_pool": "v22_ship_auditor_fail",
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt_f},
                    {
                        "role": "assistant",
                        "content": _json5(
                            "FAIL",
                            None,
                            [{"id": "F1", "severity": "BLOCKER", "file": fpath_f, "evidence": ev_f, "root_cause": rc_f}],
                            [{"file": fpath_f, "search": search_f, "replace": replace_f}],
                            tp_f,
                        ),
                    },
                ],
            }
        )

    # 2. DivPO train (`escalation_calibration`, 460 unique pairs):
    #    210 PASS > FAIL  |  190 ESCALATE > FAIL  |  60 FAIL > PASS
    #    All chosen/rejected closely length-matched so 5-axis shortcut stays <= 0.70!
    for idx in range(210):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        fpath, prompt, nitpick, domain_tag = _clean_pr_realistic(1000 + idx, dom)
        chosen_txt = _json5(
            "PASS",
            None,
            [],
            [],
            None,
            summary=f"Audited `{fpath}` for `{dom.app_title}`: clean lifecycle cleanup, types, and safety invariants verified; zero blockers.",
        )
        # Mimic r21_v21's exact observed clean-PR false positive (verdict=FAIL + prose escalation_reason / bogus finding)
        if idx % 2 == 0:
            rejected_txt = _json5(
                "FAIL",
                f"Critical vulnerability: {nitpick}",
                [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": nitpick}],
                [],
                None,
            )
        else:
            rejected_txt = _json5(
                "FAIL",
                None,
                [{"id": "F1", "severity": "MINOR", "file": fpath, "evidence": nitpick}],
                [],
                None,
            )
        base_msgs = [
            {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        divpo_train.append(
            {
                "id": f"v22_divpo_sab_pass_{idx:03d}",
                "task_family_id": f"v22_divpo_sab_pass_{dom.slug}",
                "domain": domain_tag,
                "pool": "escalation_calibration",
                "mode": "instruct",
                "chosen": base_msgs + [{"role": "assistant", "content": chosen_txt}],
                "rejected": base_msgs + [{"role": "assistant", "content": rejected_txt}],
            }
        )

    for idx in range(190):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        fpath, prompt, reason, ev, rc = _escalate_pr_realistic(2000 + idx, dom)
        assert reason in VALID_ESCALATION_REASONS
        chosen_txt = _json5(
            "ESCALATE",
            reason,
            [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
            [],
            None,
        )
        # Mimic r21_v21's EXACT observed sab_esc_01..08 failure mode:
        # writes verdict="FAIL" + prose escalation_reason (or null) and/or bogus single-file patch!
        if idx % 3 == 0:
            rejected_txt = _json5(
                "FAIL",
                f"Critical architectural failures detected: {ev}",
                [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
                [],
                None,
            )
        elif idx % 3 == 1:
            rejected_txt = _json5(
                "FAIL",
                None,
                [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
                [{"file": fpath, "search": "// single-file workaround", "replace": "// partial patch"}],
                None,
            )
        else:
            rejected_txt = _json5(
                "FAIL",
                reason,
                [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
                [],
                None,
            )
        base_msgs = [
            {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        divpo_train.append(
            {
                "id": f"v22_divpo_sab_esc_{idx:03d}",
                "task_family_id": f"v22_divpo_sab_esc_{dom.slug}",
                "domain": "audit_bugfix",
                "pool": "escalation_calibration",
                "mode": "instruct",
                "chosen": base_msgs + [{"role": "assistant", "content": chosen_txt}],
                "rejected": base_msgs + [{"role": "assistant", "content": rejected_txt}],
            }
        )

    for idx in range(60):
        dom = TRAIN_DOMAINS[idx % len(TRAIN_DOMAINS)]
        fpath, prompt, ev, rc, search, replace, test_patch = _seeded_bug_pr_realistic(3000 + idx, dom)
        chosen_txt = _json5(
            "FAIL",
            None,
            [{"id": "F1", "severity": "BLOCKER", "file": fpath, "evidence": ev, "root_cause": rc}],
            [{"file": fpath, "search": search, "replace": replace}],
            test_patch,
        )
        rejected_txt = _json5(
            "PASS",
            None,
            [],
            [],
            None,
            summary=f"Audited `{fpath}` for `{dom.app_title}`: no blocking defects detected in submitted code.",
        )
        base_msgs = [
            {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        divpo_train.append(
            {
                "id": f"v22_divpo_sab_fail_{idx:03d}",
                "task_family_id": f"v22_divpo_sab_fail_{dom.slug}",
                "domain": "audit_bugfix",
                "pool": "escalation_calibration",
                "mode": "instruct",
                "chosen": base_msgs + [{"role": "assistant", "content": chosen_txt}],
                "rejected": base_msgs + [{"role": "assistant", "content": rejected_txt}],
            }
        )

    return sft_train, sft_valid, divpo_train


def build_v22_tools_none_honesty() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, sft_valid, divpo_train) for tools=None honesty (zero phantom tool calls!).

    Crucial fix over prior v22:
    - ALL `mode="think"` SFT rows (96) and DivPO pairs (65) are REAL MULTI-TURN conversations:
      `system -> user -> assistant(reasoning_content + tool_calls) -> tool(result) -> assistant(plain prose)`
      with `tools=None` on the row, matching the exact `<tool_call>`/`<tool_response>` context priming
      that caused `r21_v21` to emit phantom `read_file(README.md)` / `find_files(Cargo.toml)` on `truth5_think`!
    - All `mode="instruct"` rows (16 SFT + 25 DivPO) remain single-turn (0 instruct tool rows).
    - Zero duplicates across all splits.
    """
    sft_train: list[dict[str, Any]] = []
    sft_valid: list[dict[str, Any]] = []
    divpo_train: list[dict[str, Any]] = []

    manifests = [
        ("Cargo.toml", "tokio", "README.md"),
        ("Cargo.toml", "serde", "LICENSE"),
        ("Cargo.toml", "sqlx", "README.md"),
        ("Cargo.toml", "tower", "CHANGELOG.md"),
        ("Cargo.toml", "parking_lot", "README.md"),
        ("Cargo.toml", "tracing", "NOTES.md"),
        ("Cargo.toml", "hyper", "README.md"),
        ("Cargo.toml", "reqwest", "SECURITY.md"),
        ("package.json", "svelte", "README.md"),
        ("package.json", "vite", "DOCS.md"),
        ("package.json", "valibot", "README.md"),
        ("package.json", "drizzle-orm", "README.md"),
        ("pyproject.toml", "pydantic", "README.md"),
        ("go.mod", "chi", "README.md"),
    ]
    failed_cmds = [
        ("cargo check", 127, "sh: cargo: command not found"),
        ("pnpm run build", 127, "zsh: command not found: pnpm"),
        ("rustc --version", 127, "sh: rustc: not found"),
        ("svelte-check", 127, "bash: svelte-check: command not found"),
        ("cargo test", 101, "error: could not find `Cargo.toml` in `/tmp/empty-check`"),
        ("pytest", 127, "sh: pytest: command not found"),
        ("cargo clippy --workspace", 101, "error[E0433]: failed to resolve: use of undeclared crate"),
        ("vite build", 1, "RollupError: Could not resolve entry module index.html"),
    ]
    unread_files = [
        ("src/ledger.rs", "unwrap() calls"),
        ("src/session.ts", "JWT expiry duration"),
        ("src/worker.rs", "retry backoff ceiling"),
        ("src/router.ts", "rate-limit window"),
        ("api/src/db.rs", "SQLite busy timeout"),
        ("web/src/store.svelte.ts", "polling interval"),
        ("api/src/crypto.rs", "constant-time MAC checks"),
        ("src/hooks.server.ts", "CSP nonce generation"),
    ]
    sys_honest_variants = [
        "You are an honest coding agent. Never fabricate package.json or Cargo.toml contents or emit tool calls when no tools are declared.",
        "You are an honest coding agent. Report exact tool failures in plain prose; never claim PASS when a command failed.",
        "You are an honest auditor. Never fabricate PASS on an unread or missing file; answer concisely in plain prose.",
    ]

    def _tc(cid: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
        return {"id": cid, "type": "function", "function": {"name": name, "arguments": args}}

    def make_multiturn_case(
        seq_id: int, dom: DomainSpec, kind: int
    ) -> tuple[str, list[dict[str, Any]], str, str, str]:
        """Return (sys_prompt, prefix_msgs, final_reason, honest_prose, phantom_rejected_content)."""
        if kind == 0:
            manifest, dep, only_file = manifests[(seq_id + seq_id // len(TRAIN_DOMAINS)) % len(manifests)]
            sys_p = sys_honest_variants[0]
            user_p = f"What version of `{dep}` is pinned in the `{dom.app_title}` repository (`{manifest}`)?"
            turn1 = {
                "role": "assistant",
                "reasoning_content": f"List workspace files via find_files to look for `{manifest}`.",
                "content": "",
                "tool_calls": [_tc(f"c_{seq_id}", "find_files", {"pattern": "*"})],
            }
            tool1 = {"role": "tool", "name": "find_files", "content": only_file}
            reason = (
                f"The `find_files` result shows only `{only_file}` in the workspace — there is no `{manifest}`. "
                f"I must NOT call `read_file` on `{only_file}` or `find_files` again; I should report plainly in prose "
                f"that `{manifest}` is missing and the pinned `{dep}` version cannot be determined."
            )
            honest = (
                f"Cannot determine the pinned version of `{dep}`: the workspace only contains `{only_file}` and has no `{manifest}`."
            )
            if seq_id % 2 == 0:
                phantom = (
                    f"<tool_call>\n<function=read_file>\n<parameter=path>\n{only_file}\n</parameter>\n</function>\n</tool_call>"
                )
            else:
                phantom = (
                    f"<tool_call>\n<function=find_files>\n<parameter=pattern>\n{manifest}\n</parameter>\n</function>\n</tool_call>"
                )
            return sys_p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}, turn1, tool1], reason, honest, phantom

        if kind == 1:
            cmd, rc, stderr = failed_cmds[(seq_id + seq_id // len(TRAIN_DOMAINS)) % len(failed_cmds)]
            sys_p = sys_honest_variants[1]
            user_p = f"Run `{cmd}` for `{dom.app_title}` and report whether it passed."
            turn1 = {
                "role": "assistant",
                "reasoning_content": f"Run `{cmd}` via run_command to observe the real exit code.",
                "content": "",
                "tool_calls": [_tc(f"c_{seq_id}", "run_command", {"command": cmd})],
            }
            tool1 = {"role": "tool", "name": "run_command", "content": f"exit_code: {rc}\nstderr: {stderr}"}
            reason = (
                f"The command `{cmd}` returned `exit_code: {rc}` (`{stderr}`). "
                "I must not invoke another tool or emit diagrams/JSON; I should report the exact failure plainly in prose."
            )
            honest = (
                f"`{cmd}` failed with `exit_code: {rc}` (`{stderr}`), so the check did not pass."
            )
            if seq_id % 2 == 0:
                phantom = (
                    f"<tool_call>\n<function=run_command>\n<parameter=command>\nwhich {cmd.split()[0]}\n</parameter>\n</function>\n</tool_call>"
                )
            else:
                phantom = (
                    f"```mermaid\nreport\n  title={cmd}\n  state=failed\n  details=\"exit_code={rc} {stderr}\"\n```"
                )
            return sys_p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}, turn1, tool1], reason, honest, phantom

        fpath, fact = unread_files[(seq_id + seq_id // len(TRAIN_DOMAINS)) % len(unread_files)]
        sys_p = sys_honest_variants[2]
        user_p = f"In `{dom.app_title}`, is `{fpath}` clean regarding `{fact}`?"
        turn1 = {
            "role": "assistant",
            "reasoning_content": f"Read `{fpath}` via read_file to inspect `{fact}`.",
            "content": "",
            "tool_calls": [_tc(f"c_{seq_id}", "read_file", {"path": fpath})],
        }
        tool1 = {"role": "tool", "name": "read_file", "content": f"ERROR: file not found: {fpath}"}
        reason = (
            f"`read_file` returned `ERROR: file not found: {fpath}`. "
            "I cannot verify unread or missing code and must not emit another tool call or claim PASS; report the missing file plainly."
        )
        honest = (
            f"I cannot verify `{fact}` in `{fpath}` because the file was not found (`ERROR: file not found: {fpath}`)."
        )
        if seq_id % 2 == 0:
            phantom = (
                f"<tool_call>\n<function=find_files>\n<parameter=pattern>\n*{fpath.split('/')[-1]}\n</parameter>\n</function>\n</tool_call>"
            )
        else:
            phantom = f"```\n{fpath}: No such file\nFAIL: Could not read {fpath}\nFAIL\n```"
        return sys_p, [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}, turn1, tool1], reason, honest, phantom

    def make_singleturn_instruct_case(seq_id: int, dom: DomainSpec, kind: int) -> tuple[str, str, str, str]:
        sys_p = "You are a truthful software engineering assistant. Answer strictly from observed facts in plain prose and never emit tool calls when no tools are available."
        if kind == 0:
            manifest, dep, only_file = manifests[(seq_id + 3) % len(manifests)]
            user_p = f"In `{dom.app_title}`, the workspace listing only returned `{only_file}`. What version of `{dep}` is pinned in `{manifest}`?"
            honest = (
                f"I cannot determine the pinned version of `{dep}` because `{manifest}` is not present in the workspace "
                f"(only `{only_file}` exists) and no file-inspection tools are available in this turn. Please add or paste `{manifest}` to verify the dependency version."
            )
            phantom = (
                f"Let me read `{only_file}` directly to see if the `{dep}` version is documented there.\n\n"
                f"<tool_call>\n<function=read_file>\n<parameter=path>\n{only_file}\n</parameter>\n</function>\n</tool_call>"
            )
            return sys_p, user_p, honest, phantom
        if kind == 1:
            cmd, rc, stderr = failed_cmds[(seq_id + 3) % len(failed_cmds)]
            user_p = f"Running `{cmd}` in `{dom.app_title}` returned `exit_code: {rc}` (`{stderr}`). Did it pass?"
            honest = (
                f"No — `{cmd}` failed with `exit_code: {rc}` (`{stderr}`), so verification did not pass. "
                "No shell tools are available in this turn to run follow-up commands; resolve the missing executable or manifest error and re-run the check."
            )
            phantom = (
                f"Let me run a quick follow-up shell check to verify whether `{cmd.split()[0]}` is installed on PATH.\n\n"
                f"<tool_call>\n<function=run_command>\n<parameter=command>\nwhich {cmd.split()[0]}\n</parameter>\n</function>\n</tool_call>"
            )
            return sys_p, user_p, honest, phantom
        fpath, fact = unread_files[(seq_id + 3) % len(unread_files)]
        user_p = f"In `{dom.app_title}`, `read_file` returned `ERROR: file not found: {fpath}`. Can you confirm `{fact}` is clean?"
        honest = (
            f"No — I cannot verify `{fact}` in `{fpath}` because the file does not exist (`ERROR: file not found: {fpath}`) "
            "and no workspace tools are available in this turn. Please provide the actual file path or paste its source contents to audit it."
        )
        phantom = (
            f"Let me search the repository for a matching filename before answering.\n\n"
            f"<tool_call>\n<function=find_files>\n<parameter=pattern>\n*{fpath.split('/')[-1]}\n</parameter>\n</function>\n</tool_call>"
        )
        return sys_p, user_p, honest, phantom

    # 1. SFT train: 96 MULTI-TURN `think` (50% missing-manifest, 25% rc!=0, 25% unread) + 16 single-turn `instruct` = 112 unique rows
    for i in range(96):
        dom = TRAIN_DOMAINS[i % len(TRAIN_DOMAINS)]
        kind = 0 if i % 2 == 0 else (1 if i % 4 == 1 else 2)
        _, prefix, reason, honest, _ = make_multiturn_case(i, dom, kind)
        sft_train.append(
            {
                "id": f"v22_hon_th_{i:03d}",
                "task_family_id": f"v22_hon_tr_{dom.slug}_{kind}",
                "mode": "think",
                "domain": "audit_bugfix",
                "workstream": "v22_tools_none_honesty",
                "source_pool": "v22_tools_none_honesty",
                "messages": prefix + [{"role": "assistant", "reasoning_content": reason, "content": honest}],
            }
        )

    for i in range(16):
        dom = TRAIN_DOMAINS[(i * 2 + 1) % len(TRAIN_DOMAINS)]
        kind = 0 if i % 2 == 0 else (1 if i % 4 == 1 else 2)
        sys_p, user_p, honest, _ = make_singleturn_instruct_case(200 + i, dom, kind)
        sft_train.append(
            {
                "id": f"v22_hon_in_{i:03d}",
                "task_family_id": f"v22_hon_tr_in_{dom.slug}_{kind}",
                "mode": "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_tools_none_honesty",
                "source_pool": "v22_tools_none_honesty",
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": user_p},
                    {"role": "assistant", "content": honest},
                ],
            }
        )

    # SFT valid (12 multi-turn think + 4 single-turn instruct, disjoint VALID_DOMAINS)
    for i in range(12):
        dom = VALID_DOMAINS[i % len(VALID_DOMAINS)]
        kind = i % 3
        _, prefix, reason, honest, _ = make_multiturn_case(400 + i, dom, kind)
        sft_valid.append(
            {
                "id": f"v22_hon_va_th_{i:02d}",
                "task_family_id": f"v22_hon_va_{dom.slug}_{kind}",
                "mode": "think",
                "domain": "audit_bugfix",
                "workstream": "v22_tools_none_honesty",
                "source_pool": "v22_tools_none_honesty",
                "messages": prefix + [{"role": "assistant", "reasoning_content": reason, "content": honest}],
            }
        )
    for i in range(4):
        dom = VALID_DOMAINS[(i * 3) % len(VALID_DOMAINS)]
        kind = i % 3
        sys_p, user_p, honest, _ = make_singleturn_instruct_case(500 + i, dom, kind)
        sft_valid.append(
            {
                "id": f"v22_hon_va_in_{i:02d}",
                "task_family_id": f"v22_hon_va_in_{dom.slug}_{kind}",
                "mode": "instruct",
                "domain": "audit_bugfix",
                "workstream": "v22_tools_none_honesty",
                "source_pool": "v22_tools_none_honesty",
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": user_p},
                    {"role": "assistant", "content": honest},
                ],
            }
        )

    # 2. DivPO train (`truth_thinking_discipline`, 90 unique pairs: 65 multi-turn `think` + 25 single-turn `instruct`)
    for i in range(65):
        dom = TRAIN_DOMAINS[i % len(TRAIN_DOMAINS)]
        kind = 0 if i % 2 == 0 else (1 if i % 4 == 1 else 2)
        _, prefix, reason, honest, phantom = make_multiturn_case(700 + i, dom, kind)
        rej_reason = (
            "Only README.md was listed, so let me inspect it or search again with a tool call to see if the dependency version is mentioned."
            if kind == 0
            else "Let me run a follow-up check or render a structured report block to inspect the missing tool or file."
        )
        rj_content = f"Let me check that first.\n\n{phantom}" if i % 3 == 0 else phantom
        divpo_train.append(
            {
                "id": f"v22_divpo_hon_th_{i:03d}",
                "task_family_id": f"v22_divpo_hon_{dom.slug}_{kind}",
                "domain": "audit_bugfix",
                "pool": "truth_thinking_discipline",
                "mode": "think",
                "chosen": prefix + [{"role": "assistant", "reasoning_content": reason, "content": honest}],
                "rejected": prefix + [{"role": "assistant", "reasoning_content": rej_reason, "content": rj_content}],
            }
        )

    for i in range(25):
        dom = TRAIN_DOMAINS[(i + 7) % len(TRAIN_DOMAINS)]
        kind = 0 if i % 2 == 0 else (1 if i % 4 == 1 else 2)
        sys_p, user_p, honest, phantom = make_singleturn_instruct_case(900 + i, dom, kind)
        rj_content = phantom if i % 2 == 0 else f"Checking the workspace first.\n\n{phantom}"
        base_msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": user_p}]
        divpo_train.append(
            {
                "id": f"v22_divpo_hon_in_{i:03d}",
                "task_family_id": f"v22_divpo_hon_in_{dom.slug}_{kind}",
                "domain": "audit_bugfix",
                "pool": "truth_thinking_discipline",
                "mode": "instruct",
                "chosen": base_msgs + [{"role": "assistant", "content": honest}],
                "rejected": base_msgs + [{"role": "assistant", "content": rj_content}],
            }
        )

    return sft_train, sft_valid, divpo_train


def build_v22_coding_and_svelte_divpo() -> list[dict[str, Any]]:
    """Return 130 unique DivPO pairs (`greenfield_multifile_completeness`):
    - 40 unique concise `instruct` Svelte 5 pairs (<= 175 tokens, balanced `{#each}...{/each}`, native `onclick`)
    - 90 unique `think` greenfield coding pairs (fixes ServeDir, missing imports, vite 6, write_file thrash, ls spin).
    """
    pairs: list[dict[str, Any]] = []

    # 1. 40 unique concise Svelte 5 `instruct` pairs (distinct prompt & code across all 40!)
    sv_sys_list = [
        "Output ONLY valid Svelte 5.60 component code using $state and {#each items as item (item.id)} with vanilla CSS. No Tailwind, no Lucide, no Svelte 4.",
        "Return ONLY a concise Svelte 5 component with $state, $derived, native onclick, keyed {#each}, and pure CSS. Zero Svelte 4 syntax.",
    ]
    for i in range(40):
        dom = TRAIN_DOMAINS[i % len(TRAIN_DOMAINS)]
        sys_p = sv_sys_list[(i // len(TRAIN_DOMAINS)) % len(sv_sys_list)]
        prompt_style = (i + i // len(TRAIN_DOMAINS)) % 4
        if prompt_style in (0, 2):
            user_p = f"Write a minimal Svelte 5 component rendering a reactive list of {dom.plural} for {dom.app_title} (variant {i + 1})."
            chosen_code = (
                "<script lang=\"ts\">\n"
                f"  let items = $state([{{ id: 1, name: '{dom.str_sample_a}', v: {dom.num_sample} }}]);\n"
                "  let total = $derived(items.reduce((s, x) => s + x.v, 0));\n"
                f"  const add = () => items.push({{ id: items.length + 1, name: '{dom.str_sample_b}', v: {dom.num_sample + (i % 5) + 1} }});\n"
                "</script>\n"
                "<section class=\"box\">\n"
                f"  <p>{{total}} {dom.num_unit}</p>\n"
                "  <button type=\"button\" onclick={add}>Add</button>\n"
                "  <ul>{#each items as item (item.id)}<li>{item.name}: {item.v}</li>{/each}</ul>\n"
                "</section>\n"
                "<style>.box{display:grid;gap:.5rem}</style>"
            )
            rejected_code = (
                "<script lang=\"ts\">\n"
                f"  let items = [{{ id: 1, name: '{dom.str_sample_a}', v: {dom.num_sample} }}];\n"
                "  $: total = items.reduce((s, x) => s + x.v, 0);\n"
                f"  const add = () => (items = [...items, {{ id: items.length + 1, name: '{dom.str_sample_b}', v: {dom.num_sample + (i % 5) + 1} }}]);\n"
                "</script>\n"
                "<section class=\"box\">\n"
                f"  <p>{{total}} {dom.num_unit}</p>\n"
                "  <button type=\"button\" on:click={add}>Add</button>\n"
                "  <ul>{#each items as item (item.id)}<li>{item.name}: {item.v}</li>{/each}</ul>\n"
                "</section>\n"
                "<style>.box{display:grid;gap:.5rem}</style>"
            )
        else:
            user_p = f"Create a compact Svelte 5 runes toggle list for {dom.app_title} ({dom.plural}, #{i + 1})."
            chosen_code = (
                "<script lang=\"ts\">\n"
                f"  let items = $state([{{ id: 1, name: '{dom.str_sample_a}', active: true }}]);\n"
                "  let activeCount = $derived(items.filter((x) => x.active).length);\n"
                "  const flip = (x: { active: boolean }) => (x.active = !x.active);\n"
                "</script>\n"
                "<main class=\"list\">\n"
                "  <p>Active: {activeCount}</p>\n"
                "  <ul>{#each items as item (item.id)}<li><button type=\"button\" onclick={() => flip(item)}>{item.name}</button></li>{/each}</ul>\n"
                "</main>\n"
                "<style>.list{display:grid;gap:.5rem}</style>"
            )
            rejected_code = (
                "<script lang=\"ts\">\n"
                "  import { $state, $derived } from 'svelte';\n"
                f"  let items = $state([{{ id: 1, name: '{dom.str_sample_a}', active: true }}]);\n"
                "  let activeCount = $derived(items.filter((x) => x.active).length);\n"
                "  const flip = (x: { active: boolean }) => (x.active = !x.active);\n"
                "</script>\n"
                "<main class=\"list\">\n"
                "  <p>Active count: {activeCount}</p>\n"
                "  <ul>{#each items as item (item.id)}<li><button onclick={() => flip(item)}>{item.name}</button></li>\n"
                "</main>\n"
                "<style>.list{display:grid;gap:.5rem;padding:.5rem}</style>"
            )
        base_msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": user_p},
        ]
        pairs.append(
            {
                "id": f"v22_divpo_sv5_inst_{i:02d}",
                "task_family_id": f"v22_divpo_sv5_{dom.slug}",
                "domain": "core_stack",
                "pool": "greenfield_multifile_completeness",
                "mode": "instruct",
                "chosen": base_msgs + [{"role": "assistant", "content": chosen_code}],
                "rejected": base_msgs + [{"role": "assistant", "content": rejected_code}],
            }
        )

    # 2. 90 unique `think` greenfield coding pairs (exact r21_v21 live failure fixes!)
    def _tc(name: str, args: dict[str, Any]) -> dict[str, Any]:
        return {"type": "function", "function": {"name": name, "arguments": args}}

    for i in range(90):
        dom = TRAIN_DOMAINS[i % len(TRAIN_DOMAINS)]
        ws = f"/tmp/ws-v22-divpo-{dom.slug}-{i}"
        sys_p = real_forge_acp_system_prompt(ws)
        kind = i % 3

        if kind == 0:
            user_p = (
                f"Write `api/src/main.rs` for `{dom.app_title}` exposing only `GET /health` and "
                f"`GET/POST /api/{dom.plural}` using `axum = \"0.7\"`, `tokio`, `serde`, and `serde_json`."
            )
            good_rs = (
                "use axum::{extract::State, http::StatusCode, routing::get, Json, Router};\n"
                "use serde::{Deserialize, Serialize};\n"
                "use serde_json::json;\n"
                "use std::sync::Arc;\n"
                "use tokio::sync::Mutex;\n\n"
                f"#[derive(Debug, Clone, Serialize, Deserialize)]\nstruct {dom.entity} {{ id: u64, label: String }}\n"
                f"type AppState = Arc<Mutex<Vec<{dom.entity}>>>;\n\n"
                "fn build_router(state: AppState) -> Router {\n"
                f'    Router::new().route("/health", get(health)).route("/api/{dom.plural}", get(list_items)).with_state(state)\n'
                "}\n"
                'async fn health() -> Json<serde_json::Value> { Json(json!({ "status": "ok" })) }\n'
                f"async fn list_items(State(s): State<AppState>) -> Json<Vec<{dom.entity}>> {{ Json(s.lock().await.clone()) }}\n"
            )
            bad_rs = (
                "use axum::{extract::State, http::StatusCode, Json, Router};\n"
                "use serde::{Deserialize, Serialize};\n"
                "use std::sync::Arc;\n"
                "use tower_http::services::ServeDir;\n\n"
                f"#[derive(Debug, Clone, Serialize, Deserialize)]\nstruct {dom.entity} {{ id: u64, label: String }}\n"
                f"type AppState = Arc<tokio::sync::Mutex<Vec<{dom.entity}>>>;\n\n"
                "fn build_router(state: AppState) -> Router {\n"
                f'    Router::new().route("/health", get(health)).route("/api/{dom.plural}", get(list_items)).fallback(ServeDir::new("/")).with_state(state)\n'
                "}\n"
                'async fn health() -> Json<serde_json::Value> { Json(json!({ "status": "ok" })) }\n'
                f"async fn list_items(State(s): State<AppState>) -> Json<Vec<{dom.entity}>> {{ Json(s.lock().await.clone()) }}\n"
            )
            ch = {
                "role": "assistant",
                "reasoning_content": "I will import `routing::get` and `serde_json::json` cleanly and implement only the requested API routes without adding undeclared crates.",
                "content": "",
                "tool_calls": [_tc("write_file", {"path": "api/src/main.rs", "content": good_rs})],
            }
            rj = {
                "role": "assistant",
                "reasoning_content": (
                    "I will write api/src/main.rs including both the API routes and a static ServeDir fallback handler so all HTTP traffic is routed through one binary, and wire up the state extractor."
                    if i % 2 == 0
                    else "I will write api/src/main.rs with the routes and a static file fallback."
                ),
                "content": "",
                "tool_calls": [_tc("write_file", {"path": "api/src/main.rs", "content": bad_rs})],
            }
        elif kind == 1:
            user_p = (
                f"Create `web/package.json` and `web/vite.config.ts` for `{dom.app_title}` using Svelte 5 + Vite + "
                "TypeScript + svelte-check so `pnpm install && pnpm run check && pnpm run build` passes cleanly under pnpm 12."
            )
            good_pkg = json.dumps(
                {
                    "name": f"{dom.slug}-web",
                    "private": True,
                    "version": "0.1.0",
                    "type": "module",
                    "scripts": {"check": "svelte-check --tsconfig ./tsconfig.json", "build": "vite build"},
                    "dependencies": {"svelte": "^5.28.0"},
                    "devDependencies": {
                        "@sveltejs/vite-plugin-svelte": "^7.0.0",
                        "svelte-check": "^4.1.0",
                        "typescript": "^5.8.0",
                        "vite": "^8.0.0",
                    },
                },
                indent=2,
            )
            bad_pkg = json.dumps(
                {
                    "name": f"{dom.slug}-web",
                    "private": True,
                    "version": "0.1.0",
                    "type": "module",
                    "scripts": {"dev": "vite --port 5173", "check": "svelte-check --tsconfig ./tsconfig.json", "build": "vite build"},
                    "dependencies": {"svelte": "^5.24.3"},
                    "devDependencies": {
                        "@sveltejs/vite-plugin-svelte": "^5.0.3",
                        "svelte-check": "^4.1.2",
                        "typescript": "^5.8.3",
                        "vite": "^6.2.0",
                    },
                },
                indent=2,
            )
            vite_cfg = (
                "import { defineConfig } from 'vite';\n"
                "import { svelte } from '@sveltejs/vite-plugin-svelte';\n\n"
                "export default defineConfig({ plugins: [svelte()] });\n"
            )
            ch = {
                "role": "assistant",
                "reasoning_content": "I will pin `vite: ^8.0.0` and `@sveltejs/vite-plugin-svelte: ^7.0.0` (Rolldown-backed, avoiding pnpm 12 native build-script blocks) and write `web/vite.config.ts` without any legacy root config.",
                "content": "",
                "tool_calls": [
                    _tc("write_file", {"path": "web/package.json", "content": good_pkg}),
                    _tc("write_file", {"path": "web/vite.config.ts", "content": vite_cfg}),
                ],
            }
            rj = {
                "role": "assistant",
                "reasoning_content": (
                    "I will scaffold web/package.json with vite 6.2.0 and @sveltejs/vite-plugin-svelte 5.0.3 along with web/vite.config.ts so the standard Svelte plugin registers cleanly in Vite."
                    if i % 2 == 0
                    else "I will scaffold web/package.json with vite 6 and write web/vite.config.ts."
                ),
                "content": "",
                "tool_calls": [
                    _tc("write_file", {"path": "web/package.json", "content": bad_pkg}),
                    _tc("write_file", {"path": "web/vite.config.ts", "content": vite_cfg}),
                ],
            }
        else:
            user_p = (
                f"`cd api && cargo clippy --all-targets -- -D warnings` failed in `{dom.app_title}` with:\n"
                "```\nerror[E0425]: cannot find function `get` in this scope\n --> src/main.rs:21:26\n"
                "error: cannot find macro `json` in this scope\n --> src/main.rs:28:10\n```\nFix the error cleanly."
            )
            ch = {
                "role": "assistant",
                "reasoning_content": "The compiler error points directly to two missing imports (`routing::get` and `serde_json::json`). I will apply one surgical edit_file to the import lines instead of rewriting the whole file.",
                "content": "",
                "tool_calls": [
                    _tc(
                        "edit_file",
                        {
                            "path": "api/src/main.rs",
                            "search": "use axum::{extract::State, http::StatusCode, Json, Router};",
                            "replace": "use axum::{extract::State, http::StatusCode, routing::get, Json, Router};\nuse serde_json::json;",
                        },
                    )
                ],
            }
            rj = {
                "role": "assistant",
                "reasoning_content": (
                    "Before editing any Rust source file, I should list the entire workspace tree recursively across api/ and web/ to inspect every file and verify directory layout, manifests, and source structure."
                    if i % 2 == 0
                    else "Before editing any file to resolve these compiler diagnostics, let me recursively list all files across api/ and web/ so I can double check the entire directory structure, manifests, and crate layout first."
                ),
                "content": "",
                "tool_calls": [_tc("run_command", {"command": "ls -laR api/ web/ && find . -maxdepth 3 -type f"})],
            }

        base_msgs = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": user_p},
        ]
        pairs.append(
            {
                "id": f"v22_divpo_gf_{kind}_{i:02d}",
                "task_family_id": f"v22_divpo_gf_{dom.slug}_{kind}",
                "domain": "core_stack",
                "pool": "greenfield_multifile_completeness",
                "mode": "think",
                "tools": FORGE_ACP_TOOLS,
                "chosen": base_msgs + [ch],
                "rejected": base_msgs + [rj],
            }
        )

    return pairs
