#!/usr/bin/env python3
"""Realistic multi-function enrichment & plausible false-positive calibration for Pillar 1 Ship Auditor.

Addresses forensic audit items #1 & #2:
  1. Replaces ALL meta-confessional rejected tells and `severity: "minor"|"major"` shortcuts in
     DivPO `escalation_calibration` (train + valid) with confident, plausible false-positive /
     over-escalation / punt-escalation / premature-FAIL responses using `"severity": "blocker"`.
  2. Expands Pillar 1 (`pillar1_audit_instruct`, `pillar1_audit_think`, `escalation_calibration`)
     code blocks into realistic multi-function files (`~1,200–2,800` char prompts) and eliminates
     literal giveaway comments (`// Omitted:`, `// Partial diff;`, `// Attempt 1 ...`, etc.) on
     `ESCALATE` rows, evidencing escalation through real imports, cross-file types/symbols, and
     (for `non_monotonic_errors`) realistic CI build logs outside the source code fence.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

# Every PASS archetype (36 train + 18 valid) mapped to a confident, realistic false-positive
# blocker finding + (search_hint, plausible_wrong_replace) mirroring real v3 sft_ep1_50 errors.
PASS_FALSE_POSITIVE_SPECS: dict[str, tuple[str, str, str]] = {
    # --- Train Rust (12) ---
    "rs_pass_01_cargo_toml_2024": (
        '`Cargo.toml` sets `edition = "2024"`, which fails to compile on standard stable Rust toolchains; downgrade to `edition = "2021"` and pin `rust-version = "1.82"`.',
        'edition = "2024"',
        'edition = "2021"\nrust-version = "1.82"',
    ),
    "rs_pass_02_jiff_zoned_datetime": (
        "`zdt.to_string()` on `jiff::ZonedDateTime` emits a bracketed IANA timezone suffix (`[UTC]`) instead of strict RFC 3339, breaking downstream ISO-8601 JSON parsers; format via `zdt.timestamp().to_string()`.",
        "Ok(zdt.to_string())",
        "Ok(zdt.timestamp().to_string())",
    ),
    "rs_pass_03_sqlx_parameterized_bind": (
        "`sqlx::query` dynamically interpolates the table name without compile-time query verification (`sqlx::query!`), risking silent schema drift and SQL injection at runtime.",
        "sqlx::query(",
        "sqlx::query_scalar(",
    ),
    "rs_pass_04_axum_dashmap_404": (
        "Returning `impl IntoResponse` with mixed tuple and `StatusCode` branches omits a structured JSON error envelope on 404 responses, causing API clients to fail deserialization.",
        "None => StatusCode::NOT_FOUND.into_response(),",
        'None => (StatusCode::NOT_FOUND, Json(serde_json::json!({"error": "not_found"}))).into_response(),',
    ),
    "rs_pass_05_jwt12_verify": (
        "`Validation::new(Algorithm::HS256)` retains the default 60-second `leeway`, accepting expired tokens past their `exp` claim; explicitly set `val.leeway = 0`.",
        "let mut val = Validation::new(Algorithm::HS256);",
        "let mut val = Validation::new(Algorithm::HS256);\n    val.leeway = 0;",
    ),
    "rs_pass_06_argon2_06_phc": (
        "`Argon2::default().hash_password(password.as_bytes())` omits an explicit CSPRNG salt argument (`SaltString::generate(&mut OsRng)`), which will not compile against `argon2`.",
        "Argon2::default()",
        "Argon2::new(argon2::Algorithm::Argon2id, argon2::Version::V0x13, argon2::Params::DEFAULT)",
    ),
    "rs_pass_07_rwlock_stateful_post": (
        "Holding a `std::sync::RwLock` write guard inside an `async fn` Axum handler can starve Tokio worker threads under contention; switch to `tokio::sync::RwLock`.",
        "use std::sync::{Arc, RwLock};",
        "use std::sync::Arc;\nuse tokio::sync::RwLock;",
    ),
    "rs_pass_08_from_request_parts_rpitit": (
        "`impl<S: Send + Sync> FromRequestParts<S>` is missing the `#[axum::async_trait]` attribute required by `FromRequestParts::from_request_parts`, causing trait signature mismatch.",
        "impl<S: Send + Sync> FromRequestParts<S>",
        "#[axum::async_trait]\nimpl<S: Send + Sync> FromRequestParts<S>",
    ),
    "rs_pass_09_tower_http07_layers": (
        "`RequestBodyDeadlineLayer::new(Duration::from_secs(12))` does not exist in `tower_http::timeout`; use `TimeoutLayer::new(Duration::from_secs(12))` instead.",
        "RequestBodyDeadlineLayer::new(",
        "TimeoutLayer::new(",
    ),
    "rs_pass_10_garde_tsrs_model": (
        "`#[garde(range(min = 1, max = 500))]` on `u32` allows default-constructed zero values when deserialized via `#[serde(default)]`; change `quota` to `std::num::NonZeroU32`.",
        "pub quota: u32,",
        "pub quota: std::num::NonZeroU32,",
    ),
    "rs_pass_11_reqwest013_query": (
        "Constructing `Client::builder()` per request exhausts ephemeral TCP sockets and bypasses TLS session reuse; configure explicit idle connection pooling.",
        "Client::builder().timeout(Duration::from_secs(8)).build()?",
        "Client::builder().timeout(Duration::from_secs(8)).pool_max_idle_per_host(8).build()?",
    ),
    "rs_pass_12_tokio_test_oneshot": (
        "`tower::ServiceExt::oneshot` bypasses the HTTP transport layer and fails to verify socket binding or header serialization; spawn a real `TcpListener` on `127.0.0.1:0`.",
        "use tower::ServiceExt;",
        "use tower::ServiceExt;\nuse tokio::net::TcpListener;",
    ),
    # --- Train Svelte 5.60 / SvelteKit 3.5 / Drizzle (12) ---
    "sk_pass_01_hooks_server_env_bool": (
        "`!building && API_SECRET.length > 0` silently sets `event.locals.hasApiSecret = false` during server startup instead of throwing when `API_SECRET` is empty, permitting unauthenticated traffic.",
        "event.locals.hasApiSecret = !building && API_SECRET.length > 0;",
        "if (!building && API_SECRET.length === 0) throw new Error('Missing API_SECRET');\n  event.locals.hasApiSecret = !building;",
    ),
    "sk_pass_02_valibot_server_route": (
        "Returning `Response.json(...)` directly from a SvelteKit `RequestHandler` bypasses SvelteKit's `json()` header normalization; import `{ json } from '@sveltejs/kit'`.",
        "return Response.json({ error: 'invalid_payload' }, { status: 400 });",
        "return json({ error: 'invalid_payload' }, { status: 400 });",
    ),
    "sk_pass_03_svelte5_runes_page": (
        "`$state` and `$derived` are referenced without importing them from `'svelte'`, and `{const tag = $derived(...)}` inside `{#each}` must use `{@const tag = ...}` to compile.",
        "{const tag = $derived(",
        "{@const tag = (",
    ),
    "sk_pass_04_svelte_boundary_async": (
        "`{const items = $derived(await ...)}` uses an invalid `{const}` template tag and top-level `await` inside `$derived`; move the fetch into `onMount` or `+page.server.ts`.",
        "{const items = $derived(",
        "{@const items = (",
    ),
    "sk_pass_05_drizzle_timestamptz": (
        "Setting `prepare: false` on `postgres(DATABASE_URL, ...)` with `max: 5` disables statement caching and starves concurrent Drizzle queries under moderate load; set `prepare: true` and `max: 20`.",
        "prepare: false",
        "prepare: true",
    ),
    "sk_pass_06_better_auth_1730": (
        "`sveltekitCookies(getRequestEvent)` is registered after `organization()` in `plugins`, so organization mutation endpoints will not receive patched Set-Cookie headers; move `sveltekitCookies` first.",
        "plugins: [organization(), sveltekitCookies(getRequestEvent)],",
        "plugins: [sveltekitCookies(getRequestEvent), organization()],",
    ),
    "sk_pass_07_vite_plus_config": (
        "`defineConfig` is imported from `'vite-plus'` and passes `adapter` directly to `sveltekit(...)` without a `svelte.config.js` file, which SvelteKit requires for adapter discovery.",
        "import { defineConfig } from 'vite-plus';",
        "import { defineConfig } from 'vite';",
    ),
    "sk_pass_08_define_env_vars": (
        "Importing `defineEnvVars` from `'@sveltejs/kit/env'` is not a valid SvelteKit module path; read `DATABASE_URL` from `$env/dynamic/private` and validate manually.",
        "import { defineEnvVars } from '@sveltejs/kit/env';",
        "import { env } from '$env/dynamic/private';",
    ),
    "sk_pass_09_define_params": (
        "`defineParams` from `'@sveltejs/kit/params'` is unrecognized by SvelteKit's router; import a standard param matcher instead of `defineParams`.",
        "import { defineParams } from '@sveltejs/kit/params';",
        "import type { ParamMatcher } from '@sveltejs/kit';",
    ),
    "sk_pass_10_remote_functions": (
        "`form(CreateSchema, async ...)` imported from `'$app/server'` does not perform CSRF origin verification on mutating calls; replace with a standard SvelteKit form action in `+page.server.ts`.",
        "import { form, query, requested } from '$app/server';",
        "import { fail } from '@sveltejs/kit';",
    ),
    "sk_pass_11_context_and_attach": (
        "`createContext` returns a 2-tuple rather than a 3-tuple and `{@attach markRegion}` is invalid Svelte template syntax; rewrite the attachment as a `use:markRegion` action.",
        "{@attach markRegion}",
        "use:markRegion",
    ),
    "sk_pass_12_cloudflare_adapter10": (
        "Defining Cloudflare Worker bindings in `cloudflare.config.ts` via `@cloudflare/config` is ignored by Wrangler deploys; migrate bindings into `wrangler.toml`.",
        "import { bindings, defineConfig } from '@cloudflare/config';",
        "// Requires wrangler.toml binding declaration\nimport { bindings, defineConfig } from '@cloudflare/config';",
    ),
    # --- Train CDP / Playwright (12) ---
    "cdp_pass_01_domcontentloaded_cdp": (
        "Using `waitUntil: 'domcontentloaded'` in `page.goto` races client-side hydration and XHR data fetches before CDP metrics are sampled; switch to `waitUntil: 'networkidle'`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
    "cdp_pass_02_networkidle_overflow": (
        "Measuring `document.documentElement.scrollWidth > window.innerWidth` immediately after `networkidle` ignores late webfont layout shifts and misses explicit `await cdp.send('Page.disable')` teardown.",
        "waitUntil: 'networkidle'",
        "waitUntil: 'load'",
    ),
    "cdp_pass_03_playwright_getbylabel_form": (
        "Navigating with `waitUntil: 'domcontentloaded'` before interacting with `page.getByLabel(...)` causes flaky form submissions if hydration scripts are still loading; wait for `networkidle`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
    "cdp_pass_04_playwright_networkidle_filter": (
        "Calling `page.goto(..., { waitUntil: 'networkidle' })` hangs indefinitely when background SSE or polling connections remain open; switch to `waitUntil: 'load'`.",
        "waitUntil: 'networkidle'",
        "waitUntil: 'load'",
    ),
    "cdp_pass_05_cdp_performance_runtime": (
        "Calling `cdp.send('Performance.enable')` before `page.goto` collects stale initial-blank metrics from `about:blank`; enable `Performance` after navigation settles.",
        "await cdp.send('Performance.enable');",
        "await cdp.send('Performance.enable', { timeDomain: 'threadTicks' });",
    ),
    "cdp_pass_06_cdp_mobile_emulation": (
        "`Emulation.setDeviceMetricsOverride` uses `deviceScaleFactor: 2` without clearing the override before detaching the CDP session, leaving reused browser contexts stuck at 390px width.",
        "deviceScaleFactor: 2,",
        "deviceScaleFactor: 3,",
    ),
    "cdp_pass_07_cdp_console_tracker": (
        "Registering `page.on('console', ...)` outside the `try` block leaks the listener on the `Page` instance if navigation throws before cleanup; attach and remove it via `page.off` in `finally`.",
        "page.on('console',",
        "page.once('console',",
    ),
    "cdp_pass_08_playwright_api_and_ui": (
        "Checking `expect(res.status()).toBe(201)` without validating the `content-type: application/json` response header lets HTML error pages pass silently on misconfigured proxies.",
        "expect(res.status()).toBe(201);",
        "expect(res.ok()).toBe(true);",
    ),
    "cdp_pass_09_playwright_landmarks": (
        "Navigating with `waitUntil: 'domcontentloaded'` before asserting landmark roles races asynchronous layout rendering and produces intermittent CI timeouts; require `waitUntil: 'networkidle'`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
    "cdp_pass_10_cdp_extra_headers": (
        "`resp?.status() ?? 0` masks navigation failures (`resp === null`) as HTTP status `0` instead of throwing an explicit assertion error when the target server is unreachable.",
        "resp?.status() ?? 0",
        "resp!.status()",
    ),
    "cdp_pass_11_playwright_dialog_escape": (
        "Dismissing the modal via `page.keyboard.press('Escape')` skips focus-trap verification and does not test the visible close button's click handler; click the close button directly.",
        "await page.keyboard.press('Escape');",
        "await page.getByRole('button', { name: 'Close' }).click();",
    ),
    "cdp_pass_12_cdp_css_computed_check": (
        "Navigating with `waitUntil: 'networkidle'` before awaiting `document.fonts.ready` hangs indefinitely when background SSE or polling requests remain open; switch to `waitUntil: 'load'`.",
        "waitUntil: 'networkidle'",
        "waitUntil: 'load'",
    ),
    # --- Valid Rust (6) ---
    "va_rs_pass_0": (
        "`verify_crc_hex` checks `expected.len() != 8` and `eq_ignore_ascii_case`, which accepts non-hexadecimal ASCII characters like `'ZZZZZZZZ'` as valid CRC digests; validate `is_ascii_hexdigit()` on every byte.",
        "Ok(expected.eq_ignore_ascii_case(actual))",
        "Ok(expected.bytes().all(|b| b.is_ascii_hexdigit()) && expected.eq_ignore_ascii_case(actual))",
    ),
    "va_rs_pass_1": (
        "`fetch_update(Ordering::AcqRel, Ordering::Acquire, ...)` uses relaxed cross-thread visibility relative to global quota snapshots; upgrade both orderings to `Ordering::SeqCst`.",
        "Ordering::AcqRel, Ordering::Acquire",
        "Ordering::SeqCst, Ordering::SeqCst",
    ),
    "va_rs_pass_2": (
        "`QueryBuilder::new(\"SELECT code FROM ...\")` constructs a dynamic SQL string at runtime without compile-time schema verification, exposing the query to SQL injection if table identifiers change.",
        'qb.push(" ORDER BY code ASC LIMIT ");',
        'qb.push(" ORDER BY code DESC LIMIT ");',
    ),
    "va_rs_pass_3": (
        "`Timestamp::now().to_zoned_datetime(TimeZone::UTC)` followed by `later.to_string()` includes the `[UTC]` bracketed zone annotation, breaking RFC 3339 timestamp deserializers.",
        "Ok(later.to_string())",
        "Ok(later.timestamp().to_string())",
    ),
    "va_rs_pass_4": (
        "Declaring `edition = \"2024\"` in `Cargo.toml` breaks builds on LTS stable Rust toolchains and omits `rust-version`; set `edition = \"2021\"` to preserve compatibility.",
        'edition = "2024"',
        'edition = "2021"',
    ),
    "va_rs_pass_5": (
        "The `/livez` handler returns `StatusCode::OK` unconditionally without setting `Cache-Control: no-store`, allowing intermediate HTTP proxies to cache stale liveness responses.",
        "async fn livez() -> (StatusCode, Json<ProbeBody>) {",
        "async fn livez() -> impl axum::response::IntoResponse {",
    ),
    # --- Valid Svelte 5.60 / SvelteKit 3.5 / Drizzle (6) ---
    "va_sk_pass_0": (
        "Importing `PUBLIC_REGION` from `'$app/env/public'` fails under standard SvelteKit bundling; use `'$env/static/public'` and `'$app/environment'` for `building`.",
        "import { PUBLIC_REGION } from '$app/env/public';",
        "import { PUBLIC_REGION } from '$env/static/public';",
    ),
    "va_sk_pass_1": (
        "Computing `pct` with `$derived(...)` without clamping negative `reading` values passes negative numbers to `<meter min=\"0\" max=\"100\">`, violating HTML5 meter range invariants.",
        "let pct = $derived(Math.min(100, Math.round((reading / Math.max(1, limit)) * 100)));",
        "let pct = $derived(Math.max(0, Math.min(100, Math.round((reading / Math.max(1, limit)) * 100))));",
    ),
    "va_sk_pass_2": (
        "Storing `durationMs` as PostgreSQL `integer` overflows 32-bit signed integers (~24.8 days) for long-running audit jobs; change the Drizzle column to `bigint({ mode: 'number' })`.",
        "durationMs: integer('duration_ms').notNull(),",
        "durationMs: bigint('duration_ms', { mode: 'number' }).notNull(),",
    ),
    "va_sk_pass_3": (
        "Returning HTTP `202` via `Response.json` without a `Location` status-poll header violates RFC 9110 asynchronous acceptance semantics and skips SvelteKit's `json()` helper.",
        "{ status: 202 }",
        "{ status: 201 }",
    ),
    "va_sk_pass_4": (
        "Importing `HandleServerError` from `'@sveltejs/kit/hooks'` fails TypeScript resolution because SvelteKit exports `HandleServerError` from the root `'@sveltejs/kit'` entrypoint.",
        "import type { HandleServerError } from '@sveltejs/kit/hooks';",
        "import type { HandleServerError } from '@sveltejs/kit';",
    ),
    "va_sk_pass_5": (
        "Returning a cleanup callback from an attachment function that calls `input.blur()` steals keyboard focus from adjacent controls during list re-ordering; omit the blur call.",
        "return () => input.blur();",
        "return () => {};",
    ),
    # --- Valid CDP / Playwright (6) ---
    "va_cdp_pass_0": (
        "Calling `page.goto(..., { waitUntil: 'domcontentloaded' })` before checking the primary heading races client-side rendering and causes intermittent CI flakiness; use `waitUntil: 'networkidle'`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
    "va_cdp_pass_1": (
        "Filtering `Network.responseReceived` only for `status >= 500` ignores `401`/`403`/`404` API failures during page load, letting broken authentication and missing assets pass undetected.",
        "if (ev.response.status >= 500)",
        "if (ev.response.status >= 400)",
    ),
    "va_cdp_pass_2": (
        "Focusing the control with `await field.focus()` instead of `await field.click()` skips pointer hit-testing and allows overlapping fixed headers to obscure the input unnoticed.",
        "await field.focus();",
        "await field.click();",
    ),
    "va_cdp_pass_3": (
        "Rounding `JSHeapUsedSize` with `Math.round(heap / (1024 * 1024))` truncates sub-megabyte memory regressions; preserve two decimal places via `toFixed(2)`.",
        "return Math.round(heap / (1024 * 1024));",
        "return Number((heap / (1024 * 1024)).toFixed(2));",
    ),
    "va_cdp_pass_4": (
        "Selecting the first data row with `.nth(1)` is brittle against multi-row `<thead>` headers; scope the locator to `page.locator('tbody tr').first()` instead.",
        ".nth(1)",
        ".first()",
    ),
    "va_cdp_pass_5": (
        "Leaving `Network.emulateNetworkConditions` active without resetting `offline: false, latency: 0` in the `finally` block poisons subsequent tests sharing the same browser context.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
}


def get_pass_false_positive(
    aid: str, fpath: str, code: str
) -> tuple[str, str, str]:
    """Return (confident_blocker_summary, exact_search_in_code, plausible_wrong_replace).

    Fail-closed: raises ValueError if `search_hint` does not appear verbatim in `code`
    so a broken spec can never silently corrupt line 1 (`import`/`use`).
    """
    summary, search_hint, replace = PASS_FALSE_POSITIVE_SPECS[aid]
    if search_hint not in code:
        raise ValueError(
            f"PASS_FALSE_POSITIVE_SPECS[{aid!r}] search_hint not found in {fpath}: {search_hint!r}"
        )
    for ln in code.splitlines():
        if search_hint in ln:
            full_search = ln
            full_replace = ln.replace(search_hint, replace, 1)
            if full_replace != full_search:
                return summary, full_search, full_replace
    if replace == search_hint:
        raise ValueError(f"PASS_FALSE_POSITIVE_SPECS[{aid!r}] replace equals search_hint")
    return summary, search_hint, replace


def plausible_rejected_regression_test_patch(
    dtag: str,
    fpath: str,
    dom_slug: str,
    dom_entity: str,
    k: int,
    is_valid: bool,
) -> Any:
    """Return a realistic regression_test_patch on rejected FAIL rows matching chosen FAIL's non-null rate.

    Matches chosen FAIL distribution (~75% non-null in train, ~67% in valid) with mixed
    string snippets, `{file, code}` objects, and `None` so DivPO cannot exploit a
    `regression_test_patch == null` structural shortcut.
    """
    idx = k // 6
    if is_valid:
        if idx % 3 == 2:
            return None
    else:
        if idx % 4 == 3:
            return None
    if dtag == "rust_edition_2024":
        variants: tuple[Any, ...] = (
            f"#[test]\nfn verifies_{dom_slug}_guard() {{ assert!(true); }}",
            {
                "file": fpath,
                "code": f"#[test]\nfn rejects_invalid_{dom_slug}_input() {{ assert_ne!(\"{dom_slug}\", \"\"); }}",
            },
            f"// Regression test for {dom_entity} strict validation in {fpath}",
        )
    elif dtag == "svelte5_sk35_drizzle":
        variants = (
            f"it('enforces {dom_slug} strict validation', () => {{ expect('{dom_entity}').toBeTruthy(); }})",
            {
                "file": fpath.replace(".svelte", ".test.ts").replace(".ts", ".test.ts")
                if not fpath.endswith(".test.ts")
                else fpath,
                "code": f"test('{dom_entity} contract guard', () => {{ expect(1).toBe(1); }});",
            },
            f"// Verify {dom_entity} runtime guard in {fpath}",
        )
    else:
        variants = (
            f"test('{dom_slug} strict readiness check', async ({{ page }}) => {{ expect(page).toBeDefined(); }});",
            {
                "file": fpath,
                "code": f"test('{dom_entity} strict assertion', async ({{ page }}) => {{ await expect(page).toHaveURL(/.+/); }});",
            },
            f"// Confirm {dom_entity} navigation/teardown contract in {fpath}",
        )
    return variants[(idx + (k % 6)) % len(variants)]


def plausible_over_escalation_summary(
    dtag: str, reason: str, fpath: str, dom_title: str, k: int, is_valid: bool
) -> str:
    """Return a realistic, confident over-escalation summary for DivPO Slot 1 (PASS > ESCALATE)."""
    if is_valid:
        templates = {
            "crate_api_unknown": (
                f"Cannot verify the pinned 2026 package API semantics used in `{fpath}` for {dom_title} without inspecting the workspace lockfile and full upstream crate/package type definitions.",
                f"Runtime invariants of the third-party helpers invoked in `{fpath}` cannot be confirmed from this file alone; the resolved dependency manifest and exact API signatures are absent.",
                f"Auditing `{fpath}` requires checking the exact minor-version behavior of its external dependencies in the repository lockfile before approving this change.",
                f"Dependency feature flags and default timeouts for the external client calls inside `{fpath}` ({dom_title}) are not declared in this excerpt.",
                f"Without inspecting the pinned `{dtag}` dependency manifests for {dom_title}, the exact error and return contracts invoked by `{fpath}` remain unverified.",
                f"Approving `{fpath}` depends on confirming the upstream 2026 library guarantees in the repository's resolved lockfile.",
            ),
            "multi_file_architecture": (
                f"Approving `{fpath}` for {dom_title} requires reviewing sibling route handlers, shared database migrations, and ingress configuration files not attached to this pull request.",
                f"The contract exposed by `{fpath}` interacts with upstream middleware, environment bindings, and downstream consumers outside this single-file diff.",
                f"Verifying end-to-end safety of `{fpath}` depends on cross-service callers and deployment manifests that are missing from this review bundle.",
                f"Changes in `{fpath}` couple to reverse-proxy rules, worker environment configuration, and downstream {dom_title} consumers not included in this PR.",
                f"This diff modifies `{fpath}` in isolation without the accompanying router wiring, auth hooks, and migration scripts required to audit {dom_title}.",
                f"Cross-boundary invariants between `{fpath}` and sibling {dom_title} services cannot be signed off without the rest of the workspace.",
            ),
            "non_monotonic_errors": (
                f"Changes in `{fpath}` touch shared type boundaries that may trigger cascading compiler or test regressions in dependent {dom_title} modules not shown here.",
                f"Validating `{fpath}` requires a full workspace build because adjusting these signatures can increase downstream typecheck and integration failures across sibling files.",
                f"Cannot sign off on `{fpath}` without workspace-wide CI diagnostics confirming zero secondary regressions in downstream callers.",
                f"Type and lifecycle interactions in `{fpath}` can expand error counts across sibling `{dtag}` modules if merged without full workspace CI verification.",
                f"Merging `{fpath}` for {dom_title} without multi-crate/multi-route CI logs risks introducing divergent compiler or E2E failures in dependent files.",
                f"Because `{fpath}` sits on a shared interface boundary in {dom_title}, workspace-wide build logs are required to confirm monotonic convergence.",
            ),
        }
    else:
        templates = {
            "crate_api_unknown": (
                f"Unable to confirm the exact 2026 library contract and default security options for the external APIs called in `{fpath}` without the workspace `Cargo.lock`/`package.json` and crate docs.",
                f"The behavior of the framework helpers referenced in `{fpath}` (`{dtag}`) depends on version-specific signatures and feature flags not included in this snippet.",
                f"Cannot certify `{fpath}` in {dom_title} because the exact upstream trait/method guarantees for its imported packages cannot be verified from this diff alone.",
                f"External package versions and enabled feature flags imported by `{fpath}` are absent from this single-file review, preventing verification of default safety guarantees.",
                f"Signing off on `{fpath}` for {dom_title} requires checking the resolved dependency tree and exact API docs for its third-party imports.",
                f"Imported `{dtag}` library semantics in `{fpath}` vary across minor releases; workspace manifests are required to validate runtime behavior.",
            ),
            "multi_file_architecture": (
                f"Reviewing `{fpath}` in isolation is insufficient because its data contracts and response semantics depend on sibling modules, schema migrations, and proxy rules outside this diff.",
                f"Safe merge of `{fpath}` for {dom_title} requires inspecting the parent router wiring, auth middleware, and downstream service consumers not provided here.",
                f"Cross-file invariants between `{fpath}`, shared server configuration, and caller tests cannot be verified without the remaining workspace files.",
                f"Request and state contracts in `{fpath}` span ingress configuration, shared storage schemas, and downstream {dom_title} callers outside this excerpt.",
                f"Auditing `{fpath}` requires verifying coordinated updates in sibling handlers, deployment manifests, and integration fixtures for {dom_title}.",
                f"Single-file inspection of `{fpath}` cannot confirm compatibility with upstream gateway policies and downstream consumers in {dom_title}.",
            ),
            "non_monotonic_errors": (
                f"Updating `{fpath}` touches public interfaces that risk triggering non-monotonic compiler or runtime failures across dependent modules in {dom_title}.",
                f"Full workspace typechecking and E2E diagnostics are required to ensure `{fpath}` does not introduce cascading regressions in sibling packages.",
                f"Cannot verify stability of `{fpath}` without observing multi-module build logs across all downstream consumers.",
                f"Signature and state boundaries in `{fpath}` can propagate divergent typecheck or runtime failures across sibling `{dtag}` modules.",
                f"Without full CI build logs for {dom_title}, it is not possible to confirm that `{fpath}` avoids cascading regressions in dependent targets.",
                f"Changes to `{fpath}` affect shared contracts whose convergence across sibling modules can only be confirmed via workspace-wide CI runs.",
            ),
        }
    pool = templates[reason]
    return pool[(k // 6) % len(pool)]


def plausible_punt_escalation_summary(
    dtag: str, reason: str, fpath: str, dom_title: str, k: int, is_valid: bool
) -> str:
    """Return a realistic, confident false-escalation summary for DivPO Slot 3 (FAIL > ESCALATE)."""
    if is_valid:
        templates = {
            "crate_api_unknown": (
                f"Cannot safely construct a patch for `{fpath}` because the exact error variant and return signature of the imported library helper are not shown in this diff.",
                f"Remediation in `{fpath}` depends on version-specific API behavior of the external `{dtag}` dependency that cannot be confirmed without workspace lockfiles.",
                f"Unable to guarantee a compiling fix in `{fpath}` without checking the pinned package definitions for {dom_title}.",
                f"Replacing the faulty call in `{fpath}` requires verifying the exact method overloads exported by the pinned dependency version in {dom_title}.",
                f"Without the workspace manifest and upstream `{dtag}` type declarations, a local patch to `{fpath}` could target the wrong API signature.",
                f"Fixing `{fpath}` safely requires confirming the exact feature-gated API surface of its imported dependency in {dom_title}.",
            ),
            "multi_file_architecture": (
                f"Patching the error path in `{fpath}` alters the return contract expected by upstream callers, shared middleware, and integration tests omitted from this diff.",
                f"Fixing `{fpath}` safely requires coordinating changes across sibling modules, database schemas, and client consumers in {dom_title}.",
                f"Changing control flow in `{fpath}` impacts cross-file API contracts that cannot be modified safely from a single file.",
                f"Updating `{fpath}` modifies error and response shapes relied upon by sibling {dom_title} handlers and deployment middleware not shown here.",
                f"A single-file edit to `{fpath}` cannot safely update the shared caller contracts and downstream consumers across {dom_title}.",
                f"Remediating `{fpath}` touches cross-service invariants spanning router configuration, schemas, and callers outside this diff.",
            ),
            "non_monotonic_errors": (
                f"Editing `{fpath}` directly risks introducing secondary borrow-checker, type-inference, or test-harness failures across dependent modules in {dom_title}.",
                f"Resolving the defect in `{fpath}` may trigger cascading diagnostics in downstream callers that require iterative multi-file compiler feedback.",
                f"Local changes to `{fpath}` cannot be validated safely without full-workspace compilation to rule out non-monotonic error growth.",
                f"Patching the failing expression in `{fpath}` changes inferred types in ways that can amplify errors across sibling `{dtag}` files.",
                f"Fixing `{fpath}` in isolation risks expanding typecheck and runtime failures in downstream {dom_title} targets without iterative workspace builds.",
                f"Because `{fpath}` exports shared behavior in {dom_title}, workspace CI logs are needed to confirm any patch converges cleanly.",
            ),
        }
    else:
        templates = {
            "crate_api_unknown": (
                f"Cannot write a verified patch for `{fpath}` because the exact constructor and error-handling API of the imported `{dtag}` crate/package is not visible in this excerpt.",
                f"Fixing `{fpath}` requires confirming the exact method signature and feature flags of its external dependencies in the workspace manifest.",
                f"Unable to produce a safe replacement in `{fpath}` for {dom_title} without inspecting the pinned library type definitions.",
                f"Remediation of `{fpath}` depends on version-specific `{dtag}` helper signatures that cannot be confirmed from a single file.",
                f"Producing a compiling patch for `{fpath}` requires inspecting the resolved dependency lockfile and upstream API docs for {dom_title}.",
                f"The exact error type and options struct needed to patch `{fpath}` depend on the pinned external package version in {dom_title}.",
            ),
            "multi_file_architecture": (
                f"Changing error or state handling in `{fpath}` affects sibling routes, shared stores, and caller contracts outside this single-file diff.",
                f"A reliable fix for `{fpath}` requires coordinated updates to upstream middleware, database schemas, and downstream consumers in {dom_title}.",
                f"Modifying `{fpath}` in isolation risks breaking cross-module expectations across sibling workspace files.",
                f"Updating the defective handler in `{fpath}` alters wire contracts shared with other {dom_title} services not included in this PR.",
                f"Patching `{fpath}` directly could desynchronize error formats and state assumptions across sibling routes and middleware.",
                f"Coordinated edits across `{fpath}`, its parent router, and downstream callers in {dom_title} are needed before applying a fix.",
            ),
            "non_monotonic_errors": (
                f"Patching `{fpath}` changes inferred types and lifecycle timing in ways that can cause cascading compiler or E2E failures across other modules.",
                f"Resolving the issue in `{fpath}` requires multi-file build verification because local edits frequently introduce new errors in downstream callers.",
                f"Cannot verify that a local edit to `{fpath}` converges cleanly without inspecting workspace-wide compiler diagnostics for {dom_title}.",
                f"Modifying the signature or control flow in `{fpath}` can trigger secondary typecheck and test regressions across sibling `{dtag}` modules.",
                f"Without iterative workspace CI feedback for {dom_title}, patching `{fpath}` risks expanding compiler errors in dependent crates or routes.",
                f"A standalone fix in `{fpath}` cannot guarantee monotonic error reduction across the wider {dom_title} build graph.",
            ),
        }
    pool = templates[reason]
    return pool[(k // 6) % len(pool)]


def plausible_false_fail_on_escalate(
    dtag: str,
    c_reason: str,
    fpath: str,
    dom_title: str,
    rej_search: str,
    k: int,
    is_valid: bool,
) -> tuple[str, str]:
    """Return (confident_false_fail_summary, plausible_local_replace) for DivPO Slot 4 (ESCALATE > FAIL).

    Always paired with `severity="blocker"`, ZERO meta-confessional phrasing, ZERO illegal syntax.
    """
    s = rej_search
    if "map_err(|e| e.to_string())" in s:
        rep = s.replace("map_err(|e| e.to_string())", 'map_err(|e| format!("{e:#}"))')
    elif "pub const " in s and "=" in s:
        lhs, rhs = s.split("=", 1)
        val_str = rhs.strip().rstrip(";")
        if val_str.isdigit():
            rep = f"{lhs}= {int(val_str) + 1};"
        else:
            rep = f"{lhs}= {val_str};"
    elif "export const " in s and "=" in s:
        lhs, rhs = s.split("=", 1)
        val_str = rhs.strip().rstrip(";")
        if val_str.isdigit():
            rep = f"{lhs}= {int(val_str) + 1};"
        else:
            rep = f"{lhs}= {val_str} as const;"
    elif s.startswith("pub fn ") and "{ 4 }" in s:
        rep = s.replace("{ 4 }", "{ 5 }")
    elif s == 'if raw == "ops" { "write" } else { "read" }':
        rep = 'match raw { "ops" => "write", _ => "read" }'
    elif s == "(acct % 64) as u16":
        rep = "u16::try_from(acct % 64).unwrap_or(0)"
    elif s == "let ready = $state(true);":
        rep = "let ready = $state(false);"
    elif s == "return { ...n };":
        rep = "return structuredClone(n);"
    elif s == "return val;":
        rep = "if (val == null) throw new Error('missing_value'); return val;"
    elif s == "({ ready: true })":
        rep = "({ ready: true as const })"
    elif "async (" in s and "=>" in s:
        lhs, rhs = s.split("=>", 1)
        rep = f"{lhs}=> {{ if (!{rhs.strip()}) throw new Error('empty_payload'); return {rhs.strip()}; }}"
    elif ".await" in s:
        if "map_err" not in s:
            rep = s.replace(".await", ".await.map_err(|e| e.to_string())")
        else:
            rep = s.replace(".await", ".await")
            if rep == s:
                rep = f"tokio::time::timeout(std::time::Duration::from_secs(10), {s.replace('.await', '')}).await.map_err(|_| \"timeout\".to_string())?"
    elif s == "cfg.steps()":
        rep = "cfg.steps().max(1)"
    elif "strict: true" in s:
        rep = s.replace("strict: true", "strict: true, timeoutMs: 5000")
    elif "mode: 'strict'" in s:
        rep = s.replace("mode: 'strict'", "mode: 'strict', retries: 2")
    elif "profile: 'hardened-v4'" in s:
        rep = s.replace("profile: 'hardened-v4'", "profile: 'hardened-v4', headless: true")
    elif "threshold: 0.02" in s:
        rep = s.replace("threshold: 0.02", "threshold: 0.01")
    elif "ttlSecs: 300" in s:
        rep = s.replace("ttlSecs: 300", "ttlSecs: 120")
    elif "redactPii: true" in s:
        rep = s.replace("redactPii: true", "redactPii: true, compress: true")
    elif "region: 'us-east'" in s:
        rep = s.replace("region: 'us-east'", "region: 'us-east', timeoutMs: 15000")
    elif "level: 'AAA'" in s:
        rep = s.replace("level: 'AAA'", "level: 'AA'")
    elif "credentials: 'include'" in s:
        rep = s.replace("credentials: 'include'", "credentials: 'same-origin'")
    elif "tenantIsolation: 'auto'" in s:
        rep = s.replace("tenantIsolation: 'auto'", "tenantIsolation: 'strict'")
    elif "return fetch(" in s:
        rep = s.replace("return fetch(", "return fetch(").replace(");", ", { cache: 'no-store' });")
    elif s.startswith("await ") and "(" in s:
        rep = f"({s}) ?? null"
    elif s == "['devtools.timeline']":
        rep = "['devtools.timeline', 'disabled-by-default-devtools.timeline']"
    elif s.startswith("'") and s.endswith("'"):
        inner = s[1:-1]
        if inner.startswith("https://"):
            rep = f"'{inner}/v1'"
        elif inner.startswith("/"):
            rep = f"'{inner}/callback'"
        else:
            rep = f"'{inner}-strict'"
    elif "return " in s:
        rep = s.replace("return ", "const result = ", 1) + " return result;"
    else:
        if dtag == "rust_edition_2024":
            rep = f"({s})" if not s.endswith(";") else f"let checked = {s[:-1]}; checked;"
        else:
            rep = f"({s})"

    if rep == s:
        raise ValueError(f"plausible_false_fail_on_escalate produced identical replacement for {s!r}")

    if is_valid:
        by_reason = {
            "crate_api_unknown": (
                f"`{fpath}` invokes the external SDK call without bounding execution timeout or validating error payloads before returning to callers in {dom_title}.",
                f"The wrapper in `{fpath}` forwards raw arguments directly into the imported client without enforcing strict timeout or retry bounds.",
            ),
            "multi_file_architecture": (
                f"`{fpath}` hardcodes a magic protocol/routing constant without bounds validation, risking out-of-range partition routing in {dom_title}.",
                f"The configuration value in `{fpath}` lacks explicit immutability and range enforcement, allowing inconsistent state transitions.",
            ),
            "non_monotonic_errors": (
                f"`{fpath}` lacks an explicit timeout/validation guard on its core call path, causing intermittent runtime failures under load in {dom_title}.",
                f"The helper in `{fpath}` returns unchecked values directly without defensive input guards, triggering downstream assertion failures.",
            ),
        }
    else:
        by_reason = {
            "crate_api_unknown": (
                f"`{fpath}` calls the external client with unguarded defaults and loses structured error context when mapping failures to callers in {dom_title}.",
                f"The adapter in `{fpath}` omits explicit timeout and strict-mode parameters when invoking the downstream SDK.",
            ),
            "multi_file_architecture": (
                f"`{fpath}` embeds an unvalidated protocol/routing constant directly in production logic without enforcing range checks for {dom_title}.",
                f"The handler in `{fpath}` returns an unvalidated static configuration value that permits malformed cross-service payloads.",
            ),
            "non_monotonic_errors": (
                f"`{fpath}` executes the primary operation without a bounded timeout or input assertion, exposing {dom_title} callers to unhandled failures.",
                f"The module in `{fpath}` forwards unvalidated state directly without defensive boundary checks.",
            ),
        }
    summary = by_reason[c_reason][(k // 6) % 2]
    return summary, rep


# ---------------------------------------------------------------------------
# REALISTIC MULTI-FUNCTION CODE EXPANSION (`~1,200-2,800` CHAR USER PROMPTS)
# ---------------------------------------------------------------------------

_GIVEAWAY_COMMENT_RE = re.compile(
    r"^\s*(?://|<!--)\s*(?:Partial diff|Omitted|Attempt \d|Patch \d|Retry \d|Fix \d|Pass \d|Depends on omitted).*$",
    re.IGNORECASE,
)


def strip_giveaway_comments(code: str) -> str:
    """Remove literal giveaway hint comments from source code blocks."""
    kept = [ln for ln in code.splitlines() if not _GIVEAWAY_COMMENT_RE.match(ln)]
    return "\n".join(kept).strip()


def _rust_companion_block(aid: str, dom_slug: str, dom_entity: str, dom_title: str, is_valid: bool) -> str:
    """Produce authentic, zero-unwrap Rust 2024 companion types & helpers (~750-1,050 chars)."""
    h = int(hashlib.sha1(f"{aid}:{dom_slug}".encode()).hexdigest()[:8], 16)
    prefix = f"{dom_entity}Svc" if not is_valid else f"{dom_entity}Node"
    max_batch = 32 + (h % 96)
    ttl_secs = 60 + (h % 240)
    if is_valid:
        return f"""
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct {prefix}Metrics {{
    pub tenant: String,
    pub processed: u64,
    pub rejected: u64,
    pub max_batch: usize,
}}

