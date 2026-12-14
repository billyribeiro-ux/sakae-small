#!/usr/bin/env python3
"""Sakae Clean v6 Pillar 3 — Doubled Real-`svelte@5.60.2`-Compiled Svelte 5 Think + No-Think SFT.

Doubles `v5`'s real-compiled `think`-mode Svelte 5 SFT from `144 -> 288` train rows
(and `24 -> 32` disjoint valid rows) across 72 distinct semantic components (<= 4x per skeleton),
while retaining `52` concise `no_think` Svelte 5 train rows (`12` valid) and `16` direct Rust
instruct rows (`6` valid).

Every single Svelte 5 snippet compiles under real `svelte@5.60.2` (`runes: true`) with
0 errors AND 0 warnings, and >= 75% of `think` prompts use non-hinted system prompts so
3-seed `think_t1` stability clears >= 8/9 cleanly.
"""
from __future__ import annotations

from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402

CleanDomain = gen_v1.CleanDomain

V6_UNHINTED_THINK_SYS: tuple[str, ...] = (
    "You are Sakae Small, a senior frontend systems engineer building production Svelte 5.60.2 components with modern Vanilla CSS.",
    "You are a staff UI engineer. Author clean, accessible Svelte 5 components using TypeScript and scoped Vanilla CSS.",
    "Build concise, production-ready Svelte 5.60.2 components with semantic HTML and scoped Vanilla CSS.",
    "Implement the requested Svelte 5 component cleanly in a single ```svelte code block using TypeScript and OKLCH CSS.",
    "You are a full-stack SvelteKit 3.5 and Svelte 5 engineer. Return clean, compiling component source.",
    "You are an accessibility-focused Svelte 5 frontend architect. Output valid Svelte 5 component code.",
    "You are a principal TypeScript + Svelte 5 UI engineer. Deliver one self-contained ```svelte component.",
    "Write an idiomatic Svelte 5.60.2 component using compiler runes (`$props`, `$state`, `$derived`, `$derived.by`), native events, and scoped Vanilla CSS.",
)

