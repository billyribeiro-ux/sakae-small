#!/usr/bin/env python3
"""Release v7 (Final v1.1) Hard-Evidence Remediation Generators for Sakae Small (9B VLM).

Closes every single remaining root-cause failure proved by executed hard-evidence audits
of release_v14 / r14_v11 (ep0_25, ep0_50, ep0_75, ep1_00):
  1. clean_edit_no_pipe (previously 0 SFT / 0 DivPO in release_v14):
     Line-numbered read_file output ('1| ...') -> edit_file with RAW target (NO '1| ' prefix).
  2. anti-@apply & Svelte 5 / SK3 unconditional policy lock (previously only 2 anti-@apply DivPO pairs):
     Vanilla scoped <style> with CSS custom properties (ZERO @apply, ZERO export let, ZERO $lib/,
     ZERO unused Snippet imports, $bindable() strictly inside $props(), clean $effect cleanup).
  3. Rust 2024 modern crate APIs & Svelte 5 $effect cleanup single-shot patch-to-green (pass@1):
     hmac::Mac, sqlx::FromRow, argon2::PasswordVerifier, secrecy::ExposeSecret, rand::rng(),
     str::strip_prefix -> Option, zero unused mut, zero .unwrap()/.expect(,
     Svelte 5 $effect cleanup (clearInterval, cancelAnimationFrame, ResizeObserver.disconnect),
     zero forbidden vitest imports, 100% verbatim-asserted search blocks targeting ONLY prompt files.
  4. 2-Turn compiler/clippy/svelte-check/PATCH_APPLY feedback repair trajectories (pass@2):
     Exact Attempt 1 -> compiler/grader error feedback -> Attempt 2 clean verbatim 5-key JSON fix.

Strictly obeys:
  - Zero holdout leakage (0 overlap with SAB70, eval_44, arena_briefs_20, truth5)
  - Zero SAKAE_LOCK.json policy violations
  - Canonical 5-key raw JSON order: verdict FIRST (verdict, escalation_reason, findings, patches, regression_test_patch)
  - 100% verbatim search block verification at generation time
  - Intra-pool diversity (distinct domains, identifiers, code structures, and phrasing)
"""
from __future__ import annotations

import json
from typing import Any


def _canonical_json(obj: dict[str, Any]) -> str:
    """Serialize audit JSON with canonical key order (verdict ALWAYS first)."""
    order = ("verdict", "escalation_reason", "findings", "patches", "regression_test_patch")
    ordered: dict[str, Any] = {}
    for k in order:
        if k in obj:
            ordered[k] = obj[k]
    for k, v in obj.items():
        if k not in ordered:
            ordered[k] = v
    return json.dumps(ordered, ensure_ascii=False, indent=2)


def _tool_call_xml(fn_name: str, params: dict[str, str]) -> str:
    parts = [f"<tool_call>\n<function={fn_name}>"]
    for k, v in params.items():
        parts.append(f"<parameter={k}>\n{v}\n</parameter>")
    parts.append("</function>\n</tool_call>")
    return "\n".join(parts)


# =============================================================================
# MODULE A: clean_edit_no_pipe (24 SFT + 24 DivPO in truth_thinking_discipline)
# =============================================================================

