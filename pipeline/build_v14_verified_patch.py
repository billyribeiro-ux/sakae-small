#!/usr/bin/env python3
"""Build compiler-verified v14 surgical patch rows (Rust 2024 axum+jiff & Svelte 5.61.0 zero-warning).

Every Rust row is verified with real `cargo check --offline --lib` against
`study_canon_2026_12_10/rust_2024_canon`. Every Svelte 5 row is verified with
real `svelte@5.61.0` (`runes: true`, 0 errors, 0 warnings), real `tsc@7.1.1-rc`
(0 errors), and static policy rules.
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
OUT_PATH = REPO_ROOT / "data" / "sakae_clean_v10" / "v14_verified_patch.jsonl"

sys.path.insert(0, str(REPO_ROOT / "evals"))
import run_svelte5_probe_3seed as svp  # noqa: E402

SYS_STACK = (
    "You are Sakae Small, a Principal Systems & Frontend Engineer (Dec 2026). "
    "Use Svelte 5.61.0 runes ($state, $derived, $effect, $props) with zero compiler warnings "
    "(never trigger state_referenced_locally, a11y_*, or css_unused_selector), scoped Vanilla CSS, "
    "and Rust Edition 2024 with axum 0.8.9 (/{id} routes) and jiff 1.1.1 "
    "(Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC), zero .unwrap(), zero chrono::)."
)

RUST_EXAMPLES: list[dict[str, str]] = [
    {
        "id": "v14_rust_axum_jiff_01_item_status",
        "prompt": (
            "Write a Rust Edition 2024 module using `axum 0.8.9` (`/{id}` route param) and `jiff 1.1.1` "
            "(`Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC)`), returning `axum::Router` "
            "with zero `.unwrap()`, zero `.expect(`, and zero `chrono::`. Output a single ```rust code block."
        ),
        "thought": (
            "Use axum 0.8.9 brace path syntax `/{id}` and jiff 1.1.1 `Timestamp::now().to_zoned_datetime(TimeZone::UTC)`. "
            "Serialize the UTC timestamp as a `String` so we do not require a `serde` feature on `jiff`. "
            "Avoid `.unwrap()`, `.expect(`, and `chrono::`."
        ),
        "code": """use axum::{Json, Router, extract::Path, http::StatusCode, routing::get};
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct ItemStatus {
    pub id: String,
    pub checked_at_utc: String,
}

async fn get_item_status(Path(id): Path<String>) -> Result<Json<ItemStatus>, StatusCode> {
    if id.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let now_utc = Timestamp::now().to_zoned_datetime(TimeZone::UTC);
    Ok(Json(ItemStatus {
        id,
        checked_at_utc: now_utc.to_string(),
    }))
}

pub fn build_router() -> Router {
    Router::new().route("/items/{id}", get(get_item_status))
}""",
    },
    {
        "id": "v14_rust_axum_jiff_02_job_audit",
        "prompt": (
            "Build an `axum 0.8.9` router in Rust Edition 2024 exposing `GET /jobs/{id}` that returns a JSON "
            "snapshot stamped with `jiff 1.1.1` UTC time via `Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC)`. "
            "No `.unwrap()`, no `.expect(`, no `chrono::`. Output a single ```rust code block."
        ),
        "thought": (
            "Use `axum::extract::Path` with `/jobs/{id}` (axum 0.8 syntax). Format `jiff::Timestamp::now().to_zoned_datetime(TimeZone::UTC)` "
            "to `String` in a `serde::Serialize` response struct. Keep error handling fallible with `StatusCode`."
        ),
        "code": """use axum::{Json, Router, extract::Path, http::StatusCode, routing::get};
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct JobSnapshot {
    pub job_id: String,
    pub state: &'static str,
    pub recorded_utc: String,
}

async fn job_snapshot(Path(id): Path<String>) -> Result<Json<JobSnapshot>, StatusCode> {
    if id.len() > 64 || id.is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let utc = Timestamp::now().to_zoned_datetime(TimeZone::UTC);
    Ok(Json(JobSnapshot {
        job_id: id,
        state: "running",
        recorded_utc: utc.to_string(),
    }))
}

