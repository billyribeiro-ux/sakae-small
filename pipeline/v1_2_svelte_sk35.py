#!/usr/bin/env python3
"""Genuine, multi-architecture SvelteKit 3.5.3 + Svelte 5.61 zero-warning corpus generator (`v1.2`).

Addresses all Target-3 root causes found in `exports/sakae_small_v1_1/eval_sft/`:
  1. **88+ structurally distinct SvelteKit 3.5.3 full-CoT (`mode="think"`) rows** across 12 distinct
     server architectures (`query`/`command`/`form`/`prerender`/`getRequestEvent` from `$app/server`,
     Valibot + Drizzle transactions, cursor pagination, RBAC, `hooks.server.ts` with `sequence` +
     `$app/env`, `+server.ts`, `+page.server.ts`). Crucially, **>= 65% of remote-function prompts do
     NOT mention `$app/server`** so the model learns from first principles to import remote-function
     primitives from `$app/server`!
  2. **132+ structurally distinct Svelte 5.61 zero-warning full-CoT (`mode="think"`) rows** (~60%
     empty-system-prompt matching `holdout10`'s regime) mastering every v1.1 failure mode:
       - Native `<dialog>` modals (zero `role="dialog"`, zero clickable `<div>` warnings)
       - Prop-initialized local override state without `state_referenced_locally`
         (`let override = $state<T | null>(null); let active = $derived(override ?? initialProp);`)
       - Strictly valid Svelte 5 bindings (`disabled={...}`, `onkeydown={...}`, `bind:value`,
         `bind:checked`, `bind:this` — NEVER `bind:disabled` or `bind:keydown`)
       - Complete ARIA widget semantics (`role="combobox"` with `aria-expanded` + `aria-controls`,
         `role="listbox"` + `role="option"` with `aria-selected`, `role="tablist"`/`role="tab"`,
         `role="slider"` with `aria-valuenow/min/max`)
       - Animated `<canvas>` + `requestAnimationFrame` + `cancelAnimationFrame` cleanup +
         `matchMedia('(prefers-reduced-motion: reduce)')` with zero `js_parse_error` & zero unused CSS
       - Responsive navbars (`$app/state`), sortable tables, multi-step forms, settings drawers,
         telemetry grids (`#lib/types`), pricing comparators (`$derived.by`), and `{#snippet}`/`{@render}`.
"""
from __future__ import annotations

from typing import Any

SVELTE_SYS_PROMPTS: list[str | None] = [
    None,
    None,
    None,
    (
        "You are a Svelte 5.61 + SvelteKit 3.5.3 + TypeScript 7.1 engineer. Emit zero-warning Svelte 5 "
        "runes code (`$props`, `$state`, `$derived`, `$effect`), native accessible HTML, and scoped "
        "Vanilla OKLCH CSS (never Tailwind, never `{@const`, never legacy `$lib/` or `$app/stores`)."
    ),
    (
        "Write strict TypeScript SvelteKit 3.5.3 modules using `$app/server` for remote functions, "
        "`$app/env` for runtime flags, `$app/state` for reactive route state, and `#lib/` subpath imports."
    ),
]


def _msgs(sys_p: str | None, user: str, cot: str, content: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if sys_p:
        out.append({"role": "system", "content": sys_p})
    out.append({"role": "user", "content": user})
    out.append({"role": "assistant", "reasoning_content": cot.strip(), "content": content.strip()})
    return out


# ===========================================================================
# PART 1: SVELTEKIT 3.5.3 FULL-COT PACK (12 ARCHITECTURES -> 90 ROWS)
# >= 65% of remote-function prompts do NOT mention "$app/server"!
# ===========================================================================

def _build_sk35_pack() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    idx = 0

    # --- Arch 1: Unprompted `$app/server` query + command CRUD with Valibot + Drizzle (10 variants) ---
    crud_specs = [
        ("invoices", "invoice", "invoicesTable", "amountCents", "currency", "status"),
        ("projects", "project", "projectsTable", "budgetUsd", "region", "stage"),
        ("webhooks", "webhook", "webhooksTable", "timeoutMs", "targetUrl", "state"),
        ("releases", "release", "releasesTable", "rolloutPct", "versionTag", "channel"),
        ("clusters", "cluster", "clustersTable", "nodeCount", "datacenter", "health"),
        ("apikeys", "apiKey", "apiKeysTable", "rateLimit", "label", "scope"),
        ("incidents", "incident", "incidentsTable", "severity", "serviceName", "status"),
        ("datasets", "dataset", "datasetsTable", "rowCount", "storageUri", "tier"),
        ("campaigns", "campaign", "campaignsTable", "dailyCap", "audience", "phase"),
        ("contracts", "contract", "contractsTable", "termMonths", "customerOrg", "state"),
    ]
    for v_i, (plural, singular, tbl, num_col, str_col, st_col) in enumerate(crud_specs):
        # 80% do NOT mention $app/server at all!
        mention_hint = (v_i % 5 == 4)
        hint_clause = " importing `query` and `command` from `$app/server`" if mention_hint else ""
        prompt = (
            f"Build a SvelteKit 3.5 remote function module `src/routes/{plural}/data.remote.ts`{hint_clause} "
            f"for managing `{plural}`. Validate payloads with Valibot (`v.object`, `v.pipe`), run parameterized "
            f"Drizzle ORM queries via `#lib/server/db`, and expose `list{plural.title()}` and "
            f"`create{singular[0].upper() + singular[1:]}`."
        )
        cot = (
            f"Designing the SvelteKit 3.5.3 remote function module for `{plural}`.\n"
            f"- Remote functions in SvelteKit 3.5 are ALWAYS imported from `$app/server` (`query`, `command`, `form`, "
            f"`prerender`) — never from `@sveltejs/kit` or legacy endpoints.\n"
            f"- Pass a Valibot schema directly as the first argument to `query(Schema, async (input) => ...)` and "
            f"`command(Schema, async (input) => ...)` so SvelteKit validates client arguments at the boundary.\n"
            f"- Import the Drizzle instance and schema from `#lib/server/db` (Node subpath `#lib/`, never `$lib/`) "
            f"and parameterize filters via `eq`, `and`, and `desc` from `drizzle-orm`."
        )
        code = f"""import {{ query, command }} from '$app/server';
import * as v from 'valibot';
import {{ and, desc, eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const ListFilterSchema = v.object({{
  {st_col}: v.optional(v.pipe(v.string(), v.minLength(2), v.maxLength(32))),
  limit: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(100)), 25),
}});

const CreateRecordSchema = v.object({{
  {str_col}: v.pipe(v.string(), v.trim(), v.minLength(3), v.maxLength(120)),
  {num_col}: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(1_000_000)),
  {st_col}: v.pipe(v.string(), v.minLength(2), v.maxLength(32)),
}});

export const list{plural.title()} = query(ListFilterSchema, async (input) => {{
  const conditions = input.{st_col} ? [eq({tbl}.{st_col}, input.{st_col})] : [];
  return db
    .select()
    .from({tbl})
    .where(conditions.length ? and(...conditions) : undefined)
    .orderBy(desc({tbl}.createdAt))
    .limit(input.limit);
}});

export const create{singular[0].upper() + singular[1:]} = command(CreateRecordSchema, async (payload) => {{
  const [inserted] = await db
    .insert({tbl})
    .values({{
      {str_col}: payload.{str_col},
      {num_col}: payload.{num_col},
      {st_col}: payload.{st_col},
    }})
    .returning();
  return inserted;
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_crud_{idx:03d}_{plural}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 2: Unprompted `$app/server` `form` + `query` progressive-enhancement modules (8 variants) ---
    form_specs = [
        ("support_tickets", "ticketsTable", "subject", "priority", "low", "high"),
        ("feature_requests", "requestsTable", "title", "category", "ui", "api"),
        ("team_invites", "invitesTable", "inviteeEmail", "role", "member", "admin"),
        ("domain_records", "domainsTable", "hostname", "recordType", "cname", "txt"),
        ("alert_rules", "alertsTable", "ruleName", "channel", "slack", "pager"),
        ("expense_claims", "claimsTable", "memo", "department", "eng", "ops"),
        ("vendor_reviews", "vendorsTable", "vendorName", "riskTier", "tier1", "tier2"),
        ("ssh_keys", "sshKeysTable", "keyLabel", "keyKind", "ed25519", "ecdsa"),
    ]
    for v_i, (slug, tbl, f1, f2, opt1, opt2) in enumerate(form_specs):
        # 100% unprompted (no "$app/server" in prompt!)
        prompt = (
            f"Write a SvelteKit 3.5 progressive-enhancement remote form module `src/routes/{slug}/actions.remote.ts` "
            f"using Valibot validation and Drizzle ORM via `#lib/server/db`. Expose a `form` handler to submit "
            f"new `{slug}` entries (calling `invalid(...)` on business-rule rejections) and a `query` to read recent rows."
        )
        cot = (
            f"Creating a SvelteKit 3.5.3 remote `form` + `query` module for `{slug}`.\n"
            f"- Import `form`, `query`, and `getRequestEvent` directly from `$app/server`, and `error`/`invalid` "
            f"from `@sveltejs/kit`.\n"
            f"- Check `locals.user` via `getRequestEvent()` before writing to `{tbl}` so anonymous callers get `401`.\n"
            f"- Validate `{f1}` and `{f2}` enum choices (`'{opt1}' | '{opt2}'`) with Valibot and refresh `getRecent` "
            f"cleanly after persistence."
        )
        code = f"""import {{ form, getRequestEvent, query }} from '$app/server';
import {{ error, invalid }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ desc, eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const SubmitSchema = v.object({{
  {f1}: v.pipe(v.string(), v.trim(), v.minLength(4), v.maxLength(140)),
  {f2}: v.picklist(['{opt1}', '{opt2}']),
}});

export const getRecent = query(async () => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Authentication required');
  return db
    .select()
    .from({tbl})
    .where(eq({tbl}.orgId, locals.user.orgId))
    .orderBy(desc({tbl}.createdAt))
    .limit(30);
}});

export const submitEntry = form(SubmitSchema, async (data, issue) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Authentication required');
  if (data.{f1}.toLowerCase().includes('test-blocked')) {{
    invalid(issue.{f1}('Reserved placeholder phrase is not permitted'));
  }}
  const [created] = await db
    .insert({tbl})
    .values({{
      orgId: locals.user.orgId,
      authorId: locals.user.id,
      {f1}: data.{f1},
      {f2}: data.{f2},
    }})
    .returning();
  return {{ id: created.id }};
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_form_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 3: Transactional `$app/server` `command` (Drizzle db.transaction + RBAC) (8 variants) ---
    tx_specs = [
        ("ledger_transfer", "accountsTable", "transfersTable", "transferFunds", "amountCents"),
        ("seat_booking", "eventsTable", "bookingsTable", "reserveSeats", "seatCount"),
        ("inventory_alloc", "stockTable", "allocationsTable", "allocateStock", "units"),
        ("credit_redeem", "walletsTable", "redemptionsTable", "redeemCredits", "points"),
        ("quota_grant", "orgsTable", "quotaLogsTable", "grantQuota", "tokens"),
        ("escrow_release", "escrowsTable", "payoutsTable", "releaseEscrow", "payoutCents"),
        ("voucher_claim", "poolsTable", "claimsTable", "claimVoucher", "quantity"),
        ("license_assign", "plansTable", "seatsTable", "assignLicense", "seats"),
    ]
    for v_i, (slug, t_src, t_log, fn_name, qty_col) in enumerate(tx_specs):
        prompt = (
            f"Implement a transactional SvelteKit 3.5 server remote command `{fn_name}` in "
            f"`src/routes/{slug}/tx.remote.ts` that validates input with Valibot, verifies the signed-in "
            f"user via request context, and atomically updates `{t_src}` + inserts an audit record into "
            f"`{t_log}` inside `db.transaction(...)` via `#lib/server/db`."
        )
        cot = (
            f"Authoring an atomic Drizzle `db.transaction` remote command `{fn_name}` for SvelteKit 3.5.3.\n"
            f"- Import `command` and `getRequestEvent` from `$app/server` (no `$app/server` prompt hint needed — "
            f"it is the canonical SvelteKit 3.5 remote function entry point).\n"
            f"- Enforce strict authentication and positive integer bounds (`1..=100_000`) via Valibot before entering "
            f"the database transaction.\n"
            f"- Use Drizzle `sql` tagged expressions with parameterized values inside `db.transaction(async (tx) => ...)` "
            f"so concurrent updates cannot overspend."
        )
        code = f"""import {{ command, getRequestEvent }} from '$app/server';
import {{ error }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ and, eq, gte, sql }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {t_src}, {t_log} }} from '#lib/server/db/schema';

const TxInputSchema = v.object({{
  sourceId: v.pipe(v.string(), v.uuid()),
  targetId: v.pipe(v.string(), v.uuid()),
  {qty_col}: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(100_000)),
  reason: v.pipe(v.string(), v.trim(), v.minLength(3), v.maxLength(160)),
}});

export const {fn_name} = command(TxInputSchema, async (input) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Sign in required');
  if (input.sourceId === input.targetId) error(400, 'Source and target must differ');

  return db.transaction(async (tx) => {{
    const [updated] = await tx
      .update({t_src})
      .set({{ available: sql`${{{t_src}.available}} - ${{input.{qty_col}}}` }})
      .where(
        and(
          eq({t_src}.id, input.sourceId),
          eq({t_src}.orgId, locals.user.orgId),
          gte({t_src}.available, input.{qty_col})
        )
      )
      .returning({{ id: {t_src}.id, remaining: {t_src}.available }});

    if (!updated) {{
      error(409, 'Insufficient available balance or missing source record');
    }}

    const [audit] = await tx
      .insert({t_log})
      .values({{
        orgId: locals.user.orgId,
        actorId: locals.user.id,
        sourceId: input.sourceId,
        targetId: input.targetId,
        {qty_col}: input.{qty_col},
        reason: input.reason,
      }})
      .returning();

    return {{ remaining: updated.remaining, auditId: audit.id }};
  }});
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_tx_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 4: Cursor-paginated `$app/server` `query` + `prerender` catalog modules (8 variants) ---
    page_specs = [
        ("audit_logs", "auditLogsTable", "eventType"),
        ("deployments", "deploymentsTable", "environment"),
        ("build_runs", "buildRunsTable", "branch"),
        ("deliveries", "deliveriesTable", "status"),
        ("notifications", "notificationsTable", "channel"),
        ("sessions", "sessionsTable", "deviceKind"),
        ("billing_events", "billingEventsTable", "eventCode"),
        ("access_grants", "accessGrantsTable", "resource"),
    ]
    for v_i, (slug, tbl, filt_col) in enumerate(page_specs):
        prompt = (
            f"Create a SvelteKit 3.5 remote query module `src/routes/{slug}/feed.remote.ts` implementing "
            f"cursor-paginated listing of `{slug}` with Valibot bounds (`limit` 1..=50, optional cursor ID "
            f"and `{filt_col}` filter) plus a prerendered metadata summary using `#lib/server/db`."
        )
        cot = (
            f"Building cursor-based pagination and static metadata prerendering in SvelteKit 3.5.3.\n"
            f"- Import `query` and `prerender` from `$app/server`.\n"
            f"- Fetch `limit + 1` rows ordered descending by `id` using `lt({tbl}.id, cursor)` to compute "
            f"`nextCursor` cleanly without expensive `COUNT(*)` scans.\n"
            f"- Keep all imports modern (`#lib/server/db`, `valibot`, `drizzle-orm`)."
        )
        code = f"""import {{ prerender, query }} from '$app/server';
import * as v from 'valibot';
import {{ and, desc, eq, lt }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const CursorSchema = v.object({{
  cursor: v.optional(v.pipe(v.string(), v.minLength(4), v.maxLength(64))),
  {filt_col}: v.optional(v.pipe(v.string(), v.minLength(1), v.maxLength(40))),
  limit: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(50)), 20),
}});

