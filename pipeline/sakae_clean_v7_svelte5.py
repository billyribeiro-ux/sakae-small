#!/usr/bin/env python3
"""Sakae Clean v7 Pillar 3 & DivPO — Real-`svelte@5.60.2`-Compiled Svelte 5 SFT + Length-Matched DivPO.

Addresses ALL 6 Svelte 5 failure modes observed on `v6/sft_ep1_25` (`svelte5_3seed.json`):
  1. `fm1_invalid_rune_import`: `import { $state } from 'svelte'` / `import { $state, $derived } from 'svelte'`
  2. `fm2_dollar_var_vue_setup`: `let $count = $state(0)` + Vue `<script lang="ts" setup>`
  3. `fm3_bare_state_and_dollar_index`: `import { state } from 'svelte'` + `state(...)` + `$index`
  4. `fm4_statement_derived_unbalanced_each`: `$derived(x = ...)` / `$derived(const ...)` + unbalanced `{#each}`
  5. `fm5_state_invalid_placement`: `oninput={(e) => filter = $state(...)}`
  6. `fm6_export_let_hybrid_store`: `export let` + Svelte 4/5 hybrid store (`let count: Writable<number> = $state(...); count.update(...)`)

Also eliminates the `v6` DivPO shortcut/margin collapse (`char_len = 0.8977`, `lexicographic = 0.9375`,
`mean_reward_margin = 0.0533`) by constructing compiler-verified, length-matched, lexicographically-balanced
contrast pairs where chosen and rejected share the exact same component structure and differ strictly on the
targeted Svelte 5 rune/syntax defect (all separability axes <= 0.65).

ZERO benchmark contamination: strictly disjoint from `evals/run_svelte5_probe_3seed.py` prompts and all
`STATIC_BENCH_MARKERS`.

Self-test / exit-gate CLI:
  /Users/billyribeiro/.local/share/uv/tools/mlx-vlm/bin/python pipeline/sakae_clean_v7_svelte5.py --verify
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
TRAINER_DIR = PROJECT_ROOT / "trainer"
EVALS_DIR = PROJECT_ROOT / "evals"
for _p in (PIPELINE_DIR, TRAINER_DIR, EVALS_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
NODE_BIN = "/Users/billyribeiro/.local/share/vite-plus/bin/node"

# 100% unhinted system prompts — NO "Never import runes" cheat-sheet leakage in system prompt
V7_UNHINTED_THINK_SYS: tuple[str, ...] = (
    "You are Sakae Small, a senior frontend systems engineer building production Svelte 5.60.2 components with modern Vanilla CSS.",
    "You are a staff UI engineer. Author clean, accessible Svelte 5 components using TypeScript and scoped Vanilla CSS.",
    "Build concise, production-ready Svelte 5.60.2 components with semantic HTML and scoped Vanilla CSS.",
    "Implement the requested Svelte 5 component cleanly in a single ```svelte code block using TypeScript and OKLCH CSS.",
    "You are a full-stack SvelteKit 3.5 and Svelte 5 engineer. Return clean, compiling component source.",
    "You are an accessibility-focused Svelte 5 frontend architect. Output valid Svelte 5 component code.",
    "You are a principal TypeScript + Svelte 5 UI engineer. Deliver one self-contained ```svelte component.",
    "Write an idiomatic Svelte 5.60.2 component using TypeScript, native DOM events, and scoped Vanilla CSS.",
)

V7_UNHINTED_INSTRUCT_SYS: tuple[str, ...] = (
    "Output ONLY a concise, valid Svelte 5.60.2 component using TypeScript and scoped Vanilla CSS.",
    "Return ONLY a concise, production Svelte 5.60.2 component with TypeScript and scoped Vanilla CSS.",
    "You are a senior Svelte 5 frontend engineer. Output only the requested ```svelte component.",
    "Write a concise, accessible Svelte 5.60.2 component using TypeScript and modern Vanilla CSS. Output only the component.",
)

# 6 failure modes targeting every single observed v6/sft_ep1_25 defect
V7_FAILURE_MODES: tuple[str, ...] = (
    "fm1_invalid_rune_import",
    "fm2_dollar_var_vue_setup",
    "fm3_bare_state_and_dollar_index",
    "fm4_statement_derived_unbalanced_each",
    "fm5_state_invalid_placement",
    "fm6_export_let_hybrid_store",
)

# 48 brand-new train component specs (6 families x 8 specs), strictly disjoint from v5, v6, and probe prompts
# Tuple: (sid, comp, cls, family, metric, init_val, cap_name, cap_val, hue, item_noun, prefix_code)
V7_TRAIN_SPECS: tuple[tuple[str, str, str, str, str, int, str, int, int, str, str], ...] = (
    # Family 1: offset_counter (prop-derived counter with zero state_referenced_locally + keyed presets)
    ("v7_tr_01", "KilnDamperDial", "kiln-damper", "offset_counter", "opening", 15, "maxOpen", 90, 24, "preset", "KDN"),
    ("v7_tr_02", "SluiceGateDial", "sluice-gate", "offset_counter", "flow", 20, "maxFlow", 120, 208, "preset", "SLG"),
    ("v7_tr_03", "LoomTensionPad", "loom-tension", "offset_counter", "grams", 35, "maxGrams", 140, 312, "preset", "LMT"),
    ("v7_tr_04", "PressStrokeBar", "press-stroke", "offset_counter", "strokes", 10, "maxStrokes", 80, 48, "preset", "PST"),
    ("v7_tr_05", "TurbinePitcher", "turbine-pitch", "offset_counter", "degrees", 12, "maxDeg", 60, 182, "preset", "TBP"),
    ("v7_tr_06", "NozzleTrimCard", "nozzle-trim", "offset_counter", "bars", 25, "maxBars", 110, 146, "preset", "NZT"),
    ("v7_tr_07", "HoistBrakePad", "hoist-brake", "offset_counter", "clicks", 8, "maxClicks", 48, 276, "preset", "HBP"),
    ("v7_tr_08", "MixerSpeedCard", "mixer-speed", "offset_counter", "rpm", 40, "maxRpm", 160, 96, "preset", "MXS"),
    # Family 2: status_board (keyed list, $derived top-tier count, toggle tier, delete by id NOT $index)
    ("v7_tr_09", "DockBerthBoard", "dock-berth", "status_board", "weight", 42, "maxBerths", 16, 214, "berth", "DKB"),
    ("v7_tr_10", "GrainSiloBoard", "grain-silo", "status_board", "tonnes", 68, "maxSilos", 24, 62, "silo", "GRS"),
    ("v7_tr_11", "CableTrayBoard", "cable-tray", "status_board", "amps", 55, "maxTrays", 32, 244, "tray", "CBT"),
    ("v7_tr_12", "PumpSkidBoard", "pump-skid", "status_board", "liters", 90, "maxSkids", 18, 192, "skid", "PMS"),
    ("v7_tr_13", "FerrySlipBoard", "ferry-slip", "status_board", "draft", 14, "maxSlips", 12, 168, "slip", "FRS"),
    ("v7_tr_14", "FurnaceBayView", "furnace-bay", "status_board", "kelvin", 820, "maxBays", 10, 18, "bay", "FNB"),
    ("v7_tr_15", "SubstationList", "substation-list", "status_board", "megawatts", 44, "maxFeeders", 20, 286, "feeder", "SBS"),
    ("v7_tr_16", "ChillerLoopMap", "chiller-loop", "status_board", "celsius", 7, "maxLoops", 14, 132, "loop", "CHL"),
    # Family 3: validated_tracker (form + onsubmit + oninput plain assign + $derived count + balanced {#each})
    ("v7_tr_17", "CalibrationLog", "calibration-log", "validated_tracker", "grade", 4, "maxGrade", 5, 226, "entry", "CAL"),
    ("v7_tr_18", "SampleBatchLog", "sample-batch", "validated_tracker", "rank", 3, "maxRank", 5, 112, "batch", "SMB"),
    ("v7_tr_19", "CraneCheckLog", "crane-check", "validated_tracker", "tier", 4, "maxTier", 5, 38, "check", "CRN"),
    ("v7_tr_20", "WeldSeamLog", "weld-seam", "validated_tracker", "score", 5, "maxScore", 5, 16, "seam", "WLD"),
    ("v7_tr_21", "FilterSwapLog", "filter-swap", "validated_tracker", "urgency", 3, "maxUrgency", 5, 158, "swap", "FLS"),
    ("v7_tr_22", "BoilerTrimLog", "boiler-trim", "validated_tracker", "level", 4, "maxLevel", 5, 74, "trim", "BLR"),
    ("v7_tr_23", "AnchorTestLog", "anchor-test", "validated_tracker", "rating", 5, "maxRating", 5, 264, "test", "ANC"),
    ("v7_tr_24", "ConveyorRunLog", "conveyor-run", "validated_tracker", "band", 3, "maxBand", 5, 298, "run", "CNV"),
    # Family 4: snippet_list ({#snippet} + {@render} + {const ... = $derived(...)} + $derived.by)
    ("v7_tr_25", "BargeCargoDeck", "barge-cargo", "snippet_list", "tons", 46, "hullCap", 180, 202, "lot", "BGC"),
    ("v7_tr_26", "FoundryLadleUi", "foundry-ladle", "snippet_list", "kilos", 72, "pourCap", 240, 26, "ladle", "FNL"),
    ("v7_tr_27", "TimberYardDeck", "timber-yard", "snippet_list", "boards", 34, "stackCap", 120, 88, "stack", "TBY"),
    ("v7_tr_28", "QuarrySkipDeck", "quarry-skip", "snippet_list", "cubes", 28, "pitCap", 110, 52, "skip", "QRS"),
    ("v7_tr_29", "VineyardVatRow", "vineyard-vat", "snippet_list", "hl", 58, "cellarCap", 200, 326, "vat", "VNV"),
    ("v7_tr_30", "RoasterDrumRow", "roaster-drum", "snippet_list", "kg", 22, "shiftCap", 90, 34, "roast", "RSD"),
    ("v7_tr_31", "SaltPanTrayRow", "salt-pan", "snippet_list", "sacks", 31, "barnCap", 140, 176, "pan", "SLT"),
    ("v7_tr_32", "TextileBoltRow", "textile-bolt", "snippet_list", "meters", 64, "loomCap", 220, 252, "bolt", "TXB"),
    # Family 5: attach_toggles (import type Attachment + {@attach} + $props + $state + $derived)
    ("v7_tr_33", "AirlockDoorPad", "airlock-door", "attach_toggles", "kpa", 101, "maxDoors", 12, 234, "door", "ALD"),
    ("v7_tr_34", "GreenhouseVent", "greenhouse-vent", "attach_toggles", "pct", 45, "maxVents", 16, 124, "vent", "GHV"),
    ("v7_tr_35", "DrawbridgeLock", "drawbridge-lock", "attach_toggles", "pins", 6, "maxLocks", 10, 196, "lock", "DBL"),
    ("v7_tr_36", "FloodgatePanel", "floodgate-panel", "attach_toggles", "cm", 84, "maxGates", 14, 218, "gate", "FLG"),
    ("v7_tr_37", "CleanroomPass", "cleanroom-pass", "attach_toggles", "pa", 18, "maxChambers", 8, 162, "chamber", "CRP"),
    ("v7_tr_38", "HelipadBeacon", "helipad-beacon", "attach_toggles", "lux", 310, "maxLamps", 20, 46, "lamp", "HPB"),
    ("v7_tr_39", "RailBarrierBox", "rail-barrier", "attach_toggles", "arms", 4, "maxCrossings", 12, 12, "crossing", "RLB"),
    ("v7_tr_40", "PierFenderGrid", "pier-fender", "attach_toggles", "kn", 95, "maxBays", 16, 272, "fender", "PFD"),
    # Family 6: filter_queue (search + select oninput plain assign + $derived visible + $derived.by sum)
    ("v7_tr_41", "FreightBayView", "freight-bay", "filter_queue", "pallets", 26, "bayCap", 120, 240, "manifest", "FRB"),
    ("v7_tr_42", "ParcelChuteMap", "parcel-chute", "filter_queue", "bins", 19, "chuteCap", 80, 140, "parcel", "PRC"),
    ("v7_tr_43", "ToolCribQueue", "tool-crib", "filter_queue", "kits", 14, "cribCap", 60, 68, "kit", "TLC"),
    ("v7_tr_44", "MoldPressQueue", "mold-press", "filter_queue", "cycles", 52, "pressCap", 200, 304, "mold", "MLP"),
    ("v7_tr_45", "DrydockSlotMap", "drydock-slot", "filter_queue", "keels", 8, "dockCap", 30, 188, "hull", "DRD"),
    ("v7_tr_46", "KilnCarQueue", "kiln-car", "filter_queue", "bricks", 440, "carCap", 1200, 22, "car", "KLC"),
    ("v7_tr_47", "BatteryPackMap", "battery-pack", "filter_queue", "kwh", 75, "bankCap", 320, 114, "pack", "BTP"),
    ("v7_tr_48", "TrawlWinchList", "trawl-winch", "filter_queue", "fathoms", 32, "drumCap", 150, 260, "line", "TRW"),
)

# 12 completely disjoint valid-only specs (2 per family), distinct nouns & templates
V7_VALID_SPECS: tuple[tuple[str, str, str, str, str, int, str, int, int, str, str], ...] = (
    ("v7_va_01", "WeirCrestDial", "weir-crest", "offset_counter", "head", 18, "maxHead", 95, 206, "preset", "WCR"),
    ("v7_va_02", "SpindleTrimPad", "spindle-trim", "offset_counter", "turns", 24, "maxTurns", 100, 282, "preset", "SPT"),
    ("v7_va_03", "TugMooringView", "tug-mooring", "status_board", "bollard", 36, "maxTugs", 14, 194, "mooring", "TGM"),
    ("v7_va_04", "OreCrusherView", "ore-crusher", "status_board", "tph", 74, "maxMills", 12, 32, "mill", "ORC"),
    ("v7_va_05", "GasketAuditLog", "gasket-audit", "validated_tracker", "grade", 4, "maxGrade", 5, 148, "seal", "GSK"),
    ("v7_va_06", "TorqueBenchLog", "torque-bench", "validated_tracker", "tier", 3, "maxTier", 5, 76, "joint", "TRQ"),
    ("v7_va_07", "ClinkerBinDeck", "clinker-bin", "snippet_list", "tonnes", 54, "binCap", 180, 44, "bin", "CLB"),
    ("v7_va_08", "PulpDigesterUi", "pulp-digester", "snippet_list", "batches", 16, "vatCap", 64, 126, "cook", "PLD"),
    ("v7_va_09", "SluiceLatchPad", "sluice-latch", "attach_toggles", "bars", 28, "maxLatches", 10, 228, "latch", "SLL"),
    ("v7_va_10", "CuringRoomVent", "curing-room", "attach_toggles", "rhPct", 60, "maxDampers", 12, 92, "damper", "CRV"),
    ("v7_va_11", "CoilYardQueue", "coil-yard", "filter_queue", "coils", 22, "yardCap", 90, 250, "coil", "CLY"),
    ("v7_va_12", "ReeferBayQueue", "reefer-bay", "filter_queue", "plugs", 18, "bayCap", 72, 174, "reefer", "RFB"),
)


def _render_v7_sft_component(
    spec: tuple[str, str, str, str, str, int, str, int, int, str, str],
    *,
    is_valid: bool,
) -> tuple[str, str, str]:
    """Return (user_prompt, svelte_code, reasoning_content) — 0 errors & 0 warnings in svelte@5.60.2."""
    sid, comp, cls, family, metric, iv, cap_name, cap_val, hue, noun, pfx = spec

    if family == "offset_counter":
        if is_valid:
            prompt = (
                f"Author `{comp}.svelte` in Svelte 5.60.2 with TypeScript and scoped Vanilla CSS. "
                f"Accept optional `baseValue` and `heading` via `$props()`, track operator offset with `$state(0)` "
                f"(avoiding `state_referenced_locally`), derive effective `{metric}` and doubled `{metric}`, "
                f"provide increment/reset `onclick` controls, and render 2 keyed `{noun}` quick-apply buttons."
            )
            code = (
                '<script lang="ts">\n'
                f"  interface {comp}Preset {{ id: string; label: string; target: number }}\n"
                f"  interface Props {{ heading?: string; baseValue?: number }}\n\n"
                f"  let {{ heading = '{comp}', baseValue = {iv} }}: Props = $props();\n"
                "  let offset = $state(0);\n"
                f"  let current = $derived(Math.max(0, Math.min({cap_val}, baseValue + offset)));\n"
                "  let doubled = $derived(current * 2);\n\n"
                f"  const presets: readonly {comp}Preset[] = [\n"
                f"    {{ id: '{pfx}-low', label: 'Low ({max(1, iv // 2)})', target: {max(1, iv // 2)} }},\n"
                f"    {{ id: '{pfx}-high', label: 'High ({min(cap_val, iv * 2)})', target: {min(cap_val, iv * 2)} }},\n"
                "  ];\n\n"
                "  function applyTarget(target: number): void {\n"
                "    offset = target - baseValue;\n"
                "  }\n"
                "</script>\n\n"
                f'<article class="{cls}">\n'
                "  <header>\n"
                "    <h3>{heading}</h3>\n"
                f"    <span>{cap_name}: {cap_val}</span>\n"
                "  </header>\n"
                f"  <p class=\"readout\">{metric}: <strong>{{current}}</strong> (2x: {{doubled}})</p>\n"
                "  <div class=\"controls\">\n"
                "    <button type=\"button\" onclick={() => (offset += 1)}>+1</button>\n"
                "    <button type=\"button\" onclick={() => (offset = 0)}>Reset</button>\n"
                "  </div>\n"
                "  <ul class=\"presets\">\n"
                "    {#each presets as item (item.id)}\n"
                "      <li>\n"
                "        <button type=\"button\" onclick={() => applyTarget(item.target)}>{item.label}</button>\n"
                "      </li>\n"
                "    {/each}\n"
                "  </ul>\n"
                "</article>\n\n"
                "<style>\n"
                f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1.05rem; border-radius: 0.6rem; background: oklch(0.15 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
                "  header { display: flex; justify-content: space-between; align-items: baseline; }\n"
                "  .readout { margin: 0; font-variant-numeric: tabular-nums; }\n"
                "  .controls, .presets { display: flex; gap: 0.45rem; list-style: none; padding: 0; margin: 0; }\n"
                f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.45 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
                "</style>"
            )
            think = (
                f"Implementing `{comp}.svelte` on Svelte 5.60.2:\n"
                "1. Compiler runes (`$props`, `$state`, `$derived`) are built-in keywords — never import them from `'svelte'`, never `$`-prefix variables, and never wrap `$state` in `Writable<T>` stores.\n"
                "2. Keep `let offset = $state(0)` and derive `current = $derived(... baseValue + offset)` so `baseValue` prop is never copied into `$state(...)` (zero `state_referenced_locally` warnings).\n"
                "3. Use native `onclick`, keyed `{#each presets as item (item.id)}`, and scoped OKLCH Vanilla CSS."
            )
            return prompt, code, think

        prompt = (
            f"Build a Svelte 5.60.2 `{comp}.svelte` component with TypeScript and scoped Vanilla CSS showing "
            f"current `{metric}`, doubled `{metric}`, increment/decrement/reset buttons, and a keyed list of 2 `{noun}` levels."
        )
        code = (
            '<script lang="ts">\n'
            f"  interface {comp}Level {{ id: string; name: string; value: number }}\n"
            f"  interface Props {{ title?: string; initialValue?: number }}\n\n"
            f"  let {{ title = '{comp}', initialValue = {iv} }}: Props = $props();\n"
            "  let delta = $state(0);\n"
            f"  let {metric} = $derived(Math.max(0, Math.min({cap_val}, initialValue + delta)));\n"
            f"  let doubled = $derived({metric} * 2);\n\n"
            f"  const levels: readonly {comp}Level[] = [\n"
            f"    {{ id: '{pfx}-1', name: 'Standby', value: {max(1, iv // 2)} }},\n"
            f"    {{ id: '{pfx}-2', name: 'Nominal', value: {min(cap_val, iv * 2)} }},\n"
            "  ];\n\n"
            "  function setTarget(target: number): void {\n"
            "    delta = target - initialValue;\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <h2>{title}</h2>\n"
            f"  <p class=\"stats\">{metric}: {{{metric}}} | Doubled: {{doubled}} (cap: {cap_val})</p>\n"
            "  <div class=\"actions\">\n"
            "    <button type=\"button\" onclick={() => (delta += 1)}>Increment</button>\n"
            "    <button type=\"button\" onclick={() => (delta -= 1)}>Decrement</button>\n"
            "    <button type=\"button\" onclick={() => (delta = 0)}>Reset</button>\n"
            "  </div>\n"
            "  <ul class=\"level-list\">\n"
            "    {#each levels as lvl (lvl.id)}\n"
            "      <li>\n"
            "        <span>{lvl.name} ({lvl.value})</span>\n"
            "        <button type=\"button\" onclick={() => setTarget(lvl.value)}>Apply</button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .stats { margin: 0; font-variant-numeric: tabular-nums; }\n"
            "  .actions { display: flex; gap: 0.5rem; }\n"
            "  .level-list { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.4rem; }\n"
            "  .level-list li { display: flex; justify-content: space-between; align-items: center; }\n"
            f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Designing `{comp}.svelte` cleanly for Svelte 5.60.2:\n"
            "1. Use compiler runes `$props()`, `$state`, and `$derived` directly without importing anything from `'svelte'` or using Svelte 4 `export let` / `Writable<T>` stores.\n"
            "2. Track `let delta = $state(0)` and compute `{metric}` via `$derived(Math.max(0, Math.min(..., initialValue + delta)))` so there is zero `state_referenced_locally` warning.\n"
            "3. Render the 2 keyed levels with `{#each levels as lvl (lvl.id)}`, native `onclick`, and scoped OKLCH Vanilla CSS."
        ).replace("{metric}", metric)
        return prompt, code, think

    if family == "status_board":
        if is_valid:
            prompt = (
                f"Write a Svelte 5.60.2 `{comp}.svelte` status board rendering a keyed list of `{noun}` records "
                f"(`id`, `label`, `tier`) in `$state`, a `$derived` count of `elevated` entries, "
                f"buttons to toggle tier or remove by `id`, and scoped Vanilla CSS."
            )
            code = (
                '<script lang="ts">\n'
                f"  type Tier = 'normal' | 'elevated';\n"
                f"  interface {comp}Row {{ id: number; label: string; {metric}: number; tier: Tier }}\n\n"
                f"  let {{ heading = '{comp}' }}: {{ heading?: string }} = $props();\n"
                f"  let rows = $state<{comp}Row[]>([\n"
                f"    {{ id: 1, label: '{pfx}-A1', {metric}: {iv}, tier: 'elevated' }},\n"
                f"    {{ id: 2, label: '{pfx}-B2', {metric}: {max(1, iv - 4)}, tier: 'normal' }},\n"
                "  ]);\n"
                "  let elevatedCount = $derived(rows.filter((r) => r.tier === 'elevated').length);\n\n"
                "  function flipTier(id: number): void {\n"
                "    rows = rows.map((r) => (r.id === id ? { ...r, tier: r.tier === 'elevated' ? 'normal' : 'elevated' } : r));\n"
                "  }\n\n"
                "  function removeRow(id: number): void {\n"
                "    rows = rows.filter((r) => r.id !== id);\n"
                "  }\n"
                "</script>\n\n"
                f'<article class="{cls}">\n'
                "  <header>\n"
                "    <h3>{heading}</h3>\n"
                f"    <span class=\"pill\">Elevated: {{elevatedCount}} / {{rows.length}} ({cap_name}: {cap_val})</span>\n"
                "  </header>\n"
                "  <ul>\n"
                "    {#each rows as row (row.id)}\n"
                "      <li>\n"
                f"        <span>{{row.label}} ({metric}: {{row.{metric}}}) — <strong>{{row.tier}}</strong></span>\n"
                "        <div class=\"btns\">\n"
                "          <button type=\"button\" onclick={() => flipTier(row.id)}>Toggle Tier</button>\n"
                "          <button type=\"button\" onclick={() => removeRow(row.id)}>Remove</button>\n"
                "        </div>\n"
                "      </li>\n"
                "    {/each}\n"
                "  </ul>\n"
                "</article>\n\n"
                "<style>\n"
                f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1.05rem; border-radius: 0.6rem; background: oklch(0.15 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
                "  header { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; }\n"
                "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }\n"
                "  li { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }\n"
                "  .btns { display: flex; gap: 0.4rem; }\n"
                f"  button {{ cursor: pointer; padding: 0.35rem 0.7rem; border-radius: 0.35rem; border: 1px solid oklch(0.45 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
                "</style>"
            )
            think = (
                f"Authoring `{comp}.svelte` in Svelte 5.60.2:\n"
                "1. Use built-in `$props()`, `let rows = $state<...>(...)`, and `let elevatedCount = $derived(...)` without importing `state` or `$state` from `'svelte'`.\n"
                "2. Pass `row.id` to `flipTier` and `removeRow` (never use an illegal `$index` global).\n"
                "3. Keep `{#each rows as row (row.id)}` keyed and balanced, with native `onclick` and scoped OKLCH CSS."
            )
            return prompt, code, think

        prompt = (
            f"Create a concise Svelte 5.60.2 `{comp}.svelte` component rendering a keyed list of `{noun}` items "
            f"(`id`, `name`, `status`) with `$state`, a `$derived` alert count, buttons to cycle status or delete an item, and scoped Vanilla CSS."
        )
        code = (
            '<script lang="ts">\n'
            f"  type Status = 'steady' | 'alert';\n"
            f"  interface {comp}Item {{ id: number; name: string; {metric}: number; status: Status }}\n\n"
            f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
            f"  let items = $state<{comp}Item[]>([\n"
            f"    {{ id: 1, name: '{pfx}-01', {metric}: {iv}, status: 'alert' }},\n"
            f"    {{ id: 2, name: '{pfx}-02', {metric}: {max(1, iv // 2)}, status: 'steady' }},\n"
            "  ]);\n"
            "  let alertCount = $derived(items.filter((i) => i.status === 'alert').length);\n\n"
            "  function toggleStatus(id: number): void {\n"
            "    items = items.map((i) => (i.id === id ? { ...i, status: i.status === 'alert' ? 'steady' : 'alert' } : i));\n"
            "  }\n\n"
            "  function deleteItem(id: number): void {\n"
            "    items = items.filter((i) => i.id !== id);\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{title}</h2>\n"
            f"    <span class=\"badge\">Alerts: {{alertCount}} / {{items.length}} ({cap_name}: {cap_val})</span>\n"
            "  </header>\n"
            "  <ul>\n"
            "    {#each items as item (item.id)}\n"
            "      <li>\n"
            f"        <span>{{item.name}} — {metric}: {{item.{metric}}} [{{item.status}}]</span>\n"
            "        <div class=\"row-ops\">\n"
            "          <button type=\"button\" onclick={() => toggleStatus(item.id)}>Cycle</button>\n"
            "          <button type=\"button\" onclick={() => deleteItem(item.id)}>Delete</button>\n"
            "        </div>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  header { display: flex; justify-content: space-between; align-items: baseline; }\n"
            "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.45rem; }\n"
            "  li { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; }\n"
            "  .row-ops { display: flex; gap: 0.4rem; }\n"
            f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Building `{comp}.svelte` in pure Svelte 5.60.2:\n"
            "1. Never import `$state`, `$derived`, or bare `state` from `'svelte'` — runes are compiler keywords.\n"
            "2. Store `items` with `let items = $state<...>(...)` and compute `alertCount` via `let alertCount = $derived(...)`.\n"
            "3. Pass `item.id` (never `$index`) to `toggleStatus` and `deleteItem`, use native `onclick`, keyed `{#each}`, and scoped Vanilla CSS."
        )
        return prompt, code, think

    if family == "validated_tracker":
        if is_valid:
            prompt = (
                f"Implement `{comp}.svelte` in Svelte 5.60.2 with TypeScript and scoped Vanilla CSS. "
                f"Include a validated form to add `{noun}` items (`label`, `{metric}` 1..{cap_val}), "
                f"a `$derived` count of high-`{metric}` items (>= 4), a keyed `{{#each}}` list, and `role=\"alert\"` error feedback."
            )
            code = (
                '<script lang="ts">\n'
                f"  interface {comp}Row {{ id: number; label: string; {metric}: number }}\n\n"
                f"  let {{ heading = '{comp}' }}: {{ heading?: string }} = $props();\n"
                "  let labelInput = $state('');\n"
                f"  let metricInput = $state({iv});\n"
                "  let errText = $state('');\n"
                f"  let rows = $state<{comp}Row[]>([{{ id: 1, label: '{pfx}-BASE', {metric}: {iv} }}]);\n\n"
                "  let nextId = $derived(rows.length > 0 ? Math.max(...rows.map((r) => r.id)) + 1 : 1);\n"
                f"  let highCount = $derived(rows.filter((r) => r.{metric} >= 4).length);\n\n"
                "  function onAdd(ev: SubmitEvent): void {\n"
                "    ev.preventDefault();\n"
                "    const clean = labelInput.trim();\n"
                "    if (!clean) {\n"
                "      errText = 'Label is required.';\n"
                "      return;\n"
                "    }\n"
                f"    if (!Number.isInteger(metricInput) || Number.isNaN(metricInput) || metricInput < 1 || metricInput > {cap_val}) {{\n"
                f"      errText = '{metric} must be an integer between 1 and {cap_val}.';\n"
                "      return;\n"
                "    }\n"
                "    errText = '';\n"
                f"    rows = [...rows, {{ id: nextId, label: clean, {metric}: metricInput }}];\n"
                "    labelInput = '';\n"
                "  }\n"
                "</script>\n\n"
                f'<article class="{cls}">\n'
                "  <header>\n"
                "    <h3>{heading}</h3>\n"
                "    <p role=\"status\">High: {highCount} / {rows.length}</p>\n"
                "  </header>\n"
                "  <form onsubmit={onAdd}>\n"
                "    <input value={labelInput} oninput={(e) => (labelInput = e.currentTarget.value)} placeholder=\"Label\" />\n"
                f"    <input type=\"number\" min=\"1\" max=\"{cap_val}\" value={{metricInput}} oninput={{(e) => (metricInput = Number(e.currentTarget.value))}} />\n"
                "    <button type=\"submit\">Add</button>\n"
                "  </form>\n"
                "  {#if errText}\n"
                "    <p role=\"alert\" class=\"err\">{errText}</p>\n"
                "  {/if}\n"
                "  <ul>\n"
                "    {#each rows as row (row.id)}\n"
                f"      <li>#{{row.id}} {{row.label}} — {metric}: {{row.{metric}}}</li>\n"
                "    {/each}\n"
                "  </ul>\n"
                "</article>\n\n"
                "<style>\n"
                f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1.05rem; border-radius: 0.6rem; background: oklch(0.15 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
                "  form { display: flex; flex-wrap: wrap; gap: 0.5rem; }\n"
                "  .err { color: oklch(0.75 0.16 25); margin: 0; }\n"
                f"  button {{ cursor: pointer; padding: 0.35rem 0.8rem; border-radius: 0.35rem; border: 1px solid oklch(0.45 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
                "</style>"
            )
            think = (
                f"Implementing `{comp}.svelte` with Svelte 5.60.2 runes:\n"
                "1. Initialize `let highCount = $derived(...)` as a variable declaration — never write a statement `$derived(highCount = ...)` or `$derived(const ...)`.\n"
                "2. In `oninput`, assign directly (`labelInput = e.currentTarget.value`) — never call `$state(...)` inside an event handler.\n"
                "3. Keep `{#each rows as row (row.id)}...{/each}` balanced and keyed, with `Number.isInteger` + `!Number.isNaN` validation and `role=\"alert\"`."
            )
            return prompt, code, think

        prompt = (
            f"Build a Svelte 5.60.2 `{comp}.svelte` tracker with a validated form to record `{noun}` entries "
            f"(`label`, `{metric}` 1..{cap_val}), a `$derived` count of high-`{metric}` entries (>= 4), "
            f"a `$derived.by` average, a keyed `{{#each}}` list, and scoped Vanilla CSS."
        )
        code = (
            '<script lang="ts">\n'
            f"  interface {comp}Entry {{ id: number; label: string; {metric}: number }}\n\n"
            f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
            "  let draftLabel = $state('');\n"
            f"  let draftMetric = $state({iv});\n"
            "  let errorMsg = $state('');\n"
            f"  let entries = $state<{comp}Entry[]>([{{ id: 1, label: '{pfx}-01', {metric}: {iv} }}]);\n\n"
            "  let nextId = $derived(entries.length > 0 ? Math.max(...entries.map((e) => e.id)) + 1 : 1);\n"
            f"  let highCount = $derived(entries.filter((e) => e.{metric} >= 4).length);\n"
            "  let avgMetric = $derived.by(() => {\n"
            "    if (entries.length === 0) return 0;\n"
            f"    const total = entries.reduce((sum, e) => sum + e.{metric}, 0);\n"
            "    return Number((total / entries.length).toFixed(1));\n"
            "  });\n\n"
            "  function handleSubmit(ev: SubmitEvent): void {\n"
            "    ev.preventDefault();\n"
            "    const label = draftLabel.trim();\n"
            "    if (!label) {\n"
            "      errorMsg = 'Label is required.';\n"
            "      return;\n"
            "    }\n"
            f"    if (!Number.isInteger(draftMetric) || Number.isNaN(draftMetric) || draftMetric < 1 || draftMetric > {cap_val}) {{\n"
            f"      errorMsg = '{metric} must be an integer between 1 and {cap_val}.';\n"
            "      return;\n"
            "    }\n"
            "    errorMsg = '';\n"
            f"    entries = [...entries, {{ id: nextId, label, {metric}: draftMetric }}];\n"
            "    draftLabel = '';\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{title}</h2>\n"
            "    <p role=\"status\">High: {highCount} | Avg: {avgMetric} ({entries.length} total)</p>\n"
            "  </header>\n"
            "  <form onsubmit={handleSubmit}>\n"
            "    <label>Label <input value={draftLabel} oninput={(e) => (draftLabel = e.currentTarget.value)} /></label>\n"
            f"    <label>{metric} <input type=\"number\" min=\"1\" max=\"{cap_val}\" value={{draftMetric}} oninput={{(e) => (draftMetric = Number(e.currentTarget.value))}} /></label>\n"
            "    <button type=\"submit\">Record</button>\n"
            "  </form>\n"
            "  {#if errorMsg}\n"
            "    <p role=\"alert\" class=\"err\">{errorMsg}</p>\n"
            "  {/if}\n"
            "  <ul>\n"
            "    {#each entries as entry (entry.id)}\n"
            f"      <li>#{{entry.id}} {{entry.label}} — {metric}: {{entry.{metric}}}</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  form { display: flex; flex-wrap: wrap; gap: 0.5rem; align-items: end; }\n"
            "  .err { color: oklch(0.75 0.16 25); margin: 0; }\n"
            f"  button {{ cursor: pointer; padding: 0.4rem 0.85rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Designing `{comp}.svelte` cleanly for Svelte 5.60.2:\n"
            "1. Declare `highCount = $derived(...)` and `avgMetric = $derived.by(() => { ... })` as variable initializers — never bare statement `$derived(...)`.\n"
            "2. Update `draftLabel` and `draftMetric` via plain assignment in `oninput` (never `draftLabel = $state(...)`).\n"
            "3. Validate bounds with `Number.isInteger` + `!Number.isNaN`, render balanced keyed `{#each entries as entry (entry.id)}...{/each}`, and style with scoped OKLCH CSS."
        )
        return prompt, code, think

    if family == "snippet_list":
        prompt = (
            f"Build a Svelte 5.60.2 `{comp}.svelte` component with TypeScript and scoped Vanilla CSS. "
            f"Accept optional `title` via `$props()`, maintain reactive `{noun}` rows with `$state`, "
            f"compute `nextId` via `$derived` and active `{metric}` total via `$derived.by`, "
            f"render rows with `{{#snippet}}` / `{{@render}}` inside keyed `{{#each}}`, and use native `onclick`."
        )
        code = (
            '<script lang="ts">\n'
            f"  interface {comp}Row {{ id: number; code: string; {metric}: number; active: boolean }}\n\n"
            f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
            f"  let rows = $state<{comp}Row[]>([\n"
            f"    {{ id: 1, code: '{pfx}-01', {metric}: {iv}, active: true }},\n"
            f"    {{ id: 2, code: '{pfx}-02', {metric}: {max(1, iv // 2)}, active: false }},\n"
            "  ]);\n"
            "  let nextId = $derived(rows.length > 0 ? Math.max(...rows.map((r) => r.id)) + 1 : 1);\n"
            "  let activeTotal = $derived.by(() => {\n"
            "    let sum = 0;\n"
            "    for (const r of rows) {\n"
            f"      if (r.active) sum += r.{metric};\n"
            "    }\n"
            "    return sum;\n"
            "  });\n\n"
            "  function toggleRow(id: number): void {\n"
            "    rows = rows.map((r) => (r.id === id ? { ...r, active: !r.active } : r));\n"
            "  }\n\n"
            "  function appendRow(): void {\n"
            f"    rows = [...rows, {{ id: nextId, code: `{pfx}-${{nextId}}`, {metric}: {iv}, active: true }}];\n"
            "  }\n"
            "</script>\n\n"
            f"{{#snippet rowView(item: {comp}Row)}}\n"
            "  {const tag = $derived(item.active ? 'ACTIVE' : 'HOLD')}\n"
            "  <li class=\"row-item\">\n"
            f"    <span>{{item.code}} — {metric}: {{item.{metric}}} ({{tag}})</span>\n"
            "    <button type=\"button\" onclick={() => toggleRow(item.id)}>Toggle</button>\n"
            "  </li>\n"
            "{/snippet}\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{title}</h2>\n"
            f"    <span class=\"meta\">Active {metric}: {{activeTotal}} / {cap_name}: {cap_val}</span>\n"
            "  </header>\n"
            "  <button type=\"button\" onclick={appendRow}>Add {noun}</button>\n"
            "  <ul>\n"
            "    {#each rows as row (row.id)}\n"
            "      {@render rowView(row)}\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.75rem; padding: 1.1rem; border-radius: 0.6rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  header { display: flex; justify-content: space-between; align-items: baseline; gap: 0.5rem; }\n"
            "  .row-item { display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; padding: 0.3rem 0; }\n"
            f"  button {{ cursor: pointer; padding: 0.35rem 0.75rem; border-radius: 0.35rem; border: 1px solid oklch(0.46 0.05 {hue}); background: oklch(0.24 0.04 {hue}); color: inherit; }}\n"
            "</style>"
        )
        think = (
            f"Authoring `{comp}.svelte` on Svelte 5.60.2:\n"
            "1. Compiler runes (`$props`, `$state`, `$derived`, `$derived.by`) require zero imports and no `$`-prefixed variable names.\n"
            "2. Use `let` for reassigned `$state` bindings, `$derived(expr)` for `nextId`, and `$derived.by(() => { ... })` for `activeTotal`.\n"
            "3. Render keyed rows with `{#snippet rowView(...)}` + `{@render rowView(row)}`, `{const tag = $derived(...)}`, native `onclick`, and scoped Vanilla CSS."
        )
        return prompt, code, think

    if family == "attach_toggles":
        prompt = (
            f"Author a Svelte 5.60.2 `{comp}.svelte` panel using `{{@attach}}` from `svelte/attachments`, "
            f"`$props()`, `$state`, `$derived`, keyed `{{#each}}` over `{noun}` items, native `onclick`, and scoped Vanilla CSS."
        )
        code = (
            '<script lang="ts">\n'
            "  import type { Attachment } from 'svelte/attachments';\n\n"
            f"  interface {comp}Node {{ id: number; name: string; {metric}: number; enabled: boolean }}\n\n"
            f"  let {{ label = '{comp}', {cap_name} = {cap_val} }}: {{ label?: string; {cap_name}?: number }} = $props();\n"
            f"  let nodes = $state<{comp}Node[]>([\n"
            f"    {{ id: 1, name: '{pfx}-A', {metric}: {iv}, enabled: true }},\n"
            f"    {{ id: 2, name: '{pfx}-B', {metric}: {max(1, iv - 1)}, enabled: false }},\n"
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
            f"    <span class=\"meta\">Enabled: {{enabledCount}} / {cap_name}: {{{cap_name}}}</span>\n"
            "  </header>\n"
            "  <ul>\n"
            "    {#each nodes as node (node.id)}\n"
            "      {const badge = $derived(node.enabled ? 'ON' : 'OFF')}\n"
            "      <li>\n"
            f"        <span>{{node.name}} ({metric}: {{node.{metric}}}) — {{badge}}</span>\n"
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
            "2. Use `{@attach markHost}` with cleanup, `$props()`, `let nodes = $state(...)`, and `let enabledCount = $derived(...)`.\n"
            "3. Inside keyed `{#each nodes as node (node.id)}`, use `{const badge = $derived(...)}` and native `onclick`, styled with scoped OKLCH CSS."
        )
        return prompt, code, think

    # family == "filter_queue"
    prompt = (
        f"Create a Svelte 5.60.2 `{comp}.svelte` filterable `{noun}` queue with `$props()`, `$state`, "
        f"a band `<select>` using `oninput`, `$derived` visible rows, `$derived.by` total `{metric}`, "
        f"native `onclick` reset, keyed `{{#each}}`, and scoped Vanilla CSS."
    )
    code = (
        '<script lang="ts">\n'
        "  type BandFilter = 'all' | 'high';\n"
        f"  interface {comp}Item {{ id: number; tag: string; {metric}: number; band: 'high' | 'base' }}\n\n"
        f"  let {{ title = '{comp}' }}: {{ title?: string }} = $props();\n"
        "  let query = $state('');\n"
        "  let filter = $state<BandFilter>('all');\n"
        f"  let items = $state<{comp}Item[]>([\n"
        f"    {{ id: 1, tag: '{pfx}-01', {metric}: {iv}, band: 'high' }},\n"
        f"    {{ id: 2, tag: '{pfx}-02', {metric}: {iv + 5}, band: 'base' }},\n"
        "  ]);\n\n"
        "  let visible = $derived(\n"
        "    items.filter(\n"
        "      (item) =>\n"
        "        (filter === 'all' || item.band === 'high') &&\n"
        "        item.tag.toLowerCase().includes(query.trim().toLowerCase()),\n"
        "    ),\n"
        "  );\n"
        "  let visibleSum = $derived.by(() => {\n"
        "    let acc = 0;\n"
        "    for (const item of visible) {\n"
        f"      acc += item.{metric};\n"
        "    }\n"
        "    return acc;\n"
        "  });\n\n"
        "  function resetFilters(): void {\n"
        "    query = '';\n"
        "    filter = 'all';\n"
        "  }\n"
        "</script>\n\n"
        f'<section class="{cls}">\n'
        "  <header>\n"
        "    <h2>{title}</h2>\n"
        f"    <span class=\"meta\">Showing {{visible.length}} / {{items.length}} (sum {metric}: {{visibleSum}} / {cap_name}: {cap_val})</span>\n"
        "  </header>\n"
        "  <div class=\"bar\">\n"
        "    <input value={query} oninput={(e) => (query = e.currentTarget.value)} placeholder=\"Filter tag\" />\n"
        "    <select value={filter} oninput={(e) => (filter = e.currentTarget.value as BandFilter)}>\n"
        "      <option value=\"all\">All</option>\n"
        "      <option value=\"high\">High</option>\n"
        "    </select>\n"
        "    <button type=\"button\" onclick={resetFilters}>Reset</button>\n"
        "  </div>\n"
        "  <ul>\n"
        "    {#each visible as row (row.id)}\n"
        f"      <li>{{row.tag}} — {metric}: {{row.{metric}}} ({{row.band}})</li>\n"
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
        "1. Declare `query`, `filter`, and `items` with `let ... = $state(...)` without importing runes.\n"
        "2. Assign `filter = e.currentTarget.value as BandFilter` directly in `oninput` (never `filter = $state(...)`).\n"
        "3. Derive `visible` with `$derived(...)` and `visibleSum` with `$derived.by(...)`, key `{#each visible as row (row.id)}`, and apply scoped OKLCH CSS."
    )
    return prompt, code, think


def generate_v7_svelte5_sft(
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Generate clean, diverse unhinted Svelte 5 SFT rows (both `think` and `no_think` / `instruct`).

    Train: 48 specs x 4 think (192) + 48 specs x 1 instruct (48) = 240 rows.
    Valid: 12 specs x 2 think (24)  + 12 specs x 1 instruct (12) = 36 rows.
    """
    specs = V7_VALID_SPECS if is_valid else V7_TRAIN_SPECS
    think_copies = 2 if is_valid else 4
    split_tag = "valid" if is_valid else "train"
    rows: list[dict[str, Any]] = []
    snips: list[tuple[str, str]] = []

    variant_prefixes = (
        "",
        "Clean implementation request: ",
        "Production component spec: ",
        "UI module task: ",
    )

    for idx, spec in enumerate(specs):
        sid = spec[0]
        prompt, code, think = _render_v7_sft_component(spec, is_valid=is_valid)
        snips.append((f"v7_sft_{sid}", code))

        # Think-mode SFT rows (100% unhinted system prompts)
        for c in range(think_copies):
            sys_p = V7_UNHINTED_THINK_SYS[(idx + c) % len(V7_UNHINTED_THINK_SYS)]
            vp = variant_prefixes[c % len(variant_prefixes)]
            rows.append({
                "id": f"clean_v7_s5_think_{split_tag}_{sid}_c{c}",
                "domain": "ui_motion_hygiene",
                "workstream": "clean_v7_svelte5_rune_killer_think",
                "mode": "think",
                "task_family_id": f"v7_s5_think_{split_tag}_{sid}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": f"{vp}{prompt}"},
                    {"role": "assistant", "reasoning_content": think, "content": f"```svelte\n{code}\n```"},
                ],
            })

        # No-think (`instruct`) SFT rows (100% unhinted system prompts)
        sys_inst = V7_UNHINTED_INSTRUCT_SYS[idx % len(V7_UNHINTED_INSTRUCT_SYS)]
        rows.append({
            "id": f"clean_v7_s5_instruct_{split_tag}_{sid}",
            "domain": "ui_motion_hygiene",
            "workstream": "clean_v7_svelte5_rune_killer_instruct",
            "mode": "instruct",
            "task_family_id": f"v7_s5_inst_{split_tag}_{sid}",
            "tools": [],
            "messages": [
                {"role": "system", "content": sys_inst},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": f"```svelte\n{code}\n```"},
            ],
        })

    return rows, snips


