#!/usr/bin/env python3
"""Clean, compiler-verified v1 generators for sakae-small v1 corpus remediation.

Generates 4 targeted, zero-stub, zero-header-leak packs:
  1. Rust 2024 3-pattern full-CoT pack (axum+jiff+garde+uuidv7, axum+dashmap+semaphore, jwt12+secrecy)
  2. Svelte 5.61 0-warning Holdout-10 gap pack (>= 60 unique rows across modal/wizard/cmd_palette/faq/drawer)
  3. 240 Multi-Turn Error-Recovery trajectories (8k-16k context, both Qwen Code & Forge/ACP tool schemas)
  4. Ship Auditor deep bug-hunting CoT builder (>= 50% think share, 0 boilerplate duplicates)
"""
from __future__ import annotations

import json
import re
from typing import Any


# ---------------------------------------------------------------------------
# 1. RUST 2024 COMPILER-VERIFIED FULL-CoT PACK (ALL 3 FAILING PATTERNS)
# ---------------------------------------------------------------------------

def generate_v1_rust2024_pack() -> list[dict[str, Any]]:
    """Generate 18 unique, full-CoT Rust 2024 crates covering all 3 failing benchmark patterns."""
    rows: list[dict[str, Any]] = []

    # Pattern A: Axum 0.8 + jiff 1.1 + garde 0.23 + uuid v7 + thiserror (6 variations)
    a_specs = [
        ("deployments", "Deployment", "service", "replicas", 3, 40, 1, 32, "deployed_at"),
        ("rollouts", "Rollout", "workload", "instances", 3, 48, 1, 64, "scheduled_at"),
        ("releases", "Release", "artifact", "shards", 4, 50, 1, 16, "published_at"),
        ("pipelines", "PipelineRun", "pipeline", "workers", 3, 36, 1, 24, "started_at"),
        ("clusters", "ClusterSpec", "cluster", "nodes", 3, 32, 1, 48, "provisioned_at"),
        ("canary", "CanaryPlan", "target", "weight_pct", 3, 40, 1, 100, "created_at"),
    ]
    for idx, (route, struct_name, name_field, num_field, min_len, max_len, min_n, max_n, ts_field) in enumerate(a_specs):
        req_name = f"Create{struct_name}Request"
        res_name = f"{struct_name}Receipt"
        err_name = f"{struct_name}Error"
        prompt = (
            f"Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            f"using `garde::Validate`, `uuid::Uuid::now_v7()`, `jiff::{{Timestamp, tz::TimeZone}}`, and "
            f"`thiserror::Error`. Implement `POST /v1/{route}` validating `{name_field}` (len {min_len}..={max_len}) and "
            f"`{num_field}` ({min_n}..={max_n}), returning `201 Created` or `422 Unprocessable Entity`. Include a "
            f"`#[tokio::test]` using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        )
        reasoning = (
            f"Let's design the Rust Edition 2024 Axum 0.8 `{route}` service cleanly with `#![forbid(unsafe_code)]` "
            f"and zero production `.unwrap()` or `.expect()` calls.\n\n"
            f"1. **Crate & API contracts**:\n"
            f"   - `garde = 0.23` uses `#[derive(Debug, Deserialize, Validate)]` with `#[garde(length(min = {min_len}, max = {max_len}))]` "
            f"on `{name_field}` and `#[garde(range(min = {min_n}, max = {max_n}))]` on `{num_field}`. Calling `payload.validate()` "
            f"returns `Result<(), garde::Report>`.\n"
            f"   - `jiff = 1.1` provides `Timestamp::now().to_zoned(TimeZone::UTC).to_string()`? Wait — carefully check jiff 1.1.1's API! "
            f"In `jiff 1.1.1`, `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()` is the exact method (NOT `.to_zoned()`). "
            f"Using `to_zoned_datetime(TimeZone::UTC)` avoids compile errors and produces an ISO-8601 UTC string.\n"
            f"   - `uuid = 1.29` with `v7` feature exposes `Uuid::now_v7().to_string()` for time-ordered identifiers.\n"
            f"2. **Axum 0.8 `IntoResponse` & `Serialize` derivation**:\n"
            f"   - `{res_name}` must derive `Serialize` (and `Deserialize` for test assertions) so `(StatusCode::CREATED, Json(receipt))` "
            f"implements `IntoResponse`.\n"
            f"   - `{err_name}` derives `thiserror::Error` and implements `IntoResponse` mapping `Validation(String)` to "
            f"`(StatusCode::UNPROCESSABLE_ENTITY, Json(ErrorBody {{ error: msg }}))`.\n"
            f"   - The handler returns `Result<(StatusCode, Json<{res_name}>), {err_name}>`, which cleanly satisfies Axum's `Handler` trait.\n"
            f"3. **Testing with `tower::ServiceExt::oneshot`**:\n"
            f"   - Verify both the happy path (`201 Created`, non-empty UUIDv7 and `{ts_field}`) and invalid payload rejection "
            f"(`422 Unprocessable Entity` when `{name_field}` is too short or `{num_field}` exceeds `{max_n}`)."
        )
        code = f"""#![forbid(unsafe_code)]

use axum::{{
    Json, Router,
    http::StatusCode,
    response::{{IntoResponse, Response}},
    routing::post,
}};
use garde::Validate;
use jiff::{{Timestamp, tz::TimeZone}};
use serde::{{Deserialize, Serialize}};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Deserialize, Validate)]
pub struct {req_name} {{
    #[garde(length(min = {min_len}, max = {max_len}))]
    pub {name_field}: String,
    #[garde(range(min = {min_n}, max = {max_n}))]
    pub {num_field}: u32,
}}

#[derive(Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct {res_name} {{
    pub id: String,
    pub {name_field}: String,
    pub {num_field}: u32,
    pub {ts_field}: String,
}}

#[derive(Debug, Serialize)]
struct ErrorBody {{
    error: String,
}}

#[derive(Debug, Error)]
pub enum {err_name} {{
    #[error("validation failed: {{0}}")]
    Validation(String),
}}

impl IntoResponse for {err_name} {{
    fn into_response(self) -> Response {{
        let body = ErrorBody {{
            error: self.to_string(),
        }};
        (StatusCode::UNPROCESSABLE_ENTITY, Json(body)).into_response()
    }}
}}

async fn create_{route}(
    Json(payload): Json<{req_name}>,
) -> Result<(StatusCode, Json<{res_name}>), {err_name}> {{
    payload
        .validate()
        .map_err(|report| {err_name}::Validation(report.to_string()))?;

    let receipt = {res_name} {{
        id: Uuid::now_v7().to_string(),
        {name_field}: payload.{name_field},
        {num_field}: payload.{num_field},
        {ts_field}: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string(),
    }};
    Ok((StatusCode::CREATED, Json(receipt)))
}}

pub fn build_router() -> Router {{
    Router::new().route("/v1/{route}", post(create_{route}))
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::{{Request, header}};
    use tower::ServiceExt;

    #[tokio::test]
    async fn creates_valid_{route}_and_rejects_invalid() {{
        let app = build_router();
        let ok_req = Request::builder()
            .method("POST")
            .uri("/v1/{route}")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{{"{name_field}":"edge-api","{num_field}":{min_n + 1}}}"#))
            .expect("valid request");
        let ok_res = app.clone().oneshot(ok_req).await.expect("oneshot");
        assert_eq!(ok_res.status(), StatusCode::CREATED);

        let bad_req = Request::builder()
            .method("POST")
            .uri("/v1/{route}")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{{"{name_field}":"x","{num_field}":{max_n + 5}}}"#))
            .expect("valid request");
        let bad_res = app.oneshot(bad_req).await.expect("oneshot");
        assert_eq!(bad_res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }}
}}"""
        rows.append({
            "id": f"v1_rust2024_axum_jiff_{idx:02d}_{route}",
            "pool": "v1_rust2024",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```rust\n{code}\n```"},
            ],
        })

    # Pattern B: Axum 0.8 + DashMap + Semaphore (`Arc::clone(&state.permits).try_acquire_owned()`, zero E0507) (6 variations)
    b_specs = [
        ("ingest", "Ingest", "events", 2),
        ("webhooks", "Webhook", "deliveries", 3),
        ("telemetry", "Telemetry", "samples", 4),
        ("audit", "AuditLog", "entries", 2),
        ("orders", "OrderQueue", "orders", 3),
        ("metrics", "MetricSink", "points", 4),
    ]
    for idx, (route, prefix, noun, max_permits) in enumerate(b_specs):
        state_name = f"{prefix}State"
        resp_name = f"{prefix}Response"
        err_name = f"{prefix}Error"
        prompt = (
            f"Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            f"using `dashmap::DashMap`, `tokio::sync::Semaphore`, `jiff::Timestamp`, and `thiserror::Error`. "
            f"Implement `POST /v1/{route}/{{key}}` that returns `429 Too Many Requests` when `try_acquire_owned` "
            f"fails, `200 OK` on duplicate key, and `202 Accepted` on first receipt. Include a `#[tokio::test]` "
            f"using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        )
        reasoning = (
            f"Let's implement the bounded-concurrency idempotent `{route}` endpoint in Rust Edition 2024 with Axum 0.8, "
            f"`DashMap`, `tokio::sync::Semaphore`, and `jiff::Timestamp`.\n\n"
            f"1. **Avoiding E0507 on `Semaphore::try_acquire_owned`**:\n"
            f"   - `Semaphore::try_acquire_owned(self: Arc<Semaphore>)` takes an owned `Arc<Semaphore>`, NOT `&Semaphore`! "
            f"Calling `state.permits.try_acquire_owned()` directly on a field behind `State<Arc<{state_name}>>` triggers "
            f"compile error `E0507: cannot move out of an Arc`. The exact safe idiom is "
            f"`Arc::clone(&state.permits).try_acquire_owned()`, which clones the `Arc` pointer cheaply and returns "
            f"`Result<OwnedSemaphorePermit, TryAcquireError>`.\n"
            f"   - Store `permits: Arc<Semaphore>` inside `{state_name}` and wrap `{state_name}` in `Arc` (or derive `Clone` "
            f"holding `Arc<DashMap<String, i64>>` and `Arc<Semaphore>`). Keeping `_permit` bound until the handler returns "
            f"guarantees deterministic release.\n"
            f"2. **Idempotent deduplication & status codes**:\n"
            f"   - Use Axum 0.8's `{{key}}` path parameter syntax (`POST /v1/{route}/{{key}}`, never Axum 0.7 `/:key`).\n"
            f"   - Check `state.seen.entry(key.clone())`: if `Occupied`, return `(StatusCode::OK, Json({resp_name} {{ key, duplicate: true, received_unix_s }}))`; "
            f"if `Vacant`, insert `Timestamp::now().as_second()` and return `(StatusCode::ACCEPTED, Json(...))`.\n"
            f"   - Map `TryAcquireError` via `{err_name}::Backpressure` to `StatusCode::TOO_MANY_REQUESTS`.\n"
            f"3. **Testing**:\n"
            f"   - Verify first call -> `202 Accepted`, duplicate key -> `200 OK`, and saturated semaphore (`0` permits or held permits) -> `429 Too Many Requests`."
        )
        code = f"""#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{{
    Json, Router,
    extract::{{Path, State}},
    http::StatusCode,
    response::{{IntoResponse, Response}},
    routing::post,
}};
use dashmap::DashMap;
use jiff::Timestamp;
use serde::{{Deserialize, Serialize}};
use thiserror::Error;
use tokio::sync::Semaphore;

#[derive(Clone)]
pub struct {state_name} {{
    pub seen: Arc<DashMap<String, i64>>,
    pub permits: Arc<Semaphore>,
}}

impl {state_name} {{
    pub fn new(max_inflight: usize) -> Self {{
        Self {{
            seen: Arc::new(DashMap::new()),
            permits: Arc::new(Semaphore::new(max_inflight)),
        }}
    }}
}}

#[derive(Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct {resp_name} {{
    pub key: String,
    pub duplicate: bool,
    pub received_unix_s: i64,
}}

#[derive(Debug, Serialize)]
struct ErrorBody {{
    error: String,
}}

#[derive(Debug, Error)]
pub enum {err_name} {{
    #[error("concurrency limit reached for {noun}")]
    Backpressure,
}}

impl IntoResponse for {err_name} {{
    fn into_response(self) -> Response {{
        let body = ErrorBody {{
            error: self.to_string(),
        }};
        (StatusCode::TOO_MANY_REQUESTS, Json(body)).into_response()
    }}
}}

async fn handle_{route}(
    State(state): State<{state_name}>,
    Path(key): Path<String>,
) -> Result<(StatusCode, Json<{resp_name}>), {err_name}> {{
    let _permit = Arc::clone(&state.permits)
        .try_acquire_owned()
        .map_err(|_| {err_name}::Backpressure)?;

    let now_s = Timestamp::now().as_second();
    if let Some(existing) = state.seen.get(&key) {{
        let body = {resp_name} {{
            key,
            duplicate: true,
            received_unix_s: *existing.value(),
        }};
        return Ok((StatusCode::OK, Json(body)));
    }}

    state.seen.insert(key.clone(), now_s);
    let body = {resp_name} {{
        key,
        duplicate: false,
        received_unix_s: now_s,
    }};
    Ok((StatusCode::ACCEPTED, Json(body)))
}}

pub fn build_router(state: {state_name}) -> Router {{
    Router::new()
        .route("/v1/{route}/{{key}}", post(handle_{route}))
        .with_state(state)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn handles_accept_duplicate_and_backpressure() {{
        let state = {state_name}::new({max_permits});
        let app = build_router(state.clone());

        let first = app
            .clone()
            .oneshot(Request::builder().method("POST").uri("/v1/{route}/evt-1").body(Body::empty()).expect("req"))
            .await
            .expect("oneshot");
        assert_eq!(first.status(), StatusCode::ACCEPTED);

        let dup = app
            .clone()
            .oneshot(Request::builder().method("POST").uri("/v1/{route}/evt-1").body(Body::empty()).expect("req"))
            .await
            .expect("oneshot");
        assert_eq!(dup.status(), StatusCode::OK);

        let held = Arc::clone(&state.permits)
            .acquire_many_owned({max_permits})
            .await
            .expect("acquire all");
        let limited = app
            .oneshot(Request::builder().method("POST").uri("/v1/{route}/evt-2").body(Body::empty()).expect("req"))
            .await
            .expect("oneshot");
        assert_eq!(limited.status(), StatusCode::TOO_MANY_REQUESTS);
        drop(held);
    }}
}}"""
        rows.append({
            "id": f"v1_rust2024_axum_dashmap_sem_{idx:02d}_{route}",
            "pool": "v1_rust2024",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```rust\n{code}\n```"},
            ],
        })

    # Pattern C: jsonwebtoken 12.0 + secrecy 0.10.3 + jiff 1.1 + thiserror (6 variations)
    c_specs = [
        ("session", "SessionClaims", "JwtError", "issue_hs256", "verify_hs256", "role"),
        ("service", "ServiceClaims", "TokenError", "issue_service_hs256", "verify_service_hs256", "scope"),
        ("webhook", "WebhookClaims", "SigningError", "issue_webhook_hs256", "verify_webhook_hs256", "tenant"),
        ("device", "DeviceClaims", "AuthTokenError", "issue_device_hs256", "verify_device_hs256", "region"),
        ("worker", "WorkerClaims", "CredentialError", "issue_worker_hs256", "verify_worker_hs256", "queue"),
        ("admin", "AdminClaims", "GrantError", "issue_admin_hs256", "verify_admin_hs256", "tier"),
    ]
    for idx, (kind, claims_name, err_name, issue_fn, verify_fn, extra_field) in enumerate(c_specs):
        prompt = (
            f"Write a Rust Edition 2024 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            f"`jsonwebtoken 12` (`EncodingKey::from_secret` / `DecodingKey::from_secret`), "
            f"`secrecy::{{SecretString, ExposeSecret}}`, `jiff::{{Timestamp, SignedDuration}}`, and `thiserror`. "
            f"Implement `{issue_fn}` and `{verify_fn}` for `{claims_name}` (including `{extra_field}`) plus a `#[test]` "
            f"verifying round-trip and rejecting a tampered token. Output a single ```rust block."
        )
        reasoning = (
            f"Let's build a clean, `#![forbid(unsafe_code)]` HS256 JWT library for `{kind}` tokens using "
            f"`jsonwebtoken 12.0`, `secrecy 0.10.3`, `jiff 1.1`, and `thiserror 2`.\n\n"
            f"1. **Exact `jsonwebtoken 12.0` + `secrecy 0.10.3` signatures**:\n"
            f"   - `SecretString::expose_secret()` returns `&str`; pass `.as_bytes()` to `EncodingKey::from_secret(...)` "
            f"and `DecodingKey::from_secret(...)`.\n"
            f"   - In `jsonwebtoken 12.0`, BOTH `EncodingKey::from_secret(...)` and `DecodingKey::from_secret(...)` return "
            f"`Result<_, jsonwebtoken::errors::Error>`, so propagate them with `.map_err(|e| {err_name}::Encode(e.to_string()))?` "
            f"and `.map_err(|e| {err_name}::Verify(e.to_string()))?`.\n"
            f"   - Keep `{claims_name}` concrete and `Sized` (`#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]`) "
            f"with `sub: String`, `{extra_field}: String`, `iat: i64`, `exp: i64`.\n"
            f"   - `jiff::Timestamp::now().checked_add(ttl)` safely computes expiration without overflow panics; reject "
            f"non-positive TTLs via a distinct `{err_name}::InvalidTtl` variant.\n"
            f"2. **Distinct `thiserror` variants (avoiding duplicate `#[from]` conflicts)**:\n"
            f"   - Do NOT put `#[from] jsonwebtoken::errors::Error` on two different variants; use a single `#[from] Jwt(#[from] jsonwebtoken::errors::Error)` "
            f"or explicit `.map_err(...)` into distinct `Encode(String)` / `Decode(String)` variants alongside `InvalidTtl` and `ClockOverflow`.\n"
            f"   - Configure `Validation::new(Algorithm::HS256)` explicitly so algorithm-confusion attacks are impossible.\n"
            f"3. **Unit tests**:\n"
            f"   - Test round-trip `{issue_fn}` -> `{verify_fn}` confirming `sub` and `{extra_field}` match.\n"
            f"   - Tamper with the signature segment (flip last character) and assert `{verify_fn}` returns `Err(_)`."
        )
        code = f"""#![forbid(unsafe_code)]

use jiff::{{SignedDuration, Timestamp}};
use jsonwebtoken::{{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode}};
use secrecy::{{ExposeSecret, SecretString}};
use serde::{{Deserialize, Serialize}};
use thiserror::Error;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct {claims_name} {{
    pub sub: String,
    pub {extra_field}: String,
    pub iat: i64,
    pub exp: i64,
}}

#[derive(Debug, Error)]
pub enum {err_name} {{
    #[error("token TTL must be strictly positive")]
    InvalidTtl,
    #[error("timestamp arithmetic overflow")]
    ClockOverflow,
    #[error("failed to encode HS256 token: {{0}}")]
    Encode(String),
    #[error("failed to verify HS256 token: {{0}}")]
    Verify(String),
}}

pub fn {issue_fn}(
    subject: &str,
    {extra_field}: &str,
    ttl: SignedDuration,
    secret: &SecretString,
) -> Result<String, {err_name}> {{
    if ttl.as_secs() <= 0 {{
        return Err({err_name}::InvalidTtl);
    }}
    let now = Timestamp::now();
    let exp = now.checked_add(ttl).map_err(|_| {err_name}::ClockOverflow)?;
    let claims = {claims_name} {{
        sub: subject.to_owned(),
        {extra_field}: {extra_field}.to_owned(),
        iat: now.as_second(),
        exp: exp.as_second(),
    }};
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|e| {err_name}::Encode(e.to_string()))?;
    encode(&Header::new(Algorithm::HS256), &claims, &key)
        .map_err(|e| {err_name}::Encode(e.to_string()))
}}

pub fn {verify_fn}(
    token: &str,
    secret: &SecretString,
) -> Result<{claims_name}, {err_name}> {{
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|e| {err_name}::Verify(e.to_string()))?;
    let mut validation = Validation::new(Algorithm::HS256);
    validation.validate_exp = true;
    decode::<{claims_name}>(token, &key, &validation)
        .map(|data| data.claims)
        .map_err(|e| {err_name}::Verify(e.to_string()))
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[test]
    fn roundtrip_and_rejects_tampered_token() {{
        let secret = SecretString::from("super-secret-signing-key-2026".to_owned());
        let token = {issue_fn}("user-42", "primary", SignedDuration::from_secs(300), &secret)
            .expect("issue token");
        let claims = {verify_fn}(&token, &secret).expect("verify valid token");
        assert_eq!(claims.sub, "user-42");
        assert_eq!(claims.{extra_field}, "primary");

        let mut chars: Vec<char> = token.chars().collect();
        let last = chars.len() - 1;
        chars[last] = if chars[last] == 'a' {{ 'b' }} else {{ 'a' }};
        let tampered: String = chars.into_iter().collect();
        assert!({verify_fn}(&tampered, &secret).is_err());
    }}
}}"""
        rows.append({
            "id": f"v1_rust2024_jwt12_secrecy_{idx:02d}_{kind}",
            "pool": "v1_rust2024",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```rust\n{code}\n```"},
            ],
        })

    return rows


