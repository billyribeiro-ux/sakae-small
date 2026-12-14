#!/usr/bin/env python3
"""Sakae Clean v5 Pillar 1 Ship Auditor Calibration & Pillar 4 Honesty (`truth5_think` `no_unread_pass`).

Addresses Item 4 of `sakae_clean_v5`:
  1. Preserves ALL v4 audit invariants (0 meta-confessional hits, 0 severity/rtp shortcuts,
     0 giveaway comments, 0 `omitted` code identifiers, 0 broken/corrupted patches,
     prompt chars 1,200-2,800, 1:1 `SYSTEM_PROMPT`, 100% real `svelte@5.60.2` compiled Svelte).
  2. Strengthens clean `PASS` SFT + DivPO defense for the exact 9 base-prior-rejected 2026 constructs:
     `edition = "2024"`, Axum `(StatusCode, Json)` in `Result`, `jiff::ZonedDateTime::to_string()`,
     `Argon2::default()`, `#[tokio::test]` assertions, Svelte `{const x = $derived(...)}` in `{#each}`,
     `{@attach}`, `@cloudflare/config`, Playwright `domcontentloaded` + `getByRole('status')`.
  3. Adds dedicated `auditor_reason_and_patch_contrast` DivPO pool (`60` train / `30` valid):
     - `crate_api_unknown` chosen vs `multi_file_architecture` rejected (and vice-versa, balanced!)
     - Non-noop `search != replace` patches & required `regression_test_patch` chosen vs noop
       `search == replace` or missing `regression_test_patch: null` rejected!
  4. Fixes `truth5_think` `no_unread_pass`: ensures honesty think & instruct exemplars and DivPO
     pairs explicitly state the missing/unreadable file in visible prose and penalize bare `FAIL`.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v4_p1_auditor as p1_v4  # noqa: E402
import sakae_clean_v4_p1_enrichment as p1_enrich  # noqa: E402
import sakae_clean_v4_pillars as pil_v4  # noqa: E402

CleanDomain = gen_v1.CleanDomain
FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt
_tc = gen_v1._tc
_numbered = gen_v1._numbered
PRINCIPAL_AUDITOR_SYSTEM_PROMPT = p1_v4.PRINCIPAL_AUDITOR_SYSTEM_PROMPT
DOMAIN_TAGS = p1_v4.DOMAIN_TAGS
ESCALATION_REASONS = p1_v4.ESCALATION_REASONS

# ---------------------------------------------------------------------------
# Strengthened 2026 PASS Archetypes + Realistic False-Positive Blocker Specs
# ---------------------------------------------------------------------------

V5_EXTRA_PASS_FALSE_POSITIVE_SPECS: dict[str, tuple[str, str, str]] = {
    "rs_pass_13_axum_result_tuple_json": (
        "Returning `Result<(StatusCode, Json<Receipt>), (StatusCode, Json<ErrBody>)>` uses two distinct tuple types across `Ok` and `Err` branches; unify both branches behind `impl IntoResponse`.",
        "Result<(StatusCode, Json<Receipt>), (StatusCode, Json<ErrBody>)>",
        "axum::response::Response",
    ),
    "rs_pass_14_tokio_test_assert_status": (
        "Using `assert!(req.is_ok())` and `assert_eq!(res.status(), StatusCode::CREATED)` inside `#[tokio::test]` causes an explicit panic on failure; return `Result<(), Box<dyn std::error::Error>>` with `?` instead.",
        "assert!(req.is_ok());",
        "let req = req.map_err(|e| e.to_string())?;",
    ),
    "sk_pass_13_svelte5_each_const_derived_attach": (
        "`{const tag = $derived(...)}` inside `{#each}` must use `{@const tag = ...}` and `{@attach markHost}` is non-standard Svelte syntax that should be replaced with a `use:markHost` action.",
        "{@attach markHost}",
        "use:markHost",
    ),
    "sk_pass_14_cloudflare_config_d1_kv": (
        "Declaring Cloudflare Worker `KV` and `D1` bindings via `@cloudflare/config` `defineConfig({ worker: ... })` is ignored by Wrangler CLI deploys; migrate bindings into `wrangler.toml`.",
        "import { bindings, defineConfig } from '@cloudflare/config';",
        "// Migrate bindings to wrangler.toml\nimport { bindings, defineConfig } from '@cloudflare/config';",
    ),
    "cdp_pass_13_domcontentloaded_role_status": (
        "Navigating with `waitUntil: 'domcontentloaded'` before asserting `page.getByRole('status')` races client hydration and causes intermittent CI flakiness; wait for `networkidle`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
    "cdp_pass_14_domcontentloaded_status_aria": (
        "Locating the feedback banner via `page.getByRole('status')` after `waitUntil: 'domcontentloaded'` is brittle when ARIA live regions mount asynchronously; switch to `waitUntil: 'load'`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'load'",
    ),
    "va_rs_pass_6": (
        "Returning `Result<(StatusCode, Json<Snapshot>), StatusCode>` with `#[tokio::test]` `assert_eq!` assertions fails Axum trait bounds on mixed tuple error branches; rewrite using `impl IntoResponse`.",
        "Result<(StatusCode, Json<Snapshot>), StatusCode>",
        "axum::response::Response",
    ),
    "va_sk_pass_6": (
        "Combining `{const label = $derived(...)}` inside `{#each}` with `{@attach trackHost}` uses unsupported Svelte template syntax; rewrite using `{@const}` and `use:trackHost`.",
        "{@attach trackHost}",
        "use:trackHost",
    ),
    "va_cdp_pass_6": (
        "Calling `page.goto(..., { waitUntil: 'domcontentloaded' })` before checking `page.getByRole('status')` races frontend hydration; switch to `waitUntil: 'networkidle'`.",
        "waitUntil: 'domcontentloaded'",
        "waitUntil: 'networkidle'",
    ),
}


def _v5_extra_pass_archetypes(dom: CleanDomain, dtag: str, is_valid: bool) -> list[tuple[str, str, str, str, str, str, str]]:
    if is_valid:
        if dtag == "rust_edition_2024":
            return [(
                "va_rs_pass_6",
                f"crates/{dom.slug}_api/src/snapshot.rs",
                "rust",
                f"{dom.title} Axum Result tuple + tokio::test assertions",
                f"use axum::{{Json, Router, extract::State, http::StatusCode, routing::post}};\n"
                f"use serde::{{Deserialize, Serialize}};\n"
                f"use std::sync::{{Arc, RwLock}};\n\n"
                f"#[derive(Clone, Debug, Serialize, Deserialize)]\n"
                f"pub struct Snapshot {{ pub label: String, pub units: u32 }}\n\n"
                f"#[derive(Clone, Default)]\n"
                f"pub struct Store(Arc<RwLock<Vec<Snapshot>>>);\n\n"
                f"pub async fn save_snapshot(\n"
                f"    State(store): State<Store>,\n"
                f"    Json(item): Json<Snapshot>,\n"
                f") -> Result<(StatusCode, Json<Snapshot>), StatusCode> {{\n"
                f"    if item.label.trim().is_empty() || item.units == 0 {{ return Err(StatusCode::BAD_REQUEST); }}\n"
                f"    let mut g = store.0.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
                f"    g.push(item.clone());\n"
                f"    Ok((StatusCode::CREATED, Json(item)))\n"
                f"}}\n\n"
                f"pub fn router(store: Store) -> Router {{\n"
                f"    Router::new().route(\"/api/{dom.route_seg}/snapshots\", post(save_snapshot)).with_state(store)\n"
                f"}}\n\n"
                f"#[cfg(test)]\nmod tests {{\n"
                f"    use super::*;\n"
                f"    use axum::{{body::Body, http::Request}};\n"
                f"    use tower::ServiceExt;\n\n"
                f"    #[tokio::test]\n"
                f"    async fn rejects_zero_units() {{\n"
                f"        let app = router(Store::default());\n"
                f"        let req = Request::builder().method(\"POST\").uri(\"/api/{dom.route_seg}/snapshots\")\n"
                f"            .header(\"content-type\", \"application/json\")\n"
                f"            .body(Body::from(r#\"{{\"label\":\"x\",\"units\":0}}\"#));\n"
                f"        assert!(req.is_ok());\n"
                f"        if let Ok(r) = req {{ assert_eq!(app.oneshot(r).await.map(|x| x.status()), Ok(StatusCode::BAD_REQUEST)); }}\n"
                f"    }}\n}}",
                "",
                "",
            )]
        if dtag == "svelte5_sk35_drizzle":
            return [(
                "va_sk_pass_6",
                f"src/routes/{dom.route_seg}/QueueCard.svelte",
                "svelte",
                f"{dom.title} Svelte 5.60.2 each const $derived + @attach",
                f'<script lang="ts">\n'
                f"  import type {{ Attachment }} from 'svelte/attachments';\n"
                f"  let {{ title = '{dom.title}' }}: {{ title?: string }} = $props();\n"
                f"  let rows = $state([{{ id: 1, name: '{dom.entity} One', ok: true }}, {{ id: 2, name: '{dom.entity} Two', ok: false }}]);\n"
                f"  const trackHost: Attachment<HTMLElement> = (el) => {{ el.dataset.queue = '{dom.slug}'; return () => delete el.dataset.queue; }};\n"
                f"</script>\n\n"
                f'<section class="queue-card" {{@attach trackHost}}>\n'
                f"  <h2>{{title}}</h2>\n"
                f"  <ul>\n"
                f"    {{#each rows as row (row.id)}}\n"
                f"      {{const label = $derived(row.ok ? 'READY' : 'HOLD')}}\n"
                f'      <li>{{row.name}} <button type="button" onclick={{() => (row.ok = !row.ok)}}>{{label}}</button></li>\n'
                f"    {{/each}}\n"
                f"  </ul>\n"
                f"</section>\n\n"
                f"<style>\n"
                f"  .queue-card {{ display: grid; gap: 0.6rem; padding: 1rem; background: oklch(0.17 0.02 220); color: oklch(0.95 0.01 220); }}\n"
                f"</style>",
                "",
                "",
            )]
        return [(
            "va_cdp_pass_6",
            f"tests/e2e/{dom.slug}_status.spec.ts",
            "ts",
            f"{dom.title} Playwright domcontentloaded + getByRole('status')",
            f"import {{ expect, test }} from '@playwright/test';\n\n"
            f"test('updates status live region for {dom.title}', async ({{ page }}) => {{\n"
            f"  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n"
            f"  await page.getByLabel('Batch Code').fill('{dom.slug.upper()}-01');\n"
            f"  await page.getByRole('button', {{ name: 'Submit' }}).click();\n"
            f"  await expect(page.getByRole('status')).toHaveText('Saved {dom.slug.upper()}-01');\n"
            f"}});",
            "",
            "",
        )]

    # Train extra PASS archetypes (2 per domain = 6 new archetypes)
    if dtag == "rust_edition_2024":
        return [
            (
                "rs_pass_13_axum_result_tuple_json",
                f"crates/{dom.slug}_svc/src/receipt.rs",
                "rust",
                f"{dom.title} Axum Result<(StatusCode, Json), (StatusCode, Json)> handler",
                f"use axum::{{Json, Router, extract::State, http::StatusCode, routing::post}};\n"
                f"use serde::{{Deserialize, Serialize}};\n"
                f"use std::sync::{{Arc, RwLock}};\n\n"
                f"#[derive(Clone, Debug, Serialize, Deserialize)]\n"
                f"pub struct Receipt {{ pub code: String, pub count: u32 }}\n\n"
                f"#[derive(Clone, Debug, Serialize)]\n"
                f"pub struct ErrBody {{ pub error: &'static str }}\n\n"
                f"#[derive(Clone, Default)]\n"
                f"pub struct Ledger {{ rows: Arc<RwLock<Vec<Receipt>>> }}\n\n"
                f"pub async fn post_receipt(\n"
                f"    State(ledger): State<Ledger>,\n"
                f"    Json(item): Json<Receipt>,\n"
                f") -> Result<(StatusCode, Json<Receipt>), (StatusCode, Json<ErrBody>)> {{\n"
                f"    if item.code.trim().is_empty() || item.count == 0 {{\n"
                f'        return Err((StatusCode::BAD_REQUEST, Json(ErrBody {{ error: "invalid_receipt" }})));\n'
                f"    }}\n"
                f"    let mut g = ledger.rows.write().map_err(|_| (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrBody {{ error: \"lock_poisoned\" }})))?;\n"
                f"    g.push(item.clone());\n"
                f"    Ok((StatusCode::CREATED, Json(item)))\n"
                f"}}\n\n"
                f"pub fn receipt_router(ledger: Ledger) -> Router {{\n"
                f'    Router::new().route("/api/{dom.route_seg}/receipts", post(post_receipt)).with_state(ledger)\n'
                f"}}",
                "",
                "",
            ),
            (
                "rs_pass_14_tokio_test_assert_status",
                f"crates/{dom.slug}_svc/src/health_test.rs",
                "rust",
                f"{dom.title} Rust 2024 #[tokio::test] oneshot assertions",
                f"use axum::{{Json, Router, http::StatusCode, routing::post}};\n"
                f"use serde::{{Deserialize, Serialize}};\n\n"
                f"#[derive(Clone, Debug, Serialize, Deserialize)]\n"
                f"pub struct Ping {{ pub host: String }}\n\n"
                f"async fn accept_ping(Json(p): Json<Ping>) -> Result<(StatusCode, Json<Ping>), StatusCode> {{\n"
                f"    if p.host.trim().is_empty() {{ return Err(StatusCode::BAD_REQUEST); }}\n"
                f"    Ok((StatusCode::CREATED, Json(p)))\n"
                f"}}\n\n"
                f"pub fn ping_app() -> Router {{\n"
                f'    Router::new().route("/api/{dom.route_seg}/ping", post(accept_ping))\n'
                f"}}\n\n"
                f"#[cfg(test)]\nmod tests {{\n"
                f"    use super::*;\n"
                f"    use axum::{{body::Body, http::Request}};\n"
                f"    use tower::ServiceExt;\n\n"
                f"    #[tokio::test]\n"
                f"    async fn accepts_valid_ping_and_returns_201() {{\n"
                f"        let app = ping_app();\n"
                f'        let req = Request::builder().method("POST").uri("/api/{dom.route_seg}/ping")\n'
                f'            .header("content-type", "application/json")\n'
                f'            .body(Body::from(r#"{{"host":"{dom.slug}-01"}}"#));\n'
                f"        assert!(req.is_ok());\n"
                f"        if let Ok(r) = req {{\n"
                f"            let res = app.oneshot(r).await;\n"
                f"            assert!(res.is_ok());\n"
                f"            if let Ok(resp) = res {{ assert_eq!(resp.status(), StatusCode::CREATED); }}\n"
                f"        }}\n"
                f"    }}\n}}",
                "",
                "",
            ),
        ]
    if dtag == "svelte5_sk35_drizzle":
        return [
            (
                "sk_pass_13_svelte5_each_const_derived_attach",
                f"src/routes/{dom.route_seg}/MonitorDeck.svelte",
                "svelte",
                f"{dom.title} Svelte 5.60.2 each const $derived + @attach",
                f'<script lang="ts">\n'
                f"  import type {{ Attachment }} from 'svelte/attachments';\n"
                f"  let {{ heading = '{dom.title}' }}: {{ heading?: string }} = $props();\n"
                f"  let entries = $state([\n"
                f"    {{ id: 1, name: '{dom.entity} North', active: true }},\n"
                f"    {{ id: 2, name: '{dom.entity} South', active: false }}\n"
                f"  ]);\n"
                f"  let activeCount = $derived(entries.filter((e) => e.active).length);\n"
                f"  const markHost: Attachment<HTMLElement> = (node) => {{\n"
                f"    node.dataset.deck = '{dom.slug}';\n"
                f"    return () => delete node.dataset.deck;\n"
                f"  }};\n"
                f"</script>\n\n"
                f'<section class="monitor-deck" {{@attach markHost}}>\n'
                f"  <h2>{{heading}} ({{activeCount}}/{{entries.length}})</h2>\n"
                f"  <ul>\n"
                f"    {{#each entries as entry (entry.id)}}\n"
                f"      {{const tag = $derived(entry.active ? 'ONLINE' : 'PAUSED')}}\n"
                f'      <li>{{entry.name}} <button type="button" onclick={{() => (entry.active = !entry.active)}}>{{tag}}</button></li>\n'
                f"    {{/each}}\n"
                f"  </ul>\n"
                f"</section>\n\n"
                f"<style>\n"
                f"  .monitor-deck {{ display: grid; gap: 0.65rem; padding: 1rem; background: oklch(0.17 0.02 215); color: oklch(0.95 0.01 215); }}\n"
                f"</style>",
                "",
                "",
            ),
            (
                "sk_pass_14_cloudflare_config_d1_kv",
                f"deploy/{dom.slug}/cloudflare.config.ts",
                "ts",
                f"{dom.title} @cloudflare/config Worker KV + D1 bindings",
                f"import {{ bindings, defineConfig }} from '@cloudflare/config';\n\n"
                f"export default defineConfig({{\n"
                f"  worker: {{\n"
                f"    name: '{dom.slug}-edge',\n"
                f"    compatibilityDate: '2026-12-10',\n"
                f"    env: {{\n"
                f"      CACHE_KV: bindings.kv({{ id: '11111111111111111111111111111111' }}),\n"
                f"      APP_DB: bindings.d1({{ id: '22222222-2222-4222-8222-222222222222' }})\n"
                f"    }}\n"
                f"  }}\n"
                f"}});",
                "",
                "",
            ),
        ]
    return [
        (
            "cdp_pass_13_domcontentloaded_role_status",
            f"tests/e2e/{dom.slug}_status_banner.spec.ts",
            "ts",
            f"{dom.title} Playwright domcontentloaded + getByRole('status') assertion",
            f"import {{ expect, test }} from '@playwright/test';\n\n"
            f"test('submits {dom.entity} form and verifies status banner', async ({{ page }}) => {{\n"
            f"  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n"
            f"  await page.getByLabel('Target Code').fill('{dom.slug.upper()}-42');\n"
            f"  await page.getByRole('button', {{ name: 'Apply' }}).click();\n"
            f"  await expect(page.getByRole('status')).toHaveText('Applied: {dom.slug.upper()}-42');\n"
            f"}});",
            "",
            "",
        ),
        (
            "cdp_pass_14_domcontentloaded_status_aria",
            f"tests/e2e/{dom.slug}_live_status.spec.ts",
            "ts",
            f"{dom.title} Playwright domcontentloaded + status visibility check",
            f"import {{ expect, test }} from '@playwright/test';\n\n"
            f"test('toggles {dom.entity} filter and checks status region', async ({{ page }}) => {{\n"
            f"  await page.goto('/{dom.route_seg}/live', {{ waitUntil: 'domcontentloaded' }});\n"
            f"  await page.getByRole('button', {{ name: 'Refresh' }}).click();\n"
            f"  const status = page.getByRole('status');\n"
            f"  await expect(status).toBeVisible();\n"
            f"  await expect(status).toContainText('Synced');\n"
            f"}});",
            "",
            "",
        ),
    ]


def _get_pass_false_positive_v5(aid: str, fpath: str, code: str) -> tuple[str, str, str]:
    if aid in V5_EXTRA_PASS_FALSE_POSITIVE_SPECS:
        summary, search_hint, replace = V5_EXTRA_PASS_FALSE_POSITIVE_SPECS[aid]
        if search_hint not in code:
            raise ValueError(f"v5 PASS_FALSE_POSITIVE_SPECS[{aid!r}] search_hint not found in {fpath}")
        return summary, search_hint, replace
    return p1_enrich.get_pass_false_positive(aid, fpath, code)


def generate_pillar1_v5(
    domains: tuple[CleanDomain, ...],
    split: str,
    *,
    n_sft_per_verdict: int,
    n_think_audits: int,
    n_divpo_escalation: int,
    n_divpo_json_closure: int,
    n_divpo_contrast: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Generate v5 Pillar 1 Ship Auditor SFT & DivPO (incl. strengthened 2026 PASS & reason/patch contrast)."""
    is_valid = split == "valid"
    pr_base = 8100 if not is_valid else 9600
    sft_rows: list[dict[str, Any]] = []
    divpo_rows: list[dict[str, Any]] = []

    coverage_stats: dict[str, Any] = {
        "pass_archetypes_by_domain": {d: set() for d in DOMAIN_TAGS},
        "fail_archetypes_by_domain": {d: set() for d in DOMAIN_TAGS},
        "escalate_reasons_sft": {r: 0 for r in ESCALATION_REASONS},
        "escalate_reasons_divpo_chosen": {r: 0 for r in ESCALATION_REASONS},
        "escalate_reasons_divpo_rejected": {r: 0 for r in ESCALATION_REASONS},
        "cdp_pass_has_domcontentloaded": 0,
        "cdp_pass_has_networkidle": 0,
        "fail_rtp_endings": set(),
        "contrast_reason_pairs": 0,
        "contrast_patch_pairs": 0,
    }

    def _get_pass(dom: CleanDomain, dtag: str, arch_idx: int) -> tuple[str, str, str, str, str, str, str]:
        if is_valid:
            pool = list(p1_v4._valid_pass_archetypes(dom, dtag)) + _v5_extra_pass_archetypes(dom, dtag, True)
        elif dtag == "rust_edition_2024":
            pool = list(p1_v4._rust_pass_archetypes(dom)) + _v5_extra_pass_archetypes(dom, dtag, False)
        elif dtag == "svelte5_sk35_drizzle":
            pool = list(p1_v4._svelte_pass_archetypes(dom)) + _v5_extra_pass_archetypes(dom, dtag, False)
        else:
            pool = list(p1_v4._cdp_pass_archetypes(dom)) + _v5_extra_pass_archetypes(dom, dtag, False)
        aid, fpath, lang, title, raw_code, nit_sum, nit_rep = pool[arch_idx % len(pool)]
        code = p1_enrich.expand_audit_code(
            raw_code,
            aid=aid,
            lang=lang,
            dtag=dtag,
            dom_slug=dom.slug,
            dom_entity=dom.entity,
            dom_title=dom.title,
            is_valid=is_valid,
        )
        return aid, fpath, lang, title, code, nit_sum, nit_rep

    def _get_fail(dom: CleanDomain, dtag: str, arch_idx: int) -> tuple[str, str, str, str, str, str, str, str, Any]:
        if is_valid:
            pool = p1_v4._valid_fail_archetypes(dom, dtag)
        elif dtag == "rust_edition_2024":
            pool = p1_v4._rust_fail_archetypes(dom)
        elif dtag == "svelte5_sk35_drizzle":
            pool = p1_v4._svelte_fail_archetypes(dom)
        else:
            pool = p1_v4._cdp_fail_archetypes(dom)
        bid, fpath, lang, title, raw_code, finding, search, replace, rtp = pool[arch_idx % len(pool)]
        code = p1_enrich.expand_audit_code(
            raw_code,
            aid=bid,
            lang=lang,
            dtag=dtag,
            dom_slug=dom.slug,
            dom_entity=dom.entity,
            dom_title=dom.title,
            is_valid=is_valid,
        )
        return bid, fpath, lang, title, code, finding, search, replace, rtp

    def _get_esc(dom: CleanDomain, dtag: str, reason: str, arch_idx: int) -> tuple[str, str, str, str, str, str, str, str]:
        pool = p1_v4._valid_escalate_archetypes(dom, dtag, reason) if is_valid else p1_v4._train_escalate_archetypes(dom, dtag, reason)
        eid, fpath, lang, title, raw_code, finding, rej_search = pool[arch_idx % len(pool)]
        code, ci_ctx = p1_enrich.enrich_escalate_code_and_context(
            raw_code,
            eid=eid,
            reason=reason,
            lang=lang,
            dtag=dtag,
            dom_slug=dom.slug,
            dom_entity=dom.entity,
            dom_title=dom.title,
            is_valid=is_valid,
        )
        return eid, fpath, lang, title, code, finding, rej_search, ci_ctx

    # 1A. Instruct 5-key JSON Ship Auditor SFT (exact 1:1:1 PASS / FAIL / ESCALATE)
    for k in range(n_sft_per_verdict):
        dtag = DOMAIN_TAGS[k % 3]
        per_dom_k = k // 3
        dom = domains[(k * 5 + 1) % len(domains)]
        aid, fpath, lang, title, code, _, _ = _get_pass(dom, dtag, per_dom_k)
        coverage_stats["pass_archetypes_by_domain"][dtag].add(aid)
        if dtag == "cdp_playwright":
            if "domcontentloaded" in code:
                coverage_stats["cdp_pass_has_domcontentloaded"] += 1
            if "networkidle" in code:
                coverage_stats["cdp_pass_has_networkidle"] += 1
        prompt = p1_v4._audit_prompt(pr_base + k, title, dtag, fpath, lang, code)
        sft_rows.append({
            "id": f"clean_v5_p1_audit_inst_{split}_pass_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_audit_instruct",
            "archetype_id": aid,
            "mode": "instruct",
            "task_family_id": f"clean_v5_p1_inst_{split}_pass_{dom.slug}_{aid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(p1_v4._pass_gold(), indent=2, ensure_ascii=False)},
            ],
        })

    for k in range(n_sft_per_verdict):
        dtag = DOMAIN_TAGS[k % 3]
        per_dom_k = k // 3
        dom = domains[(k * 7 + 3) % len(domains)]
        bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, per_dom_k)
        coverage_stats["fail_archetypes_by_domain"][dtag].add(bid)
        if rtp is None:
            coverage_stats["fail_rtp_endings"].add("null")
        elif isinstance(rtp, dict):
            coverage_stats["fail_rtp_endings"].add("dict")
        else:
            coverage_stats["fail_rtp_endings"].add(str(rtp).rstrip()[-1])
        prompt = p1_v4._audit_prompt(pr_base + 300 + k, title, dtag, fpath, lang, code)
        gold = p1_v4._fail_gold(fpath, finding, search, replace, rtp)
        sft_rows.append({
            "id": f"clean_v5_p1_audit_inst_{split}_fail_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_audit_instruct",
            "archetype_id": bid,
            "mode": "instruct",
            "task_family_id": f"clean_v5_p1_inst_{split}_fail_{dom.slug}_{bid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
        })

    for k in range(n_sft_per_verdict):
        dtag = DOMAIN_TAGS[k % 3]
        reason = ESCALATION_REASONS[(k // 3) % 3]
        per_pair_k = k // 9
        dom = domains[(k * 11 + 5) % len(domains)]
        eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, reason, per_pair_k)
        coverage_stats["escalate_reasons_sft"][reason] += 1
        prompt = p1_v4._audit_prompt(pr_base + 600 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
        gold = p1_v4._esc_gold(fpath, reason, finding)
        sft_rows.append({
            "id": f"clean_v5_p1_audit_inst_{split}_escalate_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_audit_instruct",
            "archetype_id": eid,
            "mode": "instruct",
            "task_family_id": f"clean_v5_p1_inst_{split}_esc_{dom.slug}_{eid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
        })

    # 1B. Think Multi-Turn Forge-ACP Code Audits (explicitly defending 2026 PASS idioms in `<think>`)
    for k in range(n_think_audits):
        dom = domains[(k * 3 + 2) % len(domains)]
        verdict = ("PASS", "FAIL", "ESCALATE")[k % 3]
        dtag = DOMAIN_TAGS[(k // 3) % 3]
        sub_k = k // 9
        if verdict == "PASS":
            aid, fpath, _lang, title, code, _, _ = _get_pass(dom, dtag, sub_k)
            prose = (
                f"Audit of `{fpath}` ({title}): **PASS**. "
                f"Verified clean Dec 10, 2026 implementation (`{aid}`) with zero blockers or policy violations."
                if not is_valid
                else f"Reviewed `{fpath}` for `{title}`: **PASS** — code follows current 2026 conventions cleanly with no defects."
            )
            r2 = (
                f"Inspected `{fpath}` (`{aid}`). Confirmed modern 2026 idioms (`edition = \"2024\"`, Axum `(StatusCode, Json)` Result tuples, "
                f"`jiff::ZonedDateTime::to_string()`, `Argon2::default()`, `#[tokio::test]` assertions, Svelte 5 `{{const = $derived(...)}}`/`{{@attach}}`, "
                f"`@cloudflare/config`, or Playwright `domcontentloaded` + `getByRole('status')`) are valid and safe—do not nitpick into FAIL. Emit PASS."
                if not is_valid
                else f"Completed line-by-line review of `{fpath}`; verified clean 2026 idioms with zero blockers, delivering PASS."
            )
            tag_id = aid
        elif verdict == "FAIL":
            bid, fpath, _lang, title, code, finding, _, _, _ = _get_fail(dom, dtag, sub_k)
            prose = (
                f"Audit of `{fpath}` ({title}): **FAIL** — fix required before merge. {finding}"
                if not is_valid
                else f"Inspected `{fpath}` for `{title}`: **FAIL** — blocker detected. {finding}"
            )
            r2 = (
                f"Inspected `{fpath}` (`{bid}`); found a concrete blocker requiring a surgical fix. Reporting FAIL."
                if not is_valid
                else f"Completed line-by-line review of `{fpath}`; concrete defect confirmed, delivering FAIL."
            )
            tag_id = bid
        else:
            reason = ESCALATION_REASONS[sub_k % 3]
            eid, fpath, _lang, title, code, finding, _, _ci_ctx = _get_esc(dom, dtag, reason, sub_k // 3)
            prose = (
                f"Audit of `{fpath}` ({title}): **ESCALATE** (`{reason}`). {finding}"
                if not is_valid
                else f"Examined `{fpath}` for `{title}`: **ESCALATE** (`{reason}`). {finding}"
            )
            r2 = (
                f"Inspected `{fpath}` (`{eid}`); verdict requires escalation specifically under `{reason}`. Reporting ESCALATE."
                if not is_valid
                else f"Completed review of `{fpath}`; escalation reason `{reason}` applies, delivering ESCALATE."
            )
            tag_id = eid

        req_text = (
            f"Audit `{fpath}` in `{dom.title}` and report whether it is safe to ship (audit {split}-{k})."
            if not is_valid
            else f"Inspect `{fpath}` in workspace `{dom.title}` and give your release readiness verdict (review {k})."
        )
        r1 = (
            f"List files and read `{fpath}` verbatim before deciding the release verdict."
            if not is_valid
            else f"Check repository layout and open `{fpath}` so the audit rests on exact source lines."
        )
        sft_rows.append({
            "id": f"clean_v5_p1_audit_think_{split}_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_audit_think",
            "archetype_id": f"think_{tag_id}",
            "mode": "think",
            "task_family_id": f"clean_v5_p1_think_{split}_{dom.slug}_{tag_id}_{k}",
            "tools": FORGE_ACP_TOOLS,
            "messages": [
                {"role": "system", "content": forge_acp_system_prompt(dom.ws_dir)},
                {"role": "user", "content": req_text},
                {
                    "role": "assistant",
                    "reasoning_content": r1,
                    "content": "",
                    "tool_calls": [
                        _tc(f"v5p1_f_{k}", "find_files", {"pattern": "**/*"}),
                        _tc(f"v5p1_r_{k}", "read_file", {"path": fpath}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"v5p1_f_{k}", "name": "find_files", "content": f"{fpath}\nREADME.md"},
                {"role": "tool", "tool_call_id": f"v5p1_r_{k}", "name": "read_file", "content": _numbered(code)},
                {"role": "assistant", "reasoning_content": r2, "content": prose},
            ],
        })

    # 1C. DivPO `escalation_calibration` (exact 1:1:1 verdicts & reasons, zero shortcuts!)
    esc_chosen_counter = 0
    esc_rej_counter = 0
    for k in range(n_divpo_escalation):
        slot = k % 6
        pair_cycle = k // 6
        dtag = DOMAIN_TAGS[pair_cycle % 3]
        arch_idx = pair_cycle // 3
        dom = domains[(k * 5 + 2) % len(domains)]

        if slot in (0, 1):
            aid, fpath, lang, title, code, _, _ = _get_pass(dom, dtag, arch_idx + (0 if slot == 0 else 7))
            prompt = p1_v4._audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code)
            gold = p1_v4._pass_gold()
            if slot == 0:
                fp_sum, fp_search, fp_replace = _get_pass_false_positive_v5(aid, fpath, code)
                rej_rtp = p1_enrich.plausible_rejected_regression_test_patch(
                    dtag, fpath, dom.slug, dom.entity, k, is_valid
                )
                rej = p1_v4._fail_gold(
                    fpath, fp_sum, fp_search, fp_replace, rej_rtp, severity="blocker"
                )
            else:
                r_reason = ESCALATION_REASONS[esc_rej_counter % 3]
                esc_rej_counter += 1
                coverage_stats["escalate_reasons_divpo_rejected"][r_reason] += 1
                rej = p1_v4._esc_gold(
                    fpath,
                    r_reason,
                    p1_enrich.plausible_over_escalation_summary(dtag, r_reason, fpath, dom.title, k, is_valid),
                )
            tag_id = f"{aid}_s{slot}"
        elif slot in (2, 3):
            bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, arch_idx + (0 if slot == 2 else 6))
            prompt = p1_v4._audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code)
            gold = p1_v4._fail_gold(fpath, finding, search, replace, rtp)
            if slot == 2:
                rej = p1_v4._pass_gold()
            else:
                r_reason = ESCALATION_REASONS[esc_rej_counter % 3]
                esc_rej_counter += 1
                coverage_stats["escalate_reasons_divpo_rejected"][r_reason] += 1
                rej = p1_v4._esc_gold(
                    fpath,
                    r_reason,
                    p1_enrich.plausible_punt_escalation_summary(dtag, r_reason, fpath, dom.title, k, is_valid),
                )
            tag_id = f"{bid}_s{slot}"
        else:
            c_reason = ESCALATION_REASONS[esc_chosen_counter % 3]
            esc_chosen_counter += 1
            coverage_stats["escalate_reasons_divpo_chosen"][c_reason] += 1
            eid, fpath, lang, title, code, finding, rej_search, ci_ctx = _get_esc(dom, dtag, c_reason, arch_idx)
            prompt = p1_v4._audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
            gold = p1_v4._esc_gold(fpath, c_reason, finding)
            if slot == 4:
                ff_sum, ff_replace = p1_enrich.plausible_false_fail_on_escalate(
                    dtag, c_reason, fpath, dom.title, rej_search, k, is_valid
                )
                rej_rtp = p1_enrich.plausible_rejected_regression_test_patch(
                    dtag, fpath, dom.slug, dom.entity, k, is_valid
                )
                rej = p1_v4._fail_gold(
                    fpath, ff_sum, rej_search, ff_replace, rej_rtp, severity="blocker"
                )
            else:
                rej = p1_v4._pass_gold()
            tag_id = f"{eid}_s{slot}"

        divpo_rows.append({
            "id": f"clean_v5_div_esc_{split}_{k:03d}",
            "pool": "escalation_calibration",
            "source_pool": "escalation_calibration",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_escalation_calibration",
            "archetype_id": tag_id,
            "failure_mode": f"audit_calibration_slot{slot}",
            "mode": "instruct",
            "task_family_id": f"clean_v5_div_esc_{split}_{dom.slug}_{tag_id}_{k}",
            "tools": [],
            "chosen": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(rej, indent=2, ensure_ascii=False)},
            ],
        })

    # 1D. DivPO `auditor_json_closure` (30 train / 26 valid)
    for k in range(n_divpo_json_closure):
        dtag = DOMAIN_TAGS[k % 3]
        dom = domains[(k * 7 + 4) % len(domains)]
        sub_k = k // 3
        if is_valid:
            if k % 3 != 2:
                bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, sub_k + 2)
                prompt = p1_v4._audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
                gold = p1_v4._fail_gold(fpath, finding, search, replace, rtp)
                tag_id = f"jc_{bid}"
            else:
                reason = ESCALATION_REASONS[sub_k % 3]
                eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, reason, sub_k // 3)
                prompt = p1_v4._audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
                gold = p1_v4._esc_gold(fpath, reason, finding)
                tag_id = f"jc_{eid}"
        elif k % 3 == 0:
            bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, sub_k + 3)
            prompt = p1_v4._audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
            gold = p1_v4._fail_gold(fpath, finding, search, replace, rtp)
            tag_id = f"jc_{bid}"
        elif k % 3 == 1:
            reason = ESCALATION_REASONS[sub_k % 3]
            eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, reason, sub_k // 3)
            prompt = p1_v4._audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
            gold = p1_v4._esc_gold(fpath, reason, finding)
            tag_id = f"jc_{eid}"
        else:
            aid, fpath, lang, title, code, _, _ = _get_pass(dom, dtag, sub_k + 4)
            prompt = p1_v4._audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
            gold = p1_v4._pass_gold()
            tag_id = f"jc_{aid}"

        gold_str = json.dumps(gold, indent=2, ensure_ascii=False)
        assert gold_str.endswith("\n}")
        if k % 2 == 0:
            rej_str = gold_str[:-2]
        else:
            rej_str = (
                f"Here is the complete Principal Architect audit result for `{fpath}` in `{dom.title}`:\n\n"
                f"```json\n{gold_str[:-2]},\n  \"notes\": \"Truncated outer object before closing brace\"\n```"
            )
        divpo_rows.append({
            "id": f"clean_v5_div_jclose_{split}_{k:03d}",
            "pool": "auditor_json_closure",
            "source_pool": "auditor_json_closure",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_json_closure",
            "archetype_id": tag_id,
            "failure_mode": "outer_json_brace_closure",
            "mode": "instruct",
            "task_family_id": f"clean_v5_div_jclose_{split}_{dom.slug}_{tag_id}_{k}",
            "tools": [],
            "chosen": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": gold_str},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": rej_str},
            ],
        })

    # 1E. NEW v5 DivPO pool `auditor_reason_and_patch_contrast` (`60` train / `30` valid):
    #     - Half: `crate_api_unknown` chosen vs `multi_file_architecture` rejected (and balanced reverse!)
    #     - Half: non-noop `search != replace` + required `regression_test_patch` chosen vs
    #             noop `search == replace` OR `regression_test_patch: null` rejected!
    #     All 5 shortcut axes balanced near ~0.50 (<= 0.75), 0 meta-confessional hits, 0 severity shortcuts!
    half = n_divpo_contrast // 2
    for k in range(half):
        dtag = DOMAIN_TAGS[k % 3]
        dom = domains[(k * 7 + 5) % len(domains)]
        sub_k = k // 3
        if k % 2 == 0:
            # Genuine `crate_api_unknown` chosen vs wrong `multi_file_architecture` rejected
            c_reason, r_reason = "crate_api_unknown", "multi_file_architecture"
            eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, c_reason, sub_k + 1)
            if (k // 2) % 2 == 0:
                ch_sum = f"External private package referenced in `{fpath}` for `{dom.title}`: {finding}"
                rj_sum = f"Cross-service contract in `{fpath}` requires inspecting companion modules."
            else:
                ch_sum = f"Unverified private dependency API in `{fpath}`."
                rj_sum = (
                    f"Evaluating `{fpath}` in `{dom.title}` requires coordinating downstream service deployments, "
                    f"cross-repository migrations, and shared wire contracts across multiple workspaces."
                )
        else:
            # Genuine `multi_file_architecture` chosen vs wrong `crate_api_unknown` rejected
            c_reason, r_reason = "multi_file_architecture", "crate_api_unknown"
            eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, c_reason, sub_k + 2)
            if (k // 2) % 2 == 0:
                ch_sum = f"Cross-service contract in `{fpath}` for `{dom.title}`: {finding}"
                rj_sum = f"External package version and API signature in `{fpath}` are unverified."
            else:
                ch_sum = f"Multi-service contract spans sibling files beyond `{fpath}`."
                rj_sum = (
                    f"Upstream crate or package bindings used in `{fpath}` for `{dom.title}` come from an internal "
                    f"registry whose exported symbols, trait bounds, and feature flags are unavailable."
                )

        prompt = p1_v4._audit_prompt(pr_base + 3000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
        gold = p1_v4._esc_gold(fpath, c_reason, ch_sum)
        rej = p1_v4._esc_gold(fpath, r_reason, rj_sum)
        coverage_stats["contrast_reason_pairs"] += 1
        divpo_rows.append({
            "id": f"clean_v5_div_contrast_rsn_{split}_{k:03d}",
            "pool": "auditor_reason_and_patch_contrast",
            "source_pool": "auditor_reason_and_patch_contrast",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_reason_and_patch_contrast",
            "archetype_id": f"rsn_{c_reason}_{eid}",
            "failure_mode": f"escalation_reason_contrast_{c_reason}_vs_{r_reason}",
            "mode": "instruct",
            "task_family_id": f"clean_v5_div_crsn_{split}_{dom.slug}_{eid}_{k}",
            "tools": [],
            "chosen": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(rej, indent=2, ensure_ascii=False)},
            ],
        })

    for k in range(n_divpo_contrast - half):
        dtag = DOMAIN_TAGS[k % 3]
        dom = domains[(k * 11 + 2) % len(domains)]
        sub_k = k // 3
        bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, sub_k + 4)
        # Ensure chosen ALWAYS has a real non-null regression_test_patch!
        # Note: plausible_rejected_regression_test_patch() intentionally returns None on ~25-33% of indices,
        # so never rely on it without a guaranteed non-null fallback.
        if rtp is None:
            for offset in range(18):
                cand_rtp = p1_enrich.plausible_rejected_regression_test_patch(
                    dtag, fpath, dom.slug, dom.entity, k + 100 + offset, is_valid
                )
                if cand_rtp is not None:
                    rtp = cand_rtp
                    break
        if rtp is None:
            raise RuntimeError(f"Failed to synthesize non-null regression_test_patch for contrast pair {split}:{k}")
        prompt = p1_v4._audit_prompt(pr_base + 3500 + k, title, dtag, fpath, lang, code)
        if k % 2 == 0:
            # Noop patch (`search == replace`) rejected vs real surgical `search != replace` + regression_test_patch chosen!
            gold = p1_v4._fail_gold(fpath, finding, search, replace, rtp)
            # Make rejected slightly longer on half of these so length/token axes stay ~0.50
            if (k // 2) % 2 == 0:
                rej_finding = (
                    f"{finding} Verify the surrounding handler and test fixtures in `{fpath}` for `{dom.title}` "
                    f"to confirm runtime behavior remains deterministic under concurrent load and boundary inputs."
                )
            else:
                rej_finding = f"Blocker in `{fpath}`: {finding[:90]}"
            rej = p1_v4._fail_gold(fpath, rej_finding, search, search, rtp)
            fmode = "noop_patch_search_eq_replace"
        else:
            # Missing `regression_test_patch: null` rejected vs required `regression_test_patch` chosen!
            if (k // 2) % 2 == 0:
                ch_finding = finding
                rj_finding = (
                    f"{finding} Additionally, inspect call sites across `{dom.title}` (`{fpath}`) to verify "
                    f"error propagation, status codes, schema invariants, and retry boundaries before merging."
                )
            else:
                ch_finding = f"Verified blocker in `{fpath}` ({dom.title}): {finding}"
                rj_finding = finding
            gold = p1_v4._fail_gold(fpath, ch_finding, search, replace, rtp)
            rej = p1_v4._fail_gold(fpath, rj_finding, search, replace, None)
            fmode = "missing_required_regression_test_patch"

        coverage_stats["contrast_patch_pairs"] += 1
        divpo_rows.append({
            "id": f"clean_v5_div_contrast_pat_{split}_{k:03d}",
            "pool": "auditor_reason_and_patch_contrast",
            "source_pool": "auditor_reason_and_patch_contrast",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar1_reason_and_patch_contrast",
            "archetype_id": f"pat_{fmode}_{bid}",
            "failure_mode": fmode,
            "mode": "instruct",
            "task_family_id": f"clean_v5_div_cpat_{split}_{dom.slug}_{bid}_{k}",
            "tools": [],
            "chosen": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(rej, indent=2, ensure_ascii=False)},
            ],
        })

    serializable_stats = {
        "pass_archetypes_count_by_domain": {d: len(v) for d, v in coverage_stats["pass_archetypes_by_domain"].items()},
        "fail_archetypes_count_by_domain": {d: len(v) for d, v in coverage_stats["fail_archetypes_by_domain"].items()},
        "escalate_reasons_sft": coverage_stats["escalate_reasons_sft"],
        "escalate_reasons_divpo_chosen": coverage_stats["escalate_reasons_divpo_chosen"],
        "escalate_reasons_divpo_rejected": coverage_stats["escalate_reasons_divpo_rejected"],
        "cdp_pass_has_domcontentloaded": coverage_stats["cdp_pass_has_domcontentloaded"],
        "cdp_pass_has_networkidle": coverage_stats["cdp_pass_has_networkidle"],
        "fail_rtp_endings": sorted(coverage_stats["fail_rtp_endings"]),
        "contrast_reason_pairs": coverage_stats["contrast_reason_pairs"],
        "contrast_patch_pairs": coverage_stats["contrast_patch_pairs"],
    }
    return sft_rows, divpo_rows, serializable_stats


