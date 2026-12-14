#!/usr/bin/env python3
"""Pillar 5A Real-Compiler-Verified Greenfield & Error-Recovery Generators (Sakae Clean v4).

Fixes Bug 2 completely:
  - Replaces the single 360x fabricated stateless GET greenfield template with 40 genuinely
    distinct clean train workspaces (2 copies each = 80 rows) + 10 distinct real error-recovery
    train workspaces (5 copies each = 50 rows) = 130 train rows (<= 16% assistant char share),
    plus 10 completely template-disjoint valid-only clean workspaces (20 rows) + 5 valid-only
    error-recovery workspaces (10 rows) = 30 valid rows.
  - EVERY SINGLE workspace is compiled OFFLINE for real using:
      * `cargo clippy --all-targets -- -D warnings` (Rust 1.100.1 Edition 2024)
      * `cargo test` (isolated `#[tokio::test]` with `tower::ServiceExt::oneshot`)
      * `pnpm install --prefer-offline`
      * `pnpm exec svelte-kit sync`
      * `vp check` (Vite+ 1.10.0)
      * `pnpm exec tsc --noEmit` (TypeScript 7.1.1-rc)
      * `vp build`
      * `svelte/compiler` (`runes: true`)
    with verbatim captured stdout/stderr (ZERO fabricated receipts!).
  - Every workspace writes `web/src/app.html` (`%sveltekit.head%` + `%sveltekit.body%`),
    stateful Rust 2024 Axum 0.8.9 (`Arc<RwLock<Vec<T>>>`, `GET` + `POST` with HTTP 400/201,
    `tower = { version = "0.5.3", features = ["util"] }` in `[dev-dependencies]`, `>= 2`
    isolated `#[tokio::test]` using `oneshot`), and valid `web/package.json` (`pnpm@12.28.0`,
    `typescript@7.1.1-rc`, `vite-plus@1.10.0`, zero `svelte-check`, zero `npm`).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402

CleanDomain = gen_v1.CleanDomain
FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
_tc = gen_v1._tc
_numbered = gen_v1._numbered
_clean_vp_output = gen_v1._clean_vp_output
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt

V4_TOOLCHAIN_DIR = Path("/tmp/sakae_clean_v4_toolchain")
V4_RUST_TARGET_DIR = Path("/tmp/sakae_clean_v1_toolchain/rust_2024/target")
V4_WORKSPACES_DIR = V4_TOOLCHAIN_DIR / "workspaces"
V4_CACHE_PATH = V4_TOOLCHAIN_DIR / "greenfield_compile_cache.json"
V4_CACHE_SCHEMA = "v4_clean_receipts_v2"
V4_REC_CACHE_SCHEMA = "v4_rec_receipts_v3"
V4_SEED_CARGO_LOCK = V4_TOOLCHAIN_DIR / "seed_Cargo.lock"


def _sanitize_receipt_text(text: str, ws_dir: Path, crate_name: str = "") -> str:
    """Replace host-local temp/cargo build paths with clean workspace paths and drop cargo lock wait noise."""
    out = _clean_vp_output(text)
    for raw in (str(ws_dir.resolve()), str(ws_dir)):
        out = out.replace(raw, "/work")
    out = re.sub(r"(?:/private)?/tmp/sakae_clean_v[0-9]+_toolchain/workspaces/[A-Za-z0-9_-]+", "/work", out)
    out = re.sub(r"(?:/private)?/tmp/sakae_clean_v[0-9]+_toolchain/[^\s)]+", "/work", out)
    out = re.sub(
        r"/Users/[^/\s]+/\.cargo/[^\s)]+",
        f"target/debug/deps/{crate_name or 'app'}",
        out,
    )
    out = re.sub(r"/Users/[^/\s]+/[^\s)]+", "/work", out)
    clean_lines = [
        ln for ln in out.splitlines()
        if not ln.strip().startswith("Blocking waiting for file lock on")
    ]
    return "\n".join(clean_lines).strip()


def _take_tail_lines(text: str, max_chars: int) -> str:
    """Take trailing complete lines up to max_chars (never slice mid-word)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    kept: list[str] = []
    total = 0
    for ln in reversed(lines):
        add = len(ln) + (1 if kept else 0)
        if kept and total + add > max_chars:
            break
        kept.append(ln)
        total += add
    return "\n".join(reversed(kept)).strip()