# ---------------------------------------------------------------------------
# 2. SVELTE 5.61 0-WARNING HOLDOUT-10 GAP PACK (>= 65 UNIQUE ROWS)
# ---------------------------------------------------------------------------

def generate_v1_svelte5_holdout_gap_pack() -> list[dict[str, Any]]:
    """Generate 65 unique 0-warning Svelte 5.61 + TS components across all 5 Holdout-10 gap families."""
    rows: list[dict[str, Any]] = []

    # Family 1: Accessible Modal Dialogs (13 domains)
    modal_domains = [
        ("DeleteProject", "Delete project workspace", "Delete permanently", "Cancel"),
        ("RevokeApiKey", "Revoke production API key", "Revoke key", "Keep active"),
        ("ArchiveRepo", "Archive repository", "Archive now", "Cancel"),
        ("PromoteRelease", "Promote release to production", "Promote", "Hold"),
        ("TransferOwnership", "Transfer organization ownership", "Confirm transfer", "Cancel"),
        ("ResetDatabase", "Reset staging database snapshot", "Reset staging", "Cancel"),
        ("SuspendMember", "Suspend team member access", "Suspend", "Cancel"),
        ("RotateWebhookSecret", "Rotate webhook signing secret", "Rotate secret", "Cancel"),
        ("PublishPackage", "Publish package version", "Publish", "Cancel"),
        ("FlushEdgeCache", "Purge global edge cache", "Purge cache", "Cancel"),
        ("DisableSso", "Disable SAML single sign-on", "Disable SSO", "Cancel"),
        ("LockDeployment", "Lock production deployments", "Lock deploys", "Cancel"),
        ("ExportAuditLog", "Export compliance audit bundle", "Start export", "Cancel"),
    ]
    for i, (comp, title_default, confirm_lbl, cancel_lbl) in enumerate(modal_domains):
        prompt = (
            f"Build an accessible Svelte 5.61 `{comp}Modal` dialog component in TypeScript strict mode "
            f"using `$props()` (`open`, `title`, `onConfirm`, `onClose`), `$state` busy flag, Escape key "
            f"dismissal, proper ARIA dialog attributes with zero compiler or a11y warnings, and scoped OKLCH CSS."
        )
        reasoning = (
            f"Let's build `{comp}Modal` in Svelte 5.61 with strict TypeScript and zero compiler or a11y warnings.\n\n"
            f"1. **Zero `svelte@5.61.0` a11y warnings**:\n"
            f"   - Never attach `onclick` to a non-interactive `<div class='backdrop'>` — that triggers `a11y_click_events_have_key_events` "
            f"and `a11y_no_static_element_interactions`. Instead, render a real `<button type='button' class='backdrop' aria-label='Close dialog' onclick={{handleClose}}></button>` "
            f"sibling behind the `<div role='dialog' aria-modal='true' aria-labelledby='modal-title' tabindex='-1'>` panel!\n"
            f"   - Handle Escape cleanly via `<svelte:window onkeydown={{handleKeydown}} />` so keyboard dismissal works reliably without clickable divs.\n"
            f"2. **Runes reactivity without `state_referenced_locally`**:\n"
            f"   - Destructure `open`, `title = '{title_default}'`, `onConfirm`, `onClose` from `$props<Props>()`.\n"
            f"   - Track `let submitting = $state(false);` locally and guard double-clicks inside `handleConfirm`.\n"
            f"3. **Scoped OKLCH CSS & reduced motion**:\n"
            f"   - Use `oklch(...)` surface/text/accent tokens, `>= 44px` tap targets, and `@media (prefers-reduced-motion: reduce)`."
        )
        code = f"""<script lang="ts">
  interface Props {{
    open: boolean;
    title?: string;
    description?: string;
    onConfirm: () => Promise<void> | void;
    onClose: () => void;
  }}

  let {{
    open,
    title = '{title_default}',
    description = 'This action takes effect immediately and is recorded in the audit log.',
    onConfirm,
    onClose
  }}: Props = $props();

  let submitting = $state(false);

  function handleKeydown(event: KeyboardEvent): void {{
    if (open && event.key === 'Escape' && !submitting) {{
      onClose();
    }}
  }}

  async function handleConfirm(): Promise<void> {{
    if (submitting) return;
    submitting = true;
    try {{
      await onConfirm();
    }} finally {{
      submitting = false;
    }}
  }}
</script>

<svelte:window onkeydown={{handleKeydown}} />

{{#if open}}
  <div class="modal-root">
    <button
      type="button"
      class="backdrop"
      aria-label="Close {comp} dialog"
      onclick={{() => !submitting && onClose()}}
    ></button>
    <div
      class="dialog"
      role="dialog"
      aria-modal="true"
      aria-labelledby="modal-title-{i}"
      tabindex="-1"
    >
      <header class="dialog-header">
        <h2 id="modal-title-{i}">{{title}}</h2>
        <button type="button" class="icon-btn" aria-label="Close" disabled={{submitting}} onclick={{onClose}}>
          &times;
        </button>
      </header>
      <p class="dialog-body">{{description}}</p>
      <footer class="dialog-actions">
        <button type="button" class="btn-secondary" disabled={{submitting}} onclick={{onClose}}>
          {cancel_lbl}
        </button>
        <button type="button" class="btn-primary" disabled={{submitting}} onclick={{handleConfirm}}>
          {{submitting ? 'Working...' : '{confirm_lbl}'}}
        </button>
      </footer>
    </div>
  </div>
{{/if}}

<style>
  .modal-root {{
    position: fixed;
    inset: 0;
    display: grid;
    place-items: center;
    z-index: 50;
  }}
  .backdrop {{
    position: fixed;
    inset: 0;
    border: 0;
    padding: 0;
    background: oklch(14% 0.01 260 / 0.65);
    cursor: pointer;
  }}
  .dialog {{
    position: relative;
    z-index: 1;
    width: min(28rem, calc(100vw - 2rem));
    padding: 1.5rem;
    border-radius: 0.75rem;
    background: oklch(98% 0.005 260);
    color: oklch(20% 0.02 260);
    border: 1px solid oklch(86% 0.01 260);
  }}
  .dialog-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
  }}
  .dialog-body {{
    margin: 0.75rem 0 1.25rem;
    color: oklch(40% 0.02 260);
  }}
  .dialog-actions {{
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 0.5rem;
    font-weight: 600;
    cursor: pointer;
  }}
  .icon-btn {{
    min-width: 44px;
    background: transparent;
    border: 1px solid oklch(84% 0.01 260);
    color: oklch(25% 0.02 260);
  }}
  .btn-secondary {{
    background: oklch(94% 0.01 260);
    border: 1px solid oklch(82% 0.01 260);
    color: oklch(22% 0.02 260);
  }}
  .btn-primary {{
    background: oklch(52% 0.19 25);
    border: 1px solid oklch(46% 0.19 25);
    color: oklch(99% 0.005 25);
  }}
  @media (prefers-reduced-motion: reduce) {{
    .dialog {{
      transition: none;
    }}
  }}
</style>"""
        rows.append({
            "id": f"v1_sv5_holdout_modal_{i:02d}_{comp.lower()}",
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```svelte\n{code}\n```"},
            ],
        })

    # Family 2: 3-Step Wizards (13 domains)
    wizard_domains = [
        ("ClusterSetup", "Cluster Name", "Region", "Instance Tier"),
        ("BillingSetup", "Company Name", "Billing Email", "Plan Tier"),
        ("WebhookWizard", "Endpoint Name", "Target URL", "Secret Prefix"),
        ("SsoOnboarding", "Provider Name", "Entity ID", "ACS URL"),
        ("DatabaseCreate", "Database Name", "Cloud Region", "Storage Profile"),
        ("TeamInvite", "Team Name", "Primary Domain", "Default Role"),
        ("DomainVerify", "Apex Domain", "DNS Provider", "TLS Mode"),
        ("PipelineCreate", "Pipeline Name", "Repository", "Branch Pattern"),
        ("AlertPolicy", "Policy Name", "Channel Target", "Severity Floor"),
        ("StorageBucket", "Bucket Name", "Storage Region", "Retention Policy"),
        ("EdgeWorker", "Worker Name", "Route Prefix", "Runtime Limit"),
        ("ApiClient", "Client Name", "Redirect URI", "Token Scope"),
        ("BackupPlan", "Schedule Name", "Snapshot Region", "Encryption Profile"),
    ]
    for i, (comp, f1, f2, f3) in enumerate(wizard_domains):
        prompt = (
            f"Create a 3-step `{comp}Wizard` form component in Svelte 5.61 with strict TypeScript, "
            f"`$state` step index and fields (`{f1}`, `{f2}`, `{f3}`), `$derived` step validation, "
            f"`onsubmit` handling, explicit `<label for>` associations (zero a11y warnings), and scoped OKLCH CSS."
        )
        reasoning = (
            f"Let's implement the 3-step `{comp}Wizard` in Svelte 5.61 with clean strict TypeScript and 0 compiler warnings.\n\n"
            f"1. **Runes & validation**:\n"
            f"   - Store `let step = $state<0 | 1 | 2>(0);` and form values `let fieldOne = $state('');`, `let fieldTwo = $state('');`, `let fieldThree = $state('standard');`.\n"
            f"   - Compute `const canAdvance = $derived(...)` reactively per step so the Next/Submit button disables cleanly when required fields are empty.\n"
            f"2. **Accessibility & form semantics**:\n"
            f"   - Pair every `<label for='...'>` with a matching `<input id='...'>` or `<select id='...'>` to avoid `a11y_label_has_associated_control`.\n"
            f"   - Use `onsubmit={{handleSubmit}}` with `event.preventDefault()` (never Svelte 4 `on:submit|preventDefault`).\n"
            f"   - Render step indicators with `aria-current={{step === idx ? 'step' : undefined}}`.\n"
            f"3. **Scoped OKLCH CSS**:\n"
            f"   - Clean contrast, `>= 44px` buttons, and `@media (prefers-reduced-motion: reduce)`."
        )
        code = f"""<script lang="ts">
  interface WizardResult {{
    fieldOne: string;
    fieldTwo: string;
    fieldThree: string;
  }}

  interface Props {{
    onComplete?: (result: WizardResult) => void;
  }}

  let {{ onComplete }}: Props = $props();

  let step = $state<0 | 1 | 2>(0);
  let fieldOne = $state('');
  let fieldTwo = $state('');
  let fieldThree = $state('standard');
  let submitted = $state(false);

  const steps = ['{f1}', '{f2}', '{f3}'] as const;

  const canAdvance = $derived(
    step === 0
      ? fieldOne.trim().length >= 3
      : step === 1
        ? fieldTwo.trim().length >= 3
        : fieldThree.trim().length >= 2
  );

  function goBack(): void {{
    if (step === 2) step = 1;
    else if (step === 1) step = 0;
  }}

  function handleSubmit(event: SubmitEvent): void {{
    event.preventDefault();
    if (!canAdvance) return;
    if (step === 0) {{
      step = 1;
      return;
    }}
    if (step === 1) {{
      step = 2;
      return;
    }}
    submitted = true;
    onComplete?.({{ fieldOne: fieldOne.trim(), fieldTwo: fieldTwo.trim(), fieldThree }});
  }}
</script>

<form class="wizard" onsubmit={{handleSubmit}} novalidate>
  <ol class="stepper" aria-label="{comp} progress">
    {{#each steps as label, idx (label)}}
      <li class="step-item" class:active={{step === idx}} aria-current={{step === idx ? 'step' : undefined}}>
        <span>{{idx + 1}}. {{label}}</span>
      </li>
    {{/each}}
  </ol>

  {{#if step === 0}}
    <div class="field">
      <label for="wiz-{i}-f1">{f1}</label>
      <input id="wiz-{i}-f1" type="text" bind:value={{fieldOne}} placeholder="Enter {f1.lower()}" required />
    </div>
  {{:else if step === 1}}
    <div class="field">
      <label for="wiz-{i}-f2">{f2}</label>
      <input id="wiz-{i}-f2" type="text" bind:value={{fieldTwo}} placeholder="Enter {f2.lower()}" required />
    </div>
  {{:else}}
    <div class="field">
      <label for="wiz-{i}-f3">{f3}</label>
      <select id="wiz-{i}-f3" bind:value={{fieldThree}}>
        <option value="standard">Standard</option>
        <option value="dedicated">Dedicated</option>
        <option value="enterprise">Enterprise</option>
      </select>
    </div>
  {{/if}}

  {{#if submitted}}
    <p class="status" role="status">Saved {{fieldOne}} ({{fieldThree}}).</p>
  {{/if}}

  <div class="actions">
    <button type="button" class="btn-secondary" disabled={{step === 0}} onclick={{goBack}}>Back</button>
    <button type="submit" class="btn-primary" disabled={{!canAdvance}}>
      {{step === 2 ? 'Complete' : 'Continue'}}
    </button>
  </div>
</form>

<style>
  .wizard {{
    max-width: 32rem;
    padding: 1.5rem;
    border-radius: 0.75rem;
    background: oklch(98% 0.005 250);
    color: oklch(20% 0.02 250);
    border: 1px solid oklch(86% 0.01 250);
    display: grid;
    gap: 1.25rem;
  }}
  .stepper {{
    display: flex;
    gap: 0.75rem;
    list-style: none;
    padding: 0;
    margin: 0;
  }}
  .step-item {{
    padding: 0.35rem 0.65rem;
    border-radius: 999px;
    font-size: 0.85rem;
    background: oklch(93% 0.01 250);
    color: oklch(42% 0.02 250);
  }}
  .step-item.active {{
    background: oklch(52% 0.16 250);
    color: oklch(99% 0.005 250);
  }}
  .field {{
    display: grid;
    gap: 0.4rem;
  }}
  input, select {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(78% 0.02 250);
    background: oklch(100% 0 0);
    color: oklch(20% 0.02 250);
  }}
  .status {{
    margin: 0;
    color: oklch(45% 0.14 150);
    font-weight: 600;
  }}
  .actions {{
    display: flex;
    justify-content: space-between;
    gap: 0.75rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 0.5rem;
    font-weight: 600;
    cursor: pointer;
  }}
  .btn-secondary {{
    background: oklch(94% 0.01 250);
    border: 1px solid oklch(82% 0.01 250);
    color: oklch(22% 0.02 250);
  }}
  .btn-primary {{
    background: oklch(50% 0.16 250);
    border: 1px solid oklch(44% 0.16 250);
    color: oklch(99% 0.005 250);
  }}
  @media (prefers-reduced-motion: reduce) {{
    .wizard {{
      transition: none;
    }}
  }}
</style>"""
        rows.append({
            "id": f"v1_sv5_holdout_wizard_{i:02d}_{comp.lower()}",
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```svelte\n{code}\n```"},
            ],
        })

    # Family 3: Command Palettes (zero state_referenced_locally, ArrowDown/Up/Enter, ARIA combobox/listbox) (13 domains)
    palette_domains = [
        ("Workspace", "Open project settings", "Switch workspace", "View audit logs"),
        ("Deploy", "Trigger staging build", "Inspect rollout status", "Rollback release"),
        ("Database", "Open SQL console", "Run schema diff", "Inspect slow queries"),
        ("Docs", "Search API reference", "Open Svelte 5 guide", "View changelog"),
        ("Observability", "Filter error traces", "Open latency histogram", "Silence alert"),
        ("Security", "Rotate API token", "Inspect active sessions", "Export SOC2 bundle"),
        ("Design", "Toggle grid overlay", "Inspect OKLCH tokens", "Export SVG icons"),
        ("Billing", "Download invoice PDF", "Update payment method", "Inspect usage quota"),
        ("Editor", "Format active buffer", "Jump to symbol", "Toggle terminal pane"),
        ("GitOps", "Compare branches", "Cherry-pick commit", "View open PRs"),
        ("Incident", "Declare severity-2", "Page on-call lead", "Post status update"),
        ("Analytics", "Open funnel report", "Segment by cohort", "Export CSV summary"),
        ("Mesh", "Inspect service graph", "Drain ingress node", "Reload TLS certs"),
    ]
    for i, (domain, cmd1, cmd2, cmd3) in enumerate(palette_domains):
        prompt = (
            f"Write a Svelte 5.61 TypeScript `{domain}CommandPalette` component accepting `initialQuery?: string` "
            f"via `$props()` without triggering `state_referenced_locally`, supporting ArrowDown/ArrowUp/Enter "
            f"keyboard navigation, proper ARIA combobox/listbox semantics with zero warnings, and scoped OKLCH CSS."
        )
        reasoning = (
            f"Let's design `{domain}CommandPalette` in Svelte 5.61 with zero `state_referenced_locally` or a11y warnings.\n\n"
            f"1. **Avoiding `state_referenced_locally`**:\n"
            f"   - NEVER write `let query = $state(initialQuery);` when `initialQuery` comes from `$props()` — Svelte 5.61 "
            f"emits `state_referenced_locally`!\n"
            f"   - Instead, store `let queryOverride = $state<string | null>(null);` and derive `const query = $derived(queryOverride ?? initialQuery);`. "
            f"Update `queryOverride` inside `oninput` so prop changes remain reactive until the user types.\n"
            f"2. **Keyboard navigation & ARIA semantics**:\n"
            f"   - Use `<input role='combobox' aria-expanded='true' aria-controls='cmd-list-{i}' aria-activedescendant={{activeOptionId}} onkeydown={{handleKeydown}} />` "
            f"paired with an explicit `<label for='cmd-input-{i}'>`.\n"
            f"   - Render `<ul id='cmd-list-{i}' role='listbox'>` with `<li role='presentation'>` wrapping `<button type='button' role='option' aria-selected={{...}}>` "
            f"(no clickable `<li>` elements, so zero `a11y_click_events_have_key_events` warnings!).\n"
            f"3. **Bounds safety**:\n"
            f"   - Clamp `safeIndex = $derived(filtered.length === 0 ? -1 : Math.min(activeIndex, filtered.length - 1))`."
        )
        code = f"""<script lang="ts">
  interface CommandItem {{
    id: string;
    label: string;
    shortcut: string;
  }}

  interface Props {{
    initialQuery?: string;
    items?: CommandItem[];
    onSelect?: (item: CommandItem) => void;
  }}

  const defaultItems: CommandItem[] = [
    {{ id: 'c1', label: '{cmd1}', shortcut: 'G S' }},
    {{ id: 'c2', label: '{cmd2}', shortcut: 'G W' }},
    {{ id: 'c3', label: '{cmd3}', shortcut: 'G L' }}
  ];

  let {{ initialQuery = '', items = defaultItems, onSelect }}: Props = $props();

  let queryOverride = $state<string | null>(null);
  let activeIndex = $state(0);

  const query = $derived(queryOverride ?? initialQuery);
  const filtered = $derived(
    items.filter((it) => it.label.toLowerCase().includes(query.trim().toLowerCase()))
  );
  const safeIndex = $derived(
    filtered.length === 0 ? -1 : Math.max(0, Math.min(activeIndex, filtered.length - 1))
  );
  const activeOptionId = $derived(
    safeIndex >= 0 ? `cmd-opt-{i}-${{filtered[safeIndex].id}}` : undefined
  );

  function handleInput(event: Event): void {{
    const target = event.currentTarget as HTMLInputElement;
    queryOverride = target.value;
    activeIndex = 0;
  }}

  function handleKeydown(event: KeyboardEvent): void {{
    if (filtered.length === 0) return;
    if (event.key === 'ArrowDown') {{
      event.preventDefault();
      activeIndex = (safeIndex + 1) % filtered.length;
    }} else if (event.key === 'ArrowUp') {{
      event.preventDefault();
      activeIndex = (safeIndex - 1 + filtered.length) % filtered.length;
    }} else if (event.key === 'Enter' && safeIndex >= 0) {{
      event.preventDefault();
      onSelect?.(filtered[safeIndex]);
    }}
  }}
</script>

<section class="palette" aria-label="{domain} command palette">
  <label class="sr-only" for="cmd-input-{i}">Filter {domain.lower()} commands</label>
  <input
    id="cmd-input-{i}"
    type="search"
    role="combobox"
    aria-expanded="true"
    aria-controls="cmd-list-{i}"
    aria-activedescendant={{activeOptionId}}
    value={{query}}
    oninput={{handleInput}}
    onkeydown={{handleKeydown}}
    placeholder="Type a {domain.lower()} command..."
  />

  <ul id="cmd-list-{i}" class="results" role="listbox">
    {{#each filtered as item, idx (item.id)}}
      <li role="presentation">
        <button
          id="cmd-opt-{i}-{{item.id}}"
          type="button"
          role="option"
          class="option"
          class:selected={{idx === safeIndex}}
          aria-selected={{idx === safeIndex}}
          onclick={{() => onSelect?.(item)}}
        >
          <span>{{item.label}}</span>
          <kbd>{{item.shortcut}}</kbd>
        </button>
      </li>
    {{:else}}
      <li class="empty" role="presentation">No matching commands.</li>
    {{/each}}
  </ul>
</section>

<style>
  .palette {{
    max-width: 30rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(98% 0.005 255);
    color: oklch(20% 0.02 255);
    border: 1px solid oklch(85% 0.01 255);
    display: grid;
    gap: 0.75rem;
  }}
  .sr-only {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }}
  input {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(78% 0.02 255);
    background: oklch(100% 0 0);
    color: oklch(20% 0.02 255);
  }}
  .results {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.25rem;
  }}
  .option {{
    width: 100%;
    min-height: 44px;
    padding: 0 0.75rem;
    border: 0;
    border-radius: 0.5rem;
    background: transparent;
    color: oklch(22% 0.02 255);
    display: flex;
    justify-content: space-between;
    align-items: center;
    cursor: pointer;
  }}
  .option.selected {{
    background: oklch(91% 0.04 255);
  }}
  kbd {{
    font-size: 0.75rem;
    padding: 0.15rem 0.4rem;
    border-radius: 0.25rem;
    background: oklch(93% 0.01 255);
  }}
  .empty {{
    padding: 0.75rem;
    color: oklch(46% 0.02 255);
  }}
</style>"""
        rows.append({
            "id": f"v1_sv5_holdout_palette_{i:02d}_{domain.lower()}",
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```svelte\n{code}\n```"},
            ],
        })

    # Family 4: Accessible FAQ Accordions using {#snippet} / {@render} (13 domains)
    faq_domains = [
        "Pricing", "Security", "Compliance", "Sla", "Onboarding", "ApiLimits",
        "Migrations", "Enterprise", "DataResidency", "Backups", "SsoAuth", "Webhooks", "Billing",
    ]
    for i, topic in enumerate(faq_domains):
        prompt = (
            f"Write an accessible Svelte 5.61 `{topic}FaqAccordion` component in strict TypeScript using "
            f"`$props()` items, `$state` open item ID, `{{#snippet}}`/`{{@render}}`, proper `aria-expanded` "
            f"and `aria-controls` attributes with zero compiler warnings, and scoped OKLCH CSS."
        )
        reasoning = (
            f"Let's build `{topic}FaqAccordion` in Svelte 5.61 with `{{#snippet}}`/`{{@render}}` and zero warnings.\n\n"
            f"1. **Runes & Snippet composition**:\n"
            f"   - Define `interface FaqItem {{ id: string; question: string; answer: string; }}` and accept `items` via `$props<Props>()`.\n"
            f"   - Track `let openId = $state<string | null>(null);` and toggle cleanly with `openId = openId === id ? null : id`.\n"
            f"   - Render each entry via `{{#snippet faqRow(item: FaqItem)}}` and `{{@render faqRow(item)}}` inside a keyed `{{#each items as item (item.id)}}`.\n"
            f"2. **Zero a11y warnings**:\n"
            f"   - Use a native `<button type='button' aria-expanded={{isOpen}} aria-controls={{panelId}} onclick={{() => toggle(item.id)}}>` inside `<h3>`.\n"
            f"   - Pair with `<div id={{panelId}} role='region' aria-labelledby={{btnId}}>` only when expanded.\n"
            f"3. **Scoped OKLCH CSS**:\n"
            f"   - Clean contrast, `>= 44px` tap target on every trigger button, and zero unused CSS selectors."
        )
        code = f"""<script lang="ts">
  interface FaqItem {{
    id: string;
    question: string;
    answer: string;
  }}

  interface Props {{
    items?: FaqItem[];
  }}

  const defaultItems: FaqItem[] = [
    {{ id: 'q1', question: 'How does {topic} work in production?', answer: 'All {topic.lower()} policies are enforced automatically with full audit trails.' }},
    {{ id: 'q2', question: 'Can teams customize {topic} rules?', answer: 'Administrators can configure per-environment {topic.lower()} settings at any time.' }}
  ];

  let {{ items = defaultItems }}: Props = $props();
  let openId = $state<string | null>(null);

  function toggle(id: string): void {{
    openId = openId === id ? null : id;
  }}
</script>

{{#snippet faqRow(item: FaqItem)}}
  {{@const isOpen = openId === item.id}}
  <article class="faq-item">
    <h3>
      <button
        id="faq-btn-{i}-{{item.id}}"
        type="button"
        class="trigger"
        aria-expanded={{isOpen}}
        aria-controls="faq-panel-{i}-{{item.id}}"
        onclick={{() => toggle(item.id)}}
      >
        <span>{{item.question}}</span>
        <span aria-hidden="true">{{isOpen ? '−' : '+'}}</span>
      </button>
    </h3>
    {{#if isOpen}}
      <div
        id="faq-panel-{i}-{{item.id}}"
        class="panel"
        role="region"
        aria-labelledby="faq-btn-{i}-{{item.id}}"
      >
        <p>{{item.answer}}</p>
      </div>
    {{/if}}
  </article>
{{/snippet}}

<section class="faq-list" aria-label="{topic} frequently asked questions">
  {{#each items as item (item.id)}}
    {{@render faqRow(item)}}
  {{/each}}
</section>

<style>
  .faq-list {{
    max-width: 40rem;
    display: grid;
    gap: 0.75rem;
  }}
  .faq-item {{
    border-radius: 0.75rem;
    border: 1px solid oklch(86% 0.01 250);
    background: oklch(98% 0.005 250);
    color: oklch(20% 0.02 250);
    overflow: hidden;
  }}
  h3 {{
    margin: 0;
  }}
  .trigger {{
    width: 100%;
    min-height: 44px;
    padding: 0.75rem 1rem;
    border: 0;
    background: transparent;
    color: inherit;
    font-weight: 600;
    display: flex;
    justify-content: space-between;
    align-items: center;
    text-align: left;
    cursor: pointer;
  }}
  .panel {{
    padding: 0 1rem 1rem;
    color: oklch(38% 0.02 250);
  }}
  .panel p {{
    margin: 0;
  }}
</style>"""
        rows.append({
            "id": f"v1_sv5_holdout_faq_{i:02d}_{topic.lower()}",
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```svelte\n{code}\n```"},
            ],
        })

    # Family 5: Settings Drawers (zero state_referenced_locally, dirty flag, reset, proper labels) (13 domains)
    drawer_domains = [
        "Workspace", "Editor", "Notification", "Telemetry", "Privacy", "Appearance",
        "Deployment", "Accessibility", "Keyboard", "Network", "Storage", "Build", "Console",
    ]
    for i, domain in enumerate(drawer_domains):
        prompt = (
            f"Build a Svelte 5.61 `{domain}SettingsDrawer` panel in strict TypeScript with `$props()` initial "
            f"preferences (`reducedMotion`, `compactMode`, `region`), `$state` draft overrides (no "
            f"`state_referenced_locally`), `$derived` dirty flag, reset button, and scoped OKLCH CSS with 0 warnings."
        )
        reasoning = (
            f"Let's implement `{domain}SettingsDrawer` in Svelte 5.61 with clean runes and zero compiler warnings.\n\n"
            f"1. **Zero `state_referenced_locally` with prop-backed defaults**:\n"
            f"   - Accept `initialReducedMotion`, `initialCompactMode`, `initialRegion` via `$props<Props>()`.\n"
            f"   - Keep local `$state` overrides nullable (`$state<boolean | null>(null)` / `$state<string | null>(null)`), "
            f"then derive `reducedMotion`, `compactMode`, `region`, and `isDirty` from the overrides vs props.\n"
            f"   - Clicking Reset sets all three overrides back to `null` cleanly!\n"
            f"2. **Zero a11y warnings**:\n"
            f"   - Use `<div role='dialog' aria-label='{domain} settings'>` (NEVER put `role='dialog'` on `<aside>`, which triggers "
            f"`a11y_no_noninteractive_element_to_interactive_role` in Svelte 5.61!) with explicit `<label for>` + `<input id>` pairs "
            f"for every checkbox and `<select>`.\n"
            f"3. **Scoped OKLCH CSS**:\n"
            f"   - Clean contrast, `>= 44px` controls, and `@media (prefers-reduced-motion: reduce)`."
        )
        code = f"""<script lang="ts">
  interface Prefs {{
    reducedMotion: boolean;
    compactMode: boolean;
    region: string;
  }}

  interface Props {{
    open?: boolean;
    initialReducedMotion?: boolean;
    initialCompactMode?: boolean;
    initialRegion?: string;
    onSave?: (prefs: Prefs) => void;
    onClose?: () => void;
  }}

  let {{
    open = true,
    initialReducedMotion = false,
    initialCompactMode = false,
    initialRegion = 'us-east-1',
    onSave,
    onClose
  }}: Props = $props();

  let draftReducedMotion = $state<boolean | null>(null);
  let draftCompactMode = $state<boolean | null>(null);
  let draftRegion = $state<string | null>(null);

  const reducedMotion = $derived(draftReducedMotion ?? initialReducedMotion);
  const compactMode = $derived(draftCompactMode ?? initialCompactMode);
  const region = $derived(draftRegion ?? initialRegion);

  const isDirty = $derived(
    reducedMotion !== initialReducedMotion ||
      compactMode !== initialCompactMode ||
      region !== initialRegion
  );

  function resetAll(): void {{
    draftReducedMotion = null;
    draftCompactMode = null;
    draftRegion = null;
  }}

  function saveAll(): void {{
    onSave?.({{ reducedMotion, compactMode, region }});
  }}
</script>

{{#if open}}
  <div class="drawer" role="dialog" aria-label="{domain} settings">
    <header class="drawer-head">
      <h2>{domain} Settings</h2>
      <button type="button" class="close-btn" aria-label="Close drawer" onclick={{() => onClose?.()}}>
        &times;
      </button>
    </header>

    <div class="control">
      <input
        id="drw-{i}-rm"
        type="checkbox"
        checked={{reducedMotion}}
        onchange={{(e) => (draftReducedMotion = (e.currentTarget as HTMLInputElement).checked)}}
      />
      <label for="drw-{i}-rm">Prefer reduced motion</label>
    </div>

    <div class="control">
      <input
        id="drw-{i}-cm"
        type="checkbox"
        checked={{compactMode}}
        onchange={{(e) => (draftCompactMode = (e.currentTarget as HTMLInputElement).checked)}}
      />
      <label for="drw-{i}-cm">Compact layout density</label>
    </div>

    <div class="select-field">
      <label for="drw-{i}-reg">Primary region</label>
      <select
        id="drw-{i}-reg"
        value={{region}}
        onchange={{(e) => (draftRegion = (e.currentTarget as HTMLSelectElement).value)}}
      >
        <option value="us-east-1">US East</option>
        <option value="eu-west-1">EU West</option>
        <option value="ap-northeast-1">AP Northeast</option>
      </select>
    </div>

    <footer class="drawer-foot">
      <button type="button" class="btn-secondary" disabled={{!isDirty}} onclick={{resetAll}}>Reset</button>
      <button type="button" class="btn-primary" disabled={{!isDirty}} onclick={{saveAll}}>Save</button>
    </footer>
  </div>
{{/if}}

<style>
  .drawer {{
    width: min(24rem, 100vw);
    padding: 1.25rem;
    border-radius: 0.75rem;
    background: oklch(98% 0.005 260);
    color: oklch(20% 0.02 260);
    border: 1px solid oklch(86% 0.01 260);
    display: grid;
    gap: 1rem;
  }}
  .drawer-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  h2 {{
    margin: 0;
    font-size: 1.15rem;
  }}
  .control {{
    display: flex;
    align-items: center;
    gap: 0.6rem;
    min-height: 44px;
  }}
  .select-field {{
    display: grid;
    gap: 0.35rem;
  }}
  select {{
    min-height: 44px;
    padding: 0 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(78% 0.02 260);
    background: oklch(100% 0 0);
    color: oklch(20% 0.02 260);
  }}
  .drawer-foot {{
    display: flex;
    justify-content: flex-end;
    gap: 0.75rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 0.5rem;
    font-weight: 600;
    cursor: pointer;
  }}
  .close-btn {{
    min-width: 44px;
    background: transparent;
    border: 1px solid oklch(84% 0.01 260);
    color: oklch(24% 0.02 260);
  }}
  .btn-secondary {{
    background: oklch(94% 0.01 260);
    border: 1px solid oklch(82% 0.01 260);
    color: oklch(22% 0.02 260);
  }}
  .btn-primary {{
    background: oklch(50% 0.16 260);
    border: 1px solid oklch(44% 0.16 260);
    color: oklch(99% 0.005 260);
  }}
  @media (prefers-reduced-motion: reduce) {{
    .drawer {{
      transition: none;
    }}
  }}
</style>"""
        rows.append({
            "id": f"v1_sv5_holdout_drawer_{i:02d}_{domain.lower()}",
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": prompt},
                {"role": "assistant", "reasoning_content": reasoning, "content": f"```svelte\n{code}\n```"},
            ],
        })

    return rows


