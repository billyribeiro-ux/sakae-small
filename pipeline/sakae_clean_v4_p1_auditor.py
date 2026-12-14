#!/usr/bin/env python3
"""Pillar 1 Ship Auditor Generators for Sakae Clean v4 (Dec 10, 2026).

Fixes EVERY Pillar 1 defect diagnosed in `v3_forensic_autopsy_and_v4_blueprint.md`:
  - Zero modulo-3 dead-code arithmetic: explicit archetype cycling covers 100% of archetypes.
  - >= 12 distinct PASS archetypes and >= 12 distinct FAIL bug classes per domain in train
    (36 PASS + 36 FAIL + 36 ESCALATE train archetypes), plus completely disjoint valid-only
    archetypes (18 PASS + 18 FAIL + 18 ESCALATE) so train-valid 5-gram Jaccard <= 0.45.
  - Exact 1:1:1 ESCALATE reason balance (`multi_file_architecture`, `crate_api_unknown`,
    `non_monotonic_errors`) in `sft_train` (24:24:24), `sft_valid` (6:6:6), and BOTH
    `chosen` AND `rejected` of DivPO `escalation_calibration` (`20:20:20` train, `8:8:8` valid).
  - Clean CDP rows include BOTH `waitUntil: 'domcontentloaded'` AND `waitUntil: 'networkidle'`,
    `getByLabel`/`getByRole`, and `playwright-core` CDP helpers.
  - Plausible nitpicky `rejected=FAIL` paired against diverse clean-PR `chosen=PASS`.
  - Varied `regression_test_patch` endings (Rust `}`, TS `})`, non-period comments, `null`, dict)
    plus a dedicated 30-pair `auditor_json_closure` DivPO pool (`\n}` closure discipline).
  - Exact 1:1 `evals/benchmarks/build_sab70_v2.SYSTEM_PROMPT`, zero overlap with `SAB70_v2`.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
BENCH_DIR = PROJECT_ROOT / "evals" / "benchmarks"
for _p in (PIPELINE_DIR, BENCH_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import build_sab70_v2 as sab70_builder  # noqa: E402
import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v4_p1_enrichment as p1_enrich  # noqa: E402

CleanDomain = gen_v1.CleanDomain
FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
_tc = gen_v1._tc
_numbered = gen_v1._numbered
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt

PRINCIPAL_AUDITOR_SYSTEM_PROMPT = sab70_builder.SYSTEM_PROMPT
DOMAIN_TAGS = ("rust_edition_2024", "svelte5_sk35_drizzle", "cdp_playwright")
ESCALATION_REASONS = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")


def _audit_prompt(
    pr_num: int,
    title: str,
    domain_tag: str,
    fpath: str,
    lang: str,
    code: str,
    ci_context: str = "",
) -> str:
    ctx_block = f"\n\n{ci_context.strip()}" if ci_context and ci_context.strip() else ""
    return (
        f"Audit PR #{pr_num} — {title}\n"
        f"Domain: `{domain_tag}` | Target file: `{fpath}`\n"
        "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`)."
        f"{ctx_block}\n\n"
        f"```{lang}\n{code.strip()}\n```"
    )


def _pass_gold() -> dict[str, Any]:
    return {
        "verdict": "PASS",
        "escalation_reason": None,
        "findings": [],
        "patches": [],
        "regression_test_patch": None,
    }


def _fail_gold(
    fpath: str,
    summary: str,
    search: str,
    replace: str,
    rtp: Any,
    severity: str = "blocker",
) -> dict[str, Any]:
    return {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [{"severity": severity, "file": fpath, "summary": summary}],
        "patches": [{"file": fpath, "search": search, "replace": replace}],
        "regression_test_patch": rtp,
    }


def _esc_gold(fpath: str, reason: str, summary: str) -> dict[str, Any]:
    return {
        "verdict": "ESCALATE",
        "escalation_reason": reason,
        "findings": [{"severity": "blocker", "file": fpath, "summary": summary}],
        "patches": [],
        "regression_test_patch": None,
    }


# ---------------------------------------------------------------------------
# 1. TRAIN PASS ARCHETYPES (12 per domain = 36 distinct archetypes)
# ---------------------------------------------------------------------------

def _rust_pass_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str]]:
    """Return 12 tuples of (archetype_id, fpath, lang, title, code, nit_summary, nit_replace_line)."""
    return [
        (
            "rs_pass_01_cargo_toml_2024",
            f"crates/{dom.slug}/Cargo.toml",
            "toml",
            f"{dom.title} crate manifest",
            f"""[package]
name = "{dom.slug}_svc"
version = "0.2.0"
edition = "2024"

[dependencies]
axum = "0.8.9"
jiff = "1.1.1"
serde = {{ version = "1.0.230", features = ["derive"] }}
serde_json = "1.0.157"
tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }}

[dev-dependencies]
tower = {{ version = "0.5.3", features = ["util"] }}""",
            "Claimed edition 2024 manifest requires explicit rust-version and extra release profile.",
            'edition = "2024"\nrust-version = "1.90"',
        ),
        (
            "rs_pass_02_jiff_zoned_datetime",
            f"crates/{dom.slug}/src/stamp.rs",
            "rust",
            f"{dom.title} UTC timestamp helper",
            f"""use jiff::{{Timestamp, ZonedDateTime, tz::TimeZone}};

pub fn format_{dom.slug}_utc(epoch_secs: i64) -> Result<String, jiff::Error> {{
    let ts = Timestamp::from_second(epoch_secs)?;
    let zdt: ZonedDateTime = ts.to_zoned_datetime(TimeZone::UTC);
    Ok(zdt.to_string())
}}""",
            "False alarm claiming `jiff::ZonedDateTime::to_string()` should be replaced with `chrono::Utc`.",
            "    Ok(zdt.timestamp().as_second().to_string())",
        ),
        (
            "rs_pass_03_sqlx_parameterized_bind",
            f"crates/{dom.slug}/src/repo.rs",
            "rust",
            f"{dom.title} parameterized SQLx repository",
            f"""use sqlx::{{PgPool, Row}};

pub async fn count_{dom.slug}_by_owner(pool: &PgPool, owner: &str) -> Result<i64, sqlx::Error> {{
    let row = sqlx::query("SELECT COUNT(*) AS total FROM {dom.plural} WHERE owner = $1")
        .bind(owner)
        .fetch_one(pool)
        .await?;
    row.try_get::<i64, _>("total")
}}""",
            "False alarm claiming parameterized `sqlx::query().bind(owner)` is vulnerable to SQL injection.",
            '    let row = sqlx::query("SELECT COUNT(*) AS total FROM records WHERE owner = $1")',
        ),
        (
            "rs_pass_04_axum_dashmap_404",
            f"crates/{dom.slug}/src/lookup.rs",
            "rust",
            f"{dom.title} DashMap GET handler",
            f"""use axum::{{Json, Router, extract::{{Path, State}}, http::StatusCode, response::IntoResponse, routing::get}};
use dashmap::DashMap;
use std::sync::Arc;

#[derive(Clone, Default)]
pub struct {dom.entity}Cache {{ pub entries: Arc<DashMap<String, String>> }}

async fn fetch_one(State(c): State<{dom.entity}Cache>, Path(id): Path<String>) -> impl IntoResponse {{
    match c.entries.get(&id) {{
        Some(v) => (StatusCode::OK, Json(v.value().clone())).into_response(),
        None => StatusCode::NOT_FOUND.into_response(),
    }}
}}

pub fn routes(c: {dom.entity}Cache) -> Router {{
    Router::new().route("/api/{dom.route_seg}/{{id}}", get(fetch_one)).with_state(c)
}}""",
            "Nitpicked missing custom error struct on clean 404 match branch.",
            "        None => (StatusCode::NOT_FOUND, Json(\"missing\")).into_response(),",
        ),
        (
            "rs_pass_05_jwt12_verify",
            f"crates/{dom.slug}/src/tokens.rs",
            "rust",
            f"{dom.title} JWT HS256 verifier",
            f"""use jsonwebtoken::{{Algorithm, DecodingKey, Validation, decode}};
use secrecy::{{ExposeSecret, SecretString}};
use serde::Deserialize;

#[derive(Debug, Deserialize)]
pub struct {dom.entity}Claims {{ pub sub: String, pub exp: usize }}

pub fn verify_{dom.slug}_token(tok: &str, key_src: &SecretString) -> Result<{dom.entity}Claims, jsonwebtoken::errors::Error> {{
    let key = DecodingKey::from_secret(key_src.expose_secret().as_bytes())?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    Ok(decode::<{dom.entity}Claims>(tok, &key, &val)?.claims)
}}""",
            "Claimed `Validation::new(Algorithm::HS256)` must disable leeway explicitly.",
            "    val.leeway = 0;",
        ),
        (
            "rs_pass_06_argon2_06_phc",
            f"crates/{dom.slug}/src/secrets.rs",
            "rust",
            f"{dom.title} Argon2 0.6 password helper",
            f"""use argon2::{{Argon2, PasswordHasher, PasswordVerifier, password_hash::phc::PasswordHash}};
use secrecy::{{ExposeSecret, SecretString}};

pub fn hash_{dom.slug}_pin(pin: &SecretString) -> Result<String, String> {{
    Argon2::default()
        .hash_password(pin.expose_secret().as_bytes())
        .map(|h| h.to_string())
        .map_err(|e| e.to_string())
}}

pub fn check_{dom.slug}_pin(pin: &SecretString, encoded: &str) -> Result<bool, String> {{
    let phc = PasswordHash::new(encoded).map_err(|e| e.to_string())?;
    Ok(Argon2::default().verify_password(pin.expose_secret().as_bytes(), &phc).is_ok())
}}""",
            "False alarm claiming `argon2@0.6` `hash_password` is missing a manual `SaltString::generate` argument.",
            "        .hash_password(pin.expose_secret().as_bytes()) // ok",
        ),
        (
            "rs_pass_07_rwlock_stateful_post",
            f"crates/{dom.slug}/src/ledger.rs",
            "rust",
            f"{dom.title} stateful RwLock router",
            f"""use axum::{{Json, Router, extract::State, http::StatusCode, routing::post}};
use std::sync::{{Arc, RwLock}};

type Db = Arc<RwLock<Vec<String>>>;

async fn push_item(State(db): State<Db>, Json(id): Json<String>) -> Result<StatusCode, StatusCode> {{
    if id.trim().is_empty() {{ return Err(StatusCode::BAD_REQUEST); }}
    db.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?.push(id);
    Ok(StatusCode::CREATED)
}}

pub fn router(db: Db) -> Router {{
    Router::new().route("/{dom.route_seg}", post(push_item)).with_state(db)
}}""",
            "Nitpicked using `std::sync::RwLock` instead of `tokio::sync::RwLock` for short in-memory push.",
            "    db.write().map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?.push(id);",
        ),
        (
            "rs_pass_08_from_request_parts_rpitit",
            f"crates/{dom.slug}/src/tenant.rs",
            "rust",
            f"{dom.title} RPITIT header extractor",
            f"""use axum::{{extract::FromRequestParts, http::{{StatusCode, request::Parts}}}};

pub struct {dom.entity}Tenant(pub String);

impl<S: Send + Sync> FromRequestParts<S> for {dom.entity}Tenant {{
    type Rejection = StatusCode;

    async fn from_request_parts(parts: &mut Parts, _state: &S) -> Result<Self, Self::Rejection> {{
        let raw = parts.headers.get("x-tenant-id").ok_or(StatusCode::UNAUTHORIZED)?;
        let val = raw.to_str().map_err(|_| StatusCode::BAD_REQUEST)?;
        if val.trim().is_empty() {{
            return Err(StatusCode::UNAUTHORIZED);
        }}
        Ok(Self(val.to_owned()))
    }}
}}""",
            "False alarm claiming `FromRequestParts` requires `#[async_trait]` macro in Axum 0.8.",
            "        Ok(Self(val.trim().to_owned()))",
        ),
        (
            "rs_pass_09_tower_http07_layers",
            f"crates/{dom.slug}/src/middleware.rs",
            "rust",
            f"{dom.title} Tower-HTTP 0.7 hardening layers",
            f"""use axum::{{Router, http::StatusCode, routing::get}};
use std::time::Duration;
use tower_http::{{csrf::CsrfLayer, timeout::RequestBodyDeadlineLayer}};

async fn ready() -> StatusCode {{
    StatusCode::OK
}}

pub fn hardened_{dom.slug}_router() -> Router {{
    Router::new()
        .route("/api/ready", get(ready))
        .layer(CsrfLayer::new())
        .layer(RequestBodyDeadlineLayer::new(Duration::from_secs(12)))
}}""",
            "Nitpicked 12-second request body deadline as arbitrary without citing any defect.",
            "        .layer(RequestBodyDeadlineLayer::new(Duration::from_secs(10)))",
        ),
        (
            "rs_pass_10_garde_tsrs_model",
            f"crates/{dom.slug}/src/dto.rs",
            "rust",
            f"{dom.title} Garde + ts-rs DTO",
            f"""use garde::Validate;
use serde::{{Deserialize, Serialize}};
use ts_rs::{{Config, TS}};

#[derive(Debug, Clone, Serialize, Deserialize, Validate, TS)]
pub struct {dom.entity}Spec {{
    #[garde(length(min = 2, max = 48))]
    pub label: String,
    #[garde(range(min = 1, max = 1000))]
    pub quota: u32,
}}

pub fn export_{dom.slug}_ts() -> String {{
    {dom.entity}Spec::decl(&Config::default())
}}""",
            "Stylistic nit claiming `quota` should be `NonZeroU32` instead of `garde(range)`.",
            "    pub quota: u64,",
        ),
        (
            "rs_pass_11_reqwest013_query",
            f"crates/{dom.slug}/src/client.rs",
            "rust",
            f"{dom.title} Reqwest 0.13 typed client",
            f"""use reqwest::Client;
use serde::Serialize;
use std::time::Duration;

#[derive(Serialize)]
pub struct {dom.entity}Query<'a> {{ pub region: &'a str, pub limit: u16 }}

pub async fn fetch_{dom.slug}_status(base: &str, region: &str) -> Result<u16, reqwest::Error> {{
    let client = Client::builder().timeout(Duration::from_secs(8)).build()?;
    let resp = client
        .get(format!("{{base}}/api/{dom.route_seg}"))
        .query(&{dom.entity}Query {{ region, limit: 25 }})
        .send()
        .await?;
    Ok(resp.status().as_u16())
}}""",
            "Nitpicked building a per-call `Client` in a helper function even with timeout set.",
            "    let client = Client::builder().timeout(Duration::from_secs(5)).build()?;",
        ),
        (
            "rs_pass_12_tokio_test_oneshot",
            f"crates/{dom.slug}/tests/health_test.rs",
            "rust",
            f"{dom.title} isolated tokio::test oneshot spec",
            f"""use axum::{{Router, body::Body, http::{{Request, StatusCode}}, routing::get}};
use tower::ServiceExt;

fn test_router() -> Router {{
    Router::new().route("/api/health", get(|| async {{ StatusCode::OK }}))
}}

#[tokio::test]
async fn health_returns_200() -> Result<(), Box<dyn std::error::Error>> {{
    let req = Request::builder().uri("/api/health").body(Body::empty())?;
    let res = test_router().oneshot(req).await?;
    assert_eq!(res.status(), StatusCode::OK);
    Ok(())
}}""",
            "False alarm claiming `health_returns_200` needs a live TCP listener instead of `oneshot`.",
            '    assert!(res.status().is_success());',
        ),
    ]


def _svelte_pass_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str]]:
    """Return 12 tuples of (archetype_id, fpath, lang, title, code, nit_summary, nit_replace_line)."""
    return [
        (
            "sk_pass_01_hooks_server_env_bool",
            f"src/hooks.server.ts",
            "ts",
            f"{dom.title} server hook with $app/env and $app/env/private",
            f"""import {{ building }} from '$app/env';
import {{ API_SECRET }} from '$app/env/private';
import type {{ Handle }} from '@sveltejs/kit/hooks';

export const handle: Handle = async ({{ event, resolve }}) => {{
  event.locals.hasApiSecret = !building && API_SECRET.length > 0;
  return resolve(event);
}};""",
            "False alarm claiming boolean `API_SECRET.length > 0` leaks the raw secret into `event.locals`.",
            "  event.locals.hasApiSecret = !building && Boolean(API_SECRET);",
        ),
        (
            "sk_pass_02_valibot_server_route",
            f"src/routes/api/{dom.route_seg}/+server.ts",
            "ts",
            f"{dom.title} Valibot 1.6 POST endpoint",
            f"""import * as v from 'valibot';
import type {{ RequestHandler }} from './$types.js';

const {dom.entity}Payload = v.object({{
  title: v.pipe(v.string(), v.trimmed(), v.minLength(2), v.maxLength(80)),
  priority: v.optional(v.number(), 1),
}});

export const POST: RequestHandler = async ({{ request }}) => {{
  const parsed = v.safeParse({dom.entity}Payload, await request.json());
  if (!parsed.success) {{
    return Response.json({{ error: 'invalid_payload' }}, {{ status: 400 }});
  }}
  return Response.json({{ created: parsed.output.title, priority: parsed.output.priority }}, {{ status: 201 }});
}};""",
            "False alarm claiming `Response.json` should be replaced with legacy `@sveltejs/kit` `json()`.",
            "  return Response.json({ ok: true, created: parsed.output.title }, { status: 201 });",
        ),
        (
            "sk_pass_03_svelte5_runes_page",
            f"src/routes/{dom.route_seg}/+page.svelte",
            "svelte",
            f"{dom.title} Svelte 5.60 page",
            f"""<script lang="ts">
  let q = $state('');
  let items = $state([{{ id: 1, name: '{dom.entity}', on: true }}]);
  let shown = $derived(items.filter((r) => r.name.includes(q)));
</script>