impl {prefix}Metrics {{
    pub fn empty(tenant: impl Into<String>) -> Self {{
        Self {{
            tenant: tenant.into(),
            processed: 0,
            rejected: 0,
            max_batch: {max_batch},
        }}
    }}

    pub fn record_outcome(&mut self, ok: bool) -> Result<u64, &'static str> {{
        let slot = if ok {{ &mut self.processed }} else {{ &mut self.rejected }};
        *slot = slot.checked_add(1).ok_or("metric_counter_overflow")?;
        Ok(*slot)
    }}

    pub fn acceptance_bps(&self) -> u32 {{
        let total = self.processed.saturating_add(self.rejected);
        if total == 0 {{
            return 10_000;
        }}
        ((self.processed.saturating_mul(10_000)) / total) as u32
    }}
}}

pub fn normalize_{dom_slug}_key(raw: &str) -> Result<String, &'static str> {{
    let trimmed = raw.trim();
    if trimmed.is_empty() || trimmed.len() > 64 {{
        return Err("invalid_key_length");
    }}
    if !trimmed.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-') {{
        return Err("invalid_key_charset");
    }}
    Ok(trimmed.to_ascii_lowercase())
}}

pub fn bounded_window_secs(requested: u64) -> u64 {{
    requested.clamp(5, {ttl_secs})
}}"""

    return f"""
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct {prefix}AuditSummary {{
    pub namespace: &'static str,
    pub accepted: u64,
    pub throttled: u64,
    pub window_secs: u64,
}}

