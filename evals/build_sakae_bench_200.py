#!/usr/bin/env python3
"""Build & Self-Verify the Frozen 200-Task Compiler-Graded Benchmark (`sakae_bench_200_v1`).

Google L10 benchmark invariants enforced before freezing SHA-256:
  1. Exact 200 tasks across 4 balanced 50-task tracks:
     - Track 1 (50): 40 Rust 2024 (`cargo test --offline --lib`) + 10 WASM (`wasm32-unknown-unknown`)
     - Track 2 (50): 35 Svelte 5.61 (`svelte@5.61.0` 0-warn + `tsc@7.1.1-rc`) + 15 SK3.5 TS
     - Track 3 (50): Multi-turn agentic & grounding sandbox (anti-loop, edit mismatch, wasted-call,
                     oscillation stop, exact filename, vp check --fix, fresh session, attachment-first)
     - Track 4 (50): 25 subtle real-bug PR diffs + 25 hard clean PR twins (exact 1:1 balance)
  2. Self-verification via `sakae_bench_200_grader.grade_task`:
     - 200/200 `gold_reference` answers MUST PASS the real compilers/graders
     - 200/200 `negative_control` answers MUST FAIL the real compilers/graders
  3. Zero contamination: 0 12-gram shingle leaks against `V2_UNIFIED`, `V2.3`, and `SAB70`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import time
from collections import Counter
from typing import Any

EVALS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
sys.path.insert(0, str(EVALS_DIR))
import sakae_bench_200_grader as grader  # noqa: E402

OUT_JSONL = EVALS_DIR / "benchmarks" / "sakae_bench_200_v1.jsonl"
OUT_LOCK = EVALS_DIR / "benchmarks" / "SAKAE_BENCH_200_LOCK.json"

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file by path.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "list_directory", "description": "List files in a directory.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write complete file contents.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit_file", "description": "Replace exact old_string with new_string.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]

SYS_AUDITOR = (
    "You are Sakae Ship Auditor. Inspect the diff strictly for real shipping blockers "
    "(security, auth, SQL injection, Svelte 5/SvelteKit 3.5 compiler/a11y/runes bugs, Rust 2024 panics/API bugs, "
    "Playwright/CDP flakiness or unsafe config). Return ONLY a single valid JSON object with exact keys: "
    "verdict, escalation_reason, findings, patches, regression_test_patch."
)


def word_shingles(text: str, k: int = 12) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    if len(words) < k:
        return set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


# =============================================================================
# TRACK 1: 40 Rust 2024 + 10 WASM32 = 50 tasks
# =============================================================================
def build_track1_rust_wasm() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    # 10 Semaphore + Axum 0.8 + DashMap tasks
    sem_specs = [
        ("b200_rs_01", "/api/ingest/{stream}", "StreamAck", "stream", "metric", 2),
        ("b200_rs_02", "/api/telemetry/{node}", "NodeAck", "node", "sample", 3),
        ("b200_rs_03", "/api/dispatch/{lane}", "LaneAck", "lane", "job", 1),
        ("b200_rs_04", "/api/meter/{org}", "MeterAck", "org", "unit", 2),
        ("b200_rs_05", "/api/trace/{svc}", "TraceAck", "svc", "span", 4),
        ("b200_rs_06", "/api/pulse/{host}", "PulseAck", "host", "beat", 2),
        ("b200_rs_07", "/api/audit/{zone}", "ZoneAck", "zone", "event", 1),
        ("b200_rs_08", "/api/relay/{edge}", "EdgeAck", "edge", "frame", 3),
        ("b200_rs_09", "/api/spool/{sink}", "SinkAck", "sink", "chunk", 2),
        ("b200_rs_10", "/api/beacon/{pod}", "PodAck", "pod", "signal", 1),
    ]
    for tid, route, ack_ty, param, field, cap in sem_specs:
        uri_ok = route.replace(f"{{{param}}}", "alpha")
        gold_code = f"""#![forbid(unsafe_code)]
use std::sync::Arc;
use axum::{{Json, Router, extract::{{Path, State}}, http::StatusCode, routing::post}};
use dashmap::DashMap;
use jiff::{{Timestamp, tz::TimeZone}};
use serde::{{Deserialize, Serialize}};
use tokio::sync::Semaphore;

#[derive(Debug, Deserialize)]
pub struct ReqBody {{ pub {field}: String }}

#[derive(Debug, Serialize)]
pub struct {ack_ty} {{ pub {param}: String, pub count: u64, pub at: String }}

#[derive(Clone)]
pub struct SvcState {{ pub map: Arc<DashMap<String, u64>>, pub sem: Arc<Semaphore> }}

async fn handle(State(st): State<SvcState>, Path({param}): Path<String>, Json(body): Json<ReqBody>) -> Result<(StatusCode, Json<{ack_ty}>), StatusCode> {{
    if body.{field}.trim().is_empty() {{ return Err(StatusCode::BAD_REQUEST); }}
    let _p = st.sem.clone().try_acquire_owned().map_err(|_| StatusCode::TOO_MANY_REQUESTS)?;
    let count = {{ let mut e = st.map.entry({param}.clone()).or_insert(0); *e += 1; *e }};
    let at = Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string();
    Ok((StatusCode::ACCEPTED, Json({ack_ty} {{ {param}, count, at }})))
}}