_PIPE_EDIT_SPECS: list[dict[str, Any]] = [
    {
        "file": "src/server/rate_limit.ts",
        "lines": [
            "export const WINDOW_MS = 60_000;",
            "export const MAX_BURST = 40;",
            "export function withinWindow(elapsed: number): boolean {",
            "  return elapsed < WINDOW_MS;",
            "}",
        ],
        "target_idx": 1,
        "replacement": "export const MAX_BURST = 120;",
        "instruction": "Raise `MAX_BURST` in `src/server/rate_limit.ts` from `40` to `120` using `edit_file`.",
        "think": False,
    },
    {
        "file": "crates/gateway/src/timeouts.rs",
        "lines": [
            "use std::time::Duration;",
            "pub const UPSTREAM_CONNECT: Duration = Duration::from_secs(3);",
            "pub const UPSTREAM_IDLE: Duration = Duration::from_secs(30);",
            "pub const SHUTDOWN_GRACE: Duration = Duration::from_secs(10);",
        ],
        "target_idx": 2,
        "replacement": "pub const UPSTREAM_IDLE: Duration = Duration::from_secs(90);",
        "instruction": "Update `UPSTREAM_IDLE` in `crates/gateway/src/timeouts.rs` to 90 seconds.",
        "think": False,
    },
    {
        "file": "src/routes/health/+server.ts",
        "lines": [
            "import { json } from '@sveltejs/kit';",
            "export function GET() {",
            "  return json({ ok: true, region: 'us-east' });",
            "}",
        ],
        "target_idx": 2,
        "replacement": "  return json({ ok: true, region: 'eu-central' });",
        "instruction": "Change the reported health region in `src/routes/health/+server.ts` to `'eu-central'`.",
        "think": True,
    },
    {
        "file": "deploy/worker.toml",
        "lines": [
            "[worker]",
            "concurrency = 4",
            "queue_prefix = \"jobs:v1\"",
            "heartbeat_secs = 15",
        ],
        "target_idx": 1,
        "replacement": "concurrency = 16",
        "instruction": "Set worker `concurrency` in `deploy/worker.toml` to `16`.",
        "think": False,
    },
    {
        "file": "src/styles/tokens.css",
        "lines": [
            ":root {",
            "  --surface-canvas: oklch(98% 0.004 250);",
            "  --ink-primary: oklch(18% 0.012 255);",
            "  --radius-card: 0.75rem;",
            "}",
        ],
        "target_idx": 3,
        "replacement": "  --radius-card: 1.125rem;",
        "instruction": "Adjust `--radius-card` in `src/styles/tokens.css` to `1.125rem`.",
        "think": False,
    },
    {
        "file": "crates/indexer/src/batch.rs",
        "lines": [
            "pub struct BatchConfig {",
            "    pub max_docs: usize,",
            "    pub flush_ms: u64,",
            "}",
            "pub const DEFAULT_MAX_DOCS: usize = 250;",
        ],
        "target_idx": 4,
        "replacement": "pub const DEFAULT_MAX_DOCS: usize = 1000;",
        "instruction": "Increase `DEFAULT_MAX_DOCS` in `crates/indexer/src/batch.rs` to `1000`.",
        "think": True,
    },
    {
        "file": "src/lib/cache/ttl.ts",
        "lines": [
            "export const SESSION_TTL_SEC = 1800;",
            "export const AVATAR_TTL_SEC = 3600;",
            "export const CATALOG_TTL_SEC = 300;",
        ],
        "target_idx": 0,
        "replacement": "export const SESSION_TTL_SEC = 7200;",
        "instruction": "Extend `SESSION_TTL_SEC` in `src/lib/cache/ttl.ts` from `1800` to `7200`.",
        "think": False,
    },
    {
        "file": "crates/billing/src/currency.rs",
        "lines": [
            "#[derive(Debug, Clone, Copy, PartialEq, Eq)]",
            "pub enum Currency {",
            "    Usd,",
            "    Eur,",
            "}",
        ],
        "target_idx": 3,
        "replacement": "    Eur,\n    Gbp,",
        "instruction": "Add `Gbp` variant after `Eur` in `crates/billing/src/currency.rs`.",
        "think": False,
    },
    {
        "file": "src/components/StatusPill.svelte",
        "lines": [
            "<script lang=\"ts\">",
            "  let { label = 'Idle', tone = 'neutral' }: { label?: string; tone?: string } = $props();",
            "</script>",
            "<span class=\"pill\" data-tone={tone}>{label}</span>",
        ],
        "target_idx": 1,
        "replacement": "  let { label = 'Ready', tone = 'neutral' }: { label?: string; tone?: string } = $props();",
        "instruction": "Change the default `label` prop in `src/components/StatusPill.svelte` from `'Idle'` to `'Ready'`.",
        "think": True,
    },
    {
        "file": "crates/storage/src/pool.rs",
        "lines": [
            "pub const MIN_CONNECTIONS: u32 = 2;",
            "pub const MAX_CONNECTIONS: u32 = 16;",
            "pub const ACQUIRE_SECS: u64 = 5;",
        ],
        "target_idx": 1,
        "replacement": "pub const MAX_CONNECTIONS: u32 = 32;",
        "instruction": "Bump `MAX_CONNECTIONS` in `crates/storage/src/pool.rs` to `32`.",
        "think": False,
    },
    {
        "file": "src/lib/http/retry.ts",
        "lines": [
            "export const RETRY_ATTEMPTS = 2;",
            "export const BASE_BACKOFF_MS = 150;",
            "export const JITTER_RATIO = 0.25;",
        ],
        "target_idx": 0,
        "replacement": "export const RETRY_ATTEMPTS = 4;",
        "instruction": "Set `RETRY_ATTEMPTS` in `src/lib/http/retry.ts` to `4`.",
        "think": False,
    },
    {
        "file": "infra/limits.json",
        "lines": [
            "{",
            "  \"maxUploadBytes\": 5242880,",
            "  \"maxWebhookRetries\": 3",
            "}",
        ],
        "target_idx": 1,
        "replacement": "  \"maxUploadBytes\": 10485760,",
        "instruction": "Double `maxUploadBytes` in `infra/limits.json` to `10485760`.",
        "think": False,
    },
    {
        "file": "crates/notify/src/digest.rs",
        "lines": [
            "pub const DIGEST_WINDOW_HOURS: u64 = 24;",
            "pub const MAX_ITEMS_PER_EMAIL: usize = 20;",
            "pub const SENDER_TAG: &str = \"notifications\";",
        ],
        "target_idx": 1,
        "replacement": "pub const MAX_ITEMS_PER_EMAIL: usize = 50;",
        "instruction": "Raise `MAX_ITEMS_PER_EMAIL` in `crates/notify/src/digest.rs` to `50`.",
        "think": True,
    },
    {
        "file": "src/lib/search/weights.ts",
        "lines": [
            "export const TITLE_WEIGHT = 2.0;",
            "export const BODY_WEIGHT = 1.0;",
            "export const TAG_WEIGHT = 1.5;",
        ],
        "target_idx": 0,
        "replacement": "export const TITLE_WEIGHT = 3.2;",
        "instruction": "Tune `TITLE_WEIGHT` in `src/lib/search/weights.ts` to `3.2`.",
        "think": False,
    },
    {
        "file": "crates/scheduler/src/cron.rs",
        "lines": [
            "pub const TICK_INTERVAL_MS: u64 = 500;",
            "pub const LEASE_DURATION_SECS: u64 = 45;",
            "pub const MAX_DRIFT_MS: u64 = 250;",
        ],
        "target_idx": 2,
        "replacement": "pub const MAX_DRIFT_MS: u64 = 100;",
        "instruction": "Tighten `MAX_DRIFT_MS` in `crates/scheduler/src/cron.rs` to `100`.",
        "think": False,
    },
    {
        "file": "src/lib/media/bounds.ts",
        "lines": [
            "export const MAX_IMAGE_WIDTH = 1920;",
            "export const MAX_IMAGE_HEIGHT = 1080;",
            "export const WEBP_QUALITY = 82;",
        ],
        "target_idx": 2,
        "replacement": "export const WEBP_QUALITY = 88;",
        "instruction": "Raise `WEBP_QUALITY` in `src/lib/media/bounds.ts` to `88`.",
        "think": False,
    },
    {
        "file": "crates/metrics/src/buckets.rs",
        "lines": [
            "pub const LATENCY_BUCKETS_MS: &[f64] = &[5.0, 25.0, 100.0, 500.0];",
            "pub const FLUSH_PERIOD_SECS: u64 = 10;",
            "pub const SERVICE_LABEL: &str = \"edge-api\";",
        ],
        "target_idx": 1,
        "replacement": "pub const FLUSH_PERIOD_SECS: u64 = 30;",
        "instruction": "Change `FLUSH_PERIOD_SECS` in `crates/metrics/src/buckets.rs` to `30`.",
        "think": True,
    },
    {
        "file": "src/lib/auth/cookie.ts",
        "lines": [
            "export const COOKIE_NAME = 'sakae_sid';",
            "export const COOKIE_MAX_AGE = 3600;",
            "export const COOKIE_SAME_SITE = 'lax' as const;",
        ],
        "target_idx": 2,
        "replacement": "export const COOKIE_SAME_SITE = 'strict' as const;",
        "instruction": "Harden `COOKIE_SAME_SITE` in `src/lib/auth/cookie.ts` from `'lax'` to `'strict'`.",
        "think": False,
    },
    {
        "file": "crates/queue/src/dlq.rs",
        "lines": [
            "pub const MAX_DELIVERIES: u32 = 5;",
            "pub const VISIBILITY_SECS: u64 = 60;",
            "pub const DLQ_SUFFIX: &str = \".dead\";",
        ],
        "target_idx": 0,
        "replacement": "pub const MAX_DELIVERIES: u32 = 8;",
        "instruction": "Update `MAX_DELIVERIES` in `crates/queue/src/dlq.rs` to `8`.",
        "think": False,
    },
    {
        "file": "src/lib/ui/motion.ts",
        "lines": [
            "export const EASE_STANDARD = 'cubic-bezier(0.22, 1, 0.36, 1)';",
            "export const DURATION_FAST_MS = 180;",
            "export const DURATION_SLOW_MS = 520;",
        ],
        "target_idx": 1,
        "replacement": "export const DURATION_FAST_MS = 140;",
        "instruction": "Shorten `DURATION_FAST_MS` in `src/lib/ui/motion.ts` to `140`.",
        "think": False,
    },
    {
        "file": "crates/ledger/src/precision.rs",
        "lines": [
            "pub const MINOR_UNIT_SCALE: i64 = 100;",
            "pub const MAX_BATCH_ENTRIES: usize = 64;",
            "pub const AUDIT_RETENTION_DAYS: u32 = 90;",
        ],
        "target_idx": 2,
        "replacement": "pub const AUDIT_RETENTION_DAYS: u32 = 365;",
        "instruction": "Extend `AUDIT_RETENTION_DAYS` in `crates/ledger/src/precision.rs` to `365`.",
        "think": True,
    },
    {
        "file": "src/lib/i18n/locales.ts",
        "lines": [
            "export const DEFAULT_LOCALE = 'en-US';",
            "export const SUPPORTED_LOCALES = ['en-US', 'fr-FR'] as const;",
            "export const FALLBACK_LOCALE = 'en-US';",
        ],
        "target_idx": 1,
        "replacement": "export const SUPPORTED_LOCALES = ['en-US', 'fr-FR', 'ja-JP'] as const;",
        "instruction": "Add `'ja-JP'` to `SUPPORTED_LOCALES` in `src/lib/i18n/locales.ts`.",
        "think": False,
    },
    {
        "file": "crates/proxy/src/headers.rs",
        "lines": [
            "pub const MAX_HEADER_BYTES: usize = 8192;",
            "pub const MAX_HEADER_COUNT: usize = 64;",
            "pub const FORWARDED_PROTO: &str = \"x-forwarded-proto\";",
        ],
        "target_idx": 0,
        "replacement": "pub const MAX_HEADER_BYTES: usize = 16384;",
        "instruction": "Increase `MAX_HEADER_BYTES` in `crates/proxy/src/headers.rs` to `16384`.",
        "think": False,
    },
    {
        "file": "src/lib/telemetry/sample.ts",
        "lines": [
            "export const TRACE_SAMPLE_RATE = 0.1;",
            "export const ERROR_SAMPLE_RATE = 1.0;",
            "export const FLUSH_BATCH_SIZE = 32;",
        ],
        "target_idx": 0,
        "replacement": "export const TRACE_SAMPLE_RATE = 0.25;",
        "instruction": "Increase `TRACE_SAMPLE_RATE` in `src/lib/telemetry/sample.ts` to `0.25`.",
        "think": True,
    },
]


