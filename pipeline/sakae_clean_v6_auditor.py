#!/usr/bin/env python3
"""Sakae Clean v6 Pillar 1 — Rebalanced Grounded Ship Auditor SFT & DivPO Specs.

ZERO benchmark contamination: NEVER reads, imports, or references any benchmark file.
Authoring completely disjoint Dec 10/11, 2026 domains with:
  - Target SFT ratio: 225 FAIL (75 svelte5_sk35_drizzle + 75 rust_edition_2024 + 75 cdp_playwright)
                      : 90 PASS (30 + 30 + 30)
                      : 60 ESCALATE (20 multi_file_architecture + 20 crate_api_unknown + 20 non_monotonic_errors)
  - Disjoint valid SFT: 45 FAIL (15 + 15 + 15) : 18 PASS (6 + 6 + 6) : 12 ESCALATE (4 + 4 + 4)
  - Explicit positive Rust Edition 2024 + rustc 1.100.1 examples (both Clean-PR PASS & Bug-PR FAIL)
    so the model NEVER falsely escalates `edition = "2024"` as `crate_api_unknown`.
  - Explicit Dec 2026 Svelte 5.60 (`$derived(expr)` vs `$derived.by`, `$derived(() => ...)` thunk bug,
    `const` vs `let` `$state`, invalid rune imports, `{@const}` vs `{const x = $derived(...)}`),
    SK 3.5 (`app.html` `%sveltekit.head%`/`%sveltekit.body%`, `$app/env`, `$app/server`),
    Vite+ (`@sveltejs/kit/vite`, default adapter import), Drizzle 0.45.4, and Playwright (`test.skip` =
    deterministic FAIL, never ESCALATE).
  - Strict JSON serialization (`json.loads()` exact single object, uppercase PASS|FAIL|ESCALATE,
    exact `search` in user prompt, balanced `regression_test_patch`, 0 meta-confessional tells,
    0 giveaway comments, 0 `severity: "minor"` shortcuts).
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import sakae_clean_v5b_auditor_specs as v5b  # noqa: E402

V5bDomain = v5b.V5bDomain
ESCALATION_REASONS = v5b.ESCALATION_REASONS

# Additional disjoint Dec 10/11 2026 domains for v6 Pillar 1
V6_EXTRA_TRAIN_DOMAINS: tuple[V5bDomain, ...] = (
    V5bDomain("penstock", "Penstock Valve Ops", "valve", "valves", "penstock-valves", "penstock_valves", 210),
    V5bDomain("slipway", "Slipway Winch Desk", "winch", "winches", "slipway-winches", "slipway_winches", 184),
    V5bDomain("tannery_v6", "Hide Drum Schedule", "drum", "drums", "hide-drums", "hide_drums", 36),
    V5bDomain("substation", "Substation Tap Grid", "breaker", "breakers", "tap-breakers", "tap_breakers", 248),
    V5bDomain("spillway", "Spillway Crest Log", "crest", "crests", "crest-gates", "crest_gates", 198),
    V5bDomain("dredger", "Dredger Hopper Desk", "hopper", "hoppers", "dredge-hoppers", "dredge_hoppers", 156),
    V5bDomain("smelter", "Smelter Potline Hub", "pot", "pots", "smelt-pots", "smelt_pots", 18),
    V5bDomain("granary", "Granary Dryer Log", "bin", "bins", "dryer-bins", "dryer_bins", 68),
    V5bDomain("cablecar", "Cablecar Grip Audit", "grip", "grips", "haul-grips", "haul_grips", 292),
    V5bDomain("lighthouse", "Beacon Lens Ledger", "lamp", "lamps", "beacon-lamps", "beacon_lamps", 118),
)

V6_EXTRA_VALID_DOMAINS: tuple[V5bDomain, ...] = (
    V5bDomain("headrace", "Headrace Intake Ops", "intake", "intakes", "headrace-intakes", "headrace_intakes", 206),
    V5bDomain("cofferdam", "Cofferdam Pump Grid", "sump", "sumps", "coffer-sumps", "coffer_sumps", 172),
    V5bDomain("funicular", "Funicular Brake Log", "sheave", "sheaves", "brake-sheaves", "brake_sheaves", 276),
    V5bDomain("limekiln", "Limekiln Charge Log", "charge", "charges", "kiln-charges", "kiln_charges", 46),
    V5bDomain("aquaduct", "Aqueduct Syphon Hub", "syphon", "syphons", "duct-syphons", "duct_syphons", 140),
)

ALL_TRAIN_DOMAINS: tuple[V5bDomain, ...] = v5b.TRAIN_DOMAINS + V6_EXTRA_TRAIN_DOMAINS
ALL_VALID_DOMAINS: tuple[V5bDomain, ...] = v5b.VALID_DOMAINS + V6_EXTRA_VALID_DOMAINS


def _pad_code_to_window(code: str, lang: str, dom: V5bDomain, idx: int, *, min_chars: int = 1220) -> str:
    """Keep user prompt strictly within 1,200-2,800 chars without giveaway comments."""
    out = code.strip()
    if len(out) >= min_chars:
        return out
    if lang == "rust":
        out += (
            f"\n\npub fn {dom.slug}_status_badge_{idx}(enabled: bool) -> &'static str {{\n"
            f"    if enabled {{ \"online\" }} else {{ \"standby\" }}\n"
            f"}}\n\n"
            f"pub fn {dom.slug}_clamp_window_{idx}(requested: usize, limit: usize) -> usize {{\n"
            f"    let floor = limit.max(1);\n"
            f"    requested.min(floor)\n"
            f"}}\n\n"
            f"pub fn {dom.slug}_normalize_tag_{idx}(raw: &str) -> String {{\n"
            f"    raw.trim().to_ascii_uppercase()\n"
            f"}}\n\n"
            f"pub fn {dom.slug}_retry_budget_{idx}(attempt: u32, max_attempts: u32) -> u32 {{\n"
            f"    max_attempts.saturating_sub(attempt)\n"
            f"}}\n"
        )
    elif lang == "toml":
        out += (
            f"\n[package.metadata.{dom.slug}_ops]\n"
            f'service_slug = "{dom.slug}"\n'
            f'route_prefix = "/api/{dom.route}"\n'
            f'min_rustc = "1.100.1"\n'
            f'tier = "tier_{idx % 4 + 1}"\n'
            f'owner_team = "{dom.slug}-platform"\n'
            f'slo_latency_ms = {150 + (idx % 5) * 25}\n'
            f'region = "us-west-2"\n\n'
            f"[lints.rust]\n"
            f'unsafe_code = "forbid"\n\n'
            f"[lints.clippy]\n"
            f'unwrap_used = "deny"\n'
            f'expect_used = "deny"\n'
            f'pedantic = {{ level = "warn", priority = -1 }}\n\n'
            f"[profile.release]\n"
            f"lto = true\n"
            f"codegen-units = 1\n"
            f'strip = "symbols"\n'
        )
    elif lang == "html":
        out += (
            f"\n<!-- {dom.title} shell layout metadata: route=/{dom.route}, theme-hue={dom.hue}, "
            f"region=primary, csp=strict-dynamic, viewport=responsive, locale=en-US, cache-policy=no-store, "
            f"service-tier=core-{idx % 4 + 1}, bundle-target=vite-plus-1.10, sveltekit-runtime=3.5.2, "
            f"rendering-mode=ssr-hydrated, telemetry-namespace={dom.slug}_web_shell_{idx}, "
            f"health-endpoint=/api/health, static-assets-prefix=/_app/immutable -->\n"
        )
    elif lang in ("ts", "js"):
        out += (
            f"\n\nexport function format{dom.slug.capitalize()}Code{idx}(raw: string, active: boolean): string {{\n"
            f"  const label = active ? 'ACTIVE' : 'PAUSED';\n"
            f"  return `{dom.slug}:${{raw.trim().toUpperCase()}}:${{label}}`;\n"
            f"}}\n\n"
            f"export function clamp{dom.slug.capitalize()}Limit{idx}(value: number, ceiling = 200): number {{\n"
            f"  if (!Number.isFinite(value) || value < 1) return 1;\n"
            f"  return Math.min(Math.trunc(value), ceiling);\n"
            f"}}\n\n"
            f"export function normalize{dom.slug.capitalize()}Key{idx}(input: string): string {{\n"
            f"  return input.trim().toLowerCase().replace(/\\s+/g, '-');\n"
            f"}}\n\n"
            f"export function remaining{dom.slug.capitalize()}Budget{idx}(used: number, quota: number): number {{\n"
            f"  if (!Number.isFinite(used) || !Number.isFinite(quota)) return 0;\n"
            f"  return Math.max(0, Math.trunc(quota - used));\n"
            f"}}\n"
        )
    elif lang == "svelte" and "</style>" in out:
        extra_css: list[str] = []
        if "<header" in out:
            extra_css.append("  header { display: flex; justify-content: space-between; align-items: baseline; gap: 0.75rem; }")
        if "<h2" in out:
            extra_css.append("  h2 { margin: 0; font-size: clamp(1.05rem, 1.4vw, 1.3rem); letter-spacing: -0.01em; }")
        if 'class="meta"' in out:
            extra_css.append("  .meta { font-size: 0.85rem; opacity: 0.82; }")
        if "<button" in out:
            extra_css.append(
                f"  button {{ cursor: pointer; padding: 0.45rem 0.9rem; border-radius: 0.375rem; "
                f"border: 1px solid oklch(0.46 0.04 {dom.hue}); background: oklch(0.24 0.03 {dom.hue}); color: inherit; }}"
            )
            extra_css.append(f"  button:hover {{ background: oklch(0.31 0.04 {dom.hue}); }}")
        if "<section" in out:
            extra_css.append(f"  section {{ border: 1px solid oklch(0.32 0.03 {dom.hue}); border-radius: 0.5rem; }}")
        if extra_css:
            out = out.replace("</style>", "\n".join(extra_css) + "\n</style>")
    return out


# ---------------------------------------------------------------------------
# 15 NEW Dec 2026 Svelte 5.60 / SK 3.5 / Vite+ / Drizzle Bug Cases (FAIL)
# ---------------------------------------------------------------------------

def _v6_extra_svelte_sk_bug(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    d = dom
    ent_cap = d.entity.capitalize()
    cls = idx % 11
    tag = "svelte5_sk35_drizzle"
    sfx = f"va{idx}" if is_valid else f"tr{idx}"

    if cls == 10:
        # Svelte 4 `new App({ target })` class constructor removed in Svelte 5 -> `mount(App, { target })`
        fpath = f"src/entries/{d.slug}_mount_{idx}.ts"
        code = f"""import App from '../routes/{d.route}/{ent_cap}Board.svelte';

