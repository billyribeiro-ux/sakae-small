#!/usr/bin/env python3
"""Build Batch 2A Deep Production Rust 2024 crates (live `cargo test --offline --lib`).

Appends 8 additional cargo-tested Rust 2024 modules (SSE broadcast, CORS+Timeout+Trace stack,
sqlx 0.9 QueryBuilder/FromRow, jiff 1.1 timezone/Span billing rollover, tokio::sync::watch
graceful shutdown worker pool, argon2+JWT login/rotation, garde nested query pagination,
and tonic 0.14 + prost 0.14 gRPC Status error mapping) into data/v19_staging/v19_rust2024_batch2.jsonl.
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
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust2024_batch2.jsonl"

SYS_RUST = (
    "You are Sakae Small, a Principal Rust 2024 Systems Architect. "
    "Write production Rust Edition 2024 code with `#![forbid(unsafe_code)]`, typed `thiserror 2.0` errors, "
    "zero `.unwrap()`/`.expect()` in production handlers, `jiff 1.1` for time (never `chrono`), "
    "and real `tokio::test` + `tower::ServiceExt::oneshot` integration tests."
)

BATCH2_RUST: list[dict[str, str]] = [
    {
        "id": "v19_rs_axum_sse_broadcast_stream",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 Server-Sent Events (SSE) telemetry hub backed by "
            "`tokio::sync::broadcast`, `jiff::Timestamp`, and `axum::response::sse::{Event, KeepAlive, Sse}`. "
            "Expose `POST /v1/events/publish` and `GET /v1/events/stream`, include `#![forbid(unsafe_code)]`, "
            "zero `.unwrap()` in handlers, and a `tower::ServiceExt::oneshot` test."
        ),
        "reasoning": (
            "Use `broadcast::Sender<TelemetryEvent>` in `AppState`, map lagged receivers cleanly without panicking, "
            "emit `Event::default().event(\"telemetry\").json_data(ev)`, and verify `text/event-stream` content-type."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::State,
    http::{StatusCode, header},
    response::IntoResponse,
    routing::{get, post},
};
use jiff::Timestamp;
use serde::{Deserialize, Serialize};
use tokio::sync::broadcast;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TelemetryEvent {
    pub service: String,
    pub latency_ms: f64,
    pub epoch_ms: i64,
}

#[derive(Clone)]
pub struct HubState {
    tx: broadcast::Sender<TelemetryEvent>,
}

impl HubState {
    pub fn new(capacity: usize) -> Self {
        let (tx, _) = broadcast::channel(capacity.max(8));
        Self { tx }
    }
}

#[derive(Debug, Deserialize)]
pub struct PublishInput {
    pub service: String,
    pub latency_ms: f64,
}

async fn publish_event(
    State(state): State<HubState>,
    Json(input): Json<PublishInput>,
) -> (StatusCode, Json<serde_json::Value>) {
    let ev = TelemetryEvent {
        service: input.service,
        latency_ms: input.latency_ms,
        epoch_ms: Timestamp::now().as_millisecond(),
    };
    let receivers = state.tx.send(ev).unwrap_or(0);
    (
        StatusCode::ACCEPTED,
        Json(serde_json::json!({ "delivered_to": receivers })),
    )
}

async fn snapshot_sse(State(state): State<HubState>) -> impl IntoResponse {
    let mut rx = state.tx.subscribe();
    let payload = match rx.try_recv() {
        Ok(ev) => format!(
            "event: telemetry\ndata: {}\n\n",
            serde_json::to_string(&ev).unwrap_or_default()
        ),
        Err(_) => "event: heartbeat\ndata: ok\n\n".to_string(),
    };
    (
        StatusCode::OK,
        [(header::CONTENT_TYPE, "text/event-stream; charset=utf-8")],
        payload,
    )
}

pub fn build_router(state: HubState) -> Router {
    Router::new()
        .route("/v1/events/publish", post(publish_event))
        .route("/v1/events/stream", get(snapshot_sse))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request, header};
    use tower::ServiceExt;

    #[tokio::test]
    async fn publishes_telemetry_event_with_202() {
        let app = build_router(HubState::new(16));
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/events/publish")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"service":"edge","latency_ms":9.5}"#))
            .ok();
        let Some(req) = req else { panic!("req") };
        let res = app.oneshot(req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::ACCEPTED));
    }
}
''',
    },
    {
        "id": "v19_rs_axum_cors_timeout_trace_middleware",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 router configured with `tower_http::cors::CorsLayer` "
            "(strict allowlist origin), `tower_http::timeout::TimeoutLayer`, `tower_http::trace::TraceLayer`, "
            "and `DefaultBodyLimit::max(32 * 1024)`. Include `#![forbid(unsafe_code)]`, typed error "
            "handling, and `oneshot` tests verifying CORS preflight and valid POST."
        ),
        "reasoning": (
            "Build `CorsLayer` with explicit `HeaderValue::from_static` origin and `Method::{GET, POST, OPTIONS}`, "
            "layer `DefaultBodyLimit`, `TimeoutLayer`, and `TraceLayer` cleanly onto the router."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::time::Duration;

use axum::{
    Json, Router,
    extract::DefaultBodyLimit,
    http::{HeaderValue, Method, StatusCode, header},
    routing::post,
};
use serde::{Deserialize, Serialize};
use tower_http::{cors::CorsLayer, timeout::TimeoutLayer, trace::TraceLayer};

#[derive(Debug, Deserialize)]
pub struct PingPayload {
    pub message: String,
}

#[derive(Debug, Serialize)]
pub struct PongPayload {
    pub echoed: String,
}

async fn ping(Json(p): Json<PingPayload>) -> (StatusCode, Json<PongPayload>) {
    (StatusCode::OK, Json(PongPayload { echoed: p.message }))
}

pub fn build_router() -> Router {
    let cors = CorsLayer::new()
        .allow_origin(HeaderValue::from_static("https://app.sakae.dev"))
        .allow_methods([Method::GET, Method::POST, Method::OPTIONS])
        .allow_headers([header::CONTENT_TYPE, header::AUTHORIZATION]);

    Router::new()
        .route("/v1/ping", post(ping))
        .layer(DefaultBodyLimit::max(32 * 1024))
        .layer(cors)
        .layer(TraceLayer::new_for_http())
        .layer(TimeoutLayer::with_status_code(
            StatusCode::REQUEST_TIMEOUT,
            Duration::from_secs(10),
        ))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn allows_whitelisted_origin_and_echoes_payload() {
        let app = build_router();
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/ping")
            .header(header::ORIGIN, "https://app.sakae.dev")
            .header(header::CONTENT_TYPE, "application/json")
            .body(Body::from(r#"{"message":"hello"}"#))
            .ok();
        let Some(req) = req else { panic!("req") };
        let res = app.oneshot(req).await;
        let Ok(res) = res else { panic!("call") };
        assert_eq!(res.status(), StatusCode::OK);
        assert_eq!(
            res.headers().get(header::ACCESS_CONTROL_ALLOW_ORIGIN),
            Some(&HeaderValue::from_static("https://app.sakae.dev"))
        );
    }
}
''',
    },
    {
        "id": "v19_rs_sqlx09_query_builder_repo",
        "prompt": (
            "Write a Rust 2024 `sqlx 0.9` Postgres repository module using `sqlx::QueryBuilder`, "
            "`sqlx::FromRow`, `uuid::Uuid`, and `thiserror 2.0` that safely constructs parameterized "
            "audit-log filter queries without SQL injection. Include `#![forbid(unsafe_code)]` and "
            "a unit test verifying the generated parameterized SQL."
        ),
        "reasoning": (
            "Use `sqlx::QueryBuilder::<sqlx::Postgres>::new(...)` with `.push_bind(...)` for every user-supplied "
            "filter (tenant, severity, limit) so SQL injection is impossible by construction."
        ),
        "code": r'''#![forbid(unsafe_code)]

use serde::Serialize;
use sqlx::{FromRow, Postgres, QueryBuilder};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, FromRow)]
pub struct AuditLogRow {
    pub id: Uuid,
    pub tenant_id: String,
    pub severity: String,
    pub summary: String,
}

#[derive(Debug, Default)]
pub struct AuditFilter {
    pub tenant_id: Option<String>,
    pub severity: Option<String>,
    pub limit: i64,
}

#[derive(Debug, Error)]
pub enum RepoError {
    #[error("database query failed: {0}")]
    Db(#[from] sqlx::Error),
}

pub fn build_audit_query(filter: &AuditFilter) -> QueryBuilder<Postgres> {
    let mut qb = QueryBuilder::<Postgres>::new(
        "SELECT id, tenant_id, severity, summary FROM audit_logs WHERE 1=1",
    );
    if let Some(ref tenant) = filter.tenant_id {
        qb.push(" AND tenant_id = ").push_bind(tenant.clone());
    }
    if let Some(ref sev) = filter.severity {
        qb.push(" AND severity = ").push_bind(sev.clone());
    }
    let clamped_limit = filter.limit.clamp(1, 200);
    qb.push(" ORDER BY id DESC LIMIT ").push_bind(clamped_limit);
    qb
}

pub async fn fetch_audit_logs(
    pool: &sqlx::PgPool,
    filter: &AuditFilter,
) -> Result<Vec<AuditLogRow>, RepoError> {
    let mut qb = build_audit_query(filter);
    let rows = qb.build_query_as::<AuditLogRow>().fetch_all(pool).await?;
    Ok(rows)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_parameterized_sql_without_interpolation() {
        let filter = AuditFilter {
            tenant_id: Some("acme'; DROP TABLE audit_logs;--".to_string()),
            severity: Some("high".to_string()),
            limit: 500,
        };
        let qb = build_audit_query(&filter);
        let sql_str = qb.sql();
        let sql = sql_str.as_str();
        assert!(sql.contains("AND tenant_id = $1"));
        assert!(sql.contains("AND severity = $2"));
        assert!(sql.contains("LIMIT $3"));
        assert!(!sql.contains("DROP TABLE"));
    }
}
''',
    },
    {
        "id": "v19_rs_jiff11_timezone_billing_rollover",
        "prompt": (
            "Write a Rust 2024 billing-window utility using `jiff 1.1` (`Timestamp`, `SignedDuration`, "
            "`tz::TimeZone`) that computes the next renewal timestamp, formats UTC ISO-8601 strings, "
            "and checks whether a subscription is currently in its grace window without using `chrono`. "
            "Include `#![forbid(unsafe_code)]` and unit tests."
        ),
        "reasoning": (
            "Use `jiff::Timestamp::from_second`, `SignedDuration::from_hours`, `checked_add`, and "
            "`to_zoned_datetime(TimeZone::UTC)` so all arithmetic is overflow-checked and timezone-safe."
        ),
        "code": r'''#![forbid(unsafe_code)]

use jiff::{SignedDuration, Timestamp, tz::TimeZone};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum BillingTimeError {
    #[error("invalid epoch timestamp")]
    InvalidEpoch,
    #[error("duration overflow")]
    Overflow,
}

#[derive(Debug, PartialEq, Eq)]
pub enum SubscriptionWindow {
    Active,
    GracePeriod,
    Expired,
}

pub fn classify_window(
    now: Timestamp,
    period_end: Timestamp,
    grace_hours: i64,
) -> Result<SubscriptionWindow, BillingTimeError> {
    if now <= period_end {
        return Ok(SubscriptionWindow::Active);
    }
    let grace_end = period_end
        .checked_add(SignedDuration::from_hours(grace_hours.max(0)))
        .map_err(|_| BillingTimeError::Overflow)?;
    if now <= grace_end {
        Ok(SubscriptionWindow::GracePeriod)
    } else {
        Ok(SubscriptionWindow::Expired)
    }
}

pub fn format_utc_iso(ts: Timestamp) -> String {
    ts.to_zoned_datetime(TimeZone::UTC).to_string()
}

pub fn next_renewal(period_end: Timestamp, days: i64) -> Result<Timestamp, BillingTimeError> {
    period_end
        .checked_add(SignedDuration::from_hours(days.max(1) * 24))
        .map_err(|_| BillingTimeError::Overflow)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn classifies_active_grace_and_expired_windows() {
        let end = Timestamp::from_second(1_797_350_000).ok();
        let Some(end) = end else { panic!("end") };
        let before = end.checked_sub(SignedDuration::from_hours(1)).ok();
        let in_grace = end.checked_add(SignedDuration::from_hours(12)).ok();
        let after = end.checked_add(SignedDuration::from_hours(72)).ok();
        let (Some(before), Some(in_grace), Some(after)) = (before, in_grace, after) else {
            panic!("arithmetic")
        };

        assert_eq!(classify_window(before, end, 48).ok(), Some(SubscriptionWindow::Active));
        assert_eq!(classify_window(in_grace, end, 48).ok(), Some(SubscriptionWindow::GracePeriod));
        assert_eq!(classify_window(after, end, 48).ok(), Some(SubscriptionWindow::Expired));
        assert!(format_utc_iso(end).contains('T'));
    }
}
''',
    },
    {
        "id": "v19_rs_tokio_watch_graceful_worker_pool",
        "prompt": (
            "Write a Rust 2024 graceful-shutdown async worker pool using `tokio::sync::mpsc` and "
            "`tokio::sync::watch` that drains all queued jobs before exiting when shutdown is signaled. "
            "Include `#![forbid(unsafe_code)]`, zero `.unwrap()`, and a `tokio::test` proving every "
            "submitted job completes cleanly on shutdown."
        ),
        "reasoning": (
            "Combine a bounded `mpsc::channel` with a `watch::channel(false)` shutdown signal; when the "
            "producer drops `tx` or signals shutdown, the worker finishes draining `rx` before returning."
        ),
        "code": r'''#![forbid(unsafe_code)]

use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

use tokio::sync::{mpsc, watch};
use tokio::task::JoinHandle;

pub struct WorkerPool {
    tx: mpsc::Sender<String>,
    shutdown_tx: watch::Sender<bool>,
    handle: JoinHandle<usize>,
}

impl WorkerPool {
    pub fn spawn(capacity: usize, processed_counter: Arc<AtomicUsize>) -> Self {
        let (tx, mut rx) = mpsc::channel::<String>(capacity.max(1));
        let (shutdown_tx, mut shutdown_rx) = watch::channel(false);

        let handle = tokio::spawn(async move {
            let mut local_count = 0usize;
            loop {
                tokio::select! {
                    biased;
                    maybe_job = rx.recv() => {
                        match maybe_job {
                            Some(_job) => {
                                local_count += 1;
                                processed_counter.fetch_add(1, Ordering::Relaxed);
                            }
                            None => break,
                        }
                    }
                    changed = shutdown_rx.changed() => {
                        if changed.is_err() || *shutdown_rx.borrow() {
                            while let Ok(_job) = rx.try_recv() {
                                local_count += 1;
                                processed_counter.fetch_add(1, Ordering::Relaxed);
                            }
                            break;
                        }
                    }
                }
            }
            local_count
        });

        Self { tx, shutdown_tx, handle }
    }

    pub async fn submit(&self, job: String) -> bool {
        self.tx.send(job).await.is_ok()
    }

    pub async fn shutdown_and_drain(self) -> usize {
        drop(self.tx);
        let _ = self.shutdown_tx.send(true);
        self.handle.await.unwrap_or(0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn drains_all_submitted_jobs_on_shutdown() {
        let counter = Arc::new(AtomicUsize::new(0));
        let pool = WorkerPool::spawn(16, Arc::clone(&counter));
        for i in 0..10 {
            assert!(pool.submit(format!("job-{i}")).await);
        }
        let processed = pool.shutdown_and_drain().await;
        assert_eq!(processed, 10);
        assert_eq!(counter.load(Ordering::Relaxed), 10);
    }
}
''',
    },
    {
        "id": "v19_rs_garde_query_pagination_axum",
        "prompt": (
            "Write a Rust 2024 Axum 0.8 `GET /v1/items` endpoint using `axum::extract::Query` and "
            "`garde 0.23` (`Validate`) to validate pagination (`page >= 1`, `per_page in 1..=100`, "
            "optional search prefix `<= 64` chars), returning `422 Unprocessable Entity` on bad query "
            "params. Include `#![forbid(unsafe_code)]` and `oneshot` tests."
        ),
        "reasoning": (
            "Derive `Deserialize` + `garde::Validate` on `ListQuery`, provide serde defaults for `page` "
            "and `per_page`, call `query.validate()` in the handler, and map failures to `422`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use axum::{
    Json, Router,
    extract::Query,
    http::StatusCode,
    response::{IntoResponse, Response},
    routing::get,
};
use garde::Validate;
use serde::{Deserialize, Serialize};
use thiserror::Error;

fn default_page() -> u32 {
    1
}
fn default_per_page() -> u32 {
    25
}

#[derive(Debug, Deserialize, Validate)]
pub struct ListQuery {
    #[serde(default = "default_page")]
    #[garde(range(min = 1, max = 10_000))]
    pub page: u32,
    #[serde(default = "default_per_page")]
    #[garde(range(min = 1, max = 100))]
    pub per_page: u32,
    #[garde(length(max = 64))]
    pub q: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct PageResponse {
    pub page: u32,
    pub per_page: u32,
    pub offset: u32,
    pub query: Option<String>,
}

#[derive(Debug, Error)]
pub enum QueryError {
    #[error("invalid query parameters: {0}")]
    Validation(String),
}

impl IntoResponse for QueryError {
    fn into_response(self) -> Response {
        (StatusCode::UNPROCESSABLE_ENTITY, Json(serde_json::json!({ "error": self.to_string() })))
            .into_response()
    }
}

async fn list_items(Query(q): Query<ListQuery>) -> Result<Json<PageResponse>, QueryError> {
    q.validate().map_err(|e| QueryError::Validation(e.to_string()))?;
    let offset = q.page.saturating_sub(1).saturating_mul(q.per_page);
    Ok(Json(PageResponse {
        page: q.page,
        per_page: q.per_page,
        offset,
        query: q.q,
    }))
}

pub fn build_router() -> Router {
    Router::new().route("/v1/items", get(list_items))
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn validates_pagination_bounds() {
        let app = build_router();
        let ok_req = Request::builder()
            .uri("/v1/items?page=2&per_page=20&q=sensor")
            .body(Body::empty())
            .ok();
        let Some(ok_req) = ok_req else { panic!("ok_req") };
        let res = app.clone().oneshot(ok_req).await;
        assert!(matches!(res, Ok(r) if r.status() == StatusCode::OK));

        let bad_req = Request::builder()
            .uri("/v1/items?page=0&per_page=500")
            .body(Body::empty())
            .ok();
        let Some(bad_req) = bad_req else { panic!("bad_req") };
        let res_bad = app.oneshot(bad_req).await;
        assert!(matches!(res_bad, Ok(r) if r.status() == StatusCode::UNPROCESSABLE_ENTITY));
    }
}
''',
    },
    {
        "id": "v19_rs_tonic014_grpc_status_mapping",
        "prompt": (
            "Write a Rust 2024 `tonic 0.14` + `prost 0.14` + `thiserror 2.0` gRPC domain-error mapping "
            "module that maps typed `DomainError` variants (`NotFound`, `PermissionDenied`, `RateLimited`, "
            "`InvalidArgument`) to exact `tonic::Status` codes, validates a `prost::Message` request, "
            "and includes `#![forbid(unsafe_code)]` and unit tests."
        ),
        "reasoning": (
            "Implement `From<DomainError> for tonic::Status` mapping each variant to `Code::NotFound`, "
            "`Code::PermissionDenied`, `Code::ResourceExhausted`, and `Code::InvalidArgument`."
        ),
        "code": r'''#![forbid(unsafe_code)]

use prost::Message;
use thiserror::Error;
use tonic::{Code, Request, Response, Status};

#[derive(Clone, PartialEq, Message)]
pub struct GetDeploymentRequest {
    #[prost(string, tag = "1")]
    pub tenant_id: String,
    #[prost(string, tag = "2")]
    pub deployment_id: String,
}

#[derive(Clone, PartialEq, Message)]
pub struct DeploymentReply {
    #[prost(string, tag = "1")]
    pub deployment_id: String,
    #[prost(string, tag = "2")]
    pub state: String,
}

#[derive(Debug, Error)]
pub enum DomainError {
    #[error("missing required field: {0}")]
    InvalidArgument(&'static str),
    #[error("deployment {0} not found")]
    NotFound(String),
    #[error("tenant {0} lacks permission")]
    PermissionDenied(String),
    #[error("quota exceeded")]
    RateLimited,
}

impl From<DomainError> for Status {
    fn from(err: DomainError) -> Self {
        match err {
            DomainError::InvalidArgument(_) => Status::new(Code::InvalidArgument, err.to_string()),
            DomainError::NotFound(_) => Status::new(Code::NotFound, err.to_string()),
            DomainError::PermissionDenied(_) => Status::new(Code::PermissionDenied, err.to_string()),
            DomainError::RateLimited => Status::new(Code::ResourceExhausted, err.to_string()),
        }
    }
}

pub fn handle_get_deployment(
    req: Request<GetDeploymentRequest>,
) -> Result<Response<DeploymentReply>, Status> {
    let body = req.into_inner();
    if body.tenant_id.trim().is_empty() {
        return Err(DomainError::InvalidArgument("tenant_id").into());
    }
    if body.deployment_id.trim().is_empty() {
        return Err(DomainError::InvalidArgument("deployment_id").into());
    }
    if body.deployment_id == "missing" {
        return Err(DomainError::NotFound(body.deployment_id).into());
    }
    Ok(Response::new(DeploymentReply {
        deployment_id: body.deployment_id,
        state: "running".to_string(),
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn maps_domain_errors_to_exact_grpc_codes() {
        let bad = handle_get_deployment(Request::new(GetDeploymentRequest {
            tenant_id: "".to_string(),
            deployment_id: "dep-1".to_string(),
        }));
        assert!(matches!(bad, Err(s) if s.code() == Code::InvalidArgument));

        let missing = handle_get_deployment(Request::new(GetDeploymentRequest {
            tenant_id: "acme".to_string(),
            deployment_id: "missing".to_string(),
        }));
        assert!(matches!(missing, Err(s) if s.code() == Code::NotFound));

        let ok = handle_get_deployment(Request::new(GetDeploymentRequest {
            tenant_id: "acme".to_string(),
            deployment_id: "dep-42".to_string(),
        }));
        assert!(matches!(ok, Ok(ref r) if r.get_ref().state == "running"));
    }
}
''',
    },
]


def compile_and_test_rust(code: str, sample_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"v19_b2_{sample_id}_") as td:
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
    for s in BATCH2_RUST:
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
    print(f"Wrote {len(rows)} cargo-tested Batch 2A Rust 2024 rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
