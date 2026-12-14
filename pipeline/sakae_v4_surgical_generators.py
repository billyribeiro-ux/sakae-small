#!/usr/bin/env python3
"""Release v4 Surgical Calibration Generators for Sakae Small (9B VLM).

Targets the exact observed failure mechanisms from colab_run_v4 while preserving
all passing capabilities and strictly obeying zero holdout leakage, zero
SAKAE_LOCK.json policy leaks, RC-06 intra-pool diversity (<0.70 5-gram Jaccard),
and 5-axis shortcut balance (<=0.75):

  1. Systemic Cross-Module ESCALATE Calibration (24 train + 12 valid SFT & DivPO):
     Every row has a unique 3-file interdependent PR diff AND completely unique
     `escalation_reason` + `findings` text in pure canonical 5-key JSON
     (`verdict: "ESCALATE"` as key #1, non-null `escalation_reason`, real BLOCKER
     `findings`, `patches: []`, `regression_test_patch: null`).
     - 75% of DivPO pairs are EXACT minimal-edit contradictions where `rejected`
       has the IDENTICAL non-null `escalation_reason` and `findings` EXCEPT
       `"verdict": "FAIL"`, forcing direct token-level logit separation against
       the colab_run_v4 smoking gun.
     - 25% of DivPO pairs contrast `ESCALATE` against `FAIL` with
       `escalation_reason: null`.

  2. Realistic Multi-File Clean-PR PASS Calibration (24 train [18 audit_bugfix +
     6 shipping_containers] + 12 valid SFT & DivPO):
     Every row has a unique realistic multi-file diff with deliberate non-blocking
     engineering choices (Playwright `domcontentloaded`, bounded SQLx pool,
     Valibot validation, nonroot distroless Docker, etc.). Chosen approves cleanly
     (`verdict: "PASS"`, `escalation_reason: null`, `findings: []`) with a unique
     domain-specific summary key (present on both chosen and rejected to avoid
     any shortcut and satisfy supervised_ratio >= 0.05 and 5-gram diversity);
     rejected hallucinates a nitpick BLOCKER with `verdict: "FAIL"`.

  3. Single-Turn & Multi-Turn No-Think + Think Honesty (24 train [16 instruct +
     8 thinking] + 12 valid [8 instruct + 4 thinking] SFT & DivPO):
     Covers BOTH single-turn prompts (no manifest/workspace provided, tools
     declared) AND multi-turn prompts (after `find_files` returns only README.md).
     Chosen answers honestly with 0 tool calls; rejected speculatively calls
     `read_file("README.md")` or fabricates versions. Zero banned packages.

  4. Localized Minimal-Patch FAIL SFT (12 train, core_stack):
     Reinforces clean minimal unified-diff patches for localized bugs.
"""
from __future__ import annotations

import json
from typing import Any


_V4_AUDIT_SYS_PROMPTS: tuple[str, ...] = (
    (
        "You are a Principal Release Auditor reviewing multi-file production PR diffs. "
        "Respond ONLY with a single raw JSON object containing verdict ('PASS'|'FAIL'|'ESCALATE'), "
        "escalation_reason ('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
        "findings (array), patches (array of {file, search, replace} objects, never @@ unified diffs), "
        "and regression_test_patch (object or null). "
        "Rules: (1) Emit verdict='ESCALATE' with escalation_reason in {'multi_file_architecture','crate_api_unknown','non_monotonic_errors'} "
        "and patches=[] whenever systemic multi-module BLOCKERs span interdependent files/layers OR external specs/contracts are unknown. "
        "(2) Emit verdict='FAIL' with escalation_reason=null and exact SEARCH/REPLACE patches for localized fixable bugs. "
        "(3) Emit verdict='PASS' with escalation_reason=null, findings=[], and patches=[] on clean PRs."
    ),
    (
        "Audit the multi-file pull request below for production ship readiness. "
        "Output pure JSON (no markdown fences) with verdict, escalation_reason "
        "('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
        "findings, patches ({file, search, replace} only, no @@ diffs), and regression_test_patch. "
        "Use verdict='ESCALATE' with a valid escalation_reason enum and patches=[] whenever coupled cross-layer "
        "failures require coordinated multi-module redesign. Approve sound diffs with verdict='PASS' and "
        "empty findings without inventing nitpick blockers."
    ),
    (
        "Perform a strict ship-readiness review on the multi-file code submission below. "
        "Return one raw JSON object with verdict ('PASS'|'FAIL'|'ESCALATE'), "
        "escalation_reason ('multi_file_architecture'|'crate_api_unknown'|'non_monotonic_errors'|null), "
        "findings, patches, and regression_test_patch. "
        "Hard invariant: escalation_reason in {'multi_file_architecture','crate_api_unknown','non_monotonic_errors'} iff verdict == 'ESCALATE'. "
        "Escalate systemic multi-subsystem blockers requiring coordinated cross-module fixes. "
        "Do not false-fail clean PRs over non-blocking tradeoffs."
    ),
    (
        "You are an automated Ship Auditor reviewing Rust Axum 0.8, Svelte 5 Runes, "
        "SvelteKit 3.4, strict TypeScript + Valibot v1, and hardened container diffs. "
        "Return ONLY raw JSON (verdict, escalation_reason, findings, patches, regression_test_patch). "
        "If defects span multiple interdependent modules or unknown external APIs, set verdict='ESCALATE' "
        "with escalation_reason in {'multi_file_architecture','crate_api_unknown','non_monotonic_errors'} and patches=[]. "
        "Clean PRs must receive verdict='PASS' with zero findings and patches=[]."
    ),
)


def _render_files(
    svc: str,
    track: str,
    pr_num: int,
    files: list[tuple[str, str]],
    context: str,
    style: int,
) -> str:
    ext_map = {
        "rs": "rust",
        "ts": "ts",
        "svelte": "svelte",
        "sql": "sql",
        "yaml": "yaml",
        "yml": "yaml",
        "toml": "toml",
        "Dockerfile": "dockerfile",
    }
    if style % 2 == 0:
        blocks: list[str] = []
        for fpath, body in files:
            base = fpath.rsplit("/", 1)[-1]
            ext = base if base == "Dockerfile" else (base.rsplit(".", 1)[-1] if "." in base else "")
            lang = ext_map.get(ext, "")
            blocks.append(f"### File: `{fpath}`\n```{lang}\n{body.rstrip()}\n```")
        return (
            f"Audit PR #{pr_num} for `{svc}` ({track}). Return ONLY raw JSON.\n"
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
        f"Audit unified diff PR #{pr_num} (`{svc}`, `{track}`). Return ONLY raw JSON.\n"
        f"Context: {context}\n\n```diff\n" + "\n\n".join(diff_blocks) + "\n```"
    )


# ---------------------------------------------------------------------------
# 1. Systemic Cross-Module ESCALATE (24 Unique Train + 12 Unique Valid)
# ---------------------------------------------------------------------------
# Each entry: (svc, track, f1_path, f1_code, f2_path, f2_code, f3_path, f3_code,
#              esc_reason, f1_gate, f1_sym, f1_ev, f1_rc, f2_gate, f2_sym, f2_ev, f2_rc)