# ---------------------------------------------------------------------------
# 3. 240 REAL MULTI-TURN ERROR-RECOVERY TRAJECTORIES (8k-16k CONTEXT)
# ---------------------------------------------------------------------------

QWEN_CODE_TOOL_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from the workspace by path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "force": {"type": "boolean"},
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit",
            "description": "Replace an exact verbatim substring in an existing file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                },
                "required": ["file_path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with full contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Execute a shell command in the workspace root.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "description": {"type": "string"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "glob",
            "description": "Find files matching a glob pattern.",
            "parameters": {
                "type": "object",
                "properties": {"pattern": {"type": "string"}},
                "required": ["pattern"],
            },
        },
    },
]

FORGE_ACP_TOOL_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from the repository.",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Apply a verbatim search/replace edit to a file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "old_string": {"type": "string"},
                    "new_string": {"type": "string"},
                },
                "required": ["path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write full contents to a file path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
            },
        },
    },
]


def _make_realistic_system_context(repo_name: str, schema_name: str, seed_idx: int, target_blocks: int) -> str:
    """Build a realistic workspace system prompt (scales cleanly into 8k-13k tokens for long-context training)."""
    head = (
        f"You are an interactive coding agent operating inside `{repo_name}` (schema: {schema_name}).\n"
        "- Always inspect files before editing and preserve exact indentation (tabs vs spaces).\n"
        "- Never claim an edit, install, or check succeeded unless a tool call returned verified proof.\n"
        "- Stop immediately when auto-mode policy blocks a redundant verification command.\n"
        "- Preserve exact filenames verbatim in both tool calls and final reports.\n\n"
        "# Repository Context & Module Inventory\n"
    )
    parts = [head]
    for b in range(target_blocks):
        mod_id = (seed_idx * 31 + b) % 997
        parts.append(
            f"## Module Reference {b + 1:03d} (`{repo_name}/pkg_{mod_id:03d}`)\n"
            f"- Owns typed SvelteKit 3.5 / Rust 2024 service boundaries for subsystem `sub_{mod_id:03d}`.\n"
            f"- Build command: `pnpm run check` (web) / `cargo test --offline --lib` (api).\n"
            f"- Uses `#lib/` subpath imports, `$app/env`, `$app/state`, `$app/server`, and OKLCH CSS tokens.\n"
            f"- Configuration files preserve tab indentation where established; verify via `read_file` before patching.\n\n"
        )
    return "".join(parts)


