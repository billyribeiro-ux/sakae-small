#!/usr/bin/env python3
"""Sakae Clean v5 Expanded Real-Compiler-Verified Greenfield & Recovery Trajectories.

Addresses Item 3 of `sakae_clean_v5`:
  - Expands v4's real-compiler-verified clean greenfield workspaces (`40 -> 52` train, `10 -> 12` valid)
    and recovery pool (`10 -> 25` train, `5 -> 8` valid) so greenfield SFT volume restores from
    `130 -> 254` rows (`~9.5%` of corpus, `<= 6x` per skeleton, `0.0%` train-valid clones `>= 0.70` Jaccard).
  - Adds real compiler-executed recovery trajectories specifically fixing:
      * `E0433: serde_json` (moving `serde_json` to `[dependencies]`)
      * `E0433: tower` / `dev-dependencies cannot be optional` (keeping
        `tower = { version = "0.5.3", features = ["util"] }` in `[dev-dependencies]`, never `optional = true`)
      * Avoiding identical consecutive `write_file` overwrites (run compiler after edit, inspect stderr,
        surgical `edit_file`, re-verify green).
  - Preserves 100% real-compiled `api/src/lib.rs` + `web/src/app.html` (`%sveltekit.head%`/`%sveltekit.body%`)
    + `pnpm@12.28.0` + `typescript@7.1.1-rc` + `vite-plus@1.10.0`.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v4_greenfield as gf_v4  # noqa: E402

WorkspaceSpec = gf_v4.WorkspaceSpec
RecoverySpec = gf_v4.RecoverySpec
FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
forge_acp_system_prompt = gen_v1.forge_acp_system_prompt
_tc = gen_v1._tc
_numbered = gen_v1._numbered

V5_TOOLCHAIN_DIR = Path("/tmp/sakae_clean_v5_toolchain")
V5_CACHE_PATH = V5_TOOLCHAIN_DIR / "greenfield_compile_cache.json"

# 12 NEW distinct train clean workspaces (gf_tr_41 .. gf_tr_52) -> 52 total train workspaces
EXTRA_TRAIN_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = (
    WorkspaceSpec("gf_tr_41", "train", "Pump House Logs", "pump-house", "pump_house_api", "/api/pumps", "PumpCycle", "impeller", "flow_lpm", "primed", "summary", 10, 4000, "queue", 205, "PUMP-W2", 340, "Pump House Logs"),
    WorkspaceSpec("gf_tr_42", "train", "Foundry Melt Desk", "foundry-melt", "foundry_melt_api", "/api/melts", "MeltBatch", "alloy_ref", "temp_k", "skimmed", "health", 600, 1900, "table", 22, "ALLOY-6061", 940, "Foundry Melt Desk"),
    WorkspaceSpec("gf_tr_43", "train", "Tunnel Vent Array", "tunnel-vent", "tunnel_vent_api", "/api/vents", "VentFan", "portal_id", "cfm", None, "summary", 100, 50000, "cards", 188, "PORTAL-N4", 8200, "Tunnel Vent Array"),
    WorkspaceSpec("gf_tr_44", "train", "Barge Lock Queue", "barge-locks", "barge_locks_api", "/api/locks", "LockPass", "tow_name", "tonnage", "escorted", "health", 50, 12000, "metrics", 232, "TOW-DELTA", 1800, "Barge Lock Queue"),
    WorkspaceSpec("gf_tr_45", "train", "Battery Rack BMS", "battery-bms", "battery_bms_api", "/api/racks", "RackCell", "string_tag", "volts_mv", "balanced", "summary", 2800, 4300, "form_list", 142, "STR-08A", 3650, "Battery Rack BMS"),
    WorkspaceSpec("gf_tr_46", "train", "Cleanroom HEPA Log", "cleanroom-hepa", "cleanroom_hepa_api", "/api/filters", "HepaCheck", "bay_code", "pa_drop", None, "health", 5, 600, "filter_board", 168, "ISO5-B2", 115, "Cleanroom HEPA Log"),
    WorkspaceSpec("gf_tr_47", "train", "Tram Depot Bays", "tram-depot", "tram_depot_api", "/api/trams", "TramBay", "car_num", "km_due", "washed", "by_index", 10, 25000, "split_pane", 312, "TRAM-214", 4200, "Tram Depot Bays"),
    WorkspaceSpec("gf_tr_48", "train", "Geothermal Well", "geo-wells", "geo_wells_api", "/api/wells", "WellSample", "bore_tag", "bar_psi", "throttled", "summary", 20, 2200, "compact_log", 44, "WELL-G9", 680, "Geothermal Well Log"),
    WorkspaceSpec("gf_tr_49", "train", "Harbor Pilot Desk", "harbor-pilot", "harbor_pilot_api", "/api/pilots", "PilotAssign", "ship_imo", "knots", None, "health", 2, 28, "queue", 218, "IMO-9412", 11, "Harbor Pilot Desk"),
    WorkspaceSpec("gf_tr_50", "train", "Brewery Mash Log", "brewery-mash", "brewery_mash_api", "/api/mashes", "MashStep", "tun_name", "plato_x10", "vorlauf", "count", 50, 280, "table", 68, "TUN-03", 145, "Brewery Mash Log"),
    WorkspaceSpec("gf_tr_51", "train", "Compost Turn Desk", "compost-turns", "compost_turns_api", "/api/windrows", "WindrowLog", "row_code", "core_c", "aerated", "summary", 20, 85, "cards", 112, "ROW-E7", 58, "Compost Turn Desk"),
    WorkspaceSpec("gf_tr_52", "train", "Relay Tower Links", "relay-towers", "relay_towers_api", "/api/towers", "TowerHop", "mast_id", "snr_db", None, "health", 1, 60, "metrics", 258, "MAST-R5", 29, "Relay Tower Links"),
)

# 2 NEW template-disjoint valid clean workspaces (gf_va_11 .. gf_va_12) -> 12 total valid workspaces
EXTRA_VALID_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = (
    WorkspaceSpec("gf_va_11", "valid", "Glacier Stake Log", "glacier-stakes", "glacier_stakes_api", "/api/stakes", "StakeMark", "transect", "melt_mm", "flagged", "summary", 1, 5000, "split_pane", 204, "STAKE-N9", 410, "Glacier Stake Monitor"),
    WorkspaceSpec("gf_va_12", "valid", "Tidal Weir Gates", "tidal-weirs", "tidal_weirs_api", "/api/weirs", "WeirGate", "sluice_id", "head_cm", None, "health", 5, 900, "compact_log", 174, "SLUICE-04", 185, "Tidal Weir Monitor"),
)

TRAIN_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = gf_v4.TRAIN_WORKSPACE_SPECS + EXTRA_TRAIN_WORKSPACE_SPECS
VALID_WORKSPACE_SPECS: tuple[WorkspaceSpec, ...] = gf_v4.VALID_WORKSPACE_SPECS + EXTRA_VALID_WORKSPACE_SPECS

# 15 NEW real-compiler-verified train recovery specs (10 from v4 + 15 new = 25 total!)
# Covers:
#   - 5x E0433: serde_json (moving serde_json from [dev-dependencies] or missing -> [dependencies])
#   - 5x E0433: tower / dev-dependencies optional=true (keeping tower util in [dev-dependencies], never optional=true)
#   - 5x surgical post-compile edit-after-stderr (avoiding consecutive identical write_file overwrites)
EXTRA_TRAIN_RECOVERY_SPECS: tuple[RecoverySpec, ...] = (
    # --- 5x E0433: serde_json moved to [dependencies] ---
    RecoverySpec(
        "rec_tr_v5_01_serde_json_e0433",
        "train",
        "rust",
        "gf_tr_41",
        "api/Cargo.toml",
        'serde_json = "1.0.157"\ntokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }',
        'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }',
        "Moved `serde_json = \"1.0.157\"` from `[dev-dependencies]` into `[dependencies]` to resolve `E0433: use of unresolved module or unlinked crate 'serde_json'` in library code.",
    ),
    RecoverySpec(
        "rec_tr_v5_02_serde_json_e0433",
        "train",
        "rust",
        "gf_tr_42",
        "api/Cargo.toml",
        'serde = { version = "1.0.230", features = ["derive"] }\nserde_json = "1.0.157"\n',
        'serde = { version = "1.0.230", features = ["derive"] }\n',
        "Added missing `serde_json = \"1.0.157\"` under `[dependencies]` in `api/Cargo.toml` to resolve `E0433: serde_json`.",
    ),
    RecoverySpec(
        "rec_tr_v5_03_serde_json_e0433",
        "train",
        "rust",
        "gf_tr_43",
        "api/Cargo.toml",
        'serde_json = "1.0.157"\ntokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }',
        'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }',
        "Relocated `serde_json` into `[dependencies]` so `api/src/lib.rs` library handlers resolve `serde_json::Value` and `serde_json::json!` (`E0433`).",
    ),
    RecoverySpec(
        "rec_tr_v5_04_serde_json_e0433",
        "train",
        "rust",
        "gf_tr_44",
        "api/Cargo.toml",
        'serde = { version = "1.0.230", features = ["derive"] }\nserde_json = "1.0.157"\n',
        'serde = { version = "1.0.230", features = ["derive"] }\n',
        "Restored `serde_json = \"1.0.157\"` in `[dependencies]` in `api/Cargo.toml`, fixing `E0433: serde_json`.",
    ),
    RecoverySpec(
        "rec_tr_v5_05_serde_json_e0433",
        "train",
        "rust",
        "gf_tr_45",
        "api/Cargo.toml",
        'serde_json = "1.0.157"\ntokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }',
        'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }',
        "Moved `serde_json` to `[dependencies]` (not `[dev-dependencies]`) so library compilation resolves `serde_json` without `E0433`.",
    ),
    # --- 5x E0433: tower & never optional = true in [dev-dependencies] ---
    RecoverySpec(
        "rec_tr_v5_06_tower_e0433",
        "train",
        "rust",
        "gf_tr_46",
        "api/Cargo.toml",
        '[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }\n',
        "[dev-dependencies]\n",
        "Added `tower = { version = \"0.5.3\", features = [\"util\"] }` to `[dev-dependencies]` to fix `E0433` on `use tower::ServiceExt;` in unit tests.",
    ),
    RecoverySpec(
        "rec_tr_v5_07_tower_e0433",
        "train",
        "rust",
        "gf_tr_47",
        "api/Cargo.toml",
        '[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }\n',
        "[dev-dependencies]\n",
        "Declared `tower = { version = \"0.5.3\", features = [\"util\"] }` in `[dev-dependencies]` (never `optional = true`) so `oneshot` tests compile cleanly.",
    ),
    RecoverySpec(
        "rec_tr_v5_08_tower_optional_err",
        "train",
        "rust",
        "gf_tr_48",
        "api/Cargo.toml",
        'tower = { version = "0.5.3", features = ["util"] }',
        'tower = { version = "0.5.3", features = ["util"], optional = true }',
        "Removed illegal `optional = true` from `tower` under `[dev-dependencies]` in `api/Cargo.toml`.",
    ),
    RecoverySpec(
        "rec_tr_v5_09_tower_optional_err",
        "train",
        "rust",
        "gf_tr_49",
        "api/Cargo.toml",
        'tower = { version = "0.5.3", features = ["util"] }',
        'tower = { version = "0.5.3", features = ["util"], optional = true }',
        "Kept `tower = { version = \"0.5.3\", features = [\"util\"] }` in `[dev-dependencies]` without `optional = true`.",
    ),
    RecoverySpec(
        "rec_tr_v5_10_tower_e0433",
        "train",
        "rust",
        "gf_tr_50",
        "api/Cargo.toml",
        '[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }\n',
        "[dev-dependencies]\n",
        "Added `tower = { version = \"0.5.3\", features = [\"util\"] }` under `[dev-dependencies]` (never `optional = true`) so `tower::ServiceExt::oneshot` resolves cleanly.",
    ),
    # --- 5x Surgical edit-after-stderr (explicitly avoiding consecutive write_file overwrites) ---
    RecoverySpec(
        "rec_tr_v5_11_surgical_rust_unused",
        "train",
        "rust",
        "gf_tr_51",
        "api/src/lib.rs",
        "routing::get};",
        "routing::{get, put}};",
        "Applied a single surgical `edit_file` removing unused `put` import from `api/src/lib.rs` instead of re-writing the entire file.",
    ),
    RecoverySpec(
        "rec_tr_v5_12_surgical_rust_status",
        "train",
        "rust",
        "gf_tr_52",
        "api/src/lib.rs",
        "Ok((StatusCode::CREATED, Json(guard.len())))",
        "Ok((StatusCode::ACCEPTED, Json(guard.len())))",
        "Surgically edited POST status from `ACCEPTED` (202) to `CREATED` (201) after inspecting `cargo test` stderr.",
    ),
    RecoverySpec(
        "rec_tr_v5_13_surgical_svelte_rune_imp",
        "train",
        "web",
        "gf_tr_41",
        "web/src/routes/+page.svelte",
        'let label = $state("");',
        'import { $state, $derived } from "svelte";\n  let label = $state("");',
        "Surgically removed invalid `import { $state, $derived } from \"svelte\"` via `edit_file` after inspecting `vp build` stderr.",
    ),
    RecoverySpec(
        "rec_tr_v5_14_surgical_svelte_dollar",
        "train",
        "web",
        "gf_tr_42",
        "web/src/routes/+page.svelte",
        'let search = $state("");',
        'const $search = $state("");',
        "Surgically renamed illegal `$search` binding to `let search = $state(\"\");` using `edit_file` without overwriting the file.",
    ),
    RecoverySpec(
        "rec_tr_v5_15_surgical_ts_vite",
        "train",
        "web",
        "gf_tr_43",
        "web/vite.config.ts",
        'import { defineConfig } from "vite-plus";',
        'import { defineConfig } from "vite-plus";\nconst badRetries: number = "three";',
        "Surgically deleted TS2322 type mismatch from `web/vite.config.ts` using `edit_file` after inspecting `tsc --noEmit` stderr.",
    ),
)

# 3 NEW disjoint valid recovery specs (5 from v4 + 3 new = 8 total valid recovery specs!)
EXTRA_VALID_RECOVERY_SPECS: tuple[RecoverySpec, ...] = (
    RecoverySpec(
        "rec_va_v5_01_serde_json_e0433",
        "valid",
        "rust",
        "gf_va_11",
        "api/Cargo.toml",
        'serde_json = "1.0.157"\ntokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }',
        'tokio = { version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }',
        "Moved `serde_json = \"1.0.157\"` from `[dev-dependencies]` to `[dependencies]` resolving `E0433: serde_json`.",
    ),
    RecoverySpec(
        "rec_va_v5_02_tower_optional_err",
        "valid",
        "rust",
        "gf_va_12",
        "api/Cargo.toml",
        'tower = { version = "0.5.3", features = ["util"] }',
        'tower = { version = "0.5.3", features = ["util"], optional = true }',
        "Removed illegal `optional = true` from `tower` in `[dev-dependencies]` in `api/Cargo.toml`.",
    ),
    RecoverySpec(
        "rec_va_v5_03_tower_e0433",
        "valid",
        "rust",
        "gf_va_10",
        "api/Cargo.toml",
        '[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }\n',
        "[dev-dependencies]\n",
        "Restored `tower = { version = \"0.5.3\", features = [\"util\"] }` in `[dev-dependencies]` to fix `E0433` on `tower::ServiceExt`.",
    ),
)

TRAIN_RECOVERY_SPECS: tuple[RecoverySpec, ...] = gf_v4.TRAIN_RECOVERY_SPECS + EXTRA_TRAIN_RECOVERY_SPECS
VALID_RECOVERY_SPECS: tuple[RecoverySpec, ...] = gf_v4.VALID_RECOVERY_SPECS + EXTRA_VALID_RECOVERY_SPECS


def compile_all_greenfield_workspaces_v5(*, max_workers: int = 4) -> dict[str, Any]:
    """Compile ALL 64 clean workspaces + 33 recovery scenarios offline (reusing v4 SHA-256 cache)."""
    V5_TOOLCHAIN_DIR.mkdir(parents=True, exist_ok=True)
    gf_v4.V4_TOOLCHAIN_DIR.mkdir(parents=True, exist_ok=True)
    gf_v4.V4_WORKSPACES_DIR.mkdir(parents=True, exist_ok=True)

    # Load existing v5 cache, seeded from v4 cache so already-compiled v4 workspaces are instant!
    cache: dict[str, Any] = {"clean": {}, "recovery": {}}
    for cpath in (gf_v4.V4_CACHE_PATH, V5_CACHE_PATH):
        if cpath.is_file():
            try:
                loaded = json.loads(cpath.read_text(encoding="utf-8"))
                cache["clean"].update(loaded.get("clean") or {})
                cache["recovery"].update(loaded.get("recovery") or {})
            except Exception:
                pass

    all_clean = list(TRAIN_WORKSPACE_SPECS) + list(VALID_WORKSPACE_SPECS)
    spec_by_id = {s.spec_id: s for s in all_clean}
    clean_receipts: dict[str, Any] = {}

    first_spec = all_clean[0]
    first_files = gf_v4._workspace_files(first_spec)
    first_sha = gf_v4._files_sha256(first_files)
    cached_first = (cache.get("clean") or {}).get(first_spec.spec_id)
    if (
        cached_first
        and cached_first.get("files_sha256") == first_sha
        and cached_first.get("cache_schema") == gf_v4.V4_CACHE_SCHEMA
        and cached_first.get("passed")
    ):
        clean_receipts[first_spec.spec_id] = cached_first
    else:
        print(f"[greenfield_v5] Compiling seed workspace {first_spec.spec_id}...", flush=True)
        clean_receipts[first_spec.spec_id] = gf_v4._compile_single_workspace(first_spec, first_files)

    to_compile: list[tuple[WorkspaceSpec, dict[str, str]]] = []
    for sp in all_clean[1:]:
        files = gf_v4._workspace_files(sp)
        sha = gf_v4._files_sha256(files)
        cached = (cache.get("clean") or {}).get(sp.spec_id)
        if (
            cached
            and cached.get("files_sha256") == sha
            and cached.get("cache_schema") == gf_v4.V4_CACHE_SCHEMA
            and cached.get("passed")
        ):
            clean_receipts[sp.spec_id] = cached
        else:
            to_compile.append((sp, files))

    if to_compile:
        print(f"[greenfield_v5] Compiling {len(to_compile)} new clean full-stack workspaces (workers={max_workers})...", flush=True)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(gf_v4._compile_single_workspace, sp, fl): sp.spec_id for sp, fl in to_compile}
            done = 0
            for fut in as_completed(futs):
                sid = futs[fut]
                rec = fut.result()
                clean_receipts[sid] = rec
                done += 1
                if not rec["passed"] or done % 5 == 0 or done == len(to_compile):
                    print(f"[greenfield_v5] clean {done}/{len(to_compile)}: {sid} passed={rec['passed']}", flush=True)

    all_rec = list(TRAIN_RECOVERY_SPECS) + list(VALID_RECOVERY_SPECS)
    rec_receipts: dict[str, Any] = {}
    rec_to_compile: list[tuple[RecoverySpec, WorkspaceSpec]] = []
    for rspec in all_rec:
        bsp = spec_by_id[rspec.base_spec_id]
        gfiles = gf_v4._workspace_files(bsp)
        bfiles = dict(gfiles)
        if rspec.broken_search not in gfiles[rspec.target_file]:
            raise RuntimeError(f"RecoverySpec {rspec.rec_id}: broken_search not found in {rspec.target_file}")
        bfiles[rspec.target_file] = gfiles[rspec.target_file].replace(rspec.broken_search, rspec.broken_replace_to_seed, 1)
        sha = gf_v4._files_sha256(bfiles)
        cached = (cache.get("recovery") or {}).get(rspec.rec_id)
        if (
            cached
            and cached.get("files_sha256") == sha
            and cached.get("cache_schema") == gf_v4.V4_REC_CACHE_SCHEMA
            and cached.get("passed")
        ):
            rec_receipts[rspec.rec_id] = cached
        else:
            rec_to_compile.append((rspec, bsp))

    if rec_to_compile:
        print(f"[greenfield_v5] Compiling {len(rec_to_compile)} new real broken->fixed recovery scenarios...", flush=True)
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = {pool.submit(gf_v4._compile_recovery_scenario, rs, bs): rs.rec_id for rs, bs in rec_to_compile}
            for fut in as_completed(futs):
                rid = futs[fut]
                res = fut.result()
                rec_receipts[rid] = res
                print(
                    f"[greenfield_v5] recovery {rid}: before_rc={res['before_exit_code']}, "
                    f"after_rc={res['after_exit_code']}, passed={res['passed']}",
                    flush=True,
                )

    V5_CACHE_PATH.write_text(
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


def generate_pillar5_greenfield_v5(
    split: str,
    compiled_bundle: dict[str, Any],
    *,
    copies_per_clean: int,
    copies_per_recovery: int,
) -> list[dict[str, Any]]:
    """Build v5 real-compiler-verified greenfield & error-recovery SFT rows from verbatim receipts."""
    is_valid = split == "valid"
    specs = VALID_WORKSPACE_SPECS if is_valid else TRAIN_WORKSPACE_SPECS
    recs = VALID_RECOVERY_SPECS if is_valid else TRAIN_RECOVERY_SPECS
    clean_receipts = compiled_bundle["clean_receipts"]
    rec_receipts = compiled_bundle["recovery_receipts"]
    spec_by_id = {s.spec_id: s for s in specs}

    rows: list[dict[str, Any]] = []

    prompt_templates_tr = (
        "Build `{app}` in `{ws}` with stateful Rust 2024 Axum 0.8.9 (`api/`: `GET`/`POST` `{route}`, HTTP 400/201, isolated `#[tokio::test]`, `serde_json` in `[dependencies]`, `tower` in `[dev-dependencies]`) and SvelteKit 3.5.2 + Svelte 5.60.2 + Vite+ 1.10.0 (`web/` incl. `web/src/app.html`), then run full compiler/test/build verification (build {c}).",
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
        files = gf_v4._workspace_files(sp)
        rust_out = f"exit_code: 0\n{rec['cargo_test']['tail']}"
        web_out = f"exit_code: 0\n{rec['vp_check']['tail']}\n{rec['vp_build']['tail']}"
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
                "Write `api/Cargo.toml` (`serde_json` in `[dependencies]`, `tower` util in `[dev-dependencies]` without `optional = true`) and stateful `api/src/lib.rs` with isolated `#[tokio::test]` `oneshot` tests."
                if not is_valid
                else "Author Rust 2024 manifest and `ServiceStore` handler + parallel `oneshot` tests under `api/`."
            )
            r_web = (
                "Write `web/package.json` (`pnpm@12.28.0`, TS 7.1.1-rc, `vite-plus@1.10.0`), `.gitignore`, `tsconfig.json`, `vite.config.ts`, `web/src/app.html`, and Svelte 5.60.2 `+page.svelte`."
                if not is_valid
                else "Generate `web/` frontend files including `web/src/app.html` (`%sveltekit.body%`), Vite+ config, and Svelte 5.60.2 runes page."
            )
            r_ver = (
                "Run real Rust (`cd api && ...`) and Web (`cd web && ...`) verification commands directly after authoring files (avoiding redundant `write_file` overwrites)."
                if not is_valid
                else "Execute Rust clippy/test and pnpm/Vite+/tsc/build checks inside `api/` and `web/`."
            )
            fin_prose = (
                f"Built `{sp.app_name}` in `{ws_dir}` with stateful Rust 2024 Axum 0.8.9 (`{sp.route}`, isolated `oneshot` tests) and SvelteKit 3.5.2 + Svelte 5.60.2 (`web/src/app.html`, `vite-plus@1.10.0`). Both `cd api` and `cd web` verification commands exited 0."
                if not is_valid
                else f"Delivered `{sp.app_name}` under `{ws_dir}` (`api/` + `web/` incl. `web/src/app.html`). Verified clippy `-D warnings`, `cargo test`, `pnpm install`, `svelte-kit sync`, `vp check`, `tsc --noEmit`, and `vp build` (`exit_code: 0`)."
            )
            rows.append({
                "id": f"clean_v5_p5_gf_{sp.spec_id}_c{c}",
                "domain": "core_stack",
                "workstream": "clean_v5_pillar5_greenfield",
                "archetype_id": sp.spec_id,
                "mode": "think",
                "task_family_id": f"clean_v5_p5_gf_{split}_{sp.spec_id}_{c}",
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
                            _tc(
                                f"gf_p_{sp.spec_id}_{c}",
                                "propose_plan",
                                {
                                    "title": sp.plan_title,
                                    "summary": f"Stateful Rust 2024 API ({sp.route}) + SvelteKit 3.5.2 / Vite+ 1.10.0 UI.",
                                    "steps": [
                                        {"content": f"Write api/Cargo.toml and api/src/lib.rs ({sp.struct_name})", "priority": "high", "status": "in_progress"},
                                        {"content": "Write web/ SvelteKit 3.5.2 files incl. web/src/app.html", "priority": "high", "status": "pending"},
                                        {"content": "Verify cargo clippy/test and pnpm/vp check/tsc/vp build", "priority": "high", "status": "pending"},
                                    ],
                                },
                            ),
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

    # Real Multi-Turn Error-Recovery trajectories (run_command -> inspect stderr -> read_file -> single surgical edit_file -> re-run -> rc=0)
    rec_prompts_tr = (
        "In `{app}` (`{ws}`), `{cmd}` is failing on `{tf}`. Run the compiler, inspect stderr, read `{tf}`, apply one surgical `edit_file` (do not overwrite the whole file with `write_file`), and confirm `exit_code: 0` (fix {c}).",
        "`{cmd}` fails inside `{ws}` (`{app}`) due to `{tf}`. Reproduce the exact diagnostic, read `{tf}` verbatim, patch only the failing lines via `edit_file`, and re-run to verify green (case {c}).",
        "Debug the compiler failure in `{app}` (`{ws}`): execute `{cmd}`, read `{tf}`, fix the root cause with a targeted `edit_file` instead of repeated `write_file` overwrites, and verify `exit_code: 0` (run {c}).",
    )
    rec_prompts_va = (
        "Workspace `{ws}` (`{app}`) fails `{cmd}` due to `{tf}`. Diagnose from real stderr, apply a targeted `edit_file`, and re-verify green (case {c}).",
        "Investigate failing `{cmd}` in `{ws}` (`{app}`), inspect `{tf}`, repair with one surgical `edit_file`, and verify `exit_code: 0` (eval {c}).",
    )

    for rspec in recs:
        rrec = rec_receipts[rspec.rec_id]
        if not rrec["passed"]:
            raise RuntimeError(f"Refusing to emit unverified recovery scenario {rspec.rec_id}")
        bsp = spec_by_id[rspec.base_spec_id]
        for c in range(copies_per_recovery):
            ws_dir = f"/work/{bsp.pkg_slug}-fix-{c + 1}"
            cmd = rrec["command"]
            pt = (rec_prompts_va if is_valid else rec_prompts_tr)[c % (2 if is_valid else 3)]
            user_q = pt.format(app=bsp.app_name, ws=ws_dir, cmd=cmd, tf=rspec.target_file, c=c + 1)
            r_inspect = (
                f"Observed exit_code {rrec['before_exit_code']} from `{cmd}`. Do NOT blindly re-issue `write_file`; "
                f"read `{rspec.target_file}` verbatim so we can fix the exact failing lines with a single surgical `edit_file`."
                if not is_valid
                else f"Command exited {rrec['before_exit_code']}. Inspect `{rspec.target_file}` before applying a targeted `edit_file`."
            )
            rows.append({
                "id": f"clean_v5_p5_rec_{rspec.rec_id}_c{c}",
                "domain": "core_stack",
                "workstream": "clean_v5_pillar5_greenfield_recovery",
                "archetype_id": rspec.rec_id,
                "mode": "think",
                "task_family_id": f"clean_v5_p5_rec_{split}_{rspec.rec_id}_{c}",
                "tools": FORGE_ACP_TOOLS,
                "messages": [
                    {"role": "system", "content": forge_acp_system_prompt(ws_dir)},
                    {"role": "user", "content": user_q},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Run `{cmd}` first so we inspect the real compiler stderr before editing.",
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
                        "reasoning_content": r_inspect,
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
                        "reasoning_content": f"Apply one surgical `edit_file` (never consecutive full-file `write_file` overwrites): {rrec['summary']}",
                        "content": "",
                        "tool_calls": [
                            _tc(
                                f"rc3_{rspec.rec_id}_{c}",
                                "edit_file",
                                {
                                    "path": rspec.target_file,
                                    "search": rrec["broken_snippet"],
                                    "replace": rrec["fixed_snippet"],
                                },
                            ),
                        ],
                    },
                    {"role": "tool", "tool_call_id": f"rc3_{rspec.rec_id}_{c}", "name": "edit_file", "content": f"OK: edited {rspec.target_file}"},
                    {
                        "role": "assistant",
                        "reasoning_content": f"Re-run `{cmd}` to confirm `exit_code: 0` after the surgical edit.",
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
