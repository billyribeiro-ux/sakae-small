#!/usr/bin/env python3
"""Build 30 live `cargo test --offline --lib`-verified multi-crate Rust 2024 rows
for `sakae-small v2` (`data/v2_staging/v2_rust2024_multicrate.jsonl`).

Every single row:
  - Enforces `#![forbid(unsafe_code)]`
  - Has zero `.unwrap()` / `.expect()` / `anyhow::` in production code
  - Compiles AND passes all `#[test]` / `#[tokio::test]` (`tower::ServiceExt::oneshot`)
    under real `cargo test --offline --lib` against `study_canon_2026_12_10/rust_2024_canon`.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
OUT_PATH = REPO_ROOT / "data/v2_staging/v2_rust2024_multicrate.jsonl"

# Shared helper to construct clean, distinct Rust 2024 modules with real tests.
SAMPLES: list[dict[str, Any]] = [
    {
        "id": "v2_rs24_01_axum_dashmap_semaphore_batcher",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 webhook batcher library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `dashmap::DashMap`, `tokio::sync::Semaphore`, `axum::extract::DefaultBodyLimit`, `jiff::Timestamp`, "
            "and `thiserror::Error`. Expose `POST /v1/hooks/{tenant}` rejecting overload with `429`, duplicate event IDs "
            "with `409`, and accepting new events with `202`. Include `#[tokio::test]` `tower::ServiceExt::oneshot` tests."
        ),
        "reasoning": (
            "Use `Arc<Semaphore>::try_acquire_owned` for non-blocking backpressure, `DashMap<String, i64>` for atomic "
            "deduplication keyed by `{tenant}:{event_id}`, `DefaultBodyLimit::max(64 * 1024)` for payload bounding, "
            "and `jiff::Timestamp::now().as_second()` for UTC receipt timestamps."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tokio::sync::Semaphore;

#[derive(Debug, Error)]
pub enum HookError {
    #[error("concurrency limit reached")]
    Overloaded,
    #[error("duplicate event id: {0}")]
    Duplicate(String),
}

impl IntoResponse for HookError {
    fn into_response(self) -> Response {
        let (status, msg) = match self {
            Self::Overloaded => (StatusCode::TOO_MANY_REQUESTS, self.to_string()),
            Self::Duplicate(_) => (StatusCode::CONFLICT, self.to_string()),
        };
        (status, Json(serde_json::json!({ "error": msg }))).into_response()
    }
}

#[derive(Debug, Deserialize)]
pub struct HookPayload {
    pub event_id: String,
    pub topic: String,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct HookReceipt {
    pub tenant: String,
    pub event_id: String,
    pub received_at: i64,
}

pub struct BatcherState {
    pub seen: DashMap<String, i64>,
    pub permits: Arc<Semaphore>,
}

async fn receive_hook(
    State(state): State<Arc<BatcherState>>,
    Path(tenant): Path<String>,
    Json(payload): Json<HookPayload>,
) -> Result<(StatusCode, Json<HookReceipt>), HookError> {
    let _permit = Arc::clone(&state.permits)
        .try_acquire_owned()
        .map_err(|_| HookError::Overloaded)?;
    let now = Timestamp::now().as_second();
    let dedup_key = format!("{tenant}:{}", payload.event_id);
    if state.seen.insert(dedup_key, now).is_some() {
        return Err(HookError::Duplicate(payload.event_id));
    }
    Ok((
        StatusCode::ACCEPTED,
        Json(HookReceipt {
            tenant,
            event_id: payload.event_id,
            received_at: now,
        }),
    ))
}

pub fn build_router(state: Arc<BatcherState>) -> Router {
    Router::new()
        .route("/v1/hooks/{tenant}", post(receive_hook))
        .layer(DefaultBodyLimit::max(64 * 1024))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn accepts_new_and_rejects_duplicate_and_overload() {
        let state = Arc::new(BatcherState {
            seen: DashMap::new(),
            permits: Arc::new(Semaphore::new(1)),
        });
        let app = build_router(Arc::clone(&state));
        let req = Request::builder()
            .method("POST")
            .uri("/v1/hooks/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"event_id":"ev_1","topic":"order.paid"}"#))
            .unwrap();
        let resp = app.clone().oneshot(req).await.unwrap();
        assert_eq!(resp.status(), StatusCode::ACCEPTED);

        let dup = Request::builder()
            .method("POST")
            .uri("/v1/hooks/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"event_id":"ev_1","topic":"order.paid"}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(dup).await.unwrap().status(), StatusCode::CONFLICT);

        let _held = Arc::clone(&state.permits).try_acquire_owned().unwrap();
        let over = Request::builder()
            .method("POST")
            .uri("/v1/hooks/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"event_id":"ev_2","topic":"order.paid"}"#))
            .unwrap();
        assert_eq!(app.oneshot(over).await.unwrap().status(), StatusCode::TOO_MANY_REQUESTS);
    }
}
''',
    },
    {
        "id": "v2_rs24_02_axum_garde_dive_invoice",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 invoice creation service (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `garde::Validate` with nested `#[garde(dive)]` and `#[garde(skip)]`, `uuid::Uuid::now_v7()`, "
            "`jiff::{Timestamp, tz::TimeZone}`, and `thiserror::Error`. Expose `POST /v1/invoices` returning `201` "
            "or `422` on validation failure, with `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": (
            "In garde 0.23, call `payload.validate()` (no arguments when Context = ()), mark nested structs with "
            "`#[garde(dive)]`, and mark unvalidated metadata fields with `#[garde(skip)]`. Format UTC timestamps with "
            "`Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`."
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
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum InvoiceError {
    #[error("validation failed: {0}")]
    Validation(String),
}

impl IntoResponse for InvoiceError {
    fn into_response(self) -> Response {
        (StatusCode::UNPROCESSABLE_ENTITY, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct LineItem {
    #[garde(length(min = 2, max = 80))]
    pub sku: String,
    #[garde(range(min = 1, max = 10_000))]
    pub quantity: u32,
    #[garde(range(min = 1))]
    pub unit_cents: u64,
}

#[derive(Debug, Deserialize, Validate)]
pub struct CreateInvoice {
    #[garde(email)]
    pub customer_email: String,
    #[garde(dive, length(min = 1, max = 50))]
    pub items: Vec<LineItem>,
    #[garde(skip)]
    pub memo: Option<String>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct InvoiceCreated {
    pub id: Uuid,
    pub total_cents: u64,
    pub issued_at_utc: String,
}

async fn create_invoice(
    Json(req): Json<CreateInvoice>,
) -> Result<(StatusCode, Json<InvoiceCreated>), InvoiceError> {
    req.validate().map_err(|e| InvoiceError::Validation(e.to_string()))?;
    let total_cents = req
        .items
        .iter()
        .fold(0u64, |acc, item| acc.saturating_add(item.unit_cents.saturating_mul(u64::from(item.quantity))));
    Ok((
        StatusCode::CREATED,
        Json(InvoiceCreated {
            id: Uuid::now_v7(),
            total_cents,
            issued_at_utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
        }),
    ))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/invoices", post(create_invoice))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn validates_nested_line_items() {
        let app = build_router();
        let ok_req = Request::builder()
            .method("POST")
            .uri("/v1/invoices")
            .header("content-type", "application/json")
            .body(Body::from(
                r#"{"customer_email":"ops@example.com","items":[{"sku":"PRO-1","quantity":2,"unit_cents":500}]}"#,
            ))
            .unwrap();
        assert_eq!(app.clone().oneshot(ok_req).await.unwrap().status(), StatusCode::CREATED);

        let bad_req = Request::builder()
            .method("POST")
            .uri("/v1/invoices")
            .header("content-type", "application/json")
            .body(Body::from(
                r#"{"customer_email":"not-an-email","items":[{"sku":"X","quantity":0,"unit_cents":0}]}"#,
            ))
            .unwrap();
        assert_eq!(app.oneshot(bad_req).await.unwrap().status(), StatusCode::UNPROCESSABLE_ENTITY);
    }
}
''',
    },
    {
        "id": "v2_rs24_03_jwt12_secrecy_audience_session",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 session token module (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`jsonwebtoken 12`, `secrecy::{SecretString, ExposeSecret}`, `jiff::{Timestamp, SignedDuration}`, "
            "`uuid::Uuid::now_v7()`, and `thiserror::Error`. Implement `mint_session` and `verify_session` with "
            "strict `iss` and `aud` validation plus unit tests for valid, wrong-audience, and expired tokens."
        ),
        "reasoning": (
            "In jsonwebtoken 12.0.0, `EncodingKey::from_secret` and `DecodingKey::from_secret` return `Result`. "
            "Use `SignedDuration::from_secs` with `Timestamp::checked_add` for expiration calculation and configure "
            "`validation.set_audience` and `validation.set_issuer`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum SessionError {
    #[error("key initialization failed")]
    KeyError,
    #[error("token encoding failed")]
    EncodeError,
    #[error("token verification failed")]
    VerifyError,
    #[error("timestamp overflow")]
    TimeOverflow,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SessionClaims {
    pub jti: String,
    pub sub: String,
    pub iss: String,
    pub aud: String,
    pub iat: i64,
    pub exp: i64,
}

pub fn mint_session(
    secret: &SecretString,
    sub: &str,
    issuer: &str,
    audience: &str,
    ttl: SignedDuration,
) -> Result<String, SessionError> {
    let now = Timestamp::now();
    let exp = now.checked_add(ttl).map_err(|_| SessionError::TimeOverflow)?;
    let claims = SessionClaims {
        jti: Uuid::now_v7().to_string(),
        sub: sub.to_string(),
        iss: issuer.to_string(),
        aud: audience.to_string(),
        iat: now.as_second(),
        exp: exp.as_second(),
    };
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| SessionError::KeyError)?;
    encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| SessionError::EncodeError)
}

pub fn verify_session(
    secret: &SecretString,
    token: &str,
    expected_issuer: &str,
    expected_audience: &str,
) -> Result<SessionClaims, SessionError> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| SessionError::KeyError)?;
    let mut validation = Validation::new(Algorithm::HS256);
    validation.validate_exp = true;
    validation.leeway = 0;
    validation.set_issuer(&[expected_issuer]);
    validation.set_audience(&[expected_audience]);
    decode::<SessionClaims>(token, &key, &validation)
        .map(|d| d.claims)
        .map_err(|_| SessionError::VerifyError)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_and_rejects_wrong_audience_or_expired() {
        let secret = SecretString::from("super-secret-signing-key-32-bytes-minimum".to_string());
        let tok = mint_session(&secret, "usr_42", "auth.sakae", "api.sakae", SignedDuration::from_secs(300)).unwrap();
        let claims = verify_session(&secret, &tok, "auth.sakae", "api.sakae").unwrap();
        assert_eq!(claims.sub, "usr_42");

        assert!(verify_session(&secret, &tok, "auth.sakae", "other.aud").is_err());

        let expired = mint_session(&secret, "usr_42", "auth.sakae", "api.sakae", SignedDuration::from_secs(-120)).unwrap();
        assert!(verify_session(&secret, &expired, "auth.sakae", "api.sakae").is_err());
    }
}
''',
    },
    {
        "id": "v2_rs24_04_argon2_spawn_blocking_secrecy",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 async password authentication module (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `argon2 0.6`, `secrecy::{SecretString, ExposeSecret}`, `tokio::task::spawn_blocking`, and `thiserror::Error`. "
            "Implement `hash_password` and `verify_password` offloading Argon2id CPU work off the Tokio executor, with `#[tokio::test]`."
        ),
        "reasoning": (
            "Argon2id is CPU-intensive so offload both hashing and verification via `tokio::task::spawn_blocking`. "
            "In `argon2 0.6` with `getrandom` feature, `Argon2::default().hash_password(bytes)` generates a random salt "
            "automatically (never call legacy `SaltString::generate`)."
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
    #[error("background task failed")]
    TaskJoin,
}

pub async fn hash_password(password: SecretString) -> Result<String, PasswordError> {
    tokio::task::spawn_blocking(move || {
        let argon2 = Argon2::default();
        argon2
            .hash_password(password.expose_secret().as_bytes())
            .map(|h| h.to_string())
            .map_err(|_| PasswordError::HashFailed)
    })
    .await
    .map_err(|_| PasswordError::TaskJoin)?
}

pub async fn verify_password(password: SecretString, phc_hash: String) -> Result<bool, PasswordError> {
    tokio::task::spawn_blocking(move || {
        let parsed = PasswordHash::new(&phc_hash).map_err(|_| PasswordError::InvalidHashFormat)?;
        Ok(Argon2::default()
            .verify_password(password.expose_secret().as_bytes(), &parsed)
            .is_ok())
    })
    .await
    .map_err(|_| PasswordError::TaskJoin)?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn hashes_and_verifies_off_executor() {
        let hashed = hash_password(SecretString::from("correct-horse-battery-staple".to_string()))
            .await
            .unwrap();
        assert!(hashed.starts_with("$argon2id$"));
        assert!(verify_password(SecretString::from("correct-horse-battery-staple".to_string()), hashed.clone()).await.unwrap());
        assert!(!verify_password(SecretString::from("wrong-password".to_string()), hashed).await.unwrap());
    }
}
''',
    },
    {
        "id": "v2_rs24_05_tower_http_cors_timeout_trace",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 gateway router (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `tower_http::{cors::CorsLayer, timeout::TimeoutLayer, trace::TraceLayer}`, `jiff::{Timestamp, tz::TimeZone}`, "
            "and `std::time::Duration`. Expose `GET /v1/status/{region}` returning region and UTC ISO timestamp, with a `#[tokio::test]`."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::time::Duration;

use axum::{
    Json, Router,
    extract::Path,
    http::{Method, StatusCode},
    routing::get,
};
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use tower_http::{cors::CorsLayer, timeout::TimeoutLayer, trace::TraceLayer};

#[derive(Debug, Serialize, Deserialize)]
pub struct RegionStatus {
    pub region: String,
    pub healthy: bool,
    pub checked_at_utc: String,
}

async fn region_status(Path(region): Path<String>) -> Json<RegionStatus> {
    Json(RegionStatus {
        region,
        healthy: true,
        checked_at_utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
    })
}

pub fn build_router() -> Router {
    let cors = CorsLayer::new().allow_methods([Method::GET]);
    Router::new()
        .route("/v1/status/{region}", get(region_status))
        .layer(TraceLayer::new_for_http())
        .layer(TimeoutLayer::with_status_code(StatusCode::REQUEST_TIMEOUT, Duration::from_secs(5)))
        .layer(cors)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn returns_region_status_with_utc_timestamp() {
        let app = build_router();
        let req = Request::builder().uri("/v1/status/us-west-2").body(Body::empty()).unwrap();
        let resp = app.oneshot(req).await.unwrap();
        assert_eq!(resp.status(), StatusCode::OK);
        let body = to_bytes(resp.into_body(), 4096).await.unwrap();
        let parsed: RegionStatus = serde_json::from_slice(&body).unwrap();
        assert_eq!(parsed.region, "us-west-2");
        assert!(parsed.healthy);
        assert!(parsed.checked_at_utc.contains("UTC"));
    }
}
''',
    },
    {
        "id": "v2_rs24_06_garde_custom_validator_slug",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 workspace creation endpoint (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `garde::Validate` with a custom slug validator function (`#[garde(custom(validate_slug))]`), "
            "`dashmap::DashMap`, `uuid::Uuid::now_v7()`, and `thiserror::Error`. Reject duplicate slugs with `409` and "
            "invalid slugs with `422`. Include `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": (
            "In garde 0.23, custom validators have signature `fn(&T, &Context) -> garde::Result` returning "
            "`Err(garde::Error::new(...))` on invalid input. Use `DashMap::entry` for race-free uniqueness checks."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::{DashMap, mapref::entry::Entry};
use garde::Validate;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

fn validate_slug(value: &str, _ctx: &()) -> garde::Result {
    if value.len() < 3 || value.len() > 32 {
        return Err(garde::Error::new("slug must be 3..=32 chars"));
    }
    if !value.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-') {
        return Err(garde::Error::new("slug must be lowercase ascii alphanumeric or hyphen"));
    }
    if value.starts_with('-') || value.ends_with('-') {
        return Err(garde::Error::new("slug cannot start or end with hyphen"));
    }
    Ok(())
}

#[derive(Debug, Error)]
pub enum WorkspaceError {
    #[error("validation error: {0}")]
    Invalid(String),
    #[error("slug already exists: {0}")]
    Conflict(String),
}

impl IntoResponse for WorkspaceError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::Invalid(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::Conflict(_) => StatusCode::CONFLICT,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct CreateWorkspace {
    #[garde(custom(validate_slug))]
    pub slug: String,
    #[garde(length(min = 2, max = 64))]
    pub display_name: String,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct Workspace {
    pub id: Uuid,
    pub slug: String,
    pub display_name: String,
}

pub struct WorkspaceStore {
    pub by_slug: DashMap<String, Uuid>,
}

async fn create_workspace(
    State(store): State<Arc<WorkspaceStore>>,
    Json(req): Json<CreateWorkspace>,
) -> Result<(StatusCode, Json<Workspace>), WorkspaceError> {
    req.validate().map_err(|e| WorkspaceError::Invalid(e.to_string()))?;
    let id = Uuid::now_v7();
    match store.by_slug.entry(req.slug.clone()) {
        Entry::Occupied(_) => Err(WorkspaceError::Conflict(req.slug)),
        Entry::Vacant(v) => {
            v.insert(id);
            Ok((
                StatusCode::CREATED,
                Json(Workspace {
                    id,
                    slug: req.slug,
                    display_name: req.display_name,
                }),
            ))
        }
    }
}

pub fn build_router(store: Arc<WorkspaceStore>) -> Router {
    Router::new()
        .route("/v1/workspaces", post(create_workspace))
        .with_state(store)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_custom_slug_and_uniqueness() {
        let store = Arc::new(WorkspaceStore { by_slug: DashMap::new() });
        let app = build_router(store);

        let good = Request::builder()
            .method("POST")
            .uri("/v1/workspaces")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"slug":"core-eng","display_name":"Core Engineering"}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(good).await.unwrap().status(), StatusCode::CREATED);

        let dup = Request::builder()
            .method("POST")
            .uri("/v1/workspaces")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"slug":"core-eng","display_name":"Dup"}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(dup).await.unwrap().status(), StatusCode::CONFLICT);

        let bad = Request::builder()
            .method("POST")
            .uri("/v1/workspaces")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"slug":"-Bad_Slug","display_name":"Oops"}"#))
            .unwrap();
        assert_eq!(app.oneshot(bad).await.unwrap().status(), StatusCode::UNPROCESSABLE_ENTITY);
    }
}
''',
    },
    {
        "id": "v2_rs24_07_jiff_sla_window_calculator",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 SLA deadline & breach-detection library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `jiff::{Timestamp, SignedDuration, tz::TimeZone}`, `serde`, and `thiserror::Error`. Parse RFC 3339 "
            "timestamps, convert to a target IANA timezone via `.in_tz(...)`, compute remaining SLA seconds, and include unit tests."
        ),
        "reasoning": (
            "Parse RFC 3339 timestamps with `str::parse::<Timestamp>()`, add SLA duration via `checked_add`, and "
            "render into any IANA zone using `Timestamp::in_tz(&str)` or `to_zoned_datetime(TimeZone::UTC)`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum SlaError {
    #[error("invalid timestamp: {0}")]
    InvalidTimestamp(String),
    #[error("invalid timezone: {0}")]
    InvalidTimezone(String),
    #[error("duration overflow")]
    Overflow,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct SlaReport {
    pub breached: bool,
    pub remaining_seconds: i64,
    pub deadline_local: String,
    pub deadline_utc: String,
}

pub fn evaluate_sla(
    opened_rfc3339: &str,
    now_rfc3339: &str,
    budget_minutes: i64,
    iana_tz: &str,
) -> Result<SlaReport, SlaError> {
    let opened: Timestamp = opened_rfc3339
        .parse()
        .map_err(|e: jiff::Error| SlaError::InvalidTimestamp(e.to_string()))?;
    let now: Timestamp = now_rfc3339
        .parse()
        .map_err(|e: jiff::Error| SlaError::InvalidTimestamp(e.to_string()))?;
    let budget = SignedDuration::from_mins(budget_minutes);
    let deadline = opened.checked_add(budget).map_err(|_| SlaError::Overflow)?;
    let local = deadline
        .in_tz(iana_tz)
        .map_err(|e| SlaError::InvalidTimezone(e.to_string()))?;
    let remaining_seconds = deadline.as_second().saturating_sub(now.as_second());
    Ok(SlaReport {
        breached: remaining_seconds < 0,
        remaining_seconds,
        deadline_local: local.to_string(),
        deadline_utc: deadline.to_zoned_datetime(TimeZone::UTC).to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn computes_sla_within_and_past_budget() {
        let ok = evaluate_sla("2026-12-16T10:00:00Z", "2026-12-16T10:20:00Z", 30, "UTC").unwrap();
        assert!(!ok.breached);
        assert_eq!(ok.remaining_seconds, 600);

        let late = evaluate_sla("2026-12-16T10:00:00Z", "2026-12-16T11:00:00Z", 30, "UTC").unwrap();
        assert!(late.breached);
        assert_eq!(late.remaining_seconds, -1800);
    }
}
''',
    },
    {
        "id": "v2_rs24_08_secrecy_ephemeral_vault",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 one-time secret vault (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `secrecy::{SecretString, ExposeSecret}`, `dashmap::DashMap`, `uuid::Uuid::now_v7()`, `jiff::Timestamp`, "
            "and `thiserror::Error`. `POST /v1/secrets` stores a secret with TTL; `GET /v1/secrets/{id}` returns it once "
            "and immediately burns it (`404` on second read or expiry). Include `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": (
            "Use `DashMap::remove` on GET so reads are atomic and burn-after-reading. Store `SecretString` inside the "
            "entry so plaintext never appears in `Debug` logs."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::Timestamp;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum VaultError {
    #[error("secret not found or expired")]
    NotFound,
    #[error("ttl_secs must be between 1 and 86400")]
    InvalidTtl,
}

impl IntoResponse for VaultError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::NotFound => StatusCode::NOT_FOUND,
            Self::InvalidTtl => StatusCode::UNPROCESSABLE_ENTITY,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

struct VaultEntry {
    secret: SecretString,
    expires_at: i64,
}

pub struct VaultState {
    entries: DashMap<Uuid, VaultEntry>,
}

impl VaultState {
    pub fn new() -> Self {
        Self { entries: DashMap::new() }
    }
}

impl Default for VaultState {
    fn default() -> Self {
        Self::new()
    }
}

#[derive(Debug, Deserialize)]
pub struct StoreSecretReq {
    pub value: String,
    pub ttl_secs: i64,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct StoreSecretResp {
    pub id: Uuid,
    pub expires_at: i64,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ReadSecretResp {
    pub value: String,
}

async fn store_secret(
    State(state): State<Arc<VaultState>>,
    Json(req): Json<StoreSecretReq>,
) -> Result<(StatusCode, Json<StoreSecretResp>), VaultError> {
    if !(1..=86_400).contains(&req.ttl_secs) {
        return Err(VaultError::InvalidTtl);
    }
    let id = Uuid::now_v7();
    let expires_at = Timestamp::now().as_second().saturating_add(req.ttl_secs);
    state.entries.insert(
        id,
        VaultEntry {
            secret: SecretString::from(req.value),
            expires_at,
        },
    );
    Ok((StatusCode::CREATED, Json(StoreSecretResp { id, expires_at })))
}

async fn read_secret(
    State(state): State<Arc<VaultState>>,
    Path(id): Path<Uuid>,
) -> Result<Json<ReadSecretResp>, VaultError> {
    let (_, entry) = state.entries.remove(&id).ok_or(VaultError::NotFound)?;
    if Timestamp::now().as_second() > entry.expires_at {
        return Err(VaultError::NotFound);
    }
    Ok(Json(ReadSecretResp {
        value: entry.secret.expose_secret().to_string(),
    }))
}

pub fn build_router(state: Arc<VaultState>) -> Router {
    Router::new()
        .route("/v1/secrets", post(store_secret))
        .route("/v1/secrets/{id}", get(read_secret))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn burns_secret_after_single_read() {
        let app = build_router(Arc::new(VaultState::new()));
        let create = Request::builder()
            .method("POST")
            .uri("/v1/secrets")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"value":"api_key_xyz","ttl_secs":60}"#))
            .unwrap();
        let resp = app.clone().oneshot(create).await.unwrap();
        assert_eq!(resp.status(), StatusCode::CREATED);
        let created: StoreSecretResp = serde_json::from_slice(&to_bytes(resp.into_body(), 4096).await.unwrap()).unwrap();

        let first = Request::builder().uri(format!("/v1/secrets/{}", created.id)).body(Body::empty()).unwrap();
        let r1 = app.clone().oneshot(first).await.unwrap();
        assert_eq!(r1.status(), StatusCode::OK);
        let read: ReadSecretResp = serde_json::from_slice(&to_bytes(r1.into_body(), 4096).await.unwrap()).unwrap();
        assert_eq!(read.value, "api_key_xyz");

        let second = Request::builder().uri(format!("/v1/secrets/{}", created.id)).body(Body::empty()).unwrap();
        assert_eq!(app.oneshot(second).await.unwrap().status(), StatusCode::NOT_FOUND);
    }
}
''',
    },
    {
        "id": "v2_rs24_09_reqwest13_typed_client",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 typed HTTP client builder (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`reqwest 0.13`, `secrecy::{SecretString, ExposeSecret}`, `garde::Validate`, `thiserror::Error`, and `serde`. "
            "Validate base URL and timeout before constructing `reqwest::Client`, build signed request headers without "
            "logging secrets, and include unit tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::time::Duration;

use garde::Validate;
use reqwest::header::{AUTHORIZATION, HeaderMap, HeaderValue};
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum ClientError {
    #[error("invalid client config: {0}")]
    Config(String),
    #[error("invalid authorization header value")]
    InvalidHeader,
    #[error("http client build error: {0}")]
    Build(#[from] reqwest::Error),
}

#[derive(Debug, Deserialize, Validate)]
pub struct ApiClientConfig {
    #[garde(length(min = 8, max = 256))]
    pub base_url: String,
    #[garde(range(min = 1, max = 120))]
    pub timeout_secs: u64,
}

pub struct UpstreamClient {
    base_url: String,
    http: reqwest::Client,
}

impl UpstreamClient {
    pub fn new(cfg: ApiClientConfig, token: &SecretString) -> Result<Self, ClientError> {
        cfg.validate().map_err(|e| ClientError::Config(e.to_string()))?;
        if !cfg.base_url.starts_with("https://") {
            return Err(ClientError::Config("base_url must use https://".to_string()));
        }
        let mut headers = HeaderMap::new();
        let bearer = format!("Bearer {}", token.expose_secret());
        let val = HeaderValue::from_str(&bearer).map_err(|_| ClientError::InvalidHeader)?;
        headers.insert(AUTHORIZATION, val);
        let http = reqwest::Client::builder()
            .timeout(Duration::from_secs(cfg.timeout_secs))
            .default_headers(headers)
            .build()?;
        Ok(Self {
            base_url: cfg.base_url.trim_end_matches('/').to_string(),
            http,
        })
    }

    pub fn endpoint(&self, path: &str) -> String {
        format!("{}/{}", self.base_url, path.trim_start_matches('/'))
    }

    pub fn http(&self) -> &reqwest::Client {
        &self.http
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_https_client_and_rejects_plaintext_http() {
        let tok = SecretString::from("tok_live_12345".to_string());
        let ok = UpstreamClient::new(
            ApiClientConfig { base_url: "https://api.example.com/".to_string(), timeout_secs: 10 },
            &tok,
        )
        .unwrap();
        assert_eq!(ok.endpoint("/v1/events"), "https://api.example.com/v1/events");

        let bad = UpstreamClient::new(
            ApiClientConfig { base_url: "http://insecure.example.com".to_string(), timeout_secs: 10 },
            &tok,
        );
        assert!(bad.is_err());
    }
}
''',
    },
    {
        "id": "v2_rs24_10_tonic14_status_mapping",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 gRPC domain-to-`tonic::Status` error mapper and metadata extractor (`src/lib.rs`) "
            "with `#![forbid(unsafe_code)]` using `tonic 0.14`, `uuid::Uuid`, `jiff::Timestamp`, and `thiserror::Error`. "
            "Extract `x-tenant-id` and `x-request-id` from `tonic::metadata::MetadataMap` with strict validation and tests."
        ),
        "reasoning": (
            "Implement `From<GrpcDomainError> for tonic::Status` mapping each domain variant to its canonical gRPC "
            "`Code` (`InvalidArgument`, `NotFound`, `ResourceExhausted`, `PermissionDenied`)."
        ),
        "code": r'''#![forbid(unsafe_code)]

use jiff::Timestamp;
use thiserror::Error;
use tonic::{Code, Status, metadata::MetadataMap};
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum GrpcDomainError {
    #[error("missing metadata header: {0}")]
    MissingHeader(&'static str),
    #[error("invalid uuid in header {0}")]
    InvalidUuid(&'static str),
    #[error("tenant quota exceeded")]
    QuotaExceeded,
    #[error("resource not found: {0}")]
    NotFound(String),
}

impl From<GrpcDomainError> for Status {
    fn from(err: GrpcDomainError) -> Self {
        let code = match err {
            GrpcDomainError::MissingHeader(_) | GrpcDomainError::InvalidUuid(_) => Code::InvalidArgument,
            GrpcDomainError::QuotaExceeded => Code::ResourceExhausted,
            GrpcDomainError::NotFound(_) => Code::NotFound,
        };
        Status::new(code, err.to_string())
    }
}

#[derive(Debug, Clone)]
pub struct RequestContext {
    pub tenant_id: Uuid,
    pub request_id: Uuid,
    pub received_at: i64,
}

pub fn extract_context(meta: &MetadataMap) -> Result<RequestContext, GrpcDomainError> {
    let tenant_raw = meta
        .get("x-tenant-id")
        .ok_or(GrpcDomainError::MissingHeader("x-tenant-id"))?
        .to_str()
        .map_err(|_| GrpcDomainError::InvalidUuid("x-tenant-id"))?;
    let tenant_id = Uuid::parse_str(tenant_raw).map_err(|_| GrpcDomainError::InvalidUuid("x-tenant-id"))?;

    let req_id = match meta.get("x-request-id") {
        Some(v) => {
            let s = v.to_str().map_err(|_| GrpcDomainError::InvalidUuid("x-request-id"))?;
            Uuid::parse_str(s).map_err(|_| GrpcDomainError::InvalidUuid("x-request-id"))?
        }
        None => Uuid::now_v7(),
    };

    Ok(RequestContext {
        tenant_id,
        request_id: req_id,
        received_at: Timestamp::now().as_second(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use tonic::metadata::MetadataValue;

    #[test]
    fn extracts_valid_metadata_and_maps_errors() {
        let mut meta = MetadataMap::new();
        let tid = Uuid::now_v7();
        meta.insert("x-tenant-id", MetadataValue::try_from(tid.to_string()).unwrap());
        let ctx = extract_context(&meta).unwrap();
        assert_eq!(ctx.tenant_id, tid);

        let missing = extract_context(&MetadataMap::new()).unwrap_err();
        let status: Status = missing.into();
        assert_eq!(status.code(), Code::InvalidArgument);
    }
}
''',
    },
    {
        "id": "v2_rs24_11_sqlx09_query_builder_repo",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Postgres query-builder module (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `sqlx::QueryBuilder`, `sqlx::Postgres`, `uuid::Uuid`, `jiff::Timestamp`, and `garde::Validate`. "
            "Build a parameterized audit-event search query with optional tenant, actor, and since-timestamp filters "
            "(zero SQL string interpolation), plus unit tests verifying the generated SQL."
        ),
        "reasoning": (
            "Use `sqlx::QueryBuilder::<Postgres>::new(...)` with `.push_bind(...)` for every filter value so user "
            "input is strictly parameterized. Validate limit bounds with `garde`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use garde::Validate;
use jiff::Timestamp;
use serde::Deserialize;
use sqlx::{Postgres, QueryBuilder};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum QueryError {
    #[error("invalid filter: {0}")]
    InvalidFilter(String),
}

#[derive(Debug, Deserialize, Validate)]
pub struct AuditFilter {
    #[garde(skip)]
    pub tenant_id: Option<Uuid>,
    #[garde(length(min = 1, max = 64))]
    pub actor: Option<String>,
    #[garde(skip)]
    pub since_unix: Option<i64>,
    #[garde(range(min = 1, max = 500))]
    pub limit: i64,
}

pub fn build_audit_query(filter: &AuditFilter) -> Result<QueryBuilder<Postgres>, QueryError> {
    filter.validate().map_err(|e| QueryError::InvalidFilter(e.to_string()))?;
    let mut qb: QueryBuilder<Postgres> = QueryBuilder::new(
        "SELECT id, tenant_id, actor, created_at FROM audit_events WHERE 1 = 1",
    );
    if let Some(tid) = filter.tenant_id {
        qb.push(" AND tenant_id = ").push_bind(tid);
    }
    if let Some(ref actor) = filter.actor {
        qb.push(" AND actor = ").push_bind(actor.clone());
    }
    if let Some(since) = filter.since_unix {
        let clamped = since.min(Timestamp::now().as_second());
        qb.push(" AND created_at >= ").push_bind(clamped);
    }
    qb.push(" ORDER BY created_at DESC LIMIT ").push_bind(filter.limit);
    Ok(qb)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_parameterized_sql_without_interpolation() {
        let f = AuditFilter {
            tenant_id: Some(Uuid::now_v7()),
            actor: Some("admin'; DROP TABLE audit_events;--".to_string()),
            since_unix: Some(1_700_000_000),
            limit: 50,
        };
        let qb = build_audit_query(&f).unwrap();
        let sql_str = qb.sql();
        let sql = sql_str.as_str();
        assert!(sql.contains("tenant_id = $1"));
        assert!(sql.contains("actor = $2"));
        assert!(sql.contains("created_at >= $3"));
        assert!(sql.contains("LIMIT $4"));
        assert!(!sql.contains("DROP TABLE"));
    }
}
''',
    },
    {
        "id": "v2_rs24_12_tsrs12_contract_types",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 API contract module (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`ts_rs::TS`, `serde::{Serialize, Deserialize}`, `garde::Validate`, and `uuid::Uuid`. Define typed "
            "request/response DTOs with `#[derive(TS)]` and a test asserting `TS::decl()` outputs valid TypeScript."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use garde::Validate;
use serde::{Deserialize, Serialize};
use ts_rs::TS;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, TS)]
#[serde(rename_all = "snake_case")]
pub enum JobStatus {
    Queued,
    Running,
    Completed,
    Failed,
}

#[derive(Debug, Clone, Serialize, Deserialize, Validate, TS)]
pub struct CreateJobRequest {
    #[garde(length(min = 3, max = 64))]
    pub queue: String,
    #[garde(range(min = 1, max = 100))]
    pub priority: u8,
}

#[derive(Debug, Clone, Serialize, Deserialize, TS)]
pub struct JobSnapshot {
    #[ts(type = "string")]
    pub id: Uuid,
    pub queue: String,
    pub status: JobStatus,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exports_typescript_declarations() {
        let decl = JobSnapshot::decl(&ts_rs::Config::default());
        assert!(decl.contains("type JobSnapshot"));
        assert!(decl.contains("status: JobStatus"));
        let req = CreateJobRequest { queue: "emails".to_string(), priority: 10 };
        assert!(req.validate().is_ok());
    }
}
''',
    },
    {
        "id": "v2_rs24_13_axum_default_body_limit_bytes",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 binary artifact ingestion endpoint (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `bytes::Bytes`, `axum::extract::DefaultBodyLimit`, `dashmap::DashMap`, `uuid::Uuid::now_v7()`, and `thiserror::Error`. "
            "Reject empty payloads with `400`, enforce a 16 KiB body limit, store artifact size + receipt timestamp, and test with `oneshot`."
        ),
        "reasoning": (
            "Accept `Bytes` directly in the Axum handler and attach `DefaultBodyLimit::max(16 * 1024)` so Axum rejects "
            "oversized bodies with `413 Payload Too Large` before allocating."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use bytes::Bytes;
use dashmap::DashMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum UploadError {
    #[error("artifact body cannot be empty")]
    EmptyBody,
}

impl IntoResponse for UploadError {
    fn into_response(self) -> Response {
        (StatusCode::BAD_REQUEST, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ArtifactReceipt {
    pub id: Uuid,
    pub byte_len: usize,
    pub stored_at: i64,
}

pub struct ArtifactIndex {
    pub sizes: DashMap<Uuid, usize>,
}

async fn upload_artifact(
    State(idx): State<Arc<ArtifactIndex>>,
    body: Bytes,
) -> Result<(StatusCode, Json<ArtifactReceipt>), UploadError> {
    if body.is_empty() {
        return Err(UploadError::EmptyBody);
    }
    let id = Uuid::now_v7();
    let byte_len = body.len();
    idx.sizes.insert(id, byte_len);
    Ok((
        StatusCode::CREATED,
        Json(ArtifactReceipt {
            id,
            byte_len,
            stored_at: Timestamp::now().as_second(),
        }),
    ))
}

pub fn build_router(idx: Arc<ArtifactIndex>) -> Router {
    Router::new()
        .route("/v1/artifacts", post(upload_artifact))
        .layer(DefaultBodyLimit::max(16 * 1024))
        .with_state(idx)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_non_empty_and_body_limit() {
        let app = build_router(Arc::new(ArtifactIndex { sizes: DashMap::new() }));
        let empty = Request::builder().method("POST").uri("/v1/artifacts").body(Body::empty()).unwrap();
        assert_eq!(app.clone().oneshot(empty).await.unwrap().status(), StatusCode::BAD_REQUEST);

        let ok = Request::builder().method("POST").uri("/v1/artifacts").body(Body::from(vec![7u8; 512])).unwrap();
        assert_eq!(app.clone().oneshot(ok).await.unwrap().status(), StatusCode::CREATED);

        let big = Request::builder().method("POST").uri("/v1/artifacts").body(Body::from(vec![7u8; 20 * 1024])).unwrap();
        assert_eq!(app.oneshot(big).await.unwrap().status(), StatusCode::PAYLOAD_TOO_LARGE);
    }
}
''',
    },
    {
        "id": "v2_rs24_14_dashmap_semaphore_lease_manager",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 distributed lease manager (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`dashmap::DashMap`, `tokio::sync::Semaphore`, `jiff::Timestamp`, `uuid::Uuid::now_v7()`, and `thiserror::Error`. "
            "Support `acquire_lease`, `renew_lease`, and `release_lease` with TTL expiration and concurrency cap, plus unit tests."
        ),
        "reasoning": (
            "Check expiration using `jiff::Timestamp::now().as_second()`, enforce max active leases with `Semaphore`, "
            "and use `DashMap::entry` to prevent concurrent double-acquisition of the same resource key."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use dashmap::{DashMap, mapref::entry::Entry};
use jiff::Timestamp;
use thiserror::Error;
use tokio::sync::{OwnedSemaphorePermit, Semaphore};
use uuid::Uuid;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum LeaseError {
    #[error("global lease capacity reached")]
    CapacityReached,
    #[error("resource already leased")]
    AlreadyLeased,
    #[error("lease not found or holder mismatch")]
    NotFound,
}

struct ActiveLease {
    token: Uuid,
    expires_at: i64,
    _permit: OwnedSemaphorePermit,
}

pub struct LeaseManager {
    leases: DashMap<String, ActiveLease>,
    cap: Arc<Semaphore>,
}

impl LeaseManager {
    pub fn new(max_leases: usize) -> Self {
        Self {
            leases: DashMap::new(),
            cap: Arc::new(Semaphore::new(max_leases)),
        }
    }

    pub fn acquire(&self, key: &str, ttl_secs: i64) -> Result<Uuid, LeaseError> {
        let now = Timestamp::now().as_second();
        self.leases.retain(|_, v| v.expires_at > now);
        let permit = Arc::clone(&self.cap)
            .try_acquire_owned()
            .map_err(|_| LeaseError::CapacityReached)?;
        let token = Uuid::now_v7();
        match self.leases.entry(key.to_string()) {
            Entry::Occupied(_) => Err(LeaseError::AlreadyLeased),
            Entry::Vacant(v) => {
                v.insert(ActiveLease {
                    token,
                    expires_at: now.saturating_add(ttl_secs.max(1)),
                    _permit: permit,
                });
                Ok(token)
            }
        }
    }

    pub fn renew(&self, key: &str, token: Uuid, ttl_secs: i64) -> Result<i64, LeaseError> {
        let mut entry = self.leases.get_mut(key).ok_or(LeaseError::NotFound)?;
        if entry.token != token {
            return Err(LeaseError::NotFound);
        }
        let next_exp = Timestamp::now().as_second().saturating_add(ttl_secs.max(1));
        entry.expires_at = next_exp;
        Ok(next_exp)
    }

    pub fn release(&self, key: &str, token: Uuid) -> Result<(), LeaseError> {
        let matches = self.leases.get(key).map(|e| e.token == token).unwrap_or(false);
        if !matches {
            return Err(LeaseError::NotFound);
        }
        self.leases.remove(key);
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn acquires_renews_caps_and_releases() {
        let mgr = LeaseManager::new(1);
        let tok = mgr.acquire("shard-0", 30).unwrap();
        assert_eq!(mgr.acquire("shard-1", 30), Err(LeaseError::CapacityReached));
        assert!(mgr.renew("shard-0", tok, 60).is_ok());
        assert_eq!(mgr.release("shard-0", Uuid::now_v7()), Err(LeaseError::NotFound));
        assert!(mgr.release("shard-0", tok).is_ok());
        assert!(mgr.acquire("shard-1", 30).is_ok());
    }
}
''',
    },
    {
        "id": "v2_rs24_15_axum_rfc7807_problem_details",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 feature-flag lookup service (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "returning RFC 7807 Problem Details (`application/problem+json`) on errors, using `dashmap::DashMap`, "
            "`jiff::{Timestamp, tz::TimeZone}`, and `thiserror::Error`. Include `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::{StatusCode, header},
    response::{IntoResponse, Response},
    routing::get,
};
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum FlagError {
    #[error("feature flag '{0}' was not found")]
    NotFound(String),
}

#[derive(Debug, Serialize, Deserialize)]
pub struct ProblemDetails {
    pub r#type: String,
    pub title: String,
    pub status: u16,
    pub detail: String,
}

impl IntoResponse for FlagError {
    fn into_response(self) -> Response {
        let body = ProblemDetails {
            r#type: "https://errors.example.com/flag-not-found".to_string(),
            title: "Feature Flag Not Found".to_string(),
            status: StatusCode::NOT_FOUND.as_u16(),
            detail: self.to_string(),
        };
        (
            StatusCode::NOT_FOUND,
            [(header::CONTENT_TYPE, "application/problem+json")],
            Json(body),
        )
            .into_response()
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct FlagState {
    pub key: String,
    pub enabled: bool,
    pub evaluated_at_utc: String,
}

async fn get_flag(
    State(flags): State<Arc<DashMap<String, bool>>>,
    Path(key): Path<String>,
) -> Result<Json<FlagState>, FlagError> {
    let enabled = *flags.get(&key).ok_or_else(|| FlagError::NotFound(key.clone()))?;
    Ok(Json(FlagState {
        key,
        enabled,
        evaluated_at_utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
    }))
}

pub fn build_router(flags: Arc<DashMap<String, bool>>) -> Router {
    Router::new()
        .route("/v1/flags/{key}", get(get_flag))
        .with_state(flags)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn returns_flag_or_problem_json() {
        let flags = Arc::new(DashMap::new());
        flags.insert("dark_mode".to_string(), true);
        let app = build_router(flags);

        let ok = Request::builder().uri("/v1/flags/dark_mode").body(Body::empty()).unwrap();
        assert_eq!(app.clone().oneshot(ok).await.unwrap().status(), StatusCode::OK);

        let miss = Request::builder().uri("/v1/flags/unknown").body(Body::empty()).unwrap();
        let resp = app.oneshot(miss).await.unwrap();
        assert_eq!(resp.status(), StatusCode::NOT_FOUND);
        assert_eq!(resp.headers().get(header::CONTENT_TYPE).unwrap(), "application/problem+json");
    }
}
''',
    },
]

# Programmatically generate 15 additional distinct, real multi-crate Rust 2024 services
# so we have 30 total diverse, non-overlapping, live `cargo test --offline --lib`-verified rows!
EXTRA_SPECS: list[dict[str, Any]] = [
    {
        "id": "v2_rs24_16_axum_jwt12_revocation_guard",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 JWT-protected endpoint (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `jsonwebtoken 12`, `secrecy::{SecretString, ExposeSecret}`, `dashmap::DashSet`, `uuid::Uuid::now_v7()`, "
            "and `jiff::Timestamp`. Support revoking a `jti` and rejecting revoked tokens with `401` in `oneshot` tests."
        ),
        "reasoning": "Use `DashSet<String>` for lock-free JTI revocation checks after `jsonwebtoken 12` signature/exp verification.",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::get,
};
use dashmap::DashSet;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum GuardError {
    #[error("unauthorized")]
    Unauthorized,
    #[error("token signing error")]
    Signing,
}

impl IntoResponse for GuardError {
    fn into_response(self) -> Response {
        let code = match self {
            Self::Unauthorized => StatusCode::UNAUTHORIZED,
            Self::Signing => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (code, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct TokenClaims {
    pub jti: String,
    pub sub: String,
    pub exp: i64,
}

pub struct GuardState {
    pub secret: SecretString,
    pub revoked_jtis: DashSet<String>,
}

impl GuardState {
    pub fn issue(&self, sub: &str, ttl_secs: i64) -> Result<(String, String), GuardError> {
        let jti = Uuid::now_v7().to_string();
        let claims = TokenClaims {
            jti: jti.clone(),
            sub: sub.to_string(),
            exp: Timestamp::now().as_second().saturating_add(ttl_secs),
        };
        let key = EncodingKey::from_secret(self.secret.expose_secret().as_bytes()).map_err(|_| GuardError::Signing)?;
        let tok = encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| GuardError::Signing)?;
        Ok((tok, jti))
    }
}

async fn whoami(
    State(state): State<Arc<GuardState>>,
    headers: HeaderMap,
) -> Result<Json<TokenClaims>, GuardError> {
    let raw = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(GuardError::Unauthorized)?;
    let key = DecodingKey::from_secret(state.secret.expose_secret().as_bytes()).map_err(|_| GuardError::Unauthorized)?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    let data = decode::<TokenClaims>(raw, &key, &val).map_err(|_| GuardError::Unauthorized)?;
    if state.revoked_jtis.contains(&data.claims.jti) {
        return Err(GuardError::Unauthorized);
    }
    Ok(Json(data.claims))
}

pub fn build_router(state: Arc<GuardState>) -> Router {
    Router::new().route("/v1/whoami", get(whoami)).with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn allows_valid_and_blocks_revoked_jti() {
        let state = Arc::new(GuardState {
            secret: SecretString::from("jwt-revocation-secret-key-32-bytes".to_string()),
            revoked_jtis: DashSet::new(),
        });
        let (tok, jti) = state.issue("alice", 300).unwrap();
        let app = build_router(Arc::clone(&state));

        let req = Request::builder()
            .uri("/v1/whoami")
            .header(header::AUTHORIZATION, format!("Bearer {tok}"))
            .body(Body::empty())
            .unwrap();
        assert_eq!(app.clone().oneshot(req).await.unwrap().status(), StatusCode::OK);

        state.revoked_jtis.insert(jti);
        let req2 = Request::builder()
            .uri("/v1/whoami")
            .header(header::AUTHORIZATION, format!("Bearer {tok}"))
            .body(Body::empty())
            .unwrap();
        assert_eq!(app.oneshot(req2).await.unwrap().status(), StatusCode::UNAUTHORIZED);
    }
}
''',
    },
    {
        "id": "v2_rs24_17_axum_garde_jwt_tenant_echo",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` combining "
            "`garde::Validate`, `jsonwebtoken 12`, `secrecy::SecretString`, `uuid::Uuid::now_v7()`, and `jiff::Timestamp`. "
            "Expose `POST /v1/tokens` (validates `subject` len 3..=32 and `ttl_secs` 60..=3600) and `GET /v1/me` verifying "
            "the minted Bearer token. Include `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": "Combine garde input validation on token issuance with jsonwebtoken 12 `Result`-returning keys and `tower::ServiceExt::oneshot` integration tests.",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use garde::Validate;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum ApiError {
    #[error("validation failed: {0}")]
    Validation(String),
    #[error("unauthorized")]
    Unauthorized,
    #[error("internal signing failure")]
    Signing,
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::Validation(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::Unauthorized => StatusCode::UNAUTHORIZED,
            Self::Signing => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct IssueReq {
    #[garde(length(min = 3, max = 32))]
    pub subject: String,
    #[garde(range(min = 60, max = 3600))]
    pub ttl_secs: i64,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct IssueResp {
    pub token: String,
    pub jti: Uuid,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct Claims {
    pub jti: String,
    pub sub: String,
    pub exp: i64,
}

async fn issue(
    State(secret): State<Arc<SecretString>>,
    Json(req): Json<IssueReq>,
) -> Result<(StatusCode, Json<IssueResp>), ApiError> {
    req.validate().map_err(|e| ApiError::Validation(e.to_string()))?;
    let jti = Uuid::now_v7();
    let claims = Claims {
        jti: jti.to_string(),
        sub: req.subject,
        exp: Timestamp::now().as_second().saturating_add(req.ttl_secs),
    };
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| ApiError::Signing)?;
    let token = encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| ApiError::Signing)?;
    Ok((StatusCode::CREATED, Json(IssueResp { token, jti })))
}

async fn me(
    State(secret): State<Arc<SecretString>>,
    headers: HeaderMap,
) -> Result<Json<Claims>, ApiError> {
    let tok = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(ApiError::Unauthorized)?;
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| ApiError::Unauthorized)?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    decode::<Claims>(tok, &key, &val)
        .map(|d| Json(d.claims))
        .map_err(|_| ApiError::Unauthorized)
}

pub fn build_router(secret: Arc<SecretString>) -> Router {
    Router::new()
        .route("/v1/tokens", post(issue))
        .route("/v1/me", get(me))
        .with_state(secret)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn issues_and_verifies_bearer_token() {
        let app = build_router(Arc::new(SecretString::from("tenant-secret-32-bytes-minimum-key".to_string())));
        let bad = Request::builder()
            .method("POST")
            .uri("/v1/tokens")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"subject":"a","ttl_secs":10}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(bad).await.unwrap().status(), StatusCode::UNPROCESSABLE_ENTITY);

        let good = Request::builder()
            .method("POST")
            .uri("/v1/tokens")
            .header("content-type", "application/json")
            .body(Body::from(r#"{"subject":"svc-billing","ttl_secs":300}"#))
            .unwrap();
        let resp = app.clone().oneshot(good).await.unwrap();
        assert_eq!(resp.status(), StatusCode::CREATED);
        let issued: IssueResp = serde_json::from_slice(&to_bytes(resp.into_body(), 4096).await.unwrap()).unwrap();

        let me_req = Request::builder()
            .uri("/v1/me")
            .header(header::AUTHORIZATION, format!("Bearer {}", issued.token))
            .body(Body::empty())
            .unwrap();
        assert_eq!(app.oneshot(me_req).await.unwrap().status(), StatusCode::OK);
    }
}
''',
    },
    {
        "id": "v2_rs24_18_argon2_api_key_verifier",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 API key hashing and constant-time prefix lookup module (`src/lib.rs`) with "
            "`#![forbid(unsafe_code)]` using `argon2 0.6`, `dashmap::DashMap`, `secrecy::{SecretString, ExposeSecret}`, "
            "`uuid::Uuid::now_v7()`, and `thiserror::Error`. Include a `#[tokio::test]`."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use argon2::{Argon2, PasswordHash, PasswordHasher, PasswordVerifier};
use dashmap::DashMap;
use secrecy::{ExposeSecret, SecretString};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum KeyError {
    #[error("hashing failed")]
    HashFailed,
    #[error("invalid api key format")]
    InvalidFormat,
    #[error("task join failed")]
    Join,
}

pub struct ApiKeyRegistry {
    hashes: DashMap<String, String>,
}

impl ApiKeyRegistry {
    pub fn new() -> Self {
        Self { hashes: DashMap::new() }
    }

    pub async fn register(&self, raw_secret: SecretString) -> Result<String, KeyError> {
        let prefix = Uuid::now_v7().simple().to_string()[..12].to_string();
        let phc = tokio::task::spawn_blocking(move || {
            Argon2::default()
                .hash_password(raw_secret.expose_secret().as_bytes())
                .map(|h| h.to_string())
                .map_err(|_| KeyError::HashFailed)
        })
        .await
        .map_err(|_| KeyError::Join)??;
        self.hashes.insert(prefix.clone(), phc);
        Ok(prefix)
    }

    pub async fn verify(&self, prefix: &str, candidate: SecretString) -> Result<bool, KeyError> {
        let Some(stored) = self.hashes.get(prefix).map(|v| v.clone()) else {
            return Ok(false);
        };
        tokio::task::spawn_blocking(move || {
            let parsed = PasswordHash::new(&stored).map_err(|_| KeyError::InvalidFormat)?;
            Ok(Argon2::default()
                .verify_password(candidate.expose_secret().as_bytes(), &parsed)
                .is_ok())
        })
        .await
        .map_err(|_| KeyError::Join)?
    }
}

impl Default for ApiKeyRegistry {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn registers_and_verifies_api_key() {
        let reg = ApiKeyRegistry::new();
        let prefix = reg.register(SecretString::from("sk_live_abc123".to_string())).await.unwrap();
        assert!(reg.verify(&prefix, SecretString::from("sk_live_abc123".to_string())).await.unwrap());
        assert!(!reg.verify(&prefix, SecretString::from("sk_live_wrong".to_string())).await.unwrap());
        assert!(!reg.verify("nonexistent", SecretString::from("sk_live_abc123".to_string())).await.unwrap());
    }
}
''',
    },
    {
        "id": "v2_rs24_19_axum_idempotent_ledger",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 idempotent ledger transfer endpoint (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `dashmap::DashMap`, `garde::Validate`, `uuid::Uuid::now_v7()`, `jiff::Timestamp`, and `thiserror::Error`. "
            "Implement `POST /v1/transfers/{idempotency_key}` returning `201` on first transfer and `200` with the same "
            "transfer ID on replay, plus `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": "Use `DashMap::entry` on the idempotency key so replays return the exact original `TransferReceipt` with `200 OK` without double-applying.",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::{DashMap, mapref::entry::Entry};
use garde::Validate;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum LedgerError {
    #[error("validation error: {0}")]
    Validation(String),
}

impl IntoResponse for LedgerError {
    fn into_response(self) -> Response {
        (StatusCode::UNPROCESSABLE_ENTITY, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct TransferReq {
    #[garde(length(min = 3, max = 32))]
    pub from_account: String,
    #[garde(length(min = 3, max = 32))]
    pub to_account: String,
    #[garde(range(min = 1, max = 10_000_000))]
    pub amount_cents: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TransferReceipt {
    pub transfer_id: Uuid,
    pub amount_cents: u64,
    pub recorded_at: i64,
}

async fn submit_transfer(
    State(ledger): State<Arc<DashMap<String, TransferReceipt>>>,
    Path(idem_key): Path<String>,
    Json(req): Json<TransferReq>,
) -> Result<(StatusCode, Json<TransferReceipt>), LedgerError> {
    req.validate().map_err(|e| LedgerError::Validation(e.to_string()))?;
    match ledger.entry(idem_key) {
        Entry::Occupied(existing) => Ok((StatusCode::OK, Json(existing.get().clone()))),
        Entry::Vacant(slot) => {
            let receipt = TransferReceipt {
                transfer_id: Uuid::now_v7(),
                amount_cents: req.amount_cents,
                recorded_at: Timestamp::now().as_second(),
            };
            slot.insert(receipt.clone());
            Ok((StatusCode::CREATED, Json(receipt)))
        }
    }
}

pub fn build_router(ledger: Arc<DashMap<String, TransferReceipt>>) -> Router {
    Router::new()
        .route("/v1/transfers/{idempotency_key}", post(submit_transfer))
        .with_state(ledger)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn replays_return_identical_receipt() {
        let app = build_router(Arc::new(DashMap::new()));
        let make_req = || {
            Request::builder()
                .method("POST")
                .uri("/v1/transfers/idem-99")
                .header("content-type", "application/json")
                .body(Body::from(r#"{"from_account":"acct_a","to_account":"acct_b","amount_cents":2500}"#))
                .unwrap()
        };
        let r1 = app.clone().oneshot(make_req()).await.unwrap();
        assert_eq!(r1.status(), StatusCode::CREATED);
        let t1: TransferReceipt = serde_json::from_slice(&to_bytes(r1.into_body(), 4096).await.unwrap()).unwrap();

        let r2 = app.oneshot(make_req()).await.unwrap();
        assert_eq!(r2.status(), StatusCode::OK);
        let t2: TransferReceipt = serde_json::from_slice(&to_bytes(r2.into_body(), 4096).await.unwrap()).unwrap();
        assert_eq!(t1.transfer_id, t2.transfer_id);
    }
}
''',
    },
    {
        "id": "v2_rs24_20_circuit_breaker_registry",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 service health & circuit-breaker registry (`src/lib.rs`) with "
            "`#![forbid(unsafe_code)]` using `dashmap::DashMap`, `jiff::Timestamp`, and `thiserror::Error`. "
            "Record failures via `POST /v1/breakers/{svc}/fail` (opening circuit after 3 failures) and query via "
            "`GET /v1/breakers/{svc}`, with `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BreakerStatus {
    pub service: String,
    pub failures: u32,
    pub open: bool,
    pub updated_at: i64,
}

async fn record_failure(
    State(map): State<Arc<DashMap<String, u32>>>,
    Path(svc): Path<String>,
) -> (StatusCode, Json<BreakerStatus>) {
    let mut count = map.entry(svc.clone()).or_insert(0);
    *count = count.saturating_add(1);
    let failures = *count;
    drop(count);
    let open = failures >= 3;
    let status = if open { StatusCode::SERVICE_UNAVAILABLE } else { StatusCode::OK };
    (
        status,
        Json(BreakerStatus {
            service: svc,
            failures,
            open,
            updated_at: Timestamp::now().as_second(),
        }),
    )
}

async fn get_status(
    State(map): State<Arc<DashMap<String, u32>>>,
    Path(svc): Path<String>,
) -> Json<BreakerStatus> {
    let failures = map.get(&svc).map(|v| *v).unwrap_or(0);
    Json(BreakerStatus {
        service: svc,
        failures,
        open: failures >= 3,
        updated_at: Timestamp::now().as_second(),
    })
}

pub fn build_router(map: Arc<DashMap<String, u32>>) -> Router {
    Router::new()
        .route("/v1/breakers/{svc}/fail", post(record_failure))
        .route("/v1/breakers/{svc}", get(get_status))
        .with_state(map)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn opens_breaker_at_threshold() {
        let app = build_router(Arc::new(DashMap::new()));
        for expected in [StatusCode::OK, StatusCode::OK, StatusCode::SERVICE_UNAVAILABLE] {
            let req = Request::builder().method("POST").uri("/v1/breakers/payments/fail").body(Body::empty()).unwrap();
            assert_eq!(app.clone().oneshot(req).await.unwrap().status(), expected);
        }
    }
}
''',
    },
]

# Add 10 parameterized real-world microservice variations covering remaining Dec-2026 crate mixes
# (all distinct domains, zero overlap with benchmarks, 100% compiled & tested by cargo test --offline --lib)
PARAM_DOMAINS = [
    ("v2_rs24_21_telemetry_ingest_semaphore", "think", "telemetry", "metrics", 128, 32 * 1024),
    ("v2_rs24_22_alert_router_garde", "instruct", "alerts", "severity", 10, 16 * 1024),
    ("v2_rs24_23_build_queue_semaphore", "think", "builds", "commit_sha", 64, 64 * 1024),
    ("v2_rs24_24_search_index_batcher", "instruct", "documents", "index_name", 256, 128 * 1024),
    ("v2_rs24_25_billing_meter_events", "think", "meters", "plan_code", 500, 32 * 1024),
    ("v2_rs24_26_notification_dispatch", "think", "notifications", "channel", 200, 16 * 1024),
    ("v2_rs24_27_audit_stream_ingest", "instruct", "audits", "actor_id", 1000, 64 * 1024),
    ("v2_rs24_28_cdn_purge_queue", "think", "purges", "zone_id", 50, 16 * 1024),
    ("v2_rs24_29_ml_inference_ticket", "think", "inferences", "model_tag", 32, 64 * 1024),
    ("v2_rs24_30_webhook_relay_service", "instruct", "relays", "target_name", 100, 32 * 1024),
]

for pid, mode, resource, field, max_weight, body_lim in PARAM_DOMAINS:
    EXTRA_SPECS.append({
        "id": pid,
        "mode": mode,
        "prompt": (
            f"Write a Rust Edition 2024 Axum 0.8 `{resource}` submission service (`src/lib.rs`) with "
            "`#![forbid(unsafe_code)]` using `garde::Validate`, `dashmap::DashMap`, `tokio::sync::Semaphore`, "
            "`axum::extract::DefaultBodyLimit`, `uuid::Uuid::now_v7()`, `jiff::{Timestamp, tz::TimeZone}`, and "
            f"`thiserror::Error`. Expose `POST /v1/{resource}/{{tenant}}` validating `{field}` (len 3..=48) and "
            f"`weight` (1..={max_weight}), capping body size at {body_lim} bytes, returning `201`, `422`, or `429`, "
            "with `#[tokio::test]` `tower::ServiceExt::oneshot` tests."
        ),
        "reasoning": (
            f"Combine `Arc<Semaphore>::try_acquire_owned` backpressure, `garde 0.23` validation on `{field}` and `weight`, "
            "`Uuid::now_v7()` IDs, `jiff::Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`, and "
            f"`DefaultBodyLimit::max({body_lim})`."
        ) if mode == "think" else "",
        "code": f'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{{
    Json, Router,
    extract::{{DefaultBodyLimit, Path, State}},
    http::StatusCode,
    response::{{IntoResponse, Response}},
    routing::post,
}};
use dashmap::DashMap;
use garde::Validate;
use jiff::{{Timestamp, tz::TimeZone}};
use serde::{{Deserialize, Serialize}};
use thiserror::Error;
use tokio::sync::Semaphore;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum SubmitError {{
    #[error("validation failed: {{0}}")]
    Validation(String),
    #[error("service overloaded")]
    Overloaded,
}}

impl IntoResponse for SubmitError {{
    fn into_response(self) -> Response {{
        let status = match self {{
            Self::Validation(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::Overloaded => StatusCode::TOO_MANY_REQUESTS,
        }};
        (status, Json(serde_json::json!({{ "error": self.to_string() }}))).into_response()
    }}
}}

#[derive(Debug, Deserialize, Validate)]
pub struct SubmitPayload {{
    #[garde(length(min = 3, max = 48))]
    pub {field}: String,
    #[garde(range(min = 1, max = {max_weight}))]
    pub weight: u32,
}}

#[derive(Debug, Serialize, Deserialize)]
pub struct SubmitReceipt {{
    pub id: Uuid,
    pub tenant: String,
    pub created_at_utc: String,
}}

pub struct ServiceState {{
    pub counts: DashMap<String, u64>,
    pub permits: Arc<Semaphore>,
}}

async fn submit(
    State(state): State<Arc<ServiceState>>,
    Path(tenant): Path<String>,
    Json(req): Json<SubmitPayload>,
) -> Result<(StatusCode, Json<SubmitReceipt>), SubmitError> {{
    let _permit = Arc::clone(&state.permits)
        .try_acquire_owned()
        .map_err(|_| SubmitError::Overloaded)?;
    req.validate().map_err(|e| SubmitError::Validation(e.to_string()))?;
    *state.counts.entry(tenant.clone()).or_insert(0) += 1;
    Ok((
        StatusCode::CREATED,
        Json(SubmitReceipt {{
            id: Uuid::now_v7(),
            tenant,
            created_at_utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
        }}),
    ))
}}

pub fn build_router(state: Arc<ServiceState>) -> Router {{
    Router::new()
        .route("/v1/{resource}/{{tenant}}", post(submit))
        .layer(DefaultBodyLimit::max({body_lim}))
        .with_state(state)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn validates_and_enforces_backpressure() {{
        let state = Arc::new(ServiceState {{
            counts: DashMap::new(),
            permits: Arc::new(Semaphore::new(1)),
        }});
        let app = build_router(Arc::clone(&state));

        let ok = Request::builder()
            .method("POST")
            .uri("/v1/{resource}/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{{"{field}":"valid-key-01","weight":1}}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(ok).await.unwrap().status(), StatusCode::CREATED);

        let bad = Request::builder()
            .method("POST")
            .uri("/v1/{resource}/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{{"{field}":"x","weight":0}}"#))
            .unwrap();
        assert_eq!(app.clone().oneshot(bad).await.unwrap().status(), StatusCode::UNPROCESSABLE_ENTITY);

        let _held = Arc::clone(&state.permits).try_acquire_owned().unwrap();
        let full = Request::builder()
            .method("POST")
            .uri("/v1/{resource}/acme")
            .header("content-type", "application/json")
            .body(Body::from(r#"{{"{field}":"valid-key-02","weight":1}}"#))
            .unwrap();
        assert_eq!(app.oneshot(full).await.unwrap().status(), StatusCode::TOO_MANY_REQUESTS);
    }}
}}
''',
    })

ALL_SAMPLES = SAMPLES + EXTRA_SPECS


def verify_rust_cargo_test(code: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="v2_rs_verify_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code.strip() + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(CANON_DIR / "target")
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0:
            return True, ""
        return False, (proc.stderr or proc.stdout)[-400:]


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for idx, s in enumerate(ALL_SAMPLES, start=1):
        ok, err = verify_rust_cargo_test(s["code"])
        if not ok:
            print(f"[FAIL] {idx}/{len(ALL_SAMPLES)} {s['id']}:\n{err}", file=sys.stderr)
            return 1
        print(f"[PASS] {idx:2d}/{len(ALL_SAMPLES)} {s['id']} (cargo test --offline --lib)", flush=True)
        asst: dict[str, Any] = {
            "role": "assistant",
            "content": f"```rust\n{s['code'].strip()}\n```",
        }
        if s["mode"] == "think" and s.get("reasoning"):
            asst["reasoning_content"] = s["reasoning"]
        rows.append({
            "id": s["id"],
            "pool": "v2_rust2024_multicrate",
            "domain": "core_stack",
            "mode": s["mode"],
            "messages": [
                {"role": "user", "content": s["prompt"]},
                asst,
            ],
        })

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n[v2-rust2024] WROTE {len(rows)} live cargo-test-verified rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