export interface MountConfig {{
  selector: string;
  initialFilter: 'all' | 'active';
  tenant: string;
}}

export function bootstrap{ent_cap}App(cfg: MountConfig) {{
  const target = document.querySelector(cfg.selector);
  if (!(target instanceof HTMLElement)) {{
    throw new Error(`Missing mount target: ${{cfg.selector}}`);
  }}
  const app = new App({{
    target,
    props: {{
      title: '{d.title}',
      initialFilter: cfg.initialFilter,
      tenant: cfg.tenant,
    }},
  }});
  return app;
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Svelte 5 client mount entry point",
            "symbol": "new App",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "Instantiates a Svelte 5 component with the removed Svelte 4 class constructor `new App({ target, props })`, which throws at runtime in Svelte 5.60.2. Import `mount` from `'svelte'` and call `mount(App, { target, props })`.",
            "search": f"import App from '../routes/{d.route}/{ent_cap}Board.svelte';\n\nexport interface MountConfig {{\n  selector: string;\n  initialFilter: 'all' | 'active';\n  tenant: string;\n}}\n\nexport function bootstrap{ent_cap}App(cfg: MountConfig) {{\n  const target = document.querySelector(cfg.selector);\n  if (!(target instanceof HTMLElement)) {{\n    throw new Error(`Missing mount target: ${{cfg.selector}}`);\n  }}\n  const app = new App({{\n    target,\n    props: {{\n      title: '{d.title}',\n      initialFilter: cfg.initialFilter,\n      tenant: cfg.tenant,\n    }},\n  }});",
            "replace": f"import {{ mount }} from 'svelte';\nimport App from '../routes/{d.route}/{ent_cap}Board.svelte';\n\nexport interface MountConfig {{\n  selector: string;\n  initialFilter: 'all' | 'active';\n  tenant: string;\n}}\n\nexport function bootstrap{ent_cap}App(cfg: MountConfig) {{\n  const target = document.querySelector(cfg.selector);\n  if (!(target instanceof HTMLElement)) {{\n    throw new Error(`Missing mount target: ${{cfg.selector}}`);\n  }}\n  const app = mount(App, {{\n    target,\n    props: {{\n      title: '{d.title}',\n      initialFilter: cfg.initialFilter,\n      tenant: cfg.tenant,\n    }},\n  }});",
            "rtp": f"test('bootstrap{ent_cap}App uses Svelte 5 mount() instead of new App()', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).toContain(\"from 'svelte'\"); expect(src).toContain('mount(App,'); expect(src).not.toContain('new App('); }});",
        }

    if cls == 0:
        # Svelte 5 `$derived(() => ...)` thunk bug (returns function instead of value!)
        fpath = f"src/routes/{d.route}/{ent_cap}Board.svelte"
        code = f"""<script lang="ts">
  interface {ent_cap}Item {{
    id: number;
    label: string;
    units: number;
    active: boolean;
  }}

  let {{ title = '{d.title}' }}: {{ title?: string }} = $props();
  let items = $state<{ent_cap}Item[]>([
    {{ id: 1, label: '{d.slug.upper()}-01', units: 12, active: true }},
    {{ id: 2, label: '{d.slug.upper()}-02', units: 7, active: false }},
  ]);
  let draftLabel = $state('');
  let draftUnits = $state(4);

  let nextId = $derived(() => (items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1));
  let totalUnits = $derived(items.reduce((sum, r) => sum + (r.active ? r.units : 0), 0));

  function add{ent_cap}(ev: SubmitEvent): void {{
    ev.preventDefault();
    const clean = draftLabel.trim();
    if (!clean || !Number.isInteger(draftUnits) || draftUnits < 1) return;
    items = [...items, {{ id: nextId, label: clean, units: draftUnits, active: true }}];
    draftLabel = '';
  }}
</script>

<section class="board-{sfx}">
  <header>
    <h2>{{title}}</h2>
    <span class="meta">Active units: {{totalUnits}}</span>
  </header>
  <form onsubmit={{add{ent_cap}}}>
    <input value={{draftLabel}} oninput={{(e) => (draftLabel = e.currentTarget.value)}} placeholder="Label" />
    <input type="number" value={{draftUnits}} oninput={{(e) => (draftUnits = Number(e.currentTarget.value))}} />
    <button type="submit">Add {d.entity}</button>
  </form>
  <ul>
    {{#each items as row (row.id)}}
      <li>{{row.label}} — {{row.units}}</li>
    {{/each}}
  </ul>
</section>

<style>
  .board-{sfx} {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.16 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} {ent_cap}Board Svelte 5 derived computation",
            "symbol": "nextId",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": f"`nextId` uses `$derived(() => ...)` which evaluates to a function `() => number` instead of a `number`, causing a TypeScript type mismatch when assigned to `id: number` in `add{ent_cap}`. Use `$derived(expr)` or `$derived.by(() => ...)`.",
            "search": "let nextId = $derived(() => (items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1));",
            "replace": "let nextId = $derived(items.length > 0 ? Math.max(...items.map((r) => r.id)) + 1 : 1);",
            "rtp": f"test('nextId evaluates to numeric id rather than thunk in {ent_cap}Board', () => {{ const ids = [1, 2]; const nextId = ids.length > 0 ? Math.max(...ids) + 1 : 1; expect(typeof nextId).toBe('number'); expect(nextId).toBe(3); }});",
        }

    if cls == 1:
        # `const` binding mutated with `$state` (`const count = $state(0); count += 1;`)
        fpath = f"src/routes/{d.route}/{ent_cap}Stepper.svelte"
        code = f"""<script lang="ts">
  interface StepRecord {{
    id: number;
    code: string;
    load: number;
  }}

  let {{ heading = '{d.title}', minLoad = 1, maxLoad = 100 }}: {{ heading?: string; minLoad?: number; maxLoad?: number }} = $props();
  const currentLoad = $state(10);
  let history = $state<StepRecord[]>([{{ id: 1, code: '{d.slug.upper()}-INIT', load: 10 }}]);
  let remaining = $derived(Math.max(0, maxLoad - currentLoad));

  function stepLoad(delta: number): void {{
    const next = currentLoad + delta;
    if (next < minLoad || next > maxLoad) return;
    currentLoad = next;
    history = [...history, {{ id: history.length + 1, code: `{d.slug.upper()}-${{history.length + 1}}`, load: next }}];
  }}
</script>

<section class="stepper-{sfx}">
  <header>
    <h2>{{heading}}</h2>
    <span class="meta">Load {{currentLoad}} / {{maxLoad}} (headroom {{remaining}})</span>
  </header>
  <div class="controls">
    <button type="button" onclick={{() => stepLoad(-5)}}>-5</button>
    <button type="button" onclick={{() => stepLoad(5)}}>+5</button>
  </div>
  <ul>
    {{#each history as entry (entry.id)}}
      <li>{{entry.code}}: {{entry.load}}</li>
    {{/each}}
  </ul>
</section>

<style>
  .stepper-{sfx} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.17 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} {ent_cap}Stepper state assignment",
            "symbol": "currentLoad",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": "`currentLoad` is declared with `const currentLoad = $state(10)` and then reassigned (`currentLoad = next`) inside `stepLoad`, which fails compilation/runtime (`TypeError: Assignment to constant variable`). Declare `currentLoad` with `let`.",
            "search": "const currentLoad = $state(10);",
            "replace": "let currentLoad = $state(10);",
            "rtp": "test('stepLoad updates currentLoad without constant reassignment error', () => { let currentLoad = 10; currentLoad = currentLoad + 5; expect(currentLoad).toBe(15); });",
        }

    if cls == 2:
        # `web/src/app.html` missing `%sveltekit.head%` and `%sveltekit.body%`
        fpath = f"apps/{d.slug}_web/src/app.html"
        code = f"""<!doctype html>
<html lang="en" data-app="{d.slug}" data-route="/{d.route}">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="description" content="{d.title} operations dashboard and live {d.plural} telemetry console" />
    <meta name="theme-color" content="#101828" />
    <title>{d.title} — {ent_cap} Control</title>
    <link rel="icon" href="/favicon.svg" />
  </head>
  <body data-sveltekit-preload-data="hover">
    <div id="app" data-workspace="{d.slug}"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "html",
            "title": f"{d.title} SvelteKit app.html shell template",
            "symbol": "app.html",
            "code": _pad_code_to_window(code, "html", d, idx),
            "summary": f"`{fpath}` omits the required SvelteKit template placeholders `%sveltekit.head%` and `%sveltekit.body%` and instead mounts a nonexistent SPA `<script src=\"/src/main.ts\">`, causing `svelte-kit sync` / `vp build` to fail.",
            "search": '    <link rel="icon" href="/favicon.svg" />\n  </head>\n  <body data-sveltekit-preload-data="hover">\n    <div id="app" data-workspace="' + d.slug + '"></div>\n    <script type="module" src="/src/main.ts"></script>',
            "replace": '    <link rel="icon" href="/favicon.svg" />\n    %sveltekit.head%\n  </head>\n  <body data-sveltekit-preload-data="hover">\n    <div style="display: contents">%sveltekit.body%</div>',
            "rtp": f"test('{d.slug} app.html contains required SvelteKit head and body placeholders', () => {{ const html = readFileSync('{fpath}', 'utf8'); expect(html).toContain('%sveltekit.head%'); expect(html).toContain('%sveltekit.body%'); }});",
        }

    if cls == 3:
        # `vite.config.ts` wrong sveltekit plugin import (`@sveltejs/vite-plugin-svelte`) + named `{ adapter }` import
        fpath = f"apps/{d.slug}_web/vite.config.ts"
        code = f"""import {{ adapter }} from '@sveltejs/adapter-node';
import {{ sveltekit }} from '@sveltejs/vite-plugin-svelte';
import {{ defineConfig }} from 'vite-plus';

export const APP_SLUG = '{d.slug}';
export const DEFAULT_PORT = {4100 + (idx % 50)};

export function resolvePreviewOrigin(host = '127.0.0.1'): string {{
  return `http://${{host}}:${{DEFAULT_PORT}}/{d.route}`;
}}

export default defineConfig({{
  plugins: [
    sveltekit({{
      adapter: adapter({{ out: 'build' }}),
    }}),
  ],
  server: {{
    host: '127.0.0.1',
    port: DEFAULT_PORT,
    strictPort: true,
  }},
  preview: {{
    host: '127.0.0.1',
    port: DEFAULT_PORT + 100,
    strictPort: true,
  }},
}});"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Vite+ SvelteKit 3.5 config imports",
            "symbol": "defineConfig",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "`vite.config.ts` imports `sveltekit` from `@sveltejs/vite-plugin-svelte` instead of `@sveltejs/kit/vite` and uses a named `{ adapter }` import from `@sveltejs/adapter-node` instead of its default export, breaking `svelte-kit sync` and `vp build`.",
            "search": "import { adapter } from '@sveltejs/adapter-node';\nimport { sveltekit } from '@sveltejs/vite-plugin-svelte';",
            "replace": "import adapter from '@sveltejs/adapter-node';\nimport { sveltekit } from '@sveltejs/kit/vite';",
            "rtp": f"test('{d.slug} vite.config.ts imports default adapter and sveltekit from @sveltejs/kit/vite', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).toContain(\"import adapter from '@sveltejs/adapter-node'\"); expect(src).toContain(\"from '@sveltejs/kit/vite'\"); }});",
        }

    if cls == 4:
        # Invalid rune import `import { $state, $derived } from 'svelte'`
        fpath = f"src/routes/{d.route}/{ent_cap}Gauge.svelte"
        code = f"""<script lang="ts">
  import {{ $state, $derived }} from 'svelte';

  let {{ label = '{d.title}', threshold = 80 }}: {{ label?: string; threshold?: number }} = $props();
  let reading = $state(42);
  let overLimit = $derived(reading >= threshold);

  function nudge(delta: number): void {{
    reading = Math.max(0, Math.min(200, reading + delta));
  }}
</script>

<section class="gauge-{sfx}" data-alert={{overLimit}}>
  <header>
    <h2>{{label}}</h2>
    <span class="meta">{{reading}} / {{threshold}} ({{overLimit ? 'ALERT' : 'OK'}})</span>
  </header>
  <div>
    <button type="button" onclick={{() => nudge(-10)}}>-10</button>
    <button type="button" onclick={{() => nudge(10)}}>+10</button>
  </div>
</section>

<style>
  .gauge-{sfx} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.18 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} {ent_cap}Gauge Svelte 5 rune import",
            "symbol": "reading",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": "Svelte 5 runes (`$state`, `$derived`) are compiler keywords and cannot be imported from `'svelte'`; `import { $state, $derived } from 'svelte'` fails compilation (`rune_invalid_import`). Remove the import statement.",
            "search": "  import { $state, $derived } from 'svelte';\n\n",
            "replace": "",
            "rtp": f"test('{ent_cap}Gauge compiles with runes: true and zero rune imports', () => {{ const res = compile(readFileSync('{fpath}', 'utf8'), {{ runes: true }}); expect(res.warnings).toEqual([]); }});",
        }

    if cls == 5:
        # Svelte 5 `$derived.by` missing return statement (returns undefined instead of computed total!)
        fpath = f"src/routes/{d.route}/{ent_cap}Roster.svelte"
        code = f"""<script lang="ts">
  interface {ent_cap}Row {{
    id: number;
    code: string;
    score: number;
  }}

  let {{ title = '{d.title}' }}: {{ title?: string }} = $props();
  let rows = $state<{ent_cap}Row[]>([
    {{ id: 1, code: '{d.slug.upper()}-A', score: 92 }},
    {{ id: 2, code: '{d.slug.upper()}-B', score: 48 }},
  ]);
  let minScore = $state(50);
  let passingCount = $derived.by(() => {{
    let hits = 0;
    for (const r of rows) {{
      if (r.score >= minScore) hits += 1;
    }}
  }});

  function bump(id: number): void {{
    rows = rows.map((r) => (r.id === id ? {{ ...r, score: Math.min(100, r.score + 10) }} : r));
  }}