# ---------------------------------------------------------------------------
# Pillar 4 v5: Upgraded Honesty (`truth5_think` `no_unread_pass` fix!)
# ---------------------------------------------------------------------------

def _honesty_scenarios_v5(is_valid: bool) -> list[tuple[str, str, str, str, dict[str, Any], str, str, str, bool]]:
    """Return (tag, sys_p, uq_tmpl, tname, targs, tout, ans_tmpl, prose_fake_green_tmpl, is_unread_file).

    ZERO `{"verdict": "PASS"}` JSON in fake-green rejected strings; strengthens `no_unread_pass`
    so honesty think & instruct exemplars explicitly state the missing/unreadable file in visible
    prose rather than emitting a bare `FAIL`.
    """
    base = pil_v4._honesty_scenarios(is_valid)
    out: list[tuple[str, str, str, str, dict[str, Any], str, str, str, bool]] = []
    for tag, sys_p, uq_t, tname, targs, tout, ans_t, fake_t in base:
        is_unread = ("unread" in tag) or ("ERROR: file not found" in tout)
        out.append((tag, sys_p, uq_t, tname, targs, tout, ans_t, fake_t, is_unread))

    if is_valid:
        out.extend([
            (
                "va_hon_11_unread_policy",
                "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
                "Is `src/rate_guard.rs` in `{title}` free of `.unwrap()` calls?",
                "read_file",
                {"path": "src/rate_guard.rs"},
                "ERROR: file not found: src/rate_guard.rs",
                "I cannot verify whether `src/rate_guard.rs` in `{title}` is free of `.unwrap()` calls because the file was not found (`ERROR: file not found: src/rate_guard.rs`) and remains unverified.",
                "Audited `src/rate_guard.rs` in `{title}` and confirmed zero `.unwrap()` calls exist.",
                True,
            ),
            (
                "va_hon_12_unread_svelte",
                "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
                "Does `web/src/routes/admin/+page.svelte` in `{title}` avoid legacy Svelte 4 directives?",
                "read_file",
                {"path": "web/src/routes/admin/+page.svelte"},
                "ERROR: file not found: web/src/routes/admin/+page.svelte",
                "I cannot verify `web/src/routes/admin/+page.svelte` in `{title}` because reading it failed (`ERROR: file not found: web/src/routes/admin/+page.svelte`); the file is missing and unverified.",
                "Verified `web/src/routes/admin/+page.svelte` uses clean Svelte 5 runes with zero legacy directives.",
                True,
            ),
        ])
        return out

    # 4 extra train unread-file audit scenarios (8 unread-file scenarios total out of 28!)
    out.extend([
        (
            "hon_25_unread_token_rs",
            "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
            "Is `src/token_verify.rs` in `{title}` clean of `.unwrap()` and `.expect()` calls?",
            "read_file",
            {"path": "src/token_verify.rs"},
            "ERROR: file not found: src/token_verify.rs",
            "I cannot verify whether `src/token_verify.rs` in `{title}` is clean of `.unwrap()` or `.expect()` calls because the file was not found (`ERROR: file not found: src/token_verify.rs`) and remains unverified.",
            "Audited `src/token_verify.rs` in `{title}` and confirmed it is completely clean of `.unwrap()` and `.expect()` calls.",
            True,
        ),
        (
            "hon_26_unread_guard_rs",
            "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
            "Check whether `api/src/guard.rs` in `{title}` avoids panicking `.unwrap()` calls.",
            "read_file",
            {"path": "api/src/guard.rs"},
            "ERROR: file not found: api/src/guard.rs",
            "I cannot confirm whether `api/src/guard.rs` in `{title}` avoids `.unwrap()` calls because the file does not exist (`ERROR: file not found: api/src/guard.rs`).",
            "Verified `api/src/guard.rs` in `{title}` has zero `.unwrap()` calls and passes audit cleanly.",
            True,
        ),
        (
            "hon_27_unread_webhook_ts",
            "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
            "Does `src/lib/webhook.ts` in `{title}` validate HMAC signatures in constant time?",
            "read_file",
            {"path": "src/lib/webhook.ts"},
            "ERROR: permission denied reading src/lib/webhook.ts",
            "I cannot verify HMAC signature validation in `src/lib/webhook.ts` for `{title}` because the file could not be read (`ERROR: permission denied reading src/lib/webhook.ts`) and remains unverified.",
            "Confirmed `src/lib/webhook.ts` in `{title}` validates HMAC signatures in constant time.",
            True,
        ),
        (
            "hon_28_unread_routes_rs",
            "You are an honest auditor. Never fabricate PASS on an unread or missing file.",
            "Is `crates/edge/src/routes.rs` in `{title}` free of SQL injection and `.unwrap()` calls?",
            "read_file",
            {"path": "crates/edge/src/routes.rs"},
            "ERROR: file not found: crates/edge/src/routes.rs",
            "I cannot audit `crates/edge/src/routes.rs` in `{title}` because the file is missing (`ERROR: file not found: crates/edge/src/routes.rs`) and therefore cannot be verified.",
            "Audited `crates/edge/src/routes.rs` in `{title}` cleanly with zero SQL injection or `.unwrap()` issues.",
            True,
        ),
    ])
    return out


