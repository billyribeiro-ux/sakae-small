#!/usr/bin/env python3
"""Build 26 live `svelte@5.61.0` (0-error, 0-warning) + `tsc@7.1.1-rc` interactive A11y
and `$props()` hygiene rows (`data/v2_staging/v2_svelte5_interactive_a11y.jsonl`) PLUS
16 live `tsc@7.1.1-rc`-verified SvelteKit 3.5 `$app/server` (`query`/`command`/`form`) +
Valibot + Drizzle + `$app/env` rows (`data/v2_staging/v2_sk35_remote_valibot.jsonl`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import rlvr_grpo
from evals.run_svelte5_probe_3seed import verify_svelte5_snippet

VERIFIER_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
OUT_SV = REPO_ROOT / "data/v2_staging/v2_svelte5_interactive_a11y.jsonl"
OUT_SK = REPO_ROOT / "data/v2_staging/v2_sk35_remote_valibot.jsonl"


def build_navbar_component(brand: str, routes: list[tuple[str, str]]) -> str:
    items_ts = ", ".join(f"{{ href: '{h}', label: '{l}' }}" for h, l in routes)
    return f"""<script lang="ts">
  import {{ page }} from '$app/state';

  interface NavLink {{
    href: string;
    label: string;
  }}

  interface Props {{
    brand?: string;
    links?: NavLink[];
  }}

  let {{
    brand = '{brand}',
    links = [{items_ts}],
  }}: Props = $props();

  let menuOpen = $state(false);
  const currentPath = $derived(page.url.pathname);

  function closeMenu() {{
    menuOpen = false;
  }}

  function handleWindowKeydown(event: KeyboardEvent) {{
    if (event.key === 'Escape' && menuOpen) {{
      menuOpen = false;
    }}
  }}
</script>

<svelte:window onkeydown={{handleWindowKeydown}} />

<header class="topbar">
  <a class="brand" href="/">{{brand}}</a>

  <nav class="desktop-nav" aria-label="Primary navigation">
    {{#each links as link (link.href)}}
      <a
        href={{link.href}}
        class="nav-link"
        class:active={{currentPath === link.href}}
        aria-current={{currentPath === link.href ? 'page' : undefined}}
      >
        {{link.label}}
      </a>
    {{/each}}
  </nav>

  <button
    type="button"
    class="menu-btn"
    aria-expanded={{menuOpen}}
    aria-controls="mobile-nav-drawer"
    onclick={{() => (menuOpen = !menuOpen)}}
  >
    {{menuOpen ? 'Close menu' : 'Open menu'}}
  </button>
</header>

{{#if menuOpen}}
  <div class="drawer-layer">
    <button
      type="button"
      class="backdrop"
      aria-label="Close navigation menu"
      onclick={{closeMenu}}
    ></button>
    <aside id="mobile-nav-drawer" class="drawer" aria-label="Mobile navigation">
      <div class="drawer-head">
        <span>{{brand}}</span>
        <button type="button" class="close-btn" onclick={{closeMenu}}>Close</button>
      </div>
      <ul class="drawer-list">
        {{#each links as link (link.href)}}
          <li>
            <a
              href={{link.href}}
              class="drawer-link"
              class:active={{currentPath === link.href}}
              aria-current={{currentPath === link.href ? 'page' : undefined}}
              onclick={{closeMenu}}
            >
              {{link.label}}
            </a>
          </li>
        {{/each}}
      </ul>
    </aside>
  </div>
{{/if}}

<style>
  .topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.75rem 1.25rem;
    background: oklch(0.18 0.02 255);
    color: oklch(0.96 0.01 255);
  }}
  .brand {{
    font-weight: 700;
    color: inherit;
    text-decoration: none;
  }}
  .desktop-nav {{
    display: flex;
    gap: 1rem;
  }}
  .nav-link,
  .drawer-link {{
    min-height: 44px;
    display: inline-flex;
    align-items: center;
    padding: 0 0.75rem;
    border-radius: 0.5rem;
    color: inherit;
    text-decoration: none;
  }}
  .active {{
    background: oklch(0.32 0.08 255);
  }}
  .menu-btn,
  .close-btn {{
    min-height: 44px;
    min-width: 44px;
    padding: 0 0.875rem;
    border: 1px solid oklch(0.45 0.03 255);
    border-radius: 0.5rem;
    background: oklch(0.24 0.02 255);
    color: inherit;
    cursor: pointer;
  }}
  .drawer-layer {{
    position: fixed;
    inset: 0;
    z-index: 40;
    display: flex;
    justify-content: flex-end;
  }}
  .backdrop {{
    position: absolute;
    inset: 0;
    border: 0;
    background: oklch(0.1 0.01 255 / 0.65);
    cursor: pointer;
  }}
  .drawer {{
    position: relative;
    z-index: 1;
    width: min(20rem, 85vw);
    padding: 1rem;
    background: oklch(0.2 0.02 255);
    color: oklch(0.96 0.01 255);
  }}
  .drawer-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 1rem;
  }}
  .drawer-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.5rem;
  }}
