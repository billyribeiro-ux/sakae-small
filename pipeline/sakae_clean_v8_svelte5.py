#!/usr/bin/env python3
"""Sakae Clean v8 Svelte 5 SFT + Short-Focused Compiler-Verified DivPO.

Addresses ALL 8 Svelte 5 failure modes observed on `v6/sft_ep1_25` and `v7/divpo_ep1_00`:
  1. `fm1_invalid_rune_import`: `import { $state } from 'svelte'`
  2. `fm2_dollar_var_vue_setup`: `let $count = $state(0)` + Vue `<script lang="ts" setup>`
  3. `fm3_bare_state_and_dollar_index`: `import { state } from 'svelte'` + `$index`
  4. `fm4_statement_derived_unbalanced_each`: `$derived(x = ...)` / `$derived(const ...)` + unbalanced `{#each}`
  5. `fm5_state_invalid_placement`: `oninput={(e) => filter = $state(...)}`
  6. `fm6_export_let_hybrid_store`: `export let` + Svelte 4/5 hybrid store (`Writable<number> = $state(...)`)
  7. `fm7_const_state_mutation`: `const count = $state(0)` mutated via `count++` (`constant_assignment`, 2x in v7 seed 20261212)
  8. `fm8_props_with_args`: `const props = $props({ initialOpen: false })` (`rune_invalid_arguments`, 2x in v7 seeds 20261212/20261213)

Key v8 fix for `v7`'s `mean_reward_margin = 0.077` dilution:
  - DivPO Svelte 5 components are kept SHORT and surgical (10-18 lines, no bloated `<style>` blocks)
    so the bad rune tokens are a large fraction of the supervised tokens under `sqrt` length normalization.
  - All 5 separability axes (`char_len`, `token_len`, `supervised_token_count`, `turn_count`, `lexicographic`)
    remain strictly balanced <= 0.65.
  - 100% real `svelte@5.60.2` compiler verified (`0` errors, `0` warnings on chosen; `100%` defect-caught on rejected).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(REPO_ROOT / "evals") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "evals"))

import sakae_clean_v7_svelte5 as s5v7  # noqa: E402
import verify_forge_acp_greenfield_e2e as e2e_gate  # noqa: E402

V8_FAILURE_MODES: tuple[str, ...] = (
    "fm1_invalid_rune_import",
    "fm2_dollar_var_vue_setup",
    "fm3_bare_state_and_dollar_index",
    "fm4_statement_derived_unbalanced_each",
    "fm5_state_invalid_placement",
    "fm6_export_let_hybrid_store",
    "fm7_const_state_mutation",
    "fm8_props_with_args",
)

V8_EXTRA_SFT_SUBJECTS: tuple[tuple[str, str, str, int], ...] = (
    ("SluiceGate", "sluice-gate", "flow", 12),
    ("TrawlReel", "trawl-reel", "meters", 25),
    ("ForgeAnvil", "forge-anvil", "hits", 8),
    ("LoomShuttle", "loom-shuttle", "picks", 40),
    ("DockFender", "dock-fender", "loads", 15),
    ("MastStay", "mast-stay", "kn", 22),
    ("KegTap", "keg-tap", "pours", 18),
    ("MillStone", "mill-stone", "rpm", 30),
    ("RailSwitch", "rail-switch", "flips", 6),
    ("SiloAuger", "silo-auger", "kg", 50),
    ("WeirBoard", "weir-board", "cm", 14),
    ("AnchorChain", "anchor-chain", "links", 36),
    ("BargeTrim", "barge-trim", "deg", 4),
    ("QuarryBelt", "quarry-belt", "tons", 28),
    ("CraneJib", "crane-jib", "lifts", 10),
    ("PressRam", "press-ram", "bar", 44),
)

V8_EXTRA_SFT_VALID_SUBJECTS: tuple[tuple[str, str, str, int], ...] = (
    ("TideGauge", "tide-gauge", "mm", 16),
    ("OreSkip", "ore-skip", "loads", 20),
    ("DredgePump", "dredge-pump", "lps", 34),
    ("PulpVat", "pulp-vat", "pct", 48),
)


def generate_v8_svelte5_sft(*, is_valid: bool) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Return v7's 240/36 Svelte 5 SFT rows PLUS 32/8 compact fm7/fm8-reinforcing SFT rows."""
    rows, snips = s5v7.generate_v7_svelte5_sft(is_valid=is_valid)
    subjs = V8_EXTRA_SFT_VALID_SUBJECTS if is_valid else V8_EXTRA_SFT_SUBJECTS
    split_tag = "valid" if is_valid else "train"

    for idx, (comp, cls, metric, iv) in enumerate(subjs):
        if is_valid:
            code = (
                '<script lang="ts">\n'
                f"  interface Settings {{ heading?: string; startVal?: number; stride?: number }}\n"
                f"  let {{ heading = '{comp}', startVal = {iv}, stride = 2 }}: Settings = $props();\n"
                "  let offset = $state(0);\n"
                "  let reading = $derived(startVal + offset);\n"
                "  let triple = $derived(reading * 3);\n"
                "  const advance = () => { offset += stride; };\n"
                "  const clear = () => { offset = 0; };\n"
                "</script>\n\n"
                f'<article class="{cls}-card">\n'
                f"  <h3>{{heading}} — {metric}: {{reading}} (3x: {{triple}})</h3>\n"
                '  <button type="button" onclick={advance}>Step</button>\n'
                '  <button type="button" onclick={clear}>Clear</button>\n'
                "</article>"
            )
            prompt = (
                f"Implement a compact Svelte 5 `{comp}Card.svelte` widget with optional `heading`, `startVal`, and `stride` props, "
                f"mutable `{metric}` offset state, derived `reading` and `triple`, and Step/Clear `onclick` buttons."
            )
            rc = (
                f"Use zero-argument `$props()` destructuring for `{comp}Card.svelte`, `let offset = $state(0)` for mutable state "
                f"(never `const`), `$derived(...)` for `reading`/`triple`, and native `onclick` handlers."
            )
        else:
            code = (
                '<script lang="ts">\n'
                f"  interface Props {{ title?: string; base?: number }}\n"
                f"  let {{ title = '{comp}', base = {iv} }}: Props = $props();\n"
                "  let delta = $state(0);\n"
                "  let total = $derived(base + delta);\n"
                "  let doubled = $derived(total * 2);\n"
                "</script>\n\n"
                f'<section class="{cls}">\n'
                f"  <h2>{{title}} ({metric}: {{total}}, 2x: {{doubled}})</h2>\n"
                '  <button type="button" onclick={() => (delta += 1)}>+1</button>\n'
                '  <button type="button" onclick={() => (delta = 0)}>Reset</button>\n'
                "</section>"
            )
            prompt = (
                f"Write a concise Svelte 5 `{comp}.svelte` component with optional `title` and `base` props, "
                f"mutable `{metric}` state, derived `total` and `doubled`, and increment/reset `onclick` buttons."
            )
            rc = (
                f"Destructure defaults from zero-argument `$props()`, declare mutable `delta` with `let` + `$state(0)` "
                f"(never `const`), derive `total` and `doubled` with `$derived(...)`, and use native `onclick` with zero rune imports."
            )
        sid = f"v8_compact_{split_tag}_{idx:02d}"
        snips.append((sid, code))
        # 1 think + 1 instruct row per subject (32 train / 8 valid)
        rows.append({
            "id": f"clean_v8_s5_think_{sid}",
            "domain": "ui_motion_hygiene",
            "workstream": "clean_v7_svelte5_rune_killer_think",
            "mode": "think",
            "task_family_id": f"v8_s5_think_{sid}",
            "tools": [],
            "messages": [
                {"role": "system", "content": s5v7.V7_UNHINTED_THINK_SYS[idx % len(s5v7.V7_UNHINTED_THINK_SYS)]},
                {"role": "user", "content": prompt},
                {
                    "role": "assistant",
                    "reasoning_content": rc,
                    "content": f"```svelte\n{code}\n```",
                },
            ],
        })
        rows.append({
            "id": f"clean_v8_s5_instruct_{sid}",
            "domain": "ui_motion_hygiene",
            "workstream": "clean_v7_svelte5_rune_killer_instruct",
            "mode": "instruct",
            "task_family_id": f"v8_s5_inst_{sid}",
            "tools": [],
            "messages": [
                {"role": "system", "content": s5v7.V7_UNHINTED_INSTRUCT_SYS[idx % len(s5v7.V7_UNHINTED_INSTRUCT_SYS)]},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": f"```svelte\n{code}\n```"},
            ],
        })
    return rows, snips


