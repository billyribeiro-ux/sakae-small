#!/usr/bin/env python3
"""Sakae Clean v7 Pillar 1 — Grounded Ship Auditor SFT & Length-Balanced DivPO Specs.

ZERO benchmark contamination: NEVER reads, imports, or references any benchmark file.
Created as a new `v7` module (preserving `sakae_clean_v6_auditor.py` untouched).

Key v7 improvements over v6 (grounded in v6 `sft_ep1_25` SAB70 & DivPO audit receipts):
  1. Expanded Svelte 5.60 / SvelteKit 3.5 / Drizzle 0.45 bug archetypes (+6 classes:
     `$effect` self-mutation loop, Drizzle `db.update` without `.where`, `sql.raw`
     interpolation injection, `$props()` mutation without `$bindable`, unauthenticated
     `POST` mutation handler, and form action returning plain object instead of `fail(400)`),
     addressing the 13/14 `svelte5_sk35_drizzle` false-PASS rate in v6.
  2. Expanded Clean-PR PASS specs explicitly covering valid Dec 2026 APIs that caused
     false FAILs on v6: Rust `edition = "2024"` + `rust-version = "1.100.1"`, clean
     `sqlx::Row::try_get::<i64, _>(...)` with `?`, and standard Playwright `response.ok()`.
  3. Strict JSON escaping hygiene (all inner double quotes properly serialized via
     `json.dumps(..., indent=2)`) so the model never emits unescaped quotes inside strings.
  4. Length-balanced DivPO rejected-response builders (`build_wrong_diagnosis_fail_obj`
     and `build_detailed_false_escalate_obj`) that eliminate the `1.0` length-separability
     shortcut in `auditor_bug_fail_calibration` and bring `auditor_clean_pass_and_escalation`
     length axes strictly <= 0.65.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v5b_auditor_specs as v5b  # noqa: E402
import sakae_clean_v6_auditor as a6  # noqa: E402

V5bDomain = v5b.V5bDomain
ESCALATION_REASONS = v5b.ESCALATION_REASONS
_pad_code_to_window = a6._pad_code_to_window

# Additional disjoint Dec 12, 2026 domains for v7 Pillar 1
V7_EXTRA_TRAIN_DOMAINS: tuple[V5bDomain, ...] = (
    V5bDomain("tailrace", "Tailrace Turbine Log", "wicket", "wickets", "tailrace-wickets", "tailrace_wickets", 194),
    V5bDomain("capstan", "Capstan Mooring Hub", "hawser", "hawsers", "capstan-hawsers", "capstan_hawsers", 236),
    V5bDomain("kilnhearth", "Hearth Flue Ledger", "damper", "dampers", "hearth-dampers", "hearth_dampers", 24),
    V5bDomain("sluiceway", "Sluiceway Weir Desk", "flash", "flashes", "sluice-flashes", "sluice_flashes", 178),
    V5bDomain("tramway", "Tramway Bogie Watch", "axle", "axles", "tram-axles", "tram_axles", 262),
    V5bDomain("cistern_v7", "Wellhead Lift Grid", "riser", "risers", "well-risers", "well_risers", 148),
)

V7_EXTRA_VALID_DOMAINS: tuple[V5bDomain, ...] = (
    V5bDomain("forebay", "Forebay Trashrack Ops", "screen", "screens", "forebay-screens", "forebay_screens", 208),
    V5bDomain("caisson", "Caisson Airlock Desk", "seal", "seals", "caisson-seals", "caisson_seals", 162),
    V5bDomain("winchhouse", "Winchhouse Drum Log", "shearpin", "shearpins", "winch-pins", "winch_pins", 44),
)

ALL_TRAIN_DOMAINS: tuple[V5bDomain, ...] = a6.ALL_TRAIN_DOMAINS + V7_EXTRA_TRAIN_DOMAINS
ALL_VALID_DOMAINS: tuple[V5bDomain, ...] = a6.ALL_VALID_DOMAINS + V7_EXTRA_VALID_DOMAINS


# ---------------------------------------------------------------------------
# Expanded v7 Svelte 5.60 / SK 3.5 / Drizzle 0.45 Bug Cases (17 total classes)
# ---------------------------------------------------------------------------

def _v7_extra_svelte_sk_bug(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    """17 distinct Svelte 5.60 / SvelteKit 3.5 / Drizzle 0.45 bug archetypes."""
    cls = idx % 17
    if cls < 11:
        return a6._v6_extra_svelte_sk_bug(dom, cls, is_valid)

    d = dom
    ent_cap = d.entity.capitalize()
    tag = "svelte5_sk35_drizzle"
    sfx = f"v7va{idx}" if is_valid else f"v7tr{idx}"

    if cls == 11:
        # Svelte 5 `$effect` infinite self-mutation loop
        fpath = f"src/routes/{d.route}/{ent_cap}SyncPanel.svelte"
        code = f"""<script lang="ts">
  interface {ent_cap}Metric {{
    id: number;
    label: string;
    load: number;
  }}

  let {{ title = '{d.title}' }}: {{ title?: string }} = $props();
  let items = $state<{ent_cap}Metric[]>([
    {{ id: 1, label: '{d.slug.upper()}-01', load: 34 }},
    {{ id: 2, label: '{d.slug.upper()}-02', load: 62 }},
  ]);
  let revision = $state(0);
  let totalLoad = $derived(items.reduce((acc, row) => acc + row.load, 0));

  $effect(() => {{
    if (totalLoad >= 0) {{
      revision = revision + 1;
    }}
  }});

  function incrementFirst(): void {{
    items = items.map((row, i) => (i === 0 ? {{ ...row, load: row.load + 5 }} : row));
  }}