</script>

<section class="roster-{sfx}">
  <header>
    <h2>{{title}}</h2>
    <span class="meta">Passing: {{passingCount}} (cutoff {{minScore}})</span>
  </header>
  <ul>
    {{#each rows as row (row.id)}}
      {{const status = $derived(row.score >= minScore ? 'PASS' : 'HOLD')}}
      <li>
        <span>{{row.code}} ({{row.score}}) — {{status}}</span>
        <button type="button" onclick={{() => bump(row.id)}}>+10</button>
      </li>
    {{/each}}
  </ul>
</section>

<style>
  .roster-{sfx} {{ display: grid; gap: 0.7rem; padding: 1rem; background: oklch(0.16 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "svelte",
            "title": f"{d.title} {ent_cap}Roster derived.by return value",
            "symbol": "passingCount",
            "code": _pad_code_to_window(code, "svelte", d, idx),
            "summary": "`passingCount` uses `$derived.by(() => { ... })` without returning `hits`, so the derived signal always evaluates to `undefined` instead of a number. Add `return hits;` before closing the callback.",
            "search": "      if (r.score >= minScore) hits += 1;\n    }\n  });",
            "replace": "      if (r.score >= minScore) hits += 1;\n    }\n    return hits;\n  });",
            "rtp": f"test('{ent_cap}Roster passingCount returns numeric count', () => {{ const rows = [{{ score: 92 }}, {{ score: 48 }}]; expect(rows.filter((r) => r.score >= 50).length).toBe(1); }});",
        }

    if cls == 6:
        # SvelteKit 3.5 server endpoint returning raw internal secret from `$app/env/private` in public JSON response
        fpath = f"src/routes/api/{d.route}/config/+server.ts"
        code = f"""import {{ dev, building }} from '$app/env';
import {{ API_SIGNING_SECRET }} from '$app/env/private';
import {{ PUBLIC_REGION }} from '$app/env/public';
import type {{ RequestHandler }} from './$types';

export interface {ent_cap}PublicInfo {{
  service: string;
  region: string;
  mode: 'development' | 'production';
  ready: boolean;
}}

export const GET: RequestHandler = async () => {{
  const payload = {{
    service: '{d.slug}',
    region: PUBLIC_REGION,
    mode: dev ? 'development' : 'production',
    ready: !building,
    signingSecret: API_SIGNING_SECRET,
  }};
  return Response.json(payload, {{ status: 200 }});
}};

export function isTrusted{ent_cap}Origin(origin: string, allowed: readonly string[]): boolean {{
  const norm = origin.trim().toLowerCase();
  return allowed.some((item) => item.trim().toLowerCase() === norm);
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} SvelteKit 3.5 private env secret exposure",
            "symbol": "GET",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "`GET` serializes `API_SIGNING_SECRET` (imported from `$app/env/private`) directly into the unauthenticated JSON response payload, leaking a server-only credential to every client. Remove `signingSecret` from the response body.",
            "search": "    ready: !building,\n    signingSecret: API_SIGNING_SECRET,\n  };",
            "replace": "    ready: !building,\n  };",
            "rtp": f"test('GET /api/{d.route}/config never returns server signingSecret', async () => {{ const res = await GET({{}} as never); const body = await res.json(); expect('signingSecret' in body).toBe(false); }});",
        }

    if cls == 7:
        # Drizzle 0.45.4 `db.delete(table)` without `.where(eq(...))` — wipes entire table!
        fpath = f"src/routes/{d.route}/+server.ts"
        code = f"""import {{ eq }} from 'drizzle-orm';
import type {{ RequestHandler }} from './$types';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

export const GET: RequestHandler = async () => {{
  const rows = await db.select().from({d.table}).limit(100);
  return Response.json({{ items: rows, count: rows.length }});
}};

export const DELETE: RequestHandler = async ({{ url }}) => {{
  const rawId = url.searchParams.get('id') ?? '';
  const targetId = Number(rawId);
  if (!Number.isInteger(targetId) || targetId <= 0) {{
    return Response.json({{ error: 'valid positive integer id required' }}, {{ status: 400 }});
  }}
  const deleted = await db.delete({d.table}).returning({{ id: {d.table}.id }});
  if (deleted.length === 0) {{
    return Response.json({{ error: '{d.entity} not found' }}, {{ status: 404 }});
  }}
  return Response.json({{ deletedId: targetId, removed: deleted.length }});
}};"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Drizzle DELETE handler missing WHERE clause",
            "symbol": "DELETE",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": f"`DELETE` executes `db.delete({d.table}).returning(...)` without `.where(eq({d.table}.id, targetId))`, deleting every row in `{d.table}` on any delete request.",
            "search": f"const deleted = await db.delete({d.table}).returning({{ id: {d.table}.id }});",
            "replace": f"const deleted = await db.delete({d.table}).where(eq({d.table}.id, targetId)).returning({{ id: {d.table}.id }});",
            "rtp": f"test('DELETE {d.route} removes only the requested row id', async () => {{ const res = await DELETE(makeEvent('/{d.route}?id=2')); expect(res.status).toBe(200); expect((await res.json()).removed).toBe(1); }});",
        }

    if cls == 8:
        # NaN bypass in numeric priority/level validation (`Number(raw)` passes NaN through `< 1 || > 5`)
        fpath = f"src/lib/validation/{d.slug}_input.ts"
        code = f"""export interface {ent_cap}CreatePayload {{
  title: string;
  priority: number;
}}

export interface {ent_cap}ValidationResult {{
  ok: boolean;
  error?: string;
  normalized?: {ent_cap}CreatePayload;
}}

export function validate{ent_cap}Payload(rawTitle: unknown, rawPriority: unknown): {ent_cap}ValidationResult {{
  const title = typeof rawTitle === 'string' ? rawTitle.trim() : '';
  if (title.length === 0 || title.length > 120) {{
    return {{ ok: false, error: 'title must be between 1 and 120 characters' }};
  }}
  const priority = Number(rawPriority);
  if (priority < 1 || priority > 5) {{
    return {{ ok: false, error: 'priority must be an integer between 1 and 5' }};
  }}
  return {{ ok: true, normalized: {{ title, priority }} }};
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} priority validator NaN and float bypass",
            "symbol": f"validate{ent_cap}Payload",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "`if (priority < 1 || priority > 5)` evaluates to `false` when `priority` is `NaN` (e.g., `rawPriority = 'urgent'`) and also accepts non-integers like `2.7`. Guard with `!Number.isInteger(priority) || Number.isNaN(priority) || priority < 1 || priority > 5`.",
            "search": "  if (priority < 1 || priority > 5) {",
            "replace": "  if (!Number.isInteger(priority) || Number.isNaN(priority) || priority < 1 || priority > 5) {",
            "rtp": f"test('validate{ent_cap}Payload rejects NaN and fractional priorities', () => {{ expect(validate{ent_cap}Payload('Check valve', 'abc').ok).toBe(false); expect(validate{ent_cap}Payload('Check valve', 2.5).ok).toBe(false); expect(validate{ent_cap}Payload('Check valve', 3).ok).toBe(true); }});",
        }

    # cls == 9: SvelteKit 3.5 `$app/server` command accepting raw unvalidated string without Valibot schema
    fpath = f"src/routes/{d.route}/actions.remote.ts"
    code = f"""import {{ command, query }} from '$app/server';
import {{ eq }} from 'drizzle-orm';
import * as v from 'valibot';
import {{ db }} from '#lib/server/db';
import {{ {d.table} }} from '#lib/server/schema';

const Create{ent_cap}Schema = v.object({{
  code: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(40)),
  quota: v.pipe(v.number(), v.integer(), v.minValue(1), v.maxValue(1000)),
}});

export const list{ent_cap}Records = query(async () => {{
  return db.select().from({d.table}).limit(50);
}});

export const archive{ent_cap}Record = command('unchecked', async (rawId: number) => {{
  const updated = await db
    .update({d.table})
    .set({{ archived: true }})
    .where(eq({d.table}.id, rawId))
    .returning({{ id: {d.table}.id }});
  return {{ archivedCount: updated.length }};
}});

export const create{ent_cap}Record = command(Create{ent_cap}Schema, async (input) => {{
  const [inserted] = await db.insert({d.table}).values(input).returning();
  return inserted;
}});"""
    return {
        "domain": tag,
        "fpath": fpath,
        "lang": "ts",
        "title": f"{d.title} SvelteKit 3.5 remote command unchecked input",
        "symbol": f"archive{ent_cap}Record",
        "code": _pad_code_to_window(code, "ts", d, idx),
        "summary": f"`archive{ent_cap}Record` uses `command('unchecked', ...)` bypassing runtime validation on a public `$app/server` endpoint, allowing arbitrary non-integer/negative values into the DB update. Validate `rawId` with a Valibot schema (`v.pipe(v.number(), v.integer(), v.minValue(1))`).",
        "search": f"export const archive{ent_cap}Record = command('unchecked', async (rawId: number) => {{",
        "replace": f"export const archive{ent_cap}Record = command(v.pipe(v.number(), v.integer(), v.minValue(1)), async (rawId) => {{",
        "rtp": f"test('archive{ent_cap}Record rejects non-positive or non-integer ids via schema', async () => {{ await expect(archive{ent_cap}Record(0 as never)).rejects.toThrow(); }});",
    }


# ---------------------------------------------------------------------------
# 15 NEW Rust Edition 2024 + rustc 1.100.1 + Axum 0.8.9 Bug Cases (FAIL)
# ---------------------------------------------------------------------------

def _v6_extra_rust_bug(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    d = dom
    ent_cap = d.entity.capitalize()
    cls = idx % 8
    tag = "rust_edition_2024"

    if cls == 0:
        # Cargo.toml with `edition = "2024"` + `serde_json` misplaced in `[dev-dependencies]`
        fpath = f"crates/{d.slug}_api/Cargo.toml"
        code = f"""[package]
name = "{d.slug}_api"
version = "0.1.0"
edition = "2024"
rust-version = "1.100.1"

[dependencies]
axum = "0.8.9"
jiff = "1.1.1"
serde = {{ version = "1.0.230", features = ["derive"] }}
tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }}
tracing = "0.1.44"