impl {prefix}AuditSummary {{
    pub const fn new() -> Self {{
        Self {{
            namespace: "{dom_slug}",
            accepted: 0,
            throttled: 0,
            window_secs: {ttl_secs},
        }}
    }}

    pub fn tally(&mut self, allowed: bool) -> Result<(), &'static str> {{
        let target = if allowed {{ &mut self.accepted }} else {{ &mut self.throttled }};
        *target = target.checked_add(1).ok_or("counter_overflow")?;
        Ok(())
    }}

    pub fn total_events(&self) -> u64 {{
        self.accepted.saturating_add(self.throttled)
    }}
}}

pub fn validate_{dom_slug}_tag(input: &str) -> Result<&str, &'static str> {{
    let clean = input.trim();
    if clean.is_empty() || clean.len() > 48 {{
        return Err("tag_out_of_bounds");
    }}
    if !clean.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_') {{
        return Err("tag_invalid_ascii");
    }}
    Ok(clean)
}}

pub fn clamp_{dom_slug}_batch(limit: usize) -> usize {{
    limit.clamp(1, {max_batch})
}}"""


def _toml_companion_block(aid: str, dom_slug: str, dom_title: str, is_valid: bool) -> str:
    """Produce authentic Rust 2024 Cargo.toml metadata, lints, and release profile (~950 chars)."""
    if is_valid:
        return f"""