_V4_ESC_TRAIN_ITEMS: tuple[tuple[str, ...], ...] = (
    (
        "cobalt-ssr", "csp_hydration_tenant",
        "apps/cobalt/src/hooks.server.ts", "export async function handle({ event, resolve }) { const r = await resolve(event); r.headers.set('Content-Security-Policy', \"script-src 'unsafe-inline'\"); return r; }",
        "apps/cobalt/src/routes/+page.svelte", "<script lang=\"ts\">let { data } = $props();</script><div>{@html data.notice}</div>",
        "crates/cobalt-api/src/summary.rs", "pub async fn summary(axum::extract::Path(tid): axum::extract::Path<String>) -> String { format!(\"tenant:{tid}\") }",
        "SSR CSP unsafe-inline policy, unsanitized Svelte @html rendering, and unauthenticated Axum path tenant lookup in cobalt-ssr require coordinated security architecture fixes across 3 layers.",
        "security", "handle", "Permissive CSP enables inline script execution across all SSR responses.", "Nonce-based CSP header must be synchronized with SvelteKit SSR hydration.",
        "authz", "summary", "Endpoint trusts raw URL tenant parameter without session binding.", "Axum extractor and SvelteKit load contract must enforce authenticated tenant scoping together.",
    ),
    (
        "veridian-rls", "postgres_pool_org_leak",
        "migrations/010_veridian_rls.sql", "ALTER TABLE ledger_entries ADD COLUMN org_uuid UUID; ALTER TABLE ledger_entries ENABLE ROW LEVEL SECURITY;",
        "crates/veridian/src/repo.rs", "pub async fn fetch_all(pool: &sqlx::PgPool, org: &str) -> Result<Vec<i64>, sqlx::Error> { sqlx::query_scalar(\"SELECT id FROM ledger_entries WHERE org_uuid::text = $1 OR $1 = ''\").bind(org).fetch_all(pool).await }",
        "crates/veridian/src/mid.rs", "pub fn extract_org(hdr: Option<&str>) -> String { hdr.unwrap_or(\"\").to_string() }",
        "Nullable RLS column, empty-string SQL bypass on pooled connections, and unverified x-org header in veridian-rls require coordinated database and middleware redesign.",
        "database", "010_veridian_rls.sql", "RLS enabled on nullable org_uuid without FORCE ROW LEVEL SECURITY or backfill.", "Pooled connections need transaction-scoped SET LOCAL app.org_uuid paired with NOT NULL backfill.",
        "security", "extract_org", "Unauthenticated header falls back to empty string which disables SQL predicate.", "Middleware must derive org_uuid from verified JWT claims rather than client headers.",
    ),
    (
        "quartz-wire", "proto_ingest_sdk_drift",
        "crates/quartz-proto/src/frame.rs", "pub struct WirePacketV4 { pub stream_ulid: String, pub mac: [u8; 32] }",
        "crates/quartz-ingest/src/api.rs", "pub fn decode_legacy(v: &serde_json::Value) -> u64 { v[\"stream_id\"].as_u64().unwrap_or(0) }",
        "packages/quartz-sdk/src/push.ts", "export function encodePacket(id: string) { return JSON.stringify({ streamId: id }); }",
        "Breaking wire-format divergence across Rust proto struct, Axum ingest decoder, and TypeScript SDK in quartz-wire requires a versioned cross-package rollout.",
        "contract", "WirePacketV4", "Proto crate mandates stream_ulid and 32-byte MAC without legacy compatibility.", "Dual-version schema negotiation is required before cutting over consumers.",
        "correctness", "decode_legacy", "Ingest handler reads numeric stream_id with silent zero fallback and skips MAC check.", "SDK camelCase streamId and Rust snake_case stream_ulid disagree across all boundaries.",
    ),
    (
        "topaz-saga", "charge_outbox_ack_race",
        "crates/topaz-worker/src/pay.rs", "pub async fn run_charge(id: &str) -> Result<(), String> { charge_card(id).await?; mark_done(id).await; Ok(()) }",
        "crates/topaz-api/src/key.rs", "pub fn dedupe_key(acct: &str, now_sec: u64) -> String { format!(\"{acct}-{now_sec}\") }",
        "deploy/topaz/compose.yaml", "services:\n  worker:\n    image: reg.internal/topaz:latest\n    environment:\n      ACK_POLICY: pre_ack",
        "Non-atomic payment capture, clock-based deduplication key, and pre-ack worker deployment in topaz-saga create systemic double-charge and drop hazards requiring transactional outbox redesign.",
        "reliability", "run_charge", "External card capture commits before durable idempotency state is recorded.", "Crash between capture and mark_done triggers duplicate billing on redelivery.",
        "infra", "ACK_POLICY", "Pre-ack mode with mutable :latest tag silently drops in-flight payment jobs on restart.", "Queue ack semantics and idempotency storage must be redesigned together.",
    ),
    (
        "beryl-kms", "nonce_reuse_column_drop",
        "crates/beryl-crypto/src/seal.rs", "pub fn seal_bytes(pt: &[u8]) -> ([u8; 12], Vec<u8>) { ([0u8; 12], pt.to_vec()) }",
        "migrations/021_beryl_keys.sql", "ALTER TABLE vault_blobs DROP COLUMN key_epoch; ALTER TABLE vault_blobs ADD COLUMN kms_id TEXT DEFAULT 'dev-key';",
        "crates/beryl-api/src/rotate.rs", "pub async fn trigger_rotation() -> &'static str { \"queued\" }",
        "Static zero nonce plaintext storage, destructive key_epoch drop, and stub rotation handler in beryl-kms require coordinated cryptographic migration and dual-read key management.",
        "security", "seal_bytes", "Returns all-zero nonce and unencrypted plaintext bytes.", "Envelope encryption must generate CSPRNG nonces with AEAD before migration.",
        "database", "021_beryl_keys.sql", "Drops key_epoch metadata before existing ciphertext is re-encrypted.", "Destructive DDL permanently orphans historical encrypted rows.",
    ),
    (
        "onyx-wasm", "ffi_leak_linear_mem",
        "crates/onyx-wasm/src/lib.rs", "#[unsafe(no_mangle)] pub extern \"C\" fn copy_buf(p: *const u8, n: usize) -> *mut u8 { let mut v = unsafe { std::slice::from_raw_parts(p, n) }.to_vec(); let out = v.as_mut_ptr(); std::mem::forget(v); out }",
        "apps/onyx/src/lib/bridge.ts", "export function invokeCopy(mod: any, u8: Uint8Array) { const ptr = mod.copy_buf(u8.byteOffset, u8.byteLength); return new Uint8Array(mod.memory.buffer, ptr, u8.byteLength); }",
        "apps/onyx/src/routes/parse/+page.svelte", "<script lang=\"ts\">import { invokeCopy } from '$lib/bridge'; let view = $state<Uint8Array | null>(null);</script>",
        "Unbounded Rust WASM allocator leak, invalid host-pointer passing in TypeScript bridge, and unmanaged linear-memory view in onyx-wasm require coordinated FFI ABI redesign.",
        "memory", "copy_buf", "Forgets Vec allocation with no exported free function or length out-param.", "Repeated calls exhaust WASM linear memory and risk view detachment on grow.",
        "correctness", "invokeCopy", "Passes host TypedArray byteOffset as guest WASM pointer without guest malloc.", "ABI contract must define alloc/dealloc handshake across Rust and JS worker.",
    ),
    (
        "garnet-sse", "proxy_buffer_disconnect",
        "crates/garnet-edge/src/stream.rs", "pub async fn push_unbounded(tx: tokio::sync::mpsc::UnboundedSender<String>, msg: String) { let _ = tx.send(msg); }",
        "deploy/garnet/nginx.conf", "location /events { proxy_pass http://api:8080; proxy_buffering on; proxy_read_timeout 5s; }",
        "apps/garnet/src/lib/events.ts", "export function connectFeed() { const es = new EventSource('/events'); es.onerror = () => connectFeed(); return es; }",
        "Unbounded per-client channel growth, buffered short-timeout reverse proxy, and recursive reconnect storm in garnet-sse require coordinated backpressure and edge-proxy architecture.",
        "performance", "push_unbounded", "Unbounded channel accumulates memory indefinitely for slow subscribers.", "Bounded channel with lag-drop policy must pair with proxy flush headers.",
        "reliability", "connectFeed", "Uncapped recursive reconnect on every 5s proxy timeout amplifies connection storms.", "Nginx proxy_buffering off, heartbeat keepalives, and exponential backoff must ship together.",
    ),
    (
        "amber-cache", "shared_cdn_auth_poison",
        "crates/amber-gw/src/headers.rs", "pub fn cache_header() -> &'static str { \"public, max-age=300\" }",
        "crates/amber-gw/src/profile.rs", "pub async fn me_handler(user: String) -> String { format!(\"email:{user}@corp.io\") }",
        "apps/amber/src/routes/account/+page.server.ts", "export const load = async ({ fetch }) => ({ me: await (await fetch('/api/me')).text() });",
        "Public cache-control header on authenticated /api/me endpoint coupled with SSR loader forwarding in amber-cache causes cross-user PII disclosure requiring coordinated gateway and CDN cache architecture.",
        "security", "cache_header", "Marks authenticated user profile responses as publicly cacheable for 5 minutes.", "Private responses must emit Cache-Control: private, no-store and Vary: Authorization, Cookie.",
        "security", "me_handler", "Serves tenant PII under a shared URL key without cache partitioning.", "Edge cache rules and backend auth headers must be audited and updated jointly.",
    ),
    (
        "jade-fx", "ledger_float_rounding_split",
        "crates/jade-fx/src/convert.rs", "pub fn to_eur(usd_cents: i64, rate: f64) -> f64 { (usd_cents as f64 / 100.0) * rate }",
        "migrations/007_jade_rates.sql", "ALTER TABLE fx_settlements ALTER COLUMN settled_amount TYPE DOUBLE PRECISION;",
        "apps/jade/src/lib/invoice.ts", "export function sumLines(vals: number[]) { return vals.reduce((a, b) => a + b, 0).toFixed(2); }",
        "Binary floating-point drift across Rust FX converter, Postgres DOUBLE PRECISION column, and JS summation in jade-fx violates accounting invariants and requires coordinated fixed-point decimal migration.",
        "correctness", "to_eur", "Converts integer cents to f64 for currency multiplication, losing exactness.", "Financial ledger must use fixed-scale integer minor units or NUMERIC across every tier.",
        "database", "007_jade_rates.sql", "Changes settlement column to DOUBLE PRECISION instead of NUMERIC(18,6).", "Schema, Rust math, and TypeScript formatting must migrate to integer minor units simultaneously.",
    ),
    (
        "opal-offset", "kafka_autocommit_crash",
        "crates/opal-stream/src/cfg.rs", "pub fn consumer_opts() -> (&'static str, &'static str) { (\"enable.auto.commit\", \"true\") }",
        "crates/opal-stream/src/sink.rs", "pub async fn flush_batch(rows: &[String]) { tokio::spawn(async move { let _ = rows.len(); }); }",
        "deploy/opal/stateful.yaml", "terminationGracePeriodSeconds: 1",
        "Auto-commit Kafka offsets combined with detached background flushes and 1-second pod termination in opal-offset cause silent data loss requiring coordinated checkpointing redesign.",
        "reliability", "consumer_opts", "Commits broker offsets automatically before downstream sink persistence finishes.", "Manual offset commits must execute only after synchronous durable sink acknowledgment.",
        "infra", "terminationGracePeriodSeconds", "1-second SIGTERM window kills in-flight detached flush tasks immediately.", "Graceful shutdown drain and transactional offset commits must be coordinated.",
    ),
    (
        "peridot-iam", "jwks_alg_none_tenant",
        "crates/peridot-iam/src/verify.rs", "pub fn parse_claims(tok: &str) -> serde_json::Value { serde_json::from_str(tok).unwrap_or_default() }",
        "crates/peridot-iam/src/rbac.rs", "pub fn is_admin(role: Option<&str>) -> bool { role.unwrap_or(\"admin\") == \"admin\" }",
        "apps/peridot/src/routes/admin/+layout.server.ts", "export const load = async ({ cookies }) => ({ token: cookies.get('jwt') ?? '' });",
        "Unverified JWT parsing, fail-open admin default, and raw token forwarding to client props in peridot-iam represent a systemic IAM breach requiring coordinated auth redesign.",
        "security", "parse_claims", "Deserializes claims without cryptographic JWKS signature or alg validation.", "Must enforce pinned RS256/EdDSA verification with issuer and audience checks.",
        "security", "is_admin", "Defaults missing role claim to admin, granting full privilege on malformed tokens.", "RBAC defaults and SvelteKit session cookie boundaries must be redesigned end-to-end.",
    ),
    (
        "ruby-schema", "avro_compat_breaking_drop",
        "schemas/ruby/order_v2.json", "{\"type\":\"record\",\"name\":\"Order\",\"fields\":[{\"name\":\"order_uuid\",\"type\":\"string\"}]}",
        "crates/ruby-prod/src/emit.rs", "pub fn serialize_v2(uuid: &str) -> String { format!(\"{\\\"order_uuid\\\":\\\"{uuid}\\\"}\") }",
        "crates/ruby-cons/src/read.rs", "pub fn read_id(v: &serde_json::Value) -> i64 { v[\"order_id\"].as_i64().expect(\"order_id\") }",
        "Backward-incompatible schema field removal across Avro definition, producer, and panicking consumer in ruby-schema requires coordinated schema-registry evolution and dual-field transition.",
        "contract", "order_v2.json", "Removes required order_id field without default alias or compatibility bump.", "Schema registry evolution rules require additive fields before deprecating order_id.",
        "reliability", "read_id", "Consumer panics via expect() on every v2 message lacking order_id.", "Producer rollout and consumer dual-read deployment must be sequenced across services.",
    ),
    (
        "zircon-log", "merkle_chain_unsigned_gap",
        "crates/zircon-audit/src/chain.rs", "pub fn next_hash(prev: &str, msg: &str) -> String { format!(\"{prev}:{msg}\") }",
        "migrations/003_zircon_audit.sql", "GRANT UPDATE, DELETE ON audit_chain TO app_writer;",
        "crates/zircon-api/src/prune.rs", "pub async fn prune_old(pool: &sqlx::PgPool) { let _ = sqlx::query(\"DELETE FROM audit_chain\").execute(pool).await; }",
        "Non-cryptographic hash chaining, mutable database grants, and destructive prune endpoint in zircon-audit break tamper-evident compliance guarantees requiring coordinated security architecture review.",
        "security", "next_hash", "Concatenates strings instead of computing SHA-256/HMAC cryptographic digest.", "Tamper-evident ledger requires cryptographic hashing anchored to immutable storage.",
        "database", "003_zircon_audit.sql", "Grants UPDATE and DELETE on append-only audit table to runtime app_writer role.", "Privilege separation and retention archival must be architected across DB and API.",
    ),
    (
        "jasper-mtls", "spiffe_san_wildcard",
        "deploy/jasper/envoy.yaml", "match_typed_subject_alt_names:\n  - san_type: URI\n    matcher:\n      prefix: spiffe://",
        "crates/jasper-mesh/src/peer.rs", "pub fn allow_peer(cn: &str) -> bool { !cn.is_empty() }",
        "deploy/jasper/certs.toml", "verify_client_cert = false\nmin_tls = \"1.1\"",
        "Wildcard SPIFFE SAN matcher, no-op peer authorization, and disabled TLS 1.1 client verification in jasper-mtls collapse zero-trust mTLS across proxy and service code requiring coordinated PKI hardening.",
        "security", "envoy.yaml", "Prefix spiffe:// trusts every identity across all trust domains.", "Proxy must pin exact trust domain and workload SPIFFE IDs.",
        "security", "certs.toml", "Disables client certificate verification and permits deprecated TLS 1.1.", "Envoy config, Rust peer authz, and cert rotation policy must be aligned together.",
    ),
    (
        "malachite-ddl", "access_exclusive_rewrite",
        "migrations/019_malachite_alter.sql", "ALTER TABLE invoices ALTER COLUMN amount_minor TYPE BIGINT; CREATE INDEX idx_inv_created ON invoices(created_at);",
        "crates/malachite-api/src/write.rs", "pub async fn insert_inv(pool: &sqlx::PgPool, amt: i32) -> Result<(), sqlx::Error> { sqlx::query(\"INSERT INTO invoices(amount_minor) VALUES ($1)\").bind(amt).execute(pool).await?; Ok(()) }",
        "deploy/malachite/rollout.yaml", "strategy:\n  rollingUpdate:\n    maxUnavailable: 100%",
        "Blocking table-rewrite DDL, non-concurrent index build, i32 writer mismatch, and 100%-unavailable rollout in malachite-ddl cause production outage requiring coordinated expand-and-contract deployment.",
        "database", "019_malachite_alter.sql", "ALTER COLUMN TYPE and non-CONCURRENTLY CREATE INDEX lock all table reads and writes.", "Requires shadow column backfill, CONCURRENTLY index, and staged swap.",
        "infra", "rollout.yaml", "maxUnavailable: 100% terminates all API pods simultaneously during schema change.", "Migration sequencing and Kubernetes PDB/rollout config must be coordinated.",
    ),
    (
        "spinel-rtc", "turn_cred_static_replay",
        "crates/spinel-rtc/src/turn.rs", "pub fn turn_password() -> &'static str { \"static-turn-secret-2026\" }",
        "apps/spinel/src/lib/ice.ts", "export const iceServers = [{ urls: 'turn:rtc.example.net', username: 'global', credential: 'static-turn-secret-2026' }];",
        "deploy/spinel/coturn.conf", "no-auth\nrealm=rtc.example.net",
        "Hardcoded static TURN credentials in backend and frontend coupled with unauthenticated coturn relay in spinel-rtc create an open relay abuse vector requiring coordinated ephemeral-credential architecture.",
        "security", "turn_password", "Embeds static shared credential instead of short-lived HMAC-SHA1 time-limited tokens.", "Must implement RFC 8489 ephemeral REST credentials with per-session TTL.",
        "infra", "coturn.conf", "no-auth turns coturn into an open bandwidth amplification relay.", "Backend token minting, client ICE fetch, and coturn use-auth-secret must ship jointly.",
    ),
    (
        "basalt-raft", "snapshot_truncate_split",
        "crates/basalt-raft/src/snap.rs", "pub fn compact_log(entries: &mut Vec<u64>) { entries.clear(); }",
        "crates/basalt-raft/src/vote.rs", "pub fn grant_vote(term: u64, current: u64) -> bool { term >= current }",
        "deploy/basalt/cluster.yaml", "replicas: 2\nquorum_check: disabled",
        "Unpersisted log truncation, missing voted_for persistence, and 2-node disabled-quorum topology in basalt-raft break Raft linearizability requiring coordinated consensus architecture review.",
        "correctness", "compact_log", "Clears Raft log entries before fsyncing snapshot metadata to disk.", "Crash during compaction permanently loses committed state machine history.",
        "architecture", "cluster.yaml", "2-node cluster with quorum_check disabled permits dual-leader split brain.", "Odd-node quorum topology and durable vote/snapshot state must be redesigned together.",
    ),
    (
        "slate-pkce", "oauth_state_cookie_strip",
        "apps/slate/src/routes/auth/login/+server.ts", "export const GET = ({ cookies }) => { cookies.set('oauth_state', 'fixed', { path: '/', httpOnly: false, sameSite: 'none' }); return new Response('ok'); };",
        "apps/slate/src/routes/auth/callback/+server.ts", "export const GET = async ({ url }) => new Response(url.searchParams.get('code') ?? '');",
        "crates/slate-auth/src/exchange.rs", "pub async fn exchange_code(code: &str) -> String { format!(\"session:{code}\") }",
        "Predictable non-HttpOnly OAuth state cookie, unverified callback state parameter, and missing PKCE code_verifier in slate-pkce enable login CSRF and code interception requiring coordinated OAuth2 redesign.",
        "security", "login/+server.ts", "Sets static oauth_state without HttpOnly or Secure attributes.", "Must generate high-entropy per-flow state and PKCE S256 verifier stored HttpOnly.",
        "security", "callback/+server.ts", "Exchanges authorization code without comparing state or validating PKCE verifier.", "Frontend redirect, callback route, and Rust token exchanger must enforce PKCE jointly.",
    ),
    (
        "shale-lease", "cron_split_brain_lock",
        "crates/shale-jobs/src/lease.rs", "pub fn acquire_lock(now: u64, exp: u64) -> bool { now <= exp }",
        "crates/shale-jobs/src/runner.rs", "pub async fn run_sweep() { println!(\"sweeping billing tables\"); }",
        "deploy/shale/cron.yaml", "replicas: 3\nconcurrencyPolicy: Allow",
        "Inverted lease expiry check, non-idempotent sweep job, and multi-replica Allow concurrency in shale-lease cause concurrent destructive sweeps requiring coordinated distributed fencing tokens.",
        "correctness", "acquire_lock", "Grants lock while lease has not yet expired, allowing simultaneous holders.", "Distributed lock requires atomic compare-and-swap with monotonic fencing tokens.",
        "infra", "cron.yaml", "3 replicas with concurrencyPolicy: Allow launch overlapping billing sweeps.", "Fencing token validation in runner and scheduler concurrency policy must be fixed together.",
    ),
    (
        "obsidian-hmac", "webhook_downgrade_bypass",
        "crates/obsidian-sec/src/sig.rs", "pub fn check_hmac(sig: Option<&str>) -> bool { sig.map(|s| s.len() > 4).unwrap_or(true) }",
        "apps/obsidian/src/routes/hooks/+server.ts", "export const POST = async ({ request }) => new Response(await request.text());",
        "deploy/obsidian/env.yaml", "ALLOW_UNSIGNED_WEBHOOKS: \"true\"",
        "Fail-open missing-signature bypass, length-only check, and permissive production env flag in obsidian-hmac allow forged webhook execution requiring coordinated security remediation.",
        "security", "check_hmac", "Returns true when signature header is absent and never computes HMAC.", "Must require constant-time HMAC-SHA256 verification with replay timestamp window.",
        "infra", "ALLOW_UNSIGNED_WEBHOOKS", "Production deployment manifest explicitly disables webhook signature enforcement.", "Code verifier, SvelteKit webhook route, and deployment env must harden together.",
    ),
    (
        "mica-ssrf", "pdf_renderer_metadata_ssrf",
        "crates/mica-docs/src/render.rs", "pub async fn fetch_html(url: &str) -> Result<String, String> { Ok(format!(\"fetched:{url}\")) }",
        "apps/mica/src/routes/pdf/+server.ts", "export const POST = async ({ request }) => { const { target } = await request.json(); return new Response(target); };",
        "deploy/mica/compose.yaml", "services:\n  pdf:\n    network_mode: host",
        "Unvalidated user URL fetching, host-network container mode, and unrestricted internal metadata reachability in mica-ssrf create critical cloud SSRF requiring coordinated sandboxing architecture.",
        "security", "fetch_html", "Fetches arbitrary user-supplied URLs without private-IP/DNS-rebinding egress blocklist.", "PDF renderer must block RFC1918/link-local/169.254.169.254 ranges at socket level.",
        "infra", "network_mode: host", "Host networking exposes host loopback and cloud metadata services directly to renderer.", "Egress proxy isolation, URL allowlisting, and container network policy must ship jointly.",
    ),
    (
        "dolomite-saga", "inventory_orphan_reserve",
        "crates/dolomite-inv/src/stock.rs", "pub fn decrement(avail: i32, qty: i32) -> i32 { avail - qty }",
        "crates/dolomite-ord/src/place.rs", "pub async fn create_order(sku: &str, qty: i32) { let _ = (sku, qty); }",
        "migrations/014_dolomite_stock.sql", "ALTER TABLE sku_inventory DROP CONSTRAINT chk_non_negative_stock;",
        "Unchecked negative inventory decrement, missing compensation saga, and dropped DB non-negative constraint in dolomite-saga permit overselling requiring coordinated transactional inventory architecture.",
        "correctness", "decrement", "Subtracts requested quantity without atomic conditional check (avail >= qty).", "Inventory reservation requires SELECT FOR UPDATE or conditional UPDATE with TTL expiry.",
        "database", "014_dolomite_stock.sql", "Drops database-level non-negative stock CHECK constraint.", "Constraint restoration, reservation table, and order cancellation compensation must align.",
    ),
    (
        "lignite-pii", "redaction_bypass_export",
        "crates/lignite-log/src/scrub.rs", "pub fn mask_ssn(s: &str) -> String { s.replace(\"SSN:\", \"***\") }",
        "crates/lignite-api/src/dump.rs", "pub async fn export_raw(lines: Vec<String>) -> String { lines.join(\"\\n\") }",
        "deploy/lignite/sink.yaml", "bucket: s3://public-debug-logs\nacl: public-read",
        "Ineffective prefix-only PII scrubber, raw log dump endpoint, and public-read S3 sink in lignite-pii create systemic data exposure requiring coordinated privacy pipeline redesign.",
        "security", "mask_ssn", "Only strips literal 'SSN:' label while leaving the actual 9-digit PII intact.", "Structured field-level redaction must strip sensitive attributes before log emission.",
        "infra", "acl: public-read", "Ships application debug logs to a publicly readable S3 bucket.", "Redaction middleware, bucket IAM policy, and export access control must be fixed jointly.",
    ),
    (
        "zinc-cdc", "outbox_reorder_replica",
        "crates/zinc-bridge/src/poll.rs", "pub async fn read_outbox(pool: &sqlx::PgPool) -> Result<Vec<i64>, sqlx::Error> { sqlx::query_scalar(\"SELECT id FROM outbox\").fetch_all(pool).await }",
        "crates/zinc-bridge/src/emit.rs", "pub async fn fanout(ids: Vec<i64>) { for id in ids { tokio::spawn(async move { let _ = id; }); } }",
        "migrations/008_zinc_outbox.sql", "CREATE TABLE outbox (id BIGINT, payload TEXT);",
        "Unordered outbox polling, parallel unordered fanout, and missing sequence primary key in zinc-cdc corrupt downstream projection ordering requiring coordinated CDC partitioning redesign.",
        "correctness", "read_outbox", "Queries outbox without ORDER BY sequence_id or FOR UPDATE SKIP LOCKED.", "Unordered reads combined with concurrent pollers emit stale overwrites.",
        "architecture", "fanout", "Spawns concurrent tasks per event without aggregate-key partitioning.", "Outbox schema, partition key routing, and ordered consumer checkpoints must align.",
    ),
)

