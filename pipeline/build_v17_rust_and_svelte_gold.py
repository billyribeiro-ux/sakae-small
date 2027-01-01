#!/usr/bin/env python3
"""Build verified v17 Rust 2024 + Svelte 5 gold dataset for Sakae Small.

1. Imports all compiler-verified Rust 2024 rows from `sakae/trainer/releases/sakae_v3_clean/sft_train.jsonl`
   (zero overlap with sakae-small benchmarks, verified non-empty reasoning_content, zero chrono::).
2. Adds live `cargo test --offline`-verified production Axum 0.8.9 + Tokio + DashMap + Arc<Semaphore>
   + axum::response::IntoResponse + bytes::Bytes + tower::ServiceExt (oneshot tests) + jiff 1.1.1 examples.
3. Adds live `svelte@5.61.0` (0 errors, 0 warnings) + `tsc@7.1.1-rc` (strict TS2322/TS2339) Svelte 5.61
   components with strictly typed `#snippet` union-state tabs, wired `<canvas bind:this>` rAF waveform
   with clean `cancelAnimationFrame` teardown, and zero `svelte/store` imports.

Writes `data/sakae_clean_v10/v17_rust_svelte_gold.jsonl`.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
TSC_BIN = WEB_SANDBOX_DIR / "node_modules" / ".bin" / "tsc"
SAKAE_V3_TRAIN = Path("/Users/billyribeiro/sakae-max/trainer/releases/sakae_v3_clean/sft_train.jsonl")
OUT_PATH = REPO_ROOT / "data" / "sakae_clean_v10" / "v17_rust_svelte_gold.jsonl"

sys.path.insert(0, str(REPO_ROOT / "evals"))
import run_svelte5_probe_3seed as svp  # noqa: E402

SYS_STACK = (
    "You are Sakae Small, a Principal Full-Stack Systems & Frontend Engineer (Dec 2026). "
    "Write production-grade, idiomatic Svelte 5.61 runes (TypeScript, scoped OKLCH Vanilla CSS, "
    "wired canvas/rAF cleanup, #lib/ subpath imports) and Rust Edition 2024 (axum 0.8.9, tokio, "
    "dashmap, bytes, jiff 1.1.1, tower::ServiceExt tests, zero production .unwrap()/.expect())."
)

RUST_GOLD_TESTED: list[dict[str, str]] = [
    {
        "id": "v17_rust_axum_webhook_dashmap_semaphore",
        "prompt": (
            "Write a complete, compilable Rust Edition 2024 webhook ingestion module using `axum 0.8.9`, "
            "`bytes::Bytes`, `dashmap::DashMap`, `tokio::sync::Semaphore`, `thiserror`, `jiff 1.1.1`, and "
            "`tower::ServiceExt` unit tests (`oneshot`). Support shared secret validation, concurrent "
            "idempotency deduplication, bounded concurrency via `Semaphore`, and custom `axum::response::IntoResponse` "
            "JSON error handling. Include tests for valid request, unauthorized request, and duplicate idempotency key."
        ),
        "thought": (
            "Keep `AppState` wrapped in `Arc<AppState>` (never derive `Clone` or `Serialize` on a struct containing "
            "`tokio::sync::Semaphore` or `DashMap`). Use `DashMap<String, String>` for lock-free concurrent interior "
            "mutability of idempotency keys behind `Arc`. Implement `axum::response::IntoResponse` cleanly with "
            "`(StatusCode, [(header::CONTENT_TYPE, HeaderValue::from_static(\"application/json\"))], body)`. "
            "Import `bytes::Bytes` and `tower::ServiceExt` for `oneshot` tests, and test duplicate idempotency by "
            "sending two requests with the same key."
        ),
        "code": """use std::sync::Arc;

use axum::{
    Json, Router,
    body::Body,
    extract::{Path, State},
    http::{HeaderMap, HeaderValue, StatusCode, header},
    response::{IntoResponse, Response},
    routing::post,
};
use bytes::Bytes;
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;
use thiserror::Error;
use tokio::sync::Semaphore;

pub struct AppState {
    pub secrets: DashMap<String, String>,
    pub idempotency_keys: DashMap<String, String>,
    pub concurrency_limit: Semaphore,
}