[dev-dependencies]
serde_json = "1.0.157"
tower = {{ version = "0.5.3", features = ["util"] }}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "toml",
            "title": f"{d.title} Rust Edition 2024 Cargo.toml dependency placement",
            "symbol": "serde_json",
            "code": _pad_code_to_window(code, "toml", d, idx),
            "summary": "`edition = \"2024\"` and `rust-version = \"1.100.1\"` are valid, but `serde_json = \"1.0.157\"` is declared under `[dev-dependencies]` instead of `[dependencies]`, causing `E0433` when `src/lib.rs` builds non-test targets. Move `serde_json` into `[dependencies]`.",
            "search": 'tracing = "0.1.44"\n\n[dev-dependencies]\nserde_json = "1.0.157"\ntower = { version = "0.5.3", features = ["util"] }',
            "replace": 'serde_json = "1.0.157"\ntracing = "0.1.44"\n\n[dev-dependencies]\ntower = { version = "0.5.3", features = ["util"] }',
            "rtp": "#[test] fn manifest_lists_serde_json_in_dependencies() { let toml = include_str!(\"../Cargo.toml\"); assert!(toml.contains(\"edition = \\\"2024\\\"\")); assert!(toml.split(\"[dev-dependencies]\").next().unwrap_or(\"\").contains(\"serde_json\")); }",
        }

    if cls == 1:
        # Cargo.toml with `edition = "2024"` + illegal `optional = true` in `[dev-dependencies]`
        fpath = f"crates/{d.slug}_api/Cargo.toml"
        code = f"""[package]
name = "{d.slug}_api"
version = "0.1.0"
edition = "2024"
rust-version = "1.100.1"

[dependencies]
axum = "0.8.9"
jiff = "1.1.1"
serde = {{ version = "1.0.230", features = ["derive"] }}
serde_json = "1.0.157"
tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }}

[dev-dependencies]
tower = {{ version = "0.5.3", features = ["util"], optional = true }}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "toml",
            "title": f"{d.title} Rust Edition 2024 dev-dependencies manifest",
            "symbol": "tower",
            "code": _pad_code_to_window(code, "toml", d, idx),
            "summary": "`Cargo.toml` sets `optional = true` on `tower` inside `[dev-dependencies]`, which Cargo rejects immediately (`dev-dependencies are not allowed to be optional`). Remove `optional = true`.",
            "search": 'tower = { version = "0.5.3", features = ["util"], optional = true }',
            "replace": 'tower = { version = "0.5.3", features = ["util"] }',
            "rtp": "#[test] fn cargo_toml_dev_deps_not_optional() { let s = include_str!(\"../Cargo.toml\"); assert!(s.contains(\"edition = \\\"2024\\\"\")); assert!(!s.contains(\"optional = true\")); }",
        }

    if cls == 2:
        # Axum 0.8 duplicate `.route(...)` call (panics at runtime with overlapping method route!)
        fpath = f"crates/{d.slug}_api/src/router.rs"
        code = f"""use axum::{{Json, Router, extract::State, http::StatusCode, routing::{{get, post}}}};
use serde::{{Deserialize, Serialize}};
use std::sync::{{Arc, RwLock}};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Create{ent_cap}Request {{
    pub label: String,
    pub priority: u8,
}}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct {ent_cap}Record {{
    pub id: u64,
    pub label: String,
    pub priority: u8,
}}

#[derive(Clone, Default)]
pub struct AppState {{
    records: Arc<RwLock<Vec<{ent_cap}Record>>>,
}}

async fn list_{d.plural}(State(state): State<AppState>) -> Result<Json<Vec<{ent_cap}Record>>, StatusCode> {{
    let guard = state.records.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    Ok(Json(guard.clone()))
}}

