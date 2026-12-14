#!/usr/bin/env python3
"""Disjoint domain specifications and audit/honesty catalogs for Sakae Small release_v20.

Strictly disjoint from ALL holdouts and evals:
  - Never overlaps 93187_2 (`transfers`), 53838, truth5 (`TODO.md`, `config.ts`, `src/auth.rs`),
    export smoke (`incidents`, `verify_billing_signature`), greenfield_compile (`sakae_smoke`),
    or any PR/file/symbol in SAB70 (`ship_auditor_bench_v1.jsonl`).
  - Train domains (36) and valid domains (12) are 100% disjoint.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class DomainSpec:
    slug: str            # e.g. "coldchain"
    crate_name: str      # e.g. "coldchain_api"
    app_title: str       # e.g. "Cold-Chain Thermal Ledger"
    entity: str          # PascalCase struct, e.g. "ThermalReading"
    new_entity: str      # e.g. "NewThermalReading"
    plural: str          # route segment, e.g. "readings"
    route_path: str      # e.g. "/api/readings"
    str_field_a: str     # e.g. "sensor_code"
    str_label_a: str     # e.g. "Sensor Code"
    str_sample_a: str    # e.g. "CRYO-401"
    str_field_b: str     # e.g. "depot"
    str_label_b: str     # e.g. "Depot"
    str_sample_b: str    # e.g. "North Vault"
    num_field: str       # e.g. "temp_tenths_c"
    num_label: str       # e.g. "Temp (0.1 C)"
    num_sample: int      # e.g. 42
    num_unit: str        # e.g. "units"
    num_divisor: float   # e.g. 10.0
    num_display_unit: str  # e.g. "C"
    axum_ver: str        # "0.7" or "0.8"
    bg_hex: str
    surface_hex: str
    accent_hex: str
    ink_hex: str
    ws_dir: str          # e.g. "/tmp/ws-coldchain-ops"
    split: str           # "train" or "valid"


TRAIN_DOMAINS: tuple[DomainSpec, ...] = (
    DomainSpec("coldchain", "coldchain_api", "Cold-Chain Thermal Ledger", "ThermalReading", "NewThermalReading", "readings", "/api/readings", "sensor_code", "Sensor Code", "CRYO-401", "depot", "Depot", "North Vault", "millidegrees", "Millidegrees", 2450, "mC", 1000.0, "C", "0.7", "#f4f6f9", "#ffffff", "#0d5c75", "#14222b", "/tmp/ws-coldchain-ops", "train"),
    DomainSpec("harborfreight", "harbor_manifest_api", "Harbor Freight Manifests", "CargoLot", "NewCargoLot", "lots", "/api/lots", "vessel_id", "Vessel ID", "MV-BALTIC-9", "berth", "Berth", "Pier 14 East", "weight_kg", "Weight (kg)", 1840, "kg", 1000.0, "t", "0.8", "#f7f5f0", "#ffffff", "#8b3a1a", "#1e1b18", "/tmp/ws-harbor-cargo", "train"),
    DomainSpec("clinic", "clinic_slot_api", "Outpatient Clinic Scheduler", "ClinicSlot", "NewClinicSlot", "slots", "/api/slots", "clinician", "Clinician", "Dr. Okafor", "room", "Room", "Exam 3B", "duration_mins", "Duration (min)", 30, "min", 60.0, "hr", "0.7", "#f2f7f5", "#ffffff", "#176b53", "#122620", "/tmp/ws-clinic-desk", "train"),
    DomainSpec("microgrid", "microgrid_api", "Microgrid Inverter Log", "InverterPulse", "NewInverterPulse", "pulses", "/api/pulses", "array_tag", "Array Tag", "PV-WEST-07", "feeder", "Feeder", "Busbar B", "watts", "Output (W)", 4250, "W", 1000.0, "kW", "0.8", "#f5f4f8", "#ffffff", "#4c3f91", "#1d1a2e", "/tmp/ws-microgrid-hub", "train"),
    DomainSpec("archive", "archive_loan_api", "University Archive Loans", "FolioLoan", "NewFolioLoan", "loans", "/api/loans", "call_number", "Call Number", "QA76.73.R8", "patron", "Patron", "M. Lindqvist", "loan_days", "Loan Days", 14, "d", 7.0, "wk", "0.7", "#faf6ef", "#fffdf9", "#7a4b1f", "#261d14", "/tmp/ws-archive-desk", "train"),
    DomainSpec("agdrone", "agdrone_api", "Agronomy Drone Sorties", "SortieLog", "NewSortieLog", "sorties", "/api/sorties", "airframe", "Airframe", "HEX-19", "parcel", "Parcel", "Orchard Block 4", "hectares_tenths", "Area (0.1 ha)", 65, "dha", 10.0, "ha", "0.8", "#f3f6f1", "#ffffff", "#3a6b2c", "#182414", "/tmp/ws-agdrone-pad", "train"),
    DomainSpec("bakery", "bakery_batch_api", "Artisan Bakery Batches", "DoughBatch", "NewDoughBatch", "batches", "/api/batches", "flour_blend", "Flour Blend", "Red Fife 70", "baker", "Baker", "S. Alvarez", "loaves", "Loaf Count", 48, "loaves", 12.0, "doz", "0.7", "#fbf7f2", "#ffffff", "#9c4a1a", "#2b1d14", "/tmp/ws-bakery-oven", "train"),
    DomainSpec("commuterrail", "rail_signal_api", "Commuter Rail Signals", "SignalCheck", "NewSignalCheck", "checks", "/api/checks", "corridor", "Corridor", "Line-4 North", "interlocking", "Interlocking", "Junction 12", "latency_ms", "Latency (ms)", 145, "ms", 1000.0, "s", "0.8", "#f1f4f8", "#ffffff", "#1e4b8a", "#111e30", "/tmp/ws-rail-dispatch", "train"),
    DomainSpec("watersample", "water_lab_api", "Municipal Water Samples", "WaterSample", "NewWaterSample", "samples", "/api/samples", "intake_site", "Intake Site", "Reservoir Gate 2", "analyst", "Analyst", "K. Patel", "turbidity_milli", "Turbidity (mNTU)", 320, "mNTU", 1000.0, "NTU", "0.7", "#eff6f8", "#ffffff", "#0b6a82", "#10272e", "/tmp/ws-water-qa", "train"),
    DomainSpec("gallery", "conservation_api", "Gallery Conservation Log", "ArtifactNote", "NewArtifactNote", "artifacts", "/api/artifacts", "catalog_ref", "Catalog Ref", "INV-1894-C", "wing", "Wing", "East Rotunda", "humidity_pct", "Humidity (%)", 47, "%", 1.0, "%RH", "0.8", "#f6f3f1", "#ffffff", "#6e3552", "#26161f", "/tmp/ws-gallery-care", "train"),
    DomainSpec("ebusdepot", "depot_charge_api", "Electric Bus Depot Charges", "ChargeSession", "NewChargeSession", "sessions", "/api/sessions", "coach_no", "Coach No", "BUS-812", "bay", "Bay", "Charger 06", "wh_delivered", "Energy (Wh)", 84500, "Wh", 1000.0, "kWh", "0.7", "#f2f5f3", "#ffffff", "#1f6e43", "#14261c", "/tmp/ws-ebus-yard", "train"),
    DomainSpec("coastalbeacon", "beacon_ping_api", "Coastal Marine Beacons", "BeaconPing", "NewBeaconPing", "pings", "/api/pings", "station_id", "Station ID", "BUOY-NE-04", "sector", "Sector", "Shoal Channel", "battery_mv", "Battery (mV)", 12650, "mV", 1000.0, "V", "0.8", "#eef3f7", "#ffffff", "#1b557a", "#12212c", "/tmp/ws-beacon-watch", "train"),
    DomainSpec("hydroponics", "hydro_zone_api", "Hydroponic Zone Monitor", "ZoneReading", "NewZoneReading", "zones", "/api/zones", "cultivar", "Cultivar", "Genovese Basil", "rack", "Rack", "Tower C2", "ec_micro", "EC (uS/cm)", 1650, "uS", 1000.0, "mS/cm", "0.7", "#f2f7f2", "#ffffff", "#2c7338", "#152618", "/tmp/ws-hydro-bay", "train"),
    DomainSpec("mastering", "studio_queue_api", "Audio Mastering Queue", "MasterJob", "NewMasterJob", "jobs", "/api/jobs", "show_slug", "Show Slug", "deep-systems-42", "engineer", "Engineer", "T. Nakamura", "duration_secs", "Length (sec)", 2640, "s", 60.0, "min", "0.8", "#f4f2f7", "#ffffff", "#5a388c", "#1f152e", "/tmp/ws-studio-rack", "train"),
    DomainSpec("sawmill", "kiln_timber_api", "Sawmill Kiln Batches", "TimberLot", "NewTimberLot", "timbers", "/api/timbers", "species", "Species", "White Oak", "chamber", "Chamber", "Kiln 03", "board_feet", "Board Feet", 1250, "bf", 1000.0, "MBF", "0.7", "#f8f4ee", "#ffffff", "#855220", "#291c0f", "/tmp/ws-sawmill-kiln", "train"),
    DomainSpec("ferryops", "ferry_sched_api", "Island Ferry Crossings", "FerryTrip", "NewFerryTrip", "crossings", "/api/crossings", "route_code", "Route Code", "ISL-SOUTH", "vessel", "Vessel", "MV Heron", "vehicles", "Vehicles", 54, "veh", 1.0, "cars", "0.8", "#eff5f8", "#ffffff", "#135d8a", "#10212e", "/tmp/ws-ferry-pier", "train"),
    DomainSpec("seismic", "borehole_api", "Borehole Seismic Events", "TremorEvent", "NewTremorEvent", "events", "/api/events", "probe_name", "Probe Name", "BORE-11A", "fault_zone", "Fault Zone", "Ridge Sector", "peak_um", "Peak (um/s)", 890, "um/s", 1000.0, "mm/s", "0.7", "#f5f4f2", "#ffffff", "#8a4218", "#241812", "/tmp/ws-seismic-net", "train"),
    DomainSpec("brewery", "cellar_grav_api", "Cellar Gravity Readings", "GravityLog", "NewGravityLog", "gravities", "/api/gravities", "brew_code", "Brew Code", "PILS-2026-8", "tank", "Tank", "FV-09", "plato_tenths", "Plato (0.1 P)", 118, "dP", 10.0, "P", "0.8", "#faf5ec", "#ffffff", "#8c5b14", "#291e0d", "/tmp/ws-brewery-cellar", "train"),
    DomainSpec("lockers", "parcel_locker_api", "Parcel Locker Pickups", "LockerHold", "NewLockerHold", "holds", "/api/holds", "carrier", "Carrier", "NordPost", "kiosk", "Kiosk", "Lobby West", "mass_grams", "Mass (g)", 1420, "g", 1000.0, "kg", "0.7", "#f3f5f8", "#ffffff", "#2b528c", "#141f30", "/tmp/ws-locker-hub", "train"),
    DomainSpec("windfarm", "turbine_vib_api", "Offshore Turbine Logs", "NacelleCheck", "NewNacelleCheck", "turbines", "/api/turbines", "tower_id", "Tower ID", "WTG-22", "cluster", "Cluster", "Dogger North", "rpm_tenths", "RPM (0.1)", 134, "drpm", 10.0, "rpm", "0.8", "#eef5f7", "#ffffff", "#0f687a", "#112429", "/tmp/ws-wind-ops", "train"),
    DomainSpec("stagebox", "stage_seat_api", "Community Stage Holds", "SeatHold", "NewSeatHold", "reservations", "/api/reservations", "show_title", "Show Title", "Glass Quartet", "section", "Section", "Balcony Left", "seat_count", "Seats", 4, "seats", 1.0, "seats", "0.7", "#f7f2f5", "#ffffff", "#802b54", "#29131e", "/tmp/ws-stage-box", "train"),
    DomainSpec("biobank", "specimen_api", "Biobank Custody Log", "SpecimenTube", "NewSpecimenTube", "specimens", "/api/specimens", "barcode", "Barcode", "BIO-90412", "freezer", "Freezer", "LN2-Rack-5", "volume_ul", "Volume (uL)", 750, "uL", 1000.0, "mL", "0.8", "#f0f7f6", "#ffffff", "#146e66", "#102624", "/tmp/ws-biobank-lab", "train"),
    DomainSpec("bikedock", "ebike_dock_api", "Metro E-Bike Docks", "DockSnapshot", "NewDockSnapshot", "docks", "/api/docks", "station_code", "Station Code", "DOCK-108", "district", "District", "Riverfront", "charged_bikes", "Charged Bikes", 16, "bikes", 1.0, "bikes", "0.7", "#f2f7f3", "#ffffff", "#1d7349", "#12261c", "/tmp/ws-bikedock-ops", "train"),
    DomainSpec("roastery", "roast_curve_api", "Micro-Roastery Curves", "RoastDrop", "NewRoastDrop", "roasts", "/api/roasts", "origin_lot", "Origin Lot", "Huila Pink Bourbon", "roaster", "Roaster", "Drum 15kg", "green_grams", "Charge (g)", 12000, "g", 1000.0, "kg", "0.8", "#f9f4ef", "#ffffff", "#78411e", "#261810", "/tmp/ws-roastery-bar", "train"),
    DomainSpec("bridgespan", "span_strain_api", "Suspension Span Strain", "StrainGauge", "NewStrainGauge", "gauges", "/api/gauges", "cable_tag", "Cable Tag", "SUSP-E14", "deck_bay", "Deck Bay", "Midspan 3", "microstrain", "Microstrain", 412, "ue", 1000.0, "me", "0.7", "#f2f4f7", "#ffffff", "#304f7d", "#151f2e", "/tmp/ws-bridge-mon", "train"),
    DomainSpec("vineyard", "harvest_crate_api", "Vineyard Harvest Tally", "CrateTally", "NewCrateTally", "crates", "/api/crates", "varietal", "Varietal", "Pinot Noir", "block", "Block", "South Slope", "brix_tenths", "Brix (0.1)", 236, "dBx", 10.0, "Bx", "0.8", "#f7f3f5", "#ffffff", "#6b294c", "#24131c", "/tmp/ws-vineyard-pad", "train"),
    DomainSpec("plotter", "plotter_job_api", "Architectural Plot Queue", "PlotTicket", "NewPlotTicket", "plots", "/api/plots", "project_no", "Project No", "ARC-2026-19", "media_roll", "Media Roll", "Bond 36in", "sheet_count", "Sheets", 18, "sheets", 1.0, "sheets", "0.7", "#f4f5f6", "#ffffff", "#2f576e", "#162128", "/tmp/ws-plotter-room", "train"),
    DomainSpec("marina", "marina_slip_api", "Marina Slip Assignments", "SlipBooking", "NewSlipBooking", "slips", "/api/slips", "boat_name", "Boat Name", "SV Kestrel", "dock_arm", "Dock Arm", "Float D", "length_dm", "LOA (dm)", 115, "dm", 10.0, "m", "0.8", "#eef4f8", "#ffffff", "#155a85", "#10222e", "/tmp/ws-marina-office", "train"),
    DomainSpec("tunnelfan", "tunnel_vent_api", "Highway Tunnel Ventilation", "FanTelemetry", "NewFanTelemetry", "fans", "/api/fans", "bore_tube", "Bore Tube", "Westbound-A", "jet_unit", "Jet Unit", "JF-07", "airflow_m3s", "Airflow (m3/s)", 145, "m3/s", 1.0, "m3/s", "0.7", "#f2f4f5", "#ffffff", "#3b586e", "#172128", "/tmp/ws-tunnel-ctrl", "train"),
    DomainSpec("apiary", "apiary_hive_api", "Apiary Hive Telemetry", "HiveSample", "NewHiveSample", "hives", "/api/hives", "yard_name", "Yard Name", "Meadow Ridge", "hive_no", "Hive No", "HIVE-12", "weight_grams", "Weight (g)", 36400, "g", 1000.0, "kg", "0.8", "#faf7ee", "#ffffff", "#8f6311", "#2b200b", "/tmp/ws-apiary-log", "train"),
    DomainSpec("skilift", "chairlift_api", "Alpine Chairlift Checks", "WindCheck", "NewWindCheck", "windchecks", "/api/windchecks", "lift_name", "Lift Name", "Summit Quad", "tower_no", "Tower No", "Tower 11", "gust_tenths_ms", "Gust (0.1 m/s)", 84, "dms", 10.0, "m/s", "0.7", "#eff5fa", "#ffffff", "#1c548a", "#112030", "/tmp/ws-skilift-ops", "train"),
    DomainSpec("seedvault", "seed_germ_api", "Botanical Seed Vault", "SeedLot", "NewSeedLot", "seedlots", "/api/seedlots", "taxon", "Taxon", "Pinus sylvestris", "drawer", "Drawer", "Cryo-B4", "viable_count", "Viable Seeds", 920, "seeds", 100.0, "x100", "0.8", "#f2f7f1", "#ffffff", "#2f6e33", "#152616", "/tmp/ws-seedvault-db", "train"),
    DomainSpec("ceramics", "kiln_fire_api", "Ceramics Kiln Schedules", "FiringRun", "NewFiringRun", "firings", "/api/firings", "clay_body", "Clay Body", "Porcelain B-Mix", "kiln_id", "Kiln ID", "Skutt-1027", "cone_temp_c", "Peak Temp (C)", 1222, "C", 1.0, "C", "0.7", "#f8f3ef", "#ffffff", "#8f4222", "#291811", "/tmp/ws-ceramics-kiln", "train"),
    DomainSpec("observatory", "dome_target_api", "Observatory Target Queue", "SkyTarget", "NewSkyTarget", "targets", "/api/targets", "catalog_id", "Catalog ID", "NGC-6992", "instrument", "Instrument", "Spectro-II", "exposure_secs", "Exposure (s)", 900, "s", 60.0, "min", "0.8", "#f1f2f8", "#ffffff", "#3c438f", "#15172e", "/tmp/ws-dome-queue", "train"),
    DomainSpec("sterilizer", "linen_cycle_api", "Hospital Sterilizer Runs", "CycleRecord", "NewCycleRecord", "cycles", "/api/cycles", "autoclave", "Autoclave", "STERI-04", "ward", "Ward", "Surgical West", "hold_secs", "Hold Time (s)", 480, "s", 60.0, "min", "0.7", "#f0f6f7", "#ffffff", "#136675", "#102429", "/tmp/ws-sterilizer-qa", "train"),
    DomainSpec("escalator", "station_esc_api", "Transit Escalator Audits", "UnitAudit", "NewUnitAudit", "audits", "/api/audits", "station", "Station", "Central Plaza", "unit_code", "Unit Code", "ESC-2B", "step_cycles", "Step Cycles", 4200, "cyc", 1000.0, "kcyc", "0.8", "#f3f4f7", "#ffffff", "#2d4e80", "#141d2b", "/tmp/ws-transit-esc", "train"),
)

VALID_DOMAINS: tuple[DomainSpec, ...] = (
    DomainSpec("foundry", "foundry_heat_api", "Metal Foundry Heats", "CrucibleHeat", "NewCrucibleHeat", "heats", "/api/heats", "alloy_grade", "Alloy Grade", "Bronze C932", "furnace", "Furnace", "Induction 2", "pour_kg", "Pour Mass (kg)", 340, "kg", 1000.0, "t", "0.7", "#f8f4f0", "#ffffff", "#8c3d19", "#291810", "/tmp/ws-foundry-melt", "valid"),
    DomainSpec("glacier", "glacier_stake_api", "Alpine Glacier Stakes", "AblationLog", "NewAblationLog", "stakes", "/api/stakes", "transect", "Transect", "Aletsch Mid", "stake_id", "Stake ID", "STK-07", "melt_mm", "Melt (mm)", 185, "mm", 10.0, "cm", "0.8", "#eef5fa", "#ffffff", "#1a5b8c", "#10212e", "/tmp/ws-glacier-field", "valid"),
    DomainSpec("cacao", "cacao_ferment_api", "Cacao Fermentation Boxes", "FermentTurn", "NewFermentTurn", "ferments", "/api/ferments", "estate", "Estate", "Finca Verde", "box_no", "Box No", "Cedar-05", "mass_kg", "Bean Mass (kg)", 210, "kg", 1.0, "kg", "0.7", "#f8f4ee", "#ffffff", "#73421a", "#26180d", "/tmp/ws-cacao-barn", "valid"),
    DomainSpec("canallock", "canal_lock_api", "Inland Canal Lock Cycles", "LockCycle", "NewLockCycle", "lockcycles", "/api/lockcycles", "chamber", "Chamber", "Lock 08 South", "barge", "Barge", "MV Rhine Star", "lift_cm", "Lift (cm)", 420, "cm", 100.0, "m", "0.8", "#eff5f7", "#ffffff", "#145d78", "#102229", "/tmp/ws-canal-gate", "valid"),
    DomainSpec("sonarbuoy", "sonar_buoy_api", "Oceanographic Drift Buoys", "BuoyReport", "NewBuoyReport", "buoys", "/api/buoys", "drifter_id", "Drifter ID", "ARGO-774", "basin", "Basin", "Labrador Sea", "depth_dm", "Depth (dm)", 2500, "dm", 10.0, "m", "0.7", "#eef4f8", "#ffffff", "#155482", "#10202e", "/tmp/ws-sonar-buoy", "valid"),
    DomainSpec("quarry", "quarry_blast_api", "Aggregate Quarry Clearances", "BlastPermit", "NewBlastPermit", "blasts", "/api/blasts", "bench_id", "Bench ID", "Bench 4 North", "supervisor", "Supervisor", "R. Kowalski", "charge_kg", "Charge (kg)", 160, "kg", 1.0, "kg", "0.8", "#f6f4f0", "#ffffff", "#7a4e1d", "#261c10", "/tmp/ws-quarry-ops", "valid"),
    DomainSpec("hangar", "hangar_check_api", "Regional Hangar Pre-Flight", "PreflightLog", "NewPreflightLog", "preflights", "/api/preflights", "tail_no", "Tail No", "N482KQ", "bay", "Bay", "Hangar C", "fuel_liters", "Fuel (L)", 640, "L", 1.0, "L", "0.7", "#f1f4f8", "#ffffff", "#204e85", "#121e2e", "/tmp/ws-hangar-line", "valid"),
    DomainSpec("coralreef", "reef_survey_api", "Reef Quadrat Surveys", "QuadratCount", "NewQuadratCount", "quadrats", "/api/quadrats", "reef_site", "Reef Site", "Lizard Patch 3", "diver", "Diver", "E. Morales", "colonies", "Colonies", 34, "col", 1.0, "col", "0.8", "#eff7f6", "#ffffff", "#126e68", "#102624", "/tmp/ws-reef-dive", "valid"),
    DomainSpec("opticsoven", "glass_anneal_api", "Optical Glass Annealing", "AnnealBatch", "NewAnnealBatch", "anneals", "/api/anneals", "glass_code", "Glass Code", "BK7-Mirror", "oven_no", "Oven No", "Lehr-02", "soak_mins", "Soak (min)", 240, "min", 60.0, "hr", "0.7", "#f5f3f8", "#ffffff", "#523b8a", "#1b152b", "/tmp/ws-optics-lehr", "valid"),
    DomainSpec("grainelev", "silo_grain_api", "Grain Silo Moisture Logs", "SiloReading", "NewSiloReading", "silos", "/api/silos", "crop_type", "Crop Type", "Hard Red Wheat", "bin_id", "Bin ID", "Silo B-11", "moisture_bps", "Moisture (0.01%)", 1280, "bps", 100.0, "%", "0.8", "#faf6ee", "#ffffff", "#855d17", "#291f0d", "/tmp/ws-silo-grain", "valid"),
    DomainSpec("repeater", "repeater_pwr_api", "Mountain Repeater Logs", "RepeaterStat", "NewRepeaterStat", "repeaters", "/api/repeaters", "peak_site", "Peak Site", "Mount Baldy", "callsign", "Callsign", "W7B-R2", "solar_ma", "Solar (mA)", 3800, "mA", 1000.0, "A", "0.7", "#f2f5f7", "#ffffff", "#255778", "#13212b", "/tmp/ws-repeater-rf", "valid"),
    DomainSpec("tidalgate", "tidal_gate_api", "Estuary Floodgate Logs", "GateReading", "NewGateReading", "gates", "/api/gates", "sluice_id", "Sluice ID", "Gate-East-3", "operator", "Operator", "J. Dekker", "head_cm", "Water Head (cm)", 315, "cm", 100.0, "m", "0.8", "#eef5f7", "#ffffff", "#126175", "#102329", "/tmp/ws-tidal-gate", "valid"),
)

# Exact Principal Architect system prompt used in SAB70 (and varied audit prompts)
PRINCIPAL_ARCHITECT_SYSTEM_PROMPT = (
    "You are a Principal Full-Stack Systems & Frontend Architect writing Google-enterprise production code.\n\n"
    "Core Stack & Non-Negotiable Standards:\n"
    "- Frontend: Svelte 5 Runes ONLY ($state, $derived, $effect, $props, $bindable, {#snippet}, {@render}). "
    "Zero legacy Svelte 4 syntax (never export let, $:, createEventDispatcher, on:click).\n"
    "- Meta-framework & Tooling: SvelteKit + Vite+ 1.0 (vite-plus, vite-plus/test, Oxlint/Oxfmt/Rolldown) + "
    "TypeScript strict mode (zero `any`, zero `@ts-ignore`, zero `@ts-expect-error`, zero non-null shortcuts without guards).\n"
    "- Styling: Pure native CSS ONLY (OKLCH color tokens, :where() resets, CSS Grid + subgrid, clamp() fluid scales, "
    "@starting-style, prefers-reduced-motion). Tailwind CSS is strictly forbidden.\n"
    "- Icons & UI Primitives: phosphor-svelte or bits-ui/runed (never lucide).\n"
    "- Motion & WebGL: SSR-safe GSAP / Lenis / Three.js / OGL / @threlte/core initialized inside $effect with "
    "deterministic cleanup (gsap.context().revert(), lenis.destroy(), ResizeObserver.disconnect(), GPU geometry/material/renderer "
    "disposal, webglcontextlost handling).\n"
    "- Verification & Auditing: Playwright + Chrome DevTools Protocol (CDP) via playwright-core enforcing 0.00px horizontal drift, "
    "CLS/LCP telemetry, computed style checks, and zero console/network errors.\n"
    "- Technical SEO & GEO (Nov 2026): Typed route registry SSOT, dynamic sitemap.xml, RFC 9309 robots.txt with AI grounding "
    "policies, XSS-safe JSON-LD @graph builders, SSR-first semantic HTML, and automated SEO CI tests.\n"
    "- High-Performance Rust Backend: Idiomatic Rust using Axum 0.8, Hyper 1.x, Tokio, Rayon, Serde, rkyv/Bytes zero-copy, "
    "tiered L1 lock-free caches (moka/dashmap/arc-swap) backed by L2 Redis (redis 1.x + deadpool-redis pipelining/Lua/Streams), "
    "tower-http hardening (timeouts, body limits, zstd, sensitive headers), governor rate limiting, RustCrypto security "
    "(secrecy, zeroize, argon2, hmac, sha2, subtle constant-time comparisons), metrics, and tracing. Production code MUST pass "
    "`cargo clippy --lib -- -D warnings -D clippy::unwrap_used -D clippy::expect_used -D clippy::panic` with zero "
    "unwrap/expect/panic, plus passing in-memory `#[cfg(test)]` unit tests.\n"
    "- Zero placeholders: never write TODO, FIXME, or truncated ellipses. Handle real failure modes, cancellation, accessibility, "
    "and security boundaries."
)

# Exact 9-tool Forge ACP schema aligned 1:1 with forge-acp/src/tools.rs and run_sakae_small_full_eval.py
FORGE_ACP_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file inside the workspace with 1-based line numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "start_line": {"type": "integer", "minimum": 1},
                    "end_line": {"type": "integer", "minimum": 1},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace a unique exact substring in a workspace file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "search": {"type": "string"},
                    "replace": {"type": "string"},
                },
                "required": ["path", "search", "replace"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Atomically create or overwrite a file inside the workspace.",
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
            "name": "find_files",
            "description": "List workspace files respecting .gitignore.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 1000},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_files",
            "description": "Search workspace files for a regex or literal pattern.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string"},
                    "path": {"type": "string"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 500},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the workspace directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string"},
                    "timeout_secs": {"type": "integer", "minimum": 1, "maximum": 600},
                    "background": {"type": "boolean"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_browser",
            "description": "Verify a live HTTP/HTTPS URL in headless Chrome via CDP.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "viewport": {"type": "string"},
                    "wait_ms": {"type": "integer", "minimum": 0, "maximum": 15000},
                    "timeout_secs": {"type": "integer", "minimum": 5, "maximum": 120},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_plan",
            "description": "Present a structured implementation plan in the editor UI.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "summary": {"type": "string"},
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "content": {"type": "string"},
                                "priority": {"type": "string", "enum": ["high", "medium", "low"]},
                                "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]},
                            },
                            "required": ["content"],
                        },
                    },
                },
                "required": ["title", "summary", "steps"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_plan",
            "description": "Update task plan entries.",
            "parameters": {
                "type": "object",
                "properties": {
                    "entries": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "content": {"type": "string"},
                                "status": {"type": "string"},
                                "priority": {"type": "string"},
                            },
                            "required": ["content", "status"],
                        },
                    }
                },
                "required": ["entries"],
            },
        },
    },
]


def forge_acp_system_prompt(ws_dir: str) -> str:
    return (
        f"You are Forge ACP, a focused coding assistant operating inside workspace `{ws_dir}`.\n"
        "Available tools: read_file, edit_file, write_file, find_files, grep_files, run_command, "
        "verify_browser, propose_plan, update_plan.\n"
        "Guidelines:\n"
        "- Be direct, concise, and accurate.\n"
        "- Always discover actual project files with `find_files` before reading or editing.\n"
        "- Prefer surgical `edit_file` over full-file rewrites when fixing compiler or test failures.\n"
        "- Verify changes with real commands (`cargo clippy --all-targets -- -D warnings`, `cargo test`, "
        "`pnpm run check`, `pnpm run build`) and report exact observed exit codes."
    )