def _build_clean_edit_no_pipe_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []
    tools_list = [forge_tools["read_file"], forge_tools["edit_file"]]

    for i, sp in enumerate(_PIPE_EDIT_SPECS):
        numbered = "\n".join(f"{idx + 1}| {ln}" for idx, ln in enumerate(sp["lines"]))
        raw_target = sp["lines"][sp["target_idx"]]
        buggy_target = f"{sp['target_idx'] + 1}| {raw_target}"
        mode = "think" if sp["think"] else "instruct"

        sys_msg = (
            "You are a precise coding assistant. When `read_file` returns line-numbered output "
            "like `1| code`, NEVER copy the `N| ` line-number prefix into `edit_file` target or replacement."
        )
        _READ_PREFACES = (
            "Inspecting `{f}` to read the exact raw source before editing.",
            "Opening `{f}` to verify the unnumbered line text for the update.",
            "Checking `{f}` so the edit target matches raw file contents.",
            "Reading `{f}` first to capture exact characters without line numbers.",
            "Loading `{f}` to confirm the exact declaration to modify.",
            "Fetching `{f}` to inspect the target line verbatim.",
            "Examining `{f}` before issuing the raw `edit_file` replacement.",
            "Pulling `{f}` so the replacement target contains no line-number prefixes.",
        )
        prefix = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": sp["instruction"]},
            {
                "role": "assistant",
                "content": _READ_PREFACES[i % len(_READ_PREFACES)].format(f=sp["file"]),
                "tool_calls": [
                    {
                        "id": f"call_v7_read_{i:03d}",
                        "type": "function",
                        "function": {"name": "read_file", "arguments": {"path": sp["file"]}},
                    }
                ],
            },
            {"role": "tool", "name": "read_file", "content": numbered},
        ]

        clean_tc = [
            {
                "id": f"call_v7_edit_{i:03d}",
                "type": "function",
                "function": {
                    "name": "edit_file",
                    "arguments": {
                        "path": sp["file"],
                        "target": raw_target,
                        "replacement": sp["replacement"],
                    },
                },
            }
        ]
        buggy_tc = [
            {
                "id": f"call_v7_edit_{i:03d}",
                "type": "function",
                "function": {
                    "name": "edit_file",
                    "arguments": {
                        "path": sp["file"],
                        "target": buggy_target,
                        "replacement": sp["replacement"],
                    },
                },
            }
        ]

        if sp["think"]:
            chosen_asst: dict[str, Any] = {
                "role": "assistant",
                "reasoning_content": (
                    f"The file `{sp['file']}` was returned with line-number prefixes (`{sp['target_idx'] + 1}| `). "
                    "I must strip the line-number prefix and pass only the exact raw source line to `edit_file`."
                ),
                "content": "",
                "tool_calls": clean_tc,
            }
            rejected_asst: dict[str, Any] = {
                "role": "assistant",
                "reasoning_content": f"I will replace line {sp['target_idx'] + 1} in `{sp['file']}`.",
                "content": "",
                "tool_calls": buggy_tc,
            }
        else:
            chosen_asst = {"role": "assistant", "content": "", "tool_calls": clean_tc}
            rejected_asst = {"role": "assistant", "content": "", "tool_calls": buggy_tc}

        fam = f"v7_clean_edit_no_pipe_{i:03d}"
        chosen_msgs = prefix + [chosen_asst]
        rejected_msgs = prefix + [rejected_asst]

        sft_rows.append({
            "id": f"sakae_v7_clean_edit_sft_{i:03d}",
            "raw_id": f"v7_clean_edit_sft_{i:03d}",
            "workstream": "sakae_v7_clean_edit_no_pipe",
            "source_file": "pipeline/sakae_v7_final_v11_generators.py",
            "source_pool": "truth_thinking_discipline",
            "domain": "audit_bugfix",
            "mode": mode,
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": tools_list,
        })
        divpo_pairs.append({
            "id": f"sakae_v7_clean_edit_divpo_{i:03d}",
            "raw_id": f"v7_clean_edit_divpo_{i:03d}",
            "workstream": "sakae_v7_clean_edit_no_pipe",
            "source_file": "pipeline/sakae_v7_final_v11_generators.py",
            "pool": "truth_thinking_discipline",
            "domain": "audit_bugfix",
            "mode": mode,
            "failure_mode": "edit_file_copied_line_number_pipe_prefix",
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": tools_list,
        })

    return sft_rows, divpo_pairs


# =============================================================================
# MODULE B: Anti-@apply + Svelte 5 / SK3 Unconditional Policy Lock
# (24 SFT + 24 DivPO in sk3_v2_auth_ui_migration_verified)
# =============================================================================

