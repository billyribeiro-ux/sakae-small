use std::{sync::Arc, time::Duration};

use axum::{
    Json, Router,
    extract::{FromRequestParts, OptionalFromRequestParts, Path, State},
    http::{StatusCode, request::Parts},
    response::{IntoResponse, Response},
    routing::{get, post},
};
use dashmap::DashMap;
use serde::{Deserialize, Serialize};
use thiserror::Error;
use tower_http::{
    csrf::CsrfLayer,
    timeout::{RequestBodyDeadlineLayer, ResponseBodyDeadlineLayer},
    trace::TraceLayer,
};
use uuid::Uuid;

use crate::time_validation::now_utc_iso;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct IncidentRecord {
    pub id: String,
    pub service: String,
    pub severity: String,
    pub created_at: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CreateIncidentInput {
    pub service: String,
    pub severity: String,
}

#[derive(Debug, Clone, Default)]
pub struct AppState {
    pub records: Arc<DashMap<String, IncidentRecord>>,
}

#[derive(Debug, Error)]
pub enum ApiError {
    #[error("missing required x-tenant-id header")]
    MissingTenant,
    #[error("validation failed: {0}")]
    Validation(String),
    #[error("incident not found: {0}")]
    NotFound(String),
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let status = match &self {
            Self::MissingTenant => StatusCode::UNAUTHORIZED,
            Self::Validation(_) => StatusCode::UNPROCESSABLE_ENTITY,
            Self::NotFound(_) => StatusCode::NOT_FOUND,
        };
        (status, Json(serde_json::json!({ "error": self.to_string() }))).into_response()
    }
}

/// Axum 0.8 native RPITIT extractor (zero `#[async_trait]`).
#[derive(Debug, Clone)]
pub struct TenantHeader(pub String);

impl<S: Send + Sync> FromRequestParts<S> for TenantHeader {
    type Rejection = ApiError;

    async fn from_request_parts(parts: &mut Parts, _state: &S) -> Result<Self, Self::Rejection> {
        let raw = parts
            .headers
            .get("x-tenant-id")
            .and_then(|v| v.to_str().ok())
            .map(str::trim)
            .filter(|v| !v.is_empty())
            .ok_or(ApiError::MissingTenant)?;
        Ok(Self(raw.to_owned()))
    }
}

/// Axum 0.8 `OptionalFromRequestParts` extractor for optional correlation IDs.
#[derive(Debug, Clone)]
pub struct CorrelationId(pub String);

impl<S: Send + Sync> OptionalFromRequestParts<S> for CorrelationId {
    type Rejection = ApiError;

    async fn from_request_parts(
        parts: &mut Parts,
        _state: &S,
    ) -> Result<Option<Self>, Self::Rejection> {
        let value = parts
            .headers
            .get("x-correlation-id")
            .and_then(|v| v.to_str().ok())
            .map(str::trim)
            .filter(|v| !v.is_empty())
            .map(|v| Self(v.to_owned()));
        Ok(value)
    }
}

async fn health() -> impl IntoResponse {
    (
        StatusCode::OK,
        Json(serde_json::json!({
            "status": "ok",
            "timestamp": now_utc_iso(),
        })),
    )
}

async fn create_incident(
    TenantHeader(tenant): TenantHeader,
    corr: Option<CorrelationId>,
    State(state): State<AppState>,
    Json(payload): Json<CreateIncidentInput>,
) -> Result<impl IntoResponse, ApiError> {
    let service = payload.service.trim();
    if service.is_empty() {
        return Err(ApiError::Validation("service must not be empty".to_owned()));
    }
    let severity = payload.severity.trim().to_ascii_lowercase();
    if !matches!(severity.as_str(), "sev1" | "sev2" | "sev3") {
        return Err(ApiError::Validation(
            "severity must be sev1, sev2, or sev3".to_owned(),
        ));
    }
    let id = Uuid::now_v7().to_string();
    let rec = IncidentRecord {
        id: id.clone(),
        service: format!("{tenant}:{service}"),
        severity,
        created_at: now_utc_iso(),
    };
    state.records.insert(id, rec.clone());
    tracing::info!(
        tenant = %tenant,
        correlation_id = corr.as_ref().map(|c| c.0.as_str()).unwrap_or("none"),
        incident_id = %rec.id,
        "incident created"
    );
    Ok((StatusCode::CREATED, Json(rec)))
}