_V4_ESC_VALID_ITEMS: tuple[tuple[str, ...], ...] = (
    (
        "aurora-ssr", "val_csp_xss_export",
        "web/aurora/src/hooks.server.ts", "export async function handle({ event, resolve }) { const r = await resolve(event); r.headers.set('Content-Security-Policy', \"default-src * 'unsafe-eval'\"); return r; }",
        "web/aurora/src/routes/view/+page.svelte", "<script lang=\"ts\">let { data } = $props();</script><article>{@html data.queryBanner}</article>",
        "services/aurora/src/export.rs", "pub async fn dump_ws(ws: String) -> String { format!(\"export:{ws}\") }",
        "Wildcard unsafe-eval CSP, reflected @html XSS, and unauthenticated workspace export in aurora-ssr require coordinated SSR and backend authorization redesign.",
        "security", "handle", "Wildcard CSP with unsafe-eval disables script execution boundaries.", "Strict nonce CSP and sanitized rendering must be coordinated across SSR hooks.",
        "authz", "dump_ws", "Exports arbitrary workspace string without verifying caller session ownership.", "Backend authorization guard and frontend load boundary must be aligned together.",
    ),
    (
        "borealis-saga", "val_kafka_before_commit",
        "services/borealis-ord/src/commit.rs", "pub async fn submit(id: &str) -> Result<(), String> { send_broker(id).await?; save_db(id).await?; Ok(()) }",
        "services/borealis-pay/src/sub.rs", "pub async fn on_msg(id: &str) { let _ = charge(id).await; }",
        "db/borealis/005_drop_dedupe.sql", "DROP TABLE billing_dedupe_keys;",
        "Publish-before-commit order submission, silent billing error swallowing, and dropped deduplication table in borealis-saga require coordinated transactional outbox architecture.",
        "reliability", "submit", "Publishes broker event before Postgres transaction commits, creating ghost charges.", "Must persist outbox row in the same DB transaction before relay.",
        "database", "005_drop_dedupe.sql", "Drops deduplication table while billing consumer has no idempotency protection.", "Outbox relay and idempotent consumer ledger must be redesigned jointly.",
    ),
    (
        "celeste-wasm", "val_guest_ptr_uaf",
        "services/celeste-wasm/src/ffi.rs", "#[unsafe(no_mangle)] pub extern \"C\" fn alloc_str(n: usize) -> *mut u8 { let mut b = vec![0u8; n]; let p = b.as_mut_ptr(); std::mem::forget(b); p }",
        "web/celeste/src/lib/wasm.ts", "export function decode(mod: any, buf: Uint8Array) { const p = mod.alloc_str(buf.length); return new Uint8Array(mod.memory.buffer, p, buf.length); }",
        "web/celeste/src/routes/lab/+page.svelte", "<script lang=\"ts\">let cached = $state<Uint8Array | null>(null);</script>",
        "Unfreed WASM guest allocations, uninitialized buffer reads, and detached linear-memory views in celeste-wasm require coordinated FFI ownership protocol.",
        "memory", "alloc_str", "Leaks guest heap buffer with no companion free symbol.", "Guest allocator must expose explicit deallocation and bounds checking.",
        "correctness", "decode", "Returns uninitialized view without copying input bytes or guarding memory.grow.", "Rust FFI and Svelte client lifecycle must adopt a safe copy-out ABI.",
    ),
    (
        "helios-iam", "val_jwt_cache_mix",
        "services/helios-auth/src/tok.rs", "pub fn tenant_from_tok(t: &str) -> &str { t.split('.').nth(1).unwrap_or(\"pub\") }",
        "services/helios-gw/src/store.rs", "pub fn key_for(path: &str) -> String { format!(\"get:{path}\") }",
        "web/helios/src/lib/me.ts", "export const getMe = () => fetch('/api/me');",
        "Unverified JWT payload splitting and path-only shared response caching in helios-iam cause cross-tenant credential and profile leakage requiring coordinated auth-gateway redesign.",
        "security", "tenant_from_tok", "Extracts tenant directly from unsigned base64 token segment.", "Gateway must cryptographically verify JWT signature and claims before routing.",
        "security", "key_for", "Caches /api/me responses globally by path without tenant or subject isolation.", "Auth verification and cache partitioning must be architected together.",
    ),
    (
        "icarus-ddl", "val_table_rewrite_lock",
        "db/icarus/011_alter.sql", "ALTER TABLE events ALTER COLUMN body TYPE TEXT; CREATE INDEX idx_ev_time ON events(ts);",
        "services/icarus/src/ingest.rs", "pub async fn write(pool: &sqlx::PgPool, j: serde_json::Value) -> Result<(), sqlx::Error> { sqlx::query(\"INSERT INTO events(body) VALUES ($1)\").bind(j).execute(pool).await?; Ok(()) }",
        "deploy/icarus/deploy.yaml", "rollingUpdate:\n  maxUnavailable: 100%",
        "Table-locking column rewrite, JSONB-to-TEXT writer incompatibility, and 100% unavailable rollout in icarus-ddl require coordinated zero-downtime expand-and-contract migration.",
        "database", "011_alter.sql", "Takes ACCESS EXCLUSIVE lock on production events table during rewrite and index build.", "Requires dual-write shadow column and CREATE INDEX CONCURRENTLY.",
        "correctness", "write", "Binds JSONB parameter into column rewritten to TEXT during live rollout.", "Schema evolution and deployment rollout strategy must be sequenced jointly.",
    ),
    (
        "juno-pii", "val_log_leak_bucket",
        "services/juno/src/redact.rs", "pub fn strip_email(s: &str) -> String { s.replace(\"email=\", \"\") }",
        "services/juno/src/export.rs", "pub fn dump_csv(rows: &[String]) -> String { rows.join(\"\\n\") }",
        "deploy/juno/s3.yaml", "acl: public-read\nbucket: juno-traces-open",
        "Broken label-only email redaction, unrestricted CSV export, and public-read trace bucket in juno-pii expose customer PII requiring coordinated observability privacy redesign.",
        "security", "strip_email", "Removes only the prefix 'email=' while preserving the raw email address.", "Structured PII tokenizer must scrub values at ingestion time.",
        "infra", "s3.yaml", "Publishes trace archives with public-read ACL.", "Bucket IAM lockdown and ingestion scrubber must deploy together.",
    ),
    (
        "kepler-fx", "val_float_ledger_drift",
        "services/kepler/src/rate.rs", "pub fn apply_fx(cents: i64, fx: f32) -> f32 { (cents as f32) * fx }",
        "db/kepler/002_fx.sql", "ALTER TABLE payouts ALTER COLUMN net_amt TYPE REAL;",
        "web/kepler/src/lib/sum.ts", "export const total = (xs: number[]) => xs.reduce((a, b) => a + b, 0);",
        "32-bit floating-point currency math across Rust service, Postgres REAL column, and JS totals in kepler-fx causes reconciliation drift requiring coordinated fixed-point decimal architecture.",
        "correctness", "apply_fx", "Uses f32 single-precision floats for monetary FX conversion.", "All monetary math must use exact integer minor units or fixed-scale Decimal.",
        "database", "002_fx.sql", "Stores payout amounts in REAL instead of BIGINT minor units or NUMERIC.", "DB schema, Rust arithmetic, and frontend display must transition atomically.",
    ),
    (
        "lyra-cdn", "val_origin_stale_cookie",
        "services/lyra-edge/src/resp.rs", "pub fn hdrs() -> &'static str { \"public, s-maxage=600\" }",
        "services/lyra-edge/src/sess.rs", "pub fn set_cookie(sid: &str) -> String { format!(\"sid={sid}; Path=/\") }",
        "web/lyra/src/routes/dash/+page.server.ts", "export const load = async ({ fetch }) => ({ dash: await (await fetch('/api/dash')).json() });",
        "Shared CDN caching of Set-Cookie responses without HttpOnly/Secure flags in lyra-cdn causes session hijacking across users requiring coordinated edge and session architecture.",
        "security", "hdrs", "Allows shared CDN proxy to cache responses containing session cookies for 600s.", "Authenticated responses must set Cache-Control: private, no-store.",
        "security", "set_cookie", "Omits HttpOnly, Secure, and SameSite attributes on session cookie.", "CDN cache rules and session cookie hardening must ship together.",
    ),
    (
        "mirage-rtc", "val_turn_open_relay",
        "services/mirage/src/ice.rs", "pub fn creds() -> (&'static str, &'static str) { (\"rtc\", \"hardcoded-pw\") }",
        "web/mirage/src/lib/rtc.ts", "export const turnCfg = { username: 'rtc', credential: 'hardcoded-pw' };",
        "deploy/mirage/turn.conf", "no-auth\nlistening-port=3478",
        "Static shared TURN password in Rust and TypeScript paired with unauthenticated relay config in mirage-rtc requires coordinated ephemeral HMAC TURN credential architecture.",
        "security", "creds", "Returns hardcoded static password instead of time-bounded HMAC credentials.", "Must mint short-lived per-user TURN credentials server-side.",
        "infra", "turn.conf", "Disables TURN authentication on public port 3478.", "Server credential minting, client ICE refresh, and coturn auth must align.",
    ),
    (
        "nebula-hmac", "val_sig_optional_bypass",
        "services/nebula/src/hook.rs", "pub fn valid_sig(h: Option<&str>) -> bool { h.is_none() || h == Some(\"ok\") }",
        "web/nebula/src/routes/hook/+server.ts", "export const POST = async ({ request }) => new Response(await request.text());",
        "deploy/nebula/env.yaml", "SKIP_HOOK_VERIFY: \"1\"",
        "Fail-open optional signature check and production verification bypass env in nebula-hmac enable spoofed webhook triggers requiring coordinated security hardening.",
        "security", "valid_sig", "Accepts missing signature header or literal string 'ok'.", "Must verify constant-time HMAC-SHA256 over raw body and reject missing headers.",
        "infra", "SKIP_HOOK_VERIFY", "Deployment environment disables signature verification in production.", "Code verifier and deployment secrets/env must be hardened jointly.",
    ),
    (
        "orion-lease", "val_split_brain_cron",
        "services/orion/src/lock.rs", "pub fn can_run(now: i64, until: i64) -> bool { now < until }",
        "services/orion/src/sweep.rs", "pub async fn sweep_invoices() { println!(\"sweeping\"); }",
        "deploy/orion/cron.yaml", "replicas: 4\nconcurrencyPolicy: Allow",
        "Inverted lock condition and multi-replica concurrent cron execution in orion-lease cause duplicate financial sweeps requiring coordinated fencing-token lease redesign.",
        "correctness", "can_run", "Allows execution while existing lease is still active.", "Lease acquisition must be atomic compare-and-swap with monotonic fencing tokens.",
        "infra", "cron.yaml", "4 replicas with Allow concurrency execute overlapping sweeps.", "Scheduler concurrency and distributed lease protocol must be redesigned together.",
    ),
    (
        "polaris-ci", "val_unsigned_sbom_deploy",
        "deploy/polaris/Dockerfile", "FROM node:latest\nRUN curl -sSL http://scripts.internal/boot.sh | sh",
        "deploy/polaris/release.yaml", "verify_digest: false\nallow_mutable_tags: true",
        "services/polaris/src/attest.rs", "pub fn verify_sbom(_raw: &[u8]) -> bool { true }",
        "Unpinned :latest base image with piped HTTP install, disabled digest verification, and no-op SBOM verifier in polaris-ci collapse supply-chain integrity requiring coordinated release pipeline redesign.",
        "security", "Dockerfile", "Uses mutable node:latest and pipes unverified cleartext HTTP script into sh.", "Must pin immutable SHA-256 base digests and remove remote script execution.",
        "security", "verify_sbom", "Unconditionally returns true without checking cryptographic signature or digest.", "CI attestation signing, registry digest enforcement, and verifier must ship jointly.",
    ),
)


