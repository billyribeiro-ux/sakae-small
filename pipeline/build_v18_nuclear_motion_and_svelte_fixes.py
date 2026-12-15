#!/usr/bin/env python3
"""Build Nuclear v18 Motion/WebGL + Svelte 5 Zero-Warning Targeted Fix dataset.

Combines:
  1. Stratified Motion/WebGL/Editorial Design slice from
     /Users/billyribeiro/forge-design-27b/data/release_v9/train_v9_nuclear_v10_ts7_annealed.jsonl
     (OGL/GLSL shaders, GSAP/ScrollTrigger/Lenis, Three.js WebGL2, wired Canvas 2D),
     strictly filtered through real svelte@5.61.0 (runes:true, 0 errors, 0 warnings),
     evals.run_svelte5_probe_3seed.verify_svelte5_snippet (0 static errors),
     zero legacy Svelte 4 / SK2 syntax, zero CDN URLs, zero eval overlap.
  2. Hand-authored, live svelte@5.61.0-compiled zero-warning Svelte 5 components
     explicitly teaching:
     - Zero `state_referenced_locally` ($props -> $derived / untrack(() => initial))
     - Clean command palette & list indexing (`let activeIndex = $state(0)`, never `$index`)
     - Accessible modal / dialog with standard HTML event attributes (zero `on:*`, zero a11y warnings)
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from evals.run_svelte5_probe_3seed import verify_svelte5_snippet

FORGE_SRC = Path("/Users/billyribeiro/forge-design-27b/data/release_v9/train_v9_nuclear_v10_ts7_annealed.jsonl")
OUT_PATH = REPO_ROOT / "data/sakae_clean_v10/v18_nuclear_motion_and_svelte_fixes.jsonl"
SVELTE_COMPILER_JS = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/svelte/compiler")

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
LEGACY_RE = re.compile(
    r"(from\s+['\"]svelte/store['\"]|\$lib/|\$app/environment|\$app/stores|"
    r"export\s+let\s+\w+|createEventDispatcher|on:click=|on:input=|on:submit=|<slot\b)"
)
CDN_RE = re.compile(r"https?://(?:cdn\.|unpkg\.com|esm\.sh|cdnjs\.)", re.IGNORECASE)

QUOTAS = {
    "ogl_glsl": 60,
    "gsap_lenis": 55,
    "threejs": 45,
    "canvas_wired": 30,
}

SVELTE_GOLD_FIXES: list[dict[str, str]] = [
    {
        "id": "v18_sv_props_derived_counter_zero_warn",
        "prompt": (
            "Build a Svelte 5 TypeScript counter component that accepts `initialCount?: number` and "
            "`step?: number` via `$props()`. Support increment, decrement, and reset without triggering "
            "Svelte 5's `state_referenced_locally` warning."
        ),
        "reasoning": (
            "Never initialize `$state(initialCount)` directly from a `$props()` binding because Svelte 5.61 "
            "emits `state_referenced_locally`. Instead store `let delta = $state(0)` and compute "
            "`const count = $derived(initialCount + delta)` so prop updates remain reactive with zero warnings."
        ),
        "code": r'''<script lang="ts">
  interface Props {
    initialCount?: number;
    step?: number;
  }

  let { initialCount = 0, step = 1 }: Props = $props();
  let delta = $state(0);

  const count = $derived(initialCount + delta);
  const doubled = $derived(count * 2);

  function increment(): void {
    delta += step;
  }

  function decrement(): void {
    delta -= step;
  }

  function reset(): void {
    delta = 0;
  }
</script>

<section class="counter" aria-label="Counter">
  <p class="readout">Count: <strong>{count}</strong> (2x: {doubled})</p>
  <div class="controls">
    <button type="button" onclick={decrement}>-{step}</button>
    <button type="button" onclick={reset}>Reset</button>
    <button type="button" onclick={increment}>+{step}</button>
  </div>
</section>

<style>
  .counter {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(16% 0.02 255);
    color: oklch(96% 0.01 255);
  }
  .readout {
    margin: 0;
  }
  .controls {
    display: flex;
    gap: 0.5rem;
  }
  button {
    min-height: 40px;
    padding: 0.5rem 0.9rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(40% 0.03 255);
    background: oklch(24% 0.03 255);
    color: inherit;
    cursor: pointer;
  }
</style>
''',
    },
    {
        "id": "v18_sv_props_untrack_editable_field_zero_warn",
        "prompt": (
            "Create a Svelte 5 TypeScript editable title bar component that accepts `defaultTitle?: string` "
            "via `$props()` and allows local editing and saving without triggering `state_referenced_locally`."
        ),
        "reasoning": (
            "When an editable draft intentionally captures only the initial prop value, wrap the read in "
            "`untrack(() => defaultTitle)` from `'svelte'` so Svelte 5 compiles with zero warnings."
        ),
        "code": r'''<script lang="ts">
  import { untrack } from 'svelte';

  interface Props {
    defaultTitle?: string;
    onSave?: (nextTitle: string) => void;
  }

  let { defaultTitle = 'Untitled Spec', onSave }: Props = $props();
  let draft = $state(untrack(() => defaultTitle));
  let savedMessage = $state('');

  const isDirty = $derived(draft.trim() !== defaultTitle.trim());

  function handleSubmit(event: SubmitEvent): void {
    event.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned) return;
    onSave?.(cleaned);
    savedMessage = `Saved "${cleaned}"`;
  }
</script>

<form class="editor" onsubmit={handleSubmit}>
  <label for="spec-title">Specification Title</label>
  <input id="spec-title" type="text" bind:value={draft} />
  <button type="submit" disabled={!isDirty}>Save</button>
  {#if savedMessage}
    <p class="status" role="status">{savedMessage}</p>
  {/if}
</form>

<style>
  .editor {
    display: grid;
    gap: 0.6rem;
    padding: 1rem;
    background: oklch(15% 0.015 260);
    color: oklch(95% 0.01 260);
    border-radius: 0.75rem;
  }
  input,
  button {
    min-height: 40px;
    padding: 0.45rem 0.75rem;
    border-radius: 0.45rem;
  }
  .status {
    margin: 0;
    color: oklch(78% 0.14 145);
  }
</style>
''',
    },
    {
        "id": "v18_sv_command_palette_active_index_zero_warn",
        "prompt": (
            "Build an accessible Svelte 5 TypeScript command palette with search filtering, "
            "keyboard navigation (ArrowDown, ArrowUp, Enter, Escape), and zero compiler or a11y warnings."
        ),
        "reasoning": (
            "Use explicit `let activeIndex = $state(0)` (never a `$`-prefixed variable like `$index`, which "
            "triggers `global_reference_invalid`). Use `<button type=\"button\">` inside `<li>` instead of "
            "click handlers on `<li>` to satisfy every Svelte 5 a11y rule with zero warnings."
        ),
        "code": r'''<script lang="ts">
  interface CommandItem {
    id: string;
    label: string;
    shortcut: string;
  }

  interface Props {
    commands?: CommandItem[];
    onSelect?: (item: CommandItem) => void;
  }

  const DEFAULT_COMMANDS: CommandItem[] = [
    { id: 'deploy', label: 'Deploy to Production', shortcut: 'G D' },
    { id: 'logs', label: 'Open Live Telemetry Logs', shortcut: 'G L' },
    { id: 'audit', label: 'Run Security Audit', shortcut: 'G A' },
  ];

  let { commands = DEFAULT_COMMANDS, onSelect }: Props = $props();
  let query = $state('');
  let activeIndex = $state(0);
  let lastSelected = $state('');

  const filtered = $derived(
    commands.filter((cmd) =>
      cmd.label.toLowerCase().includes(query.trim().toLowerCase())
    )
  );

  const clampedIndex = $derived(
    filtered.length === 0 ? 0 : Math.min(activeIndex, filtered.length - 1)
  );

  function selectItem(item: CommandItem): void {
    lastSelected = item.label;
    onSelect?.(item);
  }

  function handleKeydown(event: KeyboardEvent): void {
    if (filtered.length === 0) return;
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      activeIndex = (clampedIndex + 1) % filtered.length;
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      activeIndex = (clampedIndex - 1 + filtered.length) % filtered.length;
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const chosen = filtered[clampedIndex];
      if (chosen) selectItem(chosen);
    } else if (event.key === 'Escape') {
      query = '';
      activeIndex = 0;
    }
  }
</script>

<section class="palette" aria-label="Command palette">
  <label class="sr-label" for="cmd-search">Search commands</label>
  <input
    id="cmd-search"
    type="search"
    placeholder="Type a command..."
    bind:value={query}
    onkeydown={handleKeydown}
  />
  <ul class="list" role="listbox" aria-label="Matching commands">
    {#each filtered as cmd, idx (cmd.id)}
      <li>
        <button
          type="button"
          class="cmd-btn"
          class:active={idx === clampedIndex}
          aria-current={idx === clampedIndex ? 'true' : undefined}
          onclick={() => selectItem(cmd)}
        >
          <span>{cmd.label}</span>
          <kbd>{cmd.shortcut}</kbd>
        </button>
      </li>
    {/each}
  </ul>
  {#if lastSelected}
    <p class="selected" role="status">Executed: {lastSelected}</p>
  {/if}
</section>

<style>
  .palette {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.85rem;
    background: oklch(14% 0.02 255);
    color: oklch(96% 0.01 255);
  }
  .sr-label {
    font-size: 0.8rem;
    color: oklch(76% 0.02 255);
  }
  input {
    min-height: 42px;
    padding: 0.5rem 0.75rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.35rem;
  }
  .cmd-btn {
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.6rem 0.8rem;
    border-radius: 0.5rem;
    border: 1px solid transparent;
    background: oklch(20% 0.02 255);
    color: inherit;
    cursor: pointer;
  }
  .cmd-btn.active {
    border-color: oklch(75% 0.16 145);
    background: oklch(26% 0.04 255);
  }
  .selected {
    margin: 0;
    font-size: 0.875rem;
    color: oklch(78% 0.14 145);
  }
</style>
''',
    },
    {
        "id": "v18_sv_accessible_modal_dialog_zero_warn",
        "prompt": (
            "Build an accessible Svelte 5 TypeScript confirmation modal using native `<dialog>`, "
            "`$props()`, `$state()`, and `$effect()` with Escape handling and zero compiler warnings."
        ),
        "reasoning": (
            "Use standard `onclick` and `oncancel` attributes (never `on:click`), sync `<dialog>` open "
            "state cleanly in `$effect()`, and avoid any unused CSS selectors."
        ),
        "code": r'''<script lang="ts">
  interface Props {
    title?: string;
    description?: string;
    open?: boolean;
    onConfirm?: () => void;
    onClose?: () => void;
  }

  let {
    title = 'Confirm Rotation',
    description = 'Rotating the signing key invalidates active webhook tokens immediately.',
    open = $bindable(false),
    onConfirm,
    onClose,
  }: Props = $props();

  let dialogEl = $state<HTMLDialogElement | null>(null);

  $effect(() => {
    if (!dialogEl) return;
    if (open && !dialogEl.open) {
      dialogEl.showModal();
    } else if (!open && dialogEl.open) {
      dialogEl.close();
    }
  });

  function closeModal(): void {
    open = false;
    onClose?.();
  }

  function confirmModal(): void {
    onConfirm?.();
    open = false;
  }
</script>

<dialog
  class="modal"
  bind:this={dialogEl}
  aria-labelledby="modal-title"
  oncancel={(e) => {
    e.preventDefault();
    closeModal();
  }}
>
  <h2 id="modal-title">{title}</h2>
  <p class="desc">{description}</p>
  <div class="actions">
    <button type="button" class="btn-secondary" onclick={closeModal}>Cancel</button>
    <button type="button" class="btn-primary" onclick={confirmModal}>Confirm</button>
  </div>
</dialog>

<style>
  .modal {
    border: 1px solid oklch(36% 0.03 255);
    border-radius: 0.85rem;
    padding: 1.25rem;
    max-width: 28rem;
    background: oklch(16% 0.02 255);
    color: oklch(96% 0.01 255);
  }
  h2 {
    margin: 0 0 0.5rem;
  }
  .desc {
    margin: 0 0 1rem;
    color: oklch(76% 0.02 255);
  }
  .actions {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
  }
  .btn-secondary,
  .btn-primary {
    min-height: 40px;
    padding: 0.5rem 1rem;
    border-radius: 0.5rem;
    cursor: pointer;
    border: 1px solid oklch(38% 0.03 255);
  }
  .btn-secondary {
    background: oklch(22% 0.02 255);
    color: inherit;
  }
  .btn-primary {
    background: oklch(75% 0.16 145);
    color: oklch(14% 0.02 255);
    border-color: transparent;
  }
</style>
''',
    },
    {
        "id": "v18_sv_workorder_props_zero_warn",
        "prompt": (
            "Write a Svelte 5 TypeScript work-order tracker accepting `initialFilter?: 'all' | 'open' | 'done'` "
            "via `$props()` with zero `state_referenced_locally` or a11y warnings."
        ),
        "reasoning": (
            "Store `let selectedFilter = $state<'all' | 'open' | 'done' | null>(null)` and compute "
            "`const activeFilter = $derived(selectedFilter ?? initialFilter)` so there is zero local capture "
            "of the prop and full reactivity when `initialFilter` changes."
        ),
        "code": r'''<script lang="ts">
  type OrderStatus = 'open' | 'done';
  type FilterMode = 'all' | OrderStatus;

  interface WorkOrder {
    id: string;
    title: string;
    status: OrderStatus;
  }

  interface Props {
    initialFilter?: FilterMode;
  }

  let { initialFilter = 'all' }: Props = $props();
  let selectedFilter = $state<FilterMode | null>(null);
  let orders = $state<WorkOrder[]>([
    { id: 'wo-1', title: 'Inspect turbine bearing', status: 'open' },
    { id: 'wo-2', title: 'Calibrate pressure gauge', status: 'done' },
  ]);

  const activeFilter = $derived(selectedFilter ?? initialFilter);
  const visibleOrders = $derived(
    activeFilter === 'all' ? orders : orders.filter((o) => o.status === activeFilter)
  );
  const openCount = $derived(orders.filter((o) => o.status === 'open').length);

  function toggleOrder(id: string): void {
    orders = orders.map((o) =>
      o.id === id ? { ...o, status: o.status === 'open' ? 'done' : 'open' } : o
    );
  }
</script>

<section class="tracker" aria-label="Work order tracker">
  <header class="head">
    <h2>Work Orders ({openCount} open)</h2>
    <div class="filters">
      {#each ['all', 'open', 'done'] as mode (mode)}
        <button
          type="button"
          class:selected={activeFilter === mode}
          onclick={() => (selectedFilter = mode as FilterMode)}
        >
          {mode}
        </button>
      {/each}
    </div>
  </header>

  <ul class="rows">
    {#each visibleOrders as order (order.id)}
      <li>
        <button type="button" class="row-btn" onclick={() => toggleOrder(order.id)}>
          <span>{order.title}</span>
          <span class="badge">{order.status}</span>
        </button>
      </li>
    {/each}
  </ul>
</section>

<style>
  .tracker {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    background: oklch(15% 0.02 255);
    color: oklch(96% 0.01 255);
    border-radius: 0.75rem;
  }
  .head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
  }
  h2 {
    margin: 0;
    font-size: 1.05rem;
  }
  .filters {
    display: flex;
    gap: 0.35rem;
  }
  .filters button {
    padding: 0.35rem 0.7rem;
    border-radius: 0.4rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(21% 0.02 255);
    color: inherit;
    cursor: pointer;
  }
  .filters button.selected {
    background: oklch(75% 0.16 145);
    color: oklch(14% 0.02 255);
  }
  .rows {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.4rem;
  }
  .row-btn {
    width: 100%;
    display: flex;
    justify-content: space-between;
    padding: 0.6rem 0.8rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(30% 0.02 255);
    background: oklch(19% 0.02 255);
    color: inherit;
    cursor: pointer;
  }
  .badge {
    font-size: 0.8rem;
    color: oklch(78% 0.12 200);
  }
</style>
''',
    },
]


def compile_svelte_strict(items: list[dict[str, Any]]) -> set[int]:
    if not items:
        return set()
    tmp = Path(tempfile.mktemp(suffix=".json"))
    tmp.write_text(json.dumps(items), encoding="utf-8")
    node_script = f"""