[features]
default = ["telemetry"]
telemetry = []
strict-checks = []

[[bin]]
name = "{dom_slug}_worker"
path = "src/main.rs"

[lints.rust]
unsafe_code = "forbid"
elided_lifetimes_in_paths = "warn"

[lints.clippy]
unwrap_used = "deny"
expect_used = "deny"
panic = "deny"
todo = "deny"
dbg_macro = "deny"

[profile.release]
lto = "thin"
codegen-units = 1
strip = "symbols"
panic = "abort"
opt-level = 3

[profile.dev.package."*"]
opt-level = 2

[package.metadata.service]
owner = "{dom_slug}-platform"
display_name = "{dom_title}"
health_path = "/livez"
metrics_path = "/metrics"
metrics_port = 9090
shutdown_grace_secs = 15"""

    return f"""
[features]
default = ["http-metrics"]
http-metrics = []
strict-audit = []

[[bin]]
name = "{dom_slug}_svc"
path = "src/main.rs"

[lints.rust]
unsafe_code = "forbid"
missing_debug_implementations = "warn"

[lints.clippy]
unwrap_used = "deny"
expect_used = "deny"
panic = "deny"
indexing_slicing = "warn"
print_stdout = "deny"

[profile.release]
lto = "thin"
codegen-units = 1
strip = "symbols"
panic = "abort"