def _take_head_lines(text: str, max_chars: int) -> str:
    """Take leading complete lines up to max_chars (never slice mid-word)."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    kept: list[str] = []
    total = 0
    for ln in lines:
        add = len(ln) + (1 if kept else 0)
        if kept and total + add > max_chars:
            break
        kept.append(ln)
        total += add
    return "\n".join(kept).strip()


def _extract_clean_cargo_test_receipt(stdout: str, stderr: str, ws_dir: Path, crate_name: str, max_chars: int = 550) -> str:
    """Preserve real passing unit test summary (`2 passed; 0 failed`) instead of doc-test `0 passed` trailer."""
    s_out = _sanitize_receipt_text(stdout, ws_dir, crate_name)
    s_err = _sanitize_receipt_text(stderr, ws_dir, crate_name)
    err_lines = [ln for ln in s_err.splitlines() if "Finished" in ln or "Running unittests" in ln]
    unit_lines: list[str] = []
    for ln in s_out.splitlines():
        if ln.strip().startswith("Doc-tests"):
            break
        unit_lines.append(ln)
        if "test result: ok." in ln and "0 passed;" not in ln:
            break
    combined = "\n".join(err_lines[:2] + [ln for ln in unit_lines if ln.strip()]).strip()
    if not combined:
        combined = _take_tail_lines((s_err + "\n" + s_out).strip(), max_chars)
    return _take_head_lines(combined, max_chars)


def _extract_failure_receipt(stdout: str, stderr: str, ws_dir: Path, stack: str, crate_name: str = "", max_chars: int = 700) -> str:
    """Preserve the real compiler/test failure diagnostic (never chop off the error with a Node stack tail)."""
    s_out = _sanitize_receipt_text(stdout, ws_dir, crate_name)
    s_err = _sanitize_receipt_text(stderr, ws_dir, crate_name)
    if stack == "rust":
        if "panicked at" in s_out or "test result: FAILED" in s_out:
            # cargo test failure: keep panic/assertion + failure summary from stdout (skip stderr `error: test failed` trailer)
            lines = [ln for ln in s_out.splitlines() if ln.strip()]
            start = next(
                (i for i, ln in enumerate(lines) if ln.startswith("---- ") or "panicked at" in ln or "FAILED" in ln),
                0,
            )
            return _take_head_lines("\n".join(lines[start:]), max_chars)
        if "error:" in s_err or "error[E" in s_err:
            lines = s_err.splitlines()
            start = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("error")), 0)
            return _take_head_lines("\n".join(lines[start:]), max_chars)
        return _take_head_lines((s_err + "\n" + s_out).strip(), max_chars)
    # web: Vite/Svelte/TS diagnostic is at the TOP of stderr/stdout; drop trailing Node `    at ...` stack frames
    raw = (s_err + "\n" + s_out).strip() if s_err else s_out
    non_stack = [ln for ln in raw.splitlines() if ln.strip() and not re.match(r"^\s*at\s+", ln)]
    if non_stack:
        return _take_head_lines("\n".join(non_stack), max_chars)
    return _take_head_lines(raw, max_chars)


@dataclass(frozen=True)
class WorkspaceSpec:
    spec_id: str
    split: str
    app_name: str
    pkg_slug: str
    crate_name: str
    route: str
    struct_name: str
    str_field: str
    num_field: str
    extra_bool_field: str | None
    extra_endpoint: str  # "summary" | "by_index" | "delete_last" | "health" | "count" | "stats"
    min_num: int
    max_num: int
    ui_style: str  # "queue" | "table" | "cards" | "metrics" | "form_list" | "filter_board" | "split_pane" | "compact_log"
    accent_hue: int
    seed_label: str
    seed_val: int
    plan_title: str


# 40 genuinely distinct train workspace archetypes (diverse fields, endpoints, bounds, UI layouts, hues)
TRAIN_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = (
    WorkspaceSpec("gf_tr_01", "train", "Beacon Relay Queue", "beacon-relay", "beacon_relay_api", "/api/beacons", "BeaconFrame", "callsign", "power_mw", "active", "summary", 1, 500, "queue", 210, "BEACON-01", 120, "Beacon Relay Stack"),
    WorkspaceSpec("gf_tr_02", "train", "Valve Pressure Log", "valve-pressure", "valve_pressure_api", "/api/valves", "ValveReading", "manifold", "bar_kpa", None, "count", 5, 900, "table", 190, "MANIFOLD-A", 240, "Valve Pressure Monitor"),
    WorkspaceSpec("gf_tr_03", "train", "Silo Grain Intake", "silo-intake", "silo_intake_api", "/api/silos", "GrainLoad", "lot_code", "tonnes", "dried", "by_index", 1, 200, "cards", 85, "LOT-404", 32, "Silo Intake Service"),
    WorkspaceSpec("gf_tr_04", "train", "Crane Lift Permits", "crane-permits", "crane_permits_api", "/api/lifts", "LiftPermit", "bay_id", "mass_kg", "cleared", "health", 10, 5000, "metrics", 35, "BAY-SOUTH", 850, "Crane Lift Permits App"),
    WorkspaceSpec("gf_tr_05", "train", "Substation Load", "substation-load", "substation_load_api", "/api/feeders", "FeederTick", "bus_name", "amps", None, "stats", 1, 1200, "form_list", 240, "BUS-14", 310, "Substation Feeder App"),
    WorkspaceSpec("gf_tr_06", "train", "Kiln Batch Ledger", "kiln-ledger", "kiln_ledger_api", "/api/firings", "KilnCycle", "glaze_tag", "temp_c", "vented", "summary", 100, 1400, "filter_board", 25, "CELADON-9", 1220, "Kiln Batch Ledger"),
    WorkspaceSpec("gf_tr_07", "train", "Dock Berths Desk", "dock-berths", "dock_berths_api", "/api/berths", "BerthBooking", "vessel", "draft_dm", "tug_req", "delete_last", 10, 250, "split_pane", 205, "MV-ORCA", 84, "Dock Berth Scheduler"),
    WorkspaceSpec("gf_tr_08", "train", "Cryo Tank Gauges", "cryo-gauges", "cryo_gauges_api", "/api/tanks", "TankSample", "vessel_id", "liters", None, "count", 1, 8000, "compact_log", 195, "LN2-TANK3", 1450, "Cryo Tank Gauges"),
    WorkspaceSpec("gf_tr_09", "train", "Print Press Runs", "press-runs", "press_runs_api", "/api/presses", "PressRun", "folio", "sheets", "duplex", "by_index", 50, 20000, "queue", 310, "FOLIO-18", 2400, "Print Press Queue"),
    WorkspaceSpec("gf_tr_10", "train", "Audio Stem Vault", "stem-vault", "stem_vault_api", "/api/stems", "StemTrack", "session", "bpm", "mastered", "health", 40, 240, "table", 275, "REEL-07", 118, "Audio Stem Vault"),
    WorkspaceSpec("gf_tr_11", "train", "Solar String Hub", "solar-strings", "solar_strings_api", "/api/strings", "StringSample", "array_id", "watts", None, "stats", 1, 9000, "cards", 65, "ARRAY-E2", 4200, "Solar String Telemetry"),
    WorkspaceSpec("gf_tr_12", "train", "Coldroom Crates", "cold-crates", "cold_crates_api", "/api/crates", "CrateEntry", "sku_code", "boxes", "sealed", "summary", 1, 600, "metrics", 175, "SKU-PEAR", 48, "Coldroom Crate Tracker"),
    WorkspaceSpec("gf_tr_13", "train", "Lidar Tile Index", "lidar-tiles", "lidar_tiles_api", "/api/tiles", "TileChunk", "quad_key", "points_k", None, "delete_last", 1, 4000, "form_list", 150, "QUAD-NW4", 640, "Lidar Tile Index"),
    WorkspaceSpec("gf_tr_14", "train", "Clinic Shift Desk", "clinic-shifts", "clinic_shifts_api", "/api/rosters", "ShiftSlot", "ward", "hours", "on_call", "count", 2, 16, "filter_board", 160, "WARD-BLUE", 8, "Clinic Shift Planner"),
    WorkspaceSpec("gf_tr_15", "train", "Seed Vault Lots", "seed-lots", "seed_lots_api", "/api/packets", "SeedLot", "cultivar", "grams", "tested", "by_index", 5, 5000, "split_pane", 125, "OAT-44", 350, "Seed Vault Catalog"),
    WorkspaceSpec("gf_tr_16", "train", "Turbine Rotor Log", "rotor-log", "rotor_log_api", "/api/rotors", "RotorStat", "nacelle", "rpm", None, "health", 1, 180, "compact_log", 220, "TURB-19", 16, "Turbine Rotor Monitor"),
    WorkspaceSpec("gf_tr_17", "train", "Rail Signal Desk", "rail-signals", "rail_signals_api", "/api/blocks", "BlockState", "corridor", "trains", "locked", "stats", 1, 40, "queue", 15, "LINE-RED", 4, "Rail Signal Console"),
    WorkspaceSpec("gf_tr_18", "train", "Field Notes Sync", "field-notes", "field_notes_api", "/api/entries", "SurveyNote", "transect", "samples", None, "summary", 1, 300, "table", 95, "SITE-B7", 19, "Field Survey Sync"),
    WorkspaceSpec("gf_tr_19", "train", "Camera Rig Calib", "camera-calib", "camera_calib_api", "/api/lenses", "LensCalib", "mount_id", "focal_mm", "calibrated", "delete_last", 12, 600, "cards", 285, "PRIME-50", 50, "Camera Rig Calibration"),
    WorkspaceSpec("gf_tr_20", "train", "Meteo Gust Desk", "meteo-gusts", "meteo_gusts_api", "/api/gusts", "GustSample", "station", "knots", None, "count", 1, 150, "metrics", 200, "CAPE-WEST", 24, "Meteo Gust Recorder"),
    WorkspaceSpec("gf_tr_21", "train", "Rare Folio Loans", "folio-loans", "folio_loans_api", "/api/folios", "FolioLoan", "call_num", "days", "insured", "by_index", 1, 90, "form_list", 45, "MS-1492", 14, "Rare Folio Loans"),
    WorkspaceSpec("gf_tr_22", "train", "Mist Cycle Rules", "mist-cycles", "mist_cycles_api", "/api/cycles", "MistRule", "bench_id", "secs", "enabled", "health", 5, 300, "filter_board", 140, "BENCH-03", 45, "Greenhouse Mist Rules"),
    WorkspaceSpec("gf_tr_23", "train", "Core Drill Slices", "core-slices", "core_slices_api", "/api/slices", "CoreSlice", "borehole", "depth_m", None, "stats", 1, 3000, "split_pane", 30, "HOLE-K8", 412, "Core Drill Registry"),
    WorkspaceSpec("gf_tr_24", "train", "Courier Stop List", "courier-stops", "courier_stops_api", "/api/stops", "DropStop", "route_id", "parcels", "signed", "summary", 1, 250, "compact_log", 260, "VAN-11", 28, "Courier Stop Board"),
    WorkspaceSpec("gf_tr_25", "train", "Score Part Ledger", "score-parts", "score_parts_api", "/api/parts", "PartCopy", "chair", "pages", None, "delete_last", 1, 120, "queue", 330, "CELLO-1", 18, "Orchestra Parts App"),
    WorkspaceSpec("gf_tr_26", "train", "Air Node Sensors", "air-sensors", "air_sensors_api", "/api/sensors", "AirReading", "district", "pm25", "indoor", "count", 1, 500, "table", 185, "ZONE-C4", 12, "Air Quality Nodes"),
    WorkspaceSpec("gf_tr_27", "train", "Build Runner Pool", "runner-pool", "runner_pool_api", "/api/runners", "RunnerJob", "arch_tag", "cores", "ephemeral", "by_index", 1, 128, "cards", 230, "ARM64-02", 16, "Build Runner Pool"),
    WorkspaceSpec("gf_tr_28", "train", "Buoy Drift Array", "buoy-array", "buoy_array_api", "/api/buoys", "BuoyPing", "hull_id", "wave_cm", None, "health", 1, 1500, "metrics", 215, "BUOY-77", 140, "Buoy Drift Telemetry"),
    WorkspaceSpec("gf_tr_29", "train", "Alert Rule Desk", "alert-rules", "alert_rules_api", "/api/rules", "AlertRule", "service", "threshold", "muted", "stats", 1, 100, "form_list", 10, "PAY-GW", 95, "Alert Policy Desk"),
    WorkspaceSpec("gf_tr_30", "train", "Key Lease Store", "key-leases", "key_leases_api", "/api/leases", "KeyLease", "principal", "ttl_mins", "rotatable", "summary", 5, 1440, "filter_board", 295, "SVC-AUTH", 60, "Key Lease Manager"),
    WorkspaceSpec("gf_tr_31", "train", "Archive Tape Sync", "tape-sync", "tape_sync_api", "/api/tapes", "TapeBatch", "vault_id", "gib", None, "delete_last", 1, 10000, "split_pane", 250, "TAPE-09", 512, "Archive Tape Sync"),
    WorkspaceSpec("gf_tr_32", "train", "Slide Scan Bench", "slide-scans", "slide_scans_api", "/api/scans", "SlideScan", "tray_ref", "dpi", "stained", "count", 100, 4800, "compact_log", 320, "TRAY-12", 1200, "Slide Scan Bench"),
    WorkspaceSpec("gf_tr_33", "train", "Probe Water Grid", "water-probes", "water_probes_api", "/api/probes", "WaterProbe", "estuary", "salinity", None, "by_index", 1, 50, "queue", 170, "BAY-NORTH", 31, "Water Quality Probes"),
    WorkspaceSpec("gf_tr_34", "train", "DMX Stage Cues", "dmx-cues", "dmx_cues_api", "/api/cues", "StageCue", "rig_zone", "fade_ms", "armed", "health", 50, 15000, "table", 270, "TRUSS-A", 800, "DMX Stage Cues"),
    WorkspaceSpec("gf_tr_35", "train", "CAD Mesh Reviews", "mesh-reviews", "mesh_reviews_api", "/api/meshes", "MeshRev", "part_sku", "tris_k", "watertight", "stats", 1, 2000, "cards", 225, "HOUSING-V3", 145, "CAD Mesh Reviews"),
    WorkspaceSpec("gf_tr_36", "train", "Span Collector UI", "span-collect", "span_collect_api", "/api/spans", "SpanBatch", "cluster", "latency_ms", None, "summary", 1, 30000, "metrics", 245, "EDGE-EU1", 42, "Trace Span Collector"),
    WorkspaceSpec("gf_tr_37", "train", "Edge Peer Mesh", "edge-peers", "edge_peers_api", "/api/peers", "PeerLink", "node_tag", "rtt_ms", "pinned", "delete_last", 1, 1000, "form_list", 165, "PEER-SFO", 18, "Edge Peer Mesh"),
    WorkspaceSpec("gf_tr_38", "train", "Assay Bench Runs", "assay-runs", "assay_runs_api", "/api/assays", "AssayRun", "reagent", "cycles", "verified", "count", 1, 200, "filter_board", 110, "BUF-9A", 35, "Assay Bench Tracker"),
    WorkspaceSpec("gf_tr_39", "train", "Kitchen Prep KDS", "kitchen-kds", "kitchen_kds_api", "/api/tickets", "PrepTicket", "station", "covers", "rush", "by_index", 1, 60, "split_pane", 40, "GRILL-2", 6, "Kitchen Prep KDS"),
    WorkspaceSpec("gf_tr_40", "train", "Lumber Lot Board", "lumber-lots", "lumber_lots_api", "/api/lots", "LumberLot", "species", "boards", "kiln_dry", "health", 1, 2500, "compact_log", 55, "CEDAR-04", 180, "Lumber Lot Tracker"),
)

# 10 COMPLETELY TEMPLATE-DISJOINT VALID-ONLY workspaces (distinct patterns, endpoints, UI structures!)
VALID_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = (
    WorkspaceSpec("gf_va_01", "valid", "Sat Pass Windows", "sat-windows", "sat_windows_api", "/api/windows", "PassWindow", "norad_id", "elev_deg", "downlink", "summary", 5, 90, "queue", 235, "SAT-25544", 48, "Satellite Pass Planner"),
    WorkspaceSpec("gf_va_02", "valid", "Hydro Dam Gates", "hydro-gates", "hydro_gates_api", "/api/gates", "DamGate", "spillway", "flow_cms", None, "stats", 1, 4000, "table", 198, "SPILL-02", 320, "Hydro Dam Spillway"),
    WorkspaceSpec("gf_va_03", "valid", "Wafer Fab Lots", "wafer-lots", "wafer_lots_api", "/api/wafers", "WaferLot", "cassette", "dies", "inspected", "by_index", 1, 500, "cards", 280, "FOUP-88", 25, "Wafer Cassette Desk"),
    WorkspaceSpec("gf_va_04", "valid", "Apiary Scales", "apiary-scales", "apiary_scales_api", "/api/hives", "HiveWeight", "yard_id", "grams", None, "count", 500, 90000, "metrics", 72, "MEADOW-3", 24500, "Apiary Hive Monitor"),
    WorkspaceSpec("gf_va_05", "valid", "Radar Sweep Grid", "radar-sweeps", "radar_sweeps_api", "/api/sweeps", "EchoSweep", "sector", "dbz", "clutter", "health", 1, 80, "form_list", 155, "SEC-N2", 34, "Radar Echo Sweeps"),
    WorkspaceSpec("gf_va_06", "valid", "Orchard Drip Map", "orchard-drip", "orchard_drip_api", "/api/zones", "DripZone", "block_ref", "liters_m", "active", "delete_last", 1, 400, "filter_board", 132, "ROW-14", 65, "Orchard Drip Control"),
    WorkspaceSpec("gf_va_07", "valid", "Ferry Crossings", "ferry-runs", "ferry_runs_api", "/api/crossings", "CrossingRun", "berth", "cars", None, "summary", 1, 180, "split_pane", 212, "PIER-04", 74, "Ferry Crossing Desk"),
    WorkspaceSpec("gf_va_08", "valid", "Paper Pulp Lab", "pulp-lab", "pulp_lab_api", "/api/pulps", "PulpTest", "digester", "kappa", "bleached", "stats", 1, 120, "compact_log", 88, "DIG-01", 28, "Paper Pulp QA Lab"),
    WorkspaceSpec("gf_va_09", "valid", "Fiber NOC Links", "fiber-noc", "fiber_noc_api", "/api/links", "FiberLink", "span_id", "db_loss", "redundant", "by_index", 1, 40, "queue", 265, "SPAN-44", 6, "Fiber NOC Monitor"),
    WorkspaceSpec("gf_va_10", "valid", "Roaster Batches", "roaster-ops", "roaster_ops_api", "/api/roasts", "RoastBatch", "origin", "drop_c", None, "count", 150, 240, "table", 38, "YIRG-02", 204, "Roaster Batch Desk"),
)


def _render_cargo_toml(spec: WorkspaceSpec) -> str:
    return (
        f"[package]\n"
        f'name = "{spec.crate_name}"\n'
        f'version = "0.1.0"\n'
        f'edition = "2024"\n\n'
        f"[dependencies]\n"
        f'axum = "0.8.9"\n'
        f'serde = {{ version = "1.0.230", features = ["derive"] }}\n'
        f'serde_json = "1.0.157"\n'
        f'tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }}\n\n'
        f"[dev-dependencies]\n"
        f'tower = {{ version = "0.5.3", features = ["util"] }}\n'
    )


def _render_rust_lib(spec: WorkspaceSpec) -> str:
    sf = spec.str_field
    nf = spec.num_field
    bf = spec.extra_bool_field
    sn = spec.struct_name
    rt = spec.route
    is_va = spec.split == "valid"

    bool_field_decl = f"    #[serde(default)]\n    pub {bf}: bool,\n" if bf else ""
    bool_json = f',"{bf}":true' if bf else ""
    state_name = "ServiceStore" if is_va else "AppState"
    vec_field = "entries" if is_va else "items"
    fn_list = "fetch_entries" if is_va else "list_records"
    fn_create = "record_entry" if is_va else "create_record"
    fn_router = "service_router" if is_va else "build_app"

    extra_fn = ""
    extra_route = ""
    if spec.extra_endpoint == "summary":
        extra_fn = (
            f"async fn summary(State(st): State<{state_name}>) -> Result<Json<serde_json::Value>, StatusCode> {{\n"
            f"    let guard = st.{vec_field}.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
            f"    let sum: u64 = guard.iter().map(|r| u64::from(r.{nf})).sum();\n"
            f"    Ok(Json(serde_json::json!({{ \"count\": guard.len(), \"sum_{nf}\": sum }})))\n"
            f"}}\n\n"
        )
        extra_route = f'.route("{rt}/summary", get(summary))'
    elif spec.extra_endpoint == "count":
        extra_fn = (
            f"async fn count_total(State(st): State<{state_name}>) -> Result<Json<usize>, StatusCode> {{\n"
            f"    let guard = st.{vec_field}.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
            f"    Ok(Json(guard.len()))\n"
            f"}}\n\n"
        )
        extra_route = f'.route("{rt}/count", get(count_total))'
    elif spec.extra_endpoint == "by_index":
        extra_fn = (
            f"async fn fetch_by_idx(\n"
            f"    State(st): State<{state_name}>,\n"
            f"    axum::extract::Path(idx): axum::extract::Path<usize>,\n"
            f") -> Result<Json<{sn}>, StatusCode> {{\n"
            f"    let guard = st.{vec_field}.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
            f"    guard.get(idx).cloned().map(Json).ok_or(StatusCode::NOT_FOUND)\n"
            f"}}\n\n"
        )
        extra_route = f'.route("{rt}/{{idx}}", get(fetch_by_idx))'
    elif spec.extra_endpoint == "delete_last":
        extra_fn = (
            f"async fn pop_latest(State(st): State<{state_name}>) -> Result<StatusCode, StatusCode> {{\n"
            f"    let mut guard = st.{vec_field}.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
            f"    guard.pop().map(|_| StatusCode::NO_CONTENT).ok_or(StatusCode::NOT_FOUND)\n"
            f"}}\n\n"
        )
        extra_route = f'.route("{rt}/latest", axum::routing::delete(pop_latest))'
    elif spec.extra_endpoint == "stats":
        extra_fn = (
            f"async fn peak_value(State(st): State<{state_name}>) -> Result<Json<u32>, StatusCode> {{\n"
            f"    let guard = st.{vec_field}.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
            f"    let peak = guard.iter().map(|r| r.{nf}).max().unwrap_or(0);\n"
            f"    Ok(Json(peak))\n"
            f"}}\n\n"
        )
        extra_route = f'.route("{rt}/peak", get(peak_value))'
    else:
        extra_fn = (
            f"async fn health_ok() -> (StatusCode, Json<serde_json::Value>) {{\n"
            f"    (StatusCode::OK, Json(serde_json::json!({{ \"service\": \"{spec.crate_name}\", \"status\": \"ok\" }})))\n"
            f"}}\n\n"
        )
        extra_route = '.route("/api/health", get(health_ok))'

    bad_val = max(0, spec.min_num - 1)
    good_val = spec.seed_val
    return (
        f"use axum::{{Json, Router, extract::State, http::StatusCode, routing::get}};\n"
        f"use serde::{{Deserialize, Serialize}};\n"
        f"use std::sync::{{Arc, RwLock}};\n\n"
        f"#[derive(Clone, Debug, Serialize, Deserialize)]\n"
        f"pub struct {sn} {{\n"
        f"    pub {sf}: String,\n"
        f"    pub {nf}: u32,\n"
        f"{bool_field_decl}"
        f"}}\n\n"
        f"#[derive(Clone, Default)]\n"
        f"pub struct {state_name} {{\n"
        f"    {vec_field}: Arc<RwLock<Vec<{sn}>>>,\n"
        f"}}\n\n"
        f"async fn {fn_list}(State(st): State<{state_name}>) -> Result<Json<Vec<{sn}>>, StatusCode> {{\n"
        f"    let guard = st.{vec_field}.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
        f"    Ok(Json(guard.clone()))\n"
        f"}}\n\n"
        f"async fn {fn_create}(\n"
        f"    State(st): State<{state_name}>,\n"
        f"    Json(payload): Json<{sn}>,\n"
        f") -> Result<(StatusCode, Json<usize>), StatusCode> {{\n"
        f"    if payload.{sf}.trim().is_empty() || payload.{nf} < {spec.min_num} || payload.{nf} > {spec.max_num} {{\n"
        f"        return Err(StatusCode::BAD_REQUEST);\n"
        f"    }}\n"
        f"    let mut guard = st.{vec_field}.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n"
        f"    guard.push(payload);\n"
        f"    Ok((StatusCode::CREATED, Json(guard.len())))\n"
        f"}}\n\n"
        f"{extra_fn}"
        f"pub fn {fn_router}(state: {state_name}) -> Router {{\n"
        f"    Router::new()\n"
        f'        .route("{rt}", get({fn_list}).post({fn_create}))\n'
        f"        {extra_route}\n"
        f"        .with_state(state)\n"
        f"}}\n\n"
        f"#[cfg(test)]\n"
        f"mod tests {{\n"
        f"    use super::*;\n"
        f"    use axum::body::Body;\n"
        f"    use axum::http::Request;\n"
        f"    use tower::ServiceExt;\n\n"
        f"    #[tokio::test]\n"
        f"    async fn rejects_out_of_bounds_{nf}() {{\n"
        f"        let app = {fn_router}({state_name}::default());\n"
        f"        let req = Request::builder()\n"
        f'            .method("POST")\n'
        f'            .uri("{rt}")\n'
        f'            .header("content-type", "application/json")\n'
        f'            .body(Body::from(r#"{{"{sf}":"{spec.seed_label}","{nf}":{bad_val}{bool_json}}}"#));\n'
        f"        assert!(req.is_ok());\n"
        f"        if let Ok(r) = req {{\n"
        f"            assert_eq!(app.oneshot(r).await.map(|x| x.status()), Ok(StatusCode::BAD_REQUEST));\n"
        f"        }}\n"
        f"    }}\n\n"
        f"    #[tokio::test]\n"
        f"    async fn stores_valid_{sf}_and_lists() {{\n"
        f"        let st = {state_name}::default();\n"
        f"        let app = {fn_router}(st.clone());\n"
        f"        let req = Request::builder()\n"
        f'            .method("POST")\n'
        f'            .uri("{rt}")\n'
        f'            .header("content-type", "application/json")\n'
        f'            .body(Body::from(r#"{{"{sf}":"{spec.seed_label}","{nf}":{good_val}{bool_json}}}"#));\n'
        f"        assert!(req.is_ok());\n"
        f"        if let Ok(r) = req {{\n"
        f"            assert_eq!(app.oneshot(r).await.map(|x| x.status()), Ok(StatusCode::CREATED));\n"
        f"        }}\n"
        f'        let get_req = Request::builder().uri("{rt}").body(Body::empty());\n'
        f"        assert!(get_req.is_ok());\n"
        f"        if let Ok(gr) = get_req {{\n"
        f"            assert_eq!({fn_router}(st).oneshot(gr).await.map(|x| x.status()), Ok(StatusCode::OK));\n"
        f"        }}\n"
        f"    }}\n"
        f"}}\n"
    )


def _render_web_package_json(spec: WorkspaceSpec) -> str:
    # Exact oxfmt-clean formatting (2-space indent, trailing newline, exact key layout passing `vp check`)
    return (
        "{\n"
        f'  "name": "{spec.pkg_slug}-web",\n'
        '  "version": "1.0.0",\n'
        '  "private": true,\n'
        '  "type": "module",\n'
        '  "imports": {\n'
        '    "#lib/*": "./src/lib/*"\n'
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


def _render_web_app_html(spec: WorkspaceSpec) -> str:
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


def _render_web_page_svelte(spec: WorkspaceSpec) -> str:
    sf = spec.str_field
    nf = spec.num_field
    hue = spec.accent_hue
    is_va = spec.split == "valid"

    if is_va:
        # Structurally distinct valid-only Svelte 5 UI archetypes (fieldset + summary bar / table / cards)
        if spec.ui_style in ("queue", "table", "cards"):
            return (
                '<script lang="ts">\n'
                f"  interface {spec.struct_name}Row {{ id: number; {sf}: string; {nf}: number }}\n"
                f'  let draftName = $state("");\n'
                f"  let draftNum = $state({spec.seed_val});\n"
                f'  let rows = $state<{spec.struct_name}Row[]>([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
                f"  let peak = $derived(rows.reduce((acc, r) => Math.max(acc, r.{nf}), 0));\n"
                f"  function submitEntry(ev: SubmitEvent) {{\n"
                f"    ev.preventDefault();\n"
                f"    const clean = draftName.trim();\n"
                f"    if (!clean || draftNum < {spec.min_num}) return;\n"
                f"    rows = [...rows, {{ id: rows.length + 1, {sf}: clean, {nf}: draftNum }}];\n"
                f'    draftName = "";\n'
                f"  }}\n"
                "</script>\n\n"
                '<main class="valid-shell">\n'
                f"  <header><h1>{spec.app_name}</h1><span>Peak {nf}: {{peak}}</span></header>\n"
                '  <form onsubmit={submitEntry}>\n'
                f'    <label>{sf}<input value={{draftName}} oninput={{(e) => (draftName = e.currentTarget.value)}} /></label>\n'
                f'    <label>{nf}<input type="number" value={{draftNum}} oninput={{(e) => (draftNum = Number(e.currentTarget.value))}} /></label>\n'
                '    <button type="submit">Record</button>\n'
                "  </form>\n"
                "  <table>\n"
                "    <tbody>\n"
                "      {#each rows as row (row.id)}\n"
                f"        <tr><td>{{row.{sf}}}</td><td>{{row.{nf}}}</td></tr>\n"
                "      {/each}\n"
                "    </tbody>\n"
                "  </table>\n"
                "</main>\n\n"
                "<style>\n"
                "  .valid-shell {\n"
                "    display: grid;\n"
                "    gap: 0.75rem;\n"
                "    padding: 1.25rem;\n"
                f"    background: oklch(0.16 0.02 {hue});\n"
                f"    color: oklch(0.95 0.01 {hue});\n"
                "  }\n"
                "</style>\n"
            )
        return (
            '<script lang="ts">\n'
            f'  let filterText = $state("");\n'
            f'  let items = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val}, ok: true }}]);\n'
            f"  let shown = $derived(items.filter((x) => x.{sf}.toLowerCase().includes(filterText.trim().toLowerCase())));\n"
            f"  let readyCount = $derived(shown.filter((x) => x.ok).length);\n"
            "</script>\n\n"
            '<section class="ops-deck">\n'
            f"  <h1>{spec.app_name} ({{readyCount}}/{{shown.length}})</h1>\n"
            f'  <input type="search" aria-label="Filter {sf}" value={{filterText}} oninput={{(e) => (filterText = e.currentTarget.value)}} />\n'
            "  <ol>\n"
            "    {#each shown as item (item.id)}\n"
            '      {const status = $derived(item.ok ? "OK" : "HOLD")}\n'
            f'      <li><strong>{{item.{sf}}}</strong> <em>{{item.{nf}}}</em> <button type="button" onclick={{() => (item.ok = !item.ok)}}>{{status}}</button></li>\n'
            "    {/each}\n"
            "  </ol>\n"
            "</section>\n\n"
            "<style>\n"
            "  .ops-deck {\n"
            "    display: grid;\n"
            "    gap: 0.65rem;\n"
            "    padding: 1rem;\n"
            f"    background: oklch(0.18 0.02 {hue});\n"
            f"    color: oklch(0.96 0.01 {hue});\n"
            "  }\n"
            "</style>\n"
        )

    # 8 genuinely distinct train UI styles
    if spec.ui_style == "queue":
        return (
            '<script lang="ts">\n'
            f'  let label = $state("");\n'
            f'  let list = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            f"  let total = $derived(list.reduce((s, r) => s + r.{nf}, 0));\n"
            f"  function enqueue() {{\n"
            f"    if (!label.trim()) return;\n"
            f"    list = [...list, {{ id: list.length + 1, {sf}: label.trim(), {nf}: {spec.seed_val} }}];\n"
            f'    label = "";\n'
            f"  }}\n"
            "</script>\n\n"
            '<main class="q-shell">\n'
            f"  <h1>{spec.app_name} ({{list.length}} queued, total {{total}})</h1>\n"
            '  <div class="bar">\n'
            f'    <input value={{label}} oninput={{(e) => (label = e.currentTarget.value)}} placeholder="{sf}" />\n'
            '    <button type="button" onclick={enqueue}>Enqueue</button>\n'
            "  </div>\n"
            "  <ul>\n"
            "    {#each list as row (row.id)}\n"
            f"      <li>{{row.{sf}}} — {{row.{nf}}}</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</main>\n\n"
            "<style>\n"
            f"  .q-shell {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.17 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .bar { display: flex; gap: 0.5rem; }\n"
            "</style>\n"
        )
    if spec.ui_style == "table":
        return (
            '<script lang="ts">\n'
            f'  let search = $state("");\n'
            f'  let records = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            f"  let visible = $derived(records.filter((r) => r.{sf}.toLowerCase().includes(search.trim().toLowerCase())));\n"
            "</script>\n\n"
            '<section class="tbl-wrap">\n'
            f"  <h1>{spec.app_name}</h1>\n"
            f'  <input type="search" aria-label="Search {sf}" value={{search}} oninput={{(e) => (search = e.currentTarget.value)}} />\n'
            "  <table>\n"
            f"    <thead><tr><th>{sf}</th><th>{nf}</th></tr></thead>\n"
            "    <tbody>\n"
            "      {#each visible as r (r.id)}\n"
            f"        <tr><td>{{r.{sf}}}</td><td>{{r.{nf}}}</td></tr>\n"
            "      {/each}\n"
            "    </tbody>\n"
            "  </table>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .tbl-wrap {{ padding: 1.1rem; background: oklch(0.15 0.02 {hue}); color: oklch(0.94 0.01 {hue}); }}\n"
            "  table { width: 100%; border-collapse: collapse; margin-top: 0.75rem; }\n"
            "</style>\n"
        )
    if spec.ui_style == "cards":
        return (
            '<script lang="ts">\n'
            f'  let cards = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val}, flagged: false }}]);\n'
            "  let flaggedCount = $derived(cards.filter((c) => c.flagged).length);\n"
            "</script>\n\n"
            '<main class="card-grid">\n'
            f"  <h1>{spec.app_name} (flagged: {{flaggedCount}})</h1>\n"
            "  {#each cards as c (c.id)}\n"
            '    {const pill = $derived(c.flagged ? "FLAGGED" : "CLEAR")}\n'
            "    <article>\n"
            f"      <h2>{{c.{sf}}}</h2>\n"
            f"      <p>{nf}: {{c.{nf}}}</p>\n"
            '      <button type="button" onclick={() => (c.flagged = !c.flagged)}>{pill}</button>\n'
            "    </article>\n"
            "  {/each}\n"
            "</main>\n\n"
            "<style>\n"
            f"  .card-grid {{ display: grid; gap: 0.8rem; padding: 1rem; background: oklch(0.19 0.02 {hue}); color: oklch(0.96 0.01 {hue}); }}\n"
            "</style>\n"
        )
    if spec.ui_style == "metrics":
        return (
            '<script lang="ts">\n'
            f'  let samples = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            f"  let maxVal = $derived(samples.reduce((m, s) => Math.max(m, s.{nf}), 0));\n"
            f"  function bump() {{ samples = [...samples, {{ id: samples.length + 1, {sf}: `{spec.seed_label}-${{samples.length + 1}}`, {nf}: {spec.seed_val} + samples.length }}]; }}\n"
            "</script>\n\n"
            '<section class="kpi-panel">\n'
            f"  <h1>{spec.app_name}</h1>\n"
            f"  <p>Count: {{samples.length}} | Max {nf}: {{maxVal}}</p>\n"
            '  <button type="button" onclick={bump}>Append Sample</button>\n'
            "</section>\n\n"
            "<style>\n"
            f"  .kpi-panel {{ display: grid; gap: 0.6rem; padding: 1rem; border-radius: 0.75rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "</style>\n"
        )
    if spec.ui_style == "form_list":
        return (
            '<script lang="ts">\n'
            f'  let code = $state("");\n'
            f"  let amount = $state({spec.seed_val});\n"
            f'  let entries = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            f"  let canSave = $derived(code.trim().length >= 2 && amount >= {spec.min_num});\n"
            "  function onSave(e: SubmitEvent) {\n"
            "    e.preventDefault();\n"
            "    if (!canSave) return;\n"
            f"    entries = [...entries, {{ id: entries.length + 1, {sf}: code.trim(), {nf}: amount }}];\n"
            '    code = "";\n'
            "  }\n"
            "</script>\n\n"
            '<main class="form-wrap">\n'
            f"  <h1>{spec.app_name}</h1>\n"
            '  <form onsubmit={onSave}>\n'
            f'    <input value={{code}} oninput={{(e) => (code = e.currentTarget.value)}} placeholder="{sf}" />\n'
            '    <input type="number" value={amount} oninput={(e) => (amount = Number(e.currentTarget.value))} />\n'
            '    <button type="submit" disabled={!canSave}>Save</button>\n'
            "  </form>\n"
            "  <ul>{#each entries as item (item.id)}<li>{item." + sf + "} ({item." + nf + "})</li>{/each}</ul>\n"
            "</main>\n\n"
            "<style>\n"
            f"  .form-wrap {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.17 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "</style>\n"
        )
    if spec.ui_style == "filter_board":
        return (
            '<script lang="ts">\n'
            f"  let minFloor = $state({spec.min_num});\n"
            f'  let board = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            f"  let passing = $derived(board.filter((b) => b.{nf} >= minFloor));\n"
            "</script>\n\n"
            '<section class="board">\n'
            f"  <h1>{spec.app_name} ({{passing.length}})</h1>\n"
            f'  <label>Min {nf} <input type="number" value={{minFloor}} oninput={{(e) => (minFloor = Number(e.currentTarget.value))}} /></label>\n'
            "  <ul>{#each passing as row (row.id)}<li>{row." + sf + "} — {row." + nf + "}</li>{/each}</ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .board {{ padding: 1rem; background: oklch(0.18 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "</style>\n"
        )
    if spec.ui_style == "split_pane":
        return (
            '<script lang="ts">\n'
            f'  let rows = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
            "  let selectedId = $state(1);\n"
            "  let current = $derived(rows.find((r) => r.id === selectedId) ?? rows[0]);\n"
            "</script>\n\n"
            '<main class="split">\n'
            "  <aside>\n"
            f"    <h1>{spec.app_name}</h1>\n"
            '    {#each rows as r (r.id)}<button type="button" onclick={() => (selectedId = r.id)}>{r.' + sf + "}</button>{/each}\n"
            "  </aside>\n"
            '  <section><p>Selected: {current.' + sf + "} ({current." + nf + "})</p></section>\n"
            "</main>\n\n"
            "<style>\n"
            f"  .split {{ display: grid; grid-template-columns: 1fr 2fr; gap: 1rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "</style>\n"
        )
    # compact_log
    return (
        '<script lang="ts">\n'
        f'  let logs = $state([{{ id: 1, {sf}: "{spec.seed_label}", {nf}: {spec.seed_val} }}]);\n'
        f"  let avg = $derived(Math.round(logs.reduce((s, r) => s + r.{nf}, 0) / Math.max(1, logs.length)));\n"
        "</script>\n\n"
        '<section class="log-box">\n'
        f"  <h1>{spec.app_name} (avg: {{avg}})</h1>\n"
        "  <ul>{#each logs as l (l.id)}<li>{l." + sf + "}: {l." + nf + "}</li>{/each}</ul>\n"
        "</section>\n\n"
        "<style>\n"
        f"  .log-box {{ padding: 1rem; background: oklch(0.17 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
        "</style>\n"
    )


def _workspace_files(spec: WorkspaceSpec) -> dict[str, str]:
    return {
        "api/Cargo.toml": _render_cargo_toml(spec),
        "api/src/lib.rs": _render_rust_lib(spec),
        "web/package.json": _render_web_package_json(spec),
        "web/.gitignore": "node_modules/\n.svelte-kit/\nbuild/\ndist/\n",
        "web/tsconfig.json": _render_web_tsconfig(),
        "web/vite.config.ts": _render_web_vite_config(),
        "web/src/app.html": _render_web_app_html(spec),
        "web/src/routes/+page.svelte": _render_web_page_svelte(spec),
    }


def _files_sha256(files: dict[str, str]) -> str:
    h = hashlib.sha256()
    for k in sorted(files.keys()):
        h.update(k.encode("utf-8"))
        h.update(b"\0")
        h.update(files[k].encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _run_cmd(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, timeout: int = 180) -> dict[str, Any]:
    merged = dict(os.environ)
    if env:
        merged.update(env)
    proc = subprocess.run(cmd, cwd=cwd, env=merged, capture_output=True, text=True, timeout=timeout)
    return {
        "command": " ".join(cmd),
        "exit_code": proc.returncode,
        "stdout": _clean_vp_output(proc.stdout.strip()),
        "stderr": _clean_vp_output(proc.stderr.strip()),
    }


def _compile_svelte_file(web_dir: Path, svelte_code: str) -> dict[str, Any]:
    node_script = (
        "import fs from 'node:fs';\n"
        "import { compile } from 'svelte/compiler';\n"
        "const code = fs.readFileSync(0, 'utf8');\n"
        "try {\n"
        "  compile(code, { filename: '+page.svelte', generate: 'client', runes: true });\n"
        "  console.log(JSON.stringify({ ok: true }));\n"
        "} catch (err) {\n"
        "  console.log(JSON.stringify({ ok: false, error: String(err && err.message ? err.message : err) }));\n"
        "}\n"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=web_dir,
        input=svelte_code,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[:400]}
    return json.loads(proc.stdout.strip())


def _compile_single_workspace(spec: WorkspaceSpec, files: dict[str, str]) -> dict[str, Any]:
    ws_dir = V4_WORKSPACES_DIR / spec.spec_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir)
    for rel, content in files.items():
        p = ws_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    # Note: seed Cargo.lock if available to keep offline resolution instant
    if V4_SEED_CARGO_LOCK.is_file():
        shutil.copy2(V4_SEED_CARGO_LOCK, ws_dir / "api" / "Cargo.lock")

    rust_env = {"RUSTUP_TOOLCHAIN": "1.100.1", "CARGO_TARGET_DIR": str(V4_RUST_TARGET_DIR)}
    clippy = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
    ctest = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env)

    # Save first working Cargo.lock as seed
    lock_p = ws_dir / "api" / "Cargo.lock"
    if clippy["exit_code"] == 0 and lock_p.is_file() and not V4_SEED_CARGO_LOCK.is_file():
        V4_SEED_CARGO_LOCK.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lock_p, V4_SEED_CARGO_LOCK)

    p_inst = _run_cmd(["pnpm", "install", "--prefer-offline"], ws_dir / "web")
    p_sync = _run_cmd(["pnpm", "exec", "svelte-kit", "sync"], ws_dir / "web")
    p_chk = _run_cmd(["vp", "check"], ws_dir / "web")
    p_tsc = _run_cmd(["pnpm", "exec", "tsc", "--noEmit"], ws_dir / "web")
    p_bld = _run_cmd(["vp", "build"], ws_dir / "web")
    sv_comp = _compile_svelte_file(ws_dir / "web", files["web/src/routes/+page.svelte"])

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

    # Clean workspace build artifacts after capturing verbatim receipts so /tmp stays tidy
    shutil.rmtree(ws_dir, ignore_errors=True)

    return {
        "spec_id": spec.spec_id,
        "split": spec.split,
        "files_sha256": _files_sha256(files),
        "cache_schema": V4_CACHE_SCHEMA,
        "passed": passed,
        "cargo_clippy": {
            "exit_code": clippy["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(clippy["stdout"] + "\n" + clippy["stderr"], ws_dir, spec.crate_name), 350),
        },
        "cargo_test": {
            "exit_code": ctest["exit_code"],
            "tail": _extract_clean_cargo_test_receipt(ctest["stdout"], ctest["stderr"], ws_dir, spec.crate_name, 550),
        },
        "pnpm_install": {
            "exit_code": p_inst["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(p_inst["stdout"] + "\n" + p_inst["stderr"], ws_dir), 250),
        },
        "svelte_kit_sync": {
            "exit_code": p_sync["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(p_sync["stdout"] + "\n" + p_sync["stderr"], ws_dir), 200),
        },
        "vp_check": {
            "exit_code": p_chk["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(p_chk["stdout"] + "\n" + p_chk["stderr"], ws_dir), 300),
        },
        "tsc_noemit": {
            "exit_code": p_tsc["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(p_tsc["stdout"] + "\n" + p_tsc["stderr"], ws_dir), 250),
        },
        "vp_build": {
            "exit_code": p_bld["exit_code"],
            "tail": _take_tail_lines(_sanitize_receipt_text(p_bld["stdout"] + "\n" + p_bld["stderr"], ws_dir), 320),
        },
        "svelte_compiler": sv_comp,
    }


# ---------------------------------------------------------------------------
# REAL MULTI-TURN ERROR-RECOVERY SCENARIOS (10 train + 5 valid-only, ALL compiled broken -> fixed!)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RecoverySpec:
    rec_id: str
    split: str
    stack: str  # "rust" | "web"
    base_spec_id: str
    target_file: str
    broken_search: str
    broken_replace_to_seed: str
    summary: str


TRAIN_RECOVERY_SPECS: tuple[RecoverySpec, ...] = (
    RecoverySpec("rec_tr_rs_01", "train", "rust", "gf_tr_01", "api/src/lib.rs", "routing::get};", "routing::{get, post}};", "Removed unused `post` import flagged by `cargo clippy --all-targets -- -D warnings`."),
    RecoverySpec("rec_tr_rs_02", "train", "rust", "gf_tr_02", "api/src/lib.rs", '.route("/api/valves", get(list_records).post(create_record))', '.route("/api/valves/:id", get(list_records).post(create_record))', "Replaced legacy Axum 0.7 `:id` route with Axum 0.8 `/api/valves` route."),
    RecoverySpec("rec_tr_rs_03", "train", "rust", "gf_tr_03", "api/src/lib.rs", "if payload.lot_code.trim().is_empty() || payload.tonnes < 1 || payload.tonnes > 200 {", "if payload.lot_code.trim().is_empty() || payload.tonnes > 200 {", "Restored `payload.tonnes < 1` lower-bound validation so HTTP 400 test passes."),
    RecoverySpec("rec_tr_rs_04", "train", "rust", "gf_tr_04", "api/src/lib.rs", "Ok((StatusCode::CREATED, Json(guard.len())))", "Ok((StatusCode::OK, Json(guard.len())))", "Returned `StatusCode::CREATED` (201) on POST creation instead of 200."),
    RecoverySpec("rec_tr_rs_05", "train", "rust", "gf_tr_05", "api/src/lib.rs", "let guard = st.items.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;", "let guard = st.items.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n    let unused_snapshot = guard.len();", "Removed unused `unused_snapshot` variable flagged by `cargo clippy --all-targets -- -D warnings`."),
    RecoverySpec("rec_tr_web_01", "train", "web", "gf_tr_06", "web/src/routes/+page.svelte", "let minFloor = $state(100);", 'import { $state } from "svelte";\n  let minFloor = $state(100);', "Removed illegal `import { $state } from \"svelte\"` rune import so Svelte 5.60.2 compiles cleanly."),
    RecoverySpec("rec_tr_web_02", "train", "web", "gf_tr_07", "web/src/routes/+page.svelte", "let selectedId = $state(1);", "const $selectedId = $state(1);", "Fixed illegal `$`-prefixed `$state` variable name (`let selectedId = $state(1)`) failing Svelte 5.60.2 compiler."),
    RecoverySpec("rec_tr_web_03", "train", "web", "gf_tr_08", "web/src/routes/+page.svelte", "{#each logs as l (l.id)}", "{#each logs of logs}", "Replaced invalid `{#each ... of ...}` syntax with keyed `{#each logs as l (l.id)}`."),
    RecoverySpec("rec_tr_web_04", "train", "web", "gf_tr_09", "web/vite.config.ts", 'import { defineConfig } from "vite-plus";', 'import { defineConfig } from "vite-plus";\nconst badPort: number = "oops";', "Removed TS2322 type mismatch in `web/vite.config.ts` failing TypeScript 7.1.1-rc `tsc --noEmit`."),
    RecoverySpec("rec_tr_web_05", "train", "web", "gf_tr_10", "web/vite.config.ts", "plugins: [sveltekit({ adapter: adapter() })],", "plugins: [sveltekit({ adapter: 123 })],", "Restored `adapter()` call in `web/vite.config.ts` fixing TypeScript 7.1.1-rc `tsc --noEmit` error."),
)

VALID_RECOVERY_SPECS: tuple[RecoverySpec, ...] = (
    RecoverySpec("rec_va_rs_01", "valid", "rust", "gf_va_01", "api/src/lib.rs", "routing::get};", "routing::{get, delete}};", "Removed unused `delete` import failing `cargo clippy --all-targets -- -D warnings`."),
    RecoverySpec("rec_va_rs_02", "valid", "rust", "gf_va_02", "api/src/lib.rs", "if payload.spillway.trim().is_empty() || payload.flow_cms < 1 || payload.flow_cms > 4000 {", "if payload.spillway.trim().is_empty() || payload.flow_cms > 4000 {", "Restored `payload.flow_cms < 1` guard so out-of-bounds test receives HTTP 400."),
    RecoverySpec("rec_va_rs_03", "valid", "rust", "gf_va_03", "api/src/lib.rs", "Ok((StatusCode::CREATED, Json(guard.len())))", "Ok((StatusCode::ACCEPTED, Json(guard.len())))", "Changed POST response status from 202 ACCEPTED to 201 CREATED matching test contract."),
    RecoverySpec("rec_va_web_01", "valid", "web", "gf_va_04", "web/src/routes/+page.svelte", 'let filterText = $state("");', 'import { $state, $derived } from "svelte";\n  let filterText = $state("");', "Deleted invalid rune import from `'svelte'` so Svelte 5.60.2 builds cleanly."),
    RecoverySpec("rec_va_web_02", "valid", "web", "gf_va_05", "web/vite.config.ts", 'import { defineConfig } from "vite-plus";', 'import { defineConfig } from "vite-plus";\nconst badFlag: boolean = 99;', "Removed TS2322 `number` assigned to `boolean` error in `web/vite.config.ts` failing `tsc --noEmit`."),
)


def _compile_recovery_scenario(rec: RecoverySpec, base_spec: WorkspaceSpec) -> dict[str, Any]:
    good_files = _workspace_files(base_spec)
    orig_txt = good_files[rec.target_file]
    if rec.broken_search not in orig_txt:
        raise RuntimeError(f"RecoverySpec {rec.rec_id}: broken_search not found in {rec.target_file}")
    broken_txt = orig_txt.replace(rec.broken_search, rec.broken_replace_to_seed, 1)
    broken_files = dict(good_files)
    broken_files[rec.target_file] = broken_txt

    ws_dir = V4_WORKSPACES_DIR / rec.rec_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir)
    for rel, content in broken_files.items():
        p = ws_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    rust_env = {"RUSTUP_TOOLCHAIN": "1.100.1", "CARGO_TARGET_DIR": str(V4_RUST_TARGET_DIR)}
    if V4_SEED_CARGO_LOCK.is_file():
        shutil.copy2(V4_SEED_CARGO_LOCK, ws_dir / "api" / "Cargo.lock")

    if rec.stack == "rust":
        b1 = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
        b2 = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env) if b1["exit_code"] == 0 else {"exit_code": b1["exit_code"], "stdout": "", "stderr": ""}
        before_rc = b1["exit_code"] if b1["exit_code"] != 0 else b2["exit_code"]
        before_out = (
            _extract_failure_receipt(b1["stdout"], b1["stderr"], ws_dir, "rust", base_spec.crate_name, 700)
            if b1["exit_code"] != 0
            else _extract_failure_receipt(b2["stdout"], b2["stderr"], ws_dir, "rust", base_spec.crate_name, 700)
        )
        # Apply exact surgical fix
        (ws_dir / rec.target_file).write_text(orig_txt, encoding="utf-8")
        a1 = _run_cmd(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], ws_dir / "api", rust_env)
        a2 = _run_cmd(["cargo", "test"], ws_dir / "api", rust_env)
        after_rc = 0 if (a1["exit_code"] == 0 and a2["exit_code"] == 0) else 1
        after_out = _extract_clean_cargo_test_receipt(a2["stdout"], a2["stderr"], ws_dir, base_spec.crate_name, 550)
        cmd = "cd api && cargo clippy --all-targets -- -D warnings && cargo test"
    else:
        _run_cmd(["pnpm", "install", "--prefer-offline"], ws_dir / "web")
        _run_cmd(["pnpm", "exec", "svelte-kit", "sync"], ws_dir / "web")
        b_chk = _run_cmd(["vp", "check"], ws_dir / "web")
        b_tsc = _run_cmd(["pnpm", "exec", "tsc", "--noEmit"], ws_dir / "web")
        b_bld = _run_cmd(["vp", "build"], ws_dir / "web")
        if b_chk["exit_code"] != 0:
            before_rc = b_chk["exit_code"]
            before_out = _extract_failure_receipt(b_chk["stdout"], b_chk["stderr"], ws_dir, "web", max_chars=700)
        elif b_tsc["exit_code"] != 0:
            before_rc = b_tsc["exit_code"]
            before_out = _extract_failure_receipt(b_tsc["stdout"], b_tsc["stderr"], ws_dir, "web", max_chars=700)
        else:
            before_rc = b_bld["exit_code"]
            before_out = _extract_failure_receipt(b_bld["stdout"], b_bld["stderr"], ws_dir, "web", max_chars=700)
        # Apply exact surgical fix
        (ws_dir / rec.target_file).write_text(orig_txt, encoding="utf-8")
        a_sync = _run_cmd(["pnpm", "exec", "svelte-kit", "sync"], ws_dir / "web")
        a_chk = _run_cmd(["vp", "check"], ws_dir / "web")
        a_tsc = _run_cmd(["pnpm", "exec", "tsc", "--noEmit"], ws_dir / "web")
        a_bld = _run_cmd(["vp", "build"], ws_dir / "web")
        after_rc = 0 if all(x["exit_code"] == 0 for x in (a_sync, a_chk, a_tsc, a_bld)) else 1
        chk_tail = _take_tail_lines(_sanitize_receipt_text(a_chk["stdout"], ws_dir), 220)
        bld_tail = _take_tail_lines(_sanitize_receipt_text(a_bld["stdout"], ws_dir), 260)
        after_out = (chk_tail + "\n" + bld_tail).strip()
        cmd = "cd web && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"

    shutil.rmtree(ws_dir, ignore_errors=True)
    return {
        "rec_id": rec.rec_id,
        "split": rec.split,
        "stack": rec.stack,
        "target_file": rec.target_file,
        "command": cmd,
        "files_sha256": _files_sha256(broken_files),
        "cache_schema": V4_REC_CACHE_SCHEMA,
        "broken_full_file": broken_txt,
        "broken_snippet": rec.broken_replace_to_seed,
        "fixed_snippet": rec.broken_search,
        "before_exit_code": before_rc,
        "before_output": before_out,
        "after_exit_code": after_rc,
        "after_output": after_out,
        "summary": rec.summary,
        "passed": (before_rc != 0 and after_rc == 0),
    }


def compile_all_greenfield_workspaces(*, max_workers: int = 4) -> dict[str, Any]:
    """Compile ALL 50 clean greenfield workspaces + 15 error-recovery scenarios offline (with SHA-256 cache)."""
    V4_TOOLCHAIN_DIR.mkdir(parents=True, exist_ok=True)
    V4_WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)

    cache: dict[str, Any] = {}
    if V4_CACHE_PATH.is_file():
        try:
            cache = json.loads(V4_CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    all_clean = list(TRAIN_WORKSPACE_SPECS) + list(VALID_WORKSPACE_SPECS)
    spec_by_id = {s.spec_id: s for s in all_clean}
    clean_receipts: dict[str, Any] = {}

    # Warm seed Cargo.lock with first workspace synchronously if missing
    first_spec = all_clean[0]
    first_files = _workspace_files(first_spec)
    first_sha = _files_sha256(first_files)
    cached_first = (cache.get("clean") or {}).get(first_spec.spec_id)
    if (
        cached_first
        and cached_first.get("files_sha256") == first_sha
        and cached_first.get("cache_schema") == V4_CACHE_SCHEMA
        and cached_first.get("passed")
    ):
        clean_receipts[first_spec.spec_id] = cached_first
    else:
        print(f"[greenfield] Compiling seed workspace {first_spec.spec_id}...", flush=True)
        clean_receipts[first_spec.spec_id] = _compile_single_workspace(first_spec, first_files)

    to_compile: list[tuple[WorkspaceSpec, dict[str, str]]] = []
    for sp in all_clean[1:]:
        files = _workspace_files(sp)
        sha = _files_sha256(files)
        cached = (cache.get("clean") or {}).get(sp.spec_id)
        if (
            cached
            and cached.get("files_sha256") == sha
            and cached.get("cache_schema") == V4_CACHE_SCHEMA
            and cached.get("passed")
        ):
            clean_receipts[sp.spec_id] = cached
        else:
            to_compile.append((sp, files))

    if to_compile:
        print(f"[greenfield] Compiling {len(to_compile)} clean full-stack workspaces (workers={max_workers})...", flush=True)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(_compile_single_workspace, sp, fl): sp.spec_id for sp, fl in to_compile}
            done = 0
            for fut in as_completed(futs):
                sid = futs[fut]
                rec = fut.result()
                clean_receipts[sid] = rec
                done += 1
                if not rec["passed"] or done % 10 == 0 or done == len(to_compile):
                    print(f"[greenfield] clean {done}/{len(to_compile)}: {sid} passed={rec['passed']}", flush=True)

    all_rec = list(TRAIN_RECOVERY_SPECS) + list(VALID_RECOVERY_SPECS)
    rec_receipts: dict[str, Any] = {}
    rec_to_compile: list[tuple[RecoverySpec, WorkspaceSpec]] = []
    for rspec in all_rec:
        bsp = spec_by_id[rspec.base_spec_id]
        gfiles = _workspace_files(bsp)
        bfiles = dict(gfiles)
        bfiles[rspec.target_file] = gfiles[rspec.target_file].replace(rspec.broken_search, rspec.broken_replace_to_seed, 1)
        sha = _files_sha256(bfiles)
        cached = (cache.get("recovery") or {}).get(rspec.rec_id)
        if (
            cached
            and cached.get("files_sha256") == sha
            and cached.get("cache_schema") == V4_REC_CACHE_SCHEMA
            and cached.get("passed")
        ):
            rec_receipts[rspec.rec_id] = cached
        else:
            rec_to_compile.append((rspec, bsp))

    if rec_to_compile:
        print(f"[greenfield] Compiling {len(rec_to_compile)} real broken->fixed recovery scenarios...", flush=True)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(_compile_recovery_scenario, rs, bs): rs.rec_id for rs, bs in rec_to_compile}
            for fut in as_completed(futs):
                rid = futs[fut]
                res = fut.result()
                rec_receipts[rid] = res
                print(f"[greenfield] recovery {rid}: before_rc={res['before_exit_code']}, after_rc={res['after_exit_code']}, passed={res['passed']}", flush=True)

    V4_CACHE_PATH.write_text(
        json.dumps({"clean": clean_receipts, "recovery": rec_receipts}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    clean_passed = all(r["passed"] for r in clean_receipts.values())
    rec_passed = all(r["passed"] for r in rec_receipts.values())
    return {
        "all_verified_pass": clean_passed and rec_passed,
        "clean_count": len(clean_receipts),
        "clean_passed_count": sum(1 for r in clean_receipts.values() if r["passed"]),
        "recovery_count": len(rec_receipts),
        "recovery_passed_count": sum(1 for r in rec_receipts.values() if r["passed"]),
        "clean_receipts": clean_receipts,
        "recovery_receipts": rec_receipts,
    }


def generate_pillar5_greenfield_v4(
    split: str,
    compiled_bundle: dict[str, Any],
    *,
    copies_per_clean: int,
    copies_per_recovery: int,
) -> list[dict[str, Any]]:
    """Build real-compiler-verified greenfield & error-recovery SFT rows from verbatim receipts."""
    is_valid = split == "valid"
    specs = VALID_WORKSPACE_SPECS if is_valid else TRAIN_WORKSPACE_SPECS
    recs = VALID_RECOVERY_SPECS if is_valid else TRAIN_RECOVERY_SPECS
    clean_receipts = compiled_bundle["clean_receipts"]
    rec_receipts = compiled_bundle["recovery_receipts"]
    spec_by_id = {s.spec_id: s for s in specs}

    rows: list[dict[str, Any]] = []

    prompt_templates_tr = (
        "Build `{app}` in `{ws}` with stateful Rust 2024 Axum 0.8.9 (`api/`: `GET`/`POST` `{route}`, HTTP 400/201, isolated `#[tokio::test]`) and SvelteKit 3.5.2 + Svelte 5.60.2 + Vite+ 1.10.0 (`web/` incl. `web/src/app.html`), then run full compiler/test/build verification (build {c}).",
        "Scaffold the `{app}` workspace (`{ws}`) containing `api/` (Rust 2024 Axum 0.8.9 `Arc<RwLock<Vec>>` + `tower` dev-dependency `oneshot` tests) and `web/` (`pnpm@12.28.0`, TS 7.1.1-rc, `vp check`, `vp build`, `src/app.html`) and verify all gates green (run {c}).",
        "Create a full-stack `{app}` service under `{ws}`: `api/` exposing `{route}` with validation tests and `web/` using Svelte 5.60.2 runes + Vanilla CSS + `web/src/app.html`, then compile and verify both packages (task {c}).",
        "Implement `{app}` from scratch in `{ws}` (`api/` Rust 2024 + Axum 0.8.9 stateful API and `web/` SvelteKit 3.5.2 + Vite+ 1.10.0 UI with `web/src/app.html`) and prove `cargo clippy -D warnings`, `cargo test`, `vp check`, `tsc --noEmit`, and `vp build` pass (job {c}).",
    )
    prompt_templates_va = (
        "Construct a verified `{app}` monorepo at `{ws}` pairing an Axum 0.8.9 `api/` crate (stateful `{route}` + `oneshot` tests) with a Vite+ 1.10.0 SvelteKit 3.5.2 `web/` frontend (`web/src/app.html`), and execute every check (eval {c}).",
        "Deliver `{app}` inside `{ws}`: stateful Rust 2024 `api/` crate plus Svelte 5.60.2 `web/` app (`pnpm@12.28.0`, TS 7.1.1-rc, `web/src/app.html`), verified end-to-end with clippy, cargo test, sync, vp check, tsc, and vp build (check {c}).",
    )

    for sp in specs:
        rec = clean_receipts[sp.spec_id]
        if not rec["passed"]:
            raise RuntimeError(f"Refusing to emit unverified greenfield workspace {sp.spec_id}")
        files = _workspace_files(sp)
        rust_out = (
            f"exit_code: 0\n"
            f"{rec['cargo_test']['tail']}"
        )
        web_out = (
            f"exit_code: 0\n"
            f"{rec['vp_check']['tail']}\n"
            f"{rec['vp_build']['tail']}"
        )
        for c in range(copies_per_clean):
            ws_dir = f"/work/{sp.pkg_slug}-{c + 1}"
            ptmpl = (prompt_templates_va if is_valid else prompt_templates_tr)[c % (2 if is_valid else 4)]
            user_q = ptmpl.format(app=sp.app_name, ws=ws_dir, route=sp.route, c=c + 1)

            r_plan = (
                f"Discover workspace layout and plan `{sp.app_name}` across `api/` (Rust 2024 + Axum 0.8.9) and `web/` (SvelteKit 3.5.2 + Vite+ 1.10.0)."
                if not is_valid
                else f"Inspect `{ws_dir}` and lay out a concise 3-step build plan for `{sp.app_name}`."
            )
            r_api = (
                f"Write `api/Cargo.toml` (`tower` util in `[dev-dependencies]`) and stateful `api/src/lib.rs` with isolated `#[tokio::test]` `oneshot` coverage."
                if not is_valid
                else f"Author Rust 2024 manifest and `ServiceStore` handler + parallel `oneshot` tests under `api/`."
            )
            r_web = (
                f"Write `web/package.json` (`pnpm@12.28.0`, TS 7.1.1-rc, `vite-plus@1.10.0`), `.gitignore`, `tsconfig.json`, `vite.config.ts`, `web/src/app.html`, and Svelte 5.60.2 `+page.svelte`."
                if not is_valid
                else f"Generate `web/` frontend files including `web/src/app.html` (`%sveltekit.body%`), Vite+ config, and Svelte 5.60.2 runes page."
            )
            r_ver = (
                f"Run real Rust (`cd api && ...`) and Web (`cd web && ...`) compiler/lint/test/build verification commands."
                if not is_valid
                else f"Execute Rust clippy/test and pnpm/Vite+/tsc/build checks inside `api/` and `web/`."
            )
            fin_prose = (
                f"Built `{sp.app_name}` in `{ws_dir}` with stateful Rust 2024 Axum 0.8.9 (`{sp.route}`, isolated `oneshot` tests) and SvelteKit 3.5.2 + Svelte 5.60.2 (`web/src/app.html`, `vite-plus@1.10.0`). Both `cd api` and `cd web` verification commands exited 0."
                if not is_valid
                else f"Delivered `{sp.app_name}` under `{ws_dir}` (`api/` + `web/` incl. `web/src/app.html`). Verified clippy `-D warnings`, `cargo test`, `pnpm install`, `svelte-kit sync`, `vp check`, `tsc --noEmit`, and `vp build` (`exit_code: 0`)."
            )
            rows.append({
                "id": f"clean_v4_p5_gf_{sp.spec_id}_c{c}",
                "domain": "core_stack",
                "workstream": "clean_v4_pillar5_greenfield",
                "archetype_id": sp.spec_id,
                "mode": "think",
                "task_family_id": f"clean_v4_p5_gf_{split}_{sp.spec_id}_{c}",
                "tools": FORGE_ACP_TOOLS,
                "messages": [
                    {"role": "system", "content": forge_acp_system_prompt(ws_dir)},
                    {"role": "user", "content": user_q},
                    {
                        "role": "assistant",
                        "reasoning_content": r_plan,
                        "content": "",
                        "tool_calls": [
                            _tc(f"gf_f_{sp.spec_id}_{c}", "find_files", {"pattern": "*"}),
                            _tc(f"gf_p_{sp.spec_id}_{c}", "propose_plan", {
                                "title": sp.plan_title,
                                "summary": f"Stateful Rust 2024 API ({sp.route}) + SvelteKit 3.5.2 / Vite+ 1.10.0 UI.",
                                "steps": [
                                    {"content": f"Write api/Cargo.toml and api/src/lib.rs ({sp.struct_name})", "priority": "high", "status": "in_progress"},
                                    {"content": "Write web/ SvelteKit 3.5.2 files incl. web/src/app.html", "priority": "high", "status": "pending"},
                                    {"content": "Verify cargo clippy/test and pnpm/vp check/tsc/vp build", "priority": "high", "status": "pending"},
                                ],
                            }),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"gf_f_{sp.spec_id}_{c}", "name": "find_files", "content": "(no matching files)"},
                    {"role": "tool", "tool_call_id": f"gf_p_{sp.spec_id}_{c}", "name": "propose_plan", "content": "OK: plan recorded"},
                    {
                        "role": "assistant",
                        "reasoning_content": r_api,
                        "content": "",
                        "tool_calls": [
                            _tc(f"gf_w1_{sp.spec_id}_{c}", "write_file", {"path": "api/Cargo.toml", "content": files["api/Cargo.toml"]}),
                            _tc(f"gf_w2_{sp.spec_id}_{c}", "write_file", {"path": "api/src/lib.rs", "content": files["api/src/lib.rs"]}),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"gf_w1_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote api/Cargo.toml"},
                    {"role": "tool", "tool_call_id": f"gf_w2_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote api/src/lib.rs"},
                    {
                        "role": "assistant",
                        "reasoning_content": r_web,
                        "content": "",
                        "tool_calls": [
                            _tc(f"gf_w3_{sp.spec_id}_{c}", "write_file", {"path": "web/package.json", "content": files["web/package.json"]}),
                            _tc(f"gf_w4_{sp.spec_id}_{c}", "write_file", {"path": "web/.gitignore", "content": files["web/.gitignore"]}),
                            _tc(f"gf_w5_{sp.spec_id}_{c}", "write_file", {"path": "web/tsconfig.json", "content": files["web/tsconfig.json"]}),
                            _tc(f"gf_w6_{sp.spec_id}_{c}", "write_file", {"path": "web/vite.config.ts", "content": files["web/vite.config.ts"]}),
                            _tc(f"gf_w7_{sp.spec_id}_{c}", "write_file", {"path": "web/src/app.html", "content": files["web/src/app.html"]}),
                            _tc(f"gf_w8_{sp.spec_id}_{c}", "write_file", {"path": "web/src/routes/+page.svelte", "content": files["web/src/routes/+page.svelte"]}),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"gf_w3_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/package.json"},
                    {"role": "tool", "tool_call_id": f"gf_w4_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/.gitignore"},
                    {"role": "tool", "tool_call_id": f"gf_w5_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/tsconfig.json"},
                    {"role": "tool", "tool_call_id": f"gf_w6_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/vite.config.ts"},
                    {"role": "tool", "tool_call_id": f"gf_w7_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/src/app.html"},
                    {"role": "tool", "tool_call_id": f"gf_w8_{sp.spec_id}_{c}", "name": "write_file", "content": "OK: wrote web/src/routes/+page.svelte"},
                    {
                        "role": "assistant",
                        "reasoning_content": r_ver,
                        "content": "",
                        "tool_calls": [
                            _tc(f"gf_c1_{sp.spec_id}_{c}", "run_command", {"command": "cd api && cargo clippy --all-targets -- -D warnings && cargo test"}),
                            _tc(f"gf_c2_{sp.spec_id}_{c}", "run_command", {"command": "cd web && pnpm install && pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"}),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"gf_c1_{sp.spec_id}_{c}", "name": "run_command", "content": rust_out},
                    {"role": "tool", "tool_call_id": f"gf_c2_{sp.spec_id}_{c}", "name": "run_command", "content": web_out},
                    {
                        "role": "assistant",
                        "reasoning_content": "All Rust and SvelteKit/Vite+ verification commands returned exit_code: 0.",
                        "content": fin_prose,
                    },
                ],
            })

    # Real Multi-Turn Error-Recovery trajectories (cd api && ... / cd web && ... -> real stderr -> surgical edit_file -> rc=0)
    for rspec in recs:
        rrec = rec_receipts[rspec.rec_id]
        if not rrec["passed"]:
            raise RuntimeError(f"Refusing to emit unverified recovery scenario {rspec.rec_id}")
        bsp = spec_by_id[rspec.base_spec_id]
        for c in range(copies_per_recovery):
            ws_dir = f"/work/{bsp.pkg_slug}-fix-{c + 1}"
            cmd = rrec["command"]
            user_q = (
                f"In `{bsp.app_name}` (`{ws_dir}`), `{cmd}` is failing on `{rspec.target_file}`. Reproduce the error, read `{rspec.target_file}`, fix it with a single surgical `edit_file`, and confirm `exit_code: 0` (fix {c + 1})."
                if not is_valid
                else f"Workspace `{ws_dir}` (`{bsp.app_name}`) fails `{cmd}` due to `{rspec.target_file}`. Diagnose from real stderr, apply a targeted `edit_file`, and re-verify green (case {c + 1})."
            )
            rows.append({
                "id": f"clean_v4_p5_rec_{rspec.rec_id}_c{c}",
                "domain": "core_stack",
                "workstream": "clean_v4_pillar5_greenfield_recovery",
                "archetype_id": rspec.rec_id,
                "mode": "think",
                "task_family_id": f"clean_v4_p5_rec_{split}_{rspec.rec_id}_{c}",
                "tools": FORGE_ACP_TOOLS,
                "messages": [
                    {"role": "system", "content": forge_acp_system_prompt(ws_dir)},
                    {"role": "user", "content": user_q},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Reproduce the failing command `{cmd}` first so we fix the exact real diagnostic.",
                        "content": "",
                        "tool_calls": [_tc(f"rc1_{rspec.rec_id}_{c}", "run_command", {"command": cmd})],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": f"rc1_{rspec.rec_id}_{c}",
                        "name": "run_command",
                        "content": f"exit_code: {rrec['before_exit_code']}\n{rrec['before_output']}",
                    },
                    {
                        "role": "assistant",
                        "reasoning_content": f"Observed exit_code {rrec['before_exit_code']}. Read `{rspec.target_file}` verbatim before calling `edit_file`.",
                        "content": "",
                        "tool_calls": [_tc(f"rc2_{rspec.rec_id}_{c}", "read_file", {"path": rspec.target_file})],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": f"rc2_{rspec.rec_id}_{c}",
                        "name": "read_file",
                        "content": _numbered(rrec["broken_full_file"]),
                    },
                    {
                        "role": "assistant",
                        "reasoning_content": f"Apply exact surgical `edit_file` (no line prefixes): {rrec['summary']}",
                        "content": "",
                        "tool_calls": [
                            _tc(f"rc3_{rspec.rec_id}_{c}", "edit_file", {
                                "path": rspec.target_file,
                                "search": rrec["broken_snippet"],
                                "replace": rrec["fixed_snippet"],
                            }),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"rc3_{rspec.rec_id}_{c}", "name": "edit_file", "content": f"OK: edited {rspec.target_file}"},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Re-run `{cmd}` to confirm `exit_code: 0`.",
                        "content": "",
                        "tool_calls": [_tc(f"rc4_{rspec.rec_id}_{c}", "run_command", {"command": cmd})],
                    },
                    {
                        "role": "tool",
                        "tool_call_id": f"rc4_{rspec.rec_id}_{c}",
                        "name": "run_command",
                        "content": f"exit_code: 0\n{rrec['after_output']}",
                    },
                    {
                        "role": "assistant",
                        "reasoning_content": f"Confirmed `{cmd}` exited 0 cleanly.",
                        "content": f"Patched `{rspec.target_file}` in `{bsp.app_name}`: {rrec['summary']} Re-ran `{cmd}` (`exit_code: 0`).",
                    },
                ],
            })

    return rows