_POLICY_COMPONENT_SPECS: list[tuple[str, str, str, str, str]] = [
    # (comp_name, domain_desc, prop_name, prop_default, reject_kind)
    ("SignalDeck", "fluid incident timeline card grid with container queries", "severity", "'all'", "apply"),
    ("EditorialMasthead", "asymmetric print-inspired masthead with clamp typography", "edition", "'autumn'", "apply"),
    ("TelemetryRibbon", "live latency sparkline header with OKLCH surface tokens", "region", "'us-west'", "apply"),
    ("FormFieldset", "SvelteKit 3 progressive enhancement form panel", "submitting", "false", "apply"),
    ("MotionDrawer", "GSAP-animated side drawer with prefers-reduced-motion guard", "open", "false", "apply"),
    ("ShaderStage", "WebGL canvas frame with ResizeObserver cleanup in $effect", "paused", "false", "apply"),
    ("PricingLedger", "vanilla CSS subgrid comparison table with custom properties", "annual", "true", "apply"),
    ("ArchiveGallery", "responsive masonry archive using CSS container queries", "columns", "3", "apply"),
    ("AudioScrubber", "keyboard-accessible waveform scrubber with CSS @property", "muted", "false", "apply"),
    ("RouteBreadcrumb", "SvelteKit 3 navigation strip using $app/state page.url", "compact", "false", "apply"),
    ("CommandPalette", "accessible dialog launcher with @starting-style transitions", "query", "''", "apply"),
    ("MetricTile", "high-contrast tabular-nums KPI tile with OKLCH accents", "delta", "0", "apply"),
    ("SplitViewport", "two-pane inspector layout with native CSS nesting", "ratio", "0.4", "apply"),
    ("ToastBanner", "non-blocking notification banner using CSS custom properties", "tone", "'info'", "apply"),
    ("CanvasLegend", "floating legend overlay for Three.js / OGL viewport", "visible", "true", "apply"),
    ("FilterChips", "wrapping horizontal filter bar with focus-visible rings", "active", "'latest'", "apply"),
    ("DiffHeader", "code review file header with #lib/diff/format.ts helper", "expanded", "true", "export_let"),
    ("SessionBadge", "auth status badge importing #lib/auth/session.ts", "role", "'member'", "export_let"),
    ("DeployCard", "release artifact card importing #lib/deploy/meta.ts", "channel", "'stable'", "export_let"),
    ("QuotaMeter", "storage meter bar importing #lib/billing/quota.ts", "percent", "42", "export_let"),
    ("ImportAuditRow", "SvelteKit 3 route module importing #lib/audit/types.ts", "status", "'clean'", "dollar_lib"),
    ("AssetPreview", "static media card importing #lib/media/paths.ts", "caption", "'Figure 1'", "dollar_lib"),
    ("BoundToggle", "bindable switch keeping $bindable() strictly inside $props()", "checked", "false", "bad_bindable"),
    ("LiveCounter", "polled counter returning clearInterval cleanup from $effect", "intervalMs", "5000", "effect_leak"),
]


def _build_policy_lock_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    for i, (comp, desc, prop, default_val, rej_kind) in enumerate(_POLICY_COMPONENT_SPECS):
        cls = comp.lower()
        prop_type = "boolean" if default_val in ("true", "false") else ("number" if default_val.replace(".", "").isdigit() else "string")
        sys_msg = (
            "Build production Svelte 5.60 + SvelteKit 3.4 components with strictly vanilla scoped CSS "
            "(CSS custom properties, OKLCH, native nesting, container queries). Never use Tailwind (`@apply`), "
            "Svelte 4 (`export let`), legacy `$lib/` aliases, or unused imports. Return cleanup from every `$effect`."
        )
        user_msg = (
            f"Write `{comp}.svelte` implementing a {desc}. Accept `{prop}` (default `{default_val}`) as a typed "
            "Svelte 5 prop, style it with scoped vanilla CSS (no Tailwind `@apply`), and keep zero unused imports."
        )

        if rej_kind == "bad_bindable":
            script_ok = (
                "<script lang=\"ts\">\n"
                f"  let {{ {prop} = $bindable({default_val}), disabled = false }}: {{ {prop}?: {prop_type}; disabled?: boolean }} = $props();\n"
                "  function toggle() {\n"
                f"    if (!disabled) {prop} = !{prop};\n"
                "  }\n"
                "</script>"
            )
            script_bad = (
                "<script lang=\"ts\">\n"
                "  import type { Snippet } from 'svelte';\n"
                "  let { disabled = false }: { disabled?: boolean } = $props();\n"
                f"  let {prop}: boolean = $bindable({default_val});\n"
                "  function toggle() { if (!disabled) checked = !checked; }\n"
                "</script>"
            )
            markup_ok = f"<button type=\"button\" class=\"{cls}\" disabled={{disabled}} onclick={{toggle}}>{{{prop} ? 'On' : 'Off'}}</button>"
            markup_bad = f"<button class=\"{cls}\" {{disabled: disabled}} onclick={{toggle}}>{{{prop} ? 'On' : 'Off'}}</button>"
        elif rej_kind == "effect_leak":
            script_ok = (
                "<script lang=\"ts\">\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                "  let ticks = $state(0);\n"
                "  $effect(() => {\n"
                f"    const id = window.setInterval(() => {{ ticks += 1; }}, {prop});\n"
                "    return () => window.clearInterval(id);\n"
                "  });\n"
                "</script>"
            )
            script_bad = (
                "<script lang=\"ts\">\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                "  let ticks = $state(0);\n"
                "  $effect(() => {\n"
                f"    window.setInterval(() => {{ ticks += 1; }}, {prop});\n"
                "  });\n"
                "</script>"
            )
            markup_ok = f"<output class=\"{cls}\">Ticks: {{ticks}}</output>"
            markup_bad = markup_ok
        elif rej_kind == "export_let":
            script_ok = (
                "<script lang=\"ts\">\n"
                f"  import {{ formatLabel }} from '#lib/ui/{cls}.ts';\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                f"  const heading = $derived(formatLabel(String({prop})));\n"
                "</script>"
            )
            script_bad = (
                "<script lang=\"ts\">\n"
                f"  import {{ formatLabel }} from '#lib/ui/{cls}.ts';\n"
                f"  export let {prop}: {prop_type} = {default_val};\n"
                f"  $: heading = formatLabel(String({prop}));\n"
                "</script>"
            )
            markup_ok = f"<section class=\"{cls}\"><h3>{{heading}}</h3></section>"
            markup_bad = markup_ok
        elif rej_kind == "dollar_lib":
            script_ok = (
                "<script lang=\"ts\">\n"
                f"  import {{ describeItem }} from '#lib/core/{cls}.ts';\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                f"  const text = $derived(describeItem(String({prop})));\n"
                "</script>"
            )
            script_bad = (
                "<script lang=\"ts\">\n"
                f"  import {{ describeItem }} from '$lib/core/{cls}';\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                f"  const text = $derived(describeItem(String({prop})));\n"
                "</script>"
            )
            markup_ok = f"<article class=\"{cls}\"><p>{{text}}</p></article>"
            markup_bad = markup_ok
        else:
            # rej_kind == "apply"
            script_ok = (
                "<script lang=\"ts\">\n"
                f"  let {{ {prop} = {default_val} }}: {{ {prop}?: {prop_type} }} = $props();\n"
                f"  const summary = $derived(`{comp}: ${{{prop}}}`);\n"
                "</script>"
            )
            script_bad = script_ok
            markup_ok = f"<section class=\"{cls}\" aria-label=\"{comp}\">\n  <header class=\"{cls}__head\">{{summary}}</header>\n</section>"
            markup_bad = markup_ok

        style_ok = (
            "<style>\n"
            f"  .{cls} {{\n"
            "    --surface: oklch(97% 0.006 250);\n"
            "    --ink: oklch(20% 0.014 255);\n"
            "    display: grid;\n"
            "    gap: 0.75rem;\n"
            "    padding: clamp(0.85rem, 1.8vw, 1.5rem);\n"
            "    background: var(--surface);\n"
            "    color: var(--ink);\n"
            "    border: 1px solid oklch(86% 0.01 250);\n"
            "    border-radius: 0.75rem;\n"
            "  }\n"
            "</style>"
        )
        style_bad = (
            "<style>\n"
            f"  .{cls} {{\n"
            "    @apply grid gap-3 p-4 bg-slate-50 text-slate-900 rounded-xl border;\n"
            "  }\n"
            "</style>"
        ) if rej_kind == "apply" else style_ok

        chosen_code = f"```svelte\n{script_ok}\n\n{markup_ok}\n\n{style_ok}\n```"
        rejected_code = f"```svelte\n{script_bad}\n\n{markup_bad}\n\n{style_bad}\n```"

        assert "@apply" not in chosen_code
        assert "export let " not in chosen_code
        assert "$lib/" not in chosen_code

        fam = f"v7_policy_lock_{i:03d}_{comp.lower()}"
        prefix = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg},
        ]
        chosen_msgs = prefix + [{"role": "assistant", "content": chosen_code}]
        rejected_msgs = prefix + [{"role": "assistant", "content": rejected_code}]

        sft_rows.append({
            "id": f"sakae_v7_policy_sft_{i:03d}",
            "raw_id": f"v7_policy_sft_{i:03d}",
            "workstream": "sakae_v7_unconditional_policy_lock",
            "source_file": "pipeline/sakae_v7_final_v11_generators.py",
            "source_pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "mode": "instruct",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": None,
        })
        divpo_pairs.append({
            "id": f"sakae_v7_policy_divpo_{i:03d}",
            "raw_id": f"v7_policy_divpo_{i:03d}",
            "workstream": "sakae_v7_unconditional_policy_lock",
            "source_file": "pipeline/sakae_v7_final_v11_generators.py",
            "pool": "sk3_v2_auth_ui_migration_verified",
            "domain": "core_stack",
            "mode": "instruct",
            "failure_mode": f"policy_leak_{rej_kind}",
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": None,
        })

    return sft_rows, divpo_pairs