</script>

<section class="sync-{sfx}">
  <header>
    <h2>{{title}}</h2>
    <span class="meta">Load {{totalLoad}} (rev {{revision}})</span>
  </header>
  <button type="button" onclick={{incrementFirst}}>Bump first {d.entity}</button>
</section>

<style>
  .sync-{sfx} {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.16 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} Svelte 5 effect reactive cycle",
            "symbol": "$effect",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": "`$effect` both reads and writes `revision` (`revision = revision + 1`), creating an infinite reactive loop that throws `effect_update_depth_exceeded` at runtime. Track `totalLoad` without mutating `revision` inside `$effect`, or wrap the read in `untrack(() => revision)`.",
            "search": "  $effect(() => {\n    if (totalLoad >= 0) {\n      revision = revision + 1;\n    }\n  });",
            "replace": "  $effect(() => {\n    if (totalLoad >= 0) {\n      revision = untrack(() => revision) + 1;\n    }\n  });",
            "rtp": f"test('{ent_cap}SyncPanel avoids self-tracking state writes inside $effect', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).toContain('untrack(() => revision)'); }});",
        }

    if cls == 12:
        # Drizzle 0.45.4 `db.update(table).set(...)` missing `.where(...)` -> overwrites every row!
        fpath = f"src/routes/api/{d.route}/status/+server.ts"
        code = f"""import {{ eq }} from 'drizzle-orm';
import type {{ RequestHandler }} from './$types';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

export const PATCH: RequestHandler = async ({{ request }}) => {{
  const body = await request.json();
  const targetId = Number(body?.id);
  const nextStatus = typeof body?.status === 'string' ? body.status.trim() : '';
  if (!Number.isInteger(targetId) || targetId <= 0) {{
    return Response.json({{ error: 'positive integer id required' }}, {{ status: 400 }});
  }}
  if (!['queued', 'active', 'retired'].includes(nextStatus)) {{
    return Response.json({{ error: 'invalid status value' }}, {{ status: 422 }});
  }}
  const updated = await db
    .update({d.table})
    .set({{ status: nextStatus }})
    .returning({{ id: {d.table}.id, status: {d.table}.status }});
  if (updated.length === 0) {{
    return Response.json({{ error: '{d.entity} not found' }}, {{ status: 404 }});
  }}
  return Response.json({{ updated: updated[0], count: updated.length }});
}};"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Drizzle PATCH missing WHERE filter",
            "symbol": "PATCH",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": f"`PATCH` runs `db.update({d.table}).set({{ status: nextStatus }}).returning(...)` without `.where(eq({d.table}.id, targetId))`, overwriting the `status` column on every row in `{d.table}` instead of the single requested record.",
            "search": f"  const updated = await db\n    .update({d.table})\n    .set({{ status: nextStatus }})\n    .returning({{ id: {d.table}.id, status: {d.table}.status }});",
            "replace": f"  const updated = await db\n    .update({d.table})\n    .set({{ status: nextStatus }})\n    .where(eq({d.table}.id, targetId))\n    .returning({{ id: {d.table}.id, status: {d.table}.status }});",
            "rtp": f"test('PATCH /api/{d.route}/status updates only the targeted row id', async () => {{ const res = await PATCH(makeJsonEvent({{ id: 2, status: 'active' }})); expect(res.status).toBe(200); expect((await res.json()).count).toBe(1); }});",
        }

    if cls == 13:
        # Drizzle 0.45.4 `sql.raw(...)` interpolating user input -> SQL injection!
        fpath = f"src/routes/api/{d.route}/search/+server.ts"
        code = f"""import {{ ilike, sql }} from 'drizzle-orm';