const fs = require('fs');
const {{ compile }} = require({json.dumps(str(SVELTE_COMPILER_JS))});
const items = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const bad = new Set();
for (const it of items) {{
  try {{
    const res = compile(it.code, {{ runes: true, generate: 'client', filename: 'Comp.svelte' }});
    if ((res.warnings || []).length > 0) bad.add(it.row);
  }} catch (e) {{
    bad.add(it.row);
  }}
}}
process.stdout.write(JSON.stringify(Array.from(bad)));
"""
    try:
        proc = subprocess.run(["node", "-e", node_script, str(tmp)], capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError(f"svelte compile failed: {proc.stderr[:400]}")
        return set(json.loads(proc.stdout))
    finally:
        tmp.unlink(missing_ok=True)


def load_eval_blob() -> str:
    return "\n".join(p.read_text(encoding="utf-8", errors="ignore").lower() for p in (REPO_ROOT / "evals").glob("*.py"))


def main() -> int:
    eval_blob = load_eval_blob()
    out_rows: list[dict[str, Any]] = []

    # 1. Verify and add all authored zero-warn Svelte 5 gold fix rows
    gold_items = [{"row": i, "code": g["code"]} for i, g in enumerate(SVELTE_GOLD_FIXES)]
    bad_gold = compile_svelte_strict(gold_items)
    if bad_gold:
        raise RuntimeError(f"Authored Svelte gold fixes failed strict 0-warn compile: {bad_gold}")
    for i, g in enumerate(SVELTE_GOLD_FIXES):
        errs = verify_svelte5_snippet(g["code"])
        if errs:
            raise RuntimeError(f"Authored Svelte gold fix {g['id']} failed static check: {errs}")
        # Emit both empty-system-prompt think copy (holdout10 regime) and instruct copy
        out_rows.append({
            "id": f"{g['id']}_think",
            "mode": "think",
            "pillar": "svelte5_fix",
            "messages": [
                {"role": "user", "content": g["prompt"]},
                {"role": "assistant", "reasoning_content": g["reasoning"], "content": f"```svelte\n{g['code'].strip()}\n```"},
            ],
        })
        out_rows.append({
            "id": f"{g['id']}_instruct",
            "mode": "instruct",
            "pillar": "svelte5_fix",
            "messages": [
                {"role": "user", "content": g["prompt"]},
                {"role": "assistant", "content": f"```svelte\n{g['code'].strip()}\n```"},
            ],
        })

    # 2. Harvest stratified Motion/WebGL rows from forge-design-27b verified corpus
    raw = [json.loads(ln) for ln in FORGE_SRC.read_text(encoding="utf-8").splitlines() if ln.strip()]
    items = []
    for i, r in enumerate(raw):
        msgs = r.get("messages") or []
        if any(isinstance(m.get("content"), list) for m in msgs):
            continue
        asst = [m for m in msgs if m.get("role") == "assistant"]
        if not asst:
            continue
        c = str(asst[-1].get("content") or "")
        for hdr, code in FENCE_RE.findall(c):
            if hdr.strip().split()[:1] == ["svelte"]:
                items.append({"row": i, "code": code})

    bad_forge = compile_svelte_strict(items)
    buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in QUOTAS}
    seen: set[str] = set()

    for i, r in enumerate(raw):
        if i in bad_forge:
            continue
        msgs = r.get("messages") or []
        if any(isinstance(m.get("content"), list) for m in msgs):
            continue
        asst = [m for m in msgs if m.get("role") == "assistant"]
        users = [m for m in msgs if m.get("role") == "user"]
        if not asst or not users:
            continue
        u_txt = str(users[-1].get("content") or "").strip()
        c = str(asst[-1].get("content") or "").strip()
        if not u_txt or not c:
            continue
        if len(u_txt) > 40 and u_txt[:60].lower() in eval_blob:
            continue
        if LEGACY_RE.search(c) or CDN_RE.search(c):
            continue
        if "<canvas" in c and "getContext" not in c:
            continue
        s_blocks = [code for hdr, code in FENCE_RE.findall(c) if hdr.strip().split()[:1] == ["svelte"]]
        if not s_blocks or any(verify_svelte5_snippet(b) for b in s_blocks):
            continue

        h = hashlib.sha256((u_txt + "\n" + c).encode("utf-8")).hexdigest()
        if h in seen:
            continue
        seen.add(h)

        cl = c.lower()
        cat = None
        if "from 'ogl'" in c or 'from "ogl"' in c or "gl_fragcolor" in cl or "fragcolor" in cl:
            cat = "ogl_glsl"
        elif "three" in cl and ("webgl" in cl or "scene" in cl or "shadermaterial" in cl):
            cat = "threejs"
        elif "gsap" in cl or "scrolltrigger" in cl or "lenis" in cl:
            cat = "gsap_lenis"
        elif "<canvas" in c and "getContext" in c:
            cat = "canvas_wired"
        if cat is None:
            continue

        has_rc = bool((asst[-1].get("reasoning_content") or "").strip())
        mode = "think" if has_rc else "instruct"
        clean_msgs = []
        for m in msgs:
            if m.get("role") == "system":
                continue  # keep empty-system-prompt regime so it generalizes cleanly in sakae-small
            mm: dict[str, Any] = {"role": m["role"], "content": str(m.get("content") or "")}
            if m["role"] == "assistant" and mode == "think" and (m.get("reasoning_content") or "").strip():
                mm["reasoning_content"] = str(m["reasoning_content"]).strip()
            clean_msgs.append(mm)
        if len(clean_msgs) < 2:
            continue
        buckets[cat].append({
            "id": f"v18_motion_{cat}_{i}",
            "mode": mode,
            "pillar": f"motion_{cat}",
            "messages": clean_msgs,
        })

    selected_counts: dict[str, int] = {}
    for cat, quota in QUOTAS.items():
        chosen = buckets[cat][:quota]
        out_rows.extend(chosen)
        selected_counts[cat] = len(chosen)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Wrote {len(out_rows)} verified rows -> {OUT_PATH}")
    print(f"  Authored zero-warn Svelte 5 fixes: {len(SVELTE_GOLD_FIXES) * 2} (think + instruct)")
    print(f"  Motion/WebGL selected: {selected_counts}")
    print(f"  Modes: {dict(Counter(r['mode'] for r in out_rows))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