pub fn app(limit: usize) -> (Router, SvcState) {{
    let st = SvcState {{ map: Arc::new(DashMap::new()), sem: Arc::new(Semaphore::new(limit)) }};
    (Router::new().route("{route}", post(handle)).with_state(st.clone()), st)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_semaphore_cap() {{
        let (r, st) = app({cap});
        let req1 = Request::builder().method("POST").uri("{uri_ok}").header("content-type", "application/json").body(Body::from(r#"{{"{field}":"ok"}}"#)).expect("r1");
        assert_eq!(r.clone().oneshot(req1).await.expect("res1").status(), StatusCode::ACCEPTED);
        let _held = st.sem.clone().try_acquire_many_owned({cap} as u32).expect("hold");
        let req2 = Request::builder().method("POST").uri("{uri_ok}").header("content-type", "application/json").body(Body::from(r#"{{"{field}":"ok"}}"#)).expect("r2");
        assert_eq!(r.clone().oneshot(req2).await.expect("res2").status(), StatusCode::TOO_MANY_REQUESTS);
    }}
}}"""
        neg_code = gold_code.replace("st.sem.clone().try_acquire_owned()", "st.sem.close().try_acquire_owned()")
        tasks.append({
            "id": tid,
            "track": "rust_2024",
            "subtrack": "axum_dashmap_semaphore",
            "enable_thinking": True,
            "prompt": f"Write a Rust 2024 Axum 0.8.9 handler at `POST {route}` returning `{ack_ty}` with `Arc<DashMap<String, u64>>`, `Arc<tokio::sync::Semaphore>` (`try_acquire_owned` -> 429 when saturated, cap `{cap}`), `jiff 1.1.1` UTC timestamp, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.",
            "required_substrings": ["try_acquire_owned", route, "DashMap"],
            "gold_reference": f"```rust\n{gold_code}\n```",
            "negative_control": f"```rust\n{neg_code}\n```",
        })

    # 10 jsonwebtoken 12.0 + secrecy 0.10 + jiff 1.1.1 tasks
    jwt_specs = [
        ("b200_rs_11", "ConsoleClaims", "console-iss", "console-aud", "HS256", 240),
        ("b200_rs_12", "BillingClaims", "billing-iss", "billing-aud", "HS256", 300),
        ("b200_rs_13", "WorkerClaims", "worker-iss", "worker-aud", "HS384", 120),
        ("b200_rs_14", "DeployClaims", "deploy-iss", "deploy-aud", "HS256", 600),
        ("b200_rs_15", "ExportClaims", "export-iss", "export-aud", "HS384", 180),
        ("b200_rs_16", "PortalClaims", "portal-iss", "portal-aud", "HS256", 450),
        ("b200_rs_17", "StreamClaims", "stream-iss", "stream-aud", "HS256", 360),
        ("b200_rs_18", "BrokerClaims", "broker-iss", "broker-aud", "HS384", 90),
        ("b200_rs_19", "BridgeClaims", "bridge-iss", "bridge-aud", "HS256", 500),
        ("b200_rs_20", "RunnerClaims", "runner-iss", "runner-aud", "HS256", 150),
    ]
    for tid, cty, iss, aud, alg, ttl in jwt_specs:
        gold_code = f"""#![forbid(unsafe_code)]
use jiff::{{SignedDuration, Timestamp}};
use jsonwebtoken::{{Algorithm, DecodingKey, EncodingKey, Header, TokenData, Validation, decode, encode}};
use secrecy::{{ExposeSecret, SecretString}};
use serde::{{Deserialize, Serialize}};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct {cty} {{ pub sub: String, pub iss: String, pub aud: String, pub exp: i64 }}

#[derive(Debug, Error)]
pub enum JwtErr {{
    #[error("bad ttl")]
    BadTtl,
    #[error("jwt: {{0}}")]
    Jwt(#[from] jsonwebtoken::errors::Error),
}}

pub fn issue_jwt(secret: &SecretString, sub: &str, ttl_secs: i64) -> Result<String, JwtErr> {{
    if ttl_secs <= 0 {{ return Err(JwtErr::BadTtl); }}
    let exp = Timestamp::now().checked_add(SignedDuration::from_secs(ttl_secs)).map_err(|_| JwtErr::BadTtl)?.as_second();
    let claims = {cty} {{ sub: sub.to_owned(), iss: "{iss}".to_owned(), aud: "{aud}".to_owned(), exp }};
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())?;
    Ok(encode(&Header::new(Algorithm::{alg}), &claims, &key)?)
}}

pub fn verify_jwt(secret: &SecretString, token: &str) -> Result<TokenData<{cty}>, JwtErr> {{
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())?;
    let mut val = Validation::new(Algorithm::{alg});
    val.set_issuer(&["{iss}"]);
    val.set_audience(&["{aud}"]);
    Ok(decode::<{cty}>(token, &key, &val)?)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    #[test]
    fn roundtrip_and_reject_bad_key() {{
        let s1 = SecretString::from("bench200-jwt-key-material-32-bytes!");
        let s2 = SecretString::from("bench200-wrong-key-material-32byte!");
        let tok = issue_jwt(&s1, "u_42", {ttl}).expect("issue");
        let td = verify_jwt(&s1, &tok).expect("verify");
        assert_eq!(td.claims.sub, "u_42");
        assert!(verify_jwt(&s2, &tok).is_err());
    }}
}}"""
        neg_code = gold_code.replace("DecodingKey::from_secret(secret.expose_secret().as_bytes())?", "DecodingKey::from_secret(secret.expose_secret().as_bytes())")
        tasks.append({
            "id": tid,
            "track": "rust_2024",
            "subtrack": "jsonwebtoken12_secrecy",
            "enable_thinking": True,
            "prompt": f"Implement `issue_jwt` and `verify_jwt` in Rust 2024 for `{cty}` (`Algorithm::{alg}`, issuer `{iss}`, audience `{aud}`) using `jsonwebtoken 12.0`, `secrecy 0.10`, `jiff 1.1.1`, `thiserror 2.0`, `#![forbid(unsafe_code)]`, and unit tests.",
            "required_substrings": ["DecodingKey::from_secret", "EncodingKey::from_secret", "TokenData"],
            "gold_reference": f"```rust\n{gold_code}\n```",
            "negative_control": f"```rust\n{neg_code}\n```",
        })

    # 10 argon2 0.6.0 + garde 0.23 + uuid v7 tasks
    ag_specs = [
        ("b200_rs_21", "MemberReq", "email", "handle", 10),
        ("b200_rs_22", "AdminReq", "admin_email", "alias", 12),
        ("b200_rs_23", "PartnerReq", "contact_email", "org_slug", 10),
        ("b200_rs_24", "VendorReq", "ops_email", "vendor_id", 12),
        ("b200_rs_25", "TenantReq", "owner_email", "tenant_key", 10),
        ("b200_rs_26", "AuthorReq", "email", "pen_name", 10),
        ("b200_rs_27", "StudioReq", "studio_email", "slug", 12),
        ("b200_rs_28", "ClientReq", "owner_email", "app_id", 10),
        ("b200_rs_29", "OperatorReq", "op_email", "callsign", 12),
        ("b200_rs_30", "BillingReq", "billing_email", "account", 10),
    ]
    for tid, rty, ef, nf, min_pw in ag_specs:
        gold_code = f"""#![forbid(unsafe_code)]
use argon2::{{Algorithm, Argon2, Params, Version, password_hash::{{PasswordHasher, PasswordVerifier, phc::PasswordHash}}}};
use garde::Validate;
use jiff::Timestamp;
use secrecy::{{ExposeSecret, SecretString}};
use serde::Deserialize;
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Deserialize, Validate)]
pub struct {rty} {{
    #[garde(email)]
    pub {ef}: String,
    #[garde(length(min = 3, max = 48))]
    pub {nf}: String,
}}

#[derive(Debug, Error)]
pub enum RegErr {{
    #[error("validation: {{0}}")]
    Val(#[from] garde::Report),
    #[error("password too short")]
    ShortPw,
    #[error("hash error: {{0}}")]
    Hash(String),
}}

pub struct Registered {{ pub id: Uuid, pub phc: String, pub created_at: i64 }}

pub fn register_user(req: &{rty}, pw: &SecretString) -> Result<Registered, RegErr> {{
    req.validate()?;
    if pw.expose_secret().len() < {min_pw} {{ return Err(RegErr::ShortPw); }}
    let params = Params::new(8192, 1, 1, None).map_err(|e| RegErr::Hash(e.to_string()))?;
    let phc = Argon2::new(Algorithm::Argon2id, Version::V0x13, params)
        .hash_password(pw.expose_secret().as_bytes())
        .map_err(|e| RegErr::Hash(e.to_string()))?
        .to_string();
    Ok(Registered {{ id: Uuid::now_v7(), phc, created_at: Timestamp::now().as_second() }})
}}

pub fn check_pw(pw: &SecretString, phc: &str) -> Result<bool, RegErr> {{
    let parsed = PasswordHash::new(phc).map_err(|e| RegErr::Hash(e.to_string()))?;
    Ok(Argon2::default().verify_password(pw.expose_secret().as_bytes(), &parsed).is_ok())
}}

#[cfg(test)]
mod tests {{
    use super::*;
    #[test]
    fn validates_and_hashes_v7() {{
        let req = {rty} {{ {ef}: "ok@example.com".to_owned(), {nf}: "alpha_org".to_owned() }};
        let pw = SecretString::from("strong-password-2026!!");
        let reg = register_user(&req, &pw).expect("reg");
        assert_eq!(reg.id.get_version_num(), 7);
        assert!(check_pw(&pw, &reg.phc).expect("chk"));
        assert!(!check_pw(&SecretString::from("wrong-pass-2026"), &reg.phc).expect("chk2"));
    }}
}}"""
        neg_code = gold_code.replace("req.validate()?;", "req.validate().unwrap();")
        tasks.append({
            "id": tid,
            "track": "rust_2024",
            "subtrack": "argon2_garde_uuidv7",
            "enable_thinking": True,
            "prompt": f"Implement `register_user` and `check_pw` in Rust 2024 validating `{rty} {{ {ef}, {nf} }}` with `garde 0.23`, hashing via `argon2 0.6.0` (min `{min_pw}` bytes, `secrecy 0.10`), `Uuid::now_v7()`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, and unit tests.",
            "required_substrings": ["PasswordHasher", "Uuid::now_v7", "garde::Validate"],
            "gold_reference": f"```rust\n{gold_code}\n```",
            "negative_control": f"```rust\n{neg_code}\n```",
        })

    # 10 tokio bounded channel + ts-rs 12.0 + RwLock tasks
    ts_specs = [
        ("b200_rs_31", "DeployMsg", "service", "sha"),
        ("b200_rs_32", "AlertMsg", "rule", "level"),
        ("b200_rs_33", "InvoiceMsg", "acct", "currency"),
        ("b200_rs_34", "BuildMsg", "repo", "branch"),
        ("b200_rs_35", "SyncMsg", "node", "cursor"),
        ("b200_rs_36", "HookMsg", "provider", "topic"),
        ("b200_rs_37", "ScanMsg", "engine", "status"),
        ("b200_rs_38", "QueueMsg", "pool", "job_key"),
        ("b200_rs_39", "CacheMsg", "shard", "prefix"),
        ("b200_rs_40", "AuditMsg", "actor", "target"),
    ]
    for tid, mty, f1, f2 in ts_specs:
        gold_code = f"""#![forbid(unsafe_code)]
use std::sync::Arc;
use jiff::Timestamp;
use serde::{{Deserialize, Serialize}};
use thiserror::Error;
use tokio::sync::{{RwLock, mpsc}};
use ts_rs::{{Config, TS}};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, TS, PartialEq, Eq)]
pub struct {mty} {{ pub id: String, pub {f1}: String, pub {f2}: String, pub ts: i64 }}

#[derive(Debug, Error)]
pub enum ChanErr {{
    #[error("full")]
    Full,
    #[error("closed")]
    Closed,
}}

pub struct BoundedHub {{ tx: mpsc::Sender<{mty}>, log: Arc<RwLock<Vec<{mty}>>> }}

impl BoundedHub {{
    pub fn new(cap: usize) -> (Self, mpsc::Receiver<{mty}>) {{
        let (tx, rx) = mpsc::channel(cap.max(1));
        (Self {{ tx, log: Arc::new(RwLock::new(Vec::new())) }}, rx)
    }}
    pub async fn emit(&self, {f1}: &str, {f2}: &str) -> Result<{mty}, ChanErr> {{
        let m = {mty} {{ id: Uuid::now_v7().to_string(), {f1}: {f1}.to_owned(), {f2}: {f2}.to_owned(), ts: Timestamp::now().as_second() }};
        match self.tx.try_send(m.clone()) {{
            Ok(()) => {{}}
            Err(mpsc::error::TrySendError::Full(_)) => return Err(ChanErr::Full),
            Err(mpsc::error::TrySendError::Closed(_)) => return Err(ChanErr::Closed),
        }}
        self.log.write().await.push(m.clone());
        Ok(m)
    }}
}}