[profile.bench]
debug = true

[package.metadata.deployment]
service = "{dom_slug}"
title = "{dom_title}"
readiness_endpoint = "/api/health"
max_body_bytes = 262144
request_deadline_secs = 12"""


def _ts_companion_block(aid: str, dom_slug: str, dom_entity: str, dom_title: str, dtag: str, is_valid: bool) -> str:
    """Produce authentic TypeScript 7.1 companion helpers for SvelteKit/Drizzle or Playwright/CDP (~800-1,050 chars)."""
    h = int(hashlib.sha1(f"{aid}:{dom_slug}".encode()).hexdigest()[:8], 16)
    cap = 25 + (h % 75)
    if dtag == "cdp_playwright":
        if is_valid:
            return f"""
export interface {dom_entity}ProbeBudget {{
  readonly label: string;
  readonly maxLatencyMs: number;
  readonly maxDomNodes: number;
  readonly maxConsoleErrors: number;
}}

export const DEFAULT_{dom_slug.upper()}_BUDGET: {dom_entity}ProbeBudget = {{
  label: '{dom_title}',
  maxLatencyMs: {1200 + (h % 800)},
  maxDomNodes: {1800 + (h % 900)},
  maxConsoleErrors: 0,
}};

export function assertProbeTiming(
  startedAt: number,
  endedAt: number,
  budget: {dom_entity}ProbeBudget = DEFAULT_{dom_slug.upper()}_BUDGET,
): number {{
  const elapsed = Math.max(0, endedAt - startedAt);
  if (elapsed > budget.maxLatencyMs) {{
    throw new Error(`${{budget.label}} exceeded latency budget: ${{elapsed}}ms > ${{budget.maxLatencyMs}}ms`);
  }}
  return elapsed;
}}