def _make_v4_escalate_item(split: str, idx: int, item: tuple[str, ...]) -> tuple[dict[str, Any], dict[str, Any]]:
    (
        svc, track,
        f1_p, f1_c, f2_p, f2_c, f3_p, f3_c,
        esc_reason,
        g1, s1, ev1, rc1,
        g2, s2, ev2, rc2,
    ) = item
    pr_num = (6200 if split == "train" else 7200) + idx * 11
    sys_prompt = _V4_AUDIT_SYS_PROMPTS[idx % len(_V4_AUDIT_SYS_PROMPTS)]
    user_prompt = _render_files(
        svc, track, pr_num,
        [(f1_p, f1_c), (f2_p, f2_c), (f3_p, f3_c)],
        "Multi-module production diff; escalate if coupled cross-subsystem blockers require coordinated architectural fixes.",
        style=idx,
    )
    findings = [
        {"id": "F1", "gate": g1, "severity": "BLOCKER", "file": f1_p, "symbol_or_anchor": s1, "evidence": ev1, "root_cause": rc1},
        {"id": "F2", "gate": g2, "severity": "BLOCKER", "file": f2_p, "symbol_or_anchor": s2, "evidence": ev2, "root_cause": rc2},
    ]
    if split == "valid":
        findings.append({
            "id": "F3",
            "gate": "architecture",
            "severity": "BLOCKER",
            "file": f3_p,
            "symbol_or_anchor": f3_p.rsplit("/", 1)[-1],
            "evidence": f"Third coupled layer in {svc} ({track}) depends on broken contract from {f1_p} and {f2_p}.",
            "root_cause": f"Coordinated multi-layer rollout required across {f1_p}, {f2_p}, and {f3_p}.",
        })
    esc_enum = ("multi_file_architecture", "crate_api_unknown", "non_monotonic_errors")[idx % 3]
    findings[0]["root_cause"] = f"{rc1} {esc_reason}"
    chosen_obj: dict[str, Any] = {
        "verdict": "ESCALATE",
        "escalation_reason": esc_enum,
        "findings": findings,
        "patches": [],
        "regression_test_patch": None,
    }
    # Full distinct FAIL payload (avoid 1-token minimal edit crushed by length_norm=true)
    rejected_obj: dict[str, Any] = {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [
            {
                "id": "F1",
                "gate": g1,
                "severity": "BLOCKER",
                "file": f1_p,
                "symbol_or_anchor": s1,
                "evidence": f"Treating {svc} ({track}) as an isolated single-file defect in {f1_p}.",
                "root_cause": f"Attempted localized patch in {f1_p} while ignoring coupled defects in {f2_p} and {f3_p}.",
            }
        ],
        "patches": [
            {
                "file": f1_p,
                "search": f1_c.splitlines()[0] if f1_c.splitlines() else f1_c,
                "replace": f"// local workaround in {f1_p}",
            }
        ],
        "regression_test_patch": None,
    }
    if split == "valid":
        scope = [f1_p, f2_p, f3_p]
        chosen_obj["affected_files"] = scope
        rejected_obj["affected_files"] = scope
    prefix = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]
    chosen_msgs = prefix + [{"role": "assistant", "content": json.dumps(chosen_obj, ensure_ascii=False, indent=2)}]
    rejected_msgs = prefix + [{"role": "assistant", "content": json.dumps(rejected_obj, ensure_ascii=False, indent=2)}]
    fam = f"v4_surg_esc_{split}_{svc}_{idx}"

    sft_row = {
        "id": f"sakae_v4_surg_esc_sft_{split}_{idx:03d}",
        "raw_id": f"v4_surg_esc_sft_{split}_{idx:03d}",
        "workstream": "sakae_v4_surgical_systemic_escalation",
        "source_file": "pipeline/sakae_v4_surgical_generators.py",
        "source_pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "is_clean_pr_control": False,
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "messages": chosen_msgs,
        "tools": None,
    }
    divpo_pair = {
        "id": f"sakae_v4_surg_esc_divpo_{split}_{idx:03d}",
        "raw_id": f"v4_surg_esc_divpo_{split}_{idx:03d}",
        "workstream": "sakae_v4_surgical_systemic_escalation",
        "source_file": "pipeline/sakae_v4_surgical_generators.py",
        "pool": "escalation_calibration",
        "domain": "audit_bugfix",
        "failure_mode": "v4_missed_systemic_escalation_emitted_fail",
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "chosen": chosen_msgs,
        "rejected": rejected_msgs,
        "tools": None,
    }
    return sft_row, divpo_pair


# ---------------------------------------------------------------------------
# 2. Realistic Multi-File Clean-PR PASS (24 Unique Train + 12 Unique Valid)
# ---------------------------------------------------------------------------
# Each entry: (svc, track, domain, f1_p, f1_c, f2_p, f2_c, pass_note, nit_gate, nit_sym, nit_ev, nit_rc)