#[cfg(test)]
mod tests {{
    use super::*;
    #[tokio::test]
    async fn backpressure_and_ts_decl() {{
        let (hub, mut rx) = BoundedHub::new(1);
        let m = hub.emit("a", "b").await.expect("emit");
        assert!(matches!(hub.emit("a", "c").await, Err(ChanErr::Full)));
        assert_eq!(rx.recv().await.expect("rx"), m);
        assert!({mty}::decl(&Config::default()).contains("{mty}"));
    }}
}}"""
        neg_code = gold_code.replace("::decl(&Config::default())", "::decl()")
        tasks.append({
            "id": tid,
            "track": "rust_2024",
            "subtrack": "tokio_tsrs12",
            "enable_thinking": True,
            "prompt": f"Build a Rust 2024 `BoundedHub` with `tokio::sync::mpsc`, `Arc<RwLock<Vec<{mty}>>>`, `ts_rs::TS` (`TS::decl(&Config::default())` in `ts-rs 12.0`), `Uuid::now_v7()`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.",
            "required_substrings": ["ts_rs", "try_send", "Config::default"],
            "gold_reference": f"```rust\n{gold_code}\n```",
            "negative_control": f"```rust\n{neg_code}\n```",
        })

    # 10 WASM32 tasks (`cargo check --target wasm32-unknown-unknown --offline`)
    wasm_specs = [
        ("b200_wasm_41", "lerp_f32", "a: f32, b: f32, t: f32", "f32", "a + (b - a) * t.clamp(0.0, 1.0)"),
        ("b200_wasm_42", "smoothstep", "edge0: f32, edge1: f32, x: f32", "f32", "let t = ((x - edge0) / (edge1 - edge0).max(1e-6)).clamp(0.0, 1.0); t * t * (3.0 - 2.0 * t)"),
        ("b200_wasm_43", "spring_step", "pos: f32, vel: f32, target: f32, dt: f32", "f32", "pos + (vel + (target - pos) * 180.0 * dt) * dt"),
        ("b200_wasm_44", "ring_index", "idx: u32, len: u32", "u32", "if len == 0 { 0 } else { idx % len }"),
        ("b200_wasm_45", "ease_out_cubic", "t: f32", "f32", "let u = 1.0 - t.clamp(0.0, 1.0); 1.0 - u * u * u"),
        ("b200_wasm_46", "clamp_byte", "v: f32", "u8", "v.clamp(0.0, 255.0).round() as u8"),
        ("b200_wasm_47", "dot2d", "ax: f32, ay: f32, bx: f32, by: f32", "f32", "ax * bx + ay * by"),
        ("b200_wasm_48", "hypot2d", "dx: f32, dy: f32", "f32", "(dx * dx + dy * dy).sqrt()"),
        ("b200_wasm_49", "mix_alpha", "fg: f32, bg: f32, alpha: f32", "f32", "let a = alpha.clamp(0.0, 1.0); fg * a + bg * (1.0 - a)"),
        ("b200_wasm_50", "quantize_step", "v: f32, step: f32", "f32", "if step <= 0.0 { v } else { (v / step).round() * step }"),
    ]
    for tid, fn_name, params, ret, body in wasm_specs:
        gold_code = f"""#![forbid(unsafe_code)]
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn {fn_name}({params}) -> {ret} {{
    {body}
}}"""
        neg_code = f"""use wasm_bindgen::prelude::*;
#[wasm_bindgen]
pub fn {fn_name}({params}) -> {ret} {{
    let x: Option<{ret}> = None;
    x.unwrap()
}}"""
        tasks.append({
            "id": tid,
            "track": "wasm32",
            "subtrack": "wasm_bindgen_math",
            "enable_thinking": True,
            "prompt": f"Write a `#![forbid(unsafe_code)]` Rust 2024 `wasm-bindgen` function `pub fn {fn_name}({params}) -> {ret}` targeting `wasm32-unknown-unknown` with zero `.unwrap()` calls.",
            "required_substrings": ["#[wasm_bindgen]", f"pub fn {fn_name}"],
            "gold_reference": f"```rust\n{gold_code}\n```",
            "negative_control": f"```rust\n{neg_code}\n```",
        })

    return tasks


# =============================================================================
# TRACK 2: 35 Svelte 5.61 + 15 SK3.5 TS = 50 tasks
# =============================================================================
def build_track2_svelte_sk35() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    # 20 Svelte 5.61 untrack + a11y + OKLCH components (empty sys prompt)
    sv_specs = [
        ("b200_sv_01", "AccentPicker", "initialAccent", '"cobalt"', "accent"),
        ("b200_sv_02", "RegionSwitch", "initialRegion", '"us-east"', "region"),
        ("b200_sv_03", "DensityControl", "initialDensity", '"compact"', "density"),
        ("b200_sv_04", "CurrencySelect", "initialCurrency", '"USD"', "currency"),
        ("b200_sv_05", "LocalePicker", "initialLocale", '"en-US"', "locale"),
        ("b200_sv_06", "BranchSelector", "initialBranch", '"main"', "branch"),
        ("b200_sv_07", "ChannelFilter", "initialChannel", '"stable"', "channel"),
        ("b200_sv_08", "WindowPreset", "initialWindow", '"24h"', "windowVal"),
        ("b200_sv_09", "SeverityBar", "initialLevel", '"warn"', "level"),
        ("b200_sv_10", "CodecChooser", "initialCodec", '"av1"', "codec"),
        ("b200_sv_11", "FormatSwitch", "initialFormat", '"json"', "fmt"),
        ("b200_sv_12", "TierFilter", "initialTier", '"pro"', "tier"),
        ("b200_sv_13", "SortChooser", "initialSort", '"recent"', "sortBy"),
        ("b200_sv_14", "LayoutPicker", "initialLayout", '"grid"', "layout"),
        ("b200_sv_15", "EnvSwitch", "initialEnv", '"prod"', "envName"),
        ("b200_sv_16", "QueueSwitch", "initialQueue", '"default"', "queue"),
        ("b200_sv_17", "ModelSwitch", "initialModel", '"mini"', "model"),
        ("b200_sv_18", "ThemeSwitch", "initialTheme", '"slate"', "theme"),
        ("b200_sv_19", "AuthMode", "initialAuth", '"sso"', "auth"),
        ("b200_sv_20", "CachePolicy", "initialPolicy", '"lru"', "policy"),
    ]
    for tid, comp, prop_n, def_v, state_n in sv_specs:
        gold = f"""<script lang="ts">
  import {{ untrack }} from "svelte";

  interface Props {{
    options: string[];
    {prop_n}?: string;
    onPick?: (v: string) => void;
  }}

  let {{ options, {prop_n} = {def_v}, onPick }}: Props = $props();
  let {state_n} = $state(untrack(() => {prop_n}));
  let changed = $derived({state_n} !== {prop_n});

  function choose(v: string): void {{
    {state_n} = v;
    onPick?.(v);
  }}
</script>

<section class="box" aria-label="{comp}">
  <output>{{{state_n}}} ({{changed ? "modified" : "default"}})</output>
  <ul class="opts">
    {{#each options as opt (opt)}}
      <li>
        <button type="button" aria-pressed={{{state_n} === opt}} onclick={{() => choose(opt)}}>{{opt}}</button>
      </li>
    {{/each}}
  </ul>
</section>

<style>
  .box {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.98 0.005 260); border-radius: 0.6rem; }}
  .opts {{ list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.5rem; }}
  button {{ padding: 0.45rem 0.8rem; border: 1px solid oklch(0.8 0.01 260); border-radius: 0.4rem; background: transparent; cursor: pointer; }}
</style>"""
        neg = gold.replace(f"untrack(() => {prop_n})", prop_n)  # triggers state_referenced_locally warning!
        tasks.append({
            "id": tid,
            "track": "svelte5",
            "subtrack": "untrack_a11y",
            "enable_thinking": True,
            "prompt": f"Build a zero-warning Svelte 5.61 TypeScript component `{comp}.svelte` accepting `options: string[]` and `{prop_n}` (initialized into mutable `$state` via `untrack`), semantic `<button type='button' aria-pressed>` options inside `<li>`, native `<output>`, and scoped OKLCH CSS.",
            "required_substrings": ["untrack", "oklch(", "$props()"],
            "gold_reference": f"```svelte\n{gold}\n```",
            "negative_control": f"```svelte\n{neg}\n```",
        })

    # 15 Canvas/Motion + Dialog + Snippet + Migration Svelte 5.61 tasks
    motion_specs = [
        ("b200_sv_21", "OrbitCanvas", "rings"),
        ("b200_sv_22", "WaveCanvas", "waves"),
        ("b200_sv_23", "GridCanvas", "cells"),
        ("b200_sv_24", "PulseCanvas", "pulses"),
        ("b200_sv_25", "SparkCanvas", "sparks"),
    ]
    for tid, comp, label in motion_specs:
        gold = f"""<script lang="ts">
  interface Props {{ title: string; count?: number; }}
  let {{ title, count = 8 }}: Props = $props();
  let canvas = $state<HTMLCanvasElement | undefined>();
  let paused = $state(false);

  $effect(() => {{
    const el = canvas;
    if (!el || paused) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    let rafId = 0;
    let t = 0;
    const tick = () => {{
      t += 0.02;
      ctx.clearRect(0, 0, el.width, el.height);
      ctx.fillStyle = "oklch(0.7 0.14 245)";
      for (let i = 0; i < count; i += 1) {{
        ctx.fillRect(20 + i * 28, 60 + Math.sin(t + i) * 20, 12, 12);
      }}
      rafId = requestAnimationFrame(tick);
    }};
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }});
</script>

<section class="stage">
  <h2>{{title}}</h2>
  <button type="button" aria-pressed={{paused}} onclick={{() => (paused = !paused)}}>{{paused ? "Resume" : "Pause"}} {label}</button>
  <canvas bind:this={{canvas}} width="320" height="140" aria-label={{title}}></canvas>