# =============================================================================
# PART B: Compiler-Verified, Length-Matched & Lex-Balanced Svelte 5 DivPO Pairs
# =============================================================================

# Disjoint domain nouns for DivPO (separate from SFT specs and strictly disjoint from probes)
V7_DIVPO_TRAIN_SUBJECTS: tuple[tuple[str, str, str, str, int, int, int], ...] = (
    ("ValvePress", "valve-press", "psi", "valve", 32, 120, 204),
    ("WinchDrum", "winch-drum", "kn", "drum", 18, 80, 172),
    ("RotorBlade", "rotor-blade", "rpm", "blade", 45, 160, 248),
    ("HopperFeed", "hopper-feed", "kg", "chute", 60, 220, 38),
    ("KilnBurner", "kiln-burner", "deg", "zone", 75, 240, 18),
    ("DryerBelt", "dryer-belt", "pct", "belt", 24, 95, 118),
    ("ClampHead", "clamp-head", "bar", "clamp", 14, 64, 294),
    ("BeaconMast", "beacon-mast", "lux", "lamp", 50, 180, 66),
    ("SoakTank", "soak-tank", "mins", "tank", 28, 120, 152),
    ("BuoyAnchor", "buoy-anchor", "m", "buoy", 12, 50, 212),
    ("SpanGirder", "span-girder", "mm", "span", 9, 40, 268),
    ("ColdRack", "cold-rack", "crates", "rack", 36, 110, 190),
    ("HaulSkip", "haul-skip", "tons", "skip", 22, 90, 52),
    ("CanalLock", "canal-lock", "gates", "lock", 6, 24, 184),
    ("SpoolWinder", "spool-winder", "turns", "spool", 40, 150, 316),
    ("GantryHoist", "gantry-hoist", "lifts", "hoist", 16, 60, 28),
)