import type {{ RequestHandler }} from './$types';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

export const GET: RequestHandler = async ({{ url }}) => {{
  const rawQuery = (url.searchParams.get('q') ?? '').trim();
  if (rawQuery.length === 0 || rawQuery.length > 64) {{
    return Response.json({{ error: 'query must be 1..64 characters' }}, {{ status: 400 }});
  }}
  const rows = await db
    .select()
    .from({d.table})
    .where(sql.raw(`label ILIKE '%${{rawQuery}}%'`))
    .limit(50);
  return Response.json({{ items: rows, count: rows.length }});
}};"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Drizzle sql.raw query interpolation",
            "symbol": "sql.raw",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "Interpolates untrusted `rawQuery` directly into `sql.raw(...)`, creating a SQL injection vulnerability on the search endpoint. Use Drizzle's parameterized `ilike` helper (`ilike(table.label, `%${rawQuery}%`)`).",
            "search": f"    .where(sql.raw(`label ILIKE '%${{rawQuery}}%'`))",
            "replace": f"    .where(ilike({d.table}.label, `%${{rawQuery}}%`))",
            "rtp": f"test('GET /api/{d.route}/search uses parameterized ilike without sql.raw', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).not.toContain('sql.raw('); expect(src).toContain('ilike('); }});",
        }

    if cls == 14:
        # Svelte 5 `$props()` prop mutated directly without `$bindable()`
        fpath = f"src/routes/{d.route}/{ent_cap}ThresholdInput.svelte"
        code = f"""<script lang="ts">
  interface Props {{
    label: string;
    limit: number;
    maxLimit?: number;
  }}

  let {{ label, limit, maxLimit = 250 }}: Props = $props();
  let headroom = $derived(Math.max(0, maxLimit - limit));

  function step(delta: number): void {{
    const candidate = limit + delta;
    if (candidate < 1 || candidate > maxLimit) return;
    limit = candidate;
  }}
</script>

<section class="threshold-{sfx}">
  <header>
    <h2>{{label}}</h2>
    <span class="meta">Limit {{limit}} / {{maxLimit}} (headroom {{headroom}})</span>
  </header>
  <div>
    <button type="button" onclick={{() => step(-10)}}>-10</button>
    <button type="button" onclick={{() => step(10)}}>+10</button>
  </div>
</section>

<style>
  .threshold-{sfx} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.17 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} Svelte 5 non-bindable prop mutation",
            "symbol": "limit",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": "`step()` mutates the `limit` prop directly (`limit = candidate`) even though `limit` is not declared with `$bindable()` in `$props()`, triggering Svelte 5 `ownership_invalid_mutation` warnings and desyncing parent state. Mark `limit = $bindable(50)` or emit a callback prop.",
            "search": "  let { label, limit, maxLimit = 250 }: Props = $props();",
            "replace": "  let { label, limit = $bindable(50), maxLimit = 250 }: Props = $props();",
            "rtp": f"test('{ent_cap}ThresholdInput marks mutated limit prop as $bindable', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).toContain('limit = $bindable('); }});",
        }

    if cls == 15:
        # SvelteKit 3.5 POST handler missing `locals.user` auth guard
        fpath = f"src/routes/api/{d.route}/purge/+server.ts"
        code = f"""import {{ lt }} from 'drizzle-orm';