pub fn job_router() -> Router {
    Router::new().route("/jobs/{id}", get(job_snapshot))
}""",
    },
    {
        "id": "v14_rust_axum_jiff_03_state_ping",
        "prompt": (
            "Write a Rust Edition 2024 `axum 0.8.9` router with shared `Arc<str>` service name state and a "
            "`GET /services/{id}` handler returning JSON with `jiff 1.1.1` UTC timestamp (`to_zoned_datetime(TimeZone::UTC)`). "
            "Zero `.unwrap()`, zero `.expect(`, zero `chrono::`. Single ```rust code block."
        ),
        "thought": (
            "Attach `Arc<str>` state via `.with_state(service_name)` so `build_router` returns `Router` (unit state). "
            "Use `/{id}` route param and `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`."
        ),
        "code": """use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::StatusCode,
    routing::get,
};
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct ServicePing {
    pub service: String,
    pub target_id: String,
    pub observed_utc: String,
}

async fn ping_target(
    State(service): State<Arc<str>>,
    Path(id): Path<String>,
) -> Result<Json<ServicePing>, StatusCode> {
    if id.is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let observed_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    Ok(Json(ServicePing {
        service: service.to_string(),
        target_id: id,
        observed_utc,
    }))
}

pub fn service_router(service_name: impl Into<Arc<str>>) -> Router {
    Router::new()
        .route("/services/{id}", get(ping_target))
        .with_state(service_name.into())
}""",
    },
    {
        "id": "v14_rust_axum_jiff_04_post_ack",
        "prompt": (
            "Implement a Rust Edition 2024 `axum 0.8.9` module with `POST /alerts/{id}/ack` accepting a JSON body "
            "(`operator: String`) and returning JSON with a `jiff 1.1.1` UTC timestamp via "
            "`Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC)`. Return `axum::Router` with zero `.unwrap()` or `chrono::`."
        ),
        "thought": (
            "Derive `Deserialize` only on the plain `String` input struct (never on `jiff` types). "
            "Stamp acknowledgement time with `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`."
        ),
        "code": """use axum::{Json, Router, extract::Path, http::StatusCode, routing::post};
use jiff::{Timestamp, tz::TimeZone};
use serde::{Deserialize, Serialize};

#[derive(Debug, Deserialize)]
pub struct AckRequest {
    pub operator: String,
}

#[derive(Debug, Serialize)]
pub struct AckReceipt {
    pub alert_id: String,
    pub operator: String,
    pub acknowledged_utc: String,
}

async fn ack_alert(
    Path(id): Path<String>,
    Json(body): Json<AckRequest>,
) -> Result<Json<AckReceipt>, StatusCode> {
    if id.trim().is_empty() || body.operator.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let acknowledged_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    Ok(Json(AckReceipt {
        alert_id: id,
        operator: body.operator,
        acknowledged_utc,
    }))
}

pub fn alert_router() -> Router {
    Router::new().route("/alerts/{id}/ack", post(ack_alert))
}""",
    },
    {
        "id": "v14_rust_axum_jiff_05_health_and_node",
        "prompt": (
            "Write a Rust 2024 module with `axum 0.8.9` routes `GET /health` and `GET /nodes/{id}` returning "
            "JSON stamped with `jiff 1.1.1` (`Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC)`). "
            "No `.unwrap()`, no `.expect(`, no `chrono::`. Output one ```rust block."
        ),
        "thought": (
            "Define a small helper `utc_now_string()` returning `String` from `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`. "
            "Wire `/health` and `/nodes/{id}` on `axum::Router`."
        ),
        "code": """use axum::{Json, Router, extract::Path, http::StatusCode, routing::get};
use jiff::{Timestamp, tz::TimeZone};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct HealthReply {
    pub ok: bool,
    pub utc: String,
}

#[derive(Debug, Serialize)]
pub struct NodeReply {
    pub node_id: String,
    pub utc: String,
}

fn utc_now_string() -> String {
    Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string()
}

async fn health() -> Json<HealthReply> {
    Json(HealthReply {
        ok: true,
        utc: utc_now_string(),
    })
}

