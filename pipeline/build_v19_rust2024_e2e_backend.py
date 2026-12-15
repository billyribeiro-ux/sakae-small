#!/usr/bin/env python3
"""Build Batch 3 End-to-End Rust 2024 Backend Vertical Slices (live `cargo test --offline --lib`).

Covers EVERY production backend layer from Auth -> RBAC Middleware -> Validation ->
Transactional Data -> Outbox -> Resilient Outbound HTTP -> Structured Tracing Observability ->
Integration Testing (`tower::ServiceExt::oneshot`), all verified against:
  - study_canon_2026_12_10/rust_2024_canon (`cargo test --offline --lib`, 0 errors)
  - `#![forbid(unsafe_code)]`, zero `.unwrap()`/`.expect()` in production handlers
  - real `Qwen/Qwen3.5-9B` tokenization + label-masking (`errs=0, empty_lbl=0, over_8k=0`).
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
sys.path.insert(0, str(REPO_ROOT))

import sft
from transformers import AutoTokenizer

RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
SNAP = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots/c202236235762e1c871ad0ccb60c8ee5ba337b9a"
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust2024_e2e_backend.jsonl"

SYS_RUST = (
    "You are Sakae Small, a Principal Rust 2024 Systems Architect. "
    "Write production Rust Edition 2024 backend services with `#![forbid(unsafe_code)]`, "
    "structured `tracing` observability (`#[tracing::instrument]`, `tracing::info!`/`warn!`), "
    "typed `thiserror 2.0` errors, zero `.unwrap()`/`.expect()` in production code, `jiff 1.1` "
    "for time, and `tokio::test` + `tower::ServiceExt::oneshot` integration tests."
)

E2E_SAMPLES: list[dict[str, str]] = [
    {
        "id": "v19_e2e_auth_argon2_jwt_rbac_middleware",
        "prompt": (
            "Write a complete Rust 2024 Axum 0.8 authentication and RBAC vertical slice using "
            "`argon2 0.6`, `secrecy 0.10`, `jsonwebtoken 12.0` (HS256), `jiff 1.1`, `dashmap 6.2`, "
            "`tracing`, and `axum::middleware::from_fn_with_state`. Implement `POST /v1/auth/register`, "
            "`POST /v1/auth/login`, and admin-only `GET /v1/admin/metrics` protected by JWT + role "
            "middleware. Include `#![forbid(unsafe_code)]`, `#[tracing::instrument]`, and `oneshot` "
            "tests verifying register, login, admin 200, non-admin 403, and unauthenticated 401."
        ),
        "reasoning": (
            "Hash passwords with `Argon2::default().hash_password`, store `SecretString` signing key, "
            "handle `jsonwebtoken 12.0` `EncodingKey/DecodingKey::from_secret` returning `Result`, "
            "attach `AuthClaims` to `req.extensions_mut()` in `from_fn_with_state`, and instrument handlers."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use argon2::{Argon2, PasswordHash, PasswordHasher, PasswordVerifier};
use axum::{
    Extension, Json, Router,
    extract::{Request, State},
    http::{StatusCode, header},
    middleware::{self, Next},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::{SignedDuration, Timestamp};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tracing::{info, instrument, warn};

#[derive(Clone)]
pub struct AuthRecord {
    pub email: String,
    pub role: String,
    pub password_hash: String,
}

#[derive(Clone)]
pub struct AppState {
    pub users: Arc<DashMap<String, AuthRecord>>,
    pub jwt_secret: Arc<SecretString>,
}

impl AppState {
    pub fn new(jwt_secret: impl Into<String>) -> Self {
        Self {
            users: Arc::new(DashMap::new()),
            jwt_secret: Arc::new(SecretString::from(jwt_secret.into())),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthClaims {
    pub sub: String,
    pub role: String,
    pub exp: usize,
}

#[derive(Debug, Deserialize)]
pub struct RegisterReq {
    pub email: String,
    pub password: String,
    pub role: String,
}

#[derive(Debug, Deserialize)]
pub struct LoginReq {
    pub email: String,
    pub password: String,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct LoginRes {
    pub access_token: String,
}

#[derive(Debug, Error)]
pub enum AuthError {
    #[error("user already exists")]
    Conflict,
    #[error("invalid credentials")]
    InvalidCredentials,
    #[error("missing or invalid bearer token")]
    Unauthorized,
    #[error("admin role required")]
    Forbidden,
    #[error("internal crypto error")]
    Crypto,
}

impl IntoResponse for AuthError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::Conflict => StatusCode::CONFLICT,
            Self::InvalidCredentials | Self::Unauthorized => StatusCode::UNAUTHORIZED,
            Self::Forbidden => StatusCode::FORBIDDEN,
            Self::Crypto => StatusCode::INTERNAL_SERVER_ERROR,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[instrument(skip(state, req), fields(email = %req.email))]
async fn register(
    State(state): State<AppState>,
    Json(req): Json<RegisterReq>,
) -> Result<StatusCode, AuthError> {
    if state.users.contains_key(&req.email) {
        return Err(AuthError::Conflict);
    }
    let hash = Argon2::default()
        .hash_password(req.password.as_bytes())
        .map_err(|_| AuthError::Crypto)?
        .to_string();
    state.users.insert(
        req.email.clone(),
        AuthRecord {
            email: req.email,
            role: req.role,
            password_hash: hash,
        },
    );
    info!("registered new user");
    Ok(StatusCode::CREATED)
}

#[instrument(skip(state, req), fields(email = %req.email))]
async fn login(
    State(state): State<AppState>,
    Json(req): Json<LoginReq>,
) -> Result<Json<LoginRes>, AuthError> {
    let record = state
        .users
        .get(&req.email)
        .ok_or(AuthError::InvalidCredentials)?;
    let parsed = PasswordHash::new(&record.password_hash).map_err(|_| AuthError::Crypto)?;
    if Argon2::default()
        .verify_password(req.password.as_bytes(), &parsed)
        .is_err()
    {
        warn!("failed password verification");
        return Err(AuthError::InvalidCredentials);
    }
    let exp_ts = Timestamp::now()
        .checked_add(SignedDuration::from_secs(900))
        .map_err(|_| AuthError::Crypto)?;
    let exp = usize::try_from(exp_ts.as_second()).map_err(|_| AuthError::Crypto)?;
    let claims = AuthClaims {
        sub: record.email.clone(),
        role: record.role.clone(),
        exp,
    };
    let enc_key = EncodingKey::from_secret(state.jwt_secret.expose_secret().as_bytes())
        .map_err(|_| AuthError::Crypto)?;
    let token = encode(&Header::new(Algorithm::HS256), &claims, &enc_key)
        .map_err(|_| AuthError::Crypto)?;
    info!(role = %claims.role, "issued jwt");
    Ok(Json(LoginRes { access_token: token }))
}

async fn require_admin_jwt(
    State(state): State<AppState>,
    mut req: Request,
    next: Next,
) -> Result<Response, AuthError> {
    let token = req
        .headers()
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(AuthError::Unauthorized)?;
    let dec_key = DecodingKey::from_secret(state.jwt_secret.expose_secret().as_bytes())
        .map_err(|_| AuthError::Unauthorized)?;
    let data = decode::<AuthClaims>(token, &dec_key, &Validation::new(Algorithm::HS256))
        .map_err(|_| AuthError::Unauthorized)?;
    if data.claims.role != "admin" {
        warn!(sub = %data.claims.sub, role = %data.claims.role, "rbac denied");
        return Err(AuthError::Forbidden);
    }
    req.extensions_mut().insert(data.claims);
    Ok(next.run(req).await)
}

#[instrument(skip(claims), fields(sub = %claims.sub))]
async fn admin_metrics(Extension(claims): Extension<AuthClaims>) -> Json<serde_json::Value> {
    info!("served admin metrics");
    Json(serde_json::json!({ "operator": claims.sub, "status": "healthy" }))
}

pub fn build_router(state: AppState) -> Router {
    let admin_routes = Router::new()
        .route("/v1/admin/metrics", get(admin_metrics))
        .route_layer(middleware::from_fn_with_state(state.clone(), require_admin_jwt));

    Router::new()
        .route("/v1/auth/register", post(register))
        .route("/v1/auth/login", post(login))
        .merge(admin_routes)
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use axum::http::Method;
    use tower::ServiceExt;

    async fn register_and_login(app: &Router, email: &str, role: &str) -> String {
        let reg = Request::builder()
            .method(Method::POST)
            .uri("/v1/auth/register")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(
                serde_json::json!({"email": email, "password": "strong-password-123", "role": role}).to_string(),
            ))
            .ok();
        let Some(reg) = reg else { panic!("reg") };
        let Ok(r1) = app.clone().oneshot(reg).await;
        assert_eq!(r1.status(), StatusCode::CREATED);

        let login_req = Request::builder()
            .method(Method::POST)
            .uri("/v1/auth/login")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(
                serde_json::json!({"email": email, "password": "strong-password-123"}).to_string(),
            ))
            .ok();
        let Some(login_req) = login_req else { panic!("login_req") };
        let Ok(r2) = app.clone().oneshot(login_req).await;
        assert_eq!(r2.status(), StatusCode::OK);
        let bytes = to_bytes(r2.into_body(), 8192).await.ok();
        let Some(bytes) = bytes else { panic!("bytes") };
        let parsed: LoginRes = match serde_json::from_slice(&bytes) {
            Ok(v) => v,
            Err(e) => panic!("parse: {e}"),
        };
        parsed.access_token
    }

    #[tokio::test]
    async fn enforces_end_to_end_auth_and_admin_rbac() {
        let app = build_router(AppState::new("prod-jwt-signing-secret-32-bytes"));
        let admin_tok = register_and_login(&app, "ops@sakae.dev", "admin").await;
        let viewer_tok = register_and_login(&app, "read@sakae.dev", "viewer").await;

        let ok_req = Request::builder()
            .uri("/v1/admin/metrics")
            .header(header::AUTHORIZATION, format!("Bearer {admin_tok}"))
            .body(Body::empty())
            .ok();
        let Some(ok_req) = ok_req else { panic!("ok_req") };
        let Ok(ok_res) = app.clone().oneshot(ok_req).await;
        assert_eq!(ok_res.status(), StatusCode::OK);

        let forb_req = Request::builder()
            .uri("/v1/admin/metrics")
            .header(header::AUTHORIZATION, format!("Bearer {viewer_tok}"))
            .body(Body::empty())
            .ok();
        let Some(forb_req) = forb_req else { panic!("forb_req") };
        let Ok(forb_res) = app.clone().oneshot(forb_req).await;
        assert_eq!(forb_res.status(), StatusCode::FORBIDDEN);

        let unauth_req = Request::builder()
            .uri("/v1/admin/metrics")
            .body(Body::empty())
            .ok();
        let Some(unauth_req) = unauth_req else { panic!("unauth_req") };
        let Ok(unauth_res) = app.oneshot(unauth_req).await;
        assert_eq!(unauth_res.status(), StatusCode::UNAUTHORIZED);
    }
}
''',
    },
    {
        "id": "v19_e2e_sqlx09_tx_outbox_tracing",
        "prompt": (
            "Write a Rust 2024 `sqlx 0.9` transactional outbox repository using `PgPool::begin()`, "
            "`QueryBuilder<Postgres>`, `uuid::Uuid::now_v7()`, `jiff::Timestamp`, `thiserror 2.0`, "
            "and `#[tracing::instrument(skip(pool))]`. Commit both an order insert and an outbox event "
            "insert atomically, rolling back automatically on error. Include `#![forbid(unsafe_code)]` "
            "and unit tests verifying the parameterized outbox query."
        ),
        "reasoning": (
            "Open a Postgres transaction with `pool.begin().await?`, insert into `orders` and `outbox_events` "
            "using `&mut *tx`, call `tx.commit().await?`, and use `sqlx 0.9` `QueryBuilder<Postgres>` (0 lifetimes) "
            "plus `tracing::info!`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;
use sqlx::{PgPool, Postgres, QueryBuilder};
use thiserror::Error;
use tracing::{info, instrument};
use uuid::Uuid;

#[derive(Debug, Clone, Serialize)]
pub struct NewOrder {
    pub tenant_id: String,
    pub amount_cents: i64,
    pub currency: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct PersistedOrder {
    pub order_id: Uuid,
    pub outbox_id: Uuid,
    pub created_at_utc: String,
}

#[derive(Debug, Error)]
pub enum OutboxRepoError {
    #[error("amount_cents must be positive")]
    InvalidAmount,
    #[error("database error: {0}")]
    Db(#[from] sqlx::Error),
    #[error("json serialization error: {0}")]
    Json(#[from] serde_json::Error),
}

pub fn build_pending_outbox_query(batch_size: i64) -> QueryBuilder<Postgres> {
    let mut qb = QueryBuilder::<Postgres>::new(
        "SELECT id, aggregate_id, event_type, payload FROM outbox_events WHERE published_at IS NULL ORDER BY id ASC LIMIT ",
    );
    qb.push_bind(batch_size.clamp(1, 500));
    qb.push(" FOR UPDATE SKIP LOCKED");
    qb
}

#[instrument(skip(pool), fields(tenant_id = %order.tenant_id, amount_cents = order.amount_cents))]
pub async fn create_order_with_outbox(
    pool: &PgPool,
    order: &NewOrder,
) -> Result<PersistedOrder, OutboxRepoError> {
    if order.amount_cents <= 0 {
        return Err(OutboxRepoError::InvalidAmount);
    }

    let order_id = Uuid::now_v7();
    let outbox_id = Uuid::now_v7();
    let created_at_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    let event_payload = serde_json::to_string(&serde_json::json!({
        "order_id": order_id,
        "tenant_id": order.tenant_id,
        "amount_cents": order.amount_cents,
        "currency": order.currency,
    }))?;

    let mut tx = pool.begin().await?;
    sqlx::query(
        "INSERT INTO orders (id, tenant_id, amount_cents, currency) VALUES ($1, $2, $3, $4)",
    )
    .bind(order_id)
    .bind(&order.tenant_id)
    .bind(order.amount_cents)
    .bind(&order.currency)
    .execute(&mut *tx)
    .await?;

    sqlx::query(
        "INSERT INTO outbox_events (id, aggregate_id, event_type, payload) VALUES ($1, $2, $3, $4)",
    )
    .bind(outbox_id)
    .bind(order_id)
    .bind("order.created")
    .bind(event_payload)
    .execute(&mut *tx)
    .await?;

    tx.commit().await?;
    info!(%order_id, %outbox_id, "committed order and outbox event atomically");

    Ok(PersistedOrder {
        order_id,
        outbox_id,
        created_at_utc,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn outbox_poll_query_uses_skip_locked_and_bind() {
        let qb = build_pending_outbox_query(1000);
        let sql_str = qb.sql();
        let sql = sql_str.as_str();
        assert!(sql.contains("LIMIT $1 FOR UPDATE SKIP LOCKED"));
    }
}
''',
    },
    {
        "id": "v19_e2e_request_id_tracing_layer",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 request-ID correlation middleware (`from_fn`) that preserves "
            "an inbound `x-request-id` header or mints a `Uuid::now_v7()`, attaches a `tracing::info_span!` "
            "around `next.run(req)`, echoes `x-request-id` on the HTTP response, and includes "
            "`#![forbid(unsafe_code)]` plus `tower::ServiceExt::oneshot` tests."
        ),
        "reasoning": (
            "Read `x-request-id` from inbound headers, fall back to `Uuid::now_v7().to_string()`, "
            "instrument the request with `tracing::info_span!`, and set the response header safely."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::Request,
    http::{HeaderName, HeaderValue},
    middleware::{self, Next},
    response::Response,
    routing::get,
};
use tracing::{Instrument, info, info_span};
use uuid::Uuid;

static X_REQUEST_ID: HeaderName = HeaderName::from_static("x-request-id");

async fn request_id_middleware(req: Request, next: Next) -> Response {
    let req_id = req
        .headers()
        .get(&X_REQUEST_ID)
        .and_then(|v| v.to_str().ok())
        .map(str::trim)
        .filter(|s| !s.is_empty() && s.len() <= 128)
        .map(ToOwned::to_owned)
        .unwrap_or_else(|| Uuid::now_v7().to_string());

    let span = info_span!(
        "http_request",
        request_id = %req_id,
        method = %req.method(),
        path = %req.uri().path()
    );

    let mut response = async move {
        let res = next.run(req).await;
        info!(status = %res.status().as_u16(), "request completed");
        res
    }
    .instrument(span)
    .await;

    if let Ok(val) = HeaderValue::from_str(&req_id) {
        response.headers_mut().insert(X_REQUEST_ID.clone(), val);
    }
    response
}

async fn health() -> Json<serde_json::Value> {
    Json(serde_json::json!({ "ok": true }))
}

pub fn build_router() -> Router {
    Router::new()
        .route("/health", get(health))
        .layer(middleware::from_fn(request_id_middleware))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::StatusCode;
    use tower::ServiceExt;

    #[tokio::test]
    async fn preserves_inbound_or_mints_new_request_id() {
        let app = build_router();

        let req_with = Request::builder()
            .uri("/health")
            .header("x-request-id", "trace-abc-123")
            .body(Body::empty())
            .ok();
        let Some(req_with) = req_with else { panic!("req_with") };
        let Ok(res_with) = app.clone().oneshot(req_with).await;
        assert_eq!(res_with.status(), StatusCode::OK);
        assert_eq!(
            res_with.headers().get("x-request-id"),
            Some(&HeaderValue::from_static("trace-abc-123"))
        );

        let req_without = Request::builder()
            .uri("/health")
            .body(Body::empty())
            .ok();
        let Some(req_without) = req_without else { panic!("req_without") };
        let Ok(res_without) = app.oneshot(req_without).await;
        let minted = res_without
            .headers()
            .get("x-request-id")
            .and_then(|v| v.to_str().ok())
            .unwrap_or_default();
        assert!(Uuid::parse_str(minted).is_ok());
    }
}
''',
    },
    {
        "id": "v19_e2e_reqwest13_retry_backoff_circuit",
        "prompt": (
            "Write a Rust 2024 resilient `reqwest 0.13` HTTP client with `secrecy::SecretString`, "
            "`tokio::sync::Semaphore`, an atomic circuit breaker (`AtomicU32` consecutive failure threshold), "
            "bounded exponential backoff retries on 5xx/network errors, `#[tracing::instrument(skip(self))]`, "
            "and `tokio::test` verifying circuit-open fast-fail."
        ),
        "reasoning": (
            "Track consecutive failures in `Arc<AtomicU32>`, fast-fail with `CircuitOpen` when threshold is "
            "reached, reset to 0 on success, and log retries with `tracing::warn!`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;
use std::sync::atomic::{AtomicU32, Ordering};
use std::time::Duration;

use reqwest::{Client, StatusCode};
use secrecy::{ExposeSecret, SecretString};
use serde::Serialize;
use thiserror::Error;
use tokio::sync::Semaphore;
use tracing::{instrument, warn};

#[derive(Debug, Error)]
pub enum ResilientClientError {
    #[error("client init failed: {0}")]
    Init(#[from] reqwest::Error),
    #[error("circuit breaker open after {0} consecutive failures")]
    CircuitOpen(u32),
    #[error("concurrency limit saturated")]
    Saturated,
    #[error("upstream failed with HTTP {0}")]
    UpstreamStatus(StatusCode),
}

#[derive(Clone)]
pub struct ResilientClient {
    http: Client,
    base_url: String,
    token: Arc<SecretString>,
    gate: Arc<Semaphore>,
    consecutive_failures: Arc<AtomicU32>,
    failure_threshold: u32,
    max_retries: u32,
}

impl ResilientClient {
    pub fn new(
        base_url: impl Into<String>,
        token: impl Into<String>,
        max_inflight: usize,
        failure_threshold: u32,
    ) -> Result<Self, ResilientClientError> {
        let http = Client::builder().timeout(Duration::from_secs(5)).build()?;
        Ok(Self {
            http,
            base_url: base_url.into().trim_end_matches('/').to_string(),
            token: Arc::new(SecretString::from(token.into())),
            gate: Arc::new(Semaphore::new(max_inflight.max(1))),
            consecutive_failures: Arc::new(AtomicU32::new(0)),
            failure_threshold: failure_threshold.max(1),
            max_retries: 2,
        })
    }

    pub fn record_failure(&self) -> u32 {
        self.consecutive_failures.fetch_add(1, Ordering::Relaxed) + 1
    }

    pub fn reset_circuit(&self) {
        self.consecutive_failures.store(0, Ordering::Relaxed);
    }

    #[instrument(skip(self, payload), fields(path = %path))]
    pub async fn post_json<T: Serialize>(&self, path: &str, payload: &T) -> Result<(), ResilientClientError> {
        let fails = self.consecutive_failures.load(Ordering::Relaxed);
        if fails >= self.failure_threshold {
            warn!(fails, "fast-failing request: circuit open");
            return Err(ResilientClientError::CircuitOpen(fails));
        }

        let _permit = self
            .gate
            .clone()
            .try_acquire_owned()
            .map_err(|_| ResilientClientError::Saturated)?;

        let url = format!("{}/{}", self.base_url, path.trim_start_matches('/'));
        for attempt in 0..=self.max_retries {
            match self
                .http
                .post(&url)
                .bearer_auth(self.token.expose_secret())
                .json(payload)
                .send()
                .await
            {
                Ok(res) if res.status().is_success() => {
                    self.reset_circuit();
                    return Ok(());
                }
                Ok(res) if res.status().is_server_error() && attempt < self.max_retries => {
                    let next_fails = self.record_failure();
                    warn!(attempt, status = %res.status(), next_fails, "retrying 5xx upstream response");
                    tokio::time::sleep(Duration::from_millis(50 * (1u64 << attempt))).await;
                }
                Ok(res) => {
                    self.record_failure();
                    return Err(ResilientClientError::UpstreamStatus(res.status()));
                }
                Err(err) if attempt < self.max_retries => {
                    let next_fails = self.record_failure();
                    warn!(attempt, error = %err, next_fails, "retrying network error");
                    tokio::time::sleep(Duration::from_millis(50 * (1u64 << attempt))).await;
                }
                Err(err) => {
                    self.record_failure();
                    return Err(ResilientClientError::Init(err));
                }
            }
        }
        Err(ResilientClientError::CircuitOpen(
            self.consecutive_failures.load(Ordering::Relaxed),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn fast_fails_immediately_when_circuit_breaker_opens() {
        let client = ResilientClient::new("https://example.invalid", "secret", 4, 3);
        let Ok(client) = client else { panic!("init") };
        client.record_failure();
        client.record_failure();
        client.record_failure();
        let res = client.post_json("/v1/ping", &serde_json::json!({"ok": true})).await;
        assert!(matches!(res, Err(ResilientClientError::CircuitOpen(3))));
    }
}
''',
    },
    {
        "id": "v19_e2e_refresh_token_rotation_reuse",
        "prompt": (
            "Write a Rust 2024 refresh-token rotation manager using `dashmap::DashMap`, `uuid::Uuid::now_v7()`, "
            "`jiff::{Timestamp, SignedDuration}`, `thiserror 2.0`, and `tracing::warn!`. Rotating an active "
            "token issues a successor and marks the old token spent; replaying a spent token immediately "
            "revokes the entire token family and returns `RefreshError::TokenReuseDetected`. Include "
            "`#![forbid(unsafe_code)]` and unit tests."
        ),
        "reasoning": (
            "Track each family's `active_token`, `spent_tokens`, `revoked`, and `expires_at` in `DashMap<Uuid, TokenFamily>`. "
            "On replay of any token in `spent_tokens`, flip `revoked = true` and emit `tracing::warn!`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::collections::HashSet;

use dashmap::DashMap;
use jiff::{SignedDuration, Timestamp};
use thiserror::Error;
use tracing::{info, instrument, warn};
use uuid::Uuid;

#[derive(Debug, Clone)]
pub struct TokenFamily {
    pub user_id: String,
    pub active_token: Uuid,
    pub spent_tokens: HashSet<Uuid>,
    pub revoked: bool,
    pub expires_at: Timestamp,
}

#[derive(Debug, Error, PartialEq, Eq)]
pub enum RefreshError {
    #[error("token family not found")]
    UnknownFamily,
    #[error("token family has been revoked")]
    FamilyRevoked,
    #[error("refresh token expired")]
    Expired,
    #[error("reused spent refresh token; family revoked")]
    TokenReuseDetected,
    #[error("invalid token")]
    InvalidToken,
    #[error("clock overflow")]
    ClockOverflow,
}

#[derive(Default)]
pub struct RefreshStore {
    families: DashMap<Uuid, TokenFamily>,
}

impl RefreshStore {
    #[instrument(skip(self), fields(user_id = %user_id))]
    pub fn issue_family(&self, user_id: &str, ttl_secs: i64) -> Result<(Uuid, Uuid), RefreshError> {
        let family_id = Uuid::now_v7();
        let token = Uuid::now_v7();
        let expires_at = Timestamp::now()
            .checked_add(SignedDuration::from_secs(ttl_secs.max(60)))
            .map_err(|_| RefreshError::ClockOverflow)?;
        self.families.insert(
            family_id,
            TokenFamily {
                user_id: user_id.to_owned(),
                active_token: token,
                spent_tokens: HashSet::new(),
                revoked: false,
                expires_at,
            },
        );
        info!(%family_id, "issued refresh token family");
        Ok((family_id, token))
    }

    #[instrument(skip(self))]
    pub fn rotate(&self, family_id: Uuid, presented: Uuid, ttl_secs: i64) -> Result<Uuid, RefreshError> {
        let mut entry = self.families.get_mut(&family_id).ok_or(RefreshError::UnknownFamily)?;
        if entry.revoked {
            return Err(RefreshError::FamilyRevoked);
        }
        if entry.spent_tokens.contains(&presented) {
            entry.revoked = true;
            warn!(%family_id, user_id = %entry.user_id, "refresh token reuse detected; revoking family");
            return Err(RefreshError::TokenReuseDetected);
        }
        if entry.active_token != presented {
            return Err(RefreshError::InvalidToken);
        }
        if Timestamp::now() > entry.expires_at {
            return Err(RefreshError::Expired);
        }
        let next_token = Uuid::now_v7();
        let next_exp = Timestamp::now()
            .checked_add(SignedDuration::from_secs(ttl_secs.max(60)))
            .map_err(|_| RefreshError::ClockOverflow)?;
        entry.spent_tokens.insert(presented);
        entry.active_token = next_token;
        entry.expires_at = next_exp;
        Ok(next_token)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rotates_cleanly_and_revokes_family_on_token_replay() {
        let store = RefreshStore::default();
        let Ok((fam, t1)) = store.issue_family("usr_9", 3600) else { panic!("issue") };
        let Ok(t2) = store.rotate(fam, t1, 3600) else { panic!("rotate1") };
        assert_ne!(t1, t2);

        // Replaying t1 must trigger reuse detection and revoke the entire family
        assert_eq!(store.rotate(fam, t1, 3600), Err(RefreshError::TokenReuseDetected));
        // Even the previously valid t2 is now rejected because the family is revoked
        assert_eq!(store.rotate(fam, t2, 3600), Err(RefreshError::FamilyRevoked));
    }
}
''',
    },
    {
        "id": "v19_e2e_axum_garde_tsrs_crud_tracing",
        "prompt": (
            "Write a full Rust 2024 Axum 0.8 CRUD service for `/v1/projects` and `/v1/projects/{id}` "
            "combining `garde 0.23` validation, `ts-rs 12.0` (`TS::decl(&ts_rs::Config::default())`), "
            "`uuid::Uuid::now_v7()`, `jiff 1.1` UTC timestamps, `dashmap::DashMap`, `#[tracing::instrument]`, "
            "`#![forbid(unsafe_code)]`, and `tower::ServiceExt::oneshot` create/get/delete tests."
        ),
        "reasoning": (
            "Validate `CreateProject` with `garde`, export `ProjectDto` with `ts_rs::TS`, store records in "
            "`Arc<DashMap<Uuid, ProjectDto>>`, instrument all handlers with `tracing`, and test full CRUD."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::{delete, get, post},
};
use dashmap::DashMap;
use garde::Validate;
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tracing::{info, instrument};
use ts_rs::TS;
use uuid::Uuid;

#[derive(Debug, Deserialize, Validate, TS)]
pub struct CreateProjectRequest {
    #[garde(length(min = 2, max = 64))]
    pub name: String,
    #[garde(length(min = 2, max = 32))]
    pub region: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, TS)]
pub struct ProjectDto {
    pub id: String,
    pub name: String,
    pub region: String,
    pub created_at_utc: String,
}

#[derive(Clone, Default)]
pub struct ProjectStore {
    items: Arc<DashMap<Uuid, ProjectDto>>,
}

#[derive(Debug, Error)]
pub enum ProjectError {
    #[error("validation error: {0}")]
    Validation(String),
    #[error("project {0} not found")]
    NotFound(Uuid),
}

impl IntoResponse for ProjectError {
    fn into_response(self) -> Response {
        let status = match self {
            Self::Validation(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::NotFound(_) => StatusCode::NOT_FOUND,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

#[instrument(skip(store, req), fields(name = %req.name))]
async fn create_project(
    State(store): State<ProjectStore>,
    Json(req): Json<CreateProjectRequest>,
) -> Result<(StatusCode, Json<ProjectDto>), ProjectError> {
    req.validate()
        .map_err(|e| ProjectError::Validation(e.to_string()))?;
    let id = Uuid::now_v7();
    let dto = ProjectDto {
        id: id.to_string(),
        name: req.name,
        region: req.region,
        created_at_utc: Timestamp::now()
            .to_zoned_datetime(TimeZone::UTC)
            .to_string(),
    };
    store.items.insert(id, dto.clone());
    info!(%id, "created project");
    Ok((StatusCode::CREATED, Json(dto)))
}

#[instrument(skip(store))]
async fn get_project(
    State(store): State<ProjectStore>,
    Path(id): Path<Uuid>,
) -> Result<Json<ProjectDto>, ProjectError> {
    let entry = store.items.get(&id).ok_or(ProjectError::NotFound(id))?;
    Ok(Json(entry.value().clone()))
}

#[instrument(skip(store))]
async fn delete_project(
    State(store): State<ProjectStore>,
    Path(id): Path<Uuid>,
) -> Result<StatusCode, ProjectError> {
    store.items.remove(&id).ok_or(ProjectError::NotFound(id))?;
    info!(%id, "deleted project");
    Ok(StatusCode::NO_CONTENT)
}

pub fn build_router(store: ProjectStore) -> Router {
    Router::new()
        .route("/v1/projects", post(create_project))
        .route("/v1/projects/{id}", get(get_project).delete(delete_project))
        .with_state(store)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::{Body, to_bytes};
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn supports_full_crud_lifecycle_and_ts_decl() {
        assert!(ProjectDto::decl(&ts_rs::Config::default()).contains("created_at_utc"));

        let app = build_router(ProjectStore::default());
        let create_req = Request::builder()
            .method(Method::POST)
            .uri("/v1/projects")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"name":"sakae-edge","region":"us-east-1"}"#))
            .ok();
        let Some(create_req) = create_req else { panic!("create_req") };
        let Ok(c_res) = app.clone().oneshot(create_req).await;
        assert_eq!(c_res.status(), StatusCode::CREATED);
        let bytes = to_bytes(c_res.into_body(), 8192).await.ok();
        let Some(bytes) = bytes else { panic!("bytes") };
        let created: ProjectDto = match serde_json::from_slice(&bytes) {
            Ok(v) => v,
            Err(e) => panic!("parse: {e}"),
        };

        let get_req = Request::builder()
            .uri(format!("/v1/projects/{}", created.id))
            .body(Body::empty())
            .ok();
        let Some(get_req) = get_req else { panic!("get_req") };
        let Ok(g_res) = app.clone().oneshot(get_req).await;
        assert_eq!(g_res.status(), StatusCode::OK);

        let del_req = Request::builder()
            .method(Method::DELETE)
            .uri(format!("/v1/projects/{}", created.id))
            .body(Body::empty())
            .ok();
        let Some(del_req) = del_req else { panic!("del_req") };
        let Ok(d_res) = app.clone().oneshot(del_req).await;
        assert_eq!(d_res.status(), StatusCode::NO_CONTENT);

        let gone_req = Request::builder()
            .uri(format!("/v1/projects/{}", created.id))
            .body(Body::empty())
            .ok();
        let Some(gone_req) = gone_req else { panic!("gone_req") };
        let Ok(gone_res) = app.oneshot(gone_req).await;
        assert_eq!(gone_res.status(), StatusCode::NOT_FOUND);
    }
}
''',
    },
]


def compile_and_test_rust(code: str, sample_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"v19_e2e_{sample_id}_") as td:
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
            raise RuntimeError(f"Rust E2E {sample_id} FAILED:\n{proc.stdout}\n{proc.stderr}")


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in E2E_SAMPLES:
        compile_and_test_rust(s["code"], s["id"])
        print(f"[PASS cargo test --offline] {s['id']}")
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "rust2024_e2e_backend",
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

    tok = AutoTokenizer.from_pretrained(str(SNAP), local_files_only=True)
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    max_len = 0
    for r in rows:
        txt = tok.apply_chat_template(r["messages"], tokenize=False, add_generation_prompt=False, enable_thinking=True)
        ids = tok.encode(txt, add_special_tokens=False)
        max_len = max(max_len, len(ids))
        assert len(ids) <= 8192
        lbl = sft.build_assistant_labels(ids, asst_prefix_ids, im_end_id)
        assert sum(1 for x in lbl if x != -100) >= 4

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} cargo-tested E2E Rust 2024 backend rows -> {OUT_PATH} (max_len={max_len})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