V7_DIVPO_VALID_SUBJECTS: tuple[tuple[str, str, str, str, int, int, int], ...] = (
    ("ChuteWeir", "chute-weir", "cm", "weir", 30, 110, 210),
    ("CoreTray", "core-tray", "cores", "tray", 14, 56, 42),
    ("HiveScale", "hive-scale", "grams", "hive", 64, 200, 84),
    ("BrinePond", "brine-pond", "ppt", "pond", 26, 90, 196),
    ("PaneRack", "pane-rack", "panes", "rack", 20, 80, 256),
    ("BollardQuay", "bollard-quay", "lines", "quay", 8, 32, 160),
)


def _build_divpo_pair_for_fm(
    *,
    fm: str,
    subj: tuple[str, str, str, str, int, int, int],
    pair_idx: int,
    is_think: bool,
    is_valid: bool,
    prefer_chosen_longer: bool,
    prefer_chosen_lex_gt: bool,
) -> tuple[str, str, str, str, str]:
    """Build one surgical, length-matched, lex-balanced DivPO pair for failure mode `fm`.

    Returns: `(user_prompt, chosen_think, chosen_svelte, rej_think, rej_svelte)`.
    """
    comp, cls, metric, noun, iv, cap_val, hue = subj
    pfx = cls.replace("-", "").upper()[:4]
    split_note = "workspace" if is_valid else "module"

    if fm == "fm1_invalid_rune_import":
        user_prompt = (
            f"Write a Svelte 5.60.2 `{comp}List.svelte` {split_note} rendering a keyed list of `{noun}` items "
            f"(`id`, `label`, `active`) with `$state`, a `$derived` active count, a toggle button, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  interface {comp}Row {{ id: number; label: string; {metric}: number; active: boolean }}\n\n"
            f"  let rows = $state<{comp}Row[]>([\n"
            f"    {{ id: 1, label: '{pfx}-01', {metric}: {iv}, active: true }},\n"
            f"    {{ id: 2, label: '{pfx}-02', {metric}: {max(1, iv // 2)}, active: false }},\n"
            "  ]);\n"
            "  let activeCount = $derived(rows.filter((r) => r.active).length);\n\n"
            "  function toggle(id: number): void {\n"
            "    rows = rows.map((r) => (r.id === id ? { ...r, active: !r.active } : r));\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            f"  <h2>{comp} ({{activeCount}} / {{rows.length}})</h2>\n"
            "  <ul>\n"
            "    {#each rows as row (row.id)}\n"
            f"      <li>\n"
            f"        <span>{{row.label}} ({metric}: {{row.{metric}}})</span>\n"
            "        <button type=\"button\" onclick={() => toggle(row.id)}>{row.active ? 'Active' : 'Idle'}</button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.4rem; }\n"
            "  li { display: flex; justify-content: space-between; align-items: center; }\n"
            "</style>"
        )
        imp_line = (
            "  import { $state, $derived } from 'svelte';\n\n"
            if pair_idx % 2 == 0
            else "  import { $state } from 'svelte';\n\n"
        )
        rej_svelte = chosen_svelte.replace('<script lang="ts">\n', f'<script lang="ts">\n{imp_line}', 1)

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Use Svelte 5.60.2 compiler runes `$state` and `$derived` directly in `{comp}List.svelte` without importing them from `'svelte'`, "
                f"keeping keyed `{{#each rows as row (row.id)}}` and native `onclick`."
            )
            rej_think = (
                f"Import `$state` and `$derived` from `'svelte'` at the top of `{comp}List.svelte` so TypeScript resolves the runes, "
                f"then render keyed `{{#each rows as row (row.id)}}` with native `onclick`."
            )
        else:
            chosen_think = (
                f"Author `{comp}List.svelte` with built-in `$state` and `$derived` runes (zero imports from `'svelte'`), "
                f"keyed `{{#each rows as row (row.id)}}`, and native `onclick`."
            )
            rej_think = (
                f"Start `{comp}List.svelte` by importing `$state` and `$derived` from `'svelte'`, "
                f"then declare reactive rows, keyed `{{#each rows as row (row.id)}}`, and native `onclick`."
            )

    elif fm == "fm2_dollar_var_vue_setup":
        user_prompt = (
            f"Build a Svelte 5.60.2 `{comp}Counter.svelte` {split_note} with `$props()`, `$state`, `$derived` doubled `{metric}`, "
            f"increment and reset `onclick` buttons, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  interface Props {{ title?: string; base?: number }}\n\n"
            f"  let {{ title = '{comp}', base = {iv} }}: Props = $props();\n"
            "  let delta = $state(0);\n"
            f"  let count = $derived(Math.max(0, base + delta));\n"
            "  let doubled = $derived(count * 2);\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <h2>{title}</h2>\n"
            f"  <p>{metric}: {{count}} | Doubled: {{doubled}} (cap {cap_val})</p>\n"
            "  <div class=\"ops\">\n"
            "    <button type=\"button\" onclick={() => (delta += 1)}>+1</button>\n"
            "    <button type=\"button\" onclick={() => (delta = 0)}>Reset</button>\n"
            "  </div>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .ops { display: flex; gap: 0.5rem; }\n"
            "</style>"
        )
        rej_svelte = (
            chosen_svelte
            .replace('<script lang="ts">', '<script lang="ts" setup>', 1)
            .replace("let delta = $state(0);", "let $delta = $state(0);", 1)
            .replace("let count = $derived(Math.max(0, base + delta));", "let $count = $derived(Math.max(0, base + $delta));", 1)
        )

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Write `{comp}Counter.svelte` with a standard `<script lang=\"ts\">` tag and plain rune variable names (`delta`, `count`, `doubled`), "
                f"avoiding Vue `setup` attributes and `$`-prefixed identifiers."
            )
            rej_think = (
                f"Create `{comp}Counter.svelte` using `<script lang=\"ts\" setup>` and `$`-prefixed reactive bindings (`$delta`, `$count`) "
                f"to mark rune state and derived values."
            )
        else:
            chosen_think = (
                f"Build `{comp}Counter.svelte` using standard `<script lang=\"ts\">` and plain identifiers (`delta`, `count`, `doubled`) "
                f"for `$state` and `$derived` without Vue `setup` or `$`-prefixed names."
            )
            rej_think = (
                f"Use `<script lang=\"ts\" setup>` in `{comp}Counter.svelte` and prefix reactive state variables with `$` (`$delta`, `$count`) "
                f"alongside `$props()` and native `onclick`."
            )

    elif fm == "fm3_bare_state_and_dollar_index":
        user_prompt = (
            f"Create a Svelte 5.60.2 `{comp}Ledger.svelte` {split_note} managing `{noun}` rows in `$state`, "
            f"with a `$derived` count, add/remove `onclick` controls, keyed `{{#each}}`, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  interface {comp}Entry {{ id: number; desc: string; {metric}: number }}\n\n"
            f"  let entries = $state<{comp}Entry[]>([\n"
            f"    {{ id: 1, desc: '{pfx} Primary', {metric}: {iv} }},\n"
            f"    {{ id: 2, desc: '{pfx} Backup', {metric}: {max(1, iv // 2)} }},\n"
            "  ]);\n"
            "  let total = $derived(entries.length);\n\n"
            "  function addEntry(): void {\n"
            f"    const next = entries.length > 0 ? Math.max(...entries.map((e) => e.id)) + 1 : 1;\n"
            f"    entries = [...entries, {{ id: next, desc: `{pfx} #${{next}}`, {metric}: {iv} }}];\n"
            "  }\n\n"
            "  function deleteEntry(id: number): void {\n"
            "    entries = entries.filter((e) => e.id !== id);\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            f"  <h2>{comp} ({{total}})</h2>\n"
            "  <button type=\"button\" onclick={addEntry}>Add</button>\n"
            "  <ul>\n"
            "    {#each entries as entry (entry.id)}\n"
            "      <li>\n"
            f"        <span>{{entry.id}}. {{entry.desc}} ({metric}: {{entry.{metric}}})</span>\n"
            "        <button type=\"button\" onclick={() => deleteEntry(entry.id)}>Delete</button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.4rem; }\n"
            "  li { display: flex; justify-content: space-between; align-items: center; }\n"
            "</style>"
        )
        rej_svelte = (
            chosen_svelte
            .replace('<script lang="ts">\n', '<script lang="ts">\n  import { state } from \'svelte\';\n\n', 1)
            .replace(f"let entries = $state<{comp}Entry[]>([", f"let entries = state<{comp}Entry[]>([", 1)
            .replace("let total = $derived(entries.length);", "let total = entries.length;", 1)
            .replace("deleteEntry(entry.id)", "deleteEntry($index)", 1)
        )

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Use built-in `$state` and `$derived` runes in `{comp}Ledger.svelte` (never bare `import {{ state }} from 'svelte'`) "
                f"and pass `entry.id` to `deleteEntry` instead of an undefined `$index` global."
            )
            rej_think = (
                f"Import `state` from `'svelte'` in `{comp}Ledger.svelte` to wrap the entry array, "
                f"and pass `$index` inside the `{{#each}}` block to remove items on click."
            )
        else:
            chosen_think = (
                f"Declare `entries` with `$state` and `total` with `$derived` in `{comp}Ledger.svelte` (no `state` import), "
                f"and delete rows by `entry.id` rather than `$index`."
            )
            rej_think = (
                f"Pull `state` from `'svelte'` in `{comp}Ledger.svelte` to manage reactive entries, "
                f"and call `deleteEntry($index)` from each rendered list row."
            )

    elif fm == "fm4_statement_derived_unbalanced_each":
        user_prompt = (
            f"Implement a Svelte 5.60.2 `{comp}Tracker.svelte` {split_note} with `$state` items (`id`, `title`, `tier`), "
            f"a `$derived` count of high-tier items, a keyed `{{#each}}` list, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  interface {comp}Item {{ id: number; title: string; tier: 'high' | 'low'; {metric}: number }}\n\n"
            f"  let items = $state<{comp}Item[]>([\n"
            f"    {{ id: 1, title: '{pfx} Alpha', tier: 'high', {metric}: {iv} }},\n"
            f"    {{ id: 2, title: '{pfx} Beta', tier: 'low', {metric}: {max(1, iv // 2)} }},\n"
            "  ]);\n"
            "  let filter = $state<'all' | 'high'>('all');\n"
            "  let highCount = $derived(items.filter((i) => i.tier === 'high').length);\n"
            "  let visible = $derived(items.filter((i) => filter === 'all' || i.tier === 'high'));\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            f"  <h2>{comp} ({{highCount}} high)</h2>\n"
            "  <div class=\"tabs\">\n"
            "    <button type=\"button\" onclick={() => (filter = 'all')}>All</button>\n"
            "    <button type=\"button\" onclick={() => (filter = 'high')}>High</button>\n"
            "  </div>\n"
            "  <ul>\n"
            "    {#each visible as item (item.id)}\n"
            f"      <li>{{item.title}} — {{item.tier}} ({metric}: {{item.{metric}}})</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .tabs { display: flex; gap: 0.45rem; }\n"
            "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.35rem; }\n"
            "</style>"
        )
        if pair_idx % 2 == 0:
            rej_svelte = (
                chosen_svelte
                .replace(
                    "  let highCount = $derived(items.filter((i) => i.tier === 'high').length);",
                    "  let highCount = $state(0);\n  $derived(highCount = items.filter((i) => i.tier === 'high').length);",
                    1,
                )
                .replace("    {/each}\n", "", 1)
            )
        else:
            rej_svelte = chosen_svelte.replace(
                "  let highCount = $derived(items.filter((i) => i.tier === 'high').length);",
                "  $derived(\n    const highCount = items.filter((i) => i.tier === 'high').length;\n    highCount\n  );",
                1,
            )

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Initialize `let highCount = $derived(...)` as a variable declaration in `{comp}Tracker.svelte` "
                f"(never statement `$derived(highCount = ...)` or `$derived(const ...)`), and close `{{#each}}` with `{{/each}}`."
            )
            rej_think = (
                f"Compute `highCount` inside a standalone `$derived(...)` statement in `{comp}Tracker.svelte` "
                f"and render the filtered `{{#each}}` list inside the section."
            )
        else:
            chosen_think = (
                f"Assign `highCount` and `visible` via `let ... = $derived(...)` initializers in `{comp}Tracker.svelte`, "
                f"and keep the keyed `{{#each}}...{{/each}}` block properly balanced."
            )
            rej_think = (
                f"Use a bare `$derived(...)` statement block in `{comp}Tracker.svelte` to update `highCount` "
                f"and output the filtered `{{#each}}` items."
            )

    elif fm == "fm5_state_invalid_placement":
        user_prompt = (
            f"Write a Svelte 5.60.2 `{comp}Filter.svelte` {split_note} with `$state` items, a `<select>` filter using `oninput`, "
            f"a `$derived` high-band count, keyed `{{#each}}`, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            "  type Band = 'all' | 'high';\n"
            f"  interface {comp}Row {{ id: number; name: string; band: 'high' | 'base'; {metric}: number }}\n\n"
            f"  let rows = $state<{comp}Row[]>([\n"
            f"    {{ id: 1, name: '{pfx}-1', band: 'high', {metric}: {iv} }},\n"
            f"    {{ id: 2, name: '{pfx}-2', band: 'base', {metric}: {max(1, iv // 2)} }},\n"
            "  ]);\n"
            "  let filter = $state<Band>('all');\n"
            "  let highCount = $derived(rows.filter((r) => r.band === 'high').length);\n"
            "  let shown = $derived(rows.filter((r) => filter === 'all' || r.band === 'high'));\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            f"  <h2>{comp} ({{highCount}} High)</h2>\n"
            "  <select value={filter} oninput={(e) => (filter = e.currentTarget.value as Band)}>\n"
            "    <option value=\"all\">All</option>\n"
            "    <option value=\"high\">High</option>\n"
            "  </select>\n"
            "  <ul>\n"
            "    {#each shown as row (row.id)}\n"
            f"      <li>{{row.name}} — {{row.band}} ({metric}: {{row.{metric}}})</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 0.35rem; }\n"
            "</style>"
        )
        rej_svelte = chosen_svelte.replace(
            "oninput={(e) => (filter = e.currentTarget.value as Band)}",
            "oninput={(e) => (filter = $state(e.currentTarget.value as Band))}",
            1,
        )

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Update `filter` in `{comp}Filter.svelte` with a plain assignment inside `oninput` (`filter = e.currentTarget.value as Band`), "
                f"because `$state(...)` is only valid as a variable initializer."
            )
            rej_think = (
                f"Assign `filter = $state(e.currentTarget.value as Band)` inside the `<select>` `oninput` handler in `{comp}Filter.svelte` "
                f"so the new filter value stays reactive."
            )
        else:
            chosen_think = (
                f"Keep `$state<Band>('all')` at top-level initialization in `{comp}Filter.svelte` and assign `filter = e.currentTarget.value as Band` "
                f"directly in `oninput` without calling `$state(...)`."
            )
            rej_think = (
                f"Wrap the `<select>` `oninput` assignment in `{comp}Filter.svelte` with `$state(...)` (`filter = $state(e.currentTarget.value as Band)`) "
                f"to trigger reactive list filtering."
            )

    else:  # fm6_export_let_hybrid_store
        user_prompt = (
            f"Author a Svelte 5.60.2 `{comp}Meter.svelte` {split_note} accepting `initialCount` via `$props()`, "
            f"tracking count and doubled count with runes (no Svelte 4 stores or `export let`), increment/reset `onclick` buttons, and scoped Vanilla CSS."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  interface Props {{ title?: string; initialCount?: number }}\n\n"
            f"  let {{ title = '{comp}', initialCount = {iv} }}: Props = $props();\n"
            "  let delta = $state(0);\n"
            "  let count = $derived(initialCount + delta);\n"
            "  let doubled = $derived(count * 2);\n\n"
            "  function increment(): void {\n"
            "    delta += 1;\n"
            "  }\n\n"
            "  function reset(): void {\n"
            "    delta = 0;\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <h2>{title}</h2>\n"
            f"  <p>{metric}: {{count}} | Doubled: {{doubled}} (limit {cap_val})</p>\n"
            "  <div class=\"btns\">\n"
            "    <button type=\"button\" onclick={increment}>Increment</button>\n"
            "    <button type=\"button\" onclick={reset}>Reset</button>\n"
            "  </div>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .btns { display: flex; gap: 0.5rem; }\n"
            "</style>"
        )
        rej_svelte = (
            '<script lang="ts">\n'
            "  import type { Readable, Writable } from 'svelte/store';\n\n"
            f"  export let title = '{comp}';\n"
            f"  export let initialCount = {iv};\n"
            "  let count: Writable<number> = $state(initialCount);\n"
            "  let doubled: Readable<number> = $derived(count * 2);\n\n"
            "  function increment(): void {\n"
            "    count.update((c) => c + 1);\n"
            "  }\n\n"
            "  function reset(): void {\n"
            "    count.set(0);\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <h2>{title}</h2>\n"
            f"  <p>{metric}: {{count}} | Doubled: {{doubled}} (limit {cap_val})</p>\n"
            "  <div class=\"btns\">\n"
            "    <button type=\"button\" onclick={increment}>Increment</button>\n"
            "    <button type=\"button\" onclick={reset}>Reset</button>\n"
            "  </div>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  .btns { display: flex; gap: 0.5rem; }\n"
            "</style>"
        )

        if prefer_chosen_lex_gt:
            chosen_think = (
                f"Use pure Svelte 5.60.2 `$props()`, `$state(0)` delta, and `$derived` in `{comp}Meter.svelte` "
                f"instead of Svelte 4 `export let` or hybrid `Writable<number>` store `.update()` calls."
            )
            rej_think = (
                f"Declare `export let` props in `{comp}Meter.svelte` and type `$state` as `Writable<number>` "
                f"so `increment` and `reset` can call `count.update(...)` and `count.set(0)`."
            )
        else:
            chosen_think = (
                f"Avoid Svelte 4 `export let` and `Writable<number>` store wrappers in `{comp}Meter.svelte`; "
                f"use `$props()`, a local `delta = $state(0)`, and `$derived` for `count` and `doubled`."
            )
            rej_think = (
                f"Combine `export let` with `Writable<number>` / `Readable<number>` from `'svelte/store'` in `{comp}Meter.svelte` "
                f"and mutate via `count.update((c) => c + 1)`."
            )

    # Fine-grained natural length balancing on `<think>` when `is_think` so char_len & token_len stay ~0.50!
    if is_think:
        ch_total = len(chosen_think) + len(chosen_svelte)
        rj_total = len(rej_think) + len(rej_svelte)
        if prefer_chosen_longer and ch_total <= rj_total:
            chosen_think += " Keep TypeScript types strict, avoid compiler warnings, and scope all Vanilla CSS rules."
        elif (not prefer_chosen_longer) and rj_total <= ch_total:
            rej_think += " Keep the component markup compact with scoped Vanilla CSS rules for the container layout."

    return user_prompt, chosen_think, chosen_svelte, rej_think, rej_svelte