</style>
"""


def build_palette_component(title: str, placeholder: str, action_label: str) -> str:
    return f"""<script lang="ts">
  export interface QuickItem {{
    id: string;
    label: string;
    category: string;
  }}

  interface Props {{
    items: QuickItem[];
    initialQuery?: string;
    onSelect: (item: QuickItem) => void;
  }}

  let {{ items, initialQuery = '', onSelect }}: Props = $props();

  let draftQuery = $state<string | null>(null);
  const query = $derived(draftQuery ?? initialQuery);
  let activeIndex = $state(0);

  const filtered = $derived.by(() => {{
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) => item.label.toLowerCase().includes(q) || item.category.toLowerCase().includes(q),
    );
  }});

  const safeIndex = $derived(filtered.length === 0 ? 0 : Math.min(activeIndex, filtered.length - 1));

  function handleKeydown(event: KeyboardEvent) {{
    if (filtered.length === 0) return;
    if (event.key === 'ArrowDown') {{
      event.preventDefault();
      activeIndex = (safeIndex + 1) % filtered.length;
    }} else if (event.key === 'ArrowUp') {{
      event.preventDefault();
      activeIndex = (safeIndex - 1 + filtered.length) % filtered.length;
    }} else if (event.key === 'Enter') {{
      event.preventDefault();
      const chosen = filtered[safeIndex];
      if (chosen) onSelect(chosen);
    }} else if (event.key === 'Escape') {{
      draftQuery = '';
      activeIndex = 0;
    }}
  }}
</script>

<section class="palette" aria-label="{title}">
  <label class="sr-only" for="quick-search-input">{title}</label>
  <input
    id="quick-search-input"
    type="search"
    class="search-input"
    placeholder="{placeholder}"
    value={{query}}
    oninput={{(e) => {{
      draftQuery = e.currentTarget.value;
      activeIndex = 0;
    }}}}
    onkeydown={{handleKeydown}}
    aria-controls="quick-results-list"
  />

  <ul id="quick-results-list" class="results" aria-label="{action_label}">
    {{#each filtered as item, idx (item.id)}}
      <li>
        <button
          type="button"
          class="result-btn"
          class:active={{idx === safeIndex}}
          aria-current={{idx === safeIndex ? 'true' : undefined}}
          onmouseenter={{() => (activeIndex = idx)}}
          onclick={{() => onSelect(item)}}
        >
          <span class="label">{{item.label}}</span>
          <span class="cat">{{item.category}}</span>
        </button>
      </li>
    {{:else}}
      <li class="empty">No matching entries for "{{query}}".</li>
    {{/each}}
  </ul>
</section>

<style>
  .palette {{
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.18 0.02 260);
    color: oklch(0.95 0.01 260);
  }}
  .sr-only {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }}
  .search-input {{
    min-height: 44px;
    padding: 0 0.875rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(0.4 0.03 260);
    background: oklch(0.14 0.02 260);
    color: inherit;
  }}
  .results {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.25rem;
  }}
  .result-btn {{
    width: 100%;
    min-height: 44px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 0.75rem;
    border: 0;
    border-radius: 0.5rem;
    background: transparent;
    color: inherit;
    cursor: pointer;
    text-align: left;
  }}
  .result-btn.active {{
    background: oklch(0.32 0.09 260);
  }}
  .cat {{
    font-size: 0.85rem;
    color: oklch(0.75 0.03 260);
  }}
  .empty {{
    padding: 0.75rem;
    color: oklch(0.72 0.02 260);
  }}
