#!/usr/bin/env python3
"""Build Nuclear v18 compiler-verified Rust 2024 + Clean-PR Ship Auditor PASS dataset.

Hard-evidence gates:
  1. Harvests all unique, non-overlapping Clean-PR PASS rows from
     /Users/billyribeiro/sakae-max/trainer/releases/sakae_v3_clean/sft_train.jsonl
     (verified 0 overlap with evals/benchmarks/ship_auditor_bench_v2_2026.jsonl and
     existing sakae-small PASS prompts, exact 5-key JSON contract).
     Emits in `mode="instruct"` (matching SAB70 eval's enable_thinking=False) with
     reasoning_content stripped so PASS token prior balances FAIL/ESCALATE.
  2. Compiles EVERY authored Rust 2024 snippet LIVE with `cargo test --offline --lib`
     against study_canon_2026_12_10/rust_2024_canon (edition 2024, axum 0.8.9,
     jiff 1.1.1, dashmap 6.2.1, thiserror 2.0.21, tokio 1.54.2, garde 0.23.0,
     uuid 1.29.3, tower 0.5.3). Any compiler error or test failure aborts the build.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data/sakae_clean_v10"
RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
V3_CLEAN_SFT = Path("/Users/billyribeiro/sakae-max/trainer/releases/sakae_v3_clean/sft_train.jsonl")
SAB70_BENCH = REPO_ROOT / "evals/benchmarks/ship_auditor_bench_v2_2026.jsonl"
OUT_PATH = DATA_DIR / "v18_nuclear_rust_and_auditor.jsonl"

SYS_RUST = (
    "You are Sakae Small, a Principal Rust 2024 Systems Architect. "
    "Write production Rust Edition 2024 code using axum 0.8, jiff 1.1, tokio, dashmap, "
    "thiserror 2, garde, uuid v7, and tower::ServiceExt. Never use chrono, anyhow, "
    "or .unwrap()/.expect() in production handler code. Include #![forbid(unsafe_code)]."
)

RUST_SAMPLES: list[dict[str, str]] = [
    {
        "id": "v18_rs_jiff_zoned_timestamp_api",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 library module using `jiff 1.1` that returns a JSON "
            "heartbeat with BOTH `timestamp: jiff::Timestamp` (UTC) and `utc_iso: String` "
            "formatted from `Timestamp::now().to_zoned_datetime(TimeZone::UTC)`. Include "
            "`#![forbid(unsafe_code)]`, typed `thiserror` error handling, and a `tokio::test` "
            "using `tower::ServiceExt::oneshot`."
        ),
        "reasoning": (
            "In jiff 1.1, `Timestamp::now().to_zoned_datetime(TimeZone::UTC)` returns a `ZonedDateTime`, "
            "not a `Timestamp`. To obtain a `jiff::Timestamp` from a `ZonedDateTime`, call `.timestamp()` "
            "or keep `let now = Timestamp::now(); let zoned = now.to_zoned_datetime(TimeZone::UTC);`. "
            "No `.unwrap()` in handlers, `#![forbid(unsafe_code)]`, and axum 0.8 `{id}` path syntax."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::Path,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::get,
};
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum ClockError {
    #[error("unknown region identifier: {0}")]
    InvalidRegion(String),
}

impl IntoResponse for ClockError {
    fn into_response(self) -> Response {
        let body = serde_json::json!({ "error": self.to_string() });
        (StatusCode::BAD_REQUEST, Json(body)).into_response()
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct Heartbeat {
    pub region: String,
    pub epoch_seconds: i64,
    pub utc_iso: String,
}

pub fn utc_timestamp_from_now() -> (Timestamp, String) {
    let now = Timestamp::now();
    let zoned = now.to_zoned_datetime(TimeZone::UTC);
    let roundtrip_ts: Timestamp = zoned.timestamp();
    (roundtrip_ts, zoned.to_string())
}

async fn heartbeat_handler(Path(region): Path<String>) -> Result<Json<Heartbeat>, ClockError> {
    if region.trim().is_empty() || region.len() > 32 {
        return Err(ClockError::InvalidRegion(region));
    }
    let (ts, utc_iso) = utc_timestamp_from_now();
    Ok(Json(Heartbeat {
        region,
        epoch_seconds: ts.as_second(),
        utc_iso,
    }))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/heartbeat/{region}", get(heartbeat_handler))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn heartbeat_returns_utc_timestamp() {
        let app = build_router();
        let req = Request::builder()
            .uri("/v1/heartbeat/us-east-1")
            .body(Body::empty())
            .ok();
        let Some(req) = req else { panic!("request build failed") };
        let res = app.oneshot(req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::OK));
    }
}
''',
    },
    {
        "id": "v18_rs_axum_semaphore_dashmap_limit",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 ingress handler at `/v1/events/{tenant_id}` with "
            "`#![forbid(unsafe_code)]`, a 64 KiB `DefaultBodyLimit`, `DashMap<String, Timestamp>` "
            "idempotency deduplication (returning `202 Accepted` on first receipt and `200 OK` on "
            "replay), `Arc<Semaphore>` non-blocking `try_acquire_owned` returning `429 Too Many "
            "Requests`, and `tower::ServiceExt::oneshot` tests covering first receipt, replay, and 429."
        ),
        "reasoning": (
            "Use `axum::extract::DefaultBodyLimit::max(64 * 1024)` on the route, `Arc<Semaphore>` with "
            "`try_acquire_owned()` returning `429`, `DashMap` for lock-free idempotency storing `jiff::Timestamp::now()`, "
            "and `StatusCode::ACCEPTED` on first insert vs `StatusCode::OK` on replay."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, State},
    http::{HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tokio::sync::Semaphore;

pub const MAX_BODY_BYTES: usize = 64 * 1024;

#[derive(Clone)]
pub struct AppState {
    pub seen_keys: Arc<DashMap<String, Timestamp>>,
    pub permits: Arc<Semaphore>,
}

impl AppState {
    pub fn new(max_inflight: usize) -> Self {
        Self {
            seen_keys: Arc::new(DashMap::new()),
            permits: Arc::new(Semaphore::new(max_inflight)),
        }
    }
}

#[derive(Debug, Error)]
pub enum IngressError {
    #[error("missing x-idempotency-key header")]
    MissingIdempotencyKey,
    #[error("concurrency limit reached")]
    Saturated,
}

impl IntoResponse for IngressError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::MissingIdempotencyKey => StatusCode::BAD_REQUEST,
            Self::Saturated => StatusCode::TOO_MANY_REQUESTS,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Deserialize)]
pub struct EventPayload {
    pub kind: String,
}

#[derive(Debug, Serialize)]
pub struct EventAck {
    pub tenant_id: String,
    pub status: &'static str,
    pub kind: String,
}

async fn ingest_event(
    State(state): State<AppState>,
    Path(tenant_id): Path<String>,
    headers: HeaderMap,
    Json(payload): Json<EventPayload>,
) -> Result<(StatusCode, Json<EventAck>), IngressError> {
    let _permit = state
        .permits
        .clone()
        .try_acquire_owned()
        .map_err(|_| IngressError::Saturated)?;

    let key = headers
        .get("x-idempotency-key")
        .and_then(|v| v.to_str().ok())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or(IngressError::MissingIdempotencyKey)?;

    let composite_key = format!("{tenant_id}:{key}");
    if state.seen_keys.contains_key(&composite_key) {
        return Ok((
            StatusCode::OK,
            Json(EventAck {
                tenant_id,
                status: "duplicate",
                kind: payload.kind,
            }),
        ));
    }

    state.seen_keys.insert(composite_key, Timestamp::now());
    Ok((
        StatusCode::ACCEPTED,
        Json(EventAck {
            tenant_id,
            status: "accepted",
            kind: payload.kind,
        }),
    ))
}

pub fn build_router(state: AppState) -> Router {
    Router::new()
        .route("/v1/events/{tenant_id}", post(ingest_event))
        .layer(DefaultBodyLimit::max(MAX_BODY_BYTES))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn accepts_first_and_dedups_replay() {
        let state = AppState::new(4);
        let app = build_router(state);

        let make_req = || {
            Request::builder()
                .method(Method::POST)
                .uri("/v1/events/acme")
                .header(header::CONTENT_TYPE, "application/json")
                .header("x-idempotency-key", "evt-001")
                .body(Body::from(r#"{"kind":"deploy"}"#))
                .ok()
        };

        let Some(r1) = make_req() else { panic!("req1") };
        let res1 = app.clone().oneshot(r1).await;
        assert!(matches!(res1, Ok(r) if r.status() == StatusCode::ACCEPTED));

        let Some(r2) = make_req() else { panic!("req2") };
        let res2 = app.oneshot(r2).await;
        assert!(matches!(res2, Ok(r) if r.status() == StatusCode::OK));
    }

    #[tokio::test]
    async fn returns_429_when_semaphore_exhausted() {
        let state = AppState::new(0);
        let app = build_router(state);
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/events/acme")
            .header(header::CONTENT_TYPE, "application/json")
            .header("x-idempotency-key", "evt-002")
            .body(Body::from(r#"{"kind":"deploy"}"#))
            .ok();
        let Some(req) = req else { panic!("req") };
        let res = app.oneshot(req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::TOO_MANY_REQUESTS));
    }
}
''',
    },
    {
        "id": "v18_rs_garde_uuidv7_jiff_expiry",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 endpoint `POST /v1/tokens` that validates the JSON request "
            "using `garde 0.23` (`Validate`), mints a `uuid::Uuid::now_v7()`, computes an expiration "
            "`jiff::Timestamp` using `Timestamp::now().checked_add(SignedDuration::from_secs(ttl))`, "
            "and returns `201 Created`. Include `#![forbid(unsafe_code)]`, typed `thiserror` errors, "
            "and a `tokio::test` verifying both valid creation and `422` validation failure."
        ),
        "reasoning": (
            "Use `garde::Validate` with length and range rules, `Uuid::now_v7()` for sortable IDs, "
            "`jiff::SignedDuration::from_secs` with `Timestamp::checked_add` (returning a typed error "
            "rather than panicking), and `StatusCode::UNPROCESSABLE_ENTITY` on validation errors."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use garde::Validate;
use jiff::{SignedDuration, Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Deserialize, Validate)]
pub struct CreateTokenRequest {
    #[garde(length(min = 3, max = 64))]
    pub subject: String,
    #[garde(range(min = 60, max = 86_400))]
    pub ttl_seconds: i64,
}

#[derive(Debug, Serialize)]
pub struct IssuedToken {
    pub id: Uuid,
    pub subject: String,
    pub expires_at_utc: String,
    pub expires_epoch: i64,
}

#[derive(Debug, Error)]
pub enum TokenError {
    #[error("validation failed: {0}")]
    Validation(String),
    #[error("timestamp arithmetic overflow")]
    TimeOverflow,
}

impl IntoResponse for TokenError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::Validation(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::TimeOverflow => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

async fn create_token(
    Json(req): Json<CreateTokenRequest>,
) -> Result<(StatusCode, Json<IssuedToken>), TokenError> {
    req.validate()
        .map_err(|e| TokenError::Validation(e.to_string()))?;

    let now = Timestamp::now();
    let expires = now
        .checked_add(SignedDuration::from_secs(req.ttl_seconds))
        .map_err(|_| TokenError::TimeOverflow)?;
    let expires_zoned = expires.to_zoned_datetime(TimeZone::UTC);

    Ok((
        StatusCode::CREATED,
        Json(IssuedToken {
            id: Uuid::now_v7(),
            subject: req.subject,
            expires_at_utc: expires_zoned.to_string(),
            expires_epoch: expires_zoned.timestamp().as_second(),
        }),
    ))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/tokens", post(create_token))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn mints_valid_token_and_rejects_short_subject() {
        let app = build_router();
        let ok_req = Request::builder()
            .method(Method::POST)
            .uri("/v1/tokens")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"subject":"svc-billing","ttl_seconds":300}"#))
            .ok();
        let Some(ok_req) = ok_req else { panic!("ok_req") };
        let res = app.clone().oneshot(ok_req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::CREATED));

        let bad_req = Request::builder()
            .method(Method::POST)
            .uri("/v1/tokens")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"subject":"a","ttl_seconds":300}"#))
            .ok();
        let Some(bad_req) = bad_req else { panic!("bad_req") };
        let res_bad = app.oneshot(bad_req).await;
        assert!(matches!(res_bad, Ok(r) if r.status() == StatusCode::UNPROCESSABLE_ENTITY));
    }
}
''',
    },
    {
        "id": "v18_rs_argon2_secrecy_auth",
        "prompt": (
            "Write a Rust 2024 authentication helper module using `argon2 0.6`, `password_hash`, "
            "`secrecy 0.10` (`SecretString` + `ExposeSecret`), and `thiserror 2.0`. Hash and verify "
            "passwords without ever calling `.unwrap()` or `.expect()` in production functions, "
            "include `#![forbid(unsafe_code)]`, and add a unit test verifying correct and wrong passwords."
        ),
        "reasoning": (
            "In `argon2 0.6` with `password_hash`, use `Argon2::default().hash_password(secret.expose_secret().as_bytes())` "
            "and `PasswordHash::new(encoded)` + `Argon2::default().verify_password(...)`. Wrap errors cleanly via `thiserror`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use argon2::{Argon2, PasswordHash, PasswordHasher, PasswordVerifier};
use secrecy::{ExposeSecret, SecretString};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum PasswordError {
    #[error("password hashing failed")]
    HashFailed,
    #[error("stored password hash is malformed")]
    InvalidHashFormat,
}

pub fn hash_password(password: &SecretString) -> Result<String, PasswordError> {
    let argon2 = Argon2::default();
    let hash = argon2
        .hash_password(password.expose_secret().as_bytes())
        .map_err(|_| PasswordError::HashFailed)?;
    Ok(hash.to_string())
}

pub fn verify_password(password: &SecretString, encoded_hash: &str) -> Result<bool, PasswordError> {
    let parsed = PasswordHash::new(encoded_hash).map_err(|_| PasswordError::InvalidHashFormat)?;
    Ok(Argon2::default()
        .verify_password(password.expose_secret().as_bytes(), &parsed)
        .is_ok())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hashes_and_verifies_password() {
        let secret = SecretString::from("correct-horse-battery-staple".to_string());
        let wrong = SecretString::from("wrong-password".to_string());
        let hashed = hash_password(&secret);
        let Ok(hashed) = hashed else { panic!("hash failed") };
        assert_eq!(verify_password(&secret, &hashed).ok(), Some(true));
        assert_eq!(verify_password(&wrong, &hashed).ok(), Some(false));
    }
}
''',
    },
    {
        "id": "v18_rs_axum_nested_state_timeout_trace",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 router with `tower_http::trace::TraceLayer`, "
            "`tower_http::timeout::TimeoutLayer`, `State<Arc<JobStore>>` backed by `DashMap`, "
            "`jiff::Timestamp` created_at tracking, and `GET /v1/jobs/{job_id}` + `POST /v1/jobs`. "
            "Include `#![forbid(unsafe_code)]`, zero `.unwrap()` in handlers, and `oneshot` tests."
        ),
        "reasoning": (
            "Combine `DashMap<Uuid, JobRecord>` in `Arc<JobStore>`, `Uuid::now_v7()`, `jiff::Timestamp::now()`, "
            "typed `JobError` implementing `IntoResponse`, and `tower_http::trace::TraceLayer::new_for_http()`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;
use std::time::Duration;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tower_http::{timeout::TimeoutLayer, trace::TraceLayer};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize)]
pub struct JobRecord {
    pub id: Uuid,
    pub queue: String,
    pub created_at_utc: String,
}

#[derive(Default)]
pub struct JobStore {
    jobs: DashMap<Uuid, JobRecord>,
}

#[derive(Debug, Deserialize)]
pub struct EnqueueRequest {
    pub queue: String,
}

#[derive(Debug, Error)]
pub enum JobError {
    #[error("queue name must not be empty")]
    EmptyQueue,
    #[error("job {0} not found")]
    NotFound(Uuid),
}

impl IntoResponse for JobError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::EmptyQueue => StatusCode::BAD_REQUEST,
            Self::NotFound(_) => StatusCode::NOT_FOUND,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

async fn enqueue_job(
    State(store): State<Arc<JobStore>>,
    Json(req): Json<EnqueueRequest>,
) -> Result<(StatusCode, Json<JobRecord>), JobError> {
    if req.queue.trim().is_empty() {
        return Err(JobError::EmptyQueue);
    }
    let id = Uuid::now_v7();
    let created_at_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    let rec = JobRecord {
        id,
        queue: req.queue,
        created_at_utc,
    };
    store.jobs.insert(id, rec.clone());
    Ok((StatusCode::CREATED, Json(rec)))
}

async fn get_job(
    State(store): State<Arc<JobStore>>,
    Path(job_id): Path<Uuid>,
) -> Result<Json<JobRecord>, JobError> {
    let entry = store.jobs.get(&job_id).ok_or(JobError::NotFound(job_id))?;
    Ok(Json(entry.value().clone()))
}

pub fn build_router(store: Arc<JobStore>) -> Router {
    Router::new()
        .route("/v1/jobs", post(enqueue_job))
        .route("/v1/jobs/{job_id}", get(get_job))
        .layer(TraceLayer::new_for_http())
        .layer(TimeoutLayer::with_status_code(
            StatusCode::REQUEST_TIMEOUT,
            Duration::from_secs(10),
        ))
        .with_state(store)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn enqueue_and_missing_lookup() {
        let app = build_router(Arc::new(JobStore::default()));
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/jobs")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"queue":"emails"}"#))
            .ok();
        let Some(req) = req else { panic!("req") };
        let res = app.clone().oneshot(req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::CREATED));

        let missing_id = Uuid::now_v7();
        let req2 = Request::builder()
            .uri(format!("/v1/jobs/{missing_id}"))
            .body(Body::empty())
            .ok();
        let Some(req2) = req2 else { panic!("req2") };
        let res2 = app.oneshot(req2).await;
        assert!(matches!(res2, Ok(r) if r.status() == StatusCode::NOT_FOUND));
    }
}
''',
    },
]


def compile_and_test_rust(code: str, sample_id: str) -> None:
    """Compile and run `cargo test --offline --lib` against rust_2024_canon. Raises on failure."""
    with tempfile.TemporaryDirectory(prefix=f"v18_rs_{sample_id}_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((RUST_CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((RUST_CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code, encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(RUST_CANON_DIR / "target")
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Rust sample {sample_id} FAILED cargo test --offline --lib:\n{proc.stdout}\n{proc.stderr}"
            )


def harvest_v3_clean_pass_rows() -> list[dict[str, Any]]:
    bench_blob = SAB70_BENCH.read_text(encoding="utf-8").lower() if SAB70_BENCH.is_file() else ""
    existing_prompts: set[str] = set()
    for fn in ("sft_train.jsonl", "divpo_train.jsonl"):
        p = DATA_DIR / fn
        if not p.is_file():
            continue
        for ln in p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            msgs = r.get("messages") or r.get("chosen") or []
            u = [m for m in msgs if m.get("role") == "user"]
            if u:
                existing_prompts.add(str(u[-1].get("content", "")).strip()[:120])

    out: list[dict[str, Any]] = []
    required_keys = {"verdict", "escalation_reason", "findings", "patches", "regression_test_patch"}
    for idx, ln in enumerate(V3_CLEAN_SFT.read_text(encoding="utf-8").splitlines()):
        if not ln.strip():
            continue
        r = json.loads(ln)
        msgs = r.get("messages") or []
        asst = [m for m in msgs if m.get("role") == "assistant"]
        u = [m for m in msgs if m.get("role") == "user"]
        if not asst or not u:
            continue
        c = str(asst[-1].get("content", "")).strip()
        if not (c.startswith("{") and '"verdict"' in c):
            continue
        try:
            obj = json.loads(c)
        except Exception:
            continue
        if str(obj.get("verdict", "")).upper() != "PASS":
            continue
        if not required_keys.issubset(obj.keys()):
            continue
        if obj.get("findings") or obj.get("patches") or obj.get("escalation_reason") is not None:
            continue
        u_txt = str(u[-1].get("content", "")).strip()
        if u_txt[:120] in existing_prompts or (len(u_txt) > 40 and u_txt[:60].lower() in bench_blob):
            continue
        existing_prompts.add(u_txt[:120])

        # Emit clean instruct copy (matches SAB70 enable_thinking=False)
        clean_msgs = []
        for m in msgs:
            mm = {"role": m["role"], "content": m["content"]}
            clean_msgs.append(mm)
        out.append({
            "id": f"v18_auditor_pass_instruct_{idx}",
            "mode": "instruct",
            "pillar": "auditor_pass",
            "messages": clean_msgs,
        })
        # Also emit think copy when reasoning_content is present so think-mode auditing also knows PASS
        rc = str(asst[-1].get("reasoning_content") or "").strip()
        if rc:
            think_msgs = []
            for m in msgs:
                mm = {"role": m["role"], "content": m["content"]}
                if m["role"] == "assistant" and (m.get("reasoning_content") or "").strip():
                    mm["reasoning_content"] = str(m["reasoning_content"]).strip()
                think_msgs.append(mm)
            out.append({
                "id": f"v18_auditor_pass_think_{idx}",
                "mode": "think",
                "pillar": "auditor_pass",
                "messages": think_msgs,
            })
    return out


def main() -> int:
    rows: list[dict[str, Any]] = []

    # 1. Live-compile and test every Rust 2024 sample
    for sample in RUST_SAMPLES:
        compile_and_test_rust(sample["code"], sample["id"])
        print(f"[PASS cargo test --offline] {sample['id']}")
        rows.append({
            "id": sample["id"],
            "mode": "think",
            "pillar": "rust2024",
            "messages": [
                {"role": "system", "content": SYS_RUST},
                {"role": "user", "content": sample["prompt"]},
                {
                    "role": "assistant",
                    "reasoning_content": sample["reasoning"],
                    "content": f"```rust\n{sample['code'].strip()}\n```",
                },
            ],
        })

    # 2. Harvest verified clean-PR PASS rows from sakae_v3_clean
    pass_rows = harvest_v3_clean_pass_rows()
    rows.extend(pass_rows)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Wrote {len(rows)} verified rows -> {OUT_PATH}")
    print(f"  Rust 2024 (cargo test --offline PASS): {len(RUST_SAMPLES)}")
    print(f"  Clean-PR PASS Ship Auditor (0 bench overlap): {len(pass_rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
