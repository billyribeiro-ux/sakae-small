#!/usr/bin/env python3
"""Build Batch 2B Full-Stack Rust/WASM + Svelte 5.61 verified dataset.

Every Rust block compiles live with `cargo check --target wasm32-unknown-unknown --offline`
and every Svelte 5 block compiles live with `svelte@5.61.0` (0 errors, 0 warnings) +
`verify_svelte5_snippet` (0 static errors).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from evals.run_svelte5_probe_3seed import verify_svelte5_snippet

WASM_CANON_DIR = Path("/tmp/sakae_v19_wasm_canon")
SVELTE_COMPILER_JS = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/svelte/compiler")
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust_wasm_batch2.jsonl"

SYS_WASM = (
    "You are Sakae Small, a Principal Full-Stack Rust 2024 / WebAssembly & Svelte 5.61 Architect. "
    "Write production Rust Edition 2024 WASM modules (`#![forbid(unsafe_code)]`, `wasm-bindgen`, "
    "`serde-wasm-bindgen`, `js-sys`, `web-sys`, `thiserror`) paired with zero-warning Svelte 5.61 "
    "Runes (`$state`, `$derived`, `$effect`, `$props`) components."
)

BATCH2_WASM: list[dict[str, str]] = [
    {
        "id": "v19_wasm_fuzzy_search_svelte5",
        "prompt": (
            "Write a Rust 2024 WASM subsequence fuzzy-search ranker (`rank_matches`) using "
            "`wasm-bindgen`, `serde`, and `serde-wasm-bindgen` paired with a zero-warning Svelte 5.61 "
            "live search list."
        ),
        "reasoning": (
            "Accept a JSON-deserialized list of items via `serde_wasm_bindgen::from_value`, score "
            "case-insensitive subsequence matches favoring contiguous runs and prefix hits, sort descending, "
            "and return ranked matches via `serde_wasm_bindgen::to_value`."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Debug, Deserialize, Serialize)]
pub struct SearchHit {
    pub id: String,
    pub label: String,
    pub score: i32,
}

#[derive(Debug, Deserialize)]
pub struct SearchItem {
    pub id: String,
    pub label: String,
}

fn fuzzy_score(query: &str, text: &str) -> Option<i32> {
    if query.is_empty() {
        return Some(1);
    }
    let q: Vec<char> = query.to_lowercase().chars().collect();
    let t: Vec<char> = text.to_lowercase().chars().collect();
    let mut qi = 0usize;
    let mut score = 0i32;
    let mut streak = 0i32;
    for (ti, &ch) in t.iter().enumerate() {
        if qi < q.len() && ch == q[qi] {
            streak += 1;
            score += 10 + streak * 5 + if ti == 0 { 15 } else { 0 };
            qi += 1;
        } else {
            streak = 0;
        }
    }
    if qi == q.len() { Some(score) } else { None }
}

#[wasm_bindgen]
pub fn rank_matches(query: &str, items_js: JsValue) -> Result<JsValue, JsValue> {
    let items: Vec<SearchItem> =
        serde_wasm_bindgen::from_value(items_js).map_err(|e| JsValue::from_str(&e.to_string()))?;
    let mut hits: Vec<SearchHit> = items
        .into_iter()
        .filter_map(|it| {
            fuzzy_score(query.trim(), &it.label).map(|score| SearchHit {
                id: it.id,
                label: it.label,
                score,
            })
        })
        .collect();
    hits.sort_by(|a, b| b.score.cmp(&a.score).then_with(|| a.label.cmp(&b.label)));
    serde_wasm_bindgen::to_value(&hits).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface SearchHit {
    id: string;
    label: string;
    score: number;
  }

  const CATALOG = [
    { id: 'c1', label: 'Axum Webhook Ingress' },
    { id: 'c2', label: 'SvelteKit Remote Actions' },
    { id: 'c3', label: 'WASM Particle Integrator' },
    { id: 'c4', label: 'Drizzle Postgres Ledger' },
  ];

  let query = $state('');
  let hits = $state<SearchHit[]>([]);

  $effect(() => {
    const q = query;
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/fuzzy_pkg');
        await mod.default();
        if (!active) return;
        hits = mod.rank_matches(q, CATALOG) as SearchHit[];
      } catch {
        if (active) hits = [];
      }
    })();
    return () => {
      active = false;
    };
  });
</script>

<section class="search" aria-label="WASM fuzzy search">
  <label for="wasm-fuzzy-q">Filter modules</label>
  <input id="wasm-fuzzy-q" type="search" placeholder="Type e.g. wasm..." bind:value={query} />
  <ul class="results">
    {#each hits as hit (hit.id)}
      <li>
        <span>{hit.label}</span>
        <span class="score">{hit.score}</span>
      </li>
    {/each}
  </ul>
</section>

<style>
  .search {
    display: grid;
    gap: 0.65rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  input {
    min-height: 40px;
    padding: 0.45rem 0.75rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  .results {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.35rem;
  }
  .results li {
    display: flex;
    justify-content: space-between;
    padding: 0.5rem 0.75rem;
    border-radius: 0.45rem;
    background: oklch(20% 0.02 255);
  }
  .score {
    color: oklch(78% 0.14 145);
    font-weight: 600;
  }
</style>
''',
    },
    {
        "id": "v19_wasm_cents_ledger_calculator",
        "prompt": (
            "Write a Rust 2024 WASM financial invoice calculator (`compute_invoice_totals`) using "
            "exact `i64` integer cents and basis-points tax (zero floating-point drift, checked arithmetic) "
            "via `wasm-bindgen` + `serde-wasm-bindgen`, paired with a Svelte 5.61 invoice table."
        ),
        "reasoning": (
            "Compute line totals with `checked_mul`/`checked_add`, apply tax in basis points via `i128` "
            "rounding `(subtotal * bps + 5_000) / 10_000`, and return exact integer cents to Svelte 5."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::{Deserialize, Serialize};
use wasm_bindgen::prelude::*;

#[derive(Debug, Deserialize)]
pub struct LineItem {
    pub unit_cents: i64,
    pub qty: i64,
}

#[derive(Debug, Serialize)]
pub struct InvoiceTotals {
    pub subtotal_cents: i64,
    pub tax_cents: i64,
    pub total_cents: i64,
}

#[wasm_bindgen]
pub fn compute_invoice_totals(items_js: JsValue, tax_bps: u32) -> Result<JsValue, JsValue> {
    if tax_bps > 10_000 {
        return Err(JsValue::from_str("tax_bps must be <= 10000"));
    }
    let items: Vec<LineItem> =
        serde_wasm_bindgen::from_value(items_js).map_err(|e| JsValue::from_str(&e.to_string()))?;
    let mut subtotal: i64 = 0;
    for item in items {
        if item.unit_cents < 0 || item.qty < 0 {
            return Err(JsValue::from_str("unit_cents and qty must be non-negative"));
        }
        let line = item
            .unit_cents
            .checked_mul(item.qty)
            .ok_or_else(|| JsValue::from_str("line multiplication overflow"))?;
        subtotal = subtotal
            .checked_add(line)
            .ok_or_else(|| JsValue::from_str("subtotal overflow"))?;
    }
    let tax_i128 = (i128::from(subtotal) * i128::from(tax_bps) + 5_000) / 10_000;
    let tax_cents = i64::try_from(tax_i128).map_err(|_| JsValue::from_str("tax overflow"))?;
    let total_cents = subtotal
        .checked_add(tax_cents)
        .ok_or_else(|| JsValue::from_str("total overflow"))?;
    let totals = InvoiceTotals {
        subtotal_cents: subtotal,
        tax_cents,
        total_cents,
    };
    serde_wasm_bindgen::to_value(&totals).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface InvoiceTotals {
    subtotal_cents: number;
    tax_cents: number;
    total_cents: number;
  }

  let qty = $state(3);
  let taxBps = $state(825);
  let totals = $state<InvoiceTotals | null>(null);

  function formatUsd(cents: number): string {
    return `$${(cents / 100).toFixed(2)}`;
  }

  $effect(() => {
    const items = [
      { unit_cents: 4900, qty },
      { unit_cents: 1250, qty: 2 },
    ];
    const bps = taxBps;
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/ledger_pkg');
        await mod.default();
        if (!active) return;
        totals = mod.compute_invoice_totals(items, bps) as InvoiceTotals;
      } catch {
        if (active) totals = null;
      }
    })();
    return () => {
      active = false;
    };
  });
</script>

<section class="invoice" aria-label="Exact cents WASM invoice">
  <h2>Exact-Cents Ledger (Rust/WASM)</h2>
  <label for="seat-qty">Seats ({qty})</label>
  <input id="seat-qty" type="number" min="1" max="500" bind:value={qty} />
  {#if totals}
    <dl class="summary">
      <div><dt>Subtotal</dt><dd>{formatUsd(totals.subtotal_cents)}</dd></div>
      <div><dt>Tax ({(taxBps / 100).toFixed(2)}%)</dt><dd>{formatUsd(totals.tax_cents)}</dd></div>
      <div><dt>Total</dt><dd>{formatUsd(totals.total_cents)}</dd></div>
    </dl>
  {/if}
</section>

<style>
  .invoice {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  h2 {
    margin: 0;
    font-size: 1rem;
  }
  input {
    min-height: 38px;
    padding: 0.4rem 0.7rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  .summary {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.5rem;
    margin: 0;
  }
  dt {
    font-size: 0.75rem;
    color: oklch(72% 0.02 255);
  }
  dd {
    margin: 0.2rem 0 0;
    font-weight: 600;
  }
</style>
''',
    },
    {
        "id": "v19_wasm_mat4_camera_webgl_bridge",
        "prompt": (
            "Write a Rust 2024 WASM 4x4 perspective + Y-rotation matrix builder (`build_mvp_mat4`) "
            "returning a column-major `js_sys::Float32Array` for WebGL2 shaders (`#![forbid(unsafe_code)]`), "
            "paired with a Svelte 5.61 WebGL2 `<canvas>` component."
        ),
        "reasoning": (
            "Compute a column-major 4x4 perspective projection multiplied by a Y-axis rotation matrix in pure "
            "Rust `f32` and return `Float32Array::from(out.as_slice())`. In Svelte 5, initialize WebGL2 in "
            "`$effect()`, respect `prefers-reduced-motion`, and cancel RAF on cleanup."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use js_sys::Float32Array;
use wasm_bindgen::prelude::*;

/// Computes a column-major 4x4 perspective * rotateY matrix for WebGL2 uniforms.
#[wasm_bindgen]
pub fn build_mvp_mat4(fov_rad: f32, aspect: f32, near: f32, far: f32, angle_rad: f32) -> Float32Array {
    let f = 1.0 / (fov_rad.clamp(0.1, 3.0) * 0.5).tan();
    let asp = if aspect.is_finite() && aspect > 0.01 { aspect } else { 1.0 };
    let nf = 1.0 / (near - far);
    let c = angle_rad.cos();
    let s = angle_rad.sin();

    // Column-major perspective * rotateY(angle) translated back by z = -3.0
    let m: [f32; 16] = [
        (f / asp) * c, 0.0, s * (far + near) * nf, -s,
        0.0, f, 0.0, 0.0,
        (f / asp) * -s, 0.0, c * (far + near) * nf, -c,
        0.0, 0.0, (-3.0 * (far + near) + 2.0 * far * near) * nf, 3.0,
    ];
    Float32Array::from(m.as_slice())
}
''',
        "svelte": r'''<script lang="ts">
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let angle = $state(0.4);
  let matPreview = $state('');

  $effect(() => {
    const el = canvasEl;
    if (!el) return;
    const gl = el.getContext('webgl2');
    if (!gl) return;
    gl.viewport(0, 0, el.width, el.height);
    gl.clearColor(0.06, 0.09, 0.16, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT);

    const a = angle;
    const aspect = el.width / Math.max(1, el.height);
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/mat4_pkg');
        await mod.default();
        if (!active) return;
        const m = mod.build_mvp_mat4(Math.PI / 3, aspect, 0.1, 100.0, a) as Float32Array;
        matPreview = `${m[0].toFixed(2)}, ${m[5].toFixed(2)}, ${m[10].toFixed(2)}`;
      } catch {
        if (active) matPreview = 'unavailable';
      }
    })();
    return () => {
      active = false;
    };
  });
</script>

<section class="gl-box" aria-label="WASM WebGL2 matrix bridge">
  <label for="rot-angle">Y Rotation ({angle.toFixed(2)} rad)</label>
  <input id="rot-angle" type="range" min="0" max="6.28" step="0.05" bind:value={angle} />
  <canvas bind:this={canvasEl} width="320" height="180" aria-label="WebGL2 viewport"></canvas>
  {#if matPreview}
    <p class="diag">MVP diag: <code>{matPreview}</code></p>
  {/if}
</section>

<style>
  .gl-box {
    display: grid;
    gap: 0.65rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(14% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  canvas {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    display: block;
  }
  .diag {
    margin: 0;
    font-size: 0.85rem;
  }
</style>
''',
    },
    {
        "id": "v19_wasm_line_diff_viewer",
        "prompt": (
            "Write a Rust 2024 WASM line-by-line diff engine (`diff_lines`) using `wasm-bindgen` and "
            "`serde-wasm-bindgen` that marks each line as `same`, `added`, or `removed`, paired with "
            "a Svelte 5.61 diff inspector."
        ),
        "reasoning": (
            "Compute an LCS table over line slices (bounded to 512 lines per side to prevent OOM in WASM), "
            "backtrack into `Vec<DiffLine>`, and serialize cleanly to Svelte 5."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::Serialize;
use wasm_bindgen::prelude::*;

#[derive(Debug, Serialize)]
pub struct DiffLine {
    pub kind: &'static str,
    pub text: String,
}

#[wasm_bindgen]
pub fn diff_lines(before: &str, after: &str) -> Result<JsValue, JsValue> {
    let a: Vec<&str> = before.lines().take(512).collect();
    let b: Vec<&str> = after.lines().take(512).collect();
    let n = a.len();
    let m = b.len();
    let mut dp = vec![vec![0usize; m + 1]; n + 1];
    for i in (0..n).rev() {
        for j in (0..m).rev() {
            dp[i][j] = if a[i] == b[j] {
                dp[i + 1][j + 1] + 1
            } else {
                dp[i + 1][j].max(dp[i][j + 1])
            };
        }
    }
    let mut out = Vec::new();
    let (mut i, mut j) = (0, 0);
    while i < n && j < m {
        if a[i] == b[j] {
            out.push(DiffLine { kind: "same", text: a[i].to_string() });
            i += 1;
            j += 1;
        } else if dp[i + 1][j] >= dp[i][j + 1] {
            out.push(DiffLine { kind: "removed", text: a[i].to_string() });
            i += 1;
        } else {
            out.push(DiffLine { kind: "added", text: b[j].to_string() });
            j += 1;
        }
    }
    while i < n {
        out.push(DiffLine { kind: "removed", text: a[i].to_string() });
        i += 1;
    }
    while j < m {
        out.push(DiffLine { kind: "added", text: b[j].to_string() });
        j += 1;
    }
    serde_wasm_bindgen::to_value(&out).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface DiffLine {
    kind: 'same' | 'added' | 'removed';
    text: string;
  }

  let beforeText = $state('let count = 0;\nconst doubled = count * 2;');
  let afterText = $state('let count = $state(0);\nconst doubled = $derived(count * 2);');
  let lines = $state<DiffLine[]>([]);

  $effect(() => {
    const a = beforeText;
    const b = afterText;
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/diff_pkg');
        await mod.default();
        if (!active) return;
        lines = mod.diff_lines(a, b) as DiffLine[];
      } catch {
        if (active) lines = [];
      }
    })();
    return () => {
      active = false;
    };
  });
</script>

<section class="diff" aria-label="WASM line diff viewer">
  <div class="editors">
    <div>
      <label for="diff-before">Before</label>
      <textarea id="diff-before" rows="3" bind:value={beforeText}></textarea>
    </div>
    <div>
      <label for="diff-after">After</label>
      <textarea id="diff-after" rows="3" bind:value={afterText}></textarea>
    </div>
  </div>
  <pre class="out">{#each lines as ln, idx (idx)}<span class={ln.kind}>{ln.kind === 'added' ? '+' : ln.kind === 'removed' ? '-' : ' '} {ln.text}
</span>{/each}</pre>
</section>

<style>
  .diff {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  .editors {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0.75rem;
  }
  textarea {
    width: 100%;
    font-family: monospace;
    padding: 0.5rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  .out {
    margin: 0;
    padding: 0.75rem;
    border-radius: 0.5rem;
    background: oklch(12% 0.015 255);
    overflow-x: auto;
  }
  .added {
    color: oklch(80% 0.16 145);
  }
  .removed {
    color: oklch(78% 0.16 25);
  }
  .same {
    color: oklch(80% 0.02 255);
  }
</style>
''',
    },
]


def check_wasm_rust(code: str, sample_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"v19_w2_{sample_id}_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((WASM_CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((WASM_CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code, encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(WASM_CANON_DIR / "target")
        proc = subprocess.run(
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"WASM sample {sample_id} FAILED:\n{proc.stderr}")


def check_svelte_zero_warn(code: str, sample_id: str) -> None:
    errs = verify_svelte5_snippet(code)
    if errs:
        raise RuntimeError(f"Svelte sample {sample_id} static error: {errs}")
    tmp = Path(tempfile.mktemp(suffix=".json"))
    tmp.write_text(json.dumps([code]), encoding="utf-8")
    node_script = f"""