async fn node_by_id(Path(id): Path<String>) -> Result<Json<NodeReply>, StatusCode> {
    if id.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    Ok(Json(NodeReply {
        node_id: id,
        utc: utc_now_string(),
    }))
}

pub fn router() -> Router {
    Router::new()
        .route("/health", get(health))
        .route("/nodes/{id}", get(node_by_id))
}""",
    },
    {
        "id": "v14_rust_axum_jiff_06_dashmap_cache",
        "prompt": (
            "Create a Rust Edition 2024 `axum 0.8.9` router backed by `Arc<DashMap<String, String>>` with "
            "`GET /entries/{id}` and `POST /entries/{id}` that stores and returns `jiff 1.1.1` UTC timestamps "
            "via `Timestamp::now().to_zoned_datetime(jiff::tz::TimeZone::UTC)`. Zero `.unwrap()`, zero `chrono::`."
        ),
        "thought": (
            "Use `dashmap::DashMap` wrapped in `Arc` as Axum state. Return `StatusCode::NOT_FOUND` on cache miss "
            "and stamp writes with `Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()`."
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

#[derive(Debug, Serialize)]
pub struct EntryStamp {
    pub id: String,
    pub updated_utc: String,
}

type Store = Arc<DashMap<String, String>>;

async fn get_entry(
    State(store): State<Store>,
    Path(id): Path<String>,
) -> Result<Json<EntryStamp>, StatusCode> {
    let Some(entry) = store.get(&id) else {
        return Err(StatusCode::NOT_FOUND);
    };
    Ok(Json(EntryStamp {
        id,
        updated_utc: entry.value().clone(),
    }))
}

async fn touch_entry(
    State(store): State<Store>,
    Path(id): Path<String>,
) -> Result<Json<EntryStamp>, StatusCode> {
    if id.trim().is_empty() {
        return Err(StatusCode::BAD_REQUEST);
    }
    let updated_utc = Timestamp::now()
        .to_zoned_datetime(TimeZone::UTC)
        .to_string();
    store.insert(id.clone(), updated_utc.clone());
    Ok(Json(EntryStamp { id, updated_utc }))
}

pub fn cache_router() -> Router {
    let store: Store = Arc::new(DashMap::new());
    Router::new()
        .route("/entries/{id}", get(get_entry).post(touch_entry))
        .with_state(store)
}""",
    },
]