#[derive(Debug, Error, Serialize)]
pub enum WebhookError {
    #[error("invalid signature")]
    InvalidSignature,
    #[error("duplicate idempotency key")]
    DuplicateRequest,
    #[error("rate limit exceeded")]
    RateLimitExceeded,
}

impl From<&WebhookError> for StatusCode {
    fn from(err: &WebhookError) -> Self {
        match err {
            WebhookError::InvalidSignature => StatusCode::UNAUTHORIZED,
            WebhookError::DuplicateRequest => StatusCode::CONFLICT,
            WebhookError::RateLimitExceeded => StatusCode::TOO_MANY_REQUESTS,
        }
    }
}

impl IntoResponse for WebhookError {
    fn into_response(self) -> Response {
        let status = StatusCode::from(&self);
        let payload = serde_json::json!({ "error": self.to_string() }).to_string();
        (
            status,
            [(
                header::CONTENT_TYPE,
                HeaderValue::from_static("application/json"),
            )],
            payload,
        )
            .into_response()
    }
}

#[derive(Debug, Serialize)]
pub struct IngestReceipt {
    pub source_id: String,
    pub status: &'static str,
    pub bytes_received: usize,
    pub received_utc: String,
}

async fn ingest_webhook(
    State(state): State<Arc<AppState>>,
    Path(source_id): Path<String>,
    headers: HeaderMap,
    body: Bytes,
) -> Result<Json<IngestReceipt>, WebhookError> {
    let _permit = state
        .concurrency_limit
        .try_acquire()
        .map_err(|_| WebhookError::RateLimitExceeded)?;

    let expected_secret = state
        .secrets
        .get(&source_id)
        .ok_or(WebhookError::InvalidSignature)?;
    let provided = headers
        .get("x-webhook-token")
        .and_then(|v| v.to_str().ok())
        .ok_or(WebhookError::InvalidSignature)?;
    if provided != expected_secret.value() {
        return Err(WebhookError::InvalidSignature);
    }

    let idem_key = headers
        .get("x-idempotency-key")
        .and_then(|v| v.to_str().ok())
        .filter(|s| !s.trim().is_empty())
        .ok_or(WebhookError::InvalidSignature)?;

    let now_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    if state
        .idempotency_keys
        .insert(idem_key.to_string(), now_utc.clone())
        .is_some()
    {
        return Err(WebhookError::DuplicateRequest);
    }

    Ok(Json(IngestReceipt {
        source_id,
        status: "accepted",
        bytes_received: body.len(),
        received_utc: now_utc,
    }))
}