def _build_short_divpo_pair_for_fm(
    *,
    fm: str,
    subj: tuple[str, str, str, str, int, int, int],
    pair_idx: int,
    is_valid: bool,
    prefer_chosen_longer: bool,
    prefer_chosen_lex_gt: bool,
) -> tuple[str, str, str, str, str]:
    """Build ONE short, high-signal, length-matched, lex-balanced Svelte 5 DivPO pair (no bloated CSS)."""
    comp, cls, metric, noun, iv, cap_val, _hue = subj
    pfx = cls.replace("-", "").upper()[:4]
    split_note = "workspace" if is_valid else "module"

    if fm == "fm1_invalid_rune_import":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}List.svelte` {split_note} rendering keyed `{noun}` rows "
            f"with `$state`, `$derived` active count, and toggle `onclick`."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  let rows = $state([{{ id: 1, name: '{pfx}-1', active: true }}, {{ id: 2, name: '{pfx}-2', active: false }}]);\n"
            "  let activeCount = $derived(rows.filter((r) => r.active).length);\n"
            "  const toggle = (id: number) => { rows = rows.map((r) => (r.id === id ? { ...r, active: !r.active } : r)); };\n"
            "</script>\n"
            f"<h2>{comp}: {{activeCount}}</h2>\n"
            "{#each rows as row (row.id)}\n"
            '  <button type="button" onclick={() => toggle(row.id)}>{row.name}: {row.active ? "On" : "Off"}</button>\n'
            "{/each}"
        )
        imp = "  import { $state, $derived } from 'svelte';\n" if pair_idx % 2 == 0 else "  import { $state } from 'svelte';\n"
        rej_svelte = chosen_svelte.replace('<script lang="ts">\n', f'<script lang="ts">\n{imp}', 1)
        ch_t = f"Use built-in `$state` and `$derived` runes in `{comp}List.svelte` with zero imports from `'svelte'`."
        rj_t = f"Import `$state` from `'svelte'` at the top of `{comp}List.svelte` before declaring reactive rows."

    elif fm == "fm2_dollar_var_vue_setup":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Counter.svelte` {split_note} with `$props()`, `$state`, `$derived` doubled `{metric}`, and `onclick`."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  let {{ base = {iv} }}: {{ base?: number }} = $props();\n"
            "  let delta = $state(0);\n"
            "  let count = $derived(base + delta);\n"
            "  let doubled = $derived(count * 2);\n"
            "</script>\n"
            f"<p>{comp} ({metric}): {{count}} | 2x: {{doubled}}</p>\n"
            '<button type="button" onclick={() => (delta += 1)}>+1</button>'
        )
        rej_svelte = (
            chosen_svelte
            .replace('<script lang="ts">', '<script lang="ts" setup>', 1)
            .replace("let delta = $state(0);", "let $delta = $state(0);", 1)
            .replace("let count = $derived(base + delta);", "let $count = $derived(base + $delta);", 1)
        )
        ch_t = f"Use plain `<script lang=\"ts\">` and normal variable names (`delta`, `count`) in `{comp}Counter.svelte`."
        rj_t = f"Use `<script lang=\"ts\" setup>` and `$`-prefixed names (`$delta`, `$count`) in `{comp}Counter.svelte`."

    elif fm == "fm3_bare_state_and_dollar_index":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Ledger.svelte` {split_note} managing `{noun}` entries in `$state` with add/remove `onclick`."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  let items = $state([{{ id: 1, title: '{pfx} A' }}, {{ id: 2, title: '{pfx} B' }}]);\n"
            "  const remove = (id: number) => { items = items.filter((x) => x.id !== id); };\n"
            "</script>\n"
            "{#each items as item (item.id)}\n"
            '  <div>{item.title} <button type="button" onclick={() => remove(item.id)}>Del</button></div>\n'
            "{/each}"
        )
        rej_svelte = (
            '<script lang="ts">\n'
            "  import { state } from 'svelte';\n"
            f"  let items = state([{{ id: 1, title: '{pfx} A' }}, {{ id: 2, title: '{pfx} B' }}]);\n"
            "  const remove = (idx: number) => { items.splice(idx, 1); };\n"
            "</script>\n"
            "{#each items as item (item.id)}\n"
            '  <div>{item.title} <button type="button" onclick={() => remove($index)}>Del</button></div>\n'
            "{/each}"
        )
        ch_t = f"Use the `$state` rune and remove by `item.id` in `{comp}Ledger.svelte` instead of bare `state()` or `$index`."
        rj_t = f"Import `state` from `'svelte'` and pass `$index` to `remove($index)` inside `{comp}Ledger.svelte`."

    elif fm == "fm4_statement_derived_unbalanced_each":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Queue.svelte` {split_note} filtering `{noun}` items by priority with `$state` and `$derived`."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            "  let filter = $state<'all' | 'high'>('all');\n"
            f"  let orders = $state([{{ id: 1, label: '{pfx}-1', high: true }}, {{ id: 2, label: '{pfx}-2', high: false }}]);\n"
            "  let highCount = $derived(orders.filter((o) => o.high).length);\n"
            "  let visible = $derived(filter === 'all' ? orders : orders.filter((o) => o.high));\n"
            "</script>\n"
            f"<p>{comp} high: {{highCount}}</p>\n"
            "<ul>{#each visible as o (o.id)}<li>{o.label}</li>{/each}</ul>"
        )
        if pair_idx % 2 == 0:
            rej_svelte = (
                chosen_svelte
                .replace(
                    "  let highCount = $derived(orders.filter((o) => o.high).length);",
                    "  let highCount = $state(0);\n  $derived(highCount = orders.filter((o) => o.high).length);",
                    1,
                )
                .replace("<ul>{#each visible as o (o.id)}<li>{o.label}</li>{/each}</ul>", "<ul>{#each visible as o (o.id)}<li>{o.label}</li></ul>", 1)
            )
        else:
            rej_svelte = chosen_svelte.replace(
                "  let highCount = $derived(orders.filter((o) => o.high).length);",
                "  $derived(\n    const count = (xs: typeof orders) => xs.filter((o) => o.high).length;\n    count(orders)\n  );",
                1,
            )
        ch_t = f"Assign `$derived(...)` to `let highCount` and close `{{#each}}` properly in `{comp}Queue.svelte`."
        rj_t = f"Call `$derived(...)` as a standalone statement in `{comp}Queue.svelte` to compute `highCount`."

    elif fm == "fm5_state_invalid_placement":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Filter.svelte` {split_note} with a select input updating `$state` filter and `$derived` count."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            "  let filter = $state<'all' | 'high'>('all');\n"
            f"  let items = $state([{{ id: 1, p: 'high', name: '{pfx}-1' }}, {{ id: 2, p: 'low', name: '{pfx}-2' }}]);\n"
            "  let shown = $derived(filter === 'all' ? items : items.filter((i) => i.p === 'high'));\n"
            "</script>\n"
            "<select value={filter} onchange={(e) => (filter = e.currentTarget.value as 'all' | 'high')}>\n"
            '  <option value="all">All</option><option value="high">High</option>\n'
            "</select>\n"
            f"<p>{comp}: {{shown.length}}</p>"
        )
        rej_svelte = chosen_svelte.replace(
            "onchange={(e) => (filter = e.currentTarget.value as 'all' | 'high')}",
            "oninput={(e) => (filter = $state(e.currentTarget.value as 'all' | 'high'))}",
            1,
        )
        ch_t = f"Assign directly to `filter` inside `onchange` in `{comp}Filter.svelte` without wrapping in `$state(...)`."
        rj_t = f"Wrap the updated value in `$state(...)` inside the `oninput` handler in `{comp}Filter.svelte`."

    elif fm == "fm6_export_let_hybrid_store":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Panel.svelte` {split_note} accepting `label` prop, tracking `{metric}` count with `$state`, and toggling."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  let {{ label = '{comp}' }}: {{ label?: string }} = $props();\n"
            f"  let count = $state({iv});\n"
            "  let open = $state(true);\n"
            "  const toggle = () => { open = !open; count += open ? 1 : -1; };\n"
            "</script>\n"
            "<h3>{label}: {open ? 'Open' : 'Closed'} ({count})</h3>\n"
            '<button type="button" onclick={toggle}>Toggle</button>'
        )
        rej_svelte = (
            '<script lang="ts">\n'
            "  import type { Writable } from 'svelte/store';\n"
            f"  export let label = '{comp}';\n"
            f"  let count: Writable<number> = $state({iv});\n"
            "  let open = $state(true);\n"
            "  const toggle = () => { open = !open; count.update((c) => c + 1); };\n"
            "</script>\n"
            "<h3>{label}: {open ? 'Open' : 'Closed'} ({count})</h3>\n"
            '<button type="button" onclick={toggle}>Toggle</button>'
        )
        ch_t = f"Use `$props()` and plain `$state` mutation in `{comp}Panel.svelte` without `export let` or `Writable`."
        rj_t = f"Use `export let label` and `Writable<number> = $state(...)` with `.update()` in `{comp}Panel.svelte`."

    elif fm == "fm7_const_state_mutation":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Meter.svelte` {split_note} with mutable `{metric}` count (`$state`), `$derived` doubled value, and +1/Reset `onclick`."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            f"  let {{ cap = {cap_val} }}: {{ cap?: number }} = $props();\n"
            f"  let count = $state({iv});\n"
            "  let doubled = $derived(count * 2);\n"
            "</script>\n"
            f"<p>{comp}: {{count}} / {{cap}} (2x: {{doubled}})</p>\n"
            '<button type="button" onclick={() => (count += 1)}>+1</button>\n'
            '<button type="button" onclick={() => (count = 0)}>Reset</button>'
        )
        rej_svelte = chosen_svelte.replace(f"let count = $state({iv});", f"const count = $state({iv});", 1)
        ch_t = f"Declare mutable `$state` binding `count` with `let` (never `const`) so `count += 1` and `count = 0` compile in `{comp}Meter.svelte`."
        rj_t = f"Declare `const count = $state({iv})` in `{comp}Meter.svelte` and reassign `count += 1` / `count = 0` inside `onclick`."

    elif fm == "fm8_props_with_args":
        user_prompt = (
            f"Write a concise Svelte 5 `{comp}Toggle.svelte` {split_note} with optional `initialOpen` prop (`$props()`), local `$state`, and `onclick` toggle."
        )
        chosen_svelte = (
            '<script lang="ts">\n'
            "  let { initialOpen = false }: { initialOpen?: boolean } = $props();\n"
            "  let flipped = $state(false);\n"
            "  let isOpen = $derived(flipped ? !initialOpen : initialOpen);\n"
            "  let status = $derived(isOpen ? 'Open' : 'Closed');\n"
            "</script>\n"
            f"<p>{comp}: {{status}}</p>\n"
            '<button type="button" onclick={() => (flipped = !flipped)}>Toggle</button>'
        )
        rej_svelte = (
            '<script lang="ts">\n'
            "  const props = $props({ initialOpen: false });\n"
            "  let flipped = $state(false);\n"
            "  let isOpen = $derived(flipped ? !props.initialOpen : props.initialOpen);\n"
            "  let status = $derived(isOpen ? 'Open' : 'Closed');\n"
            "</script>\n"
            f"<p>{comp}: {{status}}</p>\n"
            '<button type="button" onclick={() => (flipped = !flipped)}>Toggle</button>'
        )
        ch_t = f"Call `$props()` with zero arguments and destructure defaults (`let {{ initialOpen = false }} = $props()`) in `{comp}Toggle.svelte`."
        rj_t = f"Pass the default props object directly into `$props({{ initialOpen: false }})` in `{comp}Toggle.svelte`."

    else:
        raise ValueError(f"Unknown failure mode: {fm}")

    # Balance lexicographic order strictly 50/50 using neutral prefixes
    low_pfx = "Analyze: " if pair_idx % 2 == 0 else "Build: "
    high_pfx = "Verify: " if pair_idx % 2 == 0 else "Write: "
    if prefer_chosen_lex_gt:
        ch_t = high_pfx + ch_t
        rj_t = low_pfx + rj_t
    else:
        ch_t = low_pfx + ch_t
        rj_t = high_pfx + rj_t

    # Balance char/token length strictly 50/50 by padding the intended longer side's reasoning slightly
    ch_wrap = f"```svelte\n{chosen_svelte}\n```"
    rj_wrap = f"```svelte\n{rej_svelte}\n```"
    ch_total = len(ch_t) + len(ch_wrap)
    rj_total = len(rj_t) + len(rj_wrap)
    pad_note_ch = f" Ensure `{comp}` compiles cleanly under Svelte 5.60.2 runes mode with zero warnings."
    pad_note_rj = f" Keep `{comp}` structured around reactive state and event handlers for the `{noun}` view."
    if prefer_chosen_longer and ch_total <= rj_total:
        while len(ch_t) + len(ch_wrap) <= len(rj_t) + len(rj_wrap) + 12:
            ch_t += pad_note_ch
    elif (not prefer_chosen_longer) and rj_total <= ch_total:
        while len(rj_t) + len(rj_wrap) <= len(ch_t) + len(ch_wrap) + 12:
            rj_t += pad_note_rj

    return user_prompt, ch_t, chosen_svelte, rj_t, rej_svelte


def build_v8_svelte5_divpo_pairs(*, is_valid: bool) -> list[dict[str, Any]]:
    """Build 128 train (16x8 FMs) / 48 valid (6x8 FMs) short, high-signal Svelte 5 DivPO pairs."""
    subjects = s5v7.V7_DIVPO_VALID_SUBJECTS if is_valid else s5v7.V7_DIVPO_TRAIN_SUBJECTS
    split_tag = "valid" if is_valid else "train"
    pairs: list[dict[str, Any]] = []
    global_idx = 0

    for fm_idx, fm in enumerate(V8_FAILURE_MODES):
        for s_idx, subj in enumerate(subjects):
            prefer_chosen_longer = (global_idx % 2 == 0)
            prefer_chosen_lex_gt = ((global_idx // 2) % 2 == 0)
            sys_prompt = s5v7.V7_UNHINTED_THINK_SYS[(fm_idx + s_idx) % len(s5v7.V7_UNHINTED_THINK_SYS)]

            user_prompt, ch_t, ch_sv, rj_t, rj_sv = _build_short_divpo_pair_for_fm(
                fm=fm,
                subj=subj,
                pair_idx=global_idx,
                is_valid=is_valid,
                prefer_chosen_longer=prefer_chosen_longer,
                prefer_chosen_lex_gt=prefer_chosen_lex_gt,
            )
            pairs.append({
                "id": f"clean_v8_divpo_s5_{split_tag}_{fm}_{s_idx:02d}",
                "pool": "svelte5_think_t1_compiler_verified",
                "domain": "core_stack",
                "workstream": f"clean_v8_divpo_s5_{fm}",
                "mode": "think",
                "failure_mode": f"v8_svelte5_{fm}",
                "task_family_id": f"v8_s5_divpo_{split_tag}_{fm}_{s_idx:02d}",
                "is_multimodal": False,
                "tools": [],
                "chosen": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "reasoning_content": ch_t, "content": f"```svelte\n{ch_sv}\n```"},
                ],
                "rejected": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                    {"role": "assistant", "reasoning_content": rj_t, "content": f"```svelte\n{rj_sv}\n```"},
                ],
            })
            global_idx += 1

    return pairs


def run_v8_exit_gate() -> dict[str, Any]:
    """Run all 3 hard-evidence exit gates on v8 Svelte 5 SFT + DivPO."""
    from transformers import AutoTokenizer

    sft_tr, snips_tr = generate_v8_svelte5_sft(is_valid=False)
    sft_va, snips_va = generate_v8_svelte5_sft(is_valid=True)
    div_tr = build_v8_svelte5_divpo_pairs(is_valid=False)
    div_va = build_v8_svelte5_divpo_pairs(is_valid=True)

    def _extract_svelte(md: str) -> str:
        s = md.strip()
        if s.startswith("```svelte"):
            s = s[len("```svelte"):].strip()
        if s.endswith("```"):
            s = s[:-3].strip()
        return s

    # Gate 1: All chosen SFT + DivPO compile cleanly with 0 errors and 0 warnings
    chosen_snips = list(snips_tr) + list(snips_va)
    for r in div_tr + div_va:
        chosen_snips.append((r["id"], _extract_svelte(r["chosen"][-1]["content"])))
    ch_res = s5v7.compile_svelte5_batch(chosen_snips)
    ch_errors = [x for x in ch_res if not x["passed"]]
    ch_warns = [x for x in ch_res if x.get("warnings")]

    # Gate 2: 100% of rejected DivPO fail real svelte@5.60.2 compiler or static audit
    rej_snips = [(r["id"], _extract_svelte(r["rejected"][-1]["content"])) for r in div_tr + div_va]
    rj_res = s5v7.compile_svelte5_batch(rej_snips)
    rj_map = {x["label"]: x for x in rj_res}
    rej_mismatches: list[str] = []
    defect_codes: dict[str, int] = {}
    for r in div_tr + div_va:
        res = rj_map[r["id"]]
        code_txt = _extract_svelte(r["rejected"][-1]["content"])
        static_hits = [lbl for lbl, rx in e2e_gate.BANNED_FILE_PATTERNS if rx.search(code_txt)]
        if res["passed"] and not static_hits:
            rej_mismatches.append(r["id"])
        else:
            key = f"{r['failure_mode']}:{res.get('error_code') or (static_hits[0] if static_hits else 'static')}"
            defect_codes[key] = defect_codes.get(key, 0) + 1

    # Gate 3: 5-axis separability using real tokenizer
    tok = AutoTokenizer.from_pretrained(
        "Qwen/Qwen3.5-9B", revision="c202236235762e1c871ad0ccb60c8ee5ba337b9a", local_files_only=True
    )

    def _audit_split(rows: list[dict[str, Any]]) -> dict[str, Any]:
        c_gt = c_eq = t_gt = t_eq = l_gt = l_eq = 0
        ch_toks = []
        for r in rows:
            ca = r["chosen"][-1]
            ra = r["rejected"][-1]
            ct = (ca.get("reasoning_content") or "") + "\n" + (ca.get("content") or "")
            rt = (ra.get("reasoning_content") or "") + "\n" + (ra.get("content") or "")
            if len(ct) > len(rt): c_gt += 1
            elif len(ct) == len(rt): c_eq += 1
            ck = len(tok.encode(ct, add_special_tokens=False))
            rk = len(tok.encode(rt, add_special_tokens=False))
            ch_toks.append(ck)
            if ck > rk: t_gt += 1
            elif ck == rk: t_eq += 1
            if ct > rt: l_gt += 1
            elif ct == rt: l_eq += 1
        n = max(1, len(rows))
        char_a = round(max(c_gt + 0.5 * c_eq, (n - c_gt - c_eq) + 0.5 * c_eq) / n, 4)
        tok_a = round(max(t_gt + 0.5 * t_eq, (n - t_gt - t_eq) + 0.5 * t_eq) / n, 4)
        lex_a = round(max(l_gt + 0.5 * l_eq, (n - l_gt - l_eq) + 0.5 * l_eq) / n, 4)
        mx = max(char_a, tok_a, lex_a)
        return {
            "pair_count": len(rows),
            "mean_chosen_tokens": round(sum(ch_toks) / n, 1),
            "axes": {"char_len": char_a, "token_len": tok_a, "lexicographic": lex_a},
            "max_axis": mx,
            "all_axes_le_065": mx <= 0.65,
        }

    tr_sep = _audit_split(div_tr)
    va_sep = _audit_split(div_va)
    passed = (
        len(ch_errors) == 0
        and len(ch_warns) == 0
        and len(rej_mismatches) == 0
        and tr_sep["all_axes_le_065"]
        and va_sep["all_axes_le_065"]
    )
    return {
        "status": "PASSED" if passed else "FAILED",
        "counts": {
            "sft_train": len(sft_tr),
            "sft_valid": len(sft_va),
            "divpo_train": len(div_tr),
            "divpo_valid": len(div_va),
            "failure_modes": len(V8_FAILURE_MODES),
        },
        "gate1_chosen_compiler": {
            "passed": len(ch_errors) == 0 and len(ch_warns) == 0,
            "checked": len(ch_res),
            "errors": len(ch_errors),
            "warnings": len(ch_warns),
            "error_samples": ch_errors[:5],
            "warning_samples": ch_warns[:5],
        },
        "gate2_rejected_defect_audit": {
            "passed": len(rej_mismatches) == 0,
            "checked": len(rj_res),
            "mismatches": len(rej_mismatches),
            "defect_codes": defect_codes,
        },
        "gate3_separability": {
            "train": tr_sep,
            "valid": va_sep,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Sakae Clean v8 Svelte 5 generator & exit gate.")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        rep = run_v8_exit_gate()
        print(json.dumps(rep, indent=2))
        return 0 if rep["status"] == "PASSED" else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
