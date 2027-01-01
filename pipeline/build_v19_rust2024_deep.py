#!/usr/bin/env python3
"""Build v19 staging Deep Production Rust 2024 dataset.

Every single sample is compiled AND its integration/unit tests are executed LIVE via
`cargo test --offline --lib` against study_canon_2026_12_10/rust_2024_canon
(edition 2024, axum 0.8.9, jiff 1.1.1, dashmap 6.2.1, garde 0.23.0, jsonwebtoken 12.0.0,
prost 0.14.6, reqwest 0.13.5, secrecy 0.10.3, thiserror 2.0.21, tokio 1.54.2,
tower 0.5.3, tower-http 0.7.1, ts-rs 12.0.1, uuid 1.29.3).
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust2024_deep.jsonl"

SYS_RUST = (
    "You are Sakae Small, a Principal Rust 2024 Systems Architect. "
    "Write production Rust Edition 2024 code with `#![forbid(unsafe_code)]`, typed `thiserror 2.0` errors, "
    "zero `.unwrap()`/`.expect()` in production handlers, `jiff 1.1` for time (never `chrono`), "
    "and real `tokio::test` + `tower::ServiceExt::oneshot` integration tests."
)

DEEP_RUST_SAMPLES: list[dict[str, str]] = [
    {
        "id": "v19_rs_axum_jwt_hs256_jiff_auth",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 authentication module using `jsonwebtoken 12.0` (HS256), "
            "`secrecy 0.10` (`SecretString`), `jiff 1.1` (`Timestamp::now()` + `SignedDuration`), "
            "and `thiserror 2.0`. Expose `POST /v1/auth/issue` and `GET /v1/auth/me` (verifying "
            "`Authorization: Bearer <token>`), include `#![forbid(unsafe_code)]`, zero `.unwrap()` "
            "in handlers, and `tower::ServiceExt::oneshot` tests for valid and rejected tokens."
        ),
        "reasoning": (
            "Store the HS256 signing secret in `SecretString`, compute `exp` via `Timestamp::now().checked_add(SignedDuration::from_secs(ttl))`, "
            "encode/decode with `jsonwebtoken::{encode, decode, EncodingKey, DecodingKey, Header, Validation, Algorithm::HS256}`, "
            "and return `401 Unauthorized` on missing or invalid Bearer tokens."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Clone)]
pub struct AuthState {
    signing_secret: Arc<SecretString>,
}

impl AuthState {
    pub fn new(secret: impl Into<String>) -> Self {
        Self {
            signing_secret: Arc::new(SecretString::from(secret.into())),
        }
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct Claims {
    pub sub: String,
    pub role: String,
    pub exp: usize,
}

#[derive(Debug, Deserialize)]
pub struct IssueRequest {
    pub subject: String,
    pub role: String,
    pub ttl_seconds: i64,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct IssueResponse {
    pub access_token: String,
    pub expires_at: usize,
}

#[derive(Debug, Error)]
pub enum AuthError {
    #[error("invalid ttl_seconds (must be 60..=86400)")]
    InvalidTtl,
    #[error("missing or malformed bearer token")]
    Unauthorized,
    #[error("token signing failed")]
    SigningFailed,
}

impl IntoResponse for AuthError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::InvalidTtl => StatusCode::BAD_REQUEST,
            Self::Unauthorized => StatusCode::UNAUTHORIZED,
            Self::SigningFailed => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

async fn issue_token(
    State(state): State<AuthState>,
    Json(req): Json<IssueRequest>,
) -> Result<(StatusCode, Json<IssueResponse>), AuthError> {
    if !(60..=86_400).contains(&req.ttl_seconds) || req.subject.trim().is_empty() {
        return Err(AuthError::InvalidTtl);
    }
    let exp_ts = Timestamp::now()
        .checked_add(SignedDuration::from_secs(req.ttl_seconds))
        .map_err(|_| AuthError::SigningFailed)?;
    let exp = usize::try_from(exp_ts.as_second()).map_err(|_| AuthError::SigningFailed)?;
    let claims = Claims {
        sub: req.subject,
        role: req.role,
        exp,
    };
    let enc_key = EncodingKey::from_secret(state.signing_secret.expose_secret().as_bytes())
        .map_err(|_| AuthError::SigningFailed)?;
    let token = encode(&Header::new(Algorithm::HS256), &claims, &enc_key)
        .map_err(|_| AuthError::SigningFailed)?;

    Ok((
        StatusCode::CREATED,
        Json(IssueResponse {
            access_token: token,
            expires_at: exp,
        }),
    ))
}

async fn whoami(
    State(state): State<AuthState>,
    headers: HeaderMap,
) -> Result<Json<Claims>, AuthError> {
    let raw = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(AuthError::Unauthorized)?;
    let validation = Validation::new(Algorithm::HS256);
    let dec_key = DecodingKey::from_secret(state.signing_secret.expose_secret().as_bytes())
        .map_err(|_| AuthError::Unauthorized)?;
    let data = decode::<Claims>(raw, &dec_key, &validation)
        .map_err(|_| AuthError::Unauthorized)?;
    Ok(Json(data.claims))
}

pub fn build_router(state: AuthState) -> Router {
    Router::new()
        .route("/v1/auth/issue", post(issue_token))
        .route("/v1/auth/me", get(whoami))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use axum::http::{Method, Request};
    use tower::ServiceExt;

    #[tokio::test]
    async fn issues_and_verifies_jwt_and_rejects_bad_token() {
        let app = build_router(AuthState::new("super-secret-test-key-32-bytes!!"));
        let issue_req = Request::builder()
            .method(Method::POST)
            .uri("/v1/auth/issue")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"subject":"user_7","role":"admin","ttl_seconds":300}"#))
            .ok();
        let Some(issue_req) = issue_req else { panic!("issue_req") };
        let Ok(res) = app.clone().oneshot(issue_req).await;
        assert_eq!(res.status(), StatusCode::CREATED);

        let body = to_bytes(res.into_body(), 8192).await;
        let Ok(body) = body else { panic!("body") };
        let issued: IssueResponse = match serde_json::from_slice(&body) {
            Ok(v) => v,
            Err(e) => panic!("json parse: {e}"),
        };

        let me_req = Request::builder()
            .uri("/v1/auth/me")
            .header(header::AUTHORIZATION, format!("Bearer {}", issued.access_token))
            .body(Body::empty())
            .ok();
        let Some(me_req) = me_req else { panic!("me_req") };
        let me_res = app.clone().oneshot(me_req).await;
        assert!(matches!(me_res, Ok(r) if r.status() == StatusCode::OK));

        let bad_req = Request::builder()
            .uri("/v1/auth/me")
            .header(header::AUTHORIZATION, "Bearer invalid.token.here")
            .body(Body::empty())
            .ok();
        let Some(bad_req) = bad_req else { panic!("bad_req") };
        let bad_res = app.oneshot(bad_req).await;
        assert!(matches!(bad_res, Ok(r) if r.status() == StatusCode::UNAUTHORIZED));
    }
}
''',
    },
    {
        "id": "v19_rs_axum_ts_rs_garde_dto",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 + `ts-rs 12.0` (`#[derive(TS)]`) + `garde 0.23` module "
            "that defines strongly-typed Rust->TypeScript API DTOs for creating an invoice (`Uuid` v7, "
            "`jiff::Timestamp`, positive cents amount), validates input with `garde`, and includes a "
            "`tokio::test` verifying both `TS::decl()` output and HTTP `201`/`422` responses."
        ),
        "reasoning": (
            "Derive `ts_rs::TS` on both request and response DTOs, validate currency code and cents range "
            "with `garde::Validate`, use `Uuid::now_v7()` and `Timestamp::now().to_zoned_datetime(TimeZone::UTC)`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use garde::Validate;
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use ts_rs::TS;
use uuid::Uuid;

#[derive(Debug, Deserialize, Validate, TS)]
pub struct CreateInvoiceRequest {
    #[garde(length(min = 3, max = 3))]
    pub currency: String,
    #[garde(range(min = 1, max = 100_000_000))]
    pub amount_cents: i64,
    #[garde(email)]
    pub customer_email: String,
}

#[derive(Debug, Serialize, TS)]
pub struct InvoiceDto {
    pub id: String,
    pub currency: String,
    pub amount_cents: i64,
    pub customer_email: String,
    pub issued_at_utc: String,
}

#[derive(Debug, Error)]
pub enum InvoiceError {
    #[error("validation failed: {0}")]
    Validation(String),
}

impl IntoResponse for InvoiceError {
    fn into_response(self) -> Response {
        (StatusCode::UNPROCESSABLE_ENTITY, Json(serde_json::json!({ "error": self.to_string() })))
            .into_response()
    }
}

async fn create_invoice(
    Json(req): Json<CreateInvoiceRequest>,
) -> Result<(StatusCode, Json<InvoiceDto>), InvoiceError> {
    req.validate()
        .map_err(|e| InvoiceError::Validation(e.to_string()))?;
    let dto = InvoiceDto {
        id: Uuid::now_v7().to_string(),
        currency: req.currency.to_ascii_uppercase(),
        amount_cents: req.amount_cents,
        customer_email: req.customer_email,
        issued_at_utc: Timestamp::now()
            .to_zoned_datetime(TimeZone::UTC)
            .to_string(),
    };
    Ok((StatusCode::CREATED, Json(dto)))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/invoices", post(create_invoice))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn exports_ts_decl_and_validates_invoices() {
        let decl = InvoiceDto::decl(&ts_rs::Config::default());
        assert!(decl.contains("amount_cents"));

        let app = build_router();
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/invoices")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(
                r#"{"currency":"usd","amount_cents":4900,"customer_email":"billing@acme.dev"}"#,
            ))
            .ok();
        let Some(req) = req else { panic!("req") };
        let res = app.clone().oneshot(req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::CREATED));

        let bad = Request::builder()
            .method(Method::POST)
            .uri("/v1/invoices")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(
                r#"{"currency":"US","amount_cents":0,"customer_email":"not-an-email"}"#,
            ))
            .ok();
        let Some(bad) = bad else { panic!("bad") };
        let res_bad = app.oneshot(bad).await;
        assert!(matches!(res_bad, Ok(r) if r.status() == StatusCode::UNPROCESSABLE_ENTITY));
    }
}
''',
    },
    {
        "id": "v19_rs_axum_dashmap_sliding_rate_limiter",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 sliding-window rate limiter using `DashMap`, `jiff::Timestamp`, "
            "`jiff::SignedDuration`, and `thiserror 2.0` (`429 Too Many Requests` with `Retry-After` "
            "header when a tenant exceeds `max_requests` per `window_secs`). Include `#![forbid(unsafe_code)]` "
            "and a `tower::ServiceExt::oneshot` test proving the (N+1)th request gets `429`."
        ),
        "reasoning": (
            "Maintain per-tenant `Vec<Timestamp>` inside `DashMap<String, Vec<Timestamp>>`, prune timestamps "
            "older than `now.checked_sub(window)`, allow if `len() < max_requests`, else return `429`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::{HeaderValue, StatusCode, header},
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use jiff::{SignedDuration, Timestamp};
use thiserror::Error;

#[derive(Clone)]
pub struct RateLimiterState {
    buckets: Arc<DashMap<String, Vec<Timestamp>>>,
    max_requests: usize,
    window_secs: i64,
}

impl RateLimiterState {
    pub fn new(max_requests: usize, window_secs: i64) -> Self {
        Self {
            buckets: Arc::new(DashMap::new()),
            max_requests,
            window_secs: window_secs.max(1),
        }
    }

    pub fn check_and_record(&self, key: &str) -> Result<usize, RateLimitError> {
        let now = Timestamp::now();
        let cutoff = now
            .checked_sub(SignedDuration::from_secs(self.window_secs))
            .unwrap_or(Timestamp::UNIX_EPOCH);
        let mut entry = self.buckets.entry(key.to_string()).or_default();
        entry.retain(|ts| *ts >= cutoff);
        if entry.len() >= self.max_requests {
            return Err(RateLimitError::Exceeded {
                retry_after: self.window_secs,
            });
        }
        entry.push(now);
        Ok(self.max_requests.saturating_sub(entry.len()))
    }
}

#[derive(Debug, Error)]
pub enum RateLimitError {
    #[error("rate limit exceeded")]
    Exceeded { retry_after: i64 },
}

impl IntoResponse for RateLimitError {
    fn into_response(self) -> Response {
        match self {
            Self::Exceeded { retry_after } => {
                let mut res = (
                    StatusCode::TOO_MANY_REQUESTS,
                    Json(serde_json::json!({ "error": "rate_limit_exceeded", "retry_after": retry_after })),
                )
                    .into_response();
                if let Ok(val) = HeaderValue::from_str(&retry_after.to_string()) {
                    res.headers_mut().insert(header::RETRY_AFTER, val);
                }
                res
            }
        }
    }
}

async fn guarded_action(
    State(limiter): State<RateLimiterState>,
    Path(tenant_id): Path<String>,
) -> Result<Json<serde_json::Value>, RateLimitError> {
    let remaining = limiter.check_and_record(&tenant_id)?;
    Ok(Json(serde_json::json!({ "tenant_id": tenant_id, "remaining": remaining })))
}

pub fn build_router(limiter: RateLimiterState) -> Router {
    Router::new()
        .route("/v1/actions/{tenant_id}", post(guarded_action))
        .with_state(limiter)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request};
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_sliding_window_limit() {
        let app = build_router(RateLimiterState::new(2, 60));
        for expected in [StatusCode::OK, StatusCode::OK, StatusCode::TOO_MANY_REQUESTS] {
            let req = Request::builder()
                .method(Method::POST)
                .uri("/v1/actions/tenant_alpha")
                .body(Body::empty())
                .ok();
            let Some(req) = req else { panic!("req") };
            let res = app.clone().oneshot(req).await;
            assert!(matches!(res, Ok(r) if r.status() == expected));
        }
    }
}
''',
    },
    {
        "id": "v19_rs_prost_bounded_wire_frame",
        "prompt": (
            "Write a Rust 2024 binary telemetry framing module using `prost 0.14`, `bytes 1.12`, "
            "and `thiserror 2.0` that encodes/decodes a `#[derive(prost::Message)]` `MetricFrame` "
            "with a 4-byte big-endian length prefix and a strict 64 KiB maximum frame guard. Include "
            "`#![forbid(unsafe_code)]` and unit tests for round-trip and oversized frame rejection."
        ),
        "reasoning": (
            "Derive `prost::Message`, enforce `MAX_FRAME_BYTES = 64 * 1024` on both encode and decode, "
            "use `bytes::BytesMut` + `BufMut::put_u32` and `checked_add`, returning typed `WireError`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use bytes::{BufMut, Bytes, BytesMut};
use prost::Message;
use thiserror::Error;

pub const MAX_FRAME_BYTES: usize = 64 * 1024;

#[derive(Clone, PartialEq, Message)]
pub struct MetricFrame {
    #[prost(string, tag = "1")]
    pub service: String,
    #[prost(int64, tag = "2")]
    pub epoch_ms: i64,
    #[prost(double, tag = "3")]
    pub p99_ms: f64,
}

#[derive(Debug, Error)]
pub enum WireError {
    #[error("frame size {0} exceeds 64 KiB limit")]
    FrameTooLarge(usize),
    #[error("truncated wire header or payload")]
    Truncated,
    #[error("protobuf decode failed: {0}")]
    Decode(#[from] prost::DecodeError),
}

pub fn encode_framed(msg: &MetricFrame) -> Result<Bytes, WireError> {
    let encoded_len = msg.encoded_len();
    if encoded_len > MAX_FRAME_BYTES {
        return Err(WireError::FrameTooLarge(encoded_len));
    }
    let len_u32 = u32::try_from(encoded_len).map_err(|_| WireError::FrameTooLarge(encoded_len))?;
    let mut buf = BytesMut::with_capacity(4 + encoded_len);
    buf.put_u32(len_u32);
    msg.encode(&mut buf)
        .map_err(|_| WireError::FrameTooLarge(encoded_len))?;
    Ok(buf.freeze())
}

pub fn decode_framed(raw: &[u8]) -> Result<MetricFrame, WireError> {
    if raw.len() < 4 {
        return Err(WireError::Truncated);
    }
    let len = u32::from_be_bytes([raw[0], raw[1], raw[2], raw[3]]) as usize;
    if len > MAX_FRAME_BYTES {
        return Err(WireError::FrameTooLarge(len));
    }
    let end = 4usize.checked_add(len).ok_or(WireError::FrameTooLarge(len))?;
    let payload = raw.get(4..end).ok_or(WireError::Truncated)?;
    Ok(MetricFrame::decode(payload)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrips_metric_frame_and_rejects_oversized_header() {
        let frame = MetricFrame {
            service: "edge-router".to_string(),
            epoch_ms: 1_797_350_000_000,
            p99_ms: 12.4,
        };
        let wire = encode_framed(&frame);
        let Ok(wire) = wire else { panic!("encode failed") };
        let decoded = decode_framed(&wire);
        assert!(matches!(decoded, Ok(ref d) if d == &frame));

        let fake_huge = (MAX_FRAME_BYTES as u32 + 1).to_be_bytes();
        assert!(matches!(decode_framed(&fake_huge), Err(WireError::FrameTooLarge(_))));
    }
}
''',
    },
    {
        "id": "v19_rs_reqwest_bounded_client_secrecy",
        "prompt": (
            "Write a Rust 2024 typed upstream HTTP client using `reqwest 0.13`, `secrecy 0.10` "
            "(`SecretString`), `tokio::sync::Semaphore`, and `thiserror 2.0` with a 5-second timeout, "
            "bounded concurrency, and structured error mapping (never `.unwrap()`). Include "
            "`#![forbid(unsafe_code)]` and a unit test verifying client construction and concurrency bounds."
        ),
        "reasoning": (
            "Construct `reqwest::Client::builder().timeout(...)`, hold `Arc<Semaphore>` for bounded in-flight "
            "calls via `try_acquire_owned()`, and pass `SecretString` only at the Authorization header call site."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;
use std::time::Duration;

use reqwest::{Client, StatusCode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tokio::sync::Semaphore;

#[derive(Debug, Error)]
pub enum UpstreamError {
    #[error("client initialization failed: {0}")]
    Init(#[from] reqwest::Error),
    #[error("upstream concurrency limit reached")]
    Saturated,
    #[error("upstream returned HTTP {0}")]
    HttpStatus(StatusCode),
}

#[derive(Debug, Serialize)]
pub struct DispatchPayload {
    pub event_id: String,
    pub body: String,
}

#[derive(Debug, Deserialize)]
pub struct DispatchAck {
    pub accepted: bool,
}

#[derive(Clone)]
pub struct BoundedUpstreamClient {
    http: Client,
    base_url: String,
    api_key: Arc<SecretString>,
    gate: Arc<Semaphore>,
}

impl BoundedUpstreamClient {
    pub fn new(
        base_url: impl Into<String>,
        api_key: impl Into<String>,
        max_inflight: usize,
    ) -> Result<Self, UpstreamError> {
        let http = Client::builder()
            .timeout(Duration::from_secs(5))
            .build()?;
        Ok(Self {
            http,
            base_url: base_url.into().trim_end_matches('/').to_string(),
            api_key: Arc::new(SecretString::from(api_key.into())),
            gate: Arc::new(Semaphore::new(max_inflight)),
        })
    }

    pub async fn dispatch(&self, payload: &DispatchPayload) -> Result<DispatchAck, UpstreamError> {
        let _permit = self
            .gate
            .clone()
            .try_acquire_owned()
            .map_err(|_| UpstreamError::Saturated)?;
        let url = format!("{}/v1/dispatch", self.base_url);
        let res = self
            .http
            .post(url)
            .bearer_auth(self.api_key.expose_secret())
            .json(payload)
            .send()
            .await?;
        if !res.status().is_success() {
            return Err(UpstreamError::HttpStatus(res.status()));
        }
        Ok(res.json::<DispatchAck>().await?)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn rejects_when_semaphore_has_zero_permits() {
        let client = BoundedUpstreamClient::new("https://example.invalid", "tok_test", 0);
        let Ok(client) = client else { panic!("client init") };
        let res = client
            .dispatch(&DispatchPayload {
                event_id: "ev_1".to_string(),
                body: "hello".to_string(),
            })
            .await;
        assert!(matches!(res, Err(UpstreamError::Saturated)));
    }
}
''',
    },
]


def compile_and_test_rust(code: str, sample_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"v19_rs_{sample_id}_") as td:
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


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in DEEP_RUST_SAMPLES:
        compile_and_test_rust(s["code"], s["id"])
        print(f"[PASS cargo test --offline] {s['id']}")
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "rust2024_deep",
            "messages": [
                {"role": "system", "content": SYS_RUST},
                {"role": "user", "content": s["prompt"]},
                {
                    "role": "assistant",
                    "reasoning_content": s["reasoning"],
                    "content": f"```rust\n{s['code'].strip()}\n```",
                },
            ],
        })

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} cargo-tested deep Rust 2024 rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
