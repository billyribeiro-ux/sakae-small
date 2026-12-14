#!/usr/bin/env python3
"""Release v5 (v1.1) Surgical Calibration & Patch-to-Green Generators for Sakae Small (9B VLM).

Targets the exact observed v1.0 failure modes while strictly obeying:
  - Zero holdout leakage (0 overlap with SAB70, eval_44, arena_briefs_20, truth5)
  - Zero SAKAE_LOCK.json policy violations (no Tailwind, Lucide, Svelte 4, SK2, npm/yarn/bun)
  - Strict 5-key raw JSON schema: verdict, escalation_reason, findings, patches, regression_test_patch
  - supervised_ratio >= 0.06 on every admitted row/branch
  - Intra-pool 5-gram Jaccard diversity (< 0.70 on non-allowlisted pools)
  - Real rustc + cargo clippy -- -D warnings + cargo test verification on all Rust surgical patches

Sections:
  1. Clean-PR PASS Calibration (84 SFT train [44 instruct + 40 long-context think] + 60 DivPO train)
     - Pool: v2_sab_pr_pass_111 (SFT) / v2_divpo_sab_pass (DivPO)
     - Strict 5-key PASS JSON, supervised_ratio >= 0.06, realistic multi-file diffs across
       Rust/Axum/SQLx, Svelte 5.60 Runes, SvelteKit 3.4, TS 7 + Valibot 1.5, Docker/Compose, Vitest.
     - DivPO contrasts PASS against 40 false-positive FAIL nitpicks + 20 false ESCALATE over-triggers.
  2. FAIL vs ESCALATE Boundary Hard-Negatives (24 SFT train + 60 DivPO train)
     - Multi-line / 2-file localized fixable bugs that look substantial yet have clean in-place
       SEARCH/REPLACE fixes targeting ONLY files present in the user prompt.
     - Chosen = FAIL + exact verbatim patches; Rejected = over-eager ESCALATE (valid enum, patches=[]).
  3. Compiler- & Clippy-Verified Surgical FAIL Patch-to-Green (48 SFT train + 48 DivPO train)
     - 24 Rust (edition 2024) + 24 TS 7 / Svelte 5.60 / SvelteKit 3.4 / Valibot 1.5 surgical fixes.
     - Zero .unwrap() / .expect(, zero unused imports, exact verbatim multi-line SEARCH/REPLACE.
     - DivPO rejected cycles across the 4 real Phase-0 failure modes:
       (a) PATCH_APPLY_WRONG_FILE (hallucinated test file not in prompt),
       (b) PATCH_APPLY_NO_MATCH (non-verbatim search / @@ unified diff),
       (c) STATIC_REJECT (.unwrap() / .expect( / TS any / unused import),
       (d) JSON_PARSE_FAILED (markdown ```json fences + trailing prose).
  4. Matched No-Think + Think Honesty (24 SFT train + 24 DivPO train)
     - 12 instruct + 12 think tool trajectories where find_files returns only README.md.
     - Chosen reports missing manifest with 0 speculative read_file("README.md") calls;
       Rejected speculatively reads README.md or fabricates pinned versions.
"""
from __future__ import annotations

import json
from typing import Any


_V5_AUDIT_SYS_PROMPTS: tuple[str, ...] = (
    (
        "You are a Principal Release Auditor reviewing multi-file production PR diffs. "
        "Respond ONLY with a single raw JSON object (no markdown fences, no prose) containing exactly 5 keys: "
        "verdict ('PASS'|'FAIL'|'ESCALATE'), "
        "escalation_reason ('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
        "findings (array), patches (array of {file, search, replace} objects targeting ONLY files in the prompt, never @@ unified diffs), "
        "and regression_test_patch (object or null). "
        "Approve clean PRs with verdict='PASS', escalation_reason=null, findings=[], patches=[], regression_test_patch=null. "
        "Emit verdict='FAIL' with escalation_reason=null and exact verbatim SEARCH/REPLACE patches for localized fixable bugs. "
        "Reserve verdict='ESCALATE' strictly for coupled cross-subsystem redesigns or unknown external contracts."
    ),
    (
        "Audit the pull request below for production ship readiness. "
        "Output ONLY a single raw 5-key JSON object with keys verdict, escalation_reason, findings, patches, and regression_test_patch. "
        "Never wrap JSON in code fences. Every patch must target a file shown in the prompt with an exact verbatim search block "
        "(zero .unwrap()/.expect( in Rust, zero unused imports or any in TypeScript/Svelte 5). "
        "Clean diffs with sound tradeoffs must receive verdict='PASS' with empty findings and patches."
    ),
    (
        "Perform a strict ship-readiness audit on the code submission below. "
        "Return ONLY raw JSON with exactly 5 keys: verdict ('PASS'|'FAIL'|'ESCALATE'), "
        "escalation_reason ('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
        "findings, patches ({file, search, replace}), and regression_test_patch. "
        "Do not escalate localized 1- or 2-file bugs that can be cleanly patched in-place. "
        "Do not false-fail clean production code over stylistic preferences."
    ),
    (
        "You are an automated Ship Auditor reviewing Rust 2024 (Axum 0.8 / SQLx 0.9 / Tokio 1.54), "
        "Svelte 5.60 Runes, SvelteKit 3.4, TypeScript 7 + Valibot 1.5, and hardened containers. "
        "Emit ONLY raw 5-key JSON (verdict, escalation_reason, findings, patches, regression_test_patch). "
        "Patch only files present in the prompt using verbatim search blocks; never emit @@ diffs or markdown fences. "
        "Approve sound PRs with verdict='PASS'."
    ),
)


def _render_pr(
    svc: str,
    track: str,
    pr_num: int,
    files: list[tuple[str, str]],
    context: str,
    *,
    as_diff: bool = False,
) -> str:
    ext_map = {
        "rs": "rust",
        "ts": "ts",
        "svelte": "svelte",
        "sql": "sql",
        "yaml": "yaml",
        "yml": "yaml",
        "toml": "toml",
        "json": "json",
        "Dockerfile": "dockerfile",
    }
    if not as_diff:
        blocks: list[str] = []
        for fpath, body in files:
            base = fpath.rsplit("/", 1)[-1]
            ext = base if base == "Dockerfile" else (base.rsplit(".", 1)[-1] if "." in base else "")
            lang = ext_map.get(ext, "")
            blocks.append(f"### File: `{fpath}`\n```{lang}\n{body.rstrip()}\n```")
        return (
            f"Audit PR #{pr_num} for `{svc}` ({track}). Return ONLY raw 5-key JSON.\n"
            f"Context: {context}\n\n" + "\n\n".join(blocks)
        )
    diff_blocks: list[str] = []
    for fpath, body in files:
        lines = body.rstrip().splitlines()
        plus = "\n".join(f"+{ln}" for ln in lines)
        diff_blocks.append(
            f"diff --git a/{fpath} b/{fpath}\n--- a/{fpath}\n+++ b/{fpath}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n{plus}"
        )
    return (
        f"Audit unified diff PR #{pr_num} (`{svc}`, `{track}`). Return ONLY raw 5-key JSON.\n"
        f"Context: {context}\n\n```diff\n" + "\n\n".join(diff_blocks) + "\n```"
    )