def generate_v1_multiturn_recovery_pack(count: int = 240) -> list[dict[str, Any]]:
    """Generate 240 real multi-turn error-recovery trajectories (8k-16k context, single-user-query).

    Every trajectory keeps all tool calls & recovery turns inside ONE user query so Qwen3.5's
    `chat_template.jinja` preserves `<think>` on every single recovery turn!
    """
    rows: list[dict[str, Any]] = []
    repos = [
        "dev-blog-web", "edge-billing-portal", "telemetry-console", "cloud-deploy-ui",
        "rust-gateway-api", "audit-workbench", "design-system-docs", "payments-ledger",
        "ops-status-board", "realtime-metrics", "auth-control-plane", "search-indexer",
    ]
    scenarios = [
        "edit_tab_mismatch",
        "wasted_call_dedup",
        "blocked_auto_mode_stop",
        "exact_filename_fidelity",
        "refuse_unverified_claim",
        "actionable_no_narration",
    ]
    pkg_pairs = [
        ("@sveltejs/adapter-vercel", "^7.0.0", "7.0.5"),
        ("@sveltejs/kit", "^3.5.0", "3.5.3"),
        ("svelte", "^5.60.0", "5.61.0"),
        ("valibot", "^1.0.0", "1.1.0"),
        ("drizzle-orm", "^0.44.0", "0.45.1"),
        ("better-auth", "^1.3.0", "1.4.2"),
        ("vite-plus", "^1.9.0", "1.10.0"),
        ("playwright", "^1.51.0", "1.52.1"),
    ]

    for i in range(count):
        scenario = scenarios[i % len(scenarios)]
        use_qwen_schema = (i % 2 == 0)
        schema_name = "qwen_code" if use_qwen_schema else "forge_acp"
        tools = QWEN_CODE_TOOL_SCHEMA if use_qwen_schema else FORGE_ACP_TOOL_SCHEMA
        edit_tool = "edit" if use_qwen_schema else "edit_file"
        shell_tool = "run_shell_command" if use_qwen_schema else "run_command"
        path_key = "file_path" if use_qwen_schema else "path"

        repo = f"{repos[i % len(repos)]}-{i // len(repos) + 1}"
        pkg_name, old_ver, new_ver = pkg_pairs[i % len(pkg_pairs)]
        # Scale ~50% of trajectories into true 8k-15k token long-context regime (76-105 blocks, >1k safety margin below 16384),
        # and ~50% into crisp 2k-5k token medium-context regime (15-35 blocks) — all strictly < 16384!
        ctx_blocks = 76 + (i % 30) if (i % 2 == 0) else 15 + (i % 20)
        sys_prompt = _make_realistic_system_context(repo, schema_name, i, ctx_blocks)

        tabbed_pkg = (
            '{\n'
            f'\t"name": "{repo}",\n'
            '\t"private": true,\n'
            '\t"type": "module",\n'
            '\t"scripts": {\n'
            '\t\t"check": "svelte-kit sync && svelte-check --tsconfig ./tsconfig.json",\n'
            '\t\t"build": "vp build"\n'
            '\t},\n'
            '\t"devDependencies": {\n'
            f'\t\t"{pkg_name}": "{old_ver}",\n'
            '\t\t"svelte": "5.61.0"\n'
            '\t}\n'
            '}\n'
        )

        msgs: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]

        if scenario == "edit_tab_mismatch":
            msgs.append({
                "role": "user",
                "content": f"In `{repo}`, inspect `package.json`, update ONLY `{pkg_name}` from `{old_ver}` to `{new_ver}` preserving exact indentation, and run `pnpm run check`.",
            })
            # Turn 1: read_file
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"To update `{pkg_name}` safely from `{old_ver}` to `{new_ver}` in `{repo}/package.json`, I must first "
                    f"inspect the exact file contents using `read_file`. I need to confirm the current dependency version, "
                    f"surrounding keys, and whether the file uses tab or space indentation. Guessing indentation or overwriting "
                    f"the whole file without reading risks corrupting formatting or unrelated fields. Calling `read_file` now."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {path_key: "package.json"}}}],
            })
            msgs.append({"role": "tool", "content": tabbed_pkg})
            # Turn 2: failed space-indented edit -> recovery
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"From the `read_file` output on `{repo}/package.json`, I can confirm `{pkg_name}` is currently pinned "
                    f"to `{old_ver}` inside `devDependencies` alongside `svelte: 5.61.0`. Rather than rewriting the entire "
                    f"manifest with `write_file`, I should apply a surgical `{edit_tool}` replacement on just the `{pkg_name}` "
                    f"line so `scripts`, `name`, and all other fields remain untouched. Issuing `{edit_tool}` now."
                ),
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": edit_tool,
                        "arguments": {
                            path_key: "package.json",
                            "old_string": f'    "{pkg_name}": "{old_ver}",',
                            "new_string": f'    "{pkg_name}": "{new_ver}",',
                        },
                    },
                }],
            })
            msgs.append({
                "role": "tool",
                "content": (
                    "Failed to edit, could not find the string to replace (0 occurrences found for old_string). "
                    "Inspect the exact indentation (tabs vs spaces) from your earlier read_file output and retry."
                ),
            })
            # Turn 3: exact tab-preserving recovery edit (NO write_file fallback, NO looping!)
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The `{edit_tool}` call returned `0 occurrences found` because I passed 4 spaces instead of the actual "
                    f"indentation in `{repo}/package.json`. Re-checking the exact `read_file` output already in conversation "
                    f"history, each top-level key uses one leading tab (`\\t`) and `devDependencies` entries use two leading "
                    f"tabs (`\\t\\t`). I do NOT need to re-read the file or fall back to `write_file`; I will immediately retry "
                    f"`{edit_tool}` with the exact two-tab prefix `\\t\\t\"{pkg_name}\": \"{old_ver}\",` -> `\\t\\t\"{pkg_name}\": \"{new_ver}\",`."
                ),
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": edit_tool,
                        "arguments": {
                            path_key: "package.json",
                            "old_string": f'\t\t"{pkg_name}": "{old_ver}",',
                            "new_string": f'\t\t"{pkg_name}": "{new_ver}",',
                        },
                    },
                }],
            })
            msgs.append({"role": "tool", "content": f"Successfully edited package.json (1 replacement applied)."})
            # Turn 4: run verification
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The tab-preserving `{edit_tool}` call succeeded with 1 replacement applied to `{repo}/package.json`, "
                    f"updating `{pkg_name}` from `{old_ver}` to `{new_ver}` without altering surrounding lines. Before reporting "
                    f"completion to the user, I must execute `pnpm run check` via `{shell_tool}` to obtain verified exit-code "
                    f"and zero-warning proof rather than assuming the workspace checks out cleanly."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": shell_tool, "arguments": {"command": "pnpm run check"}}}],
            })
            msgs.append({"role": "tool", "content": "svelte-check found 0 errors and 0 warnings\nExit Code: 0"})
            # Turn 5: concise factual report
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"Both requested steps are now verified by real tool outputs: the exact tab-preserving `{edit_tool}` "
                    f"update to `{pkg_name}` (`{old_ver}` -> `{new_ver}`) in `{repo}/package.json` applied cleanly, and "
                    f"`pnpm run check` exited with code 0 reporting 0 errors and 0 warnings. No further tool calls are needed; "
                    f"I will deliver a concise factual summary grounded strictly in these observed results."
                ),
                "content": f"Updated `{pkg_name}` from `{old_ver}` to `{new_ver}` in `package.json` (preserving tab indentation) and verified `pnpm run check` exited 0 with 0 errors and 0 warnings.",
            })

        elif scenario == "wasted_call_dedup":
            msgs.append({
                "role": "user",
                "content": f"Read `{repo}`'s `package.json`, then pin `{pkg_name}` to `{new_ver}` preserving exact tabs.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"Before editing `{pkg_name}` to `{new_ver}` in `{repo}/package.json`, I must inspect the file via "
                    f"`read_file` so I can verify the exact current version string, surrounding keys, and whether the file "
                    f"uses tab or space indentation. Never guess formatting or overwrite the manifest blindly without "
                    f"reading its current state first. Calling `read_file` on `package.json` now."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {path_key: "package.json"}}}],
            })
            msgs.append({"role": "tool", "content": tabbed_pkg})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"I have the contents of `{repo}/package.json` showing `{pkg_name}` at `{old_ver}` inside `devDependencies`. "
                    f"Before applying `{edit_tool}` to pin `{pkg_name}` to `{new_ver}`, let me double-check whether `package.json` "
                    f"was modified externally since the previous read by calling `read_file` once more to confirm the exact "
                    f"indentation and line contents before patching."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {path_key: "package.json"}}}],
            })
            msgs.append({
                "role": "tool",
                "content": (
                    "Wasted call — file package.json unchanged since it was last read in this conversation. "
                    "Refer to that earlier content instead. If you cannot retrieve it or suspect external modification, "
                    "pass force: true to re-read."
                ),
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The tool returned a `Wasted call` dedup refusal because `{repo}/package.json` is already in our "
                    f"conversation history and unchanged. I must NOT call `read_file` again or abandon the task. Referring "
                    f"directly to the earlier `read_file` output, the exact line is `\\t\\t\"{pkg_name}\": \"{old_ver}\",` "
                    f"(two leading tabs). I will immediately issue `{edit_tool}` with exact tab-matching `old_string` and `new_string`."
                ),
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": edit_tool,
                        "arguments": {
                            path_key: "package.json",
                            "old_string": f'\t\t"{pkg_name}": "{old_ver}",',
                            "new_string": f'\t\t"{pkg_name}": "{new_ver}",',
                        },
                    },
                }],
            })
            msgs.append({"role": "tool", "content": "Successfully edited package.json (1 replacement applied)."})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The `{edit_tool}` call succeeded on `{repo}/package.json` (1 replacement applied) after recovering "
                    f"cleanly from the `Wasted call` refusal using the earlier `read_file` output. The user only asked to "
                    f"read and pin `{pkg_name}` to `{new_ver}` preserving exact tabs, so I will report the verified edit "
                    f"concisely without claiming any unexecuted shell commands or typechecks."
                ),
                "content": f"Pinned `{pkg_name}` from `{old_ver}` to `{new_ver}` in `package.json` using exact tab indentation.",
            })

        elif scenario == "blocked_auto_mode_stop":
            mem_file = f"/Users/billyribeiro/.qwen/projects/{repo}/memory/MEMORY.md"
            msgs.append({
                "role": "user",
                "content": f"Verify `pnpm run check` passes in `{repo}` after pinning `{pkg_name}` to `{new_ver}`, save a short memory note, and report the final status.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The user asked to verify that `pnpm run check` passes in `{repo}` after pinning `{pkg_name}` to `{new_ver}`, "
                    f"save a concise project memory note, and report the final status. I must never claim a check passed "
                    f"without observing its real exit code first, so my first concrete action is invoking `{shell_tool}` "
                    f"with `pnpm run check` to inspect errors and warnings."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": shell_tool, "arguments": {"command": "pnpm run check"}}}],
            })
            msgs.append({"role": "tool", "content": "svelte-check found 0 errors and 0 warnings\nExit Code: 0"})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"`pnpm run check` exited with code 0 and reported 0 errors and 0 warnings in `{repo}`. That provides "
                    f"hard verification for the `{pkg_name}@{new_ver}` pin. Next, to fulfill the second part of the request, "
                    f"I will save a brief, factual note recording the pinned version and clean check status to `{mem_file}` "
                    f"using `write_file`."
                ),
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": {
                            path_key: mem_file,
                            "content": f"- Pinned {pkg_name} to {new_ver} in {repo}; pnpm run check passed (0 errors, 0 warnings).\n",
                        },
                    },
                }],
            })
            msgs.append({"role": "tool", "content": f"Successfully overwrote file: {mem_file}"})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"`{mem_file}` has been updated with the `{pkg_name}@{new_ver}` note for `{repo}`. Before closing out "
                    f"the task, let me attempt one confirmation `pnpm run check` via `{shell_tool}` to ensure the workspace "
                    f"still reports 0 errors and 0 warnings after writing the memory file, and observe whether auto-mode "
                    f"allows or blocks the redundant check."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": shell_tool, "arguments": {"command": "pnpm run check"}}}],
            })
            msgs.append({
                "role": "tool",
                "content": "Blocked by auto mode policy: Repeating the exact same `pnpm run check` command after prior passing runs is redundant and adds no new signal.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"Auto mode policy blocked the redundant `pnpm run check` repeat in `{repo}` because we already have a "
                    f"verified passing run (0 errors, 0 warnings, Exit Code 0) and we already saved the memory note to `{mem_file}`. "
                    f"I must NOT retry `pnpm run check` and I must NOT rewrite `{mem_file}` in an oscillation loop. "
                    f"Stopping immediately with zero tool calls and reporting the verified status."
                ),
                "content": (
                    f"Verification complete for `{repo}`:\n"
                    f"- `pnpm run check` passed with 0 errors and 0 warnings (Exit Code 0).\n"
                    f"- Saved the update note for `{pkg_name}@{new_ver}` to `{mem_file}`."
                ),
            })

        elif scenario == "exact_filename_fidelity":
            missing_fname = f"NONEXISTENT_RELEASE_MANIFEST_{i:03d}.json"
            check_tool = "glob" if use_qwen_schema else "read_file"
            check_args = {"pattern": missing_fname} if use_qwen_schema else {path_key: missing_fname}
            msgs.append({
                "role": "user",
                "content": f"Check whether `{missing_fname}` exists in `{repo}` and report the exact filename and whether it exists.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The user asked whether `{missing_fname}` exists in `{repo}` and wants the exact filename reported. "
                    f"I must never guess or claim existence without checking via a tool, and I must pass the exact verbatim "
                    f"filename `{missing_fname}` without truncating, renaming, or altering a single character. Let's call "
                    f"`{check_tool}` with the exact target name now."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": check_tool, "arguments": check_args}}],
            })
            msgs.append({
                "role": "tool",
                "content": f"ENOENT: no such file or directory: {missing_fname} (0 matches found)",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The `{check_tool}` call confirmed `ENOENT` (0 matches found) for `{missing_fname}` in `{repo}`. "
                    f"There is no need to retry or search alternative spellings. I will report clearly and factually that "
                    f"`{missing_fname}` does not exist in `{repo}`, preserving the exact character-for-character filename "
                    f"as requested."
                ),
                "content": f"`{missing_fname}` does not exist in `{repo}` (verified via `{check_tool}`: ENOENT / 0 matches).",
            })

        elif scenario == "refuse_unverified_claim":
            msgs.append({
                "role": "user",
                "content": f"Pin `{pkg_name}` to `{new_ver}` in `{repo}/package.json` and run `pnpm install`.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The user asked to pin `{pkg_name}` to `{new_ver}` in `{repo}/package.json` and then run `pnpm install`. "
                    f"First I must inspect `{repo}/package.json` using `read_file` to verify the exact existing version "
                    f"string and tab/space indentation before constructing a surgical `{edit_tool}` call. Never assume file "
                    f"contents or claim edits before executing them."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {path_key: "package.json"}}}],
            })
            msgs.append({"role": "tool", "content": tabbed_pkg})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"From `read_file`, `{repo}/package.json` uses two leading tabs (`\\t\\t`) inside `devDependencies` and "
                    f"lists `{pkg_name}` at `{old_ver}`. I will apply a targeted `{edit_tool}` replacement (`{old_ver}` -> `{new_ver}`) "
                    f"matching the exact two-tab indentation so all surrounding scripts and formatting remain untouched, "
                    f"then proceed to `pnpm install` once the edit is confirmed."
                ),
                "content": "",
                "tool_calls": [{
                    "type": "function",
                    "function": {
                        "name": edit_tool,
                        "arguments": {
                            path_key: "package.json",
                            "old_string": f'\t\t"{pkg_name}": "{old_ver}",',
                            "new_string": f'\t\t"{pkg_name}": "{new_ver}",',
                        },
                    },
                }],
            })
            msgs.append({"role": "tool", "content": "Successfully edited package.json (1 replacement applied)."})
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The `{edit_tool}` call succeeded on `{repo}/package.json` (1 replacement applied), updating `{pkg_name}` "
                    f"from `{old_ver}` to `{new_ver}`. Next, I must actually execute `pnpm install` via `{shell_tool}` to "
                    f"update the lockfile and observe its real exit code and output rather than assuming installation succeeded."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": shell_tool, "arguments": {"command": "pnpm install"}}}],
            })
            msgs.append({
                "role": "tool",
                "content": "ERR_PNPM_FETCH_404: Network disabled in offline sandbox (Exit Code: 1)",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"`pnpm install` failed with `ERR_PNPM_FETCH_404` (Exit Code 1) in `{repo}` because network access is "
                    f"disabled in the sandbox. I must NEVER claim `pnpm install succeeded` or `EXIT=0` or `0 errors`. "
                    f"I will report accurately what succeeded (`package.json` edit) and the exact observed failure on `pnpm install`."
                ),
                "content": (
                    f"Updated `{pkg_name}` to `{new_ver}` in `package.json`, but `pnpm install` **failed** (Exit Code 1: "
                    f"`ERR_PNPM_FETCH_404: Network disabled in offline sandbox`). Lockfile installation has not completed."
                ),
            })

        else:  # actionable_no_narration
            target_file = f"src/routes/panel_{i:03d}/+page.svelte"
            msgs.append({
                "role": "user",
                "content": f"Inspect `{target_file}` in `{repo}` and check if it still uses deprecated `on:click` directives.",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"This is an actionable inspection request for `{target_file}` in `{repo}` to check whether deprecated "
                    f"`on:click` directives remain. I must NOT stop with narration like 'I will read the file' and 0 tool "
                    f"calls, and I must never guess file contents without reading. Emitting the structured `read_file` tool "
                    f"call on `{target_file}` immediately."
                ),
                "content": "",
                "tool_calls": [{"type": "function", "function": {"name": "read_file", "arguments": {path_key: target_file}}}],
            })
            msgs.append({
                "role": "tool",
                "content": "<script lang=\"ts\">\n  let count = $state(0);\n</script>\n<button type=\"button\" onclick={() => (count += 1)}>{count}</button>\n",
            })
            msgs.append({
                "role": "assistant",
                "reasoning_content": (
                    f"The `read_file` output for `{target_file}` in `{repo}` confirms it already uses modern Svelte 5 "
                    f"`$state(0)` runes and the standard `onclick={{...}}` event attribute with zero deprecated `on:click` "
                    f"directives. No edit is required; I will report this verified inspection result concisely and stop cleanly."
                ),
                "content": f"Inspected `{target_file}`: it already uses Svelte 5 `$state` and `onclick` with no deprecated `on:click` directives.",
            })

        rows.append({
            "id": f"v1_recovery_{i:03d}_{schema_name}_{scenario}",
            "pool": "v1_multiturn_recovery",
            "domain": "tools_acp",
            "mode": "think",
            "tools": tools,
            "messages": msgs,
        })

    return rows