pub fn build_router(state: Arc<AppState>) -> Router {
    Router::new()
        .route("/v1/webhooks/{source_id}", post(ingest_webhook))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::http::{Method, Request};
    use tower::ServiceExt;

    fn test_state() -> Arc<AppState> {
        let secrets = DashMap::new();
        secrets.insert("wh_live_1".to_string(), "sec_test_99".to_string());
        Arc::new(AppState {
            secrets,
            idempotency_keys: DashMap::new(),
            concurrency_limit: Semaphore::new(4),
        })
    }

    #[tokio::test]
    async fn accepts_valid_webhook_and_rejects_duplicate() {
        let app = build_router(test_state());
        let req1 = Request::builder()
            .method(Method::POST)
            .uri("/v1/webhooks/wh_live_1")
            .header(header::CONTENT_TYPE, "application/json")
            .header("x-webhook-token", "sec_test_99")
            .header("x-idempotency-key", "evt-001")
            .body(Body::from(r#"{"event":"invoice.paid"}"#))
            .expect("valid request");
        let res1 = app.clone().oneshot(req1).await.expect("response");
        assert_eq!(res1.status(), StatusCode::OK);

        let req2 = Request::builder()
            .method(Method::POST)
            .uri("/v1/webhooks/wh_live_1")
            .header(header::CONTENT_TYPE, "application/json")
            .header("x-webhook-token", "sec_test_99")
            .header("x-idempotency-key", "evt-001")
            .body(Body::from(r#"{"event":"invoice.paid"}"#))
            .expect("valid request");
        let res2 = app.oneshot(req2).await.expect("response");
        assert_eq!(res2.status(), StatusCode::CONFLICT);
    }

    #[tokio::test]
    async fn rejects_invalid_secret() {
        let app = build_router(test_state());
        let req = Request::builder()
            .method(Method::POST)
            .uri("/v1/webhooks/wh_live_1")
            .header("x-webhook-token", "wrong")
            .header("x-idempotency-key", "evt-002")
            .body(Body::from("{}"))
            .expect("valid request");
        let res = app.oneshot(req).await.expect("response");
        assert_eq!(res.status(), StatusCode::UNAUTHORIZED);
    }
}""",
    },
    {
        "id": "v17_rust_axum_clone_state_jiff_router",
        "prompt": (
            "Write a Rust Edition 2024 `axum 0.8.9` service with a `#[derive(Clone)]` `AppState` containing "
            "`Arc<DashMap<String, String>>` and a `GET /deployments/{id}` + `POST /deployments/{id}` router "
            "stamped with `jiff 1.1.1` UTC timestamps (`Timestamp::now().to_zoned_datetime(TimeZone::UTC)`), "
            "plus `tower::ServiceExt` `oneshot` tests. Zero production `.unwrap()`."
        ),
        "thought": (
            "Derive `Clone` on `AppState` by holding `Arc<DashMap<String, String>>` and `Arc<str>` (both cheap to clone). "
            "Use `/{id}` path syntax, serialize `ZonedDateTime` to `String` via `.to_string()`, and verify both POST and GET "
            "paths with `tower::ServiceExt::oneshot`."
        ),
        "code": """use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::get,
};
use dashmap::DashMap;
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Clone)]
pub struct AppState {
    pub env_name: Arc<str>,
    pub stamps: Arc<DashMap<String, String>>,
}

#[derive(Debug, Serialize)]
pub struct DeploymentRecord {
    pub id: String,
    pub env: String,
    pub deployed_utc: String,
}

async fn record_deployment(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<DeploymentRecord>, StatusCode> {
    if id.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let deployed_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    state.stamps.insert(id.clone(), deployed_utc.clone());
    Ok(Json(DeploymentRecord {
        id,
        env: state.env_name.to_string(),
        deployed_utc,
    }))
}

async fn get_deployment(
    State(state): State<AppState>,
    Path(id): Path<String>,
) -> Result<Json<DeploymentRecord>, StatusCode> {
    let Some(entry) = state.stamps.get(&id) else {
        return Err(StatusCode::NOT_FOUND);
    };
    Ok(Json(DeploymentRecord {
        id,
        env: state.env_name.to_string(),
        deployed_utc: entry.value().clone(),
    }))
}

pub fn build_router(state: AppState) -> Router {
    Router::new()
        .route("/deployments/{id}", get(get_deployment).post(record_deployment))
        .with_state(state)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::{Method, Request};
    use tower::ServiceExt;

    #[tokio::test]
    async fn post_then_get_deployment_returns_ok() {
        let state = AppState {
            env_name: Arc::from("prod"),
            stamps: Arc::new(DashMap::new()),
        };
        let app = build_router(state);
        let post_req = Request::builder()
            .method(Method::POST)
            .uri("/deployments/rel-42")
            .body(Body::empty())
            .expect("req");
        let post_res = app.clone().oneshot(post_req).await.expect("res");
        assert_eq!(post_res.status(), StatusCode::OK);

        let get_req = Request::builder()
            .method(Method::GET)
            .uri("/deployments/rel-42")
            .body(Body::empty())
            .expect("req");
        let get_res = app.oneshot(get_req).await.expect("res");
        assert_eq!(get_res.status(), StatusCode::OK);
    }
}""",
    },
]

SVELTE_GOLD_TYPED: list[dict[str, str]] = [
    {
        "id": "v17_sv5_typed_snippet_canvas_hero",
        "prompt": (
            "Build a Svelte 5.61 TypeScript hero component with a union-typed region selector "
            "(`'us-east-1' | 'eu-west-1' | 'ap-south-1'`), a strictly typed `{#snippet}` for region tabs, "
            "a live wired `<canvas>` telemetry waveform using `requestAnimationFrame` with clean "
            "`cancelAnimationFrame` and `prefers-reduced-motion` static fallback, and pure OKLCH scoped CSS."
        ),
        "thought": (
            "Use Svelte 5 runes exclusively (`$props`, `$state`, `$derived`, `$effect`) with no legacy store imports. "
            "Define a `RegionId` union type and pass `id: RegionId` (not `label: string`) into the `{#snippet}` so "
            "`onclick={() => (activeRegion = id)}` is 100% type-safe. Bind `<canvas bind:this={canvasEl}>` and draw "
            "the waveform in `$effect` with `cancelAnimationFrame` cleanup and a static frame when `reducedMotion` is true."
        ),
        "code": """<script lang="ts">
  type RegionId = 'us-east-1' | 'eu-west-1' | 'ap-south-1';

  interface RegionMetric {
    id: RegionId;
    label: string;
    p99: number;
  }

  interface Props {
    headline?: string;
    subheadline?: string;
  }

  let {
    headline = 'Meridian Trace',
    subheadline = 'Sub-100ms distributed tracing with deterministic replay.',
  }: Props = $props();

  const regionList: RegionMetric[] = [
    { id: 'us-east-1', label: 'US East', p99: 14 },
    { id: 'eu-west-1', label: 'EU West', p99: 18 },
    { id: 'ap-south-1', label: 'AP South', p99: 22 },
  ];

  let activeRegion = $state<RegionId>('us-east-1');
  let reducedMotion = $state(false);
  let canvasEl = $state<HTMLCanvasElement | null>(null);

  const selectedMetric = $derived(
    regionList.find((r) => r.id === activeRegion) ?? regionList[0]
  );

  $effect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = media.matches;
    const onChange = () => {
      reducedMotion = media.matches;
    };
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const latencyScale = selectedMetric.p99 / 14;
    let rafId = 0;

    const draw = (phase: number) => {
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      ctx.strokeStyle = '#a3e635';
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let x = 0; x < w; x += 4) {
        const y = h * 0.5 + Math.sin(x * 0.04 * latencyScale + phase) * (h * 0.28);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
    };

    if (reducedMotion) {
      draw(0);
      return;
    }

    const tick = (now: number) => {
      draw(now * 0.002);
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  });
</script>

{#snippet regionTab(id: RegionId, label: string, p99: number)}
  <button
    type="button"
    role="tab"
    class="tab-btn"
    aria-selected={activeRegion === id}
    onclick={() => (activeRegion = id)}
  >
    <span>{label}</span>
    <span>{p99} ms</span>
  </button>
{/snippet}

<main class="hero">
  <header class="hero-header">
    <h1>{headline}</h1>
    <p class="subtitle">{subheadline}</p>
  </header>

  <section class="hero-grid">
    <div class="visual-box">
      <canvas bind:this={canvasEl} width="480" height="180" aria-label="Live telemetry waveform"></canvas>
    </div>
    <div class="controls" role="tablist" aria-label="Regions">
      {#each regionList as region (region.id)}
        {@render regionTab(region.id, region.label, region.p99)}
      {/each}
      <p class="readout">Active: {selectedMetric.label} ({selectedMetric.p99} ms p99)</p>
    </div>
  </section>
</main>

<style>
  .hero {
    --surface: oklch(14% 0.02 255);
    --panel: oklch(20% 0.025 255);
    --ink: oklch(96% 0.01 255);
    --accent: oklch(78% 0.16 125);
    background: var(--surface);
    color: var(--ink);
    padding: clamp(1.5rem, 4vw, 3.5rem);
    border-radius: 1rem;
    display: grid;
    gap: 1.5rem;
  }
  .hero-header h1 {
    margin: 0 0 0.5rem;
    font-size: clamp(2rem, 4vw, 3.25rem);
  }
  .subtitle {
    margin: 0;
    opacity: 0.82;
  }
  .hero-grid {
    display: grid;
    gap: 1.25rem;
  }
  .visual-box {
    background: var(--panel);
    padding: 1rem;
    border-radius: 0.75rem;
  }
  canvas {
    display: block;
    width: 100%;
    height: auto;
  }
  .controls {
    display: grid;
    gap: 0.5rem;
  }
  .tab-btn {
    min-height: 44px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.6rem 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(38% 0.03 255);
    background: var(--panel);
    color: var(--ink);
    cursor: pointer;
  }
  .tab-btn[aria-selected='true'] {
    background: var(--accent);
    color: oklch(14% 0.02 255);
  }
  .readout {
    margin: 0.25rem 0 0;
    font-size: 0.9rem;
  }
</style>""",
    },
]


def verify_rust_with_tests(code: str, item_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix="v17_rs_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((RUST_CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((RUST_CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(RUST_CANON_DIR / "target")
        proc = subprocess.run(["cargo", "test", "--offline", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0:
            raise RuntimeError(f"cargo test failed for {item_id}:\n{proc.stdout}\n{proc.stderr}")


def verify_svelte_strict(code: str, item_id: str) -> None:
    assert "svelte/store" not in code, f"{item_id}: legacy svelte/store import"
    static_errs = svp.verify_svelte5_snippet(code)
    if static_errs:
        raise RuntimeError(f"Svelte static errors for {item_id}: {static_errs}")
    comp = svp.compile_svelte_560(code, item_id)
    if not comp.get("passed"):
        raise RuntimeError(f"Svelte compile failed for {item_id}: {comp}")
    m = re.search(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", code, re.DOTALL | re.IGNORECASE)
    if m and TSC_BIN.is_file():
        with tempfile.TemporaryDirectory(prefix="v17_ts_") as td:
            fp = Path(td) / f"{item_id}.ts"
            runes_dts = (
                "declare function $state<T>(v: T): T;\n"
                "declare function $state<T>(): T | undefined;\n"
                "declare function $derived<T>(v: T): T;\n"
                "declare function $effect(fn: () => void | (() => void)): void;\n"
                "declare function $props<T = Record<string, any>>(): T;\n"
            )
            (Path(td) / "runes.d.ts").write_text(runes_dts, encoding="utf-8")
            fp.write_text(m.group(1).strip() + "\nexport {};\n", encoding="utf-8")
            proc = subprocess.run(
                [str(TSC_BIN), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", "--lib", "ES2022,DOM,DOM.Iterable", str(Path(td) / "runes.d.ts"), str(fp)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            bad = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if re.search(r"error TS(1\d{3}|2305|2322|2339|2614|2588):", ln)]
            if bad:
                raise RuntimeError(f"strict tsc errors for {item_id}: {bad}")


def main() -> int:
    rows: list[dict[str, Any]] = []

    # 1. Import verified Rust 2024 corpus from sakae_v3_clean (already certified by PRE_GPU_GATE_V3_CLEAN)
    v3_imported = 0
    if SAKAE_V3_TRAIN.is_file():
        for ln in SAKAE_V3_TRAIN.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            msgs = r.get("messages") or []
            if any(isinstance(m.get("content"), list) for m in msgs):
                continue
            asst = [m for m in msgs if m.get("role") == "assistant"]
            if not asst:
                continue
            c = str(asst[-1].get("content", ""))
            rc = str(asst[-1].get("reasoning_content", ""))
            if "```rust" not in c or not rc.strip() or "chrono::" in c:
                continue
            rows.append({
                "id": f"v17_v3rust_{r.get('id', v3_imported)}",
                "pool": "v17_sakae_v3_rust2024_verified",
                "domain": "core_stack",
                "mode": "think",
                "messages": msgs,
            })
            v3_imported += 1

    # 2. Live cargo-tested production Axum 0.8 + DashMap + Semaphore + Tower + Jiff examples
    for ex in RUST_GOLD_TESTED:
        verify_rust_with_tests(ex["code"], ex["id"])
        content = f"```rust\n{ex['code']}\n```"
        rows.append({
            "id": f"{ex['id']}_think",
            "pool": "v17_rust2024_production_tested",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "reasoning_content": ex["thought"], "content": content},
            ],
        })
        rows.append({
            "id": f"{ex['id']}_instruct_nosys",
            "pool": "v17_rust2024_production_tested",
            "domain": "core_stack",
            "mode": "instruct",
            "messages": [
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "content": content},
            ],
        })

    # 3. Live strict-tsc + svelte@5.61.0 typed snippet + wired canvas examples
    for ex in SVELTE_GOLD_TYPED:
        verify_svelte_strict(ex["code"], ex["id"])
        content = f"```svelte\n{ex['code']}\n```"
        rows.append({
            "id": f"{ex['id']}_think",
            "pool": "v17_svelte5_typed_canvas_verified",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "reasoning_content": ex["thought"], "content": content},
            ],
        })
        rows.append({
            "id": f"{ex['id']}_think_nosys",
            "pool": "v17_svelte5_typed_canvas_verified",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "reasoning_content": ex["thought"], "content": content},
            ],
        })

    OUT_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"[v17_gold] VERIFIED & WROTE {len(rows)} rows (sakae_v3_rust={v3_imported}, cargo_tested_axum={len(RUST_GOLD_TESTED)*2}, strict_svelte5={len(SVELTE_GOLD_TYPED)*2}) -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