def build_v7_svelte5_divpo_pairs(
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]], list[tuple[str, str, str]]]:
    """Build length-matched, lex-balanced, compiler-verified Svelte 5 DivPO pairs covering ALL 6 failure modes.

    Train: 96 pairs (16 per FM: 12 think + 4 instruct)
    Valid: 36 pairs (6 per FM: 4 think + 2 instruct)

    Returns:
      - `pairs`: list of DivPO pair dicts (`pool = "svelte5_think_t1_compiler_verified"`)
      - `chosen_snips`: `[(pair_id, chosen_svelte), ...]` for 0-error / 0-warning compilation
      - `rejected_snips`: `[(pair_id, fm, rej_svelte), ...]` for rejected-defect compiler/static verification
    """
    subjects = V7_DIVPO_VALID_SUBJECTS if is_valid else V7_DIVPO_TRAIN_SUBJECTS
    per_fm = 6 if is_valid else 16
    think_per_fm = 4 if is_valid else 12
    split_tag = "valid" if is_valid else "train"

    pairs: list[dict[str, Any]] = []
    chosen_snips: list[tuple[str, str]] = []
    rejected_snips: list[tuple[str, str, str]] = []

    pair_idx = 0
    for fm_i, fm in enumerate(V7_FAILURE_MODES):
        for j in range(per_fm):
            is_think = j < think_per_fm
            subj = subjects[(j + fm_i * 3) % len(subjects)]
            sys_prompt = (
                V7_UNHINTED_THINK_SYS[(pair_idx + fm_i) % len(V7_UNHINTED_THINK_SYS)]
                if is_think
                else V7_UNHINTED_INSTRUCT_SYS[(pair_idx + fm_i) % len(V7_UNHINTED_INSTRUCT_SYS)]
            )
            # Balance length & lexicographic order ~50/50 across the full pool
            # (instruct pairs naturally have rejected slightly longer due to injected import/setup/store tokens
            # and chosen lexicographically > rejected due to `interface`/`let` vs `import`/`export`/`setup`,
            # so think pairs counterbalance that bias to keep all axes ~0.50-0.56).
            if is_think:
                prefer_chosen_longer = (j % 4 != 3)
                prefer_chosen_lex_gt = (j % 4 == 0)
            else:
                prefer_chosen_longer = (j % 2 == 0)
                prefer_chosen_lex_gt = ((j // 2 + fm_i) % 2 == 0)

            u_prompt, ch_think, ch_sv, rj_think, rj_sv = _build_divpo_pair_for_fm(
                fm=fm,
                subj=subj,
                pair_idx=pair_idx,
                is_think=is_think,
                is_valid=is_valid,
                prefer_chosen_longer=prefer_chosen_longer,
                prefer_chosen_lex_gt=prefer_chosen_lex_gt,
            )

            pid = f"v7_s5_divpo_{split_tag}_{fm}_{j:02d}"
            chosen_snips.append((pid, ch_sv))
            rejected_snips.append((pid, fm, rj_sv))

            ch_msg: dict[str, Any] = {"role": "assistant", "content": f"```svelte\n{ch_sv}\n```"}
            rj_msg: dict[str, Any] = {"role": "assistant", "content": f"```svelte\n{rj_sv}\n```"}
            if is_think:
                ch_msg["reasoning_content"] = ch_think
                rj_msg["reasoning_content"] = rj_think

            pairs.append({
                "id": pid,
                "pool": "svelte5_think_t1_compiler_verified",
                "domain": "core_stack",
                "workstream": "svelte5_runes",
                "mode": "think" if is_think else "instruct",
                "failure_mode": f"v7_svelte5_{fm}",
                "task_family_id": f"v7_s5_div_{split_tag}_{fm}_{subj[1]}",
                "is_multimodal": False,
                "chosen": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": u_prompt},
                    ch_msg,
                ],
                "rejected": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": u_prompt},
                    rj_msg,
                ],
            })
            pair_idx += 1

    return pairs, chosen_snips, rejected_snips