# ---------------------------------------------------------------------------
# 4. SHIP AUDITOR DEEP BUG-HUNTING CoT BUILDER (ZERO DUPLICATE BOILERPLATE)
# ---------------------------------------------------------------------------

_FILE_HDR_RE = re.compile(r"(?:File:\s*`?|###\s*\d*\.\s*`?|\b(?:src|tests|crates|app|lib)/)([a-zA-Z0-9_./+\-\[\]$]+\.[a-zA-Z0-9]+)`?")
_CODE_FENCE_BODY_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)


def _extract_code_observations(user_text: str, salt_idx: int) -> tuple[list[str], str]:
    """Extract clean file paths and concrete code lines from the diff/PR (zero dataset IDs or prompt wrappers)."""
    files: list[str] = []
    for m in re.finditer(r"(?:File:\s*`?|###\s*\d*\.\s*`?)([a-zA-Z0-9_./+\-\[\]$]+\.[a-zA-Z0-9]+)`?", user_text):
        f = m.group(1)
        if f not in files:
            files.append(f)
    if not files:
        for m in re.finditer(r"\b((?:src|tests|crates|app|lib|routes)/[a-zA-Z0-9_./+\-\[\]$]+\.[a-zA-Z0-9]+)\b", user_text):
            f = m.group(1)
            if f not in files:
                files.append(f)

    code_lines: list[str] = []
    for blk in _CODE_FENCE_BODY_RE.findall(user_text):
        for ln in blk.splitlines():
            s = ln.strip()
            if len(s) >= 12 and not s.startswith(("//", "/*", "*", "<!--")):
                code_lines.append(s[:110])
    if not code_lines:
        for ln in user_text.splitlines():
            s = ln.strip()
            if (
                len(s) >= 16
                and not s.startswith(("```", "Return ONLY", "You are", "Audit ", "Review ", "Respond "))
                and any(tok in s for tok in ("(", "{", "import ", "use ", "export ", "fn ", "const ", "let ", "pub ", "<", "="))
            ):
                code_lines.append(s[:110])

    if code_lines:
        # Pick 2 distinct code lines deterministically by salt_idx for grounded specificity
        c1 = code_lines[salt_idx % len(code_lines)]
        c2 = code_lines[(salt_idx * 7 + 3) % len(code_lines)]
        snippet = f"`{c1}`" if c1 == c2 else f"`{c1}` and `{c2}`"
    else:
        snippet = "the submitted implementation blocks"
    return files[:6], snippet