export const getFeedPage = query(CursorSchema, async (params) => {{
  const clauses = [];
  if (params.cursor) clauses.push(lt({tbl}.id, params.cursor));
  if (params.{filt_col}) clauses.push(eq({tbl}.{filt_col}, params.{filt_col}));

  const rows = await db
    .select()
    .from({tbl})
    .where(clauses.length ? and(...clauses) : undefined)
    .orderBy(desc({tbl}.id))
    .limit(params.limit + 1);

  const hasMore = rows.length > params.limit;
  const items = hasMore ? rows.slice(0, params.limit) : rows;
  const nextCursor = hasMore ? items[items.length - 1]?.id ?? null : null;
  return {{ items, nextCursor }};
}});

export const getCatalogMeta = prerender(async () => {{
  return {{
    resource: '{slug}',
    maxPageSize: 50,
    filterColumn: '{filt_col}',
  }};
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_cursor_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 5: Bulk/batch `$app/server` `command` with `inArray` + RBAC check (8 variants) ---
    bulk_specs = [
        ("archive_docs", "documentsTable", "archived", "docs:write"),
        ("revoke_tokens", "tokensTable", "revoked", "tokens:admin"),
        ("mute_alerts", "alertsTable", "muted", "alerts:write"),
        ("approve_posts", "postsTable", "approved", "posts:publish"),
        ("lock_accounts", "accountsTable", "locked", "accounts:admin"),
        ("pause_jobs", "jobsTable", "paused", "jobs:ops"),
        ("flag_comments", "commentsTable", "flagged", "moderation:write"),
        ("close_issues", "issuesTable", "closed", "issues:write"),
    ]
    for v_i, (slug, tbl, flag_col, perm) in enumerate(bulk_specs):
        prompt = (
            f"Write a SvelteKit 3.5 bulk remote command `{slug}` (`src/routes/{slug}/bulk.remote.ts`) "
            f"validating an array of 1..=50 UUIDs with Valibot, verifying caller permission `{perm}`, "
            f"and updating matching tenant-scoped rows via Drizzle `inArray` from `#lib/server/db`."
        )
        cot = (
            f"Implementing a tenant-isolated bulk update remote command in SvelteKit 3.5.3.\n"
            f"- Import `command` and `getRequestEvent` from `$app/server`.\n"
            f"- Cap array length to `1..=50` via `v.pipe(v.array(v.pipe(v.string(), v.uuid())), v.minLength(1), v.maxLength(50))` "
            f"to prevent oversized `IN (...)` clauses.\n"
            f"- Require `locals.user.permissions.includes('{perm}')` (`403`) and scope the `WHERE` predicate by "
            f"`and(eq({tbl}.orgId, locals.user.orgId), inArray({tbl}.id, input.ids))` so cross-tenant IDs cannot be mutated."
        )
        code = f"""import {{ command, getRequestEvent }} from '$app/server';
import {{ error }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ and, eq, inArray }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const BulkSchema = v.object({{
  ids: v.pipe(
    v.array(v.pipe(v.string(), v.uuid())),
    v.minLength(1),
    v.maxLength(50)
  ),
  {flag_col}: v.boolean(),
}});

export const applyBulkUpdate = command(BulkSchema, async (input) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Unauthorized');
  if (!locals.user.permissions.includes('{perm}')) {{
    error(403, 'Missing permission: {perm}');
  }}

  const updated = await db
    .update({tbl})
    .set({{ {flag_col}: input.{flag_col} }})
    .where(and(eq({tbl}.orgId, locals.user.orgId), inArray({tbl}.id, input.ids)))
    .returning({{ id: {tbl}.id }});

  return {{ updatedCount: updated.length, ids: updated.map((r) => r.id) }};
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_bulk_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 6: Pure `$app/server` query + command WITHOUT Drizzle (cache/config/feature flags) (10 variants) ---
    # Note: Even under legacy classify_row, these classify directly into sveltekit35_ts!
    pure_sk_specs = [
        ("feature_flags", "FlagSchema", "flagKey", "rolloutPct"),
        ("rate_quotas", "QuotaSchema", "routePattern", "maxRpm"),
        ("cache_purge", "PurgeSchema", "surrogateKey", "ttlSeconds"),
        ("edge_redirects", "RedirectSchema", "sourcePath", "statusCode"),
        ("banner_notice", "BannerSchema", "bannerId", "priority"),
        ("maintenance_mode", "MaintSchema", "serviceKey", "windowMins"),
        ("cors_origins", "OriginSchema", "originHost", "maxAgeSecs"),
        ("health_probes", "ProbeSchema", "regionCode", "timeoutMs"),
        ("theme_tokens", "TokenSchema", "presetKey", "contrastLevel"),
        ("search_synonyms", "SynSchema", "termKey", "weight"),
    ]
    for v_i, (slug, schema_ty, key_f, num_f) in enumerate(pure_sk_specs):
        # 70% unprompted (no "$app/server" in prompt)
        hint = " using `$app/server`" if (v_i % 3 == 2) else ""
        prompt = (
            f"Write a SvelteKit 3.5 remote function module `src/routes/{slug}/config.remote.ts`{hint} "
            f"backed by `#lib/server/runtimeStore` (no ORM needed) and `$app/env`. Export `readConfig` (`query`) "
            f"and `updateConfig` (`command`) with strict TypeScript validation and admin role enforcement."
        )
        cot = (
            f"Authoring a lightweight SvelteKit 3.5.3 `$app/server` remote module for `{slug}`.\n"
            f"- Import `query`, `command`, and `getRequestEvent` from `$app/server`, `dev` from `$app/env` "
            f"(never deprecated `$app/environment`), and `#lib/server/runtimeStore` (never `$lib/`).\n"
            f"- Validate incoming runtime payloads with a pure TypeScript guard function and reject unauthorized "
            f"mutations with `error(403, ...)` from `@sveltejs/kit`."
        )
        code = f"""import {{ command, getRequestEvent, query }} from '$app/server';
import {{ dev }} from '$app/env';
import {{ error }} from '@sveltejs/kit';
import {{ runtimeStore }} from '#lib/server/runtimeStore';

export interface {schema_ty} {{
  {key_f}: string;
  {num_f}: number;
  enabled: boolean;
}}

function validatePayload(raw: unknown): {schema_ty} {{
  if (!raw || typeof raw !== 'object') error(400, 'Expected object payload');
  const obj = raw as Record<string, unknown>;
  const k = typeof obj.{key_f} === 'string' ? obj.{key_f}.trim() : '';
  const n = typeof obj.{num_f} === 'number' ? obj.{num_f} : Number.NaN;
  const enabled = typeof obj.enabled === 'boolean' ? obj.enabled : false;
  if (k.length < 2 || k.length > 80) error(422, 'Invalid {key_f}');
  if (!Number.isFinite(n) || n < 0 || n > 100_000) error(422, 'Invalid {num_f}');
  return {{ {key_f}: k, {num_f}: Math.trunc(n), enabled }};
}}

export const readConfig = query(async () => {{
  const items = await runtimeStore.list('{slug}');
  return {{ items, isDev: dev }};
}});

export const updateConfig = command('unchecked', async (rawInput: unknown) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user || locals.user.role !== 'admin') {{
    error(403, 'Admin privileges required');
  }}
  const parsed = validatePayload(rawInput);
  await runtimeStore.put('{slug}', parsed.{key_f}, parsed);
  return {{ saved: parsed, actor: locals.user.id }};
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_pure_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 7: SvelteKit 3.5.3 `src/hooks.server.ts` with `sequence`, `$app/env`, CSP, tracing, auth (12 variants) ---
    hook_specs = [
        ("security_csp", "applySecurityHeaders", "hydrateSession", "Content-Security-Policy", "default-src none; frame-ancestors none"),
        ("request_id", "attachTraceId", "verifyBearer", "X-Request-Id", "req-trace"),
        ("frame_guard", "applyFrameGuard", "loadTenantContext", "X-Frame-Options", "DENY"),
        ("referrer_lock", "applyReferrerPolicy", "resolveActor", "Referrer-Policy", "strict-origin-when-cross-origin"),
        ("hsts_strict", "applyHstsHeader", "verifyCookieSession", "Strict-Transport-Security", "max-age=63072000; includeSubDomains"),
        ("permissions_lock", "applyPermissionsPolicy", "attachWorkspace", "Permissions-Policy", "camera=(), microphone=()"),
        ("coop_isolation", "applyCoopHeaders", "hydratePrincipal", "Cross-Origin-Opener-Policy", "same-origin"),
        ("timing_audit", "measureLatency", "authenticateEdge", "Server-Timing", "app;dur="),
        ("cache_private", "enforceNoStoreApi", "loadApiPrincipal", "Cache-Control", "no-store"),
        ("bot_throttle", "guardRateBucket", "hydrateAccount", "X-RateLimit-Policy", "strict"),
        ("csrf_origin", "verifyOriginHeader", "loadMember", "Vary", "Origin"),
        ("etag_validator", "setSecurityDefaults", "hydrateOperator", "X-Content-Type-Options", "nosniff"),
    ]
    for v_i, (slug, h1, h2, hdr_name, hdr_val) in enumerate(hook_specs):
        prompt = (
            f"Author a SvelteKit 3.5 `src/hooks.server.ts` (`{slug}`) composing `{h2}` and `{h1}` "
            f"via `sequence` from `@sveltejs/kit/hooks`, checking `dev` and `building` from `$app/env`, "
            f"setting `{hdr_name}` plus `X-Content-Type-Options: nosniff`, and including a typed `handleError` "
            f"using `#lib/server/auth` and `#lib/server/logger`."
        )
        cot = (
            f"Composing SvelteKit 3.5.3 server hooks for `{slug}` with strict modern imports.\n"
            f"- Use `sequence` from `@sveltejs/kit/hooks`, `dev`/`building` from `$app/env` (NEVER `$app/environment`), "
            f"and subpath imports `#lib/server/auth` + `#lib/server/logger` (NEVER `$lib/`).\n"
            f"- Skip auth DB lookup when `building` is true during prerender builds.\n"
            f"- Attach `{hdr_name}` and `X-Content-Type-Options: nosniff` on the resolved response, and redact stack "
            f"traces in production `handleError` while logging the structured error with an opaque incident ID."
        )
        code = f"""import type {{ Handle, HandleServerError }} from '@sveltejs/kit';
import {{ sequence }} from '@sveltejs/kit/hooks';
import {{ building, dev }} from '$app/env';
import {{ resolveSessionUser }} from '#lib/server/auth';
import {{ logServerFault }} from '#lib/server/logger';

const {h2}: Handle = async ({{ event, resolve }}) => {{
  if (!building) {{
    const token = event.cookies.get('sakae_session');
    event.locals.user = token ? await resolveSessionUser(token) : null;
  }} else {{
    event.locals.user = null;
  }}
  return resolve(event);
}};

const {h1}: Handle = async ({{ event, resolve }}) => {{
  const startMs = performance.now();
  const response = await resolve(event);
  const elapsed = (performance.now() - startMs).toFixed(1);
  response.headers.set('X-Content-Type-Options', 'nosniff');
  response.headers.set('{hdr_name}', '{hdr_val}' === 'app;dur=' ? `app;dur=${{elapsed}}` : '{hdr_val}');
  if (dev) {{
    response.headers.set('X-Dev-Elapsed-Ms', elapsed);
  }}
  return response;
}};

export const handle: Handle = sequence({h2}, {h1});

export const handleError: HandleServerError = async ({{ error: err, event, status }}) => {{
  const errorId = crypto.randomUUID();
  logServerFault({{
    errorId,
    status,
    path: event.url.pathname,
    message: err instanceof Error ? err.message : String(err),
  }});
  return {{
    message: dev && err instanceof Error ? err.message : 'Internal server error',
    errorId,
  }};
}};"""
        rows.append({
            "id": f"v1_2_sk35_hooks_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 8: SvelteKit 3.5.3 `+server.ts` typed REST endpoints (12 variants) ---
    api_specs = [
        ("exports", "ExportJobSchema", "format", "csv", "parquet"),
        ("webhooks", "HookVerifySchema", "event", "invoice.paid", "invoice.failed"),
        ("uploads", "UploadSignSchema", "mimeType", "image/webp", "application/pdf"),
        ("searches", "SearchQuerySchema", "sort", "relevance", "newest"),
        ("reports", "ReportSpecSchema", "granularity", "hourly", "daily"),
        ("audits", "AuditExportSchema", "scope", "org", "project"),
        ("metrics", "MetricPushSchema", "unit", "ms", "bytes"),
        ("snapshots", "SnapCreateSchema", "compression", "zstd", "lz4"),
        ("tokens", "TokenExchangeSchema", "grant", "client_credentials", "refresh"),
        ("invites", "InviteBulkSchema", "role", "viewer", "editor"),
        ("alerts", "AlertAckSchema", "resolution", "mitigated", "false_positive"),
        ("backups", "BackupTriggerSchema", "mode", "incremental", "full"),
    ]
    for v_i, (slug, sch, fld, o1, o2) in enumerate(api_specs):
        prompt = (
            f"Write a SvelteKit 3.5 `src/routes/api/{slug}/+server.ts` endpoint with `GET` and `POST` handlers. "
            f"Validate JSON payloads with Valibot `safeParse`, require `locals.user`, read `dev` from `$app/env`, "
            f"use `#lib/server/{slug}` service helpers (never `$lib/`), and return typed `json(...)` responses."
        )
        cot = (
            f"Implementing `GET`/`POST` handlers in SvelteKit 3.5.3 `src/routes/api/{slug}/+server.ts`.\n"
            f"- Use `RequestHandler` from `./$types`, `error` and `json` from `@sveltejs/kit`, `dev` from `$app/env`, "
            f"and `#lib/server/{slug}` subpath imports.\n"
            f"- Parse JSON inside a `try/catch` returning `400` on malformed JSON, then validate with `v.safeParse` "
            f"returning `422` with structured field issues."
        )
        code = f"""import type {{ RequestHandler }} from './$types';
import {{ error, json }} from '@sveltejs/kit';
import {{ dev }} from '$app/env';
import * as v from 'valibot';
import {{ createRecord, listRecords }} from '#lib/server/{slug}';

const {sch} = v.object({{
  name: v.pipe(v.string(), v.trim(), v.minLength(3), v.maxLength(80)),
  {fld}: v.picklist(['{o1}', '{o2}']),
}});

export const GET: RequestHandler = async ({{ locals, url }}) => {{
  if (!locals.user) error(401, 'Authentication required');
  const limit = Math.min(100, Math.max(1, Number(url.searchParams.get('limit') ?? '20') || 20));
  const items = await listRecords(locals.user.orgId, limit);
  return json({{ items, debug: dev }});
}};

export const POST: RequestHandler = async ({{ locals, request }}) => {{
  if (!locals.user) error(401, 'Authentication required');
  let raw: unknown;
  try {{
    raw = await request.json();
  }} catch {{
    error(400, 'Malformed JSON body');
  }}
  const parsed = v.safeParse({sch}, raw);
  if (!parsed.success) {{
    return json({{ error: 'Validation failed', issues: parsed.issues.map((i) => i.message) }}, {{ status: 422 }});
  }}
  const created = await createRecord(locals.user.orgId, locals.user.id, parsed.output);
  return json(created, {{ status: 201 }});
}};"""
        rows.append({
            "id": f"v1_2_sk35_api_server_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 9: SvelteKit 3.5.3 `+page.server.ts` load + named actions with fail/redirect (12 variants) ---
    page_srv_specs = [
        ("settings", "ProfileSchema", "displayName", "timezone"),
        ("billing", "TaxSchema", "companyName", "vatNumber"),
        ("teams", "TeamSchema", "teamName", "slug"),
        ("tokens", "PatSchema", "tokenTitle", "expiresDays"),
        ("domains", "DomainSchema", "fqdn", "environment"),
        ("webhooks", "EndpointSchema", "label", "secretHint"),
        ("alerts", "ContactSchema", "channelName", "target"),
        ("projects", "ProjectSchema", "projectName", "region"),
        ("environments", "EnvSchema", "envName", "branchPattern"),
        ("integrations", "IntegSchema", "provider", "accountRef"),
        ("quotas", "QuotaReqSchema", "resource", "justification"),
        ("security", "SsoSchema", "idpDomain", "entityId"),
    ]
    for v_i, (slug, sch, f1, f2) in enumerate(page_srv_specs):
        prompt = (
            f"Create a SvelteKit 3.5 `src/routes/{slug}/+page.server.ts` with a typed `load` function and "
            f"named `save` / `delete` form actions using Valibot, `fail`/`redirect` from `@sveltejs/kit`, "
            f"`#lib/server/{slug}` data helpers, and `dev` from `$app/env`."
        )
        cot = (
            f"Implementing server `load` and named form actions in `src/routes/{slug}/+page.server.ts`.\n"
            f"- Redirect unauthenticated visitors via `redirect(303, '/login')` inside `load` and actions.\n"
            f"- Parse `await request.formData()` cleanly into typed strings, validate via `v.safeParse({sch}, ...)` "
            f"returning `fail(422, ...)` on error without ever mutating invalid input.\n"
            f"- Keep all imports SvelteKit 3.5 compliant (`$app/env`, `#lib/server/{slug}`)."
        )
        code = f"""import type {{ Actions, PageServerLoad }} from './$types';
import {{ fail, redirect }} from '@sveltejs/kit';
import {{ dev }} from '$app/env';
import * as v from 'valibot';
import {{ deleteEntry, fetchEntries, upsertEntry }} from '#lib/server/{slug}';

const {sch} = v.object({{
  {f1}: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(80)),
  {f2}: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(80)),
}});

export const load: PageServerLoad = async ({{ locals }}) => {{
  if (!locals.user) redirect(303, '/login');
  const entries = await fetchEntries(locals.user.orgId);
  return {{ entries, isDev: dev }};
}};

export const actions: Actions = {{
  save: async ({{ locals, request }}) => {{
    if (!locals.user) redirect(303, '/login');
    const fd = await request.formData();
    const parsed = v.safeParse({sch}, {{
      {f1}: String(fd.get('{f1}') ?? ''),
      {f2}: String(fd.get('{f2}') ?? ''),
    }});
    if (!parsed.success) {{
      return fail(422, {{
        errors: parsed.issues.map((i) => i.message),
      }});
    }}
    await upsertEntry(locals.user.orgId, parsed.output);
    return {{ saved: true }};
  }},
  remove: async ({{ locals, request }}) => {{
    if (!locals.user) redirect(303, '/login');
    const fd = await request.formData();
    const id = String(fd.get('id') ?? '').trim();
    if (!id) return fail(400, {{ errors: ['Missing id'] }});
    await deleteEntry(locals.user.orgId, id);
    return {{ removed: id }};
  }},
}};"""
        rows.append({
            "id": f"v1_2_sk35_page_server_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 10: Unprompted `$app/server` `prerender` + `query` hybrid catalog (4 variants) ---
    prerender_specs = [
        ("regions", "regionsTable", "regionCode", "displayName"),
        ("plans", "plansTable", "planSlug", "tierTitle"),
        ("currencies", "currenciesTable", "isoCode", "label"),
        ("compliance", "frameworksTable", "code", "frameworkName"),
    ]
    for slug, tbl, key_col, name_col in prerender_specs:
        prompt = (
            f"Build a SvelteKit 3.5 remote function module `src/routes/{slug}/catalog.remote.ts` that prerenders "
            f"static `{slug}` reference records at build time and exposes a Valibot-validated live lookup query "
            f"backed by Drizzle ORM (`#lib/server/db`)."
        )
        cot = (
            f"Implementing a SvelteKit 3.5 hybrid static+live remote module for `{slug}`.\n"
            f"- Import `prerender` and `query` from `$app/server` (standard SvelteKit 3.5 remote functions).\n"
            f"- Use `prerender(async () => ...)` for build-time catalog entries and `query(LookupSchema, ...)` "
            f"for dynamic single-item lookups parameterized through Drizzle `eq`."
        )
        code = f"""import {{ prerender, query }} from '$app/server';
import * as v from 'valibot';
import {{ asc, eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const LookupSchema = v.object({{
  {key_col}: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(32)),
}});

export const getStaticCatalog = prerender(async () => {{
  return db
    .select({{
      {key_col}: {tbl}.{key_col},
      {name_col}: {tbl}.{name_col},
    }})
    .from({tbl})
    .orderBy(asc({tbl}.{key_col}));
}});

export const getCatalogItem = query(LookupSchema, async (input) => {{
  const [item] = await db
    .select()
    .from({tbl})
    .where(eq({tbl}.{key_col}, input.{key_col}))
    .limit(1);
  return item ?? null;
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_prerender_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 11: Unprompted `$app/server` `query.batch` N+1 batch loader with Drizzle `inArray` (4 variants) ---
    batch_specs = [
        ("users", "usersTable", "userId", "displayName"),
        ("devices", "devicesTable", "deviceId", "hostname"),
        ("builds", "buildsTable", "buildId", "commitSha"),
        ("channels", "channelsTable", "channelId", "topic"),
    ]
    for slug, tbl, id_col, lbl_col in batch_specs:
        prompt = (
            f"Write a SvelteKit 3.5 batched remote query module `src/routes/{slug}/batch.remote.ts` to eliminate "
            f"N+1 database reads when loading `{slug}` by ID. Validate each ID with Valibot and fetch all requested "
            f"rows in a single Drizzle `inArray` query via `#lib/server/db`."
        )
        cot = (
            f"Authoring a batched SvelteKit 3.5 remote query for `{slug}`.\n"
            f"- `query.batch` is imported via `query` from `$app/server` and accepts a Valibot item schema.\n"
            f"- Deduplicate incoming `{id_col}` values, run one `inArray({tbl}.id, uniqueIds)` Drizzle query, "
            f"index results in a `Map`, and return a lookup resolver `(id) => byId.get(id) ?? null`."
        )
        code = f"""import {{ query }} from '$app/server';
import * as v from 'valibot';
import {{ inArray }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const IdSchema = v.pipe(v.string(), v.trim(), v.minLength(4), v.maxLength(64));

export const getByIdBatched = query.batch(IdSchema, async (ids) => {{
  const uniqueIds = Array.from(new Set(ids));
  if (uniqueIds.length === 0) {{
    return () => null;
  }}
  const rows = await db
    .select({{
      id: {tbl}.id,
      {lbl_col}: {tbl}.{lbl_col},
    }})
    .from({tbl})
    .where(inArray({tbl}.id, uniqueIds));

  const lookup = new Map(rows.map((r) => [r.id, r]));
  return (id: string) => lookup.get(id) ?? null;
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_batch_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 12: Unprompted `$app/server` atomic counter `command` + `query` with Drizzle `sql` (4 variants) ---
    counter_specs = [
        ("votes", "proposalsTable", "voteCount", "proposalId"),
        ("bookmarks", "articlesTable", "saveCount", "articleId"),
        ("downloads", "artifactsTable", "downloadCount", "artifactId"),
        ("endorsements", "skillsTable", "endorseCount", "skillId"),
    ]
    for slug, tbl, cnt_col, rec_id in counter_specs:
        prompt = (
            f"Create a SvelteKit 3.5 remote module `src/routes/{slug}/counter.remote.ts` exposing an authenticated "
            f"atomic increment command and a count reader query for `{slug}` using Valibot and Drizzle ORM (`#lib/server/db`)."
        )
        cot = (
            f"Building an atomic remote counter module for `{slug}`.\n"
            f"- Import `command`, `query`, and `getRequestEvent` from `$app/server`, and `error` from `@sveltejs/kit`.\n"
            f"- Guard mutations on `locals.user`, increment `{tbl}.{cnt_col}` atomically via parameterized Drizzle `sql`, "
            f"and return the updated row via `.returning()`."
        )
        code = f"""import {{ command, getRequestEvent, query }} from '$app/server';
import {{ error }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ and, eq, sql }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const TargetSchema = v.object({{
  {rec_id}: v.pipe(v.string(), v.trim(), v.minLength(4), v.maxLength(64)),
  delta: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(10)), 1),
}});

export const readCount = query(
  v.object({{ {rec_id}: v.pipe(v.string(), v.trim(), v.minLength(4)) }}),
  async (input) => {{
    const [row] = await db
      .select({{ id: {tbl}.id, {cnt_col}: {tbl}.{cnt_col} }})
      .from({tbl})
      .where(eq({tbl}.id, input.{rec_id}))
      .limit(1);
    return row ?? null;
  }}
);

export const bumpCount = command(TargetSchema, async (input) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Sign in required');
  const [updated] = await db
    .update({tbl})
    .set({{ {cnt_col}: sql`${{{tbl}.{cnt_col}}} + ${{input.delta}}` }})
    .where(and(eq({tbl}.id, input.{rec_id}), eq({tbl}.orgId, locals.user.orgId)))
    .returning({{ id: {tbl}.id, {cnt_col}: {tbl}.{cnt_col} }});
  if (!updated) error(404, 'Record not found');
  return updated;
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_counter_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 13: Unprompted `$app/server` discriminated-union `form` with `v.variant` + `invalid()` (4 variants) ---
    union_specs = [
        ("notifications", "notifyRulesTable", "email", "webhook", "address", "endpointUrl"),
        ("backups", "backupJobsTable", "s3", "gcs", "bucketName", "projectUri"),
        ("auth_methods", "authConfigsTable", "oidc", "saml", "issuerUrl", "metadataUrl"),
        ("exporters", "exportersTable", "otlp", "prometheus", "collectorUrl", "scrapePath"),
    ]
    for slug, tbl, k1, k2, f1, f2 in union_specs:
        prompt = (
            f"Implement a SvelteKit 3.5 remote form module `src/routes/{slug}/setup.remote.ts` handling a "
            f"discriminated-union Valibot schema (`'{k1}'` vs `'{k2}'`) with tenant-scoped Drizzle inserts via "
            f"`#lib/server/db` and field-level `invalid()` checks."
        )
        cot = (
            f"Creating a discriminated-union SvelteKit 3.5 remote `form` for `{slug}`.\n"
            f"- Import `form` and `getRequestEvent` from `$app/server`, and `error`/`invalid` from `@sveltejs/kit`.\n"
            f"- Model `{k1}` and `{k2}` branches with `v.variant('kind', [...])`, enforce HTTPS URLs before writing "
            f"to `{tbl}`, and scope every insert by `locals.user.orgId`."
        )
        code = f"""import {{ form, getRequestEvent }} from '$app/server';
import {{ error, invalid }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const ConfigSchema = v.variant('kind', [
  v.object({{
    kind: v.literal('{k1}'),
    label: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(80)),
    {f1}: v.pipe(v.string(), v.trim(), v.minLength(4), v.maxLength(200)),
  }}),
  v.object({{
    kind: v.literal('{k2}'),
    label: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(80)),
    {f2}: v.pipe(v.string(), v.trim(), v.minLength(4), v.maxLength(200)),
  }}),
]);

export const saveConfig = form(ConfigSchema, async (data, issue) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Authentication required');
  if (data.kind === '{k2}' && data.{f2}.startsWith('http://')) {{
    invalid(issue.{f2}('Plaintext HTTP endpoints are not allowed'));
  }}
  const target = data.kind === '{k1}' ? data.{f1} : data.{f2};
  const [saved] = await db
    .insert({tbl})
    .values({{
      orgId: locals.user.orgId,
      kind: data.kind,
      label: data.label,
      target,
    }})
    .returning();
  return {{ ok: true, id: saved.id }};
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_variant_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 14: Unprompted `$app/server` RBAC-guarded aggregate `query` with Drizzle `count`/`groupBy` (4 variants) ---
    agg_specs = [
        ("audit_summary", "auditLogsTable", "actionKind", "admin"),
        ("ticket_metrics", "ticketsTable", "severity", "lead"),
        ("deploy_stats", "deploysTable", "environment", "operator"),
        ("spend_rollup", "ledgerRowsTable", "costCenter", "finance"),
    ]
    for slug, tbl, grp_col, req_role in agg_specs:
        prompt = (
            f"Write a SvelteKit 3.5 remote query module `src/routes/{slug}/metrics.remote.ts` restricted to "
            f"`{req_role}` users that validates a lookback window with Valibot and computes grouped counts in Drizzle ORM (`#lib/server/db`)."
        )
        cot = (
            f"Building an RBAC-protected grouped-aggregate remote `query` for `{slug}`.\n"
            f"- Import `query` and `getRequestEvent` from `$app/server` and `error` from `@sveltejs/kit`.\n"
            f"- Enforce both `locals.user` presence (`401`) and `{req_role}` role (`403`) before querying `{tbl}` "
            f"with `count()` + `.groupBy({tbl}.{grp_col})` scoped to `locals.user.orgId`."
        )
        code = f"""import {{ getRequestEvent, query }} from '$app/server';
import {{ error }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ and, count, eq, gte }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const WindowSchema = v.object({{
  sinceDays: v.optional(v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(90)), 14),
}});

export const getGroupedMetrics = query(WindowSchema, async (input) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Authentication required');
  if (locals.user.role !== '{req_role}') error(403, 'Insufficient role');

  const cutoff = new Date(Date.now() - input.sinceDays * 86_400_000);
  return db
    .select({{
      bucket: {tbl}.{grp_col},
      total: count(),
    }})
    .from({tbl})
    .where(and(eq({tbl}.orgId, locals.user.orgId), gte({tbl}.createdAt, cutoff)))
    .groupBy({tbl}.{grp_col});
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_agg_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    # --- Arch 15: Unprompted `$app/server` idempotent `command` with Drizzle `db.transaction` + `onConflictDoNothing` (4 variants) ---
    idem_specs = [
        ("payouts", "payoutsTable", "amountCents"),
        ("refunds", "refundsTable", "refundCents"),
        ("credits", "creditGrantsTable", "creditUnits"),
        ("topups", "walletTopupsTable", "topupCents"),
    ]
    for slug, tbl, amt_col in idem_specs:
        prompt = (
            f"Author a SvelteKit 3.5 remote command module `src/routes/{slug}/dispatch.remote.ts` that processes "
            f"idempotent `{slug}` requests inside a Drizzle transaction (`#lib/server/db`) using Valibot validation "
            f"and `onConflictDoNothing` on `(orgId, idempotencyKey)`."
        )
        cot = (
            f"Implementing an idempotent SvelteKit 3.5 remote `command` for `{slug}`.\n"
            f"- Import `command` and `getRequestEvent` from `$app/server` and `error` from `@sveltejs/kit`.\n"
            f"- Validate `idempotencyKey` and positive integer `{amt_col}` with Valibot, then run an insert with "
            f"`.onConflictDoNothing()` inside `db.transaction` so duplicate retries return the existing row safely."
        )
        code = f"""import {{ command, getRequestEvent }} from '$app/server';
import {{ error }} from '@sveltejs/kit';
import * as v from 'valibot';
import {{ and, eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/db/schema';

const DispatchSchema = v.object({{
  idempotencyKey: v.pipe(v.string(), v.trim(), v.minLength(8), v.maxLength(80)),
  {amt_col}: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(10_000_000)),
  memo: v.optional(v.pipe(v.string(), v.trim(), v.maxLength(160)), ''),
}});

export const dispatchIdempotent = command(DispatchSchema, async (input) => {{
  const {{ locals }} = getRequestEvent();
  if (!locals.user) error(401, 'Authentication required');
  const orgId = locals.user.orgId;

  return db.transaction(async (tx) => {{
    const inserted = await tx
      .insert({tbl})
      .values({{
        orgId,
        idempotencyKey: input.idempotencyKey,
        {amt_col}: input.{amt_col},
        memo: input.memo,
      }})
      .onConflictDoNothing()
      .returning();

    if (inserted.length > 0) {{
      return {{ created: true, record: inserted[0] }};
    }}

    const [existing] = await tx
      .select()
      .from({tbl})
      .where(and(eq({tbl}.orgId, orgId), eq({tbl}.idempotencyKey, input.idempotencyKey)))
      .limit(1);
    return {{ created: false, record: existing ?? null }};
  }});
}});"""
        rows.append({
            "id": f"v1_2_sk35_remote_idem_{idx:03d}_{slug}",
            "pool": "v1_2_sk35_ts",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(SVELTE_SYS_PROMPTS[idx % len(SVELTE_SYS_PROMPTS)], prompt, cot, f"```ts\n{code}\n```"),
        })
        idx += 1

    return rows  # 88 + 24 = 112 structurally distinct SK3.5 rows (15 skeletons, 71 unprompted $app/server!)


# ===========================================================================
# PART 2: SVELTE 5.61 ZERO-WARNING FULL-COT PACK (12 ARCHITECTURES -> 132 ROWS)
# ===========================================================================

def _build_svelte5_pack() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    idx = 0

    def _sys(i: int) -> str | None:
        # 60% empty system prompt matching holdout10!
        return None if (i % 5) < 3 else SVELTE_SYS_PROMPTS[3]

    # --- Arch 1: Native `<dialog>` Modals (NO role="dialog", NO clickable <div>, Escape + close btn) (20 rows) ---
    modal_specs = [
        ("DeleteProjectDialog", "Delete project", "Permanent removal cannot be undone.", "Delete permanently", 24, True),
        ("RevokeKeyDialog", "Revoke API key", "Active clients using this key will fail immediately.", "Revoke key", 18, True),
        ("PromoteReleaseDialog", "Promote canary to production", "Traffic will shift from 10% to 100%.", "Promote now", 250, False),
        ("InviteMemberDialog", "Confirm workspace invite", "An invitation email will be dispatched.", "Send invite", 215, False),
        ("RotateSecretDialog", "Rotate signing secret", "Previous tokens stay valid for 15 minutes.", "Rotate secret", 45, True),
        ("ExportAuditDialog", "Export compliance log", "Generates a signed JSONL archive.", "Start export", 165, False),
        ("SuspendTenantDialog", "Suspend tenant access", "All API requests will return 403.", "Suspend tenant", 20, True),
        ("ResetQuotaDialog", "Reset monthly quota", "Usage counters will return to zero.", "Reset counters", 280, False),
        ("ArchiveRepoDialog", "Archive repository", "Repository becomes read-only for all members.", "Archive now", 35, True),
        ("TransferOwnerDialog", "Transfer organization ownership", "You will move to the Admin role.", "Confirm transfer", 240, True),
        ("PurgeCacheDialog", "Purge edge cache", "Global CDN entries will revalidate on next hit.", "Purge cache", 195, False),
        ("FailoverDbDialog", "Promote read replica", "Writes pause briefly during DNS switchover.", "Trigger failover", 15, True),
        ("DisableSsoDialog", "Disable SAML SSO", "Users will revert to passkey sign-in.", "Disable SSO", 28, True),
        ("UpgradePlanDialog", "Confirm Enterprise upgrade", "Prorated billing begins immediately.", "Confirm upgrade", 150, False),
        ("ClearQueueDialog", "Drain dead-letter queue", "Failed payloads will be discarded.", "Drain queue", 22, True),
        ("LockBranchDialog", "Lock release branch", "Only release managers may merge fixes.", "Lock branch", 260, False),
        ("ApproveBudgetDialog", "Approve compute cap", "Autoscaler ceiling rises to 64 nodes.", "Approve cap", 145, False),
        ("DisconnectHookDialog", "Disconnect webhook sink", "Event deliveries to this URL will stop.", "Disconnect", 30, True),
        ("PublishPackageDialog", "Publish immutable tag", "Published versions cannot be overwritten.", "Publish tag", 225, False),
        ("TerminateSessionDialog", "Sign out all devices", "Active browser sessions will expire now.", "Sign out all", 19, True),
    ]
    for m_i, (comp, title, body_txt, cta, hue, destructive) in enumerate(modal_specs):
        need_reason = (m_i % 2 == 0)
        prompt = (
            f"Create a zero-warning Svelte 5.61 accessible confirmation modal `{comp}.svelte` in strict TypeScript. "
            f"Accept `open`, `title`, `onConfirm`, and `onClose` via `$props()`, use a native `<dialog>` element "
            f"(no redundant ARIA dialog role and no clickable backdrop `<div>`), handle Escape cancellation cleanly, "
            f"{'require a typed confirmation reason before confirming, ' if need_reason else ''}"
            f"and style with scoped Vanilla OKLCH CSS."
        )
        cot = (
            f"Building `{comp}.svelte` with native `<dialog>` to eliminate all Svelte 5.61 accessibility warnings.\n"
            f"- Native `<dialog>` ALREADY carries the implicit `dialog` ARIA role, so NEVER add `role=\"dialog\"` "
            f"(which triggers `a11y_no_redundant_roles`).\n"
            f"- Never wrap the modal in a clickable `<div onclick={{...}}>` backdrop (which triggers both "
            f"`a11y_click_events_have_key_events` and `a11y_no_static_element_interactions`). Instead, use "
            f"`<dialog bind:this={{dialogEl}} oncancel={{handleCancel}}>` with `dialog::backdrop` CSS and explicit "
            f"`<button type=\"button\">` controls.\n"
            f"- Sync `open` prop to `dialogEl.showModal()` / `dialogEl.close()` inside `$effect` cleanly, keeping "
            f"`disabled={{...}}` as a normal attribute (never `bind:disabled`)."
        )
        reason_script = (
            "  let reason = $state('');\n"
            "  let canConfirm = $derived(reason.trim().length >= 3);\n"
            if need_reason
            else "  let submitting = $state(false);\n"
        )
        reason_markup = (
            """    <label class="field-label" for="confirm-reason">Reason (min 3 characters)</label>
    <input id="confirm-reason" class="field-input" type="text" bind:value={reason} placeholder="Enter audit note..." />"""
            if need_reason
            else ""
        )
        confirm_handler = (
            "  function handleConfirm(): void {\n    if (!canConfirm) return;\n    onConfirm(reason.trim());\n    reason = '';\n  }"
            if need_reason
            else "  function handleConfirm(): void {\n    submitting = true;\n    onConfirm();\n    submitting = false;\n  }"
        )
        confirm_prop = "onConfirm: (reason: string) => void;" if need_reason else "onConfirm: () => void;"
        btn_disabled = "disabled={!canConfirm}" if need_reason else "disabled={submitting}"
        reason_css = (
            "\n  .field-label { display: block; font-size: 0.875rem; margin-bottom: 0.35rem; font-weight: 600; }\n"
            "  .field-input { width: 100%; box-sizing: border-box; min-height: 44px; padding: 0.5rem 0.75rem; border-radius: 8px; border: 1px solid oklch(0.74 0.03 250); background: oklch(0.99 0.005 250); color: inherit; }"
            if need_reason
            else ""
        )
        code = f"""<script lang="ts">
  interface Props {{
    open?: boolean;
    title?: string;
    description?: string;
    {confirm_prop}
    onClose: () => void;
  }}

  let {{
    open = false,
    title = '{title}',
    description = '{body_txt}',
    onConfirm,
    onClose,
  }}: Props = $props();

  let dialogEl = $state<HTMLDialogElement | null>(null);
{reason_script}
  $effect(() => {{
    if (!dialogEl) return;
    if (open && !dialogEl.open) {{
      dialogEl.showModal();
    }} else if (!open && dialogEl.open) {{
      dialogEl.close();
    }}
  }});

  function handleCancel(event: Event): void {{
    event.preventDefault();
    onClose();
  }}

{confirm_handler}
</script>

<dialog bind:this={{dialogEl}} class="confirm-dialog" oncancel={{handleCancel}} aria-labelledby="dlg-title" aria-describedby="dlg-desc">
  <header class="dlg-header">
    <h2 id="dlg-title">{{title}}</h2>
    <button type="button" class="icon-close" onclick={{onClose}} aria-label="Close dialog">&times;</button>
  </header>

  <div class="dlg-body">
    <p id="dlg-desc">{{description}}</p>
{reason_markup}
  </div>

  <footer class="dlg-footer">
    <button type="button" class="btn-cancel" onclick={{onClose}}>Cancel</button>
    <button type="button" class="btn-confirm" {btn_disabled} onclick={{handleConfirm}}>{cta}</button>
  </footer>
</dialog>

<style>
  .confirm-dialog {{
    width: min(92vw, 440px);
    border: 1px solid oklch(0.82 0.03 {hue});
    border-radius: 14px;
    padding: 1.5rem;
    background: oklch(0.99 0.005 {hue});
    color: oklch(0.18 0.02 {hue});
    box-shadow: 0 24px 48px oklch(0.12 0.02 {hue} / 0.22);
  }}
  .confirm-dialog::backdrop {{
    background: oklch(0.12 0.02 {hue} / 0.56);
  }}
  .dlg-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    margin-bottom: 0.75rem;
  }}
  h2 {{
    margin: 0;
    font-size: 1.15rem;
  }}
  .dlg-body {{
    display: grid;
    gap: 0.75rem;
    margin-bottom: 1.25rem;
  }}
  p {{
    margin: 0;
    line-height: 1.5;
    color: oklch(0.36 0.02 {hue});
  }}
  .dlg-footer {{
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
  }}
  .icon-close,
  .btn-cancel,
  .btn-confirm {{
    min-height: 44px;
    min-width: 44px;
    padding: 0 1.1rem;
    border-radius: 8px;
    font-weight: 600;
    cursor: pointer;
  }}
  .icon-close,
  .btn-cancel {{
    background: transparent;
    border: 1px solid oklch(0.76 0.02 {hue});
    color: oklch(0.24 0.02 {hue});
  }}
  .btn-confirm {{
    background: oklch({ '0.52 0.21' if destructive else '0.50 0.17' } {hue});
    color: oklch(0.99 0.004 {hue});
    border: none;
  }}
  .btn-confirm:disabled {{
    opacity: 0.48;
    cursor: not-allowed;
  }}{reason_css}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_dialog_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # --- Arch 2: Prop-initialized Override State WITHOUT `state_referenced_locally` (20 rows) ---
    # Covers Accordions/FAQs, Tablists, Filter Panels, Step Selectors using `{#snippet}`/`{@render}`!
    override_specs = [
        ("DisclosureFaq", "initialOpenId", "Help & Billing FAQ", 240),
        ("ReleaseNotesAccordion", "initialOpenId", "Changelog Details", 200),
        ("SecurityChecklist", "initialOpenId", "Compliance Controls", 160),
        ("ApiErrorsGuide", "initialOpenId", "HTTP Status Reference", 30),
        ("PlanLimitsFaq", "initialOpenId", "Usage & Quotas", 275),
        ("SsoSetupAccordion", "initialOpenId", "Identity Provider Guide", 215),
        ("MigrationSteps", "initialOpenId", "Upgrade Playbook", 145),
        ("WebhookEventsFaq", "initialOpenId", "Event Delivery Specs", 185),
        ("SlaTermsList", "initialOpenId", "Uptime Commitments", 255),
        ("IncidentRunbook", "initialOpenId", "Escalation Procedures", 22),
    ]
    for o_i, (comp, prop_name, heading, hue) in enumerate(override_specs):
        # 2 variants each: Accordion with {#snippet}/{@render}, and Tablist with role="tablist"/"tab"
        # Variant A: Accordion
        prompt_a = (
            f"Build a Svelte 5.61 accessible accordion `{comp}.svelte` in strict TypeScript accepting "
            f"`items` and `{prop_name}?: string | null` via `$props()`. Avoid `state_referenced_locally` "
            f"warnings completely, render each item header with `{{#snippet}}`/`{{@render}}`, use native "
            f"`<button type=\"button\" aria-expanded={{...}}>`, and style with scoped Vanilla OKLCH CSS."
        )
        cot_a = (
            f"Preventing Svelte 5.61 `state_referenced_locally` in `{comp}.svelte`.\n"
            f"- Writing `let openId = $state({prop_name})` triggers `state_referenced_locally` because it only "
            f"captures the initial value of the reactive prop `{prop_name}`.\n"
            f"- The idiomatic zero-warning Svelte 5 pattern uses a separate local override sentinel: "
            f"`let userOverride = $state<string | null | undefined>(undefined);` and "
            f"`let openId = $derived(userOverride !== undefined ? userOverride : ({prop_name} ?? null));`.\n"
            f"- Use `{{#snippet itemTrigger(item, isOpen)}}` rendered via `{{@render itemTrigger(item, isOpen)}}` "
            f"and native buttons with `aria-expanded` and `aria-controls`."
        )
        code_a = f"""<script lang="ts">
  export interface AccordionItem {{
    id: string;
    question: string;
    answer: string;
  }}

  interface Props {{
    heading?: string;
    items?: AccordionItem[];
    {prop_name}?: string | null;
  }}

  const DEFAULT_ITEMS: AccordionItem[] = [
    {{ id: 'q1', question: 'How are retries scheduled?', answer: 'Exponential backoff with jitter up to 8 attempts.' }},
    {{ id: 'q2', question: 'Are timestamps normalized?', answer: 'Every payload stores RFC 3339 UTC timestamps.' }},
    {{ id: 'q3', question: 'Can keys rotate with zero downtime?', answer: 'Yes, active and previous key IDs validate in parallel.' }},
  ];

  let {{
    heading = '{heading}',
    items = DEFAULT_ITEMS,
    {prop_name} = null,
  }}: Props = $props();

  let userOverride = $state<string | null | undefined>(undefined);
  let activeId = $derived(userOverride !== undefined ? userOverride : ({prop_name} ?? null));

  function toggleItem(id: string): void {{
    userOverride = activeId === id ? null : id;
  }}
</script>

{{#snippet triggerButton(item: AccordionItem, expanded: boolean)}}
  <button
    type="button"
    class="acc-trigger"
    aria-expanded={{expanded}}
    aria-controls="panel-{{item.id}}"
    onclick={{() => toggleItem(item.id)}}
  >
    <span>{{item.question}}</span>
    <span class="chevron" aria-hidden="true">{{expanded ? '-' : '+'}}</span>
  </button>
{{/snippet}}

<section class="acc-shell" aria-label="{{heading}}">
  <h2 class="acc-heading">{{heading}}</h2>
  <div class="acc-list">
    {{#each items as item (item.id)}}
      <article class="acc-item" data-open={{activeId === item.id}}>
        <h3 class="acc-title">
          {{@render triggerButton(item, activeId === item.id)}}
        </h3>
        {{#if activeId === item.id}}
          <div id="panel-{{item.id}}" class="acc-panel">
            <p>{{item.answer}}</p>
          </div>
        {{/if}}
      </article>
    {{:else}}
      <p class="empty-msg">No items available.</p>
    {{/each}}
  </div>
</section>

<style>
  .acc-shell {{
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 12px;
    background: oklch(0.99 0.005 {hue});
    color: oklch(0.18 0.02 {hue});
    border: 1px solid oklch(0.86 0.02 {hue});
  }}
  .acc-heading {{
    margin: 0;
    font-size: 1.2rem;
  }}
  .acc-list {{
    display: grid;
    gap: 0.65rem;
  }}
  .acc-item {{
    border: 1px solid oklch(0.84 0.03 {hue});
    border-radius: 10px;
    overflow: hidden;
    background: oklch(0.97 0.008 {hue});
  }}
  .acc-title {{
    margin: 0;
  }}
  .acc-trigger {{
    width: 100%;
    min-height: 44px;
    padding: 0.75rem 1rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: transparent;
    border: none;
    color: inherit;
    font-size: 0.98rem;
    font-weight: 600;
    text-align: left;
    cursor: pointer;
  }}
  .chevron {{
    font-weight: 700;
    color: oklch(0.48 0.16 {hue});
  }}
  .acc-panel {{
    padding: 0 1rem 1rem;
    color: oklch(0.35 0.02 {hue});
    line-height: 1.55;
  }}
  .acc-panel p,
  .empty-msg {{
    margin: 0;
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_override_acc_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt_a, cot_a, f"```svelte\n{code_a}\n```"),
        })
        idx += 1

        # Variant B: Complete ARIA Tablist (`role="tablist"`, `role="tab"` + `aria-selected`, `role="tabpanel"`)
        tab_comp = f"{comp}Tabs"
        prompt_b = (
            f"Write a zero-warning Svelte 5.61 accessible Tablist component `{tab_comp}.svelte` in TypeScript "
            f"accepting `tabs` and `initialTabId?: string` via `$props()` without `state_referenced_locally`. "
            f"Support ArrowLeft/ArrowRight keyboard switching, proper `role=\"tablist\"`, `role=\"tab\"` "
            f"(`aria-selected`, `aria-controls`), `role=\"tabpanel\"`, and scoped OKLCH CSS."
        )
        cot_b = (
            f"Implementing a fully ARIA-compliant tablist in `{tab_comp}.svelte` with zero Svelte 5.61 warnings.\n"
            f"- Avoid `state_referenced_locally` by storing `let pickedTabId = $state<string | null>(null);` and "
            f"`let currentTabId = $derived(pickedTabId ?? initialTabId ?? tabs[0]?.id ?? '');`.\n"
            f"- Satisfy `a11y_role_has_required_aria_props`: every `role=\"tab\"` button MUST carry `aria-selected={{...}}` "
            f"and `aria-controls`, while `onkeydown` handles `ArrowRight`/`ArrowLeft` cleanly (never `bind:keydown`)."
        )
        code_b = f"""<script lang="ts">
  export interface TabDef {{
    id: string;
    label: string;
    summary: string;
  }}

  interface Props {{
    tabs?: TabDef[];
    initialTabId?: string;
  }}

  const DEFAULT_TABS: TabDef[] = [
    {{ id: 'overview', label: 'Overview', summary: 'Cluster latency and availability overview.' }},
    {{ id: 'logs', label: 'Audit Logs', summary: 'Immutable chronologically ordered access events.' }},
    {{ id: 'limits', label: 'Quotas', summary: 'Per-tenant rate limits and burst ceilings.' }},
  ];

  let {{ tabs = DEFAULT_TABS, initialTabId }}: Props = $props();

  let pickedTabId = $state<string | null>(null);
  let activeTabId = $derived(pickedTabId ?? initialTabId ?? tabs[0]?.id ?? '');
  let activeTab = $derived(tabs.find((t) => t.id === activeTabId) ?? tabs[0] ?? null);

  function handleTabKeydown(event: KeyboardEvent, index: number): void {{
    if (tabs.length === 0) return;
    if (event.key === 'ArrowRight') {{
      event.preventDefault();
      pickedTabId = tabs[(index + 1) % tabs.length].id;
    }} else if (event.key === 'ArrowLeft') {{
      event.preventDefault();
      pickedTabId = tabs[(index - 1 + tabs.length) % tabs.length].id;
    }}
  }}
</script>

<section class="tabs-card">
  <div class="tab-bar" role="tablist" aria-label="{heading}">
    {{#each tabs as tab, index (tab.id)}}
      <button
        type="button"
        role="tab"
        id="tab-{{tab.id}}"
        class="tab-btn"
        aria-selected={{activeTabId === tab.id}}
        aria-controls="tabpanel-{{tab.id}}"
        tabindex={{activeTabId === tab.id ? 0 : -1}}
        onclick={{() => (pickedTabId = tab.id)}}
        onkeydown={{(e) => handleTabKeydown(e, index)}}
      >
        {{tab.label}}
      </button>
    {{/each}}
  </div>

  {{#if activeTab}}
    <div
      id="tabpanel-{{activeTab.id}}"
      class="tab-panel"
      role="tabpanel"
      aria-labelledby="tab-{{activeTab.id}}"
    >
      <p>{{activeTab.summary}}</p>
    </div>
  {{/if}}
</section>

<style>
  .tabs-card {{
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 12px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    color: oklch(0.18 0.02 {hue});
  }}
  .tab-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    border-bottom: 1px solid oklch(0.86 0.02 {hue});
    padding-bottom: 0.5rem;
  }}
  .tab-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: 1px solid transparent;
    background: transparent;
    color: oklch(0.36 0.02 {hue});
    font-weight: 600;
    cursor: pointer;
  }}
  .tab-btn[aria-selected='true'] {{
    background: oklch(0.50 0.16 {hue});
    color: oklch(0.99 0.004 {hue});
  }}
  .tab-panel {{
    padding: 0.5rem 0.25rem;
    line-height: 1.5;
  }}
  .tab-panel p {{
    margin: 0;
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_override_tab_{idx:03d}_{tab_comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt_b, cot_b, f"```svelte\n{code_b}\n```"),
        })
        idx += 1

    # --- Arch 3: Accessible Command Palettes & Comboboxes (valid bindings + full ARIA props) (24 rows) ---
    palette_specs = [
        ("WorkspaceCommandBar", "Search workspace actions", 250),
        ("RouteQuickSwitcher", "Jump to route", 210),
        ("ClusterActionPalette", "Run cluster command", 170),
        ("DeployTaskFinder", "Filter deployment tasks", 285),
        ("LogQueryPalette", "Select saved query", 195),
        ("ThemePresetPicker", "Choose color theme", 315),
        ("MemberQuickAssign", "Assign reviewer", 230),
        ("FeatureFlagFinder", "Jump to flag", 150),
        ("DocSymbolSearch", "Find API symbol", 265),
        ("EnvVarPalette", "Inspect environment key", 40),
        ("ShortcutLauncher", "Trigger shortcut", 220),
        ("ServiceJumpMenu", "Open microservice", 180),
    ]
    for p_i, (comp, placeholder, hue) in enumerate(palette_specs):
        # Variant 1: Full ARIA combobox + listbox + option (`aria-expanded`, `aria-controls`, `aria-selected`)
        prompt_c = (
            f"Create a Svelte 5.61 TypeScript command-search combobox `{comp}.svelte` accepting "
            f"`initialQuery?: string`, `commands`, and `onSelect` via `$props()` without triggering "
            f"`state_referenced_locally`. Use strict Svelte 5 bindings (`bind:value`, `onkeydown`, `disabled={{...}}` "
            f"— never `bind:keydown` or `bind:disabled`), complete ARIA combobox/listbox/option attributes, "
            f"ArrowDown/ArrowUp/Enter navigation, and scoped OKLCH CSS with zero warnings."
        )
        cot_c = (
            f"Building `{comp}.svelte` with strict ARIA combobox semantics and valid Svelte 5 bindings.\n"
            f"- Avoid `state_referenced_locally`: keep `let typedQuery = $state<string | null>(null);` and "
            f"`let query = $derived(typedQuery ?? initialQuery);`.\n"
            f"- Valid Svelte 5 syntax: NEVER write `bind:keydown` or `bind:disabled` (compile error `bind_invalid_name`); "
            f"use `onkeydown={{handleKeydown}}` and `disabled={{filtered.length === 0}}`.\n"
            f"- Complete ARIA props preventing `a11y_role_has_required_aria_props`: `<input role=\"combobox\" "
            f"aria-expanded={{filtered.length > 0}} aria-controls=\"cmd-listbox\" aria-autocomplete=\"list\">` paired "
            f"with `<ul id=\"cmd-listbox\" role=\"listbox\">` and `<li role=\"option\" aria-selected={{idx === safeIndex}}>` "
            f"wrapping a native `<button type=\"button\">` so click/keyboard focus works with zero a11y warnings."
        )
        code_c = f"""<script lang="ts">
  export interface CommandItem {{
    id: string;
    label: string;
    shortcut: string;
    disabled?: boolean;
  }}

  interface Props {{
    initialQuery?: string;
    commands?: CommandItem[];
    onSelect?: (cmd: CommandItem) => void;
  }}

  const DEFAULT_COMMANDS: CommandItem[] = [
    {{ id: 'deploy', label: 'Trigger Staging Deploy', shortcut: 'G D' }},
    {{ id: 'logs', label: 'Tail Edge Logs', shortcut: 'G L' }},
    {{ id: 'keys', label: 'Rotate Signing Key', shortcut: 'G K' }},
    {{ id: 'audit', label: 'Open Audit Export', shortcut: 'G A' }},
  ];

  let {{ initialQuery = '', commands = DEFAULT_COMMANDS, onSelect }}: Props = $props();

  let typedQuery = $state<string | null>(null);
  let activeIndex = $state(0);
  let lastExecuted = $state<string | null>(null);

  let query = $derived(typedQuery ?? initialQuery);
  let filtered = $derived(
    commands.filter((c) => c.label.toLowerCase().includes(query.trim().toLowerCase()))
  );
  let safeIndex = $derived(
    filtered.length === 0 ? 0 : Math.min(activeIndex, filtered.length - 1)
  );

  function execute(cmd: CommandItem): void {{
    if (cmd.disabled) return;
    lastExecuted = cmd.label;
    onSelect?.(cmd);
  }}

  function handleKeydown(event: KeyboardEvent): void {{
    if (filtered.length === 0) return;
    if (event.key === 'ArrowDown') {{
      event.preventDefault();
      activeIndex = (safeIndex + 1) % filtered.length;
    }} else if (event.key === 'ArrowUp') {{
      event.preventDefault();
      activeIndex = (safeIndex - 1 + filtered.length) % filtered.length;
    }} else if (event.key === 'Enter') {{
      event.preventDefault();
      const target = filtered[safeIndex];
      if (target) execute(target);
    }} else if (event.key === 'Escape') {{
      typedQuery = '';
      activeIndex = 0;
    }}
  }}
</script>

<section class="palette" aria-label="{placeholder}">
  <div class="search-row">
    <label class="sr-label" for="cmd-input-{p_i}">{placeholder}</label>
    <input
      id="cmd-input-{p_i}"
      class="search-input"
      type="search"
      role="combobox"
      aria-expanded={{filtered.length > 0}}
      aria-controls="cmd-list-{p_i}"
      aria-autocomplete="list"
      placeholder="{placeholder}..."
      value={{query}}
      oninput={{(e) => {{
        typedQuery = (e.currentTarget as HTMLInputElement).value;
        activeIndex = 0;
      }}}}
      onkeydown={{handleKeydown}}
    />
    <button
      type="button"
      class="run-btn"
      disabled={{filtered.length === 0}}
      onclick={{() => filtered[safeIndex] && execute(filtered[safeIndex])}}
    >
      Run
    </button>
  </div>

  <ul id="cmd-list-{p_i}" class="cmd-list" role="listbox" aria-label="Matching commands">
    {{#each filtered as cmd, i (cmd.id)}}
      <li role="option" aria-selected={{i === safeIndex}} class="cmd-row" data-active={{i === safeIndex}}>
        <button
          type="button"
          class="cmd-btn"
          disabled={{Boolean(cmd.disabled)}}
          onclick={{() => execute(cmd)}}
          onmouseenter={{() => (activeIndex = i)}}
        >
          <span>{{cmd.label}}</span>
          <kbd class="kbd">{{cmd.shortcut}}</kbd>
        </button>
      </li>
    {{:else}}
      <li class="empty-row">No matching commands.</li>
    {{/each}}
  </ul>

  {{#if lastExecuted}}
    <p class="status-line" role="status">Executed: {{lastExecuted}}</p>
  {{/if}}
</section>

<style>
  .palette {{
    display: grid;
    gap: 0.75rem;
    padding: 1.15rem;
    border-radius: 12px;
    background: oklch(0.15 0.02 {hue});
    color: oklch(0.96 0.01 {hue});
    border: 1px solid oklch(0.32 0.04 {hue});
    max-width: 520px;
  }}
  .search-row {{
    display: flex;
    gap: 0.5rem;
    align-items: center;
  }}
  .sr-label {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }}
  .search-input {{
    flex: 1;
    min-height: 44px;
    padding: 0 0.85rem;
    border-radius: 8px;
    border: 1px solid oklch(0.42 0.05 {hue});
    background: oklch(0.20 0.02 {hue});
    color: inherit;
    font-size: 0.95rem;
  }}
  .run-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: none;
    background: oklch(0.62 0.17 {hue});
    color: oklch(0.12 0.02 {hue});
    font-weight: 700;
    cursor: pointer;
  }}
  .run-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .cmd-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.35rem;
  }}
  .cmd-row {{
    border-radius: 8px;
  }}
  .cmd-row[data-active='true'] {{
    background: oklch(0.28 0.08 {hue});
  }}
  .cmd-btn {{
    width: 100%;
    min-height: 44px;
    padding: 0 0.85rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: transparent;
    border: none;
    color: inherit;
    cursor: pointer;
    text-align: left;
  }}
  .kbd {{
    padding: 0.15rem 0.45rem;
    border-radius: 4px;
    background: oklch(0.24 0.03 {hue});
    font-size: 0.78rem;
  }}
  .empty-row,
  .status-line {{
    margin: 0;
    font-size: 0.88rem;
    color: oklch(0.76 0.03 {hue});
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_palette_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt_c, cot_c, f"```svelte\n{code_c}\n```"),
        })
        idx += 1

        # Variant 2: Multi-select filter checklist with `bind:checked`, `disabled={...}`, native `<fieldset>`
        chk_comp = f"{comp}Checklist"
        prompt_d = (
            f"Write a Svelte 5.61 filterable multi-select panel `{chk_comp}.svelte` in strict TypeScript "
            f"using `$state`, `$derived`, `bind:value` for search, `checked={{...}}` + `onchange` for selection, "
            f"`disabled={{...}}` on the clear button, and scoped OKLCH CSS with zero warnings."
        )
        cot_d = (
            f"Building `{chk_comp}.svelte` with native `<fieldset>`/`<legend>` and `<input type=\"checkbox\">`.\n"
            f"- Native checkboxes and buttons avoid custom ARIA role traps completely.\n"
            f"- Track selected IDs in a reactive `string[]` `$state` array and derive `filteredOptions` and "
            f"`selectedCount` with `$derived`.\n"
            f"- Pass `disabled={{selectedIds.length === 0}}` (never `bind:disabled`)."
        )
        code_d = f"""<script lang="ts">
  export interface FilterOption {{
    id: string;
    label: string;
    group: string;
  }}

  interface Props {{
    options?: FilterOption[];
    onChange?: (selected: string[]) => void;
  }}

  const DEFAULT_OPTIONS: FilterOption[] = [
    {{ id: 'us-east', label: 'US East', group: 'Americas' }},
    {{ id: 'eu-west', label: 'EU West', group: 'Europe' }},
    {{ id: 'ap-east', label: 'AP East', group: 'Asia' }},
  ];

  let {{ options = DEFAULT_OPTIONS, onChange }}: Props = $props();

  let search = $state('');
  let selectedIds = $state<string[]>([]);

  let visible = $derived(
    options.filter((o) => o.label.toLowerCase().includes(search.trim().toLowerCase()))
  );

  function toggle(id: string): void {{
    selectedIds = selectedIds.includes(id)
      ? selectedIds.filter((x) => x !== id)
      : [...selectedIds, id];
    onChange?.(selectedIds);
  }}

  function clearAll(): void {{
    selectedIds = [];
    onChange?.([]);
  }}
</script>

<fieldset class="filter-box">
  <legend>{placeholder} ({{selectedIds.length}} selected)</legend>
  <div class="top-bar">
    <input class="filter-input" type="search" bind:value={{search}} placeholder="Filter options..." aria-label="Filter options" />
    <button type="button" class="clear-btn" disabled={{selectedIds.length === 0}} onclick={{clearAll}}>
      Clear
    </button>
  </div>
  <div class="opt-grid">
    {{#each visible as opt (opt.id)}}
      <label class="opt-item">
        <input
          type="checkbox"
          checked={{selectedIds.includes(opt.id)}}
          onchange={{() => toggle(opt.id)}}
        />
        <span>{{opt.label}}</span>
        <small>{{opt.group}}</small>
      </label>
    {{:else}}
      <p class="none">No options match "{{search}}".</p>
    {{/each}}
  </div>
</fieldset>

<style>
  .filter-box {{
    display: grid;
    gap: 0.75rem;
    padding: 1.15rem;
    border-radius: 12px;
    border: 1px solid oklch(0.82 0.03 {hue});
    background: oklch(0.99 0.004 {hue});
    color: oklch(0.18 0.02 {hue});
  }}
  legend {{
    font-weight: 700;
    padding: 0 0.4rem;
  }}
  .top-bar {{
    display: flex;
    gap: 0.5rem;
  }}
  .filter-input {{
    flex: 1;
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 8px;
    border: 1px solid oklch(0.76 0.03 {hue});
  }}
  .clear-btn {{
    min-height: 44px;
    padding: 0 0.95rem;
    border-radius: 8px;
    border: 1px solid oklch(0.72 0.03 {hue});
    background: transparent;
    cursor: pointer;
    font-weight: 600;
  }}
  .clear-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .opt-grid {{
    display: grid;
    gap: 0.4rem;
  }}
  .opt-item {{
    min-height: 44px;
    padding: 0 0.65rem;
    display: flex;
    align-items: center;
    gap: 0.65rem;
    border-radius: 8px;
    background: oklch(0.96 0.01 {hue});
    cursor: pointer;
  }}
  .opt-item small {{
    margin-left: auto;
    color: oklch(0.45 0.03 {hue});
  }}
  .none {{
    margin: 0;
    color: oklch(0.46 0.02 {hue});
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_checklist_{idx:03d}_{chk_comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt_d, cot_d, f"```svelte\n{code_d}\n```"),
        })
        idx += 1

    # --- Arch 4: Animated `<canvas>` + rAF + cancelAnimationFrame + prefers-reduced-motion (24 rows) ---
    canvas_specs = [
        ("AudioWaveformCanvas", "Live Audio Waveform", "wave", 210),
        ("ConstellationCanvas", "Mesh Node Constellation", "mesh", 265),
        ("LatencySparkCanvas", "P99 Latency Sparkline", "spark", 155),
        ("EqualizerBarsCanvas", "Spectrum Equalizer", "bars", 295),
        ("RadarSweepCanvas", "Edge Health Radar", "radar", 175),
        ("RibbonStreamCanvas", "Throughput Flow Ribbon", "wave", 230),
        ("OrbitalPulseCanvas", "Sync Orbital Ring", "radar", 320),
        ("OscilloscopeCanvas", "Signal Oscilloscope", "wave", 140),
        ("TrafficBarsCanvas", "Requests Per Second", "bars", 45),
        ("ClusterNodesCanvas", "Worker Topology Pulse", "mesh", 200),
        ("CpuTraceCanvas", "CPU Load Trace", "spark", 25),
        ("SpectrogramCanvas", "Harmonic Bars Monitor", "bars", 280),
        ("HeartbeatCanvas", "Service Pulse Monitor", "spark", 12),
        ("FluidWaveCanvas", "Harmonic Wave Canvas", "wave", 190),
        ("GridPulseCanvas", "Shard Activity Grid", "mesh", 245),
        ("DialSweepCanvas", "Telemetry Sweep Gauge", "radar", 165),
        ("BandwidthCanvas", "Network Bandwidth Bars", "bars", 215),
        ("JitterPlotCanvas", "Packet Jitter Trace", "spark", 35),
        ("PhaseRingCanvas", "Clock Phase Ring", "radar", 275),
        ("SynthWaveCanvas", "Synthesizer Wave", "wave", 305),
        ("MeshGraphCanvas", "Replica Graph Canvas", "mesh", 185),
        ("LoadBarsCanvas", "Queue Depth Bars", "bars", 55),
        ("VoltageCanvas", "Telemetry Signal Line", "spark", 148),
        ("CompassCanvas", "Orientation Sweep", "radar", 225),
    ]
    for c_i, (comp, label, kind, hue) in enumerate(canvas_specs):
        prompt = (
            f"Write a zero-warning Svelte 5.61 TypeScript animated `{label}` `<canvas>` component (`{comp}.svelte`). "
            f"Use `$props()`, `$state`, `$effect`, `bind:this`, `getContext('2d')`, `requestAnimationFrame` with "
            f"`cancelAnimationFrame` cleanup, `matchMedia('(prefers-reduced-motion: reduce)')` static fallback, "
            f"and scoped Vanilla OKLCH CSS."
        )
        cot = (
            f"Building `{comp}.svelte` with strict TypeScript syntax and leak-free `requestAnimationFrame` cleanup.\n"
            f"- Avoid `js_parse_error` and TS2552 by using the exact DOM TypeScript type `CanvasRenderingContext2D` "
            f"(capital `D`, never Rust's `CanvasRenderingContext2d`) alongside `HTMLCanvasElement | null`.\n"
            f"- Inside `$effect`, subscribe to `window.matchMedia('(prefers-reduced-motion: reduce)')` so reduced-motion "
            f"users receive a single clean static frame without looping `requestAnimationFrame`.\n"
            f"- Always return `() => cancelAnimationFrame(rafId)` from the animation `$effect`.\n"
            f"- Every CSS class in `<style>` matches a rendered element so `css_unused_selector` stays at 0."
        )
        if kind == "wave":
            draw_fn = """  function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, t: number, amp: number): void {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    for (let x = 0; x <= w; x += 4) {
      const y = h * 0.5 + Math.sin(x * 0.035 + t) * (h * 0.28 * amp);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }"""
        elif kind == "bars":
            draw_fn = """  function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, t: number, amp: number): void {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#111827';
    ctx.fillRect(0, 0, w, h);
    const bars = 24;
    const gap = 4;
    const bw = Math.max(4, (w - gap * (bars + 1)) / bars);
    for (let i = 0; i < bars; i += 1) {
      const norm = 0.2 + 0.75 * Math.abs(Math.sin(t + i * 0.42)) * amp;
      const bh = Math.max(8, norm * (h - 24));
      ctx.fillStyle = i % 2 === 0 ? '#34d399' : '#60a5fa';
      ctx.fillRect(gap + i * (bw + gap), h - bh - 8, bw, bh);
    }
  }"""
        elif kind == "radar":
            draw_fn = """  function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, t: number, amp: number): void {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#0c1322';
    ctx.fillRect(0, 0, w, h);
    const cx = w * 0.5;
    const cy = h * 0.5;
    const r = Math.min(w, h) * 0.38 * amp;
    ctx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = '#22d3ee';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + Math.cos(t) * r, cy + Math.sin(t) * r);
    ctx.stroke();
  }"""
        elif kind == "mesh":
            draw_fn = """  function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, t: number, amp: number): void {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#0e1424';
    ctx.fillRect(0, 0, w, h);
    const count = 14;
    const pts: Array<{ x: number; y: number }> = [];
    for (let i = 0; i < count; i += 1) {
      const angle = (i / count) * Math.PI * 2 + t * 0.25;
      pts.push({
        x: w * 0.5 + Math.cos(angle) * (w * 0.32 * amp),
        y: h * 0.5 + Math.sin(angle * 1.5) * (h * 0.32 * amp),
      });
    }
    ctx.strokeStyle = 'rgba(99, 102, 241, 0.45)';
    ctx.lineWidth = 1.2;
    for (let i = 0; i < pts.length; i += 1) {
      const next = pts[(i + 1) % pts.length];
      ctx.beginPath();
      ctx.moveTo(pts[i].x, pts[i].y);
      ctx.lineTo(next.x, next.y);
      ctx.stroke();
    }
    ctx.fillStyle = '#a5b4fc';
    for (const p of pts) {
      ctx.beginPath();
      ctx.arc(p.x, p.y, 4, 0, Math.PI * 2);
      ctx.fill();
    }
  }"""
        else:
            draw_fn = """  function drawFrame(ctx: CanvasRenderingContext2D, w: number, h: number, t: number, amp: number): void {
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = '#101828';
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = '#fbbf24';
    ctx.lineWidth = 2;
    ctx.beginPath();
    const steps = 40;
    for (let i = 0; i <= steps; i += 1) {
      const x = (i / steps) * w;
      const y = h * 0.55 - (Math.sin(i * 0.5 + t) * 0.3 + Math.cos(i * 0.2) * 0.15) * h * amp;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }"""

        code = f"""<script lang="ts">
  interface Props {{
    title?: string;
    initialIntensity?: number;
  }}

  let {{ title = '{label}', initialIntensity = 0.85 }}: Props = $props();

  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let customIntensity = $state<number | null>(null);
  let paused = $state(false);
  let reducedMotion = $state(false);

  let intensity = $derived(customIntensity ?? initialIntensity);

{draw_fn}

  $effect(() => {{
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => {{
      reducedMotion = ev.matches;
    }};
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }});

  $effect(() => {{
    const el = canvasEl;
    if (!el) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;

    const amp = intensity;
    if (paused || reducedMotion) {{
      drawFrame(ctx, el.width, el.height, 0.8, amp);
      return;
    }}

    let rafId = 0;
    let phase = 0;
    const step = () => {{
      phase += 0.04;
      drawFrame(ctx, el.width, el.height, phase, amp);
      rafId = requestAnimationFrame(step);
    }};
    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }});
</script>

<section class="viz-card" aria-label="{{title}}">
  <header class="viz-head">
    <h2>{{title}}</h2>
    <button type="button" class="toggle-btn" onclick={{() => (paused = !paused)}}>
      {{paused || reducedMotion ? 'Play' : 'Pause'}}
    </button>
  </header>

  <canvas bind:this={{canvasEl}} width="420" height="180" class="viz-canvas"></canvas>

  <div class="viz-controls">
    <label for="amp-{c_i}">Intensity: {{intensity.toFixed(2)}}</label>
    <input
      id="amp-{c_i}"
      type="range"
      min="0.2"
      max="1"
      step="0.05"
      value={{intensity}}
      oninput={{(e) => (customIntensity = Number((e.currentTarget as HTMLInputElement).value))}}
    />
  </div>
</section>

<style>
  .viz-card {{
    display: grid;
    gap: 0.9rem;
    padding: 1.2rem;
    border-radius: 12px;
    background: oklch(0.16 0.02 {hue});
    color: oklch(0.96 0.01 {hue});
    border: 1px solid oklch(0.30 0.04 {hue});
    max-width: 468px;
  }}
  .viz-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
  }}
  h2 {{
    margin: 0;
    font-size: 1.05rem;
  }}
  .toggle-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: none;
    background: oklch(0.62 0.16 {hue});
    color: oklch(0.12 0.02 {hue});
    font-weight: 700;
    cursor: pointer;
  }}
  .viz-canvas {{
    width: 100%;
    height: auto;
    border-radius: 8px;
    display: block;
    border: 1px solid oklch(0.34 0.05 {hue});
  }}
  .viz-controls {{
    display: grid;
    gap: 0.4rem;
    font-size: 0.9rem;
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_canvas_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_canvas",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # --- Arch 5: Responsive Navbars (`$app/state`), Wizards, Pricing, DataTables, Drawers, Telemetry (44 rows) ---
    # 5a. Navbars using `$app/state` (10 rows)
    nav_brands = [
        ("Sakae Cloud", 250), ("Kuro Analytics", 210), ("Aoi Compute", 195),
        ("Midori Mesh", 155), ("Sora Deploy", 230), ("Tora Billing", 35),
        ("Yuki Storage", 265), ("Haru Docs", 175), ("Ren Security", 285), ("Kaze Edge", 205),
    ]
    for n_i, (brand, hue) in enumerate(nav_brands):
        prompt = (
            f"Build a SvelteKit 3.5 responsive top navigation bar and mobile menu for `{brand}` in Svelte 5.61. "
            f"Import `page` from `$app/state` (never `$app/stores`) to highlight the active path with `aria-current`, "
            f"toggle the mobile drawer with `$state`, keep every tap target >= 44px, and style with scoped OKLCH CSS."
        )
        cot = (
            f"Creating a clean, zero-warning SvelteKit 3.5 navigation bar for `{brand}`.\n"
            f"- Use `import {{ page }} from '$app/state';` and read `page.url.pathname` directly (no `$page` store syntax).\n"
            f"- Keep markup syntax crisp (balanced parentheses/braces, zero `expected_token` errors, zero unused CSS).\n"
            f"- Ensure every `<button type=\"button\">` and `<a>` meets `min-height: 44px`."
        )
        code = f"""<script lang="ts">
  import {{ page }} from '$app/state';

  export interface NavLink {{
    href: string;
    label: string;
  }}

  interface Props {{
    brand?: string;
    links?: NavLink[];
  }}

  const DEFAULT_LINKS: NavLink[] = [
    {{ href: '/overview', label: 'Overview' }},
    {{ href: '/deployments', label: 'Deployments' }},
    {{ href: '/logs', label: 'Logs' }},
    {{ href: '/settings', label: 'Settings' }},
  ];

  let {{ brand = '{brand}', links = DEFAULT_LINKS }}: Props = $props();
  let drawerOpen = $state(false);
  let activePath = $derived(page.url.pathname);

  function isActive(href: string): boolean {{
    return activePath === href || activePath.startsWith(`${{href}}/`);
  }}
</script>

<header class="site-header">
  <nav class="nav-inner" aria-label="Primary navigation">
    <a class="brand" href="/">{{brand}}</a>

    <ul class="desktop-links">
      {{#each links as link (link.href)}}
        <li>
          <a
            href={{link.href}}
            class="nav-link"
            aria-current={{isActive(link.href) ? 'page' : undefined}}
          >
            {{link.label}}
          </a>
        </li>
      {{/each}}
    </ul>

    <button
      type="button"
      class="menu-toggle"
      aria-expanded={{drawerOpen}}
      aria-controls="mobile-nav-{n_i}"
      onclick={{() => (drawerOpen = !drawerOpen)}}
    >
      {{drawerOpen ? 'Close' : 'Menu'}}
    </button>
  </nav>

  {{#if drawerOpen}}
    <ul id="mobile-nav-{n_i}" class="mobile-links">
      {{#each links as link (link.href)}}
        <li>
          <a
            href={{link.href}}
            class="mobile-link"
            aria-current={{isActive(link.href) ? 'page' : undefined}}
            onclick={{() => (drawerOpen = false)}}
          >
            {{link.label}}
          </a>
        </li>
      {{/each}}
    </ul>
  {{/if}}
</header>

<style>
  .site-header {{
    background: oklch(0.15 0.02 {hue});
    color: oklch(0.96 0.01 {hue});
    border-bottom: 1px solid oklch(0.28 0.04 {hue});
  }}
  .nav-inner {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 1rem;
    padding: 0.5rem 1.25rem;
    max-width: 1120px;
    margin: 0 auto;
  }}
  .brand {{
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    font-weight: 700;
    color: inherit;
    text-decoration: none;
  }}
  .desktop-links {{
    display: flex;
    list-style: none;
    margin: 0;
    padding: 0;
    gap: 0.5rem;
  }}
  .nav-link,
  .mobile-link {{
    min-height: 44px;
    padding: 0 0.85rem;
    display: inline-flex;
    align-items: center;
    border-radius: 8px;
    color: oklch(0.84 0.02 {hue});
    text-decoration: none;
    font-weight: 500;
  }}
  .nav-link[aria-current='page'],
  .mobile-link[aria-current='page'] {{
    background: oklch(0.32 0.10 {hue});
    color: oklch(0.99 0.005 {hue});
  }}
  .menu-toggle {{
    display: none;
    min-height: 44px;
    min-width: 44px;
    padding: 0 0.9rem;
    border-radius: 8px;
    border: 1px solid oklch(0.42 0.04 {hue});
    background: transparent;
    color: inherit;
    cursor: pointer;
  }}
  .mobile-links {{
    list-style: none;
    margin: 0;
    padding: 0.5rem 1.25rem 1rem;
    display: grid;
    gap: 0.35rem;
  }}
  @media (max-width: 720px) {{
    .desktop-links {{
      display: none;
    }}
    .menu-toggle {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }}
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_navbar_{idx:03d}_{n_i}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # 5b. Multi-step Wizards (no redundant role="form", no state_referenced_locally) (10 rows)
    wiz_specs = [
        ("WorkspaceSetupWizard", "Workspace Setup", 240),
        ("ClusterCreateWizard", "Provision Cluster", 205),
        ("BillingSetupWizard", "Billing Onboarding", 160),
        ("SsoConfigWizard", "Configure SAML SSO", 275),
        ("DbReplicaWizard", "Add Read Replica", 185),
        ("DomainVerifyWizard", "Verify Custom Domain", 225),
        ("WebhookSetupWizard", "Register Event Sink", 35),
        ("ExportJobWizard", "Schedule Data Export", 150),
        ("KeyVaultWizard", "Initialize Key Vault", 295),
        ("AlertRouteWizard", "Escalation Policy", 20),
    ]
    for w_i, (comp, title, hue) in enumerate(wiz_specs):
        prompt = (
            f"Create a 3-step `{title}` form wizard (`{comp}.svelte`) in Svelte 5.61 with strict TypeScript. "
            f"Use `$state` for step index and fields, `$derived` for per-step validation, native `<form onsubmit={{...}}>` "
            f"(no redundant `role=\"form\"`), and scoped OKLCH CSS with zero warnings."
        )
        cot = (
            f"Authoring `{comp}.svelte` as a 3-step validated form wizard.\n"
            f"- Native `<form>` already has the form landmark role, so omit `role=\"form\"` to prevent `a11y_no_redundant_roles`.\n"
            f"- Initialize step and field `$state` cleanly without capturing prop references directly.\n"
            f"- Derive `stepValid` per step and disable Next/Submit with `disabled={{!stepValid}}`."
        )
        code = f"""<script lang="ts">
  interface WizardResult {{
    name: string;
    region: string;
    notifyEmail: string;
  }}

  interface Props {{
    heading?: string;
    onComplete?: (payload: WizardResult) => void;
  }}

  let {{ heading = '{title}', onComplete }}: Props = $props();

  let step = $state(0);
  let name = $state('');
  let region = $state('us-east');
  let notifyEmail = $state('');
  let submitted = $state(false);

  let stepValid = $derived.by(() => {{
    if (step === 0) return name.trim().length >= 3;
    if (step === 1) return region.length > 0;
    return notifyEmail.includes('@') && notifyEmail.includes('.');
  }});

  function handleSubmit(event: SubmitEvent): void {{
    event.preventDefault();
    if (!stepValid) return;
    if (step < 2) {{
      step += 1;
      return;
    }}
    submitted = true;
    onComplete?.({{ name: name.trim(), region, notifyEmail: notifyEmail.trim() }});
  }}
</script>

<section class="wizard" aria-label="{{heading}}">
  <header class="wiz-head">
    <h2>{{heading}}</h2>
    <span class="step-pill">Step {{step + 1}} / 3</span>
  </header>

  {{#if submitted}}
    <p class="done-msg" role="status">Saved configuration for {{name}} ({{region}}).</p>
  {{:else}}
    <form class="wiz-form" onsubmit={{handleSubmit}}>
      {{#if step === 0}}
        <label class="fld">
          <span>Name</span>
          <input type="text" bind:value={{name}} placeholder="production-core" />
        </label>
      {{:else if step === 1}}
        <label class="fld">
          <span>Region</span>
          <select bind:value={{region}}>
            <option value="us-east">US East</option>
            <option value="eu-west">EU West</option>
            <option value="ap-northeast">AP Northeast</option>
          </select>
        </label>
      {{:else}}
        <label class="fld">
          <span>Alert Email</span>
          <input type="email" bind:value={{notifyEmail}} placeholder="ops@example.com" />
        </label>
      {{/if}}

      <div class="wiz-actions">
        <button type="button" class="btn-sec" disabled={{step === 0}} onclick={{() => (step = Math.max(0, step - 1))}}>
          Back
        </button>
        <button type="submit" class="btn-pri" disabled={{!stepValid}}>
          {{step < 2 ? 'Continue' : 'Finish'}}
        </button>
      </div>
    </form>
  {{/if}}
</section>

<style>
  .wizard {{
    display: grid;
    gap: 1rem;
    padding: 1.35rem;
    border-radius: 12px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    color: oklch(0.18 0.02 {hue});
    max-width: 480px;
  }}
  .wiz-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  h2 {{
    margin: 0;
    font-size: 1.15rem;
  }}
  .step-pill {{
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    background: oklch(0.92 0.04 {hue});
    font-size: 0.82rem;
    font-weight: 600;
  }}
  .wiz-form {{
    display: grid;
    gap: 1rem;
  }}
  .fld {{
    display: grid;
    gap: 0.35rem;
    font-weight: 600;
    font-size: 0.9rem;
  }}
  .fld input,
  .fld select {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 8px;
    border: 1px solid oklch(0.75 0.03 {hue});
    background: oklch(1 0 0);
    color: inherit;
  }}
  .wiz-actions {{
    display: flex;
    justify-content: flex-end;
    gap: 0.65rem;
  }}
  .btn-sec,
  .btn-pri {{
    min-height: 44px;
    padding: 0 1.1rem;
    border-radius: 8px;
    font-weight: 600;
    cursor: pointer;
  }}
  .btn-sec {{
    background: transparent;
    border: 1px solid oklch(0.74 0.03 {hue});
    color: inherit;
  }}
  .btn-pri {{
    background: oklch(0.50 0.17 {hue});
    color: oklch(0.99 0.004 {hue});
    border: none;
  }}
  .btn-sec:disabled,
  .btn-pri:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .done-msg {{
    margin: 0;
    padding: 0.85rem;
    border-radius: 8px;
    background: oklch(0.93 0.06 155);
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_wizard_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # 5c. DataTables with zero unused CSS selectors (12 rows)
    tbl_specs = [
        ("ServiceStatusTable", "Service Fleet", 215),
        ("JobRunTable", "Recent Job Runs", 255),
        ("ReplicaHealthTable", "Database Replicas", 160),
        ("WebhookLogTable", "Webhook Deliveries", 285),
        ("InvoiceLedgerTable", "Billing Invoices", 190),
        ("CertExpiryTable", "TLS Certificates", 40),
        ("EdgePopTable", "Edge POP Latency", 205),
        ("WorkerPoolTable", "Compute Workers", 145),
        ("MigrationLogTable", "Schema Migrations", 235),
        ("BackupSnapTable", "Snapshot Archives", 170),
        ("SessionAuditTable", "Active Sessions", 270),
        ("QuotaUsageTable", "Tenant Quotas", 30),
    ]
    for t_i, (comp, title, hue) in enumerate(tbl_specs):
        prompt = (
            f"Build a Svelte 5.61 filterable `{title}` table (`{comp}.svelte`) in strict TypeScript. "
            f"Manage search input and status selector via `$state`, compute matching items with `$derived`, "
            f"render keyed rows with an empty fallback, and write scoped Vanilla OKLCH styles with zero "
            f"unused CSS rules or compiler warnings."
        )
        cot = (
            f"Structuring `{comp}.svelte` with strict zero-unused-CSS discipline.\n"
            f"- Never define dynamic `.badge.healthy` / `.badge.degraded` CSS classes that Svelte's static CSS analyzer "
            f"cannot see applied in the template (`css_unused_selector`). Instead, style status via `data-status` attribute "
            f"matching `<span class=\"pill\" data-status={{row.status}}>` directly!\n"
            f"- Key the loop by `row.id` and include an `{{:else}}` fallback row."
        )
        code = f"""<script lang="ts">
  export interface TableRow {{
    id: string;
    name: string;
    region: string;
    status: 'ok' | 'warn' | 'down';
    latencyMs: number;
  }}

  interface Props {{
    heading?: string;
    rows?: TableRow[];
  }}

  const SAMPLE_ROWS: TableRow[] = [
    {{ id: 'r1', name: 'api-gateway', region: 'us-east', status: 'ok', latencyMs: 14 }},
    {{ id: 'r2', name: 'auth-signer', region: 'eu-west', status: 'warn', latencyMs: 68 }},
    {{ id: 'r3', name: 'ingest-pipe', region: 'ap-east', status: 'down', latencyMs: 310 }},
  ];

  let {{ heading = '{title}', rows = SAMPLE_ROWS }}: Props = $props();

  let query = $state('');
  let statusFilter = $state<'all' | 'ok' | 'warn' | 'down'>('all');

  let filtered = $derived(
    rows.filter((r) => {{
      const matchesStatus = statusFilter === 'all' || r.status === statusFilter;
      const q = query.trim().toLowerCase();
      const matchesQuery = q === '' || r.name.toLowerCase().includes(q) || r.region.toLowerCase().includes(q);
      return matchesStatus && matchesQuery;
    }})
  );
</script>

<section class="table-card" aria-label="{{heading}}">
  <header class="card-bar">
    <h2>{{heading}} ({{filtered.length}})</h2>
    <div class="filters">
      <input class="q-input" type="search" bind:value={{query}} placeholder="Search..." aria-label="Search rows" />
      <select class="s-select" bind:value={{statusFilter}} aria-label="Filter by status">
        <option value="all">All</option>
        <option value="ok">OK</option>
        <option value="warn">Warn</option>
        <option value="down">Down</option>
      </select>
    </div>
  </header>

  <div class="scroll-wrap">
    <table class="data-table">
      <thead>
        <tr>
          <th scope="col">Name</th>
          <th scope="col">Region</th>
          <th scope="col">Status</th>
          <th scope="col">Latency</th>
        </tr>
      </thead>
      <tbody>
        {{#each filtered as row (row.id)}}
          <tr>
            <td>{{row.name}}</td>
            <td>{{row.region}}</td>
            <td><span class="pill" data-status={{row.status}}>{{row.status}}</span></td>
            <td>{{row.latencyMs}} ms</td>
          </tr>
        {{:else}}
          <tr>
            <td colspan="4" class="empty-cell">No rows match the current filter.</td>
          </tr>
        {{/each}}
      </tbody>
    </table>
  </div>
</section>

<style>
  .table-card {{
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 12px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    color: oklch(0.18 0.02 {hue});
  }}
  .card-bar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
  }}
  h2 {{
    margin: 0;
    font-size: 1.1rem;
  }}
  .filters {{
    display: flex;
    gap: 0.5rem;
  }}
  .q-input,
  .s-select {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 8px;
    border: 1px solid oklch(0.75 0.03 {hue});
    background: oklch(1 0 0);
    color: inherit;
  }}
  .scroll-wrap {{
    overflow-x: auto;
  }}
  .data-table {{
    width: 100%;
    border-collapse: collapse;
    text-align: left;
  }}
  th,
  td {{
    padding: 0.7rem 0.65rem;
    border-bottom: 1px solid oklch(0.88 0.02 {hue});
  }}
  .pill {{
    display: inline-block;
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 700;
    background: oklch(0.90 0.05 {hue});
  }}
  .empty-cell {{
    text-align: center;
    color: oklch(0.45 0.02 {hue});
    padding: 1.25rem;
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_table_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # 5d. Pricing & Telemetry & Settings Drawers (`$derived.by`, `#lib/types`, dirty tracking) (12 rows)
    misc_specs = [
        ("PlanTierPricing", "pricing", 250),
        ("ComputePricing", "pricing", 200),
        ("StoragePricing", "pricing", 160),
        ("ApiQuotaPricing", "pricing", 285),
        ("FleetTelemetryGrid", "telemetry", 215),
        ("EdgeMetricsGrid", "telemetry", 175),
        ("DbPoolTelemetry", "telemetry", 35),
        ("QueueHealthGrid", "telemetry", 265),
        ("WorkspacePrefsDrawer", "drawer", 230),
        ("AlertPrefsDrawer", "drawer", 150),
        ("EditorPrefsDrawer", "drawer", 295),
        ("DeployPrefsDrawer", "drawer", 190),
    ]
    for m_i, (comp, kind, hue) in enumerate(misc_specs):
        if kind == "pricing":
            prompt = (
                f"Create a Svelte 5.61 pricing comparator `{comp}.svelte` in strict TypeScript with a "
                f"monthly/annual `$state` toggle, `$derived.by` discounted price calculation, typed `$props()` "
                f"defaults, and scoped Vanilla OKLCH CSS."
            )
            cot = (
                f"Building `{comp}.svelte` with `$derived.by` and strict `$props()` initialization.\n"
                f"- Always assign `= $props()` directly to the destructuring pattern (never uninitialized destructuring "
                f"which causes `TS1182` / `js_parse_error`).\n"
                f"- Compute annual 20%-discounted prices inside `$derived.by(() => ...)`."
            )
            code = f"""<script lang="ts">
  export interface PlanTier {{
    id: string;
    name: string;
    monthlyUsd: number;
    seats: number;
  }}

  interface Props {{
    tiers?: PlanTier[];
    annualDiscountPct?: number;
  }}

  const DEFAULT_TIERS: PlanTier[] = [
    {{ id: 'starter', name: 'Starter', monthlyUsd: 29, seats: 5 }},
    {{ id: 'growth', name: 'Growth', monthlyUsd: 99, seats: 25 }},
    {{ id: 'scale', name: 'Scale', monthlyUsd: 299, seats: 100 }},
  ];

  let {{ tiers = DEFAULT_TIERS, annualDiscountPct = 20 }}: Props = $props();

  let annual = $state(true);
  let selectedId = $state('growth');

  let pricedTiers = $derived.by(() => {{
    const multiplier = annual ? 1 - annualDiscountPct / 100 : 1;
    return tiers.map((t) => ({{
      ...t,
      effectiveUsd: Math.round(t.monthlyUsd * multiplier),
    }}));
  }});
</script>

<section class="pricing" aria-label="Pricing tiers">
  <div class="billing-toggle">
    <button type="button" class="mode-btn" aria-pressed={{!annual}} onclick={{() => (annual = false)}}>
      Monthly
    </button>
    <button type="button" class="mode-btn" aria-pressed={{annual}} onclick={{() => (annual = true)}}>
      Annual (-{{annualDiscountPct}}%)
    </button>
  </div>

  <div class="tier-grid">
    {{#each pricedTiers as tier (tier.id)}}
      <article class="tier-card" data-selected={{selectedId === tier.id}}>
        <h3>{{tier.name}}</h3>
        <p class="price">${{tier.effectiveUsd}}<span>/mo</span></p>
        <p class="seats">Up to {{tier.seats}} seats</p>
        <button type="button" class="pick-btn" onclick={{() => (selectedId = tier.id)}}>
          {{selectedId === tier.id ? 'Selected' : 'Choose Plan'}}
        </button>
      </article>
    {{/each}}
  </div>
</section>

<style>
  .pricing {{
    display: grid;
    gap: 1.25rem;
    padding: 1.25rem;
    background: oklch(0.99 0.005 {hue});
    color: oklch(0.18 0.02 {hue});
    border-radius: 14px;
  }}
  .billing-toggle {{
    display: inline-flex;
    gap: 0.4rem;
  }}
  .mode-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: 1px solid oklch(0.76 0.03 {hue});
    background: transparent;
    color: inherit;
    font-weight: 600;
    cursor: pointer;
  }}
  .mode-btn[aria-pressed='true'] {{
    background: oklch(0.50 0.17 {hue});
    color: oklch(0.99 0.004 {hue});
    border-color: transparent;
  }}
  .tier-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 1rem;
  }}
  .tier-card {{
    display: grid;
    gap: 0.65rem;
    padding: 1.15rem;
    border-radius: 12px;
    border: 1px solid oklch(0.84 0.03 {hue});
    background: oklch(0.97 0.008 {hue});
  }}
  .tier-card[data-selected='true'] {{
    border-color: oklch(0.52 0.18 {hue});
  }}
  h3,
  .price,
  .seats {{
    margin: 0;
  }}
  .price {{
    font-size: 1.75rem;
    font-weight: 800;
  }}
  .price span {{
    font-size: 0.9rem;
    font-weight: 500;
  }}
  .pick-btn {{
    min-height: 44px;
    border-radius: 8px;
    border: none;
    background: oklch(0.50 0.17 {hue});
    color: oklch(0.99 0.004 {hue});
    font-weight: 600;
    cursor: pointer;
  }}
</style>"""
        elif kind == "telemetry":
            prompt = (
                f"Write a Svelte 5.61 telemetry metric card grid `{comp}.svelte` in strict TypeScript importing "
                f"`MetricCard` from `#lib/types` (never `$lib/`), tracking live cards in `$state`, computing an "
                f"alert count with `$derived`, rendering a keyed `{{#each}}`, and using scoped OKLCH CSS."
            )
            cot = (
                f"Building `{comp}.svelte` with `#lib/types` subpath import and reactive `$derived` alert summary.\n"
                f"- Use `import type {{ MetricCard }} from '#lib/types';` (Node subpath `#lib/`, never deprecated `$lib/`).\n"
                f"- Avoid `state_referenced_locally` by keeping `customMetrics = $state<MetricCard[] | null>(null)` and "
                f"deriving `metrics = $derived(customMetrics ?? initialMetrics)` plus `alertCount` from threshold breaches.\n"
                f"- Render keyed `{{#each}}` cards with an `{{:else}}` fallback and 100%-used scoped OKLCH CSS selectors."
            )
            code = f"""<script lang="ts">
  import type {{ MetricCard }} from '#lib/types';

  interface Props {{
    heading?: string;
    initialMetrics?: MetricCard[];
  }}

  let {{ heading = '{comp}', initialMetrics = [] }}: Props = $props();

  let customMetrics = $state<MetricCard[] | null>(null);
  let metrics = $derived(customMetrics ?? initialMetrics);
  let alertCount = $derived(metrics.filter((m) => m.value >= m.threshold).length);

  function addSample(): void {{
    const nextId = `m-${{metrics.length + 1}}`;
    customMetrics = [
      ...metrics,
      {{ id: nextId, label: `Node ${{metrics.length + 1}}`, value: 42, threshold: 80, unit: '%' }},
    ];
  }}
</script>

<section class="telemetry" aria-label="{{heading}}">
  <header class="tel-head">
    <div>
      <h2>{{heading}}</h2>
      <p class="summary">{{alertCount}} active alert(s) across {{metrics.length}} metric(s)</p>
    </div>
    <button type="button" class="add-btn" onclick={{addSample}}>Add Metric</button>
  </header>

  <div class="metric-grid">
    {{#each metrics as item (item.id)}}
      <article class="metric-card" data-alert={{item.value >= item.threshold}}>
        <span class="m-label">{{item.label}}</span>
        <strong class="m-val">{{item.value}}{{item.unit}}</strong>
        <small class="m-thresh">Threshold: {{item.threshold}}{{item.unit}}</small>
      </article>
    {{:else}}
      <p class="empty-msg">No telemetry cards loaded yet.</p>
    {{/each}}
  </div>
</section>

<style>
  .telemetry {{
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 12px;
    background: oklch(0.15 0.02 {hue});
    color: oklch(0.96 0.01 {hue});
    border: 1px solid oklch(0.30 0.04 {hue});
  }}
  .tel-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
  }}
  h2,
  .summary,
  .empty-msg {{
    margin: 0;
  }}
  .summary {{
    font-size: 0.88rem;
    color: oklch(0.75 0.03 {hue});
  }}
  .add-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: none;
    background: oklch(0.62 0.16 {hue});
    color: oklch(0.12 0.02 {hue});
    font-weight: 700;
    cursor: pointer;
  }}
  .metric-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
    gap: 0.75rem;
  }}
  .metric-card {{
    display: grid;
    gap: 0.3rem;
    padding: 0.95rem;
    border-radius: 10px;
    background: oklch(0.21 0.02 {hue});
    border: 1px solid oklch(0.35 0.04 {hue});
  }}
  .metric-card[data-alert='true'] {{
    border-color: oklch(0.66 0.20 25);
  }}
  .m-label {{
    font-size: 0.85rem;
    color: oklch(0.78 0.03 {hue});
  }}
  .m-val {{
    font-size: 1.45rem;
  }}
  .m-thresh {{
    font-size: 0.78rem;
    color: oklch(0.70 0.03 {hue});
  }}
</style>"""
        else:
            prompt = (
                f"Create a Svelte 5.61 preferences drawer `{comp}.svelte` in strict TypeScript tracking "
                f"`compactDensity`, `highContrast`, and `region` in `$state`, deriving a `dirty` boolean "
                f"against defaults, providing a reset button disabled when clean, and styling with scoped OKLCH CSS."
            )
            cot = (
                f"Building `{comp}.svelte` with clean `$state` preferences and `$derived` dirty tracking.\n"
                f"- Use `bind:checked` on native `<input type=\"checkbox\">` inside `<label>` wrappers and `bind:value` on `<select>`.\n"
                f"- Disable the Reset and Save buttons using standard `disabled={{!dirty}}` (never invalid `bind:disabled`).\n"
                f"- Provide a `role=\"status\"` confirmation banner, `>= 44px` interactive tap targets, and scoped OKLCH CSS "
                f"with zero unused selectors or Tailwind utilities."
            )
            code = f"""<script lang="ts">
  export interface Prefs {{
    compactDensity: boolean;
    highContrast: boolean;
    region: string;
  }}

  interface Props {{
    onSave?: (prefs: Prefs) => void;
  }}

  const DEFAULTS: Prefs = {{
    compactDensity: false,
    highContrast: false,
    region: 'us-east',
  }};

  let {{ onSave }}: Props = $props();

  let compactDensity = $state(DEFAULTS.compactDensity);
  let highContrast = $state(DEFAULTS.highContrast);
  let region = $state(DEFAULTS.region);
  let savedMessage = $state('');

  let dirty = $derived(
    compactDensity !== DEFAULTS.compactDensity ||
      highContrast !== DEFAULTS.highContrast ||
      region !== DEFAULTS.region
  );

  function resetPrefs(): void {{
    compactDensity = DEFAULTS.compactDensity;
    highContrast = DEFAULTS.highContrast;
    region = DEFAULTS.region;
    savedMessage = '';
  }}

  function savePrefs(): void {{
    onSave?.({{ compactDensity, highContrast, region }});
    savedMessage = 'Preferences saved.';
  }}
</script>

<aside class="drawer" aria-label="Preferences">
  <header class="dr-head">
    <h2>Preferences</h2>
    {{#if dirty}}
      <span class="dirty-tag">Unsaved</span>
    {{/if}}
  </header>

  <label class="toggle-row">
    <input type="checkbox" bind:checked={{compactDensity}} />
    <span>Compact density</span>
  </label>

  <label class="toggle-row">
    <input type="checkbox" bind:checked={{highContrast}} />
    <span>High contrast palette</span>
  </label>

  <label class="select-row">
    <span>Default Region</span>
    <select bind:value={{region}}>
      <option value="us-east">US East</option>
      <option value="eu-west">EU West</option>
      <option value="ap-south">AP South</option>
    </select>
  </label>

  <div class="dr-actions">
    <button type="button" class="btn-reset" disabled={{!dirty}} onclick={{resetPrefs}}>Reset</button>
    <button type="button" class="btn-save" disabled={{!dirty}} onclick={{savePrefs}}>Save</button>
  </div>

  {{#if savedMessage}}
    <p class="saved-note" role="status">{{savedMessage}}</p>
  {{/if}}
</aside>

<style>
  .drawer {{
    display: grid;
    gap: 0.9rem;
    padding: 1.25rem;
    border-radius: 12px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    color: oklch(0.18 0.02 {hue});
    max-width: 380px;
  }}
  .dr-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  h2 {{
    margin: 0;
    font-size: 1.1rem;
  }}
  .dirty-tag {{
    padding: 0.15rem 0.55rem;
    border-radius: 999px;
    background: oklch(0.91 0.08 75);
    font-size: 0.78rem;
    font-weight: 700;
  }}
  .toggle-row {{
    min-height: 44px;
    display: flex;
    align-items: center;
    gap: 0.65rem;
    cursor: pointer;
  }}
  .select-row {{
    display: grid;
    gap: 0.35rem;
    font-weight: 600;
    font-size: 0.9rem;
  }}
  .select-row select {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 8px;
    border: 1px solid oklch(0.75 0.03 {hue});
    background: oklch(1 0 0);
    color: inherit;
  }}
  .dr-actions {{
    display: flex;
    justify-content: flex-end;
    gap: 0.6rem;
  }}
  .btn-reset,
  .btn-save {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    font-weight: 600;
    cursor: pointer;
  }}
  .btn-reset {{
    background: transparent;
    border: 1px solid oklch(0.74 0.03 {hue});
    color: inherit;
  }}
  .btn-save {{
    background: oklch(0.50 0.17 {hue});
    color: oklch(0.99 0.004 {hue});
    border: none;
  }}
  .btn-reset:disabled,
  .btn-save:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
  .saved-note {{
    margin: 0;
    font-size: 0.88rem;
    color: oklch(0.40 0.12 155);
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_{kind}_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    # --- Arch 12: Accessible custom ARIA `role="slider"` controls with full aria-valuenow/min/max + keyboard (8 rows) ---
    slider_specs = [
        ("GainSlider", "Master Audio Gain", -24, 12, 0, 1, "dB", 205),
        ("ExposureSlider", "Exposure Compensation", -30, 30, 0, 5, "EV/10", 52),
        ("ZoomSlider", "Viewport Zoom Level", 25, 400, 100, 25, "%", 260),
        ("OpacitySlider", "Layer Opacity", 0, 100, 80, 5, "%", 170),
        ("TempSlider", "Thermostat Setpoint", 16, 30, 21, 1, "°C", 32),
        ("BitrateSlider", "Stream Bitrate Cap", 500, 8000, 3500, 250, "kbps", 290),
        ("ContrastSlider", "Display Contrast Ratio", 50, 200, 100, 10, "%", 145),
        ("SpeedSlider", "Playback Rate", 50, 200, 100, 10, "%", 18),
    ]
    for s_i, (comp, label, vmin, vmax, vdef, step, unit, hue) in enumerate(slider_specs):
        prompt = (
            f"Build a zero-warning Svelte 5.61 TypeScript accessible custom slider `{comp}.svelte` for `{label}` "
            f"(`{vmin}..{vmax} {unit}`). Use `role=\"slider\"` with all required ARIA properties (`aria-valuenow`, "
            f"`aria-valuemin`, `aria-valuemax`, `aria-valuetext`, `aria-label`), `tabindex=\"0\"`, keyboard navigation "
            f"(`ArrowLeft`/`ArrowRight`/`Home`/`End`/`PageUp`/`PageDown`), prop-override `$derived` state (no "
            f"`state_referenced_locally`), and scoped OKLCH CSS."
        )
        cot = (
            f"Implementing `{comp}.svelte` with complete WAI-ARIA slider semantics and zero Svelte 5 warnings.\n"
            f"- Any element with `role=\"slider\"` MUST declare `aria-valuenow`, `aria-valuemin`, and `aria-valuemax` "
            f"plus `tabindex=\"0\"` and an accessible `aria-label` so `a11y_role_has_required_aria_props` and keyboard "
            f"interaction checks pass.\n"
            f"- Avoid `state_referenced_locally` by storing `overrideVal = $state<number | null>(null)` and deriving "
            f"`currentVal = $derived(overrideVal ?? initialValue)`.\n"
            f"- Support pointer click on the track, keyboard arrows/Home/End/PageUp/PageDown, and a Reset button."
        )
        code = f"""<script lang="ts">
  interface Props {{
    label?: string;
    initialValue?: number;
    min?: number;
    max?: number;
    step?: number;
    onchange?: (value: number) => void;
  }}

  let {{
    label = '{label}',
    initialValue = {vdef},
    min = {vmin},
    max = {vmax},
    step = {step},
    onchange,
  }}: Props = $props();

  let overrideVal = $state<number | null>(null);
  let trackEl = $state<HTMLDivElement | null>(null);

  let currentVal = $derived(overrideVal ?? initialValue);
  let pct = $derived(max > min ? ((currentVal - min) / (max - min)) * 100 : 0);

  function commit(next: number): void {{
    const snapped = Math.round(next / step) * step;
    const clamped = Math.min(max, Math.max(min, snapped));
    overrideVal = clamped;
    onchange?.(clamped);
  }}

  function handleKeydown(ev: KeyboardEvent): void {{
    const bigStep = step * 5;
    if (ev.key === 'ArrowRight' || ev.key === 'ArrowUp') {{
      ev.preventDefault();
      commit(currentVal + step);
    }} else if (ev.key === 'ArrowLeft' || ev.key === 'ArrowDown') {{
      ev.preventDefault();
      commit(currentVal - step);
    }} else if (ev.key === 'PageUp') {{
      ev.preventDefault();
      commit(currentVal + bigStep);
    }} else if (ev.key === 'PageDown') {{
      ev.preventDefault();
      commit(currentVal - bigStep);
    }} else if (ev.key === 'Home') {{
      ev.preventDefault();
      commit(min);
    }} else if (ev.key === 'End') {{
      ev.preventDefault();
      commit(max);
    }}
  }}

  function handlePointerDown(ev: PointerEvent): void {{
    if (!trackEl) return;
    const rect = trackEl.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (ev.clientX - rect.left) / Math.max(1, rect.width)));
    commit(min + ratio * (max - min));
  }}
</script>

<section class="slider-card" aria-label="{{label}}">
  <header class="slider-head">
    <span class="slider-title">{{label}}</span>
    <output class="slider-readout">{{currentVal}} {unit}</output>
  </header>

  <div
    bind:this={{trackEl}}
    class="slider-track"
    role="slider"
    tabindex="0"
    aria-label="{{label}}"
    aria-valuemin={{min}}
    aria-valuemax={{max}}
    aria-valuenow={{currentVal}}
    aria-valuetext="{{currentVal}} {unit}"
    onkeydown={{handleKeydown}}
    onpointerdown={{handlePointerDown}}
  >
    <div class="slider-fill" style="width: {{pct}}%"></div>
    <span class="slider-thumb" style="left: {{pct}}%"></span>
  </div>

  <div class="slider-foot">
    <span>{{min}} {unit}</span>
    <button
      type="button"
      class="reset-btn"
      disabled={{overrideVal === null}}
      onclick={{() => {{ overrideVal = null; onchange?.(initialValue); }}}}
    >
      Reset
    </button>
    <span>{{max}} {unit}</span>
  </div>
</section>

<style>
  .slider-card {{
    display: grid;
    gap: 0.75rem;
    padding: 1.15rem;
    border-radius: 12px;
    background: oklch(0.98 0.008 {hue});
    color: oklch(0.18 0.02 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    max-width: 420px;
  }}
  .slider-head,
  .slider-foot {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }}
  .slider-title {{
    font-weight: 600;
    font-size: 0.95rem;
  }}
  .slider-readout {{
    font-variant-numeric: tabular-nums;
    font-weight: 700;
    color: oklch(0.42 0.16 {hue});
  }}
  .slider-track {{
    position: relative;
    height: 12px;
    border-radius: 999px;
    background: oklch(0.88 0.02 {hue});
    cursor: pointer;
    outline: none;
  }}
  .slider-track:focus-visible {{
    box-shadow: 0 0 0 3px oklch(0.62 0.18 {hue} / 0.45);
  }}
  .slider-fill {{
    height: 100%;
    border-radius: 999px;
    background: oklch(0.52 0.17 {hue});
  }}
  .slider-thumb {{
    position: absolute;
    top: 50%;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: oklch(1 0 0);
    border: 2px solid oklch(0.46 0.17 {hue});
    transform: translate(-50%, -50%);
    pointer-events: none;
  }}
  .reset-btn {{
    min-height: 36px;
    padding: 0 0.75rem;
    border-radius: 8px;
    border: 1px solid oklch(0.75 0.03 {hue});
    background: transparent;
    color: inherit;
    font-weight: 600;
    cursor: pointer;
  }}
  .reset-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}
</style>"""
        rows.append({
            "id": f"v1_2_sv5_slider_{idx:03d}_{comp.lower()}",
            "pool": "v1_2_svelte5_0warn",
            "domain": "core_stack",
            "mode": "think",
            "messages": _msgs(_sys(idx), prompt, cot, f"```svelte\n{code}\n```"),
        })
        idx += 1

    return rows  # 132 + 8 = 140 rows!


def generate_v1_2_svelte_sk35_pack() -> list[dict[str, Any]]:
    """Return 112 SvelteKit 3.5.3 rows + 140 Svelte 5.61 zero-warning rows (252 full-CoT rows)."""
    return _build_sk35_pack() + _build_svelte5_pack()


if __name__ == "__main__":
    pack = generate_v1_2_svelte_sk35_pack()
    from collections import Counter
    sk_unprompted = sum(
        1 for r in pack
        if r["pool"] == "v1_2_sk35_ts"
        and "$app/server" in r["messages"][-1]["content"]
        and "$app/server" not in r["messages"][-2]["content"]
    )
    print("Generated v1.2 Svelte/SK35:", len(pack), dict(Counter(r["pool"] for r in pack)))
    print("Unprompted $app/server rows:", sk_unprompted)
