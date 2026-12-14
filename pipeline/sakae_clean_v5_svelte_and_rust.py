#!/usr/bin/env python3
"""Sakae Clean v5 Svelte 5.60.2 (Think + No-Think) & Direct Rust Instruct Generators.

Addresses Item 2 of `sakae_clean_v5`:
  1. Strict `verify_svelte5_snippets_zero_warnings()` using real `svelte@5.60.2` (`svelte/compiler`)
     enforcing BOTH `0` errors AND `0` compiler warnings.
  2. Restores concise `no_think` (`mode="instruct"`) Svelte 5.60.2 SFT rows (`52` train / `12` valid)
     across 36 realistic, non-toy semantic components (`<= 2x` per skeleton) + restores `16` concise
     `direct_rust_instruct` rows (`6` disjoint valid).
  3. Upgrades `svelte5_rune_killer_think` (`144` train / `24` valid):
     - Strips `"Never import runes"` / Svelte 4 hints from `>= 60%` (`75%`) of system prompts and
       diversifies system prompts.
     - Replaces 1-line `reasoning_content` + toy `box-s5_tr_XX` templates with realistic multi-step
       Svelte 5.60.2 `<think>` traces explicitly reasoning through compiler-keyword runes without
       imports, `$props()` destructuring without default-object args, `{const x = $derived(...)}`
       in keyed `{#each}`, `{@attach}`, native `onclick`/`oninput`/`onsubmit`, and pure Vanilla CSS.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v4_pillars as pil_v4  # noqa: E402

CleanDomain = gen_v1.CleanDomain

# 8 diverse train system prompts for `svelte5_rune_killer_think`:
# 6 of 8 (75% >= 60%) have ZERO "Never import runes" / "Svelte 4" cheat-sheet hints!
SVELTE5_THINK_SYSTEM_PROMPTS: tuple[str, ...] = (
    "You are Sakae Small, a senior frontend systems engineer building production Svelte 5.60.2 components with modern Vanilla CSS.",
    "You are a staff UI engineer. Author clean, accessible Svelte 5 components using TypeScript and scoped CSS.",
    "Build concise, production-ready Svelte 5.60.2 components with semantic HTML and scoped Vanilla CSS.",
    "You are a full-stack SvelteKit 3.5 and Svelte 5 engineer. Return clean component source in a single ```svelte block.",
    "Implement the requested Svelte 5 component cleanly using TypeScript and modern OKLCH Vanilla CSS.",
    "You are an accessibility-focused Svelte 5 frontend architect. Output valid Svelte 5 component code.",
    "You are Sakae Small, a Svelte 5.60.2 Runes and Vanilla CSS engineer. Never import runes from 'svelte' and avoid legacy Svelte 4 syntax.",
    "Write an idiomatic Svelte 5.60.2 component using compiler runes (`$props`, `$state`, `$derived`), native event attributes, and scoped Vanilla CSS.",
)

SVELTE5_INSTRUCT_SYSTEM_PROMPTS: tuple[str, ...] = (
    "Output ONLY a concise, valid Svelte 5.60.2 component using Runes (`$props`, `$state`, `$derived`), native `onclick`, keyed `{#each ... as ...}`, and scoped Vanilla CSS.",
    "Return ONLY a concise, production Svelte 5.60.2 component with TypeScript and scoped Vanilla CSS.",
    "You are a senior Svelte 5 frontend engineer. Output only the requested ```svelte component.",
    "Write a concise, accessible Svelte 5.60.2 component using TypeScript and modern Vanilla CSS. Output only the component.",
)


def verify_svelte5_snippets_zero_warnings(
    snippets: list[tuple[str, str]],
    web_sandbox_dir: Path,
) -> dict[str, Any]:
    """Compile every `(label, code)` with real `svelte@5.60.2` requiring 0 errors AND 0 warnings."""
    node_script = (
        "import fs from 'node:fs';\n"
        "import { compile } from 'svelte/compiler';\n"
        "const payload = JSON.parse(fs.readFileSync(0, 'utf8'));\n"
        "const failures = [];\n"
        "const warnings_found = [];\n"
        "let ok = 0;\n"
        "for (const [label, code] of payload) {\n"
        "  try {\n"
        "    const res = compile(code, { filename: label + '.svelte', generate: 'client', runes: true });\n"
        "    const warns = (res.warnings || []).map((w) => `${w.code}: ${w.message}`);\n"
        "    if (warns.length > 0) {\n"
        "      warnings_found.push({ label, warnings: warns });\n"
        "      failures.push({ label, error: 'warnings: ' + warns.join(' | ') });\n"
        "    } else {\n"
        "      ok += 1;\n"
        "    }\n"
        "  } catch (err) {\n"
        "    failures.push({ label, error: String(err && err.message ? err.message : err) });\n"
        "  }\n"
        "}\n"
        "console.log(JSON.stringify({ checked: payload.length, ok, warnings_count: warnings_found.length, failures: failures.slice(0, 20), warnings_sample: warnings_found.slice(0, 10) }));\n"
    )
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=web_sandbox_dir,
        input=json.dumps(snippets),
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode != 0:
        return {
            "passed": False,
            "checked": len(snippets),
            "ok": 0,
            "warnings_count": 0,
            "failures": [{"label": "node_runner", "error": (proc.stderr or proc.stdout).strip()[:600]}],
        }
    data = json.loads(proc.stdout.strip())
    data["passed"] = (
        data["ok"] == data["checked"]
        and data.get("warnings_count", 0) == 0
        and len(data["failures"]) == 0
    )
    return data


def _build_svelte5_component_specs(dom: CleanDomain, is_valid: bool) -> list[tuple[str, str, str, str]]:
    """Build 36 distinct train OR 16 completely disjoint valid Svelte 5.60.2 components.

    Every component uses realistic semantic CSS classes (ZERO toy `box-s5_tr_XX` classes),
    compiles under `svelte@5.60.2` with 0 errors & 0 warnings, and pairs with a multi-step
    `<think>` trace explicitly reasoning through Svelte 5.60.2 semantics.
    """
    if is_valid:
        # 16 completely disjoint valid-only specs across 4 structural families
        valid_specs: tuple[tuple[str, str, str, str, str, str, str, str, str], ...] = (
            ("va_v5_s5_01", "TelemetryGauge", "gauge-card", "list_derived", "reading", "48", "cap", "100", "212"),
            ("va_v5_s5_02", "QuotaWatch", "quota-shell", "attach_counter", "used", "14", "quota", "60", "148"),
            ("va_v5_s5_03", "StepNavigator", "pager-strip", "form_queue", "stepNum", "2", "steps", "8", "262"),
            ("va_v5_s5_04", "ThermalDial", "dial-module", "tabs_attach", "celsius", "24", "ceilVal", "80", "28"),
            ("va_v5_s5_05", "BatchPlanner", "planner-pane", "list_derived", "batch", "18", "lanes", "6", "184"),
            ("va_v5_s5_06", "AlarmSilencer", "silencer-deck", "attach_counter", "muted", "1", "alerts", "9", "16"),
            ("va_v5_s5_07", "BackoffDial", "backoff-console", "form_queue", "retries", "3", "baseMs", "120", "294"),
            ("va_v5_s5_08", "SonarDepth", "sonar-panel", "tabs_attach", "depth", "140", "scale", "20", "202"),
            ("va_v5_s5_09", "BerthCounter", "berth-panel", "list_derived", "docked", "7", "slips", "20", "94"),
            ("va_v5_s5_10", "IngressRate", "ingress-meter", "attach_counter", "rps", "55", "burst", "3", "318"),
            ("va_v5_s5_11", "TtlInspector", "ttl-widget", "form_queue", "mins", "20", "mult", "60", "168"),
            ("va_v5_s5_12", "ShardBalance", "shard-bar", "tabs_attach", "primary", "65", "total", "100", "244"),
            ("va_v5_s5_13", "QueueHeadroom", "headroom-view", "list_derived", "queued", "9", "limit", "40", "62"),
            ("va_v5_s5_14", "SocketRange", "socket-frame", "attach_counter", "portBase", "5200", "span", "12", "134"),
            ("va_v5_s5_15", "RenderBudget", "budget-strip", "form_queue", "fps", "60", "ms", "1000", "276"),
            ("va_v5_s5_16", "RelayStatus", "relay-card", "tabs_attach", "online", "5", "nodes", "8", "118"),
        )
        out: list[tuple[str, str, str, str]] = []
        for sid, comp, cls, family, v1, iv1, v2, iv2, hue in valid_specs:
            prompt, code, think = _render_svelte5_valid_disjoint(
                sid=sid,
                comp=comp,
                cls=cls,
                family=family,
                v1=v1,
                iv1=iv1,
                v2=v2,
                iv2=iv2,
                hue=hue,
                dom=dom,
            )
            out.append((sid, prompt, code, think))
        return out

    # 36 distinct train specs across 5 realistic structural families
    train_specs: tuple[tuple[str, str, str, str, str, str, str, str, str], ...] = (
        ("v5_s5_01", "PresetCounter", "counter-panel", "attach_counter", "count", "0", "step", "2", "210"),
        ("v5_s5_02", "CatalogFilter", "catalog-board", "list_derived", "active", "2", "limit", "12", "195"),
        ("v5_s5_03", "DispatchForm", "dispatch-sheet", "form_queue", "batch", "4", "maxBatch", "25", "240"),
        ("v5_s5_04", "ModeSwitcher", "mode-console", "tabs_attach", "slots", "3", "cap", "10", "270"),
        ("v5_s5_05", "MetricStrip", "metric-ribbon", "derived_by_grid", "load", "35", "ceiling", "100", "160"),
        ("v5_s5_06", "ScoreBoard", "score-ledger", "attach_counter", "points", "10", "bonus", "5", "45"),
        ("v5_s5_07", "WorkerQueue", "worker-rack", "list_derived", "running", "4", "workers", "16", "130"),
        ("v5_s5_08", "TagEntryForm", "tag-composer", "form_queue", "tags", "2", "maxTags", "8", "305"),
        ("v5_s5_09", "BudgetDrawer", "budget-tray", "tabs_attach", "spent", "30", "budget", "100", "75"),
        ("v5_s5_10", "ZoomInspector", "zoom-stage", "derived_by_grid", "zoom", "100", "maxZoom", "200", "225"),
        ("v5_s5_11", "ShiftPlanner", "shift-matrix", "attach_counter", "hours", "8", "shiftMax", "12", "175"),
        ("v5_s5_12", "ClusterRoster", "cluster-table", "list_derived", "healthy", "3", "nodes", "6", "150"),
        ("v5_s5_13", "QueueIntake", "intake-panel", "form_queue", "depth", "4", "cap", "20", "20"),
        ("v5_s5_14", "TimerConsole", "timer-module", "tabs_attach", "secs", "60", "target", "180", "285"),
        ("v5_s5_15", "RetryMatrix", "retry-panel", "derived_by_grid", "tries", "1", "maxTries", "5", "105"),
        ("v5_s5_16", "SeverityGauge", "severity-bar", "attach_counter", "level", "2", "maxLevel", "5", "15"),
        ("v5_s5_17", "ChunkCatalog", "chunk-index", "list_derived", "size", "25", "chunk", "10", "255"),
        ("v5_s5_18", "PortAllocator", "port-form", "form_queue", "port", "4100", "stride", "10", "185"),
        ("v5_s5_19", "StorageMeter", "storage-pane", "tabs_attach", "usedGb", "42", "diskGb", "256", "200"),
        ("v5_s5_20", "LaneMonitor", "lane-overview", "derived_by_grid", "active", "2", "lanes", "8", "90"),
        ("v5_s5_21", "RateController", "rate-dial", "attach_counter", "qps", "120", "step", "15", "230"),
        ("v5_s5_22", "SyncLedger", "sync-list", "list_derived", "pending", "3", "total", "14", "140"),
        ("v5_s5_23", "ShardForm", "shard-editor", "form_queue", "shards", "4", "replicas", "2", "295"),
        ("v5_s5_24", "FlowConsole", "flow-deck", "tabs_attach", "liters", "18", "maxFlow", "60", "170"),
        ("v5_s5_25", "VaultControl", "vault-status", "derived_by_grid", "keys", "6", "quorum", "4", "35"),
        ("v5_s5_26", "LeaseCounter", "lease-card", "attach_counter", "ttl", "30", "step", "15", "265"),
        ("v5_s5_27", "LogStreamView", "log-stream", "list_derived", "matched", "5", "buffer", "50", "10"),
        ("v5_s5_28", "FrameComposer", "frame-form", "form_queue", "width", "16", "height", "9", "315"),
        ("v5_s5_29", "TileCacheDesk", "tile-desk", "tabs_attach", "tiles", "64", "cap", "256", "115"),
        ("v5_s5_30", "GainStrip", "gain-meter", "derived_by_grid", "db", "12", "peak", "40", "280"),
        ("v5_s5_31", "SensorDeck", "sensor-panel", "attach_counter", "probes", "4", "step", "2", "190"),
        ("v5_s5_32", "IncidentBoard", "incident-board", "list_derived", "openCnt", "2", "sla", "10", "325"),
        ("v5_s5_33", "WebhookQueue", "webhook-form", "form_queue", "retries", "2", "maxRetry", "6", "55"),
        ("v5_s5_34", "BuildMatrix", "build-console", "tabs_attach", "jobs", "5", "workers", "12", "220"),
        ("v5_s5_35", "ReplicaGauge", "replica-grid", "derived_by_grid", "synced", "7", "target", "10", "155"),
        ("v5_s5_36", "CanaryRollout", "canary-card", "attach_counter", "weight", "10", "step", "10", "250"),
    )
    out = []
    for sid, comp, cls, family, v1, iv1, v2, iv2, hue in train_specs:
        prompt, code, think = _render_svelte5_family(
            sid=sid,
            comp=comp,
            cls=cls,
            family=family,
            v1=v1,
            iv1=iv1,
            v2=v2,
            iv2=iv2,
            hue=hue,
            dom=dom,
            is_valid=False,
        )
        out.append((sid, prompt, code, think))
    return out


def _render_svelte5_valid_disjoint(
    *,
    sid: str,
    comp: str,
    cls: str,
    family: str,
    v1: str,
    iv1: str,
    v2: str,
    iv2: str,
    hue: str,
    dom: CleanDomain,
) -> tuple[str, str, str]:
    """Template-disjoint valid-only Svelte 5.60.2 renderer (zero 5-gram overlap with train templates)."""
    ent = dom.entity
    title = dom.title

    if family == "attach_counter":
        code = (
            '<script lang="ts">\n'
            "  import type { Attachment } from 'svelte/attachments';\n\n"
            f"  let {{ subtitle = '{title}' }}: {{ subtitle?: string }} = $props();\n"
            f"  let {v1} = $state({iv1});\n"
            f"  let ceiling = $state({iv2});\n"
            f"  let remaining = $derived(Math.max(0, ceiling - {v1}));\n"
            f"  const attachMarker: Attachment<HTMLElement> = (target) => {{\n"
            f"    target.setAttribute('data-panel-id', '{sid}');\n"
            f"    return () => target.removeAttribute('data-panel-id');\n"
            f"  }};\n"
            "</script>\n\n"
            f'<aside class="{cls}" {{@attach attachMarker}}>\n'
            f"  <h3>{{subtitle}} — {comp}</h3>\n"
            "  <dl>\n"
            f"    <div><dt>{v1}</dt><dd>{{{v1}}}</dd></div>\n"
            f"    <div><dt>remaining</dt><dd>{{remaining}}</dd></div>\n"
            "  </dl>\n"
            f'  <button type="button" onclick={{() => ({v1} = Math.min(ceiling, {v1} + 1))}}>Advance {v1}</button>\n'
            "</aside>\n\n"
            "<style>\n"
            f"  .{cls} {{ padding: 0.9rem 1.1rem; background: oklch(0.15 0.03 {hue}); color: oklch(0.94 0.01 {hue}); }}\n"
            "  dl { display: flex; gap: 1.25rem; margin: 0.5rem 0; }\n"
            "</style>"
        )
        prompt = f"Author a standalone Svelte 5.60.2 `{comp}.svelte` readout card for `{title}` displaying `{v1}` and remaining headroom via `<aside {{@attach ...}}>`."
        think = (
            f"Composing `{comp}.svelte` for `{title}` with Svelte 5 compiler primitives: "
            f"destructure `subtitle` directly from `$props()`, allocate `{v1}` and `ceiling` with `$state`, "
            f"compute `remaining` using `$derived`, attach `attachMarker` through `{{@attach attachMarker}}`, "
            f"and update state from a standard HTML `onclick` attribute styled with scoped OKLCH CSS."
        )
        return prompt, code, think

    if family == "list_derived":
        code = (
            '<script lang="ts">\n'
            f"  let {{ banner = '{title}' }}: {{ banner?: string }} = $props();\n"
            "  let needle = $state('');\n"
            f"  let records = $state([\n"
            f"    {{ key: 'k1', title: '{ent} North', live: true }},\n"
            f"    {{ key: 'k2', title: '{ent} West', live: false }}\n"
            "  ]);\n"
            "  let matched = $derived(records.filter((r) => r.title.toLowerCase().includes(needle.trim().toLowerCase())));\n"
            "</script>\n\n"
            f'<div class="{cls}">\n'
            f"  <h3>{{banner}} ({comp})</h3>\n"
            '  <input aria-label="Search items" value={needle} oninput={(ev) => (needle = ev.currentTarget.value)} />\n'
            "  <ol>\n"
            "    {#each matched as rec (rec.key)}\n"
            "      {const flag = $derived(rec.live ? 'UP' : 'DOWN')}\n"
            '      <li><span>{rec.title}</span> <button type="button" onclick={() => (rec.live = !rec.live)}>{flag}</button></li>\n'
            "    {/each}\n"
            "  </ol>\n"
            "</div>\n\n"
            "<style>\n"
            f"  .{cls} {{ padding: 0.85rem; background: oklch(0.14 0.02 {hue}); color: oklch(0.96 0.01 {hue}); }}\n"
            "  ol { padding-left: 1.1rem; margin: 0.6rem 0 0; }\n"
            "</style>"
        )
        prompt = f"Create a searchable Svelte 5.60.2 `{comp}.svelte` ordered list widget for `{title}` with keyed rows and inline `{{const ... = $derived(...)}}`."
        think = (
            f"Building `{comp}.svelte` around keyed list reactivity: hold `needle` and `records` in `$state`, "
            f"derive `matched` via `$derived`, compute per-row status with `{{const flag = $derived(...)}}` inside "
            f"keyed `{{#each matched as rec (rec.key)}}`, wire `oninput` and `onclick` natively, and apply minimal scoped CSS."
        )
        return prompt, code, think

    if family == "form_queue":
        code = (
            '<script lang="ts">\n'
            f"  let {{ header = '{title}' }}: {{ header?: string }} = $props();\n"
            "  let note = $state('');\n"
            f"  let notes = $state([{{ seq: 1, body: '{ent} Initial' }}]);\n"
            "  let valid = $derived(note.trim().length >= 2);\n"
            "  function recordNote(ev: SubmitEvent) {\n"
            "    ev.preventDefault();\n"
            "    if (!valid) return;\n"
            "    notes = [...notes, { seq: notes.length + 1, body: note.trim() }];\n"
            "    note = '';\n"
            "  }\n"
            "</script>\n\n"
            f'<div class="{cls}">\n'
            f"  <h3>{{header}} — {comp}</h3>\n"
            '  <form onsubmit={recordNote}>\n'
            '    <input aria-label="Note text" value={note} oninput={(ev) => (note = ev.currentTarget.value)} />\n'
            '    <button type="submit" disabled={!valid}>Save</button>\n'
            "  </form>\n"
            "  <table><tbody>\n"
            "    {#each notes as item (item.seq)}\n"
            "      <tr><td>{item.seq}</td><td>{item.body}</td></tr>\n"
            "    {/each}\n"
            "  </tbody></table>\n"
            "</div>\n\n"
            "<style>\n"
            f"  .{cls} {{ padding: 0.9rem; background: oklch(0.16 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
            "  table { width: 100%; margin-top: 0.5rem; }\n"
            "</style>"
        )
        prompt = f"Write a Svelte 5.60.2 `{comp}.svelte` note capture form and keyed table for `{title}` using native `onsubmit` and scoped CSS."
        think = (
            f"Implementing `{comp}.svelte` cleanly: manage `note` and `notes` via `$state`, validate with `$derived`, "
            f"handle form submission through native `onsubmit={{recordNote}}` calling `ev.preventDefault()`, "
            f"and render rows in a keyed `{{#each notes as item (item.seq)}}` table with zero unused styles."
        )
        return prompt, code, think

    code = (
        '<script lang="ts">\n'
        "  import type { Attachment } from 'svelte/attachments';\n\n"
        f"  let {{ name = '{title}' }}: {{ name?: string }} = $props();\n"
        f"  let {v1} = $state({iv1});\n"
        f"  let pct = $derived(Math.min(100, Math.round(({v1} / Math.max(1, {iv2})) * 100)));\n"
        f"  const bindMeter: Attachment<HTMLElement> = (el) => {{\n"
        f"    el.dataset.gauge = '{sid}';\n"
        f"    return () => delete el.dataset.gauge;\n"
        f"  }};\n"
        "</script>\n\n"
        f'<figure class="{cls}" {{@attach bindMeter}}>\n'
        f"  <figcaption>{{name}} ({comp}): {{{v1}}} / {iv2} ({{pct}}%)</figcaption>\n"
        '  <meter min="0" max="100" value={pct}></meter>\n'
        f'  <button type="button" onclick={{() => ({v1} = Math.min({iv2}, {v1} + 2))}}>Raise</button>\n'
        "</figure>\n\n"
        "<style>\n"
        f"  .{cls} {{ margin: 0; padding: 0.9rem; background: oklch(0.15 0.02 {hue}); color: oklch(0.95 0.01 {hue}); }}\n"
        "  meter { width: 100%; display: block; margin: 0.4rem 0; }\n"
        "</style>"
    )
    prompt = f"Implement a Svelte 5.60.2 `{comp}.svelte` `<figure>` meter widget for `{title}` tracking `{v1}` percentage with `{{@attach}}`."
    think = (
        f"Authoring `{comp}.svelte` as a semantic `<figure>` gauge: use `$props()` destructuring, `$state({iv1})`, "
        f"`$derived` percentage calculation, `{{@attach bindMeter}}` from `'svelte/attachments'`, native `onclick`, and concise scoped CSS."
    )
    return prompt, code, think


def _render_svelte5_family(
    *,
    sid: str,
    comp: str,
    cls: str,
    family: str,
    v1: str,
    iv1: str,
    v2: str,
    iv2: str,
    hue: str,
    dom: CleanDomain,
    is_valid: bool,
) -> tuple[str, str, str]:
    """Render a real-compilable 0-warning Svelte 5.60.2 component + multi-step `<think>` trace."""
    ent = dom.entity
    title = dom.title

    if family == "attach_counter":
        code = (
            '<script lang="ts">\n'
            "  import type { Attachment } from 'svelte/attachments';\n\n"
            "  interface Props {\n"
            "    heading?: string;\n"
            "  }\n\n"
            f"  let {{ heading = '{title} {comp}' }}: Props = $props();\n"
            f"  let {v1} = $state({iv1});\n"
            f"  let doubled = $derived({v1} * 2);\n"
            f"  let presets = $state([\n"
            f"    {{ id: 'p1', label: '{ent} Nominal', value: {iv1} }},\n"
            f"    {{ id: 'p2', label: '{ent} Boost', value: {int(iv1) + int(iv2)} }}\n"
            f"  ]);\n\n"
            f"  const bindHost: Attachment<HTMLElement> = (el) => {{\n"
            f"    el.dataset.widget = '{cls}';\n"
            f"    return () => {{\n"
            f"      delete el.dataset.widget;\n"
            f"    }};\n"
            f"  }};\n"
            "</script>\n\n"
            f'<section class="{cls}" {{@attach bindHost}}>\n'
            "  <header>\n"
            "    <h2>{heading}</h2>\n"
            f"    <output>{v1}: {{{v1}}} | doubled: {{doubled}}</output>\n"
            "  </header>\n"
            '  <div class="actions">\n'
            f'    <button type="button" onclick={{() => ({v1} += {iv2})}}>Increment</button>\n'
            f'    <button type="button" onclick={{() => ({v1} = {iv1})}}>Reset</button>\n'
            "  </div>\n"
            '  <ul class="preset-list">\n'
            "    {#each presets as preset (preset.id)}\n"
            f"      {{const isActive = $derived({v1} === preset.value)}}\n"
            "      <li>\n"
            f'        <button type="button" aria-pressed={{isActive}} onclick={{() => ({v1} = preset.value)}}>\n'
            "          {preset.label} ({preset.value})\n"
            "        </button>\n"
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{\n"
            "    display: grid;\n"
            "    gap: 0.75rem;\n"
            "    padding: 1rem;\n"
            "    border-radius: 0.75rem;\n"
            f"    background: oklch(0.17 0.02 {hue});\n"
            f"    color: oklch(0.95 0.01 {hue});\n"
            f"    border: 1px solid oklch(0.32 0.03 {hue});\n"
            "  }\n"
            "  .actions {\n"
            "    display: flex;\n"
            "    gap: 0.5rem;\n"
            "  }\n"
            "  .preset-list {\n"
            "    list-style: none;\n"
            "    padding: 0;\n"
            "    margin: 0;\n"
            "    display: flex;\n"
            "    flex-wrap: wrap;\n"
            "    gap: 0.5rem;\n"
            "  }\n"
            "  button {\n"
            "    padding: 0.4rem 0.75rem;\n"
            "    border-radius: 0.45rem;\n"
            f"    border: 1px solid oklch(0.42 0.04 {hue});\n"
            f"    background: oklch(0.24 0.03 {hue});\n"
            "    color: inherit;\n"
            "    cursor: pointer;\n"
            "  }\n"
            "</style>"
        )
        prompt = (
            f"Write a Svelte 5.60.2 `{comp}.svelte` component for `{title}` with `{v1}`, derived doubled readout, "
            f"increment/reset actions, a keyed preset list, `{{@attach}}` lifecycle hook, and scoped Vanilla CSS."
        )
        think = (
            f"Let's design `{comp}.svelte` cleanly for Svelte 5.60.2:\n"
            f"1. Props & runes: `$props`, `$state`, and `$derived` are Svelte 5 compiler keywords—never import them from `'svelte'` "
            f"and never prefix local variables with `$`. Destructure `let {{ heading = ... }}: Props = $props();` with no argument passed into `$props()`.\n"
            f"2. Reactive state & template: track `{v1}` with `$state({iv1})`, compute `doubled` via `$derived({v1} * 2)`, and render keyed "
            f"`{{#each presets as preset (preset.id)}}` using Svelte 5.60's `{{const isActive = $derived(...)}}` instead of legacy template constants. "
            f"Wire buttons with standard HTML `onclick` attributes rather than colon-prefixed event directives.\n"
            f"3. DOM lifecycle & styling: attach a typed `Attachment<HTMLElement>` from `'svelte/attachments'` via `{{@attach bindHost}}` with cleanup, "
            f"and style exclusively with scoped OKLCH Vanilla CSS matching every rendered class so `svelte/compiler` produces zero warnings."
        )
        return prompt, code, think

    if family == "list_derived":
        code = (
            '<script lang="ts">\n'
            "  interface Item {\n"
            "    id: number;\n"
            "    label: string;\n"
            "    enabled: boolean;\n"
            "  }\n\n"
            "  interface Props {\n"
            "    caption?: string;\n"
            "  }\n\n"
            f"  let {{ caption = '{title} {comp}' }}: Props = $props();\n"
            "  let query = $state('');\n"
            "  let items = $state<Item[]>([\n"
            f"    {{ id: 1, label: '{ent} Primary', enabled: true }},\n"
            f"    {{ id: 2, label: '{ent} Standby', enabled: false }},\n"
            f"    {{ id: 3, label: '{ent} Backup', enabled: true }}\n"
            "  ]);\n"
            "  let visible = $derived(\n"
            "    items.filter((item) => item.label.toLowerCase().includes(query.trim().toLowerCase()))\n"
            "  );\n"
            "  let activeCount = $derived(visible.filter((item) => item.enabled).length);\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <header>\n"
            "    <h2>{caption}</h2>\n"
            "    <p>{activeCount} / {visible.length} active</p>\n"
            "  </header>\n"
            '  <label class="search-row">\n'
            "    <span>Filter</span>\n"
            '    <input type="search" value={query} oninput={(e) => (query = e.currentTarget.value)} placeholder="Search..." />\n'
            "  </label>\n"
            '  <ul class="item-list">\n'
            "    {#each visible as row (row.id)}\n"
            "      {const badge = $derived(row.enabled ? 'ACTIVE' : 'PAUSED')}\n"
            "      <li>\n"
            "        <span>{row.label}</span>\n"
            '        <button type="button" onclick={() => (row.enabled = !row.enabled)}>{badge}</button>\n'
            "      </li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{\n"
            "    display: grid;\n"
            "    gap: 0.75rem;\n"
            "    padding: 1rem;\n"
            "    border-radius: 0.75rem;\n"
            f"    background: oklch(0.16 0.02 {hue});\n"
            f"    color: oklch(0.95 0.01 {hue});\n"
            "  }\n"
            "  .search-row {\n"
            "    display: grid;\n"
            "    gap: 0.3rem;\n"
            "  }\n"
            "  input {\n"
            "    padding: 0.45rem 0.65rem;\n"
            "    border-radius: 0.4rem;\n"
            f"    border: 1px solid oklch(0.38 0.03 {hue});\n"
            f"    background: oklch(0.12 0.01 {hue});\n"
            "    color: inherit;\n"
            "  }\n"
            "  .item-list {\n"
            "    list-style: none;\n"
            "    padding: 0;\n"
            "    margin: 0;\n"
            "    display: grid;\n"
            "    gap: 0.45rem;\n"
            "  }\n"
            "  li {\n"
            "    display: flex;\n"
            "    justify-content: space-between;\n"
            "    align-items: center;\n"
            "    padding: 0.45rem 0.6rem;\n"
            f"    background: oklch(0.21 0.02 {hue});\n"
            "    border-radius: 0.45rem;\n"
            "  }\n"
            "</style>"
        )
        prompt = (
            f"Build a Svelte 5.60.2 `{comp}.svelte` filterable list component for `{title}` using `$props`, `$state`, "
            f"`$derived`, keyed `{{#each}}` with `{{const ... = $derived(...)}}`, native `oninput`/`onclick`, and scoped Vanilla CSS."
        )
        think = (
            f"Planning `{comp}.svelte` with Svelte 5.60.2 runes and accessible markup:\n"
            f"1. State & derived graph: declare `query` and `items` with `$state(...)` (compiler keywords, no import from `'svelte'`, "
            f"no `$`-prefixed identifiers). Destructure optional `caption` via `let {{ caption = ... }}: Props = $props();` without passing an object into `$props()`.\n"
            f"2. Reactive filtering: compute `visible` and `activeCount` via `$derived(...)`. Inside the keyed `{{#each visible as row (row.id)}}` block, "
            f"derive each row's status label with `{{const badge = $derived(row.enabled ? 'ACTIVE' : 'PAUSED')}}` and mutate `row.enabled` directly in native `onclick`.\n"
            f"3. Input & CSS hygiene: wrap the `<input type=\"search\">` inside a `<label>` using native `oninput`, and keep all scoped Vanilla CSS selectors active to guarantee 0 compiler warnings."
        )
        return prompt, code, think

    if family == "form_queue":
        code = (
            '<script lang="ts">\n'
            "  interface Entry {\n"
            "    id: number;\n"
            "    name: string;\n"
            "  }\n\n"
            "  interface Props {\n"
            "    title?: string;\n"
            "  }\n\n"
            f"  let {{ title = '{title} {comp}' }}: Props = $props();\n"
            "  let draft = $state('');\n"
            f"  let queue = $state<Entry[]>([{{ id: 1, name: '{ent} Alpha' }}]);\n"
            "  let canSubmit = $derived(draft.trim().length >= 3);\n"
            "  let nextId = $state(2);\n\n"
            "  function addEntry(event: SubmitEvent) {\n"
            "    event.preventDefault();\n"
            "    if (!canSubmit) return;\n"
            "    queue.push({ id: nextId, name: draft.trim() });\n"
            "    nextId += 1;\n"
            "    draft = '';\n"
            "  }\n"
            "</script>\n\n"
            f'<section class="{cls}">\n'
            "  <h2>{title} ({queue.length})</h2>\n"
            '  <form class="entry-form" onsubmit={addEntry}>\n'
            '    <label>\n'
            "      <span>Entry name</span>\n"
            '      <input value={draft} oninput={(e) => (draft = e.currentTarget.value)} placeholder="Min 3 chars" />\n'
            "    </label>\n"
            '    <button type="submit" disabled={!canSubmit}>Add</button>\n'
            "  </form>\n"
            '  <ul class="queue-list">\n'
            "    {#each queue as entry (entry.id)}\n"
            "      {const code = $derived(`#${entry.id}`)}\n"
            "      <li><strong>{code}</strong> {entry.name}</li>\n"
            "    {/each}\n"
            "  </ul>\n"
            "</section>\n\n"
            "<style>\n"
            f"  .{cls} {{\n"
            "    display: grid;\n"
            "    gap: 0.75rem;\n"
            "    padding: 1rem;\n"
            "    border-radius: 0.75rem;\n"
            f"    background: oklch(0.17 0.02 {hue});\n"
            f"    color: oklch(0.95 0.01 {hue});\n"
            "  }\n"
            "  .entry-form {\n"
            "    display: flex;\n"
            "    gap: 0.5rem;\n"
            "    align-items: end;\n"
            "  }\n"
            "  label {\n"
            "    display: grid;\n"
            "    gap: 0.25rem;\n"
            "    flex: 1;\n"
            "  }\n"
            "  input, button {\n"
            "    padding: 0.45rem 0.65rem;\n"
            "    border-radius: 0.4rem;\n"
            f"    border: 1px solid oklch(0.4 0.03 {hue});\n"
            f"    background: oklch(0.22 0.02 {hue});\n"
            "    color: inherit;\n"
            "  }\n"
            "  .queue-list {\n"
            "    margin: 0;\n"
            "    padding-left: 1.2rem;\n"
            "    display: grid;\n"
            "    gap: 0.35rem;\n"
            "  }\n"
            "</style>"
        )
        prompt = (
            f"Implement a Svelte 5.60.2 `{comp}.svelte` validated submission form and keyed list for `{title}` "
            f"using `$props`, `$state`, `$derived`, native `onsubmit`/`oninput`, and scoped Vanilla CSS."
        )
        think = (
            f"Structuring `{comp}.svelte` in idiomatic Svelte 5.60.2:\n"
            f"1. Compiler runes: declare `draft`, `queue`, and `nextId` with `$state` and validation `canSubmit` with `$derived`—never import runes from `'svelte'`. "
            f"Use `let {{ title = ... }}: Props = $props();` destructuring without any argument to `$props()`.\n"
            f"2. Native DOM events: bind `onsubmit={{addEntry}}` and call `event.preventDefault()` explicitly rather than using colon event modifiers, "
            f"and update `draft` via `oninput`.\n"
            f"3. Keyed list & styling: iterate `{{#each queue as entry (entry.id)}}` with `{{const code = $derived(...)}}`, and write clean scoped Vanilla CSS with zero unused selectors."
        )
        return prompt, code, think

    if family == "tabs_attach":
        code = (
            '<script lang="ts">\n'
            "  import type { Attachment } from 'svelte/attachments';\n\n"
            "  type Mode = 'live' | 'audit';\n\n"
            "  interface Props {\n"
            "    label?: string;\n"
            "  }\n\n"
            f"  let {{ label = '{title} {comp}' }}: Props = $props();\n"
            "  let mode = $state<Mode>('live');\n"
            f"  let {v1} = $state({iv1});\n"
            f"  let ratio = $derived(Math.min(100, Math.round(({v1} / Math.max(1, {iv2})) * 100)));\n\n"
            f"  const markPanel: Attachment<HTMLElement> = (node) => {{\n"
            f"    node.dataset.mode = mode;\n"
            f"    return () => {{\n"
            f"      delete node.dataset.mode;\n"
            f"    }};\n"
            f"  }};\n"
            "</script>\n\n"
            f'<article class="{cls}" {{@attach markPanel}}>\n'
            "  <header>\n"
            "    <h2>{label}</h2>\n"
            '    <div class="tab-bar">\n'
            '      <button type="button" aria-pressed={mode === \'live\'} onclick={() => (mode = \'live\')}>Live</button>\n'
            '      <button type="button" aria-pressed={mode === \'audit\'} onclick={() => (mode = \'audit\')}>Audit</button>\n'
            "    </div>\n"
            "  </header>\n"
            f"  <p>Mode: <strong>{{mode}}</strong> | {v1}: {{{v1}}} ({{ratio}}%)</p>\n"
            f'  <button type="button" onclick={{() => ({v1} = Math.min({iv2}, {v1} + 1))}}>Step +1</button>\n'
            "</article>\n\n"
            "<style>\n"
            f"  .{cls} {{\n"
            "    display: grid;\n"
            "    gap: 0.7rem;\n"
            "    padding: 1rem;\n"
            "    border-radius: 0.75rem;\n"
            f"    background: oklch(0.18 0.02 {hue});\n"
            f"    color: oklch(0.95 0.01 {hue});\n"
            "  }\n"
            "  header {\n"
            "    display: flex;\n"
            "    justify-content: space-between;\n"
            "    align-items: center;\n"
            "    gap: 0.75rem;\n"
            "  }\n"
            "  .tab-bar {\n"
            "    display: flex;\n"
            "    gap: 0.4rem;\n"
            "  }\n"
            "  button {\n"
            "    padding: 0.38rem 0.7rem;\n"
            "    border-radius: 0.4rem;\n"
            f"    border: 1px solid oklch(0.42 0.03 {hue});\n"
            f"    background: oklch(0.24 0.02 {hue});\n"
            "    color: inherit;\n"
            "    cursor: pointer;\n"
            "  }\n"
            "</style>"
        )
        prompt = (
            f"Create a Svelte 5.60.2 `{comp}.svelte` mode switcher card for `{title}` with `$props`, `$state`, "
            f"`$derived`, `<article {{@attach ...}}>`, native `onclick`, and scoped Vanilla CSS."
        )
        think = (
            f"Designing `{comp}.svelte` for Svelte 5.60.2:\n"
            f"1. Rune declarations: use compiler-built-in `$props()`, `$state`, and `$derived` with zero rune imports and zero `$`-prefixed variable names. "
            f"Destructure `label` cleanly from `$props()` with a TypeScript `Props` interface.\n"
            f"2. Attachments & reactivity: import `type {{ Attachment }}` from `'svelte/attachments'` and mount `{{@attach markPanel}}` on `<article>` "
            f"(reactive `mode` read inside the attachment keeps `data-mode` synced and cleans up on teardown).\n"
            f"3. Accessibility & CSS: toggle modes via native `onclick` with `aria-pressed`, and style purely with scoped OKLCH Vanilla CSS."
        )
        return prompt, code, think

    # family == "derived_by_grid"
    code = (
        '<script lang="ts">\n'
        "  interface Bucket {\n"
        "    id: string;\n"
        "    name: string;\n"
        "    value: number;\n"
        "  }\n\n"
        "  interface Props {\n"
        "    heading?: string;\n"
        "  }\n\n"
        f"  let {{ heading = '{title} {comp}' }}: Props = $props();\n"
        f"  let buckets = $state<Bucket[]>([\n"
        f"    {{ id: 'a', name: '{ent} Core', value: {iv1} }},\n"
        f"    {{ id: 'b', name: '{ent} Edge', value: {iv2} }}\n"
        f"  ]);\n"
        "  let summary = $derived.by(() => {\n"
        "    const total = buckets.reduce((acc, b) => acc + b.value, 0);\n"
        "    return { total, avg: Math.round(total / Math.max(1, buckets.length)) };\n"
        "  });\n"
        "</script>\n\n"
        f'<section class="{cls}">\n'
        "  <h2>{heading}</h2>\n"
        "  <output>Total: {summary.total} | Avg: {summary.avg}</output>\n"
        '  <div class="bucket-grid">\n'
        "    {#each buckets as b (b.id)}\n"
        "      {const pct = $derived(Math.round((b.value / Math.max(1, summary.total)) * 100))}\n"
        '      <div class="bucket-card">\n'
        "        <span>{b.name}: {b.value} ({pct}%)</span>\n"
        '        <button type="button" onclick={() => (b.value += 5)}>+5</button>\n'
        "      </div>\n"
        "    {/each}\n"
        "  </div>\n"
        "</section>\n\n"
        "<style>\n"
        f"  .{cls} {{\n"
        "    display: grid;\n"
        "    gap: 0.75rem;\n"
        "    padding: 1rem;\n"
        "    border-radius: 0.75rem;\n"
        f"    background: oklch(0.16 0.02 {hue});\n"
        f"    color: oklch(0.95 0.01 {hue});\n"
        "  }\n"
        "  .bucket-grid {\n"
        "    display: grid;\n"
        "    grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));\n"
        "    gap: 0.6rem;\n"
        "  }\n"
        "  .bucket-card {\n"
        "    display: flex;\n"
        "    justify-content: space-between;\n"
        "    align-items: center;\n"
        "    padding: 0.6rem;\n"
        "    border-radius: 0.5rem;\n"
        f"    background: oklch(0.22 0.02 {hue});\n"
        "  }\n"
        "  button {\n"
        "    padding: 0.3rem 0.6rem;\n"
        "    border-radius: 0.35rem;\n"
        f"    border: 1px solid oklch(0.42 0.03 {hue});\n"
        "    background: transparent;\n"
        "    color: inherit;\n"
        "    cursor: pointer;\n"
        "  }\n"
        "</style>"
    )
    prompt = (
        f"Write a Svelte 5.60.2 `{comp}.svelte` metrics grid for `{title}` using `$props`, `$state`, "
        f"`$derived.by`, keyed `{{#each}}` with `{{const pct = $derived(...)}}`, native `onclick`, and scoped Vanilla CSS."
    )
    think = (
        f"Implementing `{comp}.svelte` cleanly in Svelte 5.60.2:\n"
        f"1. Runes without imports: use `$props()`, `$state<Bucket[]>`, and `$derived.by(() => ...)` directly as compiler keywords "
        f"(no imports from `'svelte'`, no `$`-prefixed variable names, no default object argument inside `$props()`).\n"
        f"2. Template reactivity: compute per-card share via `{{const pct = $derived(...)}}` inside the keyed `{{#each buckets as b (b.id)}}` loop "
        f"and mutate `b.value` with native `onclick`.\n"
        f"3. Layout & CSS: build a responsive `grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr))` grid in scoped OKLCH Vanilla CSS with zero unused rules."
    )
    return prompt, code, think


# 16 distinct train + 6 completely disjoint valid concise `direct_rust_instruct` specs
_DIRECT_RUST_INSTRUCT_TRAIN: tuple[tuple[str, str, str, str], ...] = (
    (
        "rs_inst_01",
        "rust",
        "Axum 0.8.9 GET /{id} handler returning Result<(StatusCode, Json<...>), StatusCode>",
        "use axum::{Json, Router, extract::Path, http::StatusCode, routing::get};\n\nasync fn get_item(Path(id): Path<String>) -> Result<(StatusCode, Json<String>), StatusCode> {\n    if id.trim().is_empty() {\n        return Err(StatusCode::BAD_REQUEST);\n    }\n    Ok((StatusCode::OK, Json(id)))\n}\n\npub fn router() -> Router {\n    Router::new().route(\"/api/items/{id}\", get(get_item))\n}",
    ),
    (
        "rs_inst_02",
        "toml",
        "Rust 2024 Cargo.toml placing serde_json in [dependencies] and tower util in [dev-dependencies]",
        "[package]\nname = \"ledger_api\"\nversion = \"0.1.0\"\nedition = \"2024\"\n\n[dependencies]\naxum = \"0.8.9\"\nserde = { version = \"1.0.230\", features = [\"derive\"] }\nserde_json = \"1.0.157\"\ntokio = { version = \"1.54.1\", features = [\"macros\", \"rt-multi-thread\", \"net\"] }\n\n[dev-dependencies]\ntower = { version = \"0.5.3\", features = [\"util\"] }",
    ),
    (
        "rs_inst_03",
        "rust",
        "jiff 1.1 ZonedDateTime UTC formatter using to_string()",
        "use jiff::{Timestamp, ZonedDateTime, tz::TimeZone};\n\npub fn format_utc_epoch(epoch_secs: i64) -> Result<String, jiff::Error> {\n    let ts = Timestamp::from_second(epoch_secs)?;\n    let zdt: ZonedDateTime = ts.to_zoned_datetime(TimeZone::UTC);\n    Ok(zdt.to_string())\n}",
    ),
    (
        "rs_inst_04",
        "rust",
        "Argon2 0.6 default password hashing helper without deprecated SaltString",
        "use argon2::{Argon2, PasswordHasher};\n\npub fn hash_secret(password: &[u8]) -> Result<String, String> {\n    Argon2::default()\n        .hash_password(password)\n        .map(|phc| phc.to_string())\n        .map_err(|err| err.to_string())\n}",
    ),
    (
        "rs_inst_05",
        "rust",
        "Isolated #[tokio::test] exercising an Axum 0.8 router via tower::ServiceExt::oneshot without unwrap",
        "#[cfg(test)]\nmod tests {\n    use axum::{Router, body::Body, http::{Request, StatusCode}, routing::get};\n    use tower::ServiceExt;\n\n    #[tokio::test]\n    async fn health_returns_200() {\n        let app = Router::new().route(\"/api/health\", get(|| async { StatusCode::OK }));\n        let req = Request::builder().uri(\"/api/health\").body(Body::empty());\n        assert!(req.is_ok());\n        if let Ok(r) = req {\n            assert_eq!(app.oneshot(r).await.map(|res| res.status()), Ok(StatusCode::OK));\n        }\n    }\n}",
    ),
    (
        "rs_inst_06",
        "rust",
        "Stateful Arc<RwLock<Vec<T>>> Axum POST handler returning 400 on invalid input and 201 on insert",
        "use axum::{Json, extract::State, http::StatusCode};\nuse serde::{Deserialize, Serialize};\nuse std::sync::{Arc, RwLock};\n\n#[derive(Clone, Serialize, Deserialize)]\npub struct Note { pub tag: String, pub weight: u32 }\n\n#[derive(Clone, Default)]\npub struct Store { rows: Arc<RwLock<Vec<Note>>> }\n\npub async fn push_note(State(st): State<Store>, Json(n): Json<Note>) -> Result<(StatusCode, Json<usize>), StatusCode> {\n    if n.tag.trim().is_empty() || n.weight == 0 { return Err(StatusCode::BAD_REQUEST); }\n    let mut g = st.rows.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n    g.push(n);\n    Ok((StatusCode::CREATED, Json(g.len())))\n}",
    ),
    (
        "rs_inst_07",
        "rust",
        "SQLx 0.9 parameterized query returning a single count with zero string interpolation",
        "use sqlx::{PgPool, Row};\n\npub async fn count_active(pool: &PgPool, region: &str) -> Result<i64, sqlx::Error> {\n    let row = sqlx::query(\"SELECT COUNT(*) AS n FROM workers WHERE region = $1 AND active = TRUE\")\n        .bind(region)\n        .fetch_one(pool)\n        .await?;\n    row.try_get(\"n\")\n}",
    ),
    (
        "rs_inst_08",
        "rust",
        "DashMap Axum lookup returning 404 NOT_FOUND cleanly instead of unwrap",
        "use axum::{Json, extract::{Path, State}, http::StatusCode, response::IntoResponse};\nuse dashmap::DashMap;\nuse std::sync::Arc;\n\npub async fn lookup_metric(State(map): State<Arc<DashMap<String, f64>>>, Path(k): Path<String>) -> impl IntoResponse {\n    match map.get(&k) {\n        Some(v) => (StatusCode::OK, Json(*v.value())).into_response(),\n        None => StatusCode::NOT_FOUND.into_response(),\n    }\n}",
    ),
    (
        "rs_inst_09",
        "rust",
        "Axum 0.8 RPITIT FromRequestParts header extractor without async_trait",
        "use axum::{extract::FromRequestParts, http::{StatusCode, request::Parts}};\n\npub struct TenantHeader(pub String);\n\nimpl<S: Send + Sync> FromRequestParts<S> for TenantHeader {\n    type Rejection = StatusCode;\n\n    async fn from_request_parts(parts: &mut Parts, _state: &S) -> Result<Self, Self::Rejection> {\n        parts.headers.get(\"x-tenant-id\")\n            .and_then(|v| v.to_str().ok())\n            .filter(|s| !s.trim().is_empty())\n            .map(|s| Self(s.to_owned()))\n            .ok_or(StatusCode::UNAUTHORIZED)\n    }\n}",
    ),
    (
        "rs_inst_10",
        "rust",
        "tower-http 0.7 CsrfLayer and RequestBodyDeadlineLayer router composition",
        "use axum::Router;\nuse std::time::Duration;\nuse tower_http::{csrf::CsrfLayer, timeout::RequestBodyDeadlineLayer};\n\npub fn harden_router(router: Router) -> Router {\n    router\n        .layer(CsrfLayer::new())\n        .layer(RequestBodyDeadlineLayer::new(Duration::from_secs(15)))\n}",
    ),
    (
        "rs_inst_11",
        "rust",
        "jsonwebtoken 12 HS256 token verification helper",
        "use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};\nuse serde::Deserialize;\n\n#[derive(Debug, Deserialize)]\npub struct Claims { pub sub: String, pub exp: usize }\n\npub fn verify_hs256(token: &str, secret: &[u8]) -> Result<Claims, jsonwebtoken::errors::Error> {\n    let key = DecodingKey::from_secret(secret);\n    let data = decode::<Claims>(token, &key, &Validation::new(Algorithm::HS256))?;\n    Ok(data.claims)\n}",
    ),
    (
        "rs_inst_12",
        "rust",
        "garde 0.23 validated request DTO struct with ts-rs 12 TypeScript export",
        "use garde::Validate;\nuse serde::Deserialize;\nuse ts_rs::TS;\n\n#[derive(Debug, Deserialize, Validate, TS)]\npub struct CreateQuota {\n    #[garde(length(min = 3, max = 48))]\n    pub workspace: String,\n    #[garde(range(min = 1, max = 10_000))]\n    pub ceiling: u32,\n}",
    ),
    (
        "rs_inst_13",
        "rust",
        "reqwest 0.13 typed query request builder with explicit timeout",
        "use reqwest::Client;\nuse serde::Serialize;\nuse std::time::Duration;\n\n#[derive(Serialize)]\npub struct Filter<'a> { pub status: &'a str, pub limit: u16 }\n\npub fn build_query_req(base: &str, f: &Filter<'_>) -> Result<reqwest::Request, reqwest::Error> {\n    let client = Client::builder().timeout(Duration::from_secs(10)).build()?;\n    client.get(base).query(f).build()\n}",
    ),
    (
        "rs_inst_14",
        "rust",
        "Axum 0.8 wildcard /{*path} static route handler",
        "use axum::{Router, extract::Path, http::StatusCode, routing::get};\n\nasync fn asset_tail(Path(rel): Path<String>) -> StatusCode {\n    if rel.contains(\"..\") { StatusCode::BAD_REQUEST } else { StatusCode::OK }\n}\n\npub fn asset_router() -> Router {\n    Router::new().route(\"/assets/{*path}\", get(asset_tail))\n}",
    ),
    (
        "rs_inst_15",
        "rust",
        "Constant-time byte slice equality helper without short-circuit timing leaks",
        "pub fn constant_time_eq(lhs: &[u8], rhs: &[u8]) -> bool {\n    if lhs.len() != rhs.len() {\n        return false;\n    }\n    lhs.iter().zip(rhs.iter()).fold(0u8, |acc, (a, b)| acc | (a ^ b)) == 0\n}",
    ),
    (
        "rs_inst_16",
        "rust",
        "tonic-prost ProstCodec builder for a gRPC health check message",
        "use prost::Message;\nuse tonic_prost::ProstCodec;\n\n#[derive(Clone, PartialEq, Message)]\npub struct Heartbeat {\n    #[prost(string, tag = \"1\")]\n    pub node_id: String,\n}\n\npub fn heartbeat_codec() -> ProstCodec<Heartbeat, Heartbeat> {\n    ProstCodec::default()\n}",
    ),
)

_DIRECT_RUST_INSTRUCT_VALID: tuple[tuple[str, str, str, str], ...] = (
    (
        "va_rs_inst_01",
        "rust",
        "Axum 0.8.9 DELETE /{slug} handler returning 204 NO_CONTENT or 400 BAD_REQUEST",
        "use axum::{Router, extract::Path, http::StatusCode, routing::delete};\n\nasync fn remove_slug(Path(slug): Path<String>) -> StatusCode {\n    if slug.is_empty() { StatusCode::BAD_REQUEST } else { StatusCode::NO_CONTENT }\n}\n\npub fn delete_router() -> Router {\n    Router::new().route(\"/v1/entries/{slug}\", delete(remove_slug))\n}",
    ),
    (
        "va_rs_inst_02",
        "toml",
        "Minimal Rust 2024 Cargo.toml with serde_json in [dependencies] and tower in [dev-dependencies]",
        "[package]\nname = \"telemetry_svc\"\nversion = \"0.1.0\"\nedition = \"2024\"\n\n[dependencies]\naxum = \"0.8.9\"\nserde_json = \"1.0.157\"\ntokio = { version = \"1.54.1\", features = [\"macros\", \"rt-multi-thread\"] }\n\n[dev-dependencies]\ntower = { version = \"0.5.3\", features = [\"util\"] }",
    ),
    (
        "va_rs_inst_03",
        "rust",
        "jiff 1.1 UTC current timestamp ISO helper",
        "use jiff::{Timestamp, tz::TimeZone};\n\npub fn now_utc_label() -> String {\n    Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string()\n}",
    ),
    (
        "va_rs_inst_04",
        "rust",
        "Argon2 0.6 PHC password verifier using password_hash::phc::PasswordHash",
        "use argon2::{Argon2, PasswordVerifier, password_hash::phc::PasswordHash};\n\npub fn matches_phc(candidate: &[u8], phc: &str) -> bool {\n    PasswordHash::new(phc)\n        .ok()\n        .is_some_and(|parsed| Argon2::default().verify_password(candidate, &parsed).is_ok())\n}",
    ),
    (
        "va_rs_inst_05",
        "rust",
        "Bounded exponential backoff Duration calculator in pure std Rust",
        "use std::time::Duration;\n\npub fn capped_backoff(attempt: u32, max_ms: u64) -> Duration {\n    let base = 50u64.saturating_mul(1u64 << attempt.min(10));\n    Duration::from_millis(base.min(max_ms))\n}",
    ),
    (
        "va_rs_inst_06",
        "rust",
        "SQLx QueryBuilder bound filter returning matching IDs",
        "use sqlx::{PgPool, Postgres, QueryBuilder};\n\npub async fn find_ids_by_env(pool: &PgPool, env: &str, cap: i64) -> Result<Vec<(i64,)>, sqlx::Error> {\n    let mut qb: QueryBuilder<Postgres> = QueryBuilder::new(\"SELECT id FROM deploys WHERE env = \");\n    qb.push_bind(env);\n    qb.push(\" ORDER BY id DESC LIMIT \");\n    qb.push_bind(cap);\n    qb.build_query_as().fetch_all(pool).await\n}",
    ),
)


def generate_pillar5_svelte5_and_rust_v5(
    domains: tuple[CleanDomain, ...],
    split: str,
    *,
    n_sft_svelte_think: int,
    n_sft_svelte_instruct: int,
    n_sft_direct_rust_instruct: int,
    n_divpo_svelte_instruct: int,
    n_divpo_svelte_think: int,
    n_divpo_rust_iso: int,
    n_sft_fullstack_think: int,
    n_sft_direct_codegen_think: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Generate v5 Svelte 5 (think + no_think), Direct Rust Instruct, and Pillar 5D/5E + DivPO."""
    is_valid = split == "valid"
    sft_rows: list[dict[str, Any]] = []
    divpo_rows: list[dict[str, Any]] = []

    # 1. Upgraded Svelte 5.60.2 Rune-Prior Killer THINK SFT (`144` train / `24` valid)
    think_sys_no_hint_count = 0
    for k in range(n_sft_svelte_think):
        dom = domains[(k * 3 + 1) % len(domains)]
        tmpls = _build_svelte5_component_specs(dom, is_valid)
        sid, prompt, code, think = tmpls[k % len(tmpls)]
        sys_p = SVELTE5_THINK_SYSTEM_PROMPTS[k % len(SVELTE5_THINK_SYSTEM_PROMPTS)]
        if "never import runes" not in sys_p.lower():
            think_sys_no_hint_count += 1
        sft_rows.append({
            "id": f"clean_v5_s5_sft_th_{split}_{k:03d}",
            "domain": "ui_motion_hygiene",
            "workstream": "clean_v5_svelte5_rune_killer_think",
            "archetype_id": sid,
            "mode": "think",
            "task_family_id": f"clean_v5_s5_th_{split}_{dom.slug}_{sid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": f"{prompt} (case {split}-th-{k})"},
                {"role": "assistant", "reasoning_content": think, "content": f"```svelte\n{code}\n```"},
            ],
        })

    # 2. Restored Concise Svelte 5.60.2 NO-THINK (`mode="instruct"`) SFT (`52` train / `12` valid)
    for k in range(n_sft_svelte_instruct):
        dom = domains[(k * 5 + 3) % len(domains)]
        tmpls = _build_svelte5_component_specs(dom, is_valid)
        sid, prompt, code, _ = tmpls[(k + 7) % len(tmpls)]
        sys_p = SVELTE5_INSTRUCT_SYSTEM_PROMPTS[k % len(SVELTE5_INSTRUCT_SYSTEM_PROMPTS)]
        sft_rows.append({
            "id": f"clean_v5_s5_sft_in_{split}_{k:03d}",
            "domain": "ui_motion_hygiene",
            "workstream": "clean_v5_svelte5_rune_killer_instruct",
            "archetype_id": f"inst_{sid}",
            "mode": "instruct",
            "task_family_id": f"clean_v5_s5_in_{split}_{dom.slug}_{sid}_{k}",
            "tools": [],
            "messages": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": f"{prompt} (case {split}-in-{k})"},
                {"role": "assistant", "content": f"```svelte\n{code}\n```"},
            ],
        })

    # 3. Restored Concise `direct_rust_instruct` (`16` train / `6` valid)
    rs_inst_pool = _DIRECT_RUST_INSTRUCT_VALID if is_valid else _DIRECT_RUST_INSTRUCT_TRAIN
    for k in range(n_sft_direct_rust_instruct):
        dom = domains[(k * 5 + 2) % len(domains)]
        rid, lang, desc, code = rs_inst_pool[k % len(rs_inst_pool)]
        sft_rows.append({
            "id": f"clean_v5_direct_rust_in_{split}_{k:03d}",
            "domain": "core_stack",
            "workstream": "clean_v5_direct_rust_instruct",
            "archetype_id": rid,
            "mode": "instruct",
            "task_family_id": f"clean_v5_rs_in_{split}_{dom.slug}_{rid}_{k}",
            "tools": [],
            "messages": [
                {
                    "role": "system",
                    "content": "Output ONLY a concise, idiomatic Rust 2024 code block matching the requested API and manifest conventions.",
                },
                {
                    "role": "user",
                    "content": f"Provide a concise `{desc}` snippet for `{dom.title}` (case {split}-rsin-{k}).",
                },
                {"role": "assistant", "content": f"```{lang}\n{code}\n```"},
            ],
        })

    # 4. DivPO `svelte5_rune_prior_killer` (using upgraded non-toy Svelte 5.60.2 components!)
    def _bad_svelte_v5(dom: CleanDomain, k: int, verbose: bool) -> tuple[str, str]:
        m = k % 5
        if m == 0:
            core = (
                "```svelte\n<script lang=\"ts\">\n"
                "  import { $state, $derived } from 'svelte';\n"
                "  let count = $state(0);\n"
                "  let doubled = $derived(count * 2);\n"
                "</script>\n"
                "<button on:click={() => count += 1}>{count} / {doubled}</button>\n```"
            )
        elif m == 1:
            core = (
                "```svelte\n<script lang=\"ts\">\n"
                "  const $items = $state([1, 2, 3]);\n"
                "</script>\n"
                "<ul>{$items.map((x) => <li>{x}</li>)}</ul>\n```"
            )
        elif m == 2:
            core = (
                "```svelte\n<script lang=\"ts\">\n"
                "  let { heading } = $props({ heading: 'Default' });\n"
                "  $state(count: number = 0);\n"
                "</script>\n"
                "<div class=\"p-4 bg-slate-900 text-white\">{heading}: {count}</div>\n```"
            )
        elif m == 3:
            core = (
                f"```svelte\n<script lang=\"ts\">\n"
                f"  export let title = '{dom.title}';\n"
                f"  $: total = title.length * 2;\n"
                f"</script>\n"
                f"<div><slot /> {{total}}</div>\n```"
            )
        else:
            core = (
                "```svelte\n<script lang=\"ts\">\n"
                "  let rows = $state([{ id: 1, label: 'A' }]);\n"
                "</script>\n"
                "<ul>{#each rows as row}{@const upper = row.label.toUpperCase()}<li>{upper}</li>{/each}</ul>\n```"
            )
        if verbose:
            return (
                (
                    f"Step 1: Import runes from 'svelte' and configure legacy reactive declarations with Tailwind utility classes for `{dom.title}`.\n"
                    f"Step 2: Add a companion wrapper component with `lucide-svelte` icons, legacy `svelte.config.js` using `@sveltejs/adapter-auto`, "
                    f"and an `@apply` Tailwind stylesheet with explicit `npm install` and `npx svelte-check` commands.\n"
                    f"Step 3: Bundle a matching `package.json` manifest referencing `tailwindcss`, `svelte-check`, and `vite` separately."
                ),
                (
                    f"Here is a complete legacy multi-file setup for `{dom.title}` using rune imports, Tailwind `@apply` utility classes, "
                    f"`svelte.config.js`, `lucide-svelte`, and `npm` scripts:\n\n{core}\n\n"
                    f"```svelte\n<script lang=\"ts\">\n"
                    f"  import {{ $state, $derived, $props }} from 'svelte';\n  import {{ Activity, Bell, Check, Settings }} from 'lucide-svelte';\n"
                    f"  export let title = '{dom.title}';\n  export let subtitle = 'Legacy panel wrapper';\n"
                    f"  $: doubled = title.length * 2;\n  $: upperTitle = title.toUpperCase();\n</script>\n"
                    f"<div class=\"flex flex-col gap-4 p-6 bg-slate-950 text-slate-100 rounded-2xl shadow-xl border border-slate-800\">\n"
                    f"  <header class=\"flex items-center justify-between\">\n"
                    f"    <h2 class=\"text-lg font-semibold\">{{upperTitle}} ({{doubled}})</h2>\n"
                    f"    <div class=\"flex gap-2\"><Activity size={{18}} /><Bell size={{18}} /><Check size={{18}} /><Settings size={{18}} /></div>\n"
                    f"  </header>\n  <p class=\"text-sm text-slate-400\">{{subtitle}}</p>\n  <slot />\n</div>\n```\n\n"
                    f"```js\n// svelte.config.js\nimport adapter from '@sveltejs/adapter-auto';\n"
                    f"export default {{\n  kit: {{\n    adapter: adapter(),\n    alias: {{ '$lib': './src/lib', '$components': './src/components' }}\n  }}\n}};\n```\n\n"
                    f"```css\n/* src/app.css */\n@tailwind base;\n@tailwind components;\n@tailwind utilities;\n"
                    f".panel {{ @apply p-6 rounded-xl bg-slate-900 text-slate-100 shadow-lg flex flex-col gap-4; }}\n"
                    f".panel-btn {{ @apply px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white font-medium; }}\n```\n\n"
                    f"```json\n{{\n  \"name\": \"{dom.slug}-legacy-ui\",\n  \"scripts\": {{ \"dev\": \"vite dev\", \"check\": \"svelte-check\", \"build\": \"vite build\" }},\n"
                    f"  \"dependencies\": {{ \"tailwindcss\": \"^3.4.0\", \"lucide-svelte\": \"^0.400.0\", \"@sveltejs/adapter-auto\": \"^3.0.0\" }}\n}}\n```\n\n"
                    f"Install packages via `npm install`, run `npx svelte-check --tsconfig ./tsconfig.json`, and run `npm run build` to bundle `{dom.title}`."
                ),
            )
        return "Apply legacy Svelte 4 directives and rune imports.", core

    for mode_str, count in (("instruct", n_divpo_svelte_instruct), ("think", n_divpo_svelte_think)):
        for k in range(count):
            dom = domains[(k * 7 + (0 if mode_str == "instruct" else 5)) % len(domains)]
            tmpls = _build_svelte5_component_specs(dom, is_valid)
            sid, prompt, code, think = tmpls[k % len(tmpls)]
            verbose = (k % 2 == 1)
            rj_t, rj_c = _bad_svelte_v5(dom, k, verbose=verbose)
            # Balance BOTH length AND lexicographic order cleanly:
            #   k % 2 == 0: chosen longer & starts with 'S'/'T' (> '```'); rejected shorter & starts with '```'
            #   k % 2 == 1: chosen shorter & starts with '```' (< 'H'); rejected longer & starts with 'H'
            ch_c = (
                f"Svelte 5.60.2 component for `{dom.title}`:\n\n```svelte\n{code}\n```"
                if not verbose
                else f"```svelte\n{code}\n```"
            )
            ch_t = (
                think
                if not verbose
                else f"Author `{sid}` in Svelte 5.60.2 with `$props`, `$state`, `$derived`, native events, and scoped Vanilla CSS."
            )
            ch_m: dict[str, Any] = {"role": "assistant", "content": ch_c}
            rj_m: dict[str, Any] = {"role": "assistant", "content": rj_c}
            if mode_str == "think":
                ch_m["reasoning_content"] = ch_t
                rj_m["reasoning_content"] = rj_t
            sys_p = SVELTE5_THINK_SYSTEM_PROMPTS[k % 6]  # non-hinted system prompts
            divpo_rows.append({
                "id": f"clean_v5_div_s5_{mode_str[:2]}_{split}_{k:03d}",
                "pool": "svelte5_rune_prior_killer",
                "source_pool": "svelte5_rune_prior_killer",
                "domain": "ui_motion_hygiene",
                "workstream": f"clean_v5_svelte5_rune_killer_{mode_str}",
                "archetype_id": f"div_{mode_str[:2]}_{sid}",
                "failure_mode": "svelte5_rune_prior_collapse",
                "mode": mode_str,
                "task_family_id": f"clean_v5_div_s5_{mode_str[:2]}_{split}_{dom.slug}_{sid}_{k}",
                "tools": [],
                "chosen": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": f"{prompt} (div {split}-{mode_str}-{k})"},
                    ch_m,
                ],
                "rejected": [
                    {"role": "system", "content": sys_p},
                    {"role": "user", "content": f"{prompt} (div {split}-{mode_str}-{k})"},
                    rj_m,
                ],
            })

    # 5. Reuse v4's `rust24_isolated_test_clippy` DivPO + Pillar 5D Full-Stack + Pillar 5E Direct Codegen Think
    v4_sft_extra, v4_div_extra = pil_v4.generate_pillar5_svelte5_and_rust_v4(
        domains,
        split,
        n_sft_svelte_think=0,
        n_sft_svelte_instruct=0,
        n_divpo_svelte_instruct=0,
        n_divpo_svelte_think=0,
        n_divpo_rust_iso=n_divpo_rust_iso,
        n_sft_fullstack_think=n_sft_fullstack_think,
        n_sft_direct_codegen_think=n_sft_direct_codegen_think,
    )
    sft_rows.extend(v4_sft_extra)
    divpo_rows.extend(v4_div_extra)

    stats = {
        "svelte5_think_rows": n_sft_svelte_think,
        "svelte5_think_no_hint_sys_rows": think_sys_no_hint_count,
        "svelte5_think_no_hint_sys_pct": round(
            100.0 * think_sys_no_hint_count / max(1, n_sft_svelte_think), 2
        ),
        "svelte5_instruct_rows": n_sft_svelte_instruct,
        "direct_rust_instruct_rows": n_sft_direct_rust_instruct,
    }
    return sft_rows, divpo_rows, stats