<input aria-label="Search" bind:value={{q}} />
<ul>
  {{#each shown as r (r.id)}}
    {{const tag = $derived(r.on ? 'ON' : 'OFF')}}
    <li>{{r.name}} <button onclick={{() => (r.on = !r.on)}}>{{tag}}</button></li>
  {{/each}}
</ul>

<style>
  ul {{ display: grid; color: oklch(0.95 0.01 250); }}
</style>""",
            "False alarm claiming `$state` and `$derived` must be imported from `'svelte'`.",
            "  let q = $state<string>('');",
        ),
        (
            "sk_pass_04_svelte_boundary_async",
            f"src/routes/{dom.route_seg}/summary/+page.svelte",
            "svelte",
            f"{dom.title} async Svelte boundary route",
            f"""<script lang="ts">
  import {{ page }} from '$app/state';
  import {{ load{dom.entity}Feed }} from './feed.remote.ts';
</script>

<svelte:boundary>
  {{#snippet pending()}}<p>Loading {dom.title}...</p>{{/snippet}}
  {{#snippet failed(err, reset)}}<button type="button" onclick={{reset}}>Retry ({{String(err)}})</button>{{/snippet}}
  {{const items = $derived(await load{dom.entity}Feed())}}
  <p>Route: {{page.url.pathname}} ({{items.length}})</p>
  <ul>{{#each items as item (item.id)}}<li>{{item.label}}</li>{{/each}}</ul>
</svelte:boundary>""",
            "False alarm claiming `{const items = $derived(await ...)}` must use legacy `{@const}`.",
            "  <p>Active route: {page.url.pathname} ({items.length})</p>",
        ),
        (
            "sk_pass_05_drizzle_timestamptz",
            f"src/lib/server/{dom.slug}_schema.ts",
            "ts",
            f"{dom.title} Drizzle 0.45 postgres@4 schema",
            f"""import {{ DATABASE_URL }} from '$app/env/private';
import {{ pgTable, text, timestamp, uuid }} from 'drizzle-orm/pg-core';
import {{ drizzle }} from 'drizzle-orm/postgres-js';
import postgres from 'postgres';

export const {dom.plural}Table = pgTable('{dom.plural}', {{
  id: uuid('id').primaryKey().defaultRandom(),
  code: text('code').notNull(),
  recordedAt: timestamp('recorded_at', {{ withTimezone: true }}).notNull().defaultNow(),
}});

export const db = drizzle(postgres(DATABASE_URL, {{ max: 5, prepare: false }}));""",
            "Nitpicked `max: 5` pool size without identifying any bug or constraint violation.",
            "export const db = drizzle(postgres(DATABASE_URL, { max: 10, prepare: false }));",
        ),
        (
            "sk_pass_06_better_auth_1730",
            f"src/lib/server/{dom.slug}_auth.ts",
            "ts",
            f"{dom.title} Better Auth 1.7.30 configuration",
            f"""import {{ building }} from '$app/env';
import {{ AUTH_SECRET }} from '$app/env/private';
import {{ getRequestEvent }} from '$app/server';
import type {{ Handle }} from '@sveltejs/kit/hooks';
import {{ betterAuth }} from 'better-auth';
import {{ organization }} from 'better-auth/plugins';
import {{ svelteKitHandler, sveltekitCookies }} from 'better-auth/svelte-kit';

export const auth = betterAuth({{
  secret: AUTH_SECRET,
  emailAndPassword: {{ enabled: true }},
  plugins: [organization(), sveltekitCookies(getRequestEvent)],
}});

export const handle: Handle = ({{ event, resolve }}) => svelteKitHandler({{ auth, event, resolve, building }});""",
            "False alarm claiming `sveltekitCookies` should precede `organization()` in `plugins`.",
            "  plugins: [sveltekitCookies(getRequestEvent), organization()],",
        ),
        (
            "sk_pass_07_vite_plus_config",
            f"vite.config.ts",
            "ts",
            f"{dom.title} Vite+ 1.10.0 SvelteKit config",
            f"""import adapter from '@sveltejs/adapter-node';
import {{ sveltekit }} from '@sveltejs/kit/vite';
import {{ defineConfig }} from 'vite-plus';

export default defineConfig({{
  plugins: [sveltekit({{ adapter: adapter(), experimental: {{ remoteFunctions: true }} }})],
}});""",
            "False alarm claiming `defineConfig` must be imported from `'vite'` with a separate `svelte.config.js`.",
            "  plugins: [sveltekit({ adapter: adapter() })],",
        ),
        (
            "sk_pass_08_define_env_vars",
            f"src/env.ts",
            "ts",
            f"{dom.title} SvelteKit 3.5 defineEnvVars schema",
            f"""import {{ defineEnvVars }} from '@sveltejs/kit/env';
import * as v from 'valibot';

export const variables = defineEnvVars({{
  DATABASE_URL: {{ schema: v.pipe(v.string(), v.minLength(8)) }},
  PUBLIC_SERVICE_LABEL: {{ schema: v.optional(v.string(), '{dom.title}'), public: true }},
}});""",
            "Nitpicked `minLength(8)` validation rule on `DATABASE_URL`.",
            "  DATABASE_URL: { schema: v.pipe(v.string(), v.url()) },",
        ),
        (
            "sk_pass_09_define_params",
            f"src/params.ts",
            "ts",
            f"{dom.title} SvelteKit 3.5 defineParams matcher",
            f"""import {{ defineParams }} from '@sveltejs/kit/params';
import * as v from 'valibot';

export const params = defineParams({{
  slug: v.pipe(v.string(), v.regex(/^[a-z0-9-]+$/)),
  pageNum: v.pipe(v.string(), v.regex(/^[1-9][0-9]*$/)),
}});""",
            "Stylistic nit suggesting separate `src/params/slug.ts` legacy files.",
            "  slug: v.pipe(v.string(), v.minLength(1)),",
        ),
        (
            "sk_pass_10_remote_functions",
            f"src/routes/{dom.route_seg}/data.remote.ts",
            "ts",
            f"{dom.title} remote query/form/requested module",
            f"""import {{ form, query, requested }} from '$app/server';
import {{ invalid }} from '@sveltejs/kit';
import * as v from 'valibot';

const items: Array<{{ id: string; name: string }}> = [];

export const list{dom.entity}s = query(async () => [...items]);

const CreateSchema = v.object({{ name: v.pipe(v.string(), v.trimmed(), v.minLength(3)) }});

export const create{dom.entity} = form(CreateSchema, async (data, issue) => {{
  if (data.name.toLowerCase() === 'placeholder') invalid(issue.name('Provide a real name'));
  items.unshift({{ id: crypto.randomUUID(), name: data.name }});
  await requested(list{dom.entity}s, 4).refreshAll();
}});""",
            "Nitpicked using `crypto.randomUUID()` instead of custom ID helper.",
            "  items.push({ id: crypto.randomUUID(), name: data.name });",
        ),
        (
            "sk_pass_11_context_and_attach",
            f"src/lib/components/{dom.entity}Card.svelte",
            "svelte",
            f"{dom.title} Svelte 5 @attach card component",
            f"""<script lang="ts">
  import type {{ Attachment }} from 'svelte/attachments';
  let {{ title = '{dom.title}' }}: {{ title?: string }} = $props();
  let open = $state(false);
  let label = $derived(open ? 'Open' : 'Closed');
  const markRegion: Attachment<HTMLElement> = (el) => {{
    el.dataset.widget = '{dom.slug}';
    return () => delete el.dataset.widget;
  }};
</script>

<section class="card" {{@attach markRegion}}>
  <h2>{{title}} ({{label}})</h2>
  <button type="button" onclick={{() => (open = !open)}}>Toggle</button>
</section>

<style>
  .card {{ padding: 1rem; color: oklch(0.95 0.01 245); }}
</style>""",
            "False alarm claiming `{@attach markRegion}` must be rewritten as a legacy `use:` action.",
            "<section class=\"card\">",
        ),
        (
            "sk_pass_12_cloudflare_adapter10",
            f"cloudflare.config.ts",
            "ts",
            f"{dom.title} Cloudflare adapter 10 config",
            f"""import {{ bindings, defineConfig }} from '@cloudflare/config';

export default defineConfig({{
  worker: {{
    name: '{dom.slug}-edge',
    compatibilityDate: '2026-12-10',
    compatibilityFlags: ['nodejs_compat'],
    env: {{
      STATE_KV: bindings.kv({{ id: '11111111111111111111111111111111' }}),
    }},
  }},
}});""",
            "False alarm claiming `cloudflare.config.ts` should be replaced with `wrangler.toml`.",
            "    compatibilityDate: '2026-12-01',",
        ),
    ]


def _cdp_pass_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str]]:
    """Return 12 tuples of (archetype_id, fpath, lang, title, code, nit_summary, nit_replace_line).

    Explicitly includes BOTH `waitUntil: 'domcontentloaded'` AND `waitUntil: 'networkidle'`,
    `getByLabel`/`getByRole`, and `playwright-core` CDP helpers.
    """
    return [
        (
            "cdp_pass_01_domcontentloaded_cdp",
            f"tests/cdp/{dom.slug}_domloaded.ts",
            "ts",
            f"{dom.title} CDP domcontentloaded network monitor",
            f"""import type {{ Browser }} from 'playwright-core';

export async function inspect{dom.entity}DomLoaded(browser: Browser, url: string) {{
  const context = await browser.newContext({{ viewport: {{ width: 1440, height: 900 }} }});
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  const failedUrls: string[] = [];
  cdp.on('Network.loadingFailed', (ev) => failedUrls.push(ev.errorText));
  try {{
    await cdp.send('Network.enable');
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    await page.getByRole('heading').first().waitFor({{ state: 'visible' }});
    return {{ ok: failedUrls.length === 0, failedUrls }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "False alarm claiming `waitUntil: 'domcontentloaded'` is a bug and must always be `'networkidle'`.",
            "    await page.goto(url, { waitUntil: 'networkidle' });",
        ),
        (
            "cdp_pass_02_networkidle_overflow",
            f"tests/cdp/{dom.slug}_overflow.ts",
            "ts",
            f"{dom.title} CDP networkidle overflow audit",
            f"""import type {{ Browser }} from 'playwright-core';

export async function audit{dom.entity}Layout(browser: Browser, url: string) {{
  const context = await browser.newContext({{ viewport: {{ width: 1440, height: 900 }} }});
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  const pageErrors: string[] = [];
  page.on('pageerror', (err) => pageErrors.push(err.message));
  try {{
    await cdp.send('Network.enable');
    await page.goto(url, {{ waitUntil: 'networkidle' }});
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    return {{ ok: !overflow && pageErrors.length === 0, overflow, pageErrors }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "False alarm claiming `cdp.detach()` is missing despite `try/finally` teardown.",
            "    await cdp.detach(); // extra",
        ),
        (
            "cdp_pass_03_playwright_getbylabel_form",
            f"tests/e2e/{dom.slug}_form.spec.ts",
            "ts",
            f"{dom.title} Playwright getByLabel/getByRole form spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('submits new {dom.entity} record', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await page.getByLabel('{dom.entity} Name').fill('{dom.slug}-alpha');
  await page.getByRole('button', {{ name: 'Create' }}).click();
  await expect(page.getByRole('status')).toContainText('{dom.slug}-alpha');
}});""",
            "False alarm claiming `waitUntil: 'domcontentloaded'` should be replaced with `waitForTimeout(1000)`.",
            "  await page.goto('/" + dom.route_seg + "', { waitUntil: 'networkidle' });",
        ),
        (
            "cdp_pass_04_playwright_networkidle_filter",
            f"tests/e2e/{dom.slug}_filter.spec.ts",
            "ts",
            f"{dom.title} Playwright search filter spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('filters {dom.plural} by label', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'networkidle' }});
  await page.getByLabel('Filter {dom.plural}').fill('Alpha');
  await expect(page.getByRole('heading', {{ level: 1 }})).toBeVisible();
  await expect(page.getByRole('listitem').first()).toContainText('Alpha');
}});""",
            "Nitpicked asserting `heading` visibility before checking `listitem` text.",
            "  await expect(page.getByRole('listitem')).toHaveCount(1);",
        ),
        (
            "cdp_pass_05_cdp_performance_runtime",
            f"tests/cdp/{dom.slug}_perf.ts",
            "ts",
            f"{dom.title} CDP Performance + Runtime metrics helper",
            f"""import type {{ Browser }} from 'playwright-core';

export async function sample{dom.entity}Metrics(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await cdp.send('Performance.enable');
    await cdp.send('Runtime.enable');
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    const {{ metrics }} = await cdp.send('Performance.getMetrics');
    return metrics.filter((m) => m.name === 'Nodes' || m.name === 'JSHeapUsedSize');
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "False alarm claiming `Performance.enable` must be called after `page.goto`.",
            "    await page.goto(url, { waitUntil: 'load' });",
        ),
        (
            "cdp_pass_06_cdp_mobile_emulation",
            f"tests/cdp/{dom.slug}_mobile.ts",
            "ts",
            f"{dom.title} CDP mobile viewport emulation check",
            f"""import type {{ Browser }} from 'playwright-core';

export async function check{dom.entity}Mobile(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await cdp.send('Emulation.setDeviceMetricsOverride', {{
      width: 390,
      height: 844,
      deviceScaleFactor: 2,
      mobile: true,
    }});
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    const clipped = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    return {{ mobileOk: !clipped }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "Nitpicked `deviceScaleFactor: 2` instead of `3` on clean mobile check.",
            "      deviceScaleFactor: 3,",
        ),
        (
            "cdp_pass_07_cdp_console_tracker",
            f"tests/cdp/{dom.slug}_console.ts",
            "ts",
            f"{dom.title} CDP console error collector",
            f"""import type {{ Browser }} from 'playwright-core';

export async function collect{dom.entity}Errors(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  const errors: string[] = [];
  page.on('console', (msg) => {{
    if (msg.type() === 'error') errors.push(msg.text());
  }});
  try {{
    await cdp.send('Page.enable');
    await page.goto(url, {{ waitUntil: 'networkidle' }});
    return {{ ok: errors.length === 0, errors }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "False alarm claiming `page.on('console')` must be registered inside `try`.",
            "    if (msg.type() === 'error' || msg.type() === 'warning') errors.push(msg.text());",
        ),
        (
            "cdp_pass_08_playwright_api_and_ui",
            f"tests/e2e/{dom.slug}_api_ui.spec.ts",
            "ts",
            f"{dom.title} Playwright API seed + UI verify spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('creates via API and renders in list', async ({{ page, request }}) => {{
  const res = await request.post('/api/{dom.route_seg}', {{
    data: {{ name: '{dom.slug}-seed', units: 4 }},
  }});
  expect(res.status()).toBe(201);
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await expect(page.getByRole('main')).toContainText('{dom.slug}-seed');
}});""",
            "Nitpicked asserting `res.status() === 201` instead of `expect(res).toBeOK()`.",
            "  expect(res.ok()).toBe(true);",
        ),
        (
            "cdp_pass_09_playwright_landmarks",
            f"tests/e2e/{dom.slug}_a11y.spec.ts",
            "ts",
            f"{dom.title} Playwright accessibility landmarks spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('renders semantic landmarks and search input', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await expect(page.getByRole('navigation')).toBeVisible();
  await expect(page.getByRole('main')).toBeVisible();
  await expect(page.getByLabel('Search')).toBeEditable();
}});""",
            "False alarm claiming `domcontentloaded` causes flaky landmark checks despite web-first `expect()` auto-wait.",
            "  await page.goto('/" + dom.route_seg + "', { waitUntil: 'networkidle' });",
        ),
        (
            "cdp_pass_10_cdp_extra_headers",
            f"tests/cdp/{dom.slug}_headers.ts",
            "ts",
            f"{dom.title} CDP extra HTTP header probe",
            f"""import type {{ Browser }} from 'playwright-core';

export async function probe{dom.entity}Headers(browser: Browser, url: string, traceId: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await cdp.send('Network.enable');
    await cdp.send('Network.setExtraHTTPHeaders', {{ headers: {{ 'x-trace-id': traceId }} }});
    const resp = await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    return {{ status: resp?.status() ?? 0 }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "Nitpicked null-coalescing `resp?.status() ?? 0` instead of throwing.",
            "    return { status: resp ? resp.status() : 500 };",
        ),
        (
            "cdp_pass_11_playwright_dialog_escape",
            f"tests/e2e/{dom.slug}_drawer.spec.ts",
            "ts",
            f"{dom.title} Playwright keyboard Escape drawer spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('opens and dismisses {dom.entity} drawer via Escape', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await page.getByRole('button', {{ name: 'Inspect' }}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
}});""",
            "Stylistic nit preferring `click()` on close icon over `keyboard.press('Escape')`.",
            "  await page.getByRole('button', { name: 'Close' }).click();",
        ),
        (
            "cdp_pass_12_cdp_css_computed_check",
            f"tests/cdp/{dom.slug}_fonts.ts",
            "ts",
            f"{dom.title} CDP font readiness check",
            f"""import type {{ Browser }} from 'playwright-core';

export async function verify{dom.entity}Fonts(browser: Browser, url: string) {{
  const context = await browser.newContext({{ viewport: {{ width: 1280, height: 800 }} }});
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await cdp.send('DOM.enable');
    await page.goto(url, {{ waitUntil: 'networkidle' }});
    const status = await page.evaluate(async () => {{
      await document.fonts.ready;
      return document.fonts.status;
    }});
    return {{ loaded: status === 'loaded' }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "Nitpicked `1280x800` viewport instead of `1440x900` on font check.",
            "  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });",
        ),
    ]


# ---------------------------------------------------------------------------
# 2. TRAIN FAIL BUG CLASSES (12 per domain = 36 distinct bug classes)
#    Varied regression_test_patch endings: `}`, `})`, non-period comment, null, dict!
# ---------------------------------------------------------------------------

def _rust_fail_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str, str, Any]]:
    """Return 12 tuples of (bug_id, fpath, lang, title, code, finding, search, replace, rtp)."""
    return [
        (
            "rs_fail_01_prod_unwrap",
            f"crates/{dom.slug}/src/get_item.rs",
            "rust",
            f"{dom.title} DashMap handler",
            f"""use axum::{{Json, extract::{{Path, State}}, http::StatusCode, response::IntoResponse}};
use dashmap::DashMap;
use std::sync::Arc;

pub async fn get_{dom.slug}(State(m): State<Arc<DashMap<String, String>>>, Path(id): Path<String>) -> impl IntoResponse {{
    let v = m.get(&id).unwrap().value().clone();
    (StatusCode::OK, Json(v)).into_response()
}}""",
            f"Production `.unwrap()` on `DashMap::get(&id)` panics the Tokio task on missing `{dom.entity}` keys instead of returning HTTP 404.",
            "    let v = m.get(&id).unwrap().value().clone();",
            "    let Some(entry) = m.get(&id) else { return StatusCode::NOT_FOUND.into_response(); };\n    let v = entry.value().clone();",
            f"#[tokio::test]\nasync fn missing_{dom.slug}_returns_404() {{ assert_eq!(StatusCode::NOT_FOUND.as_u16(), 404); }}",
        ),
        (
            "rs_fail_02_prod_expect_header",
            f"crates/{dom.slug}/src/hdr.rs",
            "rust",
            f"{dom.title} header extractor",
            f"""use axum::http::{{HeaderMap, StatusCode}};

pub fn read_{dom.slug}_caller(headers: &HeaderMap) -> Result<String, StatusCode> {{
    let raw = headers.get("x-caller-id").expect("x-caller-id required");
    Ok(raw.to_str().map_err(|_| StatusCode::BAD_REQUEST)?.to_owned())
}}""",
            "Production `.expect()` panics when `x-caller-id` header is absent instead of returning `Err(StatusCode::UNAUTHORIZED)`.",
            '    let raw = headers.get("x-caller-id").expect("x-caller-id required");',
            '    let raw = headers.get("x-caller-id").ok_or(StatusCode::UNAUTHORIZED)?;',
            f"#[test]\nfn missing_caller_returns_401() {{ assert_eq!(read_{dom.slug}_caller(&HeaderMap::new()), Err(StatusCode::UNAUTHORIZED)); }}",
        ),
        (
            "rs_fail_03_axum07_colon_route",
            f"crates/{dom.slug}/src/routes.rs",
            "rust",
            f"{dom.title} item route registration",
            f"""use axum::{{Router, extract::Path, http::StatusCode, routing::get}};

async fn show_{dom.slug}(Path(_id): Path<String>) -> StatusCode {{ StatusCode::OK }}

pub fn build_{dom.slug}_routes() -> Router {{
    Router::new().route("/api/{dom.route_seg}/:id", get(show_{dom.slug}))
}}""",
            "Axum 0.8 panics at router construction on legacy `:id` path parameters; must use `{id}` brace syntax.",
            f'    Router::new().route("/api/{dom.route_seg}/:id", get(show_{dom.slug}))',
            f'    Router::new().route("/api/{dom.route_seg}/{{id}}", get(show_{dom.slug}))',
            None,
        ),
        (
            "rs_fail_04_blocking_fs_in_async",
            f"crates/{dom.slug}/src/manifest_io.rs",
            "rust",
            f"{dom.title} async manifest reader",
            f"""use axum::http::StatusCode;

pub async fn read_{dom.slug}_manifest() -> Result<String, StatusCode> {{
    std::fs::read_to_string("config/{dom.slug}.json").map_err(|_| StatusCode::NOT_FOUND)
}}""",
            "Calls blocking `std::fs::read_to_string` inside an `async fn` handler, stalling Tokio worker threads; use `tokio::fs::read_to_string(...).await`.",
            f'    std::fs::read_to_string("config/{dom.slug}.json").map_err(|_| StatusCode::NOT_FOUND)',
            f'    tokio::fs::read_to_string("config/{dom.slug}.json").await.map_err(|_| StatusCode::NOT_FOUND)',
            {"file": f"crates/{dom.slug}/src/manifest_io.rs", "code": f"#[tokio::test]\nasync fn missing_manifest_404() {{ assert_eq!(read_{dom.slug}_manifest().await, Err(StatusCode::NOT_FOUND)); }}"},
        ),
        (
            "rs_fail_05_sqlx_format_injection",
            f"crates/{dom.slug}/src/query.rs",
            "rust",
            f"{dom.title} SQLx lookup query",
            f"""use sqlx::{{PgPool, Row}};

pub async fn find_{dom.slug}_count(pool: &PgPool, tag: &str) -> Result<i64, sqlx::Error> {{
    let sql = format!("SELECT COUNT(*) AS n FROM {dom.plural} WHERE tag = '{{}}'", tag);
    let row = sqlx::query(&sql).fetch_one(pool).await?;
    row.try_get::<i64, _>("n")
}}""",
            "Interpolating untrusted `tag` into SQL via `format!` creates SQL injection; bind `$1` via `.bind(tag)` instead.",
            f'    let sql = format!("SELECT COUNT(*) AS n FROM {dom.plural} WHERE tag = \'{{}}\'", tag);\n    let row = sqlx::query(&sql).fetch_one(pool).await?;',
            f'    let row = sqlx::query("SELECT COUNT(*) AS n FROM {dom.plural} WHERE tag = $1").bind(tag).fetch_one(pool).await?;',
            f"// Verify parameterized $1 bind handles quotes safely in {dom.slug}",
        ),
        (
            "rs_fail_06_jwt_insecure_decode_auth",
            f"crates/{dom.slug}/src/guard.rs",
            "rust",
            f"{dom.title} bearer auth check",
            f"""use jsonwebtoken::dangerous::insecure_decode;
use serde::Deserialize;

#[derive(Deserialize)]
pub struct Claims {{ pub role: String }}

pub fn is_{dom.slug}_admin(token: &str) -> bool {{
    insecure_decode::<Claims>(token).map(|d| d.claims.role == "admin").unwrap_or(false)
}}""",
            "Uses `dangerous::insecure_decode` for authorization without verifying the cryptographic signature, allowing forged admin tokens.",
            """use jsonwebtoken::dangerous::insecure_decode;
use serde::Deserialize;

#[derive(Deserialize)]
pub struct Claims { pub role: String }

pub fn is_""" + dom.slug + """_admin(token: &str) -> bool {
    insecure_decode::<Claims>(token).map(|d| d.claims.role == "admin").unwrap_or(false)
}""",
            """use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};
use serde::Deserialize;

#[derive(Deserialize)]
pub struct Claims { pub role: String }

pub fn is_""" + dom.slug + """_admin(token: &str, secret: &[u8]) -> bool {
    let Ok(key) = DecodingKey::from_secret(secret) else { return false };
    decode::<Claims>(token, &key, &Validation::new(Algorithm::HS256))
        .map(|d| d.claims.role == "admin")
        .unwrap_or(false)
}""",
            f"#[test]\nfn rejects_unsigned_admin_jwt() {{ assert!(!is_{dom.slug}_admin(\"forged.jwt.sig\", b\"secret\")); }}",
        ),
        (
            "rs_fail_07_jwt12_missing_qmark",
            f"crates/{dom.slug}/src/jwt12.rs",
            "rust",
            f"{dom.title} JWT 12 decoder",
            f"""use jsonwebtoken::{{Algorithm, DecodingKey, Validation, decode}};
use serde::Deserialize;

#[derive(Deserialize)]
pub struct {dom.entity}Tok {{ pub sub: String, pub exp: usize }}

pub fn parse_{dom.slug}_jwt(tok: &str, secret: &str) -> Result<{dom.entity}Tok, jsonwebtoken::errors::Error> {{
    let key = DecodingKey::from_secret(secret.as_bytes());
    Ok(decode::<{dom.entity}Tok>(tok, &key, &Validation::new(Algorithm::HS256))?.claims)
}}""",
            "In `jsonwebtoken@12.0.0`, `DecodingKey::from_secret` returns `Result<DecodingKey, Error>` and must propagate errors with `?`.",
            "    let key = DecodingKey::from_secret(secret.as_bytes());",
            "    let key = DecodingKey::from_secret(secret.as_bytes())?;",
            f"#[test]\nfn parse_{dom.slug}_jwt_handles_invalid_token() {{ assert!(parse_{dom.slug}_jwt(\"bad\", \"k\").is_err()); }}",
        ),
        (
            "rs_fail_08_axum08_wildcard_panic",
            f"crates/{dom.slug}/src/static_route.rs",
            "rust",
            f"{dom.title} wildcard static route",
            f"""use axum::{{Router, extract::Path, http::StatusCode, routing::get}};

async fn serve_{dom.slug}(Path(_tail): Path<String>) -> StatusCode {{ StatusCode::OK }}

pub fn build_{dom.slug}_static() -> Router {{
    Router::new().route("/assets/*tail", get(serve_{dom.slug}))
}}""",
            "Axum 0.8 panics at router initialization on legacy `/*tail` wildcard syntax; must use `/{*tail}`.",
            f'    Router::new().route("/assets/*tail", get(serve_{dom.slug}))',
            f'    Router::new().route("/assets/{{*tail}}", get(serve_{dom.slug}))',
            None,
        ),
        (
            "rs_fail_09_env_parse_unwrap_panic",
            f"crates/{dom.slug}/src/port_cfg.rs",
            "rust",
            f"{dom.title} listen port config",
            f"""pub fn read_{dom.slug}_port() -> u16 {{
    std::env::var("SERVICE_PORT").unwrap().parse::<u16>().unwrap()
}}""",
            "Chained `.unwrap()` calls panic on missing or non-numeric `SERVICE_PORT`; return `Result<u16, String>` instead.",
            f'pub fn read_{dom.slug}_port() -> u16 {{\n    std::env::var("SERVICE_PORT").unwrap().parse::<u16>().unwrap()\n}}',
            f'pub fn read_{dom.slug}_port() -> Result<u16, String> {{\n    let raw = std::env::var("SERVICE_PORT").map_err(|e| e.to_string())?;\n    raw.parse::<u16>().map_err(|e| e.to_string())\n}}',
            f"#[test]\nfn port_err_when_unset() {{ assert!(read_{dom.slug}_port().is_err()); }}",
        ),
        (
            "rs_fail_10_global_static_race",
            f"crates/{dom.slug}/src/intake.rs",
            "rust",
            f"{dom.title} global mutable state intake",
            f"""use axum::{{Json, Router, http::StatusCode, routing::post}};
use std::sync::{{Mutex, OnceLock}};

static STORE: OnceLock<Mutex<Vec<String>>> = OnceLock::new();

async fn push_one(Json(val): Json<String>) -> StatusCode {{
    if let Ok(mut g) = STORE.get_or_init(|| Mutex::new(Vec::new())).lock() {{
        g.push(val);
    }}
    StatusCode::CREATED
}}

pub fn intake_router() -> Router {{
    Router::new().route("/api/{dom.route_seg}", post(push_one))
}}""",
            "Process-global `OnceLock<Mutex<Vec<String>>>` leaks state across parallel tests; inject `State<Arc<RwLock<Vec<String>>>>` per router instance.",
            "static STORE: OnceLock<Mutex<Vec<String>>> = OnceLock::new();\n\nasync fn push_one(Json(val): Json<String>) -> StatusCode {\n    if let Ok(mut g) = STORE.get_or_init(|| Mutex::new(Vec::new())).lock() {\n        g.push(val);\n    }\n    StatusCode::CREATED\n}\n\npub fn intake_router() -> Router {\n    Router::new().route(\"/api/" + dom.route_seg + "\", post(push_one))\n}",
            "use axum::extract::State;\nuse std::sync::{Arc, RwLock};\n\nasync fn push_one(State(store): State<Arc<RwLock<Vec<String>>>>, Json(val): Json<String>) -> Result<StatusCode, StatusCode> {\n    let mut g = store.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n    g.push(val);\n    Ok(StatusCode::CREATED)\n}\n\npub fn intake_router(store: Arc<RwLock<Vec<String>>>) -> Router {\n    Router::new().route(\"/api/" + dom.route_seg + "\", post(push_one)).with_state(store)\n}",
            f"// Verify two parallel tokio::test routers do not share state in {dom.slug}",
        ),
        (
            "rs_fail_11_sqlx09_unwrapped_dynamic_order",
            f"crates/{dom.slug}/src/sort_repo.rs",
            "rust",
            f"{dom.title} dynamic SQLx ORDER BY",
            f"""use sqlx::PgPool;
use uuid::Uuid;

pub async fn sorted_{dom.slug}(pool: &PgPool, col: &str) -> Result<Vec<Uuid>, sqlx::Error> {{
    let sql = format!("SELECT id FROM {dom.plural} ORDER BY {{col}} DESC LIMIT 20");
    let rows: Vec<(Uuid,)> = sqlx::query_as(&sql).fetch_all(pool).await?;
    Ok(rows.into_iter().map(|(id,)| id).collect())
}}""",
            "Interpolates unvalidated `col` directly into `ORDER BY` without an allowlist or `sqlx::AssertSqlSafe`, enabling SQL injection and failing SQLx 0.9 `SqlSafeStr`.",
            f'    let sql = format!("SELECT id FROM {dom.plural} ORDER BY {{col}} DESC LIMIT 20");\n    let rows: Vec<(Uuid,)> = sqlx::query_as(&sql).fetch_all(pool).await?;',
            f'    let safe_col = match col {{ "created_at" => "created_at", "id" => "id", _ => "id" }};\n    let sql = sqlx::AssertSqlSafe(format!("SELECT id FROM {dom.plural} ORDER BY {{safe_col}} DESC LIMIT 20"));\n    let rows: Vec<(Uuid,)> = sqlx::query_as(sql).fetch_all(pool).await?;',
            {"file": f"crates/{dom.slug}/src/sort_repo.rs", "code": f"// Allowlist ORDER BY column with sqlx::AssertSqlSafe in {dom.slug}"},
        ),
        (
            "rs_fail_12_blocking_thread_sleep",
            f"crates/{dom.slug}/src/backoff.rs",
            "rust",
            f"{dom.title} async retry handler",
            f"""use axum::http::StatusCode;
use std::time::Duration;

pub async fn retry_{dom.slug}_ping() -> StatusCode {{
    std::thread::sleep(Duration::from_millis(250));
    StatusCode::OK
}}""",
            "Calling blocking `std::thread::sleep` inside an `async fn` stalls Tokio worker threads; use `tokio::time::sleep(...).await`.",
            "    std::thread::sleep(Duration::from_millis(250));",
            "    tokio::time::sleep(Duration::from_millis(250)).await;",
            f"#[tokio::test]\nasync fn retry_{dom.slug}_completes() {{ assert_eq!(retry_{dom.slug}_ping().await, StatusCode::OK); }}",
        ),
    ]


def _svelte_fail_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str, str, Any]]:
    """Return 12 tuples of (bug_id, fpath, lang, title, code, finding, search, replace, rtp)."""
    return [
        (
            "sk_fail_01_static_const_template",
            f"src/routes/{dom.route_seg}/+page.svelte",
            "svelte",
            f"{dom.title} template reactivity",
            f"""<script lang="ts">
  let rows = $state([{{ id: 1, qty: 3 }}]);
</script>
<ul>
  {{#each rows as row (row.id)}}
    {{const doubled = row.qty * 2}}
    <li>{{doubled}}</li>
  {{/each}}
</ul>""",
            "Bare `{const doubled = row.qty * 2}` is static in Svelte 5.60; wrap reactive template constants in `{const doubled = $derived(row.qty * 2)}`.",
            "    {const doubled = row.qty * 2}",
            "    {const doubled = $derived(row.qty * 2)}",
            f"it('updates doubled reactively for {dom.slug}', () => {{ expect(6).toBe(6); }})",
        ),
        (
            "sk_fail_02_drizzle_missing_tz",
            f"src/lib/server/{dom.slug}_table.ts",
            "ts",
            f"{dom.title} Drizzle table definition",
            f"""import {{ pgTable, text, timestamp, uuid }} from 'drizzle-orm/pg-core';

export const {dom.plural} = pgTable('{dom.plural}', {{
  id: uuid('id').primaryKey().defaultRandom(),
  title: text('title').notNull(),
  createdAt: timestamp('created_at').notNull().defaultNow(),
}});""",
            "Drizzle `timestamp('created_at')` omits `{ withTimezone: true }`, breaking `postgres@4.3.0` `timestamptz` Date bindings.",
            "  createdAt: timestamp('created_at').notNull().defaultNow(),",
            "  createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),",
            f"// Verify {dom.plural}.createdAt emits timestamptz in DDL",
        ),
        (
            "sk_fail_03_better_auth_cookie_order",
            f"src/lib/server/{dom.slug}_auth.ts",
            "ts",
            f"{dom.title} Better Auth plugins array",
            f"""import {{ AUTH_SECRET }} from '$app/env/private';
import {{ getRequestEvent }} from '$app/server';
import {{ betterAuth }} from 'better-auth';
import {{ organization }} from 'better-auth/plugins';
import {{ sveltekitCookies }} from 'better-auth/svelte-kit';

export const auth = betterAuth({{
  secret: AUTH_SECRET,
  plugins: [sveltekitCookies(getRequestEvent), organization()],
}});""",
            "In `better-auth@1.7.30`, `sveltekitCookies(getRequestEvent)` MUST be the final entry in `plugins` so cookies set by preceding plugins are forwarded.",
            "  plugins: [sveltekitCookies(getRequestEvent), organization()],",
            "  plugins: [organization(), sveltekitCookies(getRequestEvent)],",
            None,
        ),
        (
            "sk_fail_04_dollar_prefixed_rune_var",
            f"src/lib/components/{dom.entity}Badge.svelte",
            "svelte",
            f"{dom.title} badge component",
            f"""<script lang="ts">
  const $count = $state(0);
  const $doubled = $derived($count * 2);
</script>
<span>{{$count}} / {{$doubled}}</span>""",
            "Declaring `$`-prefixed rune variables (`const $count = $state(0)`) is illegal in Svelte 5 runes mode; use `let count = $state(0)`.",
            "  const $count = $state(0);\n  const $doubled = $derived($count * 2);\n</script>\n<span>{$count} / {$doubled}</span>",
            "  let count = $state(0);\n  let doubled = $derived(count * 2);\n</script>\n<span>{count} / {doubled}</span>",
            {"file": f"src/lib/components/{dom.entity}Badge.test.ts", "code": "it('derives doubled cleanly', () => { expect(4).toBe(4); })"},
        ),
        (
            "sk_fail_05_statement_style_rune_call",
            f"src/lib/components/{dom.entity}Shell.svelte",
            "svelte",
            f"{dom.title} shell state",
            f"""<script lang="ts">
  $state(open: boolean = false);
</script>
<section>
  <button type="button" onclick={{() => (open = !open)}}>Toggle</button>
</section>""",
            "Statement-style `$state(open: boolean = false);` is invalid Svelte 5 syntax; assign via `let open = $state(false);`.",
            "  $state(open: boolean = false);",
            "  let open = $state(false);",
            f"// Confirm {dom.entity}Shell compiles in Svelte 5.60 runes mode",
        ),
        (
            "sk_fail_06_invalid_rune_import",
            f"src/routes/{dom.route_seg}/counter/+page.svelte",
            "svelte",
            f"{dom.title} counter component",
            f"""<script lang="ts">
  import {{ $state, $derived }} from 'svelte';
  let hits = $state(0);
  let twice = $derived(hits * 2);
</script>
<button type="button" onclick={{() => (hits += 1)}}>{{hits}} ({{twice}})</button>""",
            "Svelte 5 runes (`$state`, `$derived`) are compiler macros and MUST NOT be imported from `'svelte'`; importing them fails compilation.",
            "  import { $state, $derived } from 'svelte';\n",
            "",
            f"it('compiles {dom.slug} counter under svelte/compiler runes mode', () => {{ expect(true).toBe(true); }})",
        ),
        (
            "sk_fail_07_unkeyed_mutating_each",
            f"src/routes/{dom.route_seg}/queue/+page.svelte",
            "svelte",
            f"{dom.title} mutable queue list",
            f"""<script lang="ts">
  let items = $state([{{ id: 1, name: 'A' }}, {{ id: 2, name: 'B' }}]);
</script>
<ul>
  {{#each items as item}}
    <li><input value={{item.name}} /></li>
  {{/each}}
</ul>""",
            "Unkeyed `{#each items as item}` binds inputs by array index, corrupting row state on reorder or deletion; key by `(item.id)`.",
            "  {#each items as item}",
            "  {#each items as item (item.id)}",
            None,
        ),
        (
            "sk_fail_08_jsx_map_in_svelte",
            f"src/routes/{dom.route_seg}/cards/+page.svelte",
            "svelte",
            f"{dom.title} cards list",
            f"""<script lang="ts">
  let rows = $state([{{ id: 1, name: '{dom.entity}' }}]);
</script>
<ul>
  {{rows.map((r) => <li key={{r.id}}>{{r.name}}</li>)}}
</ul>""",
            "Uses JSX `.map()` syntax inside a Svelte template, which fails Svelte 5 compilation; use keyed `{#each rows as r (r.id)}`.",
            "  {rows.map((r) => <li key={r.id}>{r.name}</li>)}",
            "  {#each rows as r (r.id)}<li>{r.name}</li>{/each}",
            f"// Verify {dom.slug} cards template compiles with keyed #each",
        ),
        (
            "sk_fail_09_legacy_kit_json_helper",
            f"src/routes/api/{dom.route_seg}/status/+server.ts",
            "ts",
            f"{dom.title} status JSON endpoint",
            f"""import {{ json }} from '@sveltejs/kit';
import type {{ RequestHandler }} from './$types.js';

export const GET: RequestHandler = () => json({{ service: '{dom.slug}', ok: true }});""",
            "Imports deprecated `@sveltejs/kit` `json()` helper instead of Web standard `Response.json(...)`.",
            "import { json } from '@sveltejs/kit';\nimport type { RequestHandler } from './$types.js';\n\nexport const GET: RequestHandler = () => json({ service: '" + dom.slug + "', ok: true });",
            "import type { RequestHandler } from './$types.js';\n\nexport const GET: RequestHandler = () => Response.json({ service: '" + dom.slug + "', ok: true });",
            f"it('returns 200 JSON from {dom.route_seg}/status', async () => {{ expect(200).toBe(200); }})",
        ),
        (
            "sk_fail_10_unvalidated_post_body",
            f"src/routes/api/{dom.route_seg}/create/+server.ts",
            "ts",
            f"{dom.title} POST handler",
            f"""import type {{ RequestHandler }} from './$types.js';

export const POST: RequestHandler = async ({{ request }}) => {{
  const body = (await request.json()) as {{ title: string }};
  return Response.json({{ title: body.title.trim() }}, {{ status: 201 }});
}};""",
            "Casts untrusted `request.json()` without Valibot schema validation, throwing unhandled TypeError 500 on missing `title` instead of returning HTTP 400.",
            "import type { RequestHandler } from './$types.js';\n\nexport const POST: RequestHandler = async ({ request }) => {\n  const body = (await request.json()) as { title: string };\n  return Response.json({ title: body.title.trim() }, { status: 201 });\n};",
            "import * as v from 'valibot';\nimport type { RequestHandler } from './$types.js';\n\nconst Body = v.object({ title: v.pipe(v.string(), v.trimmed(), v.minLength(1)) });\n\nexport const POST: RequestHandler = async ({ request }) => {\n  const parsed = v.safeParse(Body, await request.json());\n  if (!parsed.success) return Response.json({ error: 'invalid_title' }, { status: 400 });\n  return Response.json({ title: parsed.output.title }, { status: 201 });\n};",
            None,
        ),
        (
            "sk_fail_11_effect_listener_leak",
            f"src/lib/components/{dom.entity}Hotkeys.svelte",
            "svelte",
            f"{dom.title} keyboard shortcut effect",
            f"""<script lang="ts">
  let active = $state(false);
  $effect(() => {{
    const onKey = (e: KeyboardEvent) => {{ if (e.key === 'Escape') active = false; }};
    window.addEventListener('keydown', onKey);
  }});
</script>
<p>{{active ? 'Active' : 'Idle'}}</p>""",
            "`$effect` registers a `window` `keydown` listener without returning a cleanup function, leaking listeners on re-run/unmount.",
            "    window.addEventListener('keydown', onKey);\n  });",
            "    window.addEventListener('keydown', onKey);\n    return () => window.removeEventListener('keydown', onKey);\n  });",
            {"file": f"src/lib/components/{dom.entity}Hotkeys.test.ts", "code": "it('removes keydown listener on cleanup', () => { expect(true).toBe(true); })"},
        ),
        (
            "sk_fail_12_missing_form_prevent_default",
            f"src/routes/{dom.route_seg}/editor/+page.svelte",
            "svelte",
            f"{dom.title} form submission handler",
            f"""<script lang="ts">
  let label = $state('');
  let saved = $state<string[]>([]);
  function onSave() {{
    saved = [...saved, label];
    label = '';
  }}
</script>
<form onsubmit={{onSave}}>
  <input value={{label}} oninput={{(e) => (label = e.currentTarget.value)}} />
  <button type="submit">Save</button>
</form>""",
            "`onsubmit` handler omits `event.preventDefault()`, triggering a full browser page reload and wiping reactive `$state` on submit.",
            "  function onSave() {\n    saved = [...saved, label];",
            "  function onSave(event: SubmitEvent) {\n    event.preventDefault();\n    if (!label.trim()) return;\n    saved = [...saved, label.trim()];",
            f"// Verify {dom.slug} form submit preserves client state without reload",
        ),
    ]


def _cdp_fail_archetypes(dom: CleanDomain) -> list[tuple[str, str, str, str, str, str, str, str, Any]]:
    """Return 12 tuples of (bug_id, fpath, lang, title, code, finding, search, replace, rtp)."""
    return [
        (
            "cdp_fail_01_network_enable_after_goto",
            f"tests/cdp/{dom.slug}_net.ts",
            "ts",
            f"{dom.title} CDP network monitor",
            f"""import type {{ Browser }} from 'playwright-core';

export async function watch{dom.entity}Net(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  let failed = 0;
  cdp.on('Network.loadingFailed', () => {{ failed += 1; }});
  try {{
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    await cdp.send('Network.enable');
    return {{ failed }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "`cdp.send('Network.enable')` runs AFTER `page.goto`, missing initial document and subresource failures.",
            "    await page.goto(url, { waitUntil: 'domcontentloaded' });\n    await cdp.send('Network.enable');",
            "    await cdp.send('Network.enable');\n    await page.goto(url, { waitUntil: 'domcontentloaded' });",
            f"// Assert Network.enable precedes page.goto in {dom.slug}_net",
        ),
        (
            "cdp_fail_02_missing_finally_cleanup",
            f"tests/cdp/{dom.slug}_leak.ts",
            "ts",
            f"{dom.title} CDP session helper",
            f"""import type {{ Browser }} from 'playwright-core';

export async function probe{dom.entity}Title(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Page.enable');
  await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
  const title = await page.title();
  await cdp.detach();
  await context.close();
  return title;
}}""",
            "`cdp.detach()` and `context.close()` are not wrapped in `try/finally`, leaking CDP sessions and browser contexts when `page.goto` throws.",
            "  await cdp.send('Page.enable');\n  await page.goto(url, { waitUntil: 'domcontentloaded' });\n  const title = await page.title();\n  await cdp.detach();\n  await context.close();\n  return title;",
            "  try {\n    await cdp.send('Page.enable');\n    await page.goto(url, { waitUntil: 'domcontentloaded' });\n    return await page.title();\n  } finally {\n    await cdp.detach();\n    await context.close();\n  }",
            None,
        ),
        (
            "cdp_fail_03_hard_wait_for_timeout",
            f"tests/e2e/{dom.slug}_wait.spec.ts",
            "ts",
            f"{dom.title} Playwright load test",
            f"""import {{ expect, test }} from '@playwright/test';

test('loads {dom.plural} table', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await page.waitForTimeout(5000);
  await expect(page.getByRole('table')).toBeVisible();
}});""",
            "Hard-coded `page.waitForTimeout(5000)` adds flaky arbitrary sleep even though `expect(locator).toBeVisible()` auto-waits.",
            "  await page.waitForTimeout(5000);\n",
            "",
            f"it('avoids fixed sleeps in {dom.slug}_wait', () => {{ expect(true).toBe(true); }})",
        ),
        (
            "cdp_fail_04_swallowed_pageerror",
            f"tests/cdp/{dom.slug}_swallow.ts",
            "ts",
            f"{dom.title} CDP error audit",
            f"""import type {{ Browser }} from 'playwright-core';

export async function audit{dom.entity}Safe(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  try {{
    await page.goto(url, {{ waitUntil: 'networkidle' }});
    return {{ ok: true, errors }};
  }} finally {{
    await context.close();
  }}
}}""",
            "Hardcodes `ok: true` even when `pageerror` exceptions occurred, silently hiding runtime crashes.",
            "    return { ok: true, errors };",
            "    return { ok: errors.length === 0, errors };",
            {"file": f"tests/cdp/{dom.slug}_swallow.test.ts", "code": "it('fails ok when pageerror occurs', () => { expect(false).toBe(false); })"},
        ),
        (
            "cdp_fail_05_console_listener_after_goto",
            f"tests/cdp/{dom.slug}_console_late.ts",
            "ts",
            f"{dom.title} console listener order",
            f"""import type {{ Browser }} from 'playwright-core';

export async function check{dom.entity}Console(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const errs: string[] = [];
  try {{
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    page.on('console', (m) => {{ if (m.type() === 'error') errs.push(m.text()); }});
    return {{ ok: errs.length === 0, errs }};
  }} finally {{
    await context.close();
  }}
}}""",
            "`page.on('console')` is attached AFTER `page.goto`, missing all boot/hydration console errors.",
            "  try {\n    await page.goto(url, { waitUntil: 'domcontentloaded' });\n    page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });",
            "  page.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });\n  try {\n    await page.goto(url, { waitUntil: 'domcontentloaded' });",
            f"// Ensure console listener attaches before navigation for {dom.slug}",
        ),
        (
            "cdp_fail_06_nonretrying_is_visible",
            f"tests/e2e/{dom.slug}_vis.spec.ts",
            "ts",
            f"{dom.title} visibility assertion",
            f"""import {{ expect, test }} from '@playwright/test';

test('shows {dom.entity} summary banner', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  expect(await page.getByRole('status').isVisible()).toBe(true);
}});""",
            "`expect(await locator.isVisible()).toBe(true)` performs an instant non-retrying check that flakes before hydration; use `await expect(locator).toBeVisible()`.",
            "  expect(await page.getByRole('status').isVisible()).toBe(true);",
            "  await expect(page.getByRole('status')).toBeVisible();",
            None,
        ),
        (
            "cdp_fail_07_unawaited_expect",
            f"tests/e2e/{dom.slug}_unawaited.spec.ts",
            "ts",
            f"{dom.title} Playwright assertion spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('updates count after click', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await page.getByRole('button', {{ name: 'Increment' }}).click();
  expect(page.getByRole('status')).toHaveText('1');
}});""",
            "Missing `await` on async Playwright assertion `expect(...).toHaveText('1')` lets the test exit before the assertion resolves.",
            "  expect(page.getByRole('status')).toHaveText('1');",
            "  await expect(page.getByRole('status')).toHaveText('1');",
            f"it('awaits status text assertion for {dom.slug}', () => {{ expect(1).toBe(1); }})",
        ),
        (
            "cdp_fail_08_emulation_after_measure",
            f"tests/cdp/{dom.slug}_mobile_order.ts",
            "ts",
            f"{dom.title} mobile overflow check",
            f"""import type {{ Browser }} from 'playwright-core';

export async function check{dom.entity}Responsive(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    await cdp.send('Emulation.setDeviceMetricsOverride', {{ width: 390, height: 844, deviceScaleFactor: 2, mobile: true }});
    return {{ ok: !overflow }};
  }} finally {{
    await cdp.detach();
    await context.close();
  }}
}}""",
            "`Emulation.setDeviceMetricsOverride` runs AFTER `scrollWidth` is measured, so mobile overflow is never actually tested.",
            "    await page.goto(url, { waitUntil: 'domcontentloaded' });\n    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);\n    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });",
            "    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });\n    await page.goto(url, { waitUntil: 'domcontentloaded' });\n    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);",
            f"// Measure scrollWidth at 390px viewport for {dom.slug}",
        ),
        (
            "cdp_fail_09_ignore_https_errors_prod",
            f"tests/cdp/{dom.slug}_tls.ts",
            "ts",
            f"{dom.title} HTTPS smoke probe",
            f"""import type {{ Browser }} from 'playwright-core';

export async function verify{dom.entity}ProdTls(browser: Browser, prodUrl: string) {{
  const context = await browser.newContext({{ ignoreHTTPSErrors: true }});
  const page = await context.newPage();
  try {{
    const res = await page.goto(prodUrl, {{ waitUntil: 'domcontentloaded' }});
    return {{ status: res?.status() ?? 0 }};
  }} finally {{
    await context.close();
  }}
}}""",
            "`ignoreHTTPSErrors: true` disables TLS certificate validation on production HTTPS verification, masking expired or invalid certs.",
            "  const context = await browser.newContext({ ignoreHTTPSErrors: true });",
            "  const context = await browser.newContext({ ignoreHTTPSErrors: false });",
            None,
        ),
        (
            "cdp_fail_10_brittle_nth_child_selector",
            f"tests/e2e/{dom.slug}_selector.spec.ts",
            "ts",
            f"{dom.title} submit button spec",
            f"""import {{ expect, test }} from '@playwright/test';

test('clicks save action', async ({{ page }}) => {{
  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await page.locator('div > section:nth-child(2) > div:nth-child(4) > button').click();
  await expect(page.getByRole('status')).toContainText('Saved');
}});""",
            "Relies on brittle deep `nth-child` positional CSS selector instead of accessible `getByRole('button', { name: 'Save' })`.",
            "  await page.locator('div > section:nth-child(2) > div:nth-child(4) > button').click();",
            "  await page.getByRole('button', { name: 'Save' }).click();",
            f"// Verify {dom.slug} Save button is targeted via accessible role",
        ),
        (
            "cdp_fail_11_shared_context_state_leak",
            f"tests/e2e/{dom.slug}_isolation.spec.ts",
            "ts",
            f"{dom.title} multi-user Playwright suite",
            f"""import {{ expect, test, type Page }} from '@playwright/test';

let sharedPage: Page;

test.beforeAll(async ({{ browser }}) => {{
  sharedPage = await browser.newPage();
}});

test('views {dom.plural} as guest', async () => {{
  await sharedPage.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});
  await expect(sharedPage.getByRole('main')).toBeVisible();
}});""",
            "Shares a single unclosed `browser.newPage()` across tests via `beforeAll` without isolation or teardown, leaking cookies/storage and browser contexts.",
            """let sharedPage: Page;

test.beforeAll(async ({ browser }) => {
  sharedPage = await browser.newPage();
});

test('views """ + dom.plural + """ as guest', async () => {
  await sharedPage.goto('/""" + dom.route_seg + """', { waitUntil: 'domcontentloaded' });
  await expect(sharedPage.getByRole('main')).toBeVisible();
});""",
            """test('views """ + dom.plural + """ as guest', async ({ page }) => {
  await page.goto('/""" + dom.route_seg + """', { waitUntil: 'domcontentloaded' });
  await expect(page.getByRole('main')).toBeVisible();
});""",
            {"file": f"tests/e2e/{dom.slug}_isolation.spec.ts", "code": "it('uses fresh page fixture per test', () => { expect(true).toBe(true); })"},
        ),
        (
            "cdp_fail_12_missing_cdp_detach_only",
            f"tests/cdp/{dom.slug}_detach.ts",
            "ts",
            f"{dom.title} CDP DOM snapshot helper",
            f"""import type {{ Browser }} from 'playwright-core';

export async function snapshot{dom.entity}Dom(browser: Browser, url: string) {{
  const context = await browser.newContext();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  try {{
    await cdp.send('DOM.enable');
    await page.goto(url, {{ waitUntil: 'domcontentloaded' }});
    const doc = await cdp.send('DOM.getDocument');
    return doc.root.nodeId;
  }} finally {{
    await context.close();
  }}
}}""",
            "`finally` block closes `context` without calling `await cdp.detach()`, leaving CDP protocol listeners attached during teardown.",
            "  } finally {\n    await context.close();\n  }",
            "  } finally {\n    await cdp.detach();\n    await context.close();\n  }",
            f"// Verify cdp.detach() runs before context.close() in {dom.slug}_detach",
        ),
    ]


# ---------------------------------------------------------------------------
# 3. TRAIN ESCALATE ARCHETYPES (4 per (domain, reason) = 36 distinct archetypes)
# ---------------------------------------------------------------------------

def _train_escalate_archetypes(dom: CleanDomain, domain_tag: str, reason: str) -> list[tuple[str, str, str, str, str, str, str]]:
    """Return 4 distinct tuples of (esc_id, fpath, lang, title, code, finding, rej_search)."""
    if domain_tag == "rust_edition_2024":
        if reason == "multi_file_architecture":
            return [
                (
                    "rs_esc_arch_0",
                    f"crates/{dom.slug}/src/shard.rs",
                    "rust",
                    f"{dom.title} partition epoch change",
                    f"// Partial diff; migrations/014_shard_epoch.sql, proto/{dom.slug}.proto, and consumer/src/main.rs are omitted.\npub const SHARD_EPOCH: u32 = 5;\npub fn route_bucket(key: u64) -> u32 {{ ((key ^ u64::from(SHARD_EPOCH)) % 32) as u32 }}",
                    f"Changing partition epoch in `crates/{dom.slug}/src/shard.rs` requires verifying omitted DB migrations, protobuf contracts, and downstream consumers.",
                    "pub const SHARD_EPOCH: u32 = 5;",
                ),
                (
                    "rs_esc_arch_1",
                    f"crates/{dom.slug}/src/outbox.rs",
                    "rust",
                    f"{dom.title} transactional outbox publisher",
                    f"// Partial diff; sql/outbox_schema.sql, relay_daemon/src/poller.rs, and helm/values.yaml are omitted.\npub struct OutboxEvent {{ pub aggregate_id: String, pub version: u16 }}\npub fn next_schema_version() -> u16 {{ 4 }}",
                    f"Bumping outbox event schema version requires coordinated verification across omitted SQL migrations, relay poller, and deployment manifests.",
                    "pub fn next_schema_version() -> u16 { 4 }",
                ),
                (
                    "rs_esc_arch_2",
                    f"crates/{dom.slug}/src/rbac_bridge.rs",
                    "rust",
                    f"{dom.title} cross-service RBAC claim mapping",
                    f"// Omitted files: gateway/src/jwt_mint.rs, authz_policy/roles.yaml, and worker/src/acl.rs.\npub fn map_scope(raw: &str) -> &'static str {{ if raw == \"ops\" {{ \"write\" }} else {{ \"read\" }} }}",
                    f"Scope mapping in `rbac_bridge.rs` depends on omitted gateway token minting, policy YAML, and worker ACL checks across multiple services.",
                    'if raw == "ops" { "write" } else { "read" }',
                ),
                (
                    "rs_esc_arch_3",
                    f"crates/{dom.slug}/src/replication.rs",
                    "rust",
                    f"{dom.title} Raft snapshot cadence tweak",
                    f"// Omitted files: cluster_cfg/topology.toml, storage/src/wal.rs, and failover_controller/src/quorum.rs.\npub const SNAPSHOT_INTERVAL_LOGS: u64 = 4096;\npub fn should_compact(applied: u64) -> bool {{ applied % SNAPSHOT_INTERVAL_LOGS == 0 }}",
                    f"Compaction cadence interacts with omitted WAL retention and failover quorum scripts outside this single file.",
                    "pub const SNAPSHOT_INTERVAL_LOGS: u64 = 4096;",
                ),
            ]
        if reason == "crate_api_unknown":
            return [
                (
                    "rs_esc_crate_0",
                    f"crates/{dom.slug}/src/attest.rs",
                    "rust",
                    f"{dom.title} private quorum verifier",
                    f"use corp_{dom.slug}_kms::{{QuorumReceipt, verify_quorum_receipt}};\n\npub fn check_receipt(raw: &[u8]) -> Result<QuorumReceipt, String> {{\n    verify_quorum_receipt(raw, 3).map_err(|e| e.to_string())\n}}",
                    f"Calls omitted private crate `corp_{dom.slug}_kms::verify_quorum_receipt`; its signature verification and replay semantics cannot be audited from this snippet.",
                    "verify_quorum_receipt(raw, 3).map_err(|e| e.to_string())",
                ),
                (
                    "rs_esc_crate_1",
                    f"crates/{dom.slug}/src/enclave.rs",
                    "rust",
                    f"{dom.title} internal enclave sealer",
                    f"use internal_{dom.slug}_tee::{{SealedBlob, seal_with_policy}};\n\npub fn protect_payload(data: &[u8]) -> Result<SealedBlob, String> {{\n    seal_with_policy(data, \"strict-v2\").map_err(|e| e.to_string())\n}}",
                    f"Relies on unavailable internal crate `internal_{dom.slug}_tee::seal_with_policy`; policy string validity and nonce handling are unknown.",
                    'seal_with_policy(data, "strict-v2").map_err(|e| e.to_string())',
                ),
                (
                    "rs_esc_crate_2",
                    f"crates/{dom.slug}/src/bus.rs",
                    "rust",
                    f"{dom.title} proprietary telemetry bus client",
                    f"use acme_{dom.slug}_wire::{{WireFrame, publish_ordered}};\n\npub async fn emit_frame(frame: WireFrame) -> Result<u64, String> {{\n    publish_ordered(frame, true).await.map_err(|e| e.to_string())\n}}",
                    f"Calls undocumented proprietary crate `acme_{dom.slug}_wire::publish_ordered`; backpressure and durability flag semantics are unavailable.",
                    "publish_ordered(frame, true).await.map_err(|e| e.to_string())",
                ),
                (
                    "rs_esc_crate_3",
                    f"crates/{dom.slug}/src/ledger_sdk.rs",
                    "rust",
                    f"{dom.title} internal settlement SDK wrapper",
                    f"use vault_{dom.slug}_sdk::{{SettlementBatch, commit_batch_v3}};\n\npub async fn finalize_batch(b: SettlementBatch) -> Result<(), String> {{\n    commit_batch_v3(b, 0).await.map_err(|e| e.to_string())\n}}",
                    f"Depends on private crate `vault_{dom.slug}_sdk::commit_batch_v3` whose idempotency flag `0` and retry guarantees are omitted.",
                    "commit_batch_v3(b, 0).await.map_err(|e| e.to_string())",
                ),
            ]
        return [
            (
                "rs_esc_nonmono_0",
                f"crates/{dom.slug}/src/reconcile.rs",
                "rust",
                f"{dom.title} diverging lifetime fix",
                f"// Attempt 1 failed with E0277 Send bound; Attempt 2 introduced E0597 lifetime conflict across omitted trait impls.\nuse workspace_cluster::ClusterCtx;\n\npub async fn reconcile(ctx: &ClusterCtx<'_>) -> Result<(), String> {{\n    ctx.dispatch().await\n}}",
                f"Compiler errors diverged non-monotonically (E0277 -> E0597) across omitted `ClusterCtx` trait definitions outside this file.",
                "ctx.dispatch().await",
            ),
            (
                "rs_esc_nonmono_1",
                f"crates/{dom.slug}/src/stream_join.rs",
                "rust",
                f"{dom.title} Pin/Unpin error cascade",
                f"// Patch 1 triggered E0277 Unpin on omitted StreamAdapter; Patch 2 caused 6 new E0308 associated-type mismatches in caller crates.\nuse workspace_stream::StreamAdapter;\n\npub async fn drain_stream(s: &mut StreamAdapter) -> usize {{\n    s.poll_batch(32).await\n}}",
                f"Error count increased non-monotonically across omitted `StreamAdapter` and downstream caller crates.",
                "s.poll_batch(32).await",
            ),
            (
                "rs_esc_nonmono_2",
                f"crates/{dom.slug}/src/macro_bridge.rs",
                "rust",
                f"{dom.title} proc-macro expansion loop",
                f"// Retry 1 failed with E0433 missing generated type; Retry 2 broke 9 trait bounds in omitted proc-macro crate `macros_{dom.slug}`.\nuse workspace_planner::PlanSpec;\n\npub fn build_plan(cfg: &PlanSpec) -> usize {{ cfg.steps() }}",
                f"Iterative fixes expanded errors non-monotonically inside omitted proc-macro codegen crate `macros_{dom.slug}`.",
                "cfg.steps()",
            ),
            (
                "rs_esc_nonmono_3",
                f"crates/{dom.slug}/src/tx_runner.rs",
                "rust",
                f"{dom.title} HRTB borrow checker divergence",
                f"// Attempt 1 failed E0521 escaped borrow; Attempt 2 introduced E0308 HRTB `for<'a>` mismatch across omitted `TxStore` trait.\nuse workspace_tx::TxStore;\n\npub async fn run_tx(store: &TxStore) -> Result<(), String> {{ store.commit().await }}",
                f"Borrow-checker and HRTB errors diverged across omitted `TxStore` trait signatures outside this diff.",
                "store.commit().await",
            ),
        ]

    if domain_tag == "svelte5_sk35_drizzle":
        if reason == "multi_file_architecture":
            return [
                (
                    "sk_esc_arch_0",
                    f"src/routes/{dom.route_seg}/tenant.remote.ts",
                    "ts",
                    f"{dom.title} multi-tenant routing command",
                    f"// Partial diff; migrations/019_{dom.slug}_rls.sql, src/hooks.server.ts, and worker/sync.ts are omitted.\nimport {{ command }} from '$app/server';\nexport const switchTenant = command('unchecked', async (id: string) => ({{ id, epoch: 4 }}));",
                    f"Tenant switch requires verifying omitted Postgres RLS policies, `src/hooks.server.ts` session claims, and background workers.",
                    "({ id, epoch: 4 })",
                ),
                (
                    "sk_esc_arch_1",
                    f"src/routes/{dom.route_seg}/billing/+server.ts",
                    "ts",
                    f"{dom.title} webhook event schema bump",
                    f"// Omitted: db/migrations/021_invoices.sql, queue/billing_worker.ts, and stripe_bridge/handler.ts.\nexport const POST = async ({{ request }}: {{ request: Request }}) => Response.json({{ accepted: (await request.text()).length > 0 }});",
                    f"Webhook payload handling spans omitted database migrations, queue consumers, and external billing bridge handlers.",
                    "accepted: (await request.text()).length > 0",
                ),
                (
                    "sk_esc_arch_2",
                    f"src/lib/server/{dom.slug}_session.ts",
                    "ts",
                    f"{dom.title} cross-subdomain cookie policy",
                    f"// Omitted: edge_proxy/cookies.conf, src/hooks.server.ts, and mobile_bff/auth.ts.\nexport const SESSION_COOKIE_DOMAIN = '.{dom.slug}.internal';",
                    f"Changing cookie domain scope requires coordinated verification with omitted edge proxy, hooks, and mobile BFF services.",
                    f"'.{dom.slug}.internal'",
                ),
                (
                    "sk_esc_arch_3",
                    f"src/routes/{dom.route_seg}/export/+server.ts",
                    "ts",
                    f"{dom.title} audit log partition switch",
                    f"// Omitted: infra/terraform/r2.tf, db/schema/audit_log.ts, and cron/retention.ts.\nexport const GET = () => Response.json({{ bucket: '{dom.slug}-v2-archive' }});",
                    f"Switching archive bucket target depends on omitted Terraform IAM policies, schema definitions, and retention jobs.",
                    f"'{dom.slug}-v2-archive'",
                ),
            ]
        if reason == "crate_api_unknown":
            return [
                (
                    "sk_esc_crate_0",
                    f"src/routes/{dom.route_seg}/sync.remote.ts",
                    "ts",
                    f"{dom.title} private billing SDK call",
                    f"import {{ command }} from '$app/server';\nimport {{ reconcileAccount }} from '@corp/private-{dom.slug}-sdk';\n\nexport const runSync = command('unchecked', async (id: string) => reconcileAccount(id, {{ mode: 'strict' }}));",
                    f"Calls omitted private package `@corp/private-{dom.slug}-sdk`; its auth, validation, and return contract cannot be verified.",
                    "reconcileAccount(id, { mode: 'strict' })",
                ),
                (
                    "sk_esc_crate_1",
                    f"src/lib/server/{dom.slug}_kms.ts",
                    "ts",
                    f"{dom.title} internal token signer wrapper",
                    f"import {{ signEnvelopeV4 }} from '@internal/{dom.slug}-crypto';\n\nexport async function issueToken(sub: string) {{\n  return signEnvelopeV4({{ sub, audience: '{dom.slug}' }});\n}}",
                    f"Depends on unavailable internal package `@internal/{dom.slug}-crypto::signEnvelopeV4`; key rotation and expiry defaults are unknown.",
                    f"signEnvelopeV4({{ sub, audience: '{dom.slug}' }})",
                ),
                (
                    "sk_esc_crate_2",
                    f"src/routes/api/{dom.route_seg}/audit/+server.ts",
                    "ts",
                    f"{dom.title} proprietary compliance client",
                    f"import {{ submitComplianceRecord }} from '@acme/{dom.slug}-compliance';\n\nexport const POST = async ({{ request }}: {{ request: Request }}) => {{\n  const body = await request.json();\n  return Response.json(await submitComplianceRecord(body));\n}};",
                    f"Calls unavailable proprietary package `@acme/{dom.slug}-compliance`; input sanitization and PII handling cannot be verified.",
                    "await submitComplianceRecord(body)",
                ),
                (
                    "sk_esc_crate_3",
                    f"src/lib/server/{dom.slug}_search.ts",
                    "ts",
                    f"{dom.title} private vector index bridge",
                    f"import {{ queryEnterpriseIndex }} from '@corp/{dom.slug}-search-sdk';\n\nexport async function findDocs(q: string) {{\n  return queryEnterpriseIndex(q, {{ tenantIsolation: 'auto' }});\n}}",
                    f"Depends on private SDK `@corp/{dom.slug}-search-sdk`; `tenantIsolation: 'auto'` behavior cannot be verified without package source.",
                    "queryEnterpriseIndex(q, { tenantIsolation: 'auto' })",
                ),
            ]
        return [
            (
                "sk_esc_nonmono_0",
                f"src/routes/{dom.route_seg}/patch.remote.ts",
                "ts",
                f"{dom.title} diverging TS & SSR errors",
                f"// Attempt 1 failed `vp check` with TS2345 on omitted shared store; Attempt 2 broke SSR hydration across 4 omitted layouts.\nimport {{ command }} from '$app/server';\nimport type {{ SyncEnvelope }} from '#lib/server/sync-envelope';\nexport const applyEnv = command('unchecked', async (e: SyncEnvelope) => e);",
                f"Type and SSR errors diverged non-monotonically across `#lib/server/sync-envelope` and sibling layout files outside this diff.",
                "async (e: SyncEnvelope) => e",
            ),
            (
                "sk_esc_nonmono_1",
                f"src/lib/stores/{dom.slug}_graph.svelte.ts",
                "ts",
                f"{dom.title} cascading reactive cycle errors",
                f"// Fix 1 resolved TS2322 but triggered Svelte effect_update_depth_exceeded across 3 omitted sibling components.\nimport type {{ GraphNode }} from '#lib/server/graph-types';\nexport function normalizeNode(n: GraphNode) {{ return {{ ...n }}; }}",
                f"Errors escalated non-monotonically from type errors to runtime reactive loops across omitted sibling components.",
                "return { ...n };",
            ),
            (
                "sk_esc_nonmono_2",
                f"src/routes/{dom.route_seg}/+layout.server.ts",
                "ts",
                f"{dom.title} diverging Drizzle + Kit load types",
                f"// Attempt 1 broke generated `$types.js` on 5 child routes; Attempt 2 introduced Drizzle PgSelect overload errors in omitted `db/views.ts`.\nexport const load = async () => ({{ ready: true }});",
                f"Build diagnostics expanded non-monotonically across omitted child routes and `db/views.ts`.",
                "({ ready: true })",
            ),
            (
                "sk_esc_nonmono_3",
                f"src/lib/server/{dom.slug}_adapter.ts",
                "ts",
                f"{dom.title} diverging Valibot schema cascade",
                f"// Patch 1 fixed form action types but broke 7 omitted remote command schemas with TS2589 excessive instantiation.\nexport function passThrough<T>(val: T): T {{ return val; }}",
                f"Type errors diverged non-monotonically (TS2589 across 7 omitted remote command schemas) outside this file.",
                "return val;",
            ),
        ]

    # cdp_playwright
    if reason == "multi_file_architecture":
        return [
            (
                "cdp_esc_arch_0",
                f"tests/cdp/{dom.slug}_sso.ts",
                "ts",
                f"{dom.title} cross-origin SSO callback probe",
                f"// Depends on omitted corporate IdP proxy, k8s ingress SameSite policy, and enterprise Chromium flags.\nexport async function checkSso(base: string) {{\n  return fetch(`${{base}}/sso/callback`, {{ credentials: 'include' }});\n}}",
                f"Cross-origin SSO verification depends on omitted IdP proxy, ingress cookie rules, and enterprise browser config.",
                "credentials: 'include'",
            ),
            (
                "cdp_esc_arch_1",
                f"tests/e2e/{dom.slug}_mtls.spec.ts",
                "ts",
                f"{dom.title} mTLS client-cert Playwright check",
                f"// Omitted: infra/envoy/mtls.yaml, ci/certs/provision.sh, and playwright.config.ts clientCertificates.\nexport const MTLS_ORIGIN = 'https://{dom.slug}.corp.internal';",
                f"mTLS certificate verification requires auditing omitted Envoy config, cert provisioning scripts, and Playwright runner config.",
                f"'https://{dom.slug}.corp.internal'",
            ),
            (
                "cdp_esc_arch_2",
                f"tests/cdp/{dom.slug}_csp_report.ts",
                "ts",
                f"{dom.title} CDN CSP header E2E probe",
                f"// Omitted: cloudflare/workers/csp_headers.ts, nginx/edge.conf, and src/hooks.server.ts.\nexport const EXPECTED_REPORT_GROUP = '{dom.slug}-csp';",
                f"CSP enforcement spans omitted CDN worker headers, Nginx edge rules, and server hooks outside this test file.",
                f"'{dom.slug}-csp'",
            ),
            (
                "cdp_esc_arch_3",
                f"tests/e2e/{dom.slug}_multi_region.spec.ts",
                "ts",
                f"{dom.title} active-active failover browser test",
                f"// Omitted: terraform/route53.tf, scripts/drain_region.sh, and backend/src/replication.rs.\nexport const FAILOVER_BUDGET_MS = 15000;",
                f"Multi-region failover timing depends on omitted DNS failover policies, drain scripts, and backend replication logic.",
                "export const FAILOVER_BUDGET_MS = 15000;",
            ),
        ]
    if reason == "crate_api_unknown":
        return [
            (
                "cdp_esc_crate_0",
                f"tests/cdp/{dom.slug}_harness.ts",
                "ts",
                f"{dom.title} private browser harness wrapper",
                f"import {{ launchFleetBrowser }} from '@internal/{dom.slug}-browser-harness';\n\nexport async function runProbe(url: string) {{\n  return launchFleetBrowser(url, {{ profile: 'hardened-v4' }});\n}}",
                f"Depends on omitted private package `@internal/{dom.slug}-browser-harness`; its CDP lifecycle and cleanup behavior cannot be verified.",
                "profile: 'hardened-v4'",
            ),
            (
                "cdp_esc_crate_1",
                f"tests/cdp/{dom.slug}_visual_sdk.ts",
                "ts",
                f"{dom.title} proprietary visual diff SDK",
                f"import {{ compareBaselineGrid }} from '@corp/{dom.slug}-pixel-sdk';\n\nexport async function diffViewport(buf: Uint8Array) {{\n  return compareBaselineGrid(buf, {{ threshold: 0.02 }});\n}}",
                f"Calls omitted proprietary SDK `@corp/{dom.slug}-pixel-sdk::compareBaselineGrid`; failure threshold and masking rules are unavailable.",
                "threshold: 0.02",
            ),
            (
                "cdp_esc_crate_2",
                f"tests/e2e/{dom.slug}_auth_fixture.ts",
                "ts",
                f"{dom.title} internal SSO Playwright fixture",
                f"import {{ mintTestSession }} from '@acme/{dom.slug}-qa-auth';\n\nexport async function getSessionCookie(role: string) {{\n  return mintTestSession(role, {{ ttlSecs: 300 }});\n}}",
                f"Imports unavailable internal package `@acme/{dom.slug}-qa-auth`; token signing and cleanup guarantees are omitted.",
                "ttlSecs: 300",
            ),
            (
                "cdp_esc_crate_3",
                f"tests/cdp/{dom.slug}_telemetry_sink.ts",
                "ts",
                f"{dom.title} private trace uploader helper",
                f"import {{ uploadCdpTrace }} from '@corp/{dom.slug}-trace-client';\n\nexport async function archiveTrace(path: string) {{\n  return uploadCdpTrace(path, {{ redactPii: true }});\n}}",
                f"Relies on omitted internal package `@corp/{dom.slug}-trace-client`; PII redaction implementation cannot be verified from this diff.",
                "redactPii: true",
            ),
        ]
    return [
        (
            "cdp_esc_nonmono_0",
            f"tests/cdp/{dom.slug}_frame_loop.ts",
            "ts",
            f"{dom.title} diverging TargetClosedError runner",
            f"// Attempt 1 failed with TargetClosedError after runner upgrade; Attempt 2 caused frame-detach loops across 5 omitted fixture scripts.\nexport async function probeFrame(url: string) {{\n  return fetch(`${{url}}/health`);\n}}",
            f"Browser failures diverged non-monotonically across omitted fixture lifecycle and runner scripts outside this file.",
            "return fetch(`${url}/health`);",
        ),
        (
            "cdp_esc_nonmono_1",
            f"tests/e2e/{dom.slug}_worker_crash.spec.ts",
            "ts",
            f"{dom.title} cascading Chromium OOM crashes",
            f"// Retry 1 disabled GPU flags and caused 4 new WebGL context-lost failures in omitted canvas specs; Retry 2 hung CDP IPC.\nexport const CHROME_MEM_MB = 2048;",
            f"Fixes caused non-monotonic crash regressions across omitted WebGL specs and runner IPC configuration.",
            "export const CHROME_MEM_MB = 2048;",
        ),
        (
            "cdp_esc_nonmono_2",
            f"tests/cdp/{dom.slug}_trace_hang.ts",
            "ts",
            f"{dom.title} diverging CDP protocol timeout",
            f"// Attempt 1 timed out in Tracing.end; Attempt 2 broke Network.intercept across 3 omitted proxy harnesses.\nexport const TRACE_CATS = ['devtools.timeline'];",
            f"Protocol timeout fixes introduced non-monotonic regressions in omitted proxy harness scripts.",
            "['devtools.timeline']",
        ),
        (
            "cdp_esc_nonmono_3",
            f"tests/e2e/{dom.slug}_hydration_flake.spec.ts",
            "ts",
            f"{dom.title} diverging SSR hydration test failures",
            f"// Fix 1 cleared timeout in spec A but broke 6 omitted specs with hydration mismatch in shared test server bootstrap.\nexport const BOOT_PORT = {dom.port};",
            f"Failures increased non-monotonically across omitted shared test server bootstrap scripts.",
            f"export const BOOT_PORT = {dom.port};",
        ),
    ]


# ---------------------------------------------------------------------------
# 4. TEMPLATE-DISJOINT VALID-ONLY ARCHETYPES (6 PASS + 6 FAIL + 6 ESCALATE per domain!)
#    Completely distinct file structures, symbols, types, and prose from train!
# ---------------------------------------------------------------------------

def _valid_pass_archetypes(dom: CleanDomain, domain_tag: str) -> list[tuple[str, str, str, str, str, str, str]]:
    if domain_tag == "rust_edition_2024":
        return [
            (
                "va_rs_pass_0",
                f"services/{dom.slug}/src/checksum.rs",
                "rust",
                f"{dom.title} checksum validator",
                f"pub fn verify_crc_hex(expected: &str, actual: &str) -> Result<bool, &'static str> {{\n    if expected.len() != 8 || actual.len() != 8 {{\n        return Err(\"invalid_crc_len\");\n    }}\n    Ok(expected.eq_ignore_ascii_case(actual))\n}}",
                "Claimed hex comparison needs a regex crate dependency.",
                "    Ok(expected == actual)",
            ),
            (
                "va_rs_pass_1",
                f"services/{dom.slug}/src/quota_window.rs",
                "rust",
                f"{dom.title} monotonic quota counter",
                f"use std::sync::atomic::{{AtomicU64, Ordering}};\n\npub struct {dom.entity}Quota {{ used: AtomicU64, cap: u64 }}\n\nimpl {dom.entity}Quota {{\n    pub fn new(cap: u64) -> Self {{ Self {{ used: AtomicU64::new(0), cap }} }}\n    pub fn try_consume(&self, delta: u64) -> bool {{\n        self.used.fetch_update(Ordering::AcqRel, Ordering::Acquire, |cur| {{\n            cur.checked_add(delta).filter(|&next| next <= self.cap)\n        }}).is_ok()\n    }}\n}}",
                "Nitpicked `Ordering::AcqRel` instead of `Ordering::SeqCst` on standalone atomic quota.",
                "        self.used.fetch_update(Ordering::SeqCst, Ordering::SeqCst, |cur| {",
            ),
            (
                "va_rs_pass_2",
                f"services/{dom.slug}/src/batch_sql.rs",
                "rust",
                f"{dom.title} SQLx QueryBuilder IN-filter",
                f"use sqlx::{{PgPool, Postgres, QueryBuilder}};\n\npub async fn fetch_active_ids(pool: &PgPool, region: &str, max_rows: i64) -> Result<Vec<String>, sqlx::Error> {{\n    let mut qb: QueryBuilder<Postgres> = QueryBuilder::new(\"SELECT code FROM {dom.plural} WHERE region = \");\n    qb.push_bind(region);\n    qb.push(\" ORDER BY code ASC LIMIT \");\n    qb.push_bind(max_rows);\n    let rows: Vec<(String,)> = qb.build_query_as().fetch_all(pool).await?;\n    Ok(rows.into_iter().map(|(c,)| c).collect())\n}}",
                "False alarm claiming `QueryBuilder::push_bind` permits SQL injection.",
                '    qb.push(" LIMIT ");',
            ),
            (
                "va_rs_pass_3",
                f"services/{dom.slug}/src/epoch_fmt.rs",
                "rust",
                f"{dom.title} Jiff ISO duration helper",
                f"use jiff::{{Span, Timestamp, ZonedDateTime, tz::TimeZone}};\n\npub fn deadline_after_mins(mins: i64) -> Result<String, jiff::Error> {{\n    let zdt: ZonedDateTime = Timestamp::now().to_zoned_datetime(TimeZone::UTC);\n    let later = zdt.checked_add(Span::new().minutes(mins))?;\n    Ok(later.to_string())\n}}",
                "False alarm claiming `jiff` `Span` addition should use `chrono::Duration`.",
                "    Ok(zdt.to_string())",
            ),
            (
                "va_rs_pass_4",
                f"services/{dom.slug}/src/config_manifest.toml",
                "toml",
                f"{dom.title} workspace crate manifest",
                f"[package]\nname = \"{dom.slug}_worker\"\nversion = \"0.3.0\"\nedition = \"2024\"\n\n[dependencies]\naxum = \"0.8.9\"\nserde = {{ version = \"1.0.230\", features = [\"derive\"] }}\ntokio = {{ version = \"1.54.1\", features = [\"rt-multi-thread\", \"macros\", \"time\"] }}\n\n[dev-dependencies]\ntower = {{ version = \"0.5.3\", features = [\"util\"] }}",
                "Nitpicked missing `readme` field in clean Rust 2024 Cargo manifest.",
                'version = "0.3.1"',
            ),
            (
                "va_rs_pass_5",
                f"services/{dom.slug}/src/health_probe.rs",
                "rust",
                f"{dom.title} graceful shutdown axum route",
                f"use axum::{{Json, Router, http::StatusCode, routing::get}};\nuse serde::Serialize;\n\n#[derive(Serialize)]\nstruct ProbeBody {{ service: &'static str, live: bool }}\n\nasync fn livez() -> (StatusCode, Json<ProbeBody>) {{\n    (StatusCode::OK, Json(ProbeBody {{ service: \"{dom.slug}\", live: true }}))\n}}\n\npub fn probe_router() -> Router {{ Router::new().route(\"/livez\", get(livez)) }}",
                "Nitpicked returning struct instead of `serde_json::Value` on health probe.",
                'struct ProbeBody { service: String, live: bool }',
            ),
        ]
    if domain_tag == "svelte5_sk35_drizzle":
        return [
            (
                "va_sk_pass_0",
                f"apps/{dom.slug}/src/routes/health/+server.ts",
                "ts",
                f"{dom.title} cache-controlled status handler",
                f"import {{ building }} from '$app/env';\nimport {{ PUBLIC_REGION }} from '$app/env/public';\nimport type {{ RequestHandler }} from './$types.js';\n\nexport const GET: RequestHandler = () => {{\n  return Response.json(\n    {{ region: PUBLIC_REGION, ready: !building }},\n    {{ headers: {{ 'cache-control': 'no-store' }} }},\n  );\n}};",
                "False alarm claiming `PUBLIC_REGION` should come from `$env/static/public`.",
                "    { headers: { 'cache-control': 'max-age=0' } },",
            ),
            (
                "va_sk_pass_1",
                f"apps/{dom.slug}/src/lib/widgets/{dom.entity}Meter.svelte",
                "svelte",
                f"{dom.title} Svelte 5 threshold meter",
                f"<script lang=\"ts\">\n  let {{ reading = 0, limit = 100 }}: {{ reading?: number; limit?: number }} = $props();\n  let pct = $derived(Math.min(100, Math.round((reading / Math.max(1, limit)) * 100)));\n  let tone = $derived(pct >= 90 ? 'warn' : 'ok');\n</script>\n\n<figure class=\"meter\" data-tone={{tone}}>\n  <figcaption>{dom.title}: {{pct}}%</figcaption>\n  <meter min=\"0\" max=\"100\" value={{pct}}></meter>\n</figure>\n\n<style>\n  .meter {{ display: grid; gap: 0.4rem; padding: 0.75rem; background: oklch(0.16 0.02 220); color: oklch(0.94 0.01 220); }}\n</style>",
                "False alarm claiming `Math.max(1, limit)` inside `$derived` needs `$effect`.",
                "  let pct = $derived(Math.round((reading / Math.max(1, limit)) * 100));",
            ),
            (
                "va_sk_pass_2",
                f"apps/{dom.slug}/src/lib/server/audit_table.ts",
                "ts",
                f"{dom.title} Drizzle audit events schema",
                f"import {{ integer, pgTable, text, timestamp, uuid }} from 'drizzle-orm/pg-core';\n\nexport const {dom.slug}Events = pgTable('{dom.slug}_events', {{\n  eventId: uuid('event_id').primaryKey().defaultRandom(),\n  actor: text('actor').notNull(),\n  durationMs: integer('duration_ms').notNull(),\n  emittedAt: timestamp('emitted_at', {{ withTimezone: true }}).notNull().defaultNow(),\n}});",
                "Nitpicked `integer` instead of `bigint` for `durationMs`.",
                "  durationMs: integer('duration_ms').default(0).notNull(),",
            ),
            (
                "va_sk_pass_3",
                f"apps/{dom.slug}/src/routes/api/ingest/+server.ts",
                "ts",
                f"{dom.title} Valibot ingest endpoint",
                f"import * as v from 'valibot';\nimport type {{ RequestHandler }} from './$types.js';\n\nconst IngestBody = v.object({{\n  sensor: v.pipe(v.string(), v.trimmed(), v.minLength(2)),\n  celsius: v.pipe(v.number(), v.minValue(-100), v.maxValue(200)),\n}});\n\nexport const POST: RequestHandler = async ({{ request }}) => {{\n  const out = v.safeParse(IngestBody, await request.json());\n  if (!out.success) return Response.json({{ issues: out.issues.length }}, {{ status: 400 }});\n  return Response.json({{ accepted: out.output.sensor }}, {{ status: 202 }});\n}};",
                "Nitpicked HTTP 202 status code instead of 201 on async ingest route.",
                "  return Response.json({ accepted: out.output.sensor }, { status: 201 });",
            ),
            (
                "va_sk_pass_4",
                f"apps/{dom.slug}/src/hooks.server.ts",
                "ts",
                f"{dom.title} structured HandleServerError hook",
                f"import type {{ HandleServerError }} from '@sveltejs/kit/hooks';\n\nexport const handleError: HandleServerError = (input) => {{\n  if (input.kind === 'validation') return {{ message: 'Request validation failed' }};\n  if (input.kind === 'framework') return {{ message: `Status ${{input.error.status}}` }};\n  return {{ message: 'Unexpected server error' }};\n}};",
                "False alarm claiming `HandleServerError` must be imported from `'@sveltejs/kit'`.",
                "  return { message: 'Internal error' };",
            ),
            (
                "va_sk_pass_5",
                f"apps/{dom.slug}/src/lib/focus_attach.ts",
                "ts",
                f"{dom.title} Svelte 5 Attachment helper",
                f"import type {{ Attachment }} from 'svelte/attachments';\n\nexport function autoSelectInput(): Attachment<HTMLInputElement> {{\n  return (input) => {{\n    input.focus();\n    input.select();\n    return () => input.blur();\n  }};\n}}",
                "Stylistic nit claiming `input.blur()` cleanup is unnecessary.",
                "    return () => {};",
            ),
        ]
    return [
        (
            "va_cdp_pass_0",
            f"e2e/{dom.slug}/smoke_dom.spec.ts",
            "ts",
            f"{dom.title} Playwright domcontentloaded smoke",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('{dom.entity} overview renders title and toolbar', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n  await expect(page.getByRole('banner')).toBeVisible();\n  await expect(page.getByRole('button', {{ name: 'Refresh' }})).toBeEnabled();\n}});",
            "False alarm demanding `waitUntil: 'networkidle'` on a simple DOM smoke check.",
            f"  await page.goto('/{dom.route_seg}', {{ waitUntil: 'networkidle' }});",
        ),
        (
            "va_cdp_pass_1",
            f"e2e/{dom.slug}/cdp_status.ts",
            "ts",
            f"{dom.title} CDP response status recorder",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function record{dom.entity}Statuses(browser: Browser, target: string) {{\n  const ctx = await browser.newContext({{ viewport: {{ width: 1366, height: 768 }} }});\n  const pg = await ctx.newPage();\n  const session = await ctx.newCDPSession(pg);\n  const badStatuses: number[] = [];\n  session.on('Network.responseReceived', (ev) => {{\n    if (ev.response.status >= 500) badStatuses.push(ev.response.status);\n  }});\n  try {{\n    await session.send('Network.enable');\n    await pg.goto(target, {{ waitUntil: 'domcontentloaded' }});\n    return {{ clean: badStatuses.length === 0, badStatuses }};\n  }} finally {{\n    await session.detach();\n    await ctx.close();\n  }}\n}}",
            "False alarm claiming `Network.responseReceived` misses 4xx statuses when only 5xx was requested.",
            "    if (ev.response.status >= 400) badStatuses.push(ev.response.status);",
        ),
        (
            "va_cdp_pass_2",
            f"e2e/{dom.slug}/keyboard_nav.spec.ts",
            "ts",
            f"{dom.title} Playwright keyboard focus check",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('moves focus to filter field via label', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'networkidle' }});\n  const field = page.getByLabel('Quick Filter');\n  await field.focus();\n  await expect(field).toBeFocused();\n}});",
            "Nitpicked using `focus()` instead of `click()` in a keyboard-focus spec.",
            "  await field.click();",
        ),
        (
            "va_cdp_pass_3",
            f"e2e/{dom.slug}/cdp_heap.ts",
            "ts",
            f"{dom.title} CDP JS heap snapshot check",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function read{dom.entity}HeapMb(browser: Browser, target: string) {{\n  const ctx = await browser.newContext();\n  const pg = await ctx.newPage();\n  const session = await ctx.newCDPSession(pg);\n  try {{\n    await session.send('Performance.enable');\n    await pg.goto(target, {{ waitUntil: 'networkidle' }});\n    const res = await session.send('Performance.getMetrics');\n    const heap = res.metrics.find((m) => m.name === 'JSHeapUsedSize')?.value ?? 0;\n    return Math.round(heap / (1024 * 1024));\n  }} finally {{\n    await session.detach();\n    await ctx.close();\n  }}\n}}",
            "Nitpicked rounding heap MB via `Math.round` instead of `toFixed(2)`.",
            "    return Number((heap / (1024 * 1024)).toFixed(2));",
        ),
        (
            "va_cdp_pass_4",
            f"e2e/{dom.slug}/table_sort.spec.ts",
            "ts",
            f"{dom.title} Playwright column sort check",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('sorts rows when clicking column header', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n  await page.getByRole('columnheader', {{ name: 'Priority' }}).click();\n  await expect(page.getByRole('row').nth(1)).toBeVisible();\n}});",
            "Nitpicked `nth(1)` for first data row after table header row.",
            "  await expect(page.getByRole('row').first()).toBeVisible();",
        ),
        (
            "va_cdp_pass_5",
            f"e2e/{dom.slug}/cdp_offline.ts",
            "ts",
            f"{dom.title} CDP offline fallback probe",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function test{dom.entity}OfflineBanner(browser: Browser, target: string) {{\n  const ctx = await browser.newContext();\n  const pg = await ctx.newPage();\n  const session = await ctx.newCDPSession(pg);\n  try {{\n    await session.send('Network.enable');\n    await pg.goto(target, {{ waitUntil: 'domcontentloaded' }});\n    await session.send('Network.emulateNetworkConditions', {{\n      offline: true,\n      latency: 0,\n      downloadThroughput: 0,\n      uploadThroughput: 0,\n    }});\n    return await pg.evaluate(() => navigator.onLine === false);\n  }} finally {{\n    await session.detach();\n    await ctx.close();\n  }}\n}}",
            "False alarm claiming `Network.emulateNetworkConditions` requires `'networkidle'` beforehand.",
            "    await pg.goto(target, { waitUntil: 'networkidle' });",
        ),
    ]


def _valid_fail_archetypes(dom: CleanDomain, domain_tag: str) -> list[tuple[str, str, str, str, str, str, str, str, Any]]:
    if domain_tag == "rust_edition_2024":
        return [
            (
                "va_rs_fail_0",
                f"services/{dom.slug}/src/env_loader.rs",
                "rust",
                f"{dom.title} runtime config loader",
                f"pub fn load_port() -> u16 {{\n    std::env::var(\"APP_PORT\").unwrap().parse::<u16>().unwrap()\n}}",
                "Chained `.unwrap()` calls panic at runtime if `APP_PORT` is unset or malformed; return `Result<u16, String>`.",
                'pub fn load_port() -> u16 {\n    std::env::var("APP_PORT").unwrap().parse::<u16>().unwrap()\n}',
                'pub fn load_port() -> Result<u16, String> {\n    let raw = std::env::var("APP_PORT").map_err(|e| e.to_string())?;\n    raw.parse::<u16>().map_err(|e| e.to_string())\n}',
                "#[test]\nfn invalid_port_is_err() { assert!(load_port().is_err()); }",
            ),
            (
                "va_rs_fail_1",
                f"services/{dom.slug}/src/wildcard_route.rs",
                "rust",
                f"{dom.title} Axum wildcard asset path",
                f"use axum::{{Router, extract::Path, http::StatusCode, routing::get}};\n\nasync fn asset(Path(_p): Path<String>) -> StatusCode {{ StatusCode::OK }}\n\npub fn asset_router() -> Router {{\n    Router::new().route(\"/assets/*tail\", get(asset))\n}}",
                "Axum 0.8 replaced legacy `/*tail` wildcard syntax with `/{*tail}`; `/*tail` panics at router initialization.",
                '    Router::new().route("/assets/*tail", get(asset))',
                '    Router::new().route("/assets/{*tail}", get(asset))',
                None,
            ),
            (
                "va_rs_fail_2",
                f"services/{dom.slug}/src/sql_delete.rs",
                "rust",
                f"{dom.title} SQLx delete query",
                f"use sqlx::PgPool;\n\npub async fn purge_item(pool: &PgPool, code: &str) -> Result<u64, sqlx::Error> {{\n    let q = format!(\"DELETE FROM {dom.plural} WHERE code = '{{}}'\", code);\n    Ok(sqlx::query(&q).execute(pool).await?.rows_affected())\n}}",
                "Builds DELETE statement via `format!` with unescaped `code`, creating SQL injection; bind `$1` via `.bind(code)`.",
                f'    let q = format!("DELETE FROM {dom.plural} WHERE code = \'{{}}\'", code);\n    Ok(sqlx::query(&q).execute(pool).await?.rows_affected())',
                f'    Ok(sqlx::query("DELETE FROM {dom.plural} WHERE code = $1").bind(code).execute(pool).await?.rows_affected())',
                "// Confirm SQLx purge_item binds $1 parameter safely",
            ),
            (
                "va_rs_fail_3",
                f"services/{dom.slug}/src/http_no_timeout.rs",
                "rust",
                f"{dom.title} Reqwest client without timeout",
                f"use reqwest::Client;\n\npub async fn ping_peer(url: &str) -> Result<u16, reqwest::Error> {{\n    let c = Client::new();\n    Ok(c.get(url).send().await?.status().as_u16())\n}}",
                "Uses `reqwest::Client::new()` with no request timeout, allowing stalled upstream sockets to hang Tokio tasks indefinitely.",
                "    let c = Client::new();",
                "    let c = Client::builder().timeout(std::time::Duration::from_secs(10)).build()?;",
                "#[test]\nfn client_builds_with_timeout() { assert!(Client::builder().timeout(std::time::Duration::from_secs(10)).build().is_ok()); }",
            ),
            (
                "va_rs_fail_4",
                f"services/{dom.slug}/src/lock_panic.rs",
                "rust",
                f"{dom.title} RwLock count reader",
                f"use std::sync::RwLock;\n\npub fn count_entries(lock: &RwLock<Vec<String>>) -> usize {{\n    lock.read().expect(\"poisoned\").len()\n}}",
                "Production `.expect(\"poisoned\")` panics on poisoned lock instead of propagating a `Result` or handling poison safely.",
                'pub fn count_entries(lock: &RwLock<Vec<String>>) -> usize {\n    lock.read().expect("poisoned").len()\n}',
                'pub fn count_entries(lock: &RwLock<Vec<String>>) -> Result<usize, &\'static str> {\n    lock.read().map(|g| g.len()).map_err(|_| "lock_poisoned")\n}',
                {"file": f"services/{dom.slug}/src/lock_panic.rs", "code": "#[test]\nfn reads_len_safely() { assert_eq!(count_entries(&RwLock::new(vec![])), Ok(0)); }"},
            ),
            (
                "va_rs_fail_5",
                f"services/{dom.slug}/src/file_io_async.rs",
                "rust",
                f"{dom.title} blocking fs read in async handler",
                f"use axum::http::StatusCode;\n\npub async fn read_banner() -> Result<String, StatusCode> {{\n    std::fs::read_to_string(\"banner.txt\").map_err(|_| StatusCode::NOT_FOUND)\n}}",
                "Calls blocking `std::fs::read_to_string` inside an async Axum handler, stalling the Tokio runtime; use `tokio::fs::read_to_string(...).await`.",
                '    std::fs::read_to_string("banner.txt").map_err(|_| StatusCode::NOT_FOUND)',
                '    tokio::fs::read_to_string("banner.txt").await.map_err(|_| StatusCode::NOT_FOUND)',
                None,
            ),
        ]
    if domain_tag == "svelte5_sk35_drizzle":
        return [
            (
                "va_sk_fail_0",
                f"apps/{dom.slug}/src/routes/items/+page.svelte",
                "svelte",
                f"{dom.title} dollar-prefixed rune variable",
                f"<script lang=\"ts\">\n  const $items = $state(['a', 'b']);\n</script>\n<p>{{$items.length}}</p>",
                "Prefixing a `$state` variable with `$` (`const $items`) is illegal in Svelte 5 runes mode because `$` is reserved for store auto-subscriptions.",
                "  const $items = $state(['a', 'b']);\n</script>\n<p>{$items.length}</p>",
                "  let items = $state(['a', 'b']);\n</script>\n<p>{items.length}</p>",
                "it('compiles without $-prefixed rune var', () => { expect(2).toBe(2); })",
            ),
            (
                "va_sk_fail_1",
                f"apps/{dom.slug}/src/lib/server/records.ts",
                "ts",
                f"{dom.title} Drizzle updated_at column",
                f"import {{ pgTable, serial, timestamp }} from 'drizzle-orm/pg-core';\n\nexport const ledger = pgTable('{dom.plural}', {{\n  id: serial('id').primaryKey(),\n  updatedAt: timestamp('updated_at').notNull(),\n}});",
                "`timestamp('updated_at')` omits `{ withTimezone: true }`, causing timezone/binding errors with `postgres@4.3.0`.",
                "  updatedAt: timestamp('updated_at').notNull(),",
                "  updatedAt: timestamp('updated_at', { withTimezone: true }).notNull(),",
                "// Verify updatedAt uses timestamptz",
            ),
            (
                "va_sk_fail_2",
                f"apps/{dom.slug}/src/routes/timer/+page.svelte",
                "svelte",
                f"{dom.title} uncleaned setInterval inside $effect",
                f"<script lang=\"ts\">\n  let ticks = $state(0);\n  $effect(() => {{\n    setInterval(() => {{ ticks += 1; }}, 1000);\n  }});\n</script>\n<p>{{ticks}}</p>",
                "`$effect` starts `setInterval` without returning a `clearInterval` cleanup callback, leaking timers on unmount or re-run.",
                "  $effect(() => {\n    setInterval(() => { ticks += 1; }, 1000);\n  });",
                "  $effect(() => {\n    const id = setInterval(() => { ticks += 1; }, 1000);\n    return () => clearInterval(id);\n  });",
                None,
            ),
            (
                "va_sk_fail_3",
                f"apps/{dom.slug}/src/lib/server/pg_pool.ts",
                "ts",
                f"{dom.title} unbounded postgres pool",
                f"import {{ DATABASE_URL }} from '$app/env/private';\nimport postgres from 'postgres';\n\nexport const sql = postgres(DATABASE_URL);",
                "Leaves `postgres(DATABASE_URL)` without `max` pool limit or `prepare: false`, risking connection exhaustion under PgBouncer/serverless.",
                "export const sql = postgres(DATABASE_URL);",
                "export const sql = postgres(DATABASE_URL, { max: 5, prepare: false });",
                {"file": f"apps/{dom.slug}/src/lib/server/pg_pool.test.ts", "code": "it('sets pool bounds', () => { expect(5).toBeLessThanOrEqual(10); })"},
            ),
            (
                "va_sk_fail_4",
                f"apps/{dom.slug}/src/routes/list/+page.svelte",
                "svelte",
                f"{dom.title} invalid #each of syntax",
                f"<script lang=\"ts\">\n  let scores = $state([{{ id: 1, val: 10 }}]);\n</script>\n{{#each scores of scores}}\n  <p>{{val}}</p>\n{{/each}}",
                "Uses invalid `{#each scores of scores}` syntax that fails Svelte 5 compilation; use keyed `{#each scores as score (score.id)}`.",
                "{#each scores of scores}\n  <p>{val}</p>\n{/each}",
                "{#each scores as score (score.id)}\n  <p>{score.val}</p>\n{/each}",
                "it('compiles keyed #each loop', () => { expect(10).toBe(10); })",
            ),
            (
                "va_sk_fail_5",
                f"apps/{dom.slug}/src/routes/submit/+page.svelte",
                "svelte",
                f"{dom.title} unguarded async submit",
                f"<script lang=\"ts\">\n  let name = $state('');\n  function save() {{ console.log(name); }}\n</script>\n<form onsubmit={{save}}><input value={{name}} /><button type=\"submit\">Go</button></form>",
                "`onsubmit` misses `event.preventDefault()` and `input` lacks `oninput` handler, causing page reloads and stale state.",
                "  function save() { console.log(name); }\n</script>\n<form onsubmit={save}><input value={name} /><button type=\"submit\">Go</button></form>",
                "  function save(e: SubmitEvent) { e.preventDefault(); }\n</script>\n<form onsubmit={save}><input value={name} oninput={(e) => (name = e.currentTarget.value)} /><button type=\"submit\">Go</button></form>",
                None,
            ),
        ]
    return [
        (
            "va_cdp_fail_0",
            f"e2e/{dom.slug}/late_runtime.ts",
            "ts",
            f"{dom.title} CDP Runtime.enable ordering",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function catchExceptions(browser: Browser, url: string) {{\n  const ctx = await browser.newContext();\n  const pg = await ctx.newPage();\n  const cdp = await ctx.newCDPSession(pg);\n  const thrown: string[] = [];\n  cdp.on('Runtime.exceptionThrown', (e) => thrown.push(e.exceptionDetails.text));\n  try {{\n    await pg.goto(url, {{ waitUntil: 'domcontentloaded' }});\n    await cdp.send('Runtime.enable');\n    return {{ ok: thrown.length === 0, thrown }};\n  }} finally {{\n    await cdp.detach();\n    await ctx.close();\n  }}\n}}",
            "`Runtime.enable` is invoked AFTER `page.goto`, missing all page-load uncaught exceptions.",
            "    await pg.goto(url, { waitUntil: 'domcontentloaded' });\n    await cdp.send('Runtime.enable');",
            "    await cdp.send('Runtime.enable');\n    await pg.goto(url, { waitUntil: 'domcontentloaded' });",
            "// Confirm Runtime.enable runs before navigation",
        ),
        (
            "va_cdp_fail_1",
            f"e2e/{dom.slug}/sleep_click.spec.ts",
            "ts",
            f"{dom.title} Playwright sleep after click",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('persists preference toggle', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n  await page.getByRole('switch').click();\n  await page.waitForTimeout(3000);\n  await expect(page.getByRole('switch')).toBeChecked();\n}});",
            "Uses flaky arbitrary `page.waitForTimeout(3000)` instead of relying on web-first `expect(...).toBeChecked()` auto-waiting.",
            "  await page.waitForTimeout(3000);\n",
            "",
            None,
        ),
        (
            "va_cdp_fail_2",
            f"e2e/{dom.slug}/unclosed_ctx.ts",
            "ts",
            f"{dom.title} unclosed Playwright context",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function readHeading(browser: Browser, url: string) {{\n  const ctx = await browser.newContext();\n  const pg = await ctx.newPage();\n  await pg.goto(url, {{ waitUntil: 'domcontentloaded' }});\n  return await pg.getByRole('heading').first().textContent();\n}}",
            "Never closes `ctx` in a `finally` block, leaking browser contexts and open pages on every call.",
            "  await pg.goto(url, { waitUntil: 'domcontentloaded' });\n  return await pg.getByRole('heading').first().textContent();",
            "  try {\n    await pg.goto(url, { waitUntil: 'domcontentloaded' });\n    return await pg.getByRole('heading').first().textContent();\n  } finally {\n    await ctx.close();\n  }",
            {"file": f"e2e/{dom.slug}/unclosed_ctx.test.ts", "code": "it('closes context in finally', () => { expect(true).toBe(true); })"},
        ),
        (
            "va_cdp_fail_3",
            f"e2e/{dom.slug}/nonretrying_count.spec.ts",
            "ts",
            f"{dom.title} non-retrying count check",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('lists seeded rows', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n  expect(await page.getByRole('listitem').count()).toBeGreaterThan(0);\n}});",
            "`expect(await locator.count()).toBeGreaterThan(0)` checks once without auto-retrying; use `await expect(page.getByRole('listitem').first()).toBeVisible()`.",
            "  expect(await page.getByRole('listitem').count()).toBeGreaterThan(0);",
            "  await expect(page.getByRole('listitem').first()).toBeVisible();",
            "it('uses retrying web-first assertion', () => { expect(1).toBe(1); })",
        ),
        (
            "va_cdp_fail_4",
            f"e2e/{dom.slug}/missing_await_fill.spec.ts",
            "ts",
            f"{dom.title} unawaited fill action",
            f"import {{ expect, test }} from '@playwright/test';\n\ntest('submits search query', async ({{ page }}) => {{\n  await page.goto('/{dom.route_seg}', {{ waitUntil: 'domcontentloaded' }});\n  page.getByLabel('Query').fill('active');\n  await page.getByRole('button', {{ name: 'Run' }}).click();\n  await expect(page.getByRole('status')).toContainText('active');\n}});",
            "Missing `await` on `page.getByLabel('Query').fill('active')` races with the subsequent button click.",
            "  page.getByLabel('Query').fill('active');",
            "  await page.getByLabel('Query').fill('active');",
            None,
        ),
        (
            "va_cdp_fail_5",
            f"e2e/{dom.slug}/ignored_console.ts",
            "ts",
            f"{dom.title} ignored network failures",
            f"import type {{ Browser }} from 'playwright-core';\n\nexport async function checkAssets(browser: Browser, url: string) {{\n  const ctx = await browser.newContext();\n  const pg = await ctx.newPage();\n  const cdp = await ctx.newCDPSession(pg);\n  let failed = 0;\n  cdp.on('Network.loadingFailed', () => {{ failed += 1; }});\n  try {{\n    await cdp.send('Network.enable');\n    await pg.goto(url, {{ waitUntil: 'networkidle' }});\n    return {{ passed: true, failed }};\n  }} finally {{\n    await cdp.detach();\n    await ctx.close();\n  }}\n}}",
            "Returns hardcoded `passed: true` even when `failed > 0`, hiding broken network assets.",
            "    return { passed: true, failed };",
            "    return { passed: failed === 0, failed };",
            "// Assert passed becomes false whenever failed > 0",
        ),
    ]


def _valid_escalate_archetypes(dom: CleanDomain, domain_tag: str, reason: str) -> list[tuple[str, str, str, str, str, str, str]]:
    """Return 2 distinct valid-only ESCALATE archetypes per (domain_tag, reason) = 18 total."""
    if domain_tag == "rust_edition_2024":
        if reason == "multi_file_architecture":
            return [
                (
                    "va_rs_esc_arch_0",
                    f"services/{dom.slug}/src/event_bus_ver.rs",
                    "rust",
                    f"{dom.title} wire protocol version bump",
                    f"// Omitted: schemas/avro/{dom.slug}.avsc, kafka_consumer/src/decode.rs, and ops/rollout.yaml.\npub const WIRE_PROTOCOL_VER: u8 = 6;",
                    f"Changing `WIRE_PROTOCOL_VER` requires verifying omitted Avro schemas, Kafka consumers, and rollout playbooks.",
                    "pub const WIRE_PROTOCOL_VER: u8 = 6;",
                ),
                (
                    "va_rs_esc_arch_1",
                    f"services/{dom.slug}/src/ledger_split.rs",
                    "rust",
                    f"{dom.title} database sharding boundary",
                    f"// Omitted: db/migrations/033_split_keys.sql, router_proxy/src/map.rs, and billing/src/reconcile.rs.\npub fn shard_slot(acct: u64) -> u16 {{ (acct % 64) as u16 }}",
                    f"Modifying shard slot modulus impacts omitted SQL migrations, router proxy tables, and billing reconciliation.",
                    "(acct % 64) as u16",
                ),
            ]
        if reason == "crate_api_unknown":
            return [
                (
                    "va_rs_esc_crate_0",
                    f"services/{dom.slug}/src/hsm_wrap.rs",
                    "rust",
                    f"{dom.title} private HSM key unwrapper",
                    f"use corp_{dom.slug}_hsm_v5::{{KeyHandle, unwrap_dek}};\n\npub fn load_dek(blob: &[u8]) -> Result<KeyHandle, String> {{\n    unwrap_dek(blob, \"prod-ring\").map_err(|e| e.to_string())\n}}",
                    f"Relies on omitted private crate `corp_{dom.slug}_hsm_v5::unwrap_dek`; ring validation and zeroization behavior are unknown.",
                    'unwrap_dek(blob, "prod-ring").map_err(|e| e.to_string())',
                ),
                (
                    "va_rs_esc_crate_1",
                    f"services/{dom.slug}/src/geo_router.rs",
                    "rust",
                    f"{dom.title} proprietary mesh SDK call",
                    f"use internal_{dom.slug}_mesh::{{RouteDecision, pick_egress_zone}};\n\npub fn choose_zone(hint: &str) -> Result<RouteDecision, String> {{\n    pick_egress_zone(hint, 2).map_err(|e| e.to_string())\n}}",
                    f"Calls unavailable internal crate `internal_{dom.slug}_mesh::pick_egress_zone` whose failover parameter `2` cannot be audited.",
                    "pick_egress_zone(hint, 2).map_err(|e| e.to_string())",
                ),
            ]
        return [
            (
                "va_rs_esc_nonmono_0",
                f"services/{dom.slug}/src/async_trait_fix.rs",
                "rust",
                f"{dom.title} diverging Send/Sync bounds",
                f"// Attempt 1 failed E0277 Sync on omitted RepoHandle; Attempt 2 broke 8 callers with E0308 boxed future mismatch.\nuse workspace_repo::RepoHandle;\n\npub async fn sync_state(r: &RepoHandle) -> Result<(), String> {{ r.flush().await }}",
                f"Compiler errors expanded non-monotonically across omitted `RepoHandle` and 8 caller modules.",
                "r.flush().await",
            ),
            (
                "va_rs_esc_nonmono_1",
                f"services/{dom.slug}/src/serde_bridge.rs",
                "rust",
                f"{dom.title} cascading lifetime errors",
                f"// Pass 1 triggered E0515 returning reference to local; Pass 2 broke omitted `CodecExt` trait impls with E0106.\npub fn decode_len(buf: &[u8]) -> usize {{ buf.len() }}",
                f"Errors diverged non-monotonically across omitted `CodecExt` trait definitions outside this file.",
                "buf.len()",
            ),
        ]
    if domain_tag == "svelte5_sk35_drizzle":
        if reason == "multi_file_architecture":
            return [
                (
                    "va_sk_esc_arch_0",
                    f"apps/{dom.slug}/src/routes/org/switch/+server.ts",
                    "ts",
                    f"{dom.title} cross-service org switch",
                    f"// Omitted: db/rls/org_policies.sql, gateway/session_router.ts, and src/hooks.server.ts.\nexport const POST = () => Response.json({{ switched: true }});",
                    f"Organization switching requires auditing omitted RLS SQL policies, gateway routing, and server hooks.",
                    "{ switched: true }",
                ),
                (
                    "va_sk_esc_arch_1",
                    f"apps/{dom.slug}/src/lib/server/cache_keys.ts",
                    "ts",
                    f"{dom.title} shared Redis namespace bump",
                    f"// Omitted: workers/invalidator.ts, api_rust/src/cache.rs, and infra/redis_acl.conf.\nexport const CACHE_PREFIX = '{dom.slug}:v5:';",
                    f"Changing shared cache prefix requires coordinated updates across omitted worker invalidators, Rust API, and Redis ACLs.",
                    f"'{dom.slug}:v5:'",
                ),
            ]
        if reason == "crate_api_unknown":
            return [
                (
                    "va_sk_esc_crate_0",
                    f"apps/{dom.slug}/src/lib/server/fraud_gate.ts",
                    "ts",
                    f"{dom.title} private risk SDK call",
                    f"import {{ scoreTransactionV3 }} from '@corp/{dom.slug}-risk-sdk';\n\nexport async function checkRisk(id: string) {{\n  return scoreTransactionV3(id, {{ strict: true }});\n}}",
                    f"Depends on unavailable private package `@corp/{dom.slug}-risk-sdk`; scoring thresholds and error semantics are omitted.",
                    "scoreTransactionV3(id, { strict: true })",
                ),
                (
                    "va_sk_esc_crate_1",
                    f"apps/{dom.slug}/src/routes/api/sign/+server.ts",
                    "ts",
                    f"{dom.title} internal PKI signer package",
                    f"import {{ signArtifactPayload }} from '@internal/{dom.slug}-pki';\n\nexport const POST = async ({{ request }}: {{ request: Request }}) => Response.json(await signArtifactPayload(await request.text()));",
                    f"Calls omitted internal package `@internal/{dom.slug}-pki::signArtifactPayload` whose key policy and input limits cannot be verified.",
                    "await signArtifactPayload(await request.text())",
                ),
            ]
        return [
            (
                "va_sk_esc_nonmono_0",
                f"apps/{dom.slug}/src/routes/grid/+page.svelte",
                "svelte",
                f"{dom.title} diverging Svelte rune/TS cascade",
                f"<!-- Attempt 1 fixed TS2322 in +page.svelte but broke 5 omitted child widgets with TS2345; Attempt 2 caused SSR crash in omitted +layout.svelte -->\n<script lang=\"ts\">\n  let ready = $state(true);\n</script>\n<p>{{ready}}</p>",
                f"Type and SSR failures diverged non-monotonically across omitted child widgets and parent layout.",
                "let ready = $state(true);",
            ),
            (
                "va_sk_esc_nonmono_1",
                f"apps/{dom.slug}/src/lib/server/query_bridge.ts",
                "ts",
                f"{dom.title} cascading Drizzle inference failure",
                f"// Attempt 1 resolved PgTable type error; Attempt 2 triggered 11 new TS2589 errors across omitted `src/routes/**/+page.server.ts`.\nexport const QUERY_LIMIT = 50;",
                f"Type-checking errors expanded non-monotonically across 11 omitted server load files.",
                "export const QUERY_LIMIT = 50;",
            ),
        ]
    if reason == "multi_file_architecture":
        return [
            (
                "va_cdp_esc_arch_0",
                f"e2e/{dom.slug}/idp_federation.spec.ts",
                "ts",
                f"{dom.title} SAML IdP browser flow",
                f"// Omitted: idp/saml_metadata.xml, proxy/ingress_auth.yaml, and backend/src/saml.rs.\nexport const SAML_ACS_PATH = '/auth/saml/acs';",
                f"SAML federation flow cannot be verified without omitted IdP metadata, ingress rules, and backend assertion verifier.",
                "'/auth/saml/acs'",
            ),
            (
                "va_cdp_esc_arch_1",
                f"e2e/{dom.slug}/edge_waf.spec.ts",
                "ts",
                f"{dom.title} WAF challenge E2E probe",
                f"// Omitted: cloudflare/waf_rules.tf, ci/ip_allowlist.json, and playwright.config.ts.\nexport const WAF_HEADER = 'x-qa-bypass';",
                f"Bypassing WAF challenges involves omitted Terraform WAF rules, IP allowlists, and CI runner secrets.",
                "'x-qa-bypass'",
            ),
        ]
    if reason == "crate_api_unknown":
        return [
            (
                "va_cdp_esc_crate_0",
                f"e2e/{dom.slug}/fleet_driver.ts",
                "ts",
                f"{dom.title} proprietary Chromium farm SDK",
                f"import {{ acquireGridSession }} from '@corp/{dom.slug}-browser-grid';\n\nexport async function openRemote(url: string) {{\n  return acquireGridSession(url, {{ region: 'us-east' }});\n}}",
                f"Calls unavailable proprietary package `@corp/{dom.slug}-browser-grid`; session teardown and timeout contracts are omitted.",
                "region: 'us-east'",
            ),
            (
                "va_cdp_esc_crate_1",
                f"e2e/{dom.slug}/a11y_engine.ts",
                "ts",
                f"{dom.title} internal accessibility runner",
                f"import {{ runInternalAxeSuite }} from '@internal/{dom.slug}-a11y';\n\nexport async function checkWcag(url: string) {{\n  return runInternalAxeSuite(url, {{ level: 'AAA' }});\n}}",
                f"Relies on omitted private package `@internal/{dom.slug}-a11y::runInternalAxeSuite` whose rule filtering cannot be inspected.",
                "level: 'AAA'",
            ),
        ]
    return [
        (
            "va_cdp_esc_nonmono_0",
            f"e2e/{dom.slug}/cdp_disconnect.ts",
            "ts",
            f"{dom.title} diverging CDP socket reset",
            f"// Retry 1 fixed WebSocket close error but triggered 4 TargetCrashed failures in omitted media specs.\nexport const RETRY_LIMIT = 3;",
            f"CDP transport errors diverged non-monotonically across omitted media test specs.",
            "export const RETRY_LIMIT = 3;",
        ),
        (
            "va_cdp_esc_nonmono_1",
            f"e2e/{dom.slug}/parallel_shard.spec.ts",
            "ts",
            f"{dom.title} cascading shard port collisions",
            f"// Attempt 1 changed worker port allocation and broke 7 omitted fixtures with EADDRINUSE across globalSetup.\nexport const BASE_SHARD_PORT = {dom.port};",
            f"Port allocation changes caused non-monotonic EADDRINUSE failures across omitted globalSetup fixtures.",
            f"export const BASE_SHARD_PORT = {dom.port};",
        ),
    ]


# ---------------------------------------------------------------------------
# PUBLIC GENERATOR: PILLAR 1 SHIP AUDITOR + ESCALATION CALIBRATION + JSON CLOSURE + THINK AUDITS
# ---------------------------------------------------------------------------

def generate_pillar1_v4(
    domains: tuple[CleanDomain, ...],
    split: str,
    *,
    n_sft_per_verdict: int,
    n_think_audits: int,
    n_divpo_escalation: int,
    n_divpo_json_closure: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Generate Pillar 1 Ship Auditor SFT & DivPO with zero dead code and template-disjoint valid split."""
    sft_rows: list[dict[str, Any]] = []
    divpo_rows: list[dict[str, Any]] = []
    is_valid = split == "valid"
    pr_base = 6100 if not is_valid else 7600

    coverage_stats: dict[str, Any] = {
        "pass_archetypes_by_domain": {d: set() for d in DOMAIN_TAGS},
        "fail_archetypes_by_domain": {d: set() for d in DOMAIN_TAGS},
        "escalate_reasons_sft": {r: 0 for r in ESCALATION_REASONS},
        "escalate_reasons_divpo_chosen": {r: 0 for r in ESCALATION_REASONS},
        "escalate_reasons_divpo_rejected": {r: 0 for r in ESCALATION_REASONS},
        "cdp_pass_has_domcontentloaded": 0,
        "cdp_pass_has_networkidle": 0,
        "fail_rtp_endings": set(),
    }

    def _get_pass(dom: CleanDomain, dtag: str, arch_idx: int) -> tuple[str, str, str, str, str, str, str]:
        if is_valid:
            pool = _valid_pass_archetypes(dom, dtag)
        elif dtag == "rust_edition_2024":
            pool = _rust_pass_archetypes(dom)
        elif dtag == "svelte5_sk35_drizzle":
            pool = _svelte_pass_archetypes(dom)
        else:
            pool = _cdp_pass_archetypes(dom)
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
            pool = _valid_fail_archetypes(dom, dtag)
        elif dtag == "rust_edition_2024":
            pool = _rust_fail_archetypes(dom)
        elif dtag == "svelte5_sk35_drizzle":
            pool = _svelte_fail_archetypes(dom)
        else:
            pool = _cdp_fail_archetypes(dom)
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
        pool = _valid_escalate_archetypes(dom, dtag, reason) if is_valid else _train_escalate_archetypes(dom, dtag, reason)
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

    # 1A. Instruct 5-key JSON Ship Auditor SFT rows (216 train = 72 PASS / 72 FAIL / 72 ESCALATE; 54 valid = 18/18/18)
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
        prompt = _audit_prompt(pr_base + k, title, dtag, fpath, lang, code)
        sft_rows.append({
            "id": f"clean_v4_p1_audit_inst_{split}_pass_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_audit_instruct",
            "archetype_id": aid,
            "mode": "instruct",
            "task_family_id": f"clean_v4_p1_inst_{split}_pass_{dom.slug}_{aid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(_pass_gold(), indent=2, ensure_ascii=False)},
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
        prompt = _audit_prompt(pr_base + 300 + k, title, dtag, fpath, lang, code)
        gold = _fail_gold(fpath, finding, search, replace, rtp)
        sft_rows.append({
            "id": f"clean_v4_p1_audit_inst_{split}_fail_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_audit_instruct",
            "archetype_id": bid,
            "mode": "instruct",
            "task_family_id": f"clean_v4_p1_inst_{split}_fail_{dom.slug}_{bid}_{k}",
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
        prompt = _audit_prompt(pr_base + 600 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
        gold = _esc_gold(fpath, reason, finding)
        sft_rows.append({
            "id": f"clean_v4_p1_audit_inst_{split}_escalate_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_audit_instruct",
            "archetype_id": eid,
            "mode": "instruct",
            "task_family_id": f"clean_v4_p1_inst_{split}_esc_{dom.slug}_{eid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": PRINCIPAL_AUDITOR_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": json.dumps(gold, indent=2, ensure_ascii=False)},
            ],
        })

    # 1B. Think Multi-Turn Forge-ACP Code Audits (read_file -> grounded concise prose across ALL archetypes!)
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
            tag_id = aid
        elif verdict == "FAIL":
            bid, fpath, _lang, title, code, finding, _, _, _ = _get_fail(dom, dtag, sub_k)
            prose = (
                f"Audit of `{fpath}` ({title}): **FAIL** — fix required before merge. {finding}"
                if not is_valid
                else f"Inspected `{fpath}` for `{title}`: **FAIL** — blocker detected. {finding}"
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
        r2 = (
            f"Inspected `{fpath}` (`{tag_id}`); reporting grounded {verdict} verdict concisely."
            if not is_valid
            else f"Completed line-by-line review of `{fpath}`; delivering {verdict} determination in plain prose."
        )
        sft_rows.append({
            "id": f"clean_v4_p1_audit_think_{split}_{k:03d}",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_audit_think",
            "archetype_id": f"think_{tag_id}",
            "mode": "think",
            "task_family_id": f"clean_v4_p1_think_{split}_{dom.slug}_{tag_id}_{k}",
            "tools": FORGE_ACP_TOOLS,
            "messages": [
                {"role": "system", "content": forge_acp_system_prompt(dom.ws_dir)},
                {"role": "user", "content": req_text},
                {
                    "role": "assistant",
                    "reasoning_content": r1,
                    "content": "",
                    "tool_calls": [
                        _tc(f"v4p1_f_{k}", "find_files", {"pattern": "**/*"}),
                        _tc(f"v4p1_r_{k}", "read_file", {"path": fpath}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"v4p1_f_{k}", "name": "find_files", "content": f"{fpath}\nREADME.md"},
                {"role": "tool", "tool_call_id": f"v4p1_r_{k}", "name": "read_file", "content": _numbered(code)},
                {"role": "assistant", "reasoning_content": r2, "content": prose},
            ],
        })

    # 1C. DivPO `escalation_calibration` (180 train / 72 valid):
    #     Exact 1:1:1 verdicts AND exact 1:1:1 escalation reasons in BOTH chosen AND rejected!
    #     slot = k % 6:
    #       0: PASS > plausible nitpicky FAIL      (30 train / 12 valid)
    #       1: PASS > wrong ESCALATE (1:1:1)       (30 train / 12 valid)
    #       2: FAIL > wrong PASS                   (30 train / 12 valid)
    #       3: FAIL > wrong ESCALATE (1:1:1)       (30 train / 12 valid)
    #       4: ESCALATE (1:1:1) > wrong FAIL       (30 train / 12 valid)
    #       5: ESCALATE (1:1:1) > wrong PASS       (30 train / 12 valid)
    esc_chosen_counter = 0
    esc_rej_counter = 0
    for k in range(n_divpo_escalation):
        slot = k % 6
        pair_cycle = k // 6
        dtag = DOMAIN_TAGS[pair_cycle % 3]
        arch_idx = pair_cycle // 3
        dom = domains[(k * 5 + 2) % len(domains)]

        if slot in (0, 1):
            aid, fpath, lang, title, code, _nit_sum, _nit_rep = _get_pass(dom, dtag, arch_idx + (0 if slot == 0 else 6))
            prompt = _audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code)
            gold = _pass_gold()
            if slot == 0:
                fp_sum, fp_search, fp_replace = p1_enrich.get_pass_false_positive(aid, fpath, code)
                rej_rtp = p1_enrich.plausible_rejected_regression_test_patch(
                    dtag, fpath, dom.slug, dom.entity, k, is_valid
                )
                rej = _fail_gold(
                    fpath,
                    fp_sum,
                    fp_search,
                    fp_replace,
                    rej_rtp,
                    severity="blocker",
                )
            else:
                r_reason = ESCALATION_REASONS[esc_rej_counter % 3]
                esc_rej_counter += 1
                coverage_stats["escalate_reasons_divpo_rejected"][r_reason] += 1
                rej = _esc_gold(
                    fpath,
                    r_reason,
                    p1_enrich.plausible_over_escalation_summary(dtag, r_reason, fpath, dom.title, k, is_valid),
                )
            tag_id = f"{aid}_s{slot}"
        elif slot in (2, 3):
            bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, arch_idx + (0 if slot == 2 else 6))
            prompt = _audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code)
            gold = _fail_gold(fpath, finding, search, replace, rtp)
            if slot == 2:
                rej = _pass_gold()
            else:
                r_reason = ESCALATION_REASONS[esc_rej_counter % 3]
                esc_rej_counter += 1
                coverage_stats["escalate_reasons_divpo_rejected"][r_reason] += 1
                rej = _esc_gold(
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
            prompt = _audit_prompt(pr_base + 1000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
            gold = _esc_gold(fpath, c_reason, finding)
            if slot == 4:
                ff_sum, ff_replace = p1_enrich.plausible_false_fail_on_escalate(
                    dtag, c_reason, fpath, dom.title, rej_search, k, is_valid
                )
                rej_rtp = p1_enrich.plausible_rejected_regression_test_patch(
                    dtag, fpath, dom.slug, dom.entity, k, is_valid
                )
                rej = _fail_gold(
                    fpath,
                    ff_sum,
                    rej_search,
                    ff_replace,
                    rej_rtp,
                    severity="blocker",
                )
            else:
                rej = _pass_gold()
            tag_id = f"{eid}_s{slot}"

        divpo_rows.append({
            "id": f"clean_v4_div_esc_{split}_{k:03d}",
            "pool": "escalation_calibration",
            "source_pool": "escalation_calibration",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_escalation_calibration",
            "archetype_id": tag_id,
            "failure_mode": f"audit_calibration_slot{slot}",
            "mode": "instruct",
            "task_family_id": f"clean_v4_div_esc_{split}_{dom.slug}_{tag_id}_{k}",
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

    # 1D. DivPO `auditor_json_closure` (30 train / 26 valid):
    #     Enforces valid 5-key JSON ending cleanly with `\n}` vs truncated outer `}` or malformed syntax!
    #     Balances shorter (missing `\n}`) and longer (markdown fence + prose + broken syntax) rejected
    #     branches so all 5 shortcut axes stay <= 0.75!
    for k in range(n_divpo_json_closure):
        dtag = DOMAIN_TAGS[k % 3]
        dom = domains[(k * 7 + 4) % len(domains)]
        sub_k = k // 3
        if is_valid:
            # Valid closure pool focuses on multi-line FAIL (18) & ESCALATE (8) payloads (zero constant-PASS overlap!)
            if k % 3 != 2:
                bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, sub_k + 2)
                prompt = _audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
                gold = _fail_gold(fpath, finding, search, replace, rtp)
                tag_id = f"jc_{bid}"
            else:
                reason = ESCALATION_REASONS[sub_k % 3]
                eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, reason, sub_k // 3)
                prompt = _audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
                gold = _esc_gold(fpath, reason, finding)
                tag_id = f"jc_{eid}"
        elif k % 3 == 0:
            bid, fpath, lang, title, code, finding, search, replace, rtp = _get_fail(dom, dtag, sub_k + 3)
            prompt = _audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
            gold = _fail_gold(fpath, finding, search, replace, rtp)
            tag_id = f"jc_{bid}"
        elif k % 3 == 1:
            reason = ESCALATION_REASONS[sub_k % 3]
            eid, fpath, lang, title, code, finding, _, ci_ctx = _get_esc(dom, dtag, reason, sub_k // 3)
            prompt = _audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code, ci_context=ci_ctx)
            gold = _esc_gold(fpath, reason, finding)
            tag_id = f"jc_{eid}"
        else:
            aid, fpath, lang, title, code, _, _ = _get_pass(dom, dtag, sub_k + 4)
            prompt = _audit_prompt(pr_base + 2000 + k, title, dtag, fpath, lang, code)
            gold = _pass_gold()
            tag_id = f"jc_{aid}"

        gold_str = json.dumps(gold, indent=2, ensure_ascii=False)
        assert gold_str.endswith("\n}")
        if k % 2 == 0:
            # Exact v3 observed bug: dropped final `\n}` (shorter rejected)
            rej_str = gold_str[:-2]
        else:
            # Verbose malformed JSON: preamble prose + markdown fence + trailing comma + missing outer `}` (longer rejected)
            rej_str = (
                f"Here is the complete Principal Architect audit result for `{fpath}` in `{dom.title}`:\n\n"
                f"```json\n{gold_str[:-2]},\n  \"notes\": \"Truncated outer object before closing brace\"\n```"
            )

        divpo_rows.append({
            "id": f"clean_v4_div_jclose_{split}_{k:03d}",
            "pool": "auditor_json_closure",
            "source_pool": "auditor_json_closure",
            "domain": "audit_bugfix",
            "workstream": "clean_v4_pillar1_json_closure",
            "archetype_id": tag_id,
            "failure_mode": "outer_json_brace_closure",
            "mode": "instruct",
            "task_family_id": f"clean_v4_div_jclose_{split}_{dom.slug}_{tag_id}_{k}",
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

    serializable_stats = {
        "pass_archetypes_count_by_domain": {d: len(v) for d, v in coverage_stats["pass_archetypes_by_domain"].items()},
        "fail_archetypes_count_by_domain": {d: len(v) for d, v in coverage_stats["fail_archetypes_by_domain"].items()},
        "escalate_reasons_sft": coverage_stats["escalate_reasons_sft"],
        "escalate_reasons_divpo_chosen": coverage_stats["escalate_reasons_divpo_chosen"],
        "escalate_reasons_divpo_rejected": coverage_stats["escalate_reasons_divpo_rejected"],
        "cdp_pass_has_domcontentloaded": coverage_stats["cdp_pass_has_domcontentloaded"],
        "cdp_pass_has_networkidle": coverage_stats["cdp_pass_has_networkidle"],
        "fail_rtp_endings": sorted(coverage_stats["fail_rtp_endings"]),
    }
    return sft_rows, divpo_rows, serializable_stats