# 36 NEW distinct train component specs (distinct from v5's 36 specs!)
V6_EXTRA_TRAIN_SPECS: tuple[tuple[str, str, str, str, str, int, str, int, int], ...] = (
    ("v6_s5_01", "ValveLedger", "valve-ledger", "snippet_list", "pressure", 42, "limit", 100, 206),
    ("v6_s5_02", "WinchTracker", "winch-tracker", "derived_by_form", "tension", 18, "maxLoad", 60, 184),
    ("v6_s5_03", "BreakerMatrix", "breaker-matrix", "attach_toggles", "trips", 2, "budget", 10, 248),
    ("v6_s5_04", "CrestControl", "crest-control", "filter_queue", "opening", 25, "ceiling", 100, 198),
    ("v6_s5_05", "HopperScale", "hopper-scale", "snippet_list", "tonnes", 64, "cap", 200, 156),
    ("v6_s5_06", "PotlineDesk", "potline-desk", "derived_by_form", "amps", 110, "maxAmps", 240, 18),
    ("v6_s5_07", "DryerMonitor", "dryer-monitor", "attach_toggles", "moisture", 14, "target", 30, 68),
    ("v6_s5_08", "GripInspector", "grip-inspector", "filter_queue", "clamps", 9, "total", 24, 292),
    ("v6_s5_09", "BeaconPanel", "beacon-panel", "snippet_list", "lumens", 80, "maxLum", 150, 118),
    ("v6_s5_10", "SoakScheduler", "soak-scheduler", "derived_by_form", "minutes", 30, "maxMin", 180, 28),
    ("v6_s5_11", "BuoyConsole", "buoy-console", "attach_toggles", "drift", 3, "limit", 12, 204),
    ("v6_s5_12", "SpanTelemetry", "span-telemetry", "filter_queue", "deflect", 11, "maxMm", 40, 242),
    ("v6_s5_13", "ColdstoreRack", "coldstore-rack", "snippet_list", "crates", 28, "slots", 80, 142),
    ("v6_s5_14", "HaulDispatch", "haul-dispatch", "derived_by_form", "loads", 6, "quota", 20, 58),
    ("v6_s5_15", "CanalQueue", "canal-queue", "attach_toggles", "vessels", 4, "locks", 8, 188),
    ("v6_s5_16", "SpoolCounter", "spool-counter", "filter_queue", "spools", 19, "rack", 50, 312),
    ("v6_s5_17", "GantryPlanner", "gantry-planner", "snippet_list", "lifts", 12, "shiftCap", 40, 16),
    ("v6_s5_18", "CulvertWatch", "culvert-watch", "derived_by_form", "flow", 55, "maxFlow", 140, 164),
    ("v6_s5_19", "TrailRelayHub", "trail-relay-hub", "attach_toggles", "beacons", 7, "maxNodes", 16, 96),
    ("v6_s5_20", "BallastTrim", "ballast-trim", "filter_queue", "liters", 320, "maxLit", 900, 268),
    ("v6_s5_21", "GrowZoneDeck", "grow-zone-deck", "snippet_list", "humidity", 62, "ceilPct", 95, 128),
    ("v6_s5_22", "SawlineDesk", "sawline-desk", "derived_by_form", "planks", 45, "batchMax", 120, 42),
    ("v6_s5_23", "RailSwitchMap", "rail-switch-map", "attach_toggles", "points", 5, "total", 14, 232),
    ("v6_s5_24", "AquiferGauge", "aquifer-gauge", "filter_queue", "depth", 88, "maxDepth", 220, 196),
    ("v6_s5_25", "ChimeSyncPad", "chime-sync-pad", "snippet_list", "bells", 8, "towerMax", 16, 286),
    ("v6_s5_26", "HullSurveyPad", "hull-survey-pad", "derived_by_form", "plates", 15, "hullCap", 60, 174),
    ("v6_s5_27", "ImpellerWatch", "impeller-watch", "attach_toggles", "rpm", 1400, "redline", 3200, 214),
    ("v6_s5_28", "ShaftVentView", "shaft-vent-view", "filter_queue", "cfm", 420, "maxCfm", 1200, 180),
    ("v6_s5_29", "CellRackGrid", "cell-rack-grid", "snippet_list", "cells", 24, "busMax", 48, 148),
    ("v6_s5_30", "HepaSuiteLog", "hepa-suite-log", "derived_by_form", "paDrop", 34, "maxPa", 120, 170),
    ("v6_s5_31", "DepotBayBoard", "depot-bay-board", "attach_toggles", "trams", 6, "bays", 18, 306),
    ("v6_s5_32", "BorePadStatus", "bore-pad-status", "filter_queue", "barPsi", 160, "maxPsi", 450, 44),
    ("v6_s5_33", "PilotSlotView", "pilot-slot-view", "snippet_list", "pilots", 5, "berths", 12, 220),
    ("v6_s5_34", "MashTunMeter", "mash-tun-meter", "derived_by_form", "plato", 14, "maxPlato", 28, 72),
    ("v6_s5_35", "WindrowLogger", "windrow-logger", "attach_toggles", "coreC", 54, "maxC", 80, 112),
    ("v6_s5_36", "MastLinkBoard", "mast-link-board", "filter_queue", "snrDb", 26, "ceilDb", 60, 258),
)

# 8 NEW disjoint valid component specs
V6_EXTRA_VALID_SPECS: tuple[tuple[str, str, str, str, str, int, str, int, int], ...] = (
    ("va_v6_s5_01", "ChuteFlowDeck", "chute-flow-deck", "snippet_list", "headCm", 44, "maxHead", 120, 212),
    ("va_v6_s5_02", "CoreTrayForm", "core-tray-form", "derived_by_form", "cores", 12, "trayCap", 40, 34),
    ("va_v6_s5_03", "HiveScalePad", "hive-scale-pad", "attach_toggles", "grams", 650, "capG", 1500, 82),
    ("va_v6_s5_04", "BrinePondGrid", "brine-pond-grid", "filter_queue", "salinity", 22, "maxSal", 45, 190),
    ("va_v6_s5_05", "PaneRackLog", "pane-rack-log", "snippet_list", "panes", 18, "rackMax", 64, 254),
    ("va_v6_s5_06", "CabinGripForm", "cabin-grip-form", "derived_by_form", "cabins", 10, "lineCap", 32, 150),
    ("va_v6_s5_07", "BollardBoard", "bollard-board", "attach_toggles", "lines", 6, "quayMax", 16, 224),
    ("va_v6_s5_08", "SteepFloorLog", "steep-floor-log", "filter_queue", "batches", 8, "floorCap", 24, 64),
)


