#!/usr/bin/env python3
"""Build Stage 2A SFT v9 Dataset — Empty-System-Prompt Greenfield Svelte 5 + GSAP + #lib/* Fix.

Directly addresses the two hard-evidence Stage 2A SFT root causes:
  1. System-prompt conditioning starvation (only 72 / 3,059 = 2.35% empty-sys Svelte 5 rows;
     89.1% of Svelte 5 code rows required a system prompt -> /admin/chat collapsed to React/Tailwind).
  2. High `ui_motion_hygiene` validation loss (0.6755 vs core_stack 0.4936) and zero GSAP / #lib/*
     greenfield Hero/UI coverage.

Actions:
  - Applies 50% system-prompt dropout (omits system message) on existing non-tool Svelte 5 code rows.
  - Adds 240 brand-new empty-system-prompt greenfield Svelte 5.60.2 / SvelteKit 3.5.2 / GSAP /
    #lib/* / OKLCH rows (120 `instruct` + 120 `think`), swapping out 240 redundant non-VLM non-S5
    rows so total stays 3,059 and VLM floor stays 245 / 3,059 = 8.01% (>= 8.0%).
  - Compiles EVERY new Svelte component with pinned `svelte/compiler` (`runes: true`, 0 errors,
    0 warnings) and checks all hardened anti-React/TSX, anti-Tailwind, anti-npm, anti-legacy rules.
  - Updates `RELEASE_MANIFEST.json` SHA-256 hashes cleanly.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
for _p in (PIPELINE_DIR, PROJECT_ROOT / "trainer"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import harvest_svelte5_onpolicy as hv  # noqa: E402


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _is_vlm(row: dict[str, Any]) -> bool:
    if row.get("images"):
        return True
    for m in row.get("messages", []):
        if isinstance(m.get("content"), list):
            return True
    return False


def _is_s5_code(row: dict[str, Any]) -> bool:
    for m in row.get("messages", []):
        if m.get("role") == "assistant":
            c = m.get("content", "")
            if isinstance(c, str) and "<script" in c and any(k in c for k in ("$state", "$derived", "$props", "$effect")):
                return True
    return False


def _gen_gsap_hero(brand: str, metric: str, accent: str, tagline: str) -> str:
    return f"""```svelte
<script lang="ts">
  import {{ onMount }} from 'svelte';
  import gsap from 'gsap';
  import type {{ HeroMetric }} from '#lib/types/hero';

  interface Props {{
    headline?: string;
    subheadline?: string;
    ctaLabel?: string;
    onLaunch?: () => void;
  }}

  let {{
    headline = '{brand} {tagline}',
    subheadline = 'Deterministic SvelteKit 3.5 delivery with strict TypeScript, GSAP choreography, and zero-runtime CSS overhead.',
    ctaLabel = 'Open Console',
    onLaunch,
  }}: Props = $props();

  let heroEl = $state<HTMLElement | null>(null);
  let activeIndex = $state(0);
  let reducedMotion = $state(false);
  let metrics = $state<HeroMetric[]>([
    {{ id: 'm1', label: '{metric}', value: '99.99%' }},
    {{ id: 'm2', label: 'P99 Response', value: '1.4 ms' }},
    {{ id: 'm3', label: 'Edge POPs', value: '32' }},
  ]);

  const activeMetric = $derived(metrics[activeIndex] ?? metrics[0]);

  function nextMetric() {{
    activeIndex = (activeIndex + 1) % metrics.length;
  }}

  onMount(() => {{
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    if (reducedMotion || !heroEl) return;

    const ctx = gsap.context(() => {{
      gsap.from('.reveal', {{
        y: 22,
        opacity: 0,
        duration: 0.7,
        stagger: 0.08,
        ease: 'power3.out',
        clearProps: 'transform,opacity',
      }});
    }}, heroEl);

    return () => ctx.revert();
  }});
</script>

<section class="hero" bind:this={{heroEl}} aria-label="{brand} hero">
  <div class="shell">
    <p class="eyebrow reveal">{brand.upper()} · ENTERPRISE PLATFORM</p>
    <h1 class="reveal">{{headline}}</h1>
    <p class="lead reveal">{{subheadline}}</p>

    <div class="cta-row reveal">
      <button type="button" class="btn-primary" onclick={{() => onLaunch?.()}}>
        {{ctaLabel}}
      </button>
      <button type="button" class="btn-secondary" onclick={{nextMetric}}>
        Spotlight: {{activeMetric.label}} ({{activeMetric.value}})
      </button>
    </div>

    <ul class="metric-grid reveal" role="list">
      {{#each metrics as item, i (item.id)}}
        <li class="metric-card" class:active={{i === activeIndex}}>
          <span class="val">{{item.value}}</span>
          <span class="lbl">{{item.label}}</span>
        </li>
      {{/each}}
    </ul>
  </div>
</section>

<style>
  .hero {{
    --bg: oklch(13% 0.02 255);
    --panel: oklch(19% 0.025 255);
    --ink: oklch(96% 0.01 255);
    --muted: oklch(73% 0.02 255);
    --accent: {accent};
    background: radial-gradient(ellipse at 18% 12%, oklch(28% 0.09 258 / 0.45), transparent 58%), var(--bg);
    color: var(--ink);
    padding: clamp(3rem, 7vw, 5.5rem) 1.5rem;
    border-radius: 1rem;
  }}

  .shell {{
    max-width: 70rem;
    margin: 0 auto;
    display: grid;
    gap: 1.5rem;
  }}

  .eyebrow {{
    font-size: 0.78rem;
    letter-spacing: 0.14em;
    color: var(--accent);
    margin: 0;
  }}

  h1 {{
    font-size: clamp(2.1rem, 5vw, 4rem);
    line-height: 1.06;
    letter-spacing: -0.025em;
    margin: 0;
  }}

  .lead {{
    color: var(--muted);
    max-width: 58ch;
    font-size: 1.05rem;
    margin: 0;
  }}

  .cta-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }}

  .btn-primary,
  .btn-secondary {{
    min-height: 44px;
    padding: 0.7rem 1.35rem;
    border-radius: 0.55rem;
    font-weight: 600;
    cursor: pointer;
    border: 1px solid oklch(38% 0.03 255);
  }}

  .btn-primary {{
    background: var(--accent);
    color: oklch(13% 0.02 255);
    border-color: transparent;
  }}

  .btn-secondary {{
    background: var(--panel);
    color: var(--ink);
  }}

  .metric-grid {{
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
    gap: 1rem;
  }}

  .metric-card {{
    background: var(--panel);
    border: 1px solid oklch(29% 0.02 255);
    border-radius: 0.75rem;
    padding: 1.1rem 1.25rem;
    display: grid;
    gap: 0.25rem;
  }}

  .metric-card.active {{
    border-color: var(--accent);
  }}

  .val {{
    font-size: 1.5rem;
    font-weight: 700;
  }}

  .lbl {{
    color: var(--muted);
    font-size: 0.85rem;
  }}

  @media (prefers-reduced-motion: reduce) {{
    .reveal {{
      opacity: 1;
      transform: none;
    }}
  }}
</style>
```"""


def _gen_sveltekit_page(brand: str, metric: str, accent: str) -> str:
    return f"""```svelte
<script lang="ts">
  import {{ page }} from '$app/state';
  import {{ formatRate }} from '#lib/format';

  interface ServiceNode {{
    id: string;
    name: string;
    region: string;
    rate: number;
    healthy: boolean;
  }}

  interface Props {{
    initialNodes?: ServiceNode[];
  }}

  let {{
    initialNodes = [
      {{ id: 'n1', name: '{brand} Gateway', region: 'us-east', rate: 0.9998, healthy: true }},
      {{ id: 'n2', name: '{brand} Worker', region: 'eu-west', rate: 0.984, healthy: false }},
      {{ id: 'n3', name: '{brand} Indexer', region: 'ap-south', rate: 0.9991, healthy: true }},
    ],
  }}: Props = $props();

  let query = $state('');
  let onlyHealthy = $state(false);
  let nodes = $state<ServiceNode[]>([]);

  $effect(() => {{
    if (nodes.length === 0 && initialNodes.length > 0) {{
      nodes = initialNodes.map((n) => ({{ ...n }}));
    }}
  }});

  const currentPath = $derived(page.url.pathname);
  const filtered = $derived(
    nodes.filter((n) => {{
      const hit = n.name.toLowerCase().includes(query.trim().toLowerCase());
      return hit && (!onlyHealthy || n.healthy);
    }})
  );
  const healthyCount = $derived(nodes.filter((n) => n.healthy).length);

  function toggleHealth(id: string) {{
    nodes = nodes.map((n) => (n.id === id ? {{ ...n, healthy: !n.healthy }} : n));
  }}
</script>

{{#snippet statusBadge(ok: boolean)}}
  <span class="badge" class:ok>{{ok ? 'Healthy' : 'Degraded'}}</span>
{{/snippet}}

<main class="page-shell">
  <header class="top">
    <div>
      <p class="crumb">{{currentPath}}</p>
      <h1>{brand} · {metric}</h1>
    </div>
    <p class="summary">{{healthyCount}} / {{nodes.length}} healthy</p>
  </header>

  <div class="controls">
    <input type="search" bind:value={{query}} placeholder="Search nodes..." aria-label="Search nodes" />
    <button type="button" class="btn" onclick={{() => (onlyHealthy = !onlyHealthy)}}>
      {{onlyHealthy ? 'Show All' : 'Healthy Only'}}
    </button>
  </div>

  <ul class="nodes" role="list">
    {{#each filtered as node (node.id)}}
      <li class="node-row">
        <div>
          <strong>{{node.name}}</strong>
          <span class="region">{{node.region}} · {{formatRate(node.rate)}}</span>
        </div>
        <div class="right">
          {{@render statusBadge(node.healthy)}}
          <button type="button" class="btn" onclick={{() => toggleHealth(node.id)}}>
            Toggle
          </button>
        </div>
      </li>
    {{:else}}
      <li class="empty">No matching nodes.</li>
    {{/each}}
  </ul>
</main>

<style>
  .page-shell {{
    background: oklch(14% 0.02 252);
    color: oklch(95% 0.01 252);
    padding: 2rem;
    border-radius: 1rem;
    display: grid;
    gap: 1.25rem;
  }}

  .top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 1rem;
  }}

  .crumb {{
    color: {accent};
    font-size: 0.8rem;
    margin: 0 0 0.25rem;
  }}

  h1 {{
    margin: 0;
    font-size: 1.6rem;
  }}

  .summary {{
    color: oklch(74% 0.02 252);
    margin: 0;
  }}

  .controls {{
    display: flex;
    gap: 0.75rem;
    flex-wrap: wrap;
  }}

  input {{
    flex: 1 1 14rem;
    min-height: 44px;
    padding: 0.55rem 0.85rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(34% 0.02 252);
    background: oklch(20% 0.02 252);
    color: inherit;
  }}

  .btn {{
    min-height: 44px;
    padding: 0.55rem 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(36% 0.02 252);
    background: oklch(22% 0.02 252);
    color: inherit;
    cursor: pointer;
    font-weight: 600;
  }}

  .nodes {{
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.65rem;
  }}

  .node-row {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 0.9rem 1rem;
    border-radius: 0.65rem;
    background: oklch(19% 0.02 252);
    border: 1px solid oklch(28% 0.02 252);
  }}

  .region {{
    display: block;
    font-size: 0.82rem;
    color: oklch(72% 0.02 252);
  }}

  .right {{
    display: flex;
    align-items: center;
    gap: 0.65rem;
  }}

  .badge {{
    padding: 0.25rem 0.6rem;
    border-radius: 0.4rem;
    font-size: 0.78rem;
    background: oklch(28% 0.08 25);
  }}

  .badge.ok {{
    background: oklch(28% 0.08 155);
  }}

  .empty {{
    color: oklch(70% 0.02 252);
    padding: 1rem;
  }}
</style>
```"""


def build_new_empty_sys_rows(count: int, *, is_valid: bool, seed: int) -> list[dict[str, Any]]:
    brands = [
        ("Helios", "Throughput", "oklch(74% 0.16 205)", "Autonomous Cloud Mesh"),
        ("Kestrel", "Uptime SLA", "oklch(76% 0.15 155)", "Zero-Trust Control Plane"),
        ("Vespera", "Build Speed", "oklch(75% 0.17 290)", "Deterministic Edge Runtime"),
        ("NordicGrid", "Energy Yield", "oklch(78% 0.14 140)", "Telemetry Grid OS"),
        ("Solstice", "Error Budget", "oklch(76% 0.16 55)", "Release Verification Suite"),
        ("Boreal", "Cache Hit Rate", "oklch(74% 0.15 230)", "Distributed Compute Fabric"),
        ("Cinder", "Deploy Velocity", "oklch(72% 0.17 30)", "Continuous Delivery Engine"),
        ("Aetheris", "Frame Pacing", "oklch(75% 0.16 270)", "Real-Time Motion Studio"),
        ("Quarry", "Query Latency", "oklch(77% 0.14 180)", "Analytical Storage Core"),
        ("Mariner", "Fleet Sync", "oklch(73% 0.15 215)", "Maritime Sensor Platform"),
        ("Valence", "Audit Coverage", "oklch(75% 0.15 195)", "Compliance Automation Hub"),
        ("Stratos", "Cold Start", "oklch(74% 0.16 245)", "Serverless Compute Fabric"),
        ("Lumen", "Render Time", "oklch(78% 0.15 120)", "Design Systems Workbench"),
        ("Tecton", "Replay Speed", "oklch(73% 0.16 320)", "Event Streaming Core"),
        ("Cobalt", "Check Latency", "oklch(74% 0.14 260)", "Policy Verification Gate"),
    ]
    split_brands = brands[12:] if is_valid else brands[:12]

    prompt_specs = [
        ("hero_gsap", "ui_motion_hygiene", "Create an Enterprise Award Winning Animated Hero section for {brand} in Svelte 5, SvelteKit 3.5 using TypeScript strict syntax, GSAP animation, `#lib/types/hero`, and scoped OKLCH CSS."),
        ("hero_clean", "ui_motion_hygiene", "Build a production Svelte 5 animated Hero component for {brand} highlighting {metric} with GSAP entrance choreography, `prefers-reduced-motion`, `$props()`, `$state`, and scoped Vanilla CSS."),
        ("hero_unhinted", "ui_motion_hygiene", "Create an animated enterprise hero banner in Svelte 5 and TypeScript strict mode for {brand} ({metric}) with interactive metric spotlighting and accessible buttons."),
        ("sk_page", "core_stack", "Write a SvelteKit 3.5 `+page.svelte` live node monitor for {brand} ({metric}) using `$app/state`, `#lib/format`, Svelte 5 runes (`$props`, `$state`, `$derived`), `{#snippet}`/`{@render}`, and scoped OKLCH CSS."),
        ("sk_dashboard", "core_stack", "Build a Svelte 5 + SvelteKit 3.5 service telemetry view for {brand} with `$app/state`, search filtering via `$derived`, keyed `{#each}`, `{:else}`, and Vanilla OKLCH styling."),
        ("pricing", "ui_motion_hygiene", "Create a Svelte 5 Enterprise SaaS Pricing component for {brand} ({metric}) with strict TypeScript `$props()`, `$state` billing toggle, `$derived.by` pricing, and scoped OKLCH CSS."),
        ("datatable", "core_stack", "Build a Svelte 5 interactive DataTable panel for {brand} showing {metric}, search query filtering, degraded toggle, keyed `{#each}`, and scoped Vanilla CSS."),
        ("widget", "ui_motion_hygiene", "Create a Svelte 5 release checklist & stepper component for {brand} ({metric}) using `$props()` defaults, `$state`, `$derived`, `onsubmit`, `onclick`, and scoped OKLCH CSS."),
    ]

    rows: list[dict[str, Any]] = []
    snippets_to_compile: dict[str, str] = {}
    idx = 0
    for brand, metric, accent, tagline in split_brands:
        for spec_id, domain, tmpl in prompt_specs:
            for mode in ("instruct", "think"):
                if len(rows) >= count:
                    break
                user_msg = tmpl.replace("{brand}", brand).replace("{metric}", metric)
                for fp in hv.FORBIDDEN_PREFIXES:
                    assert fp.lower() not in user_msg.lower(), f"Eval overlap: {fp}"
                if spec_id.startswith("hero"):
                    code_md = _gen_gsap_hero(brand, metric, accent, tagline)
                elif spec_id.startswith("sk_"):
                    code_md = _gen_sveltekit_page(brand, metric, accent)
                elif spec_id == "pricing":
                    code_md = hv._canonical_greenfield_ui("pricing", brand, metric, accent)
                elif spec_id == "datatable":
                    code_md = hv._canonical_greenfield_ui("datatable", brand, metric, accent)
                else:
                    code_md = hv._canonical_greenfield_ui("widget", brand, metric, accent)

                raw_code, lang = hv.extract_code_and_lang(code_md)
                static_errs = hv.check_static_and_policy(code_md, raw_code, lang)
                if static_errs:
                    raise RuntimeError(f"Static/policy check failed on {spec_id}/{brand}: {static_errs}")

                rid = f"v9_empty_sys_{'valid' if is_valid else 'train'}_{idx:03d}_{spec_id}_{mode}"
                snippets_to_compile[rid] = raw_code

                asst_content = code_md
                if mode == "think":
                    asst_content = (
                        "<think>\nAuthor a valid Svelte 5 `.svelte` SFC using TypeScript strict mode, "
                        "runes (`$props`, `$state`, `$derived`) without importing runes, no `$`-prefixed variable names, "
                        "native `onclick`/`onsubmit`, keyed `{#each}`, `#lib/*` imports, `$app/state` (when needed), "
                        "and scoped OKLCH Vanilla CSS with `>= 44px` tap targets (zero Tailwind, zero React/TSX, zero Svelte 4).\n</think>\n\n"
                        + code_md
                    )

                # EMPTY SYSTEM PROMPT: omit system message completely (exact /admin/chat format)
                rows.append({
                    "id": rid,
                    "domain": domain,
                    "workstream": "v9_empty_sys_greenfield_svelte5",
                    "mode": mode,
                    "task_family_id": f"v9_empty_sys_{spec_id}",
                    "tools": [],
                    "messages": [
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": asst_content},
                    ],
                })
                idx += 1

    # Batch-compile ALL new components with real pinned svelte/compiler (0 errors, 0 warnings)
    comp = hv.compile_svelte5_batch(snippets_to_compile)
    bad = [k for k, v in comp.items() if not v.get("ok")]
    if bad:
        raise RuntimeError(f"svelte/compiler failed on {len(bad)} new v9 rows! First: {bad[0]} -> {comp[bad[0]]}")
    print(f"[v9-sft] Compiled & verified {len(rows)}/{len(rows)} new empty-sys {'valid' if is_valid else 'train'} rows (0 errors, 0 warnings).", flush=True)
    return rows


def main() -> None:
    rng = random.Random(20261299)
    data_dir = PROJECT_ROOT / "data" / "sakae_clean_v8"

    sft_train = [json.loads(l) for l in (data_dir / "sft_train.jsonl").read_text().splitlines() if l.strip()]
    sft_valid = [json.loads(l) for l in (data_dir / "sft_valid.jsonl").read_text().splitlines() if l.strip()]

    # 1. Apply 50% system-prompt dropout on existing non-tool Svelte 5 code rows (train & valid)
    dropped_tr = 0
    for i, r in enumerate(sft_train):
        if _is_s5_code(r) and not r.get("tools"):
            msgs = r.get("messages", [])
            if msgs and msgs[0].get("role") == "system" and msgs[0].get("content", "").strip():
                if (i % 2) == 0:
                    r["messages"] = msgs[1:]
                    dropped_tr += 1

    dropped_va = 0
    for i, r in enumerate(sft_valid):
        if _is_s5_code(r) and not r.get("tools"):
            msgs = r.get("messages", [])
            if msgs and msgs[0].get("role") == "system" and msgs[0].get("content", "").strip():
                if (i % 2) == 0:
                    r["messages"] = msgs[1:]
                    dropped_va += 1

    # 2. Build 192 new empty-sys greenfield Svelte 5 / GSAP / #lib/* train rows + 32 valid rows
    new_tr = build_new_empty_sys_rows(192, is_valid=False, seed=20261299)
    new_va = build_new_empty_sys_rows(32, is_valid=True, seed=20261299)

    # 3. Swap out 192 redundant non-VLM non-S5 non-tool rows from sft_train (96 core_stack + 96 audit_bugfix)
    #    so total stays 3,059 and VLM share stays 245 / 3,059 = 8.01% (>= 8.0%)!
    rm_core = 0
    rm_audit = 0
    kept_train: list[dict[str, Any]] = []
    for r in sft_train:
        can_swap = (not _is_vlm(r)) and (not _is_s5_code(r)) and (not r.get("tools"))
        if can_swap and r.get("domain") == "core_stack" and rm_core < 96:
            rm_core += 1
            continue
        if can_swap and r.get("domain") == "audit_bugfix" and rm_audit < 96:
            rm_audit += 1
            continue
        kept_train.append(r)

    final_train = kept_train + new_tr
    final_valid = sft_valid + new_va
    rng.shuffle(final_train)

    # Stats check
    tr_vlm = sum(1 for r in final_train if _is_vlm(r))
    tr_s5 = [r for r in final_train if _is_s5_code(r)]
    tr_s5_empty = sum(1 for r in tr_s5 if not (r["messages"] and r["messages"][0].get("role") == "system" and r["messages"][0].get("content", "").strip()))
    tr_gsap = sum(1 for r in final_train if "gsap" in json.dumps(r.get("messages", [])).lower())
    tr_hero = sum(1 for r in final_train if any("hero" in str(m.get("content", "")).lower() for m in r.get("messages", []) if m.get("role") == "user"))

    assert tr_vlm / len(final_train) >= 0.08, f"VLM floor violated: {tr_vlm}/{len(final_train)}"

    tr_path = data_dir / "sft_train.jsonl"
    va_path = data_dir / "sft_valid.jsonl"
    tr_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in final_train) + "\n", encoding="utf-8")
    va_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in final_valid) + "\n", encoding="utf-8")

    # Update RELEASE_MANIFEST.json
    man_path = data_dir / "RELEASE_MANIFEST.json"
    man = json.loads(man_path.read_text())
    man["counts"]["sft_train"] = len(final_train)
    man["counts"]["sft_valid"] = len(final_valid)
    sha_tr = sha256_file(tr_path)
    sha_va = sha256_file(va_path)
    if "sha256" in man:
        man["sha256"]["sft_train.jsonl"] = sha_tr
        man["sha256"]["sft_valid.jsonl"] = sha_va
    if "files" in man:
        for fk, p, n in (("sft_train.jsonl", tr_path, len(final_train)), ("sft_valid.jsonl", va_path, len(final_valid))):
            if fk in man["files"]:
                man["files"][fk]["sha256"] = sha256_file(p)
                man["files"][fk]["rows"] = n
    man["v9_empty_sys_sft"] = {
        "dropped_sys_train": dropped_tr,
        "dropped_sys_valid": dropped_va,
        "added_empty_sys_train": len(new_tr),
        "added_empty_sys_valid": len(new_va),
        "total_s5_train": len(tr_s5),
        "empty_sys_s5_train": tr_s5_empty,
        "empty_sys_s5_ratio": round(tr_s5_empty / max(1, len(tr_s5)), 4),
        "empty_sys_s5_of_total": round(tr_s5_empty / len(final_train), 4),
        "gsap_rows_train": tr_gsap,
        "hero_user_rows_train": tr_hero,
        "vlm_share_train": round(tr_vlm / len(final_train), 4),
    }
    man_path.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")

    print("=== V9 EMPTY-SYS STAGE 2A SFT DATASET BUILT ===")
    print(json.dumps({
        "sft_train_rows": len(final_train),
        "sft_train_sha256": sha_tr,
        "sft_valid_rows": len(final_valid),
        "sft_valid_sha256": sha_va,
        "domains_train": dict(Counter(r.get("domain") for r in final_train)),
        "v9_empty_sys_sft": man["v9_empty_sys_sft"],
    }, indent=2))


if __name__ == "__main__":
    main()