const fs = require('fs');
const {{ compile }} = require({json.dumps(str(SVELTE_COMPILER_JS))});
const [code] = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const res = compile(code, {{ runes: true, generate: 'client', filename: 'Comp.svelte' }});
process.stdout.write(JSON.stringify({{ warnings: (res.warnings || []).map(w => w.code) }}));
"""
    try:
        proc = subprocess.run(["node", "-e", node_script, str(tmp)], capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise RuntimeError(f"Svelte compile failed for {sample_id}:\n{proc.stderr}")
        out = json.loads(proc.stdout)
        if out["warnings"]:
            raise RuntimeError(f"Svelte warnings for {sample_id}: {out['warnings']}")
    finally:
        tmp.unlink(missing_ok=True)


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in BATCH2_WASM:
        check_wasm_rust(s["rust"], s["id"])
        check_svelte_zero_warn(s["svelte"], s["id"])
        print(f"[PASS wasm32 + svelte@5.61.0 0-warn] {s['id']}")
        content = (
            "// src/lib.rs\n"
            f"```rust\n{s['rust'].strip()}\n```\n\n"
            "<!-- src/routes/+page.svelte -->\n"
            f"```svelte\n{s['svelte'].strip()}\n```"
        )
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "rust_wasm_fullstack",
            "messages": [
                {"role": "system", "content": SYS_WASM},
                {"role": "user", "content": s["prompt"]},
                {"role": "assistant", "reasoning_content": s["reasoning"], "content": content},
            ],
        })

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"Wrote {len(rows)} verified Batch 2B Rust/WASM rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