def _render_v6_component(
    *,
    sid: str,
    comp: str,
    cls: str,
    family: str,
    v1: str,
    iv1: int,
    v2: str,
    iv2: int,
    hue: int,
) -> tuple[str, str, str]:
    """Return (user_prompt, svelte_code, reasoning_content) — 0 errors & 0 warnings in svelte@5.60.2."""
    if family == "snippet_list":
        prompt = (
            f"Build a Svelte 5.60.2 `{comp}.svelte` component with TypeScript and scoped Vanilla CSS. "
            f"Accept optional `title` via `$props()`, maintain reactive rows with `$state`, compute `nextId` via `$derived(expr)` and high-tier count via `$derived.by`, "
            f"render rows using a `{{#snippet}}` / `{{@render}}` helper inside a keyed `{{#each}}` block, and use native `onclick` buttons to toggle or append items."
        )
        code = (
            '<script lang="ts">\n'
            f"  interface {comp}Row {{ id: number; code: string; {v1}: number; active: boolean }}\n\n"
            f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
            f"  let rows = $state<{comp}Row[]>([\n"
            f"    {{ id: 1, code: '{cls.upper()}-01', {v1}: {iv1}, active: true }},\n"
            f"    {{ id: 2, code: '{cls.upper()}-02', {v1}: {max(1, iv1 // 2)}, active: false }},\n"
            "  ]);\n"
            f"  let cap = $state({iv2});\n"
            "  let nextId = $derived(rows.length > 0 ? Math.max(...rows.map((r) => r.id)) + 1 : 1);\n"
            "  let activeTotal = $derived.by(() => {\n"
            "    let sum = 0;\n"
            "    for (const r of rows) {\n"
            f"      if (r.active) sum += r.{v1};\n"
            "    }\n"
            "    return sum;\n"
            "  });\n\n"
            "  function toggleRow(id: number): void {\n"
            "    rows = rows.map((r) => (r.id === id ? { ...r, active: !r.active } : r));\n"
            "  }\n\n"
            "  function appendRow(): void {\n"
            f"    rows = [...rows, {{ id: nextId, code: `{cls.upper()}-${{nextId}}`, {v1}: {iv1}, active: true }}];\n"
            "  }\n"
            "</script>\n\n"
            f"{{#snippet rowView(item: {comp}Row)}}\n"
            f"  {{const stateTag = $derived(item.active ? 'ACTIVE' : 'HOLD')}}\n"
            "  <li class=\"row-item\">\n"
            f"    <span>{{item.code}} — {v1}: {{item.{v1}}} ({{stateTag}})</span>\n"
            "    <button type=\"button\" onclick={() => toggleRow(item.id)}>Toggle</button>\n"
            "  </li>\n"
            "{/snippet}\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{title}</h2>\n"
            f"    <span class=\"meta\">Active {v1}: {{activeTotal}} / {v2}: {{cap}}</span>\n"
            "  </header>\n"
            "  <button type=\"button\" onclick={appendRow}>Add Row</button>\n"
            "  <ul>\n"
            "    {#each rows as row (row.id)}\n"
            "      {@render rowView(row)}\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  header { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; }\n"
            "  .row-item { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; padding: 0.35rem 0; }\n"
            f"  button {{ cursor: pointer; padding: 0.4rem 0.8rem; border-radius: 0.35rem; border: 1px solid oklch(0.45 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Designing `{comp}.svelte` on Svelte 5.60.2:\n"
            "1. Compiler runes (`$props`, `$state`, `$derived`, `$derived.by`) are built-in keywords — never import them from `'svelte'` and never `$`-prefix variable names.\n"
            "2. Use `let` (not `const`) for reassigned `$state` bindings (`rows`, `cap`).\n"
            "3. Compute `nextId` directly via `$derived(expr)` (never `$derived(() => ...)`, which returns a function thunk) and `activeTotal` via `$derived.by(() => { ... })`.\n"
            "4. Render each keyed item via `{#snippet rowView(...)}` + `{@render rowView(row)}`, `{const stateTag = $derived(...)}` (not legacy `{@const}`), native `onclick`, and scoped OKLCH Vanilla CSS."
        )
        return prompt, code, think

    if family == "derived_by_form":
        prompt = (
            f"Implement `{comp}.svelte` in Svelte 5.60.2 with TypeScript and scoped Vanilla CSS. "
            f"Include a validated form (`onsubmit`, `oninput`, `Number.isInteger` + `!Number.isNaN` guard), "
            f"reactive `$state` list, `$derived` next ID, `$derived.by` aggregate metric, keyed `{{#each}}` list, and role=\"alert\" error feedback."
        )
        code = (
            '<script lang="ts">\n'
            f"  interface {comp}Entry {{ id: number; label: string; {v1}: number }}\n\n"
            f"  let {{ heading = '{comp}', ceiling = {iv2} }}: {{ heading?: string; ceiling?: number }} = $props();\n"
            "  let draftLabel = $state('');\n"
            f"  let draftVal = $state({iv1});\n"
            "  let errorMsg = $state('');\n"
            f"  let entries = $state<{comp}Entry[]>([{{ id: 1, label: '{cls.upper()}-SEED', {v1}: {iv1} }}]);\n\n"
            "  let nextId = $derived(entries.length > 0 ? Math.max(...entries.map((e) => e.id)) + 1 : 1);\n"
            "  let utilizationPct = $derived.by(() => {\n"
            f"    const total = entries.reduce((acc, e) => acc + e.{v1}, 0);\n"
            "    return ceiling > 0 ? Math.min(100, Math.round((total / ceiling) * 100)) : 0;\n"
            "  });\n\n"
            "  function submitForm(ev: SubmitEvent): void {\n"
            "    ev.preventDefault();\n"
            "    const label = draftLabel.trim();\n"
            "    if (!label) {\n"
            "      errorMsg = 'Label is required.';\n"
            "      return;\n"
            "    }\n"
            "    if (!Number.isInteger(draftVal) || Number.isNaN(draftVal) || draftVal < 1 || draftVal > ceiling) {\n"
            f"      errorMsg = `{v1} must be an integer between 1 and ${{ceiling}}.`;\n"
            "      return;\n"
            "    }\n"
            "    errorMsg = '';\n"
            f"    entries = [...entries, {{ id: nextId, label, {v1}: draftVal }}];\n"
            "    draftLabel = '';\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{heading}</h2>\n"
            "    <p role=\"status\">Utilization: {utilizationPct}% ({entries.length} entries)</p>\n"
            "  </header>\n"
            "  <form onsubmit={submitForm}>\n"
            "    <label>Label <input value={draftLabel} oninput={(e) => (draftLabel = e.currentTarget.value)} /></label>\n"
            f"    <label>{v1} <input type=\"number\" min=\"1\" max={{ceiling}} value={{draftVal}} oninput={{(e) => (draftVal = Number(e.currentTarget.value))}} /></label>\n"
            "    <button type=\"submit\">Record</button>\n"
            "  </form>\n"
            "  {#if errorMsg}\n"
            "    <p role=\"alert\" class=\"err\">{errorMsg}</p>\n"
            "  {/if}\n"
            "  <ul>\n"
            "    {#each entries as entry (entry.id)}\n"
            f"      <li>#{{entry.id}} {{entry.label}} — {{entry.{v1}}}</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.17 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  form { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: end; }\n"
            "  .err { color: oklch(0.75 0.16 25); margin: 0; }\n"
            f"  button {{ cursor: pointer; padding: 0.4rem 0.85rem; border-radius: 0.35rem; border: 1px solid oklch(0.48 0.05 {hue}); background: oklch(0.25 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Building `{comp}.svelte` cleanly for Svelte 5.60.2 + TS 7:\n"
            "1. Use `$props()`, `let` `$state(...)` for form inputs and entries, `$derived(expr)` for `nextId` (avoiding `$derived(() => ...)` thunk bug), and `$derived.by` for multi-statement `utilizationPct`.\n"
            "2. Validate trimmed label and `Number.isInteger(draftVal) && !Number.isNaN(draftVal)` so NaN/floats cannot bypass bounds.\n"
            "3. Use native `onsubmit`/`oninput`, keyed `{#each entries as entry (entry.id)}`, accessible `role=\"status\"` + `role=\"alert\"`, and scoped OKLCH Vanilla CSS."
        )
        return prompt, code, think

    if family == "attach_toggles":
        prompt = (
            f"Author a Svelte 5.60.2 `{comp}.svelte` panel using `{{@attach}}` from `svelte/attachments`, `$props()`, `$state`, `$derived`, "
            f"keyed `{{#each}}` with `{{const ... = $derived(...)}}`, native `onclick`, and scoped Vanilla CSS."
        )
        code = (
            '<script lang="ts">\n'
            "  import type { Attachment } from 'svelte/attachments';\n\n"
            f"  interface {comp}Node {{ id: number; name: string; {v1}: number; enabled: boolean }}\n\n"
            f"  let {{ label = '{comp}', {v2} = {iv2} }}: {{ label?: string; {v2}?: number }} = $props();\n"
            f"  let nodes = $state<{comp}Node[]>([\n"
            f"    {{ id: 1, name: '{cls.upper()}-A', {v1}: {iv1}, enabled: true }},\n"
            f"    {{ id: 2, name: '{cls.upper()}-B', {v1}: {max(1, iv1 - 1)}, enabled: false }},\n"
            "  ]);\n"
            "  let enabledCount = $derived(nodes.filter((n) => n.enabled).length);\n\n"
            "  const markHost: Attachment<HTMLElement> = (el) => {\n"
            f"    el.dataset.widget = '{cls}';\n"
            "    return () => delete el.dataset.widget;\n"
            "  };\n\n"
            "  function flip(id: number): void {\n"
            "    nodes = nodes.map((n) => (n.id === id ? { ...n, enabled: !n.enabled } : n));\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}" {{@attach markHost}}>\n'
            "  <header>\n"
            "    <h2>{label}</h2>\n"
            f"    <span class=\"meta\">Enabled: {{enabledCount}} / {v2}: {{{v2}}}</span>\n"
            "  </header>\n"
            "  <ul>\n"
            "    {#each nodes as node (node.id)}\n"
            "      {const badge = $derived(node.enabled ? 'ON' : 'OFF')}\n"
            "      <li>\n"
            f"        <span>{{node.name}} ({v1}: {{node.{v1}}}) — {{badge}}</span>\n"
            "        <button type=\"button\" onclick={() => flip(node.id)}>Switch</button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1.05rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  li { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }\n"
            f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Authoring `{comp}.svelte` in Svelte 5.60.2:\n"
            "1. Only import the TypeScript `Attachment` type from `'svelte/attachments'` — never import runes.\n"
            "2. Use `{@attach markHost}` with cleanup return, `$props()` destructuring, `let nodes = $state(...)`, and `$derived(expr)` for `enabledCount`.\n"
            "3. Inside keyed `{#each nodes as node (node.id)}`, use `{const badge = $derived(...)}` and native `onclick`, styled with scoped OKLCH Vanilla CSS."
        )
        return prompt, code, think

    # family == "filter_queue"
    prompt = (
        f"Create a Svelte 5.60.2 `{comp}.svelte` filterable queue with `$props()`, `$state`, `$derived` filtered items, "
        f"`$derived.by` summary, search `oninput`, native `onclick` reset button, keyed `{{#each}}`, and scoped Vanilla CSS."
    )
    code = (
        '<script lang="ts">\n'
        f"  interface {comp}Item {{ id: number; tag: string; {v1}: number }}\n\n"
        f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
        "  let query = $state('');\n"
        f"  let minMetric = $state(0);\n"
        f"  let items = $state<{comp}Item[]>([\n"
        f"    {{ id: 1, tag: '{cls.upper()}-01', {v1}: {iv1} }},\n"
        f"    {{ id: 2, tag: '{cls.upper()}-02', {v1}: {iv1 + 5} }},\n"
        "  ]);\n\n"
        "  let visible = $derived(\n"
        "    items.filter(\n"
        f"      (item) => item.tag.toLowerCase().includes(query.trim().toLowerCase()) && item.{v1} >= minMetric,\n"
        "    ),\n"
        "  );\n"
        "  let visibleSum = $derived.by(() => {\n"
        "    let acc = 0;\n"
        "    for (const item of visible) {\n"
        f"      acc += item.{v1};\n"
        "    }\n"
        "    return acc;\n"
        "  });\n\n"
        "  function resetFilters(): void {\n"
        "    query = '';\n"
        "    minMetric = 0;\n"
        "  }\n"
        "</script>\n\n"
        f'<section class="{cls}">\n'
        "  <header>\n"
        "    <h2>{title}</h2>\n"
        f"    <span class=\"meta\">Showing {{visible.length}} / {{items.length}} (sum {v1}: {{visibleSum}} / {v2}: {iv2})</span>\n"
        "  </header>\n"
        "  <div class=\"bar\">\n"
        "    <input value={query} oninput={(e) => (query = e.currentTarget.value)} placeholder=\"Filter tag\" />\n"
        "    <input type=\"number\" min=\"0\" value={minMetric} oninput={(e) => (minMetric = Number(e.currentTarget.value) || 0)} />\n"
        "    <button type=\"button\" onclick={resetFilters}>Reset</button>\n"
        "  </div>\n"
        "  <ul>\n"
        "    {#each visible as row (row.id)}\n"
        f"      <li>{{row.tag}} — {v1}: {{row.{v1}}}</li>\n"
        "    {/each}\n"
        "  </ul>\n"
        "</section>\n\n"
        "<style>\n"
        f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1.05rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
        "  .bar { display: flex; flex-wrap: wrap; gap: 0.5rem; }\n"
        f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
        "</style>"
    )
    think = (
        f"Implementing `{comp}.svelte` with Svelte 5.60.2 runes:\n"
        "1. Declare `query`, `minMetric`, and `items` with `let ... = $state(...)` without importing runes.\n"
        "2. Derive `visible` with `$derived(...)` and `visibleSum` with `$derived.by(() => { ... })` — never `$derived(() => ...)`.\n"
        "3. Bind native `oninput` / `onclick`, key the `{#each visible as row (row.id)}` loop, and apply scoped OKLCH Vanilla CSS."
    )
    return prompt, code, think