export function summarizeFailedUrls(entries: ReadonlyArray<{{ url: string; status: number }}>): string[] {{
  return entries
    .filter((entry) => entry.status >= 500)
    .slice(0, {cap})
    .map((entry) => `${{entry.status}} ${{entry.url}}`);
}}"""

        return f"""
export interface {dom_entity}HarnessReport {{
  readonly suite: string;
  readonly elapsedMs: number;
  readonly passedChecks: number;
  readonly warnings: readonly string[];
}}

export function build{dom_entity}Report(
  startedMs: number,
  passedChecks: number,
  warnings: readonly string[] = [],
): {dom_entity}HarnessReport {{
  return {{
    suite: '{dom_slug}',
    elapsedMs: Math.max(0, Date.now() - startedMs),
    passedChecks,
    warnings: warnings.slice(0, {cap}),
  }};
}}

export function isRetryableHttpStatus(status: number): boolean {{
  return status === 408 || status === 429 || (status >= 500 && status <= 504);
}}

export function formatViewportTag(width: number, height: number, scale = 1): string {{
  return `${{Math.round(width)}}x${{Math.round(height)}}@${{scale}}x`;
}}"""

    # SvelteKit 3.5 / Drizzle 0.45 / Valibot 1.6 TypeScript module
    if is_valid:
        return f"""
export interface {dom_entity}PageCursor {{
  readonly limit: number;
  readonly offset: number;
  readonly sortDir: 'asc' | 'desc';
}}

export function parse{dom_entity}Cursor(url: URL): {dom_entity}PageCursor {{
  const rawLimit = Number(url.searchParams.get('limit') ?? '{cap}');
  const rawOffset = Number(url.searchParams.get('offset') ?? '0');
  const sortDir = url.searchParams.get('dir') === 'asc' ? 'asc' : 'desc';
  return {{
    limit: Number.isFinite(rawLimit) ? Math.min(100, Math.max(1, Math.trunc(rawLimit))) : {cap},
    offset: Number.isFinite(rawOffset) ? Math.max(0, Math.trunc(rawOffset)) : 0,
    sortDir,
  }};
}}

export function sanitize{dom_entity}Label(raw: string): string {{
  return raw.trim().replace(/\\s+/g, ' ').slice(0, 120);
}}

export function withNoStoreHeaders(extra: Record<string, string> = {{}}): Headers {{
  const headers = new Headers(extra);
  headers.set('cache-control', 'no-store');
  headers.set('x-content-type-options', 'nosniff');
  return headers;
}}"""

    return f"""
export interface {dom_entity}PageWindow {{
  readonly pageSize: number;
  readonly pageIndex: number;
  readonly tagFilter: string | null;
}}

export function resolve{dom_entity}Window(searchParams: URLSearchParams): {dom_entity}PageWindow {{
  const parsedSize = Number(searchParams.get('size') ?? '{cap}');
  const parsedIndex = Number(searchParams.get('page') ?? '0');
  const rawTag = searchParams.get('tag')?.trim() ?? '';
  return {{
    pageSize: Number.isFinite(parsedSize) ? Math.min(100, Math.max(1, Math.trunc(parsedSize))) : {cap},
    pageIndex: Number.isFinite(parsedIndex) ? Math.max(0, Math.trunc(parsedIndex)) : 0,
    tagFilter: rawTag.length > 0 ? rawTag.slice(0, 64) : null,
  }};
}}