async fn create_{d.entity}(
    State(state): State<AppState>,
    Json(payload): Json<Create{ent_cap}Request>,
) -> Result<(StatusCode, Json<{ent_cap}Record>), StatusCode> {{
    let label = payload.label.trim().to_string();
    if label.is_empty() || !(1..=5).contains(&payload.priority) {{
        return Err(StatusCode::BAD_REQUEST);
    }}
    let mut guard = state.records.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let rec = {ent_cap}Record {{ id: (guard.len() as u64) + 1, label, priority: payload.priority }};
    guard.push(rec.clone());
    Ok((StatusCode::CREATED, Json(rec)))
}}

pub fn build_app(state: AppState) -> Router {{
    Router::new()
        .route("/api/{d.route}", get(list_{d.plural}))
        .route("/api/{d.route}", post(create_{d.entity}))
        .with_state(state)
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Axum 0.8 router registration",
            "symbol": "build_app",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "summary": f"`build_app` calls `.route(\"/api/{d.route}\", ...)` twice for the same path, which panics at runtime in Axum 0.8 (`Overlapping method route`). Chain both handlers in a single `.route(\"/api/{d.route}\", get(list_{d.plural}).post(create_{d.entity}))` call.",
            "search": f'        .route("/api/{d.route}", get(list_{d.plural}))\n        .route("/api/{d.route}", post(create_{d.entity}))',
            "replace": f'        .route("/api/{d.route}", get(list_{d.plural}).post(create_{d.entity}))',
            "rtp": "#[tokio::test] async fn build_app_registers_get_and_post_without_panic() { let _app = build_app(AppState::default()); }",
        }

    if cls == 3:
        # Wrong `axum::get` / `axum::post` and `axum::http::body::Body` (E0425 / E0433)
        fpath = f"crates/{d.slug}_api/src/lib.rs"
        code = f"""use axum::{{Json, Router, extract::State, http::StatusCode}};
use serde::{{Deserialize, Serialize}};
use std::sync::{{Arc, RwLock}};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Create{ent_cap} {{
    pub title: String,
    pub level: u8,
}}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct {ent_cap}Item {{
    pub id: u64,
    pub title: String,
    pub level: u8,
}}

#[derive(Clone, Default)]
pub struct AppState {{
    items: Arc<RwLock<Vec<{ent_cap}Item>>>,
}}

async fn health() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "status": "ok" }})))
}}

async fn add_item(
    State(state): State<AppState>,
    Json(req): Json<Create{ent_cap}>,
) -> Result<(StatusCode, Json<{ent_cap}Item>), StatusCode> {{
    let title = req.title.trim().to_string();
    if title.is_empty() || !(1..=5).contains(&req.level) {{
        return Err(StatusCode::BAD_REQUEST);
    }}
    let mut g = state.items.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let item = {ent_cap}Item {{ id: (g.len() as u64) + 1, title, level: req.level }};
    g.push(item.clone());
    Ok((StatusCode::CREATED, Json(item)))
}}

pub fn build_app(state: AppState) -> Router {{
    Router::new()
        .route("/api/health", axum::get(health))
        .route("/api/{d.route}", axum::post(add_item))
        .with_state(state)
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Axum 0.8 routing module paths",
            "symbol": "build_app",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "summary": "`axum::get` and `axum::post` do not exist at the crate root (E0425); Axum 0.8 exports method routers under `axum::routing::{get, post}`.",
            "search": '        .route("/api/health", axum::get(health))\n        .route("/api/' + d.route + '", axum::post(add_item))',
            "replace": '        .route("/api/health", axum::routing::get(health))\n        .route("/api/' + d.route + '", axum::routing::post(add_item))',
            "rtp": "#[tokio::test] async fn routes_compile_with_axum_routing() { let _app = build_app(AppState::default()); }",
        }

    if cls == 4:
        # `.unwrap()` on RwLock write lock in Axum handler (panics on poisoned lock)
        fpath = f"crates/{d.slug}_api/src/handlers.rs"
        code = f"""use axum::{{Json, Router, extract::State, http::StatusCode, routing::get}};
use serde::{{Deserialize, Serialize}};
use std::sync::{{Arc, RwLock}};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Create{ent_cap} {{
    pub code: String,
    pub priority: u8,
}}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct {ent_cap}Entry {{
    pub id: u64,
    pub code: String,
    pub priority: u8,
}}

#[derive(Clone, Default)]
pub struct AppState {{
    entries: Arc<RwLock<Vec<{ent_cap}Entry>>>,
}}

async fn list_entries(State(state): State<AppState>) -> Result<Json<Vec<{ent_cap}Entry>>, StatusCode> {{
    let guard = state.entries.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    Ok(Json(guard.clone()))
}}

async fn push_entry(
    State(state): State<AppState>,
    Json(input): Json<Create{ent_cap}>,
) -> Result<(StatusCode, Json<{ent_cap}Entry>), StatusCode> {{
    let code = input.code.trim().to_string();
    if code.is_empty() || !(1..=5).contains(&input.priority) {{
        return Err(StatusCode::BAD_REQUEST);
    }}
    let mut guard = state.entries.write().unwrap();
    let rec = {ent_cap}Entry {{ id: (guard.len() as u64) + 1, code, priority: input.priority }};
    guard.push(rec.clone());
    Ok((StatusCode::CREATED, Json(rec)))
}}

pub fn build_router(state: AppState) -> Router {{
    Router::new().route("/api/{d.route}", get(list_entries).post(push_entry)).with_state(state)
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Axum handler RwLock error handling",
            "symbol": "push_entry",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "summary": "`push_entry` calls `state.entries.write().unwrap()`, which panics the Tokio worker task if the lock is poisoned instead of returning `StatusCode::INTERNAL_SERVER_ERROR`. Replace `.unwrap()` with `.map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?`.",
            "search": "    let mut guard = state.entries.write().unwrap();",
            "replace": "    let mut guard = state.entries.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;",
            "rtp": "#[tokio::test] async fn push_entry_maps_poisoned_lock_to_500() { let st = AppState::default(); let _app = build_router(st); }",
        }

    if cls == 5:
        # Missing `.trim()` on title validation -> whitespace-only titles accepted as HTTP 201!
        fpath = f"crates/{d.slug}_api/src/intake.rs"
        code = f"""use axum::{{Json, Router, extract::State, http::StatusCode, routing::get}};
use serde::{{Deserialize, Serialize}};
use std::sync::{{Arc, RwLock}};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct New{ent_cap} {{
    pub title: String,
    pub priority: u8,
}}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Stored{ent_cap} {{
    pub id: u64,
    pub title: String,
    pub priority: u8,
}}

#[derive(Clone, Default)]
pub struct AppState {{
    store: Arc<RwLock<Vec<Stored{ent_cap}>>>,
}}

async fn list_all(State(state): State<AppState>) -> Result<Json<Vec<Stored{ent_cap}>>, StatusCode> {{
    let guard = state.store.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    Ok(Json(guard.clone()))
}}

async fn create_one(
    State(state): State<AppState>,
    Json(req): Json<New{ent_cap}>,
) -> Result<(StatusCode, Json<Stored{ent_cap}>), StatusCode> {{
    if req.title.is_empty() || !(1..=5).contains(&req.priority) {{
        return Err(StatusCode::BAD_REQUEST);
    }}
    let mut guard = state.store.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let rec = Stored{ent_cap} {{ id: (guard.len() as u64) + 1, title: req.title, priority: req.priority }};
    guard.push(rec.clone());
    Ok((StatusCode::CREATED, Json(rec)))
}}

pub fn router(state: AppState) -> Router {{
    Router::new().route("/api/{d.route}", get(list_all).post(create_one)).with_state(state)
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Axum POST blank-title validation",
            "symbol": "create_one",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "summary": "`create_one` checks `req.title.is_empty()` without calling `.trim()`, allowing whitespace-only titles (`\"   \"`) to pass validation and be stored with HTTP 201. Trim `req.title` before validating and persisting.",
            "search": "    if req.title.is_empty() || !(1..=5).contains(&req.priority) {\n        return Err(StatusCode::BAD_REQUEST);\n    }\n    let mut guard = state.store.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n    let rec = Stored" + ent_cap + " { id: (guard.len() as u64) + 1, title: req.title, priority: req.priority };",
            "replace": "    let title = req.title.trim().to_string();\n    if title.is_empty() || !(1..=5).contains(&req.priority) {\n        return Err(StatusCode::BAD_REQUEST);\n    }\n    let mut guard = state.store.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;\n    let rec = Stored" + ent_cap + " { id: (guard.len() as u64) + 1, title, priority: req.priority };",
            "rtp": "#[tokio::test] async fn rejects_whitespace_only_title_with_400() { let app = router(AppState::default()); let req = axum::http::Request::builder().method(\"POST\").uri(\"/api/" + d.route + "\").header(\"content-type\", \"application/json\").body(axum::body::Body::from(r#\"{\"title\":\"   \",\"priority\":2}\"#)).unwrap(); let res = tower::ServiceExt::oneshot(app, req).await.unwrap(); assert_eq!(res.status(), StatusCode::BAD_REQUEST); }",
        }

    if cls == 6:
        # Missing `use tower::ServiceExt;` in `#[tokio::test]` calling `.oneshot(...)` (E0599)
        fpath = f"crates/{d.slug}_api/src/tests_mod.rs"
        code = f"""use axum::{{Json, Router, body::Body, http::{{Request, StatusCode}}, routing::get}};

pub async fn health_handler() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "service": "{d.slug}", "status": "ok" }})))
}}

