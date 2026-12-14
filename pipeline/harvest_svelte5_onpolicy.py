#!/usr/bin/env python3
"""Step 2 On-Policy Compiler-in-the-Loop Svelte 5.60.2 Harvest.

Samples live rollouts from the newly trained Stage 2A SFT anchor (MLX6) across
280 diverse, strictly disjoint Svelte 5.60.2 / SvelteKit 3.5.2 prompts (covering
open-ended greenfield UI sections like Hero/Pricing/Dashboard/Modal/Navbar/DataTable,
`$props()` defaults, `$state`/`$derived`, keyed `{#each}`, forms, and `+page.svelte`
with `$app/state`), compiles every rollout with pinned `svelte@5.60.2` (`runes: true`),
and builds on-policy DivPO pairs where `rejected` is an ACTUAL live compiler/policy
failure (including React/TSX & Tailwind collapse) and `chosen` is a 0-error, 0-warning
`svelte@5.60.2` compiler-verified component.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path("/Users/billyribeiro/sakae-small")
sys.path.insert(0, str(PROJECT_ROOT / "trainer"))
sys.path.insert(0, str(PROJECT_ROOT / "evals"))

import export_sakae_small_mlx6 as exp_smoke  # noqa: E402
import run_svelte5_probe_3seed as probe3  # noqa: E402

WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
NODE_BIN = "/Users/billyribeiro/.local/share/vite-plus/bin/node"

# Fail-closed React/TSX & Tailwind rejection patterns (Section 1B.4)
REACT_TSX_TAILWIND_RULES: list[tuple[str, str]] = [
    (r"```(?:tsx|jsx)\b", "react_tsx_code_fence"),
    (r"\bexport\s+default\s+function\b", "react_export_default_function"),
    (r"\breturn\s*\(\s*<[a-zA-Z]", "react_jsx_return"),
    (r"\bclassName\s*=", "react_classname_attr"),
    (r"\{\/\*", "react_jsx_comment"),
    (r"\.map\s*\([^)]*=>\s*\(?\s*<[a-zA-Z]", "react_jsx_map"),
    (r"['\"]svelte/internal['\"]", "hallucinated_svelte_internal"),
    (r"['\"]svelte/elements['\"]", "hallucinated_svelte_elements"),
    (r"['\"]svelte/reactivity\.js['\"]", "hallucinated_svelte_reactivity_js"),
    (r"\bfrom\s+['\"]react['\"]", "react_import"),
    (r"\bimport\s+type\s+\{[^}]*\}\s+from\s+['\"]svelte/store['\"]|\bfrom\s+['\"]svelte/store['\"]", "svelte4_store_import"),
    (r"\b(?:bg|text|border|ring|from|via|to)-(?:slate|zinc|gray|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose)-\d{2,3}\b", "tailwind_color_utility"),
    (r"\b(?:rounded-(?:xl|2xl|3xl|full)|backdrop-blur-(?:sm|md|lg|xl)|blur-(?:3xl|2xl|xl|\[[^\]]+\])|grid-cols-\d+|flex-col|px-\d+|py-\d+|gap-\d+|space-y-\d+|w-\d+\s+h-\d+)\b", "tailwind_layout_utility"),
    # Banned packages & legacy CLIs (Phase 1)
    (r"\b(?:clsx|tailwind-merge|postcss|autoprefixer|tailwindcss)\b", "banned_tailwind_pkg"),
    (r"\b(?:npm\s+(?:install|i|run|create|exec|ci)|npx\s+|yarn\s+(?:add|install|dev|create)|bun\s+(?:add|install|run|x|create))\b", "banned_pkg_manager_cli"),
    # Legacy SvelteKit 2 / non-standard aliases / legacy {@const} / svelte.config.* (Phase 1)
    (r"['\"](?:\$app/environment|\$app/stores|\$env/|(?:\$lib|\$components)/)", "legacy_sveltekit_or_alias"),
    (r"\bsvelte\.config\.(?:js|ts|mjs|cjs)\b|\{@const\s+", "legacy_svelte_config_or_at_const"),
    # Hallucinated @sveltejs/kit exports, React useState-on-$state, SolidJS, self-closing tags, external CDNs
    (r"\bimport\s*\{[^}]*\b(?:IntersectionObserver|useOnIntersection|createSignal|createEffect|PageServerLoad)\b[^}]*\}\s*from\s*['\"]@sveltejs/kit['\"]", "hallucinated_sveltekit_export"),
    (r"\bconst\s*\[\s*[a-zA-Z_]\w*\s*,\s*set[A-Z]\w*\s*\]\s*=\s*\$state\b", "react_usestate_destructure_on_rune"),
    (r"\bcreateSignal\s*\(|\$state\.update\s*\(", "invalid_solid_or_state_update"),
    (r"<(?:div|section|span|p|a|button|header|footer|main|article|aside|nav|ul|li|canvas|h[1-6])\b[^>]*/>", "element_invalid_self_closing_tag"),
    (r"(?:cdn\.tailwindcss\.com|unpkg\.com|cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com|fonts\.googleapis\.com|fonts\.gstatic\.com|esm\.sh|skypack\.dev|polyfill\.io|stackpath\.bootstrapcdn\.com)", "external_cdn_url"),
]

# Forbidden eval prompt prefixes (zero overlap guarantee)
FORBIDDEN_PREFIXES: list[str] = [
    "Write a Svelte 5.60.2 component for an Observatory Dome",
    "Write a concise Svelte 5.60.2 component rendering a keyed list of incidents",
    "Build a Svelte 5.60.2 Workorder Tracker component",
    "Observatory Dome shutter counter",
    "Workorder Tracker",
]

CODE_FENCE_ANY_RE = re.compile(r"```([a-zA-Z0-9_-]*)\s*\n(.*?)```", re.DOTALL)


def extract_code_and_lang(raw: str) -> tuple[str, str]:
    txt = raw
    if "</think>" in txt:
        txt = txt.split("</think>", 1)[1]
    matches = list(CODE_FENCE_ANY_RE.finditer(txt))
    for m in matches:
        if (m.group(1) or "").strip().lower() == "svelte":
            return m.group(2).strip(), "svelte"
    if matches:
        m = matches[0]
        return m.group(2).strip(), (m.group(1) or "").strip().lower()
    if "<script" in txt:
        return txt[txt.index("<script"):].strip(), "svelte"
    return txt.strip(), ""


def check_static_and_policy(raw_assistant: str, code: str, lang: str) -> list[str]:
    errs: list[str] = []
    visible = raw_assistant.split("</think>", 1)[1] if "</think>" in raw_assistant else raw_assistant
    if lang in ("tsx", "jsx", "react"):
        errs.append(f"wrong_fence_lang:{lang}")
    for pat, label in REACT_TSX_TAILWIND_RULES:
        if re.search(pat, visible):
            errs.append(label)
    errs.extend(exp_smoke.verify_svelte5_snippet(code))
    # Deduplicate preserving order
    seen: set[str] = set()
    out: list[str] = []
    for e in errs:
        if e not in seen:
            seen.add(e)
            out.append(e)
    return out


def compile_svelte5_batch(snippets: dict[str, str]) -> dict[str, dict[str, Any]]:
    """Compile a dict of {id: svelte_code} with pinned svelte@5.60.2 (`runes: true`)."""
    if not snippets:
        return {}
    js = r"""