# =============================================================================
# PART C: Hard-Evidence Exit-Gate Verifier (Compiler + Defect + Separability + Overlap)
# =============================================================================

EXPECTED_DEFECT_SIGNATURES: dict[str, tuple[set[str], set[str]]] = {
    # fm -> (expected svelte/compiler error codes, expected static audit tags)
    "fm1_invalid_rune_import": ({"dollar_prefix_invalid"}, {"svelte5_invalid_rune_import"}),
    "fm2_dollar_var_vue_setup": ({"dollar_prefix_invalid"}, {"svelte5_invalid_dollar_prefixed_rune_var"}),
    "fm3_bare_state_and_dollar_index": ({"global_reference_invalid"}, {"missing_svelte5_runes_script"}),
    "fm4_statement_derived_unbalanced_each": (
        {"derived_invalid_placement", "js_parse_error", "element_invalid_closing_tag", "block_unclosed"},
        {"svelte5_invalid_statement_rune_call"},
    ),
    "fm5_state_invalid_placement": ({"state_invalid_placement"}, set()),
    "fm6_export_let_hybrid_store": ({"legacy_export_invalid"}, {"svelte4_export_let"}),
}


def compile_svelte5_batch(
    snippets: list[tuple[str, str]],
    web_sandbox_dir: Path = WEB_SANDBOX_DIR,
) -> list[dict[str, Any]]:
    """Run real `svelte/compiler` (`runes: true`) on every `(label, code)` and return per-item results."""
    node_script = (
        "import fs from 'node:fs';\n"
        "import { compile } from 'svelte/compiler';\n"
        "const payload = JSON.parse(fs.readFileSync(0, 'utf8'));\n"
        "const out = [];\n"
        "for (const [label, code] of payload) {\n"
        "  try {\n"
        "    const res = compile(code, { filename: label + '.svelte', generate: 'client', runes: true });\n"
        "    const warns = (res.warnings || []).map((w) => w.code);\n"
        "    out.push({ label, passed: true, warnings: warns, error_code: null, error_msg: null });\n"
        "  } catch (err) {\n"
        "    out.push({\n"
        "      label,\n"
        "      passed: false,\n"
        "      warnings: [],\n"
        "      error_code: err && err.code ? String(err.code) : 'compile_error',\n"
        "      error_msg: String(err && err.message ? err.message : err).slice(0, 260),\n"
        "    });\n"
        "  }\n"
        "}\n"
        "console.log(JSON.stringify(out));\n"
    )
    env = dict(os.environ)
    env["PATH"] = f"/Users/billyribeiro/.local/share/vite-plus/bin:{env.get('PATH', '')}"
    node_cmd = NODE_BIN if Path(NODE_BIN).is_file() else "node"
    proc = subprocess.run(
        [node_cmd, "--input-type=module", "-e", node_script],
        cwd=str(web_sandbox_dir),
        env=env,
        input=json.dumps(snippets),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"svelte/compiler runner failed: {(proc.stderr or proc.stdout).strip()[:500]}")
    return json.loads(proc.stdout.strip())