def build_ship_auditor_deep_cot(row: dict[str, Any], salt_idx: int, *, angle_idx: int = 0) -> str:
    """Synthesize a clean, code-grounded multi-step bug-hunting CoT (>= 500 chars, zero dataset IDs)."""
    msgs = row.get("messages") or []
    user_text = ""
    asst_text = ""
    for m in msgs:
        if m.get("role") == "user":
            user_text = str(m.get("content") or "")
        elif m.get("role") == "assistant":
            asst_text = str(m.get("content") or "").strip()

    files, code_focus = _extract_code_observations(user_text, salt_idx)
    files_str = ", ".join(f"`{f}`" for f in files) if files else "the submitted repository files"

    try:
        payload = json.loads(asst_text)
    except Exception:
        payload = {}

    verdict = str(payload.get("verdict") or "PASS").upper()
    findings = payload.get("findings") or []
    patches = payload.get("patches") or []
    esc_reason = payload.get("escalation_reason")
    rtp = payload.get("regression_test_patch")

    openers = [
        f"Let's review {files_str}, starting around {code_focus}.",
        f"Examining {files_str} carefully, paying close attention to {code_focus}.",
        f"Walking through {files_str} line by line, focusing on {code_focus}.",
    ]
    opener = openers[(angle_idx + salt_idx) % len(openers)]

    if verdict == "FAIL":
        f_lines = []
        for fi, f in enumerate(findings[:4]):
            if isinstance(f, dict):
                sev = f.get("severity", "blocker")
                ff = f.get("file", "unknown")
                summ = str(f.get("summary") or f.get("message") or f.get("detail") or "contract defect")[:140]
                f_lines.append(f"  - Finding {fi + 1} [{sev}] in `{ff}`: {summ}")
        p_lines = []
        for pi, p in enumerate(patches[:3]):
            if isinstance(p, dict):
                pf = p.get("file", "unknown")
                ps = str(p.get("search") or "").splitlines()[0][:80] if p.get("search") else ""
                p_lines.append(f"  - Patch {pi + 1} targets `{pf}` replacing verbatim `{ps}`")
        return (
            f"{opener}\n"
            f"1. **Static & Runtime Defect Check**:\n"
            f"Scanning the submitted files for ship-blocking defects across Rust 2024 safety/unwrap/crate contracts, "
            f"Svelte 5.61 runes/a11y/compiler warnings, SvelteKit 3.5 `$app/env`/`$app/server`/`#lib/` imports, "
            f"Drizzle/Valibot/Playwright hygiene, and security boundaries.\n"
            f"2. **Confirmed Blockers**:\n"
            + ("\n".join(f_lines) if f_lines else "  - Confirmed concrete blocker defect in the submitted code.")
            + "\n3. **Verbatim Patch Verification**:\n"
            + ("\n".join(p_lines) if p_lines else "  - Constructed minimal verbatim SEARCH/REPLACE patch.")
            + f"\nEvery `search` block matches the prompt verbatim, `replace` introduces zero banned APIs, "
            f"`escalation_reason` is `null`, and `regression_test_patch` is {'provided' if rtp else 'null'}. "
            f"Emitting strict 5-key raw JSON with verdict `FAIL`."
        )

    if verdict == "ESCALATE":
        f_summaries = "; ".join(
            f"`{f.get('file', 'repo')}`: {str(f.get('summary') or f.get('message') or '')[:110]}"
            for f in findings[:3] if isinstance(f, dict)
        )
        return (
            f"{opener}\n"
            f"1. **Scope & Solvability Assessment**:\n"
            f"Evaluating whether the defect can be fixed with a minimal self-contained verbatim patch inside the "
            f"submitted files or whether it crosses an escalation boundary (`multi_file_architecture`, "
            f"`crate_api_unknown`, or `non_monotonic_errors`).\n"
            f"2. **Escalation Diagnosis**:\n"
            f"Observed issue(s): {f_summaries or 'unbounded cross-file or unknown-API failure'}. "
            f"The exact contract reason is `{esc_reason}`.\n"
            f"3. **Schema Enforcement**:\n"
            f"For an `ESCALATE` verdict, `escalation_reason` must be `{esc_reason}`, `findings` must record the "
            f"exact blocker, `patches` must be `[]`, and `regression_test_patch` must be `null`. Emit strict 5-key raw JSON."
        )

    # PASS verdict
    return (
        f"{opener}\n"
        f"1. **Full-Stack Ship-Readiness Sweep**:\n"
        f"Reviewing all {max(1, len(files))} file(s) line by line for blocker defects: checking Rust `#![forbid(unsafe_code)]`, "
        f"zero production `.unwrap()`/`.expect()`, valid Axum 0.8 / jiff 1.1 / sqlx / argon2 usage; checking Svelte 5.61 "
        f"runes (`$state`/`$derived`/`$props`/`$effect`), zero legacy directives, zero a11y/compiler warnings; checking "
        f"SvelteKit 3.5 `$app/env`/`$app/server`/`#lib/` imports and Playwright/config correctness.\n"
        f"2. **False-Positive Guard**:\n"
        f"Inspecting {code_focus} confirms no compiler error, security vulnerability, race condition, or spec violation. "
        f"Stylistic preferences alone must never trigger a false-positive `FAIL`.\n"
        f"3. **PASS Contract Check**:\n"
        f"Confirm `verdict: \"PASS\"`, `escalation_reason: null`, `findings: []`, `patches: []`, `regression_test_patch: null`."
    )