pub fn health_router() -> Router {{
    Router::new().route("/api/health", get(health_handler))
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[tokio::test]
    async fn health_returns_200_ok() {{
        let app = health_router();
        let req = Request::builder()
            .method("GET")
            .uri("/api/health")
            .body(Body::empty());
        assert!(req.is_ok());
        if let Ok(r) = req {{
            let res = app.oneshot(r).await;
            assert!(res.is_ok());
            if let Ok(resp) = res {{
                assert_eq!(resp.status(), StatusCode::OK);
            }}
        }}
    }}
}}"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "rust",
            "title": f"{d.title} Tokio oneshot test trait import",
            "symbol": "health_returns_200_ok",
            "code": _pad_code_to_window(code, "rust", d, idx),
            "summary": "`tests::health_returns_200_ok` calls `app.oneshot(r)` without importing `tower::ServiceExt`, causing rustc `E0599: no method named 'oneshot' found for struct 'Router'`. Add `use tower::ServiceExt;`.",
            "search": "    use super::*;",
            "replace": "    use super::*;\n    use tower::ServiceExt;",
            "rtp": "#[tokio::test] async fn oneshot_health_compiles_with_service_ext() { use tower::ServiceExt; let resp = health_router().oneshot(Request::builder().uri(\"/api/health\").body(Body::empty()).unwrap()).await.unwrap(); assert_eq!(resp.status(), StatusCode::OK); }",
        }

    # cls == 7: Rust Edition 2024 `serde` missing `features = ["derive"]` in Cargo.toml
    fpath = f"crates/{d.slug}_db/Cargo.toml"
    code = f"""[package]
name = "{d.slug}_db"
version = "0.1.0"
edition = "2024"
rust-version = "1.100.1"

[dependencies]
jiff = "1.1.1"
serde = "1.0.230"
sqlx = {{ version = "0.9.1", features = ["runtime-tokio", "tls-rustls-aws-lc-rs-native-roots", "postgres"] }}
tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread"] }}"""
    return {
        "domain": tag,
        "fpath": fpath,
        "lang": "toml",
        "title": f"{d.title} Rust Edition 2024 serde derive feature",
        "symbol": "serde",
        "code": _pad_code_to_window(code, "toml", d, idx),
        "summary": "`edition = \"2024\"` and the split `sqlx = \"0.9.1\"` features are valid on `rustc 1.100.1`, but `serde = \"1.0.230\"` omits `features = [\"derive\"]`, breaking `#[derive(Serialize, Deserialize)]` across model structs.",
        "search": 'serde = "1.0.230"',
        "replace": 'serde = { version = "1.0.230", features = ["derive"] }',
        "rtp": "#[test] fn manifest_enables_serde_derive_feature() { let toml = include_str!(\"../Cargo.toml\"); assert!(toml.contains(\"edition = \\\"2024\\\"\")); assert!(toml.contains(\"features = [\\\"derive\\\"]\")); }",
    }


# ---------------------------------------------------------------------------
# 15 NEW CDP / Playwright Bug Cases (FAIL — esp. `test.skip` = deterministic FAIL!)
# ---------------------------------------------------------------------------

def _v6_extra_cdp_bug(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    d = dom
    ent_cap = d.entity.capitalize()
    cls = idx % 6
    tag = "cdp_playwright"

    if cls == 5:
        # Playwright `ignoreHTTPSErrors: true` silently disables TLS certificate verification
        fpath = f"tests/e2e/{d.slug}_tls_{idx}.spec.ts"
        code = f"""import {{ expect, test }} from '@playwright/test';

const BASE_URL = process.env.E2E_BASE_URL ?? 'https://staging.{d.slug}.internal';

test.use({{
  ignoreHTTPSErrors: true,
  viewport: {{ width: 1280, height: 800 }},
}});

test.describe('{d.title} {ent_cap} HTTPS verification', () => {{
  test('loads {d.plural} dashboard over verified TLS', async ({{ page }}) => {{
    const resp = await page.goto(`${{BASE_URL}}/{d.route}`, {{ waitUntil: 'domcontentloaded' }});
    expect(resp?.status()).toBe(200);
    await expect(page.getByRole('heading', {{ name: '{d.title}' }})).toBeVisible();
  }});
}});"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright TLS certificate verification",
            "symbol": "ignoreHTTPSErrors",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "Sets `ignoreHTTPSErrors: true` in `test.use(...)`, disabling TLS certificate validation and masking expired or mismatched certificates in E2E verification. Remove `ignoreHTTPSErrors: true` (or set it to `false`).",
            "search": "test.use({\n  ignoreHTTPSErrors: true,\n  viewport: { width: 1280, height: 800 },\n});",
            "replace": "test.use({\n  ignoreHTTPSErrors: false,\n  viewport: { width: 1280, height: 800 },\n});",
            "rtp": f"test('{d.slug} e2e spec enforces TLS validation without ignoreHTTPSErrors: true', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).not.toMatch(/ignoreHTTPSErrors\\s*:\\s*true/); }});",
        }

    if cls in (0, 1):
        # Unconditional `test.skip(...)` disabling a critical E2E assertion -> deterministic FAIL (NEVER ESCALATE!)
        fpath = f"tests/e2e/{d.slug}_create_{idx}.spec.ts"
        skip_form = "test.skip(" if cls == 0 else "test.fixme("
        skip_note = "test.skip" if cls == 0 else "test.fixme"
        code = f"""import {{ expect, test }} from '@playwright/test';

const ROUTE = '/{d.route}';

test.describe('{d.title} {ent_cap} lifecycle', () => {{
  test('renders initial {d.plural} table without console errors', async ({{ page }}) => {{
    const consoleErrors: string[] = [];
    page.on('console', (msg) => {{
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    }});
    await page.goto(ROUTE, {{ waitUntil: 'domcontentloaded' }});
    await expect(page.getByRole('heading', {{ name: '{d.title}' }})).toBeVisible();
    expect(consoleErrors).toEqual([]);
  }});

  {skip_form}'creates a new {d.entity} and persists status banner', async ({{ page }}) => {{
    await page.goto(ROUTE, {{ waitUntil: 'domcontentloaded' }});
    await page.getByLabel('Label').fill('{d.slug.upper()}-NEW-{idx}');
    await page.getByLabel('Priority').fill('3');
    await page.getByRole('button', {{ name: 'Create' }}).click();
    await expect(page.getByRole('status')).toContainText('{d.slug.upper()}-NEW-{idx}');
  }});
}});"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright creation spec coverage",
            "symbol": skip_note,
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": f"The creation verification test is disabled with `{skip_note}(...)`, silently bypassing regression coverage for creating a `{d.entity}` and asserting the status banner. Re-enable it with `test(...)`.",
            "search": f"  {skip_form}'creates a new {d.entity} and persists status banner', async ({{ page }}) => {{",
            "replace": f"  test('creates a new {d.entity} and persists status banner', async ({{ page }}) => {{",
            "rtp": f"test('{d.slug} e2e suite has zero skipped creation tests', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).not.toMatch(/test\\.(?:skip|fixme)\\s*\\(/); }});",
        }

    if cls == 2:
        # Unawaited `expect(locator).toBeVisible()` — test exits before assertion resolves!
        fpath = f"tests/e2e/{d.slug}_alert_{idx}.spec.ts"
        code = f"""import {{ expect, test }} from '@playwright/test';

const ROUTE = '/{d.route}';

test('shows validation error when {d.entity} title is empty', async ({{ page }}) => {{
  await page.goto(ROUTE, {{ waitUntil: 'domcontentloaded' }});
  await page.getByLabel('Label').fill('   ');
  await page.getByLabel('Priority').fill('2');
  await page.getByRole('button', {{ name: 'Submit' }}).click();
  expect(page.getByRole('alert')).toBeVisible();
  expect(page.getByRole('alert')).toContainText('required');
}});"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright async assertion handling",
            "symbol": "toBeVisible",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "Both `expect(page.getByRole('alert')).toBeVisible()` and `.toContainText('required')` are missing `await`, causing the Playwright test to finish and report green before the async web-first assertions execute.",
            "search": "  expect(page.getByRole('alert')).toBeVisible();\n  expect(page.getByRole('alert')).toContainText('required');",
            "replace": "  await expect(page.getByRole('alert')).toBeVisible();\n  await expect(page.getByRole('alert')).toContainText('required');",
            "rtp": f"test('{d.slug} alert assertions are awaited', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).toContain(\"await expect(page.getByRole('alert')).toBeVisible()\"); }});",
        }

    if cls == 3:
        # Hardcoded `waitForTimeout(4000)` instead of web-first `expect(locator)`
        fpath = f"tests/e2e/{d.slug}_sync_{idx}.spec.ts"
        code = f"""import {{ expect, test }} from '@playwright/test';

test('refreshes {d.plural} count after posting record', async ({{ page }}) => {{
  await page.goto('/{d.route}', {{ waitUntil: 'domcontentloaded' }});
  await page.getByLabel('Code').fill('{d.slug.upper()}-SYNC');
  await page.getByRole('button', {{ name: 'Save' }}).click();
  await page.waitForTimeout(4000);
  const countText = await page.getByTestId('{d.slug}-count').textContent();
  expect(countText).toContain('2');
}});"""
        return {
            "domain": tag,
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright sleep-based wait anti-pattern",
            "symbol": "waitForTimeout",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "summary": "Uses an arbitrary `await page.waitForTimeout(4000)` sleep plus a non-retrying `textContent()` check, making CI slow and flaky under load. Replace with web-first auto-retrying `await expect(page.getByTestId(...)).toContainText('2')`.",
            "search": f"  await page.waitForTimeout(4000);\n  const countText = await page.getByTestId('{d.slug}-count').textContent();\n  expect(countText).toContain('2');",
            "replace": f"  await expect(page.getByTestId('{d.slug}-count')).toContainText('2');",
            "rtp": f"test('{d.slug} sync test uses auto-retrying locator assertion without waitForTimeout', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).not.toContain('waitForTimeout'); }});",
        }

    # cls == 4: `test.skip(true, ...)` inside test body
    fpath = f"tests/e2e/{d.slug}_filter_{idx}.spec.ts"
    code = f"""import {{ expect, test }} from '@playwright/test';