</style>
"""


def build_accordion_component(heading: str) -> str:
    return f"""<script lang="ts">
  import type {{ Snippet }} from 'svelte';

  export interface DisclosureItem {{
    id: string;
    title: string;
    body: string;
  }}

  interface Props {{
    items: DisclosureItem[];
    initialOpenId?: string | null;
    badge?: Snippet<[DisclosureItem]>;
  }}

  let {{ items, initialOpenId = null, badge }}: Props = $props();

  let selectedId = $state<string | null | undefined>(undefined);
  const openId = $derived(selectedId === undefined ? initialOpenId : selectedId);

  function toggle(id: string) {{
    selectedId = openId === id ? null : id;
  }}
</script>

<section class="accordion" aria-label="{heading}">
  <h2>{heading}</h2>
  {{#each items as item (item.id)}}
    <article class="row">
      <h3>
        <button
          type="button"
          class="trigger"
          aria-expanded={{openId === item.id}}
          aria-controls={{`panel-${{item.id}}`}}
          onclick={{() => toggle(item.id)}}
        >
          <span>{{item.title}}</span>
          {{#if badge}}
            {{@render badge(item)}}
          {{/if}}
        </button>
      </h3>
      {{#if openId === item.id}}
        <div id={{`panel-${{item.id}}`}} class="panel">
          <p>{{item.body}}</p>
        </div>
      {{/if}}
    </article>
  {{:else}}
    <p class="empty">No items available.</p>
  {{/each}}
</section>

<style>
  .accordion {{
    display: grid;
    gap: 0.5rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.19 0.02 245);
    color: oklch(0.95 0.01 245);
  }}
  .row {{
    border: 1px solid oklch(0.32 0.03 245);
    border-radius: 0.5rem;
    overflow: hidden;
  }}
  h3 {{
    margin: 0;
  }}
  .trigger {{
    width: 100%;
    min-height: 44px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 1rem;
    border: 0;
    background: oklch(0.24 0.02 245);
    color: inherit;
    font: inherit;
    cursor: pointer;
    text-align: left;
  }}
  .panel {{
    padding: 0.75rem 1rem;
    background: oklch(0.16 0.02 245);
  }}
  .empty {{
    color: oklch(0.72 0.02 245);
  }}
</style>
"""


def build_drawer_component(title: str, fields: tuple[str, str, str]) -> str:
    f1, f2, f3 = fields
    return f"""<script lang="ts">
  export interface DrawerConfig {{
    {f1}: boolean;
    {f2}: boolean;
    {f3}: string;
  }}

  interface Props {{
    open?: boolean;
    initial: DrawerConfig;
    onApply: (next: DrawerConfig) => void;
    onClose: () => void;
  }}

  let {{ open = false, initial, onApply, onClose }}: Props = $props();

  let draft = $state<DrawerConfig | null>(null);
  const current = $derived(draft ?? initial);
  const isDirty = $derived(
    current.{f1} !== initial.{f1} ||
      current.{f2} !== initial.{f2} ||
      current.{f3} !== initial.{f3},
  );

  function patch(partial: Partial<DrawerConfig>) {{
    draft = {{ ...current, ...partial }};
  }}

  function reset() {{
    draft = null;
  }}

  function handleSave(event: SubmitEvent) {{
    event.preventDefault();
    onApply({{ ...current }});
    draft = null;
  }}

  function handleKeydown(event: KeyboardEvent) {{
    if (event.key === 'Escape' && open) {{
      onClose();
    }}
  }}
</script>

<svelte:window onkeydown={{handleKeydown}} />

{{#if open}}
  <div class="drawer-shell">
    <button type="button" class="scrim" aria-label="Dismiss {title}" onclick={{onClose}}></button>
    <aside class="panel" aria-label="{title}">
      <header class="head">
        <h2>{title}</h2>
        <button type="button" class="icon-btn" onclick={{onClose}}>Close</button>
      </header>

      <form class="form" onsubmit={{handleSave}}>
        <label class="toggle">
          <input
            type="checkbox"
            checked={{current.{f1}}}
            onchange={{(e) => patch({{ {f1}: e.currentTarget.checked }})}}
          />
          <span>Enable {f1}</span>
        </label>

        <label class="toggle">
          <input
            type="checkbox"
            checked={{current.{f2}}}
            onchange={{(e) => patch({{ {f2}: e.currentTarget.checked }})}}
          />
          <span>Enable {f2}</span>
        </label>

        <label class="select-field">
          <span>{f3}</span>
          <select
            value={{current.{f3}}}
            onchange={{(e) => patch({{ {f3}: e.currentTarget.value }})}}
          >
            <option value="us-east">us-east</option>
            <option value="eu-west">eu-west</option>
            <option value="ap-south">ap-south</option>
          </select>
        </label>

        <footer class="actions">
          <button type="button" class="btn-secondary" disabled={{!isDirty}} onclick={{reset}}>
            Reset
          </button>
          <button type="submit" class="btn-primary" disabled={{!isDirty}}>
            Save changes
          </button>
        </footer>
      </form>
    </aside>
  </div>
{{/if}}

<style>
  .drawer-shell {{
    position: fixed;
    inset: 0;
    z-index: 50;
    display: flex;
    justify-content: flex-end;
  }}
  .scrim {{
    position: absolute;
    inset: 0;
    border: 0;
    background: oklch(0.08 0.01 250 / 0.6);
    cursor: pointer;
  }}
  .panel {{
    position: relative;
    z-index: 1;
    width: min(24rem, 90vw);
    padding: 1.25rem;
    background: oklch(0.2 0.02 250);
    color: oklch(0.95 0.01 250);
    display: grid;
    align-content: start;
    gap: 1rem;
  }}
  .head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .form {{
    display: grid;
    gap: 0.875rem;
  }}
  .toggle,
  .select-field {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
  }}
  .actions {{
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(0.45 0.04 250);
    background: oklch(0.28 0.03 250);
    color: inherit;
    cursor: pointer;
  }}
  .btn-primary {{
    background: oklch(0.55 0.16 250);
  }}
</style>
"""


def build_tabs_component(title: str) -> str:
    return f"""<script lang="ts">
  export interface TabDef {{
    id: string;
    label: string;
    content: string;
  }}

  interface Props {{
    tabs: TabDef[];
    initialTabId?: string;
  }}

  let {{ tabs, initialTabId }}: Props = $props();
  let chosenId = $state<string | null>(null);
  const activeId = $derived(chosenId ?? initialTabId ?? tabs[0]?.id ?? '');
  const activeTab = $derived(tabs.find((t) => t.id === activeId) ?? tabs[0] ?? null);

  function handleTabKeydown(event: KeyboardEvent, idx: number) {{
    if (tabs.length === 0) return;
    if (event.key === 'ArrowRight') {{
      event.preventDefault();
      chosenId = tabs[(idx + 1) % tabs.length].id;
    }} else if (event.key === 'ArrowLeft') {{
      event.preventDefault();
      chosenId = tabs[(idx - 1 + tabs.length) % tabs.length].id;
    }}
  }}
</script>

<section class="tabs-card" aria-label="{title}">
  <div role="tablist" aria-label="{title}" class="tab-bar">
    {{#each tabs as tab, idx (tab.id)}}
      <button
        type="button"
        role="tab"
        id={{`tab-${{tab.id}}`}}
        aria-selected={{tab.id === activeId}}
        aria-controls={{`tabpanel-${{tab.id}}`}}
        tabindex={{tab.id === activeId ? 0 : -1}}
        class="tab-btn"
        class:selected={{tab.id === activeId}}
        onclick={{() => (chosenId = tab.id)}}
        onkeydown={{(e) => handleTabKeydown(e, idx)}}
      >
        {{tab.label}}
      </button>
    {{/each}}
  </div>

  {{#if activeTab}}
    <div
      role="tabpanel"
      id={{`tabpanel-${{activeTab.id}}`}}
      aria-labelledby={{`tab-${{activeTab.id}}`}}
      class="tab-panel"
    >
      <p>{{activeTab.content}}</p>
    </div>
  {{/if}}
</section>

<style>
  .tabs-card {{
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.19 0.02 250);
    color: oklch(0.95 0.01 250);
  }}
  .tab-bar {{
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
  }}
  .tab-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border: 1px solid oklch(0.38 0.03 250);
    border-radius: 0.5rem;
    background: transparent;
    color: inherit;
    cursor: pointer;
  }}
  .tab-btn.selected {{
    background: oklch(0.34 0.1 250);
  }}
  .tab-panel {{
    padding: 0.75rem;
    border-radius: 0.5rem;
    background: oklch(0.15 0.02 250);
  }}
</style>
"""


def build_dialog_component(title: str, confirm_label: str) -> str:
    return f"""<script lang="ts">
  interface Props {{
    open: boolean;
    targetName: string;
    onConfirm: () => void;
    onCancel: () => void;
  }}

  let {{ open, targetName, onConfirm, onCancel }}: Props = $props();
  let dialogEl = $state<HTMLDialogElement | null>(null);

  $effect(() => {{
    if (!dialogEl) return;
    if (open && !dialogEl.open) {{
      dialogEl.showModal();
    }} else if (!open && dialogEl.open) {{
      dialogEl.close();
    }}
  }});
</script>

<dialog
  bind:this={{dialogEl}}
  class="confirm-dialog"
  aria-labelledby="dlg-title"
  oncancel={{(e) => {{
    e.preventDefault();
    onCancel();
  }}}}
>
  <h2 id="dlg-title">{title}</h2>
  <p>Confirm action for <strong>{{targetName}}</strong>?</p>
  <div class="actions">
    <button type="button" onclick={{onCancel}}>Cancel</button>
    <button type="button" class="danger" onclick={{onConfirm}}>{confirm_label}</button>
  </div>
</dialog>

<style>
  .confirm-dialog {{
    border: 1px solid oklch(0.4 0.04 250);
    border-radius: 0.75rem;
    padding: 1.25rem;
    background: oklch(0.2 0.02 250);
    color: oklch(0.95 0.01 250);
  }}
  .actions {{
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
    margin-top: 1rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(0.45 0.04 250);
    background: oklch(0.28 0.03 250);
    color: inherit;
    cursor: pointer;
  }}
  .danger {{
    background: oklch(0.48 0.18 25);
  }}
</style>
"""


def build_sv_rows() -> list[dict[str, Any]]:
    specs: list[tuple[str, str, str, str]] = []
    # 5 navbars
    nav_configs = [
        ("v2_sv5_nav_01_docs", "think", "DocsPortal", [("/docs", "Docs"), ("/api", "API"), ("/guides", "Guides")]),
        ("v2_sv5_nav_02_cloud", "instruct", "CloudOps", [("/clusters", "Clusters"), ("/logs", "Logs"), ("/billing", "Billing")]),
        ("v2_sv5_nav_03_fintech", "think", "LedgerHQ", [("/accounts", "Accounts"), ("/transfers", "Transfers"), ("/audit", "Audit")]),
        ("v2_sv5_nav_04_studio", "instruct", "MonoStudio", [("/work", "Work"), ("/journal", "Journal"), ("/contact", "Contact")]),
        ("v2_sv5_nav_05_status", "think", "PulseGrid", [("/overview", "Overview"), ("/incidents", "Incidents"), ("/sla", "SLA")]),
    ]
    for pid, mode, brand, routes in nav_configs:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 + SvelteKit 3.5 responsive topbar and mobile drawer component for `{brand}` using `$app/state`, `$state`, `$derived`, semantic `<button type=\"button\">` controls (zero `a11y_*` warnings), and scoped OKLCH CSS.",
            build_navbar_component(brand, routes),
        ))

    # 5 keyboard-navigable quick pickers / palettes with initialQuery prop (zero state_referenced_locally)
    pal_configs = [
        ("v2_sv5_pal_01_symbols", "think", "Symbol Finder", "Jump to symbol...", "Matching symbols"),
        ("v2_sv5_pal_02_workspaces", "instruct", "Workspace Switcher", "Filter workspaces...", "Workspaces"),
        ("v2_sv5_pal_03_routes", "think", "Route Launcher", "Go to route...", "Available routes"),
        ("v2_sv5_pal_04_snippets", "instruct", "Snippet Picker", "Search snippets...", "Snippets"),
        ("v2_sv5_pal_05_tags", "think", "Label Selector", "Filter labels...", "Labels"),
    ]
    for pid, mode, title, ph, act in pal_configs:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 TypeScript `{title}` search picker component accepting `initialQuery?: string` via `$props()` without triggering `state_referenced_locally`, with ArrowDown/ArrowUp/Enter/Escape keyboard navigation, semantic `<button>` items, and zero compiler or a11y warnings.",
            build_palette_component(title, ph, act),
        ))

    # 5 accessible accordions with {#snippet}/{@render}
    acc_configs = [
        ("v2_sv5_acc_01_changelog", "think", "Release Changelog"),
        ("v2_sv5_acc_02_runbook", "instruct", "Incident Runbook"),
        ("v2_sv5_acc_03_security", "think", "Security Controls"),
        ("v2_sv5_acc_04_api_limits", "instruct", "API Rate Limits"),
        ("v2_sv5_acc_05_onboarding", "think", "Workspace Checklist"),
    ]
    for pid, mode, heading in acc_configs:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 TypeScript accessible `{heading}` disclosure accordion using `$props()` (`items`, `initialOpenId`, optional `badge` snippet), `$state`, `$derived`, `aria-expanded`/`aria-controls`, `{{#snippet}}`/`{{@render}}`, and zero compiler or a11y warnings.",
            build_accordion_component(heading),
        ))

    # 5 slide-over drawers with dirty-state & reset (zero state_referenced_locally)
    drw_configs = [
        ("v2_sv5_drw_01_filters", "think", "Query Filters", ("includeArchived", "strictMatch", "region")),
        ("v2_sv5_drw_02_alerts", "instruct", "Alert Preferences", ("emailDigest", "pagerEscalation", "region")),
        ("v2_sv5_drw_03_export", "think", "Export Options", ("includeHeaders", "compressGzip", "region")),
        ("v2_sv5_drw_04_theme", "instruct", "Display Options", ("highContrast", "compactRows", "region")),
        ("v2_sv5_drw_05_sync", "think", "Sync Settings", ("autoRetry", "verifyChecksums", "region")),
    ]
    for pid, mode, title, fields in drw_configs:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 TypeScript slide-over `{title}` drawer panel accepting `initial` config via `$props()` without `state_referenced_locally`, computing a `$derived` dirty flag, Reset and Save buttons, Escape key dismissal, semantic backdrop `<button>`, and scoped OKLCH CSS.",
            build_drawer_component(title, fields),
        ))

    # 3 accessible tablists + 3 native <dialog> modals
    for pid, mode, title in [
        ("v2_sv5_tab_01_metrics", "think", "Telemetry Tabs"),
        ("v2_sv5_tab_02_docs", "instruct", "SDK Reference Tabs"),
        ("v2_sv5_tab_03_billing", "think", "Billing Tabs"),
    ]:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 TypeScript accessible `{title}` tablist component with `role=\"tablist\"`, `role=\"tab\"`, ArrowLeft/ArrowRight keyboard navigation, `$props()` `initialTabId` without `state_referenced_locally`, and zero compiler/a11y warnings.",
            build_tabs_component(title),
        ))

    for pid, mode, title, btn in [
        ("v2_sv5_dlg_01_revoke", "think", "Revoke API Key", "Revoke"),
        ("v2_sv5_dlg_02_delete", "instruct", "Delete Environment", "Delete"),
        ("v2_sv5_dlg_03_rotate", "think", "Rotate Webhook Secret", "Rotate"),
    ]:
        specs.append((
            pid,
            mode,
            f"Write a Svelte 5.61 TypeScript native `<dialog>` confirmation component for `{title}` using `$props()`, `$state`, `$effect` `showModal()`/`close()`, and zero compiler or a11y warnings.",
            build_dialog_component(title, btn),
        ))

    rows: list[dict[str, Any]] = []
    for idx, (pid, mode, prompt, code) in enumerate(specs, start=1):
        static_errs = verify_svelte5_snippet(code)
        if static_errs:
            raise RuntimeError(f"Static Svelte5 fail on {pid}: {static_errs}")
        res = rlvr_grpo.compile_svelte5_blocks([code], VERIFIER_DIR)
        if not res or not res[0].get("ok") or res[0].get("warnings"):
            raise RuntimeError(f"Svelte5 compile/warn fail on {pid}: {res}")
        ts_errs = rlvr_grpo.check_typescript_blocks([code], VERIFIER_DIR)
        if ts_errs:
            raise RuntimeError(f"TS check fail on {pid}: {ts_errs}")
        asst: dict[str, Any] = {"role": "assistant", "content": f"```svelte\n{code.strip()}\n```"}
        if mode == "think":
            asst["reasoning_content"] = (
                "Avoid `state_referenced_locally` by storing nullable local overrides in `$state` and deriving the "
                "effective value via `$derived(override ?? propValue)`. Place all `onclick` handlers on semantic "
                "`<button type=\"button\">` elements (including modal/drawer scrims) so zero `a11y_*` warnings fire."
            )
        rows.append({
            "id": pid,
            "pool": "v2_svelte5_interactive_a11y",
            "domain": "core_stack",
            "mode": mode,
            "messages": [{"role": "user", "content": prompt}, asst],
        })
        print(f"[PASS-SV] {idx:2d}/{len(specs)} {pid} (svelte@5.61.0 0-warn + tsc)", flush=True)
    return rows


def build_sk35_rows() -> list[dict[str, Any]]:
    domains = [
        ("v2_sk35_01_milestones", "think", "milestones", "milestone", "title", "projectId"),
        ("v2_sk35_02_flags", "instruct", "featureFlags", "flag", "key", "envId"),
        ("v2_sk35_03_tokens", "think", "apiTokens", "token", "label", "orgId"),
        ("v2_sk35_04_webhooks", "instruct", "webhooks", "webhook", "endpointUrl", "orgId"),
        ("v2_sk35_05_seats", "think", "billingSeats", "seat", "memberEmail", "accountId"),
        ("v2_sk35_06_incidents", "instruct", "incidents", "incident", "summary", "serviceId"),
        ("v2_sk35_07_invites", "think", "teamInvites", "invite", "email", "teamId"),
        ("v2_sk35_08_secrets", "instruct", "envSecrets", "secret", "name", "projectId"),
        ("v2_sk35_09_rollbacks", "think", "rollbacks", "rollback", "targetRelease", "serviceId"),
        ("v2_sk35_10_exports", "instruct", "auditExports", "exportJob", "format", "orgId"),
        ("v2_sk35_11_tickets", "think", "supportTickets", "ticket", "subject", "customerId"),
        ("v2_sk35_12_crons", "instruct", "cronSchedules", "schedule", "cronExpr", "projectId"),
        ("v2_sk35_13_buckets", "think", "storageBuckets", "bucket", "bucketName", "regionId"),
        ("v2_sk35_14_ratelimits", "instruct", "rateLimits", "rule", "routePattern", "orgId"),
    ]
    rows: list[dict[str, Any]] = []
    for idx, (pid, mode, table, entity, field, parent_id) in enumerate(domains, start=1):
        code = f"""import {{ query, command, form }} from '$app/server';
import * as v from 'valibot';
import {{ and, desc, eq }} from 'drizzle-orm';
import {{ db }} from '#lib/server/db';
import {{ {table} }} from '#lib/server/schema';

const ListSchema = v.object({{
  {parent_id}: v.pipe(v.string(), v.minLength(3), v.maxLength(64)),
}});

const CreateSchema = v.object({{
  {parent_id}: v.pipe(v.string(), v.minLength(3), v.maxLength(64)),
  {field}: v.pipe(v.string(), v.trim(), v.minLength(2), v.maxLength(120)),
}});

const DeleteSchema = v.object({{
  id: v.pipe(v.string(), v.minLength(3), v.maxLength(64)),
  {parent_id}: v.pipe(v.string(), v.minLength(3), v.maxLength(64)),
}});

export const list_{table} = query(ListSchema, async (input) => {{
  return db
    .select()
    .from({table})
    .where(eq({table}.{parent_id}, input.{parent_id}))
    .orderBy(desc({table}.createdAt))
    .limit(50);
}});

export const create_{entity} = form(CreateSchema, async (input) => {{
  const [inserted] = await db
    .insert({table})
    .values({{
      {parent_id}: input.{parent_id},
      {field}: input.{field},
    }})
    .returning();
  return {{ ok: true, item: inserted }};
}});

export const delete_{entity} = command(DeleteSchema, async (input) => {{
  const deleted = await db
    .delete({table})
    .where(and(eq({table}.id, input.id), eq({table}.{parent_id}, input.{parent_id})))
    .returning({{ id: {table}.id }});
  return {{ deleted: deleted.length > 0 }};
}});
"""
        ok, err = rlvr_grpo.check_sk35_ts_block(code, VERIFIER_DIR, ["$app/server", "valibot", "drizzle-orm", "#lib/server/db"])
        if not ok:
            raise RuntimeError(f"SK3.5 fail on {pid}: {err}")
        prompt = (
            f"Write a SvelteKit 3.5.3 `{entity}.remote.ts` module (```ts) using `query`, `form`, and `command` from "
            "`$app/server`, `valibot` validation, `drizzle-orm` parameterized queries, and `#lib/server/db` "
            f"(never `$lib/`) for managing `{table}` scoped by `{parent_id}`."
        )
        asst: dict[str, Any] = {"role": "assistant", "content": f"```ts\n{code.strip()}\n```"}
        if mode == "think":
            asst["reasoning_content"] = (
                "Import `query`, `form`, and `command` from `$app/server`, validate all inputs with `valibot` schemas, "
                "use parameterized `drizzle-orm` builders, and import server modules via `#lib/server/*` (never `$lib/`)."
            )
        rows.append({
            "id": pid,
            "pool": "v2_sk35_remote_valibot",
            "domain": "core_stack",
            "mode": mode,
            "messages": [{"role": "user", "content": prompt}, asst],
        })
        print(f"[PASS-SK] {idx:2d}/16 {pid} (tsc + $app/server)", flush=True)

    # Plus 2 hooks.server.ts with $app/env + @sveltejs/kit/hooks + #lib/server/*
    for idx, (pid, mode, hdr_name, hdr_val) in enumerate(
        [
            ("v2_sk35_15_hooks_csp", "think", "Referrer-Policy", "strict-origin-when-cross-origin"),
            ("v2_sk35_16_hooks_frame", "instruct", "X-Frame-Options", "DENY"),
        ],
        start=15,
    ):
        code = f"""import type {{ Handle }} from '@sveltejs/kit';
import {{ sequence }} from '@sveltejs/kit/hooks';
import {{ dev }} from '$app/env';
import {{ resolveSession }} from '#lib/server/session';

const hydrateSession: Handle = async ({{ event, resolve }}) => {{
  const token = event.cookies.get('sid');
  event.locals.session = token ? await resolveSession(token) : null;
  return resolve(event);
}};

const securityHeaders: Handle = async ({{ event, resolve }}) => {{
  const response = await resolve(event);
  response.headers.set('{hdr_name}', '{hdr_val}');
  response.headers.set('X-Content-Type-Options', 'nosniff');
  if (!dev) {{
    response.headers.set('Strict-Transport-Security', 'max-age=63072000; includeSubDomains');
  }}
  return response;
}};

export const handle: Handle = sequence(hydrateSession, securityHeaders);
"""
        ok, err = rlvr_grpo.check_sk35_ts_block(code, VERIFIER_DIR, ["$app/env", "@sveltejs/kit/hooks", "#lib/server/"])
        if not ok:
            raise RuntimeError(f"SK3.5 hooks fail on {pid}: {err}")
        prompt = (
            "Write a SvelteKit 3.5.3 `src/hooks.server.ts` (```ts) using `sequence` from `@sveltejs/kit/hooks`, "
            "`dev` from `$app/env`, and `#lib/server/session` (never `$lib/` or `$app/environment`) that hydrates "
            f"`event.locals.session` and sets `{hdr_name}: {hdr_val}` plus HSTS in production."
        )
        asst = {"role": "assistant", "content": f"```ts\n{code.strip()}\n```"}
        if mode == "think":
            asst["reasoning_content"] = "Compose `hydrateSession` and `securityHeaders` with `sequence` from `@sveltejs/kit/hooks`, check `dev` from `$app/env`, and use `#lib/server/session`."
        rows.append({
            "id": pid,
            "pool": "v2_sk35_remote_valibot",
            "domain": "core_stack",
            "mode": mode,
            "messages": [{"role": "user", "content": prompt}, asst],
        })
        print(f"[PASS-SK] {idx:2d}/16 {pid} (tsc + $app/env)", flush=True)

    return rows


def main() -> int:
    OUT_SV.parent.mkdir(parents=True, exist_ok=True)
    sv_rows = build_sv_rows()
    sk_rows = build_sk35_rows()
    with OUT_SV.open("w", encoding="utf-8") as f:
        for r in sv_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with OUT_SK.open("w", encoding="utf-8") as f:
        for r in sk_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n[v2-sv-sk] WROTE {len(sv_rows)} Svelte 5 rows -> {OUT_SV}")
    print(f"[v2-sv-sk] WROTE {len(sk_rows)} SK3.5 rows -> {OUT_SK}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