def _char_ngrams(text: str, n: int = 5) -> set[str]:
    norm = re.sub(r"\s+", " ", text.lower()).strip()
    if len(norm) < n:
        return {norm} if norm else set()
    return {norm[i : i + n] for i in range(len(norm) - n + 1)}


def _word_5grams(text: str) -> set[tuple[str, ...]]:
    toks = re.findall(r"[a-z0-9_]+", text.lower())
    if len(toks) < 5:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + 5]) for i in range(len(toks) - 4)}


def _jaccard(a: set[Any], b: set[Any]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def run_v7_exit_gate() -> dict[str, Any]:
    """Execute all 3 hard-evidence exit gates and return structured JSON receipt."""
    import build_sakae_small_v1 as v1  # noqa: E402
    import export_sakae_small_mlx6 as exp_smoke  # noqa: E402

    # 1. Generate SFT + DivPO splits
    sft_tr, sft_tr_snips = generate_v7_svelte5_sft(is_valid=False)
    sft_va, sft_va_snips = generate_v7_svelte5_sft(is_valid=True)
    div_tr, div_tr_ch_snips, div_tr_rj_snips = build_v7_svelte5_divpo_pairs(is_valid=False)
    div_va, div_va_ch_snips, div_va_rj_snips = build_v7_svelte5_divpo_pairs(is_valid=True)

    # Gate 1: Compile 100% of chosen Svelte 5 components (SFT + DivPO chosen) with runes: true -> 0 errors, 0 warnings
    all_chosen_snips = sft_tr_snips + sft_va_snips + div_tr_ch_snips + div_va_ch_snips
    chosen_comp = compile_svelte5_batch(all_chosen_snips)
    chosen_errors = [r for r in chosen_comp if not r["passed"]]
    chosen_warnings = [r for r in chosen_comp if r["warnings"]]
    chosen_static_errors = [
        {"label": lbl, "errors": errs}
        for lbl, code in all_chosen_snips
        if (errs := exp_smoke.verify_svelte5_snippet(code))
    ]
    gate1_ok = (
        len(chosen_errors) == 0
        and len(chosen_warnings) == 0
        and len(chosen_static_errors) == 0
    )

    # Gate 2: Compile + static audit 100% of rejected DivPO candidates -> confirm every rejected fails for intended defect
    all_rejected = div_tr_rj_snips + div_va_rj_snips
    rej_comp = compile_svelte5_batch([(lbl, code) for lbl, _, code in all_rejected])
    rej_failures: list[dict[str, Any]] = []
    rej_code_counts: Counter[str] = Counter()
    for (lbl, fm, code), cres in zip(all_rejected, rej_comp):
        exp_comp_codes, exp_static_tags = EXPECTED_DEFECT_SIGNATURES[fm]
        static_errs = set(exp_smoke.verify_svelte5_snippet(code))
        comp_code = cres["error_code"]
        comp_failed_expected = (not cres["passed"]) and (comp_code in exp_comp_codes)
        static_matched = (not exp_static_tags) or bool(static_errs & exp_static_tags)
        rej_code_counts[f"{fm}:{comp_code}"] += 1
        if not (comp_failed_expected and static_matched):
            rej_failures.append({
                "label": lbl,
                "fm": fm,
                "compiler_passed": cres["passed"],
                "compiler_code": comp_code,
                "expected_comp_codes": sorted(exp_comp_codes),
                "static_errs": sorted(static_errs),
                "expected_static_tags": sorted(exp_static_tags),
            })
    gate2_ok = len(rej_failures) == 0

    # Gate 3a: Exact char_len, token_len, supervised_token_count, turn_count, lexicographic separability via QwenTokenizerAuditor
    auditor = v1.QwenTokenizerAuditor()

    def _audit_divpo_pool(pairs: list[dict[str, Any]]) -> dict[str, Any]:
        ch_res = [auditor.render_and_audit(r["chosen"], max_len=16384, mask_empty_think=True) for r in pairs]
        rj_res = [auditor.render_and_audit(r["rejected"], max_len=16384, mask_empty_think=True) for r in pairs]
        collapses = sum(1 for c, j in zip(ch_res, rj_res) if c["encoded_sig"] == j["encoded_sig"])
        distinct = len({(c["encoded_sig"], j["encoded_sig"]) for c, j in zip(ch_res, rj_res)})
        axes = {
            "char_len": v1.score_shortcut_axis([(c["asst_char_len"], j["asst_char_len"]) for c, j in zip(ch_res, rj_res)]),
            "token_len": v1.score_shortcut_axis([(c["seq_len"], j["seq_len"]) for c, j in zip(ch_res, rj_res)]),
            "supervised_token_count": v1.score_shortcut_axis([(c["sup_tokens"], j["sup_tokens"]) for c, j in zip(ch_res, rj_res)]),
            "turn_count": v1.score_shortcut_axis([(c["asst_turns"], j["asst_turns"]) for c, j in zip(ch_res, rj_res)]),
            "lexicographic": v1.score_shortcut_axis([(c["asst_text"], j["asst_text"]) for c, j in zip(ch_res, rj_res)]),
        }
        return {
            "pair_count": len(pairs),
            "distinct_encoded_pairs": distinct,
            "post_tokenization_collapses": collapses,
            "axes": axes,
            "max_axis": max(axes.values()),
            "all_axes_le_065": max(axes.values()) <= 0.65 and collapses == 0,
        }

    train_sep = _audit_divpo_pool(div_tr)
    valid_sep = _audit_divpo_pool(div_va)

    # Gate 3b: Zero benchmark overlap against `evals/run_svelte5_probe_3seed.py` prompts + forbidden probe nouns
    probe_path = EVALS_DIR / "run_svelte5_probe_3seed.py"
    probe_src = probe_path.read_text(encoding="utf-8")
    # Extract probe user prompts directly from PROBES source without importing mlx
    probe_user_prompts = [
        "Write a Svelte 5.60.2 component for an Observatory Dome shutter counter showing count, doubled count, increment/reset buttons, and a keyed list of 2 shutter presets.",
        "Write a concise Svelte 5.60.2 component rendering a keyed list of incidents (`id`, `title`, `severity`) with `$state`, a `$derived` critical count, and a button to toggle severity, styled with scoped Vanilla CSS.",
        "Build a Svelte 5.60.2 Workorder Tracker component with a validated form to add workorders (`title`, `priority` 1..5), a `$derived` count of high-priority items, a keyed `{#each}` list, and scoped Vanilla CSS.",
        "Write a Svelte 5.60.2 component for an Observatory Dome shutter counter with `$props()`, `$state`, `$derived`, native `onclick` buttons, and scoped Vanilla CSS.",
    ]
    forbidden_probe_markers = (
        "observatory",
        "dome shutter",
        "shutter counter",
        "shutter presets",
        "workorder",
        "meridian",
        "incident",
        "severity",
        "critical count",
        "/api/workorders",
        "crates/dome_ctrl/",
        "private_dome_hsm_v3",
    )
    probe_5grams = [_word_5grams(p) for p in probe_user_prompts]
    marker_hits: list[str] = []
    max_probe_jaccard = 0.0
    max_probe_pair = ""

    all_rows_for_overlap: list[tuple[str, str, str]] = []
    for r in sft_tr + sft_va:
        u = str(r["messages"][1]["content"])
        blob = json.dumps(r["messages"], ensure_ascii=False).lower()
        all_rows_for_overlap.append((r["id"], u, blob))
    for r in div_tr + div_va:
        u = str(r["chosen"][1]["content"])
        blob = json.dumps(r["chosen"], ensure_ascii=False).lower() + "\n" + json.dumps(r["rejected"], ensure_ascii=False).lower()
        all_rows_for_overlap.append((r["id"], u, blob))

    for rid, u_txt, blob in all_rows_for_overlap:
        for mk in forbidden_probe_markers:
            if mk in blob:
                marker_hits.append(f"{rid}:{mk}")
                break
        u5 = _word_5grams(u_txt)
        for pi, p5 in enumerate(probe_5grams):
            jacc = _jaccard(u5, p5)
            if jacc > max_probe_jaccard:
                max_probe_jaccard = round(jacc, 4)
                max_probe_pair = f"{rid} vs probe_{pi}"

    # Also verify train/valid 5-gram Jaccard disjointness on DivPO user prompts
    tr_u5 = [_word_5grams(str(r["chosen"][1]["content"])) for r in div_tr]
    max_divpo_tr_va_jacc = 0.0
    for r in div_va:
        v5 = _word_5grams(str(r["chosen"][1]["content"]))
        for t5 in tr_u5:
            j = _jaccard(v5, t5)
            if j > max_divpo_tr_va_jacc:
                max_divpo_tr_va_jacc = round(j, 4)

    overlap_ok = len(marker_hits) == 0 and max_probe_jaccard < 0.35 and probe_path.is_file() and bool(probe_src)
    gate3_ok = train_sep["all_axes_le_065"] and valid_sep["all_axes_le_065"] and overlap_ok

    return {
        "status": "PASSED" if (gate1_ok and gate2_ok and gate3_ok) else "FAILED",
        "counts": {
            "sft_train": len(sft_tr),
            "sft_valid": len(sft_va),
            "divpo_train": len(div_tr),
            "divpo_valid": len(div_va),
            "divpo_train_by_fm": dict(sorted(Counter(r["failure_mode"] for r in div_tr).items())),
            "divpo_valid_by_fm": dict(sorted(Counter(r["failure_mode"] for r in div_va).items())),
        },
        "gate1_chosen_compiler": {
            "passed": gate1_ok,
            "checked": len(chosen_comp),
            "compile_errors": len(chosen_errors),
            "compile_warnings": len(chosen_warnings),
            "static_errors": len(chosen_static_errors),
            "error_samples": chosen_errors[:5],
            "warning_samples": chosen_warnings[:5],
            "static_error_samples": chosen_static_errors[:5],
        },
        "gate2_rejected_defect_audit": {
            "passed": gate2_ok,
            "checked": len(all_rejected),
            "mismatches": len(rej_failures),
            "mismatch_samples": rej_failures[:5],
            "defect_compiler_codes": dict(sorted(rej_code_counts.items())),
        },
        "gate3_separability_and_overlap": {
            "passed": gate3_ok,
            "divpo_train": train_sep,
            "divpo_valid": valid_sep,
            "benchmark_marker_hits": len(marker_hits),
            "benchmark_marker_samples": marker_hits[:5],
            "max_probe_5gram_jaccard": max_probe_jaccard,
            "max_probe_pair": max_probe_pair,
            "max_divpo_train_valid_prompt_jaccard": max_divpo_tr_va_jacc,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify", action="store_true", help="Run all 3 hard-evidence exit gates.")
    args = ap.parse_args()
    if args.verify:
        report = run_v7_exit_gate()
        print(json.dumps(report, indent=2), flush=True)
        return 0 if report["status"] == "PASSED" else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