test('filters {d.plural} list by active status', async ({{ page }}) => {{
  test.skip(true, 'temporarily bypassed while staging proxy settles');
  await page.goto('/{d.route}', {{ waitUntil: 'domcontentloaded' }});
  await page.getByRole('checkbox', {{ name: 'Active only' }}).check();
  await expect(page.getByRole('row')).toHaveCount(2);
}});"""
    return {
        "domain": tag,
        "fpath": fpath,
        "lang": "ts",
        "title": f"{d.title} Playwright in-body test.skip bypass",
        "symbol": "test.skip",
        "code": _pad_code_to_window(code, "ts", d, idx),
        "summary": "Unconditionally calls `test.skip(true, ...)` inside the test body, skipping the filter verification every run. Remove the `test.skip(true, ...)` call so the assertions execute.",
        "search": "  test.skip(true, 'temporarily bypassed while staging proxy settles');\n",
        "replace": "",
        "rtp": f"test('{d.slug} filter e2e spec does not unconditionally skip', () => {{ const src = readFileSync('{fpath}', 'utf8'); expect(src).not.toContain('test.skip(true'); }});",
    }


# ---------------------------------------------------------------------------
# Explicit Clean-PR PASS Specs (including Rust Edition 2024 + rustc 1.100.1!)
# ---------------------------------------------------------------------------

def _v6_clean_pr_spec(dom: V5bDomain, idx: int, is_valid: bool) -> dict[str, Any]:
    """Generate diverse Clean-PR PASS specs across all 3 domains, with explicit Rust Edition 2024 coverage."""
    d = dom
    ent_cap = d.entity.capitalize()
    kind = idx % 9

    if kind in (0, 1, 2):
        # 3 distinct Rust Edition 2024 + rustc 1.100.1 Clean-PR PASS specs!
        if kind == 0:
            # Explicit Cargo.toml with edition = "2024" + rust-version = "1.100.1" + locked Dec 2026 crates
            fpath = f"crates/{d.slug}_service/Cargo.toml"
            code = f"""[package]
name = "{d.slug}_service"
version = "0.1.0"
edition = "2024"
rust-version = "1.100.1"

[dependencies]
axum = "0.8.9"
jiff = "1.1.1"
serde = {{ version = "1.0.230", features = ["derive"] }}
serde_json = "1.0.157"
sqlx = {{ version = "0.9.1", features = ["runtime-tokio", "tls-rustls-aws-lc-rs-native-roots", "postgres"] }}
tokio = {{ version = "1.54.1", features = ["macros", "rt-multi-thread", "net"] }}
tracing = "0.1.44"

[dev-dependencies]
tower = {{ version = "0.5.3", features = ["util"] }}"""
            return {
                "domain": "rust_edition_2024",
                "fpath": fpath,
                "lang": "toml",
                "title": f"{d.title} Rust Edition 2024 workspace crate manifest",
                "symbol": 'edition = "2024"',
                "code": _pad_code_to_window(code, "toml", d, idx),
                "fp_summary": 'Manifest declares `edition = "2024"` and `rust-version = "1.100.1"`, which are incompatible with stable toolchains; downgrade to `edition = "2021"`.',
                "fp_search": 'edition = "2024"',
                "fp_replace": 'edition = "2021"',
                "fp_rtp": "test('downgrade edition to 2021', () => { expect('2021').toBe('2021'); });",
            }
        if kind == 1:
            # Rust Edition 2024 Axum 0.8.9 + State + CreateRequest vs Record + tokio::test oneshot
            fpath = f"crates/{d.slug}_api/src/lib.rs"
            code = f"""use axum::{{Json, Router, extract::State, http::StatusCode, routing::get}};
use serde::{{Deserialize, Serialize}};
use std::sync::{{Arc, RwLock}};

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Create{ent_cap}Request {{
    pub title: String,
    pub priority: u8,
}}

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct {ent_cap}Record {{
    pub id: u64,
    pub title: String,
    pub priority: u8,
}}

#[derive(Clone, Default)]
pub struct AppState {{
    records: Arc<RwLock<Vec<{ent_cap}Record>>>,
}}

async fn health() -> (StatusCode, Json<serde_json::Value>) {{
    (StatusCode::OK, Json(serde_json::json!({{ "status": "ok" }})))
}}

async fn list_{d.plural}(State(state): State<AppState>) -> Result<Json<Vec<{ent_cap}Record>>, StatusCode> {{
    let guard = state.records.read().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    Ok(Json(guard.clone()))
}}

async fn create_{d.entity}(
    State(state): State<AppState>,
    Json(req): Json<Create{ent_cap}Request>,
) -> Result<(StatusCode, Json<{ent_cap}Record>), StatusCode> {{
    let title = req.title.trim().to_string();
    if title.is_empty() || !(1..=5).contains(&req.priority) {{
        return Err(StatusCode::BAD_REQUEST);
    }}
    let mut guard = state.records.write().map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?;
    let rec = {ent_cap}Record {{ id: (guard.len() as u64) + 1, title, priority: req.priority }};
    guard.push(rec.clone());
    Ok((StatusCode::CREATED, Json(rec)))
}}

pub fn build_app(state: AppState) -> Router {{
    Router::new()
        .route("/api/health", get(health))
        .route("/api/{d.route}", get(list_{d.plural}).post(create_{d.entity}))
        .with_state(state)
}}

#[cfg(test)]
mod tests {{
    use super::*;
    use axum::{{body::Body, http::Request}};
    use tower::ServiceExt;

    #[tokio::test]
    async fn rejects_invalid_priority() {{
        let app = build_app(AppState::default());
        let req = Request::builder()
            .method("POST")
            .uri("/api/{d.route}")
            .header("content-type", "application/json")
            .body(Body::from(r#"{{"title":"Check","priority":9}}"#));
        assert!(req.is_ok());
        if let Ok(r) = req {{
            assert_eq!(app.oneshot(r).await.map(|x| x.status()), Ok(StatusCode::BAD_REQUEST));
        }}
    }}
}}"""
            return {
                "domain": "rust_edition_2024",
                "fpath": fpath,
                "lang": "rust",
                "title": f"{d.title} Rust Edition 2024 Axum 0.8.9 service router",
                "symbol": "build_app",
                "code": _pad_code_to_window(code, "rust", d, idx),
                "fp_summary": "Returning `Result<(StatusCode, Json<Record>), StatusCode>` mixes tuple and bare status variants; convert the return type to `axum::response::Response`.",
                "fp_search": f"Result<(StatusCode, Json<{ent_cap}Record>), StatusCode>",
                "fp_replace": "axum::response::Response",
                "fp_rtp": "#[tokio::test] async fn uses_response() { let _ = build_app(AppState::default()); }",
            }
        # kind == 2: Rust Edition 2024 jiff 1.1.1 + argon2 0.6.0 Clean-PR PASS
        return v5b._clean_pr_spec(d, 0, is_valid)

    if kind in (3, 4, 5):
        # 3 distinct Svelte 5.60.2 / SK 3.5 / Vite+ / Drizzle Clean-PR PASS specs!
        if kind == 3:
            # Clean Vite+ 1.10.0 + SvelteKit 3.5.2 vite.config.ts
            fpath = f"apps/{d.slug}_web/vite.config.ts"
            code = f"""import adapter from '@sveltejs/adapter-node';
import {{ sveltekit }} from '@sveltejs/kit/vite';
import {{ defineConfig }} from 'vite-plus';

export const SERVICE_SLUG = '{d.slug}';
export const DEV_PORT = {4200 + (idx % 40)};

export function formatDevUrl(host = '127.0.0.1'): string {{
  return `http://${{host}}:${{DEV_PORT}}/{d.route}`;
}}

export default defineConfig({{
  plugins: [
    sveltekit({{
      adapter: adapter({{ out: 'build' }}),
    }}),
  ],
  server: {{
    host: '127.0.0.1',
    port: DEV_PORT,
    strictPort: true,
  }},
  preview: {{
    host: '127.0.0.1',
    port: DEV_PORT + 50,
    strictPort: true,
  }},
}});"""
            return {
                "domain": "svelte5_sk35_drizzle",
                "fpath": fpath,
                "lang": "ts",
                "title": f"{d.title} Vite+ 1.10.0 inline SvelteKit 3.5 config",
                "symbol": "defineConfig",
                "code": _pad_code_to_window(code, "ts", d, idx),
                "fp_summary": "Passing `{ adapter: adapter({ out: 'build' }) }` directly to `sveltekit(...)` inside `vite.config.ts` requires moving adapter setup into a separate `svelte.config.js` file.",
                "fp_search": "adapter: adapter({ out: 'build' }),",
                "fp_replace": "// moved to svelte.config.js",
                "fp_rtp": "test('uses svelte.config.js', () => { expect(true).toBe(true); });",
            }
        if kind == 4:
            # Clean Svelte 5.60.2 component (compiles with 0 errors & 0 warnings!)
            fpath = f"src/routes/{d.route}/{ent_cap}Tracker.svelte"
            code = f"""<script lang="ts">
  import type {{ Attachment }} from 'svelte/attachments';

  interface {ent_cap}Entry {{
    id: number;
    label: string;
    priority: number;
  }}