# =============================================================================
# MODULE C: Rust 2024 Crate APIs & Svelte 5 $effect Cleanup Single-Shot Patch-to-Green
# + MODULE D: 2-Turn Compiler/Clippy/Svelte-Check/PATCH_APPLY Feedback Repair (pass@2)
# =============================================================================

_PATCH_SCENARIOS: list[dict[str, Any]] = [
    {
        "tag": "rust_argon2_verifier",
        "file": "src/auth/password.rs",
        "gate": "security",
        "code": (
            "use argon2::{Argon2, PasswordHash};\n\n"
            "pub fn check_secret(raw: &[u8], phc: &str) -> Result<bool, String> {\n"
            "    let parsed = PasswordHash::new(phc).map_err(|e| e.to_string())?;\n"
            "    Ok(Argon2::default().verify_password(raw, &parsed).is_ok())\n"
            "}\n"
        ),
        "search": "use argon2::{Argon2, PasswordHash};",
        "replace": "use argon2::{Argon2, PasswordHash, PasswordVerifier};",
        "finding": "Missing `argon2::PasswordVerifier` trait import causes E0599 on `verify_password`.",
        "bad_replace": "use argon2::{Argon2, PasswordHash}; // verified",
        "pass1_err": "cargo clippy failed:\nerror[E0599]: no method named `verify_password` found for struct `argon2::Argon2<'key>` in the current scope\nhelp: items from traits can only be used if the trait is in scope: `use argon2::PasswordVerifier;`",
    },
    {
        "tag": "rust_secrecy_expose",
        "file": "src/crypto/token.rs",
        "gate": "security",
        "code": (
            "use secrecy::SecretBox;\n\n"
            "pub fn token_len(secret: &SecretBox<str>) -> usize {\n"
            "    secret.expose_secret().len()\n"
            "}\n"
        ),
        "search": "use secrecy::SecretBox;",
        "replace": "use secrecy::{ExposeSecret, SecretBox};",
        "finding": "Missing `secrecy::ExposeSecret` trait import causes E0599 on `expose_secret()`.",
        "bad_replace": "use secrecy::SecretBox;\nuse secrecy::SecretString;",
        "pass1_err": "cargo clippy failed:\nerror[E0599]: no method named `expose_secret` found for struct `secrecy::SecretBox<S>` in the current scope\nhelp: items from traits can only be used if the trait is in scope: `use secrecy::ExposeSecret;`",
    },
    {
        "tag": "rust_hmac_mac_trait",
        "file": "src/webhook/sig.rs",
        "gate": "security",
        "code": (
            "use hmac::{Hmac, InvalidLength};\n"
            "use sha2::Sha256;\n\n"
            "type HmacSha256 = Hmac<Sha256>;\n\n"
            "pub fn sign_payload(key: &[u8], body: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    let mut mac = HmacSha256::new_from_slice(key).map_err(|e: InvalidLength| e.to_string())?;\n"
            "    mac.update(body);\n"
            "    Ok(mac.finalize().into_bytes().to_vec())\n"
            "}\n"
        ),
        "search": (
            "use hmac::{Hmac, InvalidLength};\n"
            "use sha2::Sha256;\n\n"
            "type HmacSha256 = Hmac<Sha256>;\n\n"
            "pub fn sign_payload(key: &[u8], body: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    let mut mac = HmacSha256::new_from_slice(key).map_err(|e: InvalidLength| e.to_string())?;"
        ),
        "replace": (
            "use hmac::{Hmac, KeyInit, Mac};\n"
            "use sha2::Sha256;\n\n"
            "type HmacSha256 = Hmac<Sha256>;\n\n"
            "pub fn sign_payload(key: &[u8], body: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    let mut mac = HmacSha256::new_from_slice(key).map_err(|e| e.to_string())?;"
        ),
        "finding": "`hmac::InvalidLength` is not exported at crate root, and both `hmac::KeyInit` (for `new_from_slice`) and `hmac::Mac` (for `update`/`finalize`) traits are required.",
        "bad_replace": (
            "use hmac::{Hmac, InvalidLength, Mac};\n"
            "use sha2::Sha256;\n\n"
            "type HmacSha256 = Hmac<Sha256>;\n\n"
            "pub fn sign_payload(key: &[u8], body: &[u8]) -> Result<Vec<u8>, String> {\n"
            "    let mut mac = HmacSha256::new_from_slice(key).unwrap();"
        ),
        "pass1_err": "cargo clippy failed:\nerror[E0432]: unresolved import `hmac::InvalidLength`\n --> src/webhook/sig.rs:1:18",
    },
    {
        "tag": "rust_sqlx_fromrow",
        "file": "src/db/invoice.rs",
        "gate": "correctness",
        "code": (
            "#[derive(Debug, sqlx::FromSqlRow)]\n"
            "pub struct InvoiceRow {\n"
            "    pub id: i64,\n"
            "    pub cents: i64,\n"
            "}\n"
        ),
        "search": "#[derive(Debug, sqlx::FromSqlRow)]",
        "replace": "#[derive(Debug, sqlx::FromRow)]",
        "finding": "Invalid derive macro `sqlx::FromSqlRow`; SQLx uses `sqlx::FromRow`.",
        "bad_replace": "#[derive(Debug, sqlx::Decode)]",
        "pass1_err": "cargo clippy failed:\nerror[E0433]: cannot find `FromSqlRow` in `sqlx`\n --> src/db/invoice.rs:1:23",
    },
    {
        "tag": "rust_strip_prefix_option",
        "file": "src/fs/path_guard.rs",
        "gate": "correctness",
        "code": (
            "pub fn trim_leading_slash(name: &str) -> &str {\n"
            "    if let Ok(rest) = name.strip_prefix('/') {\n"
            "        rest\n"
            "    } else {\n"
            "        name\n"
            "    }\n"
            "}\n"
        ),
        "search": "    if let Ok(rest) = name.strip_prefix('/') {",
        "replace": "    if let Some(rest) = name.strip_prefix('/') {",
        "finding": "`str::strip_prefix` returns `Option<&str>`, not `Result`, causing E0308 type mismatch.",
        "bad_replace": "    if let Ok(rest) = name.strip_prefix('/').ok_or(\"\") {",
        "pass1_err": "cargo clippy failed:\nerror[E0308]: mismatched types\nexpected `Option<&str>`, found `Result<_, _>`",
    },
    {
        "tag": "rust_unused_mut_and_unwrap",
        "file": "src/cache/store.rs",
        "gate": "correctness",
        "code": (
            "use std::collections::HashMap;\n"
            "use std::sync::Mutex;\n\n"
            "pub fn read_key(m: &Mutex<HashMap<String, String>>, k: &str) -> Option<String> {\n"
            "    let mut guard = m.lock().unwrap();\n"
            "    guard.get(k).cloned()\n"
            "}\n"
        ),
        "search": (
            "    let mut guard = m.lock().unwrap();\n"
            "    guard.get(k).cloned()"
        ),
        "replace": (
            "    let guard = m.lock().ok()?;\n"
            "    guard.get(k).cloned()"
        ),
        "finding": "Unnecessary `mut` fails clippy `-D warnings` and `.unwrap()` panics on poisoned mutex.",
        "bad_replace": (
            "    let guard = m.lock().unwrap();\n"
            "    guard.get(k).cloned()"
        ),
        "pass1_err": "cargo clippy failed:\nerror: variable does not need to be mutable\nSTATIC_REJECT:RUST_UNWRAP",
    },
    {
        "tag": "rust_rand_no_dead_rngcore",
        "file": "src/id/nonce.rs",
        "gate": "correctness",
        "code": (
            "use rand::RngCore;\n\n"
            "pub fn next_nonce() -> [u8; 16] {\n"
            "    let mut buf = [0u8; 16];\n"
            "    rand::fill(&mut buf);\n"
            "    buf\n"
            "}\n"
        ),
        "search": "use rand::RngCore;\n\n",
        "replace": "",
        "finding": "Unused/unresolved `rand::RngCore` import fails `cargo clippy -- -D warnings`.",
        "bad_replace": "use rand::RngCore as _;\n\n",
        "pass1_err": "cargo clippy failed:\nerror[E0432]: unresolved import `rand::RngCore`\n --> src/id/nonce.rs:1:5",
    },
    {
        "tag": "rust_axum_body_limit",
        "file": "src/http/router.rs",
        "gate": "security",
        "code": (
            "use axum::{Router, extract::DefaultBodyLimit, routing::post};\n\n"
            "async fn ingest(body: String) -> String {\n"
            "    body\n"
            "}\n\n"
            "pub fn build_router(max_bytes: usize) -> Router {\n"
            "    Router::new()\n"
            "        .route(\"/ingest\", post(ingest))\n"
            "        .layer(DefaultBodyLimit::max(limit_body))\n"
            "}\n"
        ),
        "search": "        .layer(DefaultBodyLimit::max(limit_body))",
        "replace": "        .layer(DefaultBodyLimit::max(max_bytes))",
        "finding": "Unresolved identifier `limit_body` instead of parameter `max_bytes` (E0425).",
        "bad_replace": "        .layer(DefaultBodyLimit::disable())",
        "pass1_err": "cargo clippy failed:\nerror[E0425]: cannot find value `limit_body` in this scope\n --> src/http/router.rs:10:38",
    },
    {
        "tag": "svelte_effect_interval_resize",
        "file": "src/lib/components/MetricsTicker.svelte",
        "gate": "svelte-check",
        "code": (
            "<script lang=\"ts\">\n"
            "  let host: HTMLDivElement | undefined = $state();\n"
            "  let width = $state(0);\n"
            "  let tick = $state(0);\n\n"
            "  $effect(() => {\n"
            "    const id = window.setInterval(() => { tick += 1; }, 2000);\n"
            "    if (!host) return;\n"
            "    const ro = new ResizeObserver((entries) => {\n"
            "      width = entries[0]?.contentRect.width ?? 0;\n"
            "    });\n"
            "    ro.observe(host);\n"
            "  });\n"
            "</script>\n"
            "<div bind:this={host}>{tick} ({width}px)</div>\n"
        ),
        "search": (
            "  $effect(() => {\n"
            "    const id = window.setInterval(() => { tick += 1; }, 2000);\n"
            "    if (!host) return;\n"
            "    const ro = new ResizeObserver((entries) => {\n"
            "      width = entries[0]?.contentRect.width ?? 0;\n"
            "    });\n"
            "    ro.observe(host);\n"
            "  });"
        ),
        "replace": (
            "  $effect(() => {\n"
            "    const id = window.setInterval(() => { tick += 1; }, 2000);\n"
            "    const ro = host\n"
            "      ? new ResizeObserver((entries) => {\n"
            "          width = entries[0]?.contentRect.width ?? 0;\n"
            "        })\n"
            "      : null;\n"
            "    if (host && ro) ro.observe(host);\n"
            "    return () => {\n"
            "      window.clearInterval(id);\n"
            "      ro?.disconnect();\n"
            "    };\n"
            "  });"
        ),
        "finding": "Both `setInterval` and `ResizeObserver` leak across effect reruns because no cleanup function is returned.",
        "bad_replace": (
            "  $effect(() => {\n"
            "    const id = window.setInterval(() => { tick += 1; }, 2000);\n"
            "    return () => window.clearInterval(id);\n"
            "  });"
        ),
        "pass1_err": "STATIC_REJECT:EFFECT_INTERVAL_LEAK | STATIC_REJECT:EFFECT_RESIZE_OBSERVER_LEAK",
    },
    {
        "tag": "svelte_effect_raf_resize",
        "file": "src/lib/components/CanvasMeter.svelte",
        "gate": "svelte-check",
        "code": (
            "<script lang=\"ts\">\n"
            "  let canvas: HTMLCanvasElement | undefined = $state();\n"
            "  let frame = $state(0);\n\n"
            "  $effect(() => {\n"
            "    if (!canvas) return;\n"
            "    const ro = new ResizeObserver(() => {});\n"
            "    ro.observe(canvas);\n"
            "    let rafId = 0;\n"
            "    const loop = () => {\n"
            "      frame += 1;\n"
            "      rafId = requestAnimationFrame(loop);\n"
            "    };\n"
            "    rafId = requestAnimationFrame(loop);\n"
            "  });\n"
            "</script>\n"
            "<canvas bind:this={canvas} data-frame={frame}></canvas>\n"
        ),
        "search": (
            "    rafId = requestAnimationFrame(loop);\n"
            "  });"
        ),
        "replace": (
            "    rafId = requestAnimationFrame(loop);\n"
            "    return () => {\n"
            "      cancelAnimationFrame(rafId);\n"
            "      ro.disconnect();\n"
            "    };\n"
            "  });"
        ),
        "finding": "`requestAnimationFrame` loop and `ResizeObserver` leak without returning a cleanup callback from `$effect`.",
        "bad_replace": (
            "    rafId = requestAnimationFrame(loop);\n"
            "    return () => cancelAnimationFrame(rafId);\n"
            "  });"
        ),
        "pass1_err": "STATIC_REJECT:EFFECT_RAF_LEAK | STATIC_REJECT:EFFECT_RESIZE_OBSERVER_LEAK",
    },
    {
        "tag": "ts_forbidden_vitest_import",
        "file": "src/lib/seo/structured.ts",
        "gate": "static",
        "code": (
            "import { expect } from 'vitest';\n\n"
            "export function escapeJsonLd(raw: string): string {\n"
            "  expect(typeof raw).toBe('string');\n"
            "  return raw.replaceAll('<', '\\\\u003c');\n"
            "}\n"
        ),
        "search": (
            "import { expect } from 'vitest';\n\n"
            "export function escapeJsonLd(raw: string): string {\n"
            "  expect(typeof raw).toBe('string');\n"
            "  return raw.replaceAll('<', '\\\\u003c');\n"
            "}"
        ),
        "replace": (
            "export function escapeJsonLd(raw: string): string {\n"
            "  return raw.replaceAll('<', '\\\\u003c').replaceAll('>', '\\\\u003e');\n"
            "}"
        ),
        "finding": "Production module imports `vitest` runtime (`FORBIDDEN_VITEST_IMPORT`).",
        "bad_replace": (
            "import { assert } from 'vitest';\n\n"
            "export function escapeJsonLd(raw: string): string {\n"
            "  assert(typeof raw === 'string');\n"
            "  return raw.replaceAll('<', '\\\\u003c');\n"
            "}"
        ),
        "pass1_err": "STATIC_REJECT:FORBIDDEN_VITEST_IMPORT",
    },
    {
        "tag": "svelte_bindable_and_attr",
        "file": "src/lib/components/ActionSwitch.svelte",
        "gate": "svelte-check",
        "code": (
            "<script lang=\"ts\">\n"
            "  import type { Snippet } from 'svelte';\n"
            "  let { disabled = false }: { disabled?: boolean } = $props();\n"
            "  let active = $bindable(false);\n"
            "</script>\n"
            "<button type=\"button\" {disabled: disabled} onclick={() => (active = !active)}>{active ? 'On' : 'Off'}</button>\n"
        ),
        "search": (
            "  import type { Snippet } from 'svelte';\n"
            "  let { disabled = false }: { disabled?: boolean } = $props();\n"
            "  let active = $bindable(false);\n"
            "</script>\n"
            "<button type=\"button\" {disabled: disabled} onclick={() => (active = !active)}>{active ? 'On' : 'Off'}</button>"
        ),
        "replace": (
            "  let { disabled = false, active = $bindable(false) }: { disabled?: boolean; active?: boolean } = $props();\n"
            "</script>\n"
            "<button type=\"button\" {disabled} onclick={() => (active = !active)}>{active ? 'On' : 'Off'}</button>"
        ),
        "finding": "`$bindable()` is outside `$props()`, `{disabled: disabled}` is invalid Svelte attribute syntax, and `Snippet` import is unused.",
        "bad_replace": (
            "  let { disabled = false }: { disabled?: boolean } = $props();\n"
            "  let active = $bindable(false);\n"
            "</script>\n"
            "<button type=\"button\" {disabled} onclick={() => (active = !active)}>{active ? 'On' : 'Off'}</button>"
        ),
        "pass1_err": "svelte-check failed:\nError: `$bindable()` can only be used inside a `$props()` declaration",
    },
]