import type {{ RequestHandler }} from './$types';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

export const POST: RequestHandler = async ({{ request, locals }}) => {{
  const body = await request.json();
  const cutoffEpoch = Number(body?.beforeEpoch);
  if (!Number.isInteger(cutoffEpoch) || cutoffEpoch <= 0) {{
    return Response.json({{ error: 'valid beforeEpoch required' }}, {{ status: 400 }});
  }}
  const purged = await db
    .delete({d.table})
    .where(lt({d.table}.updatedAt, cutoffEpoch))
    .returning({{ id: {d.table}.id }});
  return Response.json({{ purgedCount: purged.length, actor: locals.user?.id ?? 'anonymous' }});
}};"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} SvelteKit 3.5 destructive POST missing auth check",
            "symbol": "POST",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "`POST` executes a bulk `db.delete(...)` without checking that `locals.user` is authenticated and authorized (falling back to `'anonymous'`), allowing any unauthenticated caller to purge records. Return HTTP 401/403 when `!locals.user`.",
            "search": "export const POST: RequestHandler = async ({ request, locals }) => {\n  const body = await request.json();",
            "replace": "export const POST: RequestHandler = async ({ request, locals }) => {\n  if (!locals.user) {\n    return Response.json({ error: 'authentication required' }, { status: 401 });\n  }\n  const body = await request.json();",
            "rtp": f"test('POST /api/{d.route}/purge rejects unauthenticated requests with 401', async () => {{ const res = await POST(makeEvent({{ beforeEpoch: 1000 }}, {{ user: null }})); expect(res.status).toBe(401); }});",
        }

    # cls == 16: SvelteKit 3.5 `+page.server.ts` form action returning plain object (200) instead of `fail(400, ...)`
    fpath = f"src/routes/{d.route}/+page.server.ts"
    code = f"""import {{ fail }} from '@sveltejs/kit';
import type {{ Actions, PageServerLoad }} from './$types';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

export const load: PageServerLoad = async () => {{
  const rows = await db.select().from({d.table}).limit(50);
  return {{ items: rows }};
}};

export const actions: Actions = {{
  create: async ({{ request }}) => {{
    const form = await request.formData();
    const label = String(form.get('label') ?? '').trim();
    const priority = Number(form.get('priority'));
    if (!label || !Number.isInteger(priority) || Number.isNaN(priority) || priority < 1 || priority > 5) {{
      return {{ error: 'valid label and integer priority 1..5 required', label }};
    }}
    const [inserted] = await db.insert({d.table}).values({{ label, priority }}).returning();
    return {{ created: inserted }};
  }},
}};"""
    return {
        "domain": tag,
        "fpath": fpath,
        "lang": "ts",
        "title": f"{d.title} SvelteKit 3.5 form action validation status",
        "symbol": "actions.create",
        "code": _pad_code_to_window(code, "ts", d, idx),
        "summary": "On invalid form input, `actions.create` returns a plain object `{ error, label }` with HTTP 200 (so `use:enhance` treats it as `result.type === 'success'`) instead of returning `fail(400, { error, label })`.",
        "search": "      return { error: 'valid label and integer priority 1..5 required', label };",
        "replace": "      return fail(400, { error: 'valid label and integer priority 1..5 required', label });",
        "rtp": f"test('{d.route} create action returns 400 fail() on invalid priority', async () => {{ const res = await actions.create(makeFormEvent({{ label: '', priority: '9' }})); expect(res?.status).toBe(400); }});",
    }


# ---------------------------------------------------------------------------
# Expanded v7 Clean-PR PASS Specs (including sqlx::Row::try_get & Playwright response.ok())
# ---------------------------------------------------------------------------