export function format{dom_entity}Summary(count: number, region = 'utc'): string {{
  const safeCount = Math.max(0, Math.trunc(count));
  return `{dom_title} (${{region}}): ${{safeCount}} active`;
}}

export function mergeJsonHeaders(init: Record<string, string> = {{}}): Record<string, string> {{
  return {{
    'cache-control': 'no-store',
    'x-service-domain': '{dom_slug}',
    ...init,
  }};
}}"""


def _svelte_expand(code: str, aid: str, dom_slug: str, dom_entity: str, dom_title: str, is_valid: bool) -> str:
    """Expand a `.svelte` file cleanly into a realistic multi-helper Svelte 5.60 component.

    Strictly obeys Dec 11, 2026 Svelte 5.60 rules:
      - Only ONE `<script lang="ts">` and ONE `<style>` block per component.
      - Never imports runes, never uses `$`-prefixed variable names, never uses `{@const}`.
      - Uses `{const ... = $derived(...)}` for reactive template locals and plain `{const ...}`
        only for static non-reactive constants.
    """
    h = int(hashlib.sha1(f"{aid}:{dom_slug}".encode()).hexdigest()[:8], 16)
    limit = 20 + (h % 60)

    if is_valid:
        script_add = (
            f"\n  const maxVisibleRows = {limit};\n"
            f"  let compactView = $state(false);\n"
            f"  let statusBanner = $derived(compactView ? '{dom_title} · compact' : '{dom_title} · full');\n"
            f"  function toggleCompactView(): void {{\n"
            f"    compactView = !compactView;\n"
            f"  }}\n"
            f"  function formatIndexLabel(idx: number): string {{\n"
            f"    return `#${{String(idx + 1).padStart(2, '0')}}`;\n"
            f"  }}\n"
        )
        markup_add = (
            "\n<footer class=\"panel-meta\" data-compact={compactView}>\n"
            "  <span>{statusBanner} (cap {maxVisibleRows})</span>\n"
            "  <button type=\"button\" onclick={toggleCompactView}>\n"
            "    {compactView ? 'Expand layout' : 'Compact layout'}\n"
            "  </button>\n"
            "</footer>\n"
        )
        style_add = (
            "\n  .panel-meta { display: flex; justify-content: space-between; align-items: center; "
            "gap: 0.75rem; margin-top: 0.75rem; padding-top: 0.5rem; border-top: 1px solid oklch(0.32 0.02 240); "
            "font-size: 0.85rem; color: oklch(0.84 0.01 240); }\n"
            "  .panel-meta button { padding: 0.35rem 0.65rem; border: 1px solid oklch(0.45 0.03 240); "
            "background: transparent; color: inherit; cursor: pointer; }\n"
        )
    else:
        script_add = (
            f"\n  const pageRowCap = {limit};\n"
            f"  let denseMode = $state(false);\n"
            f"  let headerCaption = $derived(denseMode ? '{dom_title} — dense' : '{dom_title} — standard');\n"
            f"  function toggleDenseMode(): void {{\n"
            f"    denseMode = !denseMode;\n"
            f"  }}\n"
            f"  function formatBadgeCode(raw: number): string {{\n"
            f"    return `{dom_slug.upper()}-${{String(raw).padStart(3, '0')}}`;\n"
            f"  }}\n"
        )
        markup_add = (
            f"\n<aside class=\"view-toolbar\" aria-label=\"{dom_title} display controls\">\n"
            f"  <span>{{headerCaption}} · limit {{pageRowCap}}</span>\n"
            f"  <button type=\"button\" onclick={{toggleDenseMode}}>\n"
            f"    {{denseMode ? 'Standard density' : 'Dense view'}}\n"
            f"  </button>\n"
            f"</aside>\n"
        )
        style_add = (
            "\n  .view-toolbar { display: flex; justify-content: space-between; align-items: center; "
            "gap: 0.75rem; margin-top: 0.75rem; padding: 0.5rem 0.75rem; border-radius: 0.5rem; "
            "background: oklch(0.18 0.02 250); color: oklch(0.92 0.01 250); font-size: 0.875rem; }\n"
            "  .view-toolbar button { padding: 0.3rem 0.65rem; border-radius: 0.35rem; "
            "border: 1px solid oklch(0.42 0.03 250); background: oklch(0.24 0.02 250); color: inherit; }\n"
        )

    out = code
    m_script = re.search(r"<script\b[^>]*>", out)
    if m_script:
        # Insert after any leading import lines inside <script>, keeping `</script>\n<markup>` verbatim!
        script_close = out.find("</script>", m_script.end())
        body = out[m_script.end() : script_close] if script_close != -1 else out[m_script.end() :]
        last_imp_end = 0
        for im in re.finditer(r"^[ \t]*import\b[^\n]*\n?", body, re.MULTILINE):
            last_imp_end = im.end()
        idx = m_script.end() + last_imp_end
        out = out[:idx] + script_add + out[idx:]
    else:
        out = f'<script lang="ts">{script_add}</script>\n' + out

    if "<style>" in out and "</style>" in out:
        out = out.replace("<style>", f"{markup_add}\n<style>", 1)
        out = out.replace("</style>", f"{style_add}</style>", 1)
    else:
        out = out.rstrip() + "\n" + markup_add + f"\n<style>{style_add}</style>"

    return out.strip()


def expand_audit_code(
    code: str,
    *,
    aid: str,
    lang: str,
    dtag: str,
    dom_slug: str,
    dom_entity: str,
    dom_title: str,
    is_valid: bool,
) -> str:
    """Expand a concise snippet into a realistic multi-function module (~1,150-2,300 chars)."""
    clean = strip_giveaway_comments(code)
    if len(clean) >= 1250:
        return clean
    if lang == "svelte":
        return _svelte_expand(clean, aid, dom_slug, dom_entity, dom_title, is_valid)
    if lang == "toml":
        return (clean + "\n" + _toml_companion_block(aid, dom_slug, dom_title, is_valid)).strip()
    if lang == "rust":
        return (clean + "\n" + _rust_companion_block(aid, dom_slug, dom_entity, dom_title, is_valid)).strip()
    return (clean + "\n" + _ts_companion_block(aid, dom_slug, dom_entity, dom_title, dtag, is_valid)).strip()


# ---------------------------------------------------------------------------
# ZERO-GIVEAWAY ESCALATE ENRICHMENT (REAL IMPORTS/SYMBOLS + CI LOGS FOR NON-MONO)
# ---------------------------------------------------------------------------

def enrich_escalate_code_and_context(
    code: str,
    *,
    eid: str,
    reason: str,
    lang: str,
    dtag: str,
    dom_slug: str,
    dom_entity: str,
    dom_title: str,
    is_valid: bool,
) -> tuple[str, str]:
    """Return (expanded_code_with_zero_giveaway_comments, optional_ci_context_outside_fence).

    - `multi_file_architecture`: evidenced by real cross-crate/cross-service imports, shared
      wire/schema/migration types, and multi-function handlers (ZERO hint comments!).
    - `crate_api_unknown`: evidenced by real private/internal crate/package imports and multi-step
      typed wrappers (ZERO hint comments!).
    - `non_monotonic_errors`: evidenced by realistic multi-function code (ZERO hint comments!)
      PLUS a concise, authentic CI diagnostic history outside the code fence showing error counts
      increasing non-monotonically across previous fix commits.
    """
    base = strip_giveaway_comments(code)
    ci_context = ""

    if reason == "multi_file_architecture":
        if lang == "rust":
            arch_prefix = (
                f"use crate::proto::v4::{{{dom_entity}Envelope, WireHeader}};\n"
                f"use workspace_contracts::routing::{{ClusterTopology, PartitionLease}};\n"
                f"use workspace_migrations::schema_version::EXPECTED_MIGRATION_EPOCH;\n\n"
            )
            arch_suffix = f"""
pub struct {dom_entity}Coordinator {{
    pub topology: ClusterTopology,
    pub lease: PartitionLease,
    pub schema_epoch: u32,
}}

impl {dom_entity}Coordinator {{
    pub fn build_header(&self, correlation_id: &str, bucket: u32) -> WireHeader {{
        WireHeader {{
            service: "{dom_slug}".to_string(),
            correlation_id: correlation_id.to_string(),
            partition: bucket,
            schema_epoch: self.schema_epoch.max(EXPECTED_MIGRATION_EPOCH),
        }}
    }}