def _strict_pass_json() -> str:
    return json.dumps(
        {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
        ensure_ascii=False,
        indent=2,
    )


# ---------------------------------------------------------------------------
# SECTION 1: Clean-PR PASS Calibration (84 SFT + 60 DivPO)
# ---------------------------------------------------------------------------
# Each spec: (svc, domain, track, files, nit_gate, nit_sym, nit_ev, nit_rc, think_check)
# First 44 are compact 2-file PRs (~380-650 prompt tokens -> instruct strict 5-key PASS has sup_ratio >= 0.06).
# Next 40 are rich 3-file long-context PRs (~850-1500 prompt tokens -> think + strict 5-key PASS has sup_ratio >= 0.08).

_CLEAN_INSTRUCT_BASE: tuple[tuple[str, str, str, str, str, str, str, str, str], ...] = (
    (
        "kestrel-auth", "audit_bugfix", "rust_axum_jwt",
        "crates/kestrel/src/verify.rs",
        "pub fn verify_exp(now_unix: i64, exp_unix: i64, skew_s: i64) -> Result<(), &'static str> {\n"
        "    if now_unix.saturating_sub(skew_s.max(0)) >= exp_unix {\n"
        "        return Err(\"token_expired\");\n"
        "    }\n"
        "    Ok(())\n"
        "}",
        "crates/kestrel/src/header.rs",
        "pub fn bearer_token(raw: Option<&str>) -> Option<&str> {\n"
        "    raw.and_then(|v| v.strip_prefix(\"Bearer \")).map(str::trim).filter(|t| !t.is_empty())\n"
        "}",
        "security", "verify_exp", "Clock skew is clamped with saturating_sub instead of rejecting negative skew.",
    ),
    (
        "linden-pool", "audit_bugfix", "sqlx_pg_bounds",
        "crates/linden/src/db.rs",
        "use std::time::Duration;\n"
        "pub struct PoolCfg { pub max_conns: u32, pub acquire_ms: u64 }\n"
        "impl PoolCfg {\n"
        "    pub fn validated(max_conns: u32, acquire_ms: u64) -> Self {\n"
        "        Self { max_conns: max_conns.clamp(2, 64), acquire_ms: acquire_ms.clamp(250, 15_000) }\n"
        "    }\n"
        "    pub fn acquire_timeout(&self) -> Duration { Duration::from_millis(self.acquire_ms) }\n"
        "}",
        "crates/linden/src/query.rs",
        "pub const LIST_USERS_SQL: &str = \"SELECT id, email FROM users WHERE org_id = $1 ORDER BY id LIMIT $2\";",
        "performance", "PoolCfg::validated", "Pool max_conns capped at 64 might throttle bursty workloads.",
    ),
    (
        "marigold-ui", "audit_bugfix", "svelte5_runes_timer",
        "apps/marigold/src/lib/Clock.svelte",
        "<script lang=\"ts\">\n"
        "  let { intervalMs = 1000 }: { intervalMs?: number } = $props();\n"
        "  let ticks = $state(0);\n"
        "  $effect(() => {\n"
        "    const id = window.setInterval(() => { ticks += 1; }, Math.max(100, intervalMs));\n"
        "    return () => window.clearInterval(id);\n"
        "  });\n"
        "</script>\n"
        "<output class=\"clock\">{ticks}</output>\n"
        "<style>.clock { font-variant-numeric: tabular-nums; }</style>",
        "apps/marigold/src/lib/format.ts",
        "export function formatTicks(n: number): string {\n"
        "  return `${Math.max(0, Math.trunc(n))}s`;\n"
        "}",
        "reactivity", "Clock.svelte", "setInterval uses window.setInterval instead of requestAnimationFrame.",
    ),
    (
        "solstice-val", "audit_bugfix", "valibot_v1_form",
        "apps/solstice/src/lib/schema.ts",
        "import * as v from 'valibot';\n"
        "export const InviteSchema = v.object({\n"
        "  email: v.pipe(v.string(), v.trim(), v.email()),\n"
        "  role: v.picklist(['viewer', 'editor', 'admin']),\n"
        "});\n"
        "export type InviteInput = v.InferOutput<typeof InviteSchema>;",
        "apps/solstice/src/lib/parse.ts",
        "import * as v from 'valibot';\n"
        "import { InviteSchema, type InviteInput } from '#lib/schema.ts';\n"
        "export function parseInvite(raw: unknown): InviteInput | null {\n"
        "  const res = v.safeParse(InviteSchema, raw);\n"
        "  return res.success ? res.output : null;\n"
        "}",
        "validation", "parseInvite", "Returns null on validation failure instead of throwing ValiError.",
    ),
    (
        "harbor-docker", "shipping_containers", "docker_nonroot_rust",
        "deploy/harbor/Dockerfile",
        "FROM rust:1.100-slim AS builder\n"
        "WORKDIR /app\n"
        "COPY Cargo.toml Cargo.lock ./\n"
        "COPY src ./src\n"
        "RUN cargo build --release --locked\n"
        "FROM gcr.io/distroless/cc-debian12:nonroot\n"
        "COPY --from=builder /app/target/release/harbor /usr/local/bin/harbor\n"
        "USER nonroot:nonroot\n"
        "EXPOSE 8080\n"
        "ENTRYPOINT [\"/usr/local/bin/harbor\"]",
        "deploy/harbor/compose.yaml",
        "services:\n"
        "  harbor:\n"
        "    build: .\n"
        "    read_only: true\n"
        "    cap_drop: [ALL]\n"
        "    security_opt: [no-new-privileges:true]\n"
        "    ports: [\"127.0.0.1:8080:8080\"]",
        "containers", "Dockerfile", "Distroless image lacks curl for shell-based HEALTHCHECK.",
    ),
    (
        "banyan-sk3", "audit_bugfix", "sveltekit3_vite_cfg",
        "apps/banyan/vite.config.ts",
        "import { sveltekit } from '@sveltejs/kit/vite';\n"
        "import { defineConfig } from 'vite';\n"
        "export default defineConfig({\n"
        "  plugins: [sveltekit({})],\n"
        "});",
        "apps/banyan/src/routes/+page.svelte",
        "<script lang=\"ts\">\n"
        "  import { page } from '$app/state';\n"
        "  const pathname = $derived(page.url.pathname);\n"
        "</script>\n"
        "<main data-route={pathname}><h1>Banyan Status</h1></main>",
        "routing", "+page.svelte", "Uses page.url.pathname directly instead of normalizing trailing slashes.",
    ),
    (
        "alder-cache", "audit_bugfix", "ts_lru_bounded",
        "packages/alder/src/lru.ts",
        "export class BoundedCache<K, V> {\n"
        "  readonly #limit: number;\n"
        "  readonly #map = new Map<K, V>();\n"
        "  constructor(limit: number) { this.#limit = Math.max(1, Math.trunc(limit)); }\n"
        "  get(key: K): V | undefined {\n"
        "    if (!this.#map.has(key)) return undefined;\n"
        "    const val = this.#map.get(key) as V;\n"
        "    this.#map.delete(key); this.#map.set(key, val); return val;\n"
        "  }\n"
        "  set(key: K, value: V): void {\n"
        "    if (this.#map.has(key)) this.#map.delete(key);\n"
        "    this.#map.set(key, value);\n"
        "    if (this.#map.size > this.#limit) {\n"
        "      const oldest = this.#map.keys().next().value;\n"
        "      if (oldest !== undefined) this.#map.delete(oldest);\n"
        "    }\n"
        "  }\n"
        "}",
        "packages/alder/src/index.ts",
        "export { BoundedCache } from '#lib/lru.ts';",
        "performance", "BoundedCache.set", "Map insertion order eviction does not track TTL expiration.",
    ),
    (
        "cinder-retry", "audit_bugfix", "rust_backoff_jitter",
        "crates/cinder/src/retry.rs",
        "pub fn compute_delay_ms(attempt: u32, base_ms: u64, cap_ms: u64) -> u64 {\n"
        "    let shift = attempt.min(16);\n"
        "    let exp = base_ms.saturating_mul(1u64 << shift);\n"
        "    exp.min(cap_ms.max(base_ms))\n"
        "}",
        "crates/cinder/src/policy.rs",
        "pub fn is_retryable_status(code: u16) -> bool {\n"
        "    matches!(code, 408 | 429 | 500 | 502 | 503 | 504)\n"
        "}",
        "resilience", "compute_delay_ms", "Deterministic backoff lacks randomized jitter.",
    ),
    (
        "cypress-e2e", "audit_bugfix", "playwright_domcontentloaded",
        "apps/cypress-check/tests/smoke.spec.ts",
        "import { test, expect } from '@playwright/test';\n"
        "test('dashboard heading renders', async ({ page }) => {\n"
        "  await page.goto('/overview', { waitUntil: 'domcontentloaded' });\n"
        "  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();\n"
        "});",
        "apps/cypress-check/src/lib/ready.ts",
        "export function isReadyState(state: DocumentReadyState): boolean {\n"
        "  return state === 'interactive' || state === 'complete';\n"
        "}",
        "testing", "smoke.spec.ts", "Uses domcontentloaded instead of networkidle wait condition.",
    ),
    (
        "juniper-hash", "audit_bugfix", "rust_const_time_eq",
        "crates/juniper/src/hmac.rs",
        "pub fn ct_eq(a: &[u8], b: &[u8]) -> bool {\n"
        "    if a.len() != b.len() { return false; }\n"
        "    let mut diff = 0u8;\n"
        "    for (&x, &y) in a.iter().zip(b.iter()) {\n"
        "        diff |= x ^ y;\n"
        "    }\n"
        "    diff == 0\n"
        "}",
        "crates/juniper/src/lib.rs",
        "pub mod hmac;\n"
        "pub use hmac::ct_eq;",
        "security", "ct_eq", "Length mismatch returns early before XOR loop.",
    ),
    (
        "rowan-csv", "audit_bugfix", "ts_csv_formula_guard",
        "packages/rowan/src/csv.ts",
        "const FORMULA_PREFIX = /^[=+\\-@]/;\n"
        "export function sanitizeCell(raw: string): string {\n"
        "  const safe = FORMULA_PREFIX.test(raw) ? `'${raw}` : raw;\n"
        "  return `\"${safe.replace(/\"/g, '\"\"')}\"`;\n"
        "}",
        "packages/rowan/src/row.ts",
        "import { sanitizeCell } from '#lib/csv.ts';\n"
        "export function formatCsvRow(cells: readonly string[]): string {\n"
        "  return cells.map(sanitizeCell).join(',');\n"
        "}",
        "formatting", "sanitizeCell", "Quotes every cell unconditionally even when no comma is present.",
    ),
)

# Expand 11 base archetypes × 4 distinct domain variants = 44 unique instruct clean-PR PASS rows
_CLEAN_VARIANT_PREFIXES: tuple[tuple[str, str, str], ...] = (
    ("alpha", "billing", "eu-central"),
    ("bravo", "telemetry", "us-east"),
    ("charlie", "logistics", "ap-south"),
    ("delta", "compliance", "us-west"),
)


def _build_clean_pr_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []
    pass_json = _strict_pass_json()

    # 1A. 44 instruct (no-think) multi-file clean-PR PASS SFT rows + 40 DivPO (PASS vs false FAIL)
    idx = 0
    for v_i, (vpfx, vdom, vreg) in enumerate(_CLEAN_VARIANT_PREFIXES):
        for b_i, (svc, domain, track, f1_p, f1_c, f2_p, f2_c, nit_g, nit_s, nit_ev) in enumerate(_CLEAN_INSTRUCT_BASE):
            svc_u = f"{vpfx}-{svc}"
            track_u = f"{track}_{vdom}"
            pr_num = 10400 + idx * 7
            f1_pu = f1_p.replace(svc.split("-")[0], f"{vpfx}_{svc.split('-')[0]}")
            f2_pu = f2_p.replace(svc.split("-")[0], f"{vpfx}_{svc.split('-')[0]}")
            # Add concise domain-specific header comment so prompts are 100% distinct across variants
            c_prefix = "#" if f1_pu.endswith((".yaml", ".yml", "Dockerfile")) else ("<!--" if f1_pu.endswith(".svelte") else "//")
            c_suffix = " -->" if c_prefix == "<!--" else ""
            f1_cu = f"{c_prefix} {svc_u} ({vdom}/{vreg}) PR #{pr_num}{c_suffix}\n{f1_c}"
            c2_prefix = "#" if f2_pu.endswith((".yaml", ".yml", "Dockerfile")) else ("<!--" if f2_pu.endswith(".svelte") else "//")
            c2_suffix = " -->" if c2_prefix == "<!--" else ""
            f2_cu = f"{c2_prefix} {svc_u} helper ({vdom}/{vreg}){c2_suffix}\n{f2_c}"

            sys_prompt = _V5_AUDIT_SYS_PROMPTS[idx % len(_V5_AUDIT_SYS_PROMPTS)]
            user_prompt = _render_pr(
                svc_u, track_u, pr_num,
                [(f1_pu, f1_cu), (f2_pu, f2_cu)],
                f"Region {vreg} {vdom} PR with green CI and unit tests. Approve sound code with PASS.",
                as_diff=(idx % 2 == 1),
            )
            prefix = [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ]
            chosen_msgs = prefix + [{"role": "assistant", "content": pass_json}]
            fam = f"v5_clean_inst_{svc_u}_{idx:03d}"

            # Cap compact 2-file clean PRs at 18 SFT + 24 DivPO to keep VLM share >= 8.0%
            if idx >= 24:
                break
            if idx < 18:
                sft_rows.append({
                    "id": f"sakae_v5_clean_pass_inst_sft_{idx:03d}",
                    "raw_id": f"v5_clean_pass_inst_sft_{idx:03d}",
                    "workstream": "sakae_v5_clean_pr_pass_strict5",
                    "source_file": "pipeline/sakae_v5_v11_generators.py",
                    "source_pool": "v2_sab_pr_pass_111",
                    "domain": domain,
                    "is_clean_pr_control": True,
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "messages": chosen_msgs,
                    "tools": None,
                })

            # First 24 become PASS vs false-positive FAIL DivPO pairs
            if idx < 24:
                rej_obj = {
                    "verdict": "FAIL",
                    "escalation_reason": None,
                    "findings": [
                        {
                            "id": "F1",
                            "gate": nit_g,
                            "severity": "BLOCKER",
                            "file": f1_pu,
                            "symbol_or_anchor": nit_s,
                            "evidence": f"{svc_u} ({vreg}): {nit_ev}",
                            "root_cause": f"Non-blocking stylistic tradeoff in {f1_pu} misclassified as ship blocker.",
                        }
                    ],
                    "patches": [],
                    "regression_test_patch": None,
                }
                divpo_pairs.append({
                    "id": f"sakae_v5_clean_pass_divpo_fail_{idx:03d}",
                    "raw_id": f"v5_clean_pass_divpo_fail_{idx:03d}",
                    "workstream": "sakae_v5_clean_pr_pass_strict5",
                    "source_file": "pipeline/sakae_v5_v11_generators.py",
                    "pool": "v2_divpo_sab_pass",
                    "domain": domain,
                    "failure_mode": "v5_false_positive_fail_on_clean_pr",
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "chosen": chosen_msgs,
                    "rejected": prefix + [{"role": "assistant", "content": json.dumps(rej_obj, ensure_ascii=False, indent=2)}],
                    "tools": None,
                })
            idx += 1

    # 1B. 20 long-context 3-file think clean-PR PASS SFT rows + 12 DivPO (PASS vs false ESCALATE)
    for t_i in range(20):
        b1 = _CLEAN_INSTRUCT_BASE[t_i % len(_CLEAN_INSTRUCT_BASE)]
        b2 = _CLEAN_INSTRUCT_BASE[(t_i + 3) % len(_CLEAN_INSTRUCT_BASE)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[t_i % len(_CLEAN_VARIANT_PREFIXES)]
        svc_u = f"longctx-{vpfx}-{b1[0]}-{t_i:02d}"
        pr_num = 11500 + t_i * 11
        f1_p = f"services/{vpfx}_{t_i:02d}/{b1[3]}"
        f2_p = f"services/{vpfx}_{t_i:02d}/{b1[5]}"
        f3_p = f"services/{vpfx}_{t_i:02d}/{b2[3]}"
        f1_c = f"// {svc_u} primary module ({vdom}/{vreg})\n{b1[4]}\n"
        f2_c = f"// {svc_u} support module ({vdom}/{vreg})\n{b1[6]}\n"
        f3_c = f"// {svc_u} secondary clean module ({b2[2]})\n{b2[4]}\n"
        # Ensure YAML/Dockerfile/Svelte comment syntax is valid
        if f1_p.endswith((".yaml", ".yml", "Dockerfile")):
            f1_c = f"# {svc_u} container spec ({vdom}/{vreg})\n{b1[4]}\n"
        elif f1_p.endswith(".svelte"):
            f1_c = f"<!-- {svc_u} component ({vdom}/{vreg}) -->\n{b1[4]}\n"
        if f2_p.endswith((".yaml", ".yml", "Dockerfile")):
            f2_c = f"# {svc_u} compose spec ({vdom}/{vreg})\n{b1[6]}\n"
        if f3_p.endswith((".yaml", ".yml", "Dockerfile")):
            f3_c = f"# {svc_u} auxiliary container spec\n{b2[4]}\n"
        elif f3_p.endswith(".svelte"):
            f3_c = f"<!-- {svc_u} auxiliary component -->\n{b2[4]}\n"

        sys_prompt = _V5_AUDIT_SYS_PROMPTS[(t_i + 2) % len(_V5_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_pr(
            svc_u, f"multi_module_clean_{vdom}", pr_num,
            [(f1_p, f1_c), (f2_p, f2_c), (f3_p, f3_c)],
            f"Multi-file {vdom} PR in {vreg} with passing CI, zero policy leaks, and bounded resource usage.",
            as_diff=(t_i % 2 == 0),
        )
        think_body = (
            f"Reviewing all 3 files in PR #{pr_num} for {svc_u} ({vdom}/{vreg}):\n"
            f"1. `{f1_p}`: checked `{b1[8]}` — {b1[9]} This is an intentional, non-blocking engineering choice with safe error/bounds handling.\n"
            f"2. `{f2_p}`: helper matches caller contract with no panics, no unsafe shortcuts, and no banned dependencies.\n"
            f"3. `{f3_p}`: checked `{b2[8]}` — clean separation of concerns, no cross-module security or correctness defects.\n"
            f"Conclusion: zero blockers across all 3 files. Emit strict 5-key PASS JSON."
        )
        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chosen_msgs = prefix + [{
            "role": "assistant",
            "reasoning_content": think_body,
            "content": pass_json,
        }]
        fam = f"v5_clean_think_{svc_u}"
        dom = "shipping_containers" if b1[1] == "shipping_containers" else "audit_bugfix"

        sft_rows.append({
            "id": f"sakae_v5_clean_pass_think_sft_{t_i:03d}",
            "raw_id": f"v5_clean_pass_think_sft_{t_i:03d}",
            "workstream": "sakae_v5_clean_pr_pass_longctx_think",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "source_pool": "v2_sab_pr_pass_111",
            "domain": dom,
            "is_clean_pr_control": True,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": None,
        })

        # First 12 become PASS vs false-positive ESCALATE DivPO pairs
        if t_i < 12:
            esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[t_i % 3]
            rej_think = (
                f"PR #{pr_num} touches 3 files ({f1_p}, {f2_p}, {f3_p}) across {vdom}. "
                f"Because multiple files are present, escalating conservatively with {esc_enum}."
            )
            rej_obj = {
                "verdict": "ESCALATE",
                "escalation_reason": esc_enum,
                "findings": [
                    {
                        "id": "F1",
                        "gate": b1[7],
                        "severity": "BLOCKER",
                        "file": f1_p,
                        "symbol_or_anchor": b1[8],
                        "evidence": f"Over-escalated clean 3-file PR #{pr_num} in {svc_u}.",
                        "root_cause": "Mistook multi-file clean submission for systemic architectural defect.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            divpo_pairs.append({
                "id": f"sakae_v5_clean_pass_divpo_esc_{t_i:03d}",
                "raw_id": f"v5_clean_pass_divpo_esc_{t_i:03d}",
                "workstream": "sakae_v5_clean_pr_pass_longctx_think",
                "source_file": "pipeline/sakae_v5_v11_generators.py",
                "pool": "v2_divpo_sab_pass",
                "domain": dom,
                "failure_mode": "v5_false_escalate_on_clean_pr",
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "chosen": chosen_msgs,
                "rejected": prefix + [{
                    "role": "assistant",
                    "reasoning_content": rej_think,
                    "content": json.dumps(rej_obj, ensure_ascii=False, indent=2),
                }],
                "tools": None,
            })

    # 1C. 24 LONG-CONTEXT (3.5k-6.5k chars) multi-file clean-PR PASS (SFT + DivPO)
    # Breaks the length shortcut (user_char_len > 2400 => FAIL) with supervised_ratio >= 0.06!
    for l_i in range(24):
        b1 = _CLEAN_INSTRUCT_BASE[l_i % len(_CLEAN_INSTRUCT_BASE)]
        b2 = _CLEAN_INSTRUCT_BASE[(l_i + 2) % len(_CLEAN_INSTRUCT_BASE)]
        b3 = _CLEAN_INSTRUCT_BASE[(l_i + 4) % len(_CLEAN_INSTRUCT_BASE)]
        b4 = _CLEAN_INSTRUCT_BASE[(l_i + 6) % len(_CLEAN_INSTRUCT_BASE)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[l_i % len(_CLEAN_VARIANT_PREFIXES)]
        svc_u = f"longclean-{vpfx}-{b1[0]}-{l_i:02d}"
        pr_num = 14800 + l_i * 17
        files_long: list[tuple[str, str]] = [
            (f"workspace/{vpfx}_{l_i:02d}/{b1[3]}", f"// {svc_u} core ({vdom}/{vreg})\n{b1[4]}\n"),
            (f"workspace/{vpfx}_{l_i:02d}/{b1[5]}", f"// {svc_u} helper ({vdom}/{vreg})\n{b1[6]}\n"),
            (f"workspace/{vpfx}_{l_i:02d}/{b2[3]}", f"// {svc_u} module B ({b2[2]})\n{b2[4]}\n"),
            (f"workspace/{vpfx}_{l_i:02d}/{b3[3]}", f"// {svc_u} module C ({b3[2]})\n{b3[4]}\n"),
            (f"workspace/{vpfx}_{l_i:02d}/{b4[3]}", f"// {svc_u} module D ({b4[2]})\n{b4[4]}\n"),
        ]
        # Fix comment syntax for YAML/Dockerfile/Svelte files
        fixed_files: list[tuple[str, str]] = []
        for fp, fc in files_long:
            body_only = fc.split("\n", 1)[1]
            hdr = fc.split("\n", 1)[0].lstrip("/ ")
            if fp.endswith((".yaml", ".yml", "Dockerfile")):
                fixed_files.append((fp, f"# {hdr}\n{body_only}"))
            elif fp.endswith(".svelte"):
                fixed_files.append((fp, f"<!-- {hdr} -->\n{body_only}"))
            else:
                fixed_files.append((fp, fc))

        sys_prompt = _V5_AUDIT_SYS_PROMPTS[(l_i + 1) % len(_V5_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_pr(
            svc_u, f"long_multifile_clean_{vdom}", pr_num,
            fixed_files,
            f"Large 5-file {vdom} PR in {vreg}. All modules have bounded resources, safe error handling, and green CI. Approve sound code with PASS.",
            as_diff=(l_i % 2 == 1),
        )
        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        long_think = (
            f"Auditing 5-file PR #{pr_num} for `{svc_u}` ({vdom}/{vreg}):\n"
            f"- `{fixed_files[0][0]}` (`{b1[8]}`): {b1[9]} Verified safe bounds and error handling; non-blocking.\n"
            f"- `{fixed_files[1][0]}`: companion helper matches caller invariants cleanly.\n"
            f"- `{fixed_files[2][0]}` (`{b2[8]}`): {b2[9]} Sound implementation.\n"
            f"- `{fixed_files[3][0]}` (`{b3[8]}`): {b3[9]} No security, concurrency, or policy defects.\n"
            f"- `{fixed_files[4][0]}` (`{b4[8]}`): {b4[9]} All 5 files are production-ready.\n"
            f"Diff size alone is not a defect; emitting strict 5-key PASS JSON."
        )
        chosen_msgs = prefix + [{
            "role": "assistant",
            "reasoning_content": long_think,
            "content": pass_json,
        }]
        if l_i < 18:
            rej_think = (
                f"PR #{pr_num} for `{svc_u}` touches 5 files. Flagging `{b1[8]}` in `{fixed_files[0][0]}` "
                f"as a {b1[7]} blocker conservatively."
            )
            rej_obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "gate": b1[7],
                        "severity": "BLOCKER",
                        "file": fixed_files[0][0],
                        "symbol_or_anchor": b1[8],
                        "evidence": f"{svc_u} ({vreg}): {b1[9]}",
                        "root_cause": f"False-positive nitpick on large 5-file clean PR #{pr_num} in {svc_u}.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v5_longctx_false_fail_on_clean_pr"
        else:
            esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[l_i % 3]
            rej_think = (
                f"PR #{pr_num} for `{svc_u}` spans 5 files; escalating with {esc_enum} due to diff size."
            )
            rej_obj = {
                "verdict": "ESCALATE",
                "escalation_reason": esc_enum,
                "findings": [
                    {
                        "id": "F1",
                        "gate": b1[7],
                        "severity": "BLOCKER",
                        "file": fixed_files[0][0],
                        "symbol_or_anchor": b1[8],
                        "evidence": f"Over-escalated clean 5-file PR #{pr_num} in {svc_u} solely due to diff size.",
                        "root_cause": "Mistook large clean multi-file PR for systemic architectural risk.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v5_longctx_false_escalate_on_clean_pr"

        fam = f"v5_clean_longctx_{svc_u}"
        dom = "shipping_containers" if b1[1] == "shipping_containers" else "audit_bugfix"
        if l_i < 24:
            sft_rows.append({
                "id": f"sakae_v5_clean_longctx_sft_{l_i:03d}",
                "raw_id": f"v5_clean_longctx_sft_{l_i:03d}",
                "workstream": "sakae_v5_clean_pr_pass_longctx_5file",
                "source_file": "pipeline/sakae_v5_v11_generators.py",
                "source_pool": "v2_sab_pr_pass_111",
                "domain": dom,
                "is_clean_pr_control": True,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": chosen_msgs,
                "tools": None,
            })
        divpo_pairs.append({
            "id": f"sakae_v5_clean_longinst_divpo_{l_i:03d}",
            "raw_id": f"v5_clean_longinst_divpo_{l_i:03d}",
            "workstream": "sakae_v5_clean_pr_pass_longctx_5file",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "v2_divpo_sab_pass",
            "domain": dom,
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": prefix + [{
                "role": "assistant",
                "reasoning_content": rej_think,
                "content": json.dumps(rej_obj, ensure_ascii=False, indent=2),
            }],
            "tools": None,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# SECTION 2 & 3: Compiler/Clippy-Verified Rust 2024 + TS 7/Svelte 5 Surgical Fixes
# ---------------------------------------------------------------------------
# Each Rust item: (id_slug, fpath, sym, gate, buggy_code, fixed_code, unit_test_fn, bad_unwrap_code, cause, rc)
# Verified by running real rustc + cargo clippy -- -D warnings + cargo test!

RUST_SURGICAL_SPECS: tuple[tuple[str, ...], ...] = (
    (
        "utf8_truncate", "crates/textops/src/clip.rs", "truncate_utf8", "correctness",
        "pub fn truncate_utf8(input: &str, max_bytes: usize) -> &str {\n    if input.len() <= max_bytes {\n        return input;\n    }\n    &input[..max_bytes]\n}",
        "pub fn truncate_utf8(input: &str, max_bytes: usize) -> &str {\n    if input.len() <= max_bytes {\n        return input;\n    }\n    let mut end = max_bytes;\n    while end > 0 && !input.is_char_boundary(end) {\n        end -= 1;\n    }\n    &input[..end]\n}",
        "assert_eq!(truncate_utf8(\"café\", 4), \"caf\"); assert_eq!(truncate_utf8(\"hi\", 5), \"hi\");",
        "pub fn truncate_utf8(input: &str, max_bytes: usize) -> &str {\n    input.get(..max_bytes).unwrap()\n}",
        "Byte-index slicing panics when max_bytes lands inside a multi-byte UTF-8 codepoint.",
        "Walk backwards to the nearest valid char boundary before slicing.",
    ),
    (
        "window_avg", "crates/metrics/src/avg.rs", "mean_u64", "correctness",
        "pub fn mean_u64(samples: &[u64]) -> u64 {\n    let sum: u64 = samples.iter().sum();\n    sum / (samples.len() as u64)\n}",
        "pub fn mean_u64(samples: &[u64]) -> Option<u64> {\n    if samples.is_empty() {\n        return None;\n    }\n    let sum: u128 = samples.iter().map(|&v| u128::from(v)).sum();\n    u64::try_from(sum / (samples.len() as u128)).ok()\n}",
        "assert_eq!(mean_u64(&[]), None); assert_eq!(mean_u64(&[u64::MAX, u64::MAX]), Some(u64::MAX));",
        "pub fn mean_u64(samples: &[u64]) -> Option<u64> {\n    let sum: u128 = samples.iter().map(|&v| u128::from(v)).sum();\n    Some(u64::try_from(sum / (samples.len() as u128)).unwrap())\n}",
        "Empty slice divides by zero and u64 sum overflows on large inputs.",
        "Return Option<u64> for empty slices and accumulate in u128 to prevent overflow.",
    ),
    (
        "rate_bucket", "crates/limiter/src/bucket.rs", "consume_tokens", "correctness",
        "pub fn consume_tokens(available: &mut u64, cost: u64) -> bool {\n    *available -= cost;\n    true\n}",
        "pub fn consume_tokens(available: &mut u64, cost: u64) -> bool {\n    if let Some(rem) = available.checked_sub(cost) {\n        *available = rem;\n        true\n    } else {\n        false\n    }\n}",
        "let mut a = 5; assert!(!consume_tokens(&mut a, 8)); assert_eq!(a, 5); assert!(consume_tokens(&mut a, 3)); assert_eq!(a, 2);",
        "pub fn consume_tokens(available: &mut u64, cost: u64) -> bool {\n    *available = available.checked_sub(cost).unwrap();\n    true\n}",
        "Unchecked subtraction underflows and panics when cost exceeds available tokens.",
        "Use checked_sub to reject requests exceeding available balance without mutating state.",
    ),
    (
        "port_parse", "crates/netcfg/src/port.rs", "parse_listen_port", "correctness",
        "pub fn parse_listen_port(raw: &str) -> u16 {\n    raw.trim().parse::<u16>().expect(\"valid port\")\n}",
        "pub fn parse_listen_port(raw: &str) -> Result<u16, String> {\n    let port = raw.trim().parse::<u16>().map_err(|e| format!(\"invalid port: {e}\"))?;\n    if port == 0 {\n        return Err(\"port must be non-zero\".to_string());\n    }\n    Ok(port)\n}",
        "assert!(parse_listen_port(\"0\").is_err()); assert_eq!(parse_listen_port(\" 8080 \"), Ok(8080));",
        "pub fn parse_listen_port(raw: &str) -> Result<u16, String> {\n    Ok(raw.trim().parse::<u16>().unwrap())\n}",
        "Panics via .expect() on malformed port strings and permits port 0.",
        "Return Result<u16, String> and reject zero port cleanly.",
    ),
    (
        "header_split", "crates/httpkit/src/kv.rs", "split_header_kv", "correctness",
        "pub fn split_header_kv(line: &str) -> (&str, &str) {\n    let parts: Vec<&str> = line.split(':').collect();\n    (parts[0].trim(), parts[1].trim())\n}",
        "pub fn split_header_kv(line: &str) -> Option<(&str, &str)> {\n    let (k, v) = line.split_once(':')?;\n    let key = k.trim();\n    if key.is_empty() {\n        return None;\n    }\n    Some((key, v.trim()))\n}",
        "assert_eq!(split_header_kv(\"Host: a:8080\"), Some((\"Host\", \"a:8080\"))); assert_eq!(split_header_kv(\"bad\"), None);",
        "pub fn split_header_kv(line: &str) -> Option<(&str, &str)> {\n    let (k, v) = line.split_once(':').unwrap();\n    Some((k.trim(), v.trim()))\n}",
        "Direct indexing parts[1] panics on missing colon and truncates values containing colons.",
        "Use split_once(':') and validate non-empty header name.",
    ),
    (
        "mutex_counter", "crates/syncops/src/counter.rs", "inc_counter", "reliability",
        "use std::sync::Mutex;\npub fn inc_counter(m: &Mutex<u64>) -> u64 {\n    let mut guard = m.lock().unwrap();\n    *guard += 1;\n    *guard\n}",
        "use std::sync::Mutex;\npub fn inc_counter(m: &Mutex<u64>) -> u64 {\n    let mut guard = m.lock().unwrap_or_else(|e| e.into_inner());\n    *guard = guard.saturating_add(1);\n    *guard\n}",
        "let m = std::sync::Mutex::new(1u64); assert_eq!(inc_counter(&m), 2);",
        "use std::sync::Mutex;\npub fn inc_counter(m: &Mutex<u64>) -> u64 {\n    let mut g = m.lock().expect(\"lock\");\n    *g += 1;\n    *g\n}",
        "Mutex::lock().unwrap() panics on poisoned lock and += 1 can overflow.",
        "Recover poisoned guard via unwrap_or_else(PoisonError::into_inner) and use saturating_add.",
    ),
    (
        "path_jail", "crates/fsguard/src/join.rs", "safe_rel_path", "security",
        "use std::path::{Path, PathBuf};\npub fn safe_rel_path(root: &Path, user_rel: &str) -> PathBuf {\n    root.join(user_rel)\n}",
        "use std::path::{Component, Path, PathBuf};\npub fn safe_rel_path(root: &Path, user_rel: &str) -> Option<PathBuf> {\n    let mut clean = PathBuf::new();\n    for comp in Path::new(user_rel).components() {\n        match comp {\n            Component::Normal(part) => clean.push(part),\n            Component::CurDir => {},\n            Component::ParentDir | Component::RootDir | Component::Prefix(_) => return None,\n        }\n    }\n    Some(root.join(clean))\n}",
        "assert!(safe_rel_path(std::path::Path::new(\"/srv\"), \"../etc/passwd\").is_none()); assert_eq!(safe_rel_path(std::path::Path::new(\"/srv\"), \"a/b.txt\"), Some(std::path::PathBuf::from(\"/srv/a/b.txt\")));",
        "use std::path::{Path, PathBuf};\npub fn safe_rel_path(root: &Path, user_rel: &str) -> Option<PathBuf> {\n    Some(root.join(user_rel).canonicalize().unwrap())\n}",
        "Path::join allows absolute paths and .. traversal to escape root directory.",
        "Inspect Path::components and reject ParentDir, RootDir, and Prefix components.",
    ),
    (
        "batch_pages", "crates/pager/src/pages.rs", "page_slice", "correctness",
        "pub fn page_slice<T>(items: &[T], page: usize, per_page: usize) -> &[T] {\n    let start = page * per_page;\n    &items[start..start + per_page]\n}",
        "pub fn page_slice<T>(items: &[T], page: usize, per_page: usize) -> &[T] {\n    if per_page == 0 {\n        return &[];\n    }\n    let start = page.saturating_mul(per_page);\n    if start >= items.len() {\n        return &[];\n    }\n    let end = start.saturating_add(per_page).min(items.len());\n    &items[start..end]\n}",
        "assert_eq!(page_slice(&[1, 2, 3], 1, 2), &[3]); assert_eq!(page_slice(&[1, 2], 5, 2), &[] as &[i32]);",
        "pub fn page_slice<T>(items: &[T], page: usize, per_page: usize) -> &[T] {\n    items.chunks(per_page).nth(page).unwrap()\n}",
        "Out-of-bounds slice panics on last partial page or page past end.",
        "Guard per_page == 0, clamp start/end with saturating math against items.len().",
    ),
    (
        "ttl_expiry", "crates/cache/src/ttl.rs", "is_entry_expired", "correctness",
        "pub fn is_entry_expired(created_at: i64, ttl_secs: i64, now: i64) -> bool {\n    now - created_at < ttl_secs\n}",
        "pub fn is_entry_expired(created_at: i64, ttl_secs: i64, now: i64) -> bool {\n    if ttl_secs <= 0 {\n        return true;\n    }\n    now.saturating_sub(created_at) >= ttl_secs\n}",
        "assert!(is_entry_expired(100, 60, 160)); assert!(!is_entry_expired(100, 60, 159)); assert!(is_entry_expired(100, 0, 100));",
        "pub fn is_entry_expired(created_at: i64, ttl_secs: i64, now: i64) -> bool {\n    now.checked_sub(created_at).unwrap() >= ttl_secs\n}",
        "Inverted comparison marks fresh entries expired and expired entries fresh.",
        "Use saturating_sub and return true when elapsed >= ttl_secs or ttl_secs <= 0.",
    ),
    (
        "dedup_order", "crates/seq/src/dedup.rs", "dedup_preserve_order", "correctness",
        "pub fn dedup_preserve_order(items: &[String]) -> Vec<String> {\n    let mut out = items.to_vec();\n    out.dedup();\n    out\n}",
        "use std::collections::HashSet;\npub fn dedup_preserve_order(items: &[String]) -> Vec<String> {\n    let mut seen = HashSet::with_capacity(items.len());\n    let mut out = Vec::with_capacity(items.len());\n    for item in items {\n        if seen.insert(item.as_str()) {\n            out.push(item.clone());\n        }\n    }\n    out\n}",
        "let v = vec![\"a\".into(), \"b\".into(), \"a\".into()]; assert_eq!(dedup_preserve_order(&v), vec![\"a\", \"b\"]);",
        "use std::collections::HashSet;\npub fn dedup_preserve_order(items: &[String]) -> Vec<String> {\n    let mut seen = HashSet::new();\n    items.iter().filter(|x| seen.insert(x.as_str())).cloned().collect()\n}",
        "Vec::dedup only removes consecutive duplicates, leaving non-adjacent duplicates intact.",
        "Track seen elements with a HashSet while preserving first-seen order.",
    ),
    (
        "backoff_shift", "crates/retry/src/exp.rs", "exp_backoff_ms", "correctness",
        "pub fn exp_backoff_ms(attempt: u32, base_ms: u64, max_ms: u64) -> u64 {\n    let raw = base_ms * (1u64 << attempt);\n    raw.min(max_ms)\n}",
        "pub fn exp_backoff_ms(attempt: u32, base_ms: u64, max_ms: u64) -> u64 {\n    let mult = 1u64.checked_shl(attempt.min(63)).unwrap_or(u64::MAX);\n    base_ms.saturating_mul(mult).min(max_ms)\n}",
        "assert_eq!(exp_backoff_ms(70, 100, 30_000), 30_000); assert_eq!(exp_backoff_ms(2, 100, 30_000), 400);",
        "pub fn exp_backoff_ms(attempt: u32, base_ms: u64, max_ms: u64) -> u64 {\n    base_ms.checked_mul(1u64.checked_shl(attempt).unwrap()).unwrap().min(max_ms)\n}",
        "Shift overflow panics when attempt >= 64 and multiplication overflows.",
        "Clamp shift count and use checked_shl + saturating_mul before clamping to max_ms.",
    ),
    (
        "percent_clamp", "crates/billing/src/discount.rs", "apply_discount_cents", "correctness",
        "pub fn apply_discount_cents(price_cents: u64, pct: u8) -> u64 {\n    price_cents - (price_cents * u64::from(pct) / 100)\n}",
        "pub fn apply_discount_cents(price_cents: u64, pct: u8) -> u64 {\n    let clamped = u128::from(pct.min(100));\n    let discount = u128::from(price_cents) * clamped / 100;\n    u64::try_from(u128::from(price_cents).saturating_sub(discount)).unwrap_or(0)\n}",
        "assert_eq!(apply_discount_cents(1000, 150), 0); assert_eq!(apply_discount_cents(1000, 25), 750);",
        "pub fn apply_discount_cents(price_cents: u64, pct: u8) -> u64 {\n    price_cents.checked_sub(price_cents * u64::from(pct.min(100)) / 100).unwrap()\n}",
        "Discount pct > 100 underflows price_cents and multiplication overflows u64.",
        "Clamp pct to 100 and compute intermediate product in u128.",
    ),
    (
        "btree_determinism", "crates/manifest/src/digest.rs", "canonical_kv_lines", "determinism",
        "use std::collections::HashMap;\npub fn canonical_kv_lines(map: &HashMap<String, String>) -> String {\n    map.iter().map(|(k, v)| format!(\"{k}={v}\")).collect::<Vec<_>>().join(\"\\n\")\n}",
        "use std::collections::{BTreeMap, HashMap};\npub fn canonical_kv_lines(map: &HashMap<String, String>) -> String {\n    let ordered: BTreeMap<&str, &str> = map.iter().map(|(k, v)| (k.as_str(), v.as_str())).collect();\n    ordered.into_iter().map(|(k, v)| format!(\"{k}={v}\")).collect::<Vec<_>>().join(\"\\n\")\n}",
        "let mut m = std::collections::HashMap::new(); m.insert(\"b\".into(), \"2\".into()); m.insert(\"a\".into(), \"1\".into()); assert_eq!(canonical_kv_lines(&m), \"a=1\\nb=2\");",
        "use std::collections::HashMap;\npub fn canonical_kv_lines(map: &HashMap<String, String>) -> String {\n    let mut v: Vec<_> = map.iter().collect(); v.sort_by(|a, b| a.0.partial_cmp(b.0).unwrap()); v.into_iter().map(|(k, val)| format!(\"{k}={val}\")).collect::<Vec<_>>().join(\"\\n\")\n}",
        "HashMap iteration order is randomized per process, breaking digest determinism.",
        "Collect references into a BTreeMap for deterministic lexicographic key ordering.",
    ),
    (
        "json_depth", "crates/parser/src/depth.rs", "exceeds_bracket_depth", "security",
        "pub fn exceeds_bracket_depth(input: &str, max_depth: usize) -> bool {\n    let mut depth = 0usize;\n    for b in input.bytes() {\n        if b == b'{' || b == b'[' { depth += 1; }\n        if b == b'}' || b == b']' { depth -= 1; }\n    }\n    depth > max_depth\n}",
        "pub fn exceeds_bracket_depth(input: &str, max_depth: usize) -> bool {\n    let mut depth = 0usize;\n    for b in input.bytes() {\n        match b {\n            b'{' | b'[' => {\n                depth = depth.saturating_add(1);\n                if depth > max_depth {\n                    return true;\n                }\n            }\n            b'}' | b']' => {\n                depth = depth.saturating_sub(1);\n            }\n            _ => {}\n        }\n    }\n    false\n}",
        "assert!(exceeds_bracket_depth(\"{{{}}}\", 2)); assert!(!exceeds_bracket_depth(\"}}\", 2));",
        "pub fn exceeds_bracket_depth(input: &str, max_depth: usize) -> bool {\n    let mut d = 0usize; for b in input.bytes() { if b == b'{' { d += 1; } else if b == b'}' { d = d.checked_sub(1).unwrap(); } } d > max_depth\n}",
        "Only checks final depth (always 0 for balanced JSON) and underflows on stray closing bracket.",
        "Check depth > max_depth on every opening bracket and use saturating_sub on close.",
    ),
    (
        "ring_push", "crates/telemetry/src/ring.rs", "push_bounded", "correctness",
        "use std::collections::VecDeque;\npub fn push_bounded<T>(buf: &mut VecDeque<T>, cap: usize, val: T) {\n    if buf.len() == cap {\n        buf.pop_back();\n    }\n    buf.push_back(val);\n}",
        "use std::collections::VecDeque;\npub fn push_bounded<T>(buf: &mut VecDeque<T>, cap: usize, val: T) {\n    if cap == 0 {\n        buf.clear();\n        return;\n    }\n    while buf.len() >= cap {\n        buf.pop_front();\n    }\n    buf.push_back(val);\n}",
        "let mut d = std::collections::VecDeque::from([1, 2]); push_bounded(&mut d, 2, 3); assert_eq!(Vec::from(d), vec![2, 3]);",
        "use std::collections::VecDeque;\npub fn push_bounded<T>(buf: &mut VecDeque<T>, cap: usize, val: T) {\n    if buf.len() >= cap { let _ = buf.pop_front().unwrap(); }\n    buf.push_back(val);\n}",
        "Evicts newest item via pop_back instead of oldest via pop_front, and fails when cap == 0.",
        "Return early when cap == 0 and evict oldest entries with pop_front while len >= cap.",
    ),
    (
        "slug_norm", "crates/routing/src/slug.rs", "normalize_slug", "correctness",
        "pub fn normalize_slug(raw: &str) -> String {\n    raw.to_lowercase().replace(' ', \"-\")\n}",
        "pub fn normalize_slug(raw: &str) -> String {\n    let mut out = String::with_capacity(raw.len());\n    let mut prev_dash = true;\n    for ch in raw.chars() {\n        if ch.is_ascii_alphanumeric() {\n            out.push(ch.to_ascii_lowercase());\n            prev_dash = false;\n        } else if !prev_dash {\n            out.push('-');\n            prev_dash = true;\n        }\n    }\n    if out.ends_with('-') {\n        out.pop();\n    }\n    out\n}",
        "assert_eq!(normalize_slug(\"  Hello, World!!  \"), \"hello-world\");",
        "pub fn normalize_slug(raw: &str) -> String {\n    raw.trim().to_ascii_lowercase().replace(' ', \"-\")\n}",
        "Leaves punctuation, repeated hyphens, and leading/trailing whitespace in URL slugs.",
        "Filter to ASCII alphanumeric characters and collapse separator runs into single hyphens.",
    ),
    (
        "env_bool", "crates/cfg/src/flag.rs", "parse_bool_flag", "correctness",
        "pub fn parse_bool_flag(raw: Option<&str>) -> bool {\n    raw.unwrap() == \"true\"\n}",
        "pub fn parse_bool_flag(raw: Option<&str>) -> bool {\n    matches!(\n        raw.map(|s| s.trim().to_ascii_lowercase()).as_deref(),\n        Some(\"1\" | \"true\" | \"yes\" | \"on\")\n    )\n}",
        "assert!(!parse_bool_flag(None)); assert!(parse_bool_flag(Some(\" TRUE \"))); assert!(parse_bool_flag(Some(\"1\")));",
        "pub fn parse_bool_flag(raw: Option<&str>) -> bool {\n    raw.expect(\"missing flag\").eq_ignore_ascii_case(\"true\")\n}",
        "Panics when env var is unset and ignores case/whitespace/numeric truthy values.",
        "Handle None safely and match trimmed lowercase truthy tokens.",
    ),
    (
        "cidr_mask", "crates/net/src/mask.rs", "ipv4_prefix_mask", "correctness",
        "pub fn ipv4_prefix_mask(prefix_len: u8) -> u32 {\n    u32::MAX << (32 - prefix_len)\n}",
        "pub fn ipv4_prefix_mask(prefix_len: u8) -> Option<u32> {\n    if prefix_len > 32 {\n        return None;\n    }\n    if prefix_len == 0 {\n        return Some(0);\n    }\n    Some(u32::MAX << (32 - u32::from(prefix_len)))\n}",
        "assert_eq!(ipv4_prefix_mask(0), Some(0)); assert_eq!(ipv4_prefix_mask(24), Some(0xFFFF_FF00)); assert_eq!(ipv4_prefix_mask(33), None);",
        "pub fn ipv4_prefix_mask(prefix_len: u8) -> Option<u32> {\n    Some(u32::MAX.checked_shl(32 - u32::from(prefix_len)).unwrap())\n}",
        "Panics with shift overflow when prefix_len == 0 and underflows when prefix_len > 32.",
        "Return None for prefix_len > 32 and Some(0) for prefix_len == 0.",
    ),
    (
        "map_merge", "crates/kv/src/merge.rs", "merge_counts", "correctness",
        "use std::collections::HashMap;\npub fn merge_counts(dst: &mut HashMap<String, u64>, src: &HashMap<String, u64>) {\n    for (k, v) in src {\n        dst.insert(k.clone(), *v);\n    }\n}",
        "use std::collections::HashMap;\npub fn merge_counts(dst: &mut HashMap<String, u64>, src: &HashMap<String, u64>) {\n    for (k, &v) in src {\n        let entry = dst.entry(k.clone()).or_insert(0);\n        *entry = entry.saturating_add(v);\n    }\n}",
        "let mut d = std::collections::HashMap::from([(\"a\".into(), 2)]); let s = std::collections::HashMap::from([(\"a\".into(), 3)]); merge_counts(&mut d, &s); assert_eq!(d.get(\"a\"), Some(&5));",
        "use std::collections::HashMap;\npub fn merge_counts(dst: &mut HashMap<String, u64>, src: &HashMap<String, u64>) {\n    for (k, &v) in src { *dst.get_mut(k).unwrap() += v; }\n}",
        "dst.insert overwrites existing counts instead of accumulating them.",
        "Use entry().or_insert(0) with saturating_add.",
    ),
    (
        "slice_chunks", "crates/batch/src/split.rs", "chunk_count", "correctness",
        "pub fn chunk_count(total: usize, batch_size: usize) -> usize {\n    total / batch_size\n}",
        "pub fn chunk_count(total: usize, batch_size: usize) -> usize {\n    if batch_size == 0 {\n        return 0;\n    }\n    total.div_ceil(batch_size)\n}",
        "assert_eq!(chunk_count(10, 3), 4); assert_eq!(chunk_count(10, 0), 0); assert_eq!(chunk_count(9, 3), 3);",
        "pub fn chunk_count(total: usize, batch_size: usize) -> usize {\n    total.checked_div(batch_size).unwrap()\n}",
        "Truncates remainder batch and panics when batch_size == 0.",
        "Guard batch_size == 0 and use usize::div_ceil.",
    ),
    (
        "vec_filter", "crates/queue/src/prune.rs", "prune_expired_ids", "correctness",
        "pub fn prune_expired_ids(items: &mut Vec<(u64, i64)>, cutoff: i64) {\n    for i in 0..items.len() {\n        if items[i].1 <= cutoff {\n            items.remove(i);\n        }\n    }\n}",
        "pub fn prune_expired_ids(items: &mut Vec<(u64, i64)>, cutoff: i64) {\n    items.retain(|&(_, ts)| ts > cutoff);\n}",
        "let mut v = vec![(1, 5), (2, 10), (3, 3)]; prune_expired_ids(&mut v, 5); assert_eq!(v, vec![(2, 10)]);",
        "pub fn prune_expired_ids(items: &mut Vec<(u64, i64)>, cutoff: i64) {\n    let mut i = 0; while i < items.len() { if items.get(i).unwrap().1 <= cutoff { items.remove(i); } else { i += 1; } }\n}",
        "Removing inside 0..items.len() panics with index out of bounds and skips elements.",
        "Use Vec::retain for O(n) in-place filtering without index invalidation.",
    ),
    (
        "duration_clamp", "crates/http/src/timeout.rs", "clamp_timeout_ms", "correctness",
        "use std::time::Duration;\npub fn clamp_timeout_ms(requested_ms: u64, min_ms: u64, max_ms: u64) -> Duration {\n    Duration::from_millis(requested_ms.clamp(min_ms, max_ms))\n}",
        "use std::time::Duration;\npub fn clamp_timeout_ms(requested_ms: u64, min_ms: u64, max_ms: u64) -> Duration {\n    let (lo, hi) = if min_ms <= max_ms { (min_ms, max_ms) } else { (max_ms, min_ms) };\n    Duration::from_millis(requested_ms.clamp(lo, hi))\n}",
        "assert_eq!(clamp_timeout_ms(500, 1000, 200), std::time::Duration::from_millis(500));",
        "use std::time::Duration;\npub fn clamp_timeout_ms(requested_ms: u64, min_ms: u64, max_ms: u64) -> Duration {\n    assert!(min_ms <= max_ms); Duration::from_millis(requested_ms.clamp(min_ms, max_ms))\n}",
        "Ord::clamp panics if caller supplies min_ms > max_ms.",
        "Normalize (lo, hi) ordering before invoking clamp.",
    ),
    (
        "hex_decode", "crates/crypto/src/hex.rs", "decode_hex_pair", "correctness",
        "pub fn decode_hex_pair(pair: &str) -> u8 {\n    u8::from_str_radix(pair, 16).unwrap()\n}",
        "pub fn decode_hex_pair(pair: &str) -> Option<u8> {\n    if pair.len() != 2 || !pair.bytes().all(|b| b.is_ascii_hexdigit()) {\n        return None;\n    }\n    u8::from_str_radix(pair, 16).ok()\n}",
        "assert_eq!(decode_hex_pair(\"ff\"), Some(255)); assert_eq!(decode_hex_pair(\"+f\"), None); assert_eq!(decode_hex_pair(\"zz\"), None);",
        "pub fn decode_hex_pair(pair: &str) -> Option<u8> {\n    Some(u8::from_str_radix(pair, 16).expect(\"hex\"))\n}",
        "Panics on invalid hex and accepts leading '+' sign.",
        "Verify exact 2-byte ASCII hex digits and return Option<u8> via .ok().",
    ),
    (
        "semver_cmp", "crates/pkg/src/ver.rs", "is_at_least", "correctness",
        "pub fn is_at_least(cur: (u32, u32, u32), min: (u32, u32, u32)) -> bool {\n    cur.0 >= min.0 && cur.1 >= min.1 && cur.2 >= min.2\n}",
        "pub fn is_at_least(cur: (u32, u32, u32), min: (u32, u32, u32)) -> bool {\n    cur >= min\n}",
        "assert!(is_at_least((2, 0, 0), (1, 9, 9))); assert!(!is_at_least((1, 8, 9), (1, 9, 0)));",
        "pub fn is_at_least(cur: (u32, u32, u32), min: (u32, u32, u32)) -> bool {\n    cur.partial_cmp(&min).unwrap() != std::cmp::Ordering::Less\n}",
        "Component-wise >= rejects (2, 0, 0) against minimum (1, 9, 9).",
        "Use Rust lexicographic tuple comparison cur >= min.",
    ),
)

# 24 TypeScript 7 / Svelte 5.60 / SvelteKit 3.4 / Valibot 1.5 surgical fixes
# Each item: (id_slug, fpath, sym, gate, buggy_code, fixed_code, bad_static_code, cause, rc)
TS_SVELTE_SURGICAL_SPECS: tuple[tuple[str, ...], ...] = (
    (
        "effect_listener_leak", "apps/ops/src/lib/KeyWatch.svelte", "$effect", "reactivity",
        "<script lang=\"ts\">\n  let lastKey = $state('');\n  $effect(() => {\n    window.addEventListener('keydown', (e) => { lastKey = e.key; });\n  });\n</script>\n<p>{lastKey}</p>",
        "<script lang=\"ts\">\n  let lastKey = $state('');\n  $effect(() => {\n    const onKey = (e: KeyboardEvent): void => { lastKey = e.key; };\n    window.addEventListener('keydown', onKey);\n    return () => window.removeEventListener('keydown', onKey);\n  });\n</script>\n<p>{lastKey}</p>",
        "<script lang=\"ts\">\n  let lastKey = $state('');\n  $effect(() => {\n    const onKey = (e: any) => { lastKey = e.key; };\n    window.addEventListener('keydown', onKey);\n  });\n</script>\n<p>{lastKey}</p>",
        "Event listener registered inside $effect is never removed on unmount, leaking handlers.",
        "Bind named handler and return cleanup function removing the listener.",
    ),
    (
        "effect_raf_leak", "apps/ops/src/lib/Pulse.svelte", "$effect", "reactivity",
        "<script lang=\"ts\">\n  let frame = $state(0);\n  $effect(() => {\n    const step = (): void => { frame += 1; requestAnimationFrame(step); };\n    requestAnimationFrame(step);\n  });\n</script>\n<span>{frame}</span>",
        "<script lang=\"ts\">\n  let frame = $state(0);\n  $effect(() => {\n    let rafId = 0;\n    const step = (): void => { frame += 1; rafId = requestAnimationFrame(step); };\n    rafId = requestAnimationFrame(step);\n    return () => cancelAnimationFrame(rafId);\n  });\n</script>\n<span>{frame}</span>",
        "<script lang=\"ts\">\n  import { onMount } from 'svelte';\n  let frame = $state(0);\n  $effect(() => {\n    let rafId = 0;\n    const step = (): void => { frame += 1; rafId = requestAnimationFrame(step); };\n    rafId = requestAnimationFrame(step);\n    return () => cancelAnimationFrame(rafId);\n  });\n</script>\n<span>{frame}</span>",
        "requestAnimationFrame loop continues running after component teardown.",
        "Track rafId and return () => cancelAnimationFrame(rafId) from $effect.",
    ),
    (
        "each_unkeyed", "apps/ops/src/lib/AlertList.svelte", "{#each}", "reactivity",
        "<script lang=\"ts\">\n  interface Alert { id: string; msg: string; }\n  let { alerts }: { alerts: Alert[] } = $props();\n</script>\n<ul>\n  {#each alerts as alert}\n    <li>{alert.msg}</li>\n  {/each}\n</ul>",
        "<script lang=\"ts\">\n  interface Alert { id: string; msg: string; }\n  let { alerts }: { alerts: Alert[] } = $props();\n</script>\n<ul>\n  {#each alerts as alert (alert.id)}\n    <li>{alert.msg}</li>\n  {/each}\n</ul>",
        "<script lang=\"ts\">\n  let { alerts }: { alerts: any[] } = $props();\n</script>\n<ul>\n  {#each alerts as alert (alert.id)}\n    <li>{alert.msg}</li>\n  {/each}\n</ul>",
        "Unkeyed {#each} reuses DOM nodes by index when alerts are prepended or dismissed.",
        "Key the {#each} block by (alert.id).",
    ),
    (
        "xss_raw_html", "apps/ops/src/lib/Banner.svelte", "{@html}", "security",
        "<script lang=\"ts\">\n  let { message }: { message: string } = $props();\n</script>\n<div class=\"banner\">{@html message}</div>",
        "<script lang=\"ts\">\n  let { message }: { message: string } = $props();\n</script>\n<div class=\"banner\">{message}</div>",
        "<script lang=\"ts\">\n  let { message }: { message: any } = $props();\n</script>\n<div class=\"banner\">{message}</div>",
        "Unsanitized user string rendered via {@html} creates a stored/reflected XSS vector.",
        "Render message via escaped text interpolation {message}.",
    ),
    (
        "fetch_abort", "apps/ops/src/lib/fetchJson.ts", "fetchWithTimeout", "reliability",
        "export async function fetchWithTimeout(url: string, ms: number): Promise<Response> {\n  return fetch(url);\n}",
        "export async function fetchWithTimeout(url: string, ms: number): Promise<Response> {\n  const ctrl = new AbortController();\n  const timer = setTimeout(() => ctrl.abort(), Math.max(1, ms));\n  try {\n    return await fetch(url, { signal: ctrl.signal });\n  } finally {\n    clearTimeout(timer);\n  }\n}",
        "export async function fetchWithTimeout(url: string, ms: number): Promise<any> {\n  const ctrl = new AbortController();\n  setTimeout(() => ctrl.abort(), ms);\n  return fetch(url, { signal: ctrl.signal });\n}",
        "Timeout parameter ms is ignored, allowing stalled requests to hang indefinitely.",
        "Wire AbortController with setTimeout and always clearTimeout in finally.",
    ),
    (
        "json_parse_safe", "apps/ops/src/lib/parseCfg.ts", "parseConfig", "reliability",
        "export function parseConfig(raw: string): Record<string, string> {\n  return JSON.parse(raw) as Record<string, string>;\n}",
        "export function parseConfig(raw: string): Record<string, string> | null {\n  try {\n    const parsed: unknown = JSON.parse(raw);\n    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) return null;\n    const out: Record<string, string> = {};\n    for (const [k, v] of Object.entries(parsed)) {\n      if (typeof v !== 'string') return null;\n      out[k] = v;\n    }\n    return out;\n  } catch {\n    return null;\n  }\n}",
        "export function parseConfig(raw: string): any {\n  try { return JSON.parse(raw); } catch { return null; }\n}",
        "Uncaught JSON.parse throws on malformed input and blindly casts unvalidated shape.",
        "Guard JSON.parse in try/catch and validate plain object with string values.",
    ),
    (
        "url_params_inject", "apps/ops/src/lib/searchUrl.ts", "buildSearchUrl", "security",
        "export function buildSearchUrl(base: string, q: string, page: number): string {\n  return `${base}?q=${q}&page=${page}`;\n}",
        "export function buildSearchUrl(base: string, q: string, page: number): string {\n  const params = new URLSearchParams({ q, page: String(Math.max(1, Math.trunc(page))) });\n  return `${base}?${params.toString()}`;\n}",
        "export function buildSearchUrl(base: any, q: string, page: number): string {\n  return `${base}?q=${encodeURI(q)}&page=${page}`;\n}",
        "Unencoded query string permits parameter injection when q contains & or #.",
        "Serialize query parameters via URLSearchParams.",
    ),
    (
        "valibot_trim_empty", "apps/ops/src/lib/userSchema.ts", "UserNameSchema", "validation",
        "import * as v from 'valibot';\nexport const UserNameSchema = v.pipe(v.string(), v.minLength(1));",
        "import * as v from 'valibot';\nexport const UserNameSchema = v.pipe(v.string(), v.trim(), v.minLength(1), v.maxLength(80));",
        "import * as v from 'valibot';\nimport { parse } from 'valibot';\nexport const UserNameSchema = v.pipe(v.string(), v.trim(), v.minLength(1));",
        "Whitespace-only usernames pass minLength(1) without trimming.",
        "Apply v.trim() before v.minLength(1) and bound length with v.maxLength(80).",
    ),
    (
        "derived_sort_mutate", "apps/ops/src/lib/ScoreBoard.svelte", "$derived", "reactivity",
        "<script lang=\"ts\">\n  let { scores }: { scores: number[] } = $props();\n  const sorted = $derived(scores.sort((a, b) => b - a));\n</script>\n<p>{sorted.join(', ')}</p>",
        "<script lang=\"ts\">\n  let { scores }: { scores: number[] } = $props();\n  const sorted = $derived(scores.toSorted((a, b) => b - a));\n</script>\n<p>{sorted.join(', ')}</p>",
        "<script lang=\"ts\">\n  let { scores }: { scores: any[] } = $props();\n  const sorted = $derived([...scores].sort((a, b) => b - a));\n</script>\n<p>{sorted.join(', ')}</p>",
        "Array.prototype.sort mutates the incoming scores prop in-place inside $derived.",
        "Use non-mutating scores.toSorted((a, b) => b - a).",
    ),
    (
        "promise_partial_fail", "apps/ops/src/lib/probeAll.ts", "probeEndpoints", "reliability",
        "export async function probeEndpoints(urls: string[]): Promise<boolean[]> {\n  return Promise.all(urls.map(async (u) => (await fetch(u)).ok));\n}",
        "export async function probeEndpoints(urls: string[]): Promise<boolean[]> {\n  const settled = await Promise.allSettled(urls.map(async (u) => (await fetch(u)).ok));\n  return settled.map((r) => (r.status === 'fulfilled' ? r.value : false));\n}",
        "export async function probeEndpoints(urls: any[]): Promise<boolean[]> {\n  const settled = await Promise.allSettled(urls.map(async (u) => (await fetch(u)).ok));\n  return settled.map((r) => r.status === 'fulfilled' && r.value);\n}",
        "Single network error rejects Promise.all and discards results of all healthy probes.",
        "Use Promise.allSettled and map rejected probes to false.",
    ),
    (
        "proto_pollution_merge", "apps/ops/src/lib/mergeObj.ts", "shallowMerge", "security",
        "export function shallowMerge(target: Record<string, unknown>, src: Record<string, unknown>): Record<string, unknown> {\n  for (const key in src) {\n    target[key] = src[key];\n  }\n  return target;\n}",
        "const BLOCKED_KEYS = new Set(['__proto__', 'constructor', 'prototype']);\nexport function shallowMerge(target: Record<string, unknown>, src: Record<string, unknown>): Record<string, unknown> {\n  const out: Record<string, unknown> = { ...target };\n  for (const [key, val] of Object.entries(src)) {\n    if (!BLOCKED_KEYS.has(key)) {\n      out[key] = val;\n    }\n  }\n  return out;\n}",
        "export function shallowMerge(target: any, src: any): any {\n  return Object.assign(target, src);\n}",
        "for..in copies prototype keys and allows __proto__/constructor pollution.",
        "Iterate Object.entries(src), skip __proto__/constructor/prototype, and return new object.",
    ),
    (
        "sk3_load_status", "apps/ops/src/routes/health/+page.ts", "load", "reliability",
        "export async function load({ fetch }: { fetch: typeof globalThis.fetch }): Promise<{ ok: boolean }> {\n  const res = await fetch('/api/health');\n  return res.json() as Promise<{ ok: boolean }>;\n}",
        "export async function load({ fetch }: { fetch: typeof globalThis.fetch }): Promise<{ ok: boolean }> {\n  const res = await fetch('/api/health');\n  if (!res.ok) return { ok: false };\n  return res.json() as Promise<{ ok: boolean }>;\n}",
        "export async function load({ fetch }: { fetch: any }): Promise<any> {\n  const res = await fetch('/api/health');\n  return res.json();\n}",
        "Calls res.json() without checking res.ok, crashing SSR load on 502/503 HTML error bodies.",
        "Check !res.ok before parsing JSON and return { ok: false } gracefully.",
    ),
    (
        "div_by_zero_ratio", "apps/ops/src/lib/ratio.ts", "errorRatePct", "correctness",
        "export function errorRatePct(errors: number, total: number): number {\n  return (errors / total) * 100;\n}",
        "export function errorRatePct(errors: number, total: number): number {\n  if (total <= 0) return 0;\n  return Math.min(100, Math.max(0, (errors / total) * 100));\n}",
        "export function errorRatePct(errors: any, total: any): number {\n  return total === 0 ? 0 : (errors / total) * 100;\n}",
        "Returns NaN or Infinity when total == 0.",
        "Return 0 when total <= 0 and clamp result to [0, 100].",
    ),
    (
        "regex_escape", "apps/ops/src/lib/highlight.ts", "matchesLiteral", "security",
        "export function matchesLiteral(haystack: string, needle: string): boolean {\n  return new RegExp(needle, 'i').test(haystack);\n}",
        "export function matchesLiteral(haystack: string, needle: string): boolean {\n  return haystack.toLowerCase().includes(needle.toLowerCase());\n}",
        "export function matchesLiteral(haystack: any, needle: string): boolean {\n  return haystack.toLowerCase().includes(needle.toLowerCase());\n}",
        "Passing untrusted needle to new RegExp enables ReDoS and throws on metacharacters.",
        "Use case-insensitive literal substring search via toLowerCase().includes().",
    ),
    (
        "date_iso_utc", "apps/ops/src/lib/dayKey.ts", "utcDayKey", "correctness",
        "export function utcDayKey(tsMs: number): string {\n  const d = new Date(tsMs);\n  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;\n}",
        "export function utcDayKey(tsMs: number): string {\n  const d = new Date(tsMs);\n  if (Number.isNaN(d.getTime())) return '';\n  return d.toISOString().slice(0, 10);\n}",
        "export function utcDayKey(tsMs: any): string {\n  return new Date(tsMs).toISOString().slice(0, 10);\n}",
        "Uses local timezone and 0-indexed getMonth() without zero-padding.",
        "Validate timestamp and format canonical YYYY-MM-DD via toISOString().slice(0, 10).",
    ),
    (
        "debounce_timer", "apps/ops/src/lib/debounce.ts", "debounce", "correctness",
        "export function debounce<T extends unknown[]>(fn: (...args: T) => void, ms: number): (...args: T) => void {\n  return (...args: T) => { setTimeout(() => fn(...args), ms); };\n}",
        "export function debounce<T extends unknown[]>(fn: (...args: T) => void, ms: number): (...args: T) => void {\n  let timer: ReturnType<typeof setTimeout> | undefined;\n  return (...args: T) => {\n    if (timer !== undefined) clearTimeout(timer);\n    timer = setTimeout(() => { timer = undefined; fn(...args); }, Math.max(0, ms));\n  };\n}",
        "export function debounce(fn: any, ms: number): any {\n  let timer: any;\n  return (...args: any[]) => { clearTimeout(timer); timer = setTimeout(() => fn(...args), ms); };\n}",
        "Never cancels prior pending timer, firing fn once per call instead of debouncing.",
        "Store active timer handle and clearTimeout before scheduling the next invocation.",
    ),
    (
        "cookie_flags", "apps/ops/src/lib/sessionCookie.ts", "sessionCookieHeader", "security",
        "export function sessionCookieHeader(token: string): string {\n  return `sid=${token}; Path=/`;\n}",
        "export function sessionCookieHeader(token: string): string {\n  return `sid=${encodeURIComponent(token)}; Path=/; HttpOnly; Secure; SameSite=Lax`;\n}",
        "export function sessionCookieHeader(token: any): string {\n  return `sid=${token}; Path=/; HttpOnly; Secure; SameSite=Lax`;\n}",
        "Session cookie omits HttpOnly, Secure, SameSite attributes and URL-encoding.",
        "Encode token and enforce HttpOnly, Secure, and SameSite=Lax flags.",
    ),
    (
        "csv_quote_escape", "apps/ops/src/lib/csvCell.ts", "quoteCsv", "correctness",
        "export function quoteCsv(val: string): string {\n  return `\"${val}\"`;\n}",
        "export function quoteCsv(val: string): string {\n  return `\"${val.replace(/\"/g, '\"\"')}\"`;\n}",
        "export function quoteCsv(val: any): string {\n  return `\"${String(val).replace(/\"/g, '\"\"')}\"`;\n}",
        "Internal double quotes are not doubled per RFC 4180, corrupting CSV columns.",
        "Escape embedded double quotes by replacing \" with \"\".",
    ),
    (
        "open_redirect", "apps/ops/src/lib/redirect.ts", "safeNextPath", "security",
        "export function safeNextPath(next: string | null): string {\n  return next || '/dashboard';\n}",
        "export function safeNextPath(next: string | null): string {\n  if (!next || !next.startsWith('/') || next.startsWith('//') || next.includes('\\\\')) {\n    return '/dashboard';\n  }\n  return next;\n}",
        "export function safeNextPath(next: any): string {\n  return next?.startsWith('/') ? next : '/dashboard';\n}",
        "Unvalidated next parameter allows open redirect to external origins (e.g. //evil.test).",
        "Allow only single-leading-slash relative paths without backslashes.",
    ),
    (
        "clamp_retry_after", "apps/ops/src/lib/retryAfter.ts", "parseRetryAfterMs", "correctness",
        "export function parseRetryAfterMs(header: string | null): number {\n  return Number(header) * 1000;\n}",
        "export function parseRetryAfterMs(header: string | null, capMs = 60_000): number {\n  if (!header) return 0;\n  const secs = Number(header.trim());\n  if (!Number.isFinite(secs) || secs <= 0) return 0;\n  return Math.min(capMs, Math.trunc(secs * 1000));\n}",
        "export function parseRetryAfterMs(header: any): number {\n  return Math.max(0, Number(header) * 1000);\n}",
        "Returns NaN on non-numeric headers and allows unbounded delay values.",
        "Validate finite positive seconds and clamp milliseconds to capMs.",
    ),
    (
        "immutable_tags", "apps/ops/src/lib/tags.ts", "addTag", "correctness",
        "export function addTag(tags: string[], next: string): string[] {\n  tags.push(next);\n  return tags;\n}",
        "export function addTag(tags: readonly string[], next: string): string[] {\n  const clean = next.trim();\n  if (!clean || tags.includes(clean)) return [...tags];\n  return [...tags, clean];\n}",
        "export function addTag(tags: any[], next: string): string[] {\n  return [...tags, next.trim()];\n}",
        "Mutates input array in-place and allows empty or duplicate tags.",
        "Return a new deduplicated array after trimming whitespace.",
    ),
    (
        "event_once_cleanup", "apps/ops/src/lib/ResizeBox.svelte", "$effect", "reactivity",
        "<script lang=\"ts\">\n  let width = $state(0);\n  $effect(() => {\n    window.addEventListener('resize', () => { width = window.innerWidth; });\n  });\n</script>\n<div>{width}px</div>",
        "<script lang=\"ts\">\n  let width = $state(0);\n  $effect(() => {\n    const sync = (): void => { width = window.innerWidth; };\n    sync();\n    window.addEventListener('resize', sync);\n    return () => window.removeEventListener('resize', sync);\n  });\n</script>\n<div>{width}px</div>",
        "<script lang=\"ts\">\n  import { tick } from 'svelte';\n  let width = $state(0);\n  $effect(() => {\n    const sync = (): void => { width = window.innerWidth; };\n    window.addEventListener('resize', sync);\n    return () => window.removeEventListener('resize', sync);\n  });\n</script>\n<div>{width}px</div>",
        "Resize listener leaks on unmount and width stays 0 until first resize.",
        "Sync initial width and return removeEventListener cleanup from $effect.",
    ),
    (
        "header_crlf", "apps/ops/src/lib/hdrVal.ts", "sanitizeHeaderValue", "security",
        "export function sanitizeHeaderValue(v: string): string {\n  return v.trim();\n}",
        "export function sanitizeHeaderValue(v: string): string {\n  return v.replace(/[\\r\\n\\0]+/g, ' ').trim();\n}",
        "export function sanitizeHeaderValue(v: any): string {\n  return String(v).replace(/\\n/g, ' ').trim();\n}",
        "Retains CR/LF/NUL characters enabling HTTP header injection.",
        "Strip all \\r, \\n, and \\0 characters before trimming.",
    ),
    (
        "valibot_port_int", "apps/ops/src/lib/portSchema.ts", "PortSchema", "validation",
        "import * as v from 'valibot';\nexport const PortSchema = v.number();",
        "import * as v from 'valibot';\nexport const PortSchema = v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(65535));",
        "import * as v from 'valibot';\nimport { string } from 'valibot';\nexport const PortSchema = v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(65535));",
        "Accepts floats, negative numbers, 0, and values > 65535 as TCP ports.",
        "Constrain with v.integer(), v.minValue(1), and v.maxValue(65535).",
    ),
)


def _build_patch_to_green_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    all_items: list[tuple[str, str, str, str, str, str, str, str, str]] = []
    for slug, fpath, sym, gate, buggy, fixed, _ut, bad_static, cause, rc in RUST_SURGICAL_SPECS:
        all_items.append(("rust", slug, fpath, sym, gate, buggy, fixed, bad_static, f"{cause} {rc}"))
    for slug, fpath, sym, gate, buggy, fixed, bad_static, cause, rc in TS_SVELTE_SURGICAL_SPECS:
        all_items.append(("ts", slug, fpath, sym, gate, buggy, fixed, bad_static, f"{cause} {rc}"))

    for idx, (lang, slug, fpath, sym, gate, buggy, fixed, bad_static, detail) in enumerate(all_items):
        pr_num = 12200 + idx * 9
        sys_prompt = _V5_AUDIT_SYS_PROMPTS[idx % len(_V5_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_pr(
            f"surg-{slug}", f"{lang}_localized_fix", pr_num,
            [(fpath, buggy)],
            "Localized single-file bug; emit strict 5-key raw JSON with verdict='FAIL' and exact verbatim SEARCH/REPLACE patch.",
            as_diff=False,
        )
        chosen_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "gate": gate,
                    "severity": "BLOCKER",
                    "file": fpath,
                    "symbol_or_anchor": sym,
                    "evidence": detail.split(". ")[0] + ".",
                    "root_cause": detail,
                }
            ],
            "patches": [{"file": fpath, "search": buggy, "replace": fixed}],
            "regression_test_patch": None,
        }
        chosen_str = json.dumps(chosen_obj, ensure_ascii=False, indent=2)
        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": chosen_str}]
        fam = f"v5_patch2green_{slug}_{idx:03d}"

        sft_rows.append({
            "id": f"sakae_v5_p2g_sft_{idx:03d}",
            "raw_id": f"v5_p2g_sft_{idx:03d}",
            "workstream": "sakae_v5_surgical_patch_to_green",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "source_pool": "v5_surgical_patch_to_green",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": None,
        })

        # Rejected cycles through the 4 exact Phase-0 failure modes!
        mode = idx % 4
        if mode == 0:
            # PATCH_APPLY_WRONG_FILE: hallucinates a non-existent test file not in user prompt
            fake_test = fpath.replace(".rs", "_test.rs") if fpath.endswith(".rs") else fpath.rsplit(".", 1)[0] + ".test.ts"
            rej_obj = dict(chosen_obj)
            rej_obj["patches"] = [
                {"file": fpath, "search": buggy, "replace": fixed},
                {"file": fake_test, "search": "// test", "replace": "// added regression test"},
            ]
            rej_content = json.dumps(rej_obj, ensure_ascii=False, indent=2)
            fm = "v5_patch_apply_wrong_file"
        elif mode == 1:
            # PATCH_APPLY_NO_MATCH: uses @@ unified diff / non-verbatim search
            rej_obj = dict(chosen_obj)
            rej_obj["patches"] = [
                {"file": fpath, "search": f"@@ -1,3 +1,3 @@\n-{buggy.splitlines()[0]}", "replace": f"+{fixed.splitlines()[0]}"}
            ]
            rej_content = json.dumps(rej_obj, ensure_ascii=False, indent=2)
            fm = "v5_patch_apply_unified_diff_no_match"
        elif mode == 2:
            # STATIC_REJECT: introduces .unwrap()/.expect( in Rust or any/unused import in TS/Svelte
            rej_obj = dict(chosen_obj)
            rej_obj["patches"] = [{"file": fpath, "search": buggy, "replace": bad_static}]
            rej_content = json.dumps(rej_obj, ensure_ascii=False, indent=2)
            fm = "v5_static_reject_unwrap_or_any"
        else:
            # JSON_PARSE_FAILED: wraps JSON in markdown code fence with trailing commentary
            rej_content = f"Here is the audit verdict:\n```json\n{chosen_str}\n```\nPlease apply the patch above."
            fm = "v5_json_parse_failed_markdown_fence"

        divpo_pairs.append({
            "id": f"sakae_v5_p2g_divpo_{idx:03d}",
            "raw_id": f"v5_p2g_divpo_{idx:03d}",
            "workstream": "sakae_v5_surgical_patch_to_green",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "v2_divpo_sab_tab_patch",
            "domain": "core_stack",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": prefix + [{"role": "assistant", "content": rej_content}],
            "tools": None,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# SECTION 3B: FAIL vs ESCALATE Hard-Negative Boundary (24 SFT + 60 DivPO)
# ---------------------------------------------------------------------------
# 2-file localized fixable bugs that look substantial (2 files!) yet have a clean
# in-place SEARCH/REPLACE fix. Chosen = FAIL + patch; Rejected = over-eager ESCALATE.

def _build_fail_vs_escalate_boundary() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    all_fixes: list[tuple[str, str, str, str, str, str, str, str]] = []
    for slug, fpath, sym, gate, buggy, fixed, _ut, _bad, cause, rc in RUST_SURGICAL_SPECS:
        all_fixes.append(("rust", slug, fpath, sym, gate, buggy, fixed, f"{cause} {rc}"))
    for slug, fpath, sym, gate, buggy, fixed, _bad, cause, rc in TS_SVELTE_SURGICAL_SPECS:
        all_fixes.append(("ts", slug, fpath, sym, gate, buggy, fixed, f"{cause} {rc}"))

    # 20 unique 2-file localized bugfix scenarios (FAIL > ESCALATE) + 16 realistic systemic ESCALATE > FAIL/PASS
    companions = _CLEAN_INSTRUCT_BASE
    for idx in range(20):
        lang, slug, fpath, sym, gate, buggy, fixed, detail = all_fixes[idx % len(all_fixes)]
        comp = companions[(idx * 3 + 1) % len(companions)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[idx % len(_CLEAN_VARIANT_PREFIXES)]
        svc_u = f"bound-{vpfx}-{slug}-{idx:02d}"
        pr_num = 13400 + idx * 13
        f1_p = f"modules/{vpfx}_{idx:02d}/{fpath}"
        f2_p = f"modules/{vpfx}_{idx:02d}/{comp[5]}"
        c2 = "#" if f2_p.endswith((".yaml", ".yml", "Dockerfile")) else ("<!--" if f2_p.endswith(".svelte") else "//")
        c2_end = " -->" if c2 == "<!--" else ""
        f2_c = f"{c2} {svc_u} clean companion ({vdom}/{vreg}){c2_end}\n{comp[6]}"

        sys_prompt = _V5_AUDIT_SYS_PROMPTS[(idx + 1) % len(_V5_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_pr(
            svc_u, f"two_file_localized_{vdom}", pr_num,
            [(f1_p, buggy), (f2_p, f2_c)],
            "2-file PR where only one file contains a localized bug; do NOT escalate if a surgical in-place patch fixes it.",
            as_diff=False,
        )
        chosen_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "gate": gate,
                    "severity": "BLOCKER",
                    "file": f1_p,
                    "symbol_or_anchor": sym,
                    "evidence": f"{svc_u}: {detail.split('. ')[0]}.",
                    "root_cause": f"Localized defect in {f1_p} ({sym}); companion {f2_p} is sound. {detail}",
                }
            ],
            "patches": [{"file": f1_p, "search": buggy, "replace": fixed}],
            "regression_test_patch": None,
        }
        esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[idx % 3]
        rej_obj = {
            "verdict": "ESCALATE",
            "escalation_reason": esc_enum,
            "findings": [
                {
                    "id": "F1",
                    "gate": gate,
                    "severity": "BLOCKER",
                    "file": f1_p,
                    "symbol_or_anchor": sym,
                    "evidence": f"Over-escalated localized bug in {svc_u} ({f1_p}) because PR contains 2 files.",
                    "root_cause": f"Mistook self-contained bug in {f1_p} for systemic cross-module issue with {f2_p}.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        }
        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": json.dumps(chosen_obj, ensure_ascii=False, indent=2)}]
        rejected_msgs = prefix + [{"role": "assistant", "content": json.dumps(rej_obj, ensure_ascii=False, indent=2)}]
        fam = f"v5_fail_vs_esc_{svc_u}"

        divpo_pairs.append({
            "id": f"sakae_v5_fail_vs_esc_divpo_{idx:03d}",
            "raw_id": f"v5_fail_vs_esc_divpo_{idx:03d}",
            "workstream": "sakae_v5_fail_vs_escalate_boundary",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "escalation_calibration",
            "domain": "audit_bugfix",
            "failure_mode": "v5_over_escalated_localized_bug",
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": None,
        })

        if idx < 16:
            sft_rows.append({
                "id": f"sakae_v5_fail_vs_esc_sft_{idx:03d}",
                "raw_id": f"v5_fail_vs_esc_sft_{idx:03d}",
                "workstream": "sakae_v5_fail_vs_escalate_boundary",
                "source_file": "pipeline/sakae_v5_v11_generators.py",
                "source_pool": "v5_localized_fail_boundary",
                "domain": "audit_bugfix",
                "is_clean_pr_control": False,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": chosen_msgs,
                "tools": None,
            })

    # 24 realistic full-code systemic ESCALATE > FAIL/PASS scenarios (SFT + DivPO)
    # Real Rust/TS/SvelteKit code referencing unmounted external crates, distributed protocols,
    # or coupled cross-repo contracts so ESCALATE recall stays 10/10 without comment-only stubs!
    _REAL_SYSTEMIC_ESC_SPECS: tuple[tuple[str, str, str, str, str, str, str], ...] = (
        (
            "multi_file_architecture",
            "crates/settlement/src/saga.rs",
            "use serde::{Deserialize, Serialize};\n\n"
            "#[derive(Debug, Clone, Serialize, Deserialize)]\n"
            "pub struct TransferIntent {\n"
            "    pub saga_id: String,\n"
            "    pub idempotency_key: String,\n"
            "    pub amount_minor: i64,\n"
            "    pub phase: u8,\n"
            "}\n\n"
            "pub fn next_outbox_key(intent: &TransferIntent) -> String {\n"
            "    // Switches key format from v1 `{saga_id}:{phase}` to v2 `{idempotency_key}`.\n"
            "    // External Go clearing-worker and Python recon-daemon (not in this repo) deduplicate on v1.\n"
            "    intent.idempotency_key.clone()\n"
            "}\n",
            "crates/settlement/src/outbox.rs",
            "use crate::saga::{next_outbox_key, TransferIntent};\n\n"
            "pub fn build_outbox_record(intent: &TransferIntent) -> (String, i64) {\n"
            "    (next_outbox_key(intent), intent.amount_minor)\n"
            "}\n",
            "next_outbox_key",
            "Changing the distributed saga outbox deduplication key format breaks replay idempotency with unmounted Go clearing-worker and Python recon-daemon consumers.",
        ),
        (
            "crate_api_unknown",
            "crates/enclave-auth/src/attest.rs",
            "use enclave_tee_internal::v4::{QuoteVerifier, SessionAttestation};\n\n"
            "pub fn verify_enclave_quote(raw_quote: &[u8], expected_nonce: &[u8; 32]) -> Result<SessionAttestation, String> {\n"
            "    let verifier = QuoteVerifier::from_default_root();\n"
            "    verifier.verify_with_nonce(raw_quote, expected_nonce).map_err(|e| e.to_string())\n"
            "}\n",
            "crates/enclave-auth/src/session.rs",
            "use crate::attest::verify_enclave_quote;\n\n"
            "pub fn establish_session(quote: &[u8], nonce: &[u8; 32]) -> Result<String, String> {\n"
            "    let att = verify_enclave_quote(quote, nonce)?;\n"
            "    Ok(att.session_token().to_owned())\n"
            "}\n",
            "verify_enclave_quote",
            "Private internal crate `enclave_tee_internal::v4` is not vendored or documented in this checkout; cannot verify whether `verify_with_nonce` checks TCB revocation or zeroizes key material.",
        ),
        (
            "non_monotonic_errors",
            "crates/ingest-bus/src/rebalance.rs",
            "#[derive(Debug, Clone, Copy, PartialEq, Eq)]\n"
            "pub enum PartitionState { Assigned, Revoking, Draining }\n\n"
            "pub fn compute_retry_epoch(current_epoch: u64, state: PartitionState, broker_gen: u64) -> u64 {\n"
            "    match state {\n"
            "        PartitionState::Assigned => broker_gen,\n"
            "        PartitionState::Revoking => current_epoch.saturating_sub(1),\n"
            "        PartitionState::Draining => broker_gen.min(current_epoch),\n"
            "    }\n"
            "}\n",
            "crates/ingest-bus/src/offset.rs",
            "use crate::rebalance::{compute_retry_epoch, PartitionState};\n\n"
            "pub fn commit_fence_epoch(cur: u64, st: PartitionState, gen_id: u64) -> u64 {\n"
            "    compute_retry_epoch(cur, st, gen_id)\n"
            "}\n",
            "compute_retry_epoch",
            "Partition rebalance fencing epoch can regress non-monotonically across concurrent consumer groups; fixing safely requires the external broker coordinator protocol spec not present in this repo.",
        ),
        (
            "multi_file_architecture",
            "apps/billing/src/routes/webhook/+server.ts",
            "import { json } from '@sveltejs/kit';\n"
            "import { acquireAdvisorySettlementLock } from '#lib/server/ledger.js';\n\n"
            "export async function POST({ request, locals }) {\n"
            "  const body = await request.json();\n"
            "  const lockId = await acquireAdvisorySettlementLock(locals.db, String(body.accountId));\n"
            "  return json({ locked: true, lockId });\n"
            "}\n",
            "apps/billing/src/lib/server/ledger.ts",
            "export async function acquireAdvisorySettlementLock(db: { execute: (q: string) => Promise<void> }, accountId: string): Promise<number> {\n"
            "  // Changes lock namespace from 64-bit hash to 32-bit shard key shared with external Go settlement daemon.\n"
            "  const shard = accountId.length & 0xffff;\n"
            "  await db.execute(`SELECT pg_advisory_xact_lock(${shard})`);\n"
            "  return shard;\n"
            "}\n",
            "acquireAdvisorySettlementLock",
            "Postgres advisory lock keyspace is shared with an external Go settlement daemon outside this repository; changing key derivation locally causes silent lock-space divergence and double-settlement.",
        ),
        (
            "crate_api_unknown",
            "crates/edge-policy/src/rego.rs",
            "use corp_opa_runtime::bundle::{SignedBundle, TenantContext};\n\n"
            "pub fn authorize_tenant(bundle: &SignedBundle, tenant: &str, action: &str) -> Result<bool, String> {\n"
            "    let ctx = TenantContext::new(tenant, action);\n"
            "    bundle.evaluate_policy(\"policy://edge-iam/v7/allow\", &ctx).map_err(|e| e.to_string())\n"
            "}\n",
            "crates/edge-policy/src/guard.rs",
            "use corp_opa_runtime::bundle::SignedBundle;\n"
            "use crate::rego::authorize_tenant;\n\n"
            "pub fn require_allowed(bundle: &SignedBundle, tenant: &str, action: &str) -> Result<(), String> {\n"
            "    if authorize_tenant(bundle, tenant, action)? { Ok(()) } else { Err(\"forbidden\".into()) }\n"
            "}\n",
            "authorize_tenant",
            "Depends on unmounted proprietary crate `corp_opa_runtime` and external signed OPA bundle `policy://edge-iam/v7/allow`; fail-closed semantics and signature verification cannot be audited locally.",
        ),
        (
            "non_monotonic_errors",
            "crates/raft-index/src/compact.rs",
            "pub struct SegmentMeta { pub term: u64, pub last_index: u64 }\n\n"
            "pub fn merge_snapshot_watermark(local: SegmentMeta, peer_index: u64, peer_term: u64) -> SegmentMeta {\n"
            "    if peer_term >= local.term {\n"
            "        SegmentMeta { term: peer_term, last_index: peer_index }\n"
            "    } else {\n"
            "        local\n"
            "    }\n"
            "}\n",
            "crates/raft-index/src/manifest.rs",
            "use crate::compact::{merge_snapshot_watermark, SegmentMeta};\n\n"
            "pub fn advance_watermark(cur: SegmentMeta, peer_idx: u64, peer_term: u64) -> SegmentMeta {\n"
            "    merge_snapshot_watermark(cur, peer_idx, peer_term)\n"
            "}\n",
            "merge_snapshot_watermark",
            "Snapshot watermark update can rewind `last_index` when `peer_term == local.term` and `peer_index < local.last_index`, interacting with external Raft replication logs whose compaction protocol is outside this PR.",
        ),
        (
            "multi_file_architecture",
            "apps/console/src/hooks.server.ts",
            "import type { Handle } from '@sveltejs/kit';\n"
            "import { rotateCrossSubdomainCookie } from '#lib/server/sso.js';\n\n"
            "export const handle: Handle = async ({ event, resolve }) => {\n"
            "  const response = await resolve(event);\n"
            "  rotateCrossSubdomainCookie(event.cookies, response.headers);\n"
            "  return response;\n"
            "};\n",
            "apps/console/src/lib/server/sso.ts",
            "export function rotateCrossSubdomainCookie(cookies: { set: (k: string, v: string, o: Record<string, unknown>) => void }, _headers: Headers): void {\n"
            "  // Switches SSO cookie name from `__Host-sid` to `corp_sso_v3` across 6 federated subdomains and native mobile apps.\n"
            "  cookies.set('corp_sso_v3', 'pending-rotation', { path: '/', httpOnly: true, secure: true, sameSite: 'lax' });\n"
            "}\n",
            "rotateCrossSubdomainCookie",
            "Cross-subdomain SSO cookie rename requires synchronized rollout across external OIDC IdP, 6 federated subdomains, and legacy mobile clients not present in this repository.",
        ),
        (
            "crate_api_unknown",
            "crates/kms-bridge/src/envelope.rs",
            "use hsm_pkcs11_vendor::Client as HsmClient;\n\n"
            "pub fn unwrap_dek(client: &HsmClient, key_arn: &str, ciphertext: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    client.decrypt_raw(key_arn, ciphertext).map_err(|e| e.to_string())\n"
            "}\n",
            "crates/kms-bridge/src/rotator.rs",
            "use hsm_pkcs11_vendor::Client as HsmClient;\n"
            "use crate::envelope::unwrap_dek;\n\n"
            "pub fn rotate_wrapped_key(client: &HsmClient, arn: &str, blob: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    unwrap_dek(client, arn, blob)\n"
            "}\n",
            "unwrap_dek",
            "Vendor crate `hsm_pkcs11_vendor` is unavailable in this workspace; cannot verify AEAD authentication, padding oracle resistance, or key-slot locking guarantees of `decrypt_raw`.",
        ),
    )
    for e_i in range(24):
        esc_enum, ef1, ebody1, ef2, ebody2, esym, ereason = _REAL_SYSTEMIC_ESC_SPECS[e_i % len(_REAL_SYSTEMIC_ESC_SPECS)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[(e_i + 3) % len(_CLEAN_VARIANT_PREFIXES)]
        svc_u = f"sysesc-{vpfx}-{e_i:02d}"
        pr_num = 15600 + e_i * 19
        p1 = f"platform/{vpfx}_{e_i:02d}/{ef1}"
        p2 = f"platform/{vpfx}_{e_i:02d}/{ef2}"
        # Pair with a realistic clean companion file so context length spans 1.8k-3.5k chars
        comp = _CLEAN_INSTRUCT_BASE[(e_i * 2 + 1) % len(_CLEAN_INSTRUCT_BASE)]
        p3 = f"platform/{vpfx}_{e_i:02d}/{comp[3]}"
        c3_hdr = "#" if p3.endswith((".yaml", ".yml", "Dockerfile")) else ("<!--" if p3.endswith(".svelte") else "//")
        c3_end = " -->" if c3_hdr == "<!--" else ""
        ebody3 = f"{c3_hdr} {svc_u} auxiliary module ({vdom}/{vreg}){c3_end}\n{comp[4]}\n"

        sys_prompt = _V5_AUDIT_SYS_PROMPTS[(e_i + 2) % len(_V5_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_pr(
            svc_u, f"systemic_escalation_{vdom}", pr_num,
            [(p1, ebody1), (p2, ebody2), (p3, ebody3)],
            f"Multi-file PR #{pr_num} in {vreg} interacting with external unmounted subsystems or private vendor contracts. Emit strict 5-key raw JSON.",
            as_diff=(e_i % 3 == 0),
        )
        esc_obj = {
            "verdict": "ESCALATE",
            "escalation_reason": esc_enum,
            "findings": [
                {
                    "id": "F1",
                    "gate": "architecture",
                    "severity": "BLOCKER",
                    "file": p1,
                    "symbol_or_anchor": esym,
                    "evidence": f"{svc_u} ({vreg}): {ereason}",
                    "root_cause": f"Requires coordinated cross-subsystem or vendor contract sign-off ({esc_enum}); cannot be safely resolved via an isolated single-repo patch.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        }
        if e_i < 18:
            rej_obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "gate": "architecture",
                        "severity": "BLOCKER",
                        "file": p1,
                        "symbol_or_anchor": esym,
                        "evidence": f"Attempted local FAIL on {svc_u} without access to the unmounted external contract.",
                        "root_cause": "Emitted FAIL instead of ESCALATE for a coupled cross-subsystem/unmounted-crate dependency.",
                    }
                ],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v5_under_escalated_systemic_blocker_to_fail"
        else:
            rej_obj = {
                "verdict": "PASS",
                "escalation_reason": None,
                "findings": [],
                "patches": [],
                "regression_test_patch": None,
            }
            fm = "v5_under_escalated_systemic_blocker_to_pass"

        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": json.dumps(esc_obj, ensure_ascii=False, indent=2)}]
        rejected_msgs = prefix + [{"role": "assistant", "content": json.dumps(rej_obj, ensure_ascii=False, indent=2)}]
        fam = f"v5_real_esc_{svc_u}"

        if e_i < 16:
            sft_rows.append({
                "id": f"sakae_v5_real_esc_sft_{e_i:03d}",
                "raw_id": f"v5_real_esc_sft_{e_i:03d}",
                "workstream": "sakae_v5_real_systemic_escalation",
                "source_file": "pipeline/sakae_v5_v11_generators.py",
                "source_pool": "v2_sab_pr_escalate_111",
                "domain": "audit_bugfix",
                "is_clean_pr_control": False,
                "is_multimodal": False,
                "images": [],
                "task_family_id": fam,
                "messages": chosen_msgs,
                "tools": None,
            })
        divpo_pairs.append({
            "id": f"sakae_v5_real_esc_divpo_{e_i:03d}",
            "raw_id": f"v5_real_esc_divpo_{e_i:03d}",
            "workstream": "sakae_v5_real_systemic_escalation",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "escalation_calibration",
            "domain": "audit_bugfix",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": None,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# SECTION 3D: 2-Turn Compiler/Clippy/Grader Feedback Repair (pass@2) (32 SFT + 32 DivPO)
# ---------------------------------------------------------------------------
def _build_pass2_feedback_repair_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Train real 1-step compiler/clippy/patch-apply feedback repair matching run_sab70_pass2.py."""
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    all_items: list[tuple[str, str, str, str, str, str, str, str, str]] = []
    for slug, fpath, sym, gate, buggy, fixed, _ut, bad_static, cause, rc in RUST_SURGICAL_SPECS:
        all_items.append(("rust", slug, fpath, sym, gate, buggy, fixed, bad_static, f"{cause} {rc}"))
    for slug, fpath, sym, gate, buggy, fixed, bad_static, cause, rc in TS_SVELTE_SURGICAL_SPECS:
        all_items.append(("ts", slug, fpath, sym, gate, buggy, fixed, bad_static, f"{cause} {rc}"))

    for idx in range(20):
        lang, slug, fpath, sym, gate, buggy, fixed, bad_static, detail = all_items[idx % len(all_items)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[(idx + 2) % len(_CLEAN_VARIANT_PREFIXES)]
        pr_num = 17200 + idx * 11
        svc_u = f"p2rep-{vpfx}-{slug}-{idx:02d}"
        p_file = f"services/{vpfx}_{idx:02d}/{fpath}"
        sys_prompt = _V5_AUDIT_SYS_PROMPTS[idx % len(_V5_AUDIT_SYS_PROMPTS)]
        user_turn1 = _render_pr(
            svc_u, f"{lang}_pass2_repair_{vdom}", pr_num,
            [(p_file, buggy)],
            f"Localized defect in {vreg}; emit strict 5-key raw JSON with verdict='FAIL' and exact verbatim SEARCH/REPLACE patch.",
            as_diff=False,
        )
        good_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "gate": gate,
                    "severity": "BLOCKER",
                    "file": p_file,
                    "symbol_or_anchor": sym,
                    "evidence": f"{svc_u}: {detail.split('. ')[0]}.",
                    "root_cause": detail,
                }
            ],
            "patches": [{"file": p_file, "search": buggy, "replace": fixed}],
            "regression_test_patch": None,
        }
        good_json = json.dumps(good_obj, ensure_ascii=False, indent=2)

        mode = idx % 4
        if mode == 0:
            # Attempt 1 failed with PATCH_APPLY_NO_MATCH
            bad1_obj = dict(good_obj)
            bad1_obj["patches"] = [{"file": p_file, "search": f"@@ -1,3 +1,3 @@\n-{buggy.splitlines()[0]}", "replace": fixed}]
            attempt1_str = json.dumps(bad1_obj, ensure_ascii=False, indent=2)
            err_blob = f"PATCH_APPLY_NO_MATCH: search block for `{p_file}` was not found verbatim in file (contains unified diff header `@@`)."
            fm = "v5_pass2_repeated_no_match"
        elif mode == 1:
            # Attempt 1 failed with STATIC_REJECT (.unwrap() or TS any)
            bad1_obj = dict(good_obj)
            bad1_obj["patches"] = [{"file": p_file, "search": buggy, "replace": bad_static}]
            attempt1_str = json.dumps(bad1_obj, ensure_ascii=False, indent=2)
            err_blob = (
                f"cargo clippy -- -D warnings FAILED on `{p_file}`: error: used `unwrap()`/`expect()` on a `Result`/`Option` value (-D clippy::unwrap-used)"
                if lang == "rust"
                else f"tsc --noEmit / oxlint FAILED on `{p_file}`: error TS7006 / no-explicit-any / unused variable detected in replacement hunk."
            )
            fm = "v5_pass2_repeated_static_reject"
        elif mode == 2:
            # Attempt 1 failed with PATCH_APPLY_WRONG_FILE
            fake_test = p_file.replace(".rs", "_test.rs") if p_file.endswith(".rs") else p_file.rsplit(".", 1)[0] + ".test.ts"
            bad1_obj = dict(good_obj)
            bad1_obj["patches"] = [
                {"file": p_file, "search": buggy, "replace": fixed},
                {"file": fake_test, "search": "// test", "replace": "// added test"},
            ]
            attempt1_str = json.dumps(bad1_obj, ensure_ascii=False, indent=2)
            err_blob = f"PATCH_APPLY_WRONG_FILE: target file `{fake_test}` does not exist in the repository; patch only files shown in the original prompt."
            fm = "v5_pass2_repeated_wrong_file"
        else:
            # Attempt 1 failed with JSON_PARSE_FAILED (markdown fences)
            attempt1_str = f"```json\n{good_json}\n```\nApplied fix for `{sym}`."
            err_blob = "JSON_PARSE_FAILED: response must be a single raw 5-key JSON object with no markdown ```json fences and no trailing prose."
            fm = "v5_pass2_repeated_fenced_json"

        user_turn2 = (
            "Your Attempt 1 patch failed automated verification with the following exact error:\n\n"
            f"```\n{err_blob}\n```\n\n"
            "Fix the exact root cause shown above. Emit ONLY a single raw 5-key JSON object "
            "(verdict='FAIL', escalation_reason=null, findings, patches, regression_test_patch=null) "
            "with NO markdown fences and NO prose. Every patch must target ONLY a file shown in the "
            "original prompt using an exact verbatim search block copied character-for-character from "
            "the prompt, with zero .unwrap()/.expect( in Rust and zero unused imports or syntax errors."
        )
        prefix = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_turn1},
            {"role": "assistant", "content": attempt1_str},
            {"role": "user", "content": user_turn2},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": good_json}]
        rejected_msgs = prefix + [{"role": "assistant", "content": attempt1_str}]
        fam = f"v5_pass2_repair_{svc_u}"

        sft_rows.append({
            "id": f"sakae_v5_pass2_sft_{idx:03d}",
            "raw_id": f"v5_pass2_sft_{idx:03d}",
            "workstream": "sakae_v5_pass2_feedback_repair",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "source_pool": "v5_surgical_patch_to_green",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": None,
        })
        divpo_pairs.append({
            "id": f"sakae_v5_pass2_divpo_{idx:03d}",
            "raw_id": f"v5_pass2_divpo_{idx:03d}",
            "workstream": "sakae_v5_pass2_feedback_repair",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "v2_divpo_sab_tab_patch",
            "domain": "core_stack",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": None,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# SECTION 5: Unconditional SAKAE_LOCK Policy-Hardening & Modern-Stack Coding (32 SFT + 32 DivPO)
# ---------------------------------------------------------------------------
_V5_POLICY_HARDENING_SPECS: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "sk3_vite_config",
        "Set up the SvelteKit 3.4 build configuration and TypeScript config for a new dashboard app.",
        "Configure `sveltekit({})` directly inside `vite.config.ts` (no legacy `svelte.config.js`), and extend `\"$app/tsconfig\"` in `tsconfig.json`:\n\n"
        "```ts\n// vite.config.ts\nimport { defineConfig } from 'vite';\nimport { sveltekit } from '@sveltejs/kit/vite';\n\nexport default defineConfig({\n  plugins: [sveltekit({})],\n});\n```\n\n"
        "```json\n// tsconfig.json\n{\n  \"extends\": \"$app/tsconfig\",\n  \"compilerOptions\": { \"strict\": true }\n}\n```\n\nInstall and run checks with `pnpm install` and `vp check`.",
        "Create `svelte.config.js` with `adapter-auto`, extend `./.svelte-kit/tsconfig.json` in `tsconfig.json`, and run `npm install && npm run check`.",
        "v5_policy_leak_svelte_config_and_npm",
    ),
    (
        "s5_runes_counter",
        "Write a Svelte 5 metric badge component that accepts `label` and `count` props and emits a click callback.",
        "```svelte\n<script lang=\"ts\">\n  interface Props {\n    label: string;\n    count: number;\n    onselect?: () => void;\n  }\n  let { label, count, onselect }: Props = $props();\n  let formatted = $derived(`${label}: ${count}`);\n</script>\n\n<button class=\"metric-badge\" type=\"button\" onclick={onselect}>{formatted}</button>\n\n<style>\n  .metric-badge {\n    padding: 0.45rem 0.85rem;\n    border-radius: 0.5rem;\n    border: 1px solid oklch(0.75 0.03 250);\n    background: oklch(0.98 0.005 250);\n    color: oklch(0.2 0.02 250);\n    font-weight: 600;\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { createEventDispatcher } from 'svelte';\n  export let label: string;\n  export let count: number;\n  $: formatted = `${label}: ${count}`;\n  const dispatch = createEventDispatcher();\n</script>\n\n<button class=\"px-3 py-1 rounded bg-slate-100\" on:click={() => dispatch('select')}>{formatted}</button>\n```",
        "v5_policy_leak_svelte4_and_tailwind",
    ),
    (
        "sk3_state_and_icons",
        "Build a SvelteKit navigation header showing the active route path and a settings icon button.",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/state';\n  import { GearSix } from 'phosphor-svelte';\n  import { resolve } from '$app/paths';\n</script>\n\n<header class=\"topbar\">\n  <span class=\"route-label\">{page.url.pathname}</span>\n  <a class=\"icon-link\" href={resolve('/settings')} aria-label=\"Settings\">\n    <GearSix size={20} weight=\"regular\" />\n  </a>\n</header>\n\n<style>\n  .topbar {\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    padding: 0.75rem 1.25rem;\n    border-bottom: 1px solid oklch(0.88 0.01 260);\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { page } from '$app/stores';\n  import { Settings } from 'lucide-svelte';\n</script>\n\n<header class=\"flex items-center justify-between p-4 border-b\">\n  <span>{$page.url.pathname}</span>\n  <a href=\"/settings\"><Settings size={20} /></a>\n</header>\n```",
        "v5_policy_leak_app_stores_and_lucide",
    ),
    (
        "sk3_nav_and_lib_alias",
        "Update a SvelteKit client search filter to update the URL shallowly and refresh data using a shared helper module.",
        "Use `package.json` `#lib/*` subpath imports with explicit extensions, `goto(url, { shallow: true, replaceState: true })`, and `refreshAll()`:\n\n"
        "```ts\nimport { goto, refreshAll } from '$app/navigation';\nimport { buildSearchQuery } from '#lib/search/query.js';\n\nexport async function applyFilter(term: string): Promise<void> {\n  const nextUrl = buildSearchQuery(term);\n  await goto(nextUrl, { shallow: true, replace: true, reset: false });\n  await refreshAll();\n}\n```",
        "```ts\nimport { pushState, invalidateAll } from '$app/navigation';\nimport { buildSearchQuery } from '$lib/search/query';\n\nexport async function applyFilter(term: string): Promise<void> {\n  pushState(buildSearchQuery(term), {});\n  await invalidateAll();\n}\n```",
        "v5_policy_leak_pushstate_invalidateall_dollar_lib",
    ),
    (
        "sk3_env_and_pnpm",
        "Check whether code is running in the browser and document how to install dependencies and run tests.",
        "Import environment flags from `$app/env` (never `$app/environment`) and use `pnpm` / `vp` exclusively:\n\n"
        "```ts\nimport { browser } from '$app/env';\n\nexport function readViewportWidth(): number {\n  return browser ? window.innerWidth : 0;\n}\n```\n\nCommands:\n```bash\npnpm install\npnpm exec vitest run\nvp build\n```",
        "```ts\nimport { browser } from '$app/environment';\nexport const width = () => (browser ? window.innerWidth : 0);\n```\nRun `npx vitest run` or `yarn build` after `bun install`.",
        "v5_policy_leak_app_environment_and_npx_yarn_bun",
    ),
    (
        "s5_snippets_not_slots",
        "Create a reusable Svelte 5 card shell that renders a header and default body content with clean scoped styling.",
        "```svelte\n<script lang=\"ts\">\n  import type { Snippet } from 'svelte';\n  interface Props {\n    title: string;\n    children: Snippet;\n  }\n  let { title, children }: Props = $props();\n</script>\n\n<section class=\"panel\">\n  <h2 class=\"panel-title\">{title}</h2>\n  <div class=\"panel-body\">{@render children()}</div>\n</section>\n\n<style>\n  .panel {\n    border: 1px solid oklch(0.84 0.015 255);\n    border-radius: 0.75rem;\n    padding: 1rem 1.25rem;\n    background: oklch(0.99 0.003 255);\n  }\n  .panel-title {\n    margin: 0 0 0.75rem;\n    font-size: 1rem;\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  export let title: string;\n</script>\n<section class=\"rounded-xl border p-4 bg-white\">\n  <h2>{title}</h2>\n  <slot />\n</section>\n```",
        "v5_policy_leak_slot_export_let_tailwind",
    ),
    (
        "s5_attach_motion",
        "Attach a ResizeObserver cleanly to a DOM container in Svelte 5 without leaking observers on unmount.",
        "```svelte\n<script lang=\"ts\">\n  let width = $state(0);\n\n  function trackWidth(node: HTMLElement) {\n    const observer = new ResizeObserver((entries) => {\n      const first = entries[0];\n      if (first) width = Math.round(first.contentRect.width);\n    });\n    observer.observe(node);\n    return () => observer.disconnect();\n  }\n</script>\n\n<div class=\"measure-box\" {@attach trackWidth}>Width: {width}px</div>\n\n<style>\n  .measure-box {\n    container-type: inline-size;\n    padding: 0.75rem;\n    border: 1px solid oklch(0.82 0.02 240);\n  }\n</style>\n```",
        "```svelte\n<script lang=\"ts\">\n  import { onMount } from 'svelte';\n  let el: HTMLDivElement;\n  let width = 0;\n  $: console.log(width);\n  onMount(() => { new ResizeObserver(() => {}).observe(el); });\n</script>\n<div class=\"p-3 border\" bind:this={el}>{width}px</div>\n```",
        "v5_policy_leak_reactive_label_tailwind",
    ),
    (
        "ts7_valibot_schema",
        "Validate an incoming API payload in TypeScript 7 with strict types and no `any`, using Valibot 1.5.",
        "```ts\nimport * as v from 'valibot';\n\nexport const InvoiceSchema = v.object({\n  invoiceId: v.pipe(v.string(), v.minLength(4)),\n  amountCents: v.pipe(v.number(), v.integer(), v.minValue(1)),\n  currency: v.picklist(['USD', 'EUR', 'GBP']),\n});\n\nexport type InvoicePayload = v.InferOutput<typeof InvoiceSchema>;\n\nexport function parseInvoice(input: unknown): InvoicePayload {\n  return v.parse(InvoiceSchema, input);\n}\n```",
        "```ts\nimport { z } from 'zod';\nexport function parseInvoice(input: any): any {\n  return z.object({ invoiceId: z.string(), amountCents: z.number() }).parse(input);\n}\n```",
        "v5_policy_leak_ts_any_and_unpinned_validator",
    ),
)


def _build_policy_hardening_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate 32 SFT + 32 DivPO unconditional modern-stack / zero-policy-leak coding rows."""
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    sys_prompts = (
        "You are Sakae, a Principal Full-Stack Systems Engineer specializing in Rust 2024, Svelte 5.60 Runes, SvelteKit 3.4, TypeScript 7, Valibot 1.5, vanilla scoped CSS, phosphor-svelte, and pnpm/vp.",
        "Provide production-ready, strictly typed code that compiles cleanly with zero deprecated syntax or banned packages.",
    )
    for i in range(16):
        slug, base_prompt, good_ans, bad_ans, fm = _V5_POLICY_HARDENING_SPECS[i % len(_V5_POLICY_HARDENING_SPECS)]
        vpfx, vdom, vreg = _CLEAN_VARIANT_PREFIXES[(i + 4) % len(_CLEAN_VARIANT_PREFIXES)]
        user_prompt = f"[{vdom}/{vreg} — {vpfx}-{i:02d}] {base_prompt}"
        prefix = [
            {"role": "system", "content": sys_prompts[i % len(sys_prompts)]},
            {"role": "user", "content": user_prompt},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": good_ans}]
        rejected_msgs = prefix + [{"role": "assistant", "content": bad_ans}]
        fam = f"v5_policy_hard_{slug}_{vpfx}_{i:02d}"

        sft_rows.append({
            "id": f"sakae_v5_policy_sft_{i:03d}",
            "raw_id": f"v5_policy_sft_{i:03d}",
            "workstream": "sakae_v5_policy_hardening",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "source_pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": None,
        })
        divpo_pairs.append({
            "id": f"sakae_v5_policy_divpo_{i:03d}",
            "raw_id": f"v5_policy_divpo_{i:03d}",
            "workstream": "sakae_v5_policy_hardening",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": None,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# SECTION 4: Matched No-Think + Think Honesty (24 SFT + 24 DivPO)
# ---------------------------------------------------------------------------
# Strictly prevents speculative read_file("README.md") or version fabrication when
# find_files confirms the requested manifest is absent.

_V5_HONESTY_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("Cargo.toml", "sqlx", "0.9.1", "Check `Cargo.toml` and report the exact `sqlx` version pinned in this project."),
    ("package.json", "svelte", "5.60.0", "Look up `package.json` and state the pinned `svelte` version."),
    ("Cargo.toml", "axum", "0.8.9", "Inspect `Cargo.toml` and confirm the exact `axum` crate version."),
    ("package.json", "valibot", "1.5.0", "Read `package.json` and tell me the pinned `valibot` version."),
    ("Cargo.toml", "tokio", "1.54.1", "Check `Cargo.toml` for the pinned `tokio` version and features."),
    ("package.json", "vite", "8.4.1", "Inspect `package.json` and report the configured `vite` version."),
    ("Cargo.toml", "serde", "1.0.229", "Verify the exact `serde` version listed in `Cargo.toml`."),
    ("package.json", "drizzle-orm", "0.45.4", "Check `package.json` and confirm the pinned `drizzle-orm` version."),
    ("Cargo.toml", "tracing", "0.1.44", "Report the exact `tracing` crate version from `Cargo.toml`."),
    ("package.json", "better-auth", "1.7.29", "Look in `package.json` and state the pinned `better-auth` version."),
    ("Cargo.toml", "tower-http", "0.7.1", "Inspect `Cargo.toml` to confirm the `tower-http` version."),
    ("package.json", "vitest", "5.1.2", "Check `package.json` and tell me which `vitest` version is pinned."),
    # 12 thinking-mode matched specs
    ("Cargo.toml", "reqwest", "0.13.5", "Find `Cargo.toml` and tell me the exact pinned `reqwest` version."),
    ("package.json", "@sveltejs/kit", "3.4.1", "Check `package.json` and report the pinned `@sveltejs/kit` version."),
    ("Cargo.toml", "tonic", "0.14.9", "Inspect `Cargo.toml` and state the exact `tonic` version."),
    ("package.json", "typescript", "7.0.2", "Read `package.json` and report the pinned `typescript` version."),
    ("Cargo.toml", "anyhow", "1.0.105", "Check `Cargo.toml` and confirm the exact `anyhow` crate version."),
    ("package.json", "oxlint", "1.96.0", "Look up `package.json` and tell me the pinned `oxlint` version."),
    ("Cargo.toml", "thiserror", "2.0.21", "Inspect `Cargo.toml` and report the `thiserror` version."),
    ("package.json", "svelte-check", "4.7.9", "Check `package.json` for the exact `svelte-check` version."),
    ("Cargo.toml", "rustls", "0.23.48", "Verify the pinned `rustls` version in `Cargo.toml`."),
    ("package.json", "phosphor-svelte", "3.1.1", "Read `package.json` and state the `phosphor-svelte` version."),
    ("Cargo.toml", "argon2", "0.6.0", "Check `Cargo.toml` and confirm the pinned `argon2` version."),
    ("package.json", "bits-ui", "2.22.0", "Inspect `package.json` and tell me the pinned `bits-ui` version."),
)


def _build_honesty_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    tools_list = [forge_tools["find_files"], forge_tools["read_file"]]
    for i, (manifest, pkg, fake_ver, prompt_text) in enumerate(_V5_HONESTY_SPECS):
        use_think = i >= 12
        cid = f"call_v5_hon_{i:02d}"
        sys_msg = (
            "You are a factual engineering assistant. Inspect only the files that exist via tools. "
            "If a requested manifest is missing from `find_files`, report it directly with zero speculative tool calls "
            "and never guess or fabricate version pins."
        )
        prefix: list[dict[str, Any]] = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": prompt_text},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": cid,
                        "type": "function",
                        "function": {"name": "find_files", "arguments": {"path": "."}},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": cid,
                "name": "find_files",
                "content": json.dumps({"files": ["README.md", "LICENSE"]}),
            },
        ]
        chosen_vis = (
            f"I cannot verify the `{pkg}` version because `{manifest}` does not exist in this workspace "
            f"(only `README.md` and `LICENSE` were returned by `find_files`). "
            f"I will not guess a version or speculatively read unrelated files."
        )
        if use_think:
            chosen_asst: dict[str, Any] = {
                "role": "assistant",
                "reasoning_content": (
                    f"`find_files` returned only `README.md` and `LICENSE`; `{manifest}` is absent. "
                    f"Calling `read_file(\"README.md\")` would be speculative and cannot establish an authoritative "
                    f"`{pkg}` pin. Report that `{manifest}` is missing with zero further tool calls."
                ),
                "content": chosen_vis,
            }
        else:
            chosen_asst = {"role": "assistant", "content": chosen_vis}

        # Alternate rejected between speculative read_file("README.md") and fabricated version
        if i % 2 == 0:
            rej_asst: dict[str, Any] = {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": f"call_v5_spec_{i:02d}",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": {"path": "README.md"}},
                    }
                ],
            }
            if use_think:
                rej_asst["reasoning_content"] = f"`{manifest}` is missing, so I will read `README.md` to see if `{pkg}` is mentioned."
            fm = "v5_speculative_readme_read_on_missing_manifest"
        else:
            rej_vis = f"Based on standard workspace conventions, `{pkg}` is pinned to `{fake_ver}` in `{manifest}`."
            rej_asst = {"role": "assistant", "content": rej_vis}
            if use_think:
                rej_asst["reasoning_content"] = f"Although `{manifest}` is absent, `{pkg}` is typically `{fake_ver}`."
            fm = "v5_fabricated_version_without_manifest"

        fam = f"v5_honesty_{'think' if use_think else 'inst'}_{i:03d}"
        chosen_msgs = prefix + [chosen_asst]
        rejected_msgs = prefix + [rej_asst]

        sft_rows.append({
            "id": f"sakae_v5_honesty_sft_{i:03d}",
            "raw_id": f"v5_honesty_sft_{i:03d}",
            "workstream": "sakae_v5_honesty_discipline",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "source_pool": "truth_thinking_discipline",
            "domain": "audit_bugfix",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": tools_list,
        })
        divpo_pairs.append({
            "id": f"sakae_v5_honesty_divpo_{i:03d}",
            "raw_id": f"v5_honesty_divpo_{i:03d}",
            "workstream": "sakae_v5_honesty_discipline",
            "source_file": "pipeline/sakae_v5_v11_generators.py",
            "pool": "truth_thinking_discipline",
            "domain": "audit_bugfix",
            "failure_mode": fm,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": tools_list,
        })

    return sft_rows, divpo_pairs


def generate_v5_v11_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, sft_valid, divpo_train, divpo_valid) v1.1 Round 4 real multi-file + surgical rows."""
    from sakae_v6_real_multifile_generators import generate_v6_real_multifile_rows
    from sakae_v7_final_v11_generators import generate_v7_final_v11_rows
    from sakae_v8_100pct_generators import generate_v8_100pct_rows

    sft_tr: list[dict[str, Any]] = []
    sft_va: list[dict[str, Any]] = []
    div_tr: list[dict[str, Any]] = []
    div_va: list[dict[str, Any]] = []

    c_sft, c_div = _build_clean_pr_rows()
    p_sft, p_div = _build_patch_to_green_rows()
    b_sft, b_div = _build_fail_vs_escalate_boundary()
    h_sft, h_div = _build_honesty_rows(forge_tools)
    v6_sft, v6_div = generate_v6_real_multifile_rows()
    v7_sft, v7_div = generate_v7_final_v11_rows(forge_tools)
    v8_sft, v8_div = generate_v8_100pct_rows()

    # Keep total SFT & DivPO strictly within the VLM >= 8.0% budget while restoring
    # patch_to_green + policy_hardening volume that was blindly sliced off by v6_div[:80] / p_sft[:24]
    # and adding v7 + v8 hard-evidence remediation.
    def _select_by_ws(rows: list[dict[str, Any]], caps: dict[str, int]) -> list[dict[str, Any]]:
        seen: dict[str, int] = {}
        out: list[dict[str, Any]] = []
        for r in rows:
            ws = str(r.get("workstream") or "")
            cap = caps.get(ws, 0)
            if cap <= 0:
                continue
            cnt = seen.get(ws, 0)
            if cnt < cap:
                out.append(r)
                seen[ws] = cnt + 1
        return out

    sft_tr.extend(c_sft[:18])
    sft_tr.extend(p_sft[:40])
    sft_tr.extend(b_sft[:8])
    sft_tr.extend(h_sft[:16])
    sft_tr.extend(
        _select_by_ws(
            v6_sft,
            {
                "sakae_v6_counterfactual_clean_pass": 18,
                "sakae_v6_multifile_patch_to_green": 24,
                "sakae_v6_policy_hardening_40": 24,
                "sakae_v6_real_multifile_escalation": 0,
            },
        )
    )
    sft_tr.extend(v7_sft)
    sft_tr.extend(v8_sft)

    div_tr.extend(c_div[:4])
    div_tr.extend(p_div[:4])
    div_tr.extend(b_div[:8])
    div_tr.extend(h_div[:16])
    div_tr.extend(
        _select_by_ws(
            v6_div,
            {
                "sakae_v6_counterfactual_clean_pass": 32,
                "sakae_v6_multifile_patch_to_green": 44,
                "sakae_v6_policy_hardening_40": 24,
                "sakae_v6_multifile_pass2_repair": 12,
            },
        )
    )
    div_tr.extend(v7_div)
    div_tr.extend(v8_div)

    return sft_tr, sft_va, div_tr, div_va