def generate_v6_extra_svelte5_think_sft(
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Generate 144 extra think-mode Svelte 5 train rows (or 8 extra valid rows), all 0-warn compiled."""
    specs = V6_EXTRA_VALID_SPECS if is_valid else V6_EXTRA_TRAIN_SPECS
    copies = 1 if is_valid else 4
    split_tag = "valid" if is_valid else "train"
    rows: list[dict[str, Any]] = []
    snips: list[tuple[str, str]] = []

    for idx, (sid, comp, cls, family, v1, iv1, v2, iv2, hue) in enumerate(specs):
        prompt, code, think = _render_v6_component(
            sid=sid, comp=comp, cls=cls, family=family, v1=v1, iv1=iv1, v2=v2, iv2=iv2, hue=hue
        )
        snips.append((f"v6_extra_{sid}", code))
        for c in range(copies):
            sys_p = V6_UNHINTED_THINK_SYS[(idx + c) % len(V6_UNHINTED_THINK_SYS)]
            variant_prefix = ("", "Clean implementation request: ", "Production component spec: ", "UI module task: ")[c % 4]
            rows.append({
                "id": f"clean_v6_s5_think_{split_tag}_{sid}_c{c}",
                "domain": "ui_motion_hygiene",
                "workstream": "clean_v6_svelte5_rune_killer_think",
                "mode": "think",
                "task_family_id": f"v6_s5_think_{split_tag}_{sid}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": f"{variant_prefix}{prompt}"},
                    {"role": "assistant", "reasoning_content": think, "content": f"```svelte\n{code}\n```"},
                ],
            })
    return rows, snips
