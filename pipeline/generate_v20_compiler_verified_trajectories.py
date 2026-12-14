#!/usr/bin/env python3
"""Real-Compiler-Executed Trajectory Generator for Sakae Small release_v20.

Executes REAL `cargo clippy --all-targets --offline -- -D warnings`, REAL `cargo test --offline`,
REAL `svelte-check --tsconfig ./tsconfig.json`, and REAL `vite build` on every generated Rust/Axum
and Svelte 5/Vite workspace. Zero mocked or hallucinated compiler outputs.

Writes:
  - data/release_v20_generated/sft_train_v20.jsonl
  - data/release_v20_generated/sft_valid_v20.jsonl
  - data/release_v20_generated/divpo_train_v20.jsonl
  - data/release_v20_generated/V20_COMPILER_VERIFICATION_RECEIPTS.json
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v20_domain_specs import (  # noqa: E402
    FORGE_ACP_TOOLS,
    TRAIN_DOMAINS,
    VALID_DOMAINS,
    DomainSpec,
    forge_acp_system_prompt,
)
from v20_sab_and_honesty_generators import (  # noqa: E402
    build_sab_calibration_rows,
    build_tools_none_honesty_rows,
)

CACHE_ROOT = Path("/tmp/v20_compiler_cache")
RUST_TARGET_07 = CACHE_ROOT / "rust_target_07"
RUST_TARGET_08 = CACHE_ROOT / "rust_target_08"
SVELTE_NODE_MODULES = CACHE_ROOT / "svelte5_vite8_test" / "node_modules"

OUT_DIR = Path("/Users/billyribeiro/sakae-small/data/release_v20_generated")

# Thread-local worker target dirs so parallel cargo builds never contend on target lock
_TLS = threading.local()
_WORKER_COUNTER = 0
_WORKER_LOCK = threading.Lock()


def _get_worker_id() -> int:
    global _WORKER_COUNTER
    wid = getattr(_TLS, "wid", None)
    if wid is None:
        with _WORKER_LOCK:
            _WORKER_COUNTER += 1
            wid = _WORKER_COUNTER
        _TLS.wid = wid
    return wid


def _get_worker_rust_target(axum_ver: str) -> Path:
    wid = _get_worker_id()
    key = f"rust_target_{axum_ver.replace('.', '')}_w{wid}"
    dst = CACHE_ROOT / "workers" / key
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        src = RUST_TARGET_07 if axum_ver == "0.7" else RUST_TARGET_08
        if not src.exists():
            raise RuntimeError(f"Missing warmed rust target cache at {src}")
        # APFS copy-on-write clone on macOS (instant, near-zero extra disk)
        r = subprocess.run(["cp", "-Rc", str(src), str(dst)], capture_output=True, text=True)
        if r.returncode != 0:
            shutil.copytree(src, dst)
    return dst


def _number_lines(content: str) -> str:
    return "\n".join(f"{i}| {line}" for i, line in enumerate(content.splitlines(), start=1))


def _trim_output(stdout: str, stderr: str, max_chars: int = 1800) -> str:
    combined = (stdout.strip() + ("\n" if stdout.strip() and stderr.strip() else "") + stderr.strip()).strip()
    if len(combined) > max_chars:
        return combined[: max_chars // 2] + "\n... [truncated] ...\n" + combined[-(max_chars // 2) :]
    return combined


def _sanitize_paths(text: str, temp_root: Path, virtual_ws: str) -> str:
    s = text.replace(str(temp_root), virtual_ws)
    s = s.replace(str(temp_root.resolve()), virtual_ws)
    return s


def _run_rust_cmd(api_dir: Path, axum_ver: str, args: list[str], virtual_ws: str, temp_root: Path) -> tuple[int, str]:
    target_dir = _get_worker_rust_target(axum_ver)
    # Clear only this crate's own fingerprint (never dependencies!) so every run genuinely compiles current src/
    cargo_toml_txt = (api_dir / "Cargo.toml").read_text(encoding="utf-8")
    m_name = re.search(r'^name\s*=\s*"([^"]+)"', cargo_toml_txt, re.M)
    if m_name:
        cname = m_name.group(1)
        fp_dir = target_dir / "debug" / ".fingerprint"
        if fp_dir.is_dir():
            for child in fp_dir.glob(f"{cname}-*"):
                shutil.rmtree(child, ignore_errors=True)
        deps_dir = target_dir / "debug" / "deps"
        if deps_dir.is_dir():
            for child in deps_dir.glob(f"{cname.replace('-', '_')}*"):
                if child.is_file():
                    child.unlink(missing_ok=True)
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str(target_dir)
    env["CARGO_BUILD_BUILD_DIR"] = str(target_dir)
    env["CARGO_TERM_COLOR"] = "never"
    cmd = ["cargo", args[0], "--offline", *args[1:]]
    res = subprocess.run(
        cmd,
        cwd=api_dir,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    cleaned_stderr = "\n".join(
        ln for ln in res.stderr.splitlines() if "Blocking waiting for file lock" not in ln
    )
    out = _sanitize_paths(_trim_output(res.stdout, cleaned_stderr), temp_root, virtual_ws)
    return res.returncode, f"exit_code: {res.returncode}\n{out}" if out else f"exit_code: {res.returncode}"


def _run_svelte_cmd(web_dir: Path, cmd: list[str], virtual_ws: str, temp_root: Path) -> tuple[int, str]:
    nm = web_dir / "node_modules"
    if not nm.exists():
        nm.symlink_to(SVELTE_NODE_MODULES)
    env = os.environ.copy()
    env["NO_COLOR"] = "1"
    env["FORCE_COLOR"] = "0"
    res = subprocess.run(
        cmd,
        cwd=web_dir,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    out = _sanitize_paths(_trim_output(res.stdout, res.stderr), temp_root, virtual_ws)
    return res.returncode, f"exit_code: {res.returncode}\n{out}" if out else f"exit_code: {res.returncode}"


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def _apply_edit(root: Path, rel: str, search: str, replace: str) -> str:
    p = root / rel
    raw = p.read_text(encoding="utf-8")
    cnt = raw.count(search)
    if cnt != 1:
        raise RuntimeError(f"edit_file search count={cnt} != 1 in {rel!r}")
    if search == replace:
        raise RuntimeError(f"no-op edit_file in {rel!r}")
    updated = raw.replace(search, replace, 1)
    p.write_text(updated, encoding="utf-8")
    now = time.time() + 2.0
    os.utime(p, (now, now))
    return updated


# ---------------------------------------------------------------------------
# Rust Axum 0.7 / 0.8 File Builders (4 distinct architectures, 0 prod unwrap/expect)
# ---------------------------------------------------------------------------

def make_rust_files(dom: DomainSpec, arch: int) -> dict[str, str]:
    """Build compiler-clean Rust Edition 2024 + Axum 0.7/0.8 files for `arch` in 0..3."""
    tower_ver = "0.4" if dom.axum_ver == "0.7" else "0.5"
    cargo_toml = (
        f'[package]\n'
        f'name = "{dom.crate_name}"\n'
        f'version = "0.1.0"\n'
        f'edition = "2024"\n\n'
        f'[dependencies]\n'
        f'axum = "{dom.axum_ver}"\n'
        f'tokio = {{ version = "1", features = ["full"] }}\n'
        f'serde = {{ version = "1", features = ["derive"] }}\n'
        f'serde_json = "1"\n\n'
        f'[dev-dependencies]\n'
        f'tower = {{ version = "{tower_ver}", features = ["util"] }}\n'
        f'http-body-util = "0.1"\n'
    )

    if arch == 0:
        # Architecture 0: Single-file main.rs with AppState, health, GET list, POST create, tower::oneshot tests
        main_rs = f'''use axum::{{
    extract::State,
    http::StatusCode,
    response::IntoResponse,
    routing::get,
    Json, Router,
}};
use serde::{{Deserialize, Serialize}};
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
struct {dom.entity} {{
    id: u64,
    {dom.str_field_a}: String,
    {dom.str_field_b}: String,
    {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
struct {dom.new_entity} {{
    {dom.str_field_a}: String,
    {dom.str_field_b}: String,
    {dom.num_field}: i64,
}}

#[derive(Debug, Serialize)]
struct HealthBody {{
    status: &'static str,
}}

#[derive(Debug, Serialize)]
struct ErrorBody {{
    error: String,
}}

#[derive(Clone, Default)]
struct AppState {{
    items: Arc<Mutex<Vec<{dom.entity}>>>,
}}

fn build_router(state: AppState) -> Router {{
    Router::new()
        .route("/health", get(health_check))
        .route("{dom.route_path}", get(list_{dom.plural}).post(create_{dom.slug}))
        .with_state(state)
}}

async fn health_check() -> (StatusCode, Json<HealthBody>) {{
    (StatusCode::OK, Json(HealthBody {{ status: "ok" }}))
}}

async fn list_{dom.plural}(State(state): State<AppState>) -> (StatusCode, Json<Vec<{dom.entity}>>) {{
    let snapshot = {{
        let guard = state.items.lock().await;
        guard.clone()
    }};
    (StatusCode::OK, Json(snapshot))
}}

async fn create_{dom.slug}(
    State(state): State<AppState>,
    Json(payload): Json<{dom.new_entity}>,
) -> impl IntoResponse {{
    let field_a = payload.{dom.str_field_a}.trim();
    let field_b = payload.{dom.str_field_b}.trim();
    if field_a.is_empty() || field_b.is_empty() {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrorBody {{
                error: "{dom.str_field_a} and {dom.str_field_b} must be non-empty".to_string(),
            }}),
        )
            .into_response();
    }}
    if payload.{dom.num_field} <= 0 {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrorBody {{
                error: "{dom.num_field} must be greater than zero".to_string(),
            }}),
        )
            .into_response();
    }}

    let created = {{
        let mut guard = state.items.lock().await;
        let next_id = (guard.len() as u64) + 1;
        let record = {dom.entity} {{
            id: next_id,
            {dom.str_field_a}: field_a.to_string(),
            {dom.str_field_b}: field_b.to_string(),
            {dom.num_field}: payload.{dom.num_field},
        }};
        guard.push(record.clone());
        record
    }};

    (StatusCode::CREATED, Json(created)).into_response()
}}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {{
    let app = build_router(AppState::default());
    let listener = tokio::net::TcpListener::bind("127.0.0.1:3000").await?;
    axum::serve(listener, app).await?;
    Ok(())
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use http_body_util::BodyExt;
    use tower::ServiceExt;

    #[tokio::test]
    async fn health_returns_ok() {{
        let app = build_router(AppState::default());
        let res = app
            .oneshot(Request::builder().uri("/health").body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::OK);
        let bytes = res.into_body().collect().await.unwrap().to_bytes();
        let val: serde_json::Value = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(val["status"], "ok");
    }}

    #[tokio::test]
    async fn post_valid_creates_record_and_lists_it() {{
        let state = AppState::default();
        let app = build_router(state.clone());
        let body = serde_json::json!({{
            "{dom.str_field_a}": "{dom.str_sample_a}",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": {dom.num_sample}
        }});
        let res = app
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(body.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::CREATED);
        let bytes = res.into_body().collect().await.unwrap().to_bytes();
        let created: {dom.entity} = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(created.id, 1);
        assert_eq!(created.{dom.num_field}, {dom.num_sample});

        let list_res = build_router(state)
            .oneshot(Request::builder().uri("{dom.route_path}").body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(list_res.status(), StatusCode::OK);
        let list_bytes = list_res.into_body().collect().await.unwrap().to_bytes();
        let list: Vec<{dom.entity}> = serde_json::from_slice(&list_bytes).unwrap();
        assert_eq!(list.len(), 1);
    }}

    #[tokio::test]
    async fn post_invalid_returns_422() {{
        let app = build_router(AppState::default());
        let bad = serde_json::json!({{
            "{dom.str_field_a}": "{dom.str_sample_a}",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": 0
        }});
        let res = app
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(bad.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }}
}}
'''
        return {"api/Cargo.toml": cargo_toml, "api/src/main.rs": main_rs}

    if arch == 1:
        # Architecture 1: Split models.rs + main.rs with typed ApiError enum implementing IntoResponse + summary route
        models_rs = f'''use axum::{{http::StatusCode, response::{{IntoResponse, Response}}, Json}};
use serde::{{Deserialize, Serialize}};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct {dom.entity} {{
    pub id: u64,
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
pub struct {dom.new_entity} {{
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Serialize, Deserialize)]
pub struct SummaryMetrics {{
    pub count: usize,
    pub total_{dom.num_field}: i64,
}}

#[derive(Debug, Serialize)]
struct ApiErrorPayload {{
    error: String,
}}

#[derive(Debug)]
pub enum ApiError {{
    Validation(String),
}}

impl IntoResponse for ApiError {{
    fn into_response(self) -> Response {{
        match self {{
            Self::Validation(msg) => {{
                (StatusCode::UNPROCESSABLE_ENTITY, Json(ApiErrorPayload {{ error: msg }})).into_response()
            }}
        }}
    }}
}}

impl {dom.new_entity} {{
    pub fn validate(&self) -> Result<(), ApiError> {{
        if self.{dom.str_field_a}.trim().is_empty() {{
            return Err(ApiError::Validation("{dom.str_field_a} cannot be blank".to_string()));
        }}
        if self.{dom.str_field_b}.trim().is_empty() {{
            return Err(ApiError::Validation("{dom.str_field_b} cannot be blank".to_string()));
        }}
        if self.{dom.num_field} <= 0 {{
            return Err(ApiError::Validation("{dom.num_field} must be positive".to_string()));
        }}
        Ok(())
    }}
}}
'''
        main_rs = f'''mod models;

use axum::{{extract::State, http::StatusCode, routing::get, Json, Router}};
use models::{{ApiError, {dom.entity}, {dom.new_entity}, SummaryMetrics}};
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Clone, Default)]
struct Store {{
    entries: Arc<Mutex<Vec<{dom.entity}>>>,
}}

fn create_app(store: Store) -> Router {{
    Router::new()
        .route("/health", get(get_health))
        .route("{dom.route_path}", get(fetch_{dom.plural}).post(insert_{dom.slug}))
        .route("{dom.route_path}/summary", get(fetch_summary))
        .with_state(store)
}}

async fn get_health() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "status": "ok" }})))
}}

async fn fetch_{dom.plural}(State(store): State<Store>) -> Json<Vec<{dom.entity}>> {{
    let rows = {{
        let guard = store.entries.lock().await;
        guard.clone()
    }};
    Json(rows)
}}

async fn fetch_summary(State(store): State<Store>) -> Json<SummaryMetrics> {{
    let (count, total) = {{
        let guard = store.entries.lock().await;
        let sum: i64 = guard.iter().map(|item| item.{dom.num_field}).sum();
        (guard.len(), sum)
    }};
    Json(SummaryMetrics {{
        count,
        total_{dom.num_field}: total,
    }})
}}

async fn insert_{dom.slug}(
    State(store): State<Store>,
    Json(req): Json<{dom.new_entity}>,
) -> Result<(StatusCode, Json<{dom.entity}>), ApiError> {{
    req.validate()?;
    let created = {{
        let mut guard = store.entries.lock().await;
        let id = (guard.len() as u64) + 1;
        let rec = {dom.entity} {{
            id,
            {dom.str_field_a}: req.{dom.str_field_a}.trim().to_string(),
            {dom.str_field_b}: req.{dom.str_field_b}.trim().to_string(),
            {dom.num_field}: req.{dom.num_field},
        }};
        guard.push(rec.clone());
        rec
    }};
    Ok((StatusCode::CREATED, Json(created)))
}}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {{
    let listener = tokio::net::TcpListener::bind("127.0.0.1:3001").await?;
    axum::serve(listener, create_app(Store::default())).await?;
    Ok(())
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use http_body_util::BodyExt;
    use tower::ServiceExt;

    #[tokio::test]
    async fn health_and_summary_work() {{
        let store = Store::default();
        let res = create_app(store.clone())
            .oneshot(Request::builder().uri("/health").body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::OK);

        let payload = serde_json::json!({{
            "{dom.str_field_a}": "{dom.str_sample_a}",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": {dom.num_sample}
        }});
        let post_res = create_app(store.clone())
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(payload.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(post_res.status(), StatusCode::CREATED);

        let sum_res = create_app(store)
            .oneshot(Request::builder().uri("{dom.route_path}/summary").body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(sum_res.status(), StatusCode::OK);
        let raw = sum_res.into_body().collect().await.unwrap().to_bytes();
        let metrics: SummaryMetrics = serde_json::from_slice(&raw).unwrap();
        assert_eq!(metrics.count, 1);
        assert_eq!(metrics.total_{dom.num_field}, {dom.num_sample});
    }}

    #[tokio::test]
    async fn blank_field_returns_422() {{
        let bad = serde_json::json!({{
            "{dom.str_field_a}": "   ",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": {dom.num_sample}
        }});
        let res = create_app(Store::default())
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(bad.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }}
}}
'''
        return {"api/Cargo.toml": cargo_toml, "api/src/models.rs": models_rs, "api/src/main.rs": main_rs}

    if arch == 2:
        # Architecture 2: Query filtering (`?min=<n>`) + RwLock + 3-file layout (models.rs, handlers.rs, main.rs)
        models_rs = f'''use serde::{{Deserialize, Serialize}};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct {dom.entity} {{
    pub id: u64,
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
pub struct {dom.new_entity} {{
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize, Default)]
pub struct ListFilter {{
    pub min_value: Option<i64>,
}}

#[derive(Debug, Serialize)]
pub struct ErrorMsg {{
    pub error: String,
}}
'''
        handlers_rs = f'''use crate::models::{{ErrorMsg, ListFilter, {dom.entity}, {dom.new_entity}}};
use axum::{{
    extract::{{Query, State}},
    http::StatusCode,
    response::IntoResponse,
    Json,
}};
use std::sync::Arc;
use tokio::sync::RwLock;

#[derive(Clone, Default)]
pub struct RegistryState {{
    pub data: Arc<RwLock<Vec<{dom.entity}>>>,
}}

pub async fn health() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "status": "ok" }})))
}}

pub async fn query_{dom.plural}(
    State(state): State<RegistryState>,
    Query(filter): Query<ListFilter>,
) -> Json<Vec<{dom.entity}>> {{
    let rows = {{
        let guard = state.data.read().await;
        match filter.min_value {{
            Some(min_v) => guard.iter().filter(|r| r.{dom.num_field} >= min_v).cloned().collect(),
            None => guard.clone(),
        }}
    }};
    Json(rows)
}}

pub async fn record_{dom.slug}(
    State(state): State<RegistryState>,
    Json(input): Json<{dom.new_entity}>,
) -> impl IntoResponse {{
    if input.{dom.str_field_a}.trim().is_empty() || input.{dom.str_field_b}.trim().is_empty() {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrorMsg {{ error: "text fields are required".to_string() }}),
        )
            .into_response();
    }}
    if input.{dom.num_field} <= 0 {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrorMsg {{ error: "{dom.num_field} must be > 0".to_string() }}),
        )
            .into_response();
    }}
    let item = {{
        let mut guard = state.data.write().await;
        let next_id = (guard.len() as u64) + 1;
        let rec = {dom.entity} {{
            id: next_id,
            {dom.str_field_a}: input.{dom.str_field_a}.trim().to_string(),
            {dom.str_field_b}: input.{dom.str_field_b}.trim().to_string(),
            {dom.num_field}: input.{dom.num_field},
        }};
        guard.push(rec.clone());
        rec
    }};
    (StatusCode::CREATED, Json(item)).into_response()
}}
'''
        main_rs = f'''mod handlers;
mod models;

use axum::{{routing::get, Router}};
use handlers::{{health, query_{dom.plural}, record_{dom.slug}, RegistryState}};

fn app_router(state: RegistryState) -> Router {{
    Router::new()
        .route("/health", get(health))
        .route("{dom.route_path}", get(query_{dom.plural}).post(record_{dom.slug}))
        .with_state(state)
}}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {{
    let listener = tokio::net::TcpListener::bind("127.0.0.1:3002").await?;
    axum::serve(listener, app_router(RegistryState::default())).await?;
    Ok(())
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::{{Request, StatusCode}};
    use http_body_util::BodyExt;
    use models::{dom.entity};
    use tower::ServiceExt;

    #[tokio::test]
    async fn filter_query_returns_matching_items() {{
        let state = RegistryState::default();
        for amount in [{dom.num_sample}, {dom.num_sample + 50}] {{
            let body = serde_json::json!({{
                "{dom.str_field_a}": "{dom.str_sample_a}",
                "{dom.str_field_b}": "{dom.str_sample_b}",
                "{dom.num_field}": amount
            }});
            let r = app_router(state.clone())
                .oneshot(
                    Request::builder()
                        .method("POST")
                        .uri("{dom.route_path}")
                        .header("content-type", "application/json")
                        .body(Body::from(body.to_string()))
                        .unwrap(),
                )
                .await
                .unwrap();
            assert_eq!(r.status(), StatusCode::CREATED);
        }}

        let res = app_router(state)
            .oneshot(
                Request::builder()
                    .uri("{dom.route_path}?min_value={dom.num_sample + 10}")
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::OK);
        let bytes = res.into_body().collect().await.unwrap().to_bytes();
        let rows: Vec<{dom.entity}> = serde_json::from_slice(&bytes).unwrap();
        assert_eq!(rows.len(), 1);
        assert_eq!(rows[0].{dom.num_field}, {dom.num_sample + 50});
    }}

    #[tokio::test]
    async fn negative_value_is_rejected() {{
        let body = serde_json::json!({{
            "{dom.str_field_a}": "{dom.str_sample_a}",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": -5
        }});
        let res = app_router(RegistryState::default())
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(body.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }}
}}
'''
        return {
            "api/Cargo.toml": cargo_toml,
            "api/src/models.rs": models_rs,
            "api/src/handlers.rs": handlers_rs,
            "api/src/main.rs": main_rs,
        }

    # Architecture 3: Axum 0.8 `{id}` path extractor (or Axum 0.7 collection + health + stats with HashMap store)
    if dom.axum_ver == "0.8":
        get_by_id_route = f'\n        .route("{dom.route_path}/{{id}}", get(get_by_id))'
        get_by_id_import = "extract::{Path, State},"
        get_by_id_fn = f'''
async fn get_by_id(
    State(state): State<LedgerState>,
    Path(id): Path<u64>,
) -> impl IntoResponse {{
    let found = {{
        let guard = state.inner.lock().await;
        guard.items.iter().find(|r| r.id == id).cloned()
    }};
    match found {{
        Some(item) => (StatusCode::OK, Json(item)).into_response(),
        None => (
            StatusCode::NOT_FOUND,
            Json(ErrResponse {{ error: format!("{dom.entity} {{id}} not found") }}),
        )
            .into_response(),
    }}
}}
'''
        get_by_id_test = f'''
        let one = build_app(state)
            .oneshot(Request::builder().uri("{dom.route_path}/1").body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(one.status(), StatusCode::OK);
'''
    else:
        get_by_id_route = ""
        get_by_id_import = "extract::State,"
        get_by_id_fn = ""
        get_by_id_test = ""

    main_rs = f'''use axum::{{
    {get_by_id_import}
    http::StatusCode,
    response::IntoResponse,
    routing::get,
    Json, Router,
}};
use serde::{{Deserialize, Serialize}};
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Debug, Clone, Serialize, Deserialize)]
struct {dom.entity} {{
    id: u64,
    {dom.str_field_a}: String,
    {dom.str_field_b}: String,
    {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
struct {dom.new_entity} {{
    {dom.str_field_a}: String,
    {dom.str_field_b}: String,
    {dom.num_field}: i64,
}}

#[derive(Debug, Serialize)]
struct ErrResponse {{
    error: String,
}}

#[derive(Default)]
struct InnerLedger {{
    next_id: u64,
    items: Vec<{dom.entity}>,
}}

#[derive(Clone, Default)]
struct LedgerState {{
    inner: Arc<Mutex<InnerLedger>>,
}}

fn build_app(state: LedgerState) -> Router {{
    Router::new()
        .route("/health", get(health_handler))
        .route("{dom.route_path}", get(list_items).post(create_item)){get_by_id_route}
        .with_state(state)
}}

async fn health_handler() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "status": "ok" }})))
}}

async fn list_items(State(state): State<LedgerState>) -> Json<Vec<{dom.entity}>> {{
    let list = {{
        let guard = state.inner.lock().await;
        guard.items.clone()
    }};
    Json(list)
}}
{get_by_id_fn}
async fn create_item(
    State(state): State<LedgerState>,
    Json(input): Json<{dom.new_entity}>,
) -> impl IntoResponse {{
    if input.{dom.str_field_a}.trim().is_empty() || input.{dom.str_field_b}.trim().is_empty() {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrResponse {{ error: "missing required fields".to_string() }}),
        )
            .into_response();
    }}
    if input.{dom.num_field} <= 0 {{
        return (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(ErrResponse {{ error: "{dom.num_field} must be positive".to_string() }}),
        )
            .into_response();
    }}
    let saved = {{
        let mut guard = state.inner.lock().await;
        guard.next_id += 1;
        let rec = {dom.entity} {{
            id: guard.next_id,
            {dom.str_field_a}: input.{dom.str_field_a}.trim().to_string(),
            {dom.str_field_b}: input.{dom.str_field_b}.trim().to_string(),
            {dom.num_field}: input.{dom.num_field},
        }};
        guard.items.push(rec.clone());
        rec
    }};
    (StatusCode::CREATED, Json(saved)).into_response()
}}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {{
    let listener = tokio::net::TcpListener::bind("127.0.0.1:3003").await?;
    axum::serve(listener, build_app(LedgerState::default())).await?;
    Ok(())
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use tower::ServiceExt;

    #[tokio::test]
    async fn create_and_lookup_succeed() {{
        let state = LedgerState::default();
        let req_body = serde_json::json!({{
            "{dom.str_field_a}": "{dom.str_sample_a}",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": {dom.num_sample}
        }});
        let res = build_app(state.clone())
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(req_body.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::CREATED);{get_by_id_test}
    }}

    #[tokio::test]
    async fn invalid_payload_returns_422() {{
        let bad = serde_json::json!({{
            "{dom.str_field_a}": "",
            "{dom.str_field_b}": "{dom.str_sample_b}",
            "{dom.num_field}": -1
        }});
        let res = build_app(LedgerState::default())
            .oneshot(
                Request::builder()
                    .method("POST")
                    .uri("{dom.route_path}")
                    .header("content-type", "application/json")
                    .body(Body::from(bad.to_string()))
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(res.status(), StatusCode::UNPROCESSABLE_ENTITY);
    }}
}}
'''
    return {"api/Cargo.toml": cargo_toml, "api/src/main.rs": main_rs}


# ---------------------------------------------------------------------------
# Svelte 5.60 + Vite 8 + Pure CSS File Builders (4 distinct architectures)
# ---------------------------------------------------------------------------

def make_svelte_base_files(dom: DomainSpec) -> dict[str, str]:
    pkg_json = json.dumps(
        {
            "name": f"{dom.slug}-web",
            "private": True,
            "version": "0.1.0",
            "type": "module",
            "scripts": {
                "dev": "vite",
                "check": "svelte-check --tsconfig ./tsconfig.json",
                "build": "vite build",
            },
            "devDependencies": {
                "@sveltejs/vite-plugin-svelte": "^7.0.0",
                "svelte": "^5.60.0",
                "svelte-check": "^4.7.0",
                "typescript": "^5.9.0",
                "vite": "^8.0.0",
            },
        },
        indent=2,
    ) + "\n"

    vite_cfg = (
        "import { defineConfig } from 'vite';\n"
        "import { svelte } from '@sveltejs/vite-plugin-svelte';\n\n"
        "export default defineConfig({\n"
        "  plugins: [svelte()],\n"
        "});\n"
    )

    tsconfig = json.dumps(
        {
            "compilerOptions": {
                "target": "ES2022",
                "module": "ESNext",
                "moduleResolution": "bundler",
                "strict": True,
                "isolatedModules": True,
                "verbatimModuleSyntax": True,
                "noEmit": True,
                "skipLibCheck": True,
                "lib": ["ES2022", "DOM", "DOM.Iterable"],
            },
            "include": ["src/**/*.ts", "src/**/*.svelte"],
        },
        indent=2,
    ) + "\n"

    index_html = (
        "<!doctype html>\n"
        "<html lang=\"en\">\n"
        "  <head>\n"
        "    <meta charset=\"UTF-8\" />\n"
        "    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />\n"
        f"    <title>{dom.app_title}</title>\n"
        "  </head>\n"
        "  <body>\n"
        "    <div id=\"app\"></div>\n"
        "    <script type=\"module\" src=\"/src/main.ts\"></script>\n"
        "  </body>\n"
        "</html>\n"
    )

    main_ts = (
        "import { mount } from 'svelte';\n"
        "import './app.css';\n"
        "import App from './App.svelte';\n\n"
        "const target = document.getElementById('app');\n"
        "if (!target) {\n"
        "  throw new Error('Missing #app mount root');\n"
        "}\n"
        "mount(App, { target });\n"
    )

    app_css = (
        ":root {\n"
        f"  --bg: {dom.bg_hex};\n"
        f"  --surface: {dom.surface_hex};\n"
        f"  --accent: {dom.accent_hex};\n"
        f"  --ink: {dom.ink_hex};\n"
        "  --muted: #5a6472;\n"
        "  --border: #d7dde5;\n"
        "}\n\n"
        "*, *::before, *::after { box-sizing: border-box; }\n"
        "body {\n"
        "  margin: 0;\n"
        "  font-family: system-ui, -apple-system, sans-serif;\n"
        "  background: var(--bg);\n"
        "  color: var(--ink);\n"
        "  line-height: 1.5;\n"
        "}\n"
    )

    return {
        "web/package.json": pkg_json,
        "web/vite.config.ts": vite_cfg,
        "web/tsconfig.json": tsconfig,
        "web/index.html": index_html,
        "web/src/main.ts": main_ts,
        "web/src/app.css": app_css,
    }


def make_svelte_files(dom: DomainSpec, arch: int) -> dict[str, str]:
    """Build compiler-clean Svelte 5.60 + Vite 8 + Pure CSS files for `arch` in 0..3."""
    files = make_svelte_base_files(dom)

    if arch == 0:
        # Arch 0: Full-featured form + $state + $derived + $derived.by + native onsubmit/oninput + keyed #each
        app_svelte = f'''<script lang="ts">
  interface {dom.entity} {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let records = $state<{dom.entity}[]>([
    {{
      id: 1,
      {dom.str_field_a}: '{dom.str_sample_a}',
      {dom.str_field_b}: '{dom.str_sample_b}',
      {dom.num_field}: {dom.num_sample},
    }},
  ]);
  let fieldA = $state('');
  let fieldB = $state('');
  let rawNum = $state('');
  let errorMsg = $state('');

  let totalRaw = $derived(records.reduce((sum, item) => sum + item.{dom.num_field}, 0));
  let formattedTotal = $derived.by(() => `${{(totalRaw / {dom.num_divisor}).toFixed(2)}} {dom.num_display_unit}`);

  function handleSubmit(event: SubmitEvent) {{
    event.preventDefault();
    const a = fieldA.trim();
    const b = fieldB.trim();
    const parsed = Number(rawNum);
    if (!a || !b) {{
      errorMsg = 'Both {dom.str_label_a} and {dom.str_label_b} are required.';
      return;
    }}
    if (!Number.isFinite(parsed) || parsed <= 0) {{
      errorMsg = '{dom.num_label} must be a positive number.';
      return;
    }}
    errorMsg = '';
    const nextId = records.length > 0 ? Math.max(...records.map((r) => r.id)) + 1 : 1;
    records = [...records, {{ id: nextId, {dom.str_field_a}: a, {dom.str_field_b}: b, {dom.num_field}: Math.round(parsed) }}];
    fieldA = '';
    fieldB = '';
    rawNum = '';
  }}

  function removeItem(id: number) {{
    records = records.filter((item) => item.id !== id);
  }}
</script>

<main class="shell">
  <header class="topbar">
    <h1>{dom.app_title}</h1>
    <div class="kpi">
      <span class="kpi-label">Total ({dom.plural})</span>
      <strong class="kpi-value">{{formattedTotal}}</strong>
    </div>
  </header>

  <form class="entry-form" onsubmit={{handleSubmit}}>
    <label>
      <span>{dom.str_label_a}</span>
      <input
        type="text"
        value={{fieldA}}
        oninput={{(e: Event) => {{ fieldA = (e.currentTarget as HTMLInputElement).value; }}}}
        placeholder="{dom.str_sample_a}"
      />
    </label>
    <label>
      <span>{dom.str_label_b}</span>
      <input
        type="text"
        value={{fieldB}}
        oninput={{(e: Event) => {{ fieldB = (e.currentTarget as HTMLInputElement).value; }}}}
        placeholder="{dom.str_sample_b}"
      />
    </label>
    <label>
      <span>{dom.num_label}</span>
      <input
        type="number"
        min="1"
        value={{rawNum}}
        oninput={{(e: Event) => {{ rawNum = (e.currentTarget as HTMLInputElement).value; }}}}
        placeholder="{dom.num_sample}"
      />
    </label>
    <button type="submit">Add Entry</button>
  </form>

  {{#if errorMsg}}
    <p class="error" role="alert">{{errorMsg}}</p>
  {{/if}}

  <section class="list-wrap">
    {{#each records as item (item.id)}}
      <article class="row-card">
        <div>
          <strong>{{item.{dom.str_field_a}}}</strong>
          <span class="sub">{{item.{dom.str_field_b}}}</span>
        </div>
        <div class="row-right">
          <span class="val">{{item.{dom.num_field}}} {dom.num_unit}</span>
          <button type="button" class="ghost" onclick={{() => removeItem(item.id)}}>Remove</button>
        </div>
      </article>
    {{/each}}
  </section>
</main>

<style>
  .shell {{ max-width: 760px; margin: 2rem auto; padding: 1.5rem; display: grid; gap: 1.25rem; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid var(--border); padding-bottom: 0.75rem; }}
  .kpi {{ text-align: right; }}
  .kpi-label {{ display: block; font-size: 0.8rem; color: var(--muted); }}
  .kpi-value {{ font-size: 1.25rem; color: var(--accent); font-variant-numeric: tabular-nums; }}
  .entry-form {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.75rem; background: var(--surface); padding: 1rem; border: 1px solid var(--border); border-radius: 8px; align-items: end; }}
  label {{ display: grid; gap: 0.25rem; font-size: 0.85rem; }}
  input {{ padding: 0.5rem; border: 1px solid var(--border); border-radius: 6px; }}
  button {{ padding: 0.55rem 0.9rem; background: var(--accent); color: #fff; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; }}
  button.ghost {{ background: transparent; color: var(--muted); border: 1px solid var(--border); }}
  .error {{ color: #a61c1c; margin: 0; font-weight: 600; }}
  .list-wrap {{ display: grid; gap: 0.5rem; }}
  .row-card {{ display: flex; justify-content: space-between; align-items: center; padding: 0.75rem 1rem; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; }}
  .sub {{ margin-left: 0.5rem; color: var(--muted); font-size: 0.9rem; }}
  .row-right {{ display: flex; align-items: center; gap: 0.75rem; }}
  .val {{ font-variant-numeric: tabular-nums; font-weight: 600; }}
</style>
'''
        files["web/src/App.svelte"] = app_svelte
        return files

    if arch == 1:
        # Arch 1: Multi-component ($props() child RowCard.svelte + {#snippet} / {@render} + $effect cleanup)
        row_svelte = f'''<script lang="ts">
  export interface {dom.entity}Row {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let {{ item, onSelect }}: {{ item: {dom.entity}Row; onSelect: (id: number) => void }} = $props();
</script>

<li class="item-row">
  <div class="meta">
    <span class="primary">{{item.{dom.str_field_a}}}</span>
    <span class="secondary">{{item.{dom.str_field_b}}}</span>
  </div>
  <div class="actions">
    <span class="num">{{item.{dom.num_field}}} {dom.num_unit}</span>
    <button type="button" onclick={{() => onSelect(item.id)}}>Inspect</button>
  </div>
</li>

<style>
  .item-row {{ display: flex; justify-content: space-between; align-items: center; padding: 0.75rem; border: 1px solid var(--border); border-radius: 6px; background: var(--surface); }}
  .meta {{ display: flex; gap: 0.6rem; align-items: baseline; }}
  .primary {{ font-weight: 600; }}
  .secondary {{ color: var(--muted); font-size: 0.875rem; }}
  .actions {{ display: flex; gap: 0.75rem; align-items: center; }}
  .num {{ font-variant-numeric: tabular-nums; color: var(--accent); font-weight: 600; }}
  button {{ border: 1px solid var(--border); background: transparent; color: var(--ink); border-radius: 5px; padding: 0.3rem 0.6rem; cursor: pointer; }}
</style>
'''
        app_svelte = f'''<script lang="ts">
  import RowCard, {{ type {dom.entity}Row }} from './components/RowCard.svelte';

  let items = $state<{dom.entity}Row[]>([
    {{ id: 1, {dom.str_field_a}: '{dom.str_sample_a}', {dom.str_field_b}: '{dom.str_sample_b}', {dom.num_field}: {dom.num_sample} }},
  ]);
  let selectedId = $state<number | null>(1);
  let elapsedSecs = $state(0);
  let draftA = $state('');
  let draftB = $state('');
  let draftVal = $state('{dom.num_sample}');

  let selectedItem = $derived(items.find((r) => r.id === selectedId) ?? null);
  let averageVal = $derived.by(() => {{
    if (items.length === 0) return 0;
    return Math.round(items.reduce((acc, r) => acc + r.{dom.num_field}, 0) / items.length);
  }});

  $effect(() => {{
    const handle = window.setInterval(() => {{
      elapsedSecs += 1;
    }}, 1000);
    return () => window.clearInterval(handle);
  }});

  function appendRow(e: SubmitEvent) {{
    e.preventDefault();
    const num = Number(draftVal);
    if (!draftA.trim() || !draftB.trim() || !Number.isFinite(num) || num <= 0) return;
    const id = items.length + 1;
    items = [...items, {{ id, {dom.str_field_a}: draftA.trim(), {dom.str_field_b}: draftB.trim(), {dom.num_field}: num }}];
    selectedId = id;
    draftA = '';
    draftB = '';
  }}
</script>

{{#snippet metricBadge(label: string, val: string)}}
  <div class="badge">
    <small>{{label}}</small>
    <strong>{{val}}</strong>
  </div>
{{/snippet}}

<main class="layout">
  <header class="head">
    <h1>{dom.app_title}</h1>
    <div class="badges">
      {{@render metricBadge('Records', String(items.length))}}
      {{@render metricBadge('Average', `${{averageVal}} {dom.num_unit}`)}}
      {{@render metricBadge('Uptime', `${{elapsedSecs}}s`)}}
    </div>
  </header>

  <form class="bar" onsubmit={{appendRow}}>
    <input type="text" value={{draftA}} oninput={{(e: Event) => {{ draftA = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_a}" />
    <input type="text" value={{draftB}} oninput={{(e: Event) => {{ draftB = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_b}" />
    <input type="number" min="1" value={{draftVal}} oninput={{(e: Event) => {{ draftVal = (e.currentTarget as HTMLInputElement).value; }}}} />
    <button type="submit">Log</button>
  </form>

  <ul class="list">
    {{#each items as item (item.id)}}
      <RowCard {{item}} onSelect={{(id) => {{ selectedId = id; }}}} />
    {{/each}}
  </ul>

  {{#if selectedItem}}
    <aside class="detail">
      Selected #{dom.entity} #{{selectedItem.id}}: {{selectedItem.{dom.str_field_a}}} ({{selectedItem.{dom.str_field_b}}}) — {{selectedItem.{dom.num_field}}} {dom.num_unit}
    </aside>
  {{/if}}
</main>

<style>
  .layout {{ max-width: 820px; margin: 2rem auto; padding: 1rem; display: grid; gap: 1rem; }}
  .head {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.75rem; }}
  .badges {{ display: flex; gap: 0.5rem; }}
  .badge {{ padding: 0.4rem 0.75rem; background: var(--surface); border: 1px solid var(--border); border-radius: 6px; display: grid; }}
  .badge small {{ font-size: 0.7rem; color: var(--muted); text-transform: uppercase; }}
  .bar {{ display: grid; grid-template-columns: 1fr 1fr 110px auto; gap: 0.5rem; }}
  input {{ padding: 0.45rem 0.6rem; border: 1px solid var(--border); border-radius: 6px; }}
  button {{ padding: 0.45rem 1rem; background: var(--accent); color: #fff; border: none; border-radius: 6px; cursor: pointer; }}
  .list {{ list-style: none; padding: 0; margin: 0; display: grid; gap: 0.5rem; }}
  .detail {{ padding: 0.75rem 1rem; border-left: 3px solid var(--accent); background: var(--surface); font-size: 0.9rem; }}
</style>
'''
        files["web/src/components/RowCard.svelte"] = row_svelte
        files["web/src/App.svelte"] = app_svelte
        return files

    if arch == 2:
        # Arch 2: API-connected dashboard with AbortController inside $effect + search filter + POST helper
        app_svelte = f'''<script lang="ts">
  interface {dom.entity} {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let entries = $state<{dom.entity}[]>([]);
  let search = $state('');
  let statusLine = $state('Ready');
  let inputA = $state('');
  let inputB = $state('');
  let inputNum = $state('');

  let visible = $derived.by(() => {{
    const q = search.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter(
      (item) =>
        item.{dom.str_field_a}.toLowerCase().includes(q) ||
        item.{dom.str_field_b}.toLowerCase().includes(q)
    );
  }});

  let totalSum = $derived(visible.reduce((acc, item) => acc + item.{dom.num_field}, 0));

  $effect(() => {{
    const controller = new AbortController();
    fetch('{dom.route_path}', {{ signal: controller.signal }})
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${{res.status}}`))))
      .then((data: {dom.entity}[]) => {{
        entries = data;
        statusLine = `Loaded ${{data.length}} {dom.plural}`;
      }})
      .catch((err: unknown) => {{
        if (err instanceof DOMException && err.name === 'AbortError') return;
        statusLine = 'Offline preview mode';
      }});
    return () => controller.abort();
  }});

  async function submitEntry(e: SubmitEvent) {{
    e.preventDefault();
    const numeric = Number(inputNum);
    if (!inputA.trim() || !inputB.trim() || !Number.isFinite(numeric) || numeric <= 0) {{
      statusLine = 'Provide valid text fields and a positive numeric value.';
      return;
    }}
    const payload = {{
      {dom.str_field_a}: inputA.trim(),
      {dom.str_field_b}: inputB.trim(),
      {dom.num_field}: Math.round(numeric),
    }};
    try {{
      const res = await fetch('{dom.route_path}', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(payload),
      }});
      if (!res.ok) {{
        statusLine = `Rejected with HTTP ${{res.status}}`;
        return;
      }}
      const created: {dom.entity} = await res.json();
      entries = [...entries, created];
      inputA = '';
      inputB = '';
      inputNum = '';
      statusLine = `Saved record #${{created.id}}`;
    }} catch {{
      const fallbackId = entries.length + 1;
      entries = [...entries, {{ id: fallbackId, ...payload }}];
      statusLine = `Stored locally as #${{fallbackId}}`;
    }}
  }}
</script>

<main class="container">
  <header class="banner">
    <div>
      <h1>{dom.app_title}</h1>
      <p class="status">{{statusLine}}</p>
    </div>
    <p class="sum">{{totalSum}} {dom.num_unit}</p>
  </header>

  <section class="controls">
    <input
      type="search"
      value={{search}}
      oninput={{(e: Event) => {{ search = (e.currentTarget as HTMLInputElement).value; }}}}
      placeholder="Search by {dom.str_label_a} or {dom.str_label_b}"
    />
  </section>

  <form class="grid-form" onsubmit={{submitEntry}}>
    <input type="text" value={{inputA}} oninput={{(e: Event) => {{ inputA = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_a}" />
    <input type="text" value={{inputB}} oninput={{(e: Event) => {{ inputB = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_b}" />
    <input type="number" min="1" value={{inputNum}} oninput={{(e: Event) => {{ inputNum = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.num_label}" />
    <button type="submit">Submit</button>
  </form>

  <table class="data-table">
    <thead>
      <tr>
        <th>ID</th>
        <th>{dom.str_label_a}</th>
        <th>{dom.str_label_b}</th>
        <th>{dom.num_label}</th>
      </tr>
    </thead>
    <tbody>
      {{#each visible as row (row.id)}}
        <tr>
          <td>{{row.id}}</td>
          <td>{{row.{dom.str_field_a}}}</td>
          <td>{{row.{dom.str_field_b}}}</td>
          <td class="num">{{row.{dom.num_field}}} {dom.num_unit}</td>
        </tr>
      {{/each}}
    </tbody>
  </table>
</main>

<style>
  .container {{ max-width: 860px; margin: 1.5rem auto; padding: 1rem; display: grid; gap: 1rem; }}
  .banner {{ display: flex; justify-content: space-between; align-items: baseline; }}
  .status {{ margin: 0.25rem 0 0; color: var(--muted); font-size: 0.85rem; }}
  .sum {{ font-size: 1.3rem; font-weight: 700; color: var(--accent); font-variant-numeric: tabular-nums; margin: 0; }}
  .controls input {{ width: 100%; padding: 0.5rem 0.75rem; border: 1px solid var(--border); border-radius: 6px; }}
  .grid-form {{ display: grid; grid-template-columns: 1fr 1fr 140px auto; gap: 0.5rem; }}
  .grid-form input {{ padding: 0.5rem; border: 1px solid var(--border); border-radius: 6px; }}
  .grid-form button {{ padding: 0.5rem 1rem; background: var(--accent); color: #fff; border: none; border-radius: 6px; cursor: pointer; }}
  .data-table {{ width: 100%; border-collapse: collapse; background: var(--surface); border: 1px solid var(--border); }}
  th, td {{ text-align: left; padding: 0.6rem 0.75rem; border-bottom: 1px solid var(--border); }}
  .num {{ font-variant-numeric: tabular-nums; text-align: right; }}
</style>
'''
        files["web/src/App.svelte"] = app_svelte
        return files

    # Arch 3: Sortable threshold monitor with min-value slider + pure CSS grid cards
    app_svelte = f'''<script lang="ts">
  interface {dom.entity} {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let items = $state<{dom.entity}[]>([
    {{ id: 1, {dom.str_field_a}: '{dom.str_sample_a}', {dom.str_field_b}: '{dom.str_sample_b}', {dom.num_field}: {dom.num_sample} }},
  ]);
  let minThreshold = $state(0);
  let sortDesc = $state(true);
  let nextA = $state('');
  let nextB = $state('');
  let nextNum = $state('');

  let ranked = $derived.by(() => {{
    const filtered = items.filter((r) => r.{dom.num_field} >= minThreshold);
    return [...filtered].sort((x, y) => (sortDesc ? y.{dom.num_field} - x.{dom.num_field} : x.{dom.num_field} - y.{dom.num_field}));
  }});

  let peakValue = $derived(ranked.reduce((best, r) => (r.{dom.num_field} > best ? r.{dom.num_field} : best), 0));

  function addSample(e: SubmitEvent) {{
    e.preventDefault();
    const val = Number(nextNum);
    if (!nextA.trim() || !nextB.trim() || !Number.isFinite(val) || val <= 0) return;
    items = [...items, {{ id: items.length + 1, {dom.str_field_a}: nextA.trim(), {dom.str_field_b}: nextB.trim(), {dom.num_field}: Math.round(val) }}];
    nextA = '';
    nextB = '';
    nextNum = '';
  }}
</script>

<main class="board">
  <header class="hdr">
    <h1>{dom.app_title}</h1>
    <div class="meta">
      <span>Peak: <strong>{{peakValue}} {dom.num_unit}</strong></span>
      <button type="button" onclick={{() => {{ sortDesc = !sortDesc; }}}}>
        Sort: {{sortDesc ? 'High to Low' : 'Low to High'}}
      </button>
    </div>
  </header>

  <label class="threshold">
    <span>Minimum {dom.num_label}: {{minThreshold}}</span>
    <input
      type="number"
      min="0"
      value={{minThreshold}}
      oninput={{(e: Event) => {{ minThreshold = Math.max(0, Number((e.currentTarget as HTMLInputElement).value) || 0); }}}}
    />
  </label>

  <form class="adder" onsubmit={{addSample}}>
    <input type="text" value={{nextA}} oninput={{(e: Event) => {{ nextA = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_a}" />
    <input type="text" value={{nextB}} oninput={{(e: Event) => {{ nextB = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.str_label_b}" />
    <input type="number" min="1" value={{nextNum}} oninput={{(e: Event) => {{ nextNum = (e.currentTarget as HTMLInputElement).value; }}}} placeholder="{dom.num_label}" />
    <button type="submit">Record</button>
  </form>

  <div class="cards">
    {{#each ranked as entry (entry.id)}}
      <article class="card">
        <h2>{{entry.{dom.str_field_a}}}</h2>
        <p class="loc">{{entry.{dom.str_field_b}}}</p>
        <p class="reading">{{entry.{dom.num_field}}} {dom.num_unit}</p>
      </article>
    {{/each}}
  </div>
</main>

<style>
  .board {{ max-width: 900px; margin: 1.5rem auto; padding: 1rem; display: grid; gap: 1rem; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.75rem; }}
  .meta {{ display: flex; gap: 0.75rem; align-items: center; }}
  .threshold {{ display: flex; gap: 0.75rem; align-items: center; font-size: 0.9rem; }}
  .adder {{ display: grid; grid-template-columns: 1fr 1fr 120px auto; gap: 0.5rem; }}
  input {{ padding: 0.45rem 0.6rem; border: 1px solid var(--border); border-radius: 6px; }}
  button {{ padding: 0.45rem 0.85rem; background: var(--accent); color: #fff; border: none; border-radius: 6px; cursor: pointer; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 0.75rem; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 0.9rem; }}
  .card h2 {{ margin: 0 0 0.25rem; font-size: 1rem; }}
  .loc {{ margin: 0; color: var(--muted); font-size: 0.85rem; }}
  .reading {{ margin: 0.6rem 0 0; font-size: 1.15rem; font-weight: 700; color: var(--accent); font-variant-numeric: tabular-nums; }}
</style>
'''
    files["web/src/App.svelte"] = app_svelte
    return files


# ---------------------------------------------------------------------------
# Family 1: Full-Stack Paired api/ + web/ Builds (REAL Rust + REAL Svelte)
# ---------------------------------------------------------------------------

def build_fullstack_trajectory(dom: DomainSpec, variant: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build & compiler-verify a full-stack paired api/ + web/ Forge ACP trajectory."""
    rust_files = make_rust_files(dom, variant % 4)
    svelte_files = make_svelte_files(dom, (variant + 1) % 4)
    all_files = {**rust_files, **svelte_files}
    ws_virtual = f"{dom.ws_dir}-fs-{variant}"

    with tempfile.TemporaryDirectory(prefix=f"v20_fs_{dom.slug}_{variant}_") as td:
        tdp = Path(td)
        _write_files(tdp, all_files)

        rc_clippy, out_clippy = _run_rust_cmd(
            tdp / "api", dom.axum_ver, ["clippy", "--all-targets", "--", "-D", "warnings"], ws_virtual, tdp
        )
        if rc_clippy != 0:
            raise RuntimeError(f"Fullstack Rust clippy failed ({dom.slug} v{variant}):\n{out_clippy}")

        rc_test, out_test = _run_rust_cmd(tdp / "api", dom.axum_ver, ["test"], ws_virtual, tdp)
        if rc_test != 0:
            raise RuntimeError(f"Fullstack Rust test failed ({dom.slug} v{variant}):\n{out_test}")

        rc_sv, out_sv = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "svelte-check"), "--tsconfig", "./tsconfig.json"], ws_virtual, tdp
        )
        if rc_sv != 0 or "0 errors and 0 warnings" not in out_sv:
            raise RuntimeError(f"Fullstack svelte-check failed ({dom.slug} v{variant}):\n{out_sv}")

        rc_vb, out_vb = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "vite"), "build"], ws_virtual, tdp
        )
        if rc_vb != 0:
            raise RuntimeError(f"Fullstack vite build failed ({dom.slug} v{variant}):\n{out_vb}")

    use_propose_plan = (variant % 2 == 1)
    user_prompts = [
        (
            f"Build `{dom.app_title}` from scratch inside `{ws_virtual}` with zero placeholder stubs.\n"
            f"- `api/`: Rust Edition 2024 + Axum {dom.axum_ver} + Tokio (`GET /health`, `GET {dom.route_path}`, `POST {dom.route_path}` returning 201 on valid input and 422 on invalid `{dom.num_field} <= 0` or blank text), plus `#[tokio::test]` tests.\n"
            f"- `web/`: Svelte 5 runes + Vite + pure CSS (`@sveltejs/vite-plugin-svelte`, no Tailwind, no `svelte.config.js`).\n"
            "Verify with `cargo clippy --all-targets -- -D warnings`, `cargo test`, `pnpm run check`, and `pnpm run build`."
        ),
        (
            f"Scaffold a working full-stack `{dom.app_title}` workspace in `{ws_virtual}`.\n"
            f"Backend (`api/`): Axum {dom.axum_ver} HTTP service storing `{dom.entity}` records (`{dom.str_field_a}`, `{dom.str_field_b}`, `{dom.num_field}`) with scoped Tokio locks and integration tests.\n"
            f"Frontend (`web/`): Svelte 5.60 runes UI with Vite and vanilla CSS custom properties.\n"
            "Propose a concise plan first, then implement and verify both stacks until every check exits 0."
        ),
        (
            f"Create the `{dom.app_title}` mini app from an empty workspace at `{ws_virtual}`:\n"
            f"1. `api/` in Rust 2024 using `axum = \"{dom.axum_ver}\"` (never hand-write `Cargo.lock`, zero `.unwrap()` in production handlers).\n"
            f"2. `web/` in Svelte 5 + Vite (`svelte-check` clean, `vite build` green, pure CSS).\n"
            "Run clippy (`-D warnings`), cargo test, svelte-check, and vite build before summarizing."
        ),
        (
            f"Implement `{dom.app_title}` end to end under `{ws_virtual}` (`api/` Rust Axum {dom.axum_ver} + `web/` Svelte 5 Vite).\n"
            f"Expose `/health` and `{dom.route_path}` for `{dom.entity}` records with 422 validation and 201 creation, "
            "plus a reactive Svelte 5 dashboard displaying running totals. Verify all compiler and test gates."
        ),
    ]

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": forge_acp_system_prompt(ws_virtual)},
        {"role": "user", "content": user_prompts[variant % len(user_prompts)]},
    ]

    call_seq = 0
    def next_cid() -> str:
        nonlocal call_seq
        call_seq += 1
        return f"c_fs_{dom.slug}_{variant}_{call_seq}"

    # Turn 1: find_files on empty workspace
    c1 = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": f"Inspect `{ws_virtual}` with `find_files` first so I verify the workspace layout before writing files.",
        "content": "",
        "tool_calls": [{"id": c1, "type": "function", "function": {"name": "find_files", "arguments": {"pattern": "*"}}}],
    })
    messages.append({"role": "tool", "name": "find_files", "content": "(no matching files)"})

    if use_propose_plan:
        cp = next_cid()
        messages.append({
            "role": "assistant",
            "reasoning_content": f"The workspace is empty. Publish a concise implementation plan via `propose_plan` covering the Rust Axum {dom.axum_ver} API, Svelte 5 Vite frontend, and compiler verification.",
            "content": "",
            "tool_calls": [
                {
                    "id": cp,
                    "type": "function",
                    "function": {
                        "name": "propose_plan",
                        "arguments": {
                            "title": f"{dom.app_title} Full-Stack Plan",
                            "summary": f"Scaffold Rust Axum {dom.axum_ver} API in api/ and Svelte 5 Vite UI in web/, then run clippy, cargo test, svelte-check, and vite build.",
                            "steps": [
                                {"content": f"Create api/ Rust Axum {dom.axum_ver} crate with /health and {dom.route_path} + tests", "priority": "high", "status": "in_progress"},
                                {"content": "Create web/ Svelte 5 runes + Vite + pure CSS app", "priority": "high", "status": "pending"},
                                {"content": "Run cargo clippy, cargo test, svelte-check, and vite build", "priority": "high", "status": "pending"},
                            ],
                        },
                    },
                }
            ],
        })
        messages.append({"role": "tool", "name": "propose_plan", "content": "Plan published and approved. Proceed with implementation."})
    else:
        cu = next_cid()
        messages.append({
            "role": "assistant",
            "reasoning_content": f"The workspace is empty. Track progress with `update_plan` and start writing the Rust Axum {dom.axum_ver} backend in `api/` without creating a manual `Cargo.lock`.",
            "content": "",
            "tool_calls": [
                {
                    "id": cu,
                    "type": "function",
                    "function": {
                        "name": "update_plan",
                        "arguments": {
                            "entries": [
                                {"content": f"Write api/ Cargo.toml and Axum {dom.axum_ver} handlers/tests", "priority": "high", "status": "in_progress"},
                                {"content": "Write web/ Svelte 5 + Vite + pure CSS frontend", "priority": "high", "status": "pending"},
                                {"content": "Verify clippy, cargo test, pnpm run check, pnpm run build", "priority": "high", "status": "pending"},
                            ]
                        },
                    },
                }
            ],
        })
        messages.append({"role": "tool", "name": "update_plan", "content": "Plan updated (3 entries)."})

    # Write Rust files (one turn per batch of up to 2 files for realistic multi-turn horizon)
    rust_items = list(rust_files.items())
    for b_idx in range(0, len(rust_items), 2):
        batch = rust_items[b_idx : b_idx + 2]
        tcs = []
        for path, content in batch:
            tcs.append({"id": next_cid(), "type": "function", "function": {"name": "write_file", "arguments": {"path": path, "content": content}}})
        paths_str = ", ".join(p for p, _ in batch)
        messages.append({
            "role": "assistant",
            "reasoning_content": f"Write {paths_str} for `{dom.crate_name}` using scoped Tokio locks, `(StatusCode, Json)` responses, zero production unwrap/expect, and `tower::ServiceExt::oneshot` tests.",
            "content": "",
            "tool_calls": tcs,
        })
        for path, content in batch:
            messages.append({"role": "tool", "name": "write_file", "content": f"Wrote {path} ({len(content)} bytes)"})

    # Verify Rust backend via real cargo clippy + cargo test
    rc_id1 = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": "Run `cargo clippy --all-targets -- -D warnings` inside `api/` to verify zero warnings and type-safe Axum extractors.",
        "content": "",
        "tool_calls": [{"id": rc_id1, "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo clippy --all-targets -- -D warnings"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_clippy})

    rc_id2 = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": "Clippy passed with exit_code 0. Run `cargo test` inside `api/` to execute the Axum integration tests.",
        "content": "",
        "tool_calls": [{"id": rc_id2, "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo test"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_test})

    # Write Svelte 5 + Vite files in 3 clean batches
    sv_items = list(svelte_files.items())
    for b_idx in range(0, len(sv_items), 3):
        batch = sv_items[b_idx : b_idx + 3]
        tcs = []
        for path, content in batch:
            tcs.append({"id": next_cid(), "type": "function", "function": {"name": "write_file", "arguments": {"path": path, "content": content}}})
        paths_str = ", ".join(p for p, _ in batch)
        messages.append({
            "role": "assistant",
            "reasoning_content": f"Scaffold {paths_str} using Svelte 5 runes (`$state`, `$derived`, native DOM events) and pure CSS custom properties without any legacy config files.",
            "content": "",
            "tool_calls": tcs,
        })
        for path, content in batch:
            messages.append({"role": "tool", "name": "write_file", "content": f"Wrote {path} ({len(content)} bytes)"})

    # Verify Svelte 5 frontend via real svelte-check and vite build
    rc_sv_id = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": "Install frontend dependencies with `pnpm install` and run `pnpm run check` (`svelte-check`) to verify TypeScript and Svelte 5 runes cleanly.",
        "content": "",
        "tool_calls": [{"id": rc_sv_id, "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm install && pnpm run check"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_sv})

    rc_vb_id = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": "`svelte-check` reported 0 errors and 0 warnings. Run `pnpm run build` to confirm the Vite production bundle succeeds.",
        "content": "",
        "tool_calls": [{"id": rc_vb_id, "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm run build"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_vb})

    # Final update_plan + concise prose summary
    cu_done = next_cid()
    messages.append({
        "role": "assistant",
        "reasoning_content": "All four compiler and test gates exited 0. Mark the plan entries completed before writing the final summary.",
        "content": "",
        "tool_calls": [
            {
                "id": cu_done,
                "type": "function",
                "function": {
                    "name": "update_plan",
                    "arguments": {
                        "entries": [
                            {"content": f"Write api/ Cargo.toml and Axum {dom.axum_ver} handlers/tests", "priority": "high", "status": "completed"},
                            {"content": "Write web/ Svelte 5 + Vite + pure CSS frontend", "priority": "high", "status": "completed"},
                            {"content": "Verify clippy, cargo test, pnpm run check, pnpm run build", "priority": "high", "status": "completed"},
                        ]
                    },
                },
            }
        ],
    })
    messages.append({"role": "tool", "name": "update_plan", "content": "Plan updated (3 entries)."})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Summarize the implemented files and observed exit_code: 0 results concisely.",
        "content": (
            f"Built `{dom.app_title}` in `{ws_virtual}`:\n"
            f"- **Backend (`api/`):** Rust Edition 2024 + Axum {dom.axum_ver} (`{', '.join(rust_files.keys())}`) implementing `/health` and `{dom.route_path}` with 422 validation, 201 creation, scoped async locking, and `tower::ServiceExt::oneshot` integration tests.\n"
            f"- **Frontend (`web/`):** Svelte 5 runes + Vite + pure CSS (`{', '.join(svelte_files.keys())}`).\n"
            "- **Verification:** `cargo clippy --all-targets -- -D warnings` (`exit_code: 0`), `cargo test` (`exit_code: 0`), `pnpm run check` (`0 errors and 0 warnings`, `exit_code: 0`), and `pnpm run build` (`exit_code: 0`)."
        ),
    })

    row_id = f"v20_fs_{dom.split}_{dom.slug}_v{variant}"
    row = {
        "id": row_id,
        "domain": "core_stack",
        "workstream": "v20_fullstack_rust_svelte",
        "source_pool": "v20_fullstack_rust_svelte",
        "task_family_id": f"v20_fs_fam_{dom.slug}_v{variant}",
        "mode": "think",
        "tools": FORGE_ACP_TOOLS,
        "messages": messages,
    }
    receipt = {
        "id": row_id,
        "family": "fullstack_rust_svelte",
        "domain": dom.slug,
        "axum_ver": dom.axum_ver,
        "commands": [
            {"cmd": "cargo clippy --all-targets -- -D warnings", "exit_code": rc_clippy},
            {"cmd": "cargo test", "exit_code": rc_test},
            {"cmd": "svelte-check --tsconfig ./tsconfig.json", "exit_code": rc_sv},
            {"cmd": "vite build", "exit_code": rc_vb},
        ],
        "output_sha256": hashlib.sha256((out_clippy + out_test + out_sv + out_vb).encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 2a: Rust Axum 0.7/0.8 + Tokio Focused Builds (REAL clippy + test)
# ---------------------------------------------------------------------------

def build_rust_only_trajectory(dom: DomainSpec, arch: int) -> tuple[dict[str, Any], dict[str, Any]]:
    rust_files = make_rust_files(dom, arch)
    ws_virtual = f"{dom.ws_dir}-rs-{arch}"

    with tempfile.TemporaryDirectory(prefix=f"v20_rs_{dom.slug}_{arch}_") as td:
        tdp = Path(td)
        _write_files(tdp, rust_files)
        rc_clippy, out_clippy = _run_rust_cmd(
            tdp / "api", dom.axum_ver, ["clippy", "--all-targets", "--", "-D", "warnings"], ws_virtual, tdp
        )
        if rc_clippy != 0:
            raise RuntimeError(f"Rust-only clippy failed ({dom.slug} a{arch}):\n{out_clippy}")
        rc_test, out_test = _run_rust_cmd(tdp / "api", dom.axum_ver, ["test"], ws_virtual, tdp)
        if rc_test != 0:
            raise RuntimeError(f"Rust-only test failed ({dom.slug} a{arch}):\n{out_test}")

    arch_notes = [
        "single-file `api/src/main.rs` with `AppState` and `tower::ServiceExt::oneshot` tests",
        "modular `api/src/models.rs` (`ApiError` implementing `IntoResponse`) + `api/src/main.rs` with `/summary` metrics",
        "3-module `models.rs` + `handlers.rs` + `main.rs` with `RwLock` and `?min_value=` query filtering",
        f"structured `LedgerState` with sequential IDs" + (" and Axum 0.8 `/{id}` lookup route" if dom.axum_ver == "0.8" else ""),
    ]
    user_p = (
        f"Implement the `{dom.app_title}` Rust Edition 2024 HTTP API inside `{ws_virtual}/api/` using `axum = \"{dom.axum_ver}\"`, "
        f"structured as a {arch_notes[arch]}.\n"
        f"Handle `/health` and `{dom.route_path}` for `{dom.entity}` (`{dom.str_field_a}`, `{dom.str_field_b}`, `{dom.num_field}`), "
        "return 422 on invalid payloads and 201 on creation, avoid `.unwrap()`/`.expect()` in production handlers, and verify with `cargo clippy --all-targets -- -D warnings` and `cargo test`."
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": forge_acp_system_prompt(ws_virtual)},
        {"role": "user", "content": user_p},
        {
            "role": "assistant",
            "reasoning_content": f"Check `{ws_virtual}` via `find_files` before creating `api/Cargo.toml` and source modules.",
            "content": "",
            "tool_calls": [{"id": f"c_rs_{dom.slug}_{arch}_1", "type": "function", "function": {"name": "find_files", "arguments": {"pattern": "*"}}}],
        },
        {"role": "tool", "name": "find_files", "content": "(no matching files)"},
    ]

    seq = 2
    for path, content in rust_files.items():
        cid = f"c_rs_{dom.slug}_{arch}_{seq}"
        seq += 1
        messages.append({
            "role": "assistant",
            "reasoning_content": f"Create `{path}` cleanly for `{dom.crate_name}` using idiomatic Axum {dom.axum_ver} extractors and error tuples.",
            "content": "",
            "tool_calls": [{"id": cid, "type": "function", "function": {"name": "write_file", "arguments": {"path": path, "content": content}}}],
        })
        messages.append({"role": "tool", "name": "write_file", "content": f"Wrote {path} ({len(content)} bytes)"})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Run `cargo clippy --all-targets -- -D warnings` inside `api/` to verify compilation and strict lints.",
        "content": "",
        "tool_calls": [{"id": f"c_rs_{dom.slug}_{arch}_{seq}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo clippy --all-targets -- -D warnings"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_clippy})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Clippy succeeded with exit_code 0. Run `cargo test` inside `api/` to verify all integration tests pass.",
        "content": "",
        "tool_calls": [{"id": f"c_rs_{dom.slug}_{arch}_{seq + 1}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo test"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_test})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Both `cargo clippy --all-targets -- -D warnings` and `cargo test` exited 0. Report the files and verification summary concisely.",
        "content": (
            f"Implemented `{dom.crate_name}` (`axum = \"{dom.axum_ver}\"`, Rust Edition 2024) in `{ws_virtual}/api/`:\n"
            f"- Files written: `{', '.join(rust_files.keys())}`.\n"
            "- Verified `cd api && cargo clippy --all-targets -- -D warnings` (`exit_code: 0`) and `cd api && cargo test` (`exit_code: 0`)."
        ),
    })

    row_id = f"v20_rs_{dom.split}_{dom.slug}_a{arch}"
    row = {
        "id": row_id,
        "domain": "core_stack",
        "workstream": "v20_rust_axum_build",
        "source_pool": "v20_rust_axum_build",
        "task_family_id": f"v20_rs_fam_{dom.slug}_a{arch}",
        "mode": "think",
        "tools": FORGE_ACP_TOOLS,
        "messages": messages,
    }
    receipt = {
        "id": row_id,
        "family": "rust_axum_build",
        "domain": dom.slug,
        "axum_ver": dom.axum_ver,
        "commands": [
            {"cmd": "cargo clippy --all-targets -- -D warnings", "exit_code": rc_clippy},
            {"cmd": "cargo test", "exit_code": rc_test},
        ],
        "output_sha256": hashlib.sha256((out_clippy + out_test).encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 2b: Svelte 5.60 + Vite 8 + Pure CSS Builds (REAL svelte-check + build)
# ---------------------------------------------------------------------------

def build_svelte_only_trajectory(dom: DomainSpec, arch: int) -> tuple[dict[str, Any], dict[str, Any]]:
    sv_files = make_svelte_files(dom, arch)
    ws_virtual = f"{dom.ws_dir}-sv-{arch}"

    with tempfile.TemporaryDirectory(prefix=f"v20_sv_{dom.slug}_{arch}_") as td:
        tdp = Path(td)
        _write_files(tdp, sv_files)
        rc_sv, out_sv = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "svelte-check"), "--tsconfig", "./tsconfig.json"], ws_virtual, tdp
        )
        if rc_sv != 0 or "0 errors and 0 warnings" not in out_sv:
            raise RuntimeError(f"Svelte-only svelte-check failed ({dom.slug} a{arch}):\n{out_sv}")
        rc_vb, out_vb = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "vite"), "build"], ws_virtual, tdp
        )
        if rc_vb != 0:
            raise RuntimeError(f"Svelte-only vite build failed ({dom.slug} a{arch}):\n{out_vb}")

    arch_descriptions = [
        "form entry panel with `$state`, `$derived`, `$derived.by`, and keyed `#each` rows",
        "multi-component layout with `$props()` child component, `{#snippet}`/`{@render}`, and `$effect` interval cleanup",
        f"live API table fetching `{dom.route_path}` via `AbortController` in `$effect` plus search filtering",
        "threshold-filtered card grid with sort toggle and reactive peak computation",
    ]
    user_p = (
        f"Build the `{dom.app_title}` Svelte 5 + Vite frontend under `{ws_virtual}/web/` as a "
        f"{arch_descriptions[arch]}.\n"
        "Use strict TypeScript, Svelte 5 runes (`$state`, `$derived`, `$effect`), native DOM event attributes (`onclick`, `oninput`, `onsubmit`), "
        "and vanilla CSS custom properties (no Tailwind, no `svelte.config.js`). Verify with `pnpm run check` and `pnpm run build`."
    )

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": forge_acp_system_prompt(ws_virtual)},
        {"role": "user", "content": user_p},
        {
            "role": "assistant",
            "reasoning_content": f"Check `{ws_virtual}` with `find_files` before scaffolding `web/`.",
            "content": "",
            "tool_calls": [{"id": f"c_sv_{dom.slug}_{arch}_1", "type": "function", "function": {"name": "find_files", "arguments": {"pattern": "*"}}}],
        },
        {"role": "tool", "name": "find_files", "content": "(no matching files)"},
    ]

    sv_items = list(sv_files.items())
    seq = 2
    for b_idx in range(0, len(sv_items), 3):
        batch = sv_items[b_idx : b_idx + 3]
        tcs = []
        for path, content in batch:
            tcs.append({"id": f"c_sv_{dom.slug}_{arch}_{seq}", "type": "function", "function": {"name": "write_file", "arguments": {"path": path, "content": content}}})
            seq += 1
        messages.append({
            "role": "assistant",
            "reasoning_content": f"Write {', '.join(p for p, _ in batch)} with strict TypeScript and idiomatic Svelte 5 runes.",
            "content": "",
            "tool_calls": tcs,
        })
        for path, content in batch:
            messages.append({"role": "tool", "name": "write_file", "content": f"Wrote {path} ({len(content)} bytes)"})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Run `pnpm install && pnpm run check` inside `web/` to execute `svelte-check`.",
        "content": "",
        "tool_calls": [{"id": f"c_sv_{dom.slug}_{arch}_{seq}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm install && pnpm run check"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_sv})

    messages.append({
        "role": "assistant",
        "reasoning_content": "`svelte-check` passed with 0 errors and 0 warnings. Run `pnpm run build` to verify the Vite production bundle.",
        "content": "",
        "tool_calls": [{"id": f"c_sv_{dom.slug}_{arch}_{seq + 1}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm run build"}}}],
    })
    messages.append({"role": "tool", "name": "run_command", "content": out_vb})

    messages.append({
        "role": "assistant",
        "reasoning_content": "Both `pnpm run check` and `pnpm run build` succeeded cleanly. Provide a concise final summary.",
        "content": (
            f"Scaffolded `{dom.app_title}` Svelte 5 + Vite frontend in `{ws_virtual}/web/`:\n"
            f"- Files created: `{', '.join(sv_files.keys())}`.\n"
            "- Verified `cd web && pnpm run check` (`0 errors and 0 warnings`, `exit_code: 0`) and `cd web && pnpm run build` (`exit_code: 0`)."
        ),
    })

    row_id = f"v20_sv_{dom.split}_{dom.slug}_a{arch}"
    row = {
        "id": row_id,
        "domain": "core_stack",
        "workstream": "v20_svelte5_vite_build",
        "source_pool": "v20_svelte5_vite_build",
        "task_family_id": f"v20_sv_fam_{dom.slug}_a{arch}",
        "mode": "think",
        "tools": FORGE_ACP_TOOLS,
        "messages": messages,
    }
    receipt = {
        "id": row_id,
        "family": "svelte5_vite_build",
        "domain": dom.slug,
        "commands": [
            {"cmd": "svelte-check --tsconfig ./tsconfig.json", "exit_code": rc_sv},
            {"cmd": "vite build", "exit_code": rc_vb},
        ],
        "output_sha256": hashlib.sha256((out_sv + out_vb).encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 3a: Real Rust/Axum Compiler Error Recovery via Surgical edit_file
# ---------------------------------------------------------------------------

def build_rust_recovery_trajectory(dom: DomainSpec, bug_kind: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Seed a real Rust/Axum bug, run REAL failing cargo clippy/test, patch via surgical edit_file, re-run until exit 0."""
    base_files = make_rust_files(dom, 0)
    ws_virtual = f"{dom.ws_dir}-rsfix-{bug_kind}"
    clean_main = base_files["api/src/main.rs"]

    if bug_kind == 0:
        # Bug R1: Mismatched State<()> extractor on handler while Router uses AppState (exact r19 failure!)
        search_clean = f"async fn list_{dom.plural}(State(state): State<AppState>) -> (StatusCode, Json<Vec<{dom.entity}>>) {{"
        buggy_line = f"async fn list_{dom.plural}(State(_state): State<()>) -> (StatusCode, Json<Vec<{dom.entity}>>) {{\n    let state = AppState::default();"
        broken_main = clean_main.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        fail_cmd_args = ["clippy", "--all-targets", "--", "-D", "warnings"]
        fail_cmd_str = "cd api && cargo clippy --all-targets -- -D warnings"
        diag_reason = "The compiler error shows `list_*` extracts `State<()>` while the router attaches `AppState`. Patch only the handler signature via `edit_file` to extract `State(state): State<AppState>` and remove the dummy local state."
        summary_fix = "Fixed the mismatched `State<()>` extractor in `api/src/main.rs` to `State(state): State<AppState>` via surgical `edit_file`"
    elif bug_kind == 1:
        # Bug R2: Calling `.status(422)` on `Json(...)` instead of `(StatusCode::UNPROCESSABLE_ENTITY, Json(...))` (exact r19 failure!)
        search_clean = (
            "        return (\n"
            "            StatusCode::UNPROCESSABLE_ENTITY,\n"
            "            Json(ErrorBody {\n"
            f'                error: "{dom.num_field} must be greater than zero".to_string(),\n'
            "            }),\n"
            "        )\n"
            "            .into_response();"
        )
        buggy_block = (
            "        return Json(ErrorBody {\n"
            f'            error: "{dom.num_field} must be greater than zero".to_string(),\n'
            "        })\n"
            "        .status(422)\n"
            "        .into_response();"
        )
        broken_main = clean_main.replace(search_clean, buggy_block, 1)
        edit_search = buggy_block
        edit_replace = search_clean
        fail_cmd_args = ["clippy", "--all-targets", "--", "-D", "warnings"]
        fail_cmd_str = "cd api && cargo clippy --all-targets -- -D warnings"
        diag_reason = "`axum::Json` does not have a `.status(422)` method. Replace that return expression via surgical `edit_file` with the standard `(StatusCode::UNPROCESSABLE_ENTITY, Json(ErrorBody { ... })).into_response()` tuple."
        summary_fix = "Replaced the invalid `Json(...).status(422)` call in `api/src/main.rs` with `(StatusCode::UNPROCESSABLE_ENTITY, Json(...)).into_response()`"
    elif bug_kind == 2:
        # Bug R3: Unbound state variable inside handler (`items` used without destructuring `state.items`) (exact r19 failure!)
        search_clean = "        let guard = state.items.lock().await;"
        buggy_block = "        let guard = items.lock().await;"
        broken_main = clean_main.replace(search_clean, buggy_block, 1)
        edit_search = buggy_block
        edit_replace = search_clean
        fail_cmd_args = ["clippy", "--all-targets", "--", "-D", "warnings"]
        fail_cmd_str = "cd api && cargo clippy --all-targets -- -D warnings"
        diag_reason = "The compiler reports `cannot find value 'items' in this scope` inside the list handler because the collection lives on `state.items`. Fix that single line with `edit_file`."
        summary_fix = "Fixed the unbound `items` reference in `api/src/main.rs` to `state.items.lock().await`"
    elif bug_kind == 3:
        # Bug R4: Use of moved value `payload` when constructing response (exact r19 failure!)
        search_clean = (
            f"        let record = {dom.entity} {{\n"
            "            id: next_id,\n"
            f"            {dom.str_field_a}: field_a.to_string(),\n"
            f"            {dom.str_field_b}: field_b.to_string(),\n"
            f"            {dom.num_field}: payload.{dom.num_field},\n"
            "        };\n"
            "        guard.push(record.clone());\n"
            "        record"
        )
        buggy_block = (
            f"        let record = {dom.entity} {{\n"
            "            id: next_id,\n"
            f"            {dom.str_field_a}: payload.{dom.str_field_a},\n"
            f"            {dom.str_field_b}: payload.{dom.str_field_b},\n"
            f"            {dom.num_field}: payload.{dom.num_field},\n"
            "        };\n"
            "        guard.push(record);\n"
            f"        {dom.entity} {{\n"
            "            id: next_id,\n"
            f"            {dom.str_field_a}: payload.{dom.str_field_a},\n"
            f"            {dom.str_field_b}: payload.{dom.str_field_b},\n"
            f"            {dom.num_field}: payload.{dom.num_field},\n"
            "        }"
        )
        broken_main = clean_main.replace(search_clean, buggy_block, 1)
        edit_search = buggy_block
        edit_replace = search_clean
        fail_cmd_args = ["clippy", "--all-targets", "--", "-D", "warnings"]
        fail_cmd_str = "cd api && cargo clippy --all-targets -- -D warnings"
        diag_reason = "Rust rejects reusing moved fields of `payload` after moving them into `record`. Clone `record` before pushing into the vector via surgical `edit_file`."
        summary_fix = "Resolved the use-of-moved-value error in `api/src/main.rs` by pushing `record.clone()` and returning `record`"
    else:
        # Bug R5: Clippy -D warnings (`needless_return` + `unused_mut`) + wrong status code 200 instead of 201 caught by cargo test!
        search_clean = "    (StatusCode::CREATED, Json(created)).into_response()"
        buggy_block = "    let mut _unused = 1;\n    return (StatusCode::OK, Json(created)).into_response();"
        broken_main = clean_main.replace(search_clean, buggy_block, 1)
        edit_search = buggy_block
        edit_replace = search_clean
        fail_cmd_args = ["clippy", "--all-targets", "--", "-D", "warnings"]
        fail_cmd_str = "cd api && cargo clippy --all-targets -- -D warnings"
        diag_reason = "Clippy under `-D warnings` flags the unused mutable binding and needless `return`, and the handler also returns `StatusCode::OK` instead of `StatusCode::CREATED`. Patch that block surgically with `edit_file`."
        summary_fix = "Removed the unused mutable variable and needless `return`, and restored `StatusCode::CREATED` in `api/src/main.rs`"

    if broken_main == clean_main:
        raise RuntimeError(f"Failed to seed Rust bug_kind={bug_kind} on {dom.slug}")

    broken_files = dict(base_files)
    broken_files["api/src/main.rs"] = broken_main

    with tempfile.TemporaryDirectory(prefix=f"v20_rsfix_{dom.slug}_{bug_kind}_") as td:
        tdp = Path(td)
        _write_files(tdp, broken_files)

        rc_fail, out_fail = _run_rust_cmd(tdp / "api", dom.axum_ver, fail_cmd_args, ws_virtual, tdp)
        if rc_fail == 0:
            raise RuntimeError(f"Expected seeded Rust bug_kind={bug_kind} on {dom.slug} to FAIL, but it passed!")

        numbered_broken = _number_lines(broken_main)
        _apply_edit(tdp, "api/src/main.rs", edit_search, edit_replace)

        rc_clippy_ok, out_clippy_ok = _run_rust_cmd(
            tdp / "api", dom.axum_ver, ["clippy", "--all-targets", "--", "-D", "warnings"], ws_virtual, tdp
        )
        if rc_clippy_ok != 0:
            raise RuntimeError(f"Post-edit Rust clippy failed ({dom.slug} b{bug_kind}):\n{out_clippy_ok}")

        rc_test_ok, out_test_ok = _run_rust_cmd(tdp / "api", dom.axum_ver, ["test"], ws_virtual, tdp)
        if rc_test_ok != 0:
            raise RuntimeError(f"Post-edit Rust test failed ({dom.slug} b{bug_kind}):\n{out_test_ok}")

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": forge_acp_system_prompt(ws_virtual)},
        {
            "role": "user",
            "content": (
                f"`{dom.crate_name}` inside `{ws_virtual}/api/` is failing `{fail_cmd_str}`. "
                "Reproduce the failure, inspect the exact lines in `api/src/main.rs`, apply a surgical `edit_file` fix "
                "(do not rewrite the whole file), and verify both `cargo clippy --all-targets -- -D warnings` and `cargo test` exit 0."
            ),
        },
        {
            "role": "assistant",
            "reasoning_content": f"Reproduce the failure first by running `{fail_cmd_str}` to inspect the exact compiler diagnostic.",
            "content": "",
            "tool_calls": [{"id": f"c_rf_{dom.slug}_{bug_kind}_1", "type": "function", "function": {"name": "run_command", "arguments": {"command": fail_cmd_str}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_fail},
        {
            "role": "assistant",
            "reasoning_content": "Read `api/src/main.rs` via `read_file` to inspect the exact failing lines reported by the compiler before patching.",
            "content": "",
            "tool_calls": [{"id": f"c_rf_{dom.slug}_{bug_kind}_2", "type": "function", "function": {"name": "read_file", "arguments": {"path": "api/src/main.rs"}}}],
        },
        {"role": "tool", "name": "read_file", "content": numbered_broken},
        {
            "role": "assistant",
            "reasoning_content": diag_reason,
            "content": "",
            "tool_calls": [
                {
                    "id": f"c_rf_{dom.slug}_{bug_kind}_3",
                    "type": "function",
                    "function": {
                        "name": "edit_file",
                        "arguments": {
                            "path": "api/src/main.rs",
                            "search": edit_search,
                            "replace": edit_replace,
                        },
                    },
                }
            ],
        },
        {"role": "tool", "name": "edit_file", "content": "Applied exact replacement in api/src/main.rs."},
        {
            "role": "assistant",
            "reasoning_content": "Re-run `cargo clippy --all-targets -- -D warnings` inside `api/` to verify the surgical fix compiles cleanly.",
            "content": "",
            "tool_calls": [{"id": f"c_rf_{dom.slug}_{bug_kind}_4", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo clippy --all-targets -- -D warnings"}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_clippy_ok},
        {
            "role": "assistant",
            "reasoning_content": "Clippy passed with exit_code 0. Now run `cargo test` inside `api/` to confirm all integration tests pass.",
            "content": "",
            "tool_calls": [{"id": f"c_rf_{dom.slug}_{bug_kind}_5", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd api && cargo test"}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_test_ok},
        {
            "role": "assistant",
            "reasoning_content": "Both `cargo clippy` and `cargo test` returned exit_code 0 after the surgical edit. Summarize clearly.",
            "content": (
                f"{summary_fix}.\n"
                "- Re-verified `cd api && cargo clippy --all-targets -- -D warnings` (`exit_code: 0`) and `cd api && cargo test` (`exit_code: 0`)."
            ),
        },
    ]

    row_id = f"v20_rsfix_{dom.split}_{dom.slug}_b{bug_kind}"
    row = {
        "id": row_id,
        "domain": "audit_bugfix",
        "workstream": "v20_rust_compile_recovery",
        "source_pool": "v20_rust_compile_recovery",
        "task_family_id": f"v20_rsfix_fam_{dom.slug}_b{bug_kind}",
        "mode": "think",
        "tools": FORGE_ACP_TOOLS,
        "messages": messages,
    }
    receipt = {
        "id": row_id,
        "family": "rust_compile_recovery",
        "domain": dom.slug,
        "bug_kind": bug_kind,
        "commands": [
            {"cmd": fail_cmd_str, "exit_code": rc_fail, "phase": "repro_fail"},
            {"cmd": "cargo clippy --all-targets -- -D warnings", "exit_code": rc_clippy_ok, "phase": "verify_pass"},
            {"cmd": "cargo test", "exit_code": rc_test_ok, "phase": "verify_pass"},
        ],
        "output_sha256": hashlib.sha256((out_fail + out_clippy_ok + out_test_ok).encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 3b: Real Svelte 5/Vite Compiler Error Recovery via Surgical edit_file
# ---------------------------------------------------------------------------

def build_svelte_recovery_trajectory(dom: DomainSpec, bug_kind: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Seed a real Svelte 5/TS bug, run REAL failing svelte-check, patch via surgical edit_file, re-run svelte-check + vite build."""
    base_files = make_svelte_files(dom, 0)
    ws_virtual = f"{dom.ws_dir}-svfix-{bug_kind}"
    clean_app = base_files["web/src/App.svelte"]
    wrong_subdir_step = False

    if bug_kind == 0:
        # Bug S1: `$derived let totalRaw = ...` (exact r19 failure!)
        search_clean = f"  let totalRaw = $derived(records.reduce((sum, item) => sum + item.{dom.num_field}, 0));"
        buggy_line = f"  $derived let totalRaw = records.reduce((sum, item) => sum + item.{dom.num_field}, 0);"
        broken_app = clean_app.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        diag_reason = "`svelte-check` fails on the invalid rune declaration syntax. In Svelte 5, derived values use `let name = $derived(expr)` rather than placing the rune before `let`. Patch only that line via `edit_file`."
        summary_fix = "Fixed the invalid `$derived` declaration in `web/src/App.svelte` to `let totalRaw = $derived(...)` via surgical `edit_file`"
    elif bug_kind == 1:
        # Bug S2: `oninput={$effect((e) => ...)}` (exact r19 failure!)
        search_clean = "        oninput={(e: Event) => { fieldA = (e.currentTarget as HTMLInputElement).value; }}"
        buggy_line = "        oninput={$effect((e: Event) => { fieldA = (e.currentTarget as HTMLInputElement).value; })}"
        broken_app = clean_app.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        diag_reason = "`svelte-check` reports `$effect(...)` cannot be used as an event attribute expression. Pass a plain arrow callback directly to `oninput` via surgical `edit_file`."
        summary_fix = "Replaced the invalid `$effect` wrapper inside `oninput` in `web/src/App.svelte` with a direct event callback"
    elif bug_kind == 2:
        # Bug S3: `import { $state } from 'svelte';` (exact r19 export smoke failure!)
        search_clean = '<script lang="ts">'
        buggy_line = '<script lang="ts">\n  import { $state } from \'svelte\';'
        broken_app = clean_app.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        diag_reason = "Svelte 5 runes are compiler built-ins and must never be imported from `'svelte'`. Remove the invalid rune import line via surgical `edit_file`."
        summary_fix = "Removed the invalid rune import from `'svelte'` in `web/src/App.svelte` via surgical `edit_file`"
    elif bug_kind == 3:
        # Bug S4: TypeScript strict type mismatch (`e.target.value` without HTMLInputElement narrowing)
        search_clean = "        oninput={(e: Event) => { fieldB = (e.currentTarget as HTMLInputElement).value; }}"
        buggy_line = "        oninput={(e: Event) => { fieldB = e.target.value; }}"
        broken_app = clean_app.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        diag_reason = "Strict TypeScript rejects `e.target.value` because `EventTarget | null` lacks `.value`. Narrow `e.currentTarget as HTMLInputElement` on that single line via `edit_file`."
        summary_fix = "Narrowed `e.currentTarget as HTMLInputElement` in `web/src/App.svelte` to satisfy strict TypeScript in `svelte-check`"
    else:
        # Bug S5: Wrong subdir recovery (`cd frontend` fails -> `find_files` reveals `web/`) + broken TS return type in `removeItem`
        wrong_subdir_step = True
        search_clean = "  function removeItem(id: number) {"
        buggy_line = "  function removeItem(id: string) {"
        broken_app = clean_app.replace(search_clean, buggy_line, 1)
        edit_search = buggy_line
        edit_replace = search_clean
        diag_reason = "`svelte-check` reports `Argument of type 'number' is not assignable to parameter of type 'string'` on `removeItem(item.id)`. Patch the parameter type to `number` with `edit_file`."
        summary_fix = "Located the actual `web/` directory via `find_files` and fixed the `removeItem(id: number)` parameter type in `web/src/App.svelte`"

    if broken_app == clean_app:
        raise RuntimeError(f"Failed to seed Svelte bug_kind={bug_kind} on {dom.slug}")

    broken_files = dict(base_files)
    broken_files["web/src/App.svelte"] = broken_app

    with tempfile.TemporaryDirectory(prefix=f"v20_svfix_{dom.slug}_{bug_kind}_") as td:
        tdp = Path(td)
        _write_files(tdp, broken_files)

        rc_fail, out_fail = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "svelte-check"), "--tsconfig", "./tsconfig.json"], ws_virtual, tdp
        )
        if rc_fail == 0:
            raise RuntimeError(f"Expected seeded Svelte bug_kind={bug_kind} on {dom.slug} to FAIL, but it passed!")

        numbered_broken = _number_lines(broken_app)
        _apply_edit(tdp, "web/src/App.svelte", edit_search, edit_replace)

        rc_sv_ok, out_sv_ok = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "svelte-check"), "--tsconfig", "./tsconfig.json"], ws_virtual, tdp
        )
        if rc_sv_ok != 0 or "0 errors and 0 warnings" not in out_sv_ok:
            raise RuntimeError(f"Post-edit svelte-check failed ({dom.slug} b{bug_kind}):\n{out_sv_ok}")

        rc_vb_ok, out_vb_ok = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "vite"), "build"], ws_virtual, tdp
        )
        if rc_vb_ok != 0:
            raise RuntimeError(f"Post-edit vite build failed ({dom.slug} b{bug_kind}):\n{out_vb_ok}")

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": forge_acp_system_prompt(ws_virtual)},
        {
            "role": "user",
            "content": (
                f"The Svelte 5 frontend for `{dom.app_title}` in `{ws_virtual}` is failing type/rune checks. "
                "Reproduce the error, read `web/src/App.svelte`, patch ONLY the broken line via `edit_file`, "
                "and verify both `pnpm run check` and `pnpm run build` exit 0."
            ),
        },
    ]

    seq = 1
    if wrong_subdir_step:
        messages.append({
            "role": "assistant",
            "reasoning_content": "Discover the actual frontend directory layout with `find_files` before running checks.",
            "content": "",
            "tool_calls": [{"id": f"c_sf_{dom.slug}_{bug_kind}_{seq}", "type": "function", "function": {"name": "find_files", "arguments": {"pattern": "*"}}}],
        })
        messages.append({"role": "tool", "name": "find_files", "content": "\n".join(sorted(broken_files.keys()))})
        seq += 1

    messages.extend([
        {
            "role": "assistant",
            "reasoning_content": "Run `cd web && pnpm run check` to capture the exact `svelte-check` diagnostic.",
            "content": "",
            "tool_calls": [{"id": f"c_sf_{dom.slug}_{bug_kind}_{seq}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm run check"}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_fail},
        {
            "role": "assistant",
            "reasoning_content": "Inspect `web/src/App.svelte` with `read_file` to verify the exact source line before applying a surgical edit.",
            "content": "",
            "tool_calls": [{"id": f"c_sf_{dom.slug}_{bug_kind}_{seq + 1}", "type": "function", "function": {"name": "read_file", "arguments": {"path": "web/src/App.svelte"}}}],
        },
        {"role": "tool", "name": "read_file", "content": numbered_broken},
        {
            "role": "assistant",
            "reasoning_content": diag_reason,
            "content": "",
            "tool_calls": [
                {
                    "id": f"c_sf_{dom.slug}_{bug_kind}_{seq + 2}",
                    "type": "function",
                    "function": {
                        "name": "edit_file",
                        "arguments": {
                            "path": "web/src/App.svelte",
                            "search": edit_search,
                            "replace": edit_replace,
                        },
                    },
                }
            ],
        },
        {"role": "tool", "name": "edit_file", "content": "Applied exact replacement in web/src/App.svelte."},
        {
            "role": "assistant",
            "reasoning_content": "Re-run `cd web && pnpm run check` to confirm `svelte-check` now passes with 0 errors and 0 warnings.",
            "content": "",
            "tool_calls": [{"id": f"c_sf_{dom.slug}_{bug_kind}_{seq + 3}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm run check"}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_sv_ok},
        {
            "role": "assistant",
            "reasoning_content": "`svelte-check` passed cleanly. Run `cd web && pnpm run build` to verify the production Vite bundle.",
            "content": "",
            "tool_calls": [{"id": f"c_sf_{dom.slug}_{bug_kind}_{seq + 4}", "type": "function", "function": {"name": "run_command", "arguments": {"command": "cd web && pnpm run build"}}}],
        },
        {"role": "tool", "name": "run_command", "content": out_vb_ok},
        {
            "role": "assistant",
            "reasoning_content": "Both `pnpm run check` and `pnpm run build` returned exit_code 0. Report the fix concisely.",
            "content": (
                f"{summary_fix}.\n"
                "- Re-verified `cd web && pnpm run check` (`0 errors and 0 warnings`, `exit_code: 0`) and `cd web && pnpm run build` (`exit_code: 0`)."
            ),
        },
    ])

    row_id = f"v20_svfix_{dom.split}_{dom.slug}_b{bug_kind}"
    row = {
        "id": row_id,
        "domain": "audit_bugfix",
        "workstream": "v20_svelte5_compile_recovery",
        "source_pool": "v20_svelte5_compile_recovery",
        "task_family_id": f"v20_svfix_fam_{dom.slug}_b{bug_kind}",
        "mode": "think",
        "tools": FORGE_ACP_TOOLS,
        "messages": messages,
    }
    receipt = {
        "id": row_id,
        "family": "svelte5_compile_recovery",
        "domain": dom.slug,
        "bug_kind": bug_kind,
        "commands": [
            {"cmd": "svelte-check --tsconfig ./tsconfig.json", "exit_code": rc_fail, "phase": "repro_fail"},
            {"cmd": "svelte-check --tsconfig ./tsconfig.json", "exit_code": rc_sv_ok, "phase": "verify_pass"},
            {"cmd": "vite build", "exit_code": rc_vb_ok, "phase": "verify_pass"},
        ],
        "output_sha256": hashlib.sha256((out_fail + out_sv_ok + out_vb_ok).encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 4a: Concise Direct-Code mode="instruct" (tools=None) Svelte 5 + Axum 0.8
# ---------------------------------------------------------------------------

def build_direct_svelte5_snippet(dom: DomainSpec, idx: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build & svelte-check-verify a concise direct Svelte 5 component for mode='instruct'."""
    component = f'''<script lang="ts">
  interface {dom.entity} {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let items = $state<{dom.entity}[]>([
    {{ id: 1, {dom.str_field_a}: '{dom.str_sample_a}', {dom.str_field_b}: '{dom.str_sample_b}', {dom.num_field}: {dom.num_sample} }},
  ]);
  let draftA = $state('');
  let draftVal = $state('{dom.num_sample}');

  let total = $derived(items.reduce((sum, entry) => sum + entry.{dom.num_field}, 0));

  function addEntry() {{
    const name = draftA.trim();
    const val = Number(draftVal);
    if (!name || !Number.isFinite(val) || val <= 0) return;
    items = [...items, {{ id: items.length + 1, {dom.str_field_a}: name, {dom.str_field_b}: '{dom.str_sample_b}', {dom.num_field}: Math.round(val) }}];
    draftA = '';
  }}
</script>

<section class="panel">
  <header class="head">
    <h2>{dom.app_title}</h2>
    <span>Total: {{total}} {dom.num_unit}</span>
  </header>

  <div class="controls">
    <input
      type="text"
      value={{draftA}}
      oninput={{(e: Event) => {{ draftA = (e.currentTarget as HTMLInputElement).value; }}}}
      placeholder="{dom.str_label_a}"
    />
    <input
      type="number"
      min="1"
      value={{draftVal}}
      oninput={{(e: Event) => {{ draftVal = (e.currentTarget as HTMLInputElement).value; }}}}
    />
    <button type="button" onclick={{addEntry}}>Add</button>
  </div>

  <ul>
    {{#each items as item (item.id)}}
      <li><strong>{{item.{dom.str_field_a}}}</strong> — {{item.{dom.str_field_b}}} ({{item.{dom.num_field}}} {dom.num_unit})</li>
    {{/each}}
  </ul>
</section>

<style>
  .panel {{ display: grid; gap: 0.75rem; padding: 1rem; background: {dom.surface_hex}; color: {dom.ink_hex}; border: 1px solid #d7dde5; border-radius: 8px; }}
  .head {{ display: flex; justify-content: space-between; align-items: baseline; }}
  .controls {{ display: flex; gap: 0.5rem; }}
  input {{ padding: 0.4rem 0.6rem; border: 1px solid #cfd6df; border-radius: 5px; }}
  button {{ padding: 0.4rem 0.85rem; background: {dom.accent_hex}; color: #fff; border: none; border-radius: 5px; cursor: pointer; }}
  ul {{ margin: 0; padding-left: 1.2rem; display: grid; gap: 0.35rem; }}
</style>
'''
    files = make_svelte_base_files(dom)
    files["web/src/App.svelte"] = component
    with tempfile.TemporaryDirectory(prefix=f"v20_dir_sv_{dom.slug}_") as td:
        tdp = Path(td)
        _write_files(tdp, files)
        rc_sv, out_sv = _run_svelte_cmd(
            tdp / "web", [str(SVELTE_NODE_MODULES / ".bin" / "svelte-check"), "--tsconfig", "./tsconfig.json"], f"/tmp/{dom.slug}", tdp
        )
        if rc_sv != 0 or "0 errors and 0 warnings" not in out_sv:
            raise RuntimeError(f"Direct Svelte 5 snippet failed svelte-check ({dom.slug}):\n{out_sv}")

    sys_prompts = [
        "Output ONLY valid Svelte 5.60 component code using `$state`, `$derived`, native DOM event attributes (`onclick`, `oninput`), keyed `{#each items as item (item.id)}`, and vanilla CSS. Never import runes from `'svelte'`. No Tailwind, no Lucide, no Svelte 4.",
        "Return a clean, self-contained Svelte 5.60 runes component with strict TypeScript and scoped vanilla CSS. Use `$state` and `$derived` directly as compiler runes (never import them), and use native `onclick`/`oninput` attributes.",
    ]
    user_prompts = [
        f"Write a minimal Svelte 5 component rendering a reactive list for `{dom.app_title}` with a live total.",
        f"Create a concise Svelte 5 runes component to add and display `{dom.entity}` items with pure CSS styling.",
    ]
    row_id = f"v20_dir_sv_{dom.split}_{dom.slug}_{idx:02d}"
    row = {
        "id": row_id,
        "domain": "core_stack",
        "workstream": "v20_direct_codegen_instruct",
        "source_pool": "v20_direct_svelte5_instruct",
        "task_family_id": f"v20_dir_sv_fam_{dom.slug}",
        "mode": "instruct",
        "tools": None,
        "messages": [
            {"role": "system", "content": sys_prompts[idx % len(sys_prompts)]},
            {"role": "user", "content": user_prompts[idx % len(user_prompts)]},
            {"role": "assistant", "content": f"```svelte\n{component.strip()}\n```"},
        ],
    }
    receipt = {
        "id": row_id,
        "family": "direct_svelte5_instruct",
        "domain": dom.slug,
        "commands": [{"cmd": "svelte-check --tsconfig ./tsconfig.json", "exit_code": rc_sv}],
        "output_sha256": hashlib.sha256(out_sv.encode()).hexdigest()[:16],
    }
    return row, receipt


def build_direct_axum08_snippet(dom: DomainSpec, idx: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build & clippy-verify a concise direct Rust Edition 2024 + Axum 0.8 snippet for mode='instruct'."""
    rust_code = f'''use axum::{{
    extract::{{Path, State}},
    http::StatusCode,
    response::IntoResponse,
    routing::get,
    Json, Router,
}};
use serde::Serialize;
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Debug, Clone, Serialize)]
struct {dom.entity} {{
    id: u64,
    {dom.str_field_a}: String,
    {dom.num_field}: i64,
}}

#[derive(Clone, Default)]
struct AppState {{
    items: Arc<Mutex<Vec<{dom.entity}>>>,
}}

async fn get_{dom.slug}(
    State(state): State<AppState>,
    Path(id): Path<u64>,
) -> impl IntoResponse {{
    let found = {{
        let guard = state.items.lock().await;
        guard.iter().find(|item| item.id == id).cloned()
    }};
    match found {{
        Some(item) => (StatusCode::OK, Json(item)).into_response(),
        None => (StatusCode::NOT_FOUND, Json(serde_json::json!({{ "error": "not found" }}))).into_response(),
    }}
}}

fn router(state: AppState) -> Router {{
    Router::new()
        .route("{dom.route_path}/{{id}}", get(get_{dom.slug}))
        .with_state(state)
}}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {{
    let listener = tokio::net::TcpListener::bind("127.0.0.1:3000").await?;
    axum::serve(listener, router(AppState::default())).await?;
    Ok(())
}}
'''
    cargo_toml = (
        f'[package]\nname = "{dom.crate_name}_dir"\nversion = "0.1.0"\nedition = "2024"\n\n'
        '[dependencies]\naxum = "0.8"\ntokio = { version = "1", features = ["full"] }\n'
        'serde = { version = "1", features = ["derive"] }\nserde_json = "1"\n'
    )
    with tempfile.TemporaryDirectory(prefix=f"v20_dir_rs_{dom.slug}_") as td:
        tdp = Path(td)
        _write_files(tdp, {"api/Cargo.toml": cargo_toml, "api/src/main.rs": rust_code})
        rc_c, out_c = _run_rust_cmd(tdp / "api", "0.8", ["clippy", "--all-targets", "--", "-D", "warnings"], f"/tmp/{dom.slug}", tdp)
        if rc_c != 0:
            raise RuntimeError(f"Direct Axum 0.8 snippet failed clippy ({dom.slug}):\n{out_c}")

    row_id = f"v20_dir_rs_{dom.split}_{dom.slug}_{idx:02d}"
    row = {
        "id": row_id,
        "domain": "core_stack",
        "workstream": "v20_direct_codegen_instruct",
        "source_pool": "v20_direct_rust_axum_instruct",
        "task_family_id": f"v20_dir_rs_fam_{dom.slug}",
        "mode": "instruct",
        "tools": None,
        "messages": [
            {
                "role": "system",
                "content": "Output ONLY valid Rust 2024 + Axum 0.8 handler/router code using `{id}` path syntax, scoped Tokio Mutex locks, `(StatusCode, Json)` responses, and zero `.unwrap()`/`.expect()`.",
            },
            {
                "role": "user",
                "content": f"Write a minimal Axum 0.8 Router with `GET {dom.route_path}/{{id}}` returning `200 OK` or `404 NOT_FOUND` for `{dom.entity}`.",
            },
            {"role": "assistant", "content": f"```rust\n{rust_code.strip()}\n```"},
        ],
    }
    receipt = {
        "id": row_id,
        "family": "direct_rust_axum_instruct",
        "domain": dom.slug,
        "commands": [{"cmd": "cargo clippy --all-targets -- -D warnings", "exit_code": rc_c}],
        "output_sha256": hashlib.sha256(out_c.encode()).hexdigest()[:16],
    }
    return row, receipt


# ---------------------------------------------------------------------------
# Family 5: DivPO Compiler-Verified Coding Pairs (52 length-balanced think pairs)
# ---------------------------------------------------------------------------

def build_coding_divpo_pairs() -> list[dict[str, Any]]:
    """Build 52 length-balanced think-mode DivPO pairs contrasting clean Svelte 5 / Axum / edit_file vs real r19 failure patterns."""
    pairs: list[dict[str, Any]] = []
    domains = list(TRAIN_DOMAINS) + list(TRAIN_DOMAINS[:16])  # 52 slots

    for idx, dom in enumerate(domains):
        kind = idx % 4
        if kind == 0:
            # Clean Svelte 5 runes vs broken `$derived let` + `oninput={$effect(...)}`
            sys_p = "You are a Svelte 5 systems engineer. Write valid Svelte 5 runes with native event handlers and pure CSS."
            usr_p = f"Write the `<script>` and input block for `{dom.app_title}` computing a derived total from `{dom.num_field}`."
            chosen_code = (
                f"```svelte\n<script lang=\"ts\">\n"
                f"  let {dom.str_field_a} = $state('');\n"
                f"  let {dom.num_field} = $state(0);\n"
                f"  let scaled = $derived({dom.num_field} / {dom.num_divisor});\n"
                f"</script>\n\n"
                f"<p>Total: {{scaled}} {dom.num_display_unit}</p>\n"
                f"<input value={{{dom.str_field_a}}} oninput={{(e: Event) => {{ {dom.str_field_a} = (e.currentTarget as HTMLInputElement).value; }}}} />\n"
                f"<input type=\"number\" value={{{dom.num_field}}} oninput={{(e: Event) => {{ {dom.num_field} = Number((e.currentTarget as HTMLInputElement).value); }}}} />\n```"
            )
            rejected_code = (
                f"```svelte\n<script>\n"
                f"  import {{ $state }} from 'svelte';\n"
                f"  let {dom.str_field_a} = $state('');\n"
                f"  let {dom.num_field} = $state(0);\n"
                f"  $derived let scaled = {dom.num_field} / {dom.num_divisor};\n"
                f"</script>\n\n"
                f"<p>Total: {{scaled}} {dom.num_display_unit}</p>\n"
                f"<input value={{{dom.str_field_a}}} oninput={{$effect((e) => {{ {dom.str_field_a} = e.currentTarget.value; }})}} />\n"
                f"<input type=\"number\" value={{{dom.num_field}}} oninput={{$effect((e) => {{ {dom.num_field} = Number(e.currentTarget.value); }})}} />\n```"
            )
            c_think = f"Use compiler built-in Svelte 5 runes (`let x = $state(...)`, `let y = $derived(...)`) and direct `oninput` arrow handlers for `{dom.app_title}`."
            r_think = f"Import the rune helper and bind derived state and effect-wrapped input callbacks for `{dom.app_title}`."
            if idx % 2 == 0:
                c_think += " Never import runes or wrap event listeners inside `$effect`."
            else:
                r_think += " Declare the reactive total with `$derived let` before rendering the form inputs."
            fm = "broken_svelte5_rune_syntax"
        elif kind == 1:
            # Clean Axum `(StatusCode::UNPROCESSABLE_ENTITY, Json(...)).into_response()` vs broken `Json(...).status(422)`
            sys_p = "You are a Rust 2024 + Axum backend engineer. Return valid `IntoResponse` tuples with zero unwrap/expect."
            usr_p = f"Write the validation guard and 201 response in `create_{dom.slug}` for `{dom.entity}`."
            chosen_code = (
                f"```rust\n"
                f"if payload.{dom.num_field} <= 0 {{\n"
                f"    return (StatusCode::UNPROCESSABLE_ENTITY, Json(ErrorBody {{ error: \"{dom.num_field} must be positive\".into() }})).into_response();\n"
                f"}}\n"
                f"let record = {dom.entity} {{ id: next_id, {dom.str_field_a}: payload.{dom.str_field_a}, {dom.str_field_b}: payload.{dom.str_field_b}, {dom.num_field}: payload.{dom.num_field} }};\n"
                f"guard.push(record.clone());\n"
                f"(StatusCode::CREATED, Json(record)).into_response()\n```"
            )
            rejected_code = (
                f"```rust\n"
                f"if payload.{dom.num_field} <= 0 {{\n"
                f"    return axum::response::Json(serde_json::json!({{ \"error\": \"{dom.num_field} must be positive\" }})).status(422).into_response();\n"
                f"}}\n"
                f"let record = {dom.entity} {{ id: next_id, {dom.str_field_a}: payload.{dom.str_field_a}, {dom.str_field_b}: payload.{dom.str_field_b}, {dom.num_field}: payload.{dom.num_field} }};\n"
                f"guard.push(record);\n"
                f"Json(serde_json::to_value(&record).unwrap()).status(201)\n```"
            )
            c_think = f"In Axum, `Json<T>` has no `.status()` method; return `(StatusCode, Json<T>).into_response()` and clone `record` before pushing."
            r_think = f"Return `Json(...).status(422)` on invalid `{dom.num_field}` and `Json(...).status(201)` after pushing `record`."
            if idx % 2 == 0:
                c_think += " This avoids moved-value errors and panicking unwraps."
            else:
                r_think += " Serialize the record to JSON value and attach HTTP 201 directly."
            fm = "broken_axum_json_status_and_move"
        elif kind == 2:
            # Clean Axum `State(state): State<AppState>` vs broken `State(_state): State<()>` + unbound variable
            sys_p = "You are a Rust 2024 + Axum backend engineer. Keep Router state types aligned across every handler."
            usr_p = f"Implement `list_{dom.plural}` reading from `AppState {{ items: Arc<Mutex<Vec<{dom.entity}>>> }}`."
            chosen_code = (
                f"```rust\n"
                f"async fn list_{dom.plural}(State(state): State<AppState>) -> (StatusCode, Json<Vec<{dom.entity}>>) {{\n"
                f"    let snapshot = {{\n"
                f"        let guard = state.items.lock().await;\n"
                f"        guard.clone()\n"
                f"    }};\n"
                f"    (StatusCode::OK, Json(snapshot))\n"
                f"}}\n```"
            )
            rejected_code = (
                f"```rust\n"
                f"async fn list_{dom.plural}(State(_state): State<()>) -> Json<Vec<{dom.entity}>> {{\n"
                f"    let snapshot = {{\n"
                f"        let mut guard = items.lock().await;\n"
                f"        let copy = guard.clone();\n"
                f"        drop(guard);\n"
                f"        copy\n"
                f"    }};\n"
                f"    Json(snapshot)\n"
                f"}}\n```"
            )
            c_think = f"Extract `State(state): State<AppState>` matching `.with_state(state)`, lock `state.items` in a tight block, and return `(StatusCode::OK, Json(snapshot))`."
            r_think = f"Ignore the state argument with `State<()>` and lock the shared `items` mutex directly to clone `{dom.plural}`."
            if idx % 2 == 1:
                c_think += " Dropping the guard at block exit guarantees zero lock contention across response serialization."
            else:
                r_think += " Returning `Json(snapshot)` directly keeps the handler compact."
            fm = "mismatched_axum_state_extractor"
        else:
            # Surgical `edit_file` vs full-file `write_file` overwrite on single-line compiler error
            sys_p = forge_acp_system_prompt(dom.ws_dir)
            usr_p = f"`cargo clippy` failed on line 52 of `api/src/main.rs` with `cannot find value 'items' in this scope`. Fix line 52."
            chosen_msg = {
                "role": "assistant",
                "reasoning_content": f"Line 52 references `items` instead of `state.items`. Apply a surgical `edit_file` patching only that single line instead of overwriting `api/src/main.rs`.",
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_dv_ed_{idx}",
                        "type": "function",
                        "function": {
                            "name": "edit_file",
                            "arguments": {
                                "path": "api/src/main.rs",
                                "search": "        let guard = items.lock().await;",
                                "replace": "        let guard = state.items.lock().await;",
                            },
                        },
                    }
                ],
            }
            rejected_msg = {
                "role": "assistant",
                "reasoning_content": f"Overwrite the entire `api/src/main.rs` file using `write_file` to replace `items` with `state.items`.",
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_dv_wf_{idx}",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "path": "api/src/main.rs",
                                "content": f"// Rewritten stub\nasync fn list_{dom.plural}() {{ let _ = \"{dom.slug}\"; }}\n",
                            },
                        },
                    }
                ],
            }
            base = [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": usr_p},
                {
                    "role": "assistant",
                    "reasoning_content": "Read `api/src/main.rs` lines 48-58 to inspect line 52 before patching.",
                    "content": "",
                    "tool_calls": [{"id": f"c_dv_rd_{idx}", "type": "function", "function": {"name": "read_file", "arguments": {"path": "api/src/main.rs", "start_line": 48, "end_line": 58}}}],
                },
                {
                    "role": "tool",
                    "name": "read_file",
                    "content": f"50| async fn list_{dom.plural}(State(state): State<AppState>) -> (StatusCode, Json<Vec<{dom.entity}>>) {{\n51|     let snapshot = {{\n52|         let guard = items.lock().await;\n53|         guard.clone()\n54|     }};\n55|     (StatusCode::OK, Json(snapshot))\n56| }}",
                },
            ]
            pairs.append({
                "id": f"v20_divpo_coding_{idx:03d}",
                "domain": "core_stack",
                "workstream": "v20_compiler_verified_coding_divpo",
                "pool": "v20_compiler_verified_coding_think",
                "failure_mode": "full_write_overwrite_instead_of_surgical_edit",
                "task_family_id": f"v20_divpo_coding_fam_{idx:03d}",
                "mode": "think",
                "tools": FORGE_ACP_TOOLS,
                "chosen": base + [chosen_msg],
                "rejected": base + [rejected_msg],
            })
            continue

        pairs.append({
            "id": f"v20_divpo_coding_{idx:03d}",
            "domain": "core_stack",
            "workstream": "v20_compiler_verified_coding_divpo",
            "pool": "v20_compiler_verified_coding_think",
            "failure_mode": fm,
            "task_family_id": f"v20_divpo_coding_fam_{idx:03d}",
            "mode": "think",
            "tools": None,
            "chosen": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": usr_p},
                {"role": "assistant", "reasoning_content": c_think, "content": chosen_code},
            ],
            "rejected": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": usr_p},
                {"role": "assistant", "reasoning_content": r_think, "content": rejected_code},
            ],
        })

    return pairs


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate 100% real-compiler-verified trajectories for Sakae Small release_v20.")
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--smoke", action="store_true", help="Run fast 2-domain smoke test across every generator family")
    args = ap.parse_args()

    if not RUST_TARGET_07.exists() or not RUST_TARGET_08.exists() or not SVELTE_NODE_MODULES.exists():
        raise RuntimeError(
            "Compiler caches missing under /tmp/v20_compiler_cache/. "
            "Warm rust_target_07, rust_target_08, and svelte5_vite8_test/node_modules first."
        )

    t0 = time.time()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    train_doms = TRAIN_DOMAINS[:2] if args.smoke else TRAIN_DOMAINS
    valid_doms = VALID_DOMAINS[:2] if args.smoke else VALID_DOMAINS

    # Schedule all real-compiler tasks
    jobs: list[tuple[str, Any]] = []

    # 1. Full-stack paired api/ + web/ (4 variants x 36 train = 144 train; 1 x 12 valid = 12 valid)
    fs_variants_train = (0, 1) if args.smoke else (0, 1, 2, 3)
    for dom in train_doms:
        for v in fs_variants_train:
            jobs.append(("train", (build_fullstack_trajectory, dom, v)))
    for i, dom in enumerate(valid_doms):
        jobs.append(("valid", (build_fullstack_trajectory, dom, i % 4)))

    # 2a. Rust Axum builds (4 arches x 36 train = 144 train; 1 x 12 valid = 12 valid)
    rs_arches_train = (0, 1) if args.smoke else (0, 1, 2, 3)
    for dom in train_doms:
        for a in rs_arches_train:
            jobs.append(("train", (build_rust_only_trajectory, dom, a)))
    for i, dom in enumerate(valid_doms):
        jobs.append(("valid", (build_rust_only_trajectory, dom, i % 4)))

    # 2b. Svelte 5 + Vite builds (4 arches x 36 train = 144 train; 1 x 12 valid = 12 valid)
    sv_arches_train = (0, 1) if args.smoke else (0, 1, 2, 3)
    for dom in train_doms:
        for a in sv_arches_train:
            jobs.append(("train", (build_svelte_only_trajectory, dom, a)))
    for i, dom in enumerate(valid_doms):
        jobs.append(("valid", (build_svelte_only_trajectory, dom, i % 4)))

    # 3a. Rust Compiler Error Recovery (5 bug kinds x 36 train = 180 train; 1 x 12 valid = 12 valid)
    bug_kinds_train = (0, 1) if args.smoke else (0, 1, 2, 3, 4)
    for dom in train_doms:
        for b in bug_kinds_train:
            jobs.append(("train", (build_rust_recovery_trajectory, dom, b)))
    for i, dom in enumerate(valid_doms):
        jobs.append(("valid", (build_rust_recovery_trajectory, dom, i % 5)))

    # 3b. Svelte 5 Compiler Error Recovery (5 bug kinds x 36 train = 180 train; 1 x 12 valid = 12 valid)
    for dom in train_doms:
        for b in bug_kinds_train:
            jobs.append(("train", (build_svelte_recovery_trajectory, dom, b)))
    for i, dom in enumerate(valid_doms):
        jobs.append(("valid", (build_svelte_recovery_trajectory, dom, i % 5)))

    # 4a. Direct-code mode="instruct" Svelte 5 (36 train + 6 valid) + Axum 0.8 (24 train + 6 valid)
    for i, dom in enumerate(train_doms):
        jobs.append(("train", (build_direct_svelte5_snippet, dom, i)))
    for i, dom in enumerate(train_doms[: (2 if args.smoke else 24)]):
        jobs.append(("train", (build_direct_axum08_snippet, dom, i)))
    for i, dom in enumerate(valid_doms[: (1 if args.smoke else 6)]):
        jobs.append(("valid", (build_direct_svelte5_snippet, dom, i)))
    for i, dom in enumerate(valid_doms[(1 if args.smoke else 6) :]):
        jobs.append(("valid", (build_direct_axum08_snippet, dom, i)))

    print(f"[v20_gen] Executing {len(jobs)} REAL compiler-verified trajectories across {args.workers} workers...", flush=True)

    sft_train_rows: list[dict[str, Any]] = []
    sft_valid_rows: list[dict[str, Any]] = []
    receipts: list[dict[str, Any]] = []
    done = 0

    def _run_job(item: tuple[str, Any]) -> tuple[str, dict[str, Any], dict[str, Any]]:
        split, (fn, dom, arg) = item
        row, rec = fn(dom, arg)
        return split, row, rec

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(_run_job, j) for j in jobs]
        for fut in as_completed(futs):
            split, row, rec = fut.result()
            if split == "train":
                sft_train_rows.append(row)
            else:
                sft_valid_rows.append(row)
            receipts.append(rec)
            done += 1
            if done % 50 == 0 or done == len(jobs):
                print(
                    f"[v20_gen] {done}/{len(jobs)} compiler-verified ({time.time() - t0:.1f}s elapsed)",
                    flush=True,
                )

    # Sort deterministically by ID
    sft_train_rows.sort(key=lambda r: r["id"])
    sft_valid_rows.sort(key=lambda r: r["id"])
    receipts.sort(key=lambda r: r["id"])

    # Add tools=None honesty + balanced SAB calibration + DivPO pairs
    hon_tr, hon_va, hon_div = build_tools_none_honesty_rows()
    sab_tr, sab_va, sab_div = build_sab_calibration_rows()
    cod_div = build_coding_divpo_pairs()

    all_sft_train = sft_train_rows + hon_tr + sab_tr
    all_sft_valid = sft_valid_rows + hon_va + sab_va
    all_divpo_train = hon_div + sab_div + cod_div

    def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    _write_jsonl(args.out_dir / "sft_train_v20.jsonl", all_sft_train)
    _write_jsonl(args.out_dir / "sft_valid_v20.jsonl", all_sft_valid)
    _write_jsonl(args.out_dir / "divpo_train_v20.jsonl", all_divpo_train)

    receipt_summary = {
        "schema": "sakae-small-v20-compiler-verification-receipts-v1",
        "elapsed_seconds": round(time.time() - t0, 2),
        "total_compiler_verified_trajectories": len(receipts),
        "total_sft_train_generated": len(all_sft_train),
        "total_sft_valid_generated": len(all_sft_valid),
        "total_divpo_train_generated": len(all_divpo_train),
        "all_verified_pass": all(
            all(
                (c["exit_code"] != 0 if c.get("phase") == "repro_fail" else c["exit_code"] == 0)
                for c in r["commands"]
            )
            for r in receipts
        ),
        "receipts": receipts,
    }
    (args.out_dir / "V20_COMPILER_VERIFICATION_RECEIPTS.json").write_text(
        json.dumps(receipt_summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"[v20_gen] DONE in {time.time() - t0:.1f}s: "
        f"compiler_verified={len(receipts)}, sft_train={len(all_sft_train)}, "
        f"sft_valid={len(all_sft_valid)}, divpo_train={len(all_divpo_train)}, "
        f"all_verified_pass={receipt_summary['all_verified_pass']}",
        flush=True,
    )
    return 0 if receipt_summary["all_verified_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