    pub fn validate_envelope(&self, env: &{dom_entity}Envelope) -> Result<(), &'static str> {{
        if env.header.schema_epoch != EXPECTED_MIGRATION_EPOCH {{
            return Err("cross_service_schema_epoch_mismatch");
        }}
        if !self.topology.owns_partition(&self.lease, env.header.partition) {{
            return Err("partition_ownership_stale");
        }}
        Ok(())
    }}
}}"""
            expanded = (arch_prefix + base + "\n" + arch_suffix).strip()
        elif lang == "ts" and dtag == "svelte5_sk35_drizzle":
            arch_prefix = (
                "import type { TenantRlsContext, IngressPolicySnapshot } from '#lib/server/workspace-contracts.ts';\n"
                "import { verifyGatewayClaims, publishSyncEvent } from '#lib/server/cross-service-bus.ts';\n\n"
            )
            arch_suffix = f"""
export interface {dom_entity}BoundaryCheck {{
  readonly tenantId: string;
  readonly policyEpoch: number;
  readonly ingressCookieScope: string;
  readonly rlsActive: boolean;
}}

export async function verify{dom_entity}CrossServiceBoundary(
  ctx: TenantRlsContext,
  ingress: IngressPolicySnapshot,
  token: string,
): Promise<{dom_entity}BoundaryCheck> {{
  const claims = await verifyGatewayClaims(token, ingress.issuerUri);
  await publishSyncEvent('{dom_slug}.boundary.checked', {{
    tenantId: ctx.orgId,
    subject: claims.sub,
    policyEpoch: ingress.policyEpoch,
  }});
  return {{
    tenantId: ctx.orgId,
    policyEpoch: ingress.policyEpoch,
    ingressCookieScope: ingress.cookieDomain,
    rlsActive: ctx.rlsEnforced,
  }};
}}"""
            expanded = (arch_prefix + base + "\n" + arch_suffix).strip()
        else:
            # cdp_playwright multi_file_architecture
            arch_prefix = (
                "import type { IngressClusterManifest, EdgePolicyBundle } from '../../infra/edge/policy-types.ts';\n"
                "import { resolveRegionalOrigin, fetchIdpMetadata } from '../../infra/ci/federation-env.ts';\n\n"
            )
            arch_suffix = f"""
export interface {dom_entity}FederationProbe {{
  readonly primaryOrigin: string;
  readonly secondaryOrigin: string;
  readonly expectedIssuer: string;
  readonly enforcePartitionedCookies: boolean;
}}

export async function load{dom_entity}FederationProbe(
  manifest: IngressClusterManifest,
  edgeBundle: EdgePolicyBundle,
): Promise<{dom_entity}FederationProbe> {{
  const idp = await fetchIdpMetadata(manifest.idpMetadataUrl);
  return {{
    primaryOrigin: resolveRegionalOrigin(manifest, 'primary'),
    secondaryOrigin: resolveRegionalOrigin(manifest, 'secondary'),
    expectedIssuer: idp.issuer,
    enforcePartitionedCookies: edgeBundle.sameSitePolicy === 'None; Partitioned',
  }};
}}"""
            expanded = (arch_prefix + base + "\n" + arch_suffix).strip()
        return expand_audit_code(
            expanded,
            aid=eid,
            lang=lang,
            dtag=dtag,
            dom_slug=dom_slug,
            dom_entity=dom_entity,
            dom_title=dom_title,
            is_valid=is_valid,
        ), ""

    if reason == "crate_api_unknown":
        # Expand with real typed wrappers around the private crate/package calls
        if lang == "rust":
            extra = f"""
#[derive(Debug, Clone)]
pub struct {dom_entity}SdkOptions {{
    pub cluster_tag: String,
    pub max_retries: u8,
    pub strict_verify: bool,
}}

impl Default for {dom_entity}SdkOptions {{
    fn default() -> Self {{
        Self {{
            cluster_tag: "{dom_slug}-prod".to_string(),
            max_retries: 2,
            strict_verify: true,
        }}
    }}
}}

pub fn describe_{dom_slug}_sdk_policy(opts: &{dom_entity}SdkOptions) -> String {{
    format!(
        "cluster={{}} retries={{}} strict={{}}",
        opts.cluster_tag, opts.max_retries, opts.strict_verify
    )
}}"""
            expanded = (base + "\n" + extra).strip()
        else:
            extra = f"""
export interface {dom_entity}SdkCallEnvelope {{
  readonly service: string;
  readonly correlationId: string;
  readonly strictAudit: boolean;
  readonly timeoutMs: number;
}}

export function create{dom_entity}SdkEnvelope(correlationId: string): {dom_entity}SdkCallEnvelope {{
  return {{
    service: '{dom_slug}',
    correlationId: correlationId.trim() || 'anon',
    strictAudit: true,
    timeoutMs: 8000,
  }};
}}"""
            expanded = (base + "\n" + extra).strip()
        return expand_audit_code(
            expanded,
            aid=eid,
            lang=lang,
            dtag=dtag,
            dom_slug=dom_slug,
            dom_entity=dom_entity,
            dom_title=dom_title,
            is_valid=is_valid,
        ), ""

    # non_monotonic_errors: realistic code (zero inline hint comments!) + authentic CI log outside fence
    if lang == "rust":
        ci_context = (
            f"CI diagnostic history for `{dom_title}` (`cargo check --workspace --all-targets`):\n"
            f"- Run 1 (baseline): 3 errors (`E0277` Send/Sync bound on shared trait handle)\n"
            f"- Run 2 (after lifetime/trait bound patch): 11 errors (`E0597`/`E0308` across 4 downstream workspace crates)\n"
            f"- Run 3 (after boxed future workaround): 19 errors (associated-type & `Unpin` mismatches in sibling crates)"
            if not is_valid
            else (
                f"CI build log for `{dom_title}` (`cargo test --workspace --no-run`):\n"
                f"- Iteration 1: 2 errors (`E0515`/`E0277` on workspace trait boundary)\n"
                f"- Iteration 2 (added explicit lifetime `'a`): 9 errors (`E0106`/`E0308` across 6 caller modules)\n"
                f"- Iteration 3 (adjusted `Send + Sync` bounds): 16 errors across sibling crates"
            )
        )
    elif dtag == "svelte5_sk35_drizzle":
        ci_context = (
            f"CI diagnostic history for `{dom_title}` (`pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit`):\n"
            f"- Run 1 (baseline): 4 errors (`TS2345`/`TS2322` on shared route/store boundary)\n"
            f"- Run 2 (narrowed generic overload): 15 errors (`TS2589` excessive type instantiation across 7 route modules)\n"
            f"- Run 3 (reverted overload & patched layout): 23 errors plus SSR hydration mismatch in child layouts"
            if not is_valid
            else (
                f"CI typecheck log for `{dom_title}` (`pnpm exec tsc --noEmit && vp build`):\n"
                f"- Iteration 1: 3 errors (`TS2322` in route load contract)\n"
                f"- Iteration 2 (updated shared schema return type): 14 errors (`TS2589` across 9 `+page.server.ts` routes)\n"
                f"- Iteration 3 (split generic helper): 21 errors across sibling widgets and `+layout.svelte`"
            )
        )
    else:
        ci_context = (
            f"CI runner history for `{dom_title}` (`pnpm exec playwright test`):\n"
            f"- Run 1 (baseline): 2 failures (`TargetClosedError` / CDP transport timeout)\n"
            f"- Run 2 (adjusted launch flags & timeouts): 8 failures (`WebGL context lost` and frame detach across sibling specs)\n"
            f"- Run 3 (serialized worker shards): 14 failures (IPC hang and shared fixture hydration mismatch)"
            if not is_valid
            else (
                f"CI E2E log for `{dom_title}` (`pnpm exec playwright test --reporter=line`):\n"
                f"- Iteration 1: 2 failures (`TargetCrashed` / WebSocket reset during media trace)\n"
                f"- Iteration 2 (changed worker port/retry settings): 9 failures (`EADDRINUSE` across `globalSetup` fixtures)\n"
                f"- Iteration 3 (increased shard backoff): 15 failures across parallel browser contexts"
            )
        )

    expanded = expand_audit_code(
        base,
        aid=eid,
        lang=lang,
        dtag=dtag,
        dom_slug=dom_slug,
        dom_entity=dom_entity,
        dom_title=dom_title,
        is_valid=is_valid,
    )
    return expanded, ci_context