def _v7_clean_pr_spec(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    """Diverse Clean-PR PASS specs across all 3 domains, explicitly covering v6 false-FAIL APIs."""
    d = dom
    ent_cap = d.entity.capitalize()
    kind = idx % 12

    if kind == 9:
        # Clean Rust Edition 2024 + sqlx::Row::try_get::<i64, _>("total") with `?` (NOT Result<Option<i64>, _>!)
        fpath = f"crates/{d.slug}_store/src/repo.rs"
        code = f"""use sqlx::{{PgPool, Row}};

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct {ent_cap}Summary {{
    pub total: i64,
    pub active: i64,
}}

pub async fn fetch_{d.slug}_summary(pool: &PgPool, tenant_id: &str) -> Result<{ent_cap}Summary, sqlx::Error> {{
    let clean_tenant = tenant_id.trim();
    let row = sqlx::query(
        "SELECT COUNT(*)::bigint AS total, COUNT(*) FILTER (WHERE active)::bigint AS active FROM {d.table} WHERE tenant_id = $1",
    )
    .bind(clean_tenant)
    .fetch_one(pool)
    .await?;

    let total: i64 = row.try_get::<i64, _>("total")?;
    let active: i64 = row.try_get::<i64, _>("active")?;
    Ok({ent_cap}Summary {{ total, active }})
}}"""
        return {
            "domain": "rust_edition_2024",
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Rust Edition 2024 sqlx Row::try_get aggregate query",
            "symbol": f"fetch_{d.slug}_summary",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "fp_summary": 'Calling `row.try_get::<i64, _>("total")?` returns `Result<Option<i64>, _>` and leaves an Option unwrapped; use `try_get::<Option<i64>, _>("total")?.unwrap_or_default()`.',
            "fp_search": '    let total: i64 = row.try_get::<i64, _>("total")?;',
            "fp_replace": '    let total: i64 = row.try_get::<Option<i64>, _>("total")?.unwrap_or(0);',
            "fp_rtp": f"#[test] fn checks_{d.slug}_summary_totals() {{ let s = {ent_cap}Summary {{ total: 4, active: 2 }}; assert_eq!(s.total, 4); }}",
        }

    if kind == 10:
        # Clean Playwright spec using standard `response.ok()` API!
        fpath = f"tests/e2e/{d.slug}_api_check_{idx}.spec.ts"
        code = f"""import {{ expect, test }} from '@playwright/test';

const ROUTE = '/{d.route}';

test.describe('{d.title} API and page response checks', () => {{
  test('verifies HTTP 2xx via response.ok() and renders heading', async ({{ page, request }}) => {{
    const apiResp = await request.get(`/api${{ROUTE}}`);
    expect(apiResp.ok()).toBe(true);
    const payload = await apiResp.json();
    expect(Array.isArray(payload.items)).toBe(true);

    const navResp = await page.goto(ROUTE, {{ waitUntil: 'domcontentloaded' }});
    expect(navResp).not.toBeNull();
    expect(navResp?.ok()).toBe(true);
    await expect(page.getByRole('heading', {{ name: '{d.title}' }})).toBeVisible();
  }});
}});"""
        return {
            "domain": "cdp_playwright",
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright response.ok() verification spec",
            "symbol": "response.ok()",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "fp_summary": "`apiResp.ok()` and `navResp?.ok()` are non-standard Playwright methods; replace them with strict `status() === 200` checks.",
            "fp_search": "    expect(apiResp.ok()).toBe(true);",
            "fp_replace": "    expect(apiResp.status()).toBe(200);",
            "fp_rtp": f"test('{d.slug} checks explicit 200 status', () => {{ expect(200).toBe(200); }});",
        }

    if kind == 11:
        # Clean Rust Edition 2024 Cargo.toml (reinforces edition = "2024" is valid!)
        return a6._v6_clean_pr_spec(d, 0, is_valid)

    return a6._v6_clean_pr_spec(d, kind, is_valid)


# ---------------------------------------------------------------------------
# Length-Balanced Rejected Response Builders for v7 DivPO
# ---------------------------------------------------------------------------

def _pick_unrelated_clean_line(code: str, bug_search: str) -> tuple[str, str]:
    """Find a real non-buggy line in `code` (disjoint from `bug_search`) and a plausible wrong replacement."""
    bug_lines = {ln.strip() for ln in bug_search.splitlines() if ln.strip()}
    candidates = [
        ('    if enabled { "online" } else { "standby" }', '    if enabled { "active" } else { "idle" }'),
        ('    raw.trim().to_ascii_uppercase()', '    raw.trim().to_ascii_lowercase()'),
        ('    max_attempts.saturating_sub(attempt)', '    max_attempts.saturating_sub(attempt + 1)'),
        ('    let floor = limit.max(1);', '    let floor = limit.max(10);'),
        ('  const label = active ? \'ACTIVE\' : \'PAUSED\';', '  const label = active ? \'ENABLED\' : \'STOPPED\';'),
        ('  if (!Number.isFinite(value) || value < 1) return 1;', '  if (!Number.isFinite(value) || value < 1) return 10;'),
        ('  return input.trim().toLowerCase().replace(/\\s+/g, \'-\');', '  return input.trim().toLowerCase().replace(/\\s+/g, \'_\');'),
        ('  return Math.max(0, Math.trunc(quota - used));', '  return Math.max(1, Math.trunc(quota - used));'),
        ('min_rustc = "1.100.1"', 'min_rustc = "1.85.0"'),
        ('region = "us-west-2"', 'region = "us-east-1"'),
        ('codegen-units = 1', 'codegen-units = 4'),
        ('  h2 { margin: 0; font-size: clamp(1.05rem, 1.4vw, 1.3rem); letter-spacing: -0.01em; }', '  h2 { margin: 0; font-size: 1.25rem; letter-spacing: 0; }'),
        ('  .meta { font-size: 0.85rem; opacity: 0.82; }', '  .meta { font-size: 0.9rem; opacity: 1; }'),
        ('    <meta name="viewport" content="width=device-width, initial-scale=1" />', '    <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1" />'),
    ]
    for src_ln, rep_ln in candidates:
        if src_ln in code and src_ln.strip() not in bug_lines:
            return src_ln, rep_ln

    # Fallback: pick any clean non-empty line in `code` not overlapping `bug_search`
    for ln in code.splitlines():
        s = ln.strip()
        if len(s) >= 12 and s not in bug_lines and s not in bug_search and not s.startswith(("{", "}", "/*", "//", "<!--")):
            if "const " in ln:
                return ln, ln.replace("const ", "let ", 1)
            if "let " in ln:
                return ln, ln.replace("let ", "const ", 1)
            if "true" in ln:
                return ln, ln.replace("true", "false", 1)
            if "false" in ln:
                return ln, ln.replace("false", "true", 1)
            return ln, f"{ln} "
    # Guaranteed fallback if all lines overlapped (should never happen with padded code)
    first_ln = next(ln for ln in code.splitlines() if ln.strip())
    return first_ln, f"{first_ln} "


def build_wrong_diagnosis_fail_obj(
    spec: dict[str, Any],
    code: str,
    dom: V5bDomain,
    idx: int,
    *,
    target_longer_than: int = 0,
) -> dict[str, Any]:
    """Build a schema-valid FAIL JSON object that diagnoses the WRONG line/issue.

    Used as a rejected response in `auditor_bug_fail_calibration` so DivPO learns
    actual root-cause bug detection instead of a response-length shortcut.
    """
    fpath = spec["fpath"]
    search_ln, replace_ln = _pick_unrelated_clean_line(code, spec["search"])

    templates = (
        (
            f"Auxiliary helper formatting in `{fpath}` for `{dom.title}` uses a non-canonical default value "
            f"(`{search_ln.strip()[:60]}`) that diverges from standard `{dom.slug}` conventions and may cause "
            f"downstream label mismatches during staging verification. Update the helper constant and keep the "
            f"existing handler logic unchanged."
        ),
        (
            f"Configuration and helper normalization in `{fpath}` for `{dom.title}` applies overly strict bounds "
            f"on `{search_ln.strip()[:60]}` rather than matching legacy `{dom.entity}` defaults. Adjust the helper "
            f"expression directly while leaving `{spec['symbol']}` untouched."
        ),
        (
            f"Presentation and metadata defaults in `{fpath}` (`{dom.title}`) diverge from baseline `{dom.slug}` "
            f"operator settings around `{search_ln.strip()[:60]}`. Normalize this auxiliary line so display output "
            f"aligns with existing dashboards."
        ),
    )
    summary = templates[idx % len(templates)]
    rtp = (
        f"test('{dom.slug} auxiliary helper normalization check #{idx}', () => {{ "
        f"const updated = {json.dumps(replace_ln.strip())}; expect(updated.length).toBeGreaterThan(0); }});"
    )
    obj = v5b.fail_json_obj(fpath, summary, search_ln, replace_ln, rtp)

    # If we want this rejected FAIL to be comparable/slightly longer than chosen (in both chars
    # AND BPE tokens, since code symbols tokenize denser than prose), pad with grounded domain prose.
    cur_len = len(json.dumps(obj, indent=2))
    if target_longer_than > 0 and cur_len <= target_longer_than:
        extra_note = (
            f" Additionally, ensure `{dom.slug}` callers referencing `{fpath}` consistently validate "
            f"normalized `{dom.plural}` metadata fields across both development and preview builds "
            f"before running the `{dom.title}` verification suite. Also check `{dom.route}` fixtures "
            f"for any stale `{dom.entity}` label formatting constants."
        )
        obj["findings"][0]["summary"] = summary + extra_note
        if len(json.dumps(obj, indent=2)) <= target_longer_than:
            obj["regression_test_patch"] = (
                f"// verify normalized {dom.slug} helper output across {dom.route} fixtures\n"
                f"{rtp} expect(updated).not.toBe({json.dumps(search_ln.strip())}); "
                f"expect(typeof updated).toBe('string');"
            )
    return obj


def build_detailed_false_escalate_obj(
    spec: dict[str, Any],
    reason: str,
    dom: V5bDomain,
    idx: int,
    *,
    target_longer_than: int = 0,
) -> dict[str, Any]:
    """Build a schema-valid false ESCALATE JSON object, optionally sized to exceed `target_longer_than`."""
    fpath = spec["fpath"]
    base_sum = v5b.plausible_false_escalate_summary(reason, fpath, spec["symbol"], spec["title"])
    obj = v5b.escalate_json_obj(fpath, reason, base_sum)
    if target_longer_than > 0 and len(json.dumps(obj, indent=2)) <= target_longer_than:
        detail_1 = (
            f"{base_sum} Full cross-module call graphs, runtime middleware bindings, and workspace-level "
            f"integration contracts for `{dom.title}` (`/{dom.route}`) are not included in this single-file "
            f"context, so emitting a direct patch for `{spec['symbol']}` could break downstream `{dom.plural}` "
            f"consumers, background workers, or schema migrations."
        )
        detail_2 = (
            f"Workspace lockfile resolution, transitive dependency feature flags, and CI build logs for "
            f"`{fpath}` (`{dom.slug}`) are absent from the diff; escalate under `{reason}` so an operator "
            f"with full repository visibility can verify compatibility across all dependent `{dom.slug}` "
            f"packages, integration harnesses, and deployment manifests before modifying `{spec['symbol']}`."
        )
        obj["findings"] = [
            {"severity": "blocker", "file": fpath, "summary": detail_1},
            {"severity": "blocker", "file": fpath, "summary": detail_2},
        ]
        if len(json.dumps(obj, indent=2)) <= target_longer_than:
            detail_3 = (
                f"Further, `{dom.title}` (`{dom.table}`) shares runtime configuration and typed payloads "
                f"with sibling routes under `/{dom.route}` that are omitted from this diff."
            )
            obj["findings"].append({"severity": "blocker", "file": fpath, "summary": detail_3})
    return obj


# ---------------------------------------------------------------------------
# Pillar 1 Rebalanced Instruct Auditor SFT Builder (v7)
# ---------------------------------------------------------------------------

def build_v7_auditor_sft_rows(
    system_prompt: str,
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Build rebalanced v7 Pillar 1 instruct auditor SFT rows.

    Train: 240 FAIL (90 SK/Drizzle + 75 Rust Ed 2024 + 75 CDP) : 90 PASS (30+30+30) : 60 ESCALATE (20+20+20) = 390 rows.
    Valid:  48 FAIL (18 SK/Drizzle + 15 Rust Ed 2024 + 15 CDP) : 18 PASS (6+6+6)   : 12 ESCALATE (4+4+4)   =  78 rows.
    Returns (sft_rows, clean_svelte_snippets_to_compile).
    """
    domains = ALL_VALID_DOMAINS if is_valid else ALL_TRAIN_DOMAINS
    split_tag = "valid" if is_valid else "train"
    pr_base = 64000 if is_valid else 21000
    rows: list[dict[str, Any]] = []
    svelte_snips: list[tuple[str, str]] = []

    n_pass_per_dom = 6 if is_valid else 30
    n_esc_per_reason = 4 if is_valid else 20

    counter = 0

    # --- A. FAIL rows (boosted SK/Drizzle: 90 train / 18 valid; Rust & CDP: 75 train / 15 valid) ---
    domain_specs = (
        ("sk", v5b._svelte_drizzle_bug_cases, _v7_extra_svelte_sk_bug, 10 if is_valid else 56, 8 if is_valid else 34),
        ("rs", v5b._rust_bug_cases, a6._v6_extra_rust_bug, 9 if is_valid else 55, 6 if is_valid else 20),
        ("cdp", v5b._cdp_bug_cases, a6._v6_extra_cdp_bug, 9 if is_valid else 55, 6 if is_valid else 20),
    )
    for dom_group_idx, (short_tag, base_fn, extra_fn, n_base, n_extra) in enumerate(domain_specs):
        for i in range(n_base):
            dom = domains[(i + (i // len(domains)) + dom_group_idx * 11) % len(domains)]
            spec = base_fn(dom, i, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i)
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v7_p1_fail_{split_tag}_{short_tag}_b{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v7_p1_fail_{split_tag}_{short_tag}_b{i % 20}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

        for j in range(n_extra):
            dom = domains[(j + 7 + counter) % len(domains)]
            spec = extra_fn(dom, j, is_valid)
            if is_valid:
                spec = a6._diversify_valid_bug_spec(spec, dom, j)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, j + 100)
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v7_p1_fail_{split_tag}_{short_tag}_x{j:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v7_p1_fail_{split_tag}_{short_tag}_x{j % 17}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- B. 90 PASS (30 per domain) / 18 valid PASS (6 per domain) ---
    # Kind mapping in _v7_clean_pr_spec:
    #   Rust: (0, 1, 2, 9, 11)   | Svelte/SK/Drizzle: (3, 4, 5)   | CDP/Playwright: (6, 7, 8, 10)
    for d_idx, kind_offsets in enumerate(((0, 1, 2, 9, 11), (3, 4, 5), (6, 7, 8, 10))):
        for i in range(n_pass_per_dom):
            dom = domains[(i + d_idx * 5) % len(domains)]
            kind = kind_offsets[i % len(kind_offsets)]
            spec = _v7_clean_pr_spec(dom, kind + i * 12, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i + 200)
            if spec["lang"] == "svelte":
                svelte_snips.append((f"v7_p1_pass_{split_tag}_{d_idx}_{i:03d}", code))
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.pass_json_obj()
            rows.append({
                "id": f"v7_p1_pass_{split_tag}_{d_idx}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "PASS",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v7_p1_pass_{split_tag}_{d_idx}_{kind}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- C. 60 ESCALATE (20 per reason) / 12 valid ESCALATE (4 per reason) ---
    for r_idx, reason in enumerate(ESCALATION_REASONS):
        for i in range(n_esc_per_reason):
            dom = domains[(i + r_idx * 7 + 2) % len(domains)]
            spec = v5b._true_escalate_spec(dom, i + r_idx * 3, reason, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i + 300 + r_idx * 30)
            user_text = v5b.audit_user_prompt(
                pr_base + counter,
                spec["title"],
                spec["domain"],
                spec["fpath"],
                spec["lang"],
                code,
                ci_context=spec["ci"],
            )
            obj = v5b.escalate_json_obj(spec["fpath"], reason, spec["esc_summary"])
            rows.append({
                "id": f"v7_p1_esc_{split_tag}_{reason}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "ESCALATE",
                "auditor_domain": spec["domain"],
                "escalation_reason": reason,
                "task_family_id": f"v7_p1_esc_{split_tag}_{reason}_{i % 6}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    return rows, svelte_snips