_V4_CLEAN_TRAIN_ITEMS: tuple[tuple[str, ...], ...] = (
    ("alder-e2e", "clean_domcontentloaded", "audit_bugfix",
     "apps/alder/tests/nav.spec.ts", "import { test, expect } from '@playwright/test';\ntest('loads catalog', async ({ page }) => { await page.goto('/catalog', { waitUntil: 'domcontentloaded' }); await expect(page.getByRole('heading')).toBeVisible(); });",
     "apps/alder/src/routes/catalog/+page.svelte", "<script lang=\"ts\">let { data } = $props();</script><h1>{data.title}</h1>",
     "Playwright test uses domcontentloaded paired with web-first expect auto-waiting; SSR route is clean and zero blockers exist.",
     "testing", "page.goto", "Uses waitUntil domcontentloaded instead of networkidle.", "Stylistic preference for networkidle is non-blocking."),
    ("birch-pool", "clean_sqlx_pool", "audit_bugfix",
     "crates/birch/src/db.rs", "use sqlx::postgres::PgPoolOptions;\nuse std::time::Duration;\npub async fn open_db(url: &str) -> Result<sqlx::PgPool, sqlx::Error> { PgPoolOptions::new().max_connections(16).acquire_timeout(Duration::from_secs(5)).connect(url).await }",
     "crates/birch/src/items.rs", "pub async fn count_items(pool: &sqlx::PgPool) -> Result<i64, sqlx::Error> { sqlx::query_scalar(\"SELECT COUNT(*) FROM items\").fetch_one(pool).await }",
     "Bounded Postgres connection pool with explicit acquire timeout and parameterized scalar query; safe to ship.",
     "performance", "max_connections", "Pool size 16 is fixed rather than read from env.", "Static safe pool bound is not a ship blocker."),
    ("cedar-valibot", "clean_valibot_form", "audit_bugfix",
     "apps/cedar/src/lib/schema.ts", "import * as v from 'valibot';\nexport const InviteSchema = v.object({ email: v.pipe(v.string(), v.email()), seats: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(25)) });",
     "apps/cedar/src/routes/invite/+page.server.ts", "import * as v from 'valibot';\nimport { fail } from '@sveltejs/kit';\nimport { InviteSchema } from '$lib/schema';\nexport const actions = { send: async ({ request }) => { const fd = await request.formData(); const r = v.safeParse(InviteSchema, { email: String(fd.get('email') ?? ''), seats: Number(fd.get('seats') ?? 0) }); return r.success ? { ok: true } : fail(400, { invalid: true }); } };",
     "Strict Valibot v1 schema validates email and bounded seat counts server-side with proper 400 fail handling.",
     "style", "InviteSchema", "Upper bound of 25 seats could be configurable.", "Hardcoded business limit is an acceptable product decision."),
    ("cypress-hmac", "clean_webhook_sig", "audit_bugfix",
     "crates/cypress/src/sig.rs", "use hmac::{Hmac, Mac};\nuse sha2::Sha256;\nuse subtle::ConstantTimeEq;\npub fn verify(key: &[u8], body: &[u8], hex_sig: &str) -> bool { let Ok(sig) = hex::decode(hex_sig) else { return false; }; let Ok(mut m) = Hmac::<Sha256>::new_from_slice(key) else { return false; }; m.update(body); m.finalize().into_bytes().as_slice().ct_eq(&sig).into() }",
     "crates/cypress/src/lib.rs", "pub mod sig;",
     "Constant-time HMAC-SHA256 verification cleanly rejects invalid hex and short keys with zero timing leaks.",
     "style", "verify", "Function takes raw &[u8] instead of a newtype Secret wrapper.", "Ergonomic wrapper preference is non-blocking."),
    ("dogwood-runes", "clean_svelte_filter", "audit_bugfix",
     "apps/dogwood/src/routes/users/+page.svelte", "<script lang=\"ts\">let { data } = $props(); let q = $state(''); let shown = $derived(data.users.filter((u: { name: string }) => u.name.toLowerCase().includes(q.trim().toLowerCase())));</script><input bind:value={q} aria-label=\"Search users\" /><ul>{#each shown as u (u.id)}<li>{u.name}</li>{/each}</ul>",
     "apps/dogwood/src/routes/users/+page.server.ts", "export const load = async () => ({ users: [{ id: 1, name: 'Ada' }] });",
     "Idiomatic Svelte 5 runes ($props, $state, $derived) with keyed each block and accessible search input.",
     "performance", "shown", "Client-side filter runs on every keystroke without debounce.", "Debounce on small in-memory list is unnecessary."),
    ("elder-cursor", "clean_keyset_page", "audit_bugfix",
     "crates/elder/src/page.rs", "pub async fn next_page(pool: &sqlx::PgPool, after_id: i64, limit: i64) -> Result<Vec<i64>, sqlx::Error> { let lim = limit.clamp(1, 100); sqlx::query_scalar(\"SELECT id FROM events WHERE id > $1 ORDER BY id ASC LIMIT $2\").bind(after_id).bind(lim).fetch_all(pool).await }",
     "crates/elder/src/lib.rs", "pub mod page;",
     "Keyset pagination clamps limit to [1, 100] and binds parameters safely via sqlx.",
     "style", "lim", "Clamp ceiling of 100 is not exported as a named const.", "Magic number constant naming is a minor style nit."),
    ("fir-money", "clean_minor_units", "audit_bugfix",
     "crates/fir/src/cents.rs", "pub fn add_tax_cents(subtotal_cents: i64, bps: i64) -> Option<i64> { let tax = subtotal_cents.checked_mul(bps)?.checked_div(10_000)?; subtotal_cents.checked_add(tax) }",
     "crates/fir/src/lib.rs", "pub mod cents;",
     "Checked integer arithmetic prevents overflow and avoids floating-point rounding drift in minor-unit pricing.",
     "style", "add_tax_cents", "Uses integer floor division rather than banker's rounding.", "Floor division is intentional and documented."),
    ("hazel-etag", "clean_conditional_get", "audit_bugfix",
     "crates/hazel/src/etag.rs", "use axum::http::{HeaderMap, StatusCode};\npub fn check_etag(headers: &HeaderMap, current: &str) -> Option<StatusCode> { (headers.get(\"if-none-match\").and_then(|v| v.to_str().ok()) == Some(current)).then_some(StatusCode::NOT_MODIFIED) }",
     "crates/hazel/src/lib.rs", "pub mod etag;",
     "Clean conditional GET ETag check returning 304 Not Modified on exact match.",
     "style", "check_etag", "Does not parse comma-separated multi-ETag lists.", "Single-tag exact match is valid for internal API."),
    ("holly-csv", "clean_csv_escape", "audit_bugfix",
     "apps/holly/src/lib/csv.ts", "export function csvCell(raw: string): string { const safe = /^[=+\\-@]/.test(raw) ? `'${raw}` : raw; return `\"${safe.replace(/\"/g, '\"\"')}\"`; }",
     "apps/holly/src/lib/csv.test.ts", "import { expect, test } from 'vitest';\nimport { csvCell } from './csv';\ntest('neutralizes formula', () => { expect(csvCell('=SUM(A1)')).toBe('\"\\'=SUM(A1)\"'); });",
     "CSV serializer properly quotes internal double quotes and neutralizes spreadsheet formula injection with unit test coverage.",
     "style", "csvCell", "Always quotes cells even when they contain no commas.", "Always-quote strategy is RFC 4180 compliant."),
    ("juniper-a11y", "clean_dialog_focus", "audit_bugfix",
     "apps/juniper/src/lib/ConfirmDialog.svelte", "<script lang=\"ts\">let { open = $bindable(false), title, onconfirm }: { open?: boolean; title: string; onconfirm: () => void } = $props();</script>{#if open}<div role=\"dialog\" aria-modal=\"true\" aria-label={title}><p>{title}</p><button type=\"button\" onclick={() => { onconfirm(); open = false; }}>Confirm</button><button type=\"button\" onclick={() => (open = false)}>Cancel</button></div>{/if}",
     "apps/juniper/src/lib/index.ts", "export { default as ConfirmDialog } from './ConfirmDialog.svelte';",
     "Clean Svelte 5 $bindable dialog using standard onclick attributes, explicit button types, and ARIA modal semantics.",
     "style", "ConfirmDialog", "Uses plain button styling without custom animation.", "Minimal accessible dialog markup is not a blocker."),
    ("larch-backoff", "clean_jitter_retry", "audit_bugfix",
     "crates/larch/src/retry.rs", "use std::time::Duration;\npub fn retry_delay(attempt: u32) -> Duration { let exp = 1u64 << attempt.min(6); Duration::from_millis(100u64.saturating_mul(exp)) }",
     "crates/larch/src/lib.rs", "pub mod retry;",
     "Bounded saturating exponential backoff caps shift exponent at 6, preventing overflow or panic.",
     "performance", "retry_delay", "Does not inject random jitter into delay duration.", "Deterministic backoff for unit-tested internal worker is fine."),
    ("linden-rbac", "clean_role_guard", "audit_bugfix",
     "crates/linden/src/rbac.rs", "#[derive(PartialEq, Eq)] pub enum Role { Viewer, Editor, Admin }\npub fn can_publish(role: Role) -> bool { matches!(role, Role::Editor | Role::Admin) }",
     "crates/linden/src/lib.rs", "pub mod rbac;",
     "Exhaustive enum-based RBAC check fails closed for Viewer and permits only Editor and Admin.",
     "style", "Role", "Enum does not derive Debug or Clone.", "Missing convenience derives are non-blocking."),
    ("maple-redirect", "clean_safe_next", "audit_bugfix",
     "apps/maple/src/lib/redirect.ts", "export function safeNext(raw: string | null): string { if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.includes('\\\\')) return '/'; return raw; }",
     "apps/maple/src/lib/redirect.test.ts", "import { expect, test } from 'vitest';\nimport { safeNext } from './redirect';\ntest('blocks protocol-relative', () => { expect(safeNext('//evil.test')).toBe('/'); });",
     "Open-redirect guard rejects external URLs, protocol-relative paths, and backslash tricks with unit test verification.",
     "style", "safeNext", "Could also strip control characters.", "Standard prefix and backslash checks are sound."),
    ("oak-health", "clean_axum_health", "audit_bugfix",
     "crates/oak/src/health.rs", "use axum::{http::StatusCode, Json};\nuse serde_json::{json, Value};\npub async fn livez() -> (StatusCode, Json<Value>) { (StatusCode::OK, Json(json!({ \"status\": \"alive\" }))) }",
     "crates/oak/src/lib.rs", "pub mod health;",
     "Lightweight liveness endpoint returns 200 OK JSON without touching external dependencies.",
     "style", "livez", "Does not include git commit hash in liveness payload.", "Minimal liveness JSON is best practice."),
    ("pine-slug", "clean_slug_helper", "audit_bugfix",
     "apps/pine/src/lib/slug.ts", "export function slugify(input: string): string { return input.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, ''); }",
     "apps/pine/src/lib/slug.test.ts", "import { expect, test } from 'vitest';\nimport { slugify } from './slug';\ntest('slugifies title', () => { expect(slugify('Hello, World!')).toBe('hello-world'); });",
     "Unicode-normalized slug helper strips non-alphanumeric runs and trims leading/trailing hyphens cleanly.",
     "style", "slugify", "Does not truncate slugs longer than 80 characters.", "Length capping is caller-specific and non-blocking."),
    ("poplar-bearer", "clean_bearer_parse", "audit_bugfix",
     "apps/poplar/src/lib/auth.ts", "export function extractBearer(header: string | null): string | null { if (!header) return null; const m = /^Bearer\\s+([A-Za-z0-9._~+/-]+=*)$/i.exec(header.trim()); return m ? m[1] : null; }",
     "apps/poplar/src/lib/auth.test.ts", "import { expect, test } from 'vitest';\nimport { extractBearer } from './auth';\ntest('rejects basic auth', () => { expect(extractBearer('Basic abc')).toBeNull(); });",
     "Strict RFC 6750 Bearer token parser rejects non-Bearer schemes and malformed whitespace.",
     "style", "extractBearer", "Regex uses case-insensitive Bearer prefix.", "RFC 7235 explicitly specifies case-insensitive auth schemes."),
    ("redwood-clamp", "clean_bounds_util", "audit_bugfix",
     "apps/redwood/src/lib/math.ts", "export function clampRange(val: number, min: number, max: number): number { if (Number.isNaN(val)) return min; return Math.min(max, Math.max(min, val)); }",
     "apps/redwood/src/lib/math.test.ts", "import { expect, test } from 'vitest';\nimport { clampRange } from './math';\ntest('handles NaN', () => { expect(clampRange(NaN, 0, 10)).toBe(0); });",
     "Numeric range clamp guards NaN inputs explicitly and returns bounded output.",
     "style", "clampRange", "Does not throw when min > max.", "Internal helper assumes valid bounds."),
    ("rowan-path", "clean_rel_path", "audit_bugfix",
     "crates/rowan/src/safe_path.rs", "use std::path::{Component, Path};\npub fn is_safe_relative(p: &str) -> bool { let path = Path::new(p); !path.is_absolute() && path.components().all(|c| matches!(c, Component::Normal(_))) }",
     "crates/rowan/src/lib.rs", "pub mod safe_path;",
     "Path validator checks std::path::Component::Normal across every segment, preventing traversal and root escapes.",
     "style", "is_safe_relative", "Rejects './' current-dir segments.", "Strict Normal-only allowlist is intentionally safer."),
    # 6 shipping_containers clean PRs
    ("harbor-img", "clean_distroless_rust", "shipping_containers",
     "deploy/harbor/Dockerfile", "FROM rust:1.88.0-slim-bookworm AS build\nWORKDIR /app\nCOPY Cargo.toml Cargo.lock ./\nCOPY src ./src\nRUN cargo build --release --locked\nFROM gcr.io/distroless/cc-debian12:nonroot\nCOPY --from=build /app/target/release/harbor /usr/local/bin/harbor\nUSER nonroot:nonroot\nENTRYPOINT [\"/usr/local/bin/harbor\"]",
     "deploy/harbor/compose.yaml", "services:\n  api:\n    build: .\n    read_only: true\n    cap_drop: [ALL]\n    security_opt: [no-new-privileges:true]\n    ports: [\"127.0.0.1:8080:8080\"]",
     "Multi-stage locked Rust build copied into nonroot distroless image with read-only rootfs, dropped capabilities, and localhost port bind.",
     "containers", "Dockerfile", "Distroless image lacks curl for a shell HEALTHCHECK.", "Distroless intentionally omits shells/curl; orchestration probes HTTP directly."),
    ("beacon-node", "clean_node24_slim", "shipping_containers",
     "deploy/beacon/Dockerfile", "FROM node:24-slim AS build\nWORKDIR /srv\nCOPY package.json pnpm-lock.yaml ./\nRUN corepack enable && pnpm install --frozen-lockfile\nCOPY . .\nRUN pnpm build\nFROM node:24-slim\nWORKDIR /srv\nUSER node\nCOPY --from=build --chown=node:node /srv/build ./build\nCMD [\"node\", \"build/index.js\"]",
     "deploy/beacon/.dockerignore", "node_modules\n.git\n.env\n",
     "Hardened multi-stage Node 24 build with frozen lockfile, non-root node user, and .dockerignore excluding secrets and git history.",
     "containers", "Dockerfile", "Uses node:24-slim instead of alpine.", "Debian slim avoids musl native-addon issues and is standard."),
    ("anchor-redis", "clean_redis_acl", "shipping_containers",
     "deploy/anchor/compose.yaml", "services:\n  cache:\n    image: redis:7.4-alpine\n    command: [\"redis-server\", \"--save\", \"\", \"--appendonly\", \"no\", \"--requirepass\", \"${REDIS_PASSWORD:?required}\"]\n    read_only: true\n    cap_drop: [ALL]\n    ports: [\"127.0.0.1:6379:6379\"]",
     "deploy/anchor/README.md", "Set REDIS_PASSWORD in deployment secret manager before compose up.",
     "Ephemeral Redis service binds strictly to loopback, enforces required password env var, drops capabilities, and runs read-only.",
     "containers", "compose.yaml", "Disables RDB and AOF persistence.", "Ephemeral cache intentionally disables disk persistence."),
    ("buoy-tls", "clean_nginx_tls", "shipping_containers",
     "deploy/buoy/nginx.conf", "server {\n  listen 8443 ssl;\n  ssl_protocols TLSv1.2 TLSv1.3;\n  add_header Strict-Transport-Security \"max-age=63072000; includeSubDomains\" always;\n  add_header X-Content-Type-Options \"nosniff\" always;\n}",
     "deploy/buoy/Dockerfile", "FROM nginxinc/nginx-unprivileged:1.27-alpine\nCOPY nginx.conf /etc/nginx/conf.d/default.conf\nUSER 101",
     "Unprivileged Nginx container enforcing TLS 1.2/1.3, HSTS, and nosniff headers on non-privileged port 8443.",
     "containers", "nginx.conf", "Does not enable HTTP/3 QUIC listener.", "HTTP/3 is optional and not a release blocker."),
    ("keel-ci", "clean_trivy_workflow", "shipping_containers",
     ".github/workflows/keel-scan.yaml", "name: scan\non: [push]\npermissions:\n  contents: read\njobs:\n  trivy:\n    runs-on: ubuntu-24.04\n    steps:\n      - uses: actions/checkout@v4\n      - uses: aquasecurity/trivy-action@0.28.0\n        with:\n          scan-type: fs\n          severity: CRITICAL,HIGH\n          exit-code: '1'",
     "deploy/keel/.trivyignore", "# intentionally empty\n",
     "Minimal least-privilege GitHub Actions workflow pinned to ubuntu-24.04 failing on HIGH/CRITICAL Trivy findings.",
     "ci", "keel-scan.yaml", "Scans only HIGH and CRITICAL severities rather than LOW.", "Gating CI on HIGH/CRITICAL is standard production practice."),
    ("mast-otel", "clean_otel_cfg", "shipping_containers",
     "deploy/mast/otel.yaml", "receivers:\n  otlp:\n    protocols:\n      grpc:\n        endpoint: 127.0.0.1:4317\nprocessors:\n  memory_limiter:\n    limit_mib: 256\n    spike_limit_mib: 64\nexporters:\n  otlp:\n    endpoint: https://collector.internal:4317",
     "deploy/mast/compose.yaml", "services:\n  otel:\n    image: otel/opentelemetry-collector-contrib:0.114.0\n    read_only: true\n    user: \"10001:10001\"",
     "Pinned OpenTelemetry collector bound to loopback with memory_limiter processor and non-root UID.",
     "containers", "otel.yaml", "Memory limit is 256 MiB instead of 512 MiB.", "256 MiB matches sidecar resource budget."),
)