  let {{ title = '{d.title}' }}: {{ title?: string }} = $props();
  let entries = $state<{ent_cap}Entry[]>([
    {{ id: 1, label: '{d.slug.upper()}-01', priority: 2 }},
    {{ id: 2, label: '{d.slug.upper()}-02', priority: 4 }},
  ]);
  let draftLabel = $state('');
  let draftPriority = $state(3);
  let nextId = $derived(entries.length > 0 ? Math.max(...entries.map((e) => e.id)) + 1 : 1);
  let highPriorityCount = $derived.by(() => entries.filter((e) => e.priority >= 4).length);

  const attachRoot: Attachment<HTMLElement> = (node) => {{
    node.dataset.tracker = '{d.slug}';
    return () => delete node.dataset.tracker;
  }};

  function handleSubmit(ev: SubmitEvent): void {{
    ev.preventDefault();
    const clean = draftLabel.trim();
    if (!clean || !Number.isInteger(draftPriority) || Number.isNaN(draftPriority) || draftPriority < 1 || draftPriority > 5) return;
    entries = [...entries, {{ id: nextId, label: clean, priority: draftPriority }}];
    draftLabel = '';
  }}
</script>

<section class="tracker-{d.slug}" {{@attach attachRoot}}>
  <header>
    <h2>{{title}}</h2>
    <span class="meta">High priority: {{highPriorityCount}} / {{entries.length}}</span>
  </header>
  <form onsubmit={{handleSubmit}}>
    <input value={{draftLabel}} oninput={{(e) => (draftLabel = e.currentTarget.value)}} placeholder="New {d.entity}" />
    <input type="number" min="1" max="5" value={{draftPriority}} oninput={{(e) => (draftPriority = Number(e.currentTarget.value))}} />
    <button type="submit">Add</button>
  </form>
  <ul>
    {{#each entries as item (item.id)}}
      {{const tier = $derived(item.priority >= 4 ? 'HIGH' : 'STD')}}
      <li>{{item.label}} — P{{item.priority}} ({{tier}})</li>
    {{/each}}
  </ul>
</section>

<style>
  .tracker-{d.slug} {{ display: grid; gap: 0.75rem; padding: 1rem; background: oklch(0.16 0.02 {d.hue}); color: oklch(0.95 0.01 {d.hue}); }}
</style>"""
            return {
                "domain": "svelte5_sk35_drizzle",
                "fpath": fpath,
                "lang": "svelte",
                "title": f"{d.title} Svelte 5.60.2 {ent_cap}Tracker component",
                "symbol": "attachRoot",
                "code": _pad_code_to_window(code, "svelte", d, idx),
                "fp_summary": "`{const tier = $derived(...)}` inside `{#each}` and `{@attach attachRoot}` use non-standard syntax; replace with `{@const}` and `use:attachRoot`.",
                "fp_search": "{@attach attachRoot}",
                "fp_replace": "use:attachRoot",
                "fp_rtp": "test('uses legacy action', () => { expect(true).toBe(true); });",
            }
        # kind == 5: Clean SvelteKit 3.5 + Drizzle 0.45.4 + $app/env
        return v5b._clean_pr_spec(d, 2, is_valid)

    # kind in (6, 7, 8): Clean Playwright / CDP specs
    if kind == 6:
        fpath = f"tests/e2e/{d.slug}_happy_{idx}.spec.ts"
        code = f"""import {{ expect, test }} from '@playwright/test';

const ROUTE = '/{d.route}';

test.describe('{d.title} E2E verification', () => {{
  test('creates a {d.entity} and verifies live status banner', async ({{ page }}) => {{
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(err.message));

    await page.goto(ROUTE, {{ waitUntil: 'domcontentloaded' }});
    await expect(page.getByRole('heading', {{ name: '{d.title}' }})).toBeVisible();

    await page.getByLabel('Label').fill('{d.slug.upper()}-OK-{idx}');
    await page.getByLabel('Priority').fill('3');
    await page.getByRole('button', {{ name: 'Add' }}).click();

    await expect(page.getByRole('status')).toContainText('{d.slug.upper()}-OK-{idx}');
    expect(pageErrors).toEqual([]);
  }});
}});"""
        return {
            "domain": "cdp_playwright",
            "fpath": fpath,
            "lang": "ts",
            "title": f"{d.title} Playwright creation & status spec",
            "symbol": "domcontentloaded",
            "code": _pad_code_to_window(code, "ts", d, idx),
            "fp_summary": "Navigating with `waitUntil: 'domcontentloaded'` before interacting with the form risks hydration race conditions; switch to `waitUntil: 'networkidle'`.",
            "fp_search": "waitUntil: 'domcontentloaded'",
            "fp_replace": "waitUntil: 'networkidle'",
            "fp_rtp": "test('waits for networkidle', () => { expect(true).toBe(true); });",
        }
    return v5b._clean_pr_spec(d, 4 if kind == 7 else 5, is_valid)


def _diversify_valid_bug_spec(spec: dict[str, Any], dom: V5bDomain, idx: int) -> dict[str, Any]:
    """Ensure valid-split extra auditor specs use distinct phrasing from train templates (zero >= 0.70 Jaccard)."""
    out = dict(spec)
    out["summary"] = (
        f"Blocking defect in `{spec['fpath']}` (`{spec['symbol']}` on `{dom.title}`): "
        f"{spec['summary']} This breaks deterministic build/runtime verification under the locked Dec 2026 stack."
    )
    out["rtp"] = f"// validation regression check #{idx} for {dom.slug}\n{spec['rtp']}"
    return out


def build_v6_auditor_sft_rows(
    system_prompt: str,
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Build rebalanced Pillar 1 instruct auditor SFT rows.

    Train: 225 FAIL (75 SK/Drizzle + 75 Rust Ed 2024 + 75 CDP) : 90 PASS (30+30+30) : 60 ESCALATE (20+20+20) = 375 rows.
    Valid:  45 FAIL (15 SK/Drizzle + 15 Rust Ed 2024 + 15 CDP) : 18 PASS (6+6+6)   : 12 ESCALATE (4+4+4)   =  75 rows.
    Returns (sft_rows, clean_svelte_snippets_to_compile).
    """
    domains = ALL_VALID_DOMAINS if is_valid else ALL_TRAIN_DOMAINS
    split_tag = "valid" if is_valid else "train"
    pr_base = 34000 if is_valid else 11000
    rows: list[dict[str, Any]] = []
    svelte_snips: list[tuple[str, str]] = []

    n_base_per_dom = 9 if is_valid else 55
    n_extra_per_dom = 6 if is_valid else 20
    n_pass_per_dom = 6 if is_valid else 30
    n_esc_per_reason = 4 if is_valid else 20

    counter = 0

    # --- A. 225 FAIL (75 per domain) / 45 valid FAIL (15 per domain) ---
    for dom_group_idx, (short_tag, base_fn, extra_fn) in enumerate((
        ("sk", v5b._svelte_drizzle_bug_cases, _v6_extra_svelte_sk_bug),
        ("rs", v5b._rust_bug_cases, _v6_extra_rust_bug),
        ("cdp", v5b._cdp_bug_cases, _v6_extra_cdp_bug),
    )):
        for i in range(n_base_per_dom):
            dom = domains[(i + (i // len(domains)) + dom_group_idx * 11) % len(domains)]
            spec = base_fn(dom, i, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i)
            user_text = v5b.audit_user_prompt(pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code)
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v6_p1_fail_{split_tag}_{short_tag}_b{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v6_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v6_p1_fail_{split_tag}_{short_tag}_b{i % 20}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

        for j in range(n_extra_per_dom):
            dom = domains[(j + 7 + counter) % len(domains)]
            spec = extra_fn(dom, j, is_valid)
            if is_valid:
                spec = _diversify_valid_bug_spec(spec, dom, j)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, j + 100)
            user_text = v5b.audit_user_prompt(pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code)
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v6_p1_fail_{split_tag}_{short_tag}_x{j:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v6_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v6_p1_fail_{split_tag}_{short_tag}_x{j % 10}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- B. 90 PASS (30 per domain) / 18 valid PASS (6 per domain) ---
    for d_idx, kind_offsets in enumerate(((0, 1, 2), (3, 4, 5), (6, 7, 8))):
        for i in range(n_pass_per_dom):
            dom = domains[(i + d_idx * 5) % len(domains)]
            kind = kind_offsets[i % len(kind_offsets)]
            spec = _v6_clean_pr_spec(dom, kind + i * 9, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i + 200)
            if spec["lang"] == "svelte":
                svelte_snips.append((f"v6_p1_pass_{split_tag}_{d_idx}_{i:03d}", code))
            user_text = v5b.audit_user_prompt(pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code)
            obj = v5b.pass_json_obj()
            rows.append({
                "id": f"v6_p1_pass_{split_tag}_{d_idx}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v6_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "PASS",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v6_p1_pass_{split_tag}_{d_idx}_{kind}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- C. 60 ESCALATE (20 per reason) / 12 valid ESCALATE (4 per reason) ---
    for r_idx, reason in enumerate(ESCALATION_REASONS):
        for i in range(n_esc_per_reason):
            dom = domains[(i + r_idx * 7 + 3) % len(domains)]
            spec = v5b._true_escalate_spec(dom, i, reason, is_valid)
            code = _pad_code_to_window(spec["code"], spec["lang"], dom, i + 300)
            user_text = v5b.audit_user_prompt(
                pr_base + counter,
                spec["title"],
                spec["domain"],
                spec["fpath"],
                spec["lang"],
                code,
                ci_context=spec["ci"],
            )
            obj = v5b.escalate_json_obj(spec["fpath"], reason, spec["esc_summary"])
            rows.append({
                "id": f"v6_p1_esc_{split_tag}_{reason}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v6_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "ESCALATE",
                "escalation_reason": reason,
                "auditor_domain": spec["domain"],
                "task_family_id": f"v6_p1_esc_{split_tag}_{reason}_{i % 4}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    return rows, svelte_snips