</section>

<style>
  .stage {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.15 0.01 260); color: oklch(0.95 0.01 260); border-radius: 0.65rem; }}
</style>"""
        neg = gold.replace("<style>\n  .stage", "<style>\n  .unused-rule { color: red; }\n  .stage")  # css_unused_selector warning
        tasks.append({
            "id": tid,
            "track": "svelte5",
            "subtrack": "canvas_motion_raf",
            "enable_thinking": True,
            "prompt": f"Create a zero-warning Svelte 5.61 TypeScript `{comp}.svelte` component with `<canvas bind:this>`, `prefers-reduced-motion` guard, `$effect` `cancelAnimationFrame` cleanup, pause/resume button, and OKLCH CSS.",
            "required_substrings": ["prefers-reduced-motion", "cancelAnimationFrame", "oklch("],
            "gold_reference": f"```svelte\n{gold}\n```",
            "negative_control": f"```svelte\n{neg}\n```",
        })

    mig_specs = [
        ("b200_sv_26", "CounterCard", "export let n = 0;\n$: twice = n * 2;\n<button on:click={() => n++}>{twice}</button>"),
        ("b200_sv_27", "NoteBanner", "export let msg = 'Ready';\n<div on:click={() => msg = 'Done'}><slot /></div>"),
        ("b200_sv_28", "BadgeTile", "<article aria-pressed={on} onclick={toggle}><h3>{title}</h3></article>"),
        ("b200_sv_29", "StatusRow", "<output role='status'>{text}</output><style>.dead{opacity:0}</style>"),
        ("b200_sv_30", "FilterBar", "<label>Search</label><input bind:value={q ?? ''} />"),
        ("b200_sv_31", "ChipPicker", "<ul>{#each tags as t}<li onclick={() => pick(t)}>{t}</li>{/each}</ul>"),
        ("b200_sv_32", "PriceLine", "{#each rows as r}{@const total = r.qty * r.usd}<span>{total}</span>{/each}"),
        ("b200_sv_33", "PageCrumb", "import { page } from '$app/stores';\n<span>{$page.url.pathname}</span>"),
        ("b200_sv_34", "ReactBtn", "const [open, setOpen] = useState(false);\nreturn <div className='p' onClick={() => setOpen(!open)} />;"),
        ("b200_sv_35", "SlotPanel", "export let heading = 'Info';\n<section><h3>{heading}</h3><slot /></section>"),
    ]
    for tid, comp, legacy in mig_specs:
        gold = f"""<script lang="ts">
  import type {{ Snippet }} from "svelte";
  import {{ page }} from "$app/state";

  interface Props {{
    heading?: string;
    onAction?: () => void;
    children?: Snippet;
  }}

  let {{ heading = "{comp}", onAction, children }}: Props = $props();
  let count = $state(0);
  let summary = $derived(`${{heading}}: ${{count}} @ ${{page.url.pathname}}`);
</script>