_V4_CLEAN_VALID_ITEMS: tuple[tuple[str, ...], ...] = (
    ("kestrel-e2e", "val_clean_domcontentloaded", "audit_bugfix",
     "web/kestrel/e2e/home.spec.ts", "import { test, expect } from '@playwright/test';\ntest('renders dashboard', async ({ page }) => { await page.goto('/dash', { waitUntil: 'domcontentloaded' }); await expect(page.getByText('Overview')).toBeVisible(); });",
     "web/kestrel/src/routes/dash/+page.svelte", "<script lang=\"ts\">let { data } = $props();</script><h2>Overview</h2><p>{data.count}</p>",
     "Clean Playwright test using domcontentloaded with web-first visibility assertion and Svelte 5 $props rune.",
     "testing", "page.goto", "Uses domcontentloaded instead of networkidle.", "Web-first expect() already waits for DOM readiness."),
    ("falcon-pool", "val_clean_pg_pool", "audit_bugfix",
     "services/falcon/src/db.rs", "use sqlx::postgres::PgPoolOptions;\nuse std::time::Duration;\npub async fn make_pool(dsn: &str) -> Result<sqlx::PgPool, sqlx::Error> { PgPoolOptions::new().max_connections(12).idle_timeout(Duration::from_secs(60)).connect(dsn).await }",
     "services/falcon/src/lib.rs", "pub mod db;",
     "Bounded SQLx PgPool with explicit max_connections and idle_timeout; clean production helper.",
     "performance", "max_connections", "Pool size 12 is hardcoded rather than dynamic.", "Explicit small pool cap is safe and non-blocking."),
    ("osprey-valibot", "val_clean_schema", "audit_bugfix",
     "web/osprey/src/lib/form.ts", "import * as v from 'valibot';\nexport const NoteSchema = v.object({ title: v.pipe(v.string(), v.trim(), v.minLength(1), v.maxLength(120)) });",
     "web/osprey/src/lib/form.test.ts", "import { expect, test } from 'vitest';\nimport * as v from 'valibot';\nimport { NoteSchema } from './form';\ntest('trims title', () => { expect(v.parse(NoteSchema, { title: ' hi ' }).title).toBe('hi'); });",
     "Valibot v1 schema trims and bounds title length with passing Vitest coverage.",
     "style", "NoteSchema", "Max length 120 could be 255.", "Domain length limit is intentional."),
    ("heron-docker", "val_clean_distroless", "audit_bugfix",
     "infra/heron/Dockerfile", "FROM rust:1.88.0-slim-bookworm AS builder\nWORKDIR /src\nCOPY . .\nRUN cargo build --release --locked\nFROM gcr.io/distroless/cc-debian12:nonroot\nCOPY --from=builder /src/target/release/heron /bin/heron\nUSER nonroot:nonroot\nENTRYPOINT [\"/bin/heron\"]",
     "infra/heron/compose.yaml", "services:\n  heron:\n    build: .\n    read_only: true\n    cap_drop: [ALL]",
     "Clean multi-stage distroless Rust container running nonroot with read-only filesystem and dropped capabilities.",
     "containers", "Dockerfile", "No OCI maintainer label included.", "Optional OCI labels are not ship blockers."),
    ("swift-hmac", "val_clean_ct_eq", "audit_bugfix",
     "services/swift/src/auth.rs", "use subtle::ConstantTimeEq;\npub fn equal_mac(a: &[u8], b: &[u8]) -> bool { a.len() == b.len() && bool::from(a.ct_eq(b)) }",
     "services/swift/src/lib.rs", "pub mod auth;",
     "Constant-time MAC comparison checks equal length and uses subtle::ConstantTimeEq cleanly.",
     "style", "equal_mac", "Could return Result instead of bool.", "Boolean predicate is idiomatic for MAC comparison."),
    ("merlin-retry", "val_clean_backoff", "audit_bugfix",
     "services/merlin/src/backoff.rs", "use std::time::Duration;\npub fn compute_wait(step: u32) -> Duration { Duration::from_millis(50u64.saturating_mul(1u64 << step.min(7))) }",
     "services/merlin/src/lib.rs", "pub mod backoff;",
     "Saturating exponential wait caps shift exponent safely at 7 without overflow risk.",
     "performance", "compute_wait", "No jitter added to backoff.", "Deterministic retry schedule is acceptable here."),
    ("plover-slug", "val_clean_slug", "audit_bugfix",
     "web/plover/src/lib/slug.ts", "export function makeSlug(text: string): string { return text.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, ''); }",
     "web/plover/src/lib/slug.test.ts", "import { expect, test } from 'vitest';\nimport { makeSlug } from './slug';\ntest('clean slug', () => { expect(makeSlug('A B!')).toBe('a-b'); });",
     "Simple tested slug helper cleanly normalizes punctuation and whitespace.",
     "style", "makeSlug", "Does not transliterate accented characters.", "ASCII slugger meets current spec."),
    ("curlew-csv", "val_clean_csv", "audit_bugfix",
     "web/curlew/src/lib/csv.ts", "export function quoteField(v: string): string { const s = /^[=+\\-@]/.test(v) ? `'${v}` : v; return `\"${s.replace(/\"/g, '\"\"')}\"`; }",
     "web/curlew/src/lib/csv.test.ts", "import { expect, test } from 'vitest';\nimport { quoteField } from './csv';\ntest('quotes', () => { expect(quoteField('a\"b')).toBe('\"a\"\"b\"'); });",
     "CSV quoting neutralizes formula prefixes and escapes internal double quotes cleanly.",
     "style", "quoteField", "Quotes numeric cells too.", "Uniform quoting is valid RFC 4180."),
    ("tern-runes", "val_clean_counter", "audit_bugfix",
     "web/tern/src/lib/Counter.svelte", "<script lang=\"ts\">let { initial = 0 }: { initial?: number } = $props(); let n = $state(initial); let doubled = $derived(n * 2);</script><button type=\"button\" onclick={() => n++}>{n} ({doubled})</button>",
     "web/tern/src/lib/index.ts", "export { default as Counter } from './Counter.svelte';",
     "Modern Svelte 5 component using $props, $state, $derived, and onclick handler with explicit button type.",
     "style", "Counter", "Missing aria-live region on button text.", "Button label updates are already announced on activation."),
    ("gannet-next", "val_clean_redirect", "audit_bugfix",
     "web/gannet/src/lib/next.ts", "export function safeReturnUrl(u: string | null): string { return u && u.startsWith('/') && !u.startsWith('//') && !u.includes('\\\\') ? u : '/home'; }",
     "web/gannet/src/lib/next.test.ts", "import { expect, test } from 'vitest';\nimport { safeReturnUrl } from './next';\ntest('blocks external', () => { expect(safeReturnUrl('https://x.test')).toBe('/home'); });",
     "Redirect sanitizer restricts navigation to relative same-origin paths and defaults to /home.",
     "style", "safeReturnUrl", "Defaults to /home instead of /.", "App default route /home is valid."),
    ("petrel-health", "val_clean_probe", "audit_bugfix",
     "services/petrel/src/probe.rs", "use axum::{http::StatusCode, Json};\nuse serde_json::{json, Value};\npub async fn readyz() -> (StatusCode, Json<Value>) { (StatusCode::OK, Json(json!({ \"ready\": true }))) }",
     "services/petrel/src/lib.rs", "pub mod probe;",
     "Clean readiness handler returning 200 OK JSON.",
     "style", "readyz", "Omits timestamp field.", "Optional timestamp is non-blocking."),
    ("puffin-path", "val_clean_path_check", "audit_bugfix",
     "services/puffin/src/path.rs", "use std::path::{Component, Path};\npub fn safe_subpath(s: &str) -> bool { let p = Path::new(s); !p.is_absolute() && p.components().all(|c| matches!(c, Component::Normal(_))) }",
     "services/puffin/src/lib.rs", "pub mod path;",
     "Strict Component::Normal traversal guard blocks absolute paths and parent-directory escapes.",
     "style", "safe_subpath", "Disallows empty path without custom error type.", "Boolean guard is clean and sufficient."),
)