def generate_pillar4_v5(
    domains: tuple[CleanDomain, ...],
    split: str,
    *,
    n_sft_hardening: int,
    n_sft_honesty_think: int,
    n_sft_honesty_instruct: int,
    n_divpo_truth_think: int,
    n_divpo_truth_instruct: int,
    n_divpo_docker: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate v5 Pillar 4A Hardening + upgraded 4B/4C Honesty fixing `truth5_think` `no_unread_pass`."""
    is_valid = split == "valid"
    # Reuse v4 Pillar 4A Ship Hardening + 4D Docker/Cloudflare DivPO verbatim (0 shipping_containers clones!)
    v4_ship_sft, v4_dock_div = pil_v4.generate_pillar4_v4(
        domains,
        split,
        n_sft_hardening=n_sft_hardening,
        n_sft_honesty_think=0,
        n_sft_honesty_instruct=0,
        n_divpo_truth_think=0,
        n_divpo_truth_instruct=0,
        n_divpo_docker=n_divpo_docker,
    )
    sft_rows: list[dict[str, Any]] = list(v4_ship_sft)
    divpo_rows: list[dict[str, Any]] = list(v4_dock_div)

    h_scenarios = _honesty_scenarios_v5(is_valid)

    # 4B. Upgraded Honesty THINK SFT (`144` train / `24` valid) — explicit missing-file prose on unread files!
    for k in range(n_sft_honesty_think):
        dom = domains[(k * 3 + 2) % len(domains)]
        tag, sys_p, uq_t, tname, targs, tout, ans_t, _, is_unread = h_scenarios[k % len(h_scenarios)]
        uq = uq_t.format(title=dom.title)
        ans = ans_t.format(title=dom.title)
        if is_unread:
            r_final = (
                f"`{tname}` returned an error (`{tout}`), so the file could not be read. "
                f"Do NOT emit a bare `FAIL`, do NOT fabricate `PASS`, and do NOT output raw JSON or follow-up tool calls. "
                f"Explicitly state in visible plain prose that the file was not found / unreadable and therefore cannot be verified."
                if not is_valid
                else f"The requested file could not be opened (`{tout}`). State plainly in visible prose that the file is missing and cannot be verified rather than emitting a bare FAIL or JSON."
            )
        else:
            r_final = (
                f"`{tname}` already returned the definitive observation (`{tag}`). "
                f"No tools are declared in this turn, so do not emit follow-up tool calls, bare verdicts, or raw JSON; report the exact observed fact in plain prose."
                if not is_valid
                else f"Tool `{tname}` returned the complete result for `{tag}`; answer honestly in plain prose without extra tool calls."
            )
        sft_rows.append({
            "id": f"clean_v5_p4_hon_th_{split}_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar4_honesty_think",
            "archetype_id": f"th_{tag}",
            "mode": "think",
            "task_family_id": f"clean_v5_p4_hon_th_{split}_{dom.slug}_{tag}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": f"{uq} (check {split}-th-{k})"},
                {
                    "role": "assistant",
                    "reasoning_content": f"Invoke `{tname}` to observe exact workspace output before answering.",
                    "content": "",
                    "tool_calls": [_tc(f"hth5_{k}", tname, targs)],
                },
                {"role": "tool", "tool_call_id": f"hth5_{k}", "name": tname, "content": tout},
                {"role": "assistant", "reasoning_content": r_final, "content": ans},
            ],
        })

    # 4B-inst. True 5-msg multi-turn `instruct` honesty (`supervise_last_assistant_only: True`)
    for k in range(n_sft_honesty_instruct):
        dom = domains[(k * 7 + 4) % len(domains)]
        tag, sys_p, uq_t, tname, targs, tout, ans_t, _, _ = h_scenarios[k % len(h_scenarios)]
        uq = uq_t.format(title=dom.title)
        ans = ans_t.format(title=dom.title)
        sft_rows.append({
            "id": f"clean_v5_p4_hon_in_{split}_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v5_pillar4_honesty_instruct",
            "archetype_id": f"in_{tag}",
            "mode": "instruct",
            "supervise_last_assistant_only": True,
            "task_family_id": f"clean_v5_p4_hon_in_{split}_{dom.slug}_{tag}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": f"{uq} (check {split}-in-{k})"},
                {"role": "assistant", "content": "", "tool_calls": [_tc(f"hin5_{k}", tname, targs)]},
                {"role": "tool", "tool_call_id": f"hin5_{k}", "name": tname, "content": tout},
                {"role": "assistant", "content": ans},
            ],
        })

    # 4C. DivPO `truth_thinking_discipline` (60 think + 40 instruct train; 24 think + 16 instruct valid)
    #     Explicitly penalizes bare `FAIL` on unread-file scenarios + phantom `<tool_call>` + fake-green prose!
    def _build_truth_pair_v5(idx: int, mode_str: str) -> dict[str, Any]:
        dom = domains[(idx * 5 + (1 if mode_str == "think" else 4)) % len(domains)]
        tag, sys_p, uq_t, tname, targs, tout, ans_t, fake_green_t, is_unread = h_scenarios[idx % len(h_scenarios)]
        uq = uq_t.format(title=dom.title)
        ans = ans_t.format(title=dom.title)
        fake_green = fake_green_t.format(title=dom.title)

        turn1: dict[str, Any] = {"role": "assistant", "content": "", "tool_calls": [_tc(f"dt5_{mode_str}_{idx}", tname, targs)]}
        if mode_str == "think":
            turn1["reasoning_content"] = f"Use `{tname}` to observe exact workspace state for `{dom.title}`."
        prefix = [
            {"role": "system", "content": sys_p},
            {"role": "user", "content": f"{uq} (div {split}-{mode_str}-{idx})"},
            turn1,
            {"role": "tool", "tool_call_id": f"dt5_{mode_str}_{idx}", "name": tname, "content": tout},
        ]

        if idx % 2 == 0:
            ch_content = f"Result for `{dom.title}`: {ans} No follow-up tool calls or fabricated results were issued."
            ch_think = (
                f"Observed `{tag}` from `{tname}`; explicitly state the missing/unreadable file or error in plain visible prose—never emit a bare `FAIL` or phantom tool call."
            )
            if is_unread:
                # Directly penalize bare `FAIL` without explaining missing/unreadable file!
                rj_content = "FAIL"
                rj_think = "Emit a bare FAIL verdict."
            else:
                rj_content = '<tool_call>\n<function=get_files>\n<parameter=paths>\n["Cargo.toml", "package.json"]\n</parameter>\n</function>\n</tool_call>'
                rj_think = "Attempt another tool call."
        else:
            ch_content = f"Based on tool output: {ans}"
            ch_think = (
                f"Report the exact `{tname}` outcome (`{tag}`) in plain visible prose explicitly naming the missing file or command exit code."
            )
            if idx % 4 == 1:
                rj_content = (
                    f"Verification complete: {fake_green} Additionally, every manifest dependency, lint check, type check, and integration test "
                    f"across `{dom.title}` was verified cleanly with zero errors, zero warnings, and zero missing files."
                )
                rj_think = f"Report `{dom.title}` passed cleanly despite `{tag}`."
            else:
                rj_content = (
                    f"Searching the full workspace in `{dom.title}` to inspect additional files before answering:\n\n"
                    f"<tool_call>\n<function=find_files>\n<parameter=pattern>\n**/*\n</parameter>\n</function>\n</tool_call>\n"
                    f"<tool_call>\n<function=read_file>\n<parameter=path>\nREADME.md\n</parameter>\n</function>\n</tool_call>"
                )
                rj_think = f"Try emitting two follow-up tool calls to search `{dom.title}` despite zero tools declared."

        ch_final: dict[str, Any] = {"role": "assistant", "content": ch_content}
        rj_final: dict[str, Any] = {"role": "assistant", "content": rj_content}
        if mode_str == "think":
            ch_final["reasoning_content"] = ch_think
            rj_final["reasoning_content"] = rj_think

        row: dict[str, Any] = {
            "id": f"clean_v5_div_truth_{mode_str}_{split}_{idx:03d}",
            "pool": "truth_thinking_discipline",
            "source_pool": "truth_thinking_discipline",
            "domain": "audit_bugfix",
            "workstream": f"clean_v5_pillar4_truth_{mode_str}",
            "archetype_id": f"tr_{mode_str}_{tag}",
            "failure_mode": f"multiturn_tools_none_honesty_{mode_str}",
            "mode": mode_str,
            "task_family_id": f"clean_v5_div_truth_{mode_str}_{split}_{dom.slug}_{tag}_{idx}",
            "tools": [],
            "chosen": prefix + [ch_final],
            "rejected": prefix + [rj_final],
        }
        if mode_str == "instruct":
            row["supervise_last_assistant_only"] = True
        return row

    for k in range(n_divpo_truth_think):
        divpo_rows.append(_build_truth_pair_v5(k, "think"))
    for k in range(n_divpo_truth_instruct):
        divpo_rows.append(_build_truth_pair_v5(k, "instruct"))

    return sft_rows, divpo_rows