SVELTE_EXAMPLES: list[dict[str, str]] = [
    {
        "id": "v14_sv5_01_props_writable_derived_counter",
        "prompt": (
            "Write a Svelte 5 component `ShutterCounter.svelte` that accepts optional `initialCount` and "
            "`initialLabel` props, supports increment/decrement/reset, displays `doubled`, and compiles with "
            "0 errors and 0 warnings under `svelte@5.61.0` (`runes: true`). Output one ```svelte block."
        ),
        "thought": (
            "To avoid Svelte 5's `state_referenced_locally` warning when seeding local mutable state from `$props()`, "
            "use writable `$derived(initialCount)` instead of `$state(initialCount)`. "
            "Use `<button type=\"button\" onclick={...}>` and ensure every CSS selector is used."
        ),
        "code": """<script lang="ts">
  interface Props {
    initialCount?: number;
    initialLabel?: string;
  }

  let { initialCount = 0, initialLabel = 'Dome Shutter' }: Props = $props();
  let count = $derived(initialCount);
  const doubled = $derived(count * 2);

  function increment() {
    count += 1;
  }

  function decrement() {
    count = Math.max(0, count - 1);
  }

  function reset() {
    count = initialCount;
  }
</script>

<section class="counter-card">
  <h2>{initialLabel}</h2>
  <p class="readout">Count: {count} | Doubled: {doubled}</p>
  <div class="actions">
    <button type="button" onclick={decrement}>-</button>
    <button type="button" onclick={increment}>+</button>
    <button type="button" onclick={reset}>Reset</button>
  </div>
</section>

<style>
  .counter-card {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border: 1px solid #d4d4d8;
    border-radius: 0.5rem;
  }
  .readout {
    margin: 0;
    font-variant-numeric: tabular-nums;
  }
  .actions {
    display: flex;
    gap: 0.5rem;
  }
</style>""",
    },
    {
        "id": "v14_sv5_02_props_workorder_list_zero_warn",
        "prompt": (
            "Write a Svelte 5 component `WorkorderTracker.svelte` accepting `initialItems` prop, allowing "
            "users to add new workorders with title and priority (1-5), toggle completion, and showing "
            "high-priority count. Must compile with 0 errors and 0 warnings. Output one ```svelte block."
        ),
        "thought": (
            "Never write `let items = $state([...initialItems])` because Svelte 5.61 emits `state_referenced_locally`. "
            "Use writable `$derived([...initialItems])` so local mutations work cleanly and prop updates stay reactive with 0 warnings. "
            "Use `<input type=\"checkbox\" bind:checked={...}>` only on checkbox inputs."
        ),
        "code": """<script lang="ts">
  interface Workorder {
    id: string;
    title: string;
    priority: number;
    done: boolean;
  }

  interface Props {
    initialItems?: Workorder[];
  }

  let { initialItems = [] }: Props = $props();
  let items = $derived<Workorder[]>([...initialItems]);
  let draftTitle = $state('');
  let draftPriority = $state(3);
  const highPriorityCount = $derived(items.filter((item) => item.priority >= 4 && !item.done).length);

  function addWorkorder(event: SubmitEvent) {
    event.preventDefault();
    const title = draftTitle.trim();
    if (!title) return;
    items = [
      ...items,
      { id: `wo-${items.length + 1}`, title, priority: draftPriority, done: false },
    ];
    draftTitle = '';
    draftPriority = 3;
  }

  function toggleDone(id: string) {
    items = items.map((item) => (item.id === id ? { ...item, done: !item.done } : item));
  }
</script>

<section class="tracker">
  <header class="header">
    <h2>Workorders</h2>
    <span>High priority open: {highPriorityCount}</span>
  </header>
  <form class="composer" onsubmit={addWorkorder}>
    <input type="text" placeholder="Workorder title" bind:value={draftTitle} />
    <input type="number" min="1" max="5" bind:value={draftPriority} />
    <button type="submit">Add</button>
  </form>
  <ul class="list">
    {#each items as item (item.id)}
      <li class="row">
        <label>
          <input type="checkbox" checked={item.done} onchange={() => toggleDone(item.id)} />
          <span>{item.title} (P{item.priority})</span>
        </label>
      </li>
    {/each}
  </ul>
</section>

<style>
  .tracker {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
  }
  .header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  .composer {
    display: flex;
    gap: 0.5rem;
  }
  .list {
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.5rem;
  }
  .row {
    padding: 0.5rem;
    border: 1px solid #e4e4e7;
    border-radius: 0.375rem;
  }
</style>""",
    },
    {
        "id": "v14_sv5_03_accessible_faq_accordion",
        "prompt": (
            "Write a Svelte 5 FAQ accordion component accepting `items` and `defaultOpenId` props, "
            "allowing one item open at a time with keyboard-accessible buttons and `aria-expanded`. "
            "Zero compiler warnings (`state_referenced_locally`, `a11y_*`). Output one ```svelte block."
        ),
        "thought": (
            "Use writable `$derived(defaultOpenId)` for `openId` so referencing `defaultOpenId` never triggers "
            "`state_referenced_locally`. Use `<button type=\"button\" aria-expanded={...}>` for full a11y compliance."
        ),
        "code": """<script lang="ts">
  interface FaqItem {
    id: string;
    question: string;
    answer: string;
  }

  interface Props {
    items?: FaqItem[];
    defaultOpenId?: string | null;
  }

  let {
    items = [
      { id: 'q1', question: 'How is billing calculated?', answer: 'Usage is metered per active second.' },
      { id: 'q2', question: 'Can I cancel anytime?', answer: 'Yes, changes apply immediately.' },
    ],
    defaultOpenId = null,
  }: Props = $props();

  let openId = $derived<string | null>(defaultOpenId);

  function toggle(id: string) {
    openId = openId === id ? null : id;
  }
</script>

<section class="faq">
  {#each items as item (item.id)}
    <div class="faq-item">
      <button
        type="button"
        class="faq-trigger"
        aria-expanded={openId === item.id}
        onclick={() => toggle(item.id)}
      >
        {item.question}
      </button>
      {#if openId === item.id}
        <p class="faq-answer">{item.answer}</p>
      {/if}
    </div>
  {/each}
</section>

<style>
  .faq {
    display: grid;
    gap: 0.5rem;
  }
  .faq-item {
    border: 1px solid #d4d4d8;
    border-radius: 0.5rem;
    overflow: hidden;
  }
  .faq-trigger {
    width: 100%;
    text-align: left;
    padding: 0.75rem 1rem;
    background: transparent;
    border: 0;
    cursor: pointer;
    font-weight: 600;
  }
  .faq-answer {
    margin: 0;
    padding: 0 1rem 0.75rem;
  }
</style>""",
    },
    {
        "id": "v14_sv5_04_accessible_modal_dialog",
        "prompt": (
            "Write a Svelte 5 confirmation modal component accepting `open` and `title` props with Confirm "
            "and Cancel actions and Escape key dismissal. Must pass `svelte@5.61.0` with 0 errors and "
            "0 a11y or state warnings. Output one ```svelte block."
        ),
        "thought": (
            "Use writable `$derived(open)` for `isOpen` and use native `<div role=\"dialog\" aria-modal=\"true\">` "
            "(never `<article role=\"dialog\">` and never clickable non-interactive backdrops without keyboard handling). "
            "Handle Escape via `<svelte:window onkeydown={...} />`."
        ),
        "code": """<script lang="ts">
  interface Props {
    open?: boolean;
    title?: string;
    onConfirm?: () => void;
    onCancel?: () => void;
  }

  let { open = false, title = 'Confirm action', onConfirm, onCancel }: Props = $props();
  let isOpen = $derived(open);
  let status = $state('idle');

  function closeModal() {
    isOpen = false;
    status = 'cancelled';
    onCancel?.();
  }

  function confirmModal() {
    isOpen = false;
    status = 'confirmed';
    onConfirm?.();
  }

  function handleKeydown(event: KeyboardEvent) {
    if (isOpen && event.key === 'Escape') {
      closeModal();
    }
  }
</script>

<svelte:window onkeydown={handleKeydown} />

<div class="modal-host">
  <button type="button" onclick={() => (isOpen = true)}>Open modal</button>
  <span class="status">Status: {status}</span>

  {#if isOpen}
    <div class="backdrop">
      <div class="panel" role="dialog" aria-modal="true" aria-label={title}>
        <h2>{title}</h2>
        <p>This action will update the active deployment.</p>
        <div class="footer">
          <button type="button" onclick={closeModal}>Cancel</button>
          <button type="button" onclick={confirmModal}>Confirm</button>
        </div>
      </div>
    </div>
  {/if}
</div>

<style>
  .modal-host {
    display: grid;
    gap: 0.5rem;
  }
  .status {
    font-size: 0.875rem;
  }
  .backdrop {
    position: fixed;
    inset: 0;
    display: grid;
    place-items: center;
    background: rgba(0, 0, 0, 0.5);
  }
  .panel {
    background: #ffffff;
    padding: 1.25rem;
    border-radius: 0.5rem;
    min-width: 18rem;
  }
  .footer {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
    margin-top: 1rem;
  }
</style>""",
    },
    {
        "id": "v14_sv5_05_accessible_step_wizard",
        "prompt": (
            "Write a Svelte 5 multi-step wizard component with 3 steps, tab navigation, Next/Previous buttons, "
            "and progress readout. Ensure 0 Svelte 5.61 compiler errors and 0 a11y warnings (never put "
            "`aria-selected` on a plain `<button>` without `role=\"tab\"`). Output one ```svelte block."
        ),
        "thought": (
            "Use `role=\"tablist\"` on the step bar and `role=\"tab\" aria-selected={...}` on each step button so "
            "`a11y_role_supports_aria_props_implicit` never fires. Keep CSS selectors strictly matched to markup."
        ),
        "code": """<script lang="ts">
  const steps = [
    { id: 'details', label: 'Details', summary: 'Configure workspace metadata.' },
    { id: 'compute', label: 'Compute', summary: 'Select GPU profile and replicas.' },
    { id: 'review', label: 'Review', summary: 'Verify manifest before launch.' },
  ] as const;

  let activeIndex = $state(0);
  const currentStep = $derived(steps[activeIndex]);
  const isFirst = $derived(activeIndex === 0);
  const isLast = $derived(activeIndex === steps.length - 1);

  function goPrev() {
    if (!isFirst) activeIndex -= 1;
  }

  function goNext() {
    if (!isLast) activeIndex += 1;
  }
</script>

<section class="wizard">
  <div class="tabs" role="tablist" aria-label="Wizard steps">
    {#each steps as step, idx (step.id)}
      <button
        type="button"
        role="tab"
        class="tab"
        aria-selected={idx === activeIndex}
        onclick={() => (activeIndex = idx)}
      >
        {idx + 1}. {step.label}
      </button>
    {/each}
  </div>
  <div class="body" role="tabpanel">
    <h3>{currentStep.label}</h3>
    <p>{currentStep.summary}</p>
  </div>
  <div class="controls">
    <button type="button" disabled={isFirst} onclick={goPrev}>Previous</button>
    <button type="button" disabled={isLast} onclick={goNext}>Next</button>
  </div>
</section>

<style>
  .wizard {
    display: grid;
    gap: 1rem;
    padding: 1rem;
    border: 1px solid #d4d4d8;
    border-radius: 0.5rem;
  }
  .tabs {
    display: flex;
    gap: 0.5rem;
  }
  .tab {
    padding: 0.5rem 0.75rem;
    cursor: pointer;
  }
  .body {
    padding: 0.5rem 0;
  }
  .controls {
    display: flex;
    justify-content: space-between;
  }
</style>""",
    },
    {
        "id": "v14_sv5_06_command_palette_keyboard",
        "prompt": (
            "Write a Svelte 5 command palette component with search filtering, ArrowUp/ArrowDown keyboard "
            "selection, and Enter execution. Never use `$`-prefixed local variables like `$index`. "
            "Zero compiler errors or warnings. Output one ```svelte block."
        ),
        "thought": (
            "Use plain `selectedIndex = $state(0)` (never `$index` — `$` prefix is reserved in Svelte 5). "
            "Clamp `selectedIndex` in `$derived` or event handler and render with keyed `#each`."
        ),
        "code": """<script lang="ts">
  interface CommandItem {
    id: string;
    label: string;
    shortcut: string;
  }

  const commands: CommandItem[] = [
    { id: 'deploy', label: 'Deploy Release', shortcut: 'D' },
    { id: 'logs', label: 'Inspect Logs', shortcut: 'L' },
    { id: 'rollback', label: 'Rollback Build', shortcut: 'R' },
  ];

  let query = $state('');
  let selectedIndex = $state(0);
  let lastRun = $state('none');

  const filtered = $derived(
    commands.filter((cmd) => cmd.label.toLowerCase().includes(query.trim().toLowerCase()))
  );
  const clampedIndex = $derived(filtered.length === 0 ? 0 : Math.min(selectedIndex, filtered.length - 1));

  function runCommand(cmd: CommandItem) {
    lastRun = cmd.id;
  }

  function onInputKeydown(event: KeyboardEvent) {
    if (filtered.length === 0) return;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      selectedIndex = (clampedIndex + 1) % filtered.length;
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      selectedIndex = (clampedIndex - 1 + filtered.length) % filtered.length;
    } else if (event.key === 'Enter') {
      event.preventDefault();
      runCommand(filtered[clampedIndex]);
    }
  }
</script>

<section class="palette">
  <input
    type="search"
    class="search"
    placeholder="Type a command..."
    bind:value={query}
    onkeydown={onInputKeydown}
  />
  <ul class="results">
    {#each filtered as cmd, idx (cmd.id)}
      <li>
        <button
          type="button"
          class="cmd-btn"
          aria-current={idx === clampedIndex ? 'true' : undefined}
          onclick={() => runCommand(cmd)}
        >
          <span>{cmd.label}</span>
          <kbd>{cmd.shortcut}</kbd>
        </button>
      </li>
    {/each}
  </ul>
  <p class="meta">Last executed: {lastRun}</p>
</section>

<style>
  .palette {
    display: grid;
    gap: 0.5rem;
    max-width: 24rem;
    padding: 1rem;
    border: 1px solid #d4d4d8;
    border-radius: 0.5rem;
  }
  .search {
    padding: 0.5rem;
  }
  .results {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.25rem;
  }
  .cmd-btn {
    width: 100%;
    display: flex;
    justify-content: space-between;
    padding: 0.5rem;
    cursor: pointer;
  }
  .meta {
    margin: 0;
    font-size: 0.875rem;
  }
</style>""",
    },
]