/// Axum 0.8 `{id}` path syntax (replaces legacy `:id`).
async fn get_incident(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<impl IntoResponse, ApiError> {
    let rec = state
        .records
        .get(&id)
        .map(|entry| entry.value().clone())
        .ok_or(ApiError::NotFound(id))?;
    Ok((StatusCode::OK, Json(rec)))
}

/// Axum 0.8 `{*rest}` wildcard syntax.
async fn wildcard_diagnostics(Path(rest): Path<String>) -> impl IntoResponse {
    (StatusCode::OK, Json(serde_json::json!({ "scope": rest })))
}

pub fn build_router(state: AppState) -> Router {
    Router::new()
        .route("/api/health", get(health))
        .route("/api/incidents", post(create_incident))
        .route("/api/incidents/{id}", get(get_incident))
        .route("/api/diagnostics/{*rest}", get(wildcard_diagnostics))
        .with_state(state)
        .layer(CsrfLayer::new())
        .layer(RequestBodyDeadlineLayer::new(Duration::from_secs(10)))
        .layer(ResponseBodyDeadlineLayer::new(Duration::from_secs(15)))
        .layer(TraceLayer::new_for_http())
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use http::{Method, Request};
    use tower::ServiceExt;

    #[tokio::test]
    async fn health_and_incident_lifecycle_oneshot() -> Result<(), Box<dyn std::error::Error>> {
        let state = AppState::default();
        let app = build_router(state);

        let health_res = app
            .clone()
            .oneshot(Request::builder().uri("/api/health").body(Body::empty())?)
            .await?;
        assert_eq!(health_res.status(), StatusCode::OK);

        let create_req = Request::builder()
            .method(Method::POST)
            .uri("/api/incidents")
            .header("content-type", "application/json")
            .header("x-tenant-id", "acme")
            .header("x-correlation-id", "corr-42")
            .body(Body::from(r#"{"service":"edge-gateway","severity":"sev1"}"#))?;
        let create_res = app.clone().oneshot(create_req).await?;
        assert_eq!(create_res.status(), StatusCode::CREATED);

        let body_bytes = axum::body::to_bytes(create_res.into_body(), 1024 * 64).await?;
        let created: IncidentRecord = serde_json::from_slice(&body_bytes)?;
        assert_eq!(created.service, "acme:edge-gateway");

        let get_req = Request::builder()
            .uri(format!("/api/incidents/{}", created.id))
            .body(Body::empty())?;
        let get_res = app.clone().oneshot(get_req).await?;
        assert_eq!(get_res.status(), StatusCode::OK);

        let wild_req = Request::builder()
            .uri("/api/diagnostics/regions/us-west/latency")
            .body(Body::empty())?;
        let wild_res = app.oneshot(wild_req).await?;
        assert_eq!(wild_res.status(), StatusCode::OK);
        Ok(())
    }

    #[tokio::test]
    async fn concurrent_incident_writes_and_missing_tenant_rejection()
    -> Result<(), Box<dyn std::error::Error>> {
        let state = AppState::default();
        let app = build_router(state.clone());

        let unauth = app
            .clone()
            .oneshot(
                Request::builder()
                    .method(Method::POST)
                    .uri("/api/incidents")
                    .header("content-type", "application/json")
                    .body(Body::from(r#"{"service":"billing","severity":"sev2"}"#))?,
            )
            .await?;
        assert_eq!(unauth.status(), StatusCode::UNAUTHORIZED);

        let mut handles = Vec::new();
        for idx in 0..12usize {
            let app_clone = app.clone();
            handles.push(tokio::spawn(async move {
                let req = Request::builder()
                    .method(Method::POST)
                    .uri("/api/incidents")
                    .header("content-type", "application/json")
                    .header("x-tenant-id", format!("t{idx}"))
                    .body(Body::from(format!(
                        r#"{{"service":"svc-{idx}","severity":"sev3"}}"#
                    )))
                    .map_err(|e| e.to_string())?;
                let Ok(res) = app_clone.oneshot(req).await;
                Ok::<StatusCode, String>(res.status())
            }));
        }
        for h in handles {
            let status = h.await.map_err(|e| e.to_string())??;
            assert_eq!(status, StatusCode::CREATED);
        }
        assert_eq!(state.records.len(), 12);
        Ok(())
    }
}