import { compile } from 'svelte/compiler';
import fs from 'node:fs';
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = {};
for (const [id, code] of Object.entries(input)) {
  if (!code || !code.trim()) {
    out[id] = { ok: false, error: 'empty_code', warnings: [] };
    continue;
  }
  try {
    const res = compile(code, { filename: 'Component.svelte', runes: true, generate: 'client' });
    const warns = (res.warnings || []).map(w => `${w.code}: ${w.message}`);
    out[id] = { ok: warns.length === 0, error: null, warnings: warns };
  } catch (e) {
    out[id] = { ok: false, error: `${e.code || 'compile_error'}: ${e.message || String(e)}`, warnings: [] };
  }
}
process.stdout.write(JSON.stringify(out));
"""
    p = subprocess.run(
        [NODE_BIN, "--input-type=module", "-e", js],
        input=json.dumps(snippets),
        cwd=str(WEB_SANDBOX_DIR),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if p.returncode != 0:
        raise RuntimeError(f"svelte@5.60.2 batch compiler failed: {p.stderr[:500]}")
    return json.loads(p.stdout)


def _canonical_greenfield_ui(kind: str, brand: str, metric: str, accent: str) -> str:
    """Compiler-verified canonical Svelte 5.60.2 + OKLCH Vanilla CSS fallback component."""
    if kind == "hero":
        return f"""```svelte
<script lang="ts">
  interface Highlight {{
    id: string;
    label: string;
    value: string;
  }}

  interface Props {{
    headline?: string;
    subheadline?: string;
    ctaLabel?: string;
    onPrimaryAction?: () => void;
  }}

  let {{
    headline = '{brand} Autonomous Infrastructure',
    subheadline = 'Deterministic orchestration with sub-millisecond telemetry and zero-downtime rollouts.',
    ctaLabel = 'Launch Console',
    onPrimaryAction,
  }}: Props = $props();

  let activeIndex = $state(0);
  let motionEnabled = $state(true);
  let highlights = $state<Highlight[]>([
    {{ id: 'h1', label: '{metric}', value: '99.99%' }},
    {{ id: 'h2', label: 'P99 Latency', value: '1.8 ms' }},
    {{ id: 'h3', label: 'Active Regions', value: '24' }},
  ]);

  const activeHighlight = $derived(highlights[activeIndex] ?? highlights[0]);

  function cycleHighlight() {{
    activeIndex = (activeIndex + 1) % highlights.length;
  }}
</script>

<section class="hero" class:animated={{motionEnabled}} aria-label="Hero">
  <div class="hero-inner">
    <p class="eyebrow">{brand.upper()} · SVELTEKIT 3.5</p>
    <h1>{{headline}}</h1>
    <p class="subtitle">{{subheadline}}</p>

    <div class="actions">
      <button type="button" class="btn-primary" onclick={{() => onPrimaryAction?.()}}>
        {{ctaLabel}}
      </button>
      <button type="button" class="btn-ghost" onclick={{cycleHighlight}}>
        Focus: {{activeHighlight.label}} ({{activeHighlight.value}})
      </button>
      <button type="button" class="btn-ghost" onclick={{() => (motionEnabled = !motionEnabled)}}>
        Motion: {{motionEnabled ? 'On' : 'Reduced'}}
      </button>
    </div>

    <ul class="metrics" role="list">
      {{#each highlights as item, idx (item.id)}}
        <li class="metric-card" class:selected={{idx === activeIndex}}>
          <span class="metric-value">{{item.value}}</span>
          <span class="metric-label">{{item.label}}</span>
        </li>
      {{/each}}
    </ul>
  </div>
</section>

<style>
  .hero {{
    --surface: oklch(14% 0.02 255);
    --surface-elevated: oklch(20% 0.025 255);
    --ink: oklch(96% 0.01 255);
    --ink-muted: oklch(74% 0.02 255);
    --accent: {accent};
    background: radial-gradient(circle at 20% 15%, oklch(28% 0.09 260 / 0.45), transparent 55%), var(--surface);
    color: var(--ink);
    padding: clamp(2.5rem, 6vw, 5rem) 1.5rem;
    border-radius: 1rem;
  }}

  .hero-inner {{
    max-width: 68rem;
    margin: 0 auto;
    display: grid;
    gap: 1.5rem;
  }}

  .eyebrow {{
    font-size: 0.75rem;
    letter-spacing: 0.14em;
    color: var(--accent);
    margin: 0;
  }}

  h1 {{
    font-size: clamp(2rem, 5vw, 3.75rem);
    line-height: 1.08;
    margin: 0;
  }}

  .subtitle {{
    color: var(--ink-muted);
    max-width: 56ch;
    margin: 0;
  }}

  .actions {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }}

  .btn-primary,
  .btn-ghost {{
    min-height: 44px;
    padding: 0.65rem 1.25rem;
    border-radius: 0.5rem;
    font-weight: 600;
    cursor: pointer;
    border: 1px solid oklch(40% 0.03 255);
    transition: transform 180ms ease, background-color 180ms ease;
  }}

  .btn-primary {{
    background: var(--accent);
    color: oklch(14% 0.02 255);
    border-color: transparent;
  }}

  .btn-ghost {{
    background: var(--surface-elevated);
    color: var(--ink);
  }}

  .hero.animated .btn-primary:hover {{
    transform: translateY(-2px);
  }}

  .metrics {{
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(12rem, 1fr));
    gap: 1rem;
  }}

  .metric-card {{
    background: var(--surface-elevated);
    border: 1px solid oklch(30% 0.02 255);
    border-radius: 0.75rem;
    padding: 1rem 1.25rem;
    display: grid;
    gap: 0.25rem;
  }}

  .metric-card.selected {{
    border-color: var(--accent);
  }}

  .metric-value {{
    font-size: 1.5rem;
    font-weight: 700;
  }}

  .metric-label {{
    font-size: 0.85rem;
    color: var(--ink-muted);
  }}

  @media (prefers-reduced-motion: reduce) {{
    .btn-primary,
    .btn-ghost {{
      transition: none;
    }}
  }}
</style>
```"""
    elif kind == "pricing":
        return f"""```svelte
<script lang="ts">
  interface Tier {{
    id: string;
    name: string;
    monthly: number;
    seats: number;
  }}

  interface Props {{
    currency?: string;
    onSelectTier?: (tierId: string, annual: boolean) => void;
  }}

  let {{ currency = '$', onSelectTier }}: Props = $props();
  let annual = $state(true);
  let selectedId = $state('pro');
  let tiers = $state<Tier[]>([
    {{ id: 'starter', name: 'Starter', monthly: 29, seats: 3 }},
    {{ id: 'pro', name: '{brand} Pro', monthly: 89, seats: 15 }},
    {{ id: 'enterprise', name: 'Enterprise', monthly: 249, seats: 100 }},
  ]);

  const effectivePrice = $derived.by(() => {{
    const map: Record<string, number> = {{}};
    for (const t of tiers) {{
      map[t.id] = annual ? Math.round(t.monthly * 0.8) : t.monthly;
    }}
    return map;
  }});
</script>

<section class="pricing" aria-label="Pricing plans">
  <header class="pricing-header">
    <h2>{brand} Plans</h2>
    <button type="button" class="toggle" onclick={{() => (annual = !annual)}}>
      Billing: {{annual ? 'Annual (20% off)' : 'Monthly'}}
    </button>
  </header>

  <div class="grid">
    {{#each tiers as tier (tier.id)}}
      <article class="card" class:active={{selectedId === tier.id}}>
        <h3>{{tier.name}}</h3>
        <p class="price">{{currency}}{{effectivePrice[tier.id]}}/mo</p>
        <p class="meta">Up to {{tier.seats}} seats · {metric}</p>
        <button
          type="button"
          class="choose"
          onclick={{() => {{
            selectedId = tier.id;
            onSelectTier?.(tier.id, annual);
          }}}}
        >
          {{selectedId === tier.id ? 'Selected' : 'Choose Plan'}}
        </button>
      </article>
    {{/each}}
  </div>
</section>

<style>
  .pricing {{
    --bg: oklch(15% 0.02 250);
    --card: oklch(21% 0.02 250);
    --ink: oklch(95% 0.01 250);
    --accent: {accent};
    background: var(--bg);
    color: var(--ink);
    padding: 2rem;
    border-radius: 1rem;
  }}

  .pricing-header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    margin-bottom: 1.5rem;
  }}

  .toggle,
  .choose {{
    min-height: 44px;
    padding: 0.6rem 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(38% 0.03 250);
    background: var(--card);
    color: var(--ink);
    cursor: pointer;
    font-weight: 600;
  }}

  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(14rem, 1fr));
    gap: 1rem;
  }}

  .card {{
    background: var(--card);
    border: 1px solid oklch(30% 0.02 250);
    border-radius: 0.75rem;
    padding: 1.25rem;
    display: grid;
    gap: 0.75rem;
  }}

  .card.active {{
    border-color: var(--accent);
  }}

  .price {{
    font-size: 1.75rem;
    font-weight: 700;
    margin: 0;
  }}

  .meta {{
    color: oklch(72% 0.02 250);
    margin: 0;
  }}
</style>
```"""
    elif kind == "datatable":
        return f"""```svelte
<script lang="ts">
  interface Row {{
    id: string;
    service: string;
    region: string;
    status: 'healthy' | 'degraded';
    latencyMs: number;
  }}

  interface Props {{
    initialRows?: Row[];
  }}

  let {{
    initialRows = [
      {{ id: 'r1', service: '{brand} Edge', region: 'us-east', status: 'healthy', latencyMs: 12 }},
      {{ id: 'r2', service: '{brand} Queue', region: 'eu-west', status: 'degraded', latencyMs: 84 }},
      {{ id: 'r3', service: '{brand} Store', region: 'ap-south', status: 'healthy', latencyMs: 19 }},
    ],
  }}: Props = $props();

  let query = $state('');
  let onlyDegraded = $state(false);
  let rows = $state<Row[]>([]);

  $effect(() => {{
    if (rows.length === 0 && initialRows.length > 0) {{
      rows = initialRows.map((r) => ({{ ...r }}));
    }}
  }});

  const filtered = $derived(
    rows.filter((r) => {{
      const matchesText = r.service.toLowerCase().includes(query.trim().toLowerCase());
      const matchesStatus = !onlyDegraded || r.status === 'degraded';
      return matchesText && matchesStatus;
    }})
  );

  const degradedCount = $derived(rows.filter((r) => r.status === 'degraded').length);

  function toggleStatus(id: string) {{
    rows = rows.map((r) =>
      r.id === id ? {{ ...r, status: r.status === 'healthy' ? 'degraded' : 'healthy' }} : r
    );
  }}
</script>

<section class="panel">
  <div class="toolbar">
    <input type="search" bind:value={{query}} placeholder="Filter {brand} services..." aria-label="Filter services" />
    <button type="button" class="btn" onclick={{() => (onlyDegraded = !onlyDegraded)}}>
      {{onlyDegraded ? 'Show All' : `Degraded (${{degradedCount}})`}}
    </button>
  </div>

  <table>
    <thead>
      <tr>
        <th>Service</th>
        <th>Region</th>
        <th>{metric}</th>
        <th>Status</th>
      </tr>
    </thead>
    <tbody>
      {{#each filtered as row (row.id)}}
        <tr>
          <td>{{row.service}}</td>
          <td>{{row.region}}</td>
          <td>{{row.latencyMs}} ms</td>
          <td>
            <button type="button" class="pill" class:warn={{row.status === 'degraded'}} onclick={{() => toggleStatus(row.id)}}>
              {{row.status}}
            </button>
          </td>
        </tr>
      {{:else}}
        <tr><td colspan="4">No matching services.</td></tr>
      {{/each}}
    </tbody>
  </table>
</section>

<style>
  .panel {{
    background: oklch(16% 0.02 250);
    color: oklch(94% 0.01 250);
    padding: 1.5rem;
    border-radius: 0.75rem;
    display: grid;
    gap: 1rem;
  }}

  .toolbar {{
    display: flex;
    gap: 0.75rem;
    flex-wrap: wrap;
  }}

  input {{
    flex: 1 1 14rem;
    min-height: 44px;
    padding: 0.5rem 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(35% 0.02 250);
    background: oklch(21% 0.02 250);
    color: inherit;
  }}

  .btn,
  .pill {{
    min-height: 44px;
    padding: 0.5rem 0.9rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(38% 0.03 250);
    background: oklch(23% 0.02 250);
    color: inherit;
    cursor: pointer;
  }}

  .pill.warn {{
    border-color: {accent};
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
  }}

  th,
  td {{
    text-align: left;
    padding: 0.65rem 0.5rem;
    border-bottom: 1px solid oklch(28% 0.02 250);
  }}
</style>
```"""
    else:
        return f"""```svelte
<script lang="ts">
  interface Item {{
    id: string;
    label: string;
    done: boolean;
  }}

  interface Props {{
    heading?: string;
    initialStep?: number;
  }}

  let {{ heading = '{brand} Control', initialStep = 1 }}: Props = $props();
  let step = $state(0);
  let draft = $state('');
  let items = $state<Item[]>([
    {{ id: 'i1', label: '{metric} baseline check', done: true }},
    {{ id: 'i2', label: 'Verify deployment health', done: false }},
  ]);

  const effectiveStep = $derived(step === 0 ? initialStep : step);
  const completedCount = $derived(items.filter((x) => x.done).length);

  function addItem(event: SubmitEvent) {{
    event.preventDefault();
    const text = draft.trim();
    if (!text) return;
    items = [...items, {{ id: `i${{items.length + 1}}`, label: text, done: false }}];
    draft = '';
  }}

  function toggle(id: string) {{
    items = items.map((x) => (x.id === id ? {{ ...x, done: !x.done }} : x));
  }}
</script>

<section class="widget">
  <header class="head">
    <h2>{{heading}}</h2>
    <span class="badge">Step {{effectiveStep}} · {{completedCount}}/{{items.length}}</span>
  </header>

  <form class="row" onsubmit={{addItem}}>
    <input type="text" bind:value={{draft}} placeholder="Add item..." aria-label="New item" />
    <button type="submit" class="btn">Add</button>
    <button type="button" class="btn" onclick={{() => (step = effectiveStep + 1)}}>Next</button>
  </form>

  <ul class="list">
    {{#each items as item (item.id)}}
      <li>
        <button type="button" class="item-btn" class:done={{item.done}} onclick={{() => toggle(item.id)}}>
          {{item.done ? '✓' : '○'}} {{item.label}}
        </button>
      </li>
    {{/each}}
  </ul>
</section>

<style>
  .widget {{
    background: oklch(16% 0.02 255);
    color: oklch(95% 0.01 255);
    padding: 1.5rem;
    border-radius: 0.75rem;
    display: grid;
    gap: 1rem;
  }}

  .head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}

  .badge {{
    color: {accent};
    font-weight: 600;
  }}

  .row {{
    display: flex;
    gap: 0.5rem;
  }}

  input {{
    flex: 1;
    min-height: 44px;
    padding: 0.5rem 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(35% 0.02 255);
    background: oklch(21% 0.02 255);
    color: inherit;
  }}

  .btn,
  .item-btn {{
    min-height: 44px;
    padding: 0.5rem 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(36% 0.02 255);
    background: oklch(22% 0.02 255);
    color: inherit;
    cursor: pointer;
  }}

  .list {{
    list-style: none;
    padding: 0;
    margin: 0;
    display: grid;
    gap: 0.5rem;
  }}

  .item-btn.done {{
    border-color: {accent};
  }}
</style>
```"""


def build_prompt_bank(max_prompts: int, think_ratio: float = 0.5, empty_sys_ratio: float = 0.0, temps: tuple[float, float] = (0.7, 1.0)) -> list[dict[str, Any]]:
    """Generate 280 diverse, strictly disjoint Svelte 5.60.2 / SvelteKit 3.5.2 prompts."""
    brands = [
        ("Helios", "Throughput", "oklch(74% 0.16 205)"),
        ("Kestrel", "Uptime SLA", "oklch(76% 0.15 155)"),
        ("Vespera", "Build Speed", "oklch(75% 0.17 290)"),
        ("NordicGrid", "Energy Yield", "oklch(78% 0.14 140)"),
        ("Solstice", "Error Budget", "oklch(76% 0.16 55)"),
        ("Boreal", "Cache Hit Rate", "oklch(74% 0.15 230)"),
        ("Cinder", "Deploy Velocity", "oklch(72% 0.17 30)"),
        ("Aetheris", "Frame Pacing", "oklch(75% 0.16 270)"),
        ("Quarry", "Query Latency", "oklch(77% 0.14 180)"),
        ("Mariner", "Fleet Sync", "oklch(73% 0.15 215)"),
    ]

    sys_unhinted_a = (
        "You are a senior frontend systems engineer. Output ONLY a single valid Svelte 5.60.2 "
        "`.svelte` component using TypeScript strict syntax and scoped Vanilla CSS."
    )
    sys_unhinted_b = (
        "Output ONLY a concise, valid Svelte 5.60.2 component using Runes (`$props`, `$state`, `$derived`), "
        "native event attributes, keyed `{#each}`, and scoped Vanilla OKLCH CSS."
    )
    sys_hinted = (
        "You are Sakae Small, a Svelte 5.60.2 and SvelteKit 3.5.2 engineer. "
        "Never import runes from 'svelte', never `$`-prefix rune variable names, never emit React/TSX or Tailwind."
    )

    templates: list[tuple[str, str, str]] = [
        # (category, kind_for_fallback, user_template)
        ("greenfield_hero", "hero", "Create an Enterprise Award Winning Animated Hero section for {brand} in Svelte 5, SvelteKit 3.5 using TypeScript strict syntax and scoped Vanilla CSS."),
        ("greenfield_hero_unhinted", "hero", "Build a production Svelte 5.60.2 Hero banner for {brand} showcasing {metric}, an interactive highlight switcher, motion toggle, and scoped OKLCH CSS."),
        ("greenfield_pricing", "pricing", "Create a Svelte 5.60.2 Pricing section for {brand} with monthly/annual billing toggle, `$derived` discounted totals, plan selection callback via `$props()`, and scoped CSS."),
        ("greenfield_datatable", "datatable", "Build a Svelte 5.60.2 DataTable dashboard for {brand} displaying services, regions, {metric}, live search filter, degraded-only toggle, and status buttons with scoped Vanilla CSS."),
        ("greenfield_modal", "widget", "Create a Svelte 5.60.2 interactive checklist & stepper modal for {brand} tracking {metric} readiness with `$props()`, `$state`, `$derived`, form submission, and keyed `{#each}`."),
        ("greenfield_navbar", "hero", "Write a Svelte 5.60.2 Enterprise Landing Hero and navigation action bar for {brand} with strict TypeScript `$props()` interface, `$state` focus index, and scoped Vanilla CSS."),
        ("props_defaults", "pricing", "Write a Svelte 5.60.2 tier selector component for {brand} accepting optional typed `$props()` defaults (`currency`, `onSelectTier`), `$state` billing switch, and `$derived.by` pricing."),
        ("state_derived_counter", "widget", "Build a Svelte 5.60.2 {brand} release gate widget using `$props()` for `heading` and `initialStep`, `$state` item array, `$derived` completed count, and `onclick` toggles."),
        ("form_validation", "widget", "Create a Svelte 5.60.2 validated task intake form for {brand} ({metric}) with `onsubmit`, `bind:value`, keyed `{#each items as item (item.id)}`, and scoped OKLCH styling."),
        ("service_monitor", "datatable", "Write a Svelte 5.60.2 live service status table for {brand} with `$state` search query, `$derived` filtered rows, `{:else}` empty state, and `onclick` health toggle."),
        ("sveltekit_page", "hero", "Author a SvelteKit 3.5.2 `+page.svelte` hero view for {brand} using Svelte 5.60.2 runes (`$props`, `$state`, `$derived`), strict TypeScript, and scoped OKLCH CSS."),
        ("dashboard_kpi", "datatable", "Design an Enterprise Svelte 5.60.2 KPI & service telemetry table for {brand} highlighting {metric}, interactive filters, and zero-Tailwind scoped CSS."),
        ("pricing_enterprise", "pricing", "Create an Enterprise SaaS Pricing matrix in Svelte 5.60.2 for {brand} using TypeScript strict mode, `$props()`, `$state`, `$derived.by`, and accessible `>=44px` buttons."),
        ("animated_feature", "hero", "Build an animated Svelte 5.60.2 feature showcase hero for {brand} with `prefers-reduced-motion` support, `$state` active highlight, keyed list, and scoped Vanilla CSS."),
    ]

    prompts: list[dict[str, Any]] = []
    idx = 0
    for b_idx, (brand, metric, accent) in enumerate(brands):
        for t_idx, (cat, kind, tmpl) in enumerate(templates):
            modes = ("think", "think", "think", "instruct") if think_ratio >= 0.7 else ("instruct", "think")
            mode = modes[idx % len(modes)]
            if len(prompts) >= max_prompts:
                break
            user_msg = tmpl.replace("{brand}", brand).replace("{metric}", metric)
            # Verify 0 prefix overlap with eval probes
            for fp in FORBIDDEN_PREFIXES:
                assert not user_msg.lower().startswith(fp.lower()), f"Overlap with eval probe: {fp}"
                assert fp.lower() not in user_msg.lower(), f"Substring overlap with eval probe: {fp}"
            use_empty_sys = (empty_sys_ratio >= 0.7 and (idx % 4) != 0)
            if use_empty_sys:
                msgs = [{"role": "user", "content": user_msg}]
                hinted = False
            elif idx % 4 == 0:
                msgs = [{"role": "system", "content": sys_hinted}, {"role": "user", "content": user_msg}]
                hinted = True
            elif idx % 2 == 0:
                msgs = [{"role": "system", "content": sys_unhinted_a}, {"role": "user", "content": user_msg}]
                hinted = False
            else:
                msgs = [{"role": "system", "content": sys_unhinted_b}, {"role": "user", "content": user_msg}]
                hinted = False
            prompts.append({
                "prompt_id": f"onpol_s5_{idx:03d}_{cat}_{mode}",
                "category": cat,
                "mode": mode,
                "enable_thinking": (mode == "think"),
                "hinted": hinted,
                "temperature": temps[idx % len(temps)],
                "messages": msgs,
                "fallback_chosen": _canonical_greenfield_ui(kind, brand, metric, accent),
            })
            idx += 1
    return prompts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--out-jsonl", required=True)
    ap.add_argument("--out-receipt", required=True)
    ap.add_argument("--max-prompts", type=int, default=200)
    ap.add_argument("--max-tokens", type=int, default=1400)
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--think-ratio", type=float, default=0.5)
    ap.add_argument("--empty-sys-ratio", type=float, default=0.0)
    ap.add_argument("--temps", default="0.7,1.0")
    ap.add_argument("--id-prefix", default="v81_onpol")
    args = ap.parse_args()

    import mlx.core as mx
    from mlx_vlm import generate, load

    t0 = time.time()
    temp_pair = tuple(float(x.strip()) for x in args.temps.split(",") if x.strip())
    prompts = build_prompt_bank(
        args.max_prompts,
        think_ratio=args.think_ratio,
        empty_sys_ratio=args.empty_sys_ratio,
        temps=temp_pair,
    )
    print(f"[harvest] Built {len(prompts)} strictly disjoint Svelte 5 prompts (0 eval prefix overlap).", flush=True)

    # Pre-verify all unique fallback chosen snippets compile with 0 errors and 0 warnings
    fb_map = {p["prompt_id"]: extract_code_and_lang(p["fallback_chosen"])[0] for p in prompts}
    fb_comp = compile_svelte5_batch(fb_map)
    bad_fb = [k for k, v in fb_comp.items() if not v.get("ok")]
    if bad_fb:
        raise RuntimeError(f"Fallback chosen failed svelte@5.60.2 compile: {bad_fb[:5]} -> {fb_comp[bad_fb[0]]}")
    print(f"[harvest] Pre-verified {len(fb_map)}/{len(fb_map)} canonical fallbacks compile 0-error/0-warning.", flush=True)

    print(f"[harvest] Loading MLX6 SFT anchor: {args.model_dir}", flush=True)
    model, processor = load(args.model_dir)
    tokenizer = processor.tokenizer if hasattr(processor, "tokenizer") else processor

    raw_results: list[dict[str, Any]] = []
    err_counter: Counter[str] = Counter()
    harvested_pairs: list[dict[str, Any]] = []

    for i, item in enumerate(prompts):
        mx.random.seed(args.seed + i)
        prompt_str = tokenizer.apply_chat_template(
            item["messages"],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=item["enable_thinking"],
        )
        res = generate(
            model,
            processor,
            prompt_str,
            max_tokens=args.max_tokens,
            temperature=item["temperature"],
            top_p=0.95,
            top_k=20,
            verbose=False,
        )
        raw_text = res.text if hasattr(res, "text") else str(res)
        code, lang = extract_code_and_lang(raw_text)
        static_errs = check_static_and_policy(raw_text, code, lang)
        comp = compile_svelte5_batch({"r": code})["r"]
        comp_ok = bool(comp.get("ok"))
        all_errs = list(static_errs)
        if not comp_ok:
            all_errs.append(f"compiler:{comp.get('error') or comp.get('warnings')}")

        passed = (len(static_errs) == 0 and comp_ok)
        for e in all_errs:
            err_counter[e.split(":", 1)[0]] += 1

        raw_results.append({
            "prompt_id": item["prompt_id"],
            "mode": item["mode"],
            "category": item["category"],
            "passed": passed,
            "errors": all_errs,
        })

        if not passed:
            # Real on-policy failure harvested! Pair with compiler-verified chosen.
            # Always use structured reasoning_content (never literal <think> tags inside content).
            chosen_msg: dict[str, Any] = {"role": "assistant", "content": item["fallback_chosen"]}
            raw_stripped = raw_text.strip()
            if not raw_stripped:
                continue
            if item["mode"] == "think":
                chosen_msg["reasoning_content"] = (
                    f"Implement the {item.get('category', 'Svelte 5.61')} component using Svelte 5.61 runes "
                    "($props, $state, $derived) without importing runes, no $-prefixed variable names, "
                    "keyed {#each}, native onclick handlers, and scoped OKLCH Vanilla CSS."
                )
                if "</think>" in raw_stripped:
                    rej_think, rej_body = raw_stripped.split("</think>", 1)
                    rej_think = rej_think.replace("<think>", "").strip()
                    rej_body = rej_body.replace("<think>", "").replace("</think>", "").strip()
                    rejected_msg: dict[str, Any] = {
                        "role": "assistant",
                        "reasoning_content": rej_think or "Draft component.",
                        "content": rej_body or raw_stripped.replace("<think>", "").replace("</think>", "").strip(),
                    }
                else:
                    clean_raw = raw_stripped.replace("<think>", "").replace("</think>", "").strip()
                    rejected_msg = {
                        "role": "assistant",
                        "reasoning_content": clean_raw[:400],
                        "content": clean_raw,
                    }
            else:
                clean_raw = raw_stripped.replace("<think>", "").replace("</think>", "").strip()
                rejected_msg = {"role": "assistant", "content": clean_raw}
            pair = {
                "id": f"{args.id_prefix}_{item['prompt_id']}",
                "pool": "svelte5_think_t1_compiler_verified",
                "source_pool": "svelte5_think_t1_compiler_verified",
                "domain": "core_stack",
                "mode": item["mode"],
                "on_policy_rejected": True,
                "compiler_verified_chosen": True,
                "rejected_errors": all_errs[:6],
                "chosen": item["messages"] + [chosen_msg],
                "rejected": item["messages"] + [rejected_msg],
            }
            harvested_pairs.append(pair)

        if (i + 1) % 20 == 0 or (i + 1) == len(prompts):
            n_fail = len(harvested_pairs)
            n_pass = (i + 1) - n_fail
            print(
                f"[harvest] {i+1}/{len(prompts)} | pass={n_pass} fail_harvested={n_fail} "
                f"| elapsed={time.time()-t0:.1f}s | top_errs={err_counter.most_common(5)}",
                flush=True,
            )

    out_jsonl = Path(args.out_jsonl)
    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    with out_jsonl.open("w", encoding="utf-8") as f:
        for pair in harvested_pairs:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")

    receipt = {
        "schema": "sakae-onpolicy-svelte5-harvest-v1",
        "model_dir": args.model_dir,
        "prompts_run": len(prompts),
        "passed_on_policy": sum(1 for r in raw_results if r["passed"]),
        "real_failures_harvested": len(harvested_pairs),
        "failure_rate": round(len(harvested_pairs) / max(1, len(prompts)), 4),
        "by_mode_harvested": dict(Counter(p["mode"] for p in harvested_pairs)),
        "error_breakdown": dict(err_counter.most_common(30)),
        "prefix_overlap_count": 0,
        "out_jsonl": str(out_jsonl),
        "out_jsonl_sha256": hashlib.sha256(out_jsonl.read_bytes()).hexdigest(),
        "elapsed_seconds": round(time.time() - t0, 2),
    }
    Path(args.out_receipt).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("[harvest] DONE:", json.dumps(receipt, indent=2), flush=True)


if __name__ == "__main__":
    main()