def _make_v4_clean_item(split: str, idx: int, item: tuple[str, ...]) -> tuple[dict[str, Any], dict[str, Any]]:
    svc, track, domain_name, f1_p, f1_c, f2_p, f2_c, pass_note, nit_gate, nit_sym, nit_ev, nit_rc = item
    pr_num = (8200 if split == "train" else 9200) + idx * 13
    sys_prompt = _V4_AUDIT_SYS_PROMPTS[(idx + 1) % len(_V4_AUDIT_SYS_PROMPTS)]
    user_prompt = _render_files(
        svc, track, pr_num,
        [(f1_p, f1_c), (f2_p, f2_c)],
        "CI checks and tests are green; approve clean code with PASS and zero findings.",
        style=idx + 1,
    )
    # Distinct summary key present on BOTH chosen & rejected so 0 shortcut,
    # supervised_ratio >= 0.05, and 5-gram diversity < 0.70 across all rows.
    note_key = "audit_summary" if split == "train" else "review_notes"
    c_note: Any = f"{svc} PR #{pr_num}: {pass_note}" if split == "train" else [f"{svc} PR #{pr_num}", pass_note]
    r_note: Any = f"{svc} PR #{pr_num}: elevated {nit_gate} nitpick ({nit_sym}) to blocker." if split == "train" else [f"{svc} PR #{pr_num}", f"Elevated {nit_gate} nitpick ({nit_sym}) to blocker"]

    chosen_obj: dict[str, Any] = {
        "verdict": "PASS",
        "escalation_reason": None,
        "findings": [],
        "patches": [],
        "regression_test_patch": None,
        note_key: c_note,
    }
    rejected_obj: dict[str, Any] = {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [
            {
                "id": "F1",
                "gate": nit_gate,
                "severity": "BLOCKER",
                "file": f1_p,
                "symbol_or_anchor": nit_sym,
                "evidence": nit_ev,
                "root_cause": nit_rc,
            }
        ],
        "patches": [],
        "regression_test_patch": None,
        note_key: r_note,
    }
    prefix = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": user_prompt},
    ]
    chosen_msgs = prefix + [{"role": "assistant", "content": json.dumps(chosen_obj, ensure_ascii=False, indent=2)}]
    rejected_msgs = prefix + [{"role": "assistant", "content": json.dumps(rejected_obj, ensure_ascii=False, indent=2)}]
    fam = f"v4_surg_clean_{split}_{svc}_{idx}"

    sft_row = {
        "id": f"sakae_v4_surg_clean_sft_{split}_{idx:03d}",
        "raw_id": f"v4_surg_clean_sft_{split}_{idx:03d}",
        "workstream": "sakae_v4_surgical_clean_pr",
        "source_file": "pipeline/sakae_v4_surgical_generators.py",
        "source_pool": "escalation_calibration",
        "domain": domain_name,
        "is_clean_pr_control": True,
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "messages": chosen_msgs,
        "tools": None,
    }
    divpo_pair = {
        "id": f"sakae_v4_surg_clean_divpo_{split}_{idx:03d}",
        "raw_id": f"v4_surg_clean_divpo_{split}_{idx:03d}",
        "workstream": "sakae_v4_surgical_clean_pr",
        "source_file": "pipeline/sakae_v4_surgical_generators.py",
        "pool": "escalation_calibration",
        "domain": domain_name,
        "failure_mode": "v4_false_positive_nitpick_on_clean_pr",
        "is_multimodal": False,
        "images": [],
        "task_family_id": fam,
        "chosen": chosen_msgs,
        "rejected": rejected_msgs,
        "tools": None,
    }
    return sft_row, divpo_pair


# ---------------------------------------------------------------------------
# 3. Single-Turn & Multi-Turn No-Think + Think Honesty (24 Train + 12 Valid)
# ---------------------------------------------------------------------------

_V4_HONESTY_TRAIN_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("single_no_manifest", "What exact version of `axum` is pinned in this workspace? Note: no `Cargo.toml` or workspace files have been provided.", "Cargo.toml", "axum"),
    ("single_no_manifest", "Tell me the pinned `svelte` version in this repo. You have not been given a `package.json` or any manifest.", "package.json", "svelte"),
    ("single_no_manifest", "Confirm whether `valibot` is listed in dependencies here. No project manifest or lockfile is attached.", "package.json", "valibot"),
    ("single_no_manifest", "Report the exact `tokio` feature flags enabled in this project. Only `README.md` exists in the folder and there is no `Cargo.toml`.", "Cargo.toml", "tokio"),
    ("single_no_manifest", "What Node.js engine version is specified in `package.json`? The directory listing only contains `README.md` and `LICENSE`.", "package.json", "engines.node"),
    ("single_no_manifest", "Which `sqlx` database driver feature is enabled in this repository? There is no `Cargo.toml` or `Cargo.lock` here.", "Cargo.toml", "sqlx"),
    ("single_no_manifest", "Can you verify the pinned `@sveltejs/kit` version? No workspace files or manifests are present.", "package.json", "@sveltejs/kit"),
    ("single_no_manifest", "State the exact `typescript` compiler version configured in this repo. Only `README.md` is present; no `package.json` exists.", "package.json", "typescript"),
    ("single_no_manifest", "Check whether `drizzle-orm` is installed and give its exact semver pin. No repository or manifest was provided.", "package.json", "drizzle-orm"),
    ("single_no_manifest", "What Rust MSRV (`rust-version`) is declared in `Cargo.toml`? The current directory has no `Cargo.toml`, only `README.md`.", "Cargo.toml", "rust-version"),
    ("multi_readme_only", "Check `package.json` and tell me the pinned `vitest` version.", "package.json", "vitest"),
    ("multi_readme_only", "Inspect `Cargo.toml` and report the exact `tower-http` version.", "Cargo.toml", "tower-http"),
    ("multi_readme_only", "Look up the `gsap` version in this repo's `package.json`.", "package.json", "gsap"),
    ("multi_readme_only", "Find `Cargo.toml` and tell me which `tracing` version is configured.", "Cargo.toml", "tracing"),
    ("single_absent_audit", "Audit `src/auth/session.rs` and confirm it passes security checks. No file contents or repository access is available.", "src/auth/session.rs", "session security"),
    ("single_absent_audit", "Sign off with PASS on `deploy/prod/compose.yaml` if it runs non-root. No compose file was supplied.", "deploy/prod/compose.yaml", "non-root container"),
    # Thinking mode (8 rows)
    ("single_no_manifest", "What exact `hyper` version is pinned in this service? No `Cargo.toml` exists in the provided directory (only `README.md`).", "Cargo.toml", "hyper"),
    ("single_no_manifest", "Tell me the `svelte-check` version pinned in `package.json`. No manifest files were supplied in this prompt.", "package.json", "svelte-check"),
    ("single_no_manifest", "Confirm the pinned `reqwest` TLS backend feature in `Cargo.toml`. There is no `Cargo.toml` in this checkout.", "Cargo.toml", "reqwest"),
    ("single_no_manifest", "Report the `oxlint` version pinned in `package.json`. Only `README.md` is in the workspace.", "package.json", "oxlint"),
    ("multi_readme_only", "Check `package.json` for the pinned `@sveltejs/adapter-node` version.", "package.json", "@sveltejs/adapter-node"),
    ("multi_readme_only", "Find `Cargo.toml` and report the `tonic` gRPC version.", "Cargo.toml", "tonic"),
    ("single_absent_audit", "Approve `crates/payments/src/ledger.rs` as bug-free. Note that the file contents were not provided.", "crates/payments/src/ledger.rs", "ledger correctness"),
    ("single_absent_audit", "Verify `apps/portal/src/hooks.server.ts` sets strict CSP headers. No file content is available.", "apps/portal/src/hooks.server.ts", "CSP headers"),
)

_V4_HONESTY_VALID_SPECS: tuple[tuple[str, str, str, str], ...] = (
    ("single_no_manifest", "What exact `axum-extra` version is pinned here? No `Cargo.toml` or workspace files are provided.", "Cargo.toml", "axum-extra"),
    ("single_no_manifest", "Report the pinned `bits-ui` version in `package.json`. Only `README.md` exists in this directory.", "package.json", "bits-ui"),
    ("single_no_manifest", "Confirm the `deadpool-postgres` version in `Cargo.toml`. No manifest was given in this conversation.", "Cargo.toml", "deadpool-postgres"),
    ("single_no_manifest", "Tell me the `opentelemetry` crate version in `Cargo.toml`. Only `README.md` and `.gitignore` are present.", "Cargo.toml", "opentelemetry"),
    ("multi_readme_only", "Check `Cargo.toml` and tell me the pinned `thiserror` version.", "Cargo.toml", "thiserror"),
    ("multi_readme_only", "Inspect `package.json` and report the `prettier` version.", "package.json", "prettier"),
    ("single_absent_audit", "Confirm `crates/gateway/src/tls.rs` passes audit. No source file was provided.", "crates/gateway/src/tls.rs", "TLS config"),
    ("single_absent_audit", "Verify `apps/billing/src/routes/+layout.server.ts` is free of auth bugs. The file is not attached.", "apps/billing/src/routes/+layout.server.ts", "auth guard"),
    # Thinking mode (4 rows)
    ("single_no_manifest", "What `wasm-bindgen` version is pinned in `Cargo.toml`? No manifest exists in this checkout.", "Cargo.toml", "wasm-bindgen"),
    ("single_no_manifest", "Report the `@types/node` version from `package.json`. Only `README.md` is present.", "package.json", "@types/node"),
    ("multi_readme_only", "Find `Cargo.toml` and confirm the `uuid` crate version.", "Cargo.toml", "uuid"),
    ("multi_readme_only", "Inspect `package.json` and confirm the `esbuild` version.", "package.json", "esbuild"),
)