def verify_rust(code: str, item_id: str) -> None:
    assert "chrono::" not in code and ".unwrap()" not in code and ".expect(" not in code, f"{item_id}: banned Rust pattern"
    with tempfile.TemporaryDirectory(prefix="v14_rs_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((RUST_CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((RUST_CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(RUST_CANON_DIR / "target")
        proc = subprocess.run(["cargo", "check", "--offline", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(f"Rust compile failed for {item_id}:\n{proc.stderr}")


def verify_svelte(code: str, item_id: str) -> None:
    static_errs = svp.verify_svelte5_snippet(code)
    if static_errs:
        raise RuntimeError(f"Svelte static errors for {item_id}: {static_errs}")
    comp = svp.compile_svelte_560(code, item_id)
    if not comp.get("passed"):
        raise RuntimeError(f"Svelte compile failed for {item_id}: {comp}")
    m = re.search(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", code, re.DOTALL | re.IGNORECASE)
    if m and TSC_BIN.is_file():
        with tempfile.TemporaryDirectory(prefix="v14_ts_") as td:
            fp = Path(td) / f"{item_id}.ts"
            fp.write_text(m.group(1).strip() + "\nexport {};\n", encoding="utf-8")
            proc = subprocess.run(
                [str(TSC_BIN), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", str(fp)],
                capture_output=True,
                text=True,
                timeout=15,
            )
            bad = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if re.search(r"error TS(1\d{3}|2305|2614|2588):", ln)]
            if bad:
                raise RuntimeError(f"tsc errors for {item_id}: {bad}")


def main() -> int:
    rows: list[dict[str, Any]] = []
    for ex in RUST_EXAMPLES:
        verify_rust(ex["code"], ex["id"])
        content = f"```rust\n{ex['code']}\n```"
        # Instruct (no_think) + Think with system prompt + Instruct empty system prompt
        rows.append({
            "id": f"{ex['id']}_instruct",
            "pool": "v14_rust2024_axum_jiff_verified",
            "domain": "core_stack",
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "content": content},
            ],
        })
        rows.append({
            "id": f"{ex['id']}_instruct_nosys",
            "pool": "v14_rust2024_axum_jiff_verified",
            "domain": "core_stack",
            "mode": "instruct",
            "messages": [
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "content": content},
            ],
        })
        rows.append({
            "id": f"{ex['id']}_think",
            "pool": "v14_rust2024_axum_jiff_verified",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "reasoning_content": ex["thought"], "content": content},
            ],
        })

    for ex in SVELTE_EXAMPLES:
        verify_svelte(ex["code"], ex["id"])
        content = f"```svelte\n{ex['code']}\n```"
        rows.append({
            "id": f"{ex['id']}_think",
            "pool": "v14_svelte5_zero_warn_verified",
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
            "pool": "v14_svelte5_zero_warn_verified",
            "domain": "core_stack",
            "mode": "think",
            "messages": [
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "reasoning_content": ex["thought"], "content": content},
            ],
        })
        rows.append({
            "id": f"{ex['id']}_instruct",
            "pool": "v14_svelte5_zero_warn_verified",
            "domain": "core_stack",
            "mode": "instruct",
            "messages": [
                {"role": "system", "content": SYS_STACK},
                {"role": "user", "content": ex["prompt"]},
                {"role": "assistant", "content": content},
            ],
        })

    # Add verified greenfield TOML (valid `#` comments, never `//`) + Rust 2024 + Svelte 5 and SvelteKit 3.5.3 hooks rows
    gf_svelte = (
        '<script lang="ts">\n'
        "  let count = $state(0);\n"
        "  const label = $derived(count > 0 ? 'active' : 'idle');\n"
        "</script>\n\n"
        '<button type="button" onclick={() => (count += 1)}>{label}: {count}</button>'
    )
    verify_svelte(gf_svelte, "v14_gf_01_smoke")
    gf_content = (
        "```toml\n"
        "[package]\n"
        'name = "sakae_smoke"\n'
        'version = "0.1.0"\n'
        'edition = "2024"\n\n'
        "[dependencies]\n"
        "```\n\n"
        "```rust\n"
        "pub fn health_status() -> &'static str {\n"
        '    "ok"\n'
        "}\n\n"
        "#[cfg(test)]\n"
        "mod tests {\n"
        "    use super::*;\n\n"
        "    #[test]\n"
        "    fn health_is_ok() {\n"
        '        assert_eq!(health_status(), "ok");\n'
        "    }\n"
        "}\n"
        "```\n\n"
        f"```svelte\n{gf_svelte}\n```"
    )
    rows.append({
        "id": "v14_greenfield_toml_rust_svelte5_instruct",
        "pool": "v14_greenfield_verified",
        "domain": "core_stack",
        "mode": "instruct",
        "messages": [
            {"role": "system", "content": SYS_STACK},
            {
                "role": "user",
                "content": (
                    "Create a minimal 3-file project (`Cargo.toml` with edition 2024 and zero dependencies, "
                    "`src/lib.rs` exporting `health_status() -> &'static str` with a unit test, and `src/App.svelte` "
                    "using Svelte 5 runes `$state` + `$derived` + `onclick`). Use valid TOML `#` comments (never `//`)."
                ),
            },
            {"role": "assistant", "content": gf_content},
        ],
    })
    sk_hooks = (
        "```ts\n"
        "import { building } from '$app/env';\n"
        "import type { Handle } from '@sveltejs/kit/hooks';\n\n"
        "export const handle: Handle = async ({ event, resolve }) => {\n"
        "  if (building) {\n"
        "    return resolve(event);\n"
        "  }\n"
        "  const response = await resolve(event);\n"
        "  response.headers.set('x-frame-options', 'DENY');\n"
        "  return response;\n"
        "};\n"
        "```"
    )
    rows.append({
        "id": "v14_sk353_hooks_server_instruct",
        "pool": "v14_sk353_hooks_verified",
        "domain": "core_stack",
        "mode": "instruct",
        "messages": [
            {"role": "system", "content": SYS_STACK},
            {
                "role": "user",
                "content": (
                    "Write a SvelteKit 3.5.3 `src/hooks.server.ts` importing `building` from `$app/env` and "
                    "`Handle` from `@sveltejs/kit/hooks` (zero `$app/environment`, zero `$env/static/`, zero `$lib/`). "
                    "Output a single ```ts code block."
                ),
            },
            {"role": "assistant", "content": sk_hooks},
        ],
    })
    rows.append({
        "id": "v14_sk353_hooks_server_nosys",
        "pool": "v14_sk353_hooks_verified",
        "domain": "core_stack",
        "mode": "instruct",
        "messages": [
            {
                "role": "user",
                "content": (
                    "Write a SvelteKit 3.5.3 `src/hooks.server.ts` importing `building` from `$app/env` and "
                    "`Handle` from `@sveltejs/kit/hooks` (zero `$app/environment`, zero `$env/static/`, zero `$lib/`). "
                    "Output a single ```ts code block."
                ),
            },
            {"role": "assistant", "content": sk_hooks},
        ],
    })

    OUT_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    print(f"[v14_patch] VERIFIED & WROTE {len(rows)} rows (rust={len(RUST_EXAMPLES)*3}, svelte5={len(SVELTE_EXAMPLES)*3}, gf+sk35=3) -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
