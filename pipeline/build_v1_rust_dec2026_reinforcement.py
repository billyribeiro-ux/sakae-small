#!/usr/bin/env python3
"""Build 6 live `cargo test --offline`-verified Rust 2024 Dec-2026 rows reinforcing
jsonwebtoken 12.0, garde 0.23 (#[garde(skip)], nested #[garde(dive)], custom validators),
secrecy 0.10, jiff 1.1, uuid v7, and axum 0.8 Semaphore/DefaultBodyLimit/DashMap.

Every row is compiled AND executed with real `cargo test --offline` against
`study_canon_2026_12_10/rust_2024_canon` before being written to
`data/v19_staging/v19_rust2024_dec2026_auth_garde_jwt.jsonl`.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust2024_dec2026_auth_garde_jwt.jsonl"

SAMPLES = [
    {
        "id": "v1_rs24_jwt12_secrecy_rotation",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 bearer-auth service (`src/lib.rs`) using "
            "`jsonwebtoken 12.0`, `secrecy 0.10`, `jiff 1.1`, `thiserror 2.0`, and `tracing` "
            "that supports dual-key HS256 JWT rotation via `kid` header, enforces `#![forbid(unsafe_code)]`, "
            "and includes `#[tokio::test]` `tower::ServiceExt::oneshot` tests for valid, rotated, and invalid tokens."
        ),
        "reasoning": (
            "In jsonwebtoken 12.0.0, both `EncodingKey::from_secret` and `DecodingKey::from_secret` return "
            "`Result<_, jsonwebtoken::errors::Error>`, so propagate them with `.map_err(...)` (zero `.unwrap()`). "
            "Store active and previous keys in `DashMap<String, SecretString>` so rotation is lock-free and secrets never log. "
            "Use `jiff::Timestamp::now().as_second()` for `iat`/`exp` claims."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::State,
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::get,
};
use dashmap::DashMap;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, decode_header, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tracing::instrument;

#[derive(Debug, Error)]
pub enum AuthError {
    #[error("missing or malformed bearer token")]
    MissingToken,
    #[error("unknown signing key id")]
    UnknownKey,
    #[error("token verification failed")]
    InvalidToken,
    #[error("token signing failed")]
    SigningFailed,
}

impl IntoResponse for AuthError {
    fn into_response(self) -> Response {
        let (status, code) = match self {
            Self::MissingToken => (StatusCode::UNAUTHORIZED, "missing_token"),
            Self::UnknownKey | Self::InvalidToken => (StatusCode::UNAUTHORIZED, "invalid_token"),
            Self::SigningFailed => (StatusCode::INTERNAL_SERVER_ERROR, "signing_failed"),
        };
        (status, Json(serde_json::json!({ "error": code }))).into_response()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Claims {
    pub sub: String,
    pub tenant: String,
    pub iat: i64,
    pub exp: i64,
}

pub struct AuthState {
    pub active_kid: String,
    pub keys: DashMap<String, SecretString>,
}

impl AuthState {
    pub fn issue_token(&self, sub: &str, tenant: &str, ttl_secs: i64) -> Result<String, AuthError> {
        let secret = self.keys.get(&self.active_kid).ok_or(AuthError::UnknownKey)?;
        let now = Timestamp::now().as_second();
        let claims = Claims {
            sub: sub.to_string(),
            tenant: tenant.to_string(),
            iat: now,
            exp: now.saturating_add(ttl_secs),
        };
        let mut header = Header::new(Algorithm::HS256);
        header.kid = Some(self.active_kid.clone());
        let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
            .map_err(|_| AuthError::SigningFailed)?;
        encode(&header, &claims, &key).map_err(|_| AuthError::SigningFailed)
    }

    pub fn verify_token(&self, token: &str) -> Result<Claims, AuthError> {
        let hdr = decode_header(token).map_err(|_| AuthError::InvalidToken)?;
        let kid = hdr.kid.ok_or(AuthError::UnknownKey)?;
        let secret = self.keys.get(&kid).ok_or(AuthError::UnknownKey)?;
        let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
            .map_err(|_| AuthError::InvalidToken)?;
        let mut validation = Validation::new(Algorithm::HS256);
        validation.validate_exp = true;
        decode::<Claims>(token, &key, &validation)
            .map(|data| data.claims)
            .map_err(|_| AuthError::InvalidToken)
    }
}

#[instrument(skip(state, headers))]
async fn me_handler(State(state): State<Arc<AuthState>>, headers: HeaderMap) -> Result<Json<Claims>, AuthError> {
    let raw = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.strip_prefix("Bearer "))
        .ok_or(AuthError::MissingToken)?;
    let claims = state.verify_token(raw)?;
    Ok(Json(claims))
}

pub fn build_router(state: Arc<AuthState>) -> Router {
    Router::new().route("/v1/auth/me", get(me_handler)).with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    fn make_state() -> Arc<AuthState> {
        let keys = DashMap::new();
        keys.insert("k1".to_string(), SecretString::from("primary-secret-key-2026-01".to_string()));
        keys.insert("k0".to_string(), SecretString::from("previous-secret-key-2025-12".to_string()));
        Arc::new(AuthState {
            active_kid: "k1".to_string(),
            keys,
        })
    }

    #[tokio::test]
    async fn accepts_active_and_rotated_keys() {
        let state = make_state();
        let tok_active = state.issue_token("usr_1", "acme", 300).expect("issue active");
        let app = build_router(Arc::clone(&state));
        let req = Request::builder()
            .uri("/v1/auth/me")
            .header(header::AUTHORIZATION, format!("Bearer {tok_active}"))
            .body(Body::empty())
            .expect("req");
        let res = app.oneshot(req).await.expect("res");
        assert_eq!(res.status(), StatusCode::OK);

        // Token signed with previous rotated key k0
        let old_state = AuthState {
            active_kid: "k0".to_string(),
            keys: state.keys.clone(),
        };
        let tok_old = old_state.issue_token("usr_2", "acme", 300).expect("issue old");
        let app2 = build_router(state);
        let req2 = Request::builder()
            .uri("/v1/auth/me")
            .header(header::AUTHORIZATION, format!("Bearer {tok_old}"))
            .body(Body::empty())
            .expect("req2");
        let res2 = app2.oneshot(req2).await.expect("res2");
        assert_eq!(res2.status(), StatusCode::OK);
    }

    #[tokio::test]
    async fn rejects_tampered_token() {
        let state = make_state();
        let app = build_router(state);
        let req = Request::builder()
            .uri("/v1/auth/me")
            .header(header::AUTHORIZATION, "Bearer invalid.jwt.token")
            .body(Body::empty())
            .expect("req");
        let res = app.oneshot(req).await.expect("res");
        assert_eq!(res.status(), StatusCode::UNAUTHORIZED);
    }
}
''',
    },
    {
        "id": "v1_rs24_jwt12_revocation_uuidv7",
        "mode": "instruct",
        "prompt": (
            "Implement a Rust Edition 2024 session revocation and JWT verification module (`src/lib.rs`) "
            "using `jsonwebtoken 12.0`, `uuid` v7, `jiff 1.1`, `dashmap`, `secrecy`, and `axum 0.8`. "
            "Enforce `#![forbid(unsafe_code)]`, zero `.unwrap()` in non-test code, and add `#[tokio::test]` tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error)]
pub enum SessionError {
    #[error("unauthorized")]
    Unauthorized,
    #[error("session revoked")]
    Revoked,
    #[error("signing failure")]
    Signing,
}

impl IntoResponse for SessionError {
    fn into_response(self) -> Response {
        let (status, msg) = match self {
            Self::Unauthorized => (StatusCode::UNAUTHORIZED, "unauthorized"),
            Self::Revoked => (StatusCode::UNAUTHORIZED, "session_revoked"),
            Self::Signing => (StatusCode::INTERNAL_SERVER_ERROR, "signing_error"),
        };
        (status, Json(serde_json::json!({ "error": msg }))).into_response()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SessionClaims {
    pub jti: Uuid,
    pub sub: String,
    pub exp: i64,
}

pub struct SessionService {
    pub secret: SecretString,
    pub revoked_jtis: DashMap<Uuid, i64>,
}

impl SessionService {
    pub fn mint(&self, sub: &str, ttl_secs: i64) -> Result<(Uuid, String), SessionError> {
        let jti = Uuid::now_v7();
        let exp = Timestamp::now().as_second().saturating_add(ttl_secs);
        let claims = SessionClaims {
            jti,
            sub: sub.to_string(),
            exp,
        };
        let key = EncodingKey::from_secret(self.secret.expose_secret().as_bytes())
            .map_err(|_| SessionError::Signing)?;
        let token = encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| SessionError::Signing)?;
        Ok((jti, token))
    }

    pub fn verify(&self, token: &str) -> Result<SessionClaims, SessionError> {
        let key = DecodingKey::from_secret(self.secret.expose_secret().as_bytes())
            .map_err(|_| SessionError::Unauthorized)?;
        let data = decode::<SessionClaims>(token, &key, &Validation::new(Algorithm::HS256))
            .map_err(|_| SessionError::Unauthorized)?;
        if self.revoked_jtis.contains_key(&data.claims.jti) {
            return Err(SessionError::Revoked);
        }
        Ok(data.claims)
    }
}

async fn check_session(
    State(svc): State<Arc<SessionService>>,
    headers: HeaderMap,
) -> Result<Json<SessionClaims>, SessionError> {
    let token = headers
        .get(header::AUTHORIZATION)
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(SessionError::Unauthorized)?;
    Ok(Json(svc.verify(token)?))
}

async fn revoke_session(
    State(svc): State<Arc<SessionService>>,
    Path(jti): Path<Uuid>,
) -> StatusCode {
    svc.revoked_jtis.insert(jti, Timestamp::now().as_second());
    StatusCode::NO_CONTENT
}

pub fn build_router(state: Arc<SessionService>) -> Router {
    Router::new()
        .route("/v1/sessions/check", get(check_session))
        .route("/v1/sessions/{jti}/revoke", post(revoke_session))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn minted_session_fails_after_revocation() {
        let svc = Arc::new(SessionService {
            secret: SecretString::from("session-hmac-secret-2026".to_string()),
            revoked_jtis: DashMap::new(),
        });
        let (jti, token) = svc.mint("user_9", 600).expect("mint");

        let ok_res = build_router(Arc::clone(&svc))
            .oneshot(
                Request::builder()
                    .uri("/v1/sessions/check")
                    .header(header::AUTHORIZATION, format!("Bearer {token}"))
                    .body(Body::empty())
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(ok_res.status(), StatusCode::OK);

        let rev_res = build_router(Arc::clone(&svc))
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri(format!("/v1/sessions/{jti}/revoke"))
                    .body(Body::empty())
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(rev_res.status(), StatusCode::NO_CONTENT);

        let blocked_res = build_router(svc)
            .oneshot(
                Request::builder()
                    .uri("/v1/sessions/check")
                    .header(header::AUTHORIZATION, format!("Bearer {token}"))
                    .body(Body::empty())
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(blocked_res.status(), StatusCode::UNAUTHORIZED);
    }
}
''',
    },
    {
        "id": "v1_rs24_garde023_nested_order",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 order ingestion endpoint (`POST /v1/tenants/{tenant_id}/orders`) "
            "using `garde 0.23` nested validation (`#[garde(dive)]`, `#[garde(email)]`, `#[garde(skip)]`), "
            "`uuid` v7, `jiff 1.1` UTC timestamps, and `thiserror 2.0`. Enforce `#![forbid(unsafe_code)]` and include `#[tokio::test]` tests."
        ),
        "reasoning": (
            "In garde 0.23, every field on a `#[derive(garde::Validate)]` struct MUST carry either a validation "
            "attribute or `#[garde(skip)]`. Use `#[garde(dive)]` on nested structs/vectors, `Uuid::now_v7()` for "
            "order IDs, and `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()` (formatted ISO-8601 string) for JSON output."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::Path,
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
pub enum OrderError {
    #[error("validation failed: {0}")]
    Validation(String),
}

impl IntoResponse for OrderError {
    fn into_response(self) -> Response {
        match self {
            Self::Validation(detail) => (
                StatusCode::UNPROCESSABLE_ENTITY,
                Json(serde_json::json!({ "error": "validation_failed", "detail": detail })),
            )
                .into_response(),
        }
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct LineItem {
    #[garde(length(min = 2, max = 32))]
    pub sku: String,
    #[garde(range(min = 1, max = 1000))]
    pub quantity: u32,
}

#[derive(Debug, Deserialize, Validate)]
pub struct CreateOrderRequest {
    #[garde(email)]
    pub customer_email: String,
    #[garde(length(min = 1, max = 50), dive)]
    pub items: Vec<LineItem>,
    #[garde(skip)]
    pub metadata: Option<serde_json::Value>,
}

#[derive(Debug, Serialize)]
pub struct OrderReceipt {
    pub order_id: Uuid,
    pub tenant_id: String,
    pub item_count: usize,
    pub created_at_utc: String,
}

async fn create_order(
    Path(tenant_id): Path<String>,
    Json(payload): Json<CreateOrderRequest>,
) -> Result<(StatusCode, Json<OrderReceipt>), OrderError> {
    payload.validate().map_err(|e| OrderError::Validation(e.to_string()))?;
    let created_at_utc = Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string();
    Ok((
        StatusCode::CREATED,
        Json(OrderReceipt {
            order_id: Uuid::now_v7(),
            tenant_id,
            item_count: payload.items.len(),
            created_at_utc,
        }),
    ))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/tenants/{tenant_id}/orders", post(create_order))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn accepts_valid_nested_order_and_rejects_invalid_email() {
        let valid_body = r#"{"customer_email":"ops@acme.io","items":[{"sku":"WIDGET-1","quantity":3}]}"#;
        let res = build_router()
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/tenants/acme/orders")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(valid_body))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(res.status(), StatusCode::CREATED);

        let bad_body = r#"{"customer_email":"not-an-email","items":[{"sku":"WIDGET-1","quantity":0}]}"#;
        let bad_res = build_router()
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/tenants/acme/orders")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(bad_body))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(bad_res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }
}
''',
    },
    {
        "id": "v1_rs24_garde023_custom_role_invite",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 team-invite endpoint (`POST /v1/orgs/{org_id}/invites`) using `garde 0.23` "
            "with a custom validator for allowed roles (`owner`, `admin`, `member`), `#[garde(email)]`, `#[garde(skip)]`, "
            "`uuid` v7, `jiff 1.1`, and `axum 0.8`. Include `#![forbid(unsafe_code)]` and `#[tokio::test]` tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::Path,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use garde::Validate;
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

fn validate_role(value: &str, _ctx: &()) -> garde::Result {
    match value {
        "owner" | "admin" | "member" => Ok(()),
        _ => Err(garde::Error::new("role must be owner, admin, or member")),
    }
}

#[derive(Debug, Error)]
pub enum InviteError {
    #[error("invalid invite payload: {0}")]
    Invalid(String),
}

impl IntoResponse for InviteError {
    fn into_response(self) -> Response {
        (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(serde_json::json!({ "error": "invalid_invite", "detail": self.to_string() })),
        )
            .into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct CreateInvite {
    #[garde(email)]
    pub email: String,
    #[garde(custom(validate_role))]
    pub role: String,
    #[garde(skip)]
    pub note: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct InviteCreated {
    pub invite_id: Uuid,
    pub org_id: String,
    pub expires_at_unix: i64,
}

async fn create_invite(
    Path(org_id): Path<String>,
    Json(req): Json<CreateInvite>,
) -> Result<(StatusCode, Json<InviteCreated>), InviteError> {
    req.validate().map_err(|e| InviteError::Invalid(e.to_string()))?;
    let expires_at_unix = Timestamp::now().as_second().saturating_add(7 * 86_400);
    Ok((
        StatusCode::CREATED,
        Json(InviteCreated {
            invite_id: Uuid::now_v7(),
            org_id,
            expires_at_unix,
        }),
    ))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/orgs/{org_id}/invites", post(create_invite))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn validates_custom_role_and_email() {
        let ok = build_router()
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/orgs/org_1/invites")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(r#"{"email":"eng@acme.io","role":"admin"}"#))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(ok.status(), StatusCode::CREATED);

        let bad = build_router()
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/orgs/org_1/invites")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(r#"{"email":"eng@acme.io","role":"superuser"}"#))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(bad.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }
}
''',
    },
    {
        "id": "v1_rs24_garde023_webhook_config_limit",
        "mode": "think",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 webhook configuration endpoint (`PUT /v1/webhooks/{hook_id}/config`) "
            "using `garde 0.23` (`#[garde(prefix(\"https://\"))]`, `#[garde(range(min = 1, max = 60))]`, `#[garde(skip)]`), "
            "`secrecy 0.10`, `DefaultBodyLimit::max(64 * 1024)`, and `#[tokio::test]` tests."
        ),
        "reasoning": (
            "Enforce `#![forbid(unsafe_code)]`, attach `DefaultBodyLimit::max(64 * 1024)` on the router, "
            "store the rotated signing secret inside `SecretString` with `#[garde(skip)]` on the request struct, "
            "and return structured JSON without ever echoing the secret back."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, State},
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::put,
};
use dashmap::DashMap;
use garde::Validate;
use secrecy::SecretString;
use serde::{Deserialize, Serialize};
use thiserror::Error;

pub const MAX_CONFIG_BODY_BYTES: usize = 64 * 1024;

#[derive(Debug, Error)]
pub enum ConfigError {
    #[error("invalid webhook config: {0}")]
    Validation(String),
}

impl IntoResponse for ConfigError {
    fn into_response(self) -> Response {
        (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(serde_json::json!({ "error": "invalid_config", "detail": self.to_string() })),
        )
            .into_response()
    }
}

#[derive(Debug, Deserialize, Validate)]
pub struct WebhookConfigInput {
    #[garde(prefix("https://"), length(min = 12, max = 256))]
    pub target_url: String,
    #[garde(range(min = 1, max = 60))]
    pub timeout_secs: u16,
    #[garde(skip)]
    pub signing_secret: SecretString,
}

#[derive(Debug, Serialize)]
pub struct WebhookConfigSaved {
    pub hook_id: String,
    pub target_url: String,
    pub timeout_secs: u16,
}

pub struct StoredConfig {
    pub target_url: String,
    pub timeout_secs: u16,
    pub signing_secret: SecretString,
}

pub struct ConfigStore {
    pub configs: DashMap<String, StoredConfig>,
}

async fn upsert_config(
    State(store): State<Arc<ConfigStore>>,
    Path(hook_id): Path<String>,
    Json(input): Json<WebhookConfigInput>,
) -> Result<Json<WebhookConfigSaved>, ConfigError> {
    input.validate().map_err(|e| ConfigError::Validation(e.to_string()))?;
    let target_url = input.target_url.clone();
    let timeout_secs = input.timeout_secs;
    store.configs.insert(
        hook_id.clone(),
        StoredConfig {
            target_url: input.target_url,
            timeout_secs,
            signing_secret: input.signing_secret,
        },
    );
    Ok(Json(WebhookConfigSaved {
        hook_id,
        target_url,
        timeout_secs,
    }))
}

pub fn build_router(state: Arc<ConfigStore>) -> Router {
    Router::new()
        .route("/v1/webhooks/{hook_id}/config", put(upsert_config))
        .layer(DefaultBodyLimit::max(MAX_CONFIG_BODY_BYTES))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_https_and_timeout_bounds() {
        let store = Arc::new(ConfigStore { configs: DashMap::new() });
        let ok = build_router(Arc::clone(&store))
            .oneshot(
                Request::builder()
                    .method("PUT")
                    .uri("/v1/webhooks/wh_1/config")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(
                        r#"{"target_url":"https://hooks.acme.io/in","timeout_secs":15,"signing_secret":"sec_live_123"}"#,
                    ))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(ok.status(), StatusCode::OK);

        let bad = build_router(store)
            .oneshot(
                Request::builder()
                    .method("PUT")
                    .uri("/v1/webhooks/wh_1/config")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(
                        r#"{"target_url":"http://insecure.local","timeout_secs":90,"signing_secret":"sec_live_123"}"#,
                    ))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(bad.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }
}
''',
    },
    {
        "id": "v1_rs24_axum08_jwt_garde_semaphore_idempotency",
        "mode": "instruct",
        "prompt": (
            "Write a production Rust Edition 2024 Axum 0.8 job dispatch service (`POST /v1/jobs/{queue_id}`) "
            "combining `jsonwebtoken 12.0` bearer auth, `garde 0.23` validation, bounded `DashMap` idempotency "
            "(202 Accepted vs 200 duplicate), `tokio::sync::Semaphore::try_acquire_owned` (429 when saturated), "
            "`DefaultBodyLimit::max(64 * 1024)`, `#![forbid(unsafe_code)]`, and `#[tokio::test]` `oneshot` tests."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, Path, State},
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use garde::Validate;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tokio::sync::Semaphore;
use tracing::instrument;
use uuid::Uuid;

pub const MAX_BODY_BYTES: usize = 64 * 1024;
pub const MAX_IDEMPOTENCY_ENTRIES: usize = 10_000;

#[derive(Debug, Error)]
pub enum DispatchError {
    #[error("unauthorized")]
    Unauthorized,
    #[error("missing idempotency key")]
    MissingIdempotencyKey,
    #[error("validation failed: {0}")]
    Validation(String),
    #[error("concurrency limit exceeded")]
    TooManyRequests,
}

impl IntoResponse for DispatchError {
    fn into_response(self) -> Response {
        let (status, code) = match self {
            Self::Unauthorized => (StatusCode::UNAUTHORIZED, "unauthorized"),
            Self::MissingIdempotencyKey => (StatusCode::BAD_REQUEST, "missing_idempotency_key"),
            Self::Validation(_) => (StatusCode::UNPROCESSABLE_ENTITY, "validation_failed"),
            Self::TooManyRequests => (StatusCode::TOO_MANY_REQUESTS, "too_many_requests"),
        };
        (status, Json(serde_json::json!({ "error": code }))).into_response()
    }
}

#[derive(Debug, Serialize, Deserialize)]
pub struct WorkerClaims {
    pub sub: String,
    pub exp: i64,
}

#[derive(Debug, Deserialize, Validate)]
pub struct JobRequest {
    #[garde(length(min = 3, max = 64))]
    pub job_type: String,
    #[garde(range(min = 1, max = 10))]
    pub priority: u8,
    #[garde(skip)]
    pub args: serde_json::Value,
}

#[derive(Debug, Serialize)]
pub struct JobAck {
    pub status: &'static str,
    pub job_id: Uuid,
    pub queue_id: String,
}

pub struct DispatchState {
    pub jwt_secret: SecretString,
    pub idempotency: DashMap<String, Uuid>,
    pub inflight: Arc<Semaphore>,
}

impl DispatchState {
    pub fn mint_jwt(&self, sub: &str) -> Result<String, DispatchError> {
        let claims = WorkerClaims {
            sub: sub.to_string(),
            exp: Timestamp::now().as_second().saturating_add(300),
        };
        let key = EncodingKey::from_secret(self.jwt_secret.expose_secret().as_bytes())
            .map_err(|_| DispatchError::Unauthorized)?;
        encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| DispatchError::Unauthorized)
    }

    fn verify_jwt(&self, headers: &HeaderMap) -> Result<WorkerClaims, DispatchError> {
        let raw = headers
            .get(header::AUTHORIZATION)
            .and_then(|v| v.to_str().ok())
            .and_then(|s| s.strip_prefix("Bearer "))
            .ok_or(DispatchError::Unauthorized)?;
        let key = DecodingKey::from_secret(self.jwt_secret.expose_secret().as_bytes())
            .map_err(|_| DispatchError::Unauthorized)?;
        decode::<WorkerClaims>(raw, &key, &Validation::new(Algorithm::HS256))
            .map(|d| d.claims)
            .map_err(|_| DispatchError::Unauthorized)
    }
}

#[instrument(skip(state, headers, payload))]
async fn dispatch_job(
    State(state): State<Arc<DispatchState>>,
    Path(queue_id): Path<String>,
    headers: HeaderMap,
    Json(payload): Json<JobRequest>,
) -> Result<(StatusCode, Json<JobAck>), DispatchError> {
    let _permit = Arc::clone(&state.inflight)
        .try_acquire_owned()
        .map_err(|_| DispatchError::TooManyRequests)?;
    let _claims = state.verify_jwt(&headers)?;
    let idem_key = headers
        .get("x-idempotency-key")
        .and_then(|v| v.to_str().ok())
        .filter(|s| !s.is_empty())
        .ok_or(DispatchError::MissingIdempotencyKey)?
        .to_string();

    payload.validate().map_err(|e| DispatchError::Validation(e.to_string()))?;

    if let Some(existing) = state.idempotency.get(&idem_key) {
        return Ok((
            StatusCode::OK,
            Json(JobAck {
                status: "duplicate",
                job_id: *existing,
                queue_id,
            }),
        ));
    }
    if state.idempotency.len() >= MAX_IDEMPOTENCY_ENTRIES {
        state.idempotency.clear();
    }
    let job_id = Uuid::now_v7();
    state.idempotency.insert(idem_key, job_id);

    Ok((
        StatusCode::ACCEPTED,
        Json(JobAck {
            status: "accepted",
            job_id,
            queue_id,
        }),
    ))
}

pub fn build_router(state: Arc<DispatchState>) -> Router {
    Router::new()
        .route("/v1/jobs/{queue_id}", post(dispatch_job))
        .layer(DefaultBodyLimit::max(MAX_BODY_BYTES))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    fn make_state(permits: usize) -> Arc<DispatchState> {
        Arc::new(DispatchState {
            jwt_secret: SecretString::from("dispatch-jwt-secret-2026".to_string()),
            idempotency: DashMap::new(),
            inflight: Arc::new(Semaphore::new(permits)),
        })
    }

    #[tokio::test]
    async fn accepts_then_deduplicates_and_enforces_429() {
        let state = make_state(2);
        let tok = state.mint_jwt("worker_1").expect("jwt");
        let body = r#"{"job_type":"reindex","priority":5,"args":{"shard":1}}"#;

        let first = build_router(Arc::clone(&state))
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/jobs/search")
                    .header(header::CONTENT_TYPE, "application/json")
                    .header(header::AUTHORIZATION, format!("Bearer {tok}"))
                    .header("x-idempotency-key", "idem-1")
                    .body(Body::from(body))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(first.status(), StatusCode::ACCEPTED);

        let replay = build_router(Arc::clone(&state))
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/jobs/search")
                    .header(header::CONTENT_TYPE, "application/json")
                    .header(header::AUTHORIZATION, format!("Bearer {tok}"))
                    .header("x-idempotency-key", "idem-1")
                    .body(Body::from(body))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(replay.status(), StatusCode::OK);

        let saturated = make_state(0);
        let sat_tok = saturated.mint_jwt("worker_1").expect("jwt");
        let res_429 = build_router(saturated)
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/jobs/search")
                    .header(header::CONTENT_TYPE, "application/json")
                    .header(header::AUTHORIZATION, format!("Bearer {sat_tok}"))
                    .header("x-idempotency-key", "idem-2")
                    .body(Body::from(body))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(res_429.status(), StatusCode::TOO_MANY_REQUESTS);
    }
}
''',
    },
    {
        "id": "v1_rs24_argon2id_spawn_blocking_auth",
        "mode": "think",
        "prompt": (
            "Write a production Rust Edition 2024 Argon2id password hashing and verification service (`src/lib.rs`) "
            "using `argon2 0.6`, `secrecy 0.10`, `axum 0.8`, `dashmap`, and `tokio::task::spawn_blocking` so CPU-bound "
            "hashing never blocks Tokio worker threads. Enforce `#![forbid(unsafe_code)]`, zero `.unwrap()` in non-test code, "
            "and include `#[tokio::test]` `oneshot` tests for registration, valid login, and invalid password (401)."
        ),
        "reasoning": (
            "Use `argon2::Argon2::new(Algorithm::Argon2id, Version::V0x13, Params::new(19_456, 2, 1, None)?)` with "
            "`PasswordHasher::hash_password` and `PasswordVerifier::verify_password`. Offload both hashing and verification "
            "onto `tokio::task::spawn_blocking` and wrap plaintext passwords in `secrecy::SecretString`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;

use argon2::{
    Algorithm, Argon2, Params, PasswordHash, PasswordHasher, PasswordVerifier, Version,
};
use axum::{
    Json, Router,
    extract::State,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::post,
};
use dashmap::DashMap;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum PasswordAuthError {
    #[error("user already exists")]
    AlreadyExists,
    #[error("invalid credentials")]
    InvalidCredentials,
    #[error("password hashing failed")]
    CryptoFailure,
}

impl IntoResponse for PasswordAuthError {
    fn into_response(self) -> Response {
        let (status, code) = match self {
            Self::AlreadyExists => (StatusCode::CONFLICT, "user_already_exists"),
            Self::InvalidCredentials => (StatusCode::UNAUTHORIZED, "invalid_credentials"),
            Self::CryptoFailure => (StatusCode::INTERNAL_SERVER_ERROR, "crypto_failure"),
        };
        (status, Json(serde_json::json!({ "error": code }))).into_response()
    }
}

pub fn build_argon2id() -> Result<Argon2<'static>, PasswordAuthError> {
    let params = Params::new(19_456, 2, 1, None).map_err(|_| PasswordAuthError::CryptoFailure)?;
    Ok(Argon2::new(Algorithm::Argon2id, Version::V0x13, params))
}

pub async fn hash_password_argon2id(password: SecretString) -> Result<String, PasswordAuthError> {
    tokio::task::spawn_blocking(move || {
        let argon2 = build_argon2id()?;
        argon2
            .hash_password(password.expose_secret().as_bytes())
            .map(|h| h.to_string())
            .map_err(|_| PasswordAuthError::CryptoFailure)
    })
    .await
    .map_err(|_| PasswordAuthError::CryptoFailure)?
}

pub async fn verify_password_argon2id(
    password: SecretString,
    phc_hash: String,
) -> Result<bool, PasswordAuthError> {
    tokio::task::spawn_blocking(move || {
        let parsed = PasswordHash::new(&phc_hash).map_err(|_| PasswordAuthError::CryptoFailure)?;
        let argon2 = build_argon2id()?;
        Ok(argon2
            .verify_password(password.expose_secret().as_bytes(), &parsed)
            .is_ok())
    })
    .await
    .map_err(|_| PasswordAuthError::CryptoFailure)?
}

pub struct UserStore {
    pub hashes: DashMap<String, String>,
}

#[derive(Debug, Deserialize)]
pub struct Credentials {
    pub email: String,
    pub password: SecretString,
}

#[derive(Debug, Serialize)]
pub struct AuthAck {
    pub status: &'static str,
}

async fn register(
    State(store): State<Arc<UserStore>>,
    Json(creds): Json<Credentials>,
) -> Result<(StatusCode, Json<AuthAck>), PasswordAuthError> {
    if store.hashes.contains_key(&creds.email) {
        return Err(PasswordAuthError::AlreadyExists);
    }
    let hash = hash_password_argon2id(creds.password).await?;
    store.hashes.insert(creds.email, hash);
    Ok((StatusCode::CREATED, Json(AuthAck { status: "registered" })))
}

async fn login(
    State(store): State<Arc<UserStore>>,
    Json(creds): Json<Credentials>,
) -> Result<Json<AuthAck>, PasswordAuthError> {
    let stored = store
        .hashes
        .get(&creds.email)
        .map(|v| v.clone())
        .ok_or(PasswordAuthError::InvalidCredentials)?;
    let valid = verify_password_argon2id(creds.password, stored).await?;
    if !valid {
        return Err(PasswordAuthError::InvalidCredentials);
    }
    Ok(Json(AuthAck { status: "authenticated" }))
}

pub fn build_router(state: Arc<UserStore>) -> Router {
    Router::new()
        .route("/v1/auth/register", post(register))
        .route("/v1/auth/login", post(login))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn registers_and_verifies_argon2id_credentials() {
        let store = Arc::new(UserStore { hashes: DashMap::new() });
        let reg = build_router(Arc::clone(&store))
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/auth/register")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(r#"{"email":"alice@acme.io","password":"correct-horse-battery-staple"}"#))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(reg.status(), StatusCode::CREATED);

        let ok = build_router(Arc::clone(&store))
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/auth/login")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(r#"{"email":"alice@acme.io","password":"correct-horse-battery-staple"}"#))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(ok.status(), StatusCode::OK);

        let bad = build_router(store)
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("/v1/auth/login")
                    .header(header::CONTENT_TYPE, "application/json")
                    .body(Body::from(r#"{"email":"alice@acme.io","password":"wrong-password"}"#))
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(bad.status(), StatusCode::UNAUTHORIZED);
    }
}
''',
    },
    {
        "id": "v1_rs24_tower_http_cors_trace_timeout",
        "mode": "instruct",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 HTTP service (`src/lib.rs`) layered with `tower-http 0.7` "
            "(`TraceLayer::new_for_http()`, `CorsLayer`, `TimeoutLayer`, and `DefaultBodyLimit::max(64 * 1024)`), "
            "`tracing`, `#![forbid(unsafe_code)]`, and `#[tokio::test]` tests verifying CORS headers and healthcheck."
        ),
        "reasoning": "",
        "code": r'''#![forbid(unsafe_code)]

use std::time::Duration;

use axum::{
    Json, Router,
    extract::DefaultBodyLimit,
    http::{HeaderValue, Method, StatusCode},
    routing::get,
};
use serde::Serialize;
use tower_http::{cors::CorsLayer, timeout::TimeoutLayer, trace::TraceLayer};
use tracing::instrument;

pub const MAX_BODY_BYTES: usize = 64 * 1024;

#[derive(Debug, Serialize)]
pub struct HealthResponse {
    pub status: &'static str,
}

#[instrument]
async fn health() -> Json<HealthResponse> {
    Json(HealthResponse { status: "ok" })
}

pub fn build_router(allowed_origin: HeaderValue) -> Router {
    let cors = CorsLayer::new()
        .allow_origin(allowed_origin)
        .allow_methods([Method::GET, Method::POST]);

    Router::new()
        .route("/healthz", get(health))
        .layer(DefaultBodyLimit::max(MAX_BODY_BYTES))
        .layer(TimeoutLayer::with_status_code(
            StatusCode::REQUEST_TIMEOUT,
            Duration::from_secs(5),
        ))
        .layer(cors)
        .layer(TraceLayer::new_for_http())
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn healthcheck_includes_cors_origin_header() {
        let origin = HeaderValue::from_static("https://app.acme.io");
        let app = build_router(origin.clone());
        let res = app
            .oneshot(
                Request::builder()
                    .uri("/healthz")
                    .header(header::ORIGIN, origin)
                    .body(Body::empty())
                    .expect("req"),
            )
            .await
            .expect("res");
        assert_eq!(res.status(), StatusCode::OK);
        assert_eq!(
            res.headers().get(header::ACCESS_CONTROL_ALLOW_ORIGIN),
            Some(&HeaderValue::from_static("https://app.acme.io"))
        );
    }
}
''',
    },
    {
        "id": "v1_rs24_reqwest013_typed_retry_client",
        "mode": "think",
        "prompt": (
            "Write a production Rust Edition 2024 typed async HTTP client (`src/lib.rs`) using `reqwest 0.13`, "
            "`secrecy 0.10`, `thiserror 2.0`, and `tracing` with explicit connect/request timeouts, bearer auth, "
            "and bounded retries on 5xx/429 (never retrying 4xx). Enforce `#![forbid(unsafe_code)]` and include "
            "a live `#[tokio::test]` hitting an ephemeral `axum 0.8` loopback server."
        ),
        "reasoning": (
            "Configure `reqwest::Client::builder()` with explicit `connect_timeout` and `timeout`, attach the "
            "`SecretString` bearer token per request via `.bearer_auth(self.token.expose_secret())`, retry only "
            "transport errors or 5xx/429 statuses up to `max_attempts`, and return typed `ClientError` variants."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::time::Duration;

use reqwest::{Client, StatusCode};
use secrecy::{ExposeSecret, SecretString};
use serde::Deserialize;
use thiserror::Error;
use tracing::instrument;

#[derive(Debug, Error)]
pub enum ClientError {
    #[error("http client initialization failed: {0}")]
    Init(String),
    #[error("transport failure after retries: {0}")]
    Transport(String),
    #[error("upstream rejected request with status {0}")]
    UpstreamStatus(u16),
    #[error("failed to decode json response: {0}")]
    Decode(String),
}

#[derive(Debug, Clone, Deserialize, PartialEq, Eq)]
pub struct AccountSummary {
    pub account_id: String,
    pub tier: String,
}

pub struct BillingClient {
    http: Client,
    base_url: String,
    token: SecretString,
    max_attempts: usize,
}

impl BillingClient {
    pub fn new(base_url: String, token: SecretString, max_attempts: usize) -> Result<Self, ClientError> {
        let http = Client::builder()
            .connect_timeout(Duration::from_secs(2))
            .timeout(Duration::from_secs(5))
            .build()
            .map_err(|e| ClientError::Init(e.to_string()))?;
        Ok(Self {
            http,
            base_url: base_url.trim_end_matches('/').to_string(),
            token,
            max_attempts: max_attempts.max(1),
        })
    }

    #[instrument(skip(self))]
    pub async fn fetch_account(&self, account_id: &str) -> Result<AccountSummary, ClientError> {
        let url = format!("{}/v1/accounts/{account_id}", self.base_url);
        let mut last_err = ClientError::UpstreamStatus(500);

        for attempt in 1..=self.max_attempts {
            let resp = self
                .http
                .get(&url)
                .bearer_auth(self.token.expose_secret())
                .send()
                .await;

            match resp {
                Ok(r) if r.status().is_success() => {
                    return r
                        .json::<AccountSummary>()
                        .await
                        .map_err(|e| ClientError::Decode(e.to_string()));
                }
                Ok(r) if r.status().is_server_error() || r.status() == StatusCode::TOO_MANY_REQUESTS => {
                    last_err = ClientError::UpstreamStatus(r.status().as_u16());
                }
                Ok(r) => {
                    return Err(ClientError::UpstreamStatus(r.status().as_u16()));
                }
                Err(e) => {
                    last_err = ClientError::Transport(e.to_string());
                }
            }

            if attempt < self.max_attempts {
                tokio::time::sleep(Duration::from_millis(20 * attempt as u64)).await;
            }
        }
        Err(last_err)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::{Json, Router, extract::State, routing::get};
    use std::sync::{Arc, atomic::{AtomicUsize, Ordering}};

    #[tokio::test]
    async fn retries_transient_503_and_decodes_json() {
        let hits = Arc::new(AtomicUsize::new(0));
        let app = Router::new()
            .route(
                "/v1/accounts/{id}",
                get(|State(counter): State<Arc<AtomicUsize>>| async move {
                    if counter.fetch_add(1, Ordering::SeqCst) == 0 {
                        (StatusCode::SERVICE_UNAVAILABLE, Json(serde_json::json!({ "err": "busy" })))
                    } else {
                        (
                            StatusCode::OK,
                            Json(serde_json::json!({ "account_id": "acct_1", "tier": "pro" })),
                        )
                    }
                }),
            )
            .with_state(Arc::clone(&hits));

        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.expect("bind");
        let addr = listener.local_addr().expect("addr");
        let server = tokio::spawn(async move {
            let _ = axum::serve(listener, app).await;
        });

        let client = BillingClient::new(
            format!("http://{addr}"),
            SecretString::from("tok_test".to_string()),
            3,
        )
        .expect("client");
        let summary = client.fetch_account("acct_1").await.expect("summary");
        assert_eq!(summary.tier, "pro");
        assert_eq!(hits.load(Ordering::SeqCst), 2);
        server.abort();
    }
}
''',
    },
]


def main() -> int:
    lib_rs = CANON_DIR / "src/lib.rs"
    orig_lib = lib_rs.read_text(encoding="utf-8")
    rows = []
    try:
        for s in SAMPLES:
            lib_rs.write_text(s["code"], encoding="utf-8")
            proc = subprocess.run(
                ["cargo", "test", "--offline", "--lib"],
                cwd=str(CANON_DIR),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != 0:
                print(f"FAIL {s['id']}:\n{proc.stdout}\n{proc.stderr}")
                return 1
            print(f"  [CARGO TEST PASS] {s['id']}")
            asst_msg: dict[str, object] = {
                "role": "assistant",
                "content": f"```rust\n{s['code'].strip()}\n```",
            }
            if s["mode"] == "think" and s["reasoning"]:
                asst_msg["reasoning_content"] = s["reasoning"]
            rows.append(
                {
                    "id": s["id"],
                    "mode": s["mode"],
                    "messages": [
                        {"role": "user", "content": s["prompt"]},
                        asst_msg,
                    ],
                }
            )
    finally:
        lib_rs.write_text(orig_lib, encoding="utf-8")

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} live cargo-test-verified Rust 2024 rows to {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