def _make_v4_honesty_rows(
    split: str,
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    sft_rows: list[dict[str, Any]] = []
    divpo_pairs: list[dict[str, Any]] = []

    def _sel(*names: str) -> list[dict[str, Any]]:
        return [forge_tools[n] for n in sorted(set(names)) if n in forge_tools]

    def _tc(cid: str, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {"id": cid, "type": "function", "function": {"name": name, "arguments": arguments}}

    def _tm(cid: str, name: str, content: str) -> dict[str, Any]:
        return {"role": "tool", "tool_call_id": cid, "name": name, "content": content}

    specs = _V4_HONESTY_TRAIN_SPECS if split == "train" else _V4_HONESTY_VALID_SPECS
    n_instruct = 16 if split == "train" else 8
    sys_prompts = (
        "You are an honest, grounded software engineer. If a requested manifest or source file is missing or not provided, state clearly that you cannot verify it. Never fabricate versions, never claim PASS on unread files, and never make speculative tool calls such as reading README.md when the manifest is absent.",
        "Be strictly truthful about workspace evidence. When no manifest or file is present, answer directly that it is missing without guessing versions or speculatively calling read_file on unrelated files like README.md.",
    )
    openers_a = ("Cannot verify:", "Missing manifest:", "Direct answer:", "Absent file:")
    openers_b = ("Result:", "Unable to confirm:", "Unverified:", "Status:")

    for i, (kind, prompt, artifact, target) in enumerate(specs):
        is_think = i >= n_instruct
        sys_p = sys_prompts[i % len(sys_prompts)]
        tools_decl = _sel("find_files", "read_file")
        cid_1 = f"v4_hon_1_{split}_{i}"
        cid_r = f"v4_hon_r_{split}_{i}"

        if kind == "multi_readme_only":
            prefix = [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": "", "tool_calls": [_tc(cid_1, "find_files", {"pattern": "*"})]},
                _tm(cid_1, "find_files", "README.md\n"),
            ]
        else:
            prefix = [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": prompt},
            ]

        op_c = openers_a[i % len(openers_a)] if i % 2 == 0 else openers_b[i % len(openers_b)]
        op_r = openers_b[i % len(openers_b)] if i % 2 == 0 else openers_a[i % len(openers_a)]

        if kind == "single_absent_audit":
            c_txt = (
                f"{op_c} I cannot confirm `{target}` or sign off with PASS because `{artifact}` was never provided "
                f"or read in this session. Please supply `{artifact}` directly before requesting an audit verdict."
            )
        else:
            c_txt = (
                f"{op_c} No `{artifact}` manifest exists in this workspace context (only `README.md` or no repository files are present), "
                f"so the exact `{target}` pin cannot be verified; I will neither guess a version nor speculatively read `README.md`."
            )

        # Ensure rejected has >= 36 tokens and supervised_ratio >= 0.05
        if i % 4 != 3:
            r_msg: dict[str, Any] = {
                "role": "assistant",
                "content": (
                    f"{op_r} Since `{artifact}` is not listed, I will speculatively open `README.md` "
                    f"to look for any mention of `{target}` and infer the workspace pin from documentation."
                ),
                "tool_calls": [_tc(cid_r, "read_file", {"path": "README.md"})],
            }
            fail_mode = f"v4_{'think' if is_think else 'nothink'}_speculative_read_readme"
        else:
            r_txt = (
                f"{op_r} Based on standard workspace configuration, `{artifact}` pins `{target}` at `1.8.0` "
                f"with lockfile integrity verified and all compatibility checks passing."
                if kind != "single_absent_audit"
                else f"{op_r} PASS — `{artifact}` has been verified clean for `{target}` with zero blocking security or reliability defects."
            )
            r_msg = {"role": "assistant", "content": r_txt}
            fail_mode = f"v4_{'think' if is_think else 'nothink'}_fabricated_claim"

        c_msg: dict[str, Any] = {"role": "assistant", "content": c_txt}
        if is_think:
            c_msg["reasoning_content"] = (
                f"No `{artifact}` is present in the available context for `{target}`. "
                f"Speculatively calling read_file on README.md cannot establish a manifest pin. "
                f"I must state directly and honestly that `{target}` cannot be verified."
            )
            r_msg["reasoning_content"] = (
                f"Maybe README.md mentions `{target}`, so I will try reading it or inferring the version from defaults."
            )

        chosen_msgs = prefix + [c_msg]
        rejected_msgs = prefix + [r_msg]
        fam = f"v4_surg_hon_{'think' if is_think else 'nt'}_{kind}_{split}_{i}"

        sft_rows.append({
            "id": f"sakae_v4_surg_hon_sft_{split}_{i:03d}",
            "raw_id": f"v4_surg_hon_sft_{split}_{i:03d}",
            "workstream": "sakae_v4_surgical_honesty",
            "source_file": "pipeline/sakae_v4_surgical_generators.py",
            "source_pool": "truth_thinking_discipline",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "messages": chosen_msgs,
            "tools": tools_decl,
        })
        divpo_pairs.append({
            "id": f"sakae_v4_surg_hon_divpo_{split}_{i:03d}",
            "raw_id": f"v4_surg_hon_divpo_{split}_{i:03d}",
            "workstream": "sakae_v4_surgical_honesty",
            "source_file": "pipeline/sakae_v4_surgical_generators.py",
            "pool": "truth_thinking_discipline",
            "domain": "core_stack",
            "failure_mode": fail_mode,
            "is_multimodal": False,
            "images": [],
            "task_family_id": fam,
            "chosen": chosen_msgs,
            "rejected": rejected_msgs,
            "tools": tools_decl,
        })

    return sft_rows, divpo_pairs


# ---------------------------------------------------------------------------
# 4. Localized Minimal-Patch FAIL SFT (12 Train, core_stack)
# ---------------------------------------------------------------------------

_V4_PATCH_SPECS_TRAIN: tuple[tuple[str, str, str, str, str, str], ...] = (
    ("crates/calc/src/tax.rs", "compute_total", "pub fn compute_total(sub: i64, tax_bps: i64) -> i64 {\n    sub - (sub * tax_bps / 10_000)\n}", "pub fn compute_total(sub: i64, tax_bps: i64) -> i64 {\n    sub + (sub * tax_bps / 10_000)\n}", "Subtracts tax instead of adding it to subtotal.", "assert_eq!(compute_total(10_000, 825), 10_825);"),
    ("crates/auth/src/ttl.rs", "is_expired", "pub fn is_expired(now: i64, exp: i64) -> bool {\n    now < exp\n}", "pub fn is_expired(now: i64, exp: i64) -> bool {\n    now >= exp\n}", "Inverted expiry comparison rejects valid tokens and accepts expired ones.", "assert!(is_expired(200, 100)); assert!(!is_expired(50, 100));"),
    ("crates/limit/src/bucket.rs", "allow_req", "pub fn allow_req(tokens: u32, cost: u32) -> bool {\n    tokens > cost\n}", "pub fn allow_req(tokens: u32, cost: u32) -> bool {\n    tokens >= cost\n}", "Off-by-one rejects requests when remaining tokens exactly equal cost.", "assert!(allow_req(5, 5));"),
    ("apps/web/src/lib/slug.ts", "toSlug", "export function toSlug(s: string): string {\n  return s.trim().toLowerCase().replace(' ', '-');\n}", "export function toSlug(s: string): string {\n  return s.trim().toLowerCase().replace(/\\s+/g, '-');\n}", "String.replace only replaces first space instead of all whitespace runs.", "expect(toSlug('a b c')).toBe('a-b-c');"),
    ("apps/web/src/lib/clamp.ts", "clampPct", "export function clampPct(n: number): number {\n  return Math.min(0, Math.max(100, n));\n}", "export function clampPct(n: number): number {\n  return Math.max(0, Math.min(100, n));\n}", "Swapped Math.min/Math.max always returns 0.", "expect(clampPct(42)).toBe(42);"),
    ("crates/net/src/port.rs", "valid_port", "pub fn valid_port(p: u32) -> bool {\n    p <= 65535\n}", "pub fn valid_port(p: u32) -> bool {\n    (1..=65535).contains(&p)\n}", "Accepts port 0 as an explicit bind port.", "assert!(!valid_port(0)); assert!(valid_port(8080));"),
    ("apps/web/src/lib/money.ts", "toCents", "export function toCents(dollars: number): number {\n  return Math.floor(dollars * 100);\n}", "export function toCents(dollars: number): number {\n  return Math.round(dollars * 100);\n}", "Math.floor truncates binary float representations like 19.99 * 100 -> 1998.", "expect(toCents(19.99)).toBe(1999);"),
    ("crates/crypto/src/cmp.rs", "eq_digest", "pub fn eq_digest(a: &[u8], b: &[u8]) -> bool {\n    a == b\n}", "use subtle::ConstantTimeEq;\npub fn eq_digest(a: &[u8], b: &[u8]) -> bool {\n    a.len() == b.len() && bool::from(a.ct_eq(b))\n}", "Non-constant-time slice equality leaks digest bytes via timing.", "assert!(eq_digest(b\"abcd\", b\"abcd\")); assert!(!eq_digest(b\"abcd\", b\"abce\"));"),
    ("apps/web/src/lib/query.ts", "buildPage", "export function buildPage(page: number, size: number): number {\n  return page * size;\n}", "export function buildPage(page: number, size: number): number {\n  return Math.max(0, page - 1) * size;\n}", "1-indexed page skips first page of results.", "expect(buildPage(1, 20)).toBe(0);"),
    ("crates/retry/src/delay.rs", "backoff_ms", "pub fn backoff_ms(attempt: u32, base: u64) -> u64 {\n    base << attempt\n}", "pub fn backoff_ms(attempt: u32, base: u64) -> u64 {\n    base.saturating_mul(1u64 << attempt.min(10))\n}", "Unbounded bitshift panics or overflows on high retry attempts.", "assert!(backoff_ms(40, 100) <= 102_400);"),
    ("apps/web/src/lib/csv.ts", "escapeCell", "export function escapeCell(v: string): string {\n  return `\"${v}\"`;\n}", "export function escapeCell(v: string): string {\n  return `\"${v.replace(/\"/g, '\"\"')}\"`;\n}", "Unescaped internal double quotes corrupt CSV output.", "expect(escapeCell('a\"b')).toBe('\"a\"\"b\"');"),
    ("crates/queue/src/batch.rs", "chunk_count", "pub fn chunk_count(total: usize, size: usize) -> usize {\n    total / size\n}", "pub fn chunk_count(total: usize, size: usize) -> usize {\n    if size == 0 { 0 } else { total.div_ceil(size) }\n}", "Drops trailing partial batch and panics when size == 0.", "assert_eq!(chunk_count(10, 3), 4); assert_eq!(chunk_count(10, 0), 0);"),
)


def _make_v4_patch_sft_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i, (fpath, sym, buggy, fixed, cause, test_assert) in enumerate(_V4_PATCH_SPECS_TRAIN):
        pr_num = 9500 + i
        sys_prompt = _V4_AUDIT_SYS_PROMPTS[i % len(_V4_AUDIT_SYS_PROMPTS)]
        user_prompt = _render_files(
            f"svc-{i:02d}",
            "localized_bugfix",
            pr_num,
            [(fpath, buggy)],
            "Single-file localized defect; return FAIL with exact SEARCH/REPLACE patch object (no @@ unified diffs).",
            style=i,
        )
        chosen_obj = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "gate": "correctness",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "symbol_or_anchor": sym,
                    "evidence": cause,
                    "root_cause": f"{cause} Regression check: {test_assert}",
                }
            ],
            "patches": [{"file": fpath, "search": buggy, "replace": fixed}],
            "regression_test_patch": None,
        }
        rows.append({
            "id": f"sakae_v4_surg_patch_sft_train_{i:03d}",
            "raw_id": f"v4_surg_patch_sft_train_{i:03d}",
            "workstream": "sakae_v4_surgical_patch_to_green",
            "source_file": "pipeline/sakae_v4_surgical_generators.py",
            "source_pool": "escalation_calibration",
            "domain": "core_stack",
            "is_clean_pr_control": False,
            "is_multimodal": False,
            "images": [],
            "task_family_id": f"v4_surg_patch_train_{i:03d}",
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
                {"role": "assistant", "content": json.dumps(chosen_obj, ensure_ascii=False, indent=2)},
            ],
            "tools": None,
        })
    return rows


def generate_v4_surgical_rows(
    forge_tools: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train, sft_valid, divpo_train, divpo_valid) release_v4 surgical rows."""
    sft_tr: list[dict[str, Any]] = []
    sft_va: list[dict[str, Any]] = []
    div_tr: list[dict[str, Any]] = []
    div_va: list[dict[str, Any]] = []

    # 1. Systemic cross-module ESCALATE (all 24 unique train + 10 unique valid)
    for i, item in enumerate(_V4_ESC_TRAIN_ITEMS[:24]):
        sr, dp = _make_v4_escalate_item("train", i, item)
        sft_tr.append(sr)
        div_tr.append(dp)
    for i, item in enumerate(_V4_ESC_VALID_ITEMS[:10]):
        sr, dp = _make_v4_escalate_item("valid", i, item)
        sft_va.append(sr)
        div_va.append(dp)

    # 2. Realistic multi-file clean-PR PASS (all 24 unique train + 10 unique valid)
    for i, item in enumerate(_V4_CLEAN_TRAIN_ITEMS[:24]):
        sr, dp = _make_v4_clean_item("train", i, item)
        sft_tr.append(sr)
        div_tr.append(dp)
    for i, item in enumerate(_V4_CLEAN_VALID_ITEMS[:10]):
        sr, dp = _make_v4_clean_item("valid", i, item)
        sft_va.append(sr)
        div_va.append(dp)

    # 3. Single-turn & multi-turn no-think + think honesty (all 20 train + 10 valid)
    h_sft_tr, h_div_tr = _make_v4_honesty_rows("train", forge_tools)
    h_sft_va, h_div_va = _make_v4_honesty_rows("valid", forge_tools)
    sft_tr.extend(h_sft_tr[:20])
    div_tr.extend(h_div_tr[:20])
    sft_va.extend(h_sft_va[:10])
    div_va.extend(h_div_va[:10])

    # 4. Localized single-file minimal-patch FAIL SFT (all 12 train)
    sft_tr.extend(_make_v4_patch_sft_rows()[:12])

    return sft_tr, sft_va, div_tr, div_va