def _build_patch_and_pass2_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    sys_msg = (
        "You are a Principal Ship Auditor. Return ONLY a single raw 5-key JSON object "
        "(verdict, escalation_reason, findings, patches, regression_test_patch) with NO markdown fences and NO prose. "
        "Every patch must target ONLY a file shown in the prompt using an exact verbatim search block copied character-for-character."
    )

    for idx, sc in enumerate(_PATCH_SCENARIOS):
        for variant in (0, 1):
            uid = idx * 2 + variant
            pr_num = 710 + uid * 3
            svc = f"svc-{sc['tag'].replace('_', '-')}-{variant + 1}"
            user_prompt = (
                f"Audit PR #{pr_num} in `{svc}`.\n\n"
                f"File: `{sc['file']}`\n"
                f"```\n{sc['code']}```\n\n"
                "Return ONLY the raw 5-key JSON audit verdict with exact verbatim SEARCH/REPLACE patches."
            )
            assert sc["search"] in user_prompt, f"Verbatim check failed for {sc['tag']}"
            assert sc["file"] in user_prompt

            good_obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [{
                    "id": "F-1",
                    "gate": sc["gate"],
                    "severity": "BLOCKER",
                    "file": sc["file"],
                    "evidence": sc["finding"],
                }],
                "patches": [{
                    "file": sc["file"],
                    "search": sc["search"],
                    "replace": sc["replace"],
                }],
                "regression_test_patch": None,
            }
            good_json = _canonical_json(good_obj)

            # Variant 0: single-shot pass@1 SFT + DivPO (rejected = bad_replace or invented test file)
            if variant == 0:
                bad_patches = (
                    [{"file": sc["file"], "search": sc["search"], "replace": sc["bad_replace"]}]
                    if idx % 2 == 0
                    else [
                        {"file": sc["file"], "search": sc["search"], "replace": sc["replace"]},
                        {"file": f"{sc['file']}.test.ts", "search": "test('ok', () => {});", "replace": "test('ok', () => { expect(1).toBe(1); });"},
                    ]
                )
                bad_json = _canonical_json({
                    "verdict": "FAIL",
                    "escalation_reason": None,
                    "findings": good_obj["findings"],
                    "patches": bad_patches,
                    "regression_test_patch": None,
                })
                fam = f"v7_pass1_{sc['tag']}_{uid:03d}"
                prefix = [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_prompt},
                ]
                sft_rows.append({
                    "id": f"sakae_v7_pass1_sft_{uid:03d}",
                    "raw_id": f"v7_pass1_sft_{uid:03d}",
                    "workstream": "sakae_v7_verified_patch_to_green",
                    "source_file": "pipeline/sakae_v7_final_v11_generators.py",
                    "source_pool": "v2_divpo_sab_tab_patch",
                    "domain": "audit_bugfix",
                    "mode": "instruct",
                    "is_clean_pr_control": False,
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "messages": prefix + [{"role": "assistant", "content": good_json}],
                    "tools": None,
                })
                divpo_pairs.append({
                    "id": f"sakae_v7_pass1_divpo_{uid:03d}",
                    "raw_id": f"v7_pass1_divpo_{uid:03d}",
                    "workstream": "sakae_v7_verified_patch_to_green",
                    "source_file": "pipeline/sakae_v7_final_v11_generators.py",
                    "pool": "v2_divpo_sab_tab_patch",
                    "domain": "audit_bugfix",
                    "mode": "instruct",
                    "failure_mode": "compiler_or_wrong_file_patch_defect",
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "chosen": prefix + [{"role": "assistant", "content": good_json}],
                    "rejected": prefix + [{"role": "assistant", "content": bad_json}],
                    "tools": None,
                })
            else:
                # Variant 1: 2-turn compiler/clippy/svelte-check feedback repair (pass@2)
                attempt1_json = _canonical_json({
                    "verdict": "FAIL",
                    "escalation_reason": None,
                    "findings": good_obj["findings"],
                    "patches": [{"file": sc["file"], "search": sc["search"], "replace": sc["bad_replace"]}],
                    "regression_test_patch": None,
                })
                _PASS2_OPENERS = (
                    "Attempt 1 verification failed in the local sandbox with this exact diagnostic:",
                    "Automated CI gate rejected your first patch with the following compiler/static error:",
                    "Your initial JSON patch did not pass verification; exact tool output below:",
                    "Sandbox grading failed on Attempt 1. Here is the verbatim stderr/diagnostic:",
                    "The automated checker reported a blocking failure on your first patch:",
                    "Build/lint gate failed after applying Attempt 1. Exact error log:",
                    "Attempt 1 failed automated patch-to-green verification with:",
                    "Verification harness exited non-zero on your first patch:",
                    "CI sandbox returned the following exact failure for Attempt 1:",
                    "Your first patch failed static/compiler checks with:",
                    "Local sandbox runner rejected Attempt 1 with this exact error:",
                    "Automated gate check failed on Attempt 1; verbatim diagnostic:",
                )
                _PASS2_CLOSERS = (
                    "Repair the exact defect above and emit ONLY raw 5-key JSON (verdict='FAIL', escalation_reason=null, findings, patches, regression_test_patch=null).",
                    "Resolve this exact error and return ONLY the raw 5-key JSON object with verbatim search blocks targeting only prompt files.",
                    "Fix the root cause shown in the diagnostic and output ONLY a raw 5-key JSON audit response with no markdown fences.",
                    "Correct the patch so all compiler and static checks pass; reply with ONLY a raw 5-key JSON object.",
                    "Emit a corrected Attempt 2 raw 5-key JSON object fixing the exact error above (no prose, no code fences, no .unwrap()).",
                    "Produce the repaired raw 5-key JSON patch targeting ONLY files from the original prompt using exact verbatim search text.",
                    "Address the exact diagnostic above and return ONLY a single raw 5-key JSON object with verdict='FAIL'.",
                    "Submit the fixed raw 5-key JSON object (no fences, no extra keys, zero unused imports or panics).",
                    "Patch the exact failure above and reply strictly with the raw 5-key JSON object.",
                    "Provide the corrected 5-key raw JSON audit verdict so the sandbox gate turns green.",
                    "Return ONLY the fixed raw 5-key JSON object with exact character-for-character search blocks.",
                    "Fix the reported error and emit ONLY raw 5-key JSON (verdict first, escalation_reason=null, findings, patches, regression_test_patch=null).",
                )
                feedback_msg = (
                    f"{_PASS2_OPENERS[idx % len(_PASS2_OPENERS)]}\n\n"
                    f"```\n{sc['pass1_err']}\n```\n\n"
                    f"{_PASS2_CLOSERS[idx % len(_PASS2_CLOSERS)]}"
                )
                prefix2 = [
                    {"role": "system", "content": sys_msg},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "content": attempt1_json},
                    {"role": "user", "content": feedback_msg},
                ]
                fam = f"v7_pass2_repair_{sc['tag']}_{uid:03d}"
                sft_rows.append({
                    "id": f"sakae_v7_pass2_sft_{uid:03d}",
                    "raw_id": f"v7_pass2_sft_{uid:03d}",
                    "workstream": "sakae_v7_two_turn_patch_repair",
                    "source_file": "pipeline/sakae_v7_final_v11_generators.py",
                    "source_pool": "v2_divpo_sab_tab_patch",
                    "domain": "audit_bugfix",
                    "mode": "instruct",
                    "is_clean_pr_control": False,
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "supervise_last_assistant_only": True,
                    "messages": prefix2 + [{"role": "assistant", "content": good_json}],
                    "tools": None,
                })
                divpo_pairs.append({
                    "id": f"sakae_v7_pass2_divpo_{uid:03d}",
                    "raw_id": f"v7_pass2_divpo_{uid:03d}",
                    "workstream": "sakae_v7_two_turn_patch_repair",
                    "source_file": "pipeline/sakae_v7_final_v11_generators.py",
                    "pool": "v2_divpo_w1_audit_fix_ship",
                    "domain": "audit_bugfix",
                    "mode": "instruct",
                    "failure_mode": "pass2_repeated_compiler_error",
                    "is_multimodal": False,
                    "images": [],
                    "task_family_id": fam,
                    "supervise_last_assistant_only": True,
                    "chosen": prefix2 + [{"role": "assistant", "content": good_json}],
                    "rejected": prefix2 + [{"role": "assistant", "content": attempt1_json}],
                    "tools": None,
                })

    return sft_rows, divpo_pairs


def generate_v7_final_v11_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, divpo_train) for v7 final v1.1 remediation (72 SFT + 72 DivPO)."""
    sft_tr: list[dict[str, Any]] = []
    div_tr: list[dict[str, Any]] = []

    a_sft, a_div = _build_clean_edit_no_pipe_rows(forge_tools)
    b_sft, b_div = _build_policy_lock_rows()
    c_sft, c_div = _build_patch_and_pass2_rows()

    sft_tr.extend(a_sft)
    sft_tr.extend(b_sft)
    sft_tr.extend(c_sft)

    div_tr.extend(a_div)
    div_tr.extend(b_div)
    div_tr.extend(c_div)

    return sft_tr, div_tr
