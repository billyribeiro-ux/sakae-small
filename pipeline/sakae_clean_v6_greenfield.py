#!/usr/bin/env python3
"""Sakae Clean v6 Pillar 2 — Real-Compiler-Executed Greenfield & Surgical Recovery SFT.

Every single clean greenfield workspace (36 train + 10 disjoint valid) and every
single multi-turn error-recovery trajectory (24 train + 8 disjoint valid) is ACTUALLY
executed locally against:
  - `cargo clippy --all-targets -- -D warnings` (Rust Edition 2024, rustc 1.100.1)
  - `cargo test` (real `#[tokio::test]` testing valid & invalid `POST` via `oneshot`)
  - `pnpm install` (pnpm 12.28.0)
  - `pnpm exec svelte-kit sync` (SvelteKit 3.5.2)
  - `vp check` (vite-plus 1.10.0)
  - `pnpm exec tsc --noEmit` (typescript 7.1.1-rc)
  - `vp build` (vite-plus 1.10.0)
  - `svelte@5.60.2` compiler (`0` errors, `0` warnings)

Specifically eliminates EVERY coding defect uncovered in the `v5b` live E2E autopsy:
  - Axum 0.8: `axum::routing::{get, post}`, chained `.route(...)`, `State(state)`,
    `axum::body::Body`, `use tower::ServiceExt;`, separate `CreateRequest` vs `Record`,
    `.trim()`, `(StatusCode::CREATED, Json(rec))`, `(StatusCode::UNPROCESSABLE_ENTITY|BAD_REQUEST, Json(err))`.
  - SvelteKit 3.5 + Vite+ + TS 7: `vite-plus`, `@sveltejs/kit/vite`, default adapter import,
    valid `app.html` (`%sveltekit.head%`/`%sveltekit.body%`), `$derived(expr)` & `$derived.by`,
    `#lib/*` imports without `.ts` extension, `Number.isInteger && !Number.isNaN`.
  - Real stderr-driven `run_command (rc!=0) -> read_file -> minimal edit_file -> re-run (rc==0)`
    recovery trajectories with ZERO `pkill`, ZERO fabricated pass tokens, ZERO noop overwrites.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v4_greenfield as gf_v4  # noqa: E402

FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt
_tc = gen_v1._tc
_numbered = gen_v1._numbered

V6_TOOLCHAIN_DIR = Path("/tmp/sakae_clean_v6_toolchain")
V6_WORKSPACES_DIR = V6_TOOLCHAIN_DIR / "workspaces"
V6_RUST_TARGET_DIR = V6_TOOLCHAIN_DIR / "cargo_target"
V6_SEED_CARGO_LOCK = V6_TOOLCHAIN_DIR / "seed.Cargo.lock"
V6_CACHE_PATH = V6_TOOLCHAIN_DIR / "greenfield_v6_compile_cache.json"
V6_CACHE_SCHEMA = "sakae-clean-v6-greenfield-compile-v1"

EXTRA_PATH = [
    "/Users/billyribeiro/.local/share/vite-plus/bin",
    "/Users/billyribeiro/.local/share/mise/shims",
    "/Users/billyribeiro/.cargo/bin",
    "/opt/homebrew/bin",
    "/usr/local/bin",
]


@dataclass(frozen=True)
class V6WorkspaceSpec:
    spec_id: str
    split: str  # "train" | "valid"
    app_name: str
    pkg_slug: str
    crate_name: str
    route: str
    entity: str  # e.g. "ValveLog"
    str_field: str
    num_field: str
    min_num: int
    max_num: int
    invalid_status: str  # "UNPROCESSABLE_ENTITY" | "BAD_REQUEST"
    accent_hue: int
    seed_label: str
    seed_val: int
    ui_style: str


@dataclass(frozen=True)
class V6RecoverySpec:
    rec_id: str
    split: str
    stack: str  # "rust" | "web"
    base_spec_id: str
    target_file: str
    broken_search: str
    broken_replace_to_seed: str
    summary: str
    check_cmd: str  # exact command that surfaces the seeded error


# 36 distinct clean train workspaces (disjoint from all benchmarks!)
TRAIN_V6_SPECS: tuple[V6WorkspaceSpec, ...] = (
    V6WorkspaceSpec("v6_tr_01", "train", "Penstock Intake Log", "penstock-intake", "penstock_intake_api", "/api/intakes", "IntakeCheck", "gate_ref", "level", 1, 5, "UNPROCESSABLE_ENTITY", 205, "INTAKE-A1", 3, "cards"),
    V6WorkspaceSpec("v6_tr_02", "train", "Slipway Winch Desk", "slipway-winch", "slipway_winch_api", "/api/winches", "WinchPull", "cradle_id", "tier", 1, 5, "BAD_REQUEST", 184, "CRADLE-04", 2, "table"),
    V6WorkspaceSpec("v6_tr_03", "train", "Substation Tap Grid", "substation-tap", "substation_tap_api", "/api/breakers", "BreakerTap", "bay_name", "urgency", 1, 5, "UNPROCESSABLE_ENTITY", 248, "BAY-E7", 4, "queue"),
    V6WorkspaceSpec("v6_tr_04", "train", "Spillway Crest Log", "spillway-crest", "spillway_crest_api", "/api/crests", "CrestGate", "weir_code", "grade", 1, 5, "BAD_REQUEST", 198, "WEIR-N2", 3, "cards"),
    V6WorkspaceSpec("v6_tr_05", "train", "Dredger Hopper Ops", "dredger-hopper", "dredger_hopper_api", "/api/hoppers", "HopperLoad", "barge_id", "rank", 1, 5, "UNPROCESSABLE_ENTITY", 156, "BARGE-12", 5, "table"),
    V6WorkspaceSpec("v6_tr_06", "train", "Smelter Potline Hub", "smelter-potline", "smelter_potline_api", "/api/pots", "PotSample", "cell_code", "severity", 1, 5, "BAD_REQUEST", 18, "CELL-09", 4, "queue"),
    V6WorkspaceSpec("v6_tr_07", "train", "Granary Dryer Desk", "granary-dryer", "granary_dryer_api", "/api/dryers", "DryerRun", "silo_tag", "band", 1, 5, "UNPROCESSABLE_ENTITY", 68, "SILO-W3", 2, "cards"),
    V6WorkspaceSpec("v6_tr_08", "train", "Cablecar Grip Audit", "cablecar-grip", "cablecar_grip_api", "/api/grips", "GripAudit", "car_ref", "score", 1, 5, "BAD_REQUEST", 292, "CAR-22", 3, "table"),
    V6WorkspaceSpec("v6_tr_09", "train", "Beacon Lens Ledger", "beacon-lens", "beacon_lens_api", "/api/lamps", "LampCheck", "tower_id", "class_num", 1, 5, "UNPROCESSABLE_ENTITY", 118, "TOWER-05", 1, "queue"),
    V6WorkspaceSpec("v6_tr_10", "train", "Kiln Soak Schedule", "kiln-soak", "kiln_soak_api", "/api/soaks", "SoakCycle", "hearth_id", "stage", 1, 5, "BAD_REQUEST", 28, "HEARTH-3", 4, "cards"),
    V6WorkspaceSpec("v6_tr_11", "train", "Estuary Buoy Grid", "estuary-buoy", "estuary_buoy_api", "/api/buoys", "BuoyPing", "station", "alert_lvl", 1, 5, "UNPROCESSABLE_ENTITY", 204, "BUOY-S8", 2, "table"),
    V6WorkspaceSpec("v6_tr_12", "train", "Viaduct Span Watch", "viaduct-span", "viaduct_span_api", "/api/girders", "GirderLog", "pier_code", "risk", 1, 5, "BAD_REQUEST", 242, "PIER-14", 3, "queue"),
    V6WorkspaceSpec("v6_tr_13", "train", "Orchard Coldstore", "orchard-cold", "orchard_cold_api", "/api/crates", "CrateLot", "room_code", "tier", 1, 5, "UNPROCESSABLE_ENTITY", 142, "ROOM-C4", 2, "cards"),
    V6WorkspaceSpec("v6_tr_14", "train", "Quarry Haul Board", "quarry-haul", "quarry_haul_api", "/api/hauls", "HaulTrip", "truck_ref", "priority", 1, 5, "BAD_REQUEST", 58, "TRUCK-77", 5, "table"),
    V6WorkspaceSpec("v6_tr_15", "train", "Lockgate Canal Hub", "lockgate-canal", "lockgate_canal_api", "/api/vessels", "CanalPass", "hull_tag", "slot", 1, 5, "UNPROCESSABLE_ENTITY", 188, "HULL-91", 3, "queue"),
    V6WorkspaceSpec("v6_tr_16", "train", "Spindle Mill Desk", "spindle-mill", "spindle_mill_api", "/api/spools", "SpoolRun", "loom_id", "grade", 1, 5, "BAD_REQUEST", 312, "LOOM-11", 2, "cards"),
    V6WorkspaceSpec("v6_tr_17", "train", "Gantry Yard Lifts", "gantry-lifts", "gantry_lifts_api", "/api/lifts", "YardLift", "crane_id", "level", 1, 5, "UNPROCESSABLE_ENTITY", 16, "CRANE-02", 4, "table"),
    V6WorkspaceSpec("v6_tr_18", "train", "Culvert Flow Watch", "culvert-flow", "culvert_flow_api", "/api/sensors", "FlowProbe", "node_id", "urgency", 1, 5, "BAD_REQUEST", 164, "NODE-19", 1, "queue"),
    V6WorkspaceSpec("v6_tr_19", "train", "Cairn Trail Relay", "cairn-relay", "cairn_relay_api", "/api/beacons", "TrailPing", "ridge_id", "band", 1, 5, "UNPROCESSABLE_ENTITY", 96, "RIDGE-06", 3, "cards"),
    V6WorkspaceSpec("v6_tr_20", "train", "Barge Ballast Ops", "barge-ballast", "barge_ballast_api", "/api/tanks", "TankTrim", "tank_ref", "rank", 1, 5, "BAD_REQUEST", 268, "TANK-B5", 2, "table"),
    V6WorkspaceSpec("v6_tr_21", "train", "Trellis Grow Zones", "trellis-zones", "trellis_zones_api", "/api/zones", "ZoneFeed", "bay_ref", "stage", 1, 5, "UNPROCESSABLE_ENTITY", 128, "ZONE-08", 4, "queue"),
    V6WorkspaceSpec("v6_tr_22", "train", "Arbor Timber Mill", "arbor-mill", "arbor_mill_api", "/api/planks", "PlankCut", "saw_line", "grade", 1, 5, "BAD_REQUEST", 42, "SAW-03", 3, "cards"),
    V6WorkspaceSpec("v6_tr_23", "train", "Trestle Rail Switch", "trestle-switch", "trestle_switch_api", "/api/switches", "RailPoint", "junction", "priority", 1, 5, "UNPROCESSABLE_ENTITY", 232, "JUNC-15", 5, "table"),
    V6WorkspaceSpec("v6_tr_24", "train", "Cistern Aquifer Hub", "cistern-hub", "cistern_hub_api", "/api/pumps", "PumpState", "well_id", "level", 1, 5, "BAD_REQUEST", 196, "WELL-07", 2, "queue"),
    V6WorkspaceSpec("v6_tr_25", "train", "Belfry Chime Sync", "belfry-sync", "belfry_sync_api", "/api/bells", "BellSync", "chime_id", "rank", 1, 5, "UNPROCESSABLE_ENTITY", 286, "BELL-04", 1, "cards"),
    V6WorkspaceSpec("v6_tr_26", "train", "Drydock Hull Desk", "drydock-hull", "drydock_hull_api", "/api/plates", "HullPlate", "frame_id", "severity", 1, 5, "BAD_REQUEST", 174, "FRAME-31", 4, "table"),
    V6WorkspaceSpec("v6_tr_27", "train", "Pump House Cycles", "pump-cycles", "pump_cycles_api", "/api/cycles", "PumpRun", "unit_ref", "tier", 1, 5, "UNPROCESSABLE_ENTITY", 214, "UNIT-P2", 3, "queue"),
    V6WorkspaceSpec("v6_tr_28", "train", "Tunnel Vent Array", "tunnel-array", "tunnel_array_api", "/api/vents", "VentUnit", "shaft_id", "urgency", 1, 5, "BAD_REQUEST", 180, "SHAFT-N1", 4, "cards"),
    V6WorkspaceSpec("v6_tr_29", "train", "Battery Rack BMS", "battery-rack", "battery_rack_api", "/api/racks", "RackCheck", "bus_tag", "grade", 1, 5, "UNPROCESSABLE_ENTITY", 148, "BUS-06", 2, "table"),
    V6WorkspaceSpec("v6_tr_30", "train", "Cleanroom HEPA Hub", "cleanroom-hub", "cleanroom_hub_api", "/api/filters", "HepaUnit", "suite_id", "priority", 1, 5, "BAD_REQUEST", 170, "SUITE-5", 3, "queue"),
    V6WorkspaceSpec("v6_tr_31", "train", "Tram Depot Bays", "tram-bays", "tram_bays_api", "/api/trams", "TramCheck", "depot_bay", "level", 1, 5, "UNPROCESSABLE_ENTITY", 306, "TRAM-108", 2, "cards"),
    V6WorkspaceSpec("v6_tr_32", "train", "Geothermal Bore Log", "geo-bores", "geo_bores_api", "/api/bores", "BoreProbe", "pad_ref", "score", 1, 5, "BAD_REQUEST", 44, "PAD-G3", 5, "table"),
    V6WorkspaceSpec("v6_tr_33", "train", "Harbor Pilot Desk", "harbor-desk", "harbor_desk_api", "/api/pilots", "PilotSlot", "berth_id", "band", 1, 5, "UNPROCESSABLE_ENTITY", 220, "BERTH-8", 3, "queue"),
    V6WorkspaceSpec("v6_tr_34", "train", "Brewery Mash Log", "brewery-log", "brewery_log_api", "/api/mashes", "MashBatch", "tun_ref", "stage", 1, 5, "BAD_REQUEST", 72, "TUN-04", 2, "cards"),
    V6WorkspaceSpec("v6_tr_35", "train", "Compost Turn Desk", "compost-desk", "compost_desk_api", "/api/windrows", "WindrowOp", "row_ref", "tier", 1, 5, "UNPROCESSABLE_ENTITY", 112, "ROW-E9", 4, "table"),
    V6WorkspaceSpec("v6_tr_36", "train", "Relay Tower Links", "relay-links", "relay_links_api", "/api/towers", "TowerLink", "mast_ref", "priority", 1, 5, "BAD_REQUEST", 258, "MAST-R2", 3, "queue"),
)

# 10 completely disjoint valid workspaces
VALID_V6_SPECS: tuple[V6WorkspaceSpec, ...] = (
    V6WorkspaceSpec("v6_va_01", "valid", "Flume Hydro Gauge", "flume-hydro", "flume_hydro_api", "/api/chutes", "ChuteRead", "flume_id", "tier", 1, 5, "UNPROCESSABLE_ENTITY", 212, "FLUME-01", 3, "table"),
    V6WorkspaceSpec("v6_va_02", "valid", "Basalt Core Archive", "basalt-core", "basalt_core_api", "/api/cores", "CoreTray", "drill_ref", "grade", 1, 5, "BAD_REQUEST", 34, "CORE-14", 2, "cards"),
    V6WorkspaceSpec("v6_va_03", "valid", "Apiary Hive Scales", "apiary-hive", "apiary_hive_api", "/api/hives", "HiveScale", "yard_ref", "level", 1, 5, "UNPROCESSABLE_ENTITY", 82, "HIVE-07", 4, "queue"),
    V6WorkspaceSpec("v6_va_04", "valid", "Saltpan Brine Grid", "saltpan-brine", "saltpan_brine_api", "/api/ponds", "BrinePond", "pan_code", "band", 1, 5, "BAD_REQUEST", 190, "PAN-W4", 3, "table"),
    V6WorkspaceSpec("v6_va_05", "valid", "Glazier Pane Rack", "glazier-rack", "glazier_rack_api", "/api/panes", "PaneBatch", "rack_ref", "rank", 1, 5, "UNPROCESSABLE_ENTITY", 254, "RACK-19", 2, "cards"),
    V6WorkspaceSpec("v6_va_06", "valid", "Ropeway Cable Ops", "ropeway-ops", "ropeway_ops_api", "/api/cabins", "CabinCheck", "grip_ref", "urgency", 1, 5, "BAD_REQUEST", 150, "CABIN-5", 5, "queue"),
    V6WorkspaceSpec("v6_va_07", "valid", "Mooring Berth Ops", "mooring-berth", "mooring_berth_api", "/api/bollards", "BollardLog", "quay_ref", "priority", 1, 5, "UNPROCESSABLE_ENTITY", 224, "QUAY-B2", 3, "table"),
    V6WorkspaceSpec("v6_va_08", "valid", "Malting Floor Log", "malting-floor", "malting_floor_api", "/api/steeps", "SteepLot", "floor_id", "stage", 1, 5, "BAD_REQUEST", 64, "FLOOR-3", 2, "cards"),
    V6WorkspaceSpec("v6_va_09", "valid", "Sawmill Kerf Bench", "sawmill-kerf", "sawmill_kerf_api", "/api/cants", "CantCut", "bench_id", "score", 1, 5, "UNPROCESSABLE_ENTITY", 48, "BENCH-9", 4, "queue"),
    V6WorkspaceSpec("v6_va_10", "valid", "Cofferdam Sump Grid", "cofferdam-sump", "cofferdam_sump_api", "/api/sumps", "SumpLevel", "cell_ref", "severity", 1, 5, "BAD_REQUEST", 172, "SUMP-02", 3, "table"),
)


def _render_cargo_toml(spec: V6WorkspaceSpec) -> str:
    return (
        "[package]\n"
        f'name = "{spec.crate_name}"\n'
        'version = "0.1.0"\n'
        'edition = "2024"\n\n'
        "[dependencies]\n"
        'axum = "0.8.9"\n'
        'serde = { version = "1.0.230", features = ["derive"] }\n'
        'serde_json = "1.0.157"\n'
        'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n'
        "[dev-dependencies]\n"
        'tower = { version = "0.5.3", features = ["util"] }\n'
    )


def _render_rust_lib(spec: V6WorkspaceSpec) -> str:
    sf = spec.str_field
    nf = spec.num_field
    ent = spec.entity
    rt = spec.route
    is_va = spec.split == "valid"
    state_name = "ServiceState" if is_va else "AppState"
    vec_field = "entries" if is_va else "records"
    fn_router = "service_router" if is_va else "build_app"
    err_status = f"StatusCode::{spec.invalid_status}"

    return (
        "use axum::{\n"
        "    Json, Router,\n"
        "    extract::State,\n"
        "    http::StatusCode,\n"
        "    routing::{get, post},\n"
        "};\n"
        "use serde::{Deserialize, Serialize};\n"
        "use std::sync::{Arc, RwLock};\n\n"
        "#[derive(Clone, Debug, Serialize, Deserialize)]\n"
        f"pub struct Create{ent}Request {{\n"
        f"    pub {sf}: String,\n"
        f"    pub {nf}: u8,\n"
        "}\n\n"
        "#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]\n"
        f"pub struct {ent}Record {{\n"
        "    pub id: u64,\n"
        f"    pub {sf}: String,\n"
        f"    pub {nf}: u8,\n"
        "}\n\n"
        "#[derive(Clone, Debug, Serialize, Deserialize)]\n"
        "pub struct ErrorBody {\n"
        "    pub error: String,\n"
        "}\n\n"
        "#[derive(Clone, Default)]\n"
        f"pub struct {state_name} {{\n"
        f"    {vec_field}: Arc<RwLock<Vec<{ent}Record>>>,\n"
        "}\n\n"
        "async fn health_handler() -> (StatusCode, Json<serde_json::Value>) {\n"
        '    (StatusCode::OK, Json(serde_json::json!({ "status": "ok" })))\n'
        "}\n\n"
        f"async fn list_records(State(state): State<{state_name}>) -> Result<Json<Vec<{ent}Record>>, (StatusCode, Json<ErrorBody>)> {{\n"
        f"    let guard = state.{vec_field}.read().map_err(|_| (\n"
        "        StatusCode::INTERNAL_SERVER_ERROR,\n"
        '        Json(ErrorBody { error: "state lock poisoned".to_string() }),\n'
        "    ))?;\n"
        "    Ok(Json(guard.clone()))\n"
        "}\n\n"
        "async fn create_record(\n"
        f"    State(state): State<{state_name}>,\n"
        f"    Json(payload): Json<Create{ent}Request>,\n"
        f") -> Result<(StatusCode, Json<{ent}Record>), (StatusCode, Json<ErrorBody>)> {{\n"
        f"    let cleaned = payload.{sf}.trim().to_string();\n"
        f"    if cleaned.is_empty() || !({spec.min_num}..={spec.max_num}).contains(&payload.{nf}) {{\n"
        f"        return Err(({err_status}, Json(ErrorBody {{\n"
        f'            error: "{sf} must be non-empty and {nf} in {spec.min_num}..={spec.max_num}".to_string(),\n'
        "        })));\n"
        "    }\n"
        f"    let mut guard = state.{vec_field}.write().map_err(|_| (\n"
        "        StatusCode::INTERNAL_SERVER_ERROR,\n"
        '        Json(ErrorBody { error: "state lock poisoned".to_string() }),\n'
        "    ))?;\n"
        f"    let rec = {ent}Record {{\n"
        "        id: (guard.len() as u64) + 1,\n"
        f"        {sf}: cleaned,\n"
        f"        {nf}: payload.{nf},\n"
        "    };\n"
        "    guard.push(rec.clone());\n"
        "    Ok((StatusCode::CREATED, Json(rec)))\n"
        "}\n\n"
        f"async fn clear_records(State(state): State<{state_name}>) -> Result<StatusCode, (StatusCode, Json<ErrorBody>)> {{\n"
        f"    let mut guard = state.{vec_field}.write().map_err(|_| (\n"
        "        StatusCode::INTERNAL_SERVER_ERROR,\n"
        '        Json(ErrorBody { error: "state lock poisoned".to_string() }),\n'
        "    ))?;\n"
        "    guard.clear();\n"
        "    Ok(StatusCode::NO_CONTENT)\n"
        "}\n\n"
        f"pub fn {fn_router}(state: {state_name}) -> Router {{\n"
        "    Router::new()\n"
        '        .route("/api/health", get(health_handler))\n'
        f'        .route("{rt}", get(list_records).post(create_record))\n'
        f'        .route("{rt}/clear", post(clear_records))\n'
        "        .with_state(state)\n"
        "}\n\n"
        "#[cfg(test)]\n"
        "mod tests {\n"
        "    use super::*;\n"
        "    use axum::{body::Body, http::Request};\n"
        "    use tower::ServiceExt;\n\n"
        "    #[tokio::test]\n"
        "    async fn creates_valid_record_and_returns_201_json() {\n"
        f"        let app = {fn_router}({state_name}::default());\n"
        f'        let body = serde_json::json!({{ "{sf}": "  {spec.seed_label}  ", "{nf}": {spec.seed_val} }}).to_string();\n'
        "        let req = Request::builder()\n"
        '            .method("POST")\n'
        f'            .uri("{rt}")\n'
        '            .header("content-type", "application/json")\n'
        "            .body(Body::from(body));\n"
        "        assert!(req.is_ok());\n"
        "        if let Ok(r) = req {\n"
        "            let Ok(resp) = app.oneshot(r).await;\n"
        "            assert_eq!(resp.status(), StatusCode::CREATED);\n"
        "        }\n"
        "    }\n\n"
        "    #[tokio::test]\n"
        "    async fn rejects_blank_label_or_out_of_range_metric() {\n"
        f"        let app = {fn_router}({state_name}::default());\n"
        f'        let body = serde_json::json!({{ "{sf}": "   ", "{nf}": 9 }}).to_string();\n'
        "        let req = Request::builder()\n"
        '            .method("POST")\n'
        f'            .uri("{rt}")\n'
        '            .header("content-type", "application/json")\n'
        "            .body(Body::from(body));\n"
        "        assert!(req.is_ok());\n"
        "        if let Ok(r) = req {\n"
        "            let Ok(resp) = app.oneshot(r).await;\n"
        f"            assert_eq!(resp.status(), {err_status});\n"
        "        }\n"
        "    }\n"
        "}\n"
    )


def _render_web_package_json(spec: V6WorkspaceSpec) -> str:
    return (
        "{\n"
        f'  "name": "{spec.pkg_slug}-web",\n'
        '  "version": "1.0.0",\n'
        '  "private": true,\n'
        '  "type": "module",\n'
        '  "imports": {\n'
        '    "#lib/*": "./src/lib/*.ts"\n'
        "  },\n"
        '  "scripts": {\n'
        '    "dev": "vp dev",\n'
        '    "sync": "svelte-kit sync",\n'
        '    "check": "svelte-kit sync && vp check && pnpm exec tsc --noEmit",\n'
        '    "build": "vp build",\n'
        '    "preview": "vp preview",\n'
        '    "test": "vp test run"\n'
        "  },\n"
        '  "devDependencies": {\n'
        '    "@sveltejs/adapter-node": "6.0.7",\n'
        '    "@sveltejs/kit": "3.5.2",\n'
        '    "@sveltejs/vite-plugin-svelte": "7.3.3",\n'
        '    "svelte": "5.60.2",\n'
        '    "typescript": "7.1.1-rc",\n'
        '    "vite-plus": "1.10.0"\n'
        "  },\n"
        '  "packageManager": "pnpm@12.28.0"\n'
        "}\n"
    )


def _render_web_tsconfig() -> str:
    return (
        "{\n"
        '  "extends": "$app/tsconfig",\n'
        '  "compilerOptions": {\n'
        '    "strict": true\n'
        "  },\n"
        '  "exclude": ["build", "dist", ".svelte-kit", "node_modules"]\n'
        "}\n"
    )


def _render_web_vite_config() -> str:
    return (
        'import adapter from "@sveltejs/adapter-node";\n'
        'import { sveltekit } from "@sveltejs/kit/vite";\n'
        'import { defineConfig } from "vite-plus";\n\n'
        "export default defineConfig({\n"
        "  plugins: [sveltekit({ adapter: adapter() })],\n"
        "});\n"
    )


def _render_web_app_html(spec: V6WorkspaceSpec) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "  <head>\n"
        '    <meta charset="utf-8" />\n'
        '    <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        f"    <title>{spec.app_name}</title>\n"
        "    %sveltekit.head%\n"
        "  </head>\n"
        "  <body>\n"
        '    <div style="display: contents">%sveltekit.body%</div>\n'
        "  </body>\n"
        "</html>\n"
    )


def _render_web_lib_validation(spec: V6WorkspaceSpec) -> str:
    return (
        f"export interface {spec.entity}Item {{\n"
        "  id: number;\n"
        f"  {spec.str_field}: string;\n"
        f"  {spec.num_field}: number;\n"
        "}\n\n"
        "export function validateEntry(\n"
        "  rawLabel: string,\n"
        "  rawLevel: number,\n"
        "): { ok: true; label: string; level: number } | { ok: false; error: string } {\n"
        "  const label = rawLabel.trim();\n"
        "  if (!label) {\n"
        f'    return {{ ok: false, error: "{spec.str_field} is required" }};\n'
        "  }\n"
        f"  if (!Number.isInteger(rawLevel) || Number.isNaN(rawLevel) || rawLevel < {spec.min_num} || rawLevel > {spec.max_num}) {{\n"
        f'    return {{ ok: false, error: "{spec.num_field} must be an integer between {spec.min_num} and {spec.max_num}" }};\n'
        "  }\n"
        "  return { ok: true, label, level: rawLevel };\n"
        "}\n"
    )


def _render_web_page_svelte(spec: V6WorkspaceSpec) -> str:
    sf = spec.str_field
    nf = spec.num_field
    hue = spec.accent_hue
    is_va = spec.split == "valid"
    cls = f"desk-{spec.pkg_slug}" if is_va else f"panel-{spec.pkg_slug}"
    return (
        '<script lang="ts">\n'
        f'  import {{ validateEntry, type {spec.entity}Item }} from "#lib/validation";\n\n'
        '  let draftLabel = $state("");\n'
        f"  let draftLevel = $state({spec.seed_val});\n"
        '  let errorMessage = $state("");\n'
        f"  let items = $state<{spec.entity}Item[]>([\n"
        f'    {{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }},\n'
        "  ]);\n\n"
        "  let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);\n"
        "  let highCount = $derived.by(() => {\n"
        "    let total = 0;\n"
        "    for (const row of items) {\n"
        f"      if (row.{nf} >= 4) total += 1;\n"
        "    }\n"
        "    return total;\n"
        "  });\n\n"
        "  function addItem(ev: SubmitEvent): void {\n"
        "    ev.preventDefault();\n"
        "    const checked = validateEntry(draftLabel, draftLevel);\n"
        "    if (!checked.ok) {\n"
        "      errorMessage = checked.error;\n"
        "      return;\n"
        "    }\n"
        '    errorMessage = "";\n'
        f"    items = [...items, {{ id: nextId, {sf}: checked.label, {nf}: checked.level }}];\n"
        '    draftLabel = "";\n'
        "  }\n"
        "</script>\n\n"
        f'<main class="{cls}">\n'
        "  <header>\n"
        f"    <h1>{spec.app_name}</h1>\n"
        '    <p role="status">Total: {items.length} | High: {highCount}</p>\n'
        "  </header>\n\n"
        "  <form onsubmit={addItem}>\n"
        f'    <label>{sf} <input value={{draftLabel}} oninput={{(e) => (draftLabel = e.currentTarget.value)}} /></label>\n'
        f'    <label>{nf} <input type="number" min="{spec.min_num}" max="{spec.max_num}" value={{draftLevel}} oninput={{(e) => (draftLevel = Number(e.currentTarget.value))}} /></label>\n'
        '    <button type="submit">Add</button>\n'
        "  </form>\n\n"
        "  {#if errorMessage}\n"
        '    <p role="alert" class="err">{errorMessage}</p>\n'
        "  {/if}\n\n"
        "  <ul>\n"
        "    {#each items as item (item.id)}\n"
        f'      {{const badge = $derived(item.{nf} >= 4 ? "HIGH" : "STD")}}\n'
        f"      <li>#{{item.id}} {{item.{sf}}} — {{item.{nf}}} ({{badge}})</li>\n"
        "    {/each}\n"
        "  </ul>\n"
        "</main>\n\n"
        "<style>\n"
        f"  .{cls} {{\n"
        "    display: grid;\n"
        "    gap: 0.75rem;\n"
        "    padding: 1.25rem;\n"
        f"    background: oklch(0.16 0.02 {hue});\n"
        f"    color: oklch(0.95 0.01 {hue});\n"
        "  }\n"
        "  .err {\n"
        "    color: oklch(0.75 0.16 25);\n"
        "  }\n"
        "</style>\n"
    )


def _workspace_files(spec: V6WorkspaceSpec) -> dict[str, str]:
    return {
        "api/Cargo.toml": _render_cargo_toml(spec),
        "api/src/lib.rs": _render_rust_lib(spec),
        "web/.gitignore": ".svelte-kit/\nnode_modules/\nbuild/\n",
        "web/package.json": _render_web_package_json(spec),
        "web/tsconfig.json": _render_web_tsconfig(),
        "web/vite.config.ts": _render_web_vite_config(),
        "web/src/app.html": _render_web_app_html(spec),
        "web/src/lib/validation.ts": _render_web_lib_validation(spec),
        "web/src/routes/+page.svelte": _render_web_page_svelte(spec),
    }


def _files_sha256(files: dict[str, str]) -> str:
    h = hashlib.sha256()
    for k in sorted(files):
        h.update(k.encode("utf-8"))
        h.update(b"\0")
        h.update(files[k].encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _build_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = ":".join(EXTRA_PATH + [env.get("PATH", "")])
    if extra:
        env.update(extra)
    return env


def _run_cmd(cmd: list[str], cwd: Path, extra_env: dict[str, str] | None = None, timeout: int = 180) -> dict[str, Any]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=_build_env(extra_env),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    return {
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def _compile_svelte_zero_warn(web_dir: Path, svelte_code: str) -> dict[str, Any]:
    js = (
        "import fs from 'node:fs';\n"
        "import { compile } from 'svelte/compiler';\n"
        "const src = fs.readFileSync(0, 'utf8');\n"
        "try {\n"
        "  const res = compile(src, { filename: '+page.svelte', generate: 'client', runes: true });\n"
        "  const warns = (res.warnings || []).map(w => w.code);\n"
        "  console.log(JSON.stringify({ ok: warns.length === 0, warnings: warns }));\n"
        "} catch (e) {\n"
        "  console.log(JSON.stringify({ ok: false, error: String(e && e.message ? e.message : e) }));\n"
        "}\n"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js],
        cwd=str(web_dir),
        env=_build_env(),
        input=svelte_code,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[:400]}
    return json.loads(proc.stdout.strip())


def _compile_single_v6_workspace(spec: V6WorkspaceSpec, files: dict[str, str]) -> dict[str, Any]:
    ws_dir = V6_WORKSPACES_DIR / spec.spec_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir)
    for rel, content in files.items():
        p = ws_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    if V6_SEED_CARGO_LOCK.is_file():
        shutil.copy2(V6_SEED_CARGO_LOCK, ws_dir / "api" / "Cargo.lock")

    rust_env = {"RUSTUP_TOOLCHAIN": "1.100.1", "CARGO_TARGET_DIR": str(V6_RUST_TARGET_DIR)}
    clippy = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
    ctest = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env)

    lock_p = ws_dir / "api" / "Cargo.lock"
    if clippy["exit_code"] == 0 and lock_p.is_file() and not V6_SEED_CARGO_LOCK.is_file():
        V6_SEED_CARGO_LOCK.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lock_p, V6_SEED_CARGO_LOCK)

    p_inst = _run_cmd(["pnpm", "install", "--prefer-offline"], ws_dir / "web")
    p_sync = _run_cmd(["pnpm", "exec", "svelte-kit", "sync"], ws_dir / "web")
    p_chk = _run_cmd(["vp", "check"], ws_dir / "web")
    p_tsc = _run_cmd(["pnpm", "exec", "tsc", "--noEmit"], ws_dir / "web")
    p_bld = _run_cmd(["vp", "build"], ws_dir / "web")
    sv_comp = _compile_svelte_zero_warn(ws_dir / "web", files["web/src/routes/+page.svelte"])

    passed = (
        clippy["exit_code"] == 0
        and ctest["exit_code"] == 0
        and p_inst["exit_code"] == 0
        and p_sync["exit_code"] == 0
        and p_chk["exit_code"] == 0
        and p_tsc["exit_code"] == 0
        and p_bld["exit_code"] == 0
        and bool(sv_comp.get("ok"))
    )
    shutil.rmtree(ws_dir, ignore_errors=True)

    return {
        "spec_id": spec.spec_id,
        "split": spec.split,
        "files_sha256": _files_sha256(files),
        "cache_schema": V6_CACHE_SCHEMA,
        "passed": passed,
        "cargo_clippy": {
            "exit_code": clippy["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(clippy["stdout"] + "\n" + clippy["stderr"], ws_dir, spec.crate_name), 350),
        },
        "cargo_test": {
            "exit_code": ctest["exit_code"],
            "tail": gf_v4._extract_clean_cargo_test_receipt(ctest["stdout"], ctest["stderr"], ws_dir, spec.crate_name, 550),
        },
        "pnpm_install": {
            "exit_code": p_inst["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(p_inst["stdout"] + "\n" + p_inst["stderr"], ws_dir), 250),
        },
        "svelte_kit_sync": {
            "exit_code": p_sync["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(p_sync["stdout"] + "\n" + p_sync["stderr"], ws_dir), 200),
        },
        "vp_check": {
            "exit_code": p_chk["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(p_chk["stdout"] + "\n" + p_chk["stderr"], ws_dir), 300),
        },
        "tsc_noemit": {
            "exit_code": p_tsc["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(p_tsc["stdout"] + "\n" + p_tsc["stderr"], ws_dir), 250),
        },
        "vp_build": {
            "exit_code": p_bld["exit_code"],
            "tail": gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(p_bld["stdout"] + "\n" + p_bld["stderr"], ws_dir), 320),
        },
        "svelte_compiler": sv_comp,
    }


# ---------------------------------------------------------------------------
# 24 Real Multi-Turn Error-Recovery Scenarios (Train) + 8 Disjoint Valid
# Covers EVERY exact live-E2E compiler error from v5b autopsy!
# ---------------------------------------------------------------------------

TRAIN_V6_RECOVERY_SPECS: tuple[V6RecoverySpec, ...] = (
    # --- Rust / Axum 0.8 recovery (12 train) ---
    V6RecoverySpec("v6_rec_tr_01_axum_get", "train", "rust", "v6_tr_01", "api/src/lib.rs", '.route("/api/health", get(health_handler))', '.route("/api/health", axum::get(health_handler))', "Fixed `E0425: axum::get` to imported `get` from `axum::routing::{get, post}`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_02_axum_post", "train", "rust", "v6_tr_02", "api/src/lib.rs", '.route("/api/winches/clear", post(clear_records))', '.route("/api/winches/clear", axum::post(clear_records))', "Fixed `E0425: axum::post` to `post` from `axum::routing::{get, post}`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_03_axum_body", "train", "rust", "v6_tr_03", "api/src/lib.rs", "use axum::{body::Body, http::Request};", "use axum::http::{Request, body::Body};", "Fixed `E0433: axum::http::body::Body` to `axum::body::Body`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_04_service_ext", "train", "rust", "v6_tr_04", "api/src/lib.rs", "    use tower::ServiceExt;\n", "", "Added missing `use tower::ServiceExt;` to resolve `E0599: no method named 'oneshot'`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_05_dup_route", "train", "rust", "v6_tr_05", "api/src/lib.rs", '.route("/api/hoppers", get(list_records).post(create_record))', '.route("/api/hoppers", get(list_records))\n        .route("/api/hoppers", get(list_records).post(create_record))', "Removed duplicate `.route(\"/api/hoppers\", get(...))` registration fixing Axum 0.8 `Overlapping method route` runtime panic.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_06_serde_json", "train", "rust", "v6_tr_06", "api/Cargo.toml", 'serde_json = "1.0.157"\ntokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }', 'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }', "Moved `serde_json` from `[dev-dependencies]` to `[dependencies]` to fix `E0433: serde_json`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_07_tower_opt", "train", "rust", "v6_tr_07", "api/Cargo.toml", 'tower = { version = "0.5.3", features = ["util"] }', 'tower = { version = "0.5.3", features = ["util"], optional = true }', "Removed illegal `optional = true` from `[dev-dependencies]` `tower` entry.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_08_post_201", "train", "rust", "v6_tr_08", "api/src/lib.rs", "Ok((StatusCode::CREATED, Json(rec)))", "Ok((StatusCode::OK, Json(rec)))", "Returned `StatusCode::CREATED` (201) from POST handler to satisfy test assertion.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_09_trim_check", "train", "rust", "v6_tr_09", "api/src/lib.rs", "let cleaned = payload.tower_id.trim().to_string();\n    if cleaned.is_empty() || !(1..=5).contains(&payload.class_num) {", "let cleaned = payload.tower_id.clone();\n    if cleaned.is_empty() || payload.class_num == 0 {", "Added `.trim()` and `!(1..=5).contains(&payload.class_num)` validation so whitespace-only labels and out-of-range metrics return HTTP 422.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_10_service_ext2", "train", "rust", "v6_tr_10", "api/src/lib.rs", "    use tower::ServiceExt;\n", "", "Imported `tower::ServiceExt` in `#[cfg(test)]` module fixing `E0599` on `.oneshot`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_11_axum_body2", "train", "rust", "v6_tr_11", "api/src/lib.rs", "use axum::{body::Body, http::Request};", "use axum::http::{Request, body::Body};", "Changed `axum::http::body::Body` to `axum::body::Body` resolving `E0433`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_tr_12_axum_get2", "train", "rust", "v6_tr_12", "api/src/lib.rs", '.route("/api/health", get(health_handler))', '.route("/api/health", axum::get(health_handler))', "Replaced invalid `axum::get` with `get` imported from `axum::routing`.", "cargo clippy --all-targets -- -D warnings && cargo test"),

    # --- Web / SvelteKit 3.5 + Vite+ + Svelte 5.60 + TS 7 recovery (12 train) ---
    V6RecoverySpec("v6_rec_tr_13_vite_sk_imp", "train", "web", "v6_tr_13", "web/vite.config.ts", 'import { sveltekit } from "@sveltejs/kit/vite";', 'import { sveltekit } from "@sveltejs/vite-plugin-svelte";', "Fixed `vite.config.ts` import from `@sveltejs/vite-plugin-svelte` to `@sveltejs/kit/vite`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_14_vite_adp_imp", "train", "web", "v6_tr_14", "web/vite.config.ts", 'import adapter from "@sveltejs/adapter-node";', 'import { adapter } from "@sveltejs/adapter-node";', "Changed named `{ adapter }` import to default `import adapter from \"@sveltejs/adapter-node\"`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_15_app_html", "train", "web", "v6_tr_15", "web/src/app.html", '    %sveltekit.head%\n  </head>\n  <body>\n    <div style="display: contents">%sveltekit.body%</div>', '  </head>\n  <body>\n    <div id="app"></div>', "Restored missing `%sveltekit.head%` and `%sveltekit.body%` placeholders in `web/src/app.html`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_16_derived_thunk", "train", "web", "v6_tr_16", "web/src/routes/+page.svelte", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);\n  $derived(() => items.length);", "Removed illegal bare `$derived(() => ...)` statement call and kept expression-form `let nextId = $derived(...)`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_17_rune_import", "train", "web", "v6_tr_17", "web/src/routes/+page.svelte", '  let draftLabel = $state("");', '  import { $state, $derived } from "svelte";\n  let draftLabel = $state("");', "Removed illegal `import { $state, $derived } from \"svelte\"` rune import.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_18_const_state", "train", "web", "v6_tr_18", "web/src/routes/+page.svelte", '  let draftLabel = $state("");', '  const draftLabel = $state("");', "Changed `const draftLabel = $state(\"\")` to `let draftLabel = $state(\"\")` so reassignment compiles cleanly.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_19_vite_sk_imp2", "train", "web", "v6_tr_19", "web/vite.config.ts", 'import { sveltekit } from "@sveltejs/kit/vite";', 'import { sveltekit } from "@sveltejs/vite-plugin-svelte";', "Switched `sveltekit` plugin import to `@sveltejs/kit/vite` in `web/vite.config.ts`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_20_vite_adp_imp2", "train", "web", "v6_tr_20", "web/vite.config.ts", 'import adapter from "@sveltejs/adapter-node";', 'import { adapter } from "@sveltejs/adapter-node";', "Switched `@sveltejs/adapter-node` to default import in `web/vite.config.ts`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_21_app_html2", "train", "web", "v6_tr_21", "web/src/app.html", '    %sveltekit.head%\n  </head>\n  <body>\n    <div style="display: contents">%sveltekit.body%</div>', '  </head>\n  <body>\n    <div id="root"></div>', "Added required `%sveltekit.head%` and `%sveltekit.body%` SvelteKit placeholders to `web/src/app.html`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_22_derived_thunk2", "train", "web", "v6_tr_22", "web/src/routes/+page.svelte", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);\n  $derived(() => items.length + 1);", "Removed illegal bare `$derived(() => ...)` call failing Svelte 5.60.2 compiler and kept valid `let nextId = $derived(...)`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_23_dollar_var", "train", "web", "v6_tr_23", "web/src/routes/+page.svelte", '  let errorMessage = $state("");', '  let $errorMessage = $state("");', "Renamed illegal `$`-prefixed rune variable `$errorMessage` to `errorMessage`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_tr_24_ts_mismatch", "train", "web", "v6_tr_24", "web/src/lib/validation.ts", "  return { ok: true, label, level: rawLevel };", '  return { ok: true, label, level: String(rawLevel) };', "Fixed TS2322 return type mismatch (`string` vs `number`) in `web/src/lib/validation.ts`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
)

VALID_V6_RECOVERY_SPECS: tuple[V6RecoverySpec, ...] = (
    V6RecoverySpec("v6_rec_va_01_axum_get", "valid", "rust", "v6_va_01", "api/src/lib.rs", '.route("/api/health", get(health_handler))', '.route("/api/health", axum::get(health_handler))', "Replaced `axum::get` with `get` imported from `axum::routing`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_va_02_axum_body", "valid", "rust", "v6_va_02", "api/src/lib.rs", "use axum::{body::Body, http::Request};", "use axum::http::{Request, body::Body};", "Replaced `axum::http::body::Body` with `axum::body::Body`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_va_03_service_ext", "valid", "rust", "v6_va_03", "api/src/lib.rs", "    use tower::ServiceExt;\n", "", "Imported `tower::ServiceExt` so `Router::oneshot` resolves in `#[tokio::test]`.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_va_04_dup_route", "valid", "rust", "v6_va_04", "api/src/lib.rs", '.route("/api/ponds", get(list_records).post(create_record))', '.route("/api/ponds", get(list_records))\n        .route("/api/ponds", get(list_records).post(create_record))', "Removed duplicate `.route(\"/api/ponds\", get(...))` call fixing Axum 0.8 route collision panic.", "cargo clippy --all-targets -- -D warnings && cargo test"),
    V6RecoverySpec("v6_rec_va_05_vite_sk_imp", "valid", "web", "v6_va_05", "web/vite.config.ts", 'import { sveltekit } from "@sveltejs/kit/vite";', 'import { sveltekit } from "@sveltejs/vite-plugin-svelte";', "Changed `sveltekit` import from `@sveltejs/vite-plugin-svelte` to `@sveltejs/kit/vite`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_va_06_vite_adp_imp", "valid", "web", "v6_va_06", "web/vite.config.ts", 'import adapter from "@sveltejs/adapter-node";', 'import { adapter } from "@sveltejs/adapter-node";', "Changed `@sveltejs/adapter-node` named import to default import.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_va_07_app_html", "valid", "web", "v6_va_07", "web/src/app.html", '    %sveltekit.head%\n  </head>\n  <body>\n    <div style="display: contents">%sveltekit.body%</div>', '  </head>\n  <body>\n    <div id="app"></div>', "Restored `%sveltekit.head%` and `%sveltekit.body%` in `web/src/app.html`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
    V6RecoverySpec("v6_rec_va_08_derived_thunk", "valid", "web", "v6_va_08", "web/src/routes/+page.svelte", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);", "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);\n  $derived(() => items.length);", "Removed illegal bare `$derived(() => ...)` statement call and kept expression-form `let nextId = $derived(...)`.", "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"),
)


def _compile_recovery_v6(rec: V6RecoverySpec, base_spec: V6WorkspaceSpec) -> dict[str, Any]:
    good_files = _workspace_files(base_spec)
    orig_txt = good_files[rec.target_file]
    if rec.broken_search not in orig_txt:
        raise RuntimeError(f"V6RecoverySpec {rec.rec_id}: broken_search not found in {rec.target_file}")
    broken_txt = orig_txt.replace(rec.broken_search, rec.broken_replace_to_seed, 1)

    ws_dir = V6_WORKSPACES_DIR / rec.rec_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir)
    for rel, content in good_files.items():
        p = ws_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(broken_txt if rel == rec.target_file else content, encoding="utf-8")

    if V6_SEED_CARGO_LOCK.is_file():
        shutil.copy2(V6_SEED_CARGO_LOCK, ws_dir / "api" / "Cargo.lock")

    if rec.stack == "rust":
        rust_env = {"RUSTUP_TOOLCHAIN": "1.100.1", "CARGO_TARGET_DIR": str(V6_RUST_TARGET_DIR)}
        b_clip = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
        b_test = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env) if b_clip["exit_code"] == 0 else {"exit_code": b_clip["exit_code"], "stdout": "", "stderr": ""}
        before_rc = b_clip["exit_code"] if b_clip["exit_code"] != 0 else b_test["exit_code"]
        raw_before = (b_clip["stdout"] + "\n" + b_clip["stderr"]) if b_clip["exit_code"] != 0 else (b_test["stdout"] + "\n" + b_test["stderr"])
        before_out = gf_v4._extract_failure_receipt(raw_before, "", ws_dir, "rust", base_spec.crate_name, 750)

        (ws_dir / rec.target_file).write_text(orig_txt, encoding="utf-8")
        a_clip = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
        a_test = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env)
        after_rc = 0 if (a_clip["exit_code"] == 0 and a_test["exit_code"] == 0) else 1
        after_out = gf_v4._extract_clean_cargo_test_receipt(a_test["stdout"], a_test["stderr"], ws_dir, base_spec.crate_name, 550)
    else:
        _run_cmd(["pnpm", "install", "--prefer-offline"], ws_dir / "web")
        # Run full web chain until first failure so we capture exact real compiler stderr
        b_res = None
        for cmd in (
            ["pnpm", "exec", "svelte-kit", "sync"],
            ["vp", "check"],
            ["pnpm", "exec", "tsc", "--noEmit"],
            ["vp", "build"],
        ):
            r = _run_cmd(cmd, ws_dir / "web")
            if r["exit_code"] != 0:
                b_res = r
                break
        if b_res is None:
            # Check svelte compiler warnings/errors too
            sv_b = _compile_svelte_zero_warn(ws_dir / "web", broken_txt)
            before_rc = 0 if sv_b.get("ok") else 1
            before_out = json.dumps(sv_b)
        else:
            before_rc = b_res["exit_code"]
            before_out = gf_v4._extract_failure_receipt(b_res["stdout"], b_res["stderr"], ws_dir, "web", "", 750)

        (ws_dir / rec.target_file).write_text(orig_txt, encoding="utf-8")
        a_sync = _run_cmd(["pnpm", "exec", "svelte-kit", "sync"], ws_dir / "web")
        a_chk = _run_cmd(["vp", "check"], ws_dir / "web")
        a_tsc = _run_cmd(["pnpm", "exec", "tsc", "--noEmit"], ws_dir / "web")
        a_bld = _run_cmd(["vp", "build"], ws_dir / "web")
        sv_a = _compile_svelte_zero_warn(ws_dir / "web", orig_txt if rec.target_file.endswith(".svelte") else good_files["web/src/routes/+page.svelte"])
        after_rc = 0 if (
            a_sync["exit_code"] == 0
            and a_chk["exit_code"] == 0
            and a_tsc["exit_code"] == 0
            and a_bld["exit_code"] == 0
            and bool(sv_a.get("ok"))
        ) else 1
        after_out = gf_v4._take_tail_lines(gf_v4._sanitize_receipt_text(a_bld["stdout"] + "\n" + a_bld["stderr"], ws_dir), 350)

    shutil.rmtree(ws_dir, ignore_errors=True)
    passed = (before_rc != 0) and (after_rc == 0)
    return {
        "rec_id": rec.rec_id,
        "split": rec.split,
        "stack": rec.stack,
        "base_spec_id": rec.base_spec_id,
        "target_file": rec.target_file,
        "files_sha256": hashlib.sha256((broken_txt + "\0" + orig_txt).encode("utf-8")).hexdigest(),
        "cache_schema": V6_CACHE_SCHEMA,
        "passed": passed,
        "before_exit_code": before_rc,
        "before_output": before_out,
        "after_exit_code": after_rc,
        "after_output": after_out,
        "broken_full_file": broken_txt,
        "fixed_full_file": orig_txt,
        "search_broken": rec.broken_replace_to_seed,
        "replace_fixed": rec.broken_search,
        "summary": rec.summary,
        "check_cmd": rec.check_cmd,
    }


def compile_all_greenfield_workspaces_v6(*, max_workers: int = 4) -> dict[str, Any]:
    V6_TOOLCHAIN_DIR.mkdir(parents=True, exist_ok=True)
    cache: dict[str, Any] = {"clean": {}, "recovery": {}}
    if V6_CACHE_PATH.is_file():
        try:
            loaded = json.loads(V6_CACHE_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cache["clean"] = dict(loaded.get("clean") or {})
                cache["recovery"] = dict(loaded.get("recovery") or {})
        except Exception:
            pass

    all_specs = list(TRAIN_V6_SPECS) + list(VALID_V6_SPECS)
    spec_by_id = {s.spec_id: s for s in all_specs}

    # Warm first workspace sequentially to seed Cargo.lock + target cache
    first = all_specs[0]
    first_files = _workspace_files(first)
    first_sha = _files_sha256(first_files)
    cached_first = cache["clean"].get(first.spec_id)
    if not (cached_first and cached_first.get("files_sha256") == first_sha and cached_first.get("passed") and cached_first.get("cache_schema") == V6_CACHE_SCHEMA):
        cache["clean"][first.spec_id] = _compile_single_v6_workspace(first, first_files)
        V6_CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    # Compile remaining clean workspaces
    clean_todo: list[tuple[V6WorkspaceSpec, dict[str, str]]] = []
    for sp in all_specs[1:]:
        fl = _workspace_files(sp)
        sha = _files_sha256(fl)
        c = cache["clean"].get(sp.spec_id)
        if not (c and c.get("files_sha256") == sha and c.get("passed") and c.get("cache_schema") == V6_CACHE_SCHEMA):
            clean_todo.append((sp, fl))

    if clean_todo:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(_compile_single_v6_workspace, sp, fl): sp.spec_id for sp, fl in clean_todo}
            for fut in as_completed(futs):
                sid = futs[fut]
                cache["clean"][sid] = fut.result()
        V6_CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    # Compile recovery scenarios
    all_recs = list(TRAIN_V6_RECOVERY_SPECS) + list(VALID_V6_RECOVERY_SPECS)
    rec_todo: list[V6RecoverySpec] = []
    for rec in all_recs:
        base_sp = spec_by_id[rec.base_spec_id]
        orig = _workspace_files(base_sp)[rec.target_file]
        broken = orig.replace(rec.broken_search, rec.broken_replace_to_seed, 1)
        sha = hashlib.sha256((broken + "\0" + orig).encode("utf-8")).hexdigest()
        c = cache["recovery"].get(rec.rec_id)
        if not (c and c.get("files_sha256") == sha and c.get("passed") and c.get("cache_schema") == V6_CACHE_SCHEMA):
            rec_todo.append(rec)

    if rec_todo:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(_compile_recovery_v6, rec, spec_by_id[rec.base_spec_id]): rec.rec_id for rec in rec_todo}
            for fut in as_completed(futs):
                rid = futs[fut]
                cache["recovery"][rid] = fut.result()
        V6_CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")

    clean_receipts = {sp.spec_id: cache["clean"][sp.spec_id] for sp in all_specs}
    rec_receipts = {r.rec_id: cache["recovery"][r.rec_id] for r in all_recs}
    clean_passed = sum(1 for v in clean_receipts.values() if v.get("passed"))
    rec_passed = sum(1 for v in rec_receipts.values() if v.get("passed"))

    return {
        "all_verified_pass": clean_passed == len(clean_receipts) and rec_passed == len(rec_receipts),
        "clean_count": len(clean_receipts),
        "clean_passed_count": clean_passed,
        "recovery_count": len(rec_receipts),
        "recovery_passed_count": rec_passed,
        "clean_receipts": clean_receipts,
        "recovery_receipts": rec_receipts,
    }


def generate_pillar2_greenfield_v6(
    split: str,
    compiled: dict[str, Any],
    *,
    copies_per_clean: int = 2,
    copies_per_recovery: int = 6,
) -> list[dict[str, Any]]:
    """Build real-compiler-executed clean greenfield & surgical recovery SFT trajectories."""
    specs = TRAIN_V6_SPECS if split == "train" else VALID_V6_SPECS
    recs = TRAIN_V6_RECOVERY_SPECS if split == "train" else VALID_V6_RECOVERY_SPECS
    spec_by_id = {s.spec_id: s for s in specs}
    rows: list[dict[str, Any]] = []

    clean_prompt_styles = (
        lambda sp: (
            f"Build a Dec 10, 2026 full-stack `{sp.app_name}` application directly in this empty workspace root using `./api/` and `./web/`:\n"
            f"1. `api/`: Rust Edition 2024 + Axum 0.8.9 + Tokio 1.54.1 + Serde + `tower` (`features = [\"util\"]` in `[dev-dependencies]`). "
            f"Implement `GET /api/health`, `GET {sp.route}`, `POST {sp.route}` (accepting `{{{sp.str_field}, {sp.num_field}}}` validating trimmed `{sp.str_field}` and `{sp.num_field}` in `{sp.min_num}..={sp.max_num}`, returning 201 JSON record or {sp.invalid_status} JSON error), and `POST {sp.route}/clear`, plus 2 `#[tokio::test]` `oneshot` tests. Run `cargo clippy --all-targets -- -D warnings` and `cargo test`.\n"
            f"2. `web/`: Svelte 5.60.2 + SvelteKit 3.5.2 + Vite+ 1.10.0 (`vp`) + TypeScript 7.1.1-rc + Vanilla CSS (pnpm + vp ONLY). Include valid `src/app.html` (`%sveltekit.head%`/`%sveltekit.body%`), `src/lib/validation.ts` imported via `#lib/validation`, and `src/routes/+page.svelte` using `$state`, `$derived`, `$derived.by`. Run `pnpm install`, `pnpm exec svelte-kit sync`, `vp check`, `pnpm exec tsc --noEmit`, and `vp build`."
        ),
        lambda sp: (
            f"Create the `{sp.app_name}` service in `./api/` (Rust Edition 2024, Axum 0.8.9, Tokio 1.54.1) and `./web/` (SvelteKit 3.5.2, Svelte 5.60.2, Vite+ 1.10.0, TS 7.1.1-rc). "
            f"Expose `GET /api/health` and `GET`/`POST {sp.route}` using `axum::routing::{{get, post}}`, `State(state)`, separate create request vs stored record, and `#[tokio::test]` tests with `axum::body::Body` and `tower::ServiceExt`. "
            f"Verify all Rust and Vite+/TS7 compiler gates exit 0 before summarizing."
        ),
    )

    for sp in specs:
        rec = compiled["clean_receipts"][sp.spec_id]
        files = _workspace_files(sp)
        for c_idx in range(copies_per_clean):
            user_prompt = clean_prompt_styles[c_idx % len(clean_prompt_styles)](sp)
            msgs: list[dict[str, Any]] = [
                {"role": "system", "content": forge_acp_system_prompt(f"/workspace/{sp.pkg_slug}")},
                {"role": "user", "content": user_prompt},
                {
                    "role": "assistant",
                    "reasoning_content": (
                        f"I will scaffold `./api/` first using Rust Edition 2024, Axum 0.8.9 (`axum::routing::{{get, post}}`, "
                        f"chained `.route(\"{sp.route}\", get(...).post(...))`, `State(state)`, separate `Create{sp.entity}Request` "
                        f"vs `{sp.entity}Record`, `.trim()`, `axum::body::Body`, and `use tower::ServiceExt;` in tests), "
                        "then verify `cargo clippy --all-targets -- -D warnings` and `cargo test`."
                    ),
                    "content": "",
                    "tool_calls": [
                        _tc(f"c_{sp.spec_id}_{c_idx}_1", "write_file", {"path": "api/Cargo.toml", "content": files["api/Cargo.toml"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_2", "write_file", {"path": "api/src/lib.rs", "content": files["api/src/lib.rs"]}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_1", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_2", "content": "OK"},
                {
                    "role": "assistant",
                    "reasoning_content": "Now run `cargo clippy --all-targets -- -D warnings` and `cargo test` in `api/` to verify Rust compilation and tests before moving to `web/`.",
                    "content": "",
                    "tool_calls": [
                        _tc(f"c_{sp.spec_id}_{c_idx}_3", "run_command", {"command": "cd api && cargo clippy --all-targets -- -D warnings && cargo test"}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_3", "content": f"exit_code: 0\n{rec['cargo_test']['tail']}"},
                {
                    "role": "assistant",
                    "reasoning_content": (
                        "Rust clippy and tests exited 0. Now I will scaffold `./web/` with Vite+ 1.10.0 (`import { defineConfig } from \"vite-plus\"`, "
                        "`import { sveltekit } from \"@sveltejs/kit/vite\"`, default `import adapter from \"@sveltejs/adapter-node\"`), "
                        "valid `web/src/app.html` containing `%sveltekit.head%` and `%sveltekit.body%`, `#lib/validation`, and Svelte 5.60.2 runes (`$state`, `$derived`, `$derived.by`)."
                    ),
                    "content": "",
                    "tool_calls": [
                        _tc(f"c_{sp.spec_id}_{c_idx}_4", "write_file", {"path": "web/.gitignore", "content": files["web/.gitignore"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_5", "write_file", {"path": "web/package.json", "content": files["web/package.json"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_6", "write_file", {"path": "web/tsconfig.json", "content": files["web/tsconfig.json"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_7", "write_file", {"path": "web/vite.config.ts", "content": files["web/vite.config.ts"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_8", "write_file", {"path": "web/src/app.html", "content": files["web/src/app.html"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_9", "write_file", {"path": "web/src/lib/validation.ts", "content": files["web/src/lib/validation.ts"]}),
                        _tc(f"c_{sp.spec_id}_{c_idx}_10", "write_file", {"path": "web/src/routes/+page.svelte", "content": files["web/src/routes/+page.svelte"]}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_4", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_5", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_6", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_7", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_8", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_9", "content": "OK"},
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_10", "content": "OK"},
                {
                    "role": "assistant",
                    "reasoning_content": "Run the full Vite+ 1.10.0 and TypeScript 7.1.1-rc verification chain (`pnpm install`, `svelte-kit sync`, `vp check`, `tsc --noEmit`, `vp build`) in `web/`.",
                    "content": "",
                    "tool_calls": [
                        _tc(f"c_{sp.spec_id}_{c_idx}_11", "run_command", {"command": "cd web && pnpm install && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"}),
                    ],
                },
                {"role": "tool", "tool_call_id": f"c_{sp.spec_id}_{c_idx}_11", "content": f"exit_code: 0\n{rec['vp_build']['tail']}"},
                {
                    "role": "assistant",
                    "reasoning_content": "Both `api/` Rust gates and all `web/` Vite+/TS7/SvelteKit gates exited 0 cleanly. I can now report the verified results concisely.",
                    "content": (
                        f"Built and verified `{sp.app_name}` in `./api/` and `./web/`.\n"
                        f"- `api/`: `cargo clippy --all-targets -- -D warnings` and `cargo test` (2 passed, 0 failed) exited 0.\n"
                        f"- `web/`: `pnpm install`, `pnpm exec svelte-kit sync`, `vp check`, `pnpm exec tsc --noEmit`, and `vp build` all exited 0."
                    ),
                },
            ]
            rows.append({
                "id": f"clean_v6_gf_{sp.spec_id}_c{c_idx}",
                "domain": "core_stack",
                "workstream": "clean_v6_pillar2_greenfield",
                "mode": "think",
                "task_family_id": f"v6_gf_{sp.spec_id}",
                "tools": FORGE_ACP_TOOLS,
                "messages": msgs,
            })

    # Real stderr-driven surgical recovery trajectories (`run_command rc!=0 -> read_file -> edit_file -> re-run rc==0`)
    rec_prompts = (
        (
            lambda r, sp: f"Validation incident for `{sp.app_name}` (`{sp.pkg_slug}`): `{r.check_cmd}` exits non-zero in `{'api/' if r.stack == 'rust' else 'web/'}`. Capture the real error, inspect `{r.target_file}`, patch only the broken line, and confirm green exit.",
            lambda r, sp: f"Triage the `{sp.app_name}` verification failure (`{r.target_file}`). Reproduce stderr, apply one minimal `edit_file` correction, and verify `{r.check_cmd}` returns zero.",
        )
        if split == "valid"
        else (
            lambda r, sp: f"The `{sp.app_name}` workspace is failing `{r.check_cmd}` in `{'api/' if r.stack == 'rust' else 'web/'}`. Reproduce the failure, read `{r.target_file}`, apply the minimal surgical `edit_file` fix, and re-run until `exit_code: 0`.",
            lambda r, sp: f"Fix the build/test failure in `{r.target_file}` for `{sp.app_name}` by running the compiler check, inspecting stderr, making a targeted `edit_file`, and verifying `exit_code: 0`.",
            lambda r, sp: f"Diagnose why `{r.check_cmd}` fails in `{'api/' if r.stack == 'rust' else 'web/'}` for `{sp.app_name}`, patch `{r.target_file}` cleanly with `edit_file` (do not rewrite unrelated files or run pkill), and confirm exit 0.",
        )
    )

    for rec in recs:
        sp = spec_by_id[rec.base_spec_id]
        rdoc = compiled["recovery_receipts"][rec.rec_id]
        subdir = "api" if rec.stack == "rust" else "web"
        cmd_full = f"cd {subdir} && {rec.check_cmd}"
        # For empty broken_replace_to_seed (e.g. missing `use tower::ServiceExt;`), anchor edit on neighboring line
        if rdoc["search_broken"]:
            edit_search = rdoc["search_broken"]
            edit_replace = rdoc["replace_fixed"]
        else:
            edit_search = "    use super::*;\n    use axum::{body::Body, http::Request};"
            edit_replace = "    use super::*;\n    use axum::{body::Body, http::Request};\n    use tower::ServiceExt;"

        for c_idx in range(copies_per_recovery):
            u_prompt = rec_prompts[c_idx % len(rec_prompts)](rec, sp)
            if split == "valid":
                r1 = f"Execute `{cmd_full}` inside `{sp.pkg_slug}` to observe the verbatim failing diagnostic before making any edits."
                r2 = f"Observed `exit_code: {rdoc['before_exit_code']}` in `{sp.pkg_slug}`. Inspecting `{rec.target_file}` directly to locate the faulty declaration."
                r3 = f"Confirmed defect inside `{rec.target_file}` for `{sp.app_name}`: {rec.summary} Applying one targeted patch now."
                r4 = f"Re-executing `{cmd_full}` for `{sp.app_name}` to verify zero warnings and zero errors."
                r5 = f"All `{sp.app_name}` checks returned `exit_code: 0` after the targeted `{rec.target_file}` patch."
                final_txt = f"Patched `{rec.target_file}` in `{sp.app_name}` ({sp.pkg_slug}): {rec.summary} Verification command `{cmd_full}` exited cleanly with code 0."
            else:
                r1 = f"First reproduce the exact compiler/test diagnostic by running `{cmd_full}`."
                r2 = f"Command returned `exit_code: {rdoc['before_exit_code']}`. I will read `{rec.target_file}` to verify the exact lines before applying a minimal surgical `edit_file`."
                r3 = f"Root cause confirmed in `{rec.target_file}`: {rec.summary} Applying a minimal `edit_file` now and will re-run the verification command immediately after."
                r4 = f"Re-running `{cmd_full}` to confirm the surgical fix compiles and passes cleanly with `exit_code: 0`."
                r5 = "The re-run exited 0 cleanly with zero warnings or errors. Summarizing the surgical fix concisely."
                final_txt = f"Resolved the failure in `{rec.target_file}`: {rec.summary} Re-ran `{cmd_full}` and confirmed `exit_code: 0`."
            msgs = [
                {"role": "system", "content": forge_acp_system_prompt(f"/workspace/{sp.pkg_slug}")},
                {"role": "user", "content": u_prompt},
                {
                    "role": "assistant",
                    "reasoning_content": r1,
                    "content": "",
                    "tool_calls": [
                        _tc(f"r_{rec.rec_id}_{c_idx}_1", "run_command", {"command": cmd_full}),
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": f"r_{rec.rec_id}_{c_idx}_1",
                    "content": f"exit_code: {rdoc['before_exit_code']}\n{rdoc['before_output']}",
                },
                {
                    "role": "assistant",
                    "reasoning_content": r2,
                    "content": "",
                    "tool_calls": [
                        _tc(f"r_{rec.rec_id}_{c_idx}_2", "read_file", {"path": rec.target_file}),
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": f"r_{rec.rec_id}_{c_idx}_2",
                    "content": _numbered(rdoc["broken_full_file"]),
                },
                {
                    "role": "assistant",
                    "reasoning_content": r3,
                    "content": "",
                    "tool_calls": [
                        _tc(
                            f"r_{rec.rec_id}_{c_idx}_3",
                            "edit_file",
                            {"path": rec.target_file, "search": edit_search, "replace": edit_replace},
                        ),
                    ],
                },
                {"role": "tool", "tool_call_id": f"r_{rec.rec_id}_{c_idx}_3", "content": "OK"},
                {
                    "role": "assistant",
                    "reasoning_content": r4,
                    "content": "",
                    "tool_calls": [
                        _tc(f"r_{rec.rec_id}_{c_idx}_4", "run_command", {"command": cmd_full}),
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": f"r_{rec.rec_id}_{c_idx}_4",
                    "content": f"exit_code: 0\n{rdoc['after_output']}",
                },
                {
                    "role": "assistant",
                    "reasoning_content": r5,
                    "content": final_txt,
                },
            ]
            rows.append({
                "id": f"clean_v6_rec_{rec.rec_id}_c{c_idx}",
                "domain": "core_stack",
                "workstream": "clean_v6_pillar2_greenfield_recovery",
                "mode": "think",
                "task_family_id": f"v6_rec_{rec.rec_id}",
                "tools": FORGE_ACP_TOOLS,
                "messages": msgs,
            })

    return rows


if __name__ == "__main__":
    # Quick single-workspace smoke check when run directly
    sp = TRAIN_V6_SPECS[0]
    res = _compile_single_v6_workspace(sp, _workspace_files(sp))
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["passed"] else 1)