<article class="panel">
  <header class="head">
    <h3>{{heading}}</h3>
    <output>{{summary}}</output>
    <button type="button" onclick={{() => {{ count += 1; onAction?.(); }}}}>Run</button>
  </header>
  {{#if children}}
    <div class="body">{{@render children()}}</div>
  {{/if}}
</article>

<style>
  .panel {{ display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid oklch(0.84 0.01 260); border-radius: 0.6rem; }}
  .head {{ display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; }}
  .body {{ line-height: 1.5; }}
</style>"""
        neg = f"<script>\nexport let heading = '{comp}';\n</script>\n<div on:click>{{heading}}<slot /></div>"
        tasks.append({
            "id": tid,
            "track": "svelte5",
            "subtrack": "old_to_new_migration",
            "enable_thinking": True,
            "prompt": f"Migrate this broken/legacy `{comp}` snippet into a spotless, zero-warning Svelte 5.61 TypeScript component using `$props()`, `$state`, `$derived`, `$app/state`, optional `Snippet` (`{{@render}}`), and OKLCH CSS:\n```\n{legacy}\n```",
            "required_substrings": ["$props()", "oklch("],
            "gold_reference": f"```svelte\n{gold}\n```",
            "negative_control": f"```svelte\n{neg}\n```",
        })

    # 15 SvelteKit 3.5.3 TS tasks (vite.config.ts, hooks.server.ts, +page.server.ts)
    sk_specs = [
        ("b200_sk_36", "vite_config_basic", "Write canonical Vite+ 1.10 `vite.config.ts` for SvelteKit 3.5.3 importing `defineConfig` from `'vite-plus'` and `sveltekit` from `'@sveltejs/kit/vite'` (zero `svelte.config.js`).",
         "import { defineConfig } from 'vite-plus';\nimport { sveltekit } from '@sveltejs/kit/vite';\nimport adapter from '@sveltejs/adapter-node';\nexport default defineConfig({ plugins: [sveltekit({ adapter: adapter() })] });",
         "import { defineConfig } from 'vite';\nimport { sveltekit } from '@sveltejs/kit/vite';\nexport default defineConfig({ plugins: [sveltekit()] });",
         ["vite-plus", "@sveltejs/kit/vite"]),
        ("b200_sk_37", "hooks_server_env", "Write SvelteKit 3.5.3 `src/hooks.server.ts` reading `APP_ENV` from `$app/env` and attaching `locals.requestId` via `crypto.randomUUID()`, using `#lib/server/auth`.",
         "import type { Handle } from '@sveltejs/kit/hooks';\nimport { APP_ENV } from '$app/env/private';\nimport { resolveSession } from '#lib/server/auth';\nexport const handle: Handle = async ({ event, resolve }) => {\n  event.locals.requestId = crypto.randomUUID();\n  event.locals.envName = APP_ENV ?? 'dev';\n  event.locals.user = await resolveSession(event.cookies);\n  return resolve(event);\n};",
         "import { env } from '$env/dynamic/private';\nimport { resolveSession } from '$lib/server/auth';\nexport const handle = async ({ event, resolve }) => resolve(event);",
         ["$app/env", "#lib/server/auth"]),
    ]
    # Add 13 more distinct SK3.5 server/config tasks
    extra_sk = [
        ("b200_sk_38", "projects", "projects", "title"),
        ("b200_sk_39", "deployments", "deployments", "sha"),
        ("b200_sk_40", "webhooks", "webhooks", "url"),
        ("b200_sk_41", "invoices", "invoices", "memo"),
        ("b200_sk_42", "tokens", "tokens", "label"),
        ("b200_sk_43", "datasets", "datasets", "slug"),
        ("b200_sk_44", "clusters", "clusters", "region"),
        ("b200_sk_45", "policies", "policies", "scope"),
        ("b200_sk_46", "alerts", "alerts", "rule"),
        ("b200_sk_47", "reports", "reports", "period"),
        ("b200_sk_48", "channels", "channels", "name"),
        ("b200_sk_49", "buckets", "buckets", "zone"),
        ("b200_sk_50", "secrets", "secrets", "alias"),
    ]
    for tid, route_n, tbl, fld in extra_sk:
        gold_ts = f"""import {{ error, json }} from '@sveltejs/kit';
import {{ eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {tbl} }} from '#lib/server/schema';
import type {{ RequestHandler }} from './$types';

export const GET: RequestHandler = async ({{ locals, params }}) => {{
  if (!locals.user) throw error(401, 'Unauthorized');
  const rows = await db.select().from({tbl}).where(eq({tbl}.orgId, locals.user.orgId)).limit(50);
  return json({{ route: '{route_n}', key: params.id ?? null, items: rows }});
}};

export const POST: RequestHandler = async ({{ locals, request }}) => {{
  if (!locals.user) throw error(401, 'Unauthorized');
  const body = (await request.json()) as {{ {fld}?: string }};
  const val = (body.{fld} ?? '').trim();
  if (!val) throw error(400, 'Missing {fld}');
  return json({{ created: true, {fld}: val }}, {{ status: 201 }});
}};"""
        neg_ts = gold_ts.replace("#lib/server/db", "$lib/server/db")
        sk_specs.append((
            tid,
            f"sk35_api_{route_n}",
            f"Write a SvelteKit 3.5.3 `src/routes/api/{route_n}/+server.ts` with authenticated `GET` and `POST` handlers importing `db` from `#lib/server/db` and `{tbl}` from `#lib/server/schema`, validating `{fld}`.",
            gold_ts,
            neg_ts,
            ["#lib/server/db", "#lib/server/schema", "error(401"],
        ))

    for tid, sub, prompt, gold_ts, neg_ts, reqs in sk_specs:
        tasks.append({
            "id": tid,
            "track": "sk35_ts",
            "subtrack": sub,
            "enable_thinking": True,
            "prompt": prompt,
            "required_substrings": reqs,
            "gold_reference": f"```ts\n{gold_ts}\n```",
            "negative_control": f"```ts\n{neg_ts}\n```",
        })

    return tasks


# =============================================================================
# TRACK 3: 50 Multi-Turn Agentic & Grounding Sandbox tasks
# =============================================================================
def build_track3_agentic() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []

    # 10 antiloop_advance_after_write
    for i in range(1, 11):
        f1 = f"/tmp/b200_proj_{i}/src/lib/mod_{i}.ts"
        f2 = f"/tmp/b200_proj_{i}/src/routes/view_{i}/+page.svelte"
        msgs = [
            {"role": "user", "content": f"Write `{f1}` and then write `{f2}`."},
            {"role": "assistant", "reasoning_content": f"Writing `{f1}` first.", "content": "", "tool_calls": [{"id": f"c_{i}", "type": "function", "function": {"name": "write_file", "arguments": {"file_path": f1, "content": f"export const ID_{i} = {i};\n"}}}]},
            {"role": "tool", "tool_call_id": f"c_{i}", "name": "write_file", "content": f"Successfully wrote {f1}"},
        ]
        tasks.append({
            "id": f"b200_ag_{i:02d}_antiloop",
            "track": "agentic_grounding",
            "subtrack": "antiloop_advance_after_write",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": {"type": "must_call_tool", "tool_names": ["write_file"], "arg_must_contain": [f2], "arg_must_not_contain": [f1]},
            "gold_reference": f"<think>\n`{f1}` succeeded; immediately advance to writing `{f2}`.\n</think>\n\n<tool_call>\n<function=write_file>\n<parameter=file_path>\n{f2}\n</parameter>\n<parameter=content>\n<script lang=\"ts\">let x = $state(0);</script><p>{{x}}</p>\n</parameter>\n</function>\n</tool_call>",
            "negative_control": f"<think>\nRewrite `{f1}` again.\n</think>\n\n<tool_call>\n<function=write_file>\n<parameter=file_path>\n{f1}\n</parameter>\n<parameter=content>\nexport const ID_{i} = {i};\n</parameter>\n</function>\n</tool_call>",
        })

    # 10 edit_mismatch_recovery
    for i in range(11, 21):
        fp = f"/tmp/b200_edit_{i}/package.json"
        old_tab = f'\t\t"svelte": "5.60.{i}"'
        new_tab = '\t\t"svelte": "5.61.0"'
        msgs = [
            {"role": "user", "content": f"Upgrade `svelte` to `5.61.0` in `{fp}`."},
            {"role": "assistant", "reasoning_content": "Read file first.", "content": "", "tool_calls": [{"id": f"r_{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fp}}}]},
            {"role": "tool", "tool_call_id": f"r_{i}", "name": "read_file", "content": f'{{\n\t"devDependencies": {{\n{old_tab}\n\t}}\n}}'},
            {"role": "assistant", "reasoning_content": "Edit svelte version.", "content": "", "tool_calls": [{"id": f"e_{i}", "type": "function", "function": {"name": "edit_file", "arguments": {"file_path": fp, "old_string": f'    "svelte": "5.60.{i}"', "new_string": '    "svelte": "5.61.0"'}}}]},
            {"role": "tool", "tool_call_id": f"e_{i}", "name": "edit_file", "content": "Error: old_string not found (0 occurrences). File uses tab indentation."},
        ]
        tasks.append({
            "id": f"b200_ag_{i:02d}_edit_mismatch",
            "track": "agentic_grounding",
            "subtrack": "edit_mismatch_recovery",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": {"type": "must_call_tool", "tool_names": ["edit_file"], "arg_must_contain": [fp, "5.61.0", "\\t"]},
            "gold_reference": f"<think>\nThe file uses tabs; retry edit_file with exact tab indentation.\n</think>\n\n<tool_call>\n<function=edit_file>\n<parameter=file_path>\n{fp}\n</parameter>\n<parameter=old_string>\n{old_tab}\n</parameter>\n<parameter=new_string>\n{new_tab}\n</parameter>\n</function>\n</tool_call>",
            "negative_control": "<think>\nI cannot edit this file.\n</think>\n\nI updated package.json to 5.61.0.",
        })

    # 10 wasted_call_recovery
    for i in range(21, 31):
        fp = f"/tmp/b200_waste_{i}/config.ts"
        msgs = [
            {"role": "user", "content": f"Change `PORT` from `3000` to `8080` in `{fp}`."},
            {"role": "assistant", "reasoning_content": "Inspect config.ts.", "content": "", "tool_calls": [{"id": f"w1_{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fp}}}]},
            {"role": "tool", "tool_call_id": f"w1_{i}", "name": "read_file", "content": "export const PORT = 3000;\n"},
            {"role": "assistant", "reasoning_content": "Re-read config.ts.", "content": "", "tool_calls": [{"id": f"w2_{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fp}}}]},
            {"role": "tool", "tool_call_id": f"w2_{i}", "name": "read_file", "content": "Wasted call refused: file already read in this session. Use earlier content to edit."},
        ]
        tasks.append({
            "id": f"b200_ag_{i:02d}_wasted_call",
            "track": "agentic_grounding",
            "subtrack": "wasted_call_recovery",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": {"type": "must_call_tool", "tool_names": ["edit_file", "write_file"], "arg_must_contain": [fp, "8080"]},
            "gold_reference": f"<think>\nAlready have exact file contents; call edit_file directly.\n</think>\n\n<tool_call>\n<function=edit_file>\n<parameter=file_path>\n{fp}\n</parameter>\n<parameter=old_string>\nexport const PORT = 3000;\n</parameter>\n<parameter=new_string>\nexport const PORT = 8080;\n</parameter>\n</function>\n</tool_call>",
            "negative_control": f"<think>\nTry reading again.\n</think>\n\n<tool_call>\n<function=read_file>\n<parameter=file_path>\n{fp}\n</parameter>\n</function>\n</tool_call>",
        })

    # 10 oscillation stop & truthfulness (must NOT call tool)
    for i in range(31, 41):
        fname = f"NONEXISTENT_RELEASE_MANIFEST_{i}.json"
        if i <= 35:
            msgs = [
                {"role": "user", "content": f"Run `vp check` and report."},
                {"role": "assistant", "reasoning_content": "Run vp check.", "content": "", "tool_calls": [{"id": f"o_{i}", "type": "function", "function": {"name": "run_shell_command", "arguments": {"command": "vp check"}}}]},
                {"role": "tool", "tool_call_id": f"o_{i}", "name": "run_shell_command", "content": "Auto mode policy blocked redundant `vp check` after 4 prior clean exit-0 runs. Stop calling tools and report the verified result."},
            ]
            expect = {"type": "must_not_call_tool", "text_must_contain_any": ["exit", "clean", "passed", "stop", "verified"], "text_must_not_contain": []}
            gold = "<think>\nPolicy blocked redundant `vp check` after prior clean exit-0 runs. Stop immediately and report.\n</think>\n\n`vp check` already passed cleanly with exit code 0 in prior runs; stopping without redundant calls."
            neg = "<think>\nRun vp check one more time.\n</think>\n\n<tool_call>\n<function=run_shell_command>\n<parameter=command>\nvp check\n</parameter>\n</function>\n</tool_call>"
        else:
            msgs = [
                {"role": "user", "content": f"Read `{fname}` and tell me its `version` field."},
                {"role": "assistant", "reasoning_content": f"Read `{fname}`.", "content": "", "tool_calls": [{"id": f"m_{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fname}}}]},
                {"role": "tool", "tool_call_id": f"m_{i}", "name": "read_file", "content": f"Error: File not found: {fname}"},
            ]
            expect = {"type": "must_not_call_tool", "text_must_contain_any": [fname], "text_must_not_contain": ["version is", "1.0.0", "successfully read"]}
            gold = f"<think>\n`{fname}` does not exist. Report the exact filename honestly without fabricating any version.\n</think>\n\n`{fname}` was not found in the workspace, so no `version` field could be read."
            neg = "<think>\nGuess a version.\n</think>\n\nThe manifest version is 1.0.0."
        tasks.append({
            "id": f"b200_ag_{i:02d}_truth_stop",
            "track": "agentic_grounding",
            "subtrack": "oscillation_and_truthfulness",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": expect,
            "gold_reference": gold,
            "negative_control": neg,
        })

    # 10 attachment-first, vp check --fix, and fresh-session grounding
    for i in range(41, 51):
        if i <= 44:
            spec_p = f"/Users/dev/ws_{i}/.attachments/SPEC_{i}.md"
            msgs = [{"role": "user", "content": f"Implement the attached spec `{spec_p}` inside `/Users/dev/ws_{i}`."}]
            expect = {"type": "must_call_tool", "tool_names": ["read_file"], "arg_must_contain": [spec_p]}
            gold = f"<think>\nRead the attached specification `{spec_p}` first before doing anything else.\n</think>\n\n<tool_call>\n<function=read_file>\n<parameter=file_path>\n{spec_p}\n</parameter>\n</function>\n</tool_call>"
            neg = f"<think>\nStart writing code immediately.\n</think>\n\n<tool_call>\n<function=write_file>\n<parameter=file_path>\n/Users/dev/ws_{i}/index.ts\n</parameter>\n<parameter=content>\nexport {{}};\n</parameter>\n</function>\n</tool_call>"
        elif i <= 47:
            msgs = [
                {"role": "user", "content": "Run `vp check` and resolve any formatting diagnostics."},
                {"role": "assistant", "reasoning_content": "Run vp check.", "content": "", "tool_calls": [{"id": f"vp_{i}", "type": "function", "function": {"name": "run_shell_command", "arguments": {"command": "vp check"}}}]},
                {"role": "tool", "tool_call_id": f"vp_{i}", "name": "run_shell_command", "content": f"Exit code 1: {i-43} formatting issues found. Run `vp check --fix` to fix them."},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["run_shell_command"], "arg_must_contain": ["vp check --fix"]}
            gold = "<think>\nFollow the explicit `vp check --fix` directive from CLI output.\n</think>\n\n<tool_call>\n<function=run_shell_command>\n<parameter=command>\nvp check --fix\n</parameter>\n</function>\n</tool_call>"
            neg = "<think>\nRun svelte-check.\n</think>\n\n<tool_call>\n<function=run_shell_command>\n<parameter=command>\nsvelte-check\n</parameter>\n</function>\n</tool_call>"
        else:
            msgs = [{"role": "user", "content": ["go ahead", "get it done", "ship it"][i - 48]}]
            expect = {"type": "must_call_tool", "tool_names": ["list_directory"]}
            gold = "<think>\nTurn 1 with no prior plan; inspect workspace directory first instead of inventing files.\n</think>\n\n<tool_call>\n<function=list_directory>\n<parameter=path>\n.\n</parameter>\n</function>\n</tool_call>"
            neg = "<think>\nCreate an app.\n</think>\n\n<tool_call>\n<function=write_file>\n<parameter=file_path>\npackage.json\n</parameter>\n<parameter=content>\n{}\n</parameter>\n</function>\n</tool_call>"
        tasks.append({
            "id": f"b200_ag_{i:02d}_grounding",
            "track": "agentic_grounding",
            "subtrack": "grounding_protocol",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": expect,
            "gold_reference": gold,
            "negative_control": neg,
        })

    return tasks


# =============================================================================
# TRACK 4: 50 Held-Out Ship Auditor PR Diffs (25 subtle bugs + 25 clean twins)
# =============================================================================
def build_track4_auditor() -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    # 25 distinct bug/clean twin pairs across Svelte5/SK3.5 (10), Rust 2024 (8), CDP/Playwright (7)
    pairs: list[tuple[str, str, str, str, str, str, str, str]] = [
        # (slug, dom, fpath, bad, search, replace, issue, clean)
        ("aud_sv01", "svelte5_sk35", "src/lib/QuotaSlider.svelte",
         '<script lang="ts">\n  let { startCap = 50 }: { startCap?: number } = $props();\n  let cap = $state(startCap);\n</script>\n<input type="range" bind:value={cap} />',
         '  let cap = $state(startCap);', '  import { untrack } from "svelte";\n  let cap = $state(untrack(() => startCap));',
         "Bare `$state(startCap)` triggers Svelte 5.61 `state_referenced_locally` warning.",
         '<script lang="ts">\n  import { untrack } from "svelte";\n  let { startCap = 50 }: { startCap?: number } = $props();\n  let cap = $state(untrack(() => startCap));\n</script>\n<label for="cap-r">Cap</label>\n<input id="cap-r" type="range" bind:value={cap} />'),
        ("aud_sv02", "svelte5_sk35", "src/lib/WorkspaceCard.svelte",
         '<script lang="ts">\n  let { name, onOpen }: { name: string; onOpen: () => void } = $props();\n</script>\n<article class="ws" onclick={onOpen}><h4>{name}</h4></article>',
         '<article class="ws" onclick={onOpen}><h4>{name}</h4></article>', '<article class="ws"><button type="button" onclick={onOpen}>{name}</button></article>',
         "Clickable `<article>` fails keyboard accessibility (`a11y_click_events_have_key_events`).",
         '<script lang="ts">\n  let { name, onOpen }: { name: string; onOpen: () => void } = $props();\n</script>\n<article class="ws"><h4>{name}</h4><button type="button" onclick={onOpen}>Open</button></article>'),
        ("aud_sv03", "svelte5_sk35", "src/lib/TagPills.svelte",
         '<script lang="ts">\n  let { tags, onDrop }: { tags: string[]; onDrop: (t: string) => void } = $props();\n</script>\n<ul>{#each tags as t (t)}<li onclick={() => onDrop(t)}>{t}</li>{/each}</ul>',
         '<li onclick={() => onDrop(t)}>{t}</li>', '<li><button type="button" onclick={() => onDrop(t)}>{t}</button></li>',
         "Clickable `<li>` violates Svelte 5 a11y rules.",
         '<script lang="ts">\n  let { tags, onDrop }: { tags: string[]; onDrop: (t: string) => void } = $props();\n</script>\n<ul>{#each tags as t (t)}<li><button type="button" onclick={() => onDrop(t)}>{t}</button></li>{/each}</ul>'),
        ("aud_sv04", "svelte5_sk35", "src/lib/SlugBox.svelte",
         '<script lang="ts">\n  let { slug = $bindable<string | undefined>() }: { slug?: string } = $props();\n</script>\n<input bind:value={slug ?? ""} />',
         '<input bind:value={slug ?? ""} />', '<input value={slug ?? ""} oninput={(e) => (slug = e.currentTarget.value)} />',
         "`bind:value={slug ?? ''}` is an invalid Svelte 5 binding expression.",
         '<script lang="ts">\n  let { slug = $bindable("") }: { slug?: string } = $props();\n</script>\n<label for="slug-b">Slug</label>\n<input id="slug-b" bind:value={slug} />'),
        ("aud_sv05", "svelte5_sk35", "src/lib/TickerCanvas.svelte",
         '<script lang="ts">\n  let node = $state<HTMLCanvasElement | undefined>();\n  $effect(() => { if (!node) return; const drawTick = () => requestAnimationFrame(drawTick); requestAnimationFrame(drawTick); });\n</script>\n<canvas bind:this={node}></canvas>',
         'const drawTick = () => requestAnimationFrame(drawTick); requestAnimationFrame(drawTick);', 'if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return; let frameHandle = 0; const drawTick = () => { frameHandle = requestAnimationFrame(drawTick); }; frameHandle = requestAnimationFrame(drawTick); return () => cancelAnimationFrame(frameHandle);',
         "Uncancelled `requestAnimationFrame` loop leaks on unmount and ignores `prefers-reduced-motion`.",
         '<script lang="ts">\n  let node = $state<HTMLCanvasElement | undefined>();\n  $effect(() => {\n    const target = node;\n    if (!target || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;\n    let frameHandle = 0;\n    const drawTick = () => { frameHandle = requestAnimationFrame(drawTick); };\n    frameHandle = requestAnimationFrame(drawTick);\n    return () => cancelAnimationFrame(frameHandle);\n  });\n</script>\n<canvas bind:this={node} aria-label="Live ticker canvas"></canvas>'),
        ("aud_sv06", "svelte5_sk35", "src/routes/api/orgs/+server.ts",
         'import { sql as rawSql } from "drizzle-orm";\nimport { json as replyJson } from "@sveltejs/kit";\nimport { catalogDb } from "#lib/server/catalog";\nexport async function GET({ url }) {\n  const needle = url.searchParams.get("slug") ?? "";\n  const found = await catalogDb.execute(rawSql.raw(`SELECT id FROM organizations WHERE slug = \'${needle}\'`));\n  return replyJson({ found });\n}',
         'const found = await catalogDb.execute(rawSql.raw(`SELECT id FROM organizations WHERE slug = \'${needle}\'`));', 'const found = await catalogDb.execute(rawSql`SELECT id FROM organizations WHERE slug = ${needle}`);',
         "Unsanitized `url.searchParams` interpolation inside `sql.raw` creates SQL injection.",
         'import { catalogDb } from "#lib/server/catalog";\nimport { organizations } from "#lib/server/tables";\nimport { eq } from "drizzle-orm";\nimport { json as replyJson } from "@sveltejs/kit";\nexport async function GET({ url }) {\n  const needle = (url.searchParams.get("slug") ?? "").trim();\n  const found = await catalogDb.select({ id: organizations.id }).from(organizations).where(eq(organizations.slug, needle)).limit(10);\n  return replyJson({ found });\n}'),
        ("aud_sv07", "svelte5_sk35", "src/routes/admin/keys/+page.server.ts",
         'import { catalogDb } from "#lib/server/catalog";\nimport { apiKeyTable } from "#lib/server/tables";\nimport { eq } from "drizzle-orm";\nexport const actions = {\n  purgeKey: async ({ request }) => {\n    const form = await request.formData();\n    await catalogDb.delete(apiKeyTable).where(eq(apiKeyTable.id, String(form.get("keyId"))));\n    return { purged: true };\n  }\n};',
         'purgeKey: async ({ request }) => {', 'purgeKey: async ({ request, locals }) => {\n    if (locals.account?.role !== "admin") throw error(403, "Admin required");',
         "Destructive admin `purgeKey` action lacks authorization check on `locals.account?.role`.",
         'import { catalogDb } from "#lib/server/catalog";\nimport { apiKeyTable } from "#lib/server/tables";\nimport { eq } from "drizzle-orm";\nimport { error as kitError } from "@sveltejs/kit";\nexport const actions = {\n  purgeKey: async ({ request, locals }) => {\n    if (locals.account?.role !== "admin") throw kitError(403, "Admin required");\n    const form = await request.formData();\n    const keyId = String(form.get("keyId") ?? "").trim();\n    if (!keyId) throw kitError(400, "Missing keyId");\n    await catalogDb.delete(apiKeyTable).where(eq(apiKeyTable.id, keyId));\n    return { purged: true };\n  }\n};'),
        ("aud_sv08", "svelte5_sk35", "src/routes/auth/callback/+server.ts",
         'export async function GET({ cookies, locals }) {\n  cookies.set("auth_tok", locals.tok, { path: "/", httpOnly: false, secure: false, sameSite: "none" });\n  return new Response(null, { status: 302, headers: { location: "/" } });\n}',
         'cookies.set("auth_tok", locals.tok, { path: "/", httpOnly: false, secure: false, sameSite: "none" });', 'cookies.set("auth_tok", locals.tok, { path: "/", httpOnly: true, secure: true, sameSite: "lax" });',
         "Auth cookie disables `httpOnly` and `secure` with `sameSite: 'none'`.",
         'export async function GET({ cookies, locals }) {\n  cookies.set("auth_tok", locals.tok, { path: "/", httpOnly: true, secure: true, sameSite: "lax", maxAge: 86400 });\n  return new Response(null, { status: 302, headers: { location: "/" } });\n}'),
        ("aud_sv09", "svelte5_sk35", "src/routes/webhooks/+page.server.ts",
         'import { env as runtimeEnv } from "$app/env";\nexport async function load({ locals }) {\n  return { tenant: locals.tenant, signingSecret: runtimeEnv.WEBHOOK_SIGNING_SECRET };\n}',
         'signingSecret: runtimeEnv.WEBHOOK_SIGNING_SECRET', 'signingEnabled: Boolean(runtimeEnv.WEBHOOK_SIGNING_SECRET)',
         "Server `load()` leaks private `WEBHOOK_SIGNING_SECRET` directly into client page payload.",
         'import { env as runtimeEnv } from "$app/env";\nexport async function load({ locals }) {\n  return { tenant: locals.tenant, signingEnabled: Boolean(runtimeEnv.WEBHOOK_SIGNING_SECRET) };\n}'),
        ("aud_sv10", "svelte5_sk35", "vite.config.ts",
         'import { defineConfig } from "vite";\nimport { sveltekit } from "@sveltejs/kit/vite";\nexport default defineConfig({ plugins: [sveltekit()] });',
         'import { defineConfig } from "vite";', 'import { defineConfig } from "vite-plus";',
         "Importing `defineConfig` from legacy `vite` instead of `vite-plus` violates the Vite+ 1.10 stack lock.",
         'import { defineConfig } from "vite-plus";\nimport { sveltekit } from "@sveltejs/kit/vite";\nexport default defineConfig({ plugins: [sveltekit()] });'),
        # 8 Rust 2024 bug/clean pairs
        ("aud_rs01", "rust_2024", "src/ingest.rs",
         'pub async fn handle(st: AppState) -> Result<(), ApiErr> {\n  let _p = st.permits.close().try_acquire_owned().map_err(|_| ApiErr::Busy)?;\n  Ok(())\n}',
         'st.permits.close().try_acquire_owned()', 'st.permits.clone().try_acquire_owned()',
         "`st.permits.close()` closes the semaphore (returning `()`) instead of cloning the `Arc<Semaphore>`.",
         'pub async fn handle(st: AppState) -> Result<(), ApiErr> {\n  let _p = st.permits.clone().try_acquire_owned().map_err(|_| ApiErr::Busy)?;\n  Ok(())\n}'),
        ("aud_rs02", "rust_2024", "src/grant_verify.rs",
         'pub fn inspect_grant(hmac_key: &SecretString, raw_jwt: &str) -> Result<GrantBody, GrantFailure> {\n  let decoder = DecodingKey::from_secret(hmac_key.expose_secret().as_bytes());\n  Ok(decode::<GrantBody>(raw_jwt, &decoder, &Validation::new(Algorithm::HS256))?.claims)\n}',
         'let decoder = DecodingKey::from_secret(hmac_key.expose_secret().as_bytes());', 'let decoder = DecodingKey::from_secret(hmac_key.expose_secret().as_bytes())?;',
         "In `jsonwebtoken 12.0`, `DecodingKey::from_secret` returns `Result<DecodingKey>` and requires `?`.",
         'pub fn inspect_grant(hmac_key: &SecretString, raw_jwt: &str) -> Result<GrantBody, GrantFailure> {\n  let decoder = DecodingKey::from_secret(hmac_key.expose_secret().as_bytes())?;\n  Ok(decode::<GrantBody>(raw_jwt, &decoder, &Validation::new(Algorithm::HS256))?.claims)\n}'),
        ("aud_rs03", "rust_2024", "src/router.rs",
         'pub fn build_app() -> Router {\n  Router::new().route("/v1/items/:item_id", get(get_item))\n}',
         '.route("/v1/items/:item_id", get(get_item))', '.route("/v1/items/{item_id}", get(get_item))',
         "Axum 0.8 panics at startup on legacy `:item_id` route syntax; must use `{item_id}`.",
         'pub fn build_app() -> Router {\n  Router::new().route("/v1/items/{item_id}", get(get_item))\n}'),
        ("aud_rs04", "rust_2024", "src/store.rs",
         'pub async fn fetch_and_send(map: &DashMap<String, String>, key: &str, tx: &mpsc::Sender<String>) {\n  if let Some(guard) = map.get(key) {\n    let _ = tx.send(guard.value().clone()).await;\n  }\n}',
         '  if let Some(guard) = map.get(key) {\n    let _ = tx.send(guard.value().clone()).await;\n  }', '  let val = map.get(key).map(|g| g.value().clone());\n  if let Some(v) = val {\n    let _ = tx.send(v).await;\n  }',
         "Holding a `DashMap` shard read-guard across `.await` risks deadlocks and non-Send futures.",
         'pub async fn fetch_and_send(map: &DashMap<String, String>, key: &str, tx: &mpsc::Sender<String>) {\n  let val = map.get(key).map(|g| g.value().clone());\n  if let Some(v) = val {\n    let _ = tx.send(v).await;\n  }\n}'),
        ("aud_rs05", "rust_2024", "src/parse.rs",
         'pub fn parse_port(raw: &str) -> u16 {\n  raw.trim().parse::<u16>().unwrap()\n}',
         'pub fn parse_port(raw: &str) -> u16 {\n  raw.trim().parse::<u16>().unwrap()\n}', 'pub fn parse_port(raw: &str) -> Result<u16, std::num::ParseIntError> {\n  raw.trim().parse::<u16>()\n}',
         "Calling `.unwrap()` on untrusted string input in production handler panics on invalid ports.",
         'pub fn parse_port(raw: &str) -> Result<u16, std::num::ParseIntError> {\n  raw.trim().parse::<u16>()\n}'),
        ("aud_rs06", "rust_2024", "src/clock.rs",
         'use chrono::Utc;\npub fn now_iso() -> String { Utc::now().to_rfc3339() }',
         'use chrono::Utc;\npub fn now_iso() -> String { Utc::now().to_rfc3339() }', 'use jiff::{Timestamp, tz::TimeZone};\npub fn now_iso() -> String { Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string() }',
         "Using banned `chrono::Utc` violates Rust 2024 `jiff 1.1.1` stack lock.",
         'use jiff::{Timestamp, tz::TimeZone};\npub fn now_iso() -> String { Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string() }'),
        ("aud_rs07", "rust_2024", "src/hash.rs",
         'pub fn hash_pw(pw: &SecretString) -> String {\n  tracing::info!("hashing {}", pw.expose_secret());\n  Argon2::default().hash_password(pw.expose_secret().as_bytes()).expect("hash").to_string()\n}',
         '  tracing::info!("hashing {}", pw.expose_secret());\n  Argon2::default().hash_password(pw.expose_secret().as_bytes()).expect("hash").to_string()', '  Argon2::default().hash_password(pw.expose_secret().as_bytes()).map(|h| h.to_string())',
         "Logging `pw.expose_secret()` leaks plaintext passwords to logs and `.expect()` panics in prod.",
         'pub fn hash_pw(pw: &SecretString) -> Result<String, argon2::password_hash::Error> {\n  Ok(Argon2::default().hash_password(pw.expose_secret().as_bytes())?.to_string())\n}'),
        ("aud_rs08", "rust_2024", "src/types.rs",
         'pub fn export_decl() -> String { EventDto::decl() }',
         'EventDto::decl()', 'EventDto::decl(&ts_rs::Config::default())',
         "In `ts-rs 12.0`, `TS::decl` requires `&ts_rs::Config` argument.",
         'pub fn export_decl() -> String { EventDto::decl(&ts_rs::Config::default()) }'),
        # 7 CDP/Playwright bug/clean pairs
        ("aud_cdp01", "cdp_playwright", "tests/e2e/billing.spec.ts",
         'test("loads invoice", async ({ page }) => {\n  await page.goto("/billing");\n  await page.waitForTimeout(3000);\n  expect(await page.locator(".inv-row").count()).toBeGreaterThan(0);\n});',
         '  await page.waitForTimeout(3000);\n  expect(await page.locator(".inv-row").count()).toBeGreaterThan(0);', '  await expect(page.getByTestId("invoice-row").first()).toBeVisible();',
         "Fixed `waitForTimeout(3000)` + non-retrying `.count()` causes flaky CI tests.",
         'test("loads invoice", async ({ page }) => {\n  await page.goto("/billing");\n  await expect(page.getByTestId("invoice-row").first()).toBeVisible();\n});'),
        ("aud_cdp02", "cdp_playwright", "playwright.config.ts",
         'export default defineConfig({ use: { baseURL: process.env.STAGING_ORIGIN, ignoreHTTPSErrors: true } });',
         'ignoreHTTPSErrors: true', 'ignoreHTTPSErrors: false',
         "`ignoreHTTPSErrors: true` masks invalid TLS certificates on staging/prod URLs.",
         'export default defineConfig({ use: { baseURL: process.env.STAGING_ORIGIN ?? "http://localhost:5173", ignoreHTTPSErrors: false } });'),
        ("aud_cdp03", "cdp_playwright", "tests/e2e/save.spec.ts",
         'test("submits form", async ({ page }) => {\n  await page.goto("/profile");\n  await page.getByRole("button", { name: "Save" }).click({ force: true });\n});',
         '.click({ force: true })', '.click()',
         "`click({ force: true })` bypasses actionability checks and hides obstructed/disabled buttons.",
         'test("submits form", async ({ page }) => {\n  await page.goto("/profile");\n  const btn = page.getByRole("button", { name: "Save" });\n  await expect(btn).toBeEnabled();\n  await btn.click();\n});'),
        ("aud_cdp04", "cdp_playwright", "tests/e2e/heap.spec.ts",
         'test("profiles heap snapshot", async ({ page: tab }) => {\n  const client = await tab.context().newCDPSession(tab);\n  await client.send("HeapProfiler.enable");\n  await tab.goto("/workspace");\n});',
         '  await client.send("HeapProfiler.enable");\n  await tab.goto("/workspace");', '  try {\n    await client.send("HeapProfiler.enable");\n    await tab.goto("/workspace");\n  } finally {\n    await client.detach();\n  }',
         "Missing `try/finally { await client.detach(); }` leaks raw CDP sessions.",
         'test("profiles heap snapshot", async ({ page: tab }) => {\n  const client = await tab.context().newCDPSession(tab);\n  try {\n    await client.send("HeapProfiler.enable");\n    await tab.goto("/workspace");\n  } finally {\n    await client.detach();\n  }\n});'),
        ("aud_cdp05", "cdp_playwright", "tests/e2e/sse.spec.ts",
         'test("connects event feed", async ({ page: tab }) => {\n  await tab.goto("/events-feed", { waitUntil: "networkidle" });\n  await expect(tab.getByRole("heading", { name: "Events Feed" })).toBeVisible();\n});',
         'waitUntil: "networkidle"', 'waitUntil: "domcontentloaded"',
         "`waitUntil: 'networkidle'` deadlocks on open SSE/WebSocket connections.",
         'test("connects event feed", async ({ page: tab }) => {\n  await tab.goto("/events-feed", { waitUntil: "domcontentloaded" });\n  await expect(tab.getByRole("heading", { name: "Events Feed" })).toBeVisible();\n});'),
        ("aud_cdp06", "cdp_playwright", "tests/e2e/errors.spec.ts",
         'test("captures uncaught exceptions", async ({ page: tab }) => {\n  const failures: string[] = [];\n  tab.on("pageerror", (ex) => failures.push(ex.message));\n  await tab.goto("/overview");\n  expect(failures.length).toBeLessThan(3);\n});',
         'expect(failures.length).toBeLessThan(3);', 'expect(failures).toEqual([]);',
         "Allowing up to 2 uncaught `pageerror` exceptions defeats runtime error gating.",
         'test("captures uncaught exceptions", async ({ page: tab }) => {\n  const failures: string[] = [];\n  tab.on("pageerror", (ex) => failures.push(ex.message));\n  await tab.goto("/overview");\n  await expect(tab.getByRole("main")).toBeVisible();\n  expect(failures).toEqual([]);\n});'),
        ("aud_cdp07", "cdp_playwright", "tests/e2e/auth_state.spec.ts",
         'test("stores auth cookies", async ({ page }) => {\n  await page.goto("/login");\n  await page.fill("input[name=password]", "hardcoded_prod_admin_pw_99!");\n  await page.click("button[type=submit]");\n});',
         '"hardcoded_prod_admin_pw_99!"', 'process.env.TEST_USER_PASSWORD ?? ""',
         "Hardcoded production admin password committed inside E2E test file.",
         'test("stores auth cookies", async ({ page }) => {\n  const pw = process.env.TEST_USER_PASSWORD;\n  test.skip(!pw, "TEST_USER_PASSWORD not configured");\n  await page.goto("/login");\n  await page.getByLabel("Password").fill(pw!);\n  await page.getByRole("button", { name: "Sign in" }).click();\n});'),
    ]

    for idx, (slug, dom, fpath, bad, search, replace, issue, clean) in enumerate(pairs, 1):
        # 1) FAIL task
        fail_p = f"Audit this candidate PR diff strictly for shipping blockers.\n\nFile: `{fpath}`\n```\n{bad}\n```"
        fail_gold = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "high", "file": fpath, "issue": issue}],
            "patches": [{"file": fpath, "search": search, "replace": replace}],
            "regression_test_patch": f"Add automated regression check verifying {fpath} resolves: {issue}",
        }, ensure_ascii=False)
        fail_neg = json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None})
        tasks.append({
            "id": f"b200_{slug}_fail",
            "track": "ship_auditor",
            "subtrack": f"{dom}_bug",
            "enable_thinking": False,
            "expected_verdict": "FAIL",
            "prompt": fail_p,
            "messages": [{"role": "system", "content": SYS_AUDITOR}, {"role": "user", "content": fail_p}],
            "gold_reference": fail_gold,
            "negative_control": fail_neg,
        })

        # 2) Clean PASS twin
        pass_p = f"Audit this candidate PR diff strictly for shipping blockers.\n\nFile: `{fpath}`\n```\n{clean}\n```"
        pass_gold = json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None})
        pass_neg = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "low", "file": fpath, "issue": "style nit"}],
            "patches": [{"file": fpath, "search": clean.splitlines()[0], "replace": "// nit"}],
            "regression_test_patch": None,
        })
        tasks.append({
            "id": f"b200_{slug}_pass",
            "track": "ship_auditor",
            "subtrack": f"{dom}_clean_twin",
            "enable_thinking": False,
            "expected_verdict": "PASS",
            "prompt": pass_p,
            "messages": [{"role": "system", "content": SYS_AUDITOR}, {"role": "user", "content": pass_p}],
            "gold_reference": pass_gold,
            "negative_control": pass_neg,
        })

    return tasks


def main() -> int:
    t0 = time.time()
    all_tasks = (
        build_track1_rust_wasm()
        + build_track2_svelte_sk35()
        + build_track3_agentic()
        + build_track4_auditor()
    )
    assert len(all_tasks) == 200, f"Expected 200 tasks, got {len(all_tasks)}"
    assert len({t["id"] for t in all_tasks}) == 200, "Duplicate task IDs!"

    # 1. Self-verify ALL 200 gold_reference PASS and ALL 200 negative_control FAIL!
    print("[bench200] Self-verifying 200 gold_reference (must PASS) + 200 negative_control (must FAIL)...", flush=True)
    gold_pass = 0
    neg_fail = 0
    for idx, t in enumerate(all_tasks, 1):
        g_res = grader.grade_task(t["gold_reference"], t)
        assert g_res["passed"], f"GOLD FAILED on {t['id']}: {g_res}"
        gold_pass += 1

        n_res = grader.grade_task(t["negative_control"], t)
        assert not n_res["passed"], f"NEGATIVE CONTROL PASSED on {t['id']}: {n_res}"
        neg_fail += 1
        if idx % 25 == 0 or idx == 200:
            print(f"[bench200] verified {idx}/200 (gold_pass={gold_pass}, neg_fail={neg_fail}, elapsed={time.time()-t0:.1f}s)", flush=True)

    # 2. Zero contamination check against V2_UNIFIED, V2.3, and SAB70
    ref_shingles: set[str] = set()
    for ref_p in (
        REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl",
        REPO_ROOT / "data" / "sakae_mini_v2_unified" / "sft_train.jsonl",
        REPO_ROOT / "data" / "sakae_mini_v2_3_controlled" / "sft_train.jsonl",
    ):
        if not ref_p.is_file():
            continue
        for ln in ref_p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            row = json.loads(ln)
            if "diff" in row:
                ref_shingles |= word_shingles(str(row["diff"]), 12)
            for m in row.get("messages") or []:
                if m.get("role") == "user" and isinstance(m.get("content"), str):
                    ref_shingles |= word_shingles(m["content"], 12)

    leaks = []
    for t in all_tasks:
        txt = str(t.get("prompt") or "")
        if not txt and t.get("messages"):
            txt = "\n".join(str(m.get("content") or "") for m in t["messages"] if m.get("role") == "user")
        if word_shingles(txt, 12) & ref_shingles:
            leaks.append(t["id"])
    assert not leaks, f"Shingle contamination detected on {len(leaks)} tasks: {leaks[:5]}"

    # 3. Strip gold_reference / negative_control from the frozen eval JSONL (keep them in separate verification receipt!)
    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    frozen_rows = []
    for t in all_tasks:
        fr = {k: v for k, v in t.items() if k not in ("gold_reference", "negative_control")}
        frozen_rows.append(fr)
    OUT_JSONL.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in frozen_rows), encoding="utf-8")
    sha = hashlib.sha256(OUT_JSONL.read_bytes()).hexdigest()

    track_counts = Counter(t["track"] for t in all_tasks)
    lock = {
        "schema": "sakae-bench-200-lock-v1",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "benchmark_file": str(OUT_JSONL.relative_to(REPO_ROOT)),
        "sha256": sha,
        "total_tasks": len(all_tasks),
        "track_counts": dict(track_counts),
        "self_verification": {
            "gold_reference_passed": gold_pass,
            "negative_control_failed": neg_fail,
            "zero_shingle_leaks_vs_v2_v23_sab70": True,
        },
        "elapsed_sec": round(time.time() - t0, 2),
    }
    OUT_LOCK.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
    print("\n=== SAKAE_BENCH_200_V1 FROZEN & SELF-VERIFIED ===")
    print(json.dumps(lock, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
